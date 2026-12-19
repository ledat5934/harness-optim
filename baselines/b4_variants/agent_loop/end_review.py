"""agent_loop/end_review (B4 v12): another agent loop, with the first action that would end the episode held back
once, so the agent checks its result before the episode ends.

For benchmarks whose episodes end through an environment action instead of a dedicated finish tool: there the
verifier only hears about the ending after the environment is already done, so no finish rule can act on it. The
ending action is `signature` = {"tool": name, "token": identifier}, a call to `tool` whose arguments contain `token`.
B4 derives it from how its saved training runs ended (b4_comp.end_signature); nothing here names a benchmark.
On a benchmark with a finish tool, or without a signature, this is the wrapped loop unchanged.
"""
from __future__ import annotations

import json

from benchmarks.common import StepResult

REVIEW = ("Not executed: this call ends the task, so nothing in it has run yet. Before ending, re-read the task and "
          "check each of its requirements against the current state with tool calls: re-query what you changed, "
          "recompute any answer from the records, and fix anything missing or wrong. Then make the ending call again.")


class EndReview:
    def __init__(self, inner, signature: dict | None = None, reviews: int = 1, min_left: int = 3, message: str = REVIEW):
        sig = signature or {}
        self.inner, self.tool, self.token = inner, sig.get("tool") or "", sig.get("token") or ""
        self.reviews, self.min_left, self.message = max(0, int(reviews)), int(min_left), message

    def run(self, task, env, h, llm, rec):
        if not self.tool or not self.token or not self.reviews or (task.finish_tool and self.tool == task.finish_tool):
            return self.inner.run(task, env, h, llm, rec)
        return self.inner.run(task, _Gate(env, task, self, rec), h, llm, rec)


class _Gate:
    """The environment, except that the first `reviews` ending calls are answered with the review request."""

    def __init__(self, env, task, cfg: EndReview, rec):
        self._env, self._task, self._cfg, self._rec = env, task, cfg, rec
        self._left, self._calls = cfg.reviews, 0

    def step(self, tool, args):
        self._calls += 1
        c = self._cfg
        if (self._left > 0 and tool == c.tool and c.token in json.dumps(args, ensure_ascii=False)
                and self._calls < self._task.max_steps - c.min_left):
            self._left -= 1
            self._rec.note("end_review", step=self._calls)
            return StepResult(c.message, done=False)
        return self._env.step(tool, args)

    def __getattr__(self, k):
        return getattr(self._env, k)


def register(reg):
    # `base`: the agent loop it wraps (default: H0's), so the gate can sit on an evolved harness unchanged
    reg.register("agent_loop", "end_review",
                 lambda c: EndReview(reg.instantiate("agent_loop", c.get("base", "default"), c.get("base_config", {})),
                                     c.get("signature"), c.get("reviews", 1), c.get("min_left", 3)),
                 "The wrapped agent loop; the first call that would end the episode is held back once and the agent "
                 "is asked to check its result against the task first.",
                 config_schema={"base": "str", "base_config": "dict", "signature": "{tool, token}",
                                "reviews": "int (default 1)", "min_left": "int (default 3)"})
