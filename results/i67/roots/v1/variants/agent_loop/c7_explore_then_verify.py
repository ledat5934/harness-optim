"""agent_loop/c7_explore_then_verify: explore, then prioritize evidence checks."""
from __future__ import annotations

from h0.protocols import Action, LoopOutcome, LoopState


class ExploreThenVerifyLoop:
    def __init__(
        self,
        max_no_action: int = 3,
        temperature: float | None = None,
        max_tokens: int | None = None,
        budget_nudge_steps: int = 2,
    ):
        self.max_no_action = max_no_action
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.budget_nudge_steps = budget_nudge_steps

    def run(self, task, env, h, llm, rec) -> LoopOutcome:
        state = LoopState(step=0, history=[{"role": "user", "content": _first_user(task)}])
        memory_notes = h.memory.recall(task)
        no_action = 0
        llm_calls = 0
        nudged = False
        new_results = 0
        phase = "explore"
        run_result_tool = _run_result_tool(task)

        while state.step < task.max_steps:
            remaining = task.max_steps - state.step
            # state.step counts executed calls; new_results counts distinct non-empty results.
            if state.step >= 2 and new_results >= 2:
                phase = "verify"

            tools = list(h.tool_policy.tools(task))
            if phase == "verify":
                tools = _verification_tools(tools, task.tools, run_result_tool, task.finish_tool)

            if task.finish_tool and self.budget_nudge_steps and remaining <= self.budget_nudge_steps and not nudged:
                state.history.append({
                    "role": "user",
                    "content": f"Only {remaining} step(s) left. Call `{task.finish_tool}` now with your best "
                               "final answer based on the evidence gathered so far.",
                })
                nudged = True

            tool_choice = None
            if task.finish_tool and remaining == 1:
                finish_schema = _find_schema(tools, task.finish_tool)
                if finish_schema is None:
                    finish_schema = _find_schema(h.tool_policy.tools(task), task.finish_tool)
                if finish_schema is not None:
                    tools = [finish_schema]
                    tool_choice = {"type": "function", "function": {"name": task.finish_tool}}

            msgs = h.context_mgmt.build(h.system_prompt, task, state.history, memory_notes)
            resp = llm.chat(
                msgs,
                tools=tools,
                tag=f"h:{task.benchmark}",
                tool_choice=tool_choice,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            llm_calls += 1
            rec.llm(resp, step=state.step)
            actions = h.tool_policy.parse(resp, task)
            state.history.append(_assistant_msg(resp, actions))

            if not actions:
                no_action += 1
                if no_action >= self.max_no_action:
                    return LoopOutcome("no_progress", state.step, llm_calls=llm_calls)
                state.history.append({
                    "role": "user",
                    "content": "You did not call a tool. Continue by calling exactly one tool.",
                })
                continue

            no_action = 0
            act = actions[0]
            offered = {_tool_name(tool) for tool in tools}
            if act.tool not in offered:
                for action in actions:
                    _tool_reply(
                        state,
                        action,
                        f"Tool '{action.tool}' is not available now. Available: {sorted(offered)}.",
                    )
                state.step += 1
                if phase == "verify":
                    phase = "explore"
                continue

            for extra in actions[1:]:
                if extra.call_id:
                    state.history.append({
                        "role": "tool",
                        "tool_call_id": extra.call_id,
                        "content": "Ignored: only one tool call is executed per step.",
                    })

            if task.finish_tool and act.tool == task.finish_tool:
                state.finish_attempts += 1
                verdict = h.verifier.check(task, act, state, env_done=False)
                if not verdict.accept:
                    _tool_reply(state, act, f"Not accepted yet: {verdict.feedback}")
                    rec.note("verifier_reject", feedback=verdict.feedback, step=state.step)
                    state.step += 1
                    if phase == "verify":
                        phase = "explore"
                    continue

                result = env.step(act.tool, act.args)
                state.step += 1
                rec.step(act.tool, act.args, result.observation)
                return LoopOutcome(
                    "finish",
                    state.step,
                    final_answer=str(act.args.get("answer", "")),
                    llm_calls=llm_calls,
                )

            result = env.step(act.tool, act.args)
            state.step += 1
            observation = h.tool_policy.format_observation(act, result, task)
            state.last_observation = observation
            rec.step(act.tool, act.args, result.observation)
            _tool_reply(state, act, observation)

            if _is_new_result(result):
                new_results += 1

            if result.done:
                verdict = h.verifier.check(task, act, state, env_done=True)
                if verdict.accept:
                    return LoopOutcome("done", state.step, llm_calls=llm_calls)
                state.history.append({"role": "user", "content": f"Verifier: {verdict.feedback}"})
                phase = "explore"
                continue

            if phase == "verify" and (_is_error(result) or _introduces_lead(result.observation)):
                phase = "explore"

        return LoopOutcome("max_steps", state.step, llm_calls=llm_calls)


def _tool_name(tool):
    return tool["function"]["name"]


def _find_schema(tools, name):
    return next((tool for tool in tools if _tool_name(tool) == name), None)


def _run_result_tool(task):
    for tool in task.tools:
        name = _tool_name(tool).lower()
        description = (tool["function"].get("description") or "").lower()
        if "run" in f"{name} {description}" and "result" in f"{name} {description}":
            return tool
    return None


def _verification_tools(tools, native_tools, run_result_tool, finish_tool):
    ordered = list(tools)
    names = {_tool_name(tool) for tool in ordered}
    for tool in native_tools:
        name = _tool_name(tool)
        if name not in names:
            ordered.append(tool)
            names.add(name)
    if run_result_tool is not None and _tool_name(run_result_tool) not in names:
        ordered.append(run_result_tool)

    checks = []
    others = []
    for tool in ordered:
        name = _tool_name(tool)
        if name == finish_tool:
            continue
        description = (tool["function"].get("description") or "").lower()
        combined = f"{name.lower()} {description}"
        if any(word in combined for word in (
            "search", "lookup", "find", "get", "read", "inspect", "result", "history", "check",
        )):
            checks.append(tool)
        else:
            others.append(tool)
    return checks + others


def _is_new_result(result):
    info = result.info if isinstance(result.info, dict) else {}
    if "new" in info:
        return bool(info["new"])
    if "is_new" in info:
        return bool(info["is_new"])
    observation = str(result.observation or "").strip()
    return bool(observation)


def _is_error(result):
    info = result.info if isinstance(result.info, dict) else {}
    return bool(info.get("error"))


def _introduces_lead(text):
    value = str(text or "").lower()
    return any(marker in value for marker in (
        "next page",
        "more results",
        "try ",
        "search for",
        "see also",
        "related:",
        "additional results",
    ))


def _first_user(task):
    parts = [task.instruction]
    if task.initial_observation:
        parts.append(f"Initial observation:\n{task.initial_observation}")
    return "\n\n".join(parts)


def _assistant_msg(resp, actions):
    message = {"role": "assistant", "content": resp.content or ""}
    native = [action for action in actions if action.call_id]
    if native:
        message["tool_calls"] = [
            {"id": action.call_id, "type": "function", "function": action.raw["function"]}
            for action in native
        ]
    return message


def _tool_reply(state, action: Action, text: str) -> None:
    if action.call_id:
        state.history.append({"role": "tool", "tool_call_id": action.call_id, "content": text})
    else:
        state.history.append({"role": "user", "content": f"Observation:\n{text}"})


def register(reg):
    reg.register(
        "agent_loop",
        "c7_explore_then_verify",
        lambda c: ExploreThenVerifyLoop(**c),
        "Explore until two non-empty results by step two; prioritize verification tools and defer finish until the final budget step.",
    )
