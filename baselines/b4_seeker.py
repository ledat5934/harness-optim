"""I-85 SEARCH-AGENT LAB: an agent that writes the agent behind the harness's `search` tool.

I-76 lets the pipeline write a search tool, but that tool is a plain function: it cannot read, ask again or judge what it found, and it was scored on
stored queries, so the best scores went to tools that merely listed more documents. Here the module may call the fixed model itself,

    def search(query, question, state, corpus, data, chat, chat_many) -> [{"docid", "snippet"[, "score"]}]     # and optionally
    def prepare(corpus) -> data              # built once, before any run
    DESCRIPTION = "..."                      # what the model is told about the tool

and a trial is a set of complete runs of the starting harness with it. A fixed last step (a part that I-77 found) gives the final answer from what
the runs read; the share of right answers is the score. The delivered harness is the host harness plus `search_agent.py`.

`prepare` may build rankings of its own (`corpus.index`, as in I-89); the parent builds and searches them, and what `prepare` returned is kept on disk.

Every run has a process of its own, forked from one that has loaded the module and prepared its data. It holds no key, no label and no index: the
parent answers its requests (ranking, texts, model calls) one by one, so a module that hangs or dies costs one call of one run.

The prompt says what may be written, how to investigate and how it is measured. It names no mechanism and no result of ours.
"""
from __future__ import annotations

import gc
import io
import json
import os
import pickle
import re
import resource
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
import types
from pathlib import Path

from baselines import b4_tool as T
from benchmarks.common import StepResult, tool_arg, truncate

ROOT = Path(__file__).resolve().parents[1]
FILE = "search_agent.py"         # in a harness root; it takes the place of a `search_tool.py`
CALLS, RUN_CALLS = 8, 60          # model calls in one call of `search` / in one run of the agent
CODE_CALLS = 60                  # model calls of one analysis program
AHEAD = 50   # documents sent along when a program walks through the collection
CALL_S, PREPARE_S, CODE_S = 60, 1800, 900   # the program's own time, without the model's
MAX_MEM = 3 * 2 ** 30
MAX_CHARS = 600000               # characters of one request to the model
SIGNATURE = r"^def search\(\s*query\s*,\s*question\s*,\s*state\s*,\s*corpus\s*,\s*data\s*,\s*chat\s*,\s*chat_many\s*\)"
BASE = '''def search(query, question, state, corpus, data, chat, chat_many):
    return [{"docid": d, "score": score, "snippet": corpus.text(d)[:2000]} for d, score in corpus.rank(query, 5)]
'''


class Dead(RuntimeError):
    pass


class CallCap(RuntimeError):
    pass


class _Late(BaseException):  # a module's `except Exception` does not stop it
    pass


def check(src: str, imports, lint=lambda s: None, docids=()) -> str:
    """Why a module is refused, or ''."""
    why = T.check(src, imports, lint, docids)
    return why or ("" if re.search(SIGNATURE, src, re.M) else "`search` must take (query, question, state, corpus, data, chat, chat_many)")


# ---------------------------------------------------------------- both ends of a line of JSON messages
class Link:
    def __init__(self, sock, timeout=None):
        sock.settimeout(timeout)
        self.sock, self.buf = sock, b""

    def put(self, d):
        try:
            self.sock.sendall(json.dumps(d).encode() + b"\n")
        except (OSError, ValueError):
            raise Dead("the program's process ended (more memory than allowed?)") from None

    def get(self):
        while b"\n" not in self.buf:
            try:
                x = self.sock.recv(1 << 20)
            except TimeoutError:
                raise Dead("the program does not answer") from None
            except OSError:
                x = b""
            if not x:
                raise Dead("the program's process ended (more memory than allowed?)")
            self.buf += x
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line)

    def close(self):
        self.sock.close()


# ---------------------------------------------------------------- the program's side
class Clock:
    """The program's own time: requests to the parent stop it; time for the collection is charged afterwards, the model's is not. It never goes off
    inside an exchange of messages, so an answer that is still on the way cannot be taken for the next one."""

    def start(self, seconds):
        def late(*_):
            raise _Late(f"took longer than {seconds} s")
        signal.signal(signal.SIGALRM, late)
        self.total = self.left = seconds
        self._go()

    def _go(self):
        self.t0 = time.time()
        signal.setitimer(signal.ITIMER_REAL, max(self.left, 0.001), 1.0)  # again every second, should the module catch it

    def stop(self):
        signal.setitimer(signal.ITIMER_REAL, 0)
        self.left -= time.time() - self.t0
        return self.total - self.left

    def away(self, f, charged):
        self.stop()
        t0 = time.time()
        try:
            return f()
        finally:
            if charged:
                self.left -= time.time() - t0
            self._go()


def _messages(m) -> list[dict]:
    """A malformed request is an error of the program here, not one of the gateway later."""
    m = [{"role": "user", "content": m}] if isinstance(m, str) else [{"role": x["role"], "content": x["content"]} for x in m]
    if not m or any(x["role"] not in ("system", "user", "assistant") or not isinstance(x["content"], str) for x in m):
        raise ValueError("a message needs a role (system, user, assistant) and a text")
    if sum(len(x["content"]) for x in m) > MAX_CHARS:
        raise ValueError(f"more than {MAX_CHARS} characters in one request")
    return m


def _where(e) -> str:
    """The error with the line of the program that led to it."""
    at = [f for f in traceback.extract_tb(e.__traceback__) if f.filename in ("search_agent", "analysis")]
    return f"{type(e).__name__.strip('_')}: {e}"[:300] + (f" (line {at[-1].lineno}, in {at[-1].name})" if at else "")


class Ranking:
    """A ranking the program built; it lives with the parent."""
    ask = None

    def __init__(self, path):
        self.path = path

    def rank(self, query, k=5, k1=0.9, b=0.4):
        return [tuple(x) for x in Ranking.ask({"irank": [self.path, str(query), int(k), float(k1), float(b)]})]


class Worker:
    """What a program sees of the world."""

    def __init__(self, link):
        self.link, self.clock, self.calls, self.rest = link, Clock(), 0, float("inf")
        ask = lambda d, charged=True: self.clock.away(lambda: self._ask(d), charged)
        self.corpus = T.Corpus(lambda q, k=5: [tuple(x) for x in ask({"rank": [str(q), int(k)]})], self.text, self.ids, T._no_index)
        self.asked, self.at, self.last, self.near = ask, {}, -1, {}
        Ranking.ask, self.made = staticmethod(ask), []

        def index(items):
            for x in T.batches(items, 1000):
                ask({"index": x})
            self.made.append(ask({"index": None}))
            return Ranking(self.made[-1])
        self.index = index

        def many(batch, temperature=None, max_tokens=None):
            batch = [_messages(m) for m in batch]
            left = min(self.calls, self.rest)
            if len(batch) > left:
                raise CallCap(f"more model calls than allowed ({left} left, {len(batch)} asked for)")
            self.calls, self.rest = self.calls - len(batch), self.rest - len(batch)
            return [types.SimpleNamespace(content=x) for x in ask({"chat": batch, "temperature": temperature, "max_tokens": max_tokens}, False)] if batch else []
        self.many, self.one = many, lambda m, temperature=None, max_tokens=None: many([m], temperature, max_tokens)[0]

    def ids(self):
        self.order = self.asked({"ids": 1})
        self.at, self.last = {str(d): i for i, d in enumerate(self.order)}, -1
        return iter(self.order)

    def text(self, d):
        """One document; a program that walks through the collection in order gets the next ones along with it."""
        d = str(d)
        if d in self.near:
            self.last = self.at[d]
            return self.near[d]
        i = self.at.get(d)
        if i is None or i != self.last + 1:
            self.last = -2 if i is None else i
            return self.asked({"text": d})
        some = [str(x) for x in self.order[i:i + AHEAD]]
        self.near, self.last = dict(zip(some, self.asked({"texts": some}))), i
        return self.near[d]

    def _ask(self, d):
        self.link.put(d)
        r = self.link.get()
        if "raise" in r:
            raise RuntimeError(r["raise"])
        return r["v"]

    def run(self, seconds, calls, f):
        """(value, error, own seconds)"""
        self.calls, v, err = calls, None, ""
        try:
            self.clock.start(seconds)
            v = f()
        except Dead:
            raise
        except (Exception, _Late) as e:
            err = _where(e)
        for _ in range(3):  # the alarm can go off once more while it is being switched off
            try:
                return v, err, round(self.clock.stop(), 3)
            except _Late as e:
                err = err or f"Late: {e}"
        return v, err or "Late", float(seconds)


def _load(src, w, cache=None):
    """(names of the module, what `prepare` returned, error). `cache`: file for the latter; it holds while the indexes built with it exist."""
    ns: dict = {}
    f = cache and cache.with_suffix(".seek")
    if f and f.exists():
        made, data = pickle.loads(f.read_bytes())
        if all(Path(x).exists() for x in made):
            for x in made:
                os.utime(x)
            return ns, data, w.run(PREPARE_S, 0, lambda: exec(compile(src, "search_agent", "exec"), ns))[1]
    if f:
        f.unlink(missing_ok=True)  # until the new indexes are complete nobody may take a part of them for the whole
    w.corpus.index = w.index
    data, err, _ = w.run(T.INDEX_S if T.builds(src) else PREPARE_S, 0,
                         lambda: (exec(compile(src, "search_agent", "exec"), ns), ns["prepare"](w.corpus) if "prepare" in ns else None)[1])
    w.corpus.index = T._no_index
    if f and w.made and not err:  # what is quick to prepare is prepared again
        try:
            tmp = f.with_suffix(f".{os.getpid()}")
            tmp.write_bytes(pickle.dumps((w.made, data)))
            tmp.rename(f)
        except Exception as e:  # every process prepares for itself
            print(f"not kept: {type(e).__name__}", file=sys.stderr)
    return ns, data, err


def _serve(w, ns, data):
    """One run of the agent."""
    state: dict = {}
    w.rest = RUN_CALLS
    while True:
        m = w.link.get()
        hits, err, s = w.run(CALL_S, CALLS, lambda: T.clip(ns["search"](m["q"], m["question"], state, w.corpus, data, w.one, w.many)))
        w.link.put({"done": {**({"error": err} if err else {"hits": hits}), "s": s}})


def _analysis(w, job):
    old, sys.stdout = sys.stdout, io.StringIO()
    w.corpus.index = w.index
    ns = {"corpus": w.corpus, "examples": job["examples"], "chat": w.one, "chat_many": w.many}
    _, err, _ = w.run(CODE_S, CODE_CALLS, lambda: exec(compile(job["code"], "analysis", "exec"), ns))
    t, sys.stdout = sys.stdout.getvalue(), old
    w.link.put({"done": {"text": (t[:9000] + ("\n[cut]" if len(t) > 9000 else "") + ("\n" + err if err else ""))[:10000]}})


def main(fd):
    """argv: a control socket. Every message on it carries one end of a new line; the first is the job, each later one a run."""
    ctl = socket.socket(fileno=fd)
    take = lambda: socket.recv_fds(ctl, 1, 1)[1]
    resource.setrlimit(resource.RLIMIT_AS, (MAX_MEM, MAX_MEM))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    w = Worker(Link(socket.socket(fileno=take()[0])))
    job = w.link.get()
    if "code" in job:
        return _analysis(w, job)
    ns, data, err = _load(job["src"], w, Path(job["cache"]) if job.get("cache") else None)
    w.link.put({"done": {"failed": err} if err else {"ready": 1}})
    signal.signal(signal.SIGCHLD, signal.SIG_IGN)
    gc.freeze()
    while True:
        fds = take()
        if not fds:
            return
        if os.fork() == 0:
            ctl.close()
            try:
                _serve(Worker(Link(socket.socket(fileno=fds[0]))), ns, data)
            except BaseException:  # the run is over, or the parent is gone
                pass
            os._exit(0)
        os.close(fds[0])


# ---------------------------------------------------------------- the parent's side
_OPEN: dict = {}


def _ranked(path, *a):
    if Path(path).parent != T.DATA:
        raise ValueError("no such ranking")
    return _OPEN.setdefault(path, T.Index(path)).rank(*a)


def serve(link: Link, corpus, chat, folder=None) -> dict:
    """Answers the program's requests until it is done. A fault of the gateway is raised here: it is not a result of the program.
    `folder`: where the program's own indexes go."""
    build, made, n = None, [], [0]

    def index(pairs):
        nonlocal build
        if build is None:
            build = T.Builder(Path(f"{folder}_ix{len(made)}"), made, n)
            _OPEN.pop(str(build.path), None)
        if pairs is not None:
            return build.add(pairs)
        b, build = build, None
        return b.end().path

    while True:
        m = link.get()
        if "done" in m:
            return m["done"]
        try:
            v = (corpus.rank(*m["rank"]) if "rank" in m else corpus.text(m["text"]) if "text" in m else [corpus.text(d) for d in m["texts"]] if "texts" in m else list(corpus.ids()) if "ids" in m
                 else _ranked(*m["irank"]) if "irank" in m else index(m["index"]) if "index" in m else chat(m["chat"], m["temperature"], m["max_tokens"]))
        except Exception as e:
            if type(e).__name__ in ("LLMError", "BudgetExceeded"):
                raise
            link.put({"raise": f"{type(e).__name__}: {e}"[:300]})
        else:
            link.put({"v": v})


def _no_model(*_):
    raise CallCap("no model calls here")


class Proc:
    """The process that has loaded a module; `run()` is a line to a copy of it that serves one run of the agent."""

    def __init__(self, job: dict, corpus, chat=_no_model):
        self.lock = threading.Lock()
        self.ctl, other = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        null = subprocess.DEVNULL
        self.p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "baselines.b4_seeker", str(other.fileno())], pass_fds=[other.fileno()], stdin=null,
                                  stdout=null, stderr=null, cwd=ROOT, env={k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASS", k)})
        other.close()
        big = T.builds(job.get("src") or job["code"])
        if big:  # a build makes very many short calls and waits for the interpreter after each; the runs of other modules go on beside it
            sys.setswitchinterval(5e-4)
        self.folder = T.DATA / (T.cache_of(job["src"]).stem + "s" if "src" in job else f"run{self.p.pid}")
        kept = self.folder.with_suffix(".seek")
        if big and "src" in job:
            job = {**job, "cache": str(kept)}
        self.corpus, link = corpus, self.run((T.INDEX_S if big else PREPARE_S) + 300)
        try:
            with T.alone(big and "src" in job and not kept.exists()):
                link.put(job)
                self.first = serve(link, corpus, chat, self.folder)
        except BaseException:
            self.close()
            raise
        finally:
            link.close()
        if "failed" in self.first:
            self.close()
            raise Dead(f"the module could not be prepared: {self.first['failed']}")

    def run(self, timeout=CALL_S + 120) -> Link:
        a, b = socket.socketpair()
        with self.lock, b:
            try:
                socket.send_fds(self.ctl, [b"x"], [b.fileno()])
            except OSError:
                a.close()
                raise Dead("the program's process ended") from None
        return Link(a, timeout)

    def close(self):
        self.p.kill()
        self.p.wait()
        self.ctl.close()
        if self.folder.name.startswith("run"):  # of an analysis program
            for x in T.DATA.glob(self.folder.name + "_ix*"):
                shutil.rmtree(x, ignore_errors=True)


_LIVE: dict[str, Proc] = {}
IDLE_S = 1800  # seconds without a run after which a module may be ended to free its disk space; the next run starts it again
_ONE: dict[str, threading.Lock] = {}
_LOCK = threading.Lock()


def _rest(now=None):
    """Ends the modules that no run has asked for `IDLE_S` and whose indexes were removed to make room: open here, those still fill the disk."""
    now = now or time.time()
    for src, p in list(_LIVE.items()):
        one, name = _ONE[src], p.folder.name + "_ix"
        opened = [x for x in list(_OPEN) if Path(x).name.startswith(name)]
        if now - p.used < IDLE_S or not opened or all(Path(x).is_dir() for x in opened) or not one.acquire(blocking=False):
            continue
        try:
            _LIVE.pop(src, None)
            p.close()
            for x in opened:
                _OPEN.pop(x).close()
        finally:
            one.release()


def live(src: str, corpus=None) -> Proc:
    with _LOCK:
        one = _ONE.setdefault(src, threading.Lock())
    with one:  # a lock for each module: preparing one may take many minutes, and the runs of the others go on meanwhile
        p = _LIVE.get(src)
        if p is None or p.p.poll() is not None:
            _rest()
            if corpus is None:
                build(src)
            p = Proc({"src": src}, corpus or T.bcp_corpus())
            for x in map(str, T.DATA.glob(p.folder.name + "_ix*")):  # another process may remove them before the first search
                _OPEN.setdefault(x, T.Index(x)).open()
            _LIVE[src] = p
        p.used = time.time()
        return p


def build(src: str):
    """The indexes of a module are built by a process of its own: beside the runs of other modules, the very many short calls of a build would each
    wait for the interpreter. Without a result (the machine ended it) the caller builds them itself."""
    folder = T.DATA / (T.cache_of(src).stem + "s")
    if not T.builds(src) or folder.with_suffix(".seek").exists() and list(T.DATA.glob(folder.name + "_ix*")):
        return
    r = subprocess.run([sys.executable, "-W", "ignore", "-m", "baselines.b4_seeker", "build"], input=src, text=True, capture_output=True, cwd=ROOT)
    why = next((json.loads(x[7:]) for x in r.stdout.splitlines() if x.startswith("FAILED ")), "")
    if why:
        raise Dead(why)


def _build():
    try:
        Proc({"src": sys.stdin.read()}, T.bcp_corpus()).close()
    except Dead as e:
        print("\nFAILED " + json.dumps(str(e)), flush=True)
    sys.stdout.flush()
    os._exit(0)


def analyse(code: str, examples: list[dict], chat, corpus=None) -> str:
    """Output of a program of the agent that studies the collection and the stored queries; it may call the model."""
    try:
        p = Proc({"code": code, "examples": examples}, corpus or T.bcp_corpus(), asker(chat, "b4:analysis"))
    except Dead as e:
        return f"stopped: {e}"
    p.close()
    return p.first["text"]


def asker(chat, tag, seen=lambda messages, r: None, client=None):
    """chat(batch, temperature, max_tokens) -> texts, over the client's `chat`; in turn while `client` serves the saved answers of a stored run"""
    from llm import pooled

    def many(batch, temperature, max_tokens):
        one = lambda m: chat(m, tag=tag, temperature=temperature, max_tokens=max_tokens)
        out = [one(m) for m in batch] if getattr(client, "live", None) is False else pooled(one, batch)
        for m, r in zip(batch, out):
            seen(m, r)
        return [r.content or "" for r in out]
    return many


# ---------------------------------------------------------------- a harness that owns a search agent
class Seats:
    """An execution setting, it changes no run: at most SEEK_SEATS runs of this process have a copy of a program at a time (a copy may take half a
    gigabyte), and none is started while less than SEEK_MIN_MB of memory is free, unless it would be the only one. No limit without SEEK_SEATS."""

    def __init__(self, free=None):
        self.used, self.last, self.cond, self.free = 0, 0.0, threading.Condition(), free or self.available

    @staticmethod
    def available() -> float:
        return next(int(x.split()[1]) for x in open("/proc/meminfo") if x.startswith("MemAvailable")) / 1024

    def may(self) -> bool:
        n = int(os.environ.get("SEEK_SEATS") or 0)
        if not n or not self.used:
            return True
        low = float(os.environ.get("SEEK_MIN_MB", "2500"))
        return self.used < n and self.free() > low and (self.free() > 2 * low or time.time() - self.last > 5)   # a new copy needs some seconds to grow

    def take(self):
        with self.cond:
            while not self.may():
                self.cond.wait(2)
            self.used, self.last = self.used + 1, time.time()

    def give(self):
        with self.cond:
            self.used -= 1
            self.cond.notify_all()


SEATS = Seats()


class SeekEnv:
    """The environment with `search` answered by the harness's own search agent. A call that raises is answered by the original tool."""

    def __init__(self, env, src, task, llm, rec, proc=None):
        self.env, self.src, self.task, self.rec, self.line, self.proc = env, src, task, rec, None, proc or (lambda: live(src))
        self.n, self.log = {"tool_calls": 0, "tool_errors": 0, "tool_llm_calls": 0, "tool_llm_tokens": 0}, []
        self.chat = asker(llm.chat, f"h:{task.benchmark}:check", self._seen, llm)

    def _seen(self, messages, r):
        self.n["tool_llm_calls"] += 1
        self.n["tool_llm_tokens"] += r.prompt_tokens + r.completion_tokens
        self.log.append(["\n".join(str(m.get("content")) for m in messages), r.content or ""])
        if self.rec is not None:
            self.rec.llm(r, step=getattr(self.rec, "steps", 0), check="search_agent")

    def ask(self, q) -> dict:
        try:
            p = self.proc()
            if self.line is None:
                SEATS.take()
                try:
                    self.line = p.run()
                except BaseException:
                    SEATS.give()
                    raise
            self.line.put({"q": q, "question": self.task.instruction})
            r = serve(self.line, p.corpus, self.chat)
            bad = next((h["docid"] for h in r.get("hits") or [] if p.corpus.text(h["docid"]) is None), None)
            return r if bad is None else {"error": f"ValueError: the collection has no document {bad[:40]!r}", "s": r["s"]}
        except Dead as e:
            self.close()  # the next call gets a new copy, with an empty state
            return {"error": str(e)}
        except BaseException:
            self.close()
            raise

    def step(self, tool, args):
        q = tool_arg(args, "query", "q", "search_query") if tool == "search" else None
        if q is None:
            return self.env.step(tool, args)
        self.n["tool_calls"] += 1
        self.log = []
        r = self.ask(str(q))
        if self.rec is not None:
            self.rec.note("search_agent", query=str(q), calls=[[m[-6000:], a[:6000]] for m, a in self.log], s=r.get("s"), error=r.get("error", ""))
        if "error" in r:
            self.n["tool_errors"] += 1
            return self.env.step(tool, args)
        if self.rec is not None:
            self.rec.mark = {"own": True}   # the environment was not asked: a replay must not look for its answer there
        return StepResult(T.render(r["hits"]))

    def close(self):
        if self.line is not None:
            self.line.close()
            self.line = None
            SEATS.give()


def attach(root, task, env, llm, rec):
    """The environment for a run of the harness `root`, or None if it has no search agent; the tool's description is replaced in `task`."""
    f = Path(root) / FILE
    if not f.exists():
        return None
    src = f.read_text(encoding="utf-8")
    d = T.description(src)
    if d:
        task.tools = [{**t, "function": {**t["function"], "description": d}} if t["function"]["name"] == "search" else t for t in task.tools]
    return SeekEnv(env, src, task, llm, rec)


def root_of(src: str, dest: Path, parent: Path) -> Path:
    """`parent` with the search agent in the place of its search tool."""
    from baselines import common as C
    f = dest / FILE
    if not (f.exists() and f.read_text(encoding="utf-8") == src):
        C.new_candidate(dest, parent, {"method": "search_agent"})
        (dest / T.FILE).unlink(missing_ok=True)
        f.write_text(src, encoding="utf-8")
    return dest


# ---------------------------------------------------------------- what a run read
def reading(path, evidence, answer) -> dict:
    """Of one stored run: was an evidence document / the reference answer in the text the model could read, and what did the search agent spend?"""
    from baselines.b4_milestone import MIN_CHARS, norm
    ev, ref, at, met = set(evidence), norm(answer), 0, 0
    n = {"searches": 0, "inner": 0, "errors": 0, "error": ""}
    i = 0
    for e in json.loads(Path(path).read_text(encoding="utf-8"))["events"]:
        if e["type"] == "search_agent":
            n["inner"] += len(e["calls"])
            n["errors"] += bool(e["error"])
            n["error"] = n["error"] or e["error"]
        if e["type"] != "step" or e["tool"] == "finish":
            continue
        i, text = i + 1, truncate(str(e.get("observation") or ""), T.READ)
        n["searches"] += e["tool"] == "search"
        at = at or (i if len(ref) >= MIN_CHARS and f" {ref} " in f" {norm(text)} " else 0)
        met = met or (i if set(re.findall(r'"docid": "([^"]+)"', text)) & ev else 0)
    return {**n, "at": at, "met": met, "known": len(ref) >= MIN_CHARS}


def measure(rows: list[dict]) -> dict:
    """rows: {"task", "ok", "own", "at", "met", "known", "searches", "inner", "errors"}; shares are means over tasks."""
    by: dict = {}
    for r in rows:
        by.setdefault(r["task"], []).append(r)
    m = lambda f, keep=lambda r: True: (lambda v: round(sum(v) / max(1, len(v)), 4))(
        [sum(f(r) for r in w) / len(w) for w in ([r for r in x if keep(r)] for x in by.values()) if w])
    n, s = max(1, len(rows)), sum(r["searches"] for r in rows)
    return {"runs": len(rows), "tasks": len(by),  "solved": m(lambda r: bool(r["ok"])), "own": m(lambda r: bool(r["own"])),
            "answer": m(lambda r: r["at"] > 0, lambda r: r["known"]), "met": m(lambda r: r["met"] > 0), "searches": round(s / n, 1),
            "inner": round(sum(r["inner"] for r in rows) / max(1, s), 1), "errors": round(sum(r["errors"] for r in rows) / max(1, s), 3),
            "error": next((r["error"] for r in rows if r["error"]), "")}


def line(s: dict) -> str:
    return (f"{s['solved']:.1%} of runs are right ({s['own']:.1%} with the answer the agent's loop wrote); the reference answer was in "
            f"the text the agent could read in {s['answer']:.0%}, an evidence document was listed there in {s['met']:.0%}; {s['searches']} searches per run, "
            f"{s['inner']} model calls per search, {s['errors']:.0%} of the searches raised ({s['runs']} runs of {s['tasks']} questions)"
            + (f"; {s['note']}" if s.get("note") else "") + (f"; first error: {s['error']}" if s["error"] else ""))


# ---------------------------------------------------------------- the agent
PROMPT = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. The agent answers questions by
searching a fixed collection of documents. You write what stands behind its `search` tool: a program that searches the collection and may itself
call the model. The agent's loop, its other tools, the questions and the model are not yours to change.

## The tools the agent has now
{tools}
The original `search` is this module:
```python
{base}```
{start}The harness lets the model read at most {read} characters of one result and cuts the middle out of a longer one. A run has at most {max_steps} tool calls.

## The agent's runs so far
{brief}

## What you write
A Python module with
```python
def search(query, question, state, corpus, data, chat, chat_many):
    ...
    return [{{"docid": ..., "snippet": ..., "score": ...}}, ...]   # score is optional
```
- `query`: the string the agent wrote. `question`: the task as the agent got it. `state`: a dict, empty at the start of a run of the agent and kept
  until the run ends.
- `corpus.rank(query, k)`: the original ranking function, a list of (docid, score), k at most 1000. `corpus.text(docid)`: the full text of a
  document or None. `corpus.ids()`: iterates over the ids of all {n_docs} documents (about {n_chars} characters each on average).
- `chat(messages, temperature=None, max_tokens=None)` calls the fixed model with a string or a list of chat messages and returns an object with
  `.content`. `chat_many(batch, temperature=None, max_tokens=None)` does several such calls at the same time and returns the list of their
  results. At most {calls} model calls in one call of `search` and {run_calls} in one run of the agent; one more raises. A reply is cut at `max_tokens` (default 2048). A request holds at most
  {max_chars} characters.
- Optional `def prepare(corpus)`: runs once before all runs; what it returns is `data`. At most {prepare_min} minutes, 3 GB of memory, no model calls.
- `corpus.index(items)`, in `prepare` only: builds a new ranking function of the same kind as the original one (BM25, the same analysis of
  the text) over texts of your own. `items` yields pairs (key, text) of strings; keys need not be unique. It returns an object with
  `.rank(query, k, k1=0.9, b=0.4)`: a list of (key, score), k at most 1000. It can be part of `data`, and there can be several of them.
  Together at most {index_n} million entries and {index_mb} MB on disk (an index takes about a sixth of the size of its texts); a `prepare` that uses it
  may take {index_min} minutes.
- Optional `DESCRIPTION = "..."`: replaces the description of the tool that the agent reads (at most 800 characters). The tool keeps its one
  argument, `query`.
- One result returns at most {show} characters of snippets; what is longer is cut off. A snippet is any text you choose; a `docid` must be one of the
  collection. A call may take {call_s} s besides the model's time. A call that raises is answered by the original tool.

## Rules
- It must work for any question about any such collection: no question content, no document ids, no names of particular things, no names of
  benchmarks. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access.

## Your laboratory
- `run_code(code)`: runs a program of yours and returns what it prints (at most 9000 characters, {code_min} minutes). In scope: `corpus` (with `index`), `chat`,
  `chat_many` (at most {code_calls} model calls) and `examples`, a list over {n_fit} training questions: {{"question": text, "runs": [[query, ...], ...],
  "evidence": [docid, ...]}}: the queries stored runs of the agent wrote for it, in order, and the documents known to hold the evidence. At most
  {codes} programs.
- `run_trial(name, idea, code)`: the official measurement. The agent runs once on each of the {n_fit} questions with your module. {last_step}After your
  last trial the best modules run a second time, and the best of those go on. A module that raises in the first three runs is sent back
  with the error; that is not a trial. {trials} trials.
- `show_run(trial, kind)`: one run of a trial: the question, every call with the model calls your module made and what it returned (shortened),
  and the answers. `trial` 0 shows runs without your module. `kind`: "wrong_unread" (wrong, the reference answer was in no result), "wrong_read" (wrong,
  although it was in a result), "right". At most {shows} per trial.
{pushed}{base_line}
The only goal is the share of runs that are right on other questions than these. Tokens and model calls cost nothing within the limits.
Differences of a few points between trials are noise; use what the runs show.
Investigate first. Use all {trials} trials, then answer in plain text what you learned."""
SHOWS = 5
PUSHED = "- After every trial you also get, without asking, how it compares question by question with the runs without your module, and some of its wrong runs.\n"


def context(ctx, max_steps=25) -> dict:
    """What `interface` needs, from the same facts as the interface of I-89."""
    return {k: ctx[k] for k in ("tools", "n_docs", "n_chars", "max_literal", "imports", "n_fit")} | {
        "start": "", "max_steps": max_steps, "base_line": "", "brief": "", "last_step": ""}


def fields() -> dict:
    return dict(shows=SHOWS, calls=CALLS, run_calls=RUN_CALLS, code_calls=CODE_CALLS, base=BASE, read=T.READ, show=T.SHOW, call_s=CALL_S,
                prepare_min=PREPARE_S // 60, code_min=CODE_S // 60, max_chars=MAX_CHARS, index_n=T.INDEX_N // 10 ** 6, index_mb=T.INDEX_MB, index_min=T.INDEX_S // 60)


def interface(ctx) -> str:
    """What may be written, without the laboratory: the same words for a baseline that gets the same right."""
    t = PROMPT.format(**ctx, trials=0, codes=0, pushed="", **fields())
    start, what = t.index("The original `search` is this module:"), t.index("## What you write")
    return t[start:t.index("## The agent's runs so far")] + t[what + len("## What you write\n"):t.index("## Your laboratory")]


def tools():
    from baselines.b4_bigmove import _tool
    s = {"type": "string"}
    return [_tool("run_code", "Run an analysis program with `corpus`, `chat`, `chat_many` and `examples` in scope; returns what it prints.", {"code": s}, ["code"]),
            _tool("run_trial", "Measure a module in complete runs of the agent.", {"name": s, "idea": s, "code": s}, ["name", "idea", "code"]),
            _tool("show_run", "Show one run of a trial.", {"trial": {"type": "integer"}, "kind": {
                "type": "string", "enum": ["wrong_unread", "wrong_read", "right"]}}, ["trial", "kind"])]


def kind(r: dict) -> str:
    return "right" if r["ok"] else "wrong_read" if r["at"] else "wrong_unread"


def show(row: dict, evidence, chars=26000) -> str:
    cut = lambda t, n: t if len(t) <= n else t[:n // 2] + f" ...[{len(t) - n} characters left out]... " + t[-(n // 2):]
    ev = json.loads(Path(row["path"]).read_text(encoding="utf-8"))["events"]
    steps = [e for e in ev if e["type"] == "step" and e["tool"] != "finish"]
    per, t, inner = max(300, chars // (2 * max(1, len(steps)))), [], None
    for e in ev:
        if e["type"] == "task":
            t += [str(e.get("instruction") or ""), f"[documents known to hold the evidence: {', '.join(evidence)}]", ""]
        elif e["type"] == "search_agent":
            inner = e
        elif e["type"] == "step" and e["tool"] != "finish":
            t.append(f"[tool call {sum(x.startswith('[tool call') for x in t) + 1}] {e['tool']} {json.dumps(e.get('args') or {}, ensure_ascii=False)[:400]}")
            for i, (m, a) in enumerate((inner or {}).get("calls") or [], 1):
                t.append(f"  [your model call {i}] {cut(m, per // 2)}\n  [reply {i}] {cut(a, per // 2)}")
            if inner and inner["error"]:
                t.append(f"  [your module raised: {inner['error']}; the original tool answered]")
            t.append(cut(str(e.get("observation") or ""), per))
            inner = None
        elif e["type"] == "answer_stage":
            t.append(f"\n[the answer of the agent's loop: {'right' if row['own'] else 'wrong'}] {cut(str(e.get('draft') or ''), 1200)}\n"
                     f"[after the last step: {'right' if row['ok'] else 'wrong'}] {cut(str(e.get('answer') or ''), 1200)}")
    t.append("[the reference answer " + (f"was in what the agent could read of tool call {row['at']}]" if row["at"] else "was in no result the agent could read]" if row["known"]
             else "is too short to look for]"))
    return "\n".join(t)[:chars + 8000]


def pushed(rows, base, evidence, n: int) -> str:
    """What the agent gets after a trial without asking: questions won and lost against the runs without its module, and up to `n` wrong runs of each
    kind, first those of questions that were mostly right without it."""
    was: dict = {}
    for r in base:
        was.setdefault(r["task"], []).append(bool(r["ok"]))
    was = {t: sum(v) / len(v) for t, v in was.items()}
    p = lambda r: was.get(r["task"], 0)
    out = [f"Right now, but right in less than half of the runs without your module: {sum(r['ok'] and p(r) < .5 for r in rows)} questions. "
           f"Wrong now, but right in at least half of them: {sum(not r['ok'] and p(r) >= .5 for r in rows)}."]
    for k in ("wrong_unread", "wrong_read"):
        for r in sorted((r for r in rows if kind(r) == k), key=lambda r: (-p(r), r["task"]))[:n]:
            out.append(f"--- a run of this trial ({k}; without your module {p(r):.0%} of the runs on this question were right)\n{show(r, evidence[r['task']], 14000)}")
    return "\n\n".join(out)


def session(client, bench: str, ctx: dict, trials: int, codes: int, run, rows_of, run_code, check_it, check_code, evidence: dict, log: Path,
            push: int = 0, enough=lambda done: False) -> list[dict]:
    """run(code, i) -> (rows, stats), or Dead: sent back; rows_of(i, code) -> rows of trial i (0: the harness as it was). Resumable from `log`.
    push: wrong runs of each kind that are shown after every trial without being asked for; enough(done): the session ends before its last trial.
    Returns the trials."""
    msgs = [{"role": "user", "content": PROMPT.format(**ctx, trials=trials, codes=codes, pushed=PUSHED if push else "", **fields())}]
    done, used, shown = [], 0, {}
    if log.exists():
        old = json.loads(log.read_text(encoding="utf-8"))
        msgs, done, used, shown = old["msgs"], old["done"], old["used"], old["shown"]
        if old["over"]:
            return done

    def save(over=False):
        tmp = log.with_suffix(".tmp")
        tmp.write_text(json.dumps({"msgs": msgs, "done": done, "used": used, "shown": shown, "over": over}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.rename(log)

    idle = 0
    for _ in range(10 * trials + 3 * codes):
        if enough(done):
            break
        last = msgs[-1]
        if last["role"] == "assistant" and last.get("tool_calls"):  # interrupted while these ran
            calls = last["tool_calls"]
        else:
            r = client.chat(msgs, tools=tools(), tag=f"b4:{bench}:seeker", max_tokens=16000)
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
                a, f = json.loads(tc["function"].get("arguments") or "{}"), tc["function"]["name"]
                code = re.sub(r"^```(?:python)?\n|\n```\s*$", "", str(a.get("code") or ""))
                if f == "run_code":
                    why = "no programs left" if used >= codes else check_code(code)
                    used += not why
                    t = f"not run: {why}" if why else run_code(code) + f"\n({codes - used} programs left)"
                elif f == "run_trial":
                    why = "no trials left" if len(done) >= trials else check_it(code)
                    if not why:
                        try:
                            rows, s = run(code, len(done) + 1)
                        except Dead as e:
                            why = str(e)
                    if why:
                        t = f"not measured (this does not count as a trial): {why}"
                    else:
                        done.append({"i": len(done) + 1, "name": str(a["name"]), "idea": str(a["idea"]), "code": code, "stats": s})
                        t = f"trial {len(done)}: {line(s)}\n({trials - len(done)} trials left)" + ("\n\n" + pushed(rows, rows_of(0, ""), evidence, push) if push else "")
                elif f == "show_run":
                    i, k = int(a["trial"]), str(a["kind"])
                    pool, n = [r for r in rows_of(i, done[i - 1]["code"] if i else "") if kind(r) == k] if 0 <= i <= len(done) else [], shown.get(str(i), 0)
                    if n >= SHOWS:
                        t = f"at most {SHOWS} runs per trial"
                    elif not pool:
                        t = "no such run"
                    else:
                        shown[str(i)] = n + 1
                        r = pool[(7 * n + 3) % len(pool)]
                        t = show(r, evidence[r["task"]])
                else:
                    t = "unknown tool"
            except (KeyError, ValueError, TypeError) as e:
                t = f"error: {type(e).__name__}: {str(e)[:300]}"
            res.append({"role": "tool", "tool_call_id": tc["id"], "content": t})
        msgs += res
        save()
    save(True)
    return done


if __name__ == "__main__":
    _build() if sys.argv[1] == "build" else main(int(sys.argv[1]))
