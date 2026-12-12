"""B4 holdout: part of the training tasks decide and never propose (B4_HOLDOUT, default off; collab B-0045).

Every adoption of B4 is decided on the held-out (val) tasks: the core rounds' confirmation, the bake-off, the
signature race, FEC on the current harness's saved held-out runs, the null-calibrated confirmation and the backfit.
On a small protocol the val set leaves these decisions with almost no evidence. On TB2's tb2mid there are 10 val
tasks: 5 always solved and 3 never solved by H0, so only 2 can show a change. A gate that needs a positive pooled
estimate then passes or fails on one task. The decision data can only grow from tasks the method already has, and
the test tasks are not among them.

With B4_HOLDOUT=1, a fixed share (B4_HOLDOUT_FRAC, 0.5) of the training tasks moves to the decision side before the
pipeline starts. The proposer, the lessons, the signature miner, MCV, the designer, the screen and the build's dry
replay read only the training runs of the other part. The moved part never shows a trajectory to anything that
writes or chooses text. Every held-out evaluation runs on the val tasks plus the moved ones. H0's saved training
runs of the moved tasks join H0's saved val runs, as many rolls per task as val has, so the reference side of each
gate grows the same way.

The partition is chosen before any pipeline step, from what the method may read: the training task ids and H0's
own training outcomes. It never reads the val or test outcomes.
  - Unit: the unit a decision generalizes over (b4_fec.group_key). On AppWorld this is the scenario, so the variants
    of one scenario fall on the same side, as the official splits are disjoint by scenario. Elsewhere it is the task.
  - Strata: H0's mean success on the unit's training runs, as never (0), mixed, or always (1). Each stratum gives
    about the same share, so the decision side keeps the tasks whose outcome can move.
  - Order: within a stratum, units are sorted by a seeded hash of the unit key (B4_HOLDOUT_SEED, 0), then taken by
    systematic sampling. The ids are read only as opaque keys; no task is named, and nothing here enters a harness.
The val split name labels the moved tasks' new runs: the adapters use the split only as a label, and AppWorld loads
a task by its id. The saved-run lookups (b4_nullcal.saved_runs) match on that label.
"""
from __future__ import annotations

import hashlib
import math
import os
from collections import Counter, defaultdict

from baselines.b4_fec import group_key

HOLDOUT = os.environ.get("B4_HOLDOUT") == "1"
FRAC = float(os.environ.get("B4_HOLDOUT_FRAC", "0.5"))
SEED = int(os.environ.get("B4_HOLDOUT_SEED", "0"))

STRATA = ("never", "mixed", "always")


def _stratum(xs: list[bool]) -> str:
    if not xs:
        return "mixed"  # no H0 evidence: the stratum that can move
    m = sum(xs) / len(xs)
    return "never" if m == 0 else "always" if m == 1 else "mixed"


def _rank(seed: int, unit: str) -> str:
    return hashlib.sha256(f"{seed}:{unit}".encode()).hexdigest()


def split_ids(bench: str, train_ids: list, h0_train: list[dict], frac: float = 0.5,
              seed: int = 0) -> tuple[list, list, dict]:
    """(proposer ids, decision ids, counts): the training tasks split by unit, stratified by H0's training outcomes,
    both lists in the original order. `counts`: units and tasks per stratum on each side."""
    if not 0.0 < frac < 1.0:
        raise ValueError(f"B4_HOLDOUT_FRAC must be in (0, 1), got {frac}")
    units: dict[str, list] = defaultdict(list)
    for t in train_ids:
        units[group_key(bench, t)].append(t)
    ids = set(map(str, train_ids))
    outc: dict[str, list[bool]] = defaultdict(list)
    for r in h0_train:
        if str(r.get("task_id")) in ids and not r.get("error"):
            outc[group_key(bench, r["task_id"])].append(bool(r.get("success")))
    by = defaultdict(list)
    for u in units:
        by[_stratum(outc[u])].append(u)
    hold_units: set[str] = set()
    counts = {}
    for s in STRATA:
        us = sorted(by[s], key=lambda u: _rank(seed, u))
        took = [u for i, u in enumerate(us) if math.floor((i + 1) * frac) > math.floor(i * frac)]
        hold_units.update(took)
        counts[s] = {"units": len(us), "decide_units": len(took),
                     "decide_tasks": sum(len(units[u]) for u in took), "tasks": sum(len(units[u]) for u in us)}
    prop = [t for t in train_ids if group_key(bench, t) not in hold_units]
    hold = [t for t in train_ids if group_key(bench, t) in hold_units]
    return prop, hold, counts


def apply(bench: str, shared: dict, frac: float | None = None, seed: int | None = None) -> dict:
    """Move the decision part of the training tasks to the held-out side of `shared`, in place (a dict subclass that
    reads the test records late keeps doing so). Returns the log entry."""
    frac = FRAC if frac is None else frac
    seed = SEED if seed is None else seed
    tasks = shared["tasks"]
    (tr_split, tr_ids), (val_split, val_ids) = tasks["train"], tasks["val"]
    test_ids = set(map(str, (tasks.get("test") or ("", []))[1]))
    prop, hold, counts = split_ids(bench, list(tr_ids), shared["h0_train"], frac, seed)
    clash = (set(map(str, hold)) & test_ids) | (set(map(str, hold)) & set(map(str, val_ids)))
    if clash:
        raise SystemExit(f"B4_HOLDOUT: {len(clash)} training ids are also val or test ids; the protocol is broken")
    if not prop or not hold:
        raise SystemExit(f"B4_HOLDOUT: a side is empty ({len(prop)} proposer, {len(hold)} decision tasks)")
    hs = set(hold)
    # as many H0 rolls per moved task as val has, so the reference side of every gate stays balanced
    vr = max(Counter(r["task_id"] for r in shared["h0_val"]).values(), default=1)
    keep: dict = defaultdict(list)
    for r in sorted((r for r in shared["h0_train"] if r["task_id"] in hs), key=lambda r: r.get("roll", 1)):
        if len(keep[r["task_id"]]) < vr:
            keep[r["task_id"]].append(r)
    moved = [r for t in hold for r in keep[t]]
    tasks["train"] = (tr_split, prop)
    tasks["val"] = (val_split, list(val_ids) + hold)
    shared["h0_train"] = [r for r in shared["h0_train"] if r["task_id"] not in hs]
    shared["h0_val"] = list(shared["h0_val"]) + moved
    log = {"frac": frac, "seed": seed, "proposer_tasks": len(prop), "decision_tasks_added": len(hold),
           "val_tasks_now": len(tasks["val"][1]), "h0_val_runs_added": len(moved), "val_rolls": vr, "strata": counts}
    print(f"  [b4 {bench}] B4_HOLDOUT: {len(hold)} of {len(tr_ids)} training tasks decide and never propose "
          f"(strata never/mixed/always: " + ", ".join(f"{counts[s]['decide_tasks']}/{counts[s]['tasks']}"
                                                      for s in STRATA) +
          f"); held-out tasks {len(val_ids)} -> {len(tasks['val'][1])}, H0 runs +{len(moved)}", flush=True)
    return log
