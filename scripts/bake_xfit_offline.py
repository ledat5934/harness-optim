"""Offline (b4B8, collab B-0094): the bake-off choice and gain, naive vs 2-fold cross-fitted, and the paired SEs of
the held-out comparisons (fresh vs saved runs). Counts only. Paths are those of B's TB2 run (an analysis, not a pipeline
step).
"""
import json, random, sys, collections
sys.path.insert(0, ".")
from baselines import b4_v8 as X
recs = []
for f in ["results/tb2mid_luna6lowB/b4B8_terminal_bench2.jsonl", "results/tb2mid_luna6lowB/h0_terminal_bench2.jsonl"]:
    for l in open(f):
        try: recs.append(json.loads(l))
        except ValueError: pass
arms = {"lessons0432bd": "bake_lessons0432bd_on_7afc5eef_bake", "lessons3d9c5d": "bake_lessons3d9c5d_on_7afc5eef_bake",
        "lessons955849": "bake_lessons955849_on_7afc5eef_bake"}
def tab(pred):
    d = collections.defaultdict(list)
    for r in recs:
        if pred(r) and not r.get("error"):
            d[r["task_id"]].append((X.score_rec(r), float(bool(r.get("success")))))
    return d
T = {a: tab(lambda r, p=p: any(r.get("run_tag", "").endswith(f"{p}{k}") for k in (0, 1))) for a, p in arms.items()}
tasks = sorted(T["lessons955849"])
H = tab(lambda r: r.get("run_tag", "").split("terminal_bench2_")[-1] in ("val_r1", "val_r2", "train_r1", "train_r2")
        and str(r.get("root", "")).rstrip("/").endswith("h0") and r["task_id"] in tasks)
T["H0"] = H
F = {"fresh": tab(lambda r: r.get("run_tag", "").endswith(("bake0_fresh", "bake1_fresh"))),
     "without": tab(lambda r: "prune_context_mgmts_on_01533424_23b423_bake" in r.get("run_tag", ""))}
def m(d, ts, i=0):
    v = [x[i] for t in ts for x in d.get(t, [])]
    return sum(v) / len(v) if v else float("nan")
print("tasks", len(tasks), {a: sum(len(T[a][t]) for t in tasks) for a in T})
for a in T: print(f"{a:14} score {m(T[a], tasks):.3f} solve {m(T[a], tasks, 1):.3f}")
for a in F: print(f"{a:14} score {m(F[a], tasks):.3f} solve {m(F[a], tasks, 1):.3f}")
# 2-fold cross-fit: choose on one half (an arm must beat H0 there, else H0), measure chosen - H0 on the other half
rng = random.Random(0); gains = []; picks = collections.Counter()
for _ in range(2000):
    ts = tasks[:]; rng.shuffle(ts); A, B = ts[:len(ts)//2], ts[len(ts)//2:]
    for S, E in ((A, B), (B, A)):
        best = max(arms, key=lambda a: m(T[a], S))
        ch = best if m(T[best], S) > m(T["H0"], S) else "H0"
        picks[ch] += 1
        gains.append(m(T[ch], E) - m(T["H0"], E))
g = sorted(gains); n = len(g)
print("naive gain of the winner:", round(max(m(T[a], tasks) for a in arms) - m(T["H0"], tasks), 3))
print("cross-fit gain: mean", round(sum(g)/n, 3), "median", round(g[n//2], 3), "P(gain>0)", round(sum(x > 0 for x in g)/n, 2))
print("picks", dict(picks))
print("fresh - without (the prune's own comparison):", round(m(F["fresh"], tasks) - m(F["without"], tasks), 3))
import statistics as st
def tmean(d, t, i=0):
    v = [x[i] for x in d.get(t, [])]; return sum(v)/len(v) if v else None
def paired(a, b, name):
    ds = [tmean(a, t) - tmean(b, t) for t in tasks if tmean(a, t) is not None and tmean(b, t) is not None]
    mu = sum(ds)/len(ds); se = st.stdev(ds)/len(ds)**0.5
    print(f"{name:34} diff {mu:+.3f}  SE {se:.3f}  z {mu/se:+.2f}  n_tasks {len(ds)}")
paired(T["lessons955849"], T["H0"], "bake winner - H0 old rolls")
paired(F["fresh"], F["without"], "fresh winner - fresh without")
paired(F["without"], T["H0"], "fresh without - H0 old (drift?)")
paired(F["fresh"], T["lessons955849"], "fresh winner - bake winner")
V = tab(lambda r: r.get("run_tag", "").split("terminal_bench2_")[-1] in ("val_r3", "val_r4") and str(r.get("root","")).rstrip("/").endswith("h0"))
V12 = tab(lambda r: r.get("run_tag", "").split("terminal_bench2_")[-1] in ("val_r1", "val_r2") and str(r.get("root","")).rstrip("/").endswith("h0"))
vt = sorted(V)
d = [tmean(V, t) - tmean(V12, t) for t in vt]; print("H0 val r3-4 minus r1-2 (10 tasks):", round(sum(d)/len(d), 3), "SE", round(st.stdev(d)/len(d)**0.5, 3))
