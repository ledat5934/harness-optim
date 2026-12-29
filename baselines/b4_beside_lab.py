"""I-104 COMPANION LAB: the agent that writes `beside` (baselines/b4_beside.py), its prompt, its instruments and what it sees.

The laboratories before this one gave their agent single points of a run and a few shortened cases. Here the program acts in the whole run, so a
trial is a set of complete runs, and the agent can read any of them in full, list them all and search them.
The prompt says where the program acts, how to investigate and how it is measured. It names no mechanism and no result of ours.

Two kinds of session. A free one writes programs from nothing. A later one starts from the best programs of the free ones and may only change passages
of them: in the laboratories before, an agent wrote most of its program anew at every trial, and what one trial had gained the next one lost.
After every trial both see on which tasks it did better and worse than the best one so far.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from baselines import b4_beside as BS

SHOWS = 10            # runs an agent may read per trial ...
SHOWS_0 = 20          # ... and of the harness without a part
SEARCHES = 40
CHARS = 40000         # of one view
MEMORY = 600000       # characters of a session its agent keeps; beyond that the oldest views are left out
OWN = "beside_part"
CHANGE = 0.4          # share of a program that one change may replace


# ---------------------------------------------------------------- numbers
def weigh(tasks: dict, rows: list[dict]) -> dict:
    """tasks: {task: {"open": bool, "share": of right runs without a part}}; rows: runs with the part {"task", "ok", ...}. The mean over all tasks,
    where the tasks of a group that were not measured count like the measured ones of that group."""
    by: dict = {}
    for r in rows:
        by.setdefault(r["task"], []).append(bool(r["ok"]))
    mean = lambda xs: sum(xs) / len(xs) if xs else None
    n, after, before, g = len(tasks), 0.0, 0.0, {}
    for o in (True, False):
        ts = [t for t, v in tasks.items() if v["open"] == o]
        old = mean([tasks[t]["share"] for t in ts]) or 0.0
        new = mean([mean(by[t]) for t in ts if t in by])
        g["open" if o else "right"] = {"tasks": len(ts), "measured": sum(t in by for t in ts), "before": round(old, 4), "after": round(old if new is None else new, 4)}
        before += len(ts) / n * old
        after += len(ts) / n * (old if new is None else new)
    err = [r["error"] for r in rows if r.get("error")]
    k = max(1, len(rows))
    return {"solved": round(after, 4), "before": round(before, 4), "runs": len(rows), **g, "errors": round(len(err) / k, 3), "error": err[0] if err else "",
            **{x: round(sum(r[x] for r in rows) / k, 1) for x in ("calls", "actions", "texts", "go_on")}, "tokens": int(sum(r["tokens"] for r in rows) / k)}


def line(s: dict) -> str:
    o, r = s["open"], s["right"]
    return (f"{o['measured']} tasks that runs without the part do not always solve: {o['after']:.0%} of the runs right, without the part {o['before']:.0%}; "
            f"{r['measured']} tasks that they always solve: {r['after']:.0%}. For all training tasks this means {s['solved']:.1%} solved, without the part "
            f"{s['before']:.1%}. Per run the part made {s['calls']} model calls and {s['actions']} tool calls, gave the agent {s['texts']} texts and sent it "
            f"on {s['go_on']} times; it raised in {s['errors']:.0%} of the runs")


def against(new: list[dict], old: list[dict]) -> tuple[list[int], list[int], int]:
    """Task numbers where `new` is right more often than `old` and less often, and the number of tasks where both are the same; tasks of both only."""
    share = []
    for rows in (new, old):
        by: dict = {}
        for r in rows:
            by.setdefault(r["no"], []).append(bool(r["ok"]))
        share.append({k: sum(v) / len(v) for k, v in by.items()})
    a, b = share
    both = sorted(set(a) & set(b))
    return [k for k in both if a[k] > b[k]], [k for k in both if a[k] < b[k]], sum(a[k] == b[k] for k in both)


def changed(code: str, edits) -> str:
    """The program with every `old` passage replaced by its `new` one."""
    size, out = 0, code
    for e in edits:
        old, new = str(e["old"]), str(e["new"])
        if not old or out.count(old) != 1:
            raise ValueError(f"the passage {old[:80]!r} occurs {out.count(old) if old else 0} times in the program, it must occur once")
        out, size = out.replace(old, new), size + len(old)
    if not edits or out == code:
        raise ValueError("nothing changes")
    if size > CHANGE * len(code):
        raise ValueError(f"the edits replace {size / len(code):.0%} of the program, at most {CHANGE:.0%} in one change")
    return out


# ---------------------------------------------------------------- what the agent sees of a run
def _cut(t, n: int) -> str:
    t = str(t)
    return t if len(t) <= n else t[:2 * n // 3] + f" ...[{len(t) - n} characters left out]... " + t[-(n // 3):]


def pieces(path) -> list[tuple[int, str]]:
    """A run in order: (number of the agent's tool call it belongs to, text)."""
    ev, out, i = json.loads(Path(path).read_text(encoding="utf-8"))["events"], [], 0
    calls = lambda e: f" [tool calls] {json.dumps([c.get('function') for c in e['tool_calls']], ensure_ascii=False)}" if e.get("tool_calls") else ""
    for e in ev:
        k = e.get("type")
        if k == "task":
            out.append((0, f"[task] {e.get('instruction') or ''}"))
        elif k == "llm" and "check" not in e:
            if e.get("content"):
                out.append((i + 1, f"[the agent wrote] {e['content']}"))
        elif k == "llm":
            who = {OWN: "the part's model replied", "tool_part": "the model called by the harness's own tool replied", "search_agent": "the model called by the search program replied", "held_back": "the agent handed in, and the part sent it on"}.get(e["check"], "a model call of the harness itself replied")
            out.append((i + 1, f"[{who}] {e.get('content') or ''}{calls(e)}"))
        elif k == "step" and e.get("by"):
            out.append((i + 1, f"[{'the part' if e['by'] == OWN else 'the harness own tool'} called] {e['tool']} {json.dumps(e.get('args') or {}, ensure_ascii=False)}\n[result] {e.get('observation') or ''}"))
        elif k == "step":
            i += 1
            out.append((i, f"[tool call {i} of the agent] {e['tool']} {json.dumps(e.get('args') or {}, ensure_ascii=False)}\n[what it read] {e.get('observation') or ''}"))
        elif k == "answer_stage":
            out.append((i + 1, f"[the answer handed in] {e.get('draft') or ''}\n[after the last step of the harness] {e.get('answer') or ''}"))
        elif k == "beside_says":
            out.append((i + 1, f"[the part said at \"{e['at']}\"] {e['text']}" + (f"\n[instead of the result] {e['instead_of']}" if e.get("instead_of") else "")))
    return out


def show(row: dict, first=0, last=10 ** 6, chars=None) -> str:
    ps, chars = [(i, t) for i, t in pieces(row["path"]) if first <= i <= last], chars or CHARS
    per = max(400, chars // max(1, len(ps)))
    for _ in range(6):  # long pieces share what the short ones leave
        used = sum(min(len(t), per) for _, t in ps)
        if used >= chars or all(len(t) <= per for _, t in ps):
            break
        per = int(per * min(4, chars / max(1, used)))
    return "\n".join(_cut(t, per) for _, t in ps)[:2 * chars] + f"\n[the run was {'right' if row['ok'] else 'wrong'}]" + (
        f" The grader: {row['objects']}" if row.get("objects") else "") + (f" [the part raised: {row['error']}]" if row.get("error") else "")


def table(rows: list[dict]) -> str:
    return "\n".join(f"run {n}: task {r['no']}, {'right' if r['ok'] else 'wrong'}, {r['steps']} tool calls" + (f", ended by {r['end']}" if r.get("end") else "")
                     + (f", part: {r['calls']} model calls, {r['actions']} tool calls, {r['texts']} texts" if "calls" in r else "")
                     + (f"; the grader: {_cut(r['objects'], 240)}" if r.get("objects") else "") + (f"; raised: {r['error'][:160]}" if r.get("error") else "")
                     for n, r in enumerate(rows, 1))


def search(rows: list[dict], pattern: str, most=40) -> str:
    rx, out, hit = re.compile(pattern), [], set()
    for n, r in enumerate(rows, 1):
        for i, t in pieces(r["path"]):
            m = rx.search(t)
            if m:
                hit.add(n)
                if len(out) < most:
                    out.append(f"run {n} ({'right' if r['ok'] else 'wrong'}), at tool call {i}: ...{t[max(0, m.start() - 120):m.end() + 180]}...")
    return f"found in {len(hit)} of {len(rows)} runs\n" + "\n".join(out)


def forget(msgs: list[dict], most=None) -> list[dict]:
    """The messages as they are sent: when they are too long, the oldest long tool results are replaced by a remark."""
    most = most or MEMORY
    size, out = sum(len(str(m.get("content") or "")) + len(json.dumps(m.get("tool_calls") or "")) for m in msgs), []
    for i, m in enumerate(msgs):
        n = len(str(m.get("content") or ""))
        if size > most and m["role"] == "tool" and n > 3000 and i < len(msgs) - 6:
            m = {**m, "content": "[shown earlier, left out now to save space]"}
            size -= n
        out.append(m)
    return out


# ---------------------------------------------------------------- the agent
PROMPT = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. The agent works on a task by calling tools
until it ends the run; the final state is graded. You write a program that accompanies the whole run. The model, the tools, the tasks and the
harness below are not yours to change; your program stands between them.

## The agent
Its tools:
{tools}
What the environment tells it:
{guidance}
At most {limit} tool calls per run{fin}.

## The harness it runs in
{harness}

## What you write
A Python module with
```python
def beside(event, task, steps, act, chat, chat_many, tools, left, memo):
    ...
    return None  # or a text for the agent
```
It is called
- with event "start", once, before the agent's first model call. A returned text is added to the task and stays there for the whole run;
- with event "result", after every tool call of the agent and before it reads the result (`steps[-1]["text"]`). A returned text is what the agent
  reads instead of the result;
- with event "end", when the agent ends the run (`steps[-1]` is that call). A returned text sends it on: it reads the text and continues, within its
  limit of tool calls and at most {go_on} times per run. If you return None, the run is over and its state is graded. A run that stops because its limit is
  used up or because the agent called no tool also gets one "end"; then a returned text has no effect.
Arguments:
- `task`: the task as the agent got it. `steps`: the agent's tool calls so far in order, a list of {{"tool": name, "args": dict, "text": the complete
  result (or your text), "said": what the model wrote before the call, "ended": True if this call ended the run}}.
- `act(tool, args)` executes a tool call in the same environment and returns the complete result as text, at any event, also after the run has ended.
  A call that hands in the result can be made again; the last one counts. The agent and your program share the limit of tool calls; `left` is
  what remains.
- `chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None)` calls the fixed model with a string or a list of chat messages
  and returns an object with `.content` (text) and `.tool_calls` (a list of {{"id": ..., "function": {{"name": ..., "arguments": "<JSON text>"}}}} or
  None). If you pass tools, every native tool call in the history must be answered by one message {{"role": "tool", "tool_call_id": id,
  "content": ...}}. `tools`: the schemas of the agent's tools.
- `chat_many(batch, temperature=None, max_tokens=None)` does several `chat` calls without tools at the same time and returns the list of results.
- `memo`: a dict that is yours for the whole run.
- At most {calls} model calls of your program per run; they do not count as tool calls. A reply is cut at `max_tokens` (default 2048). The model reads at
  most about 250000 tokens at once.
- If your program raises, that event counts as if it had returned None.

## Rules
- It must work for any task this agent may get: no task content, no names of benchmarks, no facts about particular tasks. What holds for the whole
  environment may be used. It never learns whether a run was right. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access except through `act`.

## Your laboratory
- {how}: a trial, that is complete runs with your program on training tasks, graded: all tasks that runs without it do not always solve
  ({n_open} tasks) and some of the {n_right} that they always solve. You learn the share of right runs in each group, what it means for all
  training tasks, and on which tasks it did better and worse than the best program so far. {trials} trials. A module that raises at every event of its
  first runs is sent back and does not count.
- `show_program(trial)`: the program of a trial.
- `list_runs(trial)`: every run of a trial in one line each: task number, right or wrong, tool calls, what the grader objects to. `trial` 0: stored runs
  of the harness without your program. The same task has the same number everywhere.
- `show_run(trial, run, first, last)`: one run in full, or only from tool call `first` to `last`. Up to {shows_0} views for trial 0 and {shows} for every other
  trial.
- `search_runs(trial, pattern)`: where a regular expression occurs in the runs of a trial (what the agent wrote, called and read). Up to {searches} times.
The only goal is the share of runs that are right on other tasks than these. Tokens and model calls cost nothing within the limit.
Each trial is one or two runs per task, so differences of a few points are noise; use what the runs show.
{extra}{there}Use all {trials} trials, then answer in plain text what you learned."""
FREE = """`run_trial(name, idea, code)` or `change_trial(trial, name, idea, edits)`, which takes the program of an earlier trial and replaces passages of it
  (`edits`: a list of {"old": a passage that occurs once, "new": its replacement}; together at most %d%% of the program)""" % (100 * CHANGE)
BOUND = """`change_trial(trial, name, idea, edits)`: takes the program of an earlier trial and replaces passages of it (`edits`: a list of
  {"old": a passage that occurs once, "new": its replacement}; together at most %d%% of the program)""" % (100 * CHANGE)
THERE = """
## Programs that are there already
Other agents wrote them in this laboratory, independently of each other. They are trials 1 to {n}; their runs can be listed, shown and searched like
yours. Your trials are changes of these programs, or of your own changes of them.
{list}
"""


def tools(bound=False):
    from baselines.b4_bigmove import _tool
    s, i = {"type": "string"}, {"type": "integer"}
    edits = {"type": "array", "items": {"type": "object", "properties": {"old": s, "new": s}, "required": ["old", "new"]}}
    run = _tool("run_trial", "Measure the program in complete runs on training tasks.", {"name": s, "idea": s, "code": s}, ["name", "idea", "code"])
    return [*([] if bound else [run]),
            _tool("change_trial", "Replace passages of the program of an earlier trial and measure the result as a new trial.",
                  {"trial": i, "name": s, "idea": s, "edits": edits}, ["trial", "name", "idea", "edits"]),
            _tool("show_program", "The program of a trial.", {"trial": i}, ["trial"]),
            _tool("list_runs", "One line per run of a trial (0: without a program).", {"trial": i}, ["trial"]),
            _tool("show_run", "Show one run, or a range of its tool calls.", {"trial": i, "run": i, "first": i, "last": i}, ["trial", "run"]),
            _tool("search_runs", "Search the runs of a trial with a regular expression.", {"trial": i, "pattern": s}, ["trial", "pattern"])]


def session(client, bench: str, ctx: dict, trials: int, run, base: list[dict], check_it, log: Path, given=()) -> list[dict]:
    """run(code, i) -> (rows, stats); rows: {"no", "ok", "path", "steps", "calls", ...}. base: the rows of trial 0. given: programs of other sessions
    {"name", "idea", "code", "stats"}: they are the first trials, and new ones can only be changes. Returns the new trials. Resumable from `log`."""
    given = [{**{k: g[k] for k in ("name", "idea", "code", "stats")}, "i": n, "given": True} for n, g in enumerate(given, 1)]
    there = "\n".join(f"\n### Trial {g['i']}: {g['name']}\n{g['idea']}\n{line(g['stats'])}\n```python\n{g['code']}\n```" for g in given)
    msgs = [{"role": "user", "content": PROMPT.format(**ctx, trials=trials, shows=SHOWS, shows_0=SHOWS_0, searches=SEARCHES, calls=BS.CALLS, go_on=BS.GO_ON,
                                                      how=BOUND if given else FREE, there=THERE.format(n=len(given), list=there) if given else "")}]
    done, seen, trials = list(given), {}, trials + len(given)
    mine = lambda: [d for d in done if not d.get("given")]
    if log.exists():
        old = json.loads(log.read_text(encoding="utf-8"))
        msgs, done, seen = old["msgs"], old["done"], old["seen"]
        if old["over"]:
            return mine()

    def save(over=False):
        tmp = log.with_suffix(".tmp")
        tmp.write_text(json.dumps({"msgs": msgs, "done": done, "seen": seen, "over": over}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.rename(log)

    def rows_of(i):
        if not 0 <= i <= len(done):
            raise ValueError(f"there is no trial {i}")
        return base if i == 0 else run(done[i - 1]["code"], i)[0]

    def answer(name, a):
        if name == "show_program":
            i = int(a["trial"])
            return done[i - 1]["code"] if 1 <= i <= len(done) else f"there is no trial {i}"
        if name == "run_trial" and given:
            return "only `change_trial` measures here"
        if name in ("run_trial", "change_trial"):
            if name == "change_trial":
                i = int(a["trial"])
                if not 1 <= i <= len(done):
                    return f"there is no trial {i}"
                code = changed(done[i - 1]["code"], a["edits"])
            else:
                code = re.sub(r"^```(?:python)?\n|\n```\s*$", "", str(a["code"]))
            why = "no trials left" if len(done) >= trials else check_it(code)
            if not why:
                rows, s = run(code, len(done) + 1)
                why = "" if s else f"it raised at every event of its first {len(rows)} runs: {rows[0]['error']}"
            if why:
                return f"not measured (this does not count as a trial): {why}"
            best = max(done, key=lambda t: t["stats"]["solved"], default=None)
            up, down, same = against(rows, run(best["code"], best["i"])[0]) if best else ([], [], 0)
            next_to = f"\nNext to trial {best['i']}, the best before it, right more often on tasks {up}, less often on tasks {down}, the same on {same} tasks" if best else ""
            done.append({"i": len(done) + 1, "name": str(a["name"]), "idea": str(a["idea"]), "code": code, "stats": s})
            return f"trial {len(done)}: {line(s)}{next_to}" + (f"\nfirst error: {s['error']}" if s["error"] else "") + f"\n({trials - len(done)} trials left)"
        i = int(a["trial"])
        rows = rows_of(i)
        if name == "list_runs":
            return table(rows)
        key, most = ("search", SEARCHES) if name == "search_runs" else (str(i), SHOWS if i else SHOWS_0)
        if name not in ("search_runs", "show_run"):
            return "unknown tool"
        if seen.get(key, 0) >= most:
            return f"at most {most} times"
        if name == "search_runs":
            t = search(rows, str(a["pattern"]))
        else:
            if not 1 <= int(a["run"]) <= len(rows):
                return f"run is 1 to {len(rows)}"
            t = show(rows[int(a["run"]) - 1], int(a.get("first") or 0), int(a.get("last") or 10 ** 6))
        seen[key] = seen.get(key, 0) + 1
        return t
    idle = 0
    for _ in range(40 * trials):
        last = msgs[-1]
        if last["role"] == "assistant" and last.get("tool_calls"):  # interrupted while these ran
            calls = last["tool_calls"]
        else:
            r = client.chat(forget(msgs), tools=tools(bool(given)), tag=f"b4:{bench}:beside", max_tokens=24000)
            calls = r.tool_calls or []
            if not calls:
                msgs.append({"role": "assistant", "content": r.content or "(no text)"})
                idle += 1
                if len(done) >= trials or idle > 4:
                    break
                msgs.append({"role": "user", "content": f"{trials - len(done)} trials are left. Continue."})
                continue
            msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
            save()
        res = []
        for tc in calls:
            try:
                t = answer(tc["function"]["name"], json.loads(tc["function"].get("arguments") or "{}"))
            except (KeyError, ValueError, TypeError, re.error) as e:
                t = f"error: {type(e).__name__}: {str(e)[:300]}"
            res.append({"role": "tool", "tool_call_id": tc["id"], "content": t})
        msgs += res
        save()
    save(True)
    return mine()
