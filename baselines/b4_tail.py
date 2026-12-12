"""Cost-tail measurement for B4's adoption gates (collab A-0057 I-26, B-0043, B-0050). Helpers only: no gate here
changes a decision unless a caller uses `tail_gate`.

A response can raise the solve rate and also add a long tail of runs that hit the step cap and spend many times
the usual tokens. On AppWorld, the harness adopted in b4v8i had a val p90 of 2.24x the incumbent's tokens. On TB2,
B4 v17's test runs over 40 steps were 18% of runs, took 65% of the tokens, and solved 5 of 29. Every acceptance gate
so far reads only the solve rate.

Here the tail is read from run records the pipeline already has (`steps`, `tokens`), under the rule fixed before
any analysis (B-0043):
  - a candidate passes when its share of runs at the step cap is at most the reference's plus `cap_margin` (0.05);
  - and its p90 of tokens per run is at most `p90_ratio` (2.0) times the reference's.
The tail, not the median, is gated: a response that lengthens every run a little is not what costs.
Both sides should be runs of the same tasks (a fork's pair, or full runs of one task set), so the gate compares like
with like. Nothing here reads task text or writes into a harness.

B4_COST_GATE=1 (default off) puts the rule into SIGBOOST's adoption (b4_comp): a response that beat its reference on
the held-out tasks counts as a winner only if its cost tail passes, and a stack is adopted only if its own does. Its
held-out runs are compared with the current harness's on the same tasks, every task weighing the same on both sides
(`judge`); a response judged footprint-exactly (FEC) is compared on the saved runs it was judged on: each saved run
against the run the response would have in its place, the untouched run itself or its first usable fork (`fec_pair`,
as I-23's inheritance). A fork replays the saved prefix, so its steps and tokens count the whole run. A run is at the
cap when it used the last step its task allowed (the budget the trajectory's task event records). No new run is
made: the gate reads runs the pipeline already has. B4_COST_CAP_MARGIN (0.05) and B4_COST_P90_RATIO (2.0) are the
B-0043 limits.
"""
from __future__ import annotations

import json
import math
import os
from collections import Counter
from pathlib import Path

COST_GATE = os.environ.get("B4_COST_GATE", "0") == "1"
CAP_MARGIN = float(os.environ.get("B4_COST_CAP_MARGIN", "0.05"))
P90_RATIO = float(os.environ.get("B4_COST_P90_RATIO", "2.0"))


def quantile(xs: list[float], q: float) -> float:
    """The q-quantile by the nearest-rank rule (no interpolation): the value at rank ceil(q*n), 1-based."""
    if not xs:
        return 0.0
    s = sorted(xs)
    return float(s[min(len(s), max(1, math.ceil(q * len(s)))) - 1])


def wquantile(pairs: list[tuple[float, float]], q: float) -> float:
    """The q-quantile of (value, weight) pairs by the nearest-rank rule: the smallest value whose cumulative weight
    reaches q of the total. With equal weights it is `quantile`."""
    ps = sorted((float(v), float(w)) for v, w in pairs if w > 0)
    if not ps:
        return 0.0
    tot, acc = sum(w for _, w in ps), 0.0
    for v, w in ps:
        acc += w
        if acc >= q * tot - 1e-9 * tot:
            return v
    return ps[-1][0]


def tail_stats(recs: list[dict], cap, long_steps: int | None = None, balanced: bool = False) -> dict:
    """Runs, solve share, share at the step cap (steps >= cap; `cap` may be a function of the record, None meaning
    no cap known), share over `long_steps` steps (when given), p90 and mean tokens. Records with an error are left
    out. `balanced`: every task weighs the same (each run 1 / its task's runs), so a task run more often on one side
    does not move the statistics."""
    rs = [r for r in recs if not r.get("error")]
    n = len(rs)
    if not n:
        return {"n": 0}
    per = Counter(r.get("task_id") for r in rs)
    wt = [1.0 / per[r.get("task_id")] if balanced else 1.0 for r in rs]
    tot = sum(wt)
    steps = [int(r.get("steps") or 0) for r in rs]
    tok = [float(r.get("tokens") or 0) for r in rs]
    caps = [cap(r) if callable(cap) else cap for r in rs]

    def share(flags):
        return sum(w for w, f in zip(wt, flags) if f) / tot
    out = {"n": n, "solve": share(bool(r.get("success")) for r in rs),
           "cap_share": share(c is not None and s >= c for s, c in zip(steps, caps)),
           "p90_tokens": wquantile(list(zip(tok, wt)), 0.9), "mean_tokens": sum(t * w for t, w in zip(tok, wt)) / tot}
    if balanced:
        out["tasks"] = len(per)
    if long_steps is not None:
        out["long_share"] = share(s > long_steps for s in steps)
    return out


def tail_gate(cand: list[dict], ref: list[dict], cap, cap_margin: float = 0.05,
              p90_ratio: float = 2.0, balanced: bool = False) -> dict:
    """The B-0043 rule: pass when cap share <= ref + cap_margin and p90 tokens <= p90_ratio * ref's. Returns the two
    statistics, the ratio and the verdict. With no runs on either side it passes (no evidence of a tail)."""
    c, r = tail_stats(cand, cap, balanced=balanced), tail_stats(ref, cap, balanced=balanced)
    if not c["n"] or not r["n"]:
        return {"pass": True, "why": "no runs on one side", "cand": c, "ref": r}
    ratio = c["p90_tokens"] / r["p90_tokens"] if r["p90_tokens"] else (math.inf if c["p90_tokens"] else 1.0)
    cap_ok = c["cap_share"] <= r["cap_share"] + cap_margin + 1e-12
    p90_ok = ratio <= p90_ratio + 1e-12
    why = [w for w, ok in (("cap share", cap_ok), ("p90 tokens", p90_ok)) if not ok]
    return {"pass": cap_ok and p90_ok, "why": ", ".join(why) or "within the tail limits", "p90_ratio": ratio,
            "cand": c, "ref": r}


_CAPS: dict = {}  # (benchmark, task) -> its step budget, read once


def run_cap(rec: dict) -> int | None:
    """The step budget of the run's task: `max_steps` of the task event its trajectory opens with (None if unknown)."""
    key = (rec.get("benchmark"), rec.get("task_id"))
    if key not in _CAPS:
        cap = None
        try:
            ev = json.loads(Path(rec["trajectory_path"]).read_text(encoding="utf-8")).get("events", [])
            cap = next((int(e["max_steps"]) for e in ev if e.get("type") == "task" and e.get("max_steps")), None)
        except Exception:
            cap = None
        if cap is None:
            return None  # not cached: another run of the task may have it
        _CAPS[key] = cap
    return _CAPS[key]


def at_cap(rec: dict) -> int | None:
    """The step count at which a run used its task's last step (the episode's step count stops one short of the
    budget: on TB2, budget 100, the longest runs end at 99)."""
    cap = run_cap(rec)
    return None if cap is None else cap - 1


def fec_pair(srcs: list[dict], dry: list[dict], forks: list[dict]) -> tuple[list[dict], list[dict]]:
    """A design judged footprint-exactly, on the saved runs `srcs` it was judged on: (the run it would have in place
    of each saved run, the saved runs). A saved run its dry replay did not branch on stays as it is; one it branched
    on is replaced by its first usable fork. A run whose replay was unfaithful or errored, or that has no usable
    fork, is left out of both sides (the rule of b4_comp.inherit_runs)."""
    by = {x.get("fork_of"): x for x in dry}
    first = {}
    for r in sorted(forks, key=lambda r: int(r.get("k") or 0)):
        if r.get("branched") and not r.get("error") and not r.get("unfaithful"):
            first.setdefault(r.get("fork_of"), r)
    cand, ref = [], []
    for x in srcs:
        d = by.get(x.get("trajectory_path"))
        if d is None or d.get("unfaithful") or d.get("error") or x.get("error"):
            continue
        y = first.get(x.get("trajectory_path")) if d.get("branched") else x
        if y is None:
            continue
        cand.append({**y, "task_id": x.get("task_id"), "benchmark": x.get("benchmark"),
                     "trajectory_path": y.get("trajectory_path") or x.get("trajectory_path")})
        ref.append(x)
    return cand, ref


def judge(cand: list[dict], ref: list[dict]) -> dict:
    """B4_COST_GATE: the B-0043 rule on the tasks both sides ran, every task weighing the same."""
    ids = {r.get("task_id") for r in cand if not r.get("error")} & {r.get("task_id") for r in ref if not r.get("error")}
    return tail_gate([r for r in cand if r.get("task_id") in ids], [r for r in ref if r.get("task_id") in ids],
                     at_cap, CAP_MARGIN, P90_RATIO, balanced=True)


def brief(g: dict) -> dict:
    """What a log keeps of a verdict."""
    out = {"pass": g["pass"], "why": g["why"]}
    if "p90_ratio" in g:
        out["p90_ratio"] = round(g["p90_ratio"], 3)
    for side in ("cand", "ref"):
        st = g.get(side) or {}
        out[side] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in st.items()
                     if k in ("n", "tasks", "cap_share", "p90_tokens")}
    return out
