"""I-87, before anything is built: how often is the reference answer, or an evidence document, somewhere in what k stored runs of one harness read?
Runs of the main pipeline's harness on the 45 questions no laboratory session saw. No model call; aggregates only."""
import collections
import itertools
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [".", "scripts"]
import i76_run as R  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines.b4_milestone import norm  # noqa: E402
from baselines.b4_oracle import bcp_refs  # noqa: E402
from benchmarks.common import truncate  # noqa: E402

B = "browsecomp_plus"
ids = R.unseen_ids(B)
refs, ans = bcp_refs(ids), R.C.adapter(B).references(ids)
cov = collections.defaultdict(lambda: collections.defaultdict(list))
for h, rs in R.unseen_rows(B).items():
    for r in rs:
        text, n = "", 0
        for e in json.loads(Path(r["trajectory_path"]).read_text())["events"]:
            if e["type"] == "step" and e["tool"] in ("search", "get_document"):
                text, n = text + "\n" + truncate(str(e.get("observation") or ""), T.READ), n + 1
        t, a = r["task_id"], norm(ans[r["task_id"]])
        ev = set(refs[t]["evidence"])
        met = {x for x in ev if str(x) in text}
        cov[h][t].append({"answer in what was read": bool(a) and a in norm(text), "any evidence document": bool(met), "right": bool(r["success"]), "ev": (met, ev)})
for h, by in cov.items():
    for k in (1, 2, 3, 5):
        most = max(map(len, by.values()))
        use = [x for x in by.values() if len(x) == most and most >= k]  # the same questions for every k
        if not use:
            continue
        s = {}
        for m in ("right", "answer in what was read", "any evidence document"):
            s[m] = sum(sum(any(y[m] for y in c) for c in itertools.combinations(x, k)) / sum(1 for _ in itertools.combinations(x, k)) for x in use) / len(use)
        s["share of evidence documents"] = sum(sum(len(set().union(*(y["ev"][0] for y in c))) / max(1, len(c[0]["ev"][1])) for c in itertools.combinations(x, k)) / sum(1 for _ in itertools.combinations(x, k)) for x in use) / len(use)
        print(h, f"{k} runs, {len(use)} questions:", "; ".join(f"{a} {b:.1%}" for a, b in s.items()), flush=True)
os._exit(0)
