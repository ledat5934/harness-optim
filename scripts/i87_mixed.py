"""I-87, before anything is built: do three DIFFERENT finished harnesses of the pipeline read the answer more often than three runs of one?
Stored validation runs of every harness the main pipeline measured there. Members are chosen on half of the questions and scored on the other
half, over many random halves. No model call; aggregates only."""
import collections
import itertools
import json
import os
import random
import sys
from pathlib import Path

sys.path[:0] = [".", "scripts"]
import i76_run as R  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines.b4_milestone import norm  # noqa: E402
from benchmarks.common import truncate  # noqa: E402

B, D = "browsecomp_plus", R.C.ROOT / "results/medium_luna6low"
cur = json.loads(R.I.CURRENT[B].read_text())["root"]
rs = [r for f in ("h0", "b4v8", "b1", "b2", "b3") for r in R.I.rows_of(D / f"{f}_{B}.jsonl")
      if r.get("phase") in ("val", "bakeoff") and not r.get("error") and Path(str(r.get("trajectory_path"))).exists()]
val = {r["task_id"] for r in rs if str(r["root"]) == cur}
ans = R.C.adapter(B).references(sorted(val))
v, seen = collections.defaultdict(lambda: collections.defaultdict(list)), set()
for r in rs:
    if r["task_id"] not in val or r["trajectory_path"] in seen:
        continue
    seen.add(r["trajectory_path"])
    t = json.loads(Path(r["trajectory_path"]).read_text())
    text = "\n".join(truncate(str(e.get("observation") or ""), T.READ) for e in t["events"] if e["type"] == "step" and e["tool"] in ("search", "get_document"))
    a = norm(ans[r["task_id"]])
    v[str(r["root"])][r["task_id"]].append((bool(a) and a in norm(text), bool(r["success"])))
v = {h: x for h, x in v.items() if set(x) == val}
print(len(v), "harnesses with a run on each of", len(val), "questions; runs per question", sorted(min(map(len, x.values())) for x in v.values()))


def union(ms, qs, j):
    """mean over questions of the chance that at least one member reads (j=0) / solves (j=1); a member that occurs n times gives n different runs"""
    out = 0
    for q in qs:
        miss = 1.0
        for h, n in collections.Counter(ms).items():
            x = [y[j] for y in v[h][q]]
            sub = list(itertools.combinations(x, n))
            miss *= sum(not any(s) for s in sub) / len(sub)
        out += 1 - miss
    return out / len(qs)


rng, qs = random.Random(87), sorted(val)
for j, name in ((0, "answer in the text read"), (1, "at least one right")):
    res = collections.defaultdict(list)
    for _ in range(200):
        a = set(rng.sample(qs, len(qs) // 2))
        fit, rest = [q for q in qs if q in a], [q for q in qs if q not in a]
        ms = [cur]
        for _ in range(2):
            can = [h for h in v if ms.count(h) < min(map(len, v[h].values()))]
            ms.append(max(can, key=lambda h: (union(ms + [h], fit, j), h == cur)))
        res["1 run"].append(union([cur], rest, j))
        res["3 runs of one harness"].append(union([cur] * 3, rest, j))
        res["3 members chosen on the other half"].append(union(ms, rest, j))
        res["  (the same members on the half that chose them)"].append(union(ms, fit, j))
    allh = [union([cur, cur, h], qs, j) for h in v if h != cur]
    res["2 runs + 1 of another harness, mean over all others"] = [sum(allh) / max(1, len(allh))]
    for k, x in res.items():
        print(f"{name}: {k}: {sum(x) / len(x):.1%}")
os._exit(0)
