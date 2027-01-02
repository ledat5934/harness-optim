"""I-105: small steps, one model in every role (baselines/b4_evolve.py), for the search tool of the harness. Rules: docs/ideas_backlog.md.

  python scripts/i105_run.py search BENCH    the search on the 50 training questions; host: H0 with the fixed reading step
  python scripts/i105_run.py choose BENCH    the leaders on the 30 validation questions, first in H0, then inside the merged harness -> final.json
  python scripts/i105_run.py rival BENCH     B1 with the same right, model and number of runs (scripts/b1k_run.sh) on the same test questions
  python scripts/i105_run.py test BENCH      the chosen harness on the official test questions, once, next to stored test runs; no result goes back to the search
env: I105_WS (default results/i105), I69_WORKERS (runs at a time of one program), I105_TOGETHER (steps at a time). Task ids and texts are never printed.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i85_run as Q  # noqa: E402
from baselines import b4_evolve as V  # noqa: E402
from benchmarks.common import truncate  # noqa: E402

I, R, S, T, A, G, P, C, M, U, J = Q.I, Q.R, Q.S, Q.T, Q.A, Q.G, Q.P, Q.C, Q.M, Q.U, Q.J
WS = Path(os.environ.get("I105_WS", C.ROOT / "results" / "i105"))
SEEDS, STEPS, SEED = int(os.environ.get("I105_SEEDS", "48")), int(os.environ.get("I105_STEPS", "112")), 105
TOGETHER = int(os.environ.get("I105_TOGETHER", "6"))
MOST = 6                            # rolls of one program at most
LEADERS, FINALISTS, KEPT = 8, 4, 2  # measured again after the search / go to validation / go into the merged harness
VAL_ROLLS, TEST_ROLLS, ALPHA = 4, 3, 0.025
LEVELS = [(0, 0), (0, 2), (2, 5), (5, S.CALLS)]   # model calls per search, more than / at most
TEXT = """The agent answers questions by searching a fixed collection of documents. You write what stands behind its `search` tool: a program that
searches the collection and may itself call the model. The agent's loop, its other tools, the questions and the model are not yours to change.

## The tools the agent has
{tools}
The harness lets the model read at most {read} characters of one result and cuts the middle out of a longer one. A run has at most {max_steps} tool calls. {last}

## What may be written
A Python module with
```python
def search(query, question, state, corpus, data, chat, chat_many):
    ...
    return [{{"docid": ..., "snippet": ..., "score": ...}}, ...]   # score is optional
```
- `query`: the string the agent wrote. `question`: the task as the agent got it. `state`: a dict, empty at the start of a run of the agent and kept
  until the run ends.
- `data`: what the fixed function `prepare` returned: an index of overlapping passages of all {n_docs} documents. `data.rank(query, k, k1=0.9, b=0.4)`: a list of
  (key, score), k at most 1000, BM25; the text of a key is what `prepare` indexed under it.
- `corpus.rank(query, k)`: the same kind of ranking over whole documents, a list of (docid, score). `corpus.text(docid)`: the full text of a document or None
  (about {n_chars} characters each on average).
- `chat(messages, temperature=None, max_tokens=None)` calls the fixed model with a string or a list of chat messages and returns an object with
  `.content`. `chat_many(batch, temperature=None, max_tokens=None)` does several such calls at the same time and returns the list of their
  results. At most {calls} model calls in one call of `search` and {run_calls} in one run of the agent; one more raises. A reply is cut at `max_tokens` (default 2048).
  A request holds at most {max_chars} characters.
- Optional `DESCRIPTION = "..."`: replaces the description of the tool that the agent reads (at most 800 characters). The tool keeps its one
  argument, `query`.
- One result returns at most {show} characters of snippets; what is longer is cut off. A snippet is any text you choose; a `docid` must be one of the
  collection. A call may take {call_s} s besides the model's time. A call that raises is answered by a plain search over whole documents.
- It must work for any question about any such collection. String constants up to {max_literal} characters. Allowed imports: {imports}. No file, network
  or process access."""
PAPERS = C.ROOT / "results/i69/papers"   # what the pipeline's reading agents fetched before is not fetched again
SIG = "def search(query, question, state, corpus, data, chat, chat_many):"


def adopted(bench) -> tuple[str, str]:
    """(`prepare`, the rest) of the tool the pipeline found before, the rest in the form this place asks for."""
    src = Q.started(bench)
    parts = {getattr(n, "name", ""): ast.get_source_segment(src, n) for n in ast.parse(src).body}
    rest = "\n".join(ast.get_source_segment(src, n) for n in ast.parse(src).body if getattr(n, "name", "") != "prepare" and "RESULTS" not in ast.dump(n))
    rest, n = re.subn(r"def search\(\s*query\s*,\s*state\s*,\s*corpus\s*,\s*data\s*\)\s*:", SIG, rest)
    assert n == 1 and "prepare" in parts, "the adopted tool has another form"
    return parts["prepare"], rest + "\n"


class Place:
    """The search tool as a place for `b4_evolve`: how a program is checked, tried on stored queries, measured in complete runs and shown."""
    bench, PAPER_CALLS, open_levels = "browsecomp_plus", 12, [1, 2, 3]   # level 0 was searched by the laboratory that found the start
    whole, fixed, trial = "the complete module without `prepare`", " (it is fixed and stays)", "a few stored inputs"

    def __init__(self, bench):
        self.lab = R.Lab(bench)
        lab, self.d = self.lab, WS / bench / "L"
        self.d.mkdir(parents=True, exist_ok=True)
        (self.d / "runs").mkdir(exist_ok=True)
        self.bench, self.D, self.ids = bench, lab.D, sorted(lab.D["fit"] + lab.D["select"])
        self.size, self.client, self.host = len(self.ids), lab.client, A.root_of(Q.reader(bench), self.d / "roots" / "h0", C.H0_ROOT)
        self.prepare, self.start = adopted(bench)
        self.docids = {str(x) for v in self.D["evidence"].values() for x in v}
        self.stored = [r for r in self.D["runs"] if r["task"] in set(self.ids)]
        self.text = TEXT.format(tools=lab.pctx["tools"], n_docs=lab.pctx["n_docs"], n_chars=lab.pctx["n_chars"], max_literal=G.MAX_LITERAL, imports=lab.pctx["imports"],
                                max_steps=lab.ctx["max_steps"], last=Q.LAST.strip(), **{k: v for k, v in S.fields().items() if k in ("calls", "run_calls", "read", "show", "call_s", "max_chars")})
        self.seen, self.lock, self.locks, self.users = {}, threading.Lock(), {}, {}

    # ---------------------------------------------------- texts
    def whole(self, code):
        return self.prepare + "\n" + code

    def shown(self, code, full=True):
        return ("# fixed, not part of what you write:\n" + self.prepare + "\n# the program:\n" if full else "") + code

    def use(self, rows) -> str:
        return f"{self.per(rows):.1f} model calls per search"

    @staticmethod
    def per(rows):
        return sum(r["inner"] for r in rows) / max(1, sum(r["searches"] for r in rows))

    def level(self, rows) -> int:
        x = self.per(rows)
        return next(i for i, (lo, hi) in enumerate(LEVELS) if x <= hi)

    def want(self, level) -> str:
        lo, hi = LEVELS[level]
        return (f"The pipeline keeps the best program for every level of use of the model. The program asked for here must make more than {lo} and at most {hi} "
                "model calls per search.")

    def misses(self, level, use) -> str:
        lo, hi = LEVELS[level]
        return "" if lo < use <= hi else f"It made {use:.1f} model calls per search; more than {lo} and at most {hi} are asked for."

    def line(self, rows) -> str:
        m = S.measure([{**r, "own": r["ok"]} for r in rows])
        return (f"{m['solved']:.0%} of runs are right; the reference answer was in the text the agent could read in {m['answer']:.0%}, an evidence document was listed there in "
                f"{m['met']:.0%}; {m['searches']} searches per run, {self.use(rows)}, {m['errors']:.0%} of the searches raised; {m['runs']} runs of {m['tasks']} questions"
                + (f"; first error: {m['error']}" if m["error"] else ""))

    def wrong(self, rows, rng, n) -> str:
        """Runs of different questions; as many where the answer was never read as where it was read, if there are any."""
        by = {}
        for r in rng.sample(rows, len(rows)):
            if not r["ok"]:
                by.setdefault(r["at"] > 0, {}).setdefault(r["task"], r)
        a, b, out = list(by.get(False, {}).values()), list(by.get(True, {}).values()), []
        while (a or b) and len(out) < n:
            for v in (a, b):
                if v and len(out) < n:
                    r = v.pop()
                    if r["task"] not in {x["task"] for x in out}:
                        out.append(r)
        return "\n\n".join(f"--- run {i}\n" + S.show({**r, "own": r["ok"]}, self.D["evidence"][r["task"]], 9000) for i, r in enumerate(out, 1)) or "None."

    def lint_text(self, t):
        if set(re.findall(r"\w+", t)) & {d for d in self.docids if len(d) >= 3}:
            return "it names a particular document"
        return self.lab.lint_text(t)

    def check(self, code) -> str:
        if re.search(r"^def prepare\b", code, re.M):
            return "`prepare` is fixed; leave it out"
        try:
            return S.check(self.whole(code), P.IMPORTS, self.lab.lint, self.docids)
        except SyntaxError as e:
            return f"SyntaxError: {e}"

    # ---------------------------------------------------- a try on stored queries
    @contextlib.contextmanager
    def alive(self, src):
        """The module's process, shared by everyone who uses it now and ended with the last of them."""
        with self.lock:
            self.users[src] = self.users.get(src, 0) + 1
        try:
            yield S.live(src)
        finally:
            with self.lock:
                self.users[src] -= 1
                p = S._LIVE.pop(src, None) if not self.users[src] else None
            if p:
                p.close()

    def inputs(self, rng) -> list[dict]:
        ts = rng.sample(self.ids, 3)
        return [{"task": t, "queries": rng.choice([r["queries"] for r in self.stored if r["task"] == t] or [[self.D["question"][t][:200]]])[:2]} for t in ts]

    def dry(self, code, inputs) -> tuple[str, bool, float]:
        """-> (what the module did, did it raise, model calls per search)"""
        src, out, bad, calls, n = self.whole(code), [], False, 0, 0
        cut = lambda t, n: t if len(t) <= n else t[:n * 2 // 3] + f" ...[{len(t) - n} characters left out]... " + t[-(n // 3):]
        try:
            with self.alive(src) as p:
                for x in inputs:
                    line, ev = p.run(), set(map(str, self.D["evidence"][x["task"]]))
                    try:
                        for q in x["queries"]:
                            log = []
                            chat = S.asker(self.client.chat, "b4:dry", lambda m, r: log.append(("\n".join(str(y.get("content")) for y in m), r.content or "")))
                            line.put({"q": q, "question": self.D["question"][x["task"]]})
                            r = S.serve(line, p.corpus, chat)
                            n, calls = n + 1, calls + len(log)
                            t = f"--- search {n}\nquestion: {cut(self.D['question'][x['task']], 1500)}\nquery: {q}\n"
                            t += "".join(f"[model call {i}] {cut(m, 1500)}\n[reply {i}] {cut(a, 700)}\n" for i, (m, a) in enumerate(log, 1))
                            if "error" in r:
                                bad, t = True, t + f"it raised: {r['error']}\n"
                            elif any(p.corpus.text(h["docid"]) is None for h in r["hits"]):
                                bad, t = True, t + "it returned a docid that is not in the collection\n"
                            else:
                                read = truncate(T.render(r["hits"]), T.READ)
                                t += f"returned {len(r['hits'])} results; what the agent can read: {cut(read, 2500)}\n" + \
                                     f"an evidence document is listed there: {'yes' if set(re.findall(r'"docid": "([^"]+)"', read)) & ev else 'no'}\n"
                            out.append(t)
                    finally:
                        line.close()
        except S.Dead as e:
            return "\n".join(out) + f"\nstopped: {e}", True, calls / max(1, n)
        return "\n".join(out)[:40000], bad, calls / max(1, n)

    # ---------------------------------------------------- complete runs
    def halves(self, i):
        ts = random.Random(f"{SEED}{i}").sample(self.ids, len(self.ids))
        return ts[:len(ts) // 2], ts[len(ts) // 2:]

    def file(self, i):
        return self.d / "runs" / f"{i}.jsonl"

    def rows(self, i) -> list[dict]:
        out = {}
        for r in I.rows_of(self.file(i)):
            if not R.refused(r):
                p = r["trajectory_path"]
                if p not in self.seen:
                    t = r["task_id"]
                    self.seen[p] = {"task": t, "k": r["k"], "path": p, "ok": bool(r["success"]), **S.reading(p, self.D["evidence"][t], self.D["answers"][t])}
                out[r["task_id"], r["k"]] = self.seen[p]
        return list(out.values())

    def rolls(self, i) -> int:
        """Complete rolls of all questions"""
        h = {(r["task"], r["k"]) for r in self.rows(i)}
        return next(k for k in range(99) if any((t, k) not in h for t in self.ids))

    def measure(self, i, code, tasks=None, more=0) -> list[dict]:
        """Complete runs on `tasks` (first roll), or `more` further rolls on all questions; what was run before is not run again."""
        with self.lock:
            lock = self.locks.setdefault(i, threading.Lock())
        src = self.whole(code)
        with lock, self.alive(src):
            root = S.root_of(src, self.d / "roots" / f"{i}_{hashlib.sha256(src.encode()).hexdigest()[:8]}", self.host)
            have = lambda: {(r["task"], r["k"]) for r in self.rows(i)}
            full = self.rolls(i)
            todo = [(0, tasks)] if tasks else [(k, self.ids) for k in range(full, min(full + more, MOST))]
            for k, ts in todo:
                for _ in range(5):  # what the gateway refused is run again
                    h = have()
                    left = [t for t in ts if (t, k) not in h]
                    if not left:
                        break
                    G.evaluate(self.bench, self.lab.split, left, root, self.client, f"i105_{i}_k{k}", self.file(i), I.WORKERS, {"phase": "i105", "cand": i, "k": k})
            return self.rows(i)


def search(bench):
    place = Place(bench)
    a = V.Archive(place, place.d / "archive.json")
    say = lambda t: (sys.__stdout__.write(t + "\n"), sys.__stdout__.flush())
    with contextlib.redirect_stdout(place.lab.log):  # once for all threads: episode lines hold task ids
        if "p0" not in a.programs:
            a.add({"id": "p0", "parent": None, "from": "adopted", "name": "the tool the pipeline found before", "idea": "", "want": 0, "code": place.start})
        a.runs("p0", place.measure("p0", place.start, more=V.FULL - len(a.rows["p0"]) // place.size))
        say(f"  start: {place.line(a.rows['p0'])}")
        V.Search(place.client, place, a, SEEDS, STEPS, SEED, G.Papers(PAPERS, place.lint_text), say).run(TOGETHER)
        lead = lambda n: sorted((i for i in a.measured() if i != "p0"), key=lambda i: -a.est(i))[:n]
        for _ in range(LEADERS * MOST):  # the leaders get new rolls until all of them have MOST
            need = [i for i in lead(LEADERS) if len(a.rows[i]) < MOST * place.size]
            if not need:
                break
            with ThreadPoolExecutor(TOGETHER) as ex:
                for i, rows in zip(need, ex.map(lambda i: place.measure(i, a.programs[i]["code"], more=1), need)):
                    a.runs(i, rows)
    for i in lead(LEADERS):
        say(f"  {i} from {a.programs[i]['parent']} ({a.programs[i]['from']}), level {a.level(i)}: {place.line(a.rows[i])}")
    final = [i for i in lead(FINALISTS) if a.est(i) > a.est("p0")]
    (place.d / "final.json").write_text(json.dumps([{"id": i, "code": place.whole(a.programs[i]["code"])} for i in final]))
    say(f"DONE search, {len(a.programs) - 1} programs, {sum(map(len, a.rows.values()))} runs, {len(final)} go on, tokens {place.client.used}")


# ---------------------------------------------------------------- the choice
def choose(bench):
    split, ids = C.protocol_tasks(bench, C.MEDIUM)["val"]
    d, client, out = WS / bench, I.Meter(I.MODEL), WS / bench / "val.jsonl"
    final = json.loads((d / "L" / "final.json").read_text())
    if not final:
        return print("DONE choose: no program beats the start", flush=True)
    prepare, start = adopted(bench)
    h0, merged = d / "L" / "roots" / "h0", Q.merged(bench)
    arms = {"p0": S.root_of(prepare + "\n" + start, d / "roots" / "p0", h0)} | {t["id"]: S.root_of(t["code"], d / "roots" / t["id"], h0) for t in final}
    Q.seek_rolls(bench, split, ids, arms, range(VAL_ROLLS), out, "i105v", client)
    acc = lambda a: U.solved(Q.verdicts(out)[a])
    f = d / "kept.json"
    if not f.exists():
        f.write_text(json.dumps(sorted((t["id"] for t in final), key=lambda a: -round(acc(a), 9))[:KEPT]))
    kept = {i + " merged": S.root_of(next(t["code"] for t in final if t["id"] == i), d / "roots" / f"{i}_merged", merged) for i in json.loads(f.read_text())}
    Q.seek_rolls(bench, split, ids, {"merged": merged} | kept, range(VAL_ROLLS), out, "i105v", client)
    arms |= {"merged": merged} | kept
    for a in sorted(arms, key=lambda a: -acc(a)):
        s = Q.spent(Q.of(out, a))
        print(f"  {a}: {acc(a):.1%} ({len(Q.of(out, a))} runs); per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens, {s['actions']:.0f} tool calls", flush=True)
    win = max(arms, key=lambda a: (round(acc(a), 9), a == "merged"))
    (d / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win])}))
    print(f"DONE choose, winner {win}, tokens {client.used}", flush=True)


# ---------------------------------------------------------------- the official test questions
def delivered(bench) -> dict:
    """{"id", "root"} of what `choose` delivered; the merged harness from before if the search had found nothing."""
    f = WS / bench / "final.json"
    return json.loads(f.read_text()) if f.exists() else {"id": "merged", "root": str(Q.merged(bench))}


def test(bench):
    import i91_test as N
    Z, won = N.Z, delivered(bench)
    if won["id"] == "merged":
        return print("DONE test: the harness from before stays, its test result is known", flush=True)
    split, qs = Z.test_ids(bench)
    out = WS / bench / "test.jsonl"
    Q.seek_rolls(bench, split, qs, {"new": Path(won["root"])}, range(TEST_ROLLS), out, "i105t", I.Meter(I.MODEL))
    new, old = Q.verdicts(out)["new"], dict(N.table(bench))
    Z.WS = N.MERGED
    old["merged"] = Z.table(bench)["merged+answer"]
    if any(len(v.get(t, [])) != TEST_ROLLS for v in (new, old["H0"], old["merged"]) for t in qs):
        return print("not complete: no verdict", flush=True)
    share = lambda v: sum(sum(v[t]) / len(v[t]) for t in qs) / len(qs)
    print(f"new ({won['id']}): {share(new):.1%}; H0 {share(old['H0']):.1%}; merged harness {share(old['merged']):.1%}")
    res, ok = sorted(((Z.compare(new, old[b], qs), b) for b in ("H0", "merged")), key=lambda x: x[0][3]), True
    for j, ((m, lo, hi, p, w, l), b) in enumerate(res):
        ok = ok and p <= ALPHA / (len(res) - j)
        print(f"new - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}: {'pass' if ok else 'no'}")
    print("DONE test", flush=True)


def rival(bench):
    """Every finished repeat of B1; the comparison is with the mean of the repeats that exist."""
    import i91_test as N
    Z = N.Z
    split, qs = Z.test_ids(bench)
    arms = {f"b1{s}": Path(json.loads(f.read_text())["final_root"]) for s in ("", "s1", "s2") for f in [C.RUNS / f"b1k{s}" / bench / "final.json"] if f.exists()}
    out = WS / bench / "rival.jsonl"
    Q.seek_rolls(bench, split, qs, arms, range(TEST_ROLLS), out, "i105r", I.Meter(I.MODEL))
    v = Q.verdicts(out)
    won = delivered(bench)["id"]
    if won == "merged":
        Z.WS = N.MERGED
        new = Z.table(bench)["merged+answer"]
    else:
        new = Q.verdicts(WS / bench / "test.jsonl")["new"]
    both = {t: [x for a in arms for x in v[a][t]] for t in qs}
    for a in arms:
        print(f"  {a}: {U.solved(v[a]):.1%}")
    m, lo, hi, p, w, l = Z.compare(new, both, qs)
    print(f"new ({won}) {U.solved(new):.1%}, B1 {U.solved(both):.1%}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}: {'pass' if p <= ALPHA else 'no'}")
    print(f"DONE rival, {len(arms)} repeats", flush=True)


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    if cmd == "search":
        I.WS = J.WS = WS
        sys.stderr = open(WS / "search.log", "a", buffering=1)
        search(bench)
    else:
        {"choose": choose, "test": test, "rival": rival}[cmd](bench)
    for p in S._LIVE.values():
        p.close()
    os._exit(0)
