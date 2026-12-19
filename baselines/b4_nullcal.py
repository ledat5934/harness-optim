"""B4 nullcal: held-out adoption thresholds calibrated against the selection's own null (B4_NULLCAL, default off).

Each held-out selection of B4 adopts the best of K contenders when its mean held-out score is above the reference's
by more than B4_BAKE_MIN (0):
  - the signature race (`b4_comp.race` + the SIGBOOST adoption rule): K responses race by successive halving
    against fresh runs of the current harness;
  - the bake-off (`b4_comp.bakeoff`): K finalists run every roll against the incumbent's saved held-out runs.
With 30 held-out tasks, of which only a handful have mixed outcomes, the best of K copies of the reference itself
beats the reference by chance in 40-80% of selections (scripts/race_null_sim.py: AppWorld 0.44 / 0.68 / 0.78 for
K = 1 / 3 / 6; BrowseComp-Plus 0.42 / 0.66 / 0.77).

Here the margin a winner needs is the B4_NULLCAL_Q quantile (0.9) of the margin that the best of K contenders reaches
when every contender IS the reference. Per-task outcomes are bootstrapped from the reference's own held-out runs
(with B4_NULLCAL_POOL, every saved full held-out run of the reference harness, not only this selection's), and the
selection is replayed exactly: the same halving, rounding and full-solve guard as the race, or every roll for every
finalist as in the bake-off. This is a max-statistic test of the whole selection (as in Westfall-Young): the threshold
grows with K and with the noise of the reference's runs, and is 0 when the reference's held-out runs never vary. On
AppWorld it lowers the false adoption from 0.68 to 0.10 (K=3) while a contender that truly fixes one held-out task
is still adopted 9 times in 10.

B4_NULLCAL_PERM (1 with B4_NULLCAL): the per-task pools also hold every run of the K contenders in this selection.
Under the null the reference and the contenders are exchangeable, so their runs are draws of one per-task
distribution (a permutation null, as for a max-statistic permutation test). Without this, a reference with one run
per task and no saved pool (the BrowseComp-Plus bake-off, one roll) has pools of one outcome each: the null has no
spread and the threshold falls to 0 exactly when the data are fewest (collab A-0019). With few runs per task the
reference alone also understates the spread (a bootstrap from n runs has (n-1)/n of the variance). Under a true
improvement the pooled null is slightly conservative.

B4_NULLCAL_CONFIRM (n, 0: off): after a selection, the winner and the reference each run n more held-out rolls under
run tags of their own; only those runs decide (the winner's selection rolls carry the luck that made it win), against
the K=1 null of n rolls.

Only the selection rule of the pipeline changes: nothing here reads task text or writes anything into a harness.
"""
from __future__ import annotations

import json
import math
import os
import random
from collections import defaultdict
from pathlib import Path

from baselines import b4_v8 as X

NULLCAL = os.environ.get("B4_NULLCAL", "0") == "1"
Q = float(os.environ.get("B4_NULLCAL_Q", "0.9"))          # quantile of the null margin a winner must exceed
SIMS = int(os.environ.get("B4_NULLCAL_SIMS", "2000"))     # simulated selections per threshold
POOL = os.environ.get("B4_NULLCAL_POOL", "1") == "1"      # bootstrap from every saved held-out run of the reference
CONFIRM = int(os.environ.get("B4_NULLCAL_CONFIRM", "0"))  # fresh confirmation rolls per side (0: off)
PERM = os.environ.get("B4_NULLCAL_PERM", "1") == "1"      # pool the contenders' runs too (permutation null)


def outcome(x: dict) -> tuple[float, bool]:
    """(graded score as X.mean_score reads it, full solve as X.solve_rate reads it) of one run."""
    return (X.score_rec(x) if X.DENSE else float(bool(x.get("success")))), bool(x.get("success"))


def per_task(recs) -> dict[str, list[tuple[float, bool]]]:
    """{task: outcomes of its runs}; runs with an infrastructure error are left out (as X.mean_score does), and a
    run that appears twice (same trajectory) counts once."""
    pt: dict[str, list[tuple[float, bool]]] = defaultdict(list)
    seen = set()
    for x in recs:
        if x.get("error") or x.get("task_id") is None:
            continue
        key = x.get("trajectory_path") or id(x)
        if key in seen:
            continue
        seen.add(key)
        pt[x["task_id"]].append(outcome(x))
    return dict(pt)


def saved_runs(out: Path | None, root, split: str, task_ids) -> list[dict]:
    """Every saved full run (not a fork) of `root` on `split`'s tasks `task_ids` in the results file `out`."""
    if out is None or not Path(out).exists():
        return []
    ids, rs, got = set(task_ids), str(root), []
    from baselines import common as C  # the harness content: a root of the same name may hold another harness
    rh = C.tree_hash(Path(root)) if Path(root).is_dir() else None
    for line in Path(out).read_text(encoding="utf-8").splitlines():
        try:
            x = json.loads(line)
        except Exception:
            continue
        if (x.get("root") == rs and x.get("split") == split and x.get("task_id") in ids and not x.get("fork_of")
                and not x.get("error") and (rh is None or x.get("root_hash") in (None, rh))):
            got.append(x)
    return got


def _mean(xs: list[tuple[float, bool]], i: int) -> float:
    return sum(float(x[i]) for x in xs) / len(xs) if xs else 0.0


def halve(scores: dict, alive: list, k: int, n_tasks: int, keep: float) -> list:
    """The contenders of `alive` that go on after roll k+1 (0-based k), as `b4_comp.race` decides: the better `keep`
    share by score, and any contender within one held-out run (over the rolls so far) of the leader."""
    order = sorted(alive, key=lambda c: -scores[c])
    n_keep = max(1, math.ceil(len(order) * keep))
    top, eps = scores[order[0]], 1.0 / (max(1, n_tasks) * (k + 1)) + 1e-9
    return [c for i, c in enumerate(order) if i < n_keep or scores[c] >= top - eps]


def simulate(pts: list[dict], ref_pt: dict, rolls: int, rng: random.Random, keep: float = 0.5, halving: bool = True,
             fixed_ref: tuple[float, float] | None = None) -> float:
    """One selection among contenders whose per-task outcomes are drawn from `pts` (one dict per contender),
    against a reference drawn from `ref_pt` (or, with `fixed_ref`, a reference whose (score, solve) is already known,
    as the bake-off's incumbent). Returns the largest score margin over the reference among the contenders that end
    the selection without being cut and that pass the full-solve guard (-inf when none does). Scores are rounded as
    `race` rounds them."""
    tasks = list(ref_pt)
    alive = list(range(len(pts)))
    recs: dict[int, list] = {c: [] for c in alive}
    ref: list = []
    for k in range(rolls):
        for c in alive:
            recs[c] += [rng.choice(pts[c][t]) for t in tasks]
        if fixed_ref is None:
            ref += [rng.choice(ref_pt[t]) for t in tasks]
        if halving and k + 1 < rolls and len(alive) > 1:
            alive = halve({c: round(_mean(recs[c], 0), 4) for c in alive}, alive, k, len(tasks), keep)
    rs, ro = fixed_ref if fixed_ref is not None else (round(_mean(ref, 0), 4), round(_mean(ref, 1), 4))
    best = -math.inf
    for c in alive:
        sc, so = round(_mean(recs[c], 0), 4), round(_mean(recs[c], 1), 4)
        if X.BAKE_GUARD and so < ro:
            continue
        best = max(best, sc - rs)
    return best


def threshold(ref_recs, k: int, rolls: int, keep: float = 0.5, halving: bool = True, fixed_ref: bool = False,
              extra=(), q: float | None = None, sims: int | None = None, seed: int = 0, arms=()) -> float:
    """Score margin over the reference that the selection's winner must exceed: the q-quantile of the best margin
    of K contenders that are the reference itself (never below B4_BAKE_MIN). `ref_recs`: the reference's runs in
    this selection; `extra`: more saved held-out runs of the same harness (they widen the per-task bootstrap pools,
    not the reference's score). `fixed_ref`: the reference's score is the observed one (the bake-off's incumbent).
    `arms`: the contenders' runs in this selection, pooled in with B4_NULLCAL_PERM (permutation null)."""
    q = Q if q is None else q
    sims = SIMS if sims is None else sims
    pt = per_task(list(ref_recs) + list(extra) + (list(arms) if PERM else []))
    pt = {t: v for t, v in pt.items() if v}
    if k < 1 or rolls < 1 or not pt:
        return X.BAKE_MIN
    fixed = None
    if fixed_ref:
        own = [outcome(x) for x in ref_recs if not x.get("error")]
        fixed = (round(_mean(own, 0), 4), round(_mean(own, 1), 4))
    rng = random.Random(seed)
    null = sorted(simulate([pt] * k, pt, rolls, rng, keep, halving, fixed) for _ in range(max(1, sims)))
    v = null[min(len(null) - 1, int(q * len(null)))]
    return max(X.BAKE_MIN, round(v, 4)) if v != -math.inf else X.BAKE_MIN


def margin_needed(ref_recs, k: int, rolls: int, keep: float = 0.5, halving: bool = True, fixed_ref: bool = False,
                  extra=(), arms=()) -> float:
    """The adoption margin of a held-out selection: the calibrated threshold with B4_NULLCAL, else B4_BAKE_MIN.
    `arms`: every run of the contenders in this selection (B4_NULLCAL_PERM)."""
    if not NULLCAL:
        return X.BAKE_MIN
    return threshold(ref_recs, k, rolls, keep, halving, fixed_ref, extra if POOL else (), arms=arms)


def confirm(roll, n: int, extra_ref=()) -> dict:
    """Confirmation of a selection's winner on fresh held-out rolls: roll(side, k) runs roll k (0-based) of
    side "winner" or "ref" under run tags not used before, and returns its runs. Only these runs decide: the winner
    passes when its margin over the reference exceeds the K=1 null of n rolls and, with the guard, it fully solves
    no fewer runs."""
    w, r = [], []
    for k in range(n):
        w += roll("winner", k)
        r += roll("ref", k)
    need = threshold(r, 1, n, halving=False, extra=extra_ref, arms=w)
    ow = [outcome(x) for x in w if not x.get("error")]
    orf = [outcome(x) for x in r if not x.get("error")]
    ws, wo = round(_mean(ow, 0), 4), round(_mean(ow, 1), 4)
    rs, ro = round(_mean(orf, 0), 4), round(_mean(orf, 1), 4)
    ok = bool(ow and orf) and ws - rs > need and not (X.BAKE_GUARD and wo < ro)
    return {"pass": ok, "winner": {"score": ws, "solve": wo, "n": len(ow)}, "ref": {"score": rs, "solve": ro,
            "n": len(orf)}, "need": need, "rolls": n}
