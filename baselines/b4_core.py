"""The core of a harness as one program: the loop, the context the model gets, what is recalled into it, and how tools are offered, read and shown.

    class Loop:    def __init__(self, old): ...    def run(self, task, env, h, llm, rec) -> LoopOutcome
    class Context: def __init__(self, old): ...    def build(self, system, task, history, memory_notes) -> list[dict]
    class Memory:  def __init__(self, old): ...    def recall(self, task) -> str
    class Tools:   def __init__(self, old): ...    def tools(self, task), parse(self, resp, task), format_observation(self, action, result, task)

A module defines one or several of these classes; what it leaves out stays as it is. `old` is the component the class takes the place of, so a class may
change one thing and pass the rest on. The classes take the slots of the starting harness (h0/protocols.py): this file only writes the registration, so the
delivered harness is an ordinary root. Nothing here says what a class should do.
"""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

from baselines import common as C

SLOT = {"Loop": "agent_loop", "Context": "context_mgmt", "Memory": "memory", "Tools": "tool_policy"}
NEEDS = {"Loop": ("run",), "Context": ("build",), "Memory": ("recall",), "Tools": ("tools", "parse", "format_observation")}
SAFE = ("getattr", "hasattr")
END = '''

def register(reg):
    for cls, slot, name, config in {rows!r}:
        def make(_, cls=globals_[cls], slot=slot, name=name, config=config):
            new = cls(reg.instantiate(slot, name, config))
            if slot == "memory" and not hasattr(new, "update"):
                new.update = lambda *a, **k: None
            return new
        reg.register(slot, {name!r}, make, "written by the pipeline")
'''


def classes(src: str) -> list[str]:
    return [n.name for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name in SLOT]


def check(src: str, lint=lambda s: None) -> str:
    """`lint` holds the rules for components (allowed imports and names)."""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return f"syntax error: {e.msg}, in line {e.lineno}: {(e.text or '').rstrip()[:200]}"
    bad = lint(src)
    if bad:
        return bad
    if any(isinstance(n, ast.FunctionDef) and n.name == "register" for n in tree.body):
        return "leave `register` out; the pipeline writes it"
    have = classes(src)
    if not have:
        return f"the module defines none of the classes {', '.join(SLOT)}"
    for n in tree.body:
        if isinstance(n, ast.ClassDef) and n.name in SLOT and not n.bases:
            mine = {f.name: f for f in n.body if isinstance(f, ast.FunctionDef)}
            miss = [f for f in NEEDS[n.name] if f not in mine and "__getattr__" not in mine]
            if miss:
                return f"the class {n.name} does not define {', '.join(miss)}"
            if "__init__" not in mine or len(mine["__init__"].args.args) != 2:
                return f"{n.name}.__init__ must take exactly one argument, `old`"
    return ""


def name_of(src: str) -> str:
    return "core_" + hashlib.sha256(src.encode()).hexdigest()[:8]


def write(src: str, root: Path) -> None:
    """Puts the module into a candidate root on top of the components it has."""
    b = json.loads((root / "bundle.json").read_text()) if (root / "bundle.json").exists() else {}
    b = {s: ({"name": v} if isinstance(v, str) else v) for s, v in b.items()}
    name, rows = name_of(src), []
    for c in classes(src):
        old = b.get(SLOT[c]) or {"name": "default"}
        rows.append((c, SLOT[c], old["name"], old.get("config") or {}))
        b[SLOT[c]] = {"name": name, "config": {}}
    text = src.rstrip("\n") + "\n" + END.format(rows=rows, name=name).replace("globals_[cls]", "{" + ", ".join(f"{c!r}: {c}" for c, *_ in rows) + "}[cls]")
    (root / "variants" / "agent_loop" / f"{name}.py").write_text(text, encoding="utf-8")
    (root / "bundle.json").write_text(json.dumps(b, indent=1), encoding="utf-8")


INTERFACE = """A Python module that defines one or several of these classes. A class takes the place of a component of the harness; what you leave out stays as it is.
```python
class Loop:                                  # the agent's main loop
    def __init__(self, old): ...
    def run(self, task, env, h, llm, rec): ...              # -> LoopOutcome
class Context:                               # the messages the model gets at every step
    def __init__(self, old): ...
    def build(self, system, task, history, memory_notes): ...   # -> list of chat messages
class Memory:                                # texts recalled into the context at the start of a run: knowledge, skills, procedures
    def __init__(self, old): ...
    def recall(self, task): ...                             # -> str
class Tools:                                 # which tools are offered, how a reply becomes actions, how a result is shown
    def __init__(self, old): ...
    def tools(self, task): ...                              # -> list of tool schemas
    def parse(self, resp, task): ...                        # -> list of Action
    def format_observation(self, action, result, task): ... # -> str
```
`old` is the component of the present harness; a class may call it and change only a part. The types:
```python
{protocols}
```
- `env.step(tool, args)` executes a tool call and returns a StepResult (`.observation`, `.done`). `h` holds the components of the run: `h.context_mgmt`, `h.memory`,
  `h.tool_policy`, `h.verifier`, `h.system_prompt`.
- `llm.chat(messages, tools=None, tag=f"h:{{task.benchmark}}", tool_choice=None, temperature=None, max_tokens=None)` returns an object with `.content` and
  `.tool_calls`. The loop passes every reply to `rec.llm(resp, step=state.step)` and every executed call to `rec.step(tool, args, observation)`. A model call that is not a
  turn of the agent has the tag f"h:{{task.benchmark}}:check".
- At most {max_steps} tool calls are executed per run and at most {max_calls} model calls; one model call more ends the run as failed. A task may have no `finish_tool`; then the
  environment ends the run.
- Message histories must stay valid: every native tool call is answered by one tool message with its id.
- An object of every class is made for each run; keep what belongs to a run in the object. Nothing is kept from one run to another."""


def interface(max_steps: int) -> str:
    from baselines import b4_bigmove as G
    return INTERFACE.format(protocols=G.protocols_text().strip(), max_steps=max_steps, max_calls=G.CALLS_PER_STEP * max_steps)


def gate(root: Path) -> str:
    from baselines.proposer_io import gate_hint
    ok, log = C.static_gate(root)
    return "" if ok else "it does not load or fails an offline toy run:\n" + log[-1500:] + gate_hint(log)
