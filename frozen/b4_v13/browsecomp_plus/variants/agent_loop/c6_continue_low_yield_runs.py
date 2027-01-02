"""Continue the ordinary loop after early hedged finish attempts."""
from __future__ import annotations

import re

from h0.protocols import Action, LoopOutcome, LoopState


_HEDGE_PATTERNS = (
    re.compile(
        r"\b(?:can['’]t|cannot|could not|couldn['’]t|unable to|not able to|did not|didn['’]t)"
        r"(?:\s+\w+){0,3}\s+(?:determine|find|identify|confirm|locate|verify|establish)\b",
        re.I,
    ),
    re.compile(
        r"\bunknown\b|\bnot known\b|\binsufficient\b|\bunclear\b|\bI don['’]t know\b"
        r"|\bn/?a\b|\bundetermined\b|\bnot (?:be )?determined\b",
        re.I,
    ),
    re.compile(r"\bno(?:\s+(?:reliable|clear))?\s+(?:information|evidence)\b", re.I),
)


class ContinueLowYieldRuns:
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
        notes = h.memory.recall(task)
        no_action = 0
        llm_calls = 0
        nudged = False
        refusals = 0

        while state.step < task.max_steps:
            tools = h.tool_policy.tools(task)
            remaining = task.max_steps - state.step
            if task.finish_tool and self.budget_nudge_steps and remaining <= self.budget_nudge_steps:
                if not nudged:
                    state.history.append(
                        {
                            "role": "user",
                            "content": (
                                f"Only {remaining} step(s) left. Call `{task.finish_tool}` now with your best "
                                "final answer based on the evidence gathered so far."
                            ),
                        }
                    )
                    nudged = True

            tool_choice = None
            if task.finish_tool and self.budget_nudge_steps and remaining == 1:
                only = [tool for tool in tools if tool["function"]["name"] == task.finish_tool]
                if only:
                    tools = only
                    tool_choice = {"type": "function", "function": {"name": task.finish_tool}}

            messages = h.context_mgmt.build(h.system_prompt, task, state.history, notes)
            response = llm.chat(
                messages,
                tools=tools,
                tag=f"h:{task.benchmark}",
                tool_choice=tool_choice,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            llm_calls += 1
            rec.llm(response, step=state.step)
            actions = h.tool_policy.parse(response, task)
            state.history.append(_assistant_msg(response, actions))
            if not actions:
                no_action += 1
                if no_action >= self.max_no_action:
                    return LoopOutcome("no_progress", state.step, llm_calls=llm_calls)
                state.history.append(
                    {"role": "user", "content": "You did not call a tool. Continue by calling exactly one tool."}
                )
                continue

            no_action = 0
            action = actions[0]
            offered = {tool["function"]["name"] for tool in tools}
            if action.tool not in offered:
                for item in actions:
                    _tool_reply(
                        state,
                        item,
                        f"Tool '{item.tool}' is not available now. Available: {sorted(offered)}.",
                    )
                state.step += 1
                continue

            for extra in actions[1:]:
                if extra.call_id:
                    state.history.append(
                        {
                            "role": "tool",
                            "tool_call_id": extra.call_id,
                            "content": "Ignored: only one tool call is executed per step.",
                        }
                    )

            if task.finish_tool and action.tool == task.finish_tool:
                # Match the pipeline's hedge check against all argument values as submitted.
                answer_text = " ".join(str(value) for value in action.args.values())[:400]
                hedged = not answer_text.strip() or any(
                    pattern.search(answer_text) for pattern in _HEDGE_PATTERNS
                )
                if remaining > 2 and hedged:
                    refusals += 1
                    _tool_reply(
                        state,
                        action,
                        "Finish withheld because this submitted answer is empty or uncertain. "
                        "Use an available tool to gather evidence before trying to finish again.",
                    )
                    rec.note("early_hedged_finish_refused", step=state.step, refusals=refusals)
                    state.step += 1
                    continue

                state.finish_attempts += 1
                verdict = h.verifier.check(task, action, state, env_done=False)
                if not verdict.accept:
                    _tool_reply(state, action, f"Not accepted yet: {verdict.feedback}")
                    rec.note("verifier_reject", feedback=verdict.feedback, step=state.step)
                    state.step += 1
                    continue

                result = env.step(action.tool, action.args)
                state.step += 1
                rec.step(action.tool, action.args, result.observation)
                return LoopOutcome(
                    "finish",
                    state.step,
                    final_answer=str(action.args.get("answer", "")),
                    llm_calls=llm_calls,
                )

            result = env.step(action.tool, action.args)
            state.step += 1
            observation = h.tool_policy.format_observation(action, result, task)
            state.last_observation = observation
            rec.step(action.tool, action.args, result.observation)
            _tool_reply(state, action, observation)
            if result.done:
                verdict = h.verifier.check(task, action, state, env_done=True)
                if verdict.accept:
                    return LoopOutcome("done", state.step, llm_calls=llm_calls)
                state.history.append({"role": "user", "content": f"Verifier: {verdict.feedback}"})

        return LoopOutcome("max_steps", state.step, llm_calls=llm_calls)


def _first_user(task) -> str:
    parts = [task.instruction]
    if task.initial_observation:
        parts.append(f"Initial observation:\n{task.initial_observation}")
    return "\n\n".join(parts)


def _assistant_msg(response, actions) -> dict:
    message = {"role": "assistant", "content": response.content or ""}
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
        "c6_continue_low_yield_runs",
        lambda config: ContinueLowYieldRuns(**config),
        "Withholds early hedged finishes while more than two steps remain and continues the ordinary tool loop.",
    )
