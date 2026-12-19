"""Acceptance rules on one population (review round 14): every rule judged on the same benchmark's val tasks and the
same saved runs of the current harness that B4's FEC forked from, with each real edit's own footprint and measured
cost.

For each edit FEC judged on the benchmark (saved FEC records, b4*_<bench>.jsonl):
  - population: the saved val runs FEC forked from in that round (their task and outcome are on every fork record);
    per task, a success chance drawn from the beta-binomial posterior of its saved outcomes (prior fitted over all
    (round, task) units); per touched step, a continuation chance drawn from the posterior of the control resamples
    stored there (prior fitted over all steps).
  - footprint: the saved runs the edit touched (share t_i of task i's runs; f = touched / saved runs).
  - cost (full-run equivalents): measured live share of a fork = (tokens - tokens replayed) / tokens, averaged over
    the edit's forks; paired rules cost touched x (forks + controls) x that share; full-run rules cost one run per
    val task per candidate run (the current harness's runs are the stored ones).
  - planted gain Delta (mean over the val runs): full runs, task i's chance p_i -> p_i + t_i * g * (1 - p_i); forks,
    each touched step's chance q -> q + h * (1 - q); g and h set so that the expected overall gain is Delta in both.
Rules (K candidates per round, Bonferroni 0.1 / K where calibrated):
  - val_mean: best of K one-run means strictly above the current harness's run (as Causal Improvement Graph);
  - batch_gate: 3 disjoint batches (40 tasks, or a third of the val tasks if fewer): gain >= 0 on the first, loss
    <= 2.5 points on the others (as HarnessEvolve);
  - unpaired_sign_R: exact sign test over tasks on solved counts in R runs per arm, R = the paired rule's cost / val
    tasks (at least 1);
  - fec_z: B4's FEC now (4 forks vs 1 control resample per touched step, z-test);
  - pair_sign: 4 forks + 4 controls per step paired 1:1, exact sign test over discordant pairs;
  - step_flip: 4 forks + 4 controls per step, statistic sum over steps of (mean forks - mean controls), one-sided
    sign-flip test over steps (2000 random flips; exact in distribution under no effect, uses magnitudes, does not
    depend on how forks and controls are paired).
  - alloc_sign_half (I-50): half of pair_sign's pairs; 1 + 1 at every touched step, the rest where outcomes vary
    (alloc_once), exact sign test on all pairs; alloc_flip_half: the same forks, sign-flip test over steps on the
    per-step mean difference (each step weighs the same).
  - strat_hyper (review round 16): the same 4 + 4 forks, exact stratified conditional test (exact Cochran-Mantel-
    Haenszel): at each step, edit successes given the step's total follow a hypergeometric law under no effect; the
    sum over steps is tested against the convolution of those laws. Exact, does not depend on pairing order.
  - hyper_breadth: strat_hyper and (touched tasks the edit wins - tasks it loses) >= 2 (the round-16 proposal).
  - task_flip / task_t: the val task is the unit (sign-flip over touched tasks of the summed difference; one-sided t-test
    over all val tasks, untouched tasks 0), so a gain that holds on a few val tasks only does not count as general.
  - hyper_and_task_t / hyper_and_task_flip: accept only if both tests accept (intersection-union).
Extra scenario het_harm: a harmful edit (net -2 points) that helps steps that mostly fail and hurts steps that mostly
succeed; every acceptance there is a false one.
Extra scenario het_zero (review round 16, pseudoreplication): each val task gets a random sign, the same for all its runs
and steps, and the edit moves its chance up or down by c * min(x, 1 - x). Over new tasks the edit changes nothing on
average, so every acceptance is a false one; run with 4 and 8 forks per side.

    python3 scripts/sham_same_pop.py [--bench appworld] [--sims 1000] [--alloc]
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

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.sham_rules import (ALPHA, batch_gate, fit_betabin, lift, mean, sign_p,  # noqa: E402
                                unpaired_sign, val_mean)

K_F = 4  # forks and controls per touched step
FLIPS = 2000
HET_C = (0.5, 1.0)  # size of the zero-mean task-level effect (share of min(x, 1 - x))


def load(bench: str) -> list[dict]:
    """One row per FEC-judged edit: its round's saved runs per task, its touched runs and steps, the control pool at each
    touched step, and its forks' measured live share."""
    saved = collections.defaultdict(dict)   # file -> saved run -> (task, solved)
    ctrl = collections.defaultdict(list)    # (file, saved run, call) -> control outcomes
    edits = collections.defaultdict(lambda: {"steps": set(), "live": []})
    seen = set()
    for f in sorted(glob.glob(str(ROOT / "results" / "**" / f"b4*_{bench}.jsonl"), recursive=True)):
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
            saved[f][r["fork_of"]] = (r["task_id"], int(bool(r.get("src_success"))))
            if r["phase"] == "fec_ctrl":
                ctrl[(f, r["fork_of"], r.get("fork_call"))].append(int(bool(r["success"])))
            else:
                e = edits[(f, r.get("round"), r.get("cand"))]
                e["steps"].add((r["fork_of"], r.get("fork_call")))
                if r.get("tokens"):
                    e["live"].append(max(0.0, (r["tokens"] - (r.get("tokens_replayed") or 0)) / r["tokens"]))
    m_of = collections.Counter((f, rnd) for f, rnd, _ in edits)
    rows = []
    for (f, rnd, cand), e in edits.items():
        runs_of = collections.defaultdict(list)
        for run, (task, y) in saved[f].items():
            runs_of[task].append((run, y))
        touched_runs = {p for p, _ in e["steps"]}
        tasks = sorted(runs_of)
        rows.append({
            "m": m_of[(f, rnd)], "n_runs": len(saved[f]),
            "tasks": [(sum(y for _, y in runs_of[t]), len(runs_of[t])) for t in tasks],
            "t_share": [sum(p in touched_runs for p, _ in runs_of[t]) / len(runs_of[t]) for t in tasks],
            "pools": [ctrl.get((f, p, c), []) for p, c in sorted(e["steps"], key=str)],
            "step_task": [tasks.index(saved[f][p][0]) for p, c in sorted(e["steps"], key=str)],
            "live": mean(e["live"]) if e["live"] else 0.5})
    return rows


def ppv(s: int, n: int, prior) -> float:
    """Posterior predictive E[x(1 - x)] for a chance with s successes in n tries under a Beta prior."""
    a, b = prior[0] + s, prior[1] + n - s
    return a * b / ((a + b) * (a + b + 1))


def cost_x_var(r: dict, prior_t, prior_s, kf: int = K_F) -> dict:
    """Fork-or-race choice before spending anything (review rounds 16-17): the standard deviation of the whole-harness
    effect estimate that each way buys for the SAME new budget B (full-run equivalents), from stored data only, with
    posterior predictive variances and paired on both sides.
      - forks: kf edit forks + kf new controls at each touched step (B = touched x 2 kf x measured live share); the
        estimate averages over all saved runs (untouched runs 0);
      - race: B / (val tasks) new runs per task, split between candidate runs and extra runs of the current harness
        added to its stored ones, the best split.
    The simpler rule "pick the smaller cost x variance" (as round 17 endorsed) is wrong for the race: its variance has
    a term from the current harness's stored runs that more candidate runs do not shrink, so cost x variance grows
    with the budget and the rule favours the race at budgets where it loses (§43e)."""
    n = r["n_runs"]
    vq = [ppv(sum(p), len(p), prior_s) for p in r["pools"]]
    budget = len(vq) * 2 * kf * r["live"]
    sd_fork = math.sqrt(sum(2 * v / kf for v in vq)) / n
    nt = len(r["tasks"])
    per_task = max(1, round(budget / nt))
    pv = [(ppv(s_, n_, prior_t), n_) for s_, n_ in r["tasks"]]
    var_race = min(sum(v * (1 / rc + 1 / (n_ + per_task - rc)) for v, n_ in pv) / nt ** 2
                   for rc in range(1, per_task + 1))
    sd_race = math.sqrt(var_race)
    return {"budget": round(budget, 1), "sd_fork": round(sd_fork, 5), "sd_race": round(sd_race, 5),
            "pick": "fork" if sd_fork <= sd_race else "race"}


def post(counts, prior, rng):
    a, b = prior
    return [rng.betavariate(a + s, b + n - s) for s, n in counts]


def fail_share(counts, prior):
    a, b = prior
    return [(b + n - s) / (a + b + n) for s, n in counts]


def hyper_pmf(t: int, kf: int) -> np.ndarray:
    """Edit successes at one step given t successes among kf edit forks and kf controls, under no effect at that step:
    Hypergeometric(2 kf, t, kf), as an array over 0..kf."""
    out = np.zeros(kf + 1)
    for a in range(max(0, t - kf), min(t, kf) + 1):
        out[a] = math.comb(t, a) * math.comb(2 * kf - t, kf - a)
    return out / math.comb(2 * kf, kf)


def hyper_pmf2(t: int, ne: int, nc: int) -> np.ndarray:
    """Edit successes among ne edit draws given t successes among ne + nc draws, under no effect: Hypergeometric."""
    out = np.zeros(ne + 1)
    for a in range(max(0, t - nc), min(t, ne) + 1):
        out[a] = math.comb(t, a) * math.comb(ne + nc - t, ne - a)
    return out / math.comb(ne + nc, ne)


def strat_hyper_p2(a_s: list[int], t_s: list[int], ne_s: list[int], nc_s: list[int]) -> float:
    """strat_hyper_p with its own group sizes per stratum (edit draws ne, control draws nc)."""
    dist = np.ones(1)
    for t, ne, nc in zip(t_s, ne_s, nc_s):
        dist = np.convolve(dist, hyper_pmf2(t, ne, nc))
    return float(dist[sum(a_s):].sum())


def race_hyper(p_cur, p_edit, n_inc, rng, k, r: int) -> bool:
    """Full-run race judged with the same exact stratified test, the val task as stratum: the current harness's stored
    runs (n_inc per task, free) against r fresh runs of each candidate per task (cost r per task); Bonferroni over k."""
    inc = [sum(rng.random() < p for _ in range(n)) for p, n in zip(p_cur, n_inc)]
    for _ in range(k):
        cand = [sum(rng.random() < p for _ in range(r)) for p in p_edit]
        pv = strat_hyper_p2(cand, [c + i for c, i in zip(cand, inc)], [r] * len(cand), list(n_inc))
        if pv <= ALPHA / k:
            return True
    return False


def strat_hyper_p(a_s: list[int], t_s: list[int], kf: int) -> float:
    """Exact stratified conditional test (exact Cochran-Mantel-Haenszel; review round 16): P(sum of edit successes >=
    observed), the null law of the sum being the convolution of each step's hypergeometric law. Exact under no effect
    at any step, does not depend on how forks and controls are paired, McNemar at kf = 1."""
    dist = np.ones(1)
    for t in t_s:
        dist = np.convolve(dist, hyper_pmf(t, kf))
    return float(dist[sum(a_s):].sum())


def flip_p(d: np.ndarray, nrng) -> float:
    d = d[d != 0.0]
    if len(d) == 0:
        return 1.0
    t = d.sum()
    if t <= 1e-12:
        return 1.0
    perm = nrng.choice((-1.0, 1.0), size=(FLIPS, len(d))) @ d
    return (1 + (perm >= t - 1e-12).sum()) / (FLIPS + 1)


def _betacf(a: float, b: float, x: float) -> float:
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1)
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                    -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1.0 + num * d
            d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
            c = 1.0 + num / c
            c = c if abs(c) > 1e-300 else 1e-300
            h *= d * c
        if abs(d * c - 1.0) < 1e-12:
            break
    return h


def t_sf(t: float, df: int) -> float:
    """P(T >= t) for Student's t with df degrees of freedom."""
    x = df / (df + t * t)
    if x >= 1.0:
        return 0.5
    a, b = df / 2.0, 0.5
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    ib = math.exp(lb) * (_betacf(a, b, x) / a if x < (a + 1) / (a + b + 2) else 0.0)
    if x >= (a + 1) / (a + b + 2):
        ib = 1.0 - math.exp(lb) * _betacf(b, a, 1 - x) / b
    half = 0.5 * ib
    return half if t > 0 else 1.0 - half


def fork_rules(q, qe, n_runs, step_task, rng, m, nrng, kf: int = K_F, task_runs=None) -> dict:
    """All fork rules on one draw of kf edit forks and kf controls per touched step (fec_z uses the first control only,
    as B4 does now). Rules: fec_z, pair_sign, step_flip, strat_hyper (exact stratified), hyper_breadth (strat_hyper and
    touched tasks the edit wins minus tasks it loses >= 2, as proposed in review round 16), task_flip (sign-flip over
    tasks of each task's summed difference: the task is the unit, so it allows effects that differ by task), assay_gate
    (ASSAY's admission rule, for comparison)."""
    v, dbar, a_s, t_s, kp, km, first, pp = [], [], [], [], 0, 0, [], []
    by_task = collections.defaultdict(float)
    for x, xe, ti in zip(q, qe, step_task):
        fk = [int(rng.random() < xe) for _ in range(kf)]
        ct = [int(rng.random() < x) for _ in range(kf)]
        first.append((fk[0], ct[0]))
        pp.append(list(zip(fk, ct)))
        v.append(sum(fk) / kf - ct[0])
        dbar.append((sum(fk) - sum(ct)) / kf)
        by_task[ti] += (sum(fk) - sum(ct)) / kf
        a_s.append(sum(fk))
        t_s.append(sum(fk) + sum(ct))
        kp += sum(a > b for a, b in zip(fk, ct))
        km += sum(a < b for a, b in zip(fk, ct))
    a = ALPHA / max(1, m)
    n = max(n_runs, len(v))
    mu = sum(v) / n
    var = (sum((x - mu) ** 2 for x in v) + (n - len(v)) * mu ** 2) / (n - 1)
    hyp = strat_hyper_p(a_s, t_s, kf) <= a
    wl = sum(x > 0 for x in by_task.values()) - sum(x < 0 for x in by_task.values())
    p_tf = flip_p(np.array(list(by_task.values())), nrng)
    tf = bool(p_tf <= a)
    tt = task_t_p(by_task, task_runs) <= a
    return {"fec_z": mu - NormalDist().inv_cdf(1 - a) * math.sqrt(var / n) > 1e-9,
            "pair_sign": sign_p(kp, km) <= a,
            "step_flip": bool(flip_p(np.array(dbar), nrng) <= a),
            "strat_hyper": hyp,
            "hyper_breadth": hyp and wl >= 2,
            "task_flip": tf,
            "task_t": tt,
            # both nulls at once (intersection-union): accept only if the exact roll test and the task-level test agree
            "hyper_and_task_t": hyp and tt,
            "hyper_and_task_flip": hyp and tf,
            # ASSAY's gate on the first fork and first control at each step (one pair per state, no multiplicity)
            "assay_gate": assay_gate(first, step_task),
            # ASSAY's admission rule at our budget: Pr[Bin(n10 + n01 + 1, 1/2) <= n10] >= 0.9 over all kf pairs at every
            # touched step, mean net gain > 0, no multiplicity correction
            "assay_allpairs": binom_half_cdf(kp, kp + km + 1) >= 0.9 and kp > km and len(q) * kf >= 4,
            "eproc_mix": eproc(pp, a),
            # round 22 (Gemini): the exact test (alpha / K) and, when >= 6 val tasks are touched, a sign-flip test over the
            # touched tasks only at the unadjusted alpha (intersection: both must pass)
            "hyper_and_tflip_touched": hyp and (len(by_task) < 6 or bool(p_tf <= ALPHA))}


ASSAY_N: list[int] = []  # states each ASSAY gate call used (one on/off pair per state)


def binom_half_cdf(k: int, n: int) -> float:
    """Pr[Bin(n, 1/2) <= k]."""
    return sum(math.comb(n, j) for j in range(0, min(k, n) + 1)) / 2 ** n


def assay_gate(pairs, step_task, plan: int = 20, batch: int = 5, cap: int = 120) -> bool:
    """The admission gate of ASSAY (arXiv 2612.17171, section 3 and appendix A.4), for comparison: one on/off pair per
    state; states ordered one per touched task first (its first activation), then the rest round-robin over tasks
    (ASSAY draws reserve tasks instead; a fixed val set has none). Admit if Pr[Bin(n10 + n01 + 1, 1/2) <= n10] >= 0.9,
    mean net gain (n10 - n01) / n > 0 and n >= 4, decided at the 20-state plan; on the boundary (0.5 <= P < 0.9, or
    fewer than 4 states) it goes on in batches of 5 while the mean net gain >= 0.10, up to 120 states. ASSAY's
    predictive early stop is left out (it stops only once the decision is 99% settled), and there is no correction
    for several candidates, as in ASSAY."""
    queues = collections.defaultdict(list)
    for i, ti in enumerate(step_task):
        queues[ti].append(i)
    order, qs = [], [list(v) for v in queues.values()]
    while any(qs):
        for qq in qs:
            if qq:
                order.append(qq.pop(0))
    last = min(cap, len(order))
    n = min(plan, last)
    while True:
        n10 = sum(pairs[i][0] > pairs[i][1] for i in order[:n])
        n01 = sum(pairs[i][0] < pairs[i][1] for i in order[:n])
        p = binom_half_cdf(n10, n10 + n01 + 1)
        abar = (n10 - n01) / n if n else 0.0
        if not ((0.5 <= p < 0.9) or n < 4) or n >= last or abar < 0.10:
            ASSAY_N.append(n)
            return p >= 0.9 and abar > 0 and n >= 4
        n = min(n + batch, last)


EPROC_USED: list[float] = []  # share of the pairs an e-process judgement used before it stopped
EPROC_LAMS = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5)
_ERNG = random.Random(12345)  # own stream, so adding this rule leaves the other rules' draws as they were


def eproc(pairs_by_step, a: float) -> bool:
    """Anytime-valid sign test (idea for round 22): steps in random order, each step's fork/control pairs in turn; a
    discordant pair bets on 'the fork wins' with each stake in EPROC_LAMS, and the average of the wealth processes is
    an e-process under no effect at any step (fork and control then equally likely to win a discordant pair). Stop and
    accept once it reaches 1 / a (Ville's inequality: false accepts <= a whenever one looks)."""
    order = list(range(len(pairs_by_step)))
    _ERNG.shuffle(order)
    total = sum(len(p) for p in pairs_by_step) or 1
    e, used = [1.0] * len(EPROC_LAMS), 0
    for s in order:
        for f, c in pairs_by_step[s]:
            used += 1
            if f == c:
                continue
            x = 1.0 if f > c else -1.0
            e = [v * (1 + lam * x) for v, lam in zip(e, EPROC_LAMS)]
            if sum(e) / len(e) >= 1 / a:
                EPROC_USED.append(used / total)
                return True
    EPROC_USED.append(1.0)
    return False


def _with_used(cell: dict) -> dict:
    """Add the mean share of pairs the e-process used in this cell, and reset the tally."""
    if EPROC_USED:
        cell["eproc_used"] = round(mean(EPROC_USED), 3)
    EPROC_USED.clear()
    return cell


def task_t_p(by_task: dict, task_runs) -> float:
    """One-sided t-test over all val tasks (the task is the unit, as FEC's z-test but clustered by task): task i's value
    is its summed fork-minus-control difference over its runs (untouched tasks 0)."""
    if not task_runs:
        return 1.0
    y = np.array([by_task.get(i, 0.0) / n for i, n in enumerate(task_runs)])
    n = len(y)
    sd = y.std(ddof=1)
    if n < 2 or sd <= 0 or y.mean() <= 0:
        return 1.0
    return t_sf(y.mean() / (sd / math.sqrt(n)), n - 1)


def alloc_once(q, qe, pools, prior, rng, m, budget_pairs: int, cap: int = 2 * K_F, nrng=None):
    """I-50: one edit fork and one control at every touched step, then the rest of the pair budget allocated in
    proportion to sqrt(q(1-q)), q the posterior mean from the stored control resamples at the step and the UNSIGNED
    stage-1 outcomes (their sum, never which side won), at most `cap` pairs per step. Returns (exact sign test on all
    pairs, sign-flip test over steps on the per-step mean difference: every touched step weighs the same whatever
    its allocation, so a step the allocation starved still counts in full)."""
    a0, b0 = prior
    kp = km = 0
    w, sf, sc, ns = [], [], [], []
    for x, xe, pool in zip(q, qe, pools):
        f, c = int(rng.random() < xe), int(rng.random() < x)
        kp, km = kp + (f > c), km + (f < c)
        sf.append(f)
        sc.append(c)
        ns.append(1)
        s, n = sum(pool) + f + c, len(pool) + 2
        qh = (a0 + s) / (a0 + b0 + n)
        w.append(math.sqrt(qh * (1 - qh)))
    left = max(0, budget_pairs - len(q))
    tot = sum(w) or 1.0
    raw = [left * x / tot for x in w]
    extra = [min(cap - 1, int(r)) for r in raw]
    rem = left - sum(extra)
    for i in sorted(range(len(q)), key=lambda i: -(raw[i] - int(raw[i]))):
        if rem <= 0:
            break
        if extra[i] < cap - 1:
            extra[i] += 1
            rem -= 1
    for i, (x, xe, e) in enumerate(zip(q, qe, extra)):
        for _ in range(e):
            f, c = int(rng.random() < xe), int(rng.random() < x)
            kp, km = kp + (f > c), km + (f < c)
            sf[i] += f
            sc[i] += c
            ns[i] += 1
    a = ALPHA / max(1, m)
    d = np.array([(f - c) / n for f, c, n in zip(sf, sc, ns) if f != c])
    flip = False
    if len(d) and nrng is not None:
        t = d.sum()
        perm = nrng.choice((-1.0, 1.0), size=(FLIPS, len(d))) @ d
        flip = t > 1e-12 and (1 + (perm >= t - 1e-12).sum()) / (FLIPS + 1) <= a
    return sign_p(kp, km) <= a, flip


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="appworld")
    ap.add_argument("--sims", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--alloc", action="store_true", help="also run the rejected I-50 allocation rules")
    a = ap.parse_args(argv)
    rng, nrng = random.Random(a.seed), np.random.default_rng(a.seed)
    rows = load(a.bench)
    prior_t = fit_betabin([c for r in rows for c in r["tasks"]])
    prior_s = fit_betabin([(sum(p), len(p)) for r in rows for p in r["pools"] if p])
    out = {"bench": a.bench, "edits": len(rows), "task_prior": [round(x, 3) for x in prior_t],
           "step_prior": [round(x, 3) for x in prior_s], "per_edit": [], "mean": {}}
    cells = [(k, d) for k in (1, 8) for d in (0.0, 0.02, 0.05)]
    for r in rows:
        steps = [(sum(p), len(p)) for p in r["pools"]]
        n_t = len(r["tasks"])
        tr = [n for _, n in r["tasks"]]
        cost_pair = len(steps) * 2 * K_F * r["live"]
        cost_fec = len(steps) * (K_F + 1) * r["live"]
        rr = max(1, round(cost_pair / n_t))
        ed = {"tasks": n_t, "runs": r["n_runs"], "touched": len(steps),
              "f": round(len(steps) / max(1, r["n_runs"]), 3), "live": round(r["live"], 3),
              "cost_full_runs": {"val_mean": n_t, "unpaired_sign_R": rr * n_t, "fec_z": round(cost_fec, 1),
                                 "pair_sign": round(cost_pair, 1), "step_flip": round(cost_pair, 1)},
              "R": rr, "cells": {}}
        ed["cost_x_var"] = cost_x_var(r, prior_t, prior_s)
        g_den = sum(t * fs for t, fs in zip(r["t_share"], fail_share(r["tasks"], prior_t))) / n_t
        h_den = sum(fail_share(steps, prior_s)) / max(1, r["n_runs"])
        for k, delta in cells:
            g = delta / g_den if delta else 0.0
            h = delta / h_den if delta else 0.0
            if g > 1 or h > 1:
                ed["cells"][f"K{k}_d{delta}"] = "not reachable"
                continue
            acc = collections.Counter()
            for _ in range(a.sims):
                p = post(r["tasks"], prior_t, rng)
                pe = [lift(x, t * g) for x, t in zip(p, r["t_share"])]
                acc["val_mean"] += val_mean(p, pe, rng, k)
                acc["batch_gate"] += batch_gate(p, pe, rng, k)
                acc["unpaired_sign_R"] += unpaired_sign(p, pe, rng, k, rr)
                acc["race_hyper_R"] += race_hyper(p, pe, tr, rng, k, rr)
                q = post(steps, prior_s, rng)
                qe = [lift(x, h) for x in q]
                anyr = collections.Counter()
                for _ in range(k):
                    for x, hit in fork_rules(q, qe, r["n_runs"], r["step_task"], rng, k, nrng, task_runs=tr).items():
                        anyr[x] |= hit
                    if a.alloc:
                        x1, x2 = alloc_once(q, qe, r["pools"], prior_s, rng, k, (K_F * len(q)) // 2, nrng=nrng)
                        anyr["alloc_sign_half"] |= x1
                        anyr["alloc_flip_half"] |= x2
                for x, hit in anyr.items():
                    acc[x] += hit
            ed["cells"][f"K{k}_d{delta}"] = _with_used({x: round(c / a.sims, 3) for x, c in acc.items()})
        # harmful edit with opposite signs across steps (Gemini round 15 trap): halves the failures at steps that
        # mostly fail, and removes successes at steps that mostly succeed, net -2 points over the val runs
        qm = [(prior_s[0] + s_) / (prior_s[0] + prior_s[1] + n_) for s_, n_ in steps]
        up = sum(0.5 * (1 - x) for x in qm if x < 0.5)
        dn_base = sum(x for x in qm if x >= 0.5)
        dn = (up + 0.02 * r["n_runs"]) / dn_base if dn_base else None
        if dn is not None and dn <= 1:
            acc = collections.Counter()
            for _ in range(a.sims):
                q = post(steps, prior_s, rng)
                qe = [lift(x, 0.5) if m_ < 0.5 else x * (1 - dn) for x, m_ in zip(q, qm)]
                for x, hit in fork_rules(q, qe, r["n_runs"], r["step_task"], rng, 1, nrng, task_runs=tr).items():
                    acc[x] += hit
                if a.alloc:
                    x1, x2 = alloc_once(q, qe, r["pools"], prior_s, rng, 1, (K_F * len(q)) // 2, nrng=nrng)
                    acc["alloc_sign_half"] += x1
                    acc["alloc_flip_half"] += x2
            ed["cells"]["het_harm_K1_d-0.02"] = _with_used({x: round(c / a.sims, 3) for x, c in acc.items()})
        else:
            ed["cells"]["het_harm_K1_d-0.02"] = "not reachable"
        # zero-mean task-level effect (review round 16): each val task gets a sign e_i = +-1 at random, the same for
        # all its runs and steps; chance x -> x + e_i * c * min(x, 1 - x). Over new tasks the edit changes nothing on
        # average, so accepting it claims a gain that does not carry over: every acceptance is a false one. kf = 4 and
        # 8 forks per side show whether more forks make the false claim more likely.
        for c_het in HET_C:
            for kf in (K_F, 2 * K_F):
                acc = collections.Counter()
                for _ in range(a.sims):
                    sgn = [rng.choice((-1.0, 1.0)) for _ in r["tasks"]]
                    p = post(r["tasks"], prior_t, rng)
                    pe = [x + e * c_het * t * min(x, 1 - x) for x, e, t in zip(p, sgn, r["t_share"])]
                    acc["val_mean"] += val_mean(p, pe, rng, 1)
                    acc["batch_gate"] += batch_gate(p, pe, rng, 1)
                    acc["unpaired_sign_R"] += unpaired_sign(p, pe, rng, 1, rr * kf // K_F)
                    acc["race_hyper_R"] += race_hyper(p, pe, tr, rng, 1, rr * kf // K_F)
                    q = post(steps, prior_s, rng)
                    qe = [x + sgn[ti] * c_het * min(x, 1 - x) for x, ti in zip(q, r["step_task"])]
                    for x, hit in fork_rules(q, qe, r["n_runs"], r["step_task"], rng, 1, nrng, kf, task_runs=tr).items():
                        acc[x] += hit
                ed["cells"][f"het_zero_c{c_het}_k{kf}"] = _with_used({x: round(c / a.sims, 3) for x, c in acc.items()})
        ed["assay_states_mean"] = round(mean(ASSAY_N), 1) if ASSAY_N else None
        ed["fork_runs_per_judgement"] = 2 * K_F * len(steps)
        ASSAY_N.clear()
        out["per_edit"].append(ed)
    het_keys = [f"het_zero_c{c}_k{kf}" for c in HET_C for kf in (K_F, 2 * K_F)]
    for key in [f"K{k}_d{delta}" for k, delta in cells] + ["het_harm_K1_d-0.02"] + het_keys:
        got = [e["cells"][key] for e in out["per_edit"] if isinstance(e["cells"].get(key), dict)]
        if got:
            out["mean"][key] = {"edits": len(got), **{x: round(mean(c[x] for c in got), 3) for x in got[0]}}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
