"""I-83 CLOSING LAB: an agent that writes the last part of a run WITH the tools, for any benchmark.

I-77 opened a laboratory for the step from what was read to the final answer: text in, text out, so it exists only where a run ends in an answer. On
the stored training runs of all three benchmarks nearly every wrong run was ended by the agent itself, long before its limit of tool calls. So
there is one place that every such run passes: its end. The agent of this module writes

    def close(task, steps, act, chat, chat_many, tools, left)

which starts when the agent loop has ended, in the environment as the loop left it, and may go on: call tools, hand in again, or do nothing.
What is graded is the state after it.

A trial costs only what the part itself does. A stored run is brought back by executing its tool calls again (no model call), the part runs from
there, and the stored verdict is the control of the same run: a part that does nothing changes nothing. Runs that the environment does not
reproduce are left out beforehand (`reproduced`). The delivered harness is the host harness plus `closing_part.py`; in a complete run the part gets
what is left of the benchmark's own limit of tool calls.

The prompt says where the part acts, how to investigate and how it is measured. It names no mechanism and no result of ours.
"""
from __future__ import annotations

import json
import re
import threading
import time
import traceback
import types
from pathlib import Path

from baselines import b4_tool as T
from benchmarks.common import agent_call
from llm import pooled

FILE = "closing_part.py"
CALLS = 60            # model calls of the part per run
KINDS = ("failed", "kept")
SIGNATURE = r"^def close\("
SHOWS = 4
MOST_PAIRS = 12                  # pairs of runs one session may look at
SPENT = "The limit of tool calls of this task is used up; no further tool call is executed."


class CallCap(RuntimeError):
    pass


def check(src: str, imports, lint=lambda s: None) -> str:
    return T.safe(src, imports) or lint(src) or ("" if re.search(SIGNATURE, src, re.M) else "the module does not define `close`")


def _plain(r) -> dict:
    return {"content": r.content or "", "tool_calls": r.tool_calls or None, "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens}


def apply(src: str, task, steps: list[dict], env, llm, rec, left: int, given=(), heard: list | None = None) -> dict:
    """Runs the part in the environment as it is. Returns statistics; a part that raises leaves the state it had reached. `heard` collects the
    replies of the model, one entry per `chat` or `chat_many`; `given`: such entries, which answer the first requests (see `rehearse`)."""
    n, fault, given = {"calls": 0, "tokens": 0, "actions": 0}, [], list(given)
    fin = getattr(task, "finish_tool", "") or None
    getattr(llm, "_go_live", lambda: None)()  # a client that serves a saved run has nothing for the part

    def act(tool, args=None):
        args = dict(args or {})
        if tool != fin and n["actions"] >= left:
            return SPENT
        r = env.step(tool, args)
        n["actions"] += tool != fin
        rec.step(tool, args, r.observation, by="closing_part")
        return r.observation

    def one(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
        if n["calls"] >= CALLS:
            raise CallCap(f"more than {CALLS} model calls")
        n["calls"] += 1
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        try:
            r = llm.chat(messages, tools=tools, tag=f"h:{task.benchmark}", tool_choice=tool_choice, temperature=temperature, max_tokens=max_tokens)
        except Exception as e:
            fault.append(e)
            raise
        n["tokens"] += r.prompt_tokens + r.completion_tokens
        return r

    def replies(ask, many):
        """What the model says to one request of the part, or to one batch"""
        if given and isinstance(given[0], list) == many:
            got = given.pop(0)
            rs = [types.SimpleNamespace(**r, cost=0.0) for r in (got if many else [got])]
            n["calls"] += len(rs)
            n["tokens"] += sum(r.prompt_tokens + r.completion_tokens for r in rs)
        else:
            given.clear()
            rs = ask()
        if heard is not None:
            heard.append([_plain(r) for r in rs] if many else _plain(rs[0]))
        for r in rs:
            rec.llm(r, step=rec.steps, check="closing_part")
        return rs

    def chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None):
        r = replies(lambda: [one(messages, tools, tool_choice, temperature, max_tokens)], False)[0]
        return types.SimpleNamespace(content=r.content or "", tool_calls=r.tool_calls or None)

    def chat_many(batch, temperature=None, max_tokens=None):
        rs = replies(lambda: pooled(lambda m: one(m, None, None, temperature, max_tokens), batch), True)
        return [types.SimpleNamespace(content=r.content or "", tool_calls=None) for r in rs]
    ns: dict = {}
    try:
        exec(compile(src, "closing", "exec"), ns)
        ns["close"](task.instruction, [dict(s) for s in steps], act, chat, chat_many, list(task.tools or []), left)
    except Exception as e:
        at = [f for f in traceback.extract_tb(e.__traceback__) if f.filename == "closing"]  # the line of the part, for the agent that wrote it
        n["error"] = f"{type(e).__name__}: {e}"[:250] + (f" (line {at[-1].lineno}, in {at[-1].name})" if at else "")
    for e in fault:  # a fault of the gateway is not a result of the part, also when the part itself caught it
        if type(e).__name__ in ("LLMError", "BudgetExceeded"):
            raise e
    rec.note("closing_part", left=left, **n)
    return n


class Acts(BaseException):
    """The part asked for a tool call or a model call."""


def dry(src: str, c: dict, tools: list, wait=20.0) -> str:
    """What the part does first at the end of the stored run `c` ({"path", "task_text", "last_ended", "left"}): "acts" (a tool call or a model call, or
    still working after `wait` seconds), "nothing" (it returns without one), or "raises: ..." when it fails before any call. Found without an
    environment: up to its first call a part only reads the run, and that is stored."""
    seen, over = {"acts": 0, "error": ""}, threading.Event()

    def stub(*_, **__):
        seen["acts"] += 1
        over.set()
        if seen["acts"] > 50:  # it catches everything and tries again: this thread is of no more use
            time.sleep(10 ** 6)
        raise Acts

    def go():
        try:
            steps, ns = saved_steps(json.loads(Path(c["path"]).read_text(encoding="utf-8"))["events"]), {}
            if steps:
                steps[-1]["ended"] = c["last_ended"]
            exec(compile(src, "closing", "exec"), ns)
            ns["close"](c["task_text"], steps, stub, stub, stub, list(tools), c["left"])
        except BaseException as e:  # noqa: BLE001  also Acts, and whatever the part itself raises
            at = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename == "closing"]
            seen["error"] = f"raises: {type(e).__name__}: {str(e)[:200]}" + (f" (line {at[-1]})" if at else "")
        over.set()
    threading.Thread(target=go, daemon=True).start()
    return "acts" if not over.wait(wait) or seen["acts"] else seen["error"] or "nothing"


def silent(src: str, c: dict, tools: list, wait=20.0) -> bool:
    """The part does nothing at the end of this stored run. A part that raises is not silent."""
    return dry(src, c, tools, wait) == "nothing"


def unfit(src: str, cases: list, tools: list) -> str:
    """Why this part is not worth bringing runs back for, or "". It uses no result of any run: the part acts at the end of none of them, or it fails
    before its first call at the end of more than half of them (a forgotten import, a wrong field name)."""
    got = [dry(src, c, tools) for c in cases]
    bad = [g for g in got if g.startswith("raises")]
    if 2 * len(bad) > len(got):
        return f"it fails before any tool call or model call at the end of {len(bad)} of the {len(got)} runs: {max(set(bad), key=bad.count)[8:]}"
    if all(g != "acts" for g in got):
        return f"it makes no tool call and no model call at the end of any of the {len(got)} runs, so every run stays as the agent left it"
    return ""


def rehearse(src: str, c: dict, task, llm, texts=None, wait=7200.0) -> dict | None:
    """The part at the end of the stored run `c` with the model but without an environment, up to its first tool call: {"acts", "given": the
    replies it had got by then, "meta": statistics, "events": its model calls}. A part that returns without a tool call leaves the run as it is stored,
    so that the run need not be brought back; the others are, and get `given` first. `texts`: [(result, ended)] of every call as the part will
    read them, if not as stored. None: a fault of the gateway."""
    from benchmarks.common import Recorder
    got, over, box = [], threading.Event(), {"acts": 0}
    rec = Recorder(task.benchmark, "", "")

    class Env:
        def step(self, tool, args):
            stop()

    class Llm:
        model = getattr(llm, "model", None)

        def chat(self, *a, **k):
            if box["acts"]:
                stop()
            return llm.chat(*a, **k)

    def stop():
        box["acts"] += 1
        over.set()
        if box["acts"] > 50:  # it catches everything and tries again: this thread is of no more use
            time.sleep(10 ** 6)
        raise Acts

    def go():
        try:
            steps = saved_steps(json.loads(Path(c["path"]).read_text(encoding="utf-8"))["events"])
            if texts is not None:
                for s, (text, ended) in zip(steps, texts, strict=True):
                    s["text"], s["ended"] = text, ended
            elif steps:
                steps[-1]["ended"] = c["last_ended"]
            box["meta"] = apply(src, task, steps, Env(), Llm(), rec, c["left"], heard=got)
        except Acts:
            pass
        except Exception as e:  # noqa: BLE001  the gateway
            box["fault"] = e
        over.set()
    threading.Thread(target=go, daemon=True).start()
    done = over.wait(wait)
    given = list(got)
    if box["acts"] or not done:
        return {"acts": True, "given": given, "meta": {}, "events": []}
    return None if "fault" in box else {"acts": False, "given": given, "meta": box["meta"], "events": rec.events}


# ---------------------------------------------------------------- a harness that owns the part
class Watch:
    """Keeps what the part will be told about a run: every executed tool call with its result and what the model wrote before it."""

    def __init__(self, env, llm):
        self.steps, self.said, watch = [], [], self

        class Env:
            def step(self, tool, args):
                r = env.step(tool, args)
                watch.steps.append({"tool": tool, "args": dict(args or {}), "text": r.observation, "said": "\n".join(watch.said), "ended": bool(r.done)})
                watch.said = []
                return r

        class Llm:
            model = getattr(llm, "model", None)

            def chat(self, *a, **k):
                r = llm.chat(*a, **k)
                if getattr(r, "content", None) and agent_call(str(k.get("tag") or "")):
                    watch.said.append(str(r.content))
                return r
        self.env, self.llm = Env(), Llm()


def source(root) -> str | None:
    f = Path(root) / FILE
    return f.read_text(encoding="utf-8") if f.exists() else None


def root_of(src: str, dest: Path, parent: Path) -> Path:
    from baselines import common as C
    f = dest / FILE
    if not (f.exists() and f.read_text(encoding="utf-8") == src):
        C.new_candidate(dest, parent, {"method": "closing"})
        f.write_text(src, encoding="utf-8")
    return dest


# ---------------------------------------------------------------- stored runs
def saved_steps(events: list[dict]) -> list[dict]:
    """The tool calls of a stored run as `Watch` would have kept them."""
    out, said = [], []
    for e in events:
        if e.get("type") == "llm" and "check" not in e and e.get("content"):
            said.append(str(e["content"]))
        elif e.get("type") == "step":
            out.append({"tool": e["tool"], "args": e.get("args") or {}, "text": str(e.get("observation") or ""), "said": "\n".join(said), "ended": False})
            said = []
    return out


class Reopen:
    """A harness that brings a stored run back by executing its tool calls again, then runs the part (none: nothing more).
    `kept`: the environment starts in the state that a run brought back earlier had at its end ({"path": that run, "ended": per call});
    then no call is executed again. `given`: what the model said to the part in `rehearse`."""

    def __init__(self, path: str, src: str | None, kept: dict | None = None, given=()):
        self.path, self.src, self.kept, self.given, self.last = path, src, kept, given, None

    def run(self, task, env, llm, rec):
        from baselines.b4_diff import volatile_norm
        from h0.protocols import LoopOutcome
        traj = json.loads(Path(self.path).read_text(encoding="utf-8"))
        info = traj.get("eval_info") or {}
        clock = lambda more=0: getattr(env, "set_elapsed", lambda s: None)((info.get("agent_s") or info.get("agent_wall_s") or 0) + more)
        late = getattr(env, "refused", lambda text: False)
        self.steps, same, before = saved_steps(traj["events"]), 0, None
        if self.kept:
            before = zip(saved_steps(json.loads(Path(self.kept["path"]).read_text(encoding="utf-8"))["events"]), self.kept["ended"], strict=True)
        for s in self.steps:
            stored = s["text"]
            if late(stored):  # the stored run had used up its time: this call was not executed, and the part has no time either
                clock(1)
            if before:
                b, s["ended"] = next(before)
                s["text"] = b["text"]
            else:
                r = env.step(s["tool"], s["args"])
                s["text"], s["ended"] = r.observation, bool(r.done)
            same += volatile_norm(str(s["text"])) == volatile_norm(stored)
            rec.step(s["tool"], s["args"], s["text"])
        clock()  # the clock of the stored run
        old, fin = self.steps, getattr(task, "finish_tool", "") or None
        meta = {"steps": len(old), "same": same, "ended": bool(old and old[-1]["ended"])}
        self.at_the_end(env)
        if self.src:
            meta |= apply(self.src, task, old, env, llm, rec, max(0, task.max_steps - sum(s["tool"] != fin for s in old)), self.given)
        self.last = types.SimpleNamespace(bundle={}, meta={"closing": meta})
        return LoopOutcome("reopened", len(old), llm_calls=meta.get("calls", 0))

    def at_the_end(self, env):
        pass


class Keep(Reopen):
    """Brings a run back and keeps the state it ended in as image `tag`; `why`: '' or why not."""

    def __init__(self, path, tag, most_mb):
        super().__init__(path, None)
        self.tag, self.most_mb, self.why, self.mb = tag, most_mb, "not reached", 0

    def at_the_end(self, env):
        self.why, self.mb = env.freeze(self.tag, self.most_mb)


def closing(r: dict) -> dict:
    return (r.get("composer_meta") or {}).get("closing") or {}


def reproduced(r: dict, before: bool) -> bool:
    """The run without a part ended where the stored one did: every observation the same (up to clock times, ids, sizes) and the same verdict."""
    c = closing(r)
    return not r.get("error") and bool(c) and c["same"] == c["steps"] and bool(r["success"]) == bool(before)


def acted(r: dict) -> bool:
    """The part made a tool call at the end of this run. Rows from before this was written down: of a run that was lost nothing is known."""
    return bool(r.get("acted", r["actions"] or r["ok"] != r.get("before", r["ok"])))


def estimate(rows: list[dict], weight: dict) -> dict:
    """rows: {"kind", "ok", "calls", "actions", ...}; `weight`: the share of each kind among all stored runs (a mean over tasks)."""
    s = {k: [r["ok"] for r in rows if r["kind"] == k] for k in KINDS}
    share = {k: sum(v) / len(v) if v else float(k == "kept") for k, v in s.items()}
    n, err = max(1, len(rows)), [r["error"] for r in rows if r.get("error")]
    return {**{k: round(v, 4) for k, v in share.items()}, "solved": round(sum(weight[k] * share[k] for k in KINDS), 4), "before": round(weight["kept"], 4),
            "runs": len(rows), "n": {k: len(v) for k, v in s.items()}, "errors": round(len(err) / n, 3), "error": err[0] if err else "",
            "calls": round(sum(r["calls"] for r in rows) / n, 1), "actions": round(sum(r["actions"] for r in rows) / n, 1),
            "tokens": int(sum(r["tokens"] for r in rows) / n), "acted": round(sum(acted(r) for r in rows) / n, 3)}


def line(s: dict) -> str:
    return (f"of {s['n']['failed']} runs that were wrong, {s['failed']:.0%} are now right; of {s['n']['kept']} runs that were right, {s['kept']:.0%} still "
            f"are. For all stored runs this means {s['solved']:.1%} solved, before {s['before']:.1%}. Per run {s['actions']} tool calls and {s['calls']} model "
            f"calls of the part; it raised in {s['errors']:.0%} of the runs")


# ---------------------------------------------------------------- the agent
PROMPT = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. The agent works on a task by calling tools
until it ends the run. You write the last part of its runs: a program that starts when the agent has ended the run, in the environment exactly
as the agent left it. What is graded is the state after your program. Everything before it stays as it is.

## The agent
Its tools:
{tools}
What it was told:
{guidance}

## Where stored training runs lose
{losses}

## What you write
A Python module with
```python
def close(task, steps, act, chat, chat_many, tools, left):
    ...
```
- `task`: the task as the agent got it. `steps`: all tool calls of the run in order, a list of {{"tool": name, "args": dict, "text": the complete
  result, "said": what the model wrote before the call, "ended": True if this call ended the run}}.
- `act(tool, args)` executes a tool call in the environment and returns the result as text. The environment is still open. The call that hands in
  the result can be made again; the last one counts. At most `left` further tool calls are executed (what the agent did not use of its limit).
- `chat(messages, tools=None, tool_choice=None, temperature=None, max_tokens=None)` calls the fixed model with a string or a list of chat messages
  and returns an object with `.content` (text) and `.tool_calls` (a list of {{"id": ..., "function": {{"name": ..., "arguments": "<JSON text>"}}}} or
  None). If you pass tools, every native tool call in the history must be answered by one message {{"role": "tool", "tool_call_id": id,
  "content": ...}}. `tools`: the schemas of the agent's tools.
- `chat_many(batch, temperature=None, max_tokens=None)` does several `chat` calls without tools at the same time and returns the list of results.
- At most {calls} model calls per run. A reply is cut at `max_tokens` (default 2048). The model reads at most about 250000 tokens at once.
- The return value is ignored. If the part does nothing, the run is graded as the agent left it. If it raises, the state it had reached is graded.

## Rules
- It must work for any task this agent may get: no task content, no names of benchmarks, no facts about particular tasks. It never learns
  whether the run was right. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access except through `act`.

## Your laboratory
- `run_trial(name, idea, code)`: brings stored runs of {n_fit} training tasks back to their end, runs the part there and grades the result: runs that
  were wrong and runs that were right. You learn the share that is right in each group and what this means for all stored runs, in which the
  groups have their natural size. {trials} trials. A module that raises on every one of its first runs is sent back and does not count, and so is
  one that makes no tool call at the end of any run: that leaves every run as it is, which is measured already.
- `show_case(trial, kind)`: one stored run and what the part made of it: the task, the tool calls (shortened), what the grader objects to, the
  part's model calls and tool calls, and the new verdict. `trial` 0 shows stored runs without any part. `kind`: "still_failed", "fixed", "broken"
  (was right, is wrong now), "kept". At most {shows} per trial.
{pairs}The only goal is the share of all runs that are right on other tasks than these. Tokens and model calls cost nothing within the limit.
Differences of a few points between trials are noise; use what the cases show.
{extra}Use all {trials} trials, then answer in plain text what you learned."""


PAIRS = """- `show_pair(n)`: training task number n (1 to {n}) among those that stored runs both solved and failed: one wrong and one right run of the same
  task, one after the other. At most {most} pairs.
"""


def pairs_of(cases: dict) -> list[tuple]:
    """[(wrong run, right run)], one per task that has both; two runs of the same harness if there are any: they differ by chance alone."""
    by = {}
    for k, c in sorted(cases.items()):
        by.setdefault(c["task"], {"failed": [], "kept": []})[c["kind"]].append(k)
    out = []
    for t in sorted(by):
        both = [(a, b) for a in by[t]["failed"] for b in by[t]["kept"]]
        if both:
            out.append(next((x for x in both if cases[x[0]]["host"] == cases[x[1]]["host"]), both[0]))
    return out


def losses(cases: dict, limit: int) -> str:
    """Counted by code from the stored runs."""
    bad = [c for c in cases.values() if not c["ok"]]
    used = sorted(c["used"] for c in bad)
    return (f"Of {len(cases)} stored runs of the starting harness and of harnesses the pipeline tried, {1 - len(bad) / max(1, len(cases)):.0%} were right. Of the "
            f"{len(bad)} wrong ones the agent itself ended {sum(c['ended'] for c in bad) / max(1, len(bad)):.0%}; half of them had used at most "
            f"{used[len(used) // 2] if used else 0} of {limit} tool calls.")


def tools(pairs=False):
    from baselines.b4_bigmove import _tool
    s = {"type": "string"}
    more = [_tool("show_pair", "Show a wrong and a right stored run of the same training task.", {"n": {"type": "integer"}}, ["n"])] if pairs else []
    return more + [_tool("run_trial", "Run the part at the end of stored runs and grade the result.", {"name": s, "idea": s, "code": s}, ["name", "idea", "code"]),
            _tool("show_case", "Show one stored run and what the part made of it.", {"trial": {"type": "integer"}, "kind": {
                "type": "string", "enum": ["still_failed", "fixed", "broken", "kept"]}}, ["trial", "kind"])]


def _cut(t, n: int) -> str:
    t = str(t)
    return t if len(t) <= n else t[:n // 2] + f" ...[{len(t) - n} characters left out]... " + t[-(n // 2):]


def show(c: dict, row: dict | None, chars=26000) -> str:
    """One case. The part's own events are read from the trajectory of its run."""
    old = saved_steps(json.loads(Path(c["path"]).read_text(encoding="utf-8"))["events"])
    per = max(500, (chars // 2) // max(1, len(old)))
    t = [c["task_text"], ""]
    for i, s in enumerate(old, 1):
        t.append((f"[the agent wrote] {_cut(s['said'], per // 2)}\n" if s["said"] else "") + f"[tool call {i}] {s['tool']} "
                 f"{_cut(json.dumps(s['args'], ensure_ascii=False), per)}\n[result] {_cut(s['text'], per)}")
    t.append(f"\n[the agent's run ends here; it was {'right' if c['ok'] else 'wrong'}]" + (f" {c['objects']}" if c.get("objects") else ""))
    if row:
        ev = json.loads(Path(row["path"]).read_text(encoding="utf-8"))["events"]
        mine = [e for e in ev if e.get("check") == "closing_part" or e.get("by") == "closing_part"]
        per = max(500, (chars // 2) // max(1, len(mine)))
        for e in mine:
            if e["type"] == "llm":
                t.append(f"[the part's model replied] {_cut(e.get('content') or '', per)}" + (f" [tool calls] {_cut(json.dumps(e['tool_calls'], ensure_ascii=False), per)}" if e.get("tool_calls") else ""))
            else:
                t.append(f"[the part called] {e['tool']} {_cut(json.dumps(e.get('args'), ensure_ascii=False), per)}\n[result] {_cut(e.get('observation') or '', per)}")
        t.append(f"[after the part: {'right' if row['ok'] else 'wrong'}]" + (f" {row['objects']}" if row.get("objects") else "") + (f" [it raised: {row['error']}]" if row.get("error") else ""))
    return "\n".join(t)[:2 * chars]


def session(client, bench: str, ctx: dict, trials: int, run, cases: dict, check_it, log: Path, pairs=(), unfit=lambda code: "") -> list[dict]:
    """run(code, i) -> (rows: {"key", "kind", "ok", "path", ...}, stats). cases: {key: case}. pairs: [(wrong case, right case)] of one task each, or
    nothing. unfit(code): why the part is sent back without being a trial, or "". Resumable from `log`."""
    about = PAIRS.format(n=len(pairs), most=MOST_PAIRS) if pairs else ""
    msgs, done, shown = [{"role": "user", "content": PROMPT.format(**ctx, trials=trials, shows=SHOWS, calls=CALLS, pairs=about)}], [], {}
    if log.exists():
        old = json.loads(log.read_text(encoding="utf-8"))
        msgs, done, shown = old["msgs"], old["done"], old["shown"]
        if old["over"]:
            return done
        for t in done:  # from the stored rows, also for sessions that began before this was counted
            t["stats"] = {**t["stats"], "acted": 0 if unfit(t["code"]) else run(t["code"], t["i"])[1].get("acted", 1)}

    def save(over=False):
        tmp = log.with_suffix(".tmp")
        tmp.write_text(json.dumps({"msgs": msgs, "done": done, "shown": shown, "over": over}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.rename(log)

    def left():
        """A part that acted at the end of no run measured nothing: it is not a trial, `trials` times at most."""
        return trials - len(done) + min(trials, sum(t["stats"].get("acted", 1) == 0 for t in done))

    def pick(i, k):
        rows = [{"key": key, "kind": c["kind"], "ok": c["ok"]} for key, c in cases.items()] if i == 0 else run(done[i - 1]["code"], i)[0]
        want = {"still_failed": ("failed", False), "fixed": ("failed", True), "broken": ("kept", False), "kept": ("kept", True)}[k]
        return [r for r in rows if (r["kind"], bool(r["ok"])) == want]

    def answer(name, a):
        if name == "run_trial":
            code = re.sub(r"^```(?:python)?\n|\n```\s*$", "", str(a["code"]))
            why = "no trials left" if left() <= 0 else check_it(code) or unfit(code)
            if not why:
                rows, s = run(code, len(done) + 1)
                why = f"it raised on every one of its first {len(rows)} runs: {s['error']}" if s["errors"] == 1 else ""
            if why:
                return f"not run (this does not count as a trial): {why}"
            done.append({"i": len(done) + 1, "name": str(a["name"]), "idea": str(a["idea"]), "code": code, "stats": s})
            idle = "\nIt made no tool call at the end of any run, so every run stays as the agent left it; this does not count as a trial." if s.get("acted", 1) == 0 else ""
            return f"trial {len(done)}: {line(s)}" + (f"\nfirst error: {s['error']}" if s["error"] else "") + idle + f"\n({left()} trials left)"
        if name == "show_pair" and pairs:
            i, seen = int(a["n"]), shown.setdefault("pairs", [])
            if not 1 <= i <= len(pairs):
                return f"n is 1 to {len(pairs)}"
            if i not in seen and len(seen) >= MOST_PAIRS:
                return f"at most {MOST_PAIRS} pairs"
            if i not in seen:
                seen.append(i)
            return "\n\n".join(f"=== {w} run ===\n{show(c, None, 20000)}" for w, c in zip(("the wrong", "the right"), pairs[i - 1]))
        if name != "show_case":
            return "unknown tool"
        i, k = int(a["trial"]), str(a["kind"])
        n = shown.get(str(i), 0)
        if n >= SHOWS:
            return f"at most {SHOWS} cases per trial"
        pool = pick(i, k) if 0 <= i <= len(done) else []
        if not pool:
            return "no such case"
        shown[str(i)] = n + 1
        r = pool[(7 * n + 3) % len(pool)]
        return show(cases[r["key"]], r if i else None)
    idle = 0
    for _ in range(8 * trials):
        last = msgs[-1]
        if last["role"] == "assistant" and last.get("tool_calls"):  # interrupted while these ran
            calls = last["tool_calls"]
        else:
            r = client.chat(msgs, tools=tools(bool(pairs)), tag=f"b4:{bench}:closing", max_tokens=16000)
            calls = r.tool_calls or []
            if not calls:
                msgs.append({"role": "assistant", "content": r.content or "(no text)"})
                idle += 1
                if left() <= 0 or idle > 4:
                    break
                msgs.append({"role": "user", "content": f"{left()} trials are left. Continue."})
                continue
            msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
            save()
        res = []
        for tc in calls:
            try:
                t = answer(tc["function"]["name"], json.loads(tc["function"].get("arguments") or "{}"))
            except (KeyError, ValueError, TypeError) as e:
                t = f"error: {type(e).__name__}: {str(e)[:300]}"
            res.append({"role": "tool", "tool_call_id": tc["id"], "content": t})
        msgs += res
        save()
    save(True)
    return done
