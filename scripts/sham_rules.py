"""Acceptance rules under no effect (sham edits) and under a planted effect (review rounds 12-13).

A sham edit IS the current harness: its true effect is 0, so every acceptance is a false one (Part 1). A planted edit
raises the success chance of the runs it touches by a known amount (Part 2: how often each rule accepts a real gain of
a given size). No new episodes and no task text: only saved outcomes, through a fitted noise model.

Noise model. Per unit (a task for full runs, a divergence step of a saved run for forks), the success chance p is
drawn from the beta-binomial posterior of that unit's saved outcomes (prior fitted by maximum likelihood over all units
of the data set), then runs are Bernoulli(p). With few saved runs per unit this keeps the between-run spread that a
bootstrap of 2 outcomes would lose (a task seen 0/2 is not certain to fail).
Planted effect on a touched unit: p' = p + gamma * (1 - p) (failures removed in proportion, never above 1). Full runs:
the edit touches a random f-share of the tasks (its footprint), every run of those. Forks: the edit's touched steps are
a random f-share of the N saved runs, untouched runs add 0 (as in b4_fec.estimate). gamma = Delta / (f * E[1 - p]),
E taken under the fitted prior, so the expected overall gain Delta (mean over held-out runs) is the same for every
rule; a (Delta, f) that needs gamma > 1 is not reachable and is reported as such.

Rules (K candidates per round; each candidate is one draw; "K=8" is the chance that at least one of 8 is accepted):
  - val-mean (as in Causal Improvement Graph, arXiv 2610.05039): one run of each candidate on the val tasks; the best
    is accepted when its mean is strictly above the current harness's own run.
  - batch-gate (as in HarnessEvolve, arXiv 2609.00829): on 3 disjoint batches of 40 train+val tasks, gain >= 0 on the
    first and loss <= 2.5 points on the other two (the current harness's runs are its own stored draws).
  - unpaired sign test (a calibrated full-run test): one run each on the val tasks, exact one-sided sign test over the
    tasks where they differ, at 0.1 / K. "_R<r>": r runs per task for each arm, r chosen so that the test costs as much
    as B4 sign's forks (touched steps x 8 partial runs x --remain of a run), in full-run equivalents.
  - B4 FEC (baselines/b4_fec.py, kind=resample): 4 forks of the edit and 1 control resample per touched step;
    delta - z * se > 0 over the N saved runs, z one-sided Bonferroni at 0.1 over the K edits judged.
  - B4 sign (as I-42c): 4 forks and 4 control resamples per touched step paired 1:1, exact one-sided sign test over
    the discordant pairs at 0.1 / K (3 more control resamples per step than FEC).
Also an empirical check of the FEC sham without the model: at each touched step with >= 2 stored control resamples,
the resamples are split at random into two equal halves (edit half, control half).

    python3 scripts/sham_rules.py [--sims 4000]
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
ALPHA = 0.1
FEC_K = 4


# ---------------------------------------------------------------- noise model
def _lbeta(a: float, b: float) -> float:
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def fit_betabin(counts: list[tuple[int, int]]) -> tuple[float, float]:
    """Maximum-likelihood Beta(a, b) prior for (successes, runs) per unit, on a grid of mean and concentration."""
    best, arg = -1e18, (1.0, 1.0)
    for mi in range(1, 100):
        mu = mi / 100
        for pj in range(-20, 41):
            phi = 10 ** (pj / 10)
            a, b = mu * phi, (1 - mu) * phi
            ll = sum(_lbeta(s + a, n - s + b) - _lbeta(a, b) for s, n in counts)
            if ll > best:
                best, arg = ll, (a, b)
    return arg


def draw_p(counts: list[tuple[int, int]], prior: tuple[float, float], rng) -> list[float]:
    a, b = prior
    return [rng.betavariate(a + s, b + n - s) for s, n in counts]


def lift(p: float, g: float) -> float:
    return p + g * (1 - p)


def runs(ps: list[float], rng) -> list[int]:
    return [int(rng.random() < p) for p in ps]


def mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def sign_p(kp: int, km: int) -> float:
    n = kp + km
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) for i in range(kp, n + 1)) / 2 ** n


# ---------------------------------------------------------------- full-run rules
def val_mean(p_cur, p_edit, rng, k):
    cur = mean(runs(p_cur, rng))
    return max(mean(runs(p_edit, rng)) for _ in range(k)) > cur + 1e-12


def batch_gate(p_cur, p_edit, rng, k, batch=40, eps=0.025):
    idx = list(range(len(p_cur)))
    b = min(batch, len(idx) // 3)
    cur = runs(p_cur, rng)
    for _ in range(k):
        cand = runs(p_edit, rng)
        rng.shuffle(idx)
        bs = [idx[i * b:(i + 1) * b] for i in range(3)]
        gain = mean(cand[i] for i in bs[0]) - mean(cur[i] for i in bs[0])
        if gain >= -1e-12 and all(mean(cur[i] for i in s) - mean(cand[i] for i in s) <= eps + 1e-12 for s in bs[1:]):
            return True
    return False


def runs_r(ps, rng, r):
    return [sum(rng.random() < p for _ in range(r)) for p in ps]


def unpaired_sign(p_cur, p_edit, rng, k, r: int = 1):
    """Exact sign test over tasks on the number solved in r runs of each (r = 1: one run each)."""
    cur = runs_r(p_cur, rng, r)
    for _ in range(k):
        cand = runs_r(p_edit, rng, r)
        kp = sum(c > d for c, d in zip(cand, cur))
        km = sum(c < d for c, d in zip(cand, cur))
        if sign_p(kp, km) <= ALPHA / k:
            return True
    return False


# ---------------------------------------------------------------- fork rules (B4 FEC)
def fec_once(q_touch, q_edit, n_runs, rng, m) -> tuple[bool, bool]:
    v, kp, km = [], 0, 0
    for q, qe in zip(q_touch, q_edit):
        forks = [int(rng.random() < qe) for _ in range(FEC_K)]
        ctrls = [int(rng.random() < q) for _ in range(FEC_K)]
        v.append(sum(forks) / FEC_K - ctrls[0])  # FEC (kind=resample): the forks' mean minus one resample
        # sign test on 1:1 fork-control pairs (as I-42c): symmetric under no effect. The FEC difference above is not:
        # 4 forks against 1 resample at a step that mostly succeeds gives - far more often than +.
        kp += sum(f > c for f, c in zip(forks, ctrls))
        km += sum(f < c for f, c in zip(forks, ctrls))
    n = max(n_runs, len(v))
    mu = sum(v) / n
    var = (sum((a - mu) ** 2 for a in v) + (n - len(v)) * mu ** 2) / (n - 1)
    z = NormalDist().inv_cdf(1 - ALPHA / max(1, m))
    return mu - z * math.sqrt(var / n) > 1e-9, sign_p(kp, km) <= ALPHA / max(1, m)


def fec_rules(q_touch, q_edit, n_runs, rng, k) -> tuple[bool, bool]:
    z_any = s_any = False
    for _ in range(k):
        zt, st = fec_once(q_touch, q_edit, n_runs, rng, k)
        z_any, s_any = z_any or zt, s_any or st
    return z_any, s_any


# ---------------------------------------------------------------- data
def h0_counts(path: Path, phases=("train", "val")) -> dict[str, list[tuple[str, int, int]]]:
    """phase -> [(task, successes, runs)] of the saved H0 runs (mixed protocol), one record per (task, roll)."""
    by = collections.defaultdict(list)
    seen = set()
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        if r.get("phase") not in phases or r.get("error"):
            continue
        key = (r["phase"], r["task_id"], r.get("roll", 1))
        if key in seen:
            continue
        seen.add(key)
        by[(r["phase"], r["task_id"])].append(int(bool(r["success"])))
    out = collections.defaultdict(list)
    for (ph, t), xs in by.items():
        out[ph].append((t, sum(xs), len(xs)))
    return out


def load_fec() -> list[dict]:
    """One row per edit FEC judged: its file, round, number judged in that round, and the stored control resamples
    (pooled over designs) at each touched step."""
    ctrl = collections.defaultdict(list)
    touched = collections.defaultdict(set)
    seen = set()
    for f in sorted(glob.glob(str(ROOT / "results" / "**" / "b4*.jsonl"), recursive=True)):
        if "medium_ag2" in f:
            continue
        for line in open(f, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("phase") not in ("fec", "fec_ctrl") or r.get("error") or not r.get("fork_of"):
                continue
            tp = r.get("trajectory_path")
            if tp in seen:
                continue
            seen.add(tp)
            if r["phase"] == "fec_ctrl":
                ctrl[(f, r["fork_of"], r.get("fork_call"))].append(int(bool(r["success"])))
            else:
                touched[(f, r.get("round"), r.get("cand"))].add((r["fork_of"], r.get("fork_call")))
    m_of = collections.Counter((f, rnd) for f, rnd, _ in touched)
    return [{"bench": Path(f).stem.split("_", 1)[1] if "_" in Path(f).stem else "?", "m": m_of[(f, rnd)],
             "pools": [ctrl.get((f, p, c), []) for p, c in sorted(calls, key=str)]}
            for (f, rnd, cand), calls in touched.items()]


def empirical_fec_sham(row, rng, n_runs, k) -> bool:
    """FEC z-rule on a sham made only of stored resamples: each pool split at random into two equal halves."""
    def once(m):
        v = []
        for pool in row["pools"]:
            if len(pool) < 2:
                continue
            xs = pool[:]
            rng.shuffle(xs)
            h = len(xs) // 2
            v.append(mean(xs[:h]) - mean(xs[h:2 * h]))
        n = max(n_runs, len(v))
        mu = sum(v) / n
        var = (sum((a - mu) ** 2 for a in v) + (n - len(v)) * mu ** 2) / (n - 1)
        return mu - NormalDist().inv_cdf(1 - ALPHA / m) * math.sqrt(var / n) > 1e-9
    return any(once(k) for _ in range(k))


# ---------------------------------------------------------------- main
def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sims", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n-runs", type=int, default=180, help="saved held-out runs per FEC round (30 tasks x 6)")
    ap.add_argument("--bench", default="appworld", help="benchmark whose FEC steps feed the fork model")
    ap.add_argument("--remain", type=float, default=0.5, help="share of a run left after the divergence step (cost)")
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    out = {"model": {}, "sham": {}, "planted": {}, "empirical_fec_sham": {}}

    hc = h0_counts(ROOT / "results" / "mixed" / "h0_mixed.jsonl")
    val = [(s, n) for _, s, n in hc["val"]]
    pool = val + [(s, n) for _, s, n in hc["train"]]
    prior_t = fit_betabin(pool)
    rows = [r for r in load_fec() if r["bench"] == a.bench]
    steps = [(sum(p), len(p)) for r in rows for p in r["pools"] if p]
    prior_s = fit_betabin(steps) if steps else (1.0, 1.0)
    out["model"] = {"tasks_val": len(val), "tasks_pool": len(pool), "task_prior": [round(x, 3) for x in prior_t],
                    "fork_bench": a.bench, "fork_steps": len(steps), "step_prior": [round(x, 3) for x in prior_s],
                    "n_runs": a.n_runs}

    def fail_share(counts, prior):
        a0, b0 = prior
        return mean((b0 + n - s) / (a0 + b0 + n) for s, n in counts)

    def touch(ps, f, g):
        hit = set(rng.sample(range(len(ps)), max(1, round(f * len(ps)))))
        return [lift(p, g) if i in hit else p for i, p in enumerate(ps)]

    def matched_r(f):
        """Runs per val task for each arm of the unpaired sign test so that it costs as much as B4 sign's forks:
        f * N touched steps x 8 partial runs (4 forks, 4 controls) x the remaining share of a run after the step."""
        return max(1, round(f * a.n_runs * 2 * FEC_K * a.remain / (2 * len(val))))

    def full_rules(delta, f, k):
        rm = matched_r(f)
        gv, gp = delta / (f * fail_share(val, prior_t)), delta / (f * fail_share(pool, prior_t))
        if gv > 1 or gp > 1:
            return None
        acc = collections.Counter()
        for _ in range(a.sims):
            pv, pp = draw_p(val, prior_t, rng), draw_p(pool, prior_t, rng)
            ev = touch(pv, f, gv)
            acc["val_mean"] += val_mean(pv, ev, rng, k)
            acc["unpaired_sign"] += unpaired_sign(pv, ev, rng, k)
            acc[f"unpaired_sign_R{rm}"] += unpaired_sign(pv, ev, rng, k, rm)
            acc["batch_gate"] += batch_gate(pp, touch(pp, f, gp), rng, k)
        return {r: round(c / a.sims, 3) for r, c in acc.items()}

    def fork_rules(delta, f, k):
        n_t = max(1, round(f * a.n_runs))
        g = delta / (f * fail_share(steps, prior_s))
        if g > 1:
            return None
        acc = collections.Counter()
        for _ in range(a.sims):
            q = draw_p([steps[rng.randrange(len(steps))] for _ in range(n_t)], prior_s, rng)
            zt, st = fec_rules(q, [lift(x, g) for x in q], a.n_runs, rng, k)
            acc["b4_fec_z"] += zt
            acc["b4_sign"] += st
        return {r: round(c / a.sims, 3) for r, c in acc.items()}

    for k in (1, 8):
        for f in (0.15, 0.3, 1.0):
            out["sham"][f"K{k}_f{f}"] = {**full_rules(0.0, f, k), **(fork_rules(0.0, f, k) if steps else {})}
    for f in (0.15, 0.3, 1.0):
        for delta in (0.02, 0.05, 0.1):
            fr, kr = full_rules(delta, f, 1), fork_rules(delta, f, 1) if steps else {}
            out["planted"][f"K1_f{f}_delta{delta}"] = {**(fr or {"full_runs": "gain not reachable"}),
                                                       **(kr or {"forks": "gain not reachable"})}
    for k in (1, 8):
        fa = [sum(empirical_fec_sham(r, rng, a.n_runs, k) for _ in range(a.sims)) / a.sims
              for r in rows if sum(len(p) >= 2 for p in r["pools"])]
        out["empirical_fec_sham"][f"K{k}"] = {"edits": len(fa), "mean": round(mean(fa), 3),
                                              "max": round(max(fa), 3) if fa else None}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
