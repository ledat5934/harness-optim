"""agent_loop/end_giveup (B4 v13): the give-up gate of verifier/giveup_gate, for benchmarks whose episodes end through
an environment action instead of a finish tool.

There the verifier only hears about the ending after the environment has closed the episode, so the rule sits in the
agent loop, in front of the environment. The ending action is `signature` = {"tool": name, "token": identifier}: a
call to `tool` whose arguments contain `token` (B4 reads it from how its saved training runs ended,
b4_comp.end_signature).

Precondition, read from the run itself: the ending call is about to run, more than `min_left` steps remain, and its own
words say part of the task was not done: the agent's last two messages or the call's arguments match the give-up
words, or the call's arguments carry a string literal from `literals` (literals that, in the saved training runs,
appeared only in ending calls of failed runs; b4_comp.fail_literals). Action: the call is not run (at most
`refusals` times per episode), and the agent is asked to re-check the obstacle and find another way. Otherwise the
call runs. On a benchmark with a finish tool, or without a signature, this is the wrapped loop unchanged. Nothing
here names a benchmark.
"""
from __future__ import annotations

import json
import re

from benchmarks.common import StepResult

# the same words as verifier/giveup_gate.GIVEUP (tests/test_b4_giveup.py checks they stay equal)
GIVEUP = re.compile(
    r"\b(?:can(?:no|['’])t|could(?:n['’]t| not)|unable to|(?:was|were)(?:n['’]t| not) able|"
    r"(?:has|have|was|were|is|are)(?:n['’]t| not) (?:been )?(?:created|implemented|completed|produced|generated|"
    r"verified|found|determined|identified)|not (?:possible|feasible)|infeasible|did not (?:complete|finish|create|"
    r"produce|verify|find)|placeholder)\b", re.I)

MESSAGE = ("Not executed: this call ends the task, and it says part of the task was not done (\"{quote}\"), while "
           "steps are still left. Do not stop at the first obstacle. First re-check that the obstacle is real: re-read "
           "the records and values it rests on. Then find another way to what is missing (other sources, other tools "
           "or methods available to you, or deriving it yourself from what you already have), produce the requested "
           "result, and check it. Make the ending call when the result is in place, or when those other ways have "
           "failed too.")

_LIT = re.compile(r"""(?<![\w\\])(['"])([A-Za-z][\w\- ]{0,30})\1""")
_WORD = re.compile(r"[A-Za-z][\w\- ]{0,30}")


def literals_in(args) -> set[str]:
    """Short string literals in a call's arguments: short string values themselves, and quoted literals inside longer
    strings (code)."""
    out: set[str] = set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            if _WORD.fullmatch(v):
                out.add(v)
            out.update(m.group(2) for m in _LIT.finditer(v))
    walk(args)
    return out


def quote(text: str, start: int, end: int, width: int = 60) -> str:
    s = text[max(0, start - width // 2): end + width // 2]
    return " ".join(s.replace('"', "'").split())


def giveup_hit(args, said: list[str], literals) -> str | None:
    """The quoted words that make this ending call a give-up, or None."""
    text = json.dumps(args, ensure_ascii=False) + "\n" + "\n".join(said)
    m = GIVEUP.search(text)
    if m:
        return quote(text, m.start(), m.end())
    hit = sorted(literals_in(args) & set(literals or ()))
    if hit:
        i = text.find(hit[0])
        return quote(text, i, i + len(hit[0]))
    return None


class EndGiveUp:
    def __init__(self, inner, signature: dict | None = None, literals=(), refusals: int = 2, min_left: int = 10):
        sig = signature or {}
        self.inner, self.tool, self.token = inner, sig.get("tool") or "", sig.get("token") or ""
        self.literals, self.refusals, self.min_left = list(literals or ()), max(0, int(refusals)), int(min_left)

    def run(self, task, env, h, llm, rec):
        if not self.tool or not self.token or not self.refusals or (task.finish_tool and self.tool == task.finish_tool):
            return self.inner.run(task, env, h, llm, rec)
        return self.inner.run(task, _Gate(env, task, self, rec), h, llm, rec)


class _Gate:
    """The environment, except that an ending call that gives up is answered with the request instead of running."""

    def __init__(self, env, task, cfg: EndGiveUp, rec):
        self._env, self._task, self._cfg, self._rec = env, task, cfg, rec
        self._left, self._calls = cfg.refusals, 0

    def step(self, tool, args):
        self._calls += 1
        c = self._cfg
        if (self._left > 0 and tool == c.tool and c.token in json.dumps(args, ensure_ascii=False)
                and self._task.max_steps - (self._calls - 1) > c.min_left):
            said = [str(e.get("content") or "") for e in getattr(self._rec, "events", []) or []
                    if e.get("type") == "llm"][-2:]
            hit = giveup_hit(args, said, c.literals)
            if hit is not None:
                self._left -= 1
                self._rec.note("end_giveup", step=self._calls, quote=hit)
                return StepResult(MESSAGE.format(quote=hit), done=False)
        return self._env.step(tool, args)

    def __getattr__(self, k):
        return getattr(self._env, k)


def register(reg):
    # `base`: the agent loop it wraps (default: H0's), so the gate can sit on an evolved harness unchanged
    reg.register("agent_loop", "end_giveup",
                 lambda c: EndGiveUp(reg.instantiate("agent_loop", c.get("base", "default"), c.get("base_config", {})),
                                     c.get("signature"), c.get("literals", []), c.get("refusals", 2),
                                     c.get("min_left", 10)),
                 "The wrapped agent loop; a call that would end the episode while saying the task was not done is "
                 "not run (at most `refusals` times, while more than `min_left` steps remain), and the agent is asked "
                 "to re-check the obstacle and find another way.",
                 config_schema={"base": "str", "base_config": "dict", "signature": "{tool, token}",
                                "literals": "list[str]", "refusals": "int (default 2)", "min_left": "int (default 10)"})
