"""H0 agent loop: ReAct over native tool calls, one tool call executed per step.

Port of this repo's H0 loop (TB2) into the ModularRSI `agent_loop` slot. Per step:
1. `context_mgmt.maybe_compress(chat)` gives the message view to send; the system prompt comes from
   `tools.system_prompt(ctx)` and the tool schemas from `tools.tool_schemas(ctx)`;
2. one LLM call through litellm with native tools (temperature from the run, 0.0 by default; max_tokens 2048;
   retries with backoff);
3. the reply is serialized as JSON and parsed by `tools.parse_llm_response`;
4. no tool call -> a reminder; 3 replies in a row without one end the run;
   `finish` -> `verification.should_terminate` decides; `bash` -> `tools.execute`, then
   `observation.capture` gives the text fed back (as the tool reply);
5. 2 steps before the 100-step budget the agent is asked to finish; the last step offers only `finish`.
The full history lives in `chat.messages`; token usage is added to the chat counters; every step is recorded as
an ATIF step.
"""
from __future__ import annotations

import asyncio
import json
import random
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

import litellm

from harbor.agents.terminus_2_modular.protocols import (
    AgentLoopResult,
    AgentLoopState,
    ContextMgmt,
    ModuleCtx,
    ObsState,
    Observation,
    ToolSet,
    VerificationLoop,
)
from harbor.llms.chat import Chat
from harbor.models.trajectories import (
    Metrics,
    Observation as AtifObservation,
    ObservationResult,
    Step,
    ToolCall as AtifToolCall,
)

MAX_STEPS = 100
MAX_NO_ACTION = 3
BUDGET_NUDGE_STEPS = 2
TEMPERATURE = 0.0
MAX_TOKENS = 2048
MAX_RETRIES = 8
LLM_TIMEOUT_SEC = 300


def _valid_tool_args(messages: list[dict]) -> list[dict]:
    """Some gateways reject a history whose tool-call arguments are not valid JSON."""
    out = []
    for m in messages:
        tcs = m.get("tool_calls")
        if tcs:
            fixed = []
            for tc in tcs:
                fn = dict(tc.get("function") or {})
                a = fn.get("arguments")
                if isinstance(a, str):
                    try:
                        json.loads(a or "{}")
                    except json.JSONDecodeError:
                        fn["arguments"] = json.dumps({"_raw": a})
                fixed.append({**tc, "function": fn})
            m = {**m, "tool_calls": fixed}
        out.append(m)
    return out


class H0ReactLoop:
    NAME = "baseline"
    DESCRIPTION = ("H0 ReAct loop: native tool calls, one call executed per step, 100-step budget with a finish "
                   "nudge, stop after 3 replies without a tool call.")
    PARAMS_SCHEMA = {"max_steps": "int (default 100)"}
    NICHE = {"control": "single-agent ReAct"}

    def __init__(self, max_steps: int = MAX_STEPS, **_ignored: Any):
        self.max_steps = max_steps
        self.api_request_times: list[float] = []
        self._usage = {"in": 0, "out": 0, "cache": 0, "calls": 0}
        self._outcome = "max_steps"
        self._steps = 0
        self._episode = 0

    def get_metrics(self) -> dict:
        return {"api_request_times_msec": list(self.api_request_times), "n_episodes": self._steps,
                "outcome": self._outcome, "llm_calls": self._usage["calls"]}

    # ------------------------------------------------------------------ llm
    async def _llm(self, chat: Chat, messages: list[dict], tools: list[dict], tool_choice: Any = None):
        model = chat._model
        kw: dict[str, Any] = {"model": model._model_name, "messages": _valid_tool_args(messages), "tools": tools,
                              "temperature": TEMPERATURE if model._temperature is None else model._temperature,
                              "max_tokens": MAX_TOKENS, "timeout": LLM_TIMEOUT_SEC, "drop_params": True,
                              "stream": False}
        if getattr(model, "_api_base", None):
            kw["api_base"] = model._api_base
        api_key = (getattr(model, "_llm_kwargs", None) or {}).get("api_key")
        if api_key:
            kw["api_key"] = api_key
        if tool_choice is not None:
            kw["tool_choice"] = tool_choice
        last = None
        for attempt in range(MAX_RETRIES):
            t0 = time.time()
            try:
                resp = await litellm.acompletion(**kw)
                if not resp.choices:
                    raise RuntimeError("no choices")
                self.api_request_times.append((time.time() - t0) * 1000)
                u = getattr(resp, "usage", None)
                pin = pout = pcache = 0
                if u is not None:
                    pin = int(getattr(u, "prompt_tokens", 0) or 0)
                    pout = int(getattr(u, "completion_tokens", 0) or 0)
                    det = getattr(u, "prompt_tokens_details", None)
                    pcache = int(getattr(det, "cached_tokens", 0) or 0) if det else 0
                self._usage["in"] += pin
                self._usage["out"] += pout
                self._usage["cache"] += pcache
                self._usage["calls"] += 1
                chat._cumulative_input_tokens += pin
                chat._cumulative_output_tokens += pout
                chat._cumulative_cache_tokens += pcache
                return resp.choices[0].message, (pin, pout, pcache)
            except (litellm.exceptions.ContextWindowExceededError, litellm.exceptions.AuthenticationError):
                raise
            except Exception as e:
                last = e
                await asyncio.sleep(min(60, 2 ** attempt + random.random()))
        raise RuntimeError(f"LLM failed after {MAX_RETRIES} retries: {last}")

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _episode_paths(ctx: ModuleCtx, episode: int):
        """Per-call `episode-N/{prompt,response}.txt`, as ModularRSI's own loop writes them (its trace analysis reads
        what the agent saw and did from these files)."""
        logs_dir = getattr(getattr(ctx, "state", None), "logs_dir", None)
        if not logs_dir:
            return None, None
        try:
            d = Path(logs_dir) / f"episode-{episode}"
            d.mkdir(parents=True, exist_ok=True)
            return d / "prompt.txt", d / "response.txt"
        except Exception:
            return None, None

    @staticmethod
    def _write(path, text: str) -> None:
        if path is not None:
            try:
                path.write_text(text)
            except Exception:
                pass

    @staticmethod
    def _new_input(messages: list[dict]) -> str:
        """What the agent sees new this call: the messages after its last reply (tool results, nudges)."""
        last = max((i for i, m in enumerate(messages) if m.get("role") == "assistant"), default=-1)
        parts = []
        for m in messages[last + 1:]:
            c = m.get("content") or ""
            parts.append(c if m.get("role") == "user" else f"[{m.get('role')}] {c}")
        return "\n\n".join(parts)

    @staticmethod
    def _reply(history: list[dict], act: dict, text: str) -> None:
        if act.get("id"):
            history.append({"role": "tool", "tool_call_id": act["id"], "content": text})
        else:
            history.append({"role": "user", "content": f"Observation:\n{text}"})

    @staticmethod
    def _record(ctx: ModuleCtx, msg_text: str, acts: list[dict], obs_text: str | None, usage, model_name: str):
        recorder = ctx.services.trajectory
        steps = getattr(recorder, "steps", None)
        step_id = (len(steps) if steps is not None else 0) + 1
        calls = [AtifToolCall(tool_call_id=a.get("id") or f"call_{step_id}_{i + 1}", function_name=a["tool"] or "?",
                              arguments=a["args"] if isinstance(a["args"], dict) else {"_raw": str(a["args"])})
                 for i, a in enumerate(acts)] or None
        pin, pout, pcache = usage
        recorder.append_step(Step(
            step_id=step_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            source="agent",
            model_name=model_name,
            message=msg_text or "",
            tool_calls=calls,
            observation=AtifObservation(results=[ObservationResult(content=obs_text)]) if obs_text is not None
            else None,
            metrics=Metrics(prompt_tokens=pin, completion_tokens=pout, cached_tokens=pcache or None),
        ))

    # ------------------------------------------------------------------ main loop
    async def run(self, initial_prompt: str, original_instruction: str, observation: Observation,
                  context_mgmt: ContextMgmt, tools: ToolSet, verification: VerificationLoop, chat: Chat,
                  ctx: ModuleCtx) -> AgentLoopResult:
        logger = ctx.services.logger
        history = chat._messages
        history.append({"role": "user", "content": initial_prompt})
        system = tools.system_prompt(ctx) if hasattr(tools, "system_prompt") else ""
        finish = getattr(tools, "FINISH_TOOL", "finish")
        obs_state, last_obs, last_result = ObsState(), None, None
        no_action, nudged, step = 0, False, 0
        final_text = ""
        while step < self.max_steps:
            remaining = self.max_steps - step
            schemas, tool_choice = tools.tool_schemas(ctx), None
            if remaining <= BUDGET_NUDGE_STEPS and not nudged:
                history.append({"role": "user", "content": f"Only {remaining} step(s) left. Call `{finish}` now "
                                "with your best final answer based on the evidence gathered so far."})
                nudged = True
            if remaining == 1:
                schemas = tools.tool_schemas(ctx, only_finish=True)
                tool_choice = {"type": "function", "function": {"name": finish}}
            view = (await context_mgmt.maybe_compress(chat, original_instruction, ctx)).chat.messages
            msgs = ([{"role": "system", "content": system}] if system else []) + list(view)
            prompt_path, response_path = self._episode_paths(ctx, self._episode)
            self._episode += 1
            self._write(prompt_path, (system + "\n\n" + self._new_input(list(view))) if self._episode == 1
                        else self._new_input(list(view)))
            try:
                msg, usage = await self._llm(chat, msgs, schemas, tool_choice)
            except litellm.exceptions.ContextWindowExceededError:
                view = (await context_mgmt.force_summarize(chat, original_instruction, ctx)).chat.messages
                msgs = ([{"role": "system", "content": system}] if system else []) + list(view)
                try:
                    msg, usage = await self._llm(chat, msgs, schemas, tool_choice)
                except Exception as e:
                    logger.warning("LLM call failed after context reduction: %s", e)
                    self._write(response_path, f"LLM call failed after context reduction: {e}")
                    self._outcome = "context_overflow"
                    return AgentLoopResult(success=False, failure_tag="context_overflow")
            except Exception as e:
                logger.warning("LLM call failed: %s", e)
                self._write(response_path, f"LLM call failed: {e}")
                self._outcome = "llm_call_failed"
                return AgentLoopResult(success=False, failure_tag="llm_call_failed")
            content = msg.content or ""
            native = [{"id": tc.id, "name": tc.function.name or "", "arguments": tc.function.arguments or "{}"}
                      for tc in (getattr(msg, "tool_calls", None) or [])]
            self._write(response_path, "\n".join([content] + [f"<tool_call name=\"{t['name']}\">{t['arguments']}"
                                                               "</tool_call>" for t in native]).strip())
            parse = tools.parse_llm_response(json.dumps({"content": content, "tool_calls": native}))
            acts = list(getattr(parse, "actions", []) or [])
            am: dict[str, Any] = {"role": "assistant", "content": content}
            with_id = [a for a in acts if a.get("id")]
            if with_id:
                am["tool_calls"] = [{"id": a["id"], "type": "function", "function": a["fn"]} for a in with_id]
            history.append(am)
            model_name = chat._model._model_name
            if not acts:
                no_action += 1
                self._record(ctx, content, [], None, usage, model_name)
                if no_action >= MAX_NO_ACTION:
                    self._outcome = "no_progress"
                    break
                history.append({"role": "user", "content": "You did not call a tool. Continue by calling exactly "
                                                           "one tool."})
                continue
            no_action = 0
            act = acts[0]
            offered = {t["function"]["name"] for t in schemas}
            if act["tool"] not in offered:
                text = f"Tool '{act['tool']}' is not available now. Available: {sorted(offered)}."
                for a in acts:
                    self._reply(history, a, text)
                self._record(ctx, content, acts, text, usage, model_name)
                step += 1
                continue
            for extra in acts[1:]:
                if extra.get("id"):
                    history.append({"role": "tool", "tool_call_id": extra["id"],
                                    "content": "Ignored: only one tool call is executed per step."})
            step += 1
            self._steps = step
            if parse.is_task_complete:
                state = AgentLoopState(step_idx=step, last_obs=last_obs, last_tool_result=last_result, chat=chat,
                                       consecutive_complete_signals=1)
                done, reason = await verification.should_terminate(state, ctx)
                if done:
                    final_text = str(act["args"].get("summary", "")) if isinstance(act["args"], dict) else ""
                    self._record(ctx, content, acts, None, usage, model_name)
                    self._outcome = "finish"
                    break
                text = f"Completion not accepted yet: {reason or 'verify your result first'}. Continue."
                self._reply(history, act, text)
                self._record(ctx, content, acts, text, usage, model_name)
                continue
            if parse.commands:
                last_result = await tools.execute(parse.commands[0], ctx)
                last_obs, obs_state = await observation.capture(obs_state, ctx)
                text = last_obs.text
            else:
                text = parse.warning or parse.error or "Invalid tool call."
            self._reply(history, act, text)
            self._record(ctx, content, acts, text, usage, model_name)
        self._steps = step
        return AgentLoopResult(success=self._outcome == "finish", final_text=final_text,
                               failure_tag=None if self._outcome == "finish" else self._outcome)


def register(library):
    library.register(
        type_="agent_loop",
        name=H0ReactLoop.NAME,
        factory=lambda params: H0ReactLoop(max_steps=int(params.get("max_steps", MAX_STEPS))),
        description=H0ReactLoop.DESCRIPTION,
        params_schema=H0ReactLoop.PARAMS_SCHEMA,
        niche=H0ReactLoop.NICHE,
    )
