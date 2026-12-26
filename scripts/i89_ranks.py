"""I-89, before anything is built: where does the plain ranking put the evidence documents for the queries stored runs asked? Laboratory questions
of the training split only (35). No model call; aggregates only."""
import collections
import json
import os
import random
import sys
from pathlib import Path

sys.path[:0] = [".", "scripts"]
import i76_run as R  # noqa: E402
from baselines import b4_tool as T  # noqa: E402

B = "browsecomp_plus"
D = json.loads(Path("results/i76/data.json").read_text())
fit = sorted(D["fit"])
c = T.bcp_corpus()
c.rank('start', 1)
from benchmarks.browsecomp_plus.adapter import searcher  # noqa: E402
rank = lambda q, k: [h.docid for h in searcher()._s.search(q, k)]  # without loading the documents
qs = collections.defaultdict(set)
for r in R.stored(B, set(fit))[1]:
    if r["task_id"] in fit:
        for e in json.loads(Path(r["trajectory_path"]).read_text())["events"]:
            if e["type"] == "step" and e["tool"] == "search":
                q = (e.get("args") or {}).get("query")
                if q:
                    qs[r["task_id"]].add(str(q))
import time; T0 = time.time()
print(len(qs), "questions,", sum(map(len, qs.values())), "different queries; evidence documents per question", round(sum(len(set(D["evidence"][t])) for t in fit) / len(fit), 1), flush=True)
rng, cut, best, near = random.Random(89), (5, 10, 20, 50, 100, 300, 1000), collections.defaultdict(lambda: 10 ** 9), collections.defaultdict(set)
per_q = collections.Counter()
nq = 0
for t in fit:
    ev = {str(x) for x in D["evidence"][t]}
    print(f'{time.time() - T0:.0f} s', file=sys.stderr, flush=True)
    for q in rng.sample(sorted(qs[t]), min(30, len(qs[t]))):
        nq += 1
        hits = rank(q, 1000)
        for i, d in enumerate(hits):
            if d in ev:
                best[t, d] = min(best[t, d], i + 1)
        first = next((i + 1 for i, d in enumerate(hits) if d in ev), 10 ** 9)
        for k in cut:
            per_q[k] += first <= k
        for k in (10, 20, 30):
            near[k] |= set(hits[:k])
print("queries with an evidence document in the first k:", {k: f"{per_q[k] / nq:.0%}" for k in cut})
allev = [(t, str(d)) for t in fit for d in set(D["evidence"][t])]
print("evidence documents that some query puts in the first k:", {k: f"{sum(best[x] <= k for x in allev) / len(allev):.0%}" for k in cut})
print("questions with an evidence document in the first k of some query:", {k: f"{sum(any(best[t, str(d)] <= k for d in D['evidence'][t]) for t in fit) / len(fit):.0%}" for k in cut})
print("sub-collection sizes (first k of these queries + evidence):", {k: len(v | {d for _, d in allev}) for k, v in near.items()})
ln = [len(c.text(d) or "") for d in rng.sample(sorted(near[30]), 400)]
ln.sort()
print("characters per document: median", ln[200], "90%", ln[360], "mean", sum(ln) // 400)
os._exit(0)
