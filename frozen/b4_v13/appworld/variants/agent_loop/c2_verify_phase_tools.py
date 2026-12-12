"""Agent loop with a one-shot, evidence-triggered verification opportunity."""
from __future__ import annotations

import json

from h0.protocols import Action, LoopOutcome, LoopState


class VerifyPhaseLoop:
    def __init__(self, max_no_action: int = 3, temperature: float | None = None, max_tokens: int | None = None,
                 budget_nudge_steps: int = 2, verification_turns: int = 2):
        self.max_no_action = max_no_action
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.budget_nudge_steps = budget_nudge_steps
        self.verification_turns = max(1, verification_turns)

    def run(self, task, env, h, llm, rec) -> LoopOutcome:
        state = LoopState(step=0, history=[{"role": "user", "content": _first_user(task)}])
        notes = h.memory.recall(task)
        no_action = 0
        llm_calls = 0
        nudged = False
        verification_used = False
        verification_active = False
        verification_turns_left = 0
        evidence = []

        while state.step < task.max_steps:
            normal_tools = h.tool_policy.tools(task)
            remaining = task.max_steps - state.step

            if task.finish_tool and self.budget_nudge_steps and remaining <= self.budget_nudge_steps:
                if not nudged:
                    state.history.append({"role": "user", "content":
                                          f"Only {remaining} step(s) left. Call `{task.finish_tool}` now with your best "
                                          "final answer based on the evidence gathered so far."})
                    nudged = True

            verify_now = verification_active
            tools = normal_tools
            tool_choice = None
            if verify_now:
                tools = [t for t in normal_tools if t["function"]["name"] == "execute_python"]
                if not tools or remaining <= 1:
                    verification_active = False
                    verify_now = False
                    tools = normal_tools
                else:
                    state.history.append({"role": "user", "content": _digest(evidence)})

            if not verify_now and task.finish_tool and self.budget_nudge_steps and remaining == 1:
                only = [t for t in normal_tools if t["function"]["name"] == task.finish_tool]
                if only:
                    tools = only
                    tool_choice = {"type": "function", "function": {"name": task.finish_tool}}

            msgs = h.context_mgmt.build(h.system_prompt, task, state.history, notes)
            resp = llm.chat(msgs, tools=tools, tag=f"h:{task.benchmark}", tool_choice=tool_choice,
                            temperature=self.temperature, max_tokens=self.max_tokens)
            llm_calls += 1
            rec.llm(resp, step=state.step)
            actions = h.tool_policy.parse(resp, task)
            state.history.append(_assistant_msg(resp, actions))

            if verify_now:
                verification_turns_left -= 1
                if not actions or (actions and actions[0].tool != "execute_python") or verification_turns_left <= 0:
                    verification_active = False

            if not actions:
                no_action += 1
                if no_action >= self.max_no_action:
                    return LoopOutcome("no_progress", state.step, llm_calls=llm_calls)
                state.history.append({"role": "user", "content":
                                      "You did not call a tool. Continue by calling exactly one tool."})
                continue

            no_action = 0
            act = actions[0]
            offered = {t["function"]["name"] for t in tools}
            if act.tool not in offered:
                for a in actions:
                    _tool_reply(state, a, f"Tool '{a.tool}' is not available now. Available: {sorted(offered)}.")
                state.step += 1
                continue

            for extra in actions[1:]:
                if extra.call_id:
                    state.history.append({"role": "tool", "tool_call_id": extra.call_id,
                                          "content": "Ignored: only one tool call is executed per step."})

            if task.finish_tool and act.tool == task.finish_tool:
                state.finish_attempts += 1
                v = h.verifier.check(task, act, state, env_done=False)
                if not v.accept:
                    _tool_reply(state, act, f"Not accepted yet: {v.feedback}")
                    rec.note("verifier_reject", feedback=v.feedback, step=state.step)
                    state.step += 1
                    continue
                sr = env.step(act.tool, act.args)
                state.step += 1
                rec.step(act.tool, act.args, sr.observation)
                return LoopOutcome("finish", state.step, final_answer=str(act.args.get("answer", "")),
                                   llm_calls=llm_calls)

            sr = env.step(act.tool, act.args)
            state.step += 1
            obs = h.tool_policy.format_observation(act, sr, task)
            state.last_observation = obs
            rec.step(act.tool, act.args, sr.observation)
            _tool_reply(state, act, obs)
            evidence.append({"tool": act.tool, "args": act.args, "observation": sr.observation})

            if verify_now:
                verification_active = False

            # Count only successful calls; error-like observations do not start the phase.
            is_error = _is_error(sr.observation)
            if (not verification_used and state.step / max(1, task.max_steps) >= 0.2
                    and not is_error):
                verification_used = True
                verification_active = True
                verification_turns_left = self.verification_turns

            if sr.done:
                v = h.verifier.check(task, act, state, env_done=True)
                if v.accept:
                    return LoopOutcome("done", state.step, llm_calls=llm_calls)
                state.history.append({"role": "user", "content": f"Verifier: {v.feedback}"})

        return LoopOutcome("max_steps", state.step, llm_calls=llm_calls)


def _is_error(observation) -> bool:
    text = str(observation or "").strip().lower()
    return text.startswith(("error", "exception", "failed", "failure"))


def _digest(evidence) -> str:
    # Preserve every action while allocating more room to recent and substantial observations.
    rows = []
    for item in evidence:
        args = json.dumps(item["args"], ensure_ascii=True, default=str, separators=(",", ":"))
        obs = str(item["observation"] or "").replace("\n", " ")
        if len(args) > 120:
            args = args[:117] + "..."
        rows.append({"tool": item["tool"], "args": args, "result": obs})
    encoded = json.dumps(rows, ensure_ascii=True, default=str, separators=(",", ":"))
    limit = 3600
    if len(encoded) > limit:
        # Keep a compact index of all actions and reserve the remainder for recent evidence.
        index = [{"tool": r["tool"], "args": r["args"][:48]} for r in rows]
        head = json.dumps(index, ensure_ascii=True, separators=(",", ":"))
        recent = []
        budget = max(300, limit - len(head) - 64)
        for row in reversed(rows):
            candidate = json.dumps(row, ensure_ascii=True, separators=(",", ":"))
            if len(candidate) > budget:
                candidate = candidate[:max(0, budget - 3)] + "..."
            if budget <= 0:
                break
            recent.append(candidate)
            budget -= len(candidate) + 1
            if budget <= 0:
                break
        encoded = head + " Recent evidence: " + " | ".join(reversed(recent))
    return ("Verification phase: use Python to inspect the evidence and actions so far. Check for a relevant source "
            "or record that remains unverified before proceeding. Run digest: " + encoded[:4000])


def _first_user(task) -> str:
    parts = [task.instruction]
    if task.initial_observation:
        parts.append(f"Initial observation:\n{task.initial_observation}")
    return "\n\n".join(parts)


def _assistant_msg(resp, actions) -> dict:
    m = {"role": "assistant", "content": resp.content or ""}
    native = [a for a in actions if a.call_id]
    if native:
        m["tool_calls"] = [{"id": a.call_id, "type": "function", "function": a.raw["function"]} for a in native]
    return m


def _tool_reply(state, act: Action, text: str) -> None:
    if act.call_id:
        state.history.append({"role": "tool", "tool_call_id": act.call_id, "content": text})
    else:
        state.history.append({"role": "user", "content": f"Observation:\n{text}"})


def register(reg):
    reg.register("agent_loop", "c2_verify_phase_tools", lambda c: VerifyPhaseLoop(**c),
                 "After a successful call at the progress threshold, offer a bounded Python verification phase with a run digest.")
