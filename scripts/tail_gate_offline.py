"""Apply the I-26 cost-tail gate (baselines/b4_tail.py, rule of collab B-0043) to the held-out bakeoff runs a B4 run
already saved, against one reference contender. Reads committed records only (no runs/, no trajectories); val
phases only, never test.
  python3 scripts/tail_gate_offline.py results/medium_luna6low/b4v8i_appworld.jsonl 'lessons+wf:r2:fresh' 40
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_tail as T  # noqa: E402

VAL_PHASES = ("bakeoff",)


def contenders(path: str) -> dict[str, list[dict]]:
    by = defaultdict(list)
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("phase") in VAL_PHASES and not r.get("fork_of"):
            by[str(r.get("cand") or "")].append(r)
    return by


def main(argv=None) -> int:
    path, ref, cap = (argv or sys.argv[1:])[:3]
    by = contenders(path)
    if ref not in by:
        print(f"no contender named {ref!r}")
        return 1
    print(f"reference {ref}: {T.tail_stats(by[ref], int(cap))}")
    for name, rs in sorted(by.items()):
        if name == ref:
            continue
        g = T.tail_gate(rs, by[ref], int(cap))
        c = g["cand"]
        print(f"{name[:44]:44s} n={c['n']:3d} solve={100 * c['solve']:5.1f} cap={100 * c['cap_share']:5.1f}% "
              f"p90={c['p90_tokens'] / 1e3:6.0f}k ({g.get('p90_ratio', 0):.2f}x) mean={c['mean_tokens'] / 1e3:5.0f}k "
              f"-> {'pass' if g['pass'] else 'BLOCK: ' + g['why']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
