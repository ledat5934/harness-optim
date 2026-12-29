"""I-77 ANSWER LAB: an agent that writes the last part of a run, the step from what was read to the final answer.

Loss accounting on stored training runs separates two losses: the reference answer never appeared in a tool result (nothing after the search
can repair that), or it appeared and the run still failed. I-76 opens a laboratory for the first loss, this module for the second. The agent writes

    def answer(question, results, draft, chat, chat_many) -> str

which receives the final answer the agent loop hands in and returns the one that is submitted. It acts after the last tool call, so
running it on a stored run gives what a complete run of the harness with it would give (up to sampling of its own model calls), and a harness
with it is compared with the harness without it on the very same runs. The delivered harness is the host harness plus `answer_stage.py`.

The prompt says where the part acts, how to investigate and how it is measured. It names no mechanism and no result of ours.
"""
from __future__ import annotations

import json
import re
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from baselines import b4_tool as T
from benchmarks.common import StepResult, tool_arg

FILE = "answer_stage.py"
CALLS = 20            # model calls of the part per run
KINDS = ("lost", "kept", "dark")
SIGNATURE = r"^def answer\("


class CallCap(RuntimeError):
    pass


def check(src: str, imports, lint=lambda s: None) -> str:
    return T.safe(src, imports) or lint(src) or ("" if re.search(SIGNATURE, src, re.M) else "the module does not define `answer`")


def apply(src: str, question: str, results: list[dict], draft: str, chat, tag=None, log=None, in_order=False) -> tuple[str, dict]:
    """(the answer to submit, statistics). `chat(messages, **k)` is the client's; a part that raises or returns nothing leaves the draft."""
    n, fault = {"calls": 0, "tokens": 0}, []

    def one(messages, temperature=None, max_tokens=None):
        if n["calls"] >= CALLS:
            raise CallCap(f"more than {CALLS} model calls")
        n["calls"] += 1
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        try:
            r = chat(messages, tag=tag, temperature=temperature, max_tokens=max_tokens)
        except Exception as e:
            fault.append(e)
            raise
        n["tokens"] += r.prompt_tokens + r.completion_tokens
        if log is not None:
            log(messages, r)
        return types.SimpleNamespace(content=r.content or "")

    def many(batch, temperature=None, max_tokens=None):
        if in_order:
            return [one(m, temperature, max_tokens) for m in batch]
        with ThreadPoolExecutor(8) as ex:
            return list(ex.map(lambda m: one(m, temperature, max_tokens), list(batch)))
    ns: dict = {}
    try:
        exec(compile(src, "answer", "exec"), ns)
        out = ns["answer"](question, [dict(r) for r in results], draft, one, many)
        out = str(out or "").strip()
        got = (out or draft), {**n, **({} if out else {"error": "returned nothing"})}
    except Exception as e:
        got = draft, {**n, "error": f"{type(e).__name__}: {e}"[:300]}
    for e in fault:  # a fault of the gateway is not a result of the part, also when the part itself caught it
        if type(e).__name__ in ("LLMError", "BudgetExceeded"):
            raise e
    return got


# ---------------------------------------------------------------- stored runs
def own(r: dict, t: dict) -> bool:
    """A later run with the same tag overwrites the file: then row and file belong to different runs."""
    return all(t.get(k, r.get(k)) == r.get(k) for k in ("tokens", "success"))


def case(r: dict, finish: str) -> dict | None:
    """What the part would have received in a stored run, or None if the run handed in no answer."""
    q, res, draft, t = "", [], None, json.loads(Path(r["trajectory_path"]).read_text())
    if not own(r, t):
        raise ValueError(f"the trajectory file of {r.get('run_tag')} was written by another run than this row")
    for e in t["events"]:
        if e["type"] == "task":
            q = str(e.get("instruction") or "")
        elif e["type"] == "step" and e.get("tool") == finish:
            draft = str(tool_arg(e.get("args") or {}, "answer", "final_answer", "exact_answer") or "")
        elif e["type"] == "step":
            res.append({"tool": e["tool"], "args": e.get("args") or {}, "text": str(e.get("observation") or "")})
    return None if not draft else {"task": r["task_id"], "path": r["trajectory_path"], "question": q, "results": res, "draft": draft, "ok": bool(r["success"])}


def kind(c: dict, reference: str) -> str:
    from baselines.b4_milestone import norm
    ref = norm(reference)
    c["at"] = next((i for i, x in enumerate(c["results"], 1) if ref and ref in norm(x["text"])), 0)
    return "kept" if c["ok"] else "lost" if c["at"] else "dark"


def estimate(rows: list[dict], weight: dict) -> dict:
    """rows: {"kind", "task", "ok"}: share solved per kind (mean over tasks would weigh few runs too much), and the share of all stored runs
    that would be solved: `weight` is the share of each kind among them."""
    s = {}
    for k in KINDS:
        v = [r["ok"] for r in rows if r["kind"] == k]
        s[k] = sum(v) / len(v) if v else (1.0 if k == "kept" else 0.0)
    n = max(1, len(rows))
    err = [r["error"] for r in rows if r.get("error")]
    return {**{k: round(v, 4) for k, v in s.items()}, "solved": round(sum(weight[k] * s[k] for k in KINDS), 4), "before": round(weight["kept"], 4),
            "runs": len(rows), "n": {k: sum(r["kind"] == k for r in rows) for k in KINDS}, "errors": round(len(err) / n, 3),
            "error": err[0] if err else "", "calls": round(sum(r["calls"] for r in rows) / n, 1), "tokens": int(sum(r["tokens"] for r in rows) / n)}


def line(s: dict) -> str:
    return (f"of {s['n']['lost']} runs that had the reference answer in a result and failed, {s['lost']:.0%} are now right; of {s['n']['kept']} runs that "
            f"were right, {s['kept']:.0%} still are; of {s['n']['dark']} runs that never had it, {s['dark']:.0%} are right. For all stored runs "
            f"this means {s['solved']:.1%} solved, before {s['before']:.1%}. {s['calls']} model calls per run; {s['errors']:.0%} of runs raised "
            "or returned nothing (the draft was submitted)")


# ---------------------------------------------------------------- a harness that owns the part
class AnswerEnv:
    """The environment with the final answer passed through the harness's own last part."""

    def __init__(self, env, src, task, llm, rec):
        self.env, self.src, self.task, self.llm, self.rec, self.results, self.n = env, src, task, llm, rec, [], {}

    def step(self, tool, args):
        if tool != self.task.finish_tool:
            r = self.env.step(tool, args)
            self.results.append({"tool": tool, "args": dict(args or {}), "text": r.observation})
            return r
        draft = tool_arg(args, "answer", "final_answer", "exact_answer")
        if not draft:
            return self.env.step(tool, args)
        log = None if self.rec is None else lambda m, r: self.rec.llm(r, step=getattr(self.rec, "steps", 0), check="answer_stage")
        text, n = apply(self.src, self.task.instruction, self.results, str(draft), self.llm.chat, f"h:{self.task.benchmark}:check", log,
                        in_order=getattr(self.llm, "live", None) is False)   # a replay serves the saved answers in their order
        self.n = {"answer_calls": n["calls"], "answer_tokens": n["tokens"], "answer_errors": int("error" in n), "answer_changed": int(text != str(draft))}
        if self.rec is not None:
            self.rec.note("answer_stage", draft=str(draft), answer=text, **n)
        return self.env.step(tool, {"answer": text})


def attach(root, task, env, llm, rec):
    f = Path(root) / FILE
    return AnswerEnv(env, f.read_text(encoding="utf-8"), task, llm, rec) if f.exists() else env


def root_of(src: str, dest: Path, parent: Path) -> Path:
    from baselines import common as C
    f = dest / FILE
    if not (f.exists() and f.read_text(encoding="utf-8") == src):
        C.new_candidate(dest, parent, {"method": "answer"})
        f.write_text(src, encoding="utf-8")
    return dest


# ---------------------------------------------------------------- the agent
PROMPT = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. The agent works on a question by calling
tools and then hands in a final answer. You write the last part of its runs: the step from what the run has read to the answer that is submitted.
Everything before it stays as it is.

## The agent
Its tools:
{tools}
The tool that takes the final answer: {finish}

## Where stored training runs lose
{losses}

## What you write
A Python module with
```python
def answer(question, results, draft, chat, chat_many):
    ...
    return text   # the final answer that is submitted
```
- `question`: the task as the agent got it. `results`: the tool calls of the run in order, a list of {{"tool": name, "args": dict, "text": the complete
  result}} (the agent itself could read at most {read} characters of each). `draft`: the final answer the agent wrote.
- `chat(messages, temperature=None, max_tokens=None)` calls the fixed model with a string or a list of chat messages and returns an object with
  `.content`. `chat_many(batch, temperature=None, max_tokens=None)` does several such calls at the same time and returns the list of their
  results. At most {calls} model calls per run. A reply is cut at `max_tokens` (default 2048). The model reads at most about 250000 tokens at once.
- No further tool calls are possible at this point.
- If the part raises or returns nothing, the draft is submitted.

## Rules
- It must work for any question this agent may get: no question content, no names of benchmarks, no facts about particular questions. It never
  learns whether it was right. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access.

## Your laboratory
- `run_trial(name, idea, code)`: applies the part to stored runs of {n_fit} training questions and judges what it submits: runs that had the
  reference answer in a tool result and failed, runs that were right, and runs that never had it. You learn the share that is right in each group
  and what this means for all stored runs, in which the groups have their natural size. {trials} trials. A module that raises on every one of
  its first runs is sent back and does not count.
- `show_case(trial, kind)`: one stored run and what the part made of it: the question, the results (shortened), the draft, the part's model calls and
  the answer submitted. `trial` 0 shows stored runs without any part. `kind`: "lost_failed" (the reference answer was in a result; still wrong),
  "lost_fixed", "kept_broken" (was right, is wrong now), "kept", "dark". At most {shows} per trial.
The only goal is the share of all runs that are right on other questions than these. Tokens and model calls cost nothing within the limit.
Differences of a few points between trials are noise; use what the cases show.
{extra}Use all {trials} trials, then answer in plain text what you learned."""
SHOWS = 4


def tools():
    from baselines.b4_bigmove import _tool
    s = {"type": "string"}
    return [_tool("run_trial", "Apply the part to stored runs and measure it.", {"name": s, "idea": s, "code": s}, ["name", "idea", "code"]),
            _tool("show_case", "Show one stored run and what the part made of it.", {"trial": {"type": "integer"}, "kind": {
                "type": "string", "enum": ["lost_failed", "lost_fixed", "kept_broken", "kept", "dark"]}}, ["trial", "kind"])]


def show(c: dict, row: dict | None, chars=24000) -> str:
    cut = lambda t, n: t if len(t) <= n else t[:n // 2] + f" ...[{len(t) - n} characters left out]... " + t[-(n // 2):]
    per = max(400, (chars // 2) // max(1, len(c["results"])))
    t = [c["question"], ""]
    t += [f"[result {i}] {x['tool']} {json.dumps(x['args'], ensure_ascii=False)[:300]}\n{cut(x['text'], per)}" for i, x in enumerate(c["results"], 1)]
    t += ["", f"[draft] {cut(c['draft'], 1500)}", f"[the draft was {'right' if c['ok'] else 'wrong'}; the reference answer "
          + (f"is in result {c['at']}]" if c["at"] else "is in no result]")]
    if row:
        for i, (m, r) in enumerate(row.get("log") or [], 1):
            t.append(f"[model call {i}] {cut(m, 1500)}\n[reply {i}] {cut(r, 1500)}")
        t.append(f"[submitted] {cut(row['text'], 1500)}\n[{'right' if row['ok'] else 'wrong'}]" + (f" [{row['error']}]" if row.get("error") else ""))
    return "\n".join(t)[:chars + 6000]


def session(client, bench: str, ctx: dict, trials: int, run, cases: dict, check_it, log: Path) -> list[dict]:
    """run(code, i) -> rows (one per stored run: key, kind, ok, text, log, ...), stats. cases: {key: case}. Resumable from `log`."""
    msgs, done, shown = [{"role": "user", "content": PROMPT.format(**ctx, trials=trials, shows=SHOWS, calls=CALLS)}], [], {}
    if log.exists():
        old = json.loads(log.read_text(encoding="utf-8"))
        msgs, done, shown = old["msgs"], old["done"], old["shown"]
        if old["over"]:
            return done

    def save(over=False):
        tmp = log.with_suffix(".tmp")
        tmp.write_text(json.dumps({"msgs": msgs, "done": done, "shown": shown, "over": over}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.rename(log)

    def pick(i, k):
        rows = [{"key": key, "kind": c["kind"], "ok": c["ok"]} for key, c in cases.items()] if i == 0 else run(done[i - 1]["code"], i)[0]
        want = {"lost_failed": ("lost", False), "lost_fixed": ("lost", True), "kept_broken": ("kept", False), "kept": ("kept", True)}.get(k)
        return [r for r in rows if (r["kind"], bool(r["ok"])) == want or (want is None and r["kind"] == "dark")]
    idle = 0
    for _ in range(8 * trials):
        last = msgs[-1]
        if last["role"] == "assistant" and last.get("tool_calls"):  # interrupted while these ran
            calls = last["tool_calls"]
        else:
            r = client.chat(msgs, tools=tools(), tag=f"b4:{bench}:answer", max_tokens=16000)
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
                a = json.loads(tc["function"].get("arguments") or "{}")
                if tc["function"]["name"] == "run_trial":
                    code = re.sub(r"^```(?:python)?\n|\n```\s*$", "", str(a["code"]))
                    why = "no trials left" if len(done) >= trials else check_it(code)
                    if not why:
                        rows, s = run(code, len(done) + 1)
                        why = f"it raised or returned nothing on every one of its first {len(rows)} runs: {s['error']}" if s["errors"] == 1 else ""
                    if why:
                        t = f"not run (this does not count as a trial): {why}"
                    else:
                        done.append({"i": len(done) + 1, "name": str(a["name"]), "idea": str(a["idea"]), "code": code, "stats": s})
                        t = f"trial {len(done)}: {line(s)}" + (f"\nfirst error: {s['error']}" if s["error"] else "") + f"\n({trials - len(done)} trials left)"
                elif tc["function"]["name"] == "show_case":
                    i, k = int(a["trial"]), str(a["kind"])
                    pool, n = pick(i, k) if 0 <= i <= len(done) else [], shown.get(str(i), 0)
                    if n >= SHOWS:
                        t = f"at most {SHOWS} cases per trial"
                    elif not pool:
                        t = "no such case"
                    else:
                        shown[str(i)] = n + 1
                        r = pool[(7 * n + 3) % len(pool)]
                        t = show(cases[r["key"]], r if i else None)
                else:
                    t = "unknown tool"
            except (KeyError, ValueError, TypeError) as e:
                t = f"error: {type(e).__name__}: {str(e)[:300]}"
            res.append({"role": "tool", "tool_call_id": tc["id"], "content": t})
        msgs += res
        save()
    save(True)
    return done
