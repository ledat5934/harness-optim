"""agent_loop/metacog (B4 v14): metacognitive commit control.

A run's commit (the finish call, or the environment action that ends the episode) is where a wrong result becomes
final, and the agent's own words at that point often say it is wrong: on the saved training runs, commits that admit
failure, that state a low confidence, or that carry a literal seen only in failed commits are nearly always failures.
B4 measures which of these doubt signals hold for a benchmark (b4_comp.doubt_profile) and passes only those in
`doubt`: {"giveup": bool, "conf_below": number or None, "literals": [...]}.

Precondition, read from the run itself: a commit is about to happen and a doubt signal fires on its arguments (or, for
the give-up words, on the agent's last two messages). Action, a ladder that escalates while budget is left:
  1. diagnose: the commit is refused (`diagnose` times per attempt) and the agent is asked to list the task's
     requirements, cite the observation that establishes each, and check the weakest one directly with the tools;
  2. restart: the attempt ends without committing and a new one starts in a fresh context, with a hand-off note
     (the doubted result and the words that flagged it). The environment keeps its state. At most `restarts` times,
     and only while at least `min_left` steps of the task's budget remain;
  3. commit: when no rung is left, the best commit seen is made: highest stated confidence, then the latest.
Commits without doubt go through unchanged, and all attempts share the task's step budget. Nothing here names a
benchmark.
"""
from __future__ import annotations

import dataclasses
import json
import re

from benchmarks.common import StepResult
from h0.protocols import LoopOutcome, Verdict

# the same words as verifier/giveup_gate.GIVEUP (tests/test_b4_metacog.py checks they stay equal)
GIVEUP = re.compile(
    r"\b(?:can(?:no|['’])t|could(?:n['’]t| not)|unable to|(?:was|were)(?:n['’]t| not) able|"
    r"(?:has|have|was|were|is|are)(?:n['’]t| not) (?:been )?(?:created|implemented|completed|produced|generated|"
    r"verified|found|determined|identified)|not (?:possible|feasible)|infeasible|did not (?:complete|finish|create|"
    r"produce|verify|find)|placeholder)\b", re.I)
CONF = re.compile(r"\bconfidence\b\W{0,4}(\d{1,3}(?:\.\d+)?)\s*%?", re.I)
_LIT = re.compile(r"""(?<![\w\\])(['"])([A-Za-z][\w\- ]{0,30})\1""")
_WORD = re.compile(r"[A-Za-z][\w\- ]{0,30}")

DIAGNOSE = ("Not accepted yet: this would end the task, but your own words signal doubt (\"{quote}\"), and results "
            "that end this way are nearly always wrong. Before ending: (1) list every requirement of the task; (2) for "
            "each, point to the tool output that establishes it, or mark it UNVERIFIED; (3) take the UNVERIFIED item "
            "most likely to be wrong, or the assumption that stops you, and check it directly with the tools. Do not "
            "rely on memory or general knowledge for facts the environment can give you. End when every requirement is "
            "established, or when you have checked the blocking assumption and it holds.")
HANDOFF = ("\n\n[Hand-off note] An earlier attempt at this task stopped with a result it did not stand behind "
           "(\"{quote}\"). Its final words were: \"{excerpt}\". Treat that result as unverified and probably wrong. "
           "The environment is as that attempt left it. Start again with fresh eyes: work out what the task needs, "
           "question the assumption that stopped the earlier attempt, and check it directly with the tools.")
HELD = "This attempt is closed without ending the task; another attempt follows."


def args_text(args) -> str:
    """The call's arguments as plain text: string values as they are (a JSON dump would turn line breaks into
    "\\n" and hide the word boundary after them), other values as JSON."""
    if isinstance(args, str):
        return args
    if isinstance(args, dict):
        return "\n".join(args_text(v) for v in args.values())
    if isinstance(args, (list, tuple)):
        return "\n".join(args_text(v) for v in args)
    return json.dumps(args, ensure_ascii=False)


def confidence(args) -> float | None:
    """The confidence the commit states about itself (a number after the word 'confidence'), or None."""
    m = CONF.search(args_text(args))
    return float(m.group(1)) if m else None


def literals_in(args) -> set[str]:
    """Short string literals in a call's arguments: short string values, and quoted literals inside longer strings."""
    out: set[str] = set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, str):
            if _WORD.fullmatch(v):
                out.add(v)
            out.update(m.group(2) for m in _LIT.finditer(v))
    walk(args)
    return out


def _quote(text: str, start: int, end: int, width: int = 60) -> str:
    return " ".join(text[max(0, start - width // 2): end + width // 2].replace('"', "'").split())


def doubt_hit(args, said: list[str], doubt: dict) -> str | None:
    """The words that make this commit a doubted one, or None."""
    a = args_text(args)
    text = a + "\n" + "\n".join(said)
    if doubt.get("giveup"):
        m = GIVEUP.search(text)
        if m:
            return _quote(text, m.start(), m.end())
    if doubt.get("conf_below") is not None:
        m = CONF.search(a)
        if m and float(m.group(1)) < float(doubt["conf_below"]):
            return _quote(a, m.start(), m.end(), 20)
    hit = sorted(literals_in(args) & set(doubt.get("literals") or ()))
    if hit:
        i = text.find(hit[0])
        return _quote(text, i, i + len(hit[0]))
    return None


def excerpt(args, n: int = 600) -> str:
    s = " ".join(json.dumps(args, ensure_ascii=False).replace('"', "'").split())
    return s if len(s) <= n else s[: n - 3] + "..."


class Metacog:
    def __init__(self, inner, doubt: dict | None = None, signature: dict | None = None, diagnose: int = 1,
                 restarts: int = 1, min_left: int = 8):
        self.inner, self.doubt = inner, dict(doubt or {})
        sig = signature or {}
        self.tool, self.token = sig.get("tool") or "", sig.get("token") or ""
        self.diagnose, self.restarts, self.min_left = max(0, int(diagnose)), max(0, int(restarts)), int(min_left)

    def _on(self) -> bool:
        d = self.doubt
        return bool(d.get("giveup") or d.get("conf_below") is not None or d.get("literals"))

    def run(self, task, env, h, llm, rec):
        commit = task.finish_tool or self.tool
        if not self._on() or not commit or (not task.finish_tool and not self.token):
            return self.inner.run(task, env, h, llm, rec)
        total, used, held, attempt, out, calls = task.max_steps, 0, [], 0, None, 0
        base_verifier = h.verifier
        while True:
            t = dataclasses.replace(task, max_steps=total - used)
            if held:
                t = dataclasses.replace(t, instruction=task.instruction + HANDOFF.format(
                    quote=held[-1]["quote"], excerpt=excerpt(held[-1]["args"])))
            ctl = _Attempt(self, rec, used, total, can_hold=attempt < self.restarts, earlier=bool(held))
            if task.finish_tool:
                h.verifier = _Shim(base_verifier, ctl)
            try:
                out = self.inner.run(t, _Env(env, ctl, commit, None if task.finish_tool else self.token), h, llm, rec)
            finally:
                h.verifier = base_verifier
            used += out.steps
            calls += getattr(out, "llm_calls", 0) or 0
            if ctl.held is None:
                return dataclasses.replace(out, steps=used, llm_calls=calls)
            held.append(ctl.held)
            attempt += 1
            if attempt > self.restarts or total - used < self.min_left:
                break
            rec.note("metacog_restart", attempt=attempt, step=used, quote=ctl.held["quote"])
        best = max(range(len(held)), key=lambda i: (held[i]["conf"] if held[i]["conf"] is not None else -1.0, i))
        b = held[best]
        rec.note("metacog_commit", attempt=best, of=len(held), step=used, quote=b["quote"])
        sr = env.step(b["tool"], b["args"])
        rec.step(b["tool"], b["args"], sr.observation)
        return LoopOutcome("finish" if task.finish_tool else "done", used + 1,
                           final_answer=str(b["args"].get("answer", "")) if isinstance(b["args"], dict) else None,
                           llm_calls=calls)


class _Attempt:
    """Per-attempt state of the ladder: diagnoses left, whether a doubted commit may be held, the held commit."""

    def __init__(self, cfg: Metacog, rec, used: int, total: int, can_hold: bool, earlier: bool):
        self.cfg, self.rec, self.used, self.total, self.can_hold = cfg, rec, used, total, can_hold
        self.earlier = earlier
        self.diag_left, self.held, self.calls = cfg.diagnose, None, 0

    def said(self) -> list[str]:
        return [str(e.get("content") or "") for e in getattr(self.rec, "events", []) or []
                if e.get("type") == "llm"][-2:]

    def left(self, step_in_attempt: int) -> int:
        return self.total - self.used - step_in_attempt

    def diagnose(self, args, said, step_in_attempt: int) -> str | None:
        """The refusal message when rung 1 applies to this commit, else None."""
        if self.diag_left <= 0 or self.left(step_in_attempt) <= 2:
            return None
        q = doubt_hit(args, said, self.cfg.doubt)
        if q is None:
            return None
        self.diag_left -= 1
        self.rec.note("metacog_diagnose", step=self.used + step_in_attempt, quote=q)
        return DIAGNOSE.format(quote=q)

    def hold(self, tool, args, said, step_in_attempt: int) -> bool:
        """Rungs 2 and 3: keep a doubted commit back instead of making it, to restart (while budget is left) or, on
        the last attempt, to compare it with the commits held earlier."""
        q = doubt_hit(args, said, self.cfg.doubt)
        if q is None:
            return False
        restart = self.can_hold and self.left(step_in_attempt + 1) >= self.cfg.min_left
        if not restart and not self.earlier:
            return False
        self.held = {"tool": tool, "args": args, "quote": q, "conf": confidence(args)}
        self.rec.note("metacog_hold", step=self.used + step_in_attempt, quote=q, restart=restart)
        return True


class _Shim:
    """The harness's verifier, with rung 1 after it accepts a doubted finish (finish-tool benchmarks)."""

    def __init__(self, base, ctl: _Attempt):
        self.base, self.ctl = base, ctl

    def check(self, task, action, state, env_done):
        # the base rules see the whole task: its full step budget and the steps of earlier attempts
        used = self.ctl.used
        if used:
            state.step += used
            try:
                v = self.base.check(dataclasses.replace(task, max_steps=self.ctl.total), action, state, env_done)
            finally:
                state.step -= used
        else:
            v = self.base.check(task, action, state, env_done)
        if v.accept and not env_done and action is not None and task.finish_tool and action.tool == task.finish_tool:
            said = [str(m.get("content") or "") for m in state.history if m.get("role") == "assistant"][-2:]
            msg = self.ctl.diagnose(action.args, said, state.step)
            if msg:
                return Verdict(False, msg)
        return v

    def __getattr__(self, k):
        return getattr(self.base, k)


class _Env:
    """The environment, except at a doubted commit: rung 1 for ending actions, then rung 2 (hold) for both kinds."""

    def __init__(self, env, ctl: _Attempt, tool: str, token: str | None):
        self._env, self._ctl, self._tool, self._token = env, ctl, tool, token

    def step(self, tool, args):
        self._ctl.calls += 1
        if tool == self._tool and (self._token is None or self._token in json.dumps(args, ensure_ascii=False)):
            said = self._ctl.said()
            k = self._ctl.calls - 1
            if self._token is not None:   # ending action: the loop goes on after a refused call
                msg = self._ctl.diagnose(args, said, k)
                if msg:
                    return StepResult(msg, done=False)
            if self._ctl.hold(tool, args, said, k):
                return StepResult(HELD, done=True)
        return self._env.step(tool, args)

    def __getattr__(self, k):
        return getattr(self._env, k)


def register(reg):
    # `base`: the agent loop it wraps (default: H0's), so the ladder can sit on an evolved harness unchanged
    reg.register("agent_loop", "metacog",
                 lambda c: Metacog(reg.instantiate("agent_loop", c.get("base", "default"), c.get("base_config", {})),
                                   c.get("doubt"), c.get("signature"), c.get("diagnose", 1), c.get("restarts", 1),
                                   c.get("min_left", 8)),
                 "The wrapped agent loop with metacognitive commit control: a commit whose own words signal doubt "
                 "(learned signals in `doubt`) is first refused with a request for a self-diagnosis, then the attempt "
                 "is restarted in a fresh context with a hand-off note while budget remains, and finally the best "
                 "commit seen is made.",
                 config_schema={"base": "str", "base_config": "dict", "doubt": "{giveup, conf_below, literals}",
                                "signature": "{tool, token} (ending action; finish-tool tasks ignore it)",
                                "diagnose": "int (default 1)", "restarts": "int (default 1)",
                                "min_left": "int (default 8)"})
