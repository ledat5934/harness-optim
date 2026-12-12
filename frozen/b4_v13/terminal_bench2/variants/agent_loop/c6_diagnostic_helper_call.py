"""Agent loop variant that checks gathered evidence before accepting a final answer."""
from __future__ import annotations

import json


class DiagnosticHelperLoop:
    def __init__(self, base, temperature=None, max_tokens=None):
        self.base = base
        self.temperature = temperature
        self.max_tokens = max_tokens

    def run(self, task, env, h, llm, rec):
        policy = h.tool_policy
        original_parse = policy.parse
        original_step = env.step
        state = {"results": [], "step": 0}

        def parse_and_check(response, current_task):
            actions = original_parse(response, current_task)
            finish = next(
                (
                    action
                    for action in actions
                    if current_task.finish_tool and action.tool == current_task.finish_tool
                ),
                None,
            )
            if finish is None or not state["results"]:
                return actions

            excerpts = [
                {"tool": name, "excerpt": text[:1200]}
                for name, text in state["results"][-8:]
            ]
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "Assess the candidate using only the task and supplied tool results. "
                        "Return structured supported_claims, contradictions, and missing_checks."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "task": current_task.instruction,
                            "candidate_answer": finish.args.get("answer", ""),
                            "results": excerpts,
                        },
                        ensure_ascii=True,
                    ),
                },
            ]
            assessment = llm.chat(
                prompt,
                tools=[],
                tag=f"h:{current_task.benchmark}:check",
                tool_choice=None,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            rec.llm(assessment, step=state["step"], check="evidence_diagnostic")

            response.content = (
                (getattr(response, "content", None) or "")
                + "\nEvidence assessment based on the task and gathered results:\n"
                + (getattr(assessment, "content", None) or "")
                + "\nReview this assessment, perform any needed checks, then submit your final answer."
            )
            # Returning no action defers finishing and makes the assessment part of history.
            return []

        def record_step(*args, **kwargs):
            result = original_step(*args, **kwargs)
            if len(args) >= 3:
                name = args[0]
                observation = args[2]
            else:
                name = kwargs.get("tool", "")
                observation = kwargs.get("args", {})
            state["results"].append((str(name), str(observation)))
            return result

        policy.parse = parse_and_check
        env.step = record_step
        try:
            return self.base.run(task, env, h, llm, rec)
        finally:
            policy.parse = original_parse
            env.step = original_step


def register(reg):
    reg.register(
        "agent_loop",
        "c6_diagnostic_helper_call",
        lambda c: DiagnosticHelperLoop(
            reg.instantiate("agent_loop", "default", {}),
            c.get("temperature"),
            c.get("max_tokens"),
        ),
        "Checks gathered tool evidence before accepting a final answer.",
    )
