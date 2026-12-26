"""I-98, zero-token look at stored TRAIN runs of Terminal-Bench 2: are the tasks that are never solved near misses or walls?

  python scripts/i98_tb2_walls.py

Per task: the best share of hidden tests any stored run passed, for tasks no run solved. Aggregate numbers only; never shown to an agent."""
from __future__ import annotations

import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    by = collections.defaultdict(list)
    for l in open(ROOT / "results/i83/terminal_bench2/base.jsonl"):
        r = json.loads(l)
        t = json.loads(Path(r["key"]).read_text(encoding="utf-8"))  # the stored run itself
        n = {k: v for k, v in ((t.get("eval_info") or {}).get("tests") or {}).items() if isinstance(v, int)}
        all_ = sum(n.get(k, 0) for k in ("passed", "failed", "error", "errors"))
        by[r["task"]].append((bool(r["before"]), n.get("passed", 0) / all_ if all_ else None, all_, sum(e["type"] == "step" for e in t["events"])))
    never = {t: v for t, v in by.items() if not any(x[0] for x in v)}
    always = {t: v for t, v in by.items() if all(x[0] for x in v)}
    print(f"{len(by)} tasks, {sum(map(len, by.values()))} runs: never solved {len(never)}, always {len(always)}, mixed {len(by) - len(never) - len(always)}")
    best = {t: max((x[1] for x in v if x[1] is not None), default=None) for t, v in never.items()}
    c = collections.Counter("no test counts" if b is None else "0%" if b == 0 else "under 50%" if b < .5 else "50-79%" if b < .8 else "80% or more" for b in best.values())
    print("best share of hidden tests passed on never-solved tasks:", dict(c), "| runs per such task", sorted(len(v) for v in never.values()))
    print("  of them, tasks with a single hidden test:", sum(max(x[2] for x in v) == 1 for v in never.values()), "| median steps of their runs", sorted(x[3] for v in never.values() for x in v)[sum(map(len, never.values())) // 2])
    m = [x for v in by.values() if 0 < sum(y[0] for y in v) < len(v) for x in v if not x[0]]
    print("failed runs of mixed tasks:", len(m), "| passed at least half of the tests:", sum((x[1] or 0) >= .5 for x in m))


if __name__ == "__main__":
    main()
