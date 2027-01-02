"""verifier/giveup_gate (B4 v13): refuse a final answer whose own words say the task was not done, while budget is left.

Precondition, read from the run itself: the finish call's arguments, or the agent's last messages before it, say that
part of the task could not be done ("could not", "unable", "was not able", "not created", "placeholder", ...), and
more than `min_left` steps remain. Action: the finish is refused (at most `refusals` times per episode) with a
request to find another way to what is missing, produce the result and check it. Otherwise the wrapped verifier
decides. Whether the rule is worth trying at all is measured on the saved training runs (b4_comp.giveup_signal): the
words must mark failed runs much more often than successful ones.
"""
from __future__ import annotations

import json
import re

from h0.protocols import Verdict

GIVEUP = re.compile(
    r"\b(?:can(?:no|['’])t|could(?:n['’]t| not)|unable to|(?:was|were)(?:n['’]t| not) able|"
    r"(?:has|have|was|were|is|are)(?:n['’]t| not) (?:been )?(?:created|implemented|completed|produced|generated|"
    r"verified|found|determined|identified)|not (?:possible|feasible)|infeasible|did not (?:complete|finish|create|"
    r"produce|verify|find)|placeholder)\b", re.I)

MESSAGE = ("your answer says part of the task was not done (\"{quote}\"), and steps are still left. Do not stop at "
           "the first obstacle: find another way to what is missing (other sources, other tools or methods available "
           "to you, or deriving it yourself from what you already have), produce the requested result, and check it. "
           "Finish when the result is in place, or when those other ways have failed too.")


def end_text(action, history, last: int = 2) -> str:
    """The finish call's arguments and the agent's last `last` messages (the words the precondition reads)."""
    said = [str(m.get("content") or "") for m in history if m.get("role") == "assistant"][-last:]
    return json.dumps(action.args if action is not None else {}, ensure_ascii=False) + "\n" + "\n".join(said)


def quote(text: str, m: re.Match, width: int = 60) -> str:
    s = text[max(0, m.start() - width // 2): m.end() + width // 2]
    return " ".join(s.replace('"', "'").split())


class GiveUpGate:
    def __init__(self, base, refusals: int = 2, min_left: int = 10):
        self.base, self.refusals, self.min_left = base, int(refusals), int(min_left)

    def check(self, task, action, state, env_done):
        if (not env_done and action is not None and task.finish_tool and action.tool == task.finish_tool
                and state.notes.get("giveup_refusals", 0) < self.refusals
                and task.max_steps - state.step > self.min_left):
            text = end_text(action, state.history)
            m = GIVEUP.search(text)
            if m:
                state.notes["giveup_refusals"] = state.notes.get("giveup_refusals", 0) + 1
                return Verdict(False, MESSAGE.format(quote=quote(text, m)))
        return self.base.check(task, action, state, env_done)


def register(reg):
    reg.register("verifier", "giveup_gate",
                 lambda c: GiveUpGate(reg.instantiate("verifier", c.get("base", "default"), c.get("base_config", {})),
                                      refusals=c.get("refusals", 2), min_left=c.get("min_left", 10)),
                 "Refuses a final answer that says the task was not done while more than `min_left` steps remain "
                 "(at most `refusals` times), asking for another way to the missing part; otherwise the wrapped "
                 "verifier decides.",
                 config_schema={"base": "str", "base_config": "dict", "refusals": "int (default 2)",
                                "min_left": "int (default 10)"})
