"""agent_loop/v1_verify_phase_gate: prioritize evidence checks after unproductive tool streaks."""
from __future__ import annotations

from h0.protocols import Action


class _GatedToolPolicy:
    def __init__(self, policy, task):
        self._policy = policy
        self._task = task
        self._last_tool = None
        self._same_tool_run = 0
        self._calls_since_new = 0
        self._pending_tool = None

    def tools(self, task):
        tools = list(self._policy.tools(task))
        if self._same_tool_run < 4 or self._calls_since_new < 1:
            return tools

        checks = []
        others = []
        for tool in tools:
            name = tool["function"]["name"]
            description = (tool["function"].get("description") or "").lower()
            combined = f"{name.lower()} {description}"
            if name == task.finish_tool:
                others.append(tool)
            elif any(word in combined for word in (
                "open", "read", "inspect", "result", "history", "check", "view",
            )):
                checks.append(tool)
            else:
                others.append(tool)
        return checks + others

    def parse(self, resp, task):
        actions = self._policy.parse(resp, task)
        self._pending_tool = actions[0].tool if actions else None
        return actions

    def format_observation(self, action, result, task):
        observation = self._policy.format_observation(action, result, task)
        if self._pending_tool == action.tool:
            if self._last_tool == action.tool:
                self._same_tool_run += 1
            else:
                self._last_tool = action.tool
                self._same_tool_run = 1

            info = result.info if isinstance(result.info, dict) else {}
            if "new" in info:
                is_new = bool(info["new"])
            elif "is_new" in info:
                is_new = bool(info["is_new"])
            else:
                is_new = bool(str(result.observation or "").strip())
            self._calls_since_new = 0 if is_new else self._calls_since_new + 1
            if info.get("error"):
                self._same_tool_run = 0
                self._calls_since_new = 0
        self._pending_tool = None
        return observation


class VerifyPhaseGate:
    def __init__(self):
        self._delegate = None

    def run(self, task, env, h, llm, rec):
        from h0.protocols import LoopOutcome

        delegate = self._delegate
        if delegate is None:
            return LoopOutcome("error", 0)

        original_policy = h.tool_policy
        h.tool_policy = _GatedToolPolicy(original_policy, task)
        try:
            return delegate.run(task, env, h, llm, rec)
        finally:
            h.tool_policy = original_policy


def register(reg):
    def make(config):
        loop = VerifyPhaseGate()
        loop._delegate = reg.instantiate("agent_loop", "c7_explore_then_verify", config)
        return loop

    reg.register(
        "agent_loop",
        "v1_verify_phase_gate",
        make,
        "Prioritize source-opening and result-inspection tools after four repeated calls without new information.",
    )
