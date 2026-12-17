"""Is there a real task x version interaction (some versions suit some tasks), beyond roll-to-roll noise?
Split-half reliability: interaction residuals from one roll vs another roll of the same (version, task) cell.
cov>0 (and permutation p small) = real per-task specialisation; its size bounds what any per-task chooser can gain."""
import sys, random, statistics as st
sys.argv = [sys.argv[0]] + sys.argv[1:]
exec(open(__import__("pathlib").Path(__file__).with_name("i42_oracle.py")).read().split("tasks = sorted(val_tasks)")[0])
tasks = sorted(val_tasks)
arms = [a for a in runs if all(len(runs[a][t]) >= 2 for t in tasks)]
rng = random.Random(1)

def resid(M):  # M[a][t] -> interaction residual (remove arm and task means)
    am = {a: st.mean(M[a].values()) for a in M}
    tm = {t: st.mean(M[a][t] for a in M) for t in tasks}
    g = st.mean(am.values())
    return {(a, t): M[a][t] - am[a] - tm[t] + g for a in M for t in tasks}

covs, nulls = [], []
for rep in range(200):
    A, B = {}, {}
    for a in arms:
        A[a], B[a] = {}, {}
        for t in tasks:
            rs = list(runs[a][t]); rng.shuffle(rs)
            A[a][t], B[a][t] = rs[0][1], st.mean(x[1] for x in rs[1:])
    ra, rb = resid(A), resid(B)
    keys = list(ra)
    covs.append(st.mean(ra[k] * rb[k] for k in keys))
    # null: shuffle B's values among arms within each task (keeps task effects, breaks which arm got which)
    Bn = {a: {} for a in arms}
    for t in tasks:
        vals = [B[a][t] for a in arms]; rng.shuffle(vals)
        for a, v in zip(arms, vals): Bn[a][t] = v
    rn = resid(Bn)
    nulls.append(st.mean(ra[k] * rn[k] for k in keys))
c = st.mean(covs); p = sum(n >= c for n in nulls) / len(nulls)
sd = max(c, 0) ** 0.5
print(f"arms={len(arms)} tasks={len(tasks)}  reliable interaction cov={c:+.4f} (sd of true per-task advantage ~{sd:.3f})  null mean={st.mean(nulls):+.4f}  p~{p:.3f}")
