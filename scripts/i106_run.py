"""I-106: the small-step search of I-105 (baselines/b4_evolve.py), one model in every role, for a program that accompanies the whole run
(baselines/b4_beside.py). Rules: docs/ideas_backlog.md.

  python scripts/i106_run.py search BENCH    on the training tasks of B1-B3, in H0
  python scripts/i106_run.py choose BENCH    the leaders on the validation tasks, first in H0, then inside the main pipeline's harness -> final.json
  python scripts/i106_run.py test BENCH      the chosen harness on the official test tasks, once, against the stored test runs of the main pipeline's harness
env: I106_WS (default results/i106), I69_WORKERS (runs at a time of one program), I106_TOGETHER (steps at a time), I106_MEASURE (programs measured at a time).
Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i104_run as N  # noqa: E402
from baselines import b4_evolve as V  # noqa: E402

BS, C, E, G, H, I, L, P = N.BS, N.C, N.E, N.G, N.H, N.I, N.L, N.P
WS = Path(os.environ.get("I106_WS", C.ROOT / "results" / "i106"))
PAPERS = C.ROOT / "results/i69/papers"
SEEDS, STEPS, SEED = int(os.environ.get("I106_SEEDS", "24")), int(os.environ.get("I106_STEPS", "60")), 106
TOGETHER, MEASURED = int(os.environ.get("I106_TOGETHER", "4")), threading.BoundedSemaphore(int(os.environ.get("I106_MEASURE", "2")))
MOST, LEADERS, FINALISTS, KEPT = 5, 6, 3, 2   # rolls of one program at most / measured again / go to validation / go into the main harness
VAL_ROLLS, TEST_ROLLS, ALPHA = 4, {"appworld": 5, "terminal_bench2": 8}, 0.025
LEVELS = [(0, 0), (0, 3), (3, 15), (15, BS.CALLS)]   # model calls of the program per run, more than / at most
START = "def beside(event, task, steps, act, chat, chat_many, tools, left, memo):\n    return None\n"
OUT = sys.stdout


def say(t):
    print(t, file=OUT, flush=True)


class Place:
    """The companion program as a place for `b4_evolve`."""
    PAPER_CALLS, open_levels, tag = 12, [1, 2, 3, 0], "i106"
    whole, fixed, trial = "the complete module", "", "two complete tasks"

    def __init__(self, bench, ws=WS, host=C.H0_ROOT):
        self.bench, self.d, self.host = bench, ws / bench / "L", host
        (self.d / "runs").mkdir(parents=True, exist_ok=True)
        self.split, ids = C.protocol_tasks(bench, E.CFG[bench])["train"]
        self.ids, self.client = sorted(ids), I.Meter(I.MODEL)
        self.size, self.no = len(self.ids), {t: i for i, t in enumerate(random.Random(SEED).sample(self.ids, len(self.ids)), 1)}
        self.seen, self.lock, self.locks = {}, threading.Lock(), {}
        self.context()

    def h0_runs(self) -> list[dict]:
        return [r for h, r in E.stored(self.bench, set(self.ids)) if h == "H0"]

    def describe(self, r) -> dict:
        """The row of one run."""
        return {**dict.fromkeys(("calls", "actions", "texts", "go_on", "events", "errors"), 0), **N.row(r, self.no)}

    def harness(self) -> str:
        return C.tree_text(self.host, None)

    def facts(self) -> str:
        return E.FACTS.get(self.bench, "")

    def context(self):
        old = self.h0_runs()
        ev = [json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))["events"] for r in old]
        head = [e for x in ev for e in x if e["type"] == "task"]
        self.linter = P.B.Linter(sorted({str(e.get("instruction") or "") for e in head}), self.ids, {e["tool"] for x in ev for e in x if e["type"] == "step"})
        fin, ad = next((e["finish_tool"] for e in head if e.get("finish_tool")), ""), C.adapter(self.bench)
        text = L.PROMPT.split("## Your laboratory")[0].split("program around a fixed model. ", 1)[1]
        self.text = text.format(
            tools=G.mask("\n".join(f"  {t['function']['name']}({', '.join(t['function']['parameters'].get('properties', {}))}): {t['function']['description']}" for t in ad.TOOLS)),
            guidance=G.mask(ad.GUIDANCE), harness=G.mask(self.harness()), limit=max(int(e.get("max_steps") or 0) for e in head),
            fin=f"; the run is handed in with `{fin}`, which does not count" if fin else "", max_literal=G.MAX_LITERAL, imports=", ".join(sorted(P.IMPORTS)),
            go_on=BS.GO_ON, calls=BS.CALLS).strip() + ("\n" + self.facts() if self.facts() else "")

    # ---------------------------------------------------- texts
    shown = staticmethod(lambda code, full=True: code)

    @staticmethod
    def mean(rows, x):
        return sum(r.get(x) or 0 for r in rows) / max(1, len(rows))

    def use(self, rows) -> str:
        return f"{self.mean(rows, 'calls'):.1f} model calls per run"

    def level(self, rows) -> int:
        x = self.mean(rows, "calls")
        return next(i for i, (lo, hi) in enumerate(LEVELS) if x <= hi)

    def want(self, level) -> str:
        lo, hi = LEVELS[level]
        return "The pipeline keeps the best program for every level of use of the model. The program asked for here must make " + (
            f"more than {lo} and at most {hi} model calls per run." if hi else "no model call.")

    def misses(self, level, use) -> str:
        lo, hi = LEVELS[level]
        return "" if lo < use <= hi or use == hi else f"It made {use:.1f} model calls per run; asked for: {'more than %d and at most %d' % (lo, hi) if hi else 'none'}."

    def line(self, rows) -> str:
        by = collections.defaultdict(list)
        for r in rows:
            by[r["task"]].append(r["ok"])
        err = next((r["error"] for r in rows if r.get("error")), "")
        return (f"{sum(sum(v) / len(v) for v in by.values()) / max(1, len(by)):.0%} of runs are right; per run it made {self.use(rows).split(' per')[0]} and {self.mean(rows, 'actions'):.1f} tool calls, "
                f"gave the agent {self.mean(rows, 'texts'):.1f} texts and sent it on {self.mean(rows, 'go_on'):.1f} times; the agent made {self.mean(rows, 'steps'):.0f} tool calls; "
                f"it raised in {sum(bool(r.get('errors')) for r in rows) / max(1, len(rows)):.0%} of the runs; {len(rows)} runs of {len(by)} tasks" + (f"; first error: {err[:200]}" if err else ""))

    def wrong(self, rows, rng, n) -> str:
        by = {}
        for r in rng.sample(rows, len(rows)):
            if not r["ok"]:
                by.setdefault(r["task"], r)
        return "\n\n".join(f"--- run {i}\n" + G.mask(L.show(r, chars=12000)) for i, r in enumerate(list(by.values())[:n], 1)) or "None."

    def lint_text(self, t):
        return P.lint_code("X = 1\n# " + " ".join(t.split()), self.linter, [self.bench, self.bench.split("_")[0]])

    def check(self, code) -> str:
        P.MAX_LITERAL = G.MAX_LITERAL
        try:
            return BS.check(code, P.IMPORTS, lambda s: P.lint_code(s, self.linter, [self.bench, self.bench.split("_")[0]]))
        except SyntaxError as e:
            return f"SyntaxError: {e}"

    # ---------------------------------------------------- runs
    def root(self, code):
        return BS.root_of(code, self.d / "roots" / hashlib.sha256(code.encode()).hexdigest()[:12], self.host)

    def inputs(self, rng) -> list:
        """Two tasks for complete runs that do not count: tasks H0 does not always solve, if there are any."""
        return rng.sample(sorted(t for t, x in V.shares(self.rows("p0")).items() if x < 1) or self.ids, 2)

    def dry(self, code, inputs):
        h = hashlib.sha256(code.encode()).hexdigest()[:12]
        out = self.d / "tries.jsonl"
        with MEASURED:
            try:
                N.episodes(self.bench, self.split, inputs, self.root(code), self.client, f"{self.tag}_{self.bench}_try_{h}", out, "try" + h, 0)
            except RuntimeError as e:
                last = next((str(r["error"]) for r in reversed(I.rows_of(out)) if r["cand"] == "try" + h and r.get("error")), "")
                return f"The runs could not be completed ({e}). The last error: {G.mask(last)[:400]}", True, 0.0
        rows = [self.describe(r) for r in H.clean(I.rows_of(out)) if r["cand"] == "try" + h and r["task_id"] in inputs]
        return "\n\n".join(f"--- run {i}\n" + G.mask(L.show(r, chars=16000)) for i, r in enumerate(rows, 1)), any(r["errors"] or r["error"] for r in rows), self.mean(rows, "calls")

    def halves(self, i):
        """Two halves in which the tasks H0 solves always, sometimes and never are equally many."""
        s = V.shares(self.rows("p0"))
        ts = sorted(random.Random(f"{SEED}{i}").sample(self.ids, len(self.ids)), key=lambda t: s.get(t, 0))
        return ts[::2], ts[1::2]

    def file(self, i):
        return self.d / "runs" / f"{i}.jsonl"

    def rows(self, i) -> list[dict]:
        out = []
        for r in H.clean(I.rows_of(self.file(i))):
            p = r["trajectory_path"]
            if p not in self.seen:
                self.seen[p] = {**self.describe(r), "k": r["k"]}
            out.append(self.seen[p])
        return out

    def todo(self, i, k) -> list[str]:
        """The tasks of roll `k`. After the first roll a program is not run again on tasks that it and H0 solved in every run so far."""
        if i == "p0" or k == 0:
            return self.ids
        sure = lambda j, n: {t for t, x in V.shares([r for r in self.rows(j) if r["k"] < n]).items() if x == 1}
        both = sure("p0", V.FULL) & sure(i, 1)
        return [t for t in self.ids if t not in both]

    def rolls(self, i) -> int:
        h = {(r["task"], r["k"]) for r in self.rows(i)}
        return next((k for k in range(99) if any((t, k) not in h for t in self.todo(i, k))), 99)

    def measure(self, i, code, tasks=None, more=0):
        with self.lock:
            lock = self.locks.setdefault(i, threading.Lock())
        with lock:
            h, full = {(r["task"], r["k"]) for r in self.rows(i)}, self.rolls(i)
            for k, ts in [(0, tasks)] if tasks else [(k, None) for k in range(full, min(full + more, MOST))]:
                ts = ts or self.todo(i, k)
                if any((t, k) not in h for t in ts):
                    with MEASURED:
                        N.episodes(self.bench, self.split, ts, self.root(code), self.client, f"{self.tag}_{self.bench}_{i}_{k}", self.file(i), i, k)
            return self.rows(i)


def search(bench, place=None):
    place = place or Place(bench)
    a = V.Archive(place, place.d / "archive.json")
    if "p0" not in a.programs:
        a.add({"id": "p0", "parent": None, "from": "start", "name": "nothing", "idea": "", "want": 0, "code": START})
    a.runs("p0", place.measure("p0", START, more=V.FULL - place.rolls("p0")))
    say(f"  start: {place.line(a.rows['p0'])}")
    V.Search(place.client, place, a, SEEDS, STEPS, SEED, G.Papers(PAPERS, place.lint_text), say).run(TOGETHER)
    lead = lambda n: sorted((i for i in a.measured() if i != "p0"), key=lambda i: -a.est(i))[:n]
    for _ in range(LEADERS * MOST):
        need = [i for i in lead(LEADERS) if place.rolls(i) < MOST]
        if not need:
            break
        with ThreadPoolExecutor(TOGETHER) as ex:
            for i, rows in zip(need, ex.map(lambda i: place.measure(i, a.programs[i]["code"], more=1), need)):
                a.runs(i, rows)
    for i in lead(LEADERS):
        say(f"  {i} from {a.programs[i]['parent']} ({a.programs[i]['from']}), level {a.level(i)}: {place.line(a.rows[i])}")
    final = [i for i in lead(FINALISTS) if a.est(i) > a.est("p0")]
    (place.d / "final.json").write_text(json.dumps([{"id": i, "code": a.programs[i]["code"]} for i in final]))
    say(f"DONE search, {len(a.programs) - 1} programs, {sum(map(len, a.rows.values()))} runs, {len(final)} go on, tokens {place.client.used}")


def rolls(bench, split, ids, arms, n, out, client, tag):
    for k in range(n):
        for a, root in arms.items():
            N.episodes(bench, split, ids, root, client, f"{tag}_{bench}_{a.replace(' ', '_')}_{k}", out, a, k)
            say(f"  {tag} {a} roll {k + 1} done")


def choose(bench):
    os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
    d, client, out = WS / bench, I.Meter(I.MODEL), WS / bench / "val.jsonl"
    split, ids = C.protocol_tasks(bench, E.CFG[bench])["val"]
    final = json.loads((d / "L" / "final.json").read_text())
    if not final:
        return say("DONE choose: no program beats the start")
    arms = {"H0": C.H0_ROOT} | {t["id"]: BS.root_of(t["code"], d / "roots" / t["id"], C.H0_ROOT) for t in final}
    rolls(bench, split, ids, arms, VAL_ROLLS, out, client, "i106v")
    acc = lambda a: I.acc([r for r in H.clean(I.rows_of(out)) if r["cand"] == a])
    f = d / "kept.json"
    if not f.exists():
        f.write_text(json.dumps(sorted((t["id"] for t in final), key=lambda a: -round(acc(a), 9))[:KEPT]))
    more = {"main": E.current(bench)} | {f"{i} main": BS.root_of(next(t["code"] for t in final if t["id"] == i), d / "roots" / f"{i}_main", E.current(bench)) for i in json.loads(f.read_text())}
    rolls(bench, split, ids, more, VAL_ROLLS, out, client, "i106v")
    arms |= more
    for a in sorted(arms, key=lambda a: -acc(a)):
        say(f"  {a}: {acc(a):.1%}, {VAL_ROLLS} rolls of {len(ids)} tasks")
    win = max(arms, key=lambda a: (round(acc(a), 9), a == "main"))
    (d / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win])}))
    say(f"DONE choose, winner {win}, tokens {client.used}")


def test(bench):
    os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
    f = WS / bench / "final.json"
    won = json.loads(f.read_text()) if f.exists() else {"id": "main"}
    if won["id"] == "main":
        return say("DONE test: the harness from before stays, its test result is known")
    split, ids = C.protocol_tasks(bench, E.CFG[bench])["test"]
    rolls(bench, split, ids, {"new": Path(won["root"])}, TEST_ROLLS[bench], WS / bench / "test.jsonl", I.Meter(I.MODEL), "i106x")
    N.WS, N.OUT, N.host = WS, OUT, E.current   # the registered comparison of I-104 with these runs
    N.analyse(bench)
    say("DONE test")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sys.stdout = open(WS / bench / f"{cmd}.log", "a", buffering=1)  # what the runs print holds task ids: into a file that is never shown
    {"search": search, "choose": choose, "test": test}[cmd](bench)
    say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
