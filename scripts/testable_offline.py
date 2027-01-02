"""I-38 TESTABLE offline: what the two counts of baselines/b4_testable.py would have said on a finished B4 run.

For every core-round candidate in <ws>/log.json:
  - stage 0 (exact): among the saved H0 training runs the pipeline proposed from (B4_HOLDOUT proposer tasks when
    --holdout), the runs where the precondition holds and the behaviour can move the predicted way;
  - after the build: the same count over the saved runs the probe/screen forked under the last build (a subset of
    the runs that build changed: exact when every changed run was forked, i.e. map.touched <= forked sources,
    else a lower bound).
    Below need, the probe still runs but a failed probe gets no revision and the verdict UNTESTABLE.
A `mode:` behaviour is judged on branches only, so its room is not counted (only where the edit acts).
Prints counts only: candidate id, slot, verdict kind, the two counts and what the gate would have done.

  PYTHONPATH=. python scripts/testable_offline.py <ws dir> <records.jsonl> <h0 records.jsonl> [--holdout FRAC SEED]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from pathlib import Path

from baselines import b4_cluster as K
from baselines import b4_comp as BC
from baselines import b4_testable as TS


def load(path):
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def last_build_sources(recs: list[dict], cid: str, rnd) -> list[str]:
    """Saved runs forked under the candidate's LAST build (its root), as `map.touched` in log.json is that build's:
    a revision that changes fewer runs must not borrow the branches of the code it replaced (collab A-0070)."""
    mine = [x for x in recs if x.get("phase") == "screen" and x.get("cand") == cid and x.get("round") == rnd
            and x.get("fork_of")]
    if not mine:
        return []
    root = mine[-1].get("root")
    return sorted({x["fork_of"] for x in mine if x.get("root") == root})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("ws")
    ap.add_argument("records")
    ap.add_argument("h0")
    ap.add_argument("--bench", default="terminal_bench2")
    ap.add_argument("--finish", default="finish")
    ap.add_argument("--holdout", nargs=2, type=float, metavar=("FRAC", "SEED"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    log = json.load(open(f"{a.ws}/log.json", encoding="utf-8"))
    recs = load(a.records)
    h0 = [x for x in load(a.h0) if "_train_" in str(x.get("trajectory_path")) and not x.get("error")
          and x.get("trajectory_path")]
    if a.holdout:  # B's branch only (b4_holdout)
        from baselines import b4_holdout as HO
        prop, _, _ = HO.split_ids(a.bench, sorted({x["task_id"] for x in h0}), h0, a.holdout[0], int(a.holdout[1]))
        h0 = [x for x in h0 if x["task_id"] in set(prop)]
    BC.CLUSTER = True  # the failure-cluster registry of the run, as the pipeline filed it (read only)
    BC.CL = K.Clusters(Path(a.ws), True)
    saved = json.load(open(f"{a.ws}/clusters.json", encoding="utf-8"))
    BC.CL.reg, BC.CL.assign = saved.get("registry") or {}, saved.get("assign") or {}
    fc, sc = {}, {}

    def feat(p):
        if p not in fc:
            fc[p] = BC.features(p, a.finish)
        return fc[p]

    def srows(p):
        if p not in sc:
            sc[p] = BC.step_rows(p, a.finish)
        return sc[p]
    k = TS.need(BC.SHIFT_MARGIN, BC.SHIFT_ALPHA)
    out, tally = [], Counter()
    for rd in log.get("rounds", []):
        for c in rd.get("candidates", []):
            code = BC.compile_metric(c["behaviour"])
            row = {"id": f"r{rd['round']}{c['id']}", "slot": c.get("slot"), "verdict": str(c.get("verdict")).split(":")[0],
                   "touched": (c.get("map") or {}).get("touched")}
            vals, binary = BC.testable_values(code, c["direction"], h0, feat)
            lo, hi = TS.bounds(vals, binary)
            try:
                st = BC.check_testable(dict(c), h0, srows, {x["trajectory_path"]: feat(x["trajectory_path"]) for x in h0})
                row.update(stage0=st["room"], when_runs=st["when_runs"], stage0_pass=True)
            except ValueError:
                wc = BC.compile_when(c["when"])
                mask = [TS.holds(srows(x["trajectory_path"]),
                                 lambda f: eval(wc, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs}))  # noqa: S307
                        for x in h0]
                row.update(stage0=TS.count(vals, mask, c["direction"], lo, hi), when_runs=sum(mask), stage0_pass=False)
            srcs = last_build_sources(recs, c["id"], rd["round"])
            by = {x["trajectory_path"]: x for x in h0}
            sv = [vals[h0.index(by[p])] if p in by else None for p in srcs]
            room = sum(1 for v in sv if TS.room(v, c["direction"], lo, hi))
            exact = row["touched"] is not None and row["touched"] <= len(srcs)
            row.update(forked=len(srcs), room_forked=room, exact=exact,
                       after_build_pass=None if (not exact and room < k) else room >= k)
            row["gate"] = ("rejected at stage 0 (proposer repairs)" if not row["stage0_pass"] else
                           "probe, no revision if it fails (UNTESTABLE)" if row["after_build_pass"] is False else
                           "probe (forked runs a lower bound below need)" if row["after_build_pass"] is None else
                           "unchanged")
            tally[row["gate"]] += 1
            out.append(row)
    if a.json:
        print(json.dumps({"need": k, "rows": out, "tally": tally}, indent=1))
        return 0
    print(f"need = {k} runs where the behaviour can move (SHIFT_MARGIN={BC.SHIFT_MARGIN}, SHIFT_ALPHA={BC.SHIFT_ALPHA}); "
          f"{len(h0)} saved H0 training runs")
    for r in out:
        print(f"  {r['id']:6} {str(r['slot'])[:12]:12} {r['verdict']:13} stage0 {r['stage0']:3}/{r['when_runs']:3} "
              f"touched={r['touched']} forked={r['forked']:3} room_forked={r['room_forked']:3}"
              f"{'' if r['exact'] else ' (lower bound)'} -> {r['gate']}")
    print("tally:", dict(tally))
    return 0


if __name__ == "__main__":
    sys.exit(main())
