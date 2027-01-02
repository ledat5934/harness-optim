"""I-104 COMPANION LAB, the runtime: a program of the pipeline that accompanies a whole run, for any benchmark.

The places opened so far are single points of a run: the search tool (I-85), the answer step (I-77), the end (I-83, I-103). The main loop edits
points in the middle, but only with rules that make no model call. This module opens all of them at once and leaves the agent loop as it is:

    def beside(event, task, steps, act, chat, chat_many, tools, left, memo) -> str | None

is called at every point where the loop meets the environment: before the first model call ("start"), after each tool call and before the agent
reads its result ("result"), and when the agent ends the run ("end"). It may call tools and the model, and what it returns is what the agent reads.
`close` of b4_close is the special case that acts at "end" only; a text written in advance is the special case that acts at "start" only.

The delivered harness is the host harness plus `beside_part.py`. The limit of tool calls of the benchmark holds for the agent and the part
together. Nothing here says what a part should do.
"""
from __future__ import annotations

import ast
import json
import re
import traceback
import types
from pathlib import Path

from baselines import b4_tool as T
from baselines.b4_close import CallCap, _plain
from benchmarks.common import StepResult, agent_call
from llm import pooled

FILE = "beside_part.py"
CALLS = 120           # model calls of the part per run
GO_ON = 6             # times one run may be continued after the agent ended it
SIGNATURE = r"^def beside\("
TURNS = 200000        # rounds of all `while` loops of the part per run
TEXT = 100000         # characters of one text of the part at most: a longer one could make every later turn of the agent fail
REFUSED = 40          # tool calls beyond the limit after which the part is stopped at this event
SPENT = "The limit of tool calls of this task is used up; no further tool call is executed."


def check(src: str, imports, lint=lambda s: None) -> str:
    return T.safe(src, imports) or lint(src) or ("" if re.search(SIGNATURE, src, re.M) else "the module does not define `beside`")


def source(root) -> str | None:
    f = Path(root) / FILE
    return f.read_text(encoding="utf-8") if f.exists() else None


class _Counted(ast.NodeTransformer):
    """Every round of a `while` loop is counted: a loop that does not end must end the event, not hang the run."""

    def visit_While(self, node):
        self.generic_visit(node)
        tick = ast.copy_location(ast.Expr(ast.Call(ast.Name("_tick", ast.Load()), [], [])), node)
        node.body.insert(0, ast.fix_missing_locations(tick))
        return node


def module(src: str) -> dict:
    n = [0]

    def tick():
        n[0] += 1
        if n[0] > TURNS:
            n[0] = 0
            raise RuntimeError("a while loop does not end")
    ns: dict = {"_tick": tick}
    exec(compile(_Counted().visit(ast.parse(src)), "beside", "exec"), ns)
    return ns


def replaying(client) -> bool:
    """`client` serves the saved answers of a stored run, in the order in which they were given."""
    return getattr(client, "live", None) is False


def root_of(src: str, dest: Path, parent: Path) -> Path:
    from baselines import common as C
    f = dest / FILE
    if not (f.exists() and f.read_text(encoding="utf-8") == src):
        C.new_candidate(dest, parent, {"method": "beside"})
        f.write_text(src, encoding="utf-8")
    return dest


class Beside:
    """`env` and `llm` for the host harness, with the part between them and the real ones. `used()`: tool calls the whole run has made (the hand-in
    is not counted, as in the benchmark). `own`: the client of the part's own model calls, outside the limit of the agent's."""
    PART = "beside_part"   # the name under which its calls are recorded
    ENTRY = "beside"

    def __init__(self, src, task, env, llm, rec, used, own=None):
        self.task, self.real, self.rec, self.used = task, env, rec, used
        self.agent, self.ask, self.fin = llm, own or llm, getattr(task, "finish_tool", "") or None
        self.steps, self.said, self.memo, self.fault = [], [], {}, []
        self.told = self.carry = ""                         # its text for the whole run; what the agent was told when it tried to hand in
        self.started = self.over = self.ended = False       # `over`: a hand-in or end signal stands; `ended`: "end" has been asked for it
        self.refused = 0
        self.aside: list = []                               # hand-ins held back since the agent's last executed call, as the agent sees them
        self.n = {"calls": 0, "tokens": 0, "actions": 0, "events": 0, "texts": 0, "go_on": 0, "errors": 0}
        self.fn = None
        try:
            self.fn = module(src)[self.ENTRY]
        except Exception as e:  # noqa: BLE001
            self._raised(e)
        part = self

        class Env:
            def step(self, tool, args):
                return part._step(tool, dict(args or {}))

        class Llm:
            model = getattr(llm, "model", None)

            def chat(self, messages, *a, **k):
                return part._agent(messages, a, k) if agent_call(str(k.get("tag") or "")) else llm.chat(messages, *a, **k)
        self.env, self.llm = Env(), Llm()

    # ---- what the part may use
    def left(self):
        return max(0, self.task.max_steps - self.used())

    def _act(self, tool, args=None):
        args = dict(args or {})
        if tool != self.fin and self.left() <= 0:
            self.refused += 1
            if self.refused > REFUSED:
                self.refused = 0
                raise RuntimeError("the part goes on calling tools although the limit of tool calls is used up")
            return SPENT
        r = self.real.step(tool, args)
        self.n["actions"] += tool != self.fin
        self.rec.step(tool, args, r.observation, by=self.PART)
        self.over = bool(r.done) or (tool == self.fin and self.fin is not None)  # the last hand-in stands until the agent goes on
        return r.observation

    def _one(self, messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
        if self.n["calls"] >= CALLS:
            raise CallCap(f"more than {CALLS} model calls")
        self.n["calls"] += 1
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        if not (isinstance(messages, list) and messages and all(isinstance(m, dict) and m.get("role") and ("content" in m or m.get("tool_calls")) for m in messages)):
            raise ValueError("`messages` must be a string or a list of {'role': ..., 'content': ...}; `chat_many` takes a list of such messages")
        ask = lambda ms, **k: self.ask.chat(ms, tag=f"h:{self.task.benchmark}:check", **k)   # not a turn of the agent: a replay serves its saved answer
        try:
            r = ask(messages, tools=tools, tool_choice=tool_choice, temperature=temperature, max_tokens=max_tokens)
        except Exception as e:
            if type(e).__name__ == "LLMError" and re.search(r"HTTP (4\d\d|500)", str(e)):  # the gateway, or what the part sent? a plain question tells
                try:
                    ask([{"role": "user", "content": "Answer with OK."}], max_tokens=200)
                except Exception:  # noqa: BLE001
                    pass
                else:
                    raise ValueError(f"the model refuses these messages or tools: {str(e)[-200:]}") from None
            self.fault.append(e)
            raise
        self.n["tokens"] += r.prompt_tokens + r.completion_tokens
        return r

    def _keep(self, rs):
        for r in rs:
            self.rec.llm(r, step=self.rec.steps, check=self.PART)
        return [_plain(r) for r in rs]

    def _chat(self, messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
        r = self._keep([self._one(messages, tools, tool_choice, temperature, max_tokens)])[0]
        return types.SimpleNamespace(content=r["content"], tool_calls=r["tool_calls"])

    def _chat_many(self, batch, temperature=None, max_tokens=None):
        one = lambda m: self._one(m, None, None, temperature, max_tokens)
        rs = self._keep([one(m) for m in batch] if replaying(self.ask) else pooled(one, list(batch)))
        return [types.SimpleNamespace(content=r["content"], tool_calls=None) for r in rs]

    def _raised(self, e):
        at = [f for f in traceback.extract_tb(e.__traceback__) if f.filename == "beside"]
        self.n["errors"] += 1
        self.n.setdefault("error", f"{type(e).__name__}: {e}"[:250] + (f" (line {at[-1].lineno}, in {at[-1].name})" if at else ""))

    def event(self, name) -> str | None:
        """What the part says at this point. A part that raises says nothing at this point and is asked again at the next one."""
        if self.fn is None:
            return None
        self.n["events"] += 1
        text = None
        try:  # in this thread: the clock of the environment reads per thread what model calls waited for the provider
            text = self.fn(name, self.task.instruction, [dict(s) for s in self.steps], self._act, self._chat, self._chat_many,
                           list(self.task.tools or []), self.left(), self.memo)
        except Exception as e:  # noqa: BLE001
            self._raised(e)
        for e in self.fault:  # a fault of the gateway is not a result of the part, also when the part itself caught it
            if type(e).__name__ in ("LLMError", "BudgetExceeded"):
                raise e
        if text is None:
            return None
        text = str(text)[:TEXT]
        self.n["texts"] += 1
        raw = self.steps[-1]["text"] if name == "result" else ""  # the run records what the agent read; what it replaced is kept here
        self.rec.note("beside_says", at=name, text=str(text)[:20000], **({"instead_of": raw[:20000]} if name == "result" else {}))
        return str(text)

    # ---- between the host harness and the environment
    def _agent(self, messages, a, k):
        """One turn of the agent. A reply that hands in through the finish tool is held back while the part answers it with a text."""
        if not self.started:
            self.started = True
            self.told = self.event("start") or ""
        while True:
            ms = [dict(m) for m in messages]
            if self.told:
                i = next((i for i, m in enumerate(ms) if m.get("role") == "user"), None)
                if i is not None:
                    ms[i]["content"] = f"{ms[i].get('content') or ''}\n\n{self.told}"
            r = self.agent.chat(ms + self.aside, *a, **k)
            if getattr(r, "content", None):
                self.said.append(str(r.content))
            calls = getattr(r, "tool_calls", None) or []
            first = calls[0]["function"]["name"] if calls else None
            if not self.fin or first != self.fin:
                self.aside = []
                return r
            self.over = False
            may = self.n["go_on"] < GO_ON and self.left() > 0 and not k.get("tool_choice")  # its last step: the loop accepts nothing but a hand-in
            self.steps.append({"tool": first, "args": _args(calls[0]), "text": "", "said": "\n".join(self.said), "ended": True})
            self.said = []
            text = self.event("end")
            self.ended = True
            if text is None or not may:
                self.aside = []
                return r
            self.n["go_on"] += 1
            self.ended, self.over = False, False
            self.steps[-1] |= {"text": text, "ended": False}
            self.carry = text
            self.rec.llm(r, step=self.rec.steps, check="held_back")
            self.aside += [{"role": "assistant", "content": r.content or "", "tool_calls": calls[:1]},
                           {"role": "tool", "tool_call_id": calls[0].get("id"), "content": text}]

    def _step(self, tool, args):
        if self.fin and tool == self.fin:
            if self.over:  # the part has handed in itself at "end": its hand-in stands
                return StepResult("", done=True)
            return self.real.step(tool, args)
        r = self.real.step(tool, args)
        self.steps.append({"tool": tool, "args": args, "text": r.observation, "said": "\n".join(self.said), "ended": bool(r.done)})
        self.said, self.over = [], bool(r.done)
        text = self.event("end" if r.done else "result")
        if r.done and text is not None and self.n["go_on"] < GO_ON and self.left() > 0:  # the environment's own end signal: the agent goes on
            self.n["go_on"] += 1
            self.steps[-1]["ended"], self.over = False, False
            return StepResult(text, done=False, info=r.info)
        if r.done:
            self.ended = True
            return r
        obs = r.observation if text is None else text
        if self.carry:  # what the agent was told when it tried to hand in; its loop has not seen that exchange
            obs, self.carry = f"[When you tried to hand in, you were told: {self.carry}]\n\n{obs}", ""
        return StepResult(obs, done=self.over, info=r.info)

    def finish(self):
        """After the loop: a run that stopped without a hand-in or an end signal (limit of steps, no tool call) still reaches "end" once."""
        if not self.ended and not self.over:
            self.event("end")
        self.rec.note("beside_part", left=self.left(), **self.n)
        return self.n


def _args(call) -> dict:
    try:
        d = json.loads(call["function"].get("arguments") or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}
