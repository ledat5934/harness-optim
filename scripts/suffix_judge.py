"""I-48 SUFFIX-JUDGE, offline check (no agent run): judge a cluster measure (`mode:<name>`) on the part of a run that
a branch can change.

The behaviour probe compares each branch with the saved run it forks. For a `mode:` measure both runs are judged
WHOLE, so a mistake made before the divergence point is in both: a tie by construction. In the committed logs these
measures tie on 68-86% of the pairs (numeric measures: 18-37%), and pass the probe on 0 of 19 TB2 candidates.

Here each run of a pair is judged only from the divergence point on (the shared steps before it are shown as
context, behind a marker), blind to which run is the branch. Per candidate and build: pairs where the mistake went
away (as predicted for a measure that should go down), appeared, or stayed the same; sign test; next to the
whole-run judgments of the pipeline's own cache. Same-harness resample pairs (phase `mcv`) judged the same way are
the null: there the counts should be even.

  python scripts/suffix_judge.py <records.jsonl> <ws dir: ledger.json, clusters.json, judge_cache.jsonl>
      [--cands c1,c2] [--max-pairs 32] [--null 24] [--par 4] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from baselines import b4_branch as V  # noqa: E402
from baselines.proposer_io import extract_json  # noqa: E402

MARK = "=== LATER PART: judge only the steps below this line ==="

SUFFIX_JUDGE = """You check whether an AI agent makes one specific mistake in the LATER PART of a run. You are not
told whether the run succeeded, and the outcome does not matter: answer about the mistake itself.

Mistake `{name}`: {definition}
Signature (how it shows on a run): {signature}

Run (digest, steps numbered). Everything above the line `{mark}` already happened and is shown only as context.
Judge ONLY the steps below that line: answer true only if the agent makes the mistake there (again or for the first
time). A mistake made only above the line does not count.
{digest}

Answer ONLY with JSON: {{"shows": true or false, "step": <first step below the line where it happens, or null>,
"why": "<one short sentence>"}}"""


def split_at_call(ev: list[dict], at_call: int) -> int:
    """Index in `ev` of the `at_call`-th agent model response (model calls of auxiliary checks not counted): the
    first event that a branch diverging at that call can change. len(ev) when the run has fewer responses."""
    k = 0
    for i, e in enumerate(ev):
        if e.get("type") == "llm" and "check" not in e:
            if k == at_call:
                return i
            k += 1
    return len(ev)


def _render(ev: list[dict], n0: int, arg_chars: int, obs_chars: int) -> tuple[list[str], int]:
    """Lines of a digest (the format of b4_cluster.digest) for `ev`; steps numbered from n0 + 1."""
    out, n = [], n0
    for e in ev:
        t = e.get("type")
        if t == "llm" and "check" not in e and (e.get("content") or "").strip():
            out.append(f"  THINK: {str(e.get('content'))[:250]!r}")
        elif t == "step":
            n += 1
            a = e.get("args")
            a = a if isinstance(a, str) else json.dumps(a, default=str)
            out.append(f"  [step {n}] ACT {e.get('tool')}: {a[:arg_chars]}\n  RESULT: {str(e.get('observation') or '')[:obs_chars]!r}")
        elif t in ("verifier_reject", "exception"):
            out.append(f"  {t.upper()}: {str(e.get('feedback') or e.get('error'))[:obs_chars]}")
    return out, n


def split_digest(path: str, at_call: int, prefix_events: int = 10, max_suffix: int = 30, head: int = 8,
                 arg_chars: int = 500, obs_chars: int = 600, task_chars: int = 600) -> str:
    """The run with a marker at the divergence point: the task, the last `prefix_events` digest lines before it, the
    marker, then the rest (a long rest keeps its first `head` and last lines). The outcome is not shown."""
    ev = V.load_events(path)
    task = next((e for e in ev if e.get("type") == "task"), {})
    cut = split_at_call(ev, at_call)
    pre, n = _render(ev[:cut], 0, arg_chars, obs_chars)
    post, _ = _render(ev[cut:], n, arg_chars, obs_chars)
    if len(pre) > prefix_events:
        pre = [f"  ... ({len(pre) - prefix_events} earlier events omitted)"] + pre[-prefix_events:]
    if len(post) > max_suffix:
        post = post[:head] + [f"  ... ({len(post) - max_suffix} events omitted)"] + post[-(max_suffix - head):]
    return "\n".join([f"TASK: {str(task.get('instruction') or '')[:task_chars]}"] + pre + [MARK]
                     + (post or ["  (no steps: the run ended here)"]))


class Judge:
    """Suffix judgments, cached per (run, measure, divergence call) in a jsonl file."""

    def __init__(self, client, reg: dict, cache: Path | None = None, tag: str = "b4j_suffix:mode_judge"):
        self.client, self.reg, self.cache, self.tag = client, reg, cache, tag
        self.memo: dict = {}
        self.lock = threading.Lock()
        if cache is not None and cache.exists():
            for line in cache.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                self.memo[(r["path"], r["mode"], r["at"])] = r["shows"]

    def __call__(self, path: str, mode: str, at_call: int) -> bool | None:
        key = (path, mode, at_call)
        if key in self.memo:
            return self.memo[key]
        m = self.reg.get(mode, {})
        msg = SUFFIX_JUDGE.format(name=mode, definition=m.get("definition", ""), signature=m.get("signature") or "-",
                                  mark=MARK, digest=split_digest(path, at_call))
        shows, why = None, ""
        for _ in range(2):
            try:
                r = self.client.chat([{"role": "user", "content": msg}], tag=self.tag, max_tokens=600,
                                     fallback_no_reasoning=True)
                d = extract_json(r.content or "")
                if isinstance(d, dict) and isinstance(d.get("shows"), bool):
                    shows, why = d["shows"], str(d.get("why") or "")[:200]
                    break
            except Exception:  # noqa: BLE001 - a failed judgment is left out
                pass
        with self.lock:
            self.memo[key] = shows
            if self.cache is not None and shows is not None:
                with self.cache.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"path": path, "mode": mode, "at": at_call, "shows": shows, "why": why}) + "\n")
        return shows


def tally(pairs: list[tuple], direction: str = "down") -> dict:
    """Pairs of (saved value, branch value) of a 0/1 measure: as predicted / opposite / ties, sign test."""
    sgn = 1 if direction == "up" else -1
    ap = sum(1 for a, b in pairs if a is not None and b is not None and sgn * (b - a) > 0)
    op = sum(1 for a, b in pairs if a is not None and b is not None and sgn * (b - a) < 0)
    n = sum(1 for a, b in pairs if a is not None and b is not None)
    return {"n": n, "as_predicted": ap, "opposite": op, "ties": n - ap - op,
            "tie_rate": round((n - ap - op) / n, 3) if n else None, "p": round(V.sign_p(ap, op), 4)}


def usable(r: dict) -> bool:
    return bool(r.get("branched") and r.get("live") and not r.get("error") and r.get("fork_call") is not None
                and r.get("trajectory_path") and Path(r["trajectory_path"]).exists()
                and r.get("fork_of") and Path(r["fork_of"]).exists())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("records")
    ap.add_argument("ws")
    ap.add_argument("--cands", default="")
    ap.add_argument("--max-pairs", type=int, default=32)
    ap.add_argument("--null", type=int, default=24, help="same-harness resample pairs (phase mcv) per measure")
    ap.add_argument("--par", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    ws = Path(a.ws)
    ledger = json.loads((ws / "ledger.json").read_text(encoding="utf-8"))
    reg = json.loads((ws / "clusters.json").read_text(encoding="utf-8"))["registry"]
    whole = {}
    if (ws / "judge_cache.jsonl").exists():
        for line in (ws / "judge_cache.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            whole[(r["path"], r["mode"])] = r["shows"]
    want = set(filter(None, a.cands.split(",")))
    modes = {c["id"]: (str(c["behaviour"])[5:].strip(), c.get("direction") or "down", c.get("round"))
             for c in ledger if str(c.get("behaviour") or "").startswith("mode:") and (not want or c["id"] in want)}
    recs = [json.loads(x) for x in Path(a.records).read_text(encoding="utf-8").splitlines() if x.strip()]
    rng = random.Random(a.seed)
    groups = defaultdict(list)
    seen = set()
    for r in recs:
        if r.get("phase") != "screen" or r.get("cand") not in modes or r.get("round") != modes[r["cand"]][2]:
            continue
        if not usable(r) or r["trajectory_path"] in seen:
            continue
        seen.add(r["trajectory_path"])
        build = "revision" if "_rev" in str(r.get("root") or "") else "first"
        groups[(r["cand"], build)].append(r)
    jobs = []
    for k, rs in groups.items():
        rng.shuffle(rs)
        groups[k] = rs[:a.max_pairs]
        jobs += [(modes[k[0]][0], x) for x in groups[k]]
    null = [r for r in recs if r.get("phase") == "mcv" and usable(r)]
    rng.shuffle(null)
    null_modes = sorted({m for m, _, _ in modes.values()})
    for m in null_modes:
        jobs += [(m, x) for x in null[:a.null]]
    import llm as llm_mod  # noqa: E402 - only when judging
    judge = Judge(llm_mod.LLM(), reg, ws / "suffix_judge_cache.jsonl")
    calls = [(p, m, int(x["fork_call"])) for m, x in jobs for p in (x["fork_of"], x["trajectory_path"])]
    with ThreadPoolExecutor(a.par) as ex:
        list(ex.map(lambda c: judge(*c), calls))
    out = {"candidates": {}, "null": {}}
    for (cid, build), rs in sorted(groups.items()):
        m, d, _ = modes[cid]
        suf = tally([(judge(x["fork_of"], m, int(x["fork_call"])), judge(x["trajectory_path"], m, int(x["fork_call"])))
                     for x in rs], d)
        who = tally([(whole.get((x["fork_of"], m)), whole.get((x["trajectory_path"], m))) for x in rs], d)
        pre = sum(1 for x in rs if whole.get((x["fork_of"], m)) and judge(x["fork_of"], m, int(x["fork_call"])) is False)
        out["candidates"][f"{cid}/{build}"] = {"mode": m, "suffix": suf, "whole_run_cache": who,
                                               "saved_mistake_only_before_divergence": pre}
        print(f"{cid}/{build} mode:{m}\n  suffix: {suf}\n  whole run (cache): {who}\n"
              f"  saved runs whose mistake is only before the divergence: {pre}/{len(rs)}")
    for m in null_modes:
        t = tally([(judge(x["fork_of"], m, int(x["fork_call"])), judge(x["trajectory_path"], m, int(x["fork_call"])))
                   for x in null[:a.null]], "down")
        out["null"][m] = t
        print(f"null (same-harness resample) mode:{m}: {t}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
