"""How reliable is the blind judge behind `mode:<cluster>` metrics (collab A-0078)? LLM calls only, no docker.

Every judgement a B4 run cached (`judge_cache.jsonl`: trajectory, cluster, shows) is asked again, `--k` times, with
the same prompt (baselines/b4_cluster.JUDGE, same digest, same registry entry) as new calls. Per cluster:
  - test-retest agreement and Cohen's kappa between the cached label and each new one;
  - how often the judge says `shows` on runs the labeller filed in that cluster (they should mostly show it);
  - `shows` among failed vs solved runs (from the run records), as context: the judge is not told the outcome.
A metric whose judge does not agree with itself cannot show a behaviour shift with a sign test on a dozen forks.
Prints counts only (no trajectory text).

  PYTHONPATH=. python scripts/mode_judge_agree.py <ws> <records.jsonl> [<records.jsonl> ...] [--k 1] [--json out]
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_cluster as BC  # noqa: E402
from baselines.proposer_io import extract_json  # noqa: E402


def kappa(a: list[bool], b: list[bool]) -> float | None:
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe >= 1 else round((po - pe) / (1 - pe), 3)


def rejudge(client, reg: dict, path: str, name: str, tag: str = "b4j_recheck:mode_judge") -> bool | None:
    m = reg.get(name, {})
    msg = BC.JUDGE.format(name=name, definition=m.get("definition", ""), signature=m.get("signature") or "-",
                          digest=BC.digest(path))
    for _ in range(2):
        try:
            r = client.chat([{"role": "user", "content": msg}], tag=tag, max_tokens=600, fallback_no_reasoning=True)
            d = extract_json(r.content or "")
            if isinstance(d, dict) and isinstance(d.get("shows"), bool):
                return d["shows"]
        except Exception:  # noqa: BLE001
            pass
    return None


def summarize(rows: list[dict], assign: dict, outcome: dict) -> dict:
    out = {}
    for name in sorted({r["mode"] for r in rows}):
        rs = [r for r in rows if r["mode"] == name]
        a, b = [], []
        for r in rs:
            for v in r.get("again") or []:
                if v is not None:
                    a.append(bool(r["shows"]))
                    b.append(v)
        mem = [r for r in rs if (assign.get(r["path"]) or {}).get("cluster") == name]
        fail = [r for r in rs if outcome.get(r["path"]) is False]
        solv = [r for r in rs if outcome.get(r["path"]) is True]
        rate = lambda xs: (sum(bool(x["shows"]) for x in xs), len(xs))  # noqa: E731
        out[name] = {"n": len(rs), "shows": rate(rs), "pairs": len(a),
                     "agree": round(sum(x == y for x, y in zip(a, b)) / len(a), 3) if a else None,
                     "kappa": kappa(a, b), "shows_again": sum(b),
                     "flip_true_to_false": sum(x and not y for x, y in zip(a, b)),
                     "flip_false_to_true": sum(y and not x for x, y in zip(a, b)),
                     "members_shows": rate(mem), "failed_shows": rate(fail), "solved_shows": rate(solv)}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ws")
    ap.add_argument("records", nargs="+")
    ap.add_argument("--k", type=int, default=1)
    ap.add_argument("--par", type=int, default=4)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    ws = Path(a.ws)
    rows = [json.loads(line) for line in (ws / "judge_cache.jsonl").read_text(encoding="utf-8").splitlines() if line]
    cl = json.loads((ws / "clusters.json").read_text(encoding="utf-8"))
    outcome = {}
    for f in a.records:
        for line in Path(f).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("trajectory_path"):
                outcome[r["trajectory_path"]] = bool(r.get("success")) and not r.get("error")
    client = None
    if a.k > 0:  # --k 0: only the cached labels against outcomes and the labeller (no call)
        import llm as llm_mod
        client = llm_mod.LLM()
    jobs = [(i, j) for i in range(len(rows)) for j in range(a.k) if Path(rows[i]["path"]).exists()]
    for r in rows:
        r["again"] = [None] * a.k

    def run(job):
        i, j = job
        rows[i]["again"][j] = rejudge(client, cl["registry"], rows[i]["path"], rows[i]["mode"])
    with ThreadPoolExecutor(a.par) as ex:
        list(ex.map(run, jobs))
    s = summarize(rows, cl["assign"], outcome)
    for name, v in s.items():
        print(name, json.dumps(v))
    if a.json:
        Path(a.json).write_text(json.dumps({"summary": s, "rows": [{k: r[k] for k in ("mode", "shows", "again")}
                                                                    for r in rows]}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
