"""I-71 LAB: an experimenting agent that optimises only the part of a run before a measured milestone.

b4_milestone splits a run at a measured event (the reference answer appears in a tool result). This stage gives one
agent a laboratory for the part before it: it writes a partial program `explore(task_text, act, ask, budget)`, code runs
that program on the training tasks and returns the measured shares, the agent looks at runs and writes the next one. A
trial needs no final answer and no grader, so an agent can run many of them in one session and learn from each.
The best measured program then goes to the architect (b4_bigmove.build), which makes a full harness of it; full runs
judge that harness as they judge every other one.

The prompt says what is measured and how to use the laboratory. It names no mechanism, no example design and no result
of ours. References stay inside b4_milestone: the agent sees only shares and "reached / not reached" per run.
"""
from __future__ import annotations

import json
import re
import types
from pathlib import Path

from baselines import b4_bigmove as G
from baselines import common as C

SHOWS = 2        # transcripts the agent may open per trial
ZERO_SHOWS = 6   # ... of the harness it starts from, where the laboratory offers them
MARKS = (1, 2, 4, 8, 12, 16, 20, 25)


class LabHarness:
    """Runs one partial program under the limits of a full run; no final answer is given."""

    def __init__(self, src: str):
        self.src, self.last = src, None

    def run(self, task, env, llm, rec):
        import types

        from h0.protocols import LoopOutcome
        stats = {"actions": 0, "refused": 0, "calls": 0, "tokens": 0}
        e, m = G._limits(env, llm, task, stats)
        fin = getattr(task, "finish_tool", "") or None

        def act(tool, args):
            if tool == fin:
                return f"`{fin}` is not part of this phase"
            r = e.step(tool, dict(args or {}))
            rec.step(tool, dict(args or {}), r.observation)
            return r.observation

        def ask(messages, temperature=None, max_tokens=None):
            if isinstance(messages, str):
                messages = [{"role": "user", "content": messages}]
            r = m.chat(messages, tag=f"h:{task.benchmark}", temperature=temperature, max_tokens=max_tokens)
            rec.llm(r, step=stats["actions"])
            return r.content or ""

        mod = types.ModuleType("lab_program")
        self.last = types.SimpleNamespace(bundle={}, meta={"limits": stats})
        exec(compile(self.src, "lab_program", "exec"), mod.__dict__)  # linted before: imports, names, literals
        notes = mod.explore(task.instruction, act, ask, task.max_steps)
        rec.note("lab_notes", text=str(notes)[:20000])
        return LoopOutcome("explored", stats["actions"], llm_calls=stats["calls"])


def run_program(bench, split, ids, src, client, tag, out, workers, label):
    return C.evaluate(bench, split, ids, C.H0_ROOT, client, tag, out, workers=workers, label=label,
                      harness_factory=lambda: LabHarness(src))


# ---------------------------------------------------------------- measurement
def limits(r):
    return (r.get("composer_meta") or {}).get("limits") or {}


def measure(rs: list[dict], ms, marks=MARKS) -> dict:
    """Shares over the runs the milestone can judge; a run that raised counts with what it had reached."""
    k = [(ms.at(r), r) for r in rs]
    k = [(a, r) for a, r in k if a is not None]
    n = max(1, len(k))
    mean = lambda f: round(sum(f(r) for _, r in k) / n, 1)
    return {"runs": len(k), "reached": round(sum(bool(a) for a, _ in k) / n, 4),
            "curve": {str(m): round(sum(bool(a) and a <= m for a, _ in k) / n, 3) for m in marks},
            "actions": mean(lambda r: limits(r).get("actions", r["steps"])), "calls": mean(lambda r: limits(r).get("calls", 0)),
            "tokens": int(mean(lambda r: limits(r).get("tokens", r["tokens"]))),
            "errors": sum(bool(r.get("error")) for _, r in k)}


def line(s: dict) -> str:
    return (f"milestone reached in {s['reached']:.1%} of {s['runs']} runs; reached within the first k tool calls: "
            + ", ".join(f"k={m}: {v:.0%}" for m, v in s["curve"].items())
            + f"; per run {s['actions']} tool calls, {s['calls']} model calls, {s['tokens']} tokens; {s['errors']} runs raised")


# ---------------------------------------------------------------- the agent
LAB = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. Its runs were split at a
measured milestone: the first moment the information that decides the task (the reference answer) appears in a tool
result. You work on the part of a run BEFORE that milestone, and only on it. You have a laboratory for it.

## What is known about the starting harness
{brief}
For it: {h0}.

## What you write
A Python program with a function
```python
def explore(task_text, act, ask, budget):
    ...
    return notes   # a string: what a later phase should know
```
- `act(tool, args)` executes one tool call and returns the result as text. At most `budget` = {max_steps} calls are executed per run.
- `ask(messages, temperature=None, max_tokens=None)` calls the fixed model (a string or a list of chat messages) and returns its
  text. At most {max_calls} calls per run; one more makes the run fail.
- A later phase, which is not your concern now, writes the final answer from what your program returns.
- The tools:
{tools}

## Rules
- The program must work for any task this agent may get: no task content, no names of benchmarks, no facts about particular
  tasks. It never learns whether the milestone was reached. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access.

## The laboratory
- `run_trial(name, idea, code)`: runs the program once on each of {n_tasks} training tasks and returns the share of runs that
  reached the milestone, after how many tool calls, and the cost. You have {trials} trials.
- `show_run(trial, reached)`: the transcript of one run of a trial, one that reached the milestone or one that did not
  (at most {shows} per trial).
The share of one trial is noisy (standard error about {se:.0%}): do not chase small differences, and use what the transcripts
show. The goal is the highest share; among equal shares the lower token cost is better. Everything the trials teach you is
yours to use: change one thing to learn about it, or try something entirely different when a line of work stops paying.
Use all {trials} trials, then answer in plain text what you learned."""
TOOLS = [
    G._tool("run_trial", "Run a program on the training tasks and measure it.",
            {"name": G._S, "idea": {"type": "string", "description": "what the program does, step by step, and what this trial tests"},
             "code": {"type": "string", "description": "the complete Python program"}}, ["name", "idea", "code"]),
    G._tool("show_run", "Transcript of one run of a trial.", {"trial": {"type": "integer"}, "reached": {"type": "boolean"}},
            ["trial", "reached"])]


def transcript(r: dict, ms, max_chars=12000) -> str:
    out, i = ["[this run solved the task]" if r["success"] else ms.label(r) or ""], 0
    for e in json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))["events"]:
        if e["type"] == "task":
            out.append("TASK: " + str(e.get("instruction") or "")[:1500])
        elif e["type"] == "llm":
            out.append("MODEL: " + str(e.get("content") or "")[:1200])
        elif e["type"] == "step":
            i += 1
            out.append(f"TOOL CALL {i}: {e.get('tool')} {json.dumps(e.get('args'), ensure_ascii=False)[:300]}\n"
                       f"RESULT: {str(e.get('observation'))[:700]}")
        elif e["type"] == "lab_notes":
            out.append("RETURNED: " + str(e.get("text"))[:1200])
        elif e["type"] == "program":
            out.append(f"PROGRAM {e['name']} WAS RUN ({e['tool_calls']} tool calls). ITS ANSWER: {str(e['answer'])[:1200]}")
        elif e["type"] == "exception":
            out.append("RAISED: " + str(e.get("tb") or e)[-1200:])
    t = "\n".join(x for x in out if x)
    return t if len(t) <= max_chars else t[:max_chars * 2 // 3] + "\n[...]\n" + t[-max_chars // 3:]


def check(src: str, lint) -> str:
    try:
        why = lint(src)
        if why:
            return why
    except SyntaxError as e:
        return f"syntax error: {e}"
    return "" if re.search(r"^def explore\(", src, re.M) else "the program does not define `explore`"


def _pick(rs, a, ms):
    return [x for x in rs or [] if ms.at(x) is not None and bool(ms.at(x)) == bool(a["reached"])]


class Explore:
    """What a laboratory asks for: here the part of a run before the milestone (b4_solve: a whole run)."""
    prompt, tools, check, line, pick, chars = LAB, TOOLS, staticmethod(check), staticmethod(line), staticmethod(_pick), 12000


def session(client, bench: str, ctx: dict, trials: int, lint, run, ms, n_tasks: int, imports, log: Path,
            max_turns: int | None = None, runs_of=None, spec=Explore, enough=lambda: False, zero=(), more=()) -> list[dict]:
    """One laboratory session. run(i, name, idea, code) -> (runs, stats). Returns the trials that ran. `log` keeps the
    conversation, so a session that was interrupted continues where it stopped (runs_of(i) -> runs of trial i). enough() -> True ends the
    trials before their number is reached. zero: runs of the starting harness, shown as trial 0. more: further tools, each a schema and a
    function of the arguments that returns the text."""
    prompt = spec.prompt.format(brief=ctx["brief"], h0=ctx["h0_line"], extra=ctx.get("extra", ""),
                                code=ctx.get("code", ""), old_steps=ctx.get("old_steps", ""), max_steps=ctx["max_steps"], tools=ctx["tool_text"],
                        max_calls=ctx.get("max_calls") or G.CALLS_PER_STEP * ctx["max_steps"], max_literal=G.MAX_LITERAL,
                        imports=", ".join(sorted(imports)), n_tasks=n_tasks, trials=trials, shows=SHOWS,
                        se=(0.25 * 0.75 / max(1, n_tasks)) ** 0.5)
    msgs, done, shown, own = [{"role": "user", "content": prompt}], [], {}, {t["function"]["name"]: f for t, f in more}
    if Path(log).exists():
        old = json.loads(Path(log).read_text(encoding="utf-8"))
        msgs, done = old["msgs"], old["done"]
        shown = {t["i"]: [runs_of(t["i"]), 0] for t in done}
        if old.get("over"):
            return done
    if zero:
        shown[0] = [list(zero), 0]

    def save(over):
        Path(log).write_text(json.dumps({"msgs": msgs, "done": done, "over": over}, ensure_ascii=False, indent=1,
                                        default=str), encoding="utf-8")

    for _ in range(max_turns or trials * 6 + (ZERO_SHOWS if zero else 0) + 12 * len(more)):
        last = msgs[-1]
        if last["role"] == "assistant" and last.get("tool_calls"):  # interrupted while these ran: run them, do not ask again
            calls = last["tool_calls"]
            msgs.pop()
            r = types.SimpleNamespace(content=last["content"])
        else:
            r = client.chat(msgs, tools=[*spec.tools, *(t for t, _ in more)], tag=f"b4:{bench}:lab", max_tokens=16000)
            calls = r.tool_calls or []
        if not calls:
            if len(done) >= trials or enough():
                msgs.append({"role": "assistant", "content": r.content or ""})
                break
            msgs += [{"role": "assistant", "content": r.content or "(no text)"},
                     {"role": "user", "content": f"{trials - len(done)} trials are left. Continue."}]
            continue
        msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
        save(False)
        for tc in calls:
            try:
                a = json.loads(tc["function"].get("arguments") or "{}")
                if tc["function"]["name"] == "run_trial":
                    if len(done) >= trials or enough():
                        res = "no trials left"
                    else:
                        code = re.sub(r"^```(?:python)?\n|\n```\s*$", "", str(a["code"]))
                        why = spec.check(code, lint)
                        if why:
                            res = f"not run (this does not count as a trial): {why}"
                        else:
                            i = len(done) + 1
                            rs, s = run(i, str(a["name"]), str(a["idea"]), code)
                            done.append({"i": i, "name": str(a["name"]), "idea": str(a["idea"]), "code": code, "stats": s})
                            shown[i] = [rs, 0]
                            err = next((str(x["error"])[:300] for x in rs if x.get("error")), "")
                            res = f"trial {i}: {spec.line(s)}" + (f"\nfirst error: {err}" if err else "") \
                                + f"\n({trials - i} trials left)"
                elif tc["function"]["name"] == "show_run":
                    i = int(a["trial"])
                    rs, n = shown.get(i, (None, 0))
                    pool = spec.pick(rs, a, ms)
                    most = SHOWS if i else ZERO_SHOWS
                    if rs is None or n >= most:
                        res = "no such trial" if rs is None else f"at most {most} transcripts of trial 0" if not i else f"at most {SHOWS} transcripts per trial"
                    elif not pool:
                        res = "no such run in this trial"
                    else:
                        shown[i][1] += 1
                        res = G.mask(transcript(pool[(7 * n + 3) % len(pool)], ms, spec.chars))
                elif tc["function"]["name"] in own:
                    res = own[tc["function"]["name"]](a)
                else:
                    res = "unknown tool"
            except (KeyError, ValueError, TypeError) as e:  # a malformed call; a fault of ours stops the session
                res = f"error: {type(e).__name__}: {str(e)[:300]}"
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": res})
        save(False)
    save(True)
    return done


# ---------------------------------------------------------------- from a program to a harness
HANDOVER = """
## This part of the mechanism already exists and was measured
In a laboratory the program below ran alone on the training tasks ({line}; the starting harness: {h0}).
`act(tool, args)` stands for `env.step`, `ask(messages)` for `llm.chat(messages).content`; it ran without a final answer.
```python
{code}
```
Build the complete harness around it: keep what the program does and how it does it, and program the rest of the run, from
the end of the program to the final answer, so that what it found is used well.{other}
"""


def card(t: dict) -> dict:
    s = t["stats"]
    return {"name": re.sub(r"[^a-z0-9]+", "_", t["name"].lower()).strip("_")[:40] or "lab", "sources": [],
            "mechanism": t["idea"], "addresses": "the share of runs that reach the milestone",
            "why": "measured in the laboratory: " + line(s), "components": "decide what is needed",
            "parameters": "as in the program", "expected": "the milestone share of the laboratory, and more solved tasks",
            "cost": f"about {s['calls']} model calls and {s['actions']} tool calls before the final answer"}
