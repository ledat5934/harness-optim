"""How much room is there in doing a task several times? Stored training / validation runs (never test), no model call, aggregates only; goes to no agent.
Per harness: share of tasks that one run solves and that at least one of k runs solves; tasks never / sometimes / always solved; tool calls used of the limit.

  python scripts/room.py BENCH
"""
import collections
import itertools
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import i83_run as F  # noqa: E402

bench = sys.argv[1]
sp = F.C.protocol_tasks(bench, F.CFG[bench])
rng = random.Random(0)
runs = collections.defaultdict(lambda: collections.defaultdict(list))
for part, get in (("train", F.stored), ("val", lambda b, i: F.stored(b, i, "val", ("bakeoff",)))):
    for h, r in get(bench, set(sp[part][1])):
        runs[h or "on the way", part][r["task_id"]].append((bool(r["success"]), r["steps"]))
for (h, part), v in sorted(runs.items()):
    if h == "on the way":
        continue
    n = [len(x) for x in v.values()]
    print(f"{bench} {part} {h}: {len(v)} tasks, {sum(n)} runs ({min(n)} to {max(n)} per task)")
    for k in (1, 2, 3, 4, 6):
        u = [x for x in v.values() if len(x) >= k]
        if len(u) < 0.8 * len(v):
            break
        f = lambda x: [any(c) for c in rng.sample(list(itertools.combinations([y[0] for y in x], k)), min(20, len(list(itertools.combinations(x, k)))))]
        one = [sum(f(x)) / len(f(x)) for x in u]
        print(f"   at least one of {k}: {sum(one) / len(one):.1%} ({len(u)} tasks)")
    u = [[y[0] for y in x] for x in v.values() if len(x) >= 2]
    print(f"   tasks with 2 runs or more: never {sum(not any(x) for x in u)}, sometimes {sum(any(x) and not all(x) for x in u)}, always {sum(all(x) for x in u)}")
    for ok in (True, False):
        s = sorted(y[1] for x in v.values() for y in x if y[0] is ok)
        if s:
            print(f"   steps of {'right' if ok else 'wrong'} runs: median {s[len(s) // 2]}, 90% {s[int(.9 * len(s))]}")
os._exit(0)
