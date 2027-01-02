"""I-73: an agent writes how several measured programs of I-72 work together (baselines/b4_team.py). Rules: docs/ideas_backlog.md.

  python scripts/i73_run.py lab BENCH        after round one of I-72: fix the programs, then three laboratory sessions
  python scripts/i73_run.py confirm BENCH    team, its best single program, current harness and H0 on 100 unused tasks
  python scripts/i73_run.py analyse BENCH
env: I73_WS (default results/i73), I69_WORKERS (per session). Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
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
import i72_run as W  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_lab as LB  # noqa: E402
from baselines import b4_solve as S  # noqa: E402
from baselines import b4_team as T  # noqa: E402
from baselines import common as C  # noqa: E402

OFFERED, MEMBERS, MEMBER_ROLLS = 8, 5, 3   # programs the agent may choose from; per run; stored runs of each per task
SESSIONS, TRIALS = 3, int(os.environ.get("I73_TRIALS", "15"))
LEADERS, ROLLS, CONFIRM_ROLLS, SEED = 4, 6, 2, 73
WS = Path(os.environ.get("I73_WS", C.ROOT / "results" / "i73"))
SRC = Path(os.environ.get("I72_WS", C.ROOT / "results" / "i72"))


class Team(J.Lab):
    def __init__(self, bench):
        I.WS = J.WS = SRC
        self.src = W.Whole(bench)
        I.WS = J.WS = WS
        super().__init__(bench)
        self.ctx |= {"max_calls": W.BUDGET[1], "old_steps": self.ctx["max_steps"], "max_steps": W.BUDGET[0],
                     "h0_line": "Its runs: " + S.line(S.measure(self.h0, self.ms))}
        self.total = T.whole(W.BUDGET, MEMBERS)

    def pool(self):
        """Fixed once: the OFFERED best programs of I-72's first round by success, each with MEMBER_ROLLS runs per task."""
        f = self.d / "pool.json"
        if not f.exists():
            ts = []
            for s in range(1, W.SESSIONS + 1):
                log = json.loads((self.src.d / f"session{s}.json").read_text(encoding="utf-8"))
                assert log["over"], "round one of I-72 is not finished"
                ts += [{**t, "s": s} for t in log["done"]]
            full = lambda t, k: len(self.src.runs(t["s"], t["i"], k)) == len(self.ids)
            ts = [t for t in ts if full(t, 0)]
            acc = lambda t: S.measure(self.src.runs(t["s"], t["i"]), self.ms)["success"]
            for _ in range(len(ts) * MEMBER_ROLLS):  # a program whose further runs disappoint makes room for the next
                best = sorted(ts, key=lambda t: (-acc(t), t["s"], t["i"]))[:OFFERED]
                need = [(t, k) for t in best for k in range(MEMBER_ROLLS) if not full(t, k)]
                if not need:
                    break
                t, k = need[0]
                self.src.part(t["s"], t["i"], t["code"], k, self.ids)
            f.write_text(json.dumps({f"p{n}": t for n, t in enumerate(best, 1)}, ensure_ascii=False, indent=1))
        self.members = json.loads(f.read_text(encoding="utf-8"))
        rs = {n: [r for r in self.src.runs(t["s"], t["i"]) if r["k"] < MEMBER_ROLLS] for n, t in self.members.items()}
        self.good = {r["trajectory_path"] for v in rs.values() for r in v if r["success"]}
        store = collections.defaultdict(lambda: collections.defaultdict(list))
        for n, v in rs.items():
            for r in sorted(v, key=lambda r: r["k"]):
                store[r["task_id"]][n].append(r["trajectory_path"])
        self.store = self.d / "store.json"
        self.store.write_text(json.dumps(store))
        self.codes = {n: t["code"] for n, t in self.members.items()}
        self.text = T.members_text(self.members, rs)
        self.single = max(rs, key=lambda n: (sum(r["success"] for r in rs[n]), n))

    def root(self, name, code, roll=0, live=False):
        return T.root_of(code, self.d / "roots" / name, self.codes, W.BUDGET, MEMBERS, None if live else self.store.resolve(), roll)

    def check_code(self, code):
        import hashlib
        h = hashlib.sha256(code.encode()).hexdigest()[:12]
        ids = random.Random(h).sample(self.ids, W.CHECK)
        why = S.broken(G.evaluate(self.bench, self.split, ids, self.root(f"check_{h}", code), self.client, f"i73_check_{h}",
                                  self.d / "check_runs.jsonl", W.CHECK, {"phase": "check"}, self.total))
        if why:
            raise ValueError(f"not tried on the training tasks (this does not count as a trial): {why}")

    def runs(self, s, i, k=None):
        out = []
        for r in super().runs(s, i, k):
            d = self.d / "roots" / f"s{s}t{i}k{r['k']}"
            if d.is_dir() and r["root_hash"] == self.hashes.setdefault(d, C.tree_hash(d)):
                out.append(r)
        return out

    def trial(self, s, i, code, k=0):
        root = self.root(f"s{s}t{i}k{k}", code, k)
        self.hashes[root] = C.tree_hash(root)
        order = random.Random(SEED).sample(self.ids, len(self.ids))
        for part in (order[:W.FIRST], order):
            left = [t for t in part if t not in {r["task_id"] for r in self.runs(s, i, k)}]
            if left:
                G.evaluate(self.bench, self.split, left, root, self.client, f"i73_lab_s{s}_t{i}_k{k}", self.lab_f, I.WORKERS,
                           {"phase": "lab", "s": s, "i": i, "k": k}, self.total)
            rs = self.runs(s, i, k)
            if not any(r["success"] for r in rs):
                break
        return rs

    def _lab(self):
        self.hashes = {}
        self.pool()
        g = T.gap(json.loads(self.store.read_text()), self.good, MEMBER_ROLLS)
        (self.d / "gap.json").write_text(json.dumps(g))
        if not g["open"]:
            return None, g
        spec = T.spec(self.good, self.text, MEMBER_ROLLS, MEMBERS)
        ctx = {**self.ctx, "code": G.used_files(C.H0_ROOT)}
        m = lambda t: T.measure(self.runs(t["s"], t["i"]), self.good)

        def one(s):
            def run(i, name, idea, code):
                self.check_code(code)
                rs = self.trial(s, i, code)
                st = T.measure(rs, self.good)
                sys.stderr.write(f"  T session {s} trial {i} {name[:50]}: {T.line(st)}; {st['tokens']} tokens\n")
                return rs, st
            return LB.session(self.client, self.bench, ctx, TRIALS, self.lint, run, self.ms, len(self.ids), P.IMPORTS,
                              self.d / f"session{s}.json", runs_of=lambda i: self.runs(s, i, 0), spec=spec)
        with ThreadPoolExecutor(SESSIONS) as ex:
            ts = [{**t, "s": s} for s, d in enumerate(ex.map(one, range(1, SESSIONS + 1)), 1) for t in d]
        n = lambda t: len({r["k"] for r in self.runs(t["s"], t["i"])})
        key = lambda t: (-t["stats"]["success"], t["s"], t["i"])
        while True:
            need = [t for t in sorted(ts, key=key)[:LEADERS] if n(t) < ROLLS]
            if not need:
                break
            t = need[0]
            self.trial(t["s"], t["i"], t["code"], n(t))
            t["stats"] = m(t)
            sys.stderr.write(f"  T leader s{t['s']}t{t['i']} {t['name'][:50]} rolls {n(t)}: {T.line(t['stats'])}\n")
        best = sorted((t for t in ts if n(t) >= ROLLS), key=key)
        (self.d / "lab.json").write_text(json.dumps({"best": best, "all": ts}, ensure_ascii=False, indent=1))
        w = best[0]
        fin = lambda arm, root, tid, st: ((self.d.parent / arm).mkdir(exist_ok=True), (self.d.parent / arm / "final.json").write_text(
            json.dumps({"root": str(root), "id": tid, "train": st})))
        fin("L", self.root("winner_live", w["code"], live=True), f"s{w['s']}t{w['i']}", w["stats"])
        t = self.members[self.single]
        fin("S", self.src.d / "roots" / f"s{t['s']}t{t['i']}", self.single, None)
        return best, len(ts)

    def lab(self):
        with contextlib.redirect_stdout(self.log):  # once for all threads: episode lines hold task ids
            best, n = self._lab()
        if best is None:
            print(f"DONE lab, not opened: on tasks that did not choose them, one of {MEMBER_ROLLS} different programs is right on {n['team']:.1%}, one of "
                  f"{MEMBER_ROLLS} runs of the best program on {n['copies']:.1%}", flush=True)
            return
        for t in best:
            print(f"  T best s{t['s']}t{t['i']} {t['name']}: {T.line(t['stats'])}", flush=True)
        print(f"DONE lab, {n} trials, best single program {self.single}, tokens {self.client.used}", flush=True)


def confirm_ids(bench):
    """The 100 tasks that no other set of any experiment holds."""
    split, early = W.early_ids(bench)
    out = {t for f in (I_IDS, J.confirm_ids, W.confirm_ids) for t in f(bench)[1]} | set(early)
    out |= set(C.protocol_tasks(bench, C.MEDIUM)["test"][1])
    return split, sorted(t for t in C.adapter(bench).list_tasks("heldout") if t not in out)


I_IDS = I.confirm_ids

if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    WS.mkdir(parents=True, exist_ok=True)
    ids = confirm_ids(bench)
    if cmd == "lab":
        sys.stderr = open(WS / "lab.log", "a", buffering=1)
        Team(bench).lab()
    else:
        I.WS = J.WS = WS
        I.confirm_ids = lambda b: ids
        I.ARMS, I.CONFIRM_ROLLS = ("L", "S"), CONFIRM_ROLLS
        run, lim = G.evaluate, {str(json.loads((WS / bench / "L" / "final.json").read_text())["root"]): T.whole(W.BUDGET, MEMBERS)}
        G.evaluate = lambda b, sp, left, root, *a, **k: run(b, sp, left, root, *a, **{**k, "budget": lim.get(str(root), W.BUDGET)})
        {"confirm": I.confirm, "analyse": I.analyse}[cmd](bench)
