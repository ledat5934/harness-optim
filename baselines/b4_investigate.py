"""I-68 INVESTIGATOR: a proposer that searches the saved TRAINING runs with tools before it states a hypothesis.

The one-call proposer (b4_comp.propose) reads a fixed sample of the evidence. This one is an agent of the PIPELINE (it
never runs inside a harness): it looks up situations over every saved run it is given, reads the steps it chooses,
compares runs of one task, measures its precondition, and only then submits ONE hypothesis in the same form as
b4_comp.HYP plus the saved steps where the edit must act and where it must not. Everything after it (build, gates,
forks, validation) is unchanged. The prompt says how to investigate, never what a harness should do.

Runs are named R1..Rn: the model never sees task ids. It only ever sees the runs it is constructed with (I-68 gives it
one half of the training tasks; the other half scores the submission once, without feedback)."""
from __future__ import annotations

import json
import re
import signal

from baselines import b4_comp as P

MAX_CALLS = 8        # tool calls per investigation, submit not counted
MAX_SUBMITS = 3      # a rejected submission is answered with what was measured
OUT_CHARS = 6000     # longest tool answer
MAX_READ = 8         # steps per read

PROMPT = """You improve the scaffolding ("harness") around an AI agent by editing its COMPONENTS (Python code). The
agent model is fixed. You do not write advice for the model: adding instructions or reminders to prompts is not
allowed. An edit must change what information reaches the model or what the harness does with the model's output.

You are the INVESTIGATOR. You have the saved runs of the current harness on training tasks, named R1..R{n_runs}, and
tools to search and read them. Find out why runs fail BEFORE you propose anything. You have {max_calls} tool calls in all,
then you submit ONE candidate edit.

How to investigate:
1. Read what happened in the run you are given, then form a guess about the mechanism of the failure.
2. Try to prove the guess wrong: search all runs for the same situation, and count it in failed and in successful
   runs. A situation as common in successful runs does not explain failures. Drop a guess the counts do not support.
3. Read how the situation continues in a run that failed and in one that succeeded.
4. Measure the precondition you will submit, and pick steps you have seen where the edit must act and must not act.

## Editable components (slots)
- tool_policy: tools(task) -> tool schemas offered; parse(resp, task) -> actions; format_observation(action, result,
  task) -> the text of a tool result
- context_mgmt: build(system, task, history, memory_notes) -> the messages sent to the model at each step
- verifier: check(task, action, state, env_done) -> accept or refuse (with feedback) a final answer
- agent_loop: run(task, env, h, llm, rec) -> the whole think/act/observe loop
Kinds of edit:
{edit_types}

## Current harness (complete source)
{tree}

## Overview of the {n_runs} saved runs (success rate {succ})
Behaviour features, mean over successful runs vs failed runs:
{feat_table}
{facts}
{modes}

{when_block}
`behaviour` is ONE numeric expression computed on ONE run from these end-of-run features (and n('<tool name>') =
calls of that tool; tool names seen: {tools}):
{features}

Rules:
{rules}

## Already proposed in this search (propose something different)
{prior}

## Where to start
{start}"""

SUBMIT_FIELDS = {
    "name": "snake_case, at most 24 characters",
    "slot": "tool_policy | context_mgmt | verifier | agent_loop",
    "edit_type": "one of the kinds of edit, exactly as its name is written before the colon",
    "failure_mode": "the failure it targets",
    "hypothesis": "If the agent ... then it succeeds more often, because ... (cite what the runs showed)",
    "behaviour": "numeric expression over the end-of-run features",
    "direction": "up | down",
    "when": "step-level precondition expression",
    "mechanism": "precondition -> action, 2-4 sentences: exactly what the component does",
}


def _tool(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": req}}}


_S, _I = {"type": "string"}, {"type": "integer"}
_STEPS = {"type": "array", "items": {"type": "object", "properties": {"run": _S, "step": _I}, "required": ["run", "step"]}}
TOOLS = [
    _tool("find", "Evaluate a step-level precondition on every executed call of every saved run: in how many failed and "
          "successful runs it holds, and example steps of each.", {"when": _S}, ["when"]),
    _tool("grep", "Search all saved runs with a Python regular expression. `where`: args (the call), result (the raw "
          "tool result), text (what the model wrote). Counts failed and successful runs and shows matches.",
          {"pattern": _S, "where": {"type": "string", "enum": ["args", "result", "text"]}}, ["pattern", "where"]),
    _tool("read", f"Read steps first..last of one run as they happened (at most {MAX_READ}). Negative numbers count "
          "from the end: -1 is the last step.", {"run": _S, "first": _I, "last": _I}, ["run", "first", "last"]),
    _tool("compare", "Two runs of the SAME task: where their calls first differ and how each went on and ended.",
          {"run_a": _S, "run_b": _S}, ["run_a", "run_b"]),
]
SUBMIT = _tool("submit", "Submit the candidate edit. Ends the investigation.",
               {**{k: {"type": "string", "description": v} for k, v in SUBMIT_FIELDS.items()},
                "must_act": {**_STEPS, "description": "3-5 saved steps where the edit must act (`when` holds there)"},
                "must_not_act": {**_STEPS, "description": "2-3 saved steps where it must not act (`when` is false there)"}},
               list(SUBMIT_FIELDS) + ["must_act", "must_not_act"])


class Runs:
    """Read-only view of the saved runs an investigator may search."""

    def __init__(self, recs: list[dict], srows):
        self.recs, self.srows = recs, srows
        self.name = {x["trajectory_path"]: f"R{i}" for i, x in enumerate(recs, 1)}
        self.by = {f"R{i}": x for i, x in enumerate(recs, 1)}
        self._steps: dict[str, list[dict]] = {}

    def steps(self, x: dict) -> list[dict]:
        p = x["trajectory_path"]
        if p not in self._steps:
            out, said = [], ""
            for e in P.V.load_events(p):
                if e.get("type") == "llm" and "check" not in e:
                    said = (said + "\n" + str(e.get("content") or "").strip()).strip()
                elif e.get("type") == "step":
                    out.append({"tool": e.get("tool"), "args": json.dumps(e.get("args"), ensure_ascii=False, default=str),
                                "result": str(e.get("observation") or ""), "text": said})
                    said = ""
            self._steps[p] = out
        return self._steps[p]

    def get(self, name) -> dict:
        x = self.by.get(str(name).strip().upper())
        if x is None:
            raise ValueError(f"no run {name!r}: runs are R1..R{len(self.recs)}")
        return x

    def label(self, x: dict) -> str:
        return f"{self.name[x['trajectory_path']]} ({'solved' if x['success'] else 'FAILED'})"

    def siblings(self, x: dict) -> list[dict]:
        return [y for y in self.recs if y["task_id"] == x["task_id"] and y is not x]

    def show(self, x: dict, i: int, args=500, res=700, text=300) -> str:
        s = self.steps(x)[i]
        return ((f"    model: {P._cut(s['text'], text)}\n" if s["text"] else "")
                + f"  [{i + 1}] {s['tool']}({P._cut(s['args'], args)})\n      -> {P._cut(s['result'], res)}")

    def holds(self, code, x: dict) -> list[int]:
        out = []
        for i, f in enumerate(self.srows(x["trajectory_path"])):
            try:
                if eval(code, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs}):  # noqa: S307 - whitelisted AST
                    out.append(i)
            except Exception:
                continue
        return out

    # ---- tools
    def _tally(self, hits: dict[str, list[int]], extra="") -> str:
        lines = []
        for ok in (False, True):
            grp = [x for x in self.recs if bool(x["success"]) is ok]
            h = [x for x in grp if hits.get(x["trajectory_path"])]
            lines.append(f"{'successful' if ok else 'failed'} runs: {len(h)} of {len(grp)} "
                         f"({len(h) / max(1, len(grp)):.0%}), {len({x['task_id'] for x in h})} tasks, "
                         f"{sum(len(hits[x['trajectory_path']]) for x in h)} steps")
        return "\n".join(lines) + extra

    def _examples(self, hits, per=3, **kw) -> str:
        out = []
        for ok in (False, True):
            seen, k = set(), 0
            for x in self.recs:
                h = hits.get(x["trajectory_path"])
                if not h or bool(x["success"]) is not ok or x["task_id"] in seen or k >= per:
                    continue
                seen.add(x["task_id"])
                k += 1
                n = len(self.steps(x))
                out.append(f"- {self.label(x)}, step {h[0] + 1} of {n} (holds at {len(h)} steps):\n{self.show(x, h[0], **kw)}")
        return "\n".join(out)

    def find(self, when: str) -> str:
        code = P.compile_when(str(when))
        hits = {x["trajectory_path"]: self.holds(code, x) for x in self.recs}
        return self._tally(hits) + "\nExamples (first step where it holds):\n" + self._examples(hits, args=250, res=300, text=150)

    def grep(self, pattern: str, where: str) -> str:
        if where not in ("args", "result", "text"):
            raise ValueError("where must be args, result or text")
        if len(str(pattern)) > 200:
            raise ValueError("pattern longer than 200 characters")
        rx = re.compile(str(pattern), re.I)

        def late(*_):
            raise ValueError("the pattern took too long: use a simpler one")
        old = signal.signal(signal.SIGALRM, late)  # the driver runs one investigation per process, in its main thread
        signal.alarm(20)
        try:
            hits, at = {}, {}
            for x in self.recs:
                for i, s in enumerate(self.steps(x)):
                    m = rx.search(s[where][:20000])
                    if m:
                        hits.setdefault(x["trajectory_path"], []).append(i)
                        at.setdefault(x["trajectory_path"], (i, m.start(), m.end()))
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
        out, k = [], {True: 0, False: 0}
        for x in self.recs:
            p, ok = x["trajectory_path"], bool(x["success"])
            if p in at and k[ok] < 4:
                k[ok] += 1
                i, a, b = at[p]
                s = self.steps(x)[i]
                out.append(f"- {self.label(x)}, step {i + 1} of {len(self.steps(x))}, {s['tool']}: "
                           f"...{s[where][max(0, a - 150):b + 200]}...")
        return self._tally(hits) + "\nMatches (first of each run):\n" + "\n".join(out)

    def read(self, run, first, last) -> str:
        x = self.get(run)
        n = len(self.steps(x))
        if not n:
            return f"{self.label(x)}: no executed call"
        a, b = (int(v) if int(v) > 0 else n + 1 + int(v) for v in (first, last))
        a = min(max(1, a), n)
        b = min(max(a, b), n, a + MAX_READ - 1)
        sib = ", ".join(self.label(y) for y in self.siblings(x)) or "none"
        return (f"{self.label(x)}, steps {a}-{b} of {n}. Other runs of the same task: {sib}\n"
                + "\n".join(self.show(x, i) for i in range(a - 1, b)))

    def compare(self, run_a, run_b) -> str:
        x, y = self.get(run_a), self.get(run_b)
        if x["task_id"] != y["task_id"]:
            raise ValueError(f"{run_a} and {run_b} are runs of different tasks; {run_a} shares its task with "
                             + (", ".join(self.label(z) for z in self.siblings(x)) or "no other run"))
        sx, sy = self.steps(x), self.steps(y)
        d = next((i for i, (s, t) in enumerate(zip(sx, sy)) if (s["tool"], s["args"]) != (t["tool"], t["args"])),
                 min(len(sx), len(sy)))
        out = [f"The first {d} calls are the same."]
        for z, s in ((x, sx), (y, sy)):
            idx = sorted({i for i in (d, d + 1, d + 2, len(s) - 2, len(s) - 1) if 0 <= i < len(s)})
            out.append(f"{self.label(z)}, {len(s)} steps; from the first difference, and its end:\n"
                       + "\n".join(self.show(z, i, args=350, res=350, text=200) for i in idx))
        return "\n".join(out)

    def call(self, name: str, args: dict) -> str:
        fn = {"find": self.find, "grep": self.grep, "read": self.read, "compare": self.compare}.get(name)
        if fn is None:
            return f"error: no tool {name!r}"
        try:
            return P._cut(fn(**args), OUT_CHARS)
        except (ValueError, TypeError, re.error, SyntaxError) as e:
            return f"error: {str(e)[:300]}"

    def contract(self, c: dict, d: dict) -> dict:
        """The submitted steps checked against `when`: kept where it is true (must_act) / false (must_not_act)."""
        code, out = P.compile_when(c["when"]), {}
        for key, want, need in (("must_act", True, 2), ("must_not_act", False, 0)):
            ok, bad = [], []
            for s in (d.get(key) or [])[:6]:
                try:
                    x, i = self.get(s["run"]), int(s["step"]) - 1
                    rows = self.srows(x["trajectory_path"])
                    if not 0 <= i < len(rows):
                        raise ValueError
                    (ok if (i in self.holds(code, x)) is want else bad).append(
                        {"run": self.name[x["trajectory_path"]], "step": i + 1, "path": x["trajectory_path"], "row": rows[i]})
                except (ValueError, KeyError, TypeError):
                    continue
            if len(ok) < need:
                raise ValueError(f"`{c['when']}` is true at only {len(ok)} of the {key} steps you gave (at least {need} "
                                 "needed): the precondition does not describe the situation you mean")
            out[key], out[key + "_wrong"] = ok, len(bad)
        return out


def contract_block(ct: dict) -> str:
    """For the implementer: the state at the contract's steps, features only (no content of any task)."""
    def rows(k):
        return "\n".join("  - " + ", ".join(f"{a}={round(v, 2) if isinstance(v, float) else v}"
                                            for a, v in s["row"].items() if a in P.STEP_FEATURES) for s in ct[k])
    return ("The edit was designed on saved runs that were read step by step. States where it must act:\n"
            + rows("must_act") + ("\nStates where it must leave the run unchanged:\n" + rows("must_not_act")
                                  if ct["must_not_act"] else "") + "\n")


def rules() -> str:
    """The proposer's own rules (one text for both proposers), without the assignment of kinds."""
    t = P.HYP[P.HYP.index("{when_block}Rules:\n") + len("{when_block}Rules:\n"):P.HYP.index("Answer ONLY with JSON")]
    return t.strip()


def investigate(client, bench: str, ctx: dict, runs: Runs, start: dict, prior: str, log=None) -> dict:
    """One investigation. Returns {"cand": validated hypothesis or None, "calls": n, "why": rejection, "trace": [...]}."""
    sib = ", ".join(runs.label(y) for y in runs.siblings(start)) or "none"
    tools = sorted(ctx["tools"])
    prompt = PROMPT.format(
        n_runs=len(runs.recs), max_calls=MAX_CALLS, edit_types=P.EDIT_TYPES, tree=ctx["tree"], succ=ctx["succ"],
        feat_table=ctx["feat_table"], facts=ctx["facts"], modes=ctx["modes"], tools=tools,
        when_block=P.WHEN_BLOCK.format(step_features="\n".join(f"  {k}: {v}" for k, v in P.STEP_FEATURES.items()),
                                       step_facts=ctx["step_facts"]),
        features="\n".join(f"  {k}: {v}" for k, v in P.FEATURES.items()), rules=rules().format(tools=tools),
        prior=prior or "nothing yet", start=f"Run {runs.label(start)}, {len(runs.steps(start))} steps. "
                                            f"Other runs of the same task: {sib}.")
    msgs = [{"role": "user", "content": prompt}]
    n, sub, why, trace, silent = 0, 0, "", [], 0
    while sub < MAX_SUBMITS and silent < 3:
        last = n >= MAX_CALLS
        r = client.chat(msgs, tools=[SUBMIT] if last else TOOLS + [SUBMIT], tag=f"b4:{bench}:investigate", max_tokens=6000,
                        tool_choice={"type": "function", "function": {"name": "submit"}} if last else None)
        calls = r.tool_calls or []
        if not calls:
            silent += 1
            msgs += [{"role": "assistant", "content": r.content or "(no text)"},
                     {"role": "user", "content": "Use a tool, or submit."}]
            continue
        msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
        done = None
        for tc in calls:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = None
            if not isinstance(args, dict):
                res = "error: the arguments are not a JSON object"
                sub += name == "submit"
            elif name == "submit":
                sub += 1
                try:
                    c = P.validate_hyp(args, [])
                    P.check_when(c, runs.recs, runs.srows)
                    c["contract"] = runs.contract(c, args)
                    done, res = c, "accepted"
                except Exception as e:
                    why = str(e)[:600]
                    res = f"rejected: {why}\nCorrect it and submit again."
            elif n >= MAX_CALLS:
                res = "no tool calls left: submit"
            else:
                n += 1
                res = runs.call(name, args) + f"\n({MAX_CALLS - n} tool calls left)"
            trace.append({"tool": name, "args": args, "error": res.startswith(("error", "rejected"))})
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": res})
        if done is not None:
            break
    else:
        done = None
    if log is not None:
        log.write_text(json.dumps(msgs, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if done is not None:
        done["sig_block"] = contract_block(done["contract"])
    return {"cand": done, "calls": n, "submits": sub, "why": "" if done else why or "no submission", "trace": trace}
