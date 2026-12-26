"""I-65 (Gemini round 43): two zero-call checks on saved multi-roll val runs, before any pool + chooser experiment.

1. ICC_spec: share of per-task variation between harness versions that is real (task x version interaction) rather
   than roll-to-roll noise. sigma2_int from the cross-roll product of interaction residuals (roll 1 vs roll 2 of the
   same cell); sigma2_roll from the within-cell variance of rolls. Also on differences to the reference arm.
2. Coverage ceiling: D_cov(v) = pass@2(ref, v) - pass@2(ref, ref) on solved (0/1). It is the most any chooser over
   {ref, v} at 2x compute can gain over "ref run twice + the same chooser". Task-bootstrap 90% interval.

Uses the loader of scripts/i42_oracle.py (same arguments) plus --ref SUBSTRING (reference arm, usually the frozen F).
Task ids are never printed.
"""
import sys, random, itertools, statistics as st
REF = sys.argv[sys.argv.index("--ref") + 1] if "--ref" in sys.argv else None
if REF:
    i = sys.argv.index("--ref"); del sys.argv[i:i + 2]
exec(open(__import__("pathlib").Path(__file__).with_name("i42_oracle.py")).read().split("tasks = sorted(val_tasks)")[0])
tasks = sorted(val_tasks)
arms = [a for a in runs if all(len(runs[a][t]) >= 2 for t in tasks)]
ref = next((a for a in arms if REF and REF in a), None)
if ref is None:
    sys.exit(f"reference arm not found among {len(arms)} arms")
solved = {a: {t: [float(x[2]) for x in sorted(runs[a][t])[:2]] for t in tasks} for a in arms}


def icc(Y):  # Y[a][t] = [roll1, roll2]
    A = {a: {t: Y[a][t][0] for t in tasks} for a in Y}
    B = {a: {t: Y[a][t][1] for t in tasks} for a in Y}

    def resid(M):
        am = {a: st.mean(M[a].values()) for a in M}
        tm = {t: st.mean(M[a][t] for a in M) for t in tasks}
        g = st.mean(am.values())
        return {(a, t): M[a][t] - am[a] - tm[t] + g for a in M for t in tasks}
    ra, rb = resid(A), resid(B)
    s_int = st.mean(ra[k] * rb[k] for k in ra)
    s_roll = st.mean((Y[a][t][0] - Y[a][t][1]) ** 2 / 2 for a in Y for t in tasks)
    return s_int, s_roll, max(s_int, 0) / (max(s_int, 0) + s_roll) if s_roll else 0.0


s_int, s_roll, r = icc(solved)
print(f"tasks={len(tasks)} arms={len(arms)} ref={ref[-40:]}")
print(f"ICC_spec (solved): sigma2_int={s_int:+.4f} sigma2_roll={s_roll:.4f} ICC={r:.3f}")
others = [a for a in arms if a != ref]
diff = {a: {t: [solved[a][t][k] - solved[ref][t][k] for k in (0, 1)] for t in tasks} for a in others}
s_int, s_roll, r = icc(diff)
print(f"ICC_spec (difference to ref): sigma2_int={s_int:+.4f} sigma2_roll={s_roll:.4f} ICC={r:.3f}")


def p2(a, b, t):  # unbiased P(a or b solves) from saved rolls; same arm: the one pair of distinct rolls
    if a == b:
        return max(solved[a][t])
    return st.mean(max(x, y) for x, y in itertools.product(solved[a][t], solved[b][t]))


rng = random.Random(0)
base = {t: p2(ref, ref, t) for t in tasks}
print(f"pass@1(ref)={st.mean(st.mean(solved[ref][t]) for t in tasks):.3f}  pass@2(ref,ref)={st.mean(base.values()):.3f}")
for a in sorted(others, key=lambda a: -st.mean(p2(ref, a, t) for t in tasks)):
    d = {t: p2(ref, a, t) - base[t] for t in tasks}
    m = st.mean(d.values())
    bs = sorted(st.mean(d[rng.choice(tasks)] for _ in tasks) for _ in range(2000))
    up = sum(v > 0 for v in d.values()); dn = sum(v < 0 for v in d.values())
    print(f"  {a[-44:]:44s} pass@1={st.mean(st.mean(solved[a][t]) for t in tasks):.3f} "
          f"D_cov={m:+.3f} [{bs[100]:+.3f},{bs[1899]:+.3f}] tasks up/down={up}/{dn}")
