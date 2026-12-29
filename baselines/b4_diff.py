"""B4 v7: divergence-point branching. Any edit of a harness component is evaluated by forking saved runs at the
first step where the edited harness behaves differently.

v6 (b4_branch.py) forks a saved run where a declared mechanism fires. Here the candidate is ordinary component code
(a new variant of a slot: tool_policy, context_mgmt, verifier, agent_loop), so there is no declared trigger. The
trigger is measured instead:

  1. reference: the saved run is replayed under the harness that produced it; the hash of every request the harness
     sends to the model (messages, tools, tool_choice) is recorded. No model call (cached per saved run).
  2. replay under the candidate: saved responses are served while the candidate sends the same requests. The first
     request that differs is the divergence point: from there the model is called for real.
  3. pair: the continuation is compared with the saved run's outcome, as in v6.

So "the steps where the edit changes what the model sees or what the harness does" is the edit's precondition,
computed on trajectories instead of declared by the proposer (docs/idea_v2.md 3.1: a runnable predicate). It gives,
before any model call (`dry=True`): the share of saved runs the edit touches, the step where it first matters, and
whether it touches failing or passing runs. An edit that touches no run is dead code (F2) and costs nothing.

A run counts as changed when a request differs, when the candidate asks for a response the saved run does not have
(terminal divergence: the saved run was over, so its outcome from that state is certain), or when the executed
actions differ although every request matched (e.g. the run ends earlier). Otherwise it is the saved run.
Cross-episode components (memory) are out of scope: a saved run must not depend on other runs.

Environments are rarely bit-for-bit repeatable (clock times in listings, process ids, sizes, hashes). Two things keep
such runs forkable (B4_VOLATILE, B4_PREFIX, both on by default):
  - requests and observations are compared modulo volatile tokens (digit runs, hex ids, run-length of blanks), so a
    replay whose only differences are such tokens is the same run;
  - a run that still differs is forkable up to the first observation that differs (`prefix`: the requests sent
    before it). A divergence there is the edit's doing; one at or after it may be the environment's, and the branch
    is dropped before any model call.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import itertools
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from baselines import b4_branch as V
from baselines import common as C
from benchmarks.common import agent_turn


REPLAY_ENV = os.environ.get("B4_REPLAY_ENV", "1") == "1"  # dry replays serve saved observations: no environment
VOLATILE = os.environ.get("B4_VOLATILE", "1") == "1"  # compare requests/observations modulo volatile tokens
# I-27: the source harness's own auxiliary model calls (recorded with check=...) are replayed too: in order, the
# saved answer when the request is the one the source harness sent. Without it every run diverges at the first such
# call, whatever the edit, and a resample from a chosen state (force_at) starts at that call instead.
CHECK_REPLAY = os.environ.get("B4_CHECK_REPLAY", "1") == "1"
PREFIX = os.environ.get("B4_PREFIX", "1") == "1"      # fork a not fully repeatable run before its first difference

_HEX = re.compile(r"\b(?=[0-9a-fA-F]*\d)[0-9a-fA-F]{6,}\b")
_DIG = re.compile(r"\d+")
_BLANK = re.compile(r"[ \t]+")
_CAL = re.compile(r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
                  r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?|Mon(?:day)?|Tue(?:sday)?|"
                  r"Wed(?:nesday)?|Thu(?:rsday)?|Fri(?:day)?|Sat(?:urday)?|Sun(?:day)?)\b")


def harness(root):
    """The harness of a root as complete runs use it: with the parts it owns besides its slots, if there are any."""
    if any((Path(root) / p).exists() for p in C.PARTS):
        from baselines.b4_bigmove import Guarded
        return Guarded(root)
    return C.LazyHarness(root)


def volatile_norm(text: str) -> str:
    """Text with the tokens that differ between two runs from the same state masked: hex ids and hashes, digit runs
    (times, dates, sizes, process ids, durations), month and weekday names, and the width of blank runs (column
    padding)."""
    return _BLANK.sub(" ", _DIG.sub("#", _HEX.sub("H", _CAL.sub("D", text)))) if VOLATILE else text


class DryStop(Exception):
    """Raised at the divergence point of a dry replay (no model call is made)."""


def req_hash(msgs, tools, kw: dict) -> str:
    blob = json.dumps([msgs, tools, kw.get("tool_choice")], sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha1(volatile_norm(blob).encode("utf-8")).hexdigest()[:16]


def faithful_prefix(new: list[dict], old: list[dict]) -> int:
    """Agent requests of the replay `new` sent before its first step that differs from the saved run `old` (tool, or
    observation modulo volatile tokens). Every one of them saw exactly the saved run's history."""
    so = [e for e in old if e.get("type") == "step"]
    k = si = 0
    for e in new:
        if agent_turn(e):
            k += 1
        elif e.get("type") == "step":
            if si >= len(so) or e.get("tool") != so[si].get("tool") or \
                    volatile_norm(str(e.get("observation"))) != volatile_norm(str(so[si].get("observation"))):
                return k
            si += 1
    return k


def _saved(e: dict, tag: str = ""):
    """A saved response served again. It carries the tokens it cost when it was made (and no new cost): a branch
    is then a whole run, comparable with the saved run it forks on every feature."""
    return SimpleNamespace(content=e.get("content") or "", tool_calls=e.get("tool_calls") or [], message={},
                           prompt_tokens=int(e.get("pt") or 0), completion_tokens=int(e.get("ct") or 0), cost=0.0,
                           latency_s=0.0, raw={}, tag=str(tag))


class DiffLLM:
    """Serves a saved run's agent responses while the harness sends the reference requests; goes live at the first
    request that differs. `ref=None` records the reference hashes instead (and never calls the model)."""

    def __init__(self, real, events: list[dict], ref: list[str] | None = None, dry: bool = False,
                 judge: bool = False, limit: int | None = None, force_at: int | None = None,
                 live_max: int | None = None, checks: list | None = None):
        self.real, self.ref, self.dry, self.judge, self.limit = real, ref, dry, judge, limit
        self.force_at = force_at  # v18: go live at this agent call even when the request matches (a resample)
        self.live_max, self.n_live = live_max, 0  # I-17 lookahead: agent calls allowed past the divergence point
        self.saved = [e for e in events if agent_turn(e)]
        self.steps = [e for e in events if e.get("type") == "step"]
        self.hashes: list[str] = []
        # I-27: the saved auxiliary answers, the reference's hashes of their requests (None: that call had no saved
        # answer), and how many were served
        self.saved_checks = [e for e in events if e.get("type") == "llm" and not agent_turn(e)] if CHECK_REPLAY else []
        self.ref_checks, self.check_hashes, self.j = checks, [], 0
        self.i, self.live, self.fork_call, self.beyond = 0, False, None, False
        self.overrun = False  # recording: the harness asked for more agent responses than the saved run holds
        self.view = None  # what the harness sent at the divergence point (for whoever reviews the code)

    def _go_live(self):
        """The divergence point. Past the faithful prefix it may be the environment's doing: stop, no model call."""
        if self.limit is not None and self.i >= self.limit:
            self.beyond = True
            raise DryStop(f"diverged at call {self.i}, past the faithful prefix ({self.limit})")
        self.live, self.fork_call = True, self.i

    def chat(self, msgs, tools=None, tag: str = "", **kw):
        agent = str(tag).startswith("h:") and not str(tag).endswith(":check")
        judge = str(tag).startswith("judge")
        if self.ref is None:  # recording the reference
            if not agent:
                if not judge and CHECK_REPLAY:  # I-27: the source harness's own auxiliary call gets its saved answer
                    have = self.j < len(self.saved_checks)
                    self.check_hashes.append(req_hash(msgs, tools, kw) if have else None)
                    self.j += 1
                    if have:
                        return _saved(self.saved_checks[self.j - 1], tag)
                return SimpleNamespace(content="", tool_calls=[], message={}, prompt_tokens=0, completion_tokens=0,
                                       cost=0.0, latency_s=0.0, raw={}, tag=str(tag))
            if self.i >= len(self.saved):
                self.overrun = True
                raise RuntimeError("replay overrun: the source harness asks for more responses than were saved")
            self.hashes.append(req_hash(msgs, tools, kw))
            self.i += 1
            return _saved(self.saved[self.i - 1], tag)
        if agent and not self.live:
            if self.force_at is not None and self.i >= self.force_at:  # the state of the saved run at this call
                self.view = request_view(msgs, tools, self.i)
                self._go_live()
            elif self.i < len(self.saved) and self.i < len(self.ref) and req_hash(msgs, tools, kw) == self.ref[self.i]:
                self.i += 1
                return _saved(self.saved[self.i - 1], tag)
            self.view = request_view(msgs, tools, self.i)
            self._go_live()
        if self.dry and self.live:
            raise DryStop(f"diverged at call {self.fork_call}")
        if self.live and self.live_max is not None:  # lookahead: a few agent calls, no verdict
            if str(tag).startswith("judge") or (agent and self.n_live >= self.live_max):
                raise DryStop(f"lookahead: {self.n_live} model calls past call {self.fork_call}")
            self.n_live += bool(agent)
        if not agent and not self.live and not judge and self.ref_checks is not None and \
                self.j < min(len(self.ref_checks), len(self.saved_checks)) and self.ref_checks[self.j] and \
                req_hash(msgs, tools, kw) == self.ref_checks[self.j]:  # I-27: the source harness made this call too
            self.j += 1
            return _saved(self.saved_checks[self.j - 1], tag)
        if not agent and not self.live:
            if not judge:  # an auxiliary model call the source harness never made (or made with another request)
                self.view = f"an extra model call ({tag}) before agent call {self.i}:\n" + request_view(msgs, tools, self.i)
                self._go_live()
                if self.dry:
                    raise DryStop(f"diverged at call {self.fork_call}")
            elif not self.judge:  # an unchanged run keeps its saved verdict: no judge call
                return _saved({})
        return self.real.chat(msgs, tools=tools, tag=tag, **kw)

    def __getattr__(self, k):
        return getattr(self.real, k)


def request_view(msgs, tools, i: int, chars: int = 700) -> str:
    """The end of a model request as the harness built it: how many messages, which tools, and the last two
    messages (cut). Enough to see what an edit injected, replaced or removed at the point it first acted."""
    tail = []
    for m in (msgs or [])[-2:]:
        c = m.get("content")
        c = c if isinstance(c, str) else json.dumps(c, default=str)
        calls = [((t.get("function") or {}).get("name")) for t in (m.get("tool_calls") or [])]
        tail.append(f"[{m.get('role')}]{' calls ' + str(calls) if calls else ''} {c[:chars]}")
    names = sorted({(t.get("function") or {}).get("name") for t in (tools or []) if isinstance(t, dict)} - {None})
    return f"agent call {i}: {len(msgs or [])} messages, tools {names}\n" + "\n".join(tail)


class _Captured(Exception):
    """Raised by `_SpecOnly` once it holds the task: no step and no grading is run."""


class _SpecOnly:
    """A harness that only records the TaskSpec the environment hands it."""

    def __init__(self):
        self.spec = None

    def run(self, task, env, llm, rec):
        self.spec = dataclasses.asdict(task)
        raise _Captured()


def task_spec(bench: str, split: str, task_id: str, cache: Path) -> dict | None:
    """The task as the harness receives it (instruction, tools, initial observation, budget), from one environment
    reset (cached per task). None when the environment cannot be started."""
    f = Path(cache) / "spec" / f"{hashlib.sha1(task_id.encode()).hexdigest()[:12]}.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            pass
    h = _SpecOnly()
    C.adapter(bench).run_episode(task_id, h, None, split=split, run_tag="spec")
    if h.spec is None:
        return None
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(h.spec, default=str), encoding="utf-8")
    return h.spec


class ReplayEnv:
    """The environment of a saved run, served from the run itself, for dry replays: while the harness executes the
    saved actions it gets the saved observations back. An action the saved run did not take at that point is a
    change of the run (`diverged`): the replay stops there, as at a differing model request."""

    def __init__(self, spec: dict, events: list[dict]):
        from benchmarks.common import TaskSpec
        self.spec = TaskSpec(**{k: v for k, v in spec.items() if k in TaskSpec.__dataclass_fields__})
        self.saved = [e for e in events if e.get("type") == "step" and not e.get("own")]
        self.done_last, self.bl = False, None
        self.i, self.diverged, self.at, self.view = 0, False, None, None

    def reset(self):
        return self.spec

    def step(self, tool, args):
        from benchmarks.common import StepResult
        key = lambda t, a: (t, json.dumps(a, sort_keys=True, default=str))  # noqa: E731
        if self.i >= len(self.saved) or key(tool, args) != key(self.saved[self.i].get("tool"), self.saved[self.i].get("args")):
            if not self.diverged:  # the first change (a harness may catch the stop and go on)
                self.diverged, self.at = True, self.bl.i if self.bl is not None else None
                was = self.saved[self.i] if self.i < len(self.saved) else {}
                self.view = (f"executed action {self.i}: {tool} {json.dumps(args, default=str)[:500]} (the saved run "
                             f"executed: {was.get('tool')} {json.dumps(was.get('args'), default=str)[:300]})")
            raise DryStop(f"executed action {self.i} differs from the saved run")
        e = self.saved[self.i]
        self.i += 1
        return StepResult(str(e.get("observation") or ""), done=self.done_last and self.i == len(self.saved))

    def evaluate(self):
        return False, {}

    def close(self):
        pass


def _steps(events: list[dict]) -> list:
    return [(e.get("tool"), json.dumps(e.get("args"), sort_keys=True, default=str)) for e in events
            if e.get("type") == "step"]


def _has_checks(src: dict) -> bool:
    """Whether the saved run holds auxiliary model calls (a reference made before I-27 is then remade)."""
    try:
        return any(e.get("type") == "llm" and not agent_turn(e) for e in V.load_events(src["trajectory_path"]))
    except Exception:
        return True


def _atomic_write(f: Path, text: str) -> None:
    """Shared caches (references, dry-replay memos) may be written by two runs at once: never leave a half file."""
    tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, f)


def reference(bench: str, split: str, src: dict, src_root, cache: Path) -> dict:
    """Request hashes of a saved run under the harness that produced it: {"hashes": [...], "faithful": bool}.
    `faithful` is False when the replay does not reproduce the saved run's actions and observations (the
    environment is not deterministic for this run): such a run cannot be forked."""
    f = cache / f"{V._fid(src['trajectory_path'])}.json"
    if f.exists():
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if d.get("volatile", False) == VOLATILE and "prefix" in d and \
                    ("checks" in d or not CHECK_REPLAY or not _has_checks(src)) and \
                    (CHECK_REPLAY or not d.get("checks")):  # made under the same comparison (I-27 on or off)
                return d
        except Exception:
            pass
    ev = V.load_events(src["trajectory_path"])
    bl = DiffLLM(None, ev)
    res = C.adapter(bench).run_episode(src["task_id"], harness(src_root), bl, split=split,
                                       run_tag=f"ref_{V._fid(src['trajectory_path'])}_p{os.getpid()}")  # own path per run
    new = V.load_events(res.trajectory_path)
    obs = lambda evs: [volatile_norm(str(e.get("observation"))) for e in evs if e.get("type") == "step"]  # noqa: E731
    ok = not res.error and bl.i == len(bl.saved) and _steps(new) == _steps(ev) and obs(new) == obs(ev)
    out = {"hashes": bl.hashes, "checks": bl.check_hashes, "faithful": bool(ok), "error": res.error, "volatile": VOLATILE,
           "prefix": len(bl.saved) if ok else min(len(bl.hashes), faithful_prefix(new, ev))}
    # An error may be the environment's (a missing service), not the run's: judge it again next time. An overrun is the
    # replay's own finding (the run is not reproduced): kept, as any unfaithful reference is.
    if not res.error or bl.overrun:
        cache.mkdir(parents=True, exist_ok=True)
        _atomic_write(f, json.dumps(out))
    return out


def run_diff(bench: str, split: str, srcs: list[dict], root, src_root, client, tag: str, out: Path | None,
             cache: Path, k: int = 0, workers: int = 4, label: dict | None = None, dry: bool = False,
             lookahead: int = 0) -> list[dict]:
    """One branch (index k) of every saved run in `srcs` under the harness at `root`. `dry=True` stops at the
    divergence point: no model call, records only carry `branched` / `fork_call` / `terminal`. A source with
    `fork_at` (v18) is forked at that agent call even where the harness would send the same request: with
    `root` = `src_root` this resamples the run from the state it was in at that call. `lookahead` > 0 (I-17): each
    branch stops at its `lookahead`+1-th agent call past the divergence point, before any verdict: its record keeps
    the steps it made (b4_oracle.lookahead scores their progress); success is False and means nothing."""
    if bench == "mixed":  # one call per benchmark, each in its own interpreter (baselines/mixed_exec.py)
        from baselines import mixed_exec as X
        return X.run_diff(split, srcs, root, src_root, client, tag, out, cache, k=k, workers=workers, label=label,
                          dry=dry, lookahead=lookahead)
    ad = C.adapter(bench)
    done = {}
    if out is not None and V.B.RESUME and out.exists() and not dry:
        for line in out.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get("fork_of") and str(rec.get("run_tag", "")).startswith(tag + "_k") and not rec.get("error"):
                done[rec["run_tag"]] = rec

    def one(src):
        run_tag = f"{tag}_{'dry' if dry else 'k' + str(k)}_{V._fid(src['trajectory_path'])}"
        if run_tag in done:
            return done[run_tag]
        ref = reference(bench, split, src, src_root, cache)
        base = {"task_id": src["task_id"], "split": split, "run_tag": run_tag, "root": str(root), **(label or {}),
                "fork_of": src["trajectory_path"], "src_success": bool(src["success"]), "k": k}
        lim = None if ref["faithful"] else ref.get("prefix", 0) if PREFIX else 0
        unforkable = {**base, "success": bool(src["success"]), "branched": False, "unfaithful": True, "error": None,
                      **({"ref_error": str(ref["error"])[:300]} if ref.get("error") else {})}
        if lim == 0:
            return unforkable
        ev = V.load_events(src["trajectory_path"])
        bl = DiffLLM(client, ev, ref["hashes"], dry=dry, limit=lim, force_at=src.get("fork_at"),
                     live_max=lookahead or None, checks=ref.get("checks"))
        t0 = time.time()
        spec = task_spec(bench, split, src["task_id"], cache) if dry and REPLAY_ENV else None
        renv = None
        if spec is not None:  # no environment: the saved observations are served back
            from benchmarks.common import run_with_env
            renv = ReplayEnv(spec, ev)
            renv.bl = bl
            d = json.loads(Path(src["trajectory_path"]).read_text(encoding="utf-8"))
            renv.done_last = (d.get("outcome") or {}).get("stopped") == "done" if isinstance(d.get("outcome"), dict) else False
            res = run_with_env(bench, src["task_id"], lambda: renv, harness(root), bl, run_tag=run_tag)
        else:
            res = ad.run_episode(src["task_id"], harness(root), bl, split=split, run_tag=run_tag)
        if renv is not None and renv.diverged and (bl.fork_call is None or renv.at <= bl.fork_call) and \
                (lim is None or renv.at < lim):  # the edit changed an executed action first (inside the prefix)
            bl.live, bl.fork_call, bl.beyond = True, renv.at, False
        if bl.beyond or (lim is not None and not bl.live):  # no divergence inside the repeatable prefix
            return {**unforkable, "beyond_prefix": bl.beyond, "prefix": lim}
        err = None if (dry or lookahead) and bl.live else res.error
        same = not bl.live and not err and bl.i == len(bl.saved) and _steps(V.load_events(res.trajectory_path)) == _steps(ev)
        if not same and not bl.live and not err and not dry and not lookahead:  # ended differently: judge it
            bl = DiffLLM(client, ev, ref["hashes"], judge=True, checks=ref.get("checks"))
            res = ad.run_episode(src["task_id"], harness(root), bl, split=split, run_tag=run_tag)
            err = res.error
        rec = {**dataclasses.asdict(res), **base, "error": err, "wall_s": round(time.time() - t0, 1),
               "model": getattr(client, "model", None), "branched": not same and not err, "fork_call": bl.fork_call, "live": bool(bl.live),
               "replayed": bl.i, "n_saved": len(bl.saved),
               "fork_view": (renv.view if renv is not None and renv.diverged and renv.at == bl.fork_call else bl.view)
               if dry else None,
               "tokens_replayed": sum(int(e.get("pt") or 0) + int(e.get("ct") or 0)
                                      for e in bl.saved[:bl.i] + bl.saved_checks[:bl.j]),
               # terminal: the candidate continues after the saved run's last response, or ends differently with
               # every request identical: the saved run's outcome from the divergence state is certain
               "terminal": bool(not same and not err and (not bl.live or bl.fork_call >= len(bl.saved))),
               **({"lookahead": lookahead, "live_calls": bl.n_live} if lookahead else {})}
        if same or dry:  # unchanged: this is the saved run (the judge is not re-asked)
            rec["success"] = bool(src["success"])
        if out is not None and not dry:
            write(rec)
        return rec

    def write(rec):
        C.append_jsonl(out, rec)
        print(f"    [{rec['run_tag']}] {rec['task_id'][:40]:40s} ok={rec['success']} was={rec['src_success']} "
              f"branched={rec['branched']} at={rec['fork_call']}/{rec['n_saved']} tok={rec.get('tokens')} "
              f"err={(rec.get('error') or '')[:60]}", flush=True)

    memo = _dry_memo(root, src_root, split, srcs, cache) if dry and V.B.RESUME else None
    if memo is not None and memo.exists():
        try:
            return json.loads(memo.read_text(encoding="utf-8"))
        except Exception:
            pass
    procs = min(C.AW_PROCS, workers, len(srcs))
    # An AppWorld episode needs the main thread (its time limit is a signal): off it, a fork runs in a child process
    # on slots of this thread's own, so threads that fork at once never share an AppWorld experiment directory.
    off_main = threading.current_thread() is not threading.main_thread()
    if bench == "appworld" and not dry and (procs > 1 or (off_main and procs == 1)):  # baselines/episode_proc.py
        from baselines import episode_proc as P
        run_tag = lambda s: f"{tag}_k{k}_{V._fid(s['trajectory_path'])}"  # noqa: E731 - as in one()
        todo = [s for s in srcs if run_tag(s) not in done]
        got = P.pmap([{"kind": "fork", "bench": bench, "split": split, "root": str(root), "label": label,
                       "client": P.client_spec(client),
                       "fork": {"src": s, "src_root": str(src_root), "tag": tag, "cache": str(cache), "k": k,
                                "lookahead": lookahead}}
                      for s in todo], procs, base=_thread_slot() if off_main else 0) if todo else []
        res = {}
        for s, rec in zip(todo, got):
            if rec is not None:
                if "replayed" in rec and out is not None:  # a run was made (not an unforkable source)
                    write(rec)
                res[s["trajectory_path"]] = rec
        recs = [res.get(s["trajectory_path"]) or one(s) for s in srcs]  # cached, or a child left no result
    elif bench == "appworld" or workers <= 1:
        recs = [one(s) for s in srcs]
    else:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            recs = list(ex.map(one, srcs))
    if memo is not None and not any(x.get("error") or x.get("ref_error") for x in recs):  # as reference(): no error kept
        memo.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(memo, json.dumps(recs, default=str))
    return recs


_SLOT = threading.local()
_SLOTS = itertools.count(1)


def _thread_slot() -> int:
    """The first AppWorld experiment slot of this thread's own block of 100 (the main thread's block is 0)."""
    if not hasattr(_SLOT, "base"):
        _SLOT.base = 100 * next(_SLOTS)
    return _SLOT.base


def _dry_memo(root, src_root, split, srcs, cache: Path) -> Path:
    """A dry replay calls no model and is a function of the two harnesses' code and the saved runs: on resume it is
    read back instead of recomputed (keyed by content, so a rewritten candidate is replayed again)."""
    key = hashlib.sha1(json.dumps([C.tree_hash(Path(root)), C.tree_hash(Path(src_root)), split,
                                   [s["trajectory_path"] for s in srcs]] + (["i27"] if CHECK_REPLAY else []))
                       .encode("utf-8")).hexdigest()[:20]
    return Path(cache).parent / "dry_memo" / f"{key}.json"


def divergence_map(recs: list[dict]) -> dict:
    """What an edit touches, from a dry replay: coverage, where it first matters, and on which runs."""
    ok = [x for x in recs if not x.get("unfaithful") and not x.get("error")]
    b = [x for x in ok if x["branched"]]
    pos = sorted((x["fork_call"] if x.get("fork_call") is not None else x["n_saved"]) / max(1, x["n_saved"]) for x in b)
    fail = [x for x in ok if not x["src_success"]]
    good = [x for x in ok if x["src_success"]]
    return {"n": len(ok), "unfaithful": sum(1 for x in recs if x.get("unfaithful")),
            "errors": sum(1 for x in recs if x.get("error")),
            "touched": len(b), "coverage": round(len(b) / max(1, len(ok)), 3),
            "terminal": sum(1 for x in b if x["terminal"]),
            "at_first_call": sum(1 for x in b if x.get("fork_call") == 0),
            "median_position": round(pos[len(pos) // 2], 2) if pos else None,
            "touched_failing": round(sum(1 for x in fail if x["branched"]) / max(1, len(fail)), 3),
            "touched_passing": round(sum(1 for x in good if x["branched"]) / max(1, len(good)), 3)}


def estimate(srcs: list[dict], recs: list[dict]) -> dict:
    """Score of the edited harness on the saved runs: untouched runs keep their outcome, touched runs take the mean
    of their branches. Paired tallies per branch and per saved run."""
    by: dict[str, list] = {}
    for x in recs:
        if x.get("branched") and not x.get("error"):
            by.setdefault(x["fork_of"], []).append(x)
    base = sum(bool(s["success"]) for s in srcs) / max(1, len(srcs))
    est, tw, tl, allb = 0.0, 0, 0, []
    for s in srcs:
        b = by.get(s["trajectory_path"], [])
        m = sum(1 for x in b if x["success"]) / len(b) if b else float(bool(s["success"]))
        est += m
        tw += m > float(bool(s["success"]))
        tl += m < float(bool(s["success"]))
        allb += b
    t = V.tally(allb)
    n = max(1, len(srcs))
    return {"base": round(base, 4), "est": round(est / n, 4), "gain": round(est / n - base, 4), "n": len(srcs),
            "touched": len(by), "task_wins": tw, "task_losses": tl, "task_p": round(V.sign_p(tw, tl), 4),
            "branch": {k: t[k] for k in ("W", "L", "n", "p", "Wt", "Lt")},
            "errors": sum(1 for x in recs if x.get("error")), "tokens": sum(x.get("tokens") or 0 for x in recs)}
