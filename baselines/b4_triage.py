"""B4 I-37 TRIAGE: later held-out rolls only where they can move a comparison (B4_TRIAGE, default off).

A bake-off or race runs every contender on every held-out task, BAKE_ROLLS times. On a task where the incumbent's
saved outcomes never vary and the contender's first roll matched them, a second roll repeats a known value unless
the contender itself is random there. Offline (scripts/triage_offline.py), in TB2 bake-offs: B's b4B8, 23 of 28
tasks were concordant after roll 1 for the lessons contender and 1 of those 23 changed on roll 2; A's b4tb2v8, 44 of
90 contender-task pairs were concordant and 1 changed.

TRIAGE keeps roll 1 everywhere and runs roll k >= 2 of a contender on a task only when
  - the incumbent's outcomes on it are mixed, or
  - the contender's rolls so far are not all equal to the incumbent's constant outcome, or
  - it falls in the audit share B4_TRIAGE_AUDIT of the other tasks (seeded by contender, task and roll),
and scores a contender by the mean over tasks of its per-task mean outcome (a task run once counts once, as in a
balanced design). The audit's flip count, reported with the result, is the error bound of reusing roll 1 elsewhere.
The pipeline decides as before on these scores; nothing is admitted on a triaged comparison that the rule would not
admit on the same numbers.
"""
from __future__ import annotations

import hashlib
import os
import random

ON = os.environ.get("B4_TRIAGE", "0") == "1"
AUDIT = float(os.environ.get("B4_TRIAGE_AUDIT", "0.2"))


def task_mean(rows: dict) -> float:
    """Mean over tasks of the per-task mean outcome; tasks with no outcome are skipped."""
    vals = [sum(v) / len(v) for v in rows.values() if v]
    return sum(vals) / len(vals) if vals else 0.0


def constant(vals) -> float | None:
    """The incumbent's outcome on a task when all its saved outcomes agree, else None."""
    vals = list(vals)
    return vals[0] if vals and all(v == vals[0] for v in vals) else None


def informative(inc_vals, cand_vals) -> bool:
    """Whether another roll of the contender on this task can move the comparison."""
    c = constant(inc_vals)
    return c is None or any(v != c for v in cand_vals)


def audited(key: str, share: float) -> bool:
    """Deterministic audit draw for (contender, task, roll)."""
    return int(hashlib.sha1(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < share


def plan(task_ids, inc: dict, got: dict, cand: str, roll: int, share: float = AUDIT) -> list:
    """The tasks of roll `roll` (0-based) for contender `cand`: all on the first roll, then informative tasks and the
    audit share. `inc`: task -> incumbent outcomes; `got`: task -> the contender's outcomes so far."""
    if roll == 0:
        return list(task_ids)
    return [t for t in task_ids if informative(inc.get(t, ()), got.get(t, ()))
            or audited(f"{cand}:{t}:{roll}", share)]


def simulate(rows: dict, inc: dict, share: float, rng: random.Random) -> tuple[dict, int, dict]:
    """Offline: replay a full design (`rows`: task -> outcomes by roll) under TRIAGE with a random audit draw.
    Returns (kept outcomes by task, runs used, {"audited", "audit_flips"})."""
    kept = {t: v[:1] for t, v in rows.items() if v}
    st = {"audited": 0, "audit_flips": 0}
    rolls = max((len(v) for v in rows.values()), default=0)
    for k in range(1, rolls):
        for t, v in rows.items():
            if len(v) <= k:
                continue
            if informative(inc.get(t, ()), kept[t]):
                kept[t].append(v[k])
            elif rng.random() < share:
                st["audited"] += 1
                st["audit_flips"] += int(v[k] != kept[t][0])
                kept[t].append(v[k])
    return kept, sum(len(v) for v in kept.values()), st
