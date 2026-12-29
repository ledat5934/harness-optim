"""New tools, the runtime: tools that the harness offers to the agent and answers itself, for any benchmark.

    TOOLS = [{"name": ..., "description": ..., "parameters": {JSON schema of the arguments}}, ...]
    def call(name, args, task, steps, act, chat, chat_many, left, memo) -> str

They stand beside the environment's tools; one with the name of an environment tool takes its place (the environment's own stays reachable from
inside, through `act`). What a tool does in the environment goes through the environment's own tools, so the limit of tool calls of the benchmark holds
for the agent and its tools together. The delivered harness is the host harness plus `tool_part.py`.
Nothing here says which tools an agent should have.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from baselines import b4_beside as BS
from baselines import b4_tool as T
from benchmarks.common import StepResult

FILE = "tool_part.py"
MOST = 4              # tools of one module
DESCRIBED = 1200      # characters of one description
SIGNATURE = r"^def call\(\s*name\s*,\s*args\s*,\s*task\s*,\s*steps\s*,\s*act\s*,\s*chat\s*,\s*chat_many\s*,\s*left\s*,\s*memo\s*\)"
NAME = r"[a-z][a-z0-9_]{1,40}"


def listed(src: str):
    """TOOLS of a module, read without running it; None if it is not a literal list."""
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "TOOLS" for t in n.targets):
            try:
                return ast.literal_eval(n.value)
            except ValueError:
                return None
    return None


def check(src: str, imports, lint=lambda s: None, finish: str = "") -> str:
    bad = T.safe(src, imports) or lint(src)
    if bad:
        return bad
    ts = listed(src)
    if not isinstance(ts, list) or not 1 <= len(ts) <= MOST:
        return f"`TOOLS` must be a literal list of 1 to {MOST} tools"
    for t in ts:
        if not isinstance(t, dict) or not re.fullmatch(NAME, str(t.get("name") or "")):
            return "every tool needs a `name` of small letters, digits and underscores"
        if t["name"] == finish:
            return f"`{finish}` cannot be replaced"
        if not str(t.get("description") or "").strip() or len(t["description"]) > DESCRIBED:
            return f"the tool {t['name']} needs a `description` of at most {DESCRIBED} characters"
        p = t.get("parameters")
        if not isinstance(p, dict) or p.get("type") != "object" or not isinstance(p.get("properties"), dict) or \
                not all(isinstance(v, dict) for v in p["properties"].values()):
            return f"the `parameters` of {t['name']} must be a JSON schema {{'type': 'object', 'properties': {{...}}, 'required': [...]}}"
    if len({t["name"] for t in ts}) != len(ts):
        return "two tools have the same name"
    return "" if re.search(SIGNATURE, src, re.M) else "the module does not define `call(name, args, task, steps, act, chat, chat_many, left, memo)`"


def source(root) -> str | None:
    f = Path(root) / FILE
    return f.read_text(encoding="utf-8") if f.exists() else None


class NewTools(BS.Beside):
    """`env` for the host harness: a call of one of the new tools is answered by the module, every other call goes to the environment as before."""
    PART, ENTRY = "tool_part", "call"

    def __init__(self, src, task, env, llm, rec, used, own=None):
        super().__init__(src, task, env, llm, rec, used, own)
        self.n = {"used": 0, "calls": 0, "tokens": 0, "actions": 0, "errors": 0}
        ts = listed(src) or []
        self.names, self.theirs = {t["name"] for t in ts}, {t["function"]["name"] for t in task.tools}
        task.tools = [t for t in task.tools if t["function"]["name"] not in self.names] + [
            {"type": "function", "function": {k: t[k] for k in ("name", "description", "parameters")}} for t in ts]

    def _act(self, tool, args=None):
        if tool == self.fin or tool not in self.theirs:
            raise ValueError(f"no such tool of the environment here: {tool!r} (there are: {sorted(self.theirs - {self.fin})})")
        return super()._act(tool, args)

    def _step(self, tool, args):
        if tool not in self.names:
            r = self.real.step(tool, args)
            if tool != self.fin:
                self.steps.append({"tool": tool, "args": args, "text": r.observation})
            return r
        self.n["used"] += 1
        self.over, text = False, None
        if self.fn is not None:
            try:
                text = self.fn(tool, dict(args), self.task.instruction, [dict(s) for s in self.steps], self._act, self._chat, self._chat_many, self.left(), self.memo)
                text = "The tool returned nothing." if text is None else str(text)[:BS.TEXT]
            except Exception as e:  # noqa: BLE001
                self._raised(e)
        for e in self.fault:  # a fault of the gateway is not a result of the tool
            if type(e).__name__ in ("LLMError", "BudgetExceeded"):
                raise e
        if text is None and tool in self.theirs and not self.over:   # the tool of the environment that it took the place of answers
            r = self.real.step(tool, args)
            self.steps.append({"tool": tool, "args": args, "text": r.observation})
            return r
        text = text if text is not None else f"The tool failed: {self.last}"
        self.steps.append({"tool": tool, "args": args, "text": text})
        self.rec.mark = {"own": True}
        return StepResult(text, done=self.over)

    last = ""

    def _raised(self, e):
        super()._raised(e)
        self.last = f"{type(e).__name__}: {e}"[:300]

    def finish(self):
        self.rec.note("tool_part", left=self.left(), **self.n)
        return self.n


INTERFACE = """A Python module with
```python
TOOLS = [{{"name": "...", "description": "what the agent reads about it", "parameters": {{"type": "object", "properties": {{...}}, "required": [...]}}}}]

def call(name, args, task, steps, act, chat, chat_many, left, memo):
    ...
    return text   # what the agent reads as the result
```
The agent sees these tools beside the tools of the environment and may call them like those. A tool with the name of an environment tool takes its place.
- `TOOLS`: a literal list of 1 to {most} tools; a description has at most {described} characters.
- `name`, `args`: the tool the agent called and its arguments. `task`: the task as the agent got it. `steps`: the agent's tool calls so far in order, a
  list of {{"tool": name, "args": dict, "text": the complete result}}.
- `act(tool, args)` executes a tool of the environment and returns its complete result as text. The agent and your tools share the limit of tool
  calls of a run; `left` is what remains. The call of your tool itself does not count, but it takes a turn of the agent. Work that is
  not done with a tool of the environment cannot reach it: your code has no other access.
- `chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None)` calls the fixed model with a string or a list of chat messages and
  returns an object with `.content`. `chat_many(batch, temperature=None, max_tokens=None)` does several such calls at the same time and returns the
  list of their results. At most {calls} model calls of your tools per run; a reply is cut at `max_tokens` (default 2048).
- `memo`: a dict that is yours for the whole run.
- If your code raises, the agent is told that the tool failed (or, where it took the place of an environment tool, that tool answers)."""


def interface() -> str:
    return INTERFACE.format(most=MOST, described=DESCRIBED, calls=BS.CALLS)
