"""I-44 CORE-GUARD (B4_CORE_GUARD, default off): a core-round edit whose precondition the pipeline measured is built
as a guarded response (I-18 GUARD): the pipeline writes WHERE it acts (its `when`, tested by the runtime that measured
it), the model writes only WHAT it does there.

Why: a core edit is free code that must test its own precondition, and on TB2 it often does not. In the logs on B's
branch, 14 of 64 TB2 core candidates (22%; AppWorld 17/144, BCP 3/73) changed fewer than a quarter of the share of
saved runs in which their own measured precondition holds, after the REACH rewrites, and all 14 ended INEFFECTIVE.
In A's b4tb2v9 round 1, 4 of 5 candidates ended UNTESTABLE that way: preconditions true on 9 to 76 of 76 saved runs,
code that changed 1 or 2 of 60. What those rounds tested was the builder's reading of a condition, not the
hypothesis. A guarded response changes, by construction, the runs where its trigger holds (from the first request
after the step where it first holds, and at ending calls where it holds).

It is a fallback, not the default build: in b4B8 only 1 of 10 core candidates fell short (the other free-code builds
changed 0.9 to 1.3 times the share of runs where their precondition holds), and those keep the free-code build,
which can restructure the loop. Only a build that changed fewer than REACH_MIN of that share is built once more as
a guarded response, and the guarded build is kept only if it changed more runs. A free-code build that changed no
run at all (DEAD CODE: 13% of core verdicts on BCP, 20% on AppWorld, none on TB2) gets the same second build.

Only edits a reaction can express are converted: it can change each request to the model and refuse a call that
would end the run, and with B4_REACT_CTX make helper model calls. Edits that change which tools exist or how a call
is executed keep the free-code path, and so does an acceptance edit on a benchmark without a finish tool.
Nothing here names a benchmark, a task or a tool.
"""
from __future__ import annotations

import os

from baselines import b4_guard as GD

ON = os.environ.get("B4_CORE_GUARD", "0") == "1"
REACH_MIN = float(os.environ.get("B4_CORE_GUARD_REACH", "0.5"))  # share of the precondition's share of runs
# kinds a reaction expresses through requests and ending calls (b4_comp.EDIT_TYPES)
REQUEST_KINDS = ("context", "working notes", "acceptance", "control", "tool results")
CTX_KINDS = ("helper call", "restart", "phases")  # need the reaction's helper model call (B4_REACT_CTX)


def eligible(cand: dict, fin: str | None, ctx: bool | None = None) -> bool:
    """A core edit the guard can carry: a measured step precondition that holds on some saved run, and a kind a
    reaction can express."""
    ctx = GD.CTX if ctx is None else ctx
    w = cand.get("when_obs") or {}
    if cand.get("guard") or not str(cand.get("when") or "").strip() or not w.get("runs"):
        return False
    kind = cand.get("edit_type")
    if kind not in REQUEST_KINDS and not (ctx and kind in CTX_KINDS):
        return False
    return not ((kind == "acceptance" or cand.get("slot") == "verifier") and not fin)


def convert(cand: dict, fin: str | None, ending: dict | None = None, on: bool | None = None) -> bool:
    """Make `cand` a guarded response in place (its slot becomes agent_loop; the slot it was proposed for is kept as
    `core_slot`). Returns whether it was converted."""
    if not (ON if on is None else on) or not eligible(cand, fin):
        return False
    g = GD.spec(cand, {}, fin, ending, ())
    if g is None:
        return False
    cand["core_slot"], cand["guard"], cand["slot"] = cand.get("slot"), g, "agent_loop"
    return True


def revert(cand: dict) -> None:
    """Undo `convert`: the free-code edit as it was proposed."""
    if cand.get("guard"):
        cand["slot"] = cand.pop("core_slot", None) or cand["slot"]
        cand.pop("guard", None)


def short(dmap: dict, when_obs: dict | None, reach_min: float | None = None) -> bool:
    """The build changed a smaller share of the replayed runs than REACH_MIN of the share of saved runs where its
    precondition holds (shares, so that the two counts need not come from the same set of runs)."""
    w = when_obs or {}
    if not w.get("runs") or not w.get("n_runs") or not dmap.get("n"):
        return False
    rm = REACH_MIN if reach_min is None else reach_min
    return dmap.get("touched", 0) / dmap["n"] < rm * w["runs"] / w["n_runs"]


def fallback(b: dict, cand: dict, fin: str | None, rebuild, reject=Exception, on: bool | None = None) -> dict:
    """`b`: the free-code build of `cand`. When it falls short of its own precondition and a reaction can express
    the edit, build it once more as a guarded response (`rebuild()`, which may raise `reject`) and keep whichever
    build changed more runs; `cand` is left as the kept build was made."""
    if not (ON if on is None else on) or cand.get("guard") or not short(b["map"], cand.get("when_obs")):
        return b
    if not convert(cand, fin, on=True):
        return b
    try:
        g = rebuild()
    except reject:
        g = None
    if g is not None and g["map"].get("touched", 0) > b["map"].get("touched", 0):
        cand["guard_fallback"] = {"free": b["map"].get("touched", 0), "guarded": g["map"]["touched"],
                                  "n": g["map"].get("n")}
        return g
    revert(cand)
    return b


def rescue(cand: dict, fin: str | None, rebuild, reject=Exception, on: bool | None = None) -> dict | None:
    """A free-code build of `cand` changed no saved run (DEAD CODE): build it once as a guarded response. The build,
    or None (and `cand` as it was proposed) when the edit cannot be guarded or the guarded build fails too."""
    if not (ON if on is None else on) or cand.get("guard") or not convert(cand, fin, on=True):
        return None
    try:
        g = rebuild()
    except reject:
        revert(cand)
        return None
    cand["guard_fallback"] = {"free": 0, "guarded": g["map"].get("touched", 0), "n": g["map"].get("n")}
    return g
