"""I-73 TEAM LAB: an experimenting agent that writes how several measured programs work together on one task.

I-72 leaves many complete programs, each measured on the training tasks. They solve different tasks, but the pipeline
keeps one and throws the others away. Here a trial is a program that may run some of them on the task before it answers:
`solve(messages, programs, act, chat, chat_many, tools, budget) -> answer`. How they are used is the agent's to find out.

In the laboratory a program that is run is not run again: the result is one of its stored runs on that task, drawn anew
per roll. So a trial costs only the calls of the new part, and the stored run has the distribution of a live one. In the
delivered harness (no store) the same code runs the programs live, each under the limits it was measured with.
Precondition: tool calls only read (two runs on one task must not disturb each other).
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

from baselines import b4_bigmove as G
from baselines import b4_lab as LB
from baselines import b4_solve as S
from baselines import common as C

NAME = "team"
GLUE = '''

# ---- written by the pipeline: runs `solve` as the agent loop of the harness, with the earlier programs at hand
class _TeamLoop:
    def __init__(self, cfg):
        self.cfg = cfg

    def run(self, task, env, h, llm, rec):
        import hashlib
        import json as _json
        import types
        from concurrent.futures import ThreadPoolExecutor
        from h0.protocols import LoopOutcome
        cfg = self.cfg
        first = task.instruction
        if task.initial_observation:
            first += "\\n\\nInitial observation:\\n" + task.initial_observation
        start = lambda: h.context_mgmt.build(h.system_prompt, task, [{"role": "user", "content": first}], h.memory.recall(task))
        offered = h.tool_policy.tools(task)
        fin = next(t["function"] for t in offered if t["function"]["name"] == task.finish_tool)
        tools = [t for t in offered if t["function"]["name"] != task.finish_tool]
        total = {"steps": 0, "calls": 0}

        def interface(note, steps=None):
            """act / chat / chat_many with limits of their own: the same for every program and for the team program."""
            n = {"steps": 0, "calls": 0}

            def act(tool, args):
                if tool == task.finish_tool:
                    return "the answer is given by returning it from solve"
                if n["steps"] >= cfg["actions"]:
                    return "The action budget of this task is used up; no further tool call is executed."
                n["steps"] += 1
                total["steps"] += 1
                r = env.step(tool, dict(args or {}))
                rec.step(tool, dict(args or {}), r.observation, **note)
                if steps is not None:
                    steps.append({"tool": tool, "args": dict(args or {}), "result": r.observation})
                return r.observation

            def _chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
                if isinstance(messages, str):
                    messages = [{"role": "user", "content": messages}]
                return llm.chat(messages, tools=tools, tag=f"h:{task.benchmark}", tool_choice=tool_choice,
                                temperature=temperature, max_tokens=max_tokens)

            def _take(k):
                if n["calls"] + k > cfg["calls"]:
                    raise RuntimeError(f"more than {cfg['calls']} model calls in one program")
                n["calls"] += k
                total["calls"] += k

            def _rec(r):
                rec.llm(r, step=total["steps"], **note)
                return r

            def chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
                _take(1)
                return _rec(_chat(messages, tools, tool_choice, temperature, max_tokens))

            def chat_many(batch, temperature=None, max_tokens=None):
                batch = list(batch)
                _take(len(batch))
                with ThreadPoolExecutor(8) as ex:
                    rs = list(ex.map(lambda m: _chat(m, None, None, temperature, max_tokens), batch))
                return [_rec(r) for r in rs]
            return act, chat, chat_many

        ran = {}

        def runner(name):
            def go():
                if name in ran:
                    return ran[name]
                if len(ran) >= cfg["members"]:
                    raise RuntimeError(f"more than {cfg['members']} programs in one run")
                out = types.SimpleNamespace(answer="", steps=[])
                ran[name] = out
                if cfg.get("store"):
                    paths = _json.load(open(cfg["store"], encoding="utf-8"))[str(task.task_id)][name]
                    key = int(hashlib.sha256(f"{task.task_id}|{name}".encode()).hexdigest()[:8], 16)
                    d = _json.load(open(paths[(key + cfg["roll"]) % len(paths)], encoding="utf-8"))
                    out.answer = str((d.get("outcome") or {}).get("final_answer") or "")
                    out.steps = [{"tool": e["tool"], "args": e["args"], "result": e["observation"]} for e in d["events"]
                                 if e["type"] == "step" and e["tool"] != task.finish_tool]
                    rec.note("program", name=name, answer=out.answer, tool_calls=len(out.steps),
                             path=paths[(key + cfg["roll"]) % len(paths)])
                    return out
                act, chat, chat_many = interface({"program": name}, out.steps)
                mod = types.ModuleType("program_" + name)
                err = ""
                try:
                    exec(compile(cfg["codes"][name], "program_" + name, "exec"), mod.__dict__)
                    out.answer = str(mod.solve(start(), act, chat, chat_many, tools, cfg["actions"]))
                except Exception as e:  # as in its own runs: a program that raises gives no answer
                    err = f"{type(e).__name__}: {str(e)[:300]}"
                rec.note("program", name=name, answer=out.answer, tool_calls=len(out.steps), error=err)
                return out
            return go

        act, chat, chat_many = interface({})
        answer = str(solve(start(), {k: runner(k) for k in cfg["codes"]}, act, chat, chat_many, tools, cfg["actions"]))
        args = {next(iter(fin["parameters"]["properties"])): answer}
        r = env.step(task.finish_tool, args)
        rec.step(task.finish_tool, args, r.observation)
        return LoopOutcome("finish", total["steps"] + 1, final_answer=answer, llm_calls=total["calls"])


def register(reg):
    reg.register("agent_loop", "team", lambda c: _TeamLoop(c), "earlier programs and the program that uses them")
'''

_A, _REST = S.PROMPT.split("## What you write\n", 1)
_IFACE = _REST[_REST.index("- `messages`:"):_REST.index("\n## Rules")]
PROMPT = _A + """## The programs you can use
Earlier sessions wrote complete runs for this agent. Each was measured {member_rolls} or more times on every training task:
{members}

## What you write
A Python program with a function
```python
def solve(messages, programs, act, chat, chat_many, tools, budget):
    ...
    return answer   # a string: the final answer of the run
```
- `programs`: a dict from the name of an earlier program to a function without arguments. `programs[name]()` runs that program on
  the task of this run and returns an object with `.answer` (its final answer, "" if it gave none) and `.steps` (its tool calls in order,
  a list of {{"tool": ..., "args": {{...}}, "result": "<text>"}}). At most {max_members} different programs per run; a second call of the
  same program returns the same object. What they use does not count against the limits below.
""" + _IFACE + """
## Rules
""" + _REST[_REST.index("\n## Rules") + len("\n## Rules\n"):]
PROMPT = PROMPT.replace("- `show_run(trial, kind)`: the transcript of one run of a trial: \"solved\", \"reached\" (the reference answer was in a tool\n"
                        "  result and the run still failed) or \"never\" (it never appeared in one).",
                        "- `show_run(trial, kind)`: the transcript of one run of a trial: \"solved\", \"missed\" (a program it ran had solved the task\n"
                        "  and the run still failed) or \"none\" (failed, and no program it ran had solved the task).")
PROMPT = PROMPT.replace("solved, and a measured milestone: how often, and after how many tool calls, the reference answer appeared in a tool\n"
                        "  result.", "solved, and how often one of the programs it ran had solved the task.")
TOOLS = [LB.TOOLS[0], G._tool("show_run", "Transcript of one run of a trial.", {
    "trial": {"type": "integer"}, "kind": {"type": "string", "enum": ["solved", "missed", "none"]}}, ["trial", "kind"])]


def check(src: str, lint) -> str:
    why = S.check(src, lint)
    if why:
        return why
    head = re.search(r"^def solve\(([^)]*)\)", src, re.M)
    return "" if head and len(head.group(1).split(",")) == 7 else \
        "`solve` must take (messages, programs, act, chat, chat_many, tools, budget)"


def root_of(src: str, dest: Path, codes: dict, limits: tuple, members: int, store=None, roll: int = 0) -> Path:
    """The starting harness with the team as its agent loop. `store`: replay stored runs (laboratory); None: run live."""
    f = dest / "variants" / "agent_loop" / f"{NAME}.py"
    cfg = {"codes": codes, "actions": limits[0], "calls": limits[1], "members": members}
    if store:
        cfg |= {"store": str(store), "roll": roll}
    text = src.rstrip() + "\n" + GLUE
    b = dest / "bundle.json"
    new = {"name": NAME, "config": cfg}
    old = json.loads(b.read_text()) if b.exists() else {}
    if not (f.exists() and f.read_text(encoding="utf-8") == text and old.get("agent_loop") == new):
        C.new_candidate(dest, C.H0_ROOT, {"method": "team"})
        f.write_text(text, encoding="utf-8")
        old = json.loads(b.read_text()) if b.exists() else {}
        b.write_text(json.dumps({**old, "agent_loop": new}, indent=1))
    return dest


def whole(limits: tuple, members: int) -> tuple:
    """Limits of a complete team run: what the programs may use and what the team program may use."""
    return tuple(x * (members + 1) for x in limits)


# ---------------------------------------------------------------- measurement
def ran(r: dict) -> list[dict]:
    if "_ran" not in r:
        r["_ran"] = [e for e in json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))["events"]
                     if e["type"] == "program"]
    return r["_ran"]


def measure(rs: list[dict], good: set) -> dict:
    """good: trajectory paths of the stored runs that solved their task (never shown to a program)."""
    n = max(1, len(rs))
    has = [any(e.get("path") in good for e in ran(r)) for r in rs]
    ok = [bool(r["success"]) for r in rs]
    use = {}
    for r in rs:
        for e in ran(r):
            use[e["name"]] = use.get(e["name"], 0) + 1
    return {"runs": len(rs), "success": round(sum(ok) / n, 4), "available": round(sum(has) / n, 4),
            "if_available": round(sum(a and b for a, b in zip(has, ok)) / max(1, sum(has)), 4),
            "if_not": round(sum(b and not a for a, b in zip(has, ok)) / max(1, n - sum(has)), 4),
            "used": {k: round(v / n, 2) for k, v in sorted(use.items())},
            "actions": round(sum(LB.limits(r).get("actions", 0) for r in rs) / n, 1),
            "calls": round(sum(LB.limits(r).get("calls", 0) for r in rs) / n, 1),
            "tokens": int(sum(LB.limits(r).get("tokens", 0) for r in rs) / n),
            "empty": round(sum(LB.limits(r).get("empty", 0) for r in rs) / n, 1),
            "errors": sum(bool(r.get("error")) for r in rs)}


def line(s: dict) -> str:
    return (f"solved {s['success']:.1%} of {s['runs']} runs; one of the programs it ran had solved the task in {s['available']:.0%}; "
            f"solved if so {s['if_available']:.0%}, if not {s['if_not']:.0%}; share of runs that used each program: "
            + (", ".join(f"{k} {v:.0%}" for k, v in s["used"].items()) or "none")
            + f"; the new part made {s['actions']} tool calls and {s['calls']} model calls per run"
            + (f" ({s['empty']} of them came back with no text and no tool call)" if s.get("empty") else "")
            + f"; {s['errors']} runs raised")


def picker(good: set):
    def pick(rs, a, ms):
        has = lambda r: any(e.get("path") in good for e in ran(r))
        want = {"solved": lambda r: r["success"], "missed": lambda r: not r["success"] and has(r),
                "none": lambda r: not r["success"] and not has(r)}[a["kind"]]
        return [r for r in rs or [] if want(r)]
    return pick


def members_text(ms: dict, runs: dict) -> str:
    """ms: name -> trial; runs: name -> its stored runs. Facts only: what each does, how often it solves, the overlap."""
    share = lambda n: sum(bool(r["success"]) for r in runs[n]) / max(1, len(runs[n]))
    by = {n: {r["task_id"] for r in runs[n] if r["success"]} for n in ms}
    tasks = {r["task_id"] for n in ms for r in runs[n]}
    only = lambda n: len(by[n] - set().union(*(by[m] for m in ms if m != n))) / max(1, len(tasks))
    return "\n".join(f"### {n}\n{t['idea']}\nSolves {share(n):.0%} of its runs; {only(n):.0%} of the tasks were solved by no other "
                     f"program here.\n```python\n{t['code']}\n```" for n, t in ms.items()) \
        + f"\nAt least one of them solved the task in some run: {len(set().union(*by.values())) / max(1, len(tasks)):.0%} of the tasks."


def spec(good: set, members: str, rolls: int, max_members: int):
    fill = {"{members}": members.replace("{", "{{").replace("}", "}}"), "{member_rolls}": str(rolls), "{max_members}": str(max_members)}

    class Team:
        prompt, tools, chars = re.sub("|".join(map(re.escape, fill)), lambda m: fill[m.group(0)], PROMPT), TOOLS, 20000
    Team.check, Team.line, Team.pick = staticmethod(check), staticmethod(line), staticmethod(picker(good))
    return Team


# ---------------------------------------------------------------- is a team worth a laboratory?
OPEN_GAP = 0.04


def union(store: dict, good: set, ms: list[str], tasks) -> float:
    """Mean over tasks of the chance that at least one member is right. A program that occurs n times gives n different stored runs."""
    from itertools import combinations
    out = 0.0
    for t in tasks:
        miss = 1.0
        for m in set(ms):
            sub = list(combinations([p in good for p in store[t][m]], ms.count(m)))
            miss *= sum(not any(x) for x in sub) / len(sub)
        out += 1 - miss
    return out / len(tasks)


def gap(store: dict, good: set, members=3, splits=200, seed=87) -> dict:
    """`members` different programs, chosen greedily on half of the tasks, against as many runs of the program that is best on that half: the share
    of tasks that at least one of them solves, on the OTHER half. A single run of the best program would be too weak a comparison."""
    rng, ts, out = random.Random(seed), sorted(store), {"team": 0.0, "copies": 0.0}
    names = sorted(set.intersection(*(set(v) for v in store.values())))
    for _ in range(splits):
        a = set(rng.sample(ts, len(ts) // 2))
        fit, rest, ms = [t for t in ts if t in a], [t for t in ts if t not in a], []
        while len(ms) < min(members, len(names)):
            ms.append(max((m for m in names if m not in ms), key=lambda m: union(store, good, ms + [m], fit)))
        out["team"] += union(store, good, ms, rest) / splits
        out["copies"] += union(store, good, ms[:1] * members, rest) / splits
    return {**{k: round(v, 4) for k, v in out.items()}, "open": out["team"] - out["copies"] >= OPEN_GAP - 1e-9}
