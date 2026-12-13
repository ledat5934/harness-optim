"""I-37 TRIAGE, offline (0 new runs): how much of a held-out bake-off's later rolls tells anything, and what the
bake-off would have decided had it run them only where they can.

A later roll of a contender on a task can only move the comparison where (a) the incumbent's outcomes on that task
are mixed, or (b) the contender's rolls so far differ from the incumbent's constant outcome. Elsewhere (contender
and incumbent agree, the incumbent never varies) it repeats a known value unless the contender is itself random
there. TRIAGE runs roll k >= 2 only on informative tasks plus an audit share of the others (whose flip rate bounds the
error of reusing roll 1 there), and scores a contender by the mean over tasks of its per-task mean.

For each contender with at least two rolls this reports runs used against the full design, the score both ways,
and the flip rate the audit would see. Usage:
  python scripts/triage_offline.py <records.jsonl> [--inc <cand key> | --inc-file <records.jsonl>] [--audit 0.2]
(--inc names the incumbent's fresh runs in the same file, e.g. "incumbent:fresh"; --inc-file takes the incumbent's
saved runs from another file, restricted to the bake-off's tasks.)
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from baselines import b4_triage as TR  # noqa: E402


def load(path):
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("records")
    ap.add_argument("--inc", default=None)
    ap.add_argument("--inc-file", default=None)
    ap.add_argument("--audit", type=float, default=0.2)
    ap.add_argument("--seeds", type=int, default=200)
    a = ap.parse_args(argv)
    recs = [r for r in load(a.records) if r.get("phase") == "bakeoff" and not r.get("error")]
    by = defaultdict(lambda: defaultdict(list))  # cand -> task -> outcomes in run order
    for r in recs:
        by[r.get("cand")][r["task_id"]].append(1.0 if r.get("success") else 0.0)
    if a.inc:
        inc = by.pop(a.inc)
    else:
        tasks = {t for c in by.values() for t in c}
        inc = defaultdict(list)
        for r in load(a.inc_file):
            if r["task_id"] in tasks and not r.get("error"):
                inc[r["task_id"]].append(1.0 if r.get("success") else 0.0)
    inc_score = TR.task_mean({t: v for t, v in inc.items()})
    print(f"incumbent: {round(inc_score, 4)} over {len(inc)} tasks")
    tot_full = tot_used = 0
    for c, rows in sorted(by.items()):
        if c.endswith(":fresh") or max((len(v) for v in rows.values()), default=0) < 2:
            continue
        rows = {t: v for t, v in rows.items() if t in inc}
        full = TR.task_mean(rows)
        used, scores, flips, audited = [], [], 0, 0
        for s in range(a.seeds):
            kept, n, st = TR.simulate(rows, inc, a.audit, random.Random(s))
            used.append(n)
            scores.append(TR.task_mean(kept))
            flips += st["audit_flips"]
            audited += st["audited"]
        n_full = sum(len(v) for v in rows.values())
        mu = sum(used) / len(used)
        tot_full += n_full
        tot_used += mu
        same = sum(1 for x in scores if (x > inc_score) == (full > inc_score)) / len(scores)
        print(f"{c:42s} runs {mu:5.1f}/{n_full:3d} ({mu / n_full:.0%}) score full {full:.3f} triage "
              f"{sum(scores) / len(scores):.3f} (min {min(scores):.3f} max {max(scores):.3f}); same side of the "
              f"incumbent in {same:.0%} of audit draws; audit flips {flips}/{audited}")
    if tot_full:
        print(f"all contenders: {tot_used:.0f}/{tot_full} runs ({tot_used / tot_full:.0%})")


if __name__ == "__main__":
    main()
