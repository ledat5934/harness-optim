"""Reject a hedged finish once when enough step budget remains."""
from __future__ import annotations

import re

from h0.protocols import Verdict


_HEDGE_PATTERNS = (
    re.compile(
        r"\b(?:cannot|can't|could not|couldn't|unable to|not able to|did not|didn't)"
        r"(?:\s+\w+){0,3}\s+(?:determine|find|identify|confirm|locate|verify|establish)\b",
        re.I,
    ),
    re.compile(
        r"\bunknown\b|\bnot known\b|\binsufficient\b|"
        r"\bno\s+(?:(?:reliable|clear)\s+)?(?:information|evidence)\b|"
        r"\bunclear\b|\bi\s+don['’]t\s+know\b|\bn/?a\b|\bundetermined\b|"
        r"\bnot\s+(?:be\s+)?determined\b",
        re.I,
    ),
)


class RejectUnsupportedHedge:
    def __init__(self, registry):
        self._registry = registry
        self._delegate = None

    def check(self, task, action, state, env_done):
        if self._delegate is None:
            self._delegate = self._registry.instantiate("verifier", "default", {})

        if (
            not env_done
            and action is not None
            and action.tool == task.finish_tool
            and not state.notes.get("c5_hedge_refused", False)
            and task.max_steps - state.step > 2
        ):
            submitted = " ".join(str(value) for value in action.args.values())[:400]
            hedged = not submitted.strip() or any(
                pattern.search(submitted) for pattern in _HEDGE_PATTERNS
            )
            if hedged:
                state.notes["c5_hedge_refused"] = True
                return Verdict(
                    False,
                    "This answer was not accepted because it indicates the answer is unknown or undetermined. "
                    "Use the remaining steps to investigate, then submit your best answer.",
                )

        return self._delegate.check(task, action, state, env_done)


def register(reg):
    reg.register(
        "verifier",
        "c5_reject_unsupported_hedge",
        lambda c: RejectUnsupportedHedge(reg),
        "Reject a hedged finish once while more than two steps remain; otherwise use the default verifier.",
    )
