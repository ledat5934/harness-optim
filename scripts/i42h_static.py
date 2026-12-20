"""I-42h: route versions by step-0 static task features with a depth-1 rule (Gemini round 38, Q4.1). No model calls.

Reads scripts/i42_runs.py records (versions x tasks x 2 rolls). Features come from the task instruction only: length in
characters and words, digit count, sentence count, comma count, question marks. A rule is (feature, threshold, version
below, version above); it is fit on the training folds (all features, thresholds at quantiles 0.2..0.8, all version pairs)
and scored on the held-out tasks against the single best version picked on the same training folds. 5-fold by task,
repeated over 200 random fold splits. Prints aggregates only.
Usage: python3 scripts/i42h_static.py results/medium_luna6low/i42_appworld.jsonl
"""
import json, re, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines.b4_branch import load_events

S = defaultdict(lambda: defaultdict(list)); traj = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r.get("error"): continue
    S[r["version"]][r["task_id"]].append(float(bool(r["success"])))
    traj.setdefault(r["task_id"], r["trajectory_path"])
vers = sorted(S); tasks = sorted(set.intersection(*[set(S[v]) for v in vers]))
Y = np.array([[np.mean(S[v][t]) for v in vers] for t in tasks])

def feats(t):
    ins = next((e.get("instruction", "") for e in load_events(traj[t]) if e.get("type") == "task" or "instruction" in e), "")
    return [len(ins), len(ins.split()), len(re.findall(r"\d", ins)), len(re.findall(r"[.!?](\s|$)", ins)), ins.count(","), ins.count("?")]
X = np.array([feats(t) for t in tasks], float)
print(f"versions={len(vers)} tasks={len(tasks)} features={X.shape[1]} nonconstant={int((X.std(0) > 0).sum())}")

def fit(idx):
    best = (Y[idx].mean(0).max(), None)
    for f in range(X.shape[1]):
        for q in np.unique(np.quantile(X[idx, f], np.linspace(.2, .8, 7))):
            lo, hi = idx[X[idx, f] <= q], idx[X[idx, f] > q]
            if len(lo) < 3 or len(hi) < 3: continue
            s = (Y[lo].mean(0).max() * len(lo) + Y[hi].mean(0).max() * len(hi)) / len(idx)
            if s > best[0] + 1e-9: best = (s, (f, q, Y[lo].mean(0).argmax(), Y[hi].mean(0).argmax()))
    return best[1], Y[idx].mean(0).argmax()

rng = np.random.default_rng(0); gains = []; insample = []
for rep in range(200):
    folds = np.array_split(rng.permutation(len(tasks)), 5); g = 0.0
    for k in range(5):
        te = folds[k]; tr = np.concatenate([folds[j] for j in range(5) if j != k])
        rule, single = fit(tr)
        pred = [single] * len(te) if rule is None else [rule[2] if X[t, rule[0]] <= rule[1] else rule[3] for t in te]
        g += sum(Y[t, p] - Y[t, single] for t, p in zip(te, pred))
    gains.append(g / len(tasks))
rule, single = fit(np.arange(len(tasks)))
ins = 0 if rule is None else np.mean([Y[t, rule[2] if X[t, rule[0]] <= rule[1] else rule[3]] - Y[t, single] for t in range(len(tasks))])
gains = np.array(gains)
print(f"in-sample gain of best rule {ins:+.3f}; out-of-fold gain mean {gains.mean():+.3f} "
      f"[{np.percentile(gains, 2.5):+.3f}, {np.percentile(gains, 97.5):+.3f}] over 200 fold splits")
