"""I-72 WHOLE-RUN LAB: an experimenting agent that writes and tests complete runs, judged by success only.

I-71 gave an agent a laboratory for the part of a run before a milestone. Its best programs spent the whole tool budget
and left nothing for the answer, and a second model had to rebuild them as a harness. Here a trial is a complete run:
the agent writes `solve(messages, act, chat, chat_many, tools, budget) -> answer`, code turns the program into the
agent loop of the starting harness (everything else stays the starting harness), runs that harness on the training tasks
and returns success and the milestone. What was measured is the final harness: nothing is rebuilt.

A second round of sessions sees the programs and the numbers of the first. Cost is reported to people, not to the agent as
something to save, and it never decides. The prompt names no mechanism, no example design and no result of ours.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from baselines import b4_bigmove as G
from baselines import b4_lab as LB
from baselines import common as C

NAME = "solve"
MARKS = (1, 2, 4, 8, 16, 25, 50, 75, 100)
GLUE = '''

# ---- written by the pipeline: runs `solve` as the agent loop of the harness
class _SolveLoop:
    def run(self, task, env, h, llm, rec):
        from concurrent.futures import ThreadPoolExecutor
        from h0.protocols import LoopOutcome
        first = task.instruction
        if task.initial_observation:
            first += "\\n\\nInitial observation:\\n" + task.initial_observation
        messages = h.context_mgmt.build(h.system_prompt, task, [{"role": "user", "content": first}], h.memory.recall(task))
        offered = h.tool_policy.tools(task)
        fin = next(t["function"] for t in offered if t["function"]["name"] == task.finish_tool)
        tools = [t for t in offered if t["function"]["name"] != task.finish_tool]
        n = {"steps": 0, "calls": 0}

        def act(tool, args):
            if tool == task.finish_tool:
                return "the answer is given by returning it from solve"
            r = env.step(tool, dict(args or {}))
            n["steps"] += 1
            rec.step(tool, dict(args or {}), r.observation)
            return r.observation

        def _chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
            if isinstance(messages, str):
                messages = [{"role": "user", "content": messages}]
            return llm.chat(messages, tools=tools, tag=f"h:{task.benchmark}", tool_choice=tool_choice,
                            temperature=temperature, max_tokens=max_tokens)

        def _rec(r):
            n["calls"] += 1
            rec.llm(r, step=n["steps"])
            return r

        def chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
            return _rec(_chat(messages, tools, tool_choice, temperature, max_tokens))

        def chat_many(batch, temperature=None, max_tokens=None):
            with ThreadPoolExecutor(8) as ex:
                rs = list(ex.map(lambda m: _chat(m, None, None, temperature, max_tokens), batch))
            return [_rec(r) for r in rs]

        answer = str(solve(messages, act, chat, chat_many, tools, task.max_steps))
        args = {next(iter(fin["parameters"]["properties"])): answer}
        r = env.step(task.finish_tool, args)
        rec.step(task.finish_tool, args, r.observation)
        return LoopOutcome("finish", n["steps"] + 1, final_answer=answer, llm_calls=n["calls"])


def register(reg):
    reg.register("agent_loop", "solve", lambda c: _SolveLoop(), "a complete run written and measured by the laboratory")
'''

PROMPT = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. You are its experimenter. You
write complete runs, test them in a laboratory on training tasks, learn from what happens, and write better ones.

## The harness you start from
{code}

## What its saved runs look like (at a limit of {old_steps} tool calls per run)
{brief}
{h0}

## What you write
A Python program with a function
```python
def solve(messages, act, chat, chat_many, tools, budget):
    ...
    return answer   # a string: the final answer of the run
```
- `messages`: the list of chat messages the starting harness begins a run with (system message, task).
- `act(tool, args)` executes one tool call and returns the result as text. At most `budget` = {max_steps} calls are executed per run.
- `chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None)` calls the fixed model with a string or a
  list of chat messages and returns an object with `.content` (text) and `.tool_calls` (a list of
  {{"id": ..., "function": {{"name": ..., "arguments": "<JSON text>"}}}} or None). If you pass tools, every native tool call
  in the history must be answered by one message {{"role": "tool", "tool_call_id": id, "content": ...}}.
- `chat_many(batch, temperature=None, max_tokens=None)` does several `chat` calls without tools at the same time (a list of
  strings or message lists) and returns the list of their results.
- At most {max_calls} model calls per run; one more makes the run fail. A reply is cut at `max_tokens` (default 2048).
- `tools`: the schemas of the tools `act` accepts. The tool that hands in the final answer is not among them and cannot be
  called: a run ends only when `solve` returns.
{tools}

## Rules
- The program must work for any task this agent may get: no task content, no names of benchmarks, no facts about particular
  tasks. It never learns whether it was right. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access.

## The laboratory
- `run_trial(name, idea, code)`: runs the program once on each of {n_tasks} training tasks and returns the share of tasks it
  solved, and a measured milestone: how often, and after how many tool calls, the reference answer appeared in a tool
  result. You have {trials} trials. A program that raises or returns an empty answer in a first check on a few tasks is sent
  back and does not count; a trial that solved none of its first 20 tasks stops there and counts.
- `show_run(trial, kind)`: the transcript of one run of a trial: "solved", "reached" (the reference answer was in a tool
  result and the run still failed) or "never" (it never appeared in one). At most {shows} per trial.
The only goal is the share of solved tasks. Tokens, model calls and tool calls cost nothing; only the two limits above hold.
The share of one trial is noisy (standard error about {se:.0%}): do not chase small differences, and use what the transcripts
show. Change one thing to learn about it, or try something entirely different when a line of work stops paying.
{extra}Use all {trials} trials, then answer in plain text what you learned."""
TOOLS = [LB.TOOLS[0], G._tool("show_run", "Transcript of one run of a trial.", {
    "trial": {"type": "integer"}, "kind": {"type": "string", "enum": ["solved", "reached", "never"]}}, ["trial", "kind"])]


def check(src: str, lint) -> str:
    why = LB.check(src, lint)
    if why and "does not define `explore`" not in why:
        return why
    if re.search(r"^from __future__", src, re.M):
        return "leave out `from __future__` imports"
    return "" if re.search(r"^def solve\(", src, re.M) else "the program does not define `solve`"


def root_of(src: str, dest: Path, start: Path | None = None) -> Path:
    """The starting harness (H0, or `start`) with the program as its agent loop: the object that is measured, confirmed and delivered."""
    f = dest / "variants" / "agent_loop" / f"{NAME}.py"
    text = src.rstrip() + "\n" + GLUE
    if not (f.exists() and f.read_text(encoding="utf-8") == text):
        C.new_candidate(dest, start or C.H0_ROOT, {"method": "solve"})
        f.write_text(text, encoding="utf-8")
        b = dest / "bundle.json"
        old = json.loads(b.read_text()) if b.exists() else {}
        b.write_text(json.dumps({**old, "agent_loop": {"name": NAME, "config": {}}}, indent=1))
    return dest


def measure(rs: list[dict], ms) -> dict:
    s = LB.measure(rs, ms, MARKS)
    t = ms.tally(rs)
    return {**s, "runs": len(rs), "judged": s["runs"], "success": round(sum(bool(r["success"]) for r in rs) / max(1, len(rs)), 4),
            "empty": round(sum(LB.limits(r).get("empty", 0) for r in rs) / max(1, len(rs)), 1),
            "if_reached": t["success_if_reached"], "if_not": t["success_if_not"]}


def line(s: dict) -> str:
    return (f"solved {s['success']:.1%} of {s['runs']} runs; milestone reached in {s['reached']:.0%}; solved if reached "
            f"{s['if_reached']:.0%}, if not {s['if_not']:.0%}; reached within the first k tool calls: "
            + ", ".join(f"k={m}: {v:.0%}" for m, v in s["curve"].items())
            + f"; per run {s['actions']} tool calls, {s['calls']} model calls"
            + (f" ({s['empty']} of them came back with no text and no tool call)" if s.get("empty") else "") + f"; {s['errors']} runs raised"
            + (f"; {s['tokens'] / 1e3:.0f} thousand tokens per run, {s['left'] / 1e6:.1f} million are left for this session" if "left" in s else ""))


def pick(rs, a, ms):
    want = {"solved": lambda r: r["success"], "reached": lambda r: not r["success"] and ms.at(r),
            "never": lambda r: not r["success"] and ms.at(r) == 0}[a["kind"]]
    return [r for r in rs or [] if want(r)]


def broken(rs: list[dict]) -> str:
    """Of a few check runs: why at least half of them gave no answer at all, or ''."""
    err = [r["error"] for r in rs if r.get("error")]
    empty = sum(not r.get("error") and (r.get("extra") or {}).get("eval_info", {}).get("status") == "no_answer" for r in rs)
    if 2 * (len(err) + empty) < len(rs):
        return ""
    return f"of {len(rs)} check runs {len(err)} raised and {empty} returned an empty answer" + (f"; {err[0]}" if err else "")


class Solve:
    prompt, tools, check, line, pick, chars = PROMPT, TOOLS, staticmethod(check), staticmethod(line), staticmethod(pick), 20000


def notebook(leaders: list[dict], others: list[dict], how: str = "measured several times") -> str:
    """What the second round of sessions is told of the first."""
    return ("\n## What earlier sessions found\nThe best programs so far, " + how + ":\n"
            + "\n".join(f"### {t['name']}\n{t['idea']}\nMeasured: {line(t['stats'])}\n```python\n{t['code']}\n```" for t in leaders)
            + "\nThe other trials (one measurement each):\n"
            + "\n".join(f"- {t['name']}: {t['idea'][:300]} -> solved {t['stats']['success']:.0%}, milestone "
                        f"{t['stats']['reached']:.0%}" for t in others)
            + "\nGo beyond them: build on them, combine them, or do what none of them did.\n\n")
