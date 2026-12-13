"""B4 I-34 TUTOR: interventions proven on training runs before any mechanism is written (B4_TUTOR, default off).

Every B4 design today goes from a description of failures (a signature, a state MCV located) straight to code, and
only the code is ever tested. On a benchmark where most failures repeat on every roll (TB2: 21 of 38 training tasks
never solved by H0 in 2 rolls) the designer never sees what WOULD have worked at the located state: there is no
solved run of those tasks to contrast with.

TUTOR first asks whether any intervention at all can flip such a run, and which:
1. Source runs: failed H0 training runs of tasks the incumbent never solved (proposer side only under B4_HOLDOUT),
   the one with the highest graded score per task first.
2. A tutor model reads the whole failed run, numbered by agent model call, and the share of hidden checks it passed
   (the count only). It picks the call before which ONE extra message would most likely have made the run succeed,
   and writes that message. The message may be specific to its task: it is a hint tried on a training run, never a
   harness text.
3. Proof: the run is forked at that call twice with the incumbent harness (b4_diff.run_diff with `fork_at`): once
   with the message in the agent's context from that call on (`inject`), once without (a plain resample from the
   same state, the control). A hint is VALIDATED when its fork solves the task and the control does not, or (graded)
   passes more of the hidden checks.
4. Use (next step, after the pilot): validated (state, message) pairs are the evidence a designer abstracts into a
   principle `when` (a condition on the trajectory) -> reaction, built and judged like every other design. Hints
   that fail tell the pipeline where no single message helps (no design budget there).

Nothing here enters a harness: the hint lives only in forks of training runs. Held-out (val, decision) runs are
never read. No task id or text is written by this module into any prompt other than the tutor's own, which reads one
training run.
"""
from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path

from baselines import b4_branch as V
from baselines import b4_v8 as X
from baselines.proposer_io import extract_json

TUTOR = os.environ.get("B4_TUTOR", "0") == "1"
N_TASKS = int(os.environ.get("B4_TUTOR_TASKS", "10"))     # never-solved training tasks tried
MSG_CHARS = int(os.environ.get("B4_TUTOR_CHARS", "600"))  # the hint's length cap
ARGS_CHARS, OBS_CHARS, SAID_CHARS = 300, 500, 300
RUN_CHARS = int(os.environ.get("B4_TUTOR_RUN_CHARS", "60000"))  # the run as shown to the tutor

PROMPT = """You are looking at a finished run of an AI agent on a training task. A hidden grader marked the run
FAILED; it passed {share} of the grader's hidden checks (only this share is known, not the checks).

Every model call of the agent is numbered [#i]. Under each: what the model said, then the calls it made, each with
its raw result.

The agent will be restarted from the state it was in just before one model call #i of your choice, with ONE extra
message from you added to its context at that point (it stays there for the rest of the run). Everything from call
#i on is generated anew. Choose the call and write the message that would most likely make the run succeed. You
know how this run went after that point; the agent does not. The message may be specific to this task.

## Task
{task}

## The failed run ({n} model calls)
{run}

Reply with JSON only:
{{"call": <i, from 0 to {last}>, "message": "<at most {chars} characters>", "why": "<one sentence>"}}"""


def agent_calls(events: list[dict]) -> list[dict]:
    """The agent's model calls as DiffLLM counts them (b4_diff.DiffLLM.saved), each with the steps it led to."""
    out: list[dict] = []
    for e in events:
        if e.get("type") == "llm" and "check" not in e:
            out.append({"said": str(e.get("content") or "").strip(), "steps": []})
        elif e.get("type") == "step" and out:
            out[-1]["steps"].append(e)
    return out


def _cut(t: str, n: int) -> str:
    return t if len(t) <= n else t[: n // 2] + f" ...[{len(t) - n} chars]... " + t[-(n // 2):]


def render(calls: list[dict], max_chars: int = RUN_CHARS) -> str:
    """The run numbered by agent call. Over budget, the middle calls lose their results first, then are summarised
    as omitted (the start and the end of a run stay whole)."""
    def one(i, c, obs):
        lines = [f"[#{i}] model: {_cut(c['said'], SAID_CHARS)}" if c["said"] else f"[#{i}] model: (no text)"]
        for s in c["steps"]:
            args = json.dumps(s.get("args"), ensure_ascii=False, default=str)
            lines.append(f"    {s.get('tool')}({_cut(args, ARGS_CHARS)})"
                         + (f"\n      -> {_cut(str(s.get('observation') or ''), obs)}" if obs else ""))
        if not c["steps"]:
            lines.append("    (no call executed)")
        return "\n".join(lines)
    full = [one(i, c, OBS_CHARS) for i, c in enumerate(calls)]
    if sum(map(len, full)) <= max_chars:
        return "\n".join(full)
    keep = 8  # calls kept whole at each end
    mid = [one(i, c, 120) for i, c in enumerate(calls)]
    parts = full[:keep] + mid[keep:-keep] + full[-keep:] if len(calls) > 2 * keep else full
    while sum(map(len, parts)) > max_chars and len(parts) > 2 * keep + 1:
        j = len(parts) // 2
        del parts[j]
    if len(parts) < len(full):
        parts.insert(len(parts) // 2, f"... ({len(full) - len(parts)} middle calls omitted) ...")
    return "\n".join(parts)


def _instruction(events: list[dict]) -> str:
    for e in events:
        if e.get("type") == "task":
            return str(e.get("instruction") or "")
    return ""


def choose(recs: list[dict], n: int = N_TASKS) -> list[dict]:
    """One failed run per training task that no run solved: the one with the highest graded score, tasks closest to
    success first (ties: task order as given). Runs without a trajectory file or with an error are skipped."""
    by = defaultdict(list)
    for x in recs:
        if x.get("trajectory_path") and Path(x["trajectory_path"]).exists() and not x.get("error"):
            by[x["task_id"]].append(x)
    pick = []
    for t, xs in by.items():
        if any(x.get("success") for x in xs):
            continue
        pick.append(max(xs, key=lambda x: X.score_rec(x)))
    pick.sort(key=lambda x: -X.score_rec(x))
    return pick[:n]


def prompt(src: dict, max_chars: int = RUN_CHARS) -> tuple[str, int]:
    ev = V.load_events(src["trajectory_path"])
    calls = agent_calls(ev)
    return PROMPT.format(share=f"{X.score_rec(src):.0%}", task=_instruction(ev)[:3000], n=len(calls),
                         run=render(calls, max_chars), last=max(0, len(calls) - 1), chars=MSG_CHARS), len(calls)


def parse(text: str, n_calls: int) -> dict | None:
    """{"call", "message", "why"} or None: the call must exist and the message must be non-empty (cut to the cap)."""
    try:
        d = extract_json(text, key="message")
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    try:
        call = int(d.get("call"))
    except Exception:
        return None
    msg = str(d.get("message") or "").strip()
    if not msg or not 0 <= call < n_calls:
        return None
    return {"call": call, "message": msg[:MSG_CHARS], "why": str(d.get("why") or "")[:300]}


def ask(client, src: dict, tries: int = 2) -> dict | None:
    p, n = prompt(src)
    for _ in range(tries):
        r = client.chat([{"role": "user", "content": p}], tag="b4_tutor", max_tokens=6000, fallback_no_reasoning=True)
        got = parse(getattr(r, "content", "") or "", n)
        if got is not None:
            return {**got, "n_calls": n}
    return None


def forks(src: dict, hint: dict) -> tuple[dict, dict]:
    """(hinted, control) sources for b4_diff.run_diff: the same state, with and without the message."""
    base = {**src, "fork_at": hint["call"]}
    return {**base, "inject": hint["message"]}, base


def verdict(h: dict, c: dict) -> dict:
    """Paired outcome of the hinted fork `h` against its control `c` (records of run_diff)."""
    hs, cs = X.score_rec(h), X.score_rec(c)
    return {"hint_ok": bool(h.get("success")), "ctrl_ok": bool(c.get("success")), "hint_score": round(hs, 3),
            "ctrl_score": round(cs, 3), "validated": bool(h.get("success")) and not c.get("success"),
            "better": hs > cs, "worse": hs < cs, "forked": bool(h.get("branched")) and bool(c.get("branched"))}


def summary(vs: list[dict]) -> dict:
    ok = [v for v in vs if v["forked"]]
    return {"pairs": len(ok), "unforked": len(vs) - len(ok), "hint_solved": sum(v["hint_ok"] for v in ok),
            "ctrl_solved": sum(v["ctrl_ok"] for v in ok), "validated": sum(v["validated"] for v in ok),
            "better": sum(v["better"] for v in ok), "worse": sum(v["worse"] for v in ok),
            "hint_mean": round(sum(v["hint_score"] for v in ok) / max(1, len(ok)), 3),
            "ctrl_mean": round(sum(v["ctrl_score"] for v in ok) / max(1, len(ok)), 3)}


# ---------------------------------------------------------------- stage 2: what in a proven hint carries over
# A proven hint mixes two things: what only this task's run could know (a path, an offset, a name) and a way of
# working that any run could be told. Only the second can become a harness mechanism. Stage 2 rewrites the hint
# without anything specific to its task (the lessons gate: no task id or copied task text, no task entity, path or
# long number) and tries it at the SAME state: a third fork. A generic hint that still flips the run is the evidence
# a design needs (and it has the lessons' form: `when` a situation observable in any run -> `do`).
GENERALIZE = """A message was added to the context of an AI agent at one point of a failed run of a training task,
and from there the agent solved the task (without the message it did not). The message may name things that only
this task has. Rewrite it so that it would make sense at the same point of a run of ANY task of this kind: keep what
it tells the agent to do, drop everything specific to this task (names, paths, numbers, file contents, the answer).

## Task
{task}

## The run up to that point (the last calls)
{run}

## The message
{message}

Reply with JSON only:
{{"when": "<the situation at that point, observable in any run>", "do": "<the message without task specifics>"}}"""


def gen_prompt(src: dict, hint: dict, last: int = 8) -> str:
    calls = agent_calls(V.load_events(src["trajectory_path"]))
    upto = calls[:hint["call"]]
    run = render(upto[-last:]) if upto else "(the run had not started: the message came before the first call)"
    return GENERALIZE.format(task=_instruction(V.load_events(src["trajectory_path"]))[:3000], run=run,
                             message=hint["message"])


def message_of(lesson: dict) -> str:
    """The generic hint as the agent reads it (the lessons' wording: 'When <when>: <do>')."""
    return f"When {lesson['when']}: {lesson['do']}"


def generalize(client, src: dict, hint: dict, gate, tries: int = 2) -> dict:
    """{"when", "do", "message"} of the hint without task specifics, or {"dropped": why}. `gate(lessons)` is the
    lessons gate (b4_lessons.gate with the run's linter): (kept, dropped)."""
    p = gen_prompt(src, hint)
    why = "no usable reply"
    for _ in range(tries):
        r = client.chat([{"role": "user", "content": p}], tag="b4_tutor_gen", max_tokens=4000,
                        fallback_no_reasoning=True)
        try:
            d = extract_json(getattr(r, "content", "") or "", key="do")
        except Exception:
            d = None
        if not isinstance(d, dict):
            continue
        kept, dropped = gate([{"when": d.get("when"), "do": d.get("do"), "evidence": 1}])
        if kept:
            les = {"when": kept[0]["when"], "do": kept[0]["do"]}
            return {**les, "message": message_of(les)}
        why = (dropped[0].get("why") if dropped else None) or "empty"
    return {"dropped": why}
