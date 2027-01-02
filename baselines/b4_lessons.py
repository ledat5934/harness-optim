"""B4 v10: lessons distilled from the training runs, run as one more bake-off finalist (B4_LESSONS, default 1).

Every other B4 candidate is one narrow mechanism, so B4 can never adopt what a person would write after reading
the runs: a few general rules on how solved runs differ from failed ones on the same kind of task. This step
writes them:

1. Evidence, training runs only. Pairs of saved runs of the SAME task where one roll solved it and another did not
   (the contrast isolates what the agent did differently), plus failed runs of tasks never solved. Each run is shown
   as it happened (the task statement, the model's words, the calls, the raw results); a failed run also shows the
   share of hidden checks it passed (the count only).
2. One model call writes at most N lessons in the principle form `when` (a situation observable during a run) ->
   `do` (an action), each with the number of pairs that support it.
3. Generalization gate, tier 1 (static, docs/idea_v2.md 3.1): the shared linter (no task id, no 6-word copy of a
   task statement, no long number), plus no capitalised name that task statements use mid-sentence (people,
   products, places) unless it is a tool name, and no quoted string taken from a task statement.
4. The kept lessons, strongest evidence first, are appended to the system prompt of the incumbent harness. That
   harness is a bake-off finalist like the others: run in full on the held-out tasks, kept only if its held-out
   mean beats the incumbent (and, with the guard, it solves no fewer runs). Held-out runs are never shown to the
   writer, so they judge the lessons fairly.
5. v11 (B4_LESSON_REFINE, default 1): when a lessons text wins the bake-off, the winning harness runs once on the
   training tasks and the writer revises the text from all training runs, the new ones marked as made with it
   (b4_comp.refine). The revision replaces the winner only if it does better on the held-out tasks.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
from collections import defaultdict
from pathlib import Path

from baselines import b4_branch as V
from baselines import b4_v8 as X
from baselines.proposer_io import extract_json

LESSONS = os.environ.get("B4_LESSONS", "1") == "1"
N_LESSONS = int(os.environ.get("B4_N_LESSONS", "8"))   # lessons kept, strongest evidence first
N_PAIRS = int(os.environ.get("B4_LESSON_PAIRS", "12"))  # solved/failed pairs shown to the writer
N_FAILS = int(os.environ.get("B4_LESSON_FAILS", "6"))   # failed runs of never-solved tasks shown
EX_STEPS = int(os.environ.get("B4_LESSON_STEPS", "14"))  # calls shown per run (its end)
MAX_CHARS = int(os.environ.get("B4_LESSON_CHARS", "140000"))  # evidence budget: never-solved runs go first, then pairs
TASK_CHARS = 700
ENV_MIN = int(os.environ.get("B4_LESSON_ENV_MIN", "4"))  # task statements a name must recur in to count as environment
WORKFLOWS = os.environ.get("B4_WORKFLOWS", "1") == "1"   # also distil reusable workflows from solved training runs
N_WORKFLOWS = int(os.environ.get("B4_N_WORKFLOWS", "10"))
N_SOLVED = int(os.environ.get("B4_WF_RUNS", "24"))       # solved runs shown (one per task)
WF_CHARS = int(os.environ.get("B4_WF_CHARS", "130000"))
ARGS_CHARS, OBS_CHARS = 300, 350  # per call shown
REFINE = os.environ.get("B4_LESSON_REFINE", "1") == "1"  # v11: one revision round when a lessons finalist wins
# the revision reads every solved training task, in batches that each fit WF_CHARS, then merges their workflows
REFINE_SOLVED = int(os.environ.get("B4_REFINE_WF_RUNS", "96"))
REFINE_BATCHES = int(os.environ.get("B4_REFINE_WF_BATCHES", "3"))
REFINE_WORKFLOWS = int(os.environ.get("B4_REFINE_WORKFLOWS", "16"))
MARK = " [with current instructions]"

REVISE = """## Instructions the agent already has
Runs marked{mark} were made with the text below in the agent's system prompt; the other runs were made
without it. Revise it: keep what the solved runs followed, correct what led runs astray, add what is missing, drop
what never helped. Answer with the full revised set, in the format above.

{current}

"""

PROMPT = """You are improving the standing instructions of an AI agent that solves a family of tasks by calling tools.
Below are runs of the SAME agent. Each pair shows two runs of the SAME task: one solved it, the other did not
(a hidden grader decided). After the pairs come failed runs of tasks the agent never solved.

Read them as a person debugging the agent would. For each pair, find the first point where the two runs part ways
and what the solved run did there that the failed one did not: what it looked up or listed, which results it
checked, how it handled pages, limits, dates, errors or ambiguity, what it verified before finishing. Then find the
mistakes that recur across failed runs.

Write at most {n} lessons that would turn failed runs like these into solved ones on NEW tasks of this family.
Each lesson has:
- "when": the situation in which it applies, observable during a run (for example: at the start of a task, after
  a call returns a list, after an error, before {fin});
- "do": what to do then, imperative, at most 40 words;
- "evidence": how many of the runs below show it (a number).
Rules:
- General only. Never name a person, product, item, place, value, date or number from any task, and never quote a
  task. Tool names are allowed: {tools}.
- Prefer lessons that several runs support. Skip what every run already does, and skip advice that only says
  "be careful" without an action.

Answer ONLY with JSON: {{"lessons": [{{"when": "...", "do": "...", "evidence": 0}}]}}

{evidence}
"""


WF_PROMPT = """You are building a memory of reusable workflows for an AI agent that solves a family of tasks by calling
tools. Below are runs of the agent that SOLVED their task (a hidden grader checked each one), one run per task.

From them, write at most {n} workflows the agent can reuse on NEW tasks of this family. A workflow has:
- "when": the kind of task it serves, described generally (what is asked, which part of the environment it uses);
- "steps": 3 to 8 short steps in order: which tools, interfaces or functions the solved runs called and how
  (arguments by role, e.g. <the item's id>, <page number>), how they made sure they had every relevant record,
  and how they checked the result before {fin};
- "evidence": how many of the runs below follow it (a number).
Rules:
- Never copy a value from a task: no person, item, date, amount or text from a task statement; write placeholders
  such as <name>, <date>, <amount>. Names of the tools, applications and functions the environment provides are
  allowed.
- Merge runs that follow the same procedure into one workflow; prefer workflows several runs follow.

Answer ONLY with JSON: {{"workflows": [{{"when": "...", "steps": ["..."], "evidence": 0}}]}}

{evidence}
"""


WF_MERGE = """Below are workflows for an AI agent, written from several batches of solved runs of the same family of
tasks. Merge the ones that describe the same procedure (add up their evidence), and keep at most {n}, those with the
most evidence first. Keep every rule they follow: no value from a task, placeholders for arguments.

Answer ONLY with JSON in the same format: {{"workflows": [{{"when": "...", "steps": ["..."], "evidence": 0}}]}}

{workflows}
"""


def _instruction(path: str) -> str:
    for e in V.load_events(path):
        if e.get("type") == "task":
            return str(e.get("instruction") or "")
    return ""


def pairs(recs: list[dict], rng: random.Random, n_pairs: int = N_PAIRS, n_fails: int = N_FAILS):
    """(solved, failed) runs of the same task, and failed runs of tasks with no solved run. Only runs with their
    trajectory file. Ties broken by `rng`."""
    by = defaultdict(list)
    for x in recs:
        if x.get("trajectory_path") and Path(x["trajectory_path"]).exists() and not x.get("error"):
            by[x["task_id"]].append(x)
    pr, fl = [], []
    for t in sorted(by):
        ok = [x for x in by[t] if x.get("success")]
        bad = [x for x in by[t] if not x.get("success")]
        if ok and bad:
            pr.append((rng.choice(ok), rng.choice(bad)))
        elif bad:
            fl.append(rng.choice(bad))
    rng.shuffle(pr)
    rng.shuffle(fl)
    return pr[:n_pairs], fl[:n_fails]


def evidence(pr: list[tuple], fl: list[dict], excerpt, max_chars: int = MAX_CHARS, marked=frozenset()) -> str:
    def failed(x):
        return f"FAILED run (passed {X.score_rec(x):.0%} of the hidden checks)" + (MARK if _key(x) in marked else "")

    def ex(x):
        return excerpt(x["trajectory_path"], last=EX_STEPS, args_chars=ARGS_CHARS, obs_chars=OBS_CHARS)
    ps = [f"Task: {_instruction(s['trajectory_path'])[:TASK_CHARS]}\n-- SOLVED run{MARK if _key(s) in marked else ''}:"
          f"\n{ex(s)}\n-- {failed(f)}:\n{ex(f)}" for s, f in pr]
    fs = [f"Task: {_instruction(f['trajectory_path'])[:TASK_CHARS]}\n-- {failed(f)}:\n{ex(f)}" for f in fl]
    while fs and sum(map(len, ps + fs)) > max_chars:  # over budget: drop never-solved runs, then pairs
        fs.pop()
    while len(ps) > 1 and sum(map(len, ps)) > max_chars:
        ps.pop()
    return "\n\n".join([f"### Pair {i}\n{t}" for i, t in enumerate(ps, 1)]
                       + [f"### Never-solved task {i}\n{t}" for i, t in enumerate(fs, 1)])


def solved(recs: list[dict], rng: random.Random, n: int = N_SOLVED) -> list[dict]:
    """One solved run per task (with its trajectory file), tasks in random order."""
    by = defaultdict(list)
    for x in recs:
        if x.get("success") and x.get("trajectory_path") and Path(x["trajectory_path"]).exists() and not x.get("error"):
            by[x["task_id"]].append(x)
    out = [rng.choice(by[t]) for t in sorted(by)]
    rng.shuffle(out)
    return out[:n]


def _key(x: dict) -> str:
    return str(x.get("trajectory_path") or "")


def wf_batches(runs: list[dict], excerpt, max_chars: int = WF_CHARS, n: int = 1, marked=frozenset()) -> list[str]:
    """At most `n` evidence blocks, each within `max_chars`, covering the runs in order (what does not fit is left
    out)."""
    parts = [_wf_part(x, excerpt, marked) for x in runs]
    out, cur = [], []
    for t in parts:
        if cur and sum(map(len, cur + [t])) > max_chars:
            out.append(cur)
            cur = []
            if len(out) == n:
                break
        cur.append(t)
    if cur and len(out) < n:
        out.append(cur)
    return ["\n\n".join(f"### Solved run {i}\n{t}" for i, t in enumerate(b, 1)) for b in out]


def _wf_part(x: dict, excerpt, marked=frozenset()) -> str:
    return (f"Task: {_instruction(x['trajectory_path'])[:TASK_CHARS]}\n-- SOLVED run{MARK if _key(x) in marked else ''}:\n"
            f"{excerpt(x['trajectory_path'], last=2 * EX_STEPS, args_chars=2 * ARGS_CHARS, obs_chars=OBS_CHARS // 2)}")


def wf_evidence(runs: list[dict], excerpt, max_chars: int = WF_CHARS, marked=frozenset()) -> str:
    parts = [_wf_part(x, excerpt, marked) for x in runs]
    while len(parts) > 1 and sum(map(len, parts)) > max_chars:
        parts.pop()
    return "\n\n".join(f"### Solved run {i}\n{t}" for i, t in enumerate(parts, 1))


def wf_gate(wfs: list, linter, instructions: list[str], tools: set, keep: int = 0) -> tuple[list[dict], list[dict]]:
    """The lesson gate applied to a workflow's situation and steps together."""
    items, back = [], []
    for w in wfs if isinstance(wfs, list) else []:
        if not isinstance(w, dict):
            continue
        steps = [str(x).strip() for x in (w.get("steps") or []) if str(x).strip()][:8]
        items.append({"when": str(w.get("when") or ""), "do": " ".join(steps) if steps else "",
                      "evidence": w.get("evidence")})
        back.append(steps)
    kept, dropped = gate(items, linter, instructions, tools, max_do=1600, keep=keep or N_WORKFLOWS)
    by_do = {" ".join(st): st for st in back}
    return [{"when": k["when"], "steps": by_do.get(k["do"], [k["do"]]), "evidence": k["evidence"]} for k in kept], dropped


def render_wf(kept: list[dict]) -> str:
    if not kept:
        return ""
    out = ["Workflows that solved tasks like this one before. Adapt them: every task has its own values, and a "
           "workflow only helps when its situation matches:"]
    for i, w in enumerate(kept, 1):
        out.append(f"{i}. {w['when'][0].upper() + w['when'][1:]}:")
        out += [f"   - {st}" for st in w["steps"]]
    return "\n".join(out)


def entity_words(instructions: list[str], min_tasks: int | None = None) -> set[str]:
    """Capitalised words that task statements use mid-sentence (after a lower-case word): names of people,
    products, places. A lesson must not carry them, unless the word recurs across many different task statements
    (at least `min_tasks`, default max(ENV_MIN, 5% of them)): then it names part of the environment every task
    shares (an application, a service), not an entity of one task. A word that at least as many statements write
    in lower case is an ordinary word ("Call" in a title), not a name."""
    texts = sorted(set(instructions))
    min_tasks = min_tasks or max(ENV_MIN, math.ceil(0.05 * len(texts)))
    seen: dict[str, int] = defaultdict(int)
    common: dict[str, int] = defaultdict(int)  # task statements that use the word in lower case
    for ins in texts:
        found = set()
        for m in re.finditer(r"\b[a-z][a-z,]*\s+((?:[A-Z][\w'-]*\s*)+)", ins):  # a run of capitalised words
            found.update(w.strip("'-") for w in m.group(1).split() if len(w.strip("'-")) > 1)
        for w in found:
            seen[w] += 1
        for w in set(re.findall(r"\b[a-z][\w'-]+", ins)):
            common[w] += 1
    # a word many statements also write in lower case is an ordinary word capitalised in a title, not a name
    return {w for w, n in seen.items() if n < min_tasks and common.get(w.lower(), 0) < min_tasks}


def gate(lessons: list, linter, instructions: list[str], tools: set, max_do: int = 400,
         keep: int | None = None) -> tuple[list[dict], list[dict]]:
    ents = entity_words(instructions) - set(tools)
    low = [i.lower() for i in instructions]
    kept, dropped = [], []
    for item in lessons if isinstance(lessons, list) else []:
        if not isinstance(item, dict):
            continue
        when = re.sub(r"^\s*when\s+", "", str(item.get("when") or "").strip(), flags=re.I).rstrip(":, ")
        do = str(item.get("do") or "").strip()
        try:
            ev = int(item.get("evidence") or 0)
        except (TypeError, ValueError):
            ev = 0
        les = {"when": when, "do": do, "evidence": ev}
        why = None
        if not when or not do:
            why = "empty"
        elif len(do) > max_do or len(when) > 200:
            why = "too long"
        else:
            why = linter.check({"text": do, "precondition": when})
        if not why:
            hit = sorted(w for w in re.findall(r"\b[A-Z][\w'-]+", f"{when} {do}") if w in ents)
            if hit:
                why = f"names an entity from a task statement: {hit[0]}"
        if not why:  # a path is an entity too unless many task statements share it
            for pth in re.findall(r"(?<![\w/])(?:~/|/)[\w.-]+(?:/[\w.-]+)*", f"{when} {do}"):
                if sum(pth.lower() in s for s in set(low)) < max(ENV_MIN, math.ceil(0.05 * len(set(low)))) and \
                        any(pth.lower() in s for s in low):
                    why = f"names a path from a task statement: {pth}"
                    break
        if not why:
            for q in re.findall(r"['\"]([^'\"]{4,})['\"]", f"{when} {do}"):
                if q not in tools and any(q.lower() in s for s in low):
                    why = f"quotes a task statement: {q!r}"
                    break
        (dropped if why else kept).append({**les, **({"why": why} if why else {})})
    kept.sort(key=lambda x: -x["evidence"])
    return kept[:keep or N_LESSONS], dropped


_LEAD = re.compile(r"^(before|after|at|while|once|whenever|if|on|during|as soon as|upon)\b", re.I)


def render(kept: list[dict]) -> str:
    if not kept:
        return ""

    def head(w):  # "After an error" stays as it is; a bare situation gets "When"
        return w[0].upper() + w[1:] if _LEAD.match(w) else f"When {w}"
    return ("Lessons from earlier runs of tasks like this one. They are general rules; apply each one when its "
            "situation arises:\n" + "\n".join(f"- {head(x['when'])}: {x['do']}" for x in kept))


def _ask(client, prompt: str, tag: str, key: str, max_tokens: int) -> list:
    """The `key` list of the model's JSON answer (two tries); [] when there is none."""
    for _ in range(2):
        resp = client.chat([{"role": "user", "content": prompt}], tag=tag, max_tokens=max_tokens,
                           fallback_no_reasoning=True)
        d = extract_json(resp.content or "", key=key)
        if isinstance(d, dict) and isinstance(d.get(key), list) and d[key]:
            return d[key]
    return []


def distill(client, bench: str, recs: list[dict], fin, tools: set, linter, instructions: list[str], excerpt,
            ws: Path, seed: int = 0, current: str = "", marked=frozenset(), n_solved: int = N_SOLVED,
            wf_batches_n: int = 1, n_workflows: int = N_WORKFLOWS) -> dict:
    """Lessons from the training runs `recs` (never held-out runs). Returns {"text", "lessons", "dropped", ...};
    "text" is empty when there is too little contrast or nothing passes the gate. With `current` (v11), the writer
    revises that text instead of starting afresh; runs whose trajectory path is in `marked` were made with it."""
    ws.mkdir(parents=True, exist_ok=True)
    rev = REVISE.format(mark=MARK, current=current) if current else ""
    pr, fl = pairs(recs, random.Random(seed))
    res = {"pairs": len(pr), "fails": len(fl), "text": "", "lessons": [], "dropped": []}
    if len(pr) + len(fl) < 3:
        res["skipped"] = "too few contrasting training runs"
        return res
    prompt = PROMPT.format(n=N_LESSONS, fin=f"calling the finish tool `{fin}`" if fin else "finishing the task", tools=", ".join(sorted(tools)) or "(none)",
                           evidence=rev + evidence(pr, fl, excerpt, marked=marked))
    (ws / "lessons_prompt.txt").write_text(prompt, encoding="utf-8")
    d = {}
    for _ in range(2):
        resp = client.chat([{"role": "user", "content": prompt}], tag=f"b4:{bench}:lessons", max_tokens=4000,
                           fallback_no_reasoning=True)
        d = extract_json(resp.content or "", key="lessons")
        if isinstance(d, dict) and isinstance(d.get("lessons"), list) and d["lessons"]:
            break
    kept, dropped = gate((d or {}).get("lessons") if isinstance(d, dict) else [], linter, instructions, tools)
    res.update(lessons=kept, dropped=dropped, text=render(kept), text_rules=render(kept))
    if WORKFLOWS:
        runs = solved(recs, random.Random(seed), n=n_solved)
        res["solved_runs"] = len(runs)
        if len(runs) >= 3:
            fin_s = f"calling the finish tool `{fin}`" if fin else "finishing the task"
            evs = [wf_evidence(runs, excerpt, marked=marked)] if wf_batches_n <= 1 else \
                wf_batches(runs, excerpt, max_chars=WF_CHARS, n=wf_batches_n, marked=marked)
            raw: list = []
            for i, ev in enumerate(evs):
                wp = WF_PROMPT.format(n=n_workflows, fin=fin_s, evidence=rev + ev)
                (ws / f"workflows_prompt{i or ''}.txt").write_text(wp, encoding="utf-8")
                raw += _ask(client, wp, f"b4:{bench}:workflows", "workflows", 6000)
            if len(evs) > 1 and raw:  # one list from the batches: merge the same procedures
                mp = WF_MERGE.format(n=n_workflows, workflows=json.dumps(raw, indent=1))
                (ws / "workflows_merge_prompt.txt").write_text(mp, encoding="utf-8")
                raw = _ask(client, mp, f"b4:{bench}:workflows_merge", "workflows", 8000) or raw
            res["wf_batches"] = len(evs)
            wk, wd = wf_gate(raw, linter, instructions, tools, keep=n_workflows)
            res.update(workflows=wk, wf_dropped=wd)
            res["text"] = "\n\n".join(t for t in (res["text"], render_wf(wk)) if t)
    (ws / "lessons.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res
