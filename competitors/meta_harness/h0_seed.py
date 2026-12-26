"""H0 seed agent for the Meta-Harness Terminal-Bench 2 search loop.

A single-file port of this repo's H0 harness (h0/compose.py DEFAULT_BUNDLE + the TB2 adapter), written in the form
Meta-Harness candidates take: class `AgentHarness`, a subclass of harbor's Terminus2, loaded by
`harbor run --agent-import-path agents.h0_seed:AgentHarness`.

Behaviour (same as H0 on TB2):
- system prompt = ReAct prompt + the TB2 guidance; first user message = instruction + `pwd; ls -la` output;
- native tools `bash(command, timeout_sec)` and `finish(summary)`; each bash call runs in a fresh bash process,
  the working directory persists through a file in the container, the command timeout is 180 s (max 1800 s);
- one tool call executed per step, observation truncated head+tail to 8000 chars and fed back;
- context: system + pinned first message + the last 30 assistant turns, tool outputs capped at 6000 chars;
- the run ends on `finish`, after 100 steps, or after 3 consecutive replies without a tool call;
  2 steps before the step budget ends the agent is asked to finish, and the last step offers only `finish`;
- temperature 0.0, max_tokens 2048 per call.
No tmux: `setup` does not start a terminal session (H0 does not use one).
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import shlex
import time
from pathlib import Path
from typing import Any

import litellm
from harbor.agents.terminus_2.terminus_2 import Terminus2
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

SYSTEM_PROMPT = (
    "You are an autonomous agent that solves tasks by interacting with an environment through the provided "
    "tools. Work in a ReAct style: before every tool call, briefly state your reasoning about what you have "
    "learned and what to do next, then call exactly one tool. Base every decision on the observations you "
    "actually received; do not invent results."
)

GUIDANCE = """You are an autonomous agent solving a task inside a Linux container, using a bash shell.
- Use the `bash` tool to run commands. Each call runs in a fresh bash process; the working directory persists
  between calls, environment variables do not (put them in a file and `source` it if you need them).
- Commands time out after `timeout_sec` (default 180 s, max 1800 s). Start long-running services in the background
  with `nohup ... > /tmp/x.log 2>&1 &` so the call returns.
- There is no interactive terminal: do not start editors or pagers; write files with heredocs or scripts.
- Explore before acting, verify your result yourself (run the program, check the files the task asks for).
- When the task is complete, call `finish`. The container is graded after you finish, by hidden tests."""

TOOLS = [
    {"type": "function", "function": {
        "name": "bash",
        "description": "Run a bash command in the task container. Returns combined stdout/stderr and the exit code.",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string", "description": "The bash command(s) to run."},
            "timeout_sec": {"type": "integer", "description": "Timeout in seconds (default 180, max 1800)."}},
            "required": ["command"]}}},
    {"type": "function", "function": {
        "name": "finish",
        "description": "Declare the task complete. The container is then graded.",
        "parameters": {"type": "object", "properties": {
            "summary": {"type": "string", "description": "One-line summary of what was done."}}}}},
]
FINISH = "finish"
MAX_STEPS = 100
DEFAULT_CMD_TIMEOUT = 180
MAX_CMD_TIMEOUT = 1800
CWD_FILE = "/tmp/.agent_cwd"
MAX_NO_ACTION = 3
BUDGET_NUDGE_STEPS = 2
KEEP_TURNS = 30
CTX_OBS_CHARS = 6000
OBS_CHARS = 8000
TEMPERATURE = 0.0
MAX_TOKENS = 2048
MAX_RETRIES = 8
BAD_ARGS = ("Your tool-call arguments were not valid JSON (they may have been cut off by the output length limit). "
            "Re-send the call with valid JSON arguments; keep them shorter.")


def truncate(text: str, limit: int) -> str:
    text = "" if text is None else str(text)
    if len(text) <= limit:
        return text
    half = limit // 2
    return text[:half] + f"\n...[truncated {len(text) - limit} chars]...\n" + text[-half:]


def _json_objects(text: str):
    """Every balanced top-level {...} in free text that decodes as JSON."""
    i = text.find("{")
    while i != -1:
        depth, in_str, esc, end = 0, False, False, -1
        for j in range(i, len(text)):
            c = text[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    end = j
                    break
        if end == -1:
            return
        try:
            yield json.loads(text[i:end + 1])
            i = text.find("{", end + 1)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)


def _decode_args(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    raw = raw or "{}"
    try:
        args = json.loads(raw)
        if isinstance(args, str):
            args = json.loads(args)
        if isinstance(args, dict):
            return args
    except (json.JSONDecodeError, TypeError):
        pass
    for obj in _json_objects(str(raw)):
        if isinstance(obj, dict):
            return obj
    return {"_raw": raw}


_TC_BLOCK = re.compile(r"<tool_call>(.*?)(?:</tool_call>|$)", re.S)
_ARG_KV = re.compile(r"<arg_key>\s*(.*?)\s*</arg_key>\s*<arg_value>(.*?)</arg_value>", re.S)
_FN_BLOCK = re.compile(r"<function=([\w.\-]+)>(.*?)(?:</function>|$)", re.S)
_PARAM = re.compile(r"<parameter=([\w.\-]+)>\s*(.*?)\s*</parameter>", re.S)


def _value(v: str):
    v = v.strip()
    try:
        return json.loads(v) if v[:1] in "[{" else v
    except json.JSONDecodeError:
        return v


def _text_calls(txt: str):
    """Text tool-call formats some models emit even when native tools are offered."""
    for body in _TC_BLOCK.findall(txt):
        body = body.strip()
        if body.startswith("{"):
            for d in _json_objects(body):
                if isinstance(d, dict) and "name" in d:
                    yield str(d["name"]), _decode_args(d.get("arguments", d.get("parameters", {})))
        else:
            name = re.split(r"[\s<]", body, maxsplit=1)[0]
            yield name, {k: _value(v) for k, v in _ARG_KV.findall(body)}
    for name, body in _FN_BLOCK.findall(txt):
        yield name, {k: _value(v) for k, v in _PARAM.findall(body)}
    for d in _json_objects(txt):
        if isinstance(d, dict) and isinstance(d.get("name"), str) and ("arguments" in d or "parameters" in d):
            yield d["name"], _decode_args(d.get("arguments", d.get("parameters", {})))


def _tool_arg(args: dict, key: str, *aliases: str):
    if "_raw" in args:
        return None
    for k in (key, *aliases):
        if k in args:
            return args[k]
    strs = [v for v in args.values() if isinstance(v, str)]
    return strs[0] if len(strs) == 1 else ""


def _valid_tool_args(messages: list[dict]) -> list[dict]:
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


class AgentHarness(Terminus2):
    """H0 ReAct agent over native bash/finish tools (no tmux)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._usage = {"in": 0, "out": 0, "cache": 0, "calls": 0}
        self._traj: list[dict] = []

    @staticmethod
    def name() -> str:
        return "h0-seed"

    def version(self) -> str | None:
        return "1.0.0"

    async def setup(self, environment: BaseEnvironment) -> None:
        return None

    # ------------------------------------------------------------------ environment
    async def _h0_exec(self, env: BaseEnvironment, command: str, timeout: int) -> str:
        wrapped = (f'cd "$(cat {CWD_FILE} 2>/dev/null || pwd)" 2>/dev/null; '
                   f'{command}\n__ec=$?; pwd > {CWD_FILE} 2>/dev/null; exit $__ec')
        inner = f"timeout -k 5 {timeout} bash -c {shlex.quote(wrapped)}"
        script = f"if command -v timeout >/dev/null 2>&1; then {inner}; else bash -c {shlex.quote(wrapped)}; fi"
        try:
            r = await asyncio.wait_for(env.exec(f"bash -c {shlex.quote(script)}", timeout_sec=timeout + 30),
                                       timeout=timeout + 60)
        except (asyncio.TimeoutError, TimeoutError):
            return f"[command timed out after {timeout}s]"
        except Exception as e:  # harbor raises on its own exec timeout
            if "timeout" in type(e).__name__.lower() or "timed out" in str(e).lower():
                return f"[command timed out after {timeout}s]"
            return f"[exec error: {type(e).__name__}: {str(e)[:300]}]"
        out = (r.stdout or "") + (r.stderr or "")
        if r.return_code == 124:
            return f"{out}\n[command timed out after {timeout}s]"
        return f"{out}\n[exit code {r.return_code}]"

    # ------------------------------------------------------------------ llm
    async def _h0_llm(self, messages: list[dict], tools: list[dict], tool_choice: Any = None):
        kw: dict[str, Any] = {"model": self._model_name, "messages": _valid_tool_args(messages), "tools": tools,
                              "temperature": TEMPERATURE, "max_tokens": MAX_TOKENS, "timeout": 300,
                              "drop_params": True, "stream": False}
        if getattr(self._llm, "_api_base", None):
            kw["api_base"] = self._llm._api_base
        if tool_choice is not None:
            kw["tool_choice"] = tool_choice
        last = None
        for attempt in range(MAX_RETRIES):
            try:
                resp = await litellm.acompletion(**kw)
                if not resp.choices:
                    raise RuntimeError("no choices")
                u = getattr(resp, "usage", None)
                if u is not None:
                    self._usage["in"] += int(getattr(u, "prompt_tokens", 0) or 0)
                    self._usage["out"] += int(getattr(u, "completion_tokens", 0) or 0)
                    det = getattr(u, "prompt_tokens_details", None)
                    self._usage["cache"] += int(getattr(det, "cached_tokens", 0) or 0) if det else 0
                self._usage["calls"] += 1
                return resp.choices[0].message
            except (litellm.exceptions.ContextWindowExceededError, litellm.exceptions.AuthenticationError):
                raise
            except Exception as e:
                last = e
                await asyncio.sleep(min(60, 2 ** attempt + random.random()))
        raise RuntimeError(f"LLM failed after {MAX_RETRIES} retries: {last}")

    @staticmethod
    def _h0_parse(msg) -> list[dict]:
        acts = []
        for tc in getattr(msg, "tool_calls", None) or []:
            fn = tc.function
            raw = fn.arguments or "{}"
            acts.append({"tool": fn.name or "", "args": _decode_args(raw), "id": tc.id,
                         "fn": {"name": fn.name or "", "arguments": raw}})
        if acts:
            return acts
        names = {t["function"]["name"] for t in TOOLS}
        for name, args in _text_calls(getattr(msg, "content", None) or ""):
            if name in names:
                return [{"tool": name, "args": args, "id": None, "fn": None}]
        return []

    @staticmethod
    def _h0_context(history: list[dict]) -> list[dict]:
        msgs = [{"role": "system", "content": SYSTEM_PROMPT + "\n\n" + GUIDANCE}]
        if not history:
            return msgs
        head, rest = history[0], history[1:]
        groups, cur = [], []
        for m in rest:
            if m["role"] == "assistant" and cur:
                groups.append(cur)
                cur = []
            cur.append(m)
        if cur:
            groups.append(cur)
        dropped = max(0, len(groups) - KEEP_TURNS)
        msgs.append(head)
        if dropped:
            msgs.append({"role": "user", "content": f"[{dropped} earlier steps omitted from context]"})
        for g in groups[dropped:]:
            for m in g:
                if m["role"] == "tool" and len(m.get("content") or "") > CTX_OBS_CHARS:
                    c = m["content"]
                    m = {**m, "content": c[:CTX_OBS_CHARS] + f"\n...[truncated {len(c) - CTX_OBS_CHARS} chars]"}
                msgs.append(m)
        return msgs

    @staticmethod
    def _h0_reply(history: list[dict], act: dict, text: str) -> None:
        if act["id"]:
            history.append({"role": "tool", "tool_call_id": act["id"], "content": text})
        else:
            history.append({"role": "user", "content": f"Observation:\n{text}"})

    # ------------------------------------------------------------------ main loop
    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        t0 = time.time()
        outcome = "max_steps"
        step = 0
        try:
            first = await self._h0_exec(environment, "pwd; ls -la", 60)
            history: list[dict] = [{"role": "user",
                                    "content": f"{instruction}\n\nInitial observation:\n$ pwd; ls -la\n{first}"}]
            no_action, nudged = 0, False
            while step < MAX_STEPS:
                tools, tool_choice = TOOLS, None
                remaining = MAX_STEPS - step
                if remaining <= BUDGET_NUDGE_STEPS and not nudged:
                    history.append({"role": "user", "content": f"Only {remaining} step(s) left. Call `{FINISH}` now "
                                    "with your best final answer based on the evidence gathered so far."})
                    nudged = True
                if remaining == 1:
                    tools = [t for t in TOOLS if t["function"]["name"] == FINISH]
                    tool_choice = {"type": "function", "function": {"name": FINISH}}
                msg = await self._h0_llm(self._h0_context(history), tools, tool_choice)
                acts = self._h0_parse(msg)
                am: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
                native = [a for a in acts if a["id"]]
                if native:
                    am["tool_calls"] = [{"id": a["id"], "type": "function", "function": a["fn"]} for a in native]
                history.append(am)
                self._traj.append({"step": step, "assistant": msg.content or "",
                                   "calls": [{"tool": a["tool"], "args": a["args"]} for a in acts]})
                if not acts:
                    no_action += 1
                    if no_action >= MAX_NO_ACTION:
                        outcome = "no_progress"
                        break
                    history.append({"role": "user", "content": "You did not call a tool. Continue by calling exactly "
                                                               "one tool."})
                    continue
                no_action = 0
                act = acts[0]
                offered = {t["function"]["name"] for t in tools}
                if act["tool"] not in offered:
                    for a in acts:
                        self._h0_reply(history, a, f"Tool '{a['tool']}' is not available now. Available: "
                                                f"{sorted(offered)}.")
                    step += 1
                    continue
                for extra in acts[1:]:
                    if extra["id"]:
                        history.append({"role": "tool", "tool_call_id": extra["id"],
                                        "content": "Ignored: only one tool call is executed per step."})
                step += 1
                if act["tool"] == FINISH:
                    outcome = "finish"
                    break
                cmd = _tool_arg(act["args"], "command", "cmd", "script", "keystrokes")
                if cmd is None:
                    obs = BAD_ARGS
                else:
                    try:
                        to = int(act["args"].get("timeout_sec") or DEFAULT_CMD_TIMEOUT)
                    except (TypeError, ValueError):
                        to = DEFAULT_CMD_TIMEOUT
                    to = max(1, min(MAX_CMD_TIMEOUT, to))
                    obs = await self._h0_exec(environment, str(cmd), to)
                obs = truncate(obs, OBS_CHARS)
                self._traj[-1]["observation"] = obs
                self._h0_reply(history, act, obs)
        finally:
            context.n_input_tokens = self._usage["in"]
            context.n_output_tokens = self._usage["out"]
            context.n_cache_tokens = self._usage["cache"]
            context.metadata = {"outcome": outcome, "steps": step, "llm_calls": self._usage["calls"],
                                "wall_s": round(time.time() - t0, 1)}
            try:
                Path(self.logs_dir, "trajectory_h0.json").write_text(json.dumps(
                    {"outcome": outcome, "steps": step, "usage": self._usage, "steps_log": self._traj}, indent=1))
            except Exception:
                pass
