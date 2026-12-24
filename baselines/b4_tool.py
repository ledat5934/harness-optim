"""I-76 TOOL LAB: an agent that studies the document collection and writes the search tool of the harness.

Every earlier search of ours changed the loop and the prompts; the search tool stayed what the benchmark offers. Here an
experimenting agent may read the collection and stored training runs and writes a module

    def search(query, state, corpus, data) -> [{"docid", "snippet"[, "score"]}]     # and optionally
    def prepare(corpus) -> data              # built once, before any run
    DESCRIPTION = "..."                      # what the model is told about the tool

Tier 1 (no model call): the queries that stored training runs wrote are sent to the new tool, and we count how often the text the
model would have read holds an evidence document or the reference answer. Tier 2: full training runs of the starting harness with the
few best tools choose the winner (scripts/i76_run.py). A tool lives in a process of its own that gets source and queries only: labels and
references stay with the scorer. The delivered harness is the starting harness plus `search_tool.py`.

The prompt says what may be written, how to investigate and how it is measured. It names no mechanism and no result of ours.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import pickle
import re
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from benchmarks.common import StepResult, tool_arg, truncate

ROOT = Path(__file__).resolve().parents[1]
FILE = "search_tool.py"          # in a harness root
SHOW = 5 * 2000                  # characters of snippets one call may return: the original tool's 5 x 2000
READ = 8000                      # characters of a result the starting harness lets the model read (the middle is cut out)
MIN_SHOWN = 200                  # a document counts as shown when this much of its snippet can be read (or all of it)
CALL_S, PREPARE_S, CODE_S = 30, 1800, 600
MEAN_S = 3.0                     # a tool slower than this per query is not accepted
MAX_RSS = 5 * 2 ** 30
DATA = Path(os.environ.get("B4_TOOL_DATA", ROOT / "results" / "i76" / "data"))
END = "\x00tool-lab "            # marks the worker's own lines on stdout
BASE = '''def search(query, state, corpus, data):
    return [{"docid": d, "score": score, "snippet": corpus.text(d)[:2000]} for d, score in corpus.rank(query, 5)]
'''


# ---------------------------------------------------------------- what may be written
def safe(src: str, imports) -> str:
    """Rules for every program of the agent, analysis code included."""
    from baselines.b4_comp import BANNED_ATTRS, BANNED_NAMES
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return f"syntax error: {e}"
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            bad = next((a.name for a in n.names if a.name not in imports), None)
            if bad:
                return f"import of {bad!r} is not allowed (allowed: {sorted(imports)})"
        elif isinstance(n, ast.ImportFrom) and (n.module or "") not in imports:
            return f"import from {n.module!r} is not allowed (allowed: {sorted(imports)})"
        elif isinstance(n, ast.Name) and (n.id in BANNED_NAMES or n.id.startswith("__")):
            return f"use of {n.id} is not allowed"
        elif isinstance(n, ast.Attribute) and (n.attr in BANNED_ATTRS or n.attr.startswith("_")):
            return f"access to .{n.attr} is not allowed"
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and "__" in n.value:
            return "strings with double underscores are not allowed"
    return ""


def check(src: str, imports, lint=lambda s: None, docids=()) -> str:
    """Why a tool is refused, or ''. `lint`: nothing of the tasks may be in it; `docids`: labels of the training tasks."""
    why = safe(src, imports) or lint(src) or ""
    if why:
        return why
    if set(re.findall(r"\w+", src)) & {d for d in map(str, docids) if len(d) >= 3}:
        return "the tool names a particular document"
    d = description(src)
    if d is not None and not 0 < len(d) <= 800:
        return "DESCRIPTION must be a text of at most 800 characters"
    return "" if re.search(r"^def search\(", src, re.M) else "the module does not define `search`"


def description(src: str) -> str | None:
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "DESCRIPTION" for t in n.targets):
            try:
                return str(ast.literal_eval(n.value))
            except ValueError:
                return ""
    return None


# ---------------------------------------------------------------- the process a tool lives in
class Corpus:
    """What a tool may do with the collection. `rank` is the original ranking function."""

    def __init__(self, rank, text, ids):
        self.rank, self.text, self.ids = rank, text, ids


def bcp_corpus() -> Corpus:
    from benchmarks.browsecomp_plus import adapter as A
    s = A.searcher()

    def text(docid):
        raw = s.doc_raw(str(docid))
        return None if raw is None else json.loads(raw)["contents"]

    def ids():
        for i in range(s._s.get_total_num_docs()):
            with s._lock:
                d = s._s.doc(i)
                x = None if d is None else d.get("id")
            if x is not None:
                yield x
    return Corpus(lambda q, k=5: [(d, round(sc, 3)) for d, sc, _ in s.search(str(q)[:4000], max(1, min(int(k), 1000)))], text, ids)


class _Late(Exception):
    pass


def _limited(seconds, f, *a):
    def late(*_):
        raise _Late(f"took longer than {seconds} s")
    old = signal.signal(signal.SIGALRM, late)
    signal.alarm(seconds)
    try:
        return f(*a)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def clip(hits) -> list[dict]:
    """What a tool returned, in order, until the size limit."""
    out, left = [], SHOW
    for h in hits or []:
        if left <= 0:
            break
        s = str(h["snippet"] or "")[:left]
        out.append({"docid": str(h["docid"]), **({"score": h["score"]} if isinstance(h.get("score"), (int, float)) else {}), "snippet": s})
        left -= max(len(s), 1)
    return out


class Tool:
    def __init__(self, src, corpus, cache: Path | None = None):
        self.ns: dict = {}
        exec(compile(src, "tool", "exec"), self.ns)
        self.corpus, self.state, self.data = corpus, {}, None
        if "prepare" in self.ns:
            if cache and cache.exists():
                self.data = pickle.loads(cache.read_bytes())
            else:
                self.data = _limited(PREPARE_S, self.ns["prepare"], corpus)
                if cache:
                    try:
                        cache.parent.mkdir(parents=True, exist_ok=True)
                        tmp = cache.with_suffix(f".{os.getpid()}")
                        tmp.write_bytes(pickle.dumps(self.data))
                        tmp.rename(cache)
                    except Exception as e:  # not picklable or no room: every process prepares for itself
                        print(f"not cached: {type(e).__name__}", file=sys.stderr)

    def ask(self, run, query) -> dict:
        t0 = time.time()
        try:
            r = {"hits": clip(_limited(CALL_S, self.ns["search"], query, self.state.setdefault(run, {}), self.corpus, self.data))}
        except Exception as e:
            r = {"error": f"{type(e).__name__}: {e}"[:300]}
        return {**r, "s": round(time.time() - t0, 3)}

    def end(self, run):
        self.state.pop(run, None)


def _watch():
    page = os.sysconf("SC_PAGE_SIZE")
    while True:
        if int(Path("/proc/self/statm").read_text().split()[1]) * page > MAX_RSS:
            print("the program used more than 5 GB of memory", file=sys.stderr, flush=True)
            os._exit(9)
        time.sleep(1)


def main():
    out, sys.stdout = sys.stdout, sys.stderr  # a program that prints cannot disturb the protocol
    say = lambda d: (out.write(END + json.dumps(d) + "\n"), out.flush())
    threading.Thread(target=_watch, daemon=True).start()
    job = json.loads(sys.stdin.readline())
    corpus = bcp_corpus()
    corpus.rank("start", 1)
    if "code" in job:  # analysis code: what it prints goes back to the agent
        import io
        sys.stdout = buf = io.StringIO()
        try:
            _limited(CODE_S, exec, compile(job["code"], "analysis", "exec"), {"corpus": corpus, "examples": job["examples"]})
            err = ""
        except Exception as e:
            err = f"\n{type(e).__name__}: {e}"
        sys.stdout = sys.stderr
        t = buf.getvalue()
        return say({"text": (t[:9000] + ("\n[cut]" if len(t) > 9000 else "") + err)[:10000]})
    t0 = time.time()
    try:
        tool = Tool(job["src"], corpus, job.get("cache") and Path(job["cache"]))
    except Exception as e:
        return say({"failed": f"the tool could not be prepared: {type(e).__name__}: {e}"[:400]})
    say({"ready": round(time.time() - t0, 1)})
    for line in sys.stdin:
        m = json.loads(line)
        if "end" in m:
            tool.end(m["end"])
        else:
            say(tool.ask(m["run"], m["q"]))


class Dead(RuntimeError):
    pass


class Proc:
    """One tool process; calls are answered one at a time."""

    def __init__(self, src: str, cache=True):
        self.lock = threading.Lock()
        self.err = open(os.devnull, "w")
        h = hashlib.sha256(src.encode()).hexdigest()[:16]
        self.cache = DATA / f"{h}.pkl"
        self.p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "baselines.b4_tool"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.err, text=True, cwd=ROOT,
                                  env={k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASS", k)})
        self._send({"src": src, "cache": str(self.cache) if cache else None})
        r = self._read()
        if "failed" in r:
            self.close()
            raise Dead(r["failed"])
        self.prepare_s = r["ready"]

    def _send(self, d):
        try:
            self.p.stdin.write(json.dumps(d) + "\n")
            self.p.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            raise Dead("the tool process died (more than 5 GB of memory?)") from None

    def _read(self):
        for line in self.p.stdout:
            if line.startswith(END):
                return json.loads(line[len(END):])
        raise Dead("the tool process died (more than 5 GB of memory?)")

    def ask(self, run, q) -> dict:
        with self.lock:
            self._send({"run": run, "q": q})
            return self._read()

    def end(self, run):
        with self.lock:
            self._send({"end": run})

    def close(self):
        self.p.kill()
        self.p.wait()
        self.err.close()


def analyse(code: str, examples: list[dict]) -> str:
    """Output of a program of the agent that studies the collection and the stored queries."""
    p = subprocess.run([sys.executable, "-W", "ignore", "-m", "baselines.b4_tool"], input=json.dumps({"code": code, "examples": examples}) + "\n",
                       text=True, capture_output=True, cwd=ROOT, timeout=CODE_S + 120,
                       env={k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASS", k)})
    got = [json.loads(l[len(END):])["text"] for l in p.stdout.splitlines() if l.startswith(END)]
    return got[0] if got else "the program was stopped (more than 5 GB of memory?)"


# ---------------------------------------------------------------- tier 1
def render(hits) -> str:
    """The text of a result, in the original tool's format."""
    return json.dumps(hits, ensure_ascii=False, indent=1)


def replay(ask, end, runs: list[list[str]], tag="", spent=None, most=float("inf")) -> list[list[dict]]:
    """`spent`: seconds used so far, one number per call, shared by the processes; above `most` the tool is given up."""
    out, spent = [], [] if spent is None else spent
    for i, qs in enumerate(runs):
        out.append([])
        for q in qs:
            out[-1].append(ask(f"{tag}{i}", q))
            spent.append(out[-1][-1].get("s", 0))
            if sum(spent) > most:
                raise Dead(f"more than {MEAN_S} s per call on average")
        end(f"{tag}{i}")
    return out


def replay_procs(src: str, runs: list[list[str]], n=2, cache=True) -> list[list[dict]]:
    """`replay` in `n` processes; the first one prepares, the others read what it stored. Stops as soon as the time already used means
    that the average over all calls must end above MEAN_S."""
    first = Proc(src, cache)
    procs, spent, most = [first], [], MEAN_S * sum(map(len, runs))
    try:
        procs += [Proc(src, cache) for _ in range(min(n, len(runs)) - 1)]
        with ThreadPoolExecutor(len(procs)) as ex:
            parts = list(ex.map(lambda j: replay(procs[j].ask, procs[j].end, runs[j::len(procs)], f"{j}_", spent, most), range(len(procs))))
    finally:
        for p in procs:
            p.close()
    out = [None] * len(runs)
    for j, part in enumerate(parts):
        out[j::len(procs)] = part
    return out


def shown(hits) -> tuple[set, str]:
    """(documents the model could read, the text it could read) of one result under the starting harness."""
    text = truncate(render(hits), READ)
    esc = lambda s: json.dumps(s, ensure_ascii=False)[1:-1]
    def read(s):
        w = s if len(s) <= MIN_SHOWN else None
        return esc(w) in text if w is not None else esc(s[:MIN_SHOWN]) in text or esc(s[-MIN_SHOWN:]) in text
    return {h["docid"] for h in hits if h["snippet"].strip() and read(h["snippet"])}, text


def score(runs: list[dict], out: list[list[dict]], evidence: dict, answers: dict | None = None, short: dict | None = None) -> dict:
    """runs: {"task", "queries"}. Shares are means over tasks. `short`: {docid: length} of the evidence documents: a snippet below
    MIN_SHOWN counts only when it is the whole document."""
    from baselines.b4_milestone import norm
    by, err, n, secs, errs = {}, 0, 0, 0.0, []
    for r, res in zip(runs, out):
        ev, ref = set(evidence[r["task"]]), norm((answers or {}).get(r["task"], ""))
        first = ans = 0
        for i, o in enumerate(res, 1):
            n, secs = n + 1, secs + o.get("s", 0)
            if "error" in o:
                err += 1
                errs.append(o["error"])
                continue
            ids, text = shown(o["hits"])
            full = {h["docid"] for h in o["hits"] if len(h["snippet"]) >= min(MIN_SHOWN, (short or {}).get(h["docid"], MIN_SHOWN))}
            first = first or (i if ids & ev & full else 0)
            ans |= bool(ref) and ref in norm(text)
        by.setdefault(r["task"], []).append((int(first > 0), int(0 < first <= 3), int(ans)))
    m = lambda j: sum(sum(x[j] for x in v) / len(v) for v in by.values()) / max(1, len(by))
    return {"tasks": len(by), "runs": len(runs), "queries": n, "met": round(m(0), 4), "met_in_3": round(m(1), 4), "answer": round(m(2), 4),
            "errors": round(err / max(1, n), 4), "error": errs[0] if errs else "", "s": round(secs / max(1, n), 3),
            "by_task": {t: sum(x[0] for x in v) / len(v) for t, v in by.items()}}


def line(s: dict, base: dict | None = None) -> str:
    t = (f"an evidence document was shown in {s['met']:.1%} of runs (within the first 3 queries: {s['met_in_3']:.1%}); the reference answer "
         f"was in the shown text in {s['answer']:.1%}; {s['errors']:.1%} of calls raised; {s['s']:.2f} s per call")
    if base:
        d = [s["by_task"][k] - v for k, v in base["by_task"].items()]
        t += f"; against the original tool: better on {sum(x > .01 for x in d)}, worse on {sum(x < -.01 for x in d)} of {len(d)} tasks"
    return t


# ---------------------------------------------------------------- a harness that owns a tool
_LIVE: dict[str, Proc] = {}
_LOCK = threading.Lock()


def live(src: str) -> Proc:
    with _LOCK:
        p = _LIVE.get(src)
        if p is None or p.p.poll() is not None:
            p = _LIVE[src] = Proc(src)
        return p


class ToolEnv:
    """The environment with `search` answered by the harness's own tool. A call that raises is answered by the original tool."""

    def __init__(self, env, src, ask=None):
        self.env, self.run, self.n = env, f"r{time.time_ns()}_{id(self)}", {"tool_calls": 0, "tool_errors": 0}
        self.ask = ask or (lambda run, q: live(src).ask(run, q))

    def step(self, tool, args):
        q = tool_arg(args, "query", "q", "search_query") if tool == "search" else None
        if q is None:
            return self.env.step(tool, args)
        self.n["tool_calls"] += 1
        try:
            r = self.ask(self.run, str(q))
        except Dead as e:
            r = {"error": str(e)}
        if "error" in r:
            self.n["tool_errors"] += 1
            return self.env.step(tool, args)
        return StepResult(render(r["hits"]))


def attach(root, task, env):
    """(env, stats) for a run of the harness `root`; the description of the tool the model sees is replaced in `task`."""
    f = Path(root) / FILE
    if not f.exists():
        return env, None
    src = f.read_text(encoding="utf-8")
    d = description(src)
    if d:
        task.tools = [{**t, "function": {**t["function"], "description": d}} if t["function"]["name"] == "search" else t for t in task.tools]
    e = ToolEnv(env, src)
    return e, e.n


def root_of(src: str, dest: Path, parent: Path) -> Path:
    """`parent` with the tool: the object that is run, confirmed and delivered."""
    from baselines import common as C
    f = dest / FILE
    if not (f.exists() and f.read_text(encoding="utf-8") == src):
        C.new_candidate(dest, parent, {"method": "tool"})
        f.write_text(src, encoding="utf-8")
    return dest


# ---------------------------------------------------------------- the agent
PROMPT = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. The agent answers questions by
searching a fixed collection of documents. You are the pipeline's tool builder: you study the collection and stored training runs, and you write
the search tool of the harness. The model, the questions and the agent's loop are not yours to change.

## The tools the agent has now
{tools}
The original `search` is this module:
```python
{base}```
The harness lets the model read at most {read} characters of one result and cuts the middle out of a longer one.

## The agent's runs so far
{brief}

## What you write
A Python module with
```python
def search(query, state, corpus, data):
    ...
    return [{{"docid": ..., "snippet": ..., "score": ...}}, ...]   # score is optional
```
- `query`: the string the model wrote. `state`: a dict, empty at the start of a run of the agent and kept until the run ends.
- `corpus.rank(query, k)`: the original ranking function, a list of (docid, score), k at most 1000. `corpus.text(docid)`: the full text of a
  document or None. `corpus.ids()`: iterates over the ids of all {n_docs} documents (about {n_chars} characters each on average).
- Optional `def prepare(corpus)`: runs once before all runs; what it returns is `data`. At most {prepare_min} minutes, 5 GB of memory.
- Optional `DESCRIPTION = "..."`: replaces the description of the tool that the model reads (at most 800 characters). The tool keeps its one
  argument, `query`.
- One result returns at most {show} characters of snippets; what is longer is cut off. A call takes at most {call_s} s, {mean_s} s on average.
- The tool cannot call a model.

## Rules
- It must work for any question about any such collection: no question content, no document ids, no names of particular things, no names of
  benchmarks. String constants up to {max_literal} characters.
- Allowed imports: {imports}. No file, network or process access.

## Your laboratory
- `run_code(code)`: runs a program of yours with `corpus` and `examples` in scope and returns what it prints (at most 9000 characters, {code_min}
  minutes). `examples` is a list over {n_fit} training questions: {{"question": text, "runs": [[query, ...], ...], "evidence": [docid, ...]}}: the
  queries stored runs of the agent wrote for it, in order, and the documents known to hold the evidence. At most {codes} programs.
- `score_tool(name, idea, code)`: the official measurement of a tool, on the same questions: every stored run's queries are sent to it in order,
  and we count in how many runs the text the model could read held an evidence document, and how often it held the reference answer. No model
  is called, so the queries do not react to what your tool returns. {trials} measurements.
The original tool: {base_line}.
Afterwards the best tools are used in complete runs of the agent, on these and on other questions, and only the share of correctly answered
questions decides. A tool that fits these {n_fit} questions and nothing else will lose there.
{extra}Investigate first, then write tools, look at what each does and does not reach, and try again. Use all {trials} measurements, then answer in
plain text what you learned."""


def tools():
    from baselines.b4_bigmove import _tool
    s = {"type": "string"}
    return [_tool("run_code", "Run an analysis program with `corpus` and `examples` in scope; returns what it prints.", {"code": s}, ["code"]),
            _tool("score_tool", "Measure a search tool on the stored queries.", {"name": s, "idea": s, "code": s}, ["name", "idea", "code"])]


def session(client, bench: str, ctx: dict, trials: int, codes: int, score_it, run_code, check_tool, check_code, log: Path) -> list[dict]:
    """One laboratory session, resumable from `log`. score_it(code) -> (stats, line). Returns the measured tools."""
    msgs, done, used = [{"role": "user", "content": PROMPT.format(**ctx, trials=trials, codes=codes)}], [], 0
    if log.exists():
        old = json.loads(log.read_text(encoding="utf-8"))
        msgs, done, used = old["msgs"], old["done"], old["used"]
        if old["over"]:
            return done

    def save(over=False):
        tmp = log.with_suffix(".tmp")
        tmp.write_text(json.dumps({"msgs": msgs, "done": done, "used": used, "over": over}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.rename(log)

    idle = 0
    for _ in range(3 * (trials + codes)):
        last = msgs[-1]
        if last["role"] == "assistant" and last.get("tool_calls"):  # interrupted while these ran
            calls = last["tool_calls"]
        else:
            r = client.chat(msgs, tools=tools(), tag=f"b4:{bench}:tool", max_tokens=16000)
            calls = r.tool_calls or []
            if not calls:
                msgs.append({"role": "assistant", "content": r.content or "(no text)"})
                idle += 1
                if len(done) >= trials or idle > 4:
                    break
                msgs.append({"role": "user", "content": f"{trials - len(done)} measurements are left. Continue."})
                continue
            msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
            save()
        res = []
        for tc in calls:
            try:
                a = json.loads(tc["function"].get("arguments") or "{}")
                code = re.sub(r"^```(?:python)?\n|\n```\s*$", "", str(a["code"]))
                if tc["function"]["name"] == "run_code":
                    why = "no programs left" if used >= codes else check_code(code)
                    if not why:
                        used += 1
                    t = f"not run: {why}" if why else run_code(code) + f"\n({codes - used} programs left)"
                elif tc["function"]["name"] == "score_tool":
                    why = "no measurements left" if len(done) >= trials else check_tool(code)
                    if why:
                        t = f"not measured (this does not count): {why}"
                    else:
                        try:
                            s, text = score_it(code)
                        except Dead as e:
                            t = f"not measured (this does not count): {e}"
                        else:
                            done.append({"i": len(done) + 1, "name": str(a["name"]), "idea": str(a["idea"]), "code": code, "stats": s})
                            t = f"tool {len(done)}: {text}" + (f"\nfirst error: {s['error']}" if s["error"] else "") + f"\n({trials - len(done)} measurements left)"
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
    main()
