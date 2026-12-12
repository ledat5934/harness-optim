"""H0 tools: native `bash(command, timeout_sec)` + `finish(summary)`, no tmux.

Port of this repo's H0 action surface (TB2 adapter) into the ModularRSI `tools` slot:
- the system prompt (ReAct prompt + TB2 guidance) and the tool schemas live here, because they define the
  action grammar; the agent_loop reads them through `system_prompt(ctx)` / `tool_schemas(ctx)`;
- `parse_llm_response` takes the JSON the agent_loop builds from one LLM reply
  (`{"content": str, "tool_calls": [{"id", "name", "arguments"}]}`), falls back to text tool-call formats
  when there is no native call, and returns the bash command of the first call (or `is_task_complete` for
  `finish`); the full action list is attached as `result.actions`;
- `execute` runs one command in a fresh `bash -c` inside the container: the working directory persists through
  a file, the command is wrapped in `timeout -k 5`, output = stdout+stderr + exit code. The output is stored in
  `ctx.shared.h0_last_output` for the observation module.
`setup` runs `pwd; ls -la` so the initial observation matches H0.
Helper tools (type `tool_helper`) are supported: a bash command whose first token is a helper name runs it.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import re
import shlex
from typing import Any

from harbor.agents.terminus_2_modular.protocols import (
    LLMResponseParseResult,
    ModuleCtx,
    ToolCall,
    ToolResult,
)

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
BASH = "bash"
FINISH = "finish"
DEFAULT_CMD_TIMEOUT = 180
MAX_CMD_TIMEOUT = 1800
CWD_FILE = "/tmp/.agent_cwd"
BAD_ARGS = ("Your tool-call arguments were not valid JSON (they may have been cut off by the output length limit). "
            "Re-send the call with valid JSON arguments; keep them shorter.")


# ---------------------------------------------------------------------------------------------- parsing helpers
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


class H0BashTools:
    NAME = "baseline"
    DESCRIPTION = ("H0 action surface: native bash(command, timeout_sec) + finish(summary) tools, each command in "
                   "a fresh bash process with a persisted working directory and a timeout; no tmux.")
    PARAMS_SCHEMA = {"helper_tools": "list[SolverHelper] (kernel-injected)"}
    NICHE = {"interaction": "non-interactive bash", "grammar": "native tool calls"}
    FINISH_TOOL = FINISH

    def __init__(self, helper_tools: list | None = None, **_ignored: Any):
        self._helpers = {getattr(h, "name", ""): h for h in (helper_tools or []) if getattr(h, "name", "")}

    # ------------------------------------------------------------------ prompt / grammar
    def system_prompt(self, ctx: ModuleCtx) -> str:
        text = SYSTEM_PROMPT + "\n\n" + GUIDANCE
        if self._helpers:
            lines = [f"- `{h.usage}`" for h in self._helpers.values()]
            text += ("\n\nExtra commands available through the `bash` tool (type them as the whole command):\n"
                     + "\n".join(lines))
        return text

    def tool_schemas(self, ctx: ModuleCtx, only_finish: bool = False) -> list[dict]:
        if only_finish:
            return [t for t in TOOLS if t["function"]["name"] == FINISH]
        return TOOLS

    def format_initial_prompt(self, instruction: str, terminal_state: str, ctx: ModuleCtx) -> str:
        return f"{instruction}\n\nInitial observation:\n{terminal_state}"

    def format_continuation_prompt(self, terminal_state: str, ctx: ModuleCtx) -> str:
        return f"Observation:\n{terminal_state}"

    def parse_llm_response(self, response: str) -> LLMResponseParseResult:
        try:
            payload = json.loads(response)
            if not isinstance(payload, dict):
                raise ValueError
        except (ValueError, TypeError):
            payload = {"content": response, "tool_calls": []}
        acts = []
        for tc in payload.get("tool_calls") or []:
            raw = tc.get("arguments") or "{}"
            acts.append({"tool": tc.get("name") or "", "args": _decode_args(raw), "id": tc.get("id"),
                         "fn": {"name": tc.get("name") or "", "arguments": raw}})
        if not acts:
            names = {t["function"]["name"] for t in TOOLS}
            for name, args in _text_calls(payload.get("content") or ""):
                if name in names:
                    acts = [{"tool": name, "args": args, "id": None, "fn": None}]
                    break
        res = LLMResponseParseResult(commands=[], is_task_complete=False, analysis=payload.get("content") or "")
        if not acts:
            res.error = "no_tool_call"
        else:
            act = acts[0]
            if act["tool"] == FINISH:
                res.is_task_complete = True
            elif act["tool"] == BASH:
                cmd = _tool_arg(act["args"], "command", "cmd", "script", "keystrokes")
                if cmd is None:
                    res.error, res.warning = "bad_args", BAD_ARGS
                else:
                    try:
                        to = int(act["args"].get("timeout_sec") or DEFAULT_CMD_TIMEOUT)
                    except (TypeError, ValueError):
                        to = DEFAULT_CMD_TIMEOUT
                    res.commands = [ToolCall(keystrokes=str(cmd), duration_sec=max(1, min(MAX_CMD_TIMEOUT, to)))]
            else:
                res.error = "unknown_tool"
        res.actions = acts  # type: ignore[attr-defined]
        return res

    # ------------------------------------------------------------------ lifecycle
    async def setup(self, ctx: ModuleCtx) -> None:
        out = await self._exec(ctx, "pwd; ls -la", 60)
        ctx.shared.h0_last_output = f"$ pwd; ls -la\n{out}"

    async def teardown(self, ctx: ModuleCtx) -> None:
        return None

    async def execute(self, call: ToolCall, ctx: ModuleCtx) -> ToolResult:
        cmd = call.keystrokes
        first = cmd.strip().split(maxsplit=1)[0] if cmd.strip() else ""
        if first in self._helpers:
            try:
                out = self._helpers[first].run(shlex.split(cmd)[1:], ctx)
                if inspect.isawaitable(out):
                    out = await out
                out, ok = str(out), True
            except Exception as e:  # helper bugs must not kill the run
                out, ok = f"[helper error: {type(e).__name__}: {str(e)[:300]}]", False
        else:
            out = await self._exec(ctx, cmd, int(call.duration_sec or DEFAULT_CMD_TIMEOUT))
            ok = out.rstrip().endswith("[exit code 0]")
        ctx.shared.h0_last_output = out
        return ToolResult(success=ok, output=out)

    @staticmethod
    async def _exec(ctx: ModuleCtx, command: str, timeout: int) -> str:
        env = ctx.state.env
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


def register(library):
    library.register(
        type_="tools",
        name=H0BashTools.NAME,
        factory=lambda params: H0BashTools(**params),
        description=H0BashTools.DESCRIPTION,
        params_schema=H0BashTools.PARAMS_SCHEMA,
        niche=H0BashTools.NICHE,
    )
