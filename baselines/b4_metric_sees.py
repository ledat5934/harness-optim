"""I-43 METRIC-SEES (B4_STRUCT_FEATS, default off): behaviour measures that do not depend on the names a built
component gives its own events, and revision feedback that tells a blind measure from an inert component.

Why: b4B8 round 2 c8 refused the first final answer exactly as designed (every branch ran one agent call past the
saved run's end; the component logged its own event `verification_required`), but `finish_rejects` counted only
`verifier_reject` events. The probe read 0 -> 0 on all 12 pairs, the verdict said the code did not cause the
behaviour, and the revision was told the behaviour never appeared. Its outcome was W0/L0, so the right verdict was
REFUTED (behaviour changed as predicted, success did not), and that is what its history should have said.

(a) `finish_rejects(ev, fin)`: final-answer requests of the agent that were not executed (the run went on after
    them), or the harness's own refusal events, whichever is larger. Structural: no event name is assumed.
(b) `blind(sh, recs, beh)`: a measure built on what the harness records about itself (`RECORDED`: refusals, its own
    model calls) read the same value on every pair although at least `MIN_PAIRS` branches ran live from their fork
    (they did diverge from their saved runs). The revision is then told that the measure does not see what the
    component does, and how the recorder makes it visible, not that the component is inert. A flat measure of what
    the agent does (actions, answers, a judge's reading) stays a null result: those see any change in the run.
Both only change how the pipeline measures and what it tells its own builder; nothing reaches the harness.
On the saved H0 runs (TB2 281, BCP 280, AppWorld 339) (a) equals the old count on every run.
"""
from __future__ import annotations

import os
import re

ON = os.environ.get("B4_STRUCT_FEATS", "0") == "1"
MIN_PAIRS = 3  # live branches needed before a flat measure is called blind
RECORDED = ("finish_rejects", "check_calls")  # features that see only what the harness records


def call_names(e: dict) -> list[str]:
    """Tool names an agent model call asked for (native tool calls: function.name, or name)."""
    out = []
    for t in e.get("tool_calls") or []:
        if not isinstance(t, dict):
            continue
        f = t.get("function") if isinstance(t.get("function"), dict) else {}
        n = f.get("name") or t.get("name")
        if n:
            out.append(str(n))
    return out


def finish_requests(ev: list[dict], fin: str | None) -> int:
    """Agent model calls (not the harness's own check calls) that asked for the final-answer tool."""
    if not fin:
        return 0
    return sum(1 for e in ev if e.get("type") == "llm" and "check" not in e and fin in call_names(e))


def finish_rejects(ev: list[dict], fin: str | None) -> int:
    """Final answers refused before one was accepted: the harness's refusal events, or the agent's final-answer
    requests that were not executed, whichever is larger."""
    own = sum(1 for e in ev if e.get("type") == "verifier_reject")
    if not fin:
        return own
    done = sum(1 for e in ev if e.get("type") == "step" and e.get("tool") == fin)
    return max(own, finish_requests(ev, fin) - done)


def recorded(beh: str) -> list[str]:
    """The `RECORDED` features a behaviour expression reads."""
    return [f for f in RECORDED if re.search(rf"\b{f}\b", str(beh or ""))]


def blind(sh: dict, recs: list[dict], beh: str) -> bool:
    """A measure of recorded events did not move on any pair, although enough branches ran live from their fork."""
    if not recorded(beh) or not sh or sh.get("n", 0) < MIN_PAIRS or (sh.get("as_predicted", 0) + sh.get("opposite", 0)) > 0:
        return False
    live = {x.get("trajectory_path") for x in recs
            if x.get("live") and x.get("branched") and not x.get("error") and x.get("trajectory_path")}
    return len(live) >= MIN_PAIRS


def feedback(touched: int, n: int, sh: dict, beh: str) -> str:
    """Revision feedback for a blind measure: what the recorder needs to see the component."""
    how = {"finish_rejects": "if the component refuses a final answer, record each refusal as the current loop does, "
                             "with `rec.note(\"verifier_reject\", feedback=..., step=state.step)`",
           "check_calls": "if the component makes model calls of its own, record each with "
                          "`rec.llm(resp, step=state.step, check=\"<purpose>\")`"}
    tips = "; ".join(how[f] for f in recorded(beh))
    return (f"The component ran and changed {touched} of {n} saved runs, and every branch went on differently from its "
            f"saved run, but the measure `{beh}` read the same value on all {sh.get('n')} pairs ({sh.get('before')} -> "
            f"{sh.get('after')}): it counts only what the harness records, so it does not see what the component does. "
            f"{tips[:1].upper() + tips[1:]}.")
