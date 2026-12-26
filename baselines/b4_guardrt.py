"""I-18 GUARD runtime (B4_GUARD): a signature response confined, by construction, to where its trigger holds.

The pipeline measures a trigger on saved runs: a step-level precondition `when` (the core loop's precondition
language, over the step rows below), or a failure signature tested on the call that ends a run (the miner's
`signature_holds(commit_text)`). An LLM then writes only the reaction: what to do there. This module is the part in
between. It is written once, and the pipeline copies it unchanged into every harness root that holds a guarded
response (variants/agent_loop/_guardrt.py), so the harness tests its trigger with the very code that measured it:
the pipeline's own step rows (b4_comp.step_rows) are computed by `rows_from_events`.

GuardedLoop wraps the root's agent loop, whatever it is, through proxies of what the loop is handed (the model
client, the environment, the harness). Until the trigger holds, every request to the model and every executed
action is the wrapped loop's own. Once it holds (from the request after that step), the reaction may change each
request; at a call that ends the run where the trigger holds, it may refuse the call with a message: with a finish
tool, as the verifier's verdict; with an ending environment action, the call is not executed and the message is its
result. Nothing here names a benchmark, a task or a tool.

I-22 (spec "ctx" = n > 0, B4_REACT_CTX): the reaction may do what a free-code component can do where it acts. Its
`view` holds "ask", one extra model call (no tools, recorded as a check call, at most n per run), and at an ending
call "messages", a copy of the request the model answered with that call. Without "ctx" the view is as before.
"""
from __future__ import annotations

import copy
import json
import re

from benchmarks.common import StepResult
from h0.protocols import Verdict

ERR_MAX_CHARS = 400   # an error message is short; a long result that merely mentions "error" is content
ERR = re.compile(r"\b(error|exception|traceback|failed|failure|invalid|not found|denied|unauthori[sz]ed|forbidden|"
                 r"does not exist|no such|not allowed|missing required|unexpected)\b", re.I)
HEDGE = re.compile(r"((?:can['’]?t|cannot|could(?: not|n['’]t)|unable to|not able to|did not|didn['’]t)\s+"
                   r"(?:\w+\s+){0,3}?(?:determine|find|identify|confirm|locate|verify|establish)"
                   r"|\bunknown\b|not known|insufficient|no (?:reliable |clear )?(?:information|evidence)|"
                   r"\bunclear\b|i don['’]t know|\bn/a\b|undetermined|not (?:be )?determined)", re.I)
CALLS = {"min": min, "max": max, "abs": abs}
ASK_TOKENS = 8000     # I-22: the most a helper call of a reaction may answer with
SIG_BUILTINS = {"bool": bool, "float": float, "int": int, "str": str, "len": len, "min": min, "max": max,
                "abs": abs, "any": any, "all": all}


def is_error(obs) -> bool:
    o = str(obs or "").strip()
    return len(o) <= ERR_MAX_CHARS and bool(ERR.search(o))


def args_text(args) -> str:
    """A call's arguments as plain text (b4_signatures.args_text): string values as they are, others as JSON."""
    if isinstance(args, str):
        return args
    if isinstance(args, dict):
        return "\n".join(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
                         for v in args.values())
    return json.dumps(args, ensure_ascii=False, default=str)


# the features a call's own result sets; the rest are known when the call is made
OBS_FEATURES = ("result_chars", "is_error", "dup_result", "calls_since_new", "history_chars", "errors_so_far",
                "since_error", "new_so_far")
BEFORE_ANY = {"result_chars": 0, "is_error": 0, "dup_result": 0, "calls_since_new": 0, "history_chars": 0,
              "errors_so_far": 0, "since_error": 0, "new_so_far": 0}


def rows_from_events(ev: list[dict], fin: str | None, ending: dict | None = None, decide: bool = False) -> list[dict]:
    """The step rows of a run from its events: the state a component could test at every executed call (the
    features b4_comp.STEP_FEATURES describes). The last row has is_last = 1.

    decide (B4_GUARD): the row of a call that ends the run (ends_with) is the state that call is decided in, the
    only state anything can test before an ending call goes ahead: its OBS_FEATURES are those of the call before it
    (BEFORE_ANY for a first call), and is_last = 1. Its own result still enters the rows after it. A row computed
    for an ending call that has not run yet is then the row the saved run holds for it, whatever it returns."""
    budget = max(1, int(next((e for e in ev if e.get("type") == "task"), {}).get("max_steps") or 30))
    rows, calls, results, tools = [], set(), set(), []
    hist = idle = bare = reply = since = errs = newn = 0
    last_err = None
    for e in ev:
        if e.get("type") == "llm" and "check" not in e:
            idle += 1
            bare += not e.get("tool_calls")
            reply = len(str(e.get("content") or ""))
        if e.get("type") != "step":
            continue
        tool, obs = e.get("tool"), str(e.get("observation") or "")
        key = (tool, json.dumps(e.get("args"), sort_keys=True, default=str))
        is_fin = bool(fin and tool == fin)
        ans = " ".join(str(v) for v in (e.get("args") or {}).values()) if is_fin and isinstance(e.get("args"), dict) else ""
        run_len = 1
        for t in reversed(tools):
            if t != tool:
                break
            run_len += 1
        hist += len(obs)
        since = 0 if (obs and obs not in results) else since + 1
        newn += int(bool(obs) and obs not in results)
        n = len(rows) + 1
        if is_error(obs):
            errs, last_err = errs + 1, n
        rows.append({"step": n, "step_frac": n / budget, "steps_left": max(0, budget - n), "result_chars": len(obs),
                     "is_error": int(is_error(obs)), "is_repeat": int(key in calls),
                     "dup_result": int(bool(obs) and obs in results), "calls_since_new": since,
                     "same_tool_run": run_len,
                     "new_tool": int(tool not in tools), "tools_so_far": len(set(tools) | {tool}),
                     "history_chars": hist, "no_call_replies": bare,
                     "refused_calls": max(0, idle - 1 - bare), "reply_chars": reply,
                     "is_finish": int(is_fin), "answer_len": len(ans) if is_fin else 0,
                     "answer_hedged": int(is_fin and (not ans.strip() or bool(HEDGE.search(ans[:400])))),
                     "is_last": 0, "errors_so_far": errs, "since_error": n - last_err if last_err else n,
                     "new_so_far": newn})
        if decide and ends_with(tool, e.get("args"), fin, ending):
            rows[-1].update({k: rows[-2][k] for k in OBS_FEATURES} if len(rows) > 1 else BEFORE_ANY)
            rows[-1]["is_last"] = 1
        calls.add(key)
        results.add(obs)
        tools.append(tool)
        idle = bare = reply = 0
    if rows:
        rows[-1]["is_last"] = 1
    return rows


def ends_with(tool, args, fin: str | None, ending: dict | None) -> bool:
    """The call ends the run (b4_comp._ends_with): a call of the finish tool `fin`, or else the ending action
    `ending` = {"tool", "token"} read from how saved runs ended (a call of that tool whose arguments hold the token)."""
    if fin:
        return tool == fin
    return bool(ending) and tool == ending.get("tool") and \
        str(ending.get("token") or "") in json.dumps(args, ensure_ascii=False)


def _only_re(name, *a, **k):
    if name != "re":
        raise ImportError(f"a signature may import only re, not {name}")
    return re


def load_signature(src: str):
    """`signature_holds(commit_text) -> bool` from the miner's code of a signature on the ending call."""
    ns: dict = {"__builtins__": {**SIG_BUILTINS, "__import__": _only_re}}
    exec(compile(src, "<signature>", "exec"), ns)  # noqa: S102 - the miner's own generated code
    fn = ns.get("signature_holds")
    if not callable(fn):
        raise ValueError("the signature code defines no signature_holds")
    return fn


class Trigger:
    """Where a response may act. spec: {"when": expression over a step row, "signature": the miner's code of a
    signature on the ending call, "fin": finish tool, "ending": {"tool", "token"} when no finish tool ends runs}.
    A `when` holds from the first executed call where it holds (and at an ending call where it holds on that call's
    row); a signature holds at an ending call whose arguments it matches."""

    def __init__(self, spec: dict):
        self.when = str(spec.get("when") or "").strip()
        self.code = compile(self.when, "<when>", "eval") if self.when else None
        self.sig = load_signature(spec["signature"]) if spec.get("signature") else None
        self.fin = spec.get("fin") or None
        self.ending = spec.get("ending") or None
        self.ctx = max(0, int(spec.get("ctx") or 0))  # I-22: helper calls a run may make (0: the view of I-18)

    def on_row(self, row: dict) -> bool:
        if self.code is None or row is None:
            return False
        try:
            return bool(eval(self.code, {"__builtins__": {}}, {**row, **CALLS}))  # noqa: S307 - compiled whitelist
        except Exception:
            return False

    def on_commit(self, args) -> bool:
        if self.sig is None:
            return False
        try:
            return bool(self.sig(args_text(args)))
        except Exception:
            return False

    def ending_call(self, tool, args) -> bool:
        return ends_with(tool, args, self.fin, self.ending)


class Guard:
    """The state of one run: where the trigger first held, how many ending calls were refused."""

    def __init__(self, trigger: Trigger, reaction, rec, task, llm=None):
        self.t, self.reaction, self.rec, self.task, self.llm = trigger, reaction, rec, task, llm
        self.first: int | None = None  # step (1-based) at which the trigger first held
        self.checked = 0               # executed rows already tested against `when`
        self.refused = 0
        self.seen: list | None = None  # the last request the agent's model answered (I-22)
        self.asked = 0                 # helper calls made for the reaction in this run (I-22)

    def _events(self) -> list[dict]:
        return list(getattr(self.rec, "events", None) or [])

    def _rows(self, extra: list[dict] = ()) -> list[dict]:
        return rows_from_events(self._events() + list(extra), self.t.fin, self.t.ending, decide=True)

    def _executed(self) -> list[dict]:
        rows = self._rows()
        last = next((e for e in reversed(self._events()) if e.get("type") == "step"), None)
        if rows and not (last and self.t.ending_call(last.get("tool"), last.get("args"))):
            rows[-1]["is_last"] = 0  # the run goes on: this is not its last call
        return rows

    def update(self) -> list[dict]:
        """Test `when` on the executed calls not tested yet; latch the first step where it holds."""
        rows = self._executed()
        if self.first is None and self.t.code is not None:
            for r in rows[self.checked:]:
                if self.t.on_row(r):
                    self.first = r["step"]
                    self._note("guard_trigger", step=r["step"])
                    break
        self.checked = len(rows)
        return rows

    def view(self, row: dict | None, steps: int, ending: bool = False) -> dict:
        budget = max(1, int(getattr(self.task, "max_steps", 0) or 30))
        v = {"row": dict(row or {}), "first": self.first, "refused": self.refused, "steps": steps,
             "steps_left": max(0, budget - steps)}
        if self.t.ctx:  # I-22
            v["ask"] = self.ask
            if ending:
                v["messages"] = copy.deepcopy(list(self.seen or []))
        return v

    def ask(self, messages, max_tokens: int = 4000) -> str:
        """I-22: one extra model call for the reaction (no tools). It is tagged and recorded as a check call, so the
        step rows and the replay of saved runs read it as a helper call, not as an agent turn. At most `ctx` per run;
        past that, and without a model, it returns "" and calls nothing."""
        if self.llm is None or self.asked >= self.t.ctx:
            return ""
        self.asked += 1
        resp = self.llm.chat(copy.deepcopy(list(messages or [])), tools=None,
                             tag=f"h:{getattr(self.task, 'benchmark', '')}:check",
                             max_tokens=max(1, min(int(max_tokens), ASK_TOKENS)))
        rec_llm = getattr(self.rec, "llm", None)
        if callable(rec_llm):
            rec_llm(resp, step=len(self._executed()), check="guard_ask")
        return str(getattr(resp, "content", "") or "")

    def _note(self, kind: str, **kw):
        note = getattr(self.rec, "note", None)
        if callable(note):
            note(kind, **kw)

    def request(self, msgs: list[dict]) -> list[dict]:
        rows = self.update()
        if self.first is None:
            return msgs
        # a copy: the loop's own history must never change through a request the reaction edits
        out = self.reaction.on_request(copy.deepcopy(list(msgs)), self.view(rows[-1] if rows else None, len(rows)))
        return msgs if out is None else out

    def ending(self, tool, args) -> str | None:
        """At a call that would end the run: the reaction's message to refuse it, or None (the call goes ahead)."""
        if not self.t.ending_call(tool, args):
            return None
        rows = self.update()
        pend = self._rows([{"type": "step", "tool": tool, "args": args, "observation": ""}])
        row = pend[-1] if pend else None  # this call's row: the state it is decided in (rows_from_events, decide)
        hit = (self.first is not None and self.t.code is not None) or self.t.on_row(row) or self.t.on_commit(args)
        if not hit:
            return None
        if self.first is None:
            self.first = row["step"] if row else len(rows) + 1
            self._note("guard_trigger", step=self.first, at="ending")
        msg = self.reaction.on_ending(args_text(args), self.view(row, len(rows), ending=True))
        if not msg:
            return None
        self.refused += 1
        self._note("guard_refused", step=len(rows) + 1)
        return str(msg)


class _LLM:
    def __init__(self, real, g: Guard):
        self._real, self._g = real, g

    def chat(self, msgs, tools=None, tag: str = "", **kw):
        if str(tag).startswith("h:") and not str(tag).endswith(":check"):  # the agent's own requests only
            msgs = self._g.request(msgs)
            self._g.seen = msgs  # I-22: what the model saw when it made its next call
        return self._real.chat(msgs, tools=tools, tag=tag, **kw)

    def __getattr__(self, k):
        return getattr(self._real, k)


class _Env:
    def __init__(self, real, g: Guard):
        self._real, self._g = real, g

    def step(self, tool, args):
        if not self._g.t.fin:  # an ending environment action: refused here, before it runs
            msg = self._g.ending(tool, args)
            if msg:
                return StepResult(msg, done=False, info={"guard": "refused"})
        return self._real.step(tool, args)

    def __getattr__(self, k):
        return getattr(self._real, k)


class _Verifier:
    def __init__(self, real, g: Guard):
        self._real, self._g = real, g

    def check(self, task, action, state, env_done):
        if not env_done and action is not None and self._g.t.fin:
            msg = self._g.ending(action.tool, action.args)
            if msg:
                return Verdict(False, msg)
        return self._real.check(task, action, state, env_done)

    def __getattr__(self, k):
        return getattr(self._real, k)


class _Harness:
    def __init__(self, real, g: Guard):
        self._real, self.verifier = real, _Verifier(real.verifier, g)

    def __getattr__(self, k):
        return getattr(self._real, k)


class GuardedLoop:
    """The wrapped agent loop, with a reaction acting only where `trigger` holds (see the module docstring).
    `reaction`: the reaction's class; each run gets a fresh instance (its state is that run's)."""

    def __init__(self, inner, reaction, trigger: dict | Trigger):
        self.inner, self.reaction = inner, reaction
        self.trigger = trigger if isinstance(trigger, Trigger) else Trigger(trigger)

    def run(self, task, env, h, llm, rec):
        g = Guard(self.trigger, self.reaction(), rec, task, llm)
        return self.inner.run(task, _Env(env, g), _Harness(h, g), _LLM(llm, g), rec)
