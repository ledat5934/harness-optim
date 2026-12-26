"""I-20 SLIP pilot (B-0024, criteria fixed with A-0038): do the failed training runs that MCV found recoverable have
a clean point of no return? Each run's MCV window (the last point a resample succeeded from, to the next point none
did, or the run's end) is bisected with resamples of the current harness, and the boundary is checked with fresh
resamples on each side (baselines/b4_slip.py holds the criteria, fixed before the run).

  PYTHONPATH=. B4_TAG=<tag> RESULTS_SUFFIX=<suffix> [B4_PROTOCOL=medium] \
      <venv python> scripts/slip_pilot.py <bench> [--round s1] [--runs 6] [--par 3] [--inc <root name>]

Everything is read from the run's own records (results/<protocol>_<suffix>/<tag>_<bench>.jsonl): the MCV resamples
of the round (phase mcv), the failed runs they forked, and the harness they ran under. Resamples go to
<results>/slip_<tag>_<bench>.jsonl (resumable with B4_RESUME=1); the boundaries and the summary to
<results>/slip_<tag>_<bench>_<round>.json. Prints agent call indices and counts only: no task content.
Nothing of the pipeline's own state is changed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    from baselines import common as C
    C.MEDIUM = C.PROTOCOLS[os.environ.get("B4_PROTOCOL", "medium")]
    C.use_protocol(C.MEDIUM)
    from baselines import b4_branch as V
    from baselines import b4_comp as M
    from baselines import b4_diff as D
    from baselines import b4_repertoire as B
    from baselines import b4_slip as SL
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("--round", default="s1", help="the signature round whose MCV resamples are bisected")
    ap.add_argument("--runs", type=int, default=6, help="runs bisected (0: every run with a recovering point)")
    ap.add_argument("--par", type=int, default=3, help="runs bisected at once")
    ap.add_argument("--inc", default=None, help="root name of the current harness (default: the MCV runs' root)")
    a = ap.parse_args()
    bench = a.bench
    out = C.OUT / f"{B.TAG}_{bench}.jsonl"
    recs = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines() if x.strip()]
    mcv = [r for r in recs if r.get("phase") == "mcv" and str(r.get("round")) == a.round and not r.get("error")]
    roots = sorted({str(r.get("root")) for r in mcv if r.get("root")})
    root = next((x for x in roots if Path(x).name == a.inc), None) if a.inc else (roots[0] if len(roots) == 1 else None)
    if root is None or not Path(root).is_dir():
        raise SystemExit(f"no single current harness for round {a.round}: {[Path(x).name for x in roots]}"
                         " (pass --inc <root name>)")
    inc = Path(root)
    pts = SL.mcv_points(mcv, a.round)
    srcs = {r["trajectory_path"]: r for r in recs
            if r.get("trajectory_path") in pts and not r.get("fork_of") and not r.get("success")}
    ncalls = {p: M.agent_calls(V.load_events(p)) for p in srcs if Path(p).exists()}
    wins = SL.windows({p: v for p, v in pts.items() if p in ncalls}, ncalls)
    wins = wins[:a.runs] if a.runs else wins
    print(f"[slip] {bench} round {a.round}: harness {inc.name}; {len(pts)} failed runs resampled by MCV, "
          f"{len(wins)} with a recovering point bisected; criteria k={SL.K} extra={SL.EXTRA} "
          f"confirm={SL.CONFIRM} need={SL.NEED}", flush=True)
    import llm as llm_mod
    client = llm_mod.LLM()
    cache = M.ref_cache(bench, inc)
    fout = C.OUT / f"slip_{B.TAG}_{bench}.jsonl"
    lock = threading.Lock()
    seq: dict[tuple, int] = {}

    def sampler(path: str):
        src = srcs[path]

        def sample(c: int, n: int) -> list[bool]:
            flags = []
            for _ in range(n):
                with lock:  # a new branch index per draw at this call: every draw is a fresh resample
                    kk = seq.get((path, c), 0)
                    seq[(path, c)] = kk + 1
                got = D.run_diff(bench, src.get("split") or "train", [{**src, "fork_at": c}], inc, inc, client,
                                 f"{B.TAG}_{bench}_{inc.name}_slip{c}", fout, cache, k=kk, workers=1,
                                 label={"method": "b4", "phase": "slip", "round": a.round, "point": c})
                flags += [bool(r["success"]) for r in got if r.get("live") and not r.get("error")]
            return flags
        return sample

    def one(w: dict) -> dict:
        r = SL.bisect(sampler(w["path"]), w["p"], w["q"], w["n_calls"])
        row = {"run": V._fid(w["path"]), **{k: w[k] for k in ("p", "q", "n_calls")},
               **{k: r[k] for k in ("lo", "hi", "at_end", "clean", "fresh_lo", "fresh_hi", "draws", "extra", "lost")},
               **({"error": r["error"]} if r.get("error") else {}),
               "probes": {str(c): f for c, f in sorted(r["probes"].items())}}
        print(f"  run {row['run']}: calls {w['n_calls']}, window ({w['p']}, {w['q'] if w['q'] is not None else 'end'})"
              f" -> boundary ({r['lo']}, {'end' if r['at_end'] else r['hi']}); fresh {sum(r['fresh_lo'])}/"
              f"{len(r['fresh_lo'])} vs {sum(r['fresh_hi'])}/{len(r['fresh_hi'])}; clean {r['clean']}; "
              f"draws {r['draws']} (extra {r['extra']}, failed to run {r['lost']}){'; ' + r['error'] if r.get('error') else ''}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=max(1, a.par)) as ex:
        rows = list(ex.map(one, wins))
    summ = SL.summary(rows)
    res = C.OUT / f"slip_{B.TAG}_{bench}_{a.round}.json"
    res.write_text(json.dumps({"harness": inc.name, "round": a.round, "criteria": {
        "k": SL.K, "extra": SL.EXTRA, "confirm": SL.CONFIRM, "need": SL.NEED}, "summary": summ, "runs": rows},
        indent=1), encoding="utf-8")
    print(f"[slip] summary: {summ}\n[slip] written: {res}", flush=True)


if __name__ == "__main__":
    main()
