"""I-66 PAIRWISE-WHEN, zero-call upper bound (Gemini round 47).

A pool of two variants {A, B} of one slot, chosen per state by a step-level precondition `when`
(A if `when` holds at the state, else B). The pipeline's `when` is an expression over STEP_FEATURES (one or two clauses
under Gemini's rule). Instead of asking the proposer, this script searches that whole class exhaustively on the train
folds (every one-clause threshold, and two-clause and/or of the best ones), so its out-of-fold gain bounds what a
proposer restricted to the class can reach, up to luck.

Data: saved FEC forks (phase "fec", forks k0 and k1) of A and B at the same saved val run; state features = the step
row of that run at the earlier of the two fork calls. Cross-fit: 5 folds by TASK x 50 repeats; gain on the held-out
tasks = y(chosen variant) - y(variant better on the train folds), weighted equally by task.
Ids and task text are never printed.

usage: i66_pairwise_when.py RESULTS.jsonl BENCH A B
"""
import json, sys, random, collections, statistics as st, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import b4_comp as C

RES, BENCH, A, B_ = sys.argv[1:5]
Y = collections.defaultdict(lambda: collections.defaultdict(dict))
at, task = {}, {}
for l in open(RES):
    try:
        r = json.loads(l)
    except Exception:
        continue
    if r.get("phase") != "fec" or r.get("error") or r.get("cand") not in (A, B_):
        continue
    s = r["fork_of"]
    Y[s][r["cand"]][int(r.get("k", 0))] = float(bool(r.get("success")))
    fc = r.get("fork_call")
    if isinstance(fc, int):
        at[s] = min(at.get(s, fc), fc)
    task[s] = r["task_id"]
states = [s for s in Y if all(len(Y[s][c]) == 2 for c in (A, B_)) and s in at and Path(s).exists()]
fin = C.B.resolve_finish(BENCH, [{"trajectory_path": s, "success": None} for s in states])
X, ya, yb, tk = [], [], [], []
for s in states:
    rows = C.step_rows(s, fin)
    if not rows:
        continue
    i = max(0, min(len(rows), at[s]) - 1)
    X.append({k: float(rows[i].get(k, 0) or 0) for k in C.STEP_FEATURES})
    ya.append(st.mean(Y[s][A].values())); yb.append(st.mean(Y[s][B_].values())); tk.append(task[s])
n = len(X)
tasks = sorted(set(tk))
print(f"states={n} tasks={len(tasks)} mean {A}={st.mean(ya):.3f} {B_}={st.mean(yb):.3f}")

# atoms: feature op threshold, as boolean vectors
atoms = {}
for f in C.STEP_FEATURES:
    vals = sorted({x[f] for x in X})
    if len(vals) < 2:
        continue
    cuts = vals if len(vals) <= 12 else [vals[int(len(vals) * q / 12)] for q in range(1, 12)]
    for t in cuts:
        atoms[f"{f} >= {t:g}"] = [x[f] >= t for x in X]
        atoms[f"{f} <= {t:g}"] = [x[f] <= t for x in X]
print(f"one-clause expressions: {len(atoms)}")


def score(mask, idx):  # task-weighted mean of y(A if mask else B) over idx
    per = collections.defaultdict(list)
    for i in idx:
        per[tk[i]].append(ya[i] if mask[i] else yb[i])
    return st.mean(st.mean(v) for v in per.values())


ALL_A, ALL_B = [True] * n, [False] * n
rng = random.Random(0)
gains, picks = [], collections.Counter()
for rep in range(50):
    order = tasks[:]; rng.shuffle(order)
    folds = [set(order[k::5]) for k in range(5)]
    for hold in folds:
        tr = [i for i in range(n) if tk[i] not in hold]
        te = [i for i in range(n) if tk[i] in hold]
        if not te:
            continue
        base_mask = ALL_A if score(ALL_A, tr) >= score(ALL_B, tr) else ALL_B
        one = sorted(atoms, key=lambda e: -score(atoms[e], tr))[:25]
        cand = {e: atoms[e] for e in one}
        for e1, e2 in itertools.combinations(one, 2):
            cand[f"({e1}) and ({e2})"] = [a and b for a, b in zip(atoms[e1], atoms[e2])]
            cand[f"({e1}) or ({e2})"] = [a or b for a, b in zip(atoms[e1], atoms[e2])]
        best = max(cand, key=lambda e: score(cand[e], tr))
        if score(cand[best], tr) <= score(base_mask, tr):
            best, m = "(best single)", base_mask
        else:
            m = cand[best]
        picks[best.split(" ")[0].strip("(")] += 1
        per = collections.defaultdict(list)
        for i in te:
            per[tk[i]].append((ya[i] if m[i] else yb[i]) - (ya[i] if base_mask[i] else yb[i]))
        gains.append({t: st.mean(v) for t, v in per.items()})
# pool held-out task gains per repeat (each task once per repeat)
reps = [dict() for _ in range(50)]
for j, g in enumerate(gains):
    reps[j // 5].update(g)
G = [st.mean(r.values()) for r in reps if r]
tg = collections.defaultdict(list)
for r in reps:
    for t, v in r.items():
        tg[t].append(v)
tmean = {t: st.mean(v) for t, v in tg.items()}
bs = sorted(st.mean(tmean[rng.choice(tasks)] for _ in tasks) for _ in range(4000))
print(f"OOF gain over the better single variant (task-weighted): {st.mean(G):+.4f}  "
      f"repeat range [{min(G):+.4f}, {max(G):+.4f}]  95% task bootstrap [{bs[100]:+.4f}, {bs[3899]:+.4f}]")
print("first feature of the chosen expression (counts over folds):", dict(picks.most_common(6)))

# Gemini round 48: close the class with regularised and non-linear learners (same features + simple ratios)
if "--ml" in sys.argv:
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    keys = list(C.STEP_FEATURES)
    M = np.array([[x[k] for k in keys] + [x["errors_so_far"] / max(x["step"], 1), x["new_so_far"] / max(x["step"], 1)]
                  for x in X])
    names = keys + ["errors_per_step", "new_per_step"]
    lab = np.array([1 if a > b else (0 if a < b else -1) for a, b in zip(ya, yb)])
    ya_, yb_ = np.array(ya), np.array(yb)
    res = collections.defaultdict(list); aucs = collections.defaultdict(list)
    for rep in range(20):
        order = tasks[:]; rng.shuffle(order)
        for k in range(5):
            hold = set(order[k::5])
            tr = np.array([t not in hold for t in tk]); te = ~tr
            trl = tr & (lab >= 0)
            if len(set(lab[trl])) < 2:
                continue
            base_a = ya_[tr].mean() >= yb_[tr].mean()
            tel = te & (lab >= 0)
            for j, nm in enumerate(names):  # single-feature OOF AUC, direction chosen on train
                if len(set(lab[tel])) == 2:
                    d = 1 if roc_auc_score(lab[trl], M[trl, j]) >= 0.5 else -1
                    aucs[nm].append(roc_auc_score(lab[tel], d * M[tel, j]))
            mu, sd = M[tr].mean(0), M[tr].std(0) + 1e-9
            for nm, mdl in (("L1 logistic", LogisticRegression(l1_ratio=1.0, C=0.1, solver="saga", max_iter=5000)),
                            ("GBDT depth 2", GradientBoostingClassifier(max_depth=2, n_estimators=50,
                                                                        min_samples_leaf=10, random_state=rep))):
                mdl.fit((M[trl] - mu) / sd, lab[trl])
                pa = mdl.predict_proba((M[te] - mu) / sd)[:, 1] > 0.5
                ch = np.where(pa, ya_[te], yb_[te]); bs_ = ya_[te] if base_a else yb_[te]
                per = collections.defaultdict(list)
                for t, g in zip(np.array(tk)[te], ch - bs_):
                    per[t].append(g)
                res[nm].append(np.mean([np.mean(v) for v in per.values()]))
    top = sorted(((np.mean(v), nm) for nm, v in aucs.items()), reverse=True)[:5]
    print("single-feature OOF AUC (top 5):", ", ".join(f"{nm} {a:.3f}" for a, nm in top),
          f"| features with AUC >= 0.65: {sum(a >= 0.65 for a, _ in top)}")
    for nm, v in res.items():
        print(f"{nm}: OOF gain over the better single variant {np.mean(v):+.4f} (fold range {min(v):+.3f}..{max(v):+.3f})")
