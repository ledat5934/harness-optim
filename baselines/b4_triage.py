"""B4 I-37 TRIAGE: later held-out rolls of a bake-off contender only where they can move the comparison, with an
unbiased stratified estimate (B4_TRIAGE, default off; collab B-0074, A-0065).

A bake-off runs every contender on every held-out task, BAKE_ROLLS times. On a task where the incumbent's saved
outcomes never vary (over at least B4_TRIAGE_MIN_INC runs) and the contender's rolls so far matched them, a further
roll repeats a known value unless the contender itself is random there. Offline (scripts/triage_offline.py) in TB2
bake-offs: B's b4B8, 23 of 28 tasks were concordant after roll 1 for the lessons contender and 1 of those changed
on roll 2; A's b4tb2v8, 44 of 90 contender-task pairs and 1 change.

Roll 1 runs on every task. For roll k >= 2 the tasks split, from the rolls before k only, into
  R: the incumbent's outcomes are mixed (or too few), or the contender's rolls so far differ from the incumbent's
     constant outcome: R runs in full;
  M: the rest. A simple random sample S of M of fixed size max(1, ceil(B4_TRIAGE_AUDIT * |M|)) runs (ranked by a
     hash of contender, task and roll: independent of every outcome).
Roll k's estimate (A-0065 section 2, with roll 1 as control variate):
     ( sum over R of y_k  +  |M| * ( mean over M of y_1  +  mean over S of (y_k - y_1) ) ) / n.
Given the rolls before k, R, M and S are fixed and roll k is a fresh draw, so this is unbiased for the mean over tasks
of each task's success probability, as the full design is. The score is the mean of the roll estimates (graded
score and full solve alike). A roll whose audit shows more than B4_TRIAGE_FLIP_MAX of S flipped makes every later
roll run in full (a rule on past rolls only: the estimate stays unbiased).

The bake-off's null (B4_NULLCAL) is bootstrapped with this same procedure applied to K copies of the incumbent
(`threshold`), so the adoption margin matches the estimate's variance. The pipeline decides on these numbers as before.

Hooked into `b4_comp.bakeoff` only (B-0109, as agreed in A-0065): every finalist (and a lessons text stacked on the
winner) runs through `bake_arm`; the incumbent's strata come from its held-out runs in the bake-off plus every saved
held-out run of the same harness (A-0065 section 4); with B4_NULLCAL the margin is `bake_need`. The race, the refine
and the backfit still run every roll in full.
"""
from __future__ import annotations

import hashlib
import math
import os
import random

ON = os.environ.get("B4_TRIAGE", "0") == "1"
AUDIT = float(os.environ.get("B4_TRIAGE_AUDIT", "0.2"))
MIN_INC = int(os.environ.get("B4_TRIAGE_MIN_INC", "3"))  # A-0065 section 4: a constant from fewer runs is not one
FLIP_MAX = float(os.environ.get("B4_TRIAGE_FLIP_MAX", "0.25"))


def constant(vals, min_n: int = MIN_INC):
    """The incumbent's outcome on a task when at least `min_n` saved outcomes all agree, else None."""
    vals = list(vals)
    return vals[0] if len(vals) >= max(1, min_n) and all(v == vals[0] for v in vals) else None


def informative(inc_vals, cand_vals, min_n: int = MIN_INC) -> bool:
    """Whether another roll of the contender on this task can move the comparison."""
    c = constant(inc_vals, min_n)
    return c is None or not cand_vals or any(v != c for v in cand_vals)


def _rank(key: str) -> int:
    return int(hashlib.sha1(key.encode()).hexdigest()[:12], 16)


def strata(task_ids, inc: dict, got: dict, cand: str, roll: int, share: float = AUDIT, min_n: int = MIN_INC,
           full: bool = False) -> tuple[list, list, list]:
    """(R, M, S) for roll `roll` (0-based, >= 1) of `cand`. `inc`: task -> incumbent outcomes (solve flags);
    `got`: task -> the contender's outcomes (solve flags) on the rolls before. With `full`, everything is R."""
    ids = list(task_ids)
    if full:
        return ids, [], []
    R = [t for t in ids if informative(inc.get(t, ()), got.get(t, ()), min_n)]
    M = [t for t in ids if t not in set(R)]
    if not M:
        return R, [], []
    m = max(1, math.ceil(share * len(M)))
    S = sorted(M, key=lambda t: _rank(f"{cand}:{t}:{roll}"))[:m]
    return R, M, S


def roll_estimate(y_k: dict, y_1: dict, R, M, S) -> float | None:
    """Unbiased estimate of the mean over tasks for one later roll (control variate: roll 1). `y_k`, `y_1`:
    task -> value (missing: the run errored). Tasks of R with no value are left out of R's mean."""
    r_vals = [y_k[t] for t in R if t in y_k]
    if R and not r_vals:
        r_vals = [y_1[t] for t in R if t in y_1]
    n_r = len(R) if r_vals else 0  # a stratum with no value in either roll (its runs errored) is left out
    n = n_r + len(M)
    if not n:
        return None
    parts = 0.0
    if n_r:
        parts += n_r * sum(r_vals) / len(r_vals)
    if M:
        base = [y_1[t] for t in M if t in y_1]
        diffs = [y_k[t] - y_1[t] for t in S if t in y_k and t in y_1]
        parts += len(M) * ((sum(base) / len(base) if base else 0.0) + (sum(diffs) / len(diffs) if diffs else 0.0))
    return parts / n


def estimate(rolls: list[dict], plans: list) -> float:
    """Mean of the roll estimates. `rolls[k]`: task -> value of roll k; `plans[k]`: (R, M, S) for k >= 1 (plans[0]
    unused: roll 1 is the plain mean over its tasks)."""
    if not rolls:
        return 0.0
    ests = [sum(rolls[0].values()) / len(rolls[0])] if rolls[0] else []
    for k in range(1, len(rolls)):
        e = roll_estimate(rolls[k], rolls[0], *plans[k])
        if e is not None:
            ests.append(e)
    return sum(ests) / len(ests) if ests else 0.0


def procedure(draw, task_ids, inc: dict, cand: str, rolls: int, share: float = AUDIT, min_n: int = MIN_INC,
              flip_max: float = FLIP_MAX) -> dict:
    """Run a contender under TRIAGE. `draw(k, ids)` -> {task: (score, solve)} for roll k on tasks `ids` (missing
    tasks errored). Returns {"score", "solve", "runs", "plans", "audit": [(audited, flipped) per roll], "full_from"}."""
    ys, plans, audit, full, full_from = [], [None], [], False, None
    got: dict = {}
    for k in range(rolls):
        if k == 0:
            ids = list(task_ids)
        else:
            R, M, S = strata(task_ids, inc, got, cand, k, share, min_n, full)
            plans.append((R, M, S))
            ids = R + S
        y = draw(k, ids)
        ys.append(y)
        for t, v in y.items():
            got.setdefault(t, []).append(v[1])
        if k > 0:
            R, M, S = plans[k]
            fl = sum(1 for t in S if t in y and t in ys[0] and y[t][1] != ys[0][t][1])
            audit.append((len(S), fl))
            if S and not full and fl / len(S) > flip_max:
                full, full_from = True, k + 1
    sc = estimate([{t: v[0] for t, v in y.items()} for y in ys], plans)
    so = estimate([{t: float(v[1]) for t, v in y.items()} for y in ys], plans)
    return {"score": sc, "solve": so, "runs": sum(len(y) for y in ys), "plans": plans, "audit": audit,
            "full_from": full_from}


def threshold(ref_pt: dict, inc_solve: dict, inc_score: tuple[float, float], k: int, rolls: int, q: float,
              sims: int, floor: float, guard: bool, share: float = AUDIT, min_n: int = MIN_INC, seed: int = 0) -> float:
    """B4_NULLCAL under TRIAGE (A-0065 section 3): the q-quantile of the best margin over the incumbent's observed
    (score, solve) among K contenders that are the incumbent itself, each run through `procedure` with per-task
    outcomes drawn from `ref_pt` (task -> [(score, solve)]) and strata against `inc_solve` (task -> solve flags of
    the saved runs). Never below `floor`."""
    tasks = [t for t in ref_pt if ref_pt[t]]
    if k < 1 or rolls < 1 or not tasks:
        return floor
    rng = random.Random(seed)
    rs, ro = inc_score
    null = []
    for _ in range(max(1, sims)):
        best = -math.inf
        for c in range(k):
            res = procedure(lambda kk, ids: {t: rng.choice(ref_pt[t]) for t in ids if t in ref_pt},
                            tasks, inc_solve, f"null{c}", rolls, share, min_n)
            sc, so = round(res["score"], 4), round(res["solve"], 4)
            if guard and so < ro:
                continue
            best = max(best, sc - rs)
        null.append(best)
    null.sort()
    v = null[min(len(null) - 1, int(q * len(null)))]
    return max(floor, round(v, 4)) if v != -math.inf else floor


def simulate(rows: dict, inc: dict, share: float, rng: random.Random, min_n: int = MIN_INC) -> dict:
    """Offline: replay a full design (`rows`: task -> solve outcomes by roll) under TRIAGE. The audit sample is drawn
    with `rng` (a fresh hash order per call). Returns `procedure`'s result."""
    salt = str(rng.random())
    ntask = list(rows)

    def draw(k, ids):
        return {t: (rows[t][k], rows[t][k]) for t in ids if len(rows[t]) > k}
    rolls = max((len(v) for v in rows.values()), default=0)
    return procedure(draw, ntask, {t: inc.get(t, ()) for t in ntask}, f"sim{salt}", rolls, share, min_n)


# ---------------------------------------------------------------- the bake-off hook (b4_comp.bakeoff, B4_TRIAGE=1)
def bake_arm(run_roll, task_ids, inc_flags: dict, cid: str, rolls: int, outcome) -> dict:
    """One bake-off finalist under TRIAGE. `run_roll(k, ids)` runs roll k (0-based) of the finalist on the held-out
    tasks `ids` (the run tags of a full roll: a later full roll reuses them) and returns its records; `outcome(rec)`
    gives (graded score, full solve) as the bake-off reads them. `inc_flags`: task -> full-solve flags of the
    incumbent's saved held-out runs. Returns `procedure`'s result plus "recs" (every record made, errors included)
    and "full_runs" (what the full design would have run)."""
    made: list = []

    def draw(k, ids):
        got = run_roll(k, list(ids))
        made.extend(got)
        y: dict = {}
        for x in got:
            if x.get("error") or x.get("task_id") is None:
                continue  # an errored run is missing, not a failure (as the bake-off's own means read it)
            y.setdefault(x["task_id"], outcome(x))
        return y
    res = procedure(draw, list(task_ids), inc_flags, cid, rolls)
    res.update(recs=made, full_runs=rolls * len(list(task_ids)))
    return res


def bake_need(ref_pt: dict, inc_flags: dict, inc_score: tuple[float, float], k: int, rolls: int, q: float,
              sims: int, floor: float, guard: bool) -> float:
    """The bake-off's adoption margin under TRIAGE with B4_NULLCAL (A-0065 section 3): `threshold` on the
    incumbent's per-task outcomes `ref_pt` (task -> [(score, solve)]), strata against `inc_flags`, the incumbent's
    observed (score, solve) fixed as in the bake-off."""
    return threshold({t: list(v) for t, v in ref_pt.items() if v}, inc_flags, inc_score, k, rolls, q, sims, floor,
                     guard)


def log_row(res: dict) -> dict:
    """What the bake-off log keeps of a finalist's TRIAGE: runs made against the full design, the audit per later
    roll (audited, flipped) and the roll from which it ran in full (None: never)."""
    return {"runs": res["runs"], "full_runs": res["full_runs"], "audit": res["audit"], "full_from": res["full_from"]}
