"""I-25 GATE: where a judged design helps, learned from its own FEC forks and cross-fitted by task (collab B-0033).

FEC (b4_fec) judges an edit on the saved held-out runs of the current harness H. A touched run r adds
v_r = (mean outcome of the edit's forks at the divergence point) - (H's control there); an untouched run adds 0.
A gate g is a precondition on the state where the edit first acts: the STEP_FEATURES row at the divergence point,
the same language as an edit's `when`. The gated edit `when and g` behaves as H on every run where g fails at that
point and as the edit where it holds. For an edit whose divergence is terminal (it acts after the run's last saved
response, as a guarded ending call does), the gated edit's effect on run r is therefore exactly 1{g(s_r)} * v_r,
from forks already drawn: no new run. For a live divergence it holds up to later touches inside the fork, which ran
the ungated edit.

Learning g and judging it on the same runs would overstate it. So the estimate is cross-fitted by task: tasks are
split into folds (a hash of the task id, so neither the order nor the outcomes decide the split), the gate applied
to the runs of fold j is learned on the other folds only, and each run's contribution is a held-out draw. Their mean
estimates what "learn a gate, then apply it" is worth (policy learning with cross-fitting). Candidates: "True" (the
edit as it is), "False" (never act), single-feature thresholds and, with terms=2, conjunctions of two. Learning
picks the largest sum of v over the touched runs kept (at least `min_keep` of them); ties go to the gate that keeps
more runs, then to the simpler one. Nothing here writes or reads harness text: a gate says where the edit acts, never
how it reacts (A-0041).
"""
from __future__ import annotations

import hashlib
import math
import os
from collections import defaultdict

GATE = os.environ.get("B4_GATE", "0") == "1"
FOLDS = max(2, int(os.environ.get("B4_GATE_FOLDS", "2")))
MIN_KEEP = max(1, int(os.environ.get("B4_GATE_MIN_KEEP", "3")))
TERMS = min(2, max(1, int(os.environ.get("B4_GATE_TERMS", "1"))))
N_CUTS = 5                                  # thresholds per feature
SKIP = ("is_last", "is_finish")             # constant at the point an ending call is decided


def cuts(vals, n: int = N_CUTS) -> list[float]:
    """Up to `n` thresholds between the distinct values seen: midpoints at evenly spaced ranks."""
    u = sorted(set(float(v) for v in vals))
    if len(u) < 2:
        return []
    mids = [(a + b) / 2 for a, b in zip(u, u[1:])]
    if len(mids) <= n:
        return mids
    return sorted({mids[round(i * (len(mids) - 1) / (n - 1))] for i in range(n)})


def _fmt(t: float) -> str:
    return str(int(t)) if float(t).is_integer() else f"{t:.4g}"


def atoms(rows: list[dict], n: int = N_CUTS) -> list[tuple[str, object]]:
    """Single-feature conditions `f <= t` and `f >= t` over the numeric features of `rows`."""
    feats = sorted({k for r in rows for k, v in r.items() if k not in SKIP and isinstance(v, (int, float))})
    out = []
    for f in feats:
        for t in cuts([r[f] for r in rows if isinstance(r.get(f), (int, float))], n):
            out.append((f"{f} <= {_fmt(t)}", (f, "<=", t)))
            out.append((f"{f} >= {_fmt(t)}", (f, ">=", t)))
    return out


def holds(cond, row: dict) -> bool:
    """`cond`: True, False, a (feature, op, threshold) triple, or a tuple of triples (their conjunction)."""
    if cond is True or cond is False:
        return cond
    if cond and isinstance(cond[0], tuple):
        return all(holds(c, row) for c in cond)
    f, op, t = cond
    v = row.get(f)
    if not isinstance(v, (int, float)):
        return False
    return v <= t if op == "<=" else v >= t


def gates(rows: list[dict], terms: int = TERMS, n: int = N_CUTS) -> list[tuple[str, object]]:
    """The candidates, simplest first: "True", "False", the atoms and (terms=2) conjunctions of two atoms on two
    different features."""
    a = atoms(rows, n)
    out = [("True", True), ("False", False)] + a
    if terms >= 2:
        for i, (e1, c1) in enumerate(a):
            for e2, c2 in a[i + 1:]:
                if c1[0] != c2[0]:
                    out.append((f"{e1} and {e2}", (c1, c2)))
    return out


def fit(cases: list[dict], cands: list[tuple[str, object]], min_keep: int = MIN_KEEP) -> tuple[str, object]:
    """The gate with the largest sum of v over the cases it keeps. A gate (other than "False") keeping fewer than
    `min_keep` cases is not considered. Ties: more cases kept, then the earlier candidate."""
    best, key = ("False", False), None
    for i, (expr, cond) in enumerate(cands):
        kept = [c for c in cases if holds(cond, c["row"])]
        if cond is not False and len(kept) < min(min_keep, len(cases)):
            continue
        k = (round(sum(c["v"] for c in kept), 9), len(kept), -i)
        if key is None or k > key:
            best, key = (expr, cond), k
    return best


def fold_of(task, k: int, salt: str = "") -> int:
    """The fold of a task: a hash of its id, independent of the order and of any outcome."""
    return int(hashlib.sha1(f"{salt}|{task}".encode()).hexdigest(), 16) % k


def _se(xs: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1) / n)


def _se_task(contrib: dict, n_runs: int, n_tasks: int) -> float:
    """Standard error of sum(contrib) / n_runs with tasks as independent clusters (tasks without a touched run
    contribute 0)."""
    if n_tasks < 2 or n_runs < 1:
        return 0.0
    tot = defaultdict(float)
    for (task, _), c in contrib.items():
        tot[task] += c
    s = list(tot.values()) + [0.0] * max(0, n_tasks - len(tot))
    m = sum(s) / len(s)
    return math.sqrt(len(s) / (len(s) - 1) * sum((x - m) ** 2 for x in s)) / n_runs


def crossfit(cases: list[dict], n_runs: int, n_tasks: int | None = None, k: int = FOLDS, terms: int = TERMS,
             min_keep: int = MIN_KEEP, salt: str = "") -> dict:
    """Cross-fitted effect of "learn a gate on the other folds, apply it here" (module doc).

    cases: the touched runs, [{"task": task id, "run": saved run id, "v": float, "row": STEP_FEATURES at the
    divergence point}]. Untouched runs add 0 and enter only through `n_runs` (all faithful saved runs) and `n_tasks`.
    Returns {"delta", "se" (runs independent, as b4_fec.estimate), "se_task" (tasks as clusters), "W", "L",
    "kept": touched runs where the applied gate held, "folds": [{"gate", "train", "test", "kept"}],
    "gate": the gate learned on all cases, "plain": the edit's own estimate {"delta", "se"}}."""
    n_runs = max(n_runs, len(cases))
    contrib, folds = {}, []
    for j in range(k):
        test = [c for c in cases if fold_of(c["task"], k, salt) == j]
        train = [c for c in cases if fold_of(c["task"], k, salt) != j]
        expr, cond = fit(train, gates([c["row"] for c in train], terms), min_keep) if train else ("False", False)
        kept = 0
        for c in test:
            h = holds(cond, c["row"])
            kept += h
            contrib[(c["task"], c["run"])] = c["v"] if h else 0.0
        folds.append({"gate": expr, "train": len(train), "test": len(test), "kept": kept})
    vals = list(contrib.values()) + [0.0] * (n_runs - len(contrib))
    plain = [c["v"] for c in cases] + [0.0] * (n_runs - len(cases))
    final = fit(cases, gates([c["row"] for c in cases], terms), min_keep)[0] if cases else "False"
    return {"delta": round(sum(vals) / n_runs, 4), "se": round(_se(vals), 4),
            "se_task": round(_se_task(contrib, n_runs, n_tasks or 0), 4) if n_tasks else None,
            "W": sum(v > 1e-9 for v in vals), "L": sum(v < -1e-9 for v in vals),
            "kept": sum(f["kept"] for f in folds), "folds": folds, "gate": final,
            "plain": {"delta": round(sum(plain) / n_runs, 4), "se": round(_se(plain), 4)}}


def passes(res: dict, z: float) -> bool:
    """The rule: the cross-fitted estimate clears z standard errors (the larger of the two SEs when the task-
    clustered one is known), and the gate learned on all cases narrows the edit: "True" would be the edit FEC
    already judged, "False" no edit."""
    se = max(res["se"], res.get("se_task") or 0.0)
    return res["gate"] not in ("True", "False") and res["delta"] - z * se > 1e-9


def state_row(rows: list[dict], k: int) -> dict:
    """The STEP_FEATURES row a trigger tested where an edit first acts, `k` = actions the saved run had executed
    there (b4_fec.change_step): the row of action k (for a terminal divergence, the last row: the ending call as it
    is decided), or {} before any action."""
    if not rows or k < 1:
        return {}
    return rows[min(k, len(rows)) - 1]
