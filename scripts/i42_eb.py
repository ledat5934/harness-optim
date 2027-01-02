"""I-42f: how much real per-task heterogeneity is there, and does an empirical-Bayes router beat one best version?

Reads records written by scripts/i42_runs.py (versions x tasks x 2 rolls, train split only). No model calls.
1. For each version v vs the reference, tau2 = cov over tasks of the roll-1 and roll-2 differences (an unbiased estimate of
   the variance of the true per-task effect); share = tau2 / var(d).
2. Router: per task, posterior effect = mu_v + k_v * (observed d_vt - mu_v), k_v = tau2 / (tau2 + noise), with tau2 fitted on
   one half of the tasks (both rolls) and applied to the other half (learn roll -> eval roll). Switch from the best single
   version F only when some posterior effect > 0. Reports router minus F over random task splits.
Task ids are never printed.

usage: i42_eb.py RESULTS.jsonl [--metric success|graded]
"""
import json, sys, random, collections, statistics as st

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

F_IN = sys.argv[1]
METRIC = sys.argv[sys.argv.index("--metric") + 1] if "--metric" in sys.argv else "success"
if METRIC == "graded":
    from baselines.b4_v8 import score_rec

S = collections.defaultdict(dict)
for l in open(F_IN):
    r = json.loads(l)
    if r.get("method") != "i42" or r.get("split") != "train" or r.get("error"):
        continue
    y = score_rec(r) if METRIC == "graded" else float(bool(r.get("success")))
    S[(r["version"], int(r["roll"]))][r["task_id"]] = y
vers = sorted({v for v, _ in S})
tasks = sorted(set.intersection(*[set(S[(v, k)]) for v in vers for k in (1, 2)]))


def cov(a, b):
    ma, mb = st.mean(a), st.mean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (len(a) - 1)


ref = "default" if "default" in vers else vers[0]
print(f"metric={METRIC} versions={len(vers)} tasks={len(tasks)} reference={ref}")
for v in vers:
    if v == ref:
        continue
    d1 = [S[(v, 1)][t] - S[(ref, 1)][t] for t in tasks]
    d2 = [S[(v, 2)][t] - S[(ref, 2)][t] for t in tasks]
    tau2, s2 = cov(d1, d2), (st.variance(d1) + st.variance(d2)) / 2
    print(f"  {v:14s} mean d {st.mean(d1 + d2):+.3f}  var(d) {s2:.4f}  tau2 {tau2:+.4f}  share {tau2 / s2 if s2 else 0:+.2f}")

rng, res = random.Random(0), []
for _ in range(400):
    T = tasks[:]
    rng.shuffle(T)
    A, B = T[: len(T) // 2], T[len(T) // 2:]
    for learn, ev in ((1, 2), (2, 1)):
        F = max(vers, key=lambda v: sum(S[(v, learn)][t] for t in tasks))
        coef = {}
        for v in vers:
            if v == F:
                continue
            d1 = [S[(v, 1)][t] - S[(F, 1)][t] for t in A]
            d2 = [S[(v, 2)][t] - S[(F, 2)][t] for t in A]
            tau2 = max(0.0, cov(d1, d2))
            noise = max(1e-6, (st.variance(d1) + st.variance(d2)) / 2 - tau2)
            mu = st.mean([S[(v, learn)][t] - S[(F, learn)][t] for t in tasks])
            coef[v] = (mu, tau2 / (tau2 + noise))
        tot = totF = 0.0
        for t in B:
            best, bv = F, 0.0
            for v, (mu, k) in coef.items():
                post = mu + k * ((S[(v, learn)][t] - S[(F, learn)][t]) - mu)
                if post > bv:
                    bv, best = post, v
            tot += S[(best, ev)][t]
            totF += S[(F, ev)][t]
        res.append((tot - totF) / len(B))
res.sort()
print(f"EB router minus best single: mean {st.mean(res):+.3f}  2.5-97.5% over splits [{res[int(.025 * len(res))]:+.3f}, "
      f"{res[int(.975 * len(res))]:+.3f}]")
