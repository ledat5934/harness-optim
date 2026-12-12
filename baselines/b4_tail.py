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
"""
from __future__ import annotations

import math


def quantile(xs: list[float], q: float) -> float:
    """The q-quantile by the nearest-rank rule (no interpolation): the value at rank ceil(q*n), 1-based."""
    if not xs:
        return 0.0
    s = sorted(xs)
    return float(s[min(len(s), max(1, math.ceil(q * len(s)))) - 1])


def tail_stats(recs: list[dict], cap: int, long_steps: int | None = None) -> dict:
    """Runs, solve share, share at the step cap (steps >= cap), share over `long_steps` steps (when given), p90 and
    mean tokens. Records with an error are left out."""
    rs = [r for r in recs if not r.get("error")]
    n = len(rs)
    if not n:
        return {"n": 0}
    steps = [int(r.get("steps") or 0) for r in rs]
    tok = [float(r.get("tokens") or 0) for r in rs]
    out = {"n": n, "solve": sum(bool(r.get("success")) for r in rs) / n,
           "cap_share": sum(s >= cap for s in steps) / n, "p90_tokens": quantile(tok, 0.9),
           "mean_tokens": sum(tok) / n}
    if long_steps is not None:
        out["long_share"] = sum(s > long_steps for s in steps) / n
    return out


def tail_gate(cand: list[dict], ref: list[dict], cap: int, cap_margin: float = 0.05,
              p90_ratio: float = 2.0) -> dict:
    """The B-0043 rule: pass when cap share <= ref + cap_margin and p90 tokens <= p90_ratio * ref's. Returns the two
    statistics, the ratio and the verdict. With no runs on either side it passes (no evidence of a tail)."""
    c, r = tail_stats(cand, cap), tail_stats(ref, cap)
    if not c["n"] or not r["n"]:
        return {"pass": True, "why": "no runs on one side", "cand": c, "ref": r}
    ratio = c["p90_tokens"] / r["p90_tokens"] if r["p90_tokens"] else (math.inf if c["p90_tokens"] else 1.0)
    cap_ok = c["cap_share"] <= r["cap_share"] + cap_margin + 1e-12
    p90_ok = ratio <= p90_ratio + 1e-12
    why = [w for w, ok in (("cap share", cap_ok), ("p90 tokens", p90_ok)) if not ok]
    return {"pass": cap_ok and p90_ok, "why": ", ".join(why) or "within the tail limits", "p90_ratio": ratio,
            "cand": c, "ref": r}
