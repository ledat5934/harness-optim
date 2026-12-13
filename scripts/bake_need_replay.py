"""Offline replay (collab A-0084): the bake-off adoption margin of b4B8 with fixed_ref True / False, PERM on / off.
Paths are those of B's TB2 run (an analysis, not a pipeline step). Counts only.
"""
import json, os, sys
os.environ.update(B4_NULLCAL="1", B4_NULLCAL_PERM="1", B4_NULLCAL_POOL="1")
sys.path.insert(0, ".")
from baselines import b4_nullcal as NC
from baselines import b4_v8 as X
recs = []
for f in ["results/tb2mid_luna6lowB/b4B8_terminal_bench2.jsonl", "results/tb2mid_luna6lowB/h0_terminal_bench2.jsonl"]:
    for l in open(f):
        try: recs.append(json.loads(l))
        except ValueError: pass
tag = lambda r: r.get("run_tag", "").split("terminal_bench2_")[-1]
win = [r for r in recs if tag(r) in ("bake_lessons955849_on_7afc5eef_bake0", "bake_lessons955849_on_7afc5eef_bake1")]
les = [r for r in recs if tag(r) in ("bake_lessons0432bd_on_7afc5eef_bake0", "bake_lessons0432bd_on_7afc5eef_bake1")]
tasks = {r["task_id"] for r in win}
h0 = lambda tags: [r for r in recs if tag(r) in tags and str(r.get("root", "")).rstrip("/").endswith("h0") and r["task_id"] in tasks]
curv = h0(("val_r1", "val_r2", "train_r1", "train_r2"))
pool = h0(("val_r3", "val_r4"))
print("curv", len(curv), "pool", len(pool), "arms", len(win) + len(les), "inc score", round(X.mean_score(curv), 4),
      "winner", round(X.mean_score(win), 4), "margin", round(X.mean_score(win) - X.mean_score(curv), 4))
for k in (2, 3):
    for fixed in (True, False):
        for perm in (True, False):
            NC.PERM = perm
            need = NC.threshold(curv, k, 2, halving=False, fixed_ref=fixed, extra=pool, arms=win + les)
            print(f"K={k} fixed_ref={fixed!s:5} perm={perm!s:5} need={need:.4f}")
