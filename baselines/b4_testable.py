"""B4 I-38 TESTABLE: spend code and branches only on a hypothesis whose behaviour can still move (B4_TESTABLE, off).

The behaviour probe of a core-round candidate (`b4_comp.trial`) forks touched saved runs and counts the pairs where
the predicted metric moved the stated way against the pairs where it moved the other way (sign test, net pairs
>= SHIFT_MARGIN and p <= SHIFT_ALPHA). A pair can only move the stated way when its saved run is not already at the
metric's bound in that direction: a run outside a failure cluster cannot leave it, a run with no repeated call
cannot repeat less. When fewer such runs exist than the fewest discordant pairs that could ever pass the test, the
behaviour part of the probe cannot pass whatever the code does, yet a failed probe is followed by a revision told
"the behaviour it was meant to cause did not appear" (a second build and probe), and the candidate is filed
"INEFFECTIVE: the code did not cause the behaviour", which it does not show.

Two free checks, both counts on saved runs of the current harness (nothing about the response is written here):
  - stage 0 (with the precondition gate `check_when`): among the runs where the precondition holds, the runs whose
    metric is not at its bound in the predicted direction must number at least `need()`. Otherwise the hypothesis
    is rejected with what was measured, and the proposer answers again with it in hand, as for a precondition found
    on too few runs;
  - after the build: the same count over the runs the code changed in the dry replay. Below `need()` the probe
    still runs (wins alone can carry an edit past it), but when it fails there is no revision and the verdict is
    UNTESTABLE, not INEFFECTIVE; like DEAD CODE the candidate then leaves its slot to the next hypothesis.

The probe order is NOT changed to put runs with room first: the probe compares each branch with the saved run it
forks, and choosing saved runs by their own metric value makes that comparison regress toward the mean under no
effect (a false shift). Counting does not choose.

Bounds: a metric whose saved values are all 0 or 1 is read as binary, bounds [0, 1]; any other metric is bounded
below by its least saved value and unbounded above. A failure-cluster measure (`mode:`) is judged per run on
branches only: the runs filed in the cluster undercount it (b4B8: 3 filed among 28 forked runs, 8 judged), so its
room is not counted and only the runs where it can act count.
"""
from __future__ import annotations

import math
import os

TESTABLE = os.environ.get("B4_TESTABLE", "0") == "1"
EPS = 1e-9


def sign_p(w: int, l: int) -> float:
    """One-sided sign test, as b4_branch.sign_p."""
    n = w + l
    return 1.0 if n == 0 else sum(math.comb(n, i) for i in range(w, n + 1)) / 2 ** n


def need(margin: int, alpha: float, cap: int = 64) -> int:
    """The fewest discordant pairs that can pass the probe's shift test: d >= margin and sign_p(d, 0) <= alpha."""
    for d in range(1, cap + 1):
        if d >= margin and sign_p(d, 0) <= alpha:
            return d
    return cap + 1


def bounds(values: list[float | None], binary: bool | None = None) -> tuple[float, float]:
    """(low, high) of a metric from its saved values (None ignored)."""
    vs = [v for v in values if v is not None]
    if binary is None:
        binary = bool(vs) and all(v in (0.0, 1.0) for v in vs)
    if binary:
        return 0.0, 1.0
    return (min(vs) if vs else 0.0), math.inf


def room(v: float | None, direction: str, lo: float, hi: float) -> bool:
    """Can a run with metric value v move in `direction` ('up' / 'down') within (lo, hi)?"""
    if v is None:
        return False
    return v < hi - EPS if direction == "up" else v > lo + EPS


def count(values: list[float | None], mask: list[bool], direction: str, lo: float, hi: float) -> int:
    """Runs where `mask` holds (the precondition, or the code changed the run) and the metric has room."""
    return sum(1 for v, m in zip(values, mask) if m and room(v, direction, lo, hi))


def holds(rows: list[dict], test) -> bool:
    """Does the step-level precondition hold at some call of a run? `test(row)` may raise: that row does not count."""
    for f in rows:
        try:
            if test(f):
                return True
        except Exception:
            pass
    return False


def stage0(behaviour: str, direction: str, values: list[float | None], mask: list[bool], k: int,
           binary: bool | None = None) -> dict:
    """The stage-0 count. `values`: the metric on every saved run; `mask`: where the precondition holds.
    Raises ValueError (the proposer's repair message) when fewer than k runs could show the change."""
    lo, hi = bounds(values, binary)
    n_when = sum(1 for m in mask if m)
    n = count(values, mask, direction, lo, hi)
    out = {"room": n, "when_runs": n_when, "need": k, "low": lo, "high": None if hi == math.inf else hi}
    if n < k:
        edge = (f"already at {lo:g}" if direction == "down" else f"already at {hi:g}")
        raise ValueError(f"the behaviour `{behaviour}` can go {direction} in only {n} of the {n_when} saved runs "
                         f"where the precondition holds (in the others it is {edge}); the behaviour probe needs at "
                         f"least {k} runs where it can move to tell a change from noise. Pick a behaviour that "
                         "varies in the runs where the precondition holds, or a precondition that holds where it "
                         "varies")
    return out


def after_build(values: list[float | None], touched: list[bool], direction: str, k: int, all_values=None,
                binary: bool | None = None) -> dict:
    """The post-build count over the runs the code changed in the dry replay. `all_values` (default `values`) fixes
    the bounds from every saved run, not only the touched ones."""
    lo, hi = bounds(all_values if all_values is not None else values, binary)
    n = count(values, touched, direction, lo, hi)
    return {"room": n, "touched": sum(1 for t in touched if t), "need": k, "ok": n >= k}


def verdict(chk: dict, t: dict | None = None) -> str:
    won = f" ({t['W']} wins / {t['L']} losses on its branches, too few to carry it)" if t else ""
    return (f"UNTESTABLE: the code changed {chk['touched']} saved runs, and the behaviour can move the predicted way "
            f"in only {chk['room']} of them; the probe needs {chk['need']}{won}. Not revised; the hypothesis itself "
            "is untested")
