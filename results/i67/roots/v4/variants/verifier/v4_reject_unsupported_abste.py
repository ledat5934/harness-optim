"""Reject hedged finishes that do not explain why gathered evidence is inconclusive."""
from __future__ import annotations

import re

from h0.protocols import Verdict


_HEDGE = re.compile(
    r"\b(?:can(?:not|'t)|could not|couldn't|unable to|not able to|did not|didn't)"
    r"(?:\s+\w+){0,3}\s+(?:determine|find|identify|confirm|locate|verify|establish)\b"
    r"|\b(?:unknown|not known|insufficient|no (?:reliable |clear )?(?:information|evidence)|"
    r"unclear|i don['’]t know|n/?a|undetermined|not determined|not be determined)\b",
    re.IGNORECASE,
)
_CONCRETE_LIMITATION = re.compile(
    r"\b(?:because|since|although|but|however|only|limited|missing|unavailable|"
    r"conflicting|incomplete|does not|doesn't|cannot|can't|could not|couldn't|"
    r"not (?:enough|sufficient|available|provided)|no (?:source|record|result|evidence|"
    r"information|data|access|match))\b",
    re.IGNORECASE,
)


class EvidenceSpecificAbstention:
    def __init__(self, require_answer: bool = True):
        self.require_answer = require_answer

    def check(self, task, action, state, env_done):
        if env_done:
            return Verdict(True)

        if self.require_answer and action is not None and "answer" in action.args \
                and not str(action.args.get("answer") or "").strip():
            return Verdict(False, "The final answer is empty. Provide a complete final answer.")

        if action is None or action.tool != task.finish_tool:
            return Verdict(True)

        # Count completed tool calls in history, excluding the current finish attempt.
        executed = sum(
            1 for message in state.history
            if message.get("role") in ("tool", "assistant")
        )
        # The loop exposes its monotonic step count; successful evidence calls precede finish.
        new_so_far = state.notes.get("new_results", state.notes.get("new_so_far", 0))
        if new_so_far < 2:
            return Verdict(True)

        text = " ".join(str(value) for value in action.args.values())[:400]
        if not _HEDGE.search(text):
            return Verdict(True)
        if _CONCRETE_LIMITATION.search(text):
            return Verdict(True)
        return Verdict(
            False,
            "Your answer expresses uncertainty after multiple evidence results but does not say what specifically "
            "prevents resolution. Identify the searched evidence or concrete gap, then give a supported answer "
            "or a specific limitation.",
        )


def register(reg):
    reg.register(
        "verifier",
        "v4_reject_unsupported_abste",
        lambda c: EvidenceSpecificAbstention(**c),
        "Rejects hedged finishes after multiple new results unless they state a concrete evidence limitation.",
    )
