"""Solve rate vs graded (partial) score as B4's decision measure, from saved val records only (collab B-0059).
For every bakeoff contender of a B4 run: its paired-by-task difference from a reference (H0 val runs), in both
measures, with its SE and z. Also the within-task variance per run of the reference in both measures.
  python3 scripts/metric_power.py results/tb2mid/b4tb2v8_terminal_bench2.jsonl \
      results/tb2mid/h0_terminal_bench2.jsonl results/tb2mid_luna6lowB/h0_terminal_bench2.jsonl
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_v8 as X  # noqa: E402


def _mean(v):
    return sum(v) / len(v)


def _var(v):
    return sum((x - _mean(v)) ** 2 for x in v) / max(1, len(v) - 1)


def paired(a: dict, b: dict) -> tuple[float, float, float]:
    """Mean over shared tasks of (mean of a - mean of b), its SE (per-task variances), and z."""
    ts = [t for t in a if t in b]
    d = _mean([_mean(a[t]) - _mean(b[t]) for t in ts])
    se = math.sqrt(sum(_var(a[t]) / len(a[t]) + _var(b[t]) / len(b[t]) for t in ts)) / len(ts)
    return d, se, d / se if se else float("nan")


def main(argv=None) -> int:
    run, *refs = argv or sys.argv[1:]
    hs, hp = defaultdict(list), defaultdict(list)
    for fn in refs:
        for line in open(fn, encoding="utf-8"):
            r = json.loads(line)
            if r.get("phase") == "val" and not r.get("error"):
                hs[r["task_id"]].append(float(bool(r["success"])))
                hp[r["task_id"]].append(X.score_rec(r))
    cs, cp = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    for line in open(run, encoding="utf-8"):
        r = json.loads(line)
        if r.get("phase") == "bakeoff" and not r.get("fork_of") and not r.get("error"):
            c = str(r.get("cand"))
            cs[c][r["task_id"]].append(float(bool(r["success"])))
            cp[c][r["task_id"]].append(X.score_rec(r))
    print("contender | solve: diff SE z | graded: diff SE z")
    for c in sorted(cs):
        if len(cs[c]) < len(hs):
            continue
        s, p = paired(cs[c], hs), paired(cp[c], hp)
        print(f"{c[:28]:28s} | {s[0]:+.3f} {s[1]:.3f} {s[2]:+.2f} | {p[0]:+.3f} {p[1]:.3f} {p[2]:+.2f}")
    print("reference within-task variance per run: solve %.3f graded %.3f"
          % (_mean([_var(v) for v in hs.values()]), _mean([_var(v) for v in hp.values()])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
