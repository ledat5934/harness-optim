"""I-72: an agent with a laboratory for complete runs (baselines/b4_solve.py). Rules: docs/ideas_backlog.md.

  python scripts/i72_run.py lab BENCH        two rounds of laboratory sessions; the winner is a complete harness
  python scripts/i72_run.py confirm BENCH    winner, current harness and H0 under the same limits, on 150 unused tasks
  python scripts/i72_run.py analyse BENCH
  python scripts/i72_run.py early|early-analyse BENCH   the best trial when the user asked for a test (EARLY), on 100 other
                                                        unused tasks; nothing of it goes back to the laboratory
env: I72_WS (default results/i72), I69_WORKERS (per session). Task ids and texts are never printed.
"""
from __future__ import annotations

import contextlib
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i69_run as I  # noqa: E402
import i71_run as J  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_lab as LB  # noqa: E402
from baselines import b4_solve as S  # noqa: E402
from baselines import common as C  # noqa: E402

BUDGET = (100, 200)  # tool calls, model calls of a run: for every harness compared here
SESSIONS, TRIALS = 3, int(os.environ.get("I72_TRIALS", "15"))
LEADERS, ROLLS = 4, (3, 5)  # rolls of the leaders after round 1 / round 2
CONFIRM_ROLLS, SEED = 3, 72
CHECK, FIRST = 4, 20  # tasks of the check before a trial; tasks after which a trial that solved none stops
EARLY, EARLY_N, EARLY_ROLLS, EARLY_SEED = "s2t1", 100, 2, 721
WS = Path(os.environ.get("I72_WS", C.ROOT / "results" / "i72"))


class Whole(J.Lab):
    name, budget, start = "i72", BUDGET, C.H0_ROOT  # (tool calls, model calls) of a run, None: the benchmark's own; the harness a program is put into

    def __init__(self, bench):
        super().__init__(bench)
        steps = self.ctx["max_steps"]
        b = self.budget or (steps, G.CALLS_PER_STEP * steps)
        self.ctx |= {"max_calls": b[1], "old_steps": steps, "max_steps": b[0], "code": G.used_files(self.start),
                     "h0_line": "Its runs: " + S.line(S.measure(self.h0, self.ms))}

    def full(self, s):
        """May session s start no further trial, whatever its number?"""
        return False

    def stats(self, s, rs):
        return S.measure(rs, self.ms)

    def seen(self, s) -> dict:
        """What session s may look at besides its own trials: arguments of b4_lab.session."""
        return {}

    def check(self, code, s):
        """A few runs before a trial: a program that raises or returns nothing is sent back and does not count."""
        import hashlib
        h = hashlib.sha256(code.encode()).hexdigest()[:12]
        ids = random.Random(h).sample(self.ids, CHECK)
        rs = G.evaluate(self.bench, self.split, ids, S.root_of(code, self.d / "roots" / f"check_s{s}_{h}", self.start), self.client,
                        f"{self.name}_check_s{s}_{h}", self.d / "check_runs.jsonl", CHECK, {"phase": "check", "s": s}, self.budget)
        why = S.broken(rs)
        if why:
            raise ValueError(f"not tried on the training tasks (this does not count as a trial): {why}")
        return rs

    def runs(self, s, i, k=None):
        """Only runs of the program that is trial i now: an interrupted trial may have left runs of another one."""
        d = self.d / "roots" / f"s{s}t{i}"
        h = C.tree_hash(d) if d.is_dir() else None
        return [r for r in super().runs(s, i, k) if r["root_hash"] == h]

    def trial(self, s, i, code, k=0):
        S.root_of(code, self.d / "roots" / f"s{s}t{i}", self.start)
        order = random.Random(SEED).sample(self.ids, len(self.ids))
        for part in (order[:FIRST], order):
            self.part(s, i, code, k, part)
            rs = self.runs(s, i, k)
            if not any(r["success"] for r in rs):
                break
        return rs

    def part(self, s, i, code, k, ids):
        left = [t for t in ids if t not in {r["task_id"] for r in self.runs(s, i, k)}]
        if left:
            G.evaluate(self.bench, self.split, left, S.root_of(code, self.d / "roots" / f"s{s}t{i}", self.start), self.client,
                       f"{self.name}_lab_s{s}_t{i}_k{k}", self.lab_f, I.WORKERS, {"phase": "lab", "s": s, "i": i, "k": k}, self.budget)

    def sessions(self, ss, extra):
        def one(s):
            ctx = {**self.ctx, "extra": extra(s) if callable(extra) else extra}

            def run(i, name, idea, code):
                self.check(code, s)
                rs = self.trial(s, i, code)
                m = self.stats(s, rs)
                sys.stderr.write(f"  W session {s} trial {i} {name[:50]}: {S.line(m)}\n")
                return rs, m
            return LB.session(getattr(self, "writer", None) or self.client, self.bench, ctx, TRIALS, self.lint, run, self.ms, len(self.ids), P.IMPORTS,
                              self.d / f"session{s}.json", runs_of=lambda i: self.runs(s, i, 0), spec=S.Solve,
                              enough=lambda: self.full(s), **self.seen(s))
        with ThreadPoolExecutor(len(ss)) as ex:
            done = list(ex.map(one, ss))
        return [{**t, "s": s} for s, d in zip(ss, done) for t in d]

    def leaders(self, ts, rolls):
        """The LEADERS best by success, each measured `rolls` times; a leader that falls back makes room for the next."""
        n = lambda t: len({r["k"] for r in self.runs(t["s"], t["i"])})
        key = lambda t: (-t["stats"]["success"], -t["stats"]["reached"], t["s"], t["i"])
        for t in ts:
            t["stats"] = S.measure(self.runs(t["s"], t["i"]), self.ms)
        while True:
            need = [t for t in sorted(ts, key=key)[:LEADERS] if n(t) < rolls]
            if not need:
                return sorted((t for t in ts if n(t) >= rolls), key=key)
            t = need[0]
            self.trial(t["s"], t["i"], t["code"], n(t))
            t["stats"] = S.measure(self.runs(t["s"], t["i"]), self.ms)
            sys.stderr.write(f"  W leader s{t['s']}t{t['i']} {t['name'][:50]} rolls {n(t)}: {S.line(t['stats'])}\n")

    def _lab(self):
        first = self.sessions(range(1, SESSIONS + 1), "")
        best = self.leaders(first, ROLLS[0])[:LEADERS]
        f = self.d / "notebook.md"
        if not f.exists():  # fixed once: a resumed session must continue the conversation it began
            f.write_text(S.notebook(best, [t for t in first if t not in best]), encoding="utf-8")
        ts = first + self.sessions(range(SESSIONS + 1, 2 * SESSIONS + 1), f.read_text(encoding="utf-8"))
        best = self.leaders(ts, ROLLS[1])
        w = best[0]
        (self.d / "lab.json").write_text(json.dumps({"best": best, "all": ts}, ensure_ascii=False, indent=1))
        (self.d / "final.json").write_text(json.dumps({"root": str(self.d / "roots" / f"s{w['s']}t{w['i']}"), "id":
                                                       f"s{w['s']}t{w['i']}", "train": w["stats"]}))
        return best, len(ts)

    def lab(self):
        with contextlib.redirect_stdout(self.log):  # once for all threads: episode lines hold task ids
            best, n = self._lab()
        for t in best:
            print(f"  W best s{t['s']}t{t['i']} {t['name']}: {S.line(t['stats'])}", flush=True)
        print(f"DONE lab, {n} trials, tokens {self.client.used}", flush=True)


def confirm_ids(bench):
    """150 tasks outside every train / validation / test set and outside the confirmation sets of I-69 and I-71."""
    split, used = J.confirm_ids(bench)
    _, used2 = I.confirm_ids(bench)
    test = set(C.protocol_tasks(bench, C.MEDIUM)["test"][1])
    pool = [t for t in C.adapter(bench).list_tasks("heldout") if t not in test | set(used) | set(used2)]
    return split, sorted(random.Random(SEED).sample(pool, I.N_CONFIRM))


def early_ids(bench):
    """Outside every set above and outside the tasks kept for this experiment's own confirmation."""
    split, kept = confirm_ids(bench)
    used = {t for f in (J.confirm_ids, I.confirm_ids) for t in f(bench)[1]}
    out = used | set(kept) | set(C.protocol_tasks(bench, C.MEDIUM)["test"][1])
    pool = [t for t in C.adapter(bench).list_tasks("heldout") if t not in out]
    return split, sorted(random.Random(EARLY_SEED).sample(pool, EARLY_N))


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    ids = confirm_ids(bench)
    I.WS = J.WS = WS
    WS.mkdir(parents=True, exist_ok=True)
    if cmd == "lab":
        sys.stderr = open(WS / "lab.log", "a", buffering=1)
        Whole(bench).lab()
    else:
        rolls = CONFIRM_ROLLS
        if cmd.startswith("early"):
            ids, rolls = early_ids(bench), EARLY_ROLLS
            I.WS = WS / "early"
            f = I.WS / bench / "L" / "final.json"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"root": str(WS / bench / "L" / "roots" / EARLY), "id": EARLY}))
            cmd = {"early": "confirm", "early-analyse": "analyse"}[cmd]
        I.confirm_ids = lambda b: ids
        I.ARMS, I.CONFIRM_ROLLS = ("L",), rolls
        run = G.evaluate
        G.evaluate = lambda *a, **k: run(*a, **{**k, "budget": BUDGET})
        {"confirm": I.confirm, "analyse": I.analyse}[cmd](bench)
