"""I-100: the branch of the pipeline that won the merge on BrowseComp-Plus (a researcher that reads papers, changes of the whole run, from H0;
I-69) on the other benchmarks, where it has never run. Rules: docs/ideas_backlog.md.

  python scripts/i100_run.py search BENCH   round 1, the early stop, round 2; candidates are measured on the training tasks that can tell harnesses apart
  python scripts/i100_run.py choose BENCH   the two best and the main pipeline's harness, side by side, on all training tasks -> final.json
  python scripts/i100_run.py test BENCH     only if a new harness was chosen: the official test tasks, against the main pipeline's harness
  python scripts/i100_run.py analyse BENCH
env: I100_WS (default results/i100), I69_WORKERS, I100_ONLY (file with the training tasks whose images are on this machine). Task ids and texts are
never printed.
"""
from __future__ import annotations

import collections
import contextlib
import json
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("I69_ROUNDS", "6-0-0,3-2-1")
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i69_run as I  # noqa: E402
import i83_run as E  # noqa: E402

C, G, P = I.C, I.G, I.P
WS = Path(os.environ.get("I100_WS", C.ROOT / "results" / "i100"))
MARGIN, FINALISTS, ROLLS, TEST_ROLLS, ALPHA = 0.05, 2, 3, 5, 0.025
DESIGNER = ("cx/gpt-6.2-sol", "xhigh")   # I-101: the model that reads papers, designs and codes; the model that does the tasks stays the small one
AGAIN = 6   # a run that the gateway or the machine spoiled says nothing about a harness and is made again, this often


def spoiled(r) -> bool:
    return bool(r.get("error")) and (str(r["error"]).startswith(("LLMError", "BudgetExceeded", "ChunkedEncodingError")) or bool(E.LOST.search(str(r["error"]))))


def clean(rows):
    """The first run that counts of every harness, roll and task"""
    out = {}
    for r in rows:
        if not spoiled(r):
            out.setdefault((r.get("cand") or r.get("method"), r["k"], r["task_id"]), r)
    return list(out.values())


def telling(rows) -> set:
    """The tasks that can tell harnesses apart: those that not every stored training run of the harnesses the main pipeline had solves. A task that no
    run has solved yet adds no noise, and the first harness that solves it shows something real."""
    ok = collections.defaultdict(list)
    for r in rows:
        ok[r["task_id"]].append(bool(r["success"]))
    return {t for t, v in ok.items() if not all(v)}


def train(bench):
    split, ids = C.protocol_tasks(bench, E.CFG[bench])["train"]
    only = os.environ.get("I100_ONLY")
    return split, sorted(set(ids) & set(Path(only).read_text().split())) if only else sorted(ids)


def episodes(bench, split, ids, root, client, tag, out, label, log, name):
    """One run per task that counts"""
    for _ in range(AGAIN):
        have = {r["task_id"] for r in clean(I.rows_of(out)) if (r.get("cand") or r.get("method")) == name and r["k"] == label["k"]}
        left = [t for t in ids if t not in have]
        if not left:
            return
        with contextlib.redirect_stdout(log):
            G.evaluate(bench, split, left, root, client, tag, out, I.WORKERS, label)
            log.flush()
    raise RuntimeError(f"{len(left)} runs could not be made")


class Search(I.Search):
    def __init__(self, bench):
        self.arm, self.bench, self.ms = "R", bench, None
        self.d = WS / bench / "R"
        (self.d / "roots").mkdir(parents=True, exist_ok=True)
        self.client, self.runner = I.Designer(*DESIGNER), I.Meter(I.MODEL)  # who writes the harnesses / who does the tasks in every run
        self.runs_f, self.cards_f = self.d / "runs.jsonl", self.d / "cands.jsonl"
        self.log = open(self.d / "episodes.log", "a")  # holds task ids: never printed
        self.split, every = train(bench)
        rows = E.stored(bench, set(every))
        f = self.d / "tasks.json"  # fixed once
        if not f.exists():
            f.write_text(json.dumps(sorted(telling([r for _, r in rows]))))
        self.ids = self.train_ids = json.loads(f.read_text())
        self.h0 = [r for h, r in rows if h == "H0" and r["task_id"] in set(self.ids)]
        P.memo_search(bench)
        self.context()

    def of(self, cid):
        return [r for r in clean(I.rows_of(self.runs_f)) if r["cand"] == cid]

    def roll(self, c, k):
        episodes(self.bench, self.split, self.ids, c["root"], self.runner, f"i100_{c['id']}_k{k}", self.runs_f, {"phase": "search", "cand": c["id"], "k": k}, self.log, c["id"])

    def episodes(self, *a, **k):
        writer, self.client = self.client, self.runner
        try:
            return super().episodes(*a, **k)
        finally:
            self.client = writer

    def smoke(self, root):
        for _ in range(AGAIN):
            n = len(I.rows_of(self.d / "smoke.jsonl"))
            why = super().smoke(root)
            if not any(spoiled(r) for r in I.rows_of(self.d / "smoke.jsonl")[n:]):
                break
        return why

    def ranked(self, by_success=False):
        """By the share solved only; the earlier candidate wins a tie."""
        cs, s = super().ranked(by_success)
        at = {c["id"]: i for i, c in enumerate(I.rows_of(self.cards_f))}
        return sorted(cs, key=lambda c: (-s[c["id"]]["success"], at[c["id"]])), s

    def leader(self):
        """(share solved of the best candidate with all rolls, of H0's stored runs) on the same tasks"""
        cs, s = self.ranked()
        full = [s[c["id"]]["success"] for c in cs if len({r["k"] for r in self.of(c["id"])}) >= I.ROLLS]
        return max(full, default=0.0), I.acc(self.h0)

    def go(self):
        print(f"{len(self.ids)} training tasks can tell harnesses apart; H0 solves {I.acc(self.h0):.1%} of them ({len(self.h0)} stored runs)", flush=True)
        rounds, I.ROUNDS = I.ROUNDS, I.ROUNDS[:1]
        self.run()
        best, h0 = self.leader()
        print(f"  after round 1: best {best:.1%}, H0 {h0:.1%}, needed {h0 + MARGIN:.1%}", flush=True)
        if best < h0 + MARGIN - 1e-9:
            print("DONE search: stopped after round 1", flush=True)
            return
        I.ROUNDS = rounds
        self.run()
        print(f"DONE search, tokens {self.runner.used}, of the designer {self.client.used}", flush=True)


def side_by_side(bench, split, ids, arms, rolls, out, tag, client):
    P.memo_search(bench)
    with open(out.with_suffix(".log"), "a") as log:
        for k in range(rolls):
            for a, root in arms.items():
                episodes(bench, split, ids, root, client, f"{tag}_{a}_k{k}", out, {"phase": tag, "method": a, "k": k}, log, a)
                print(f"  {tag} {a} roll {k + 1} done", flush=True)


def solved(rows, m) -> dict:
    v = collections.defaultdict(list)
    for r in clean(rows):
        if r["method"] == m:
            v[r["task_id"]].append(bool(r["success"]))
    return v


def choose(bench):
    s = Search(bench)
    split, ids = train(bench)
    cs, st = s.ranked()
    top = [c for c in cs if len({r["k"] for r in s.of(c["id"])}) >= I.ROLLS and st[c["id"]]["success"] > I.acc(s.h0)][:FINALISTS]
    if not top:
        print("DONE choose: no candidate beats H0 on the tasks of the search", flush=True)
        return
    arms, out = {"current": str(E.current(bench))} | {c["id"]: c["root"] for c in top}, WS / bench / "choose.jsonl"
    side_by_side(bench, split, ids, arms, ROLLS, out, "i100t", s.runner)
    a = {m: I.acc([r for r in clean(I.rows_of(out)) if r["method"] == m]) for m in arms}
    print("  " + ", ".join(f"{m} {x:.1%}" for m, x in a.items()) + f" on {len(ids)} training tasks, {ROLLS} rolls", flush=True)
    win = max(a, key=lambda m: (a[m], m == "current"))
    if win == "current":
        print("DONE choose: the main pipeline's harness stays", flush=True)
        return
    (WS / bench / "final.json").write_text(json.dumps({"id": win, "root": arms[win]}))
    print(f"DONE choose, winner {win}, tokens {s.runner.used}", flush=True)


def test(bench):
    f = WS / bench / "final.json"
    if not f.exists():
        print("nothing was chosen: no test runs")
        return
    split, ids = C.protocol_tasks(bench, E.CFG[bench])["test"]
    side_by_side(bench, split, ids, {"new": json.loads(f.read_text())["root"]}, TEST_ROLLS, WS / bench / "test.jsonl", "i100x", I.Meter(I.MODEL))
    print("DONE test", flush=True)
    analyse(bench)


def analyse(bench):
    """The one registered comparison: the chosen harness against the stored test runs of the main pipeline's final harness, once, when complete."""
    ids = C.protocol_tasks(bench, E.CFG[bench])["test"][1]
    new, old = solved(I.rows_of(WS / bench / "test.jsonl"), "new"), collections.defaultdict(list)
    if not all(len(new.get(t, [])) == TEST_ROLLS for t in ids):
        print("not complete: no verdict")
        return
    for r in E.test_rows(bench):
        old[r["task_id"]].append(bool(r["success"]))
    m, rng = lambda v: sum(v) / len(v), random.Random(0)
    d = [m(new[t]) - m(old[t]) for t in ids]
    p = (1 + sum(sum(x if rng.random() < .5 else -x for x in d) >= sum(d) - 1e-9 for _ in range(20000))) / 20001
    bs = sorted(m(rng.choices(d, k=len(d))) for _ in range(5000))
    print(f"{len(ids)} test tasks: new {m([m(new[t]) for t in ids]):.1%}, main pipeline {m([m(old[t]) for t in ids]):.1%}, {m(d):+.1%} (95% {bs[125]:+.1%} to {bs[4874]:+.1%}), "
          f"better on {sum(x > 0 for x in d)}, worse on {sum(x < 0 for x in d)}, one-sided p {p:.4f}, threshold {ALPHA}: {'pass' if p <= ALPHA else 'no'}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    WS.mkdir(parents=True, exist_ok=True)
    if cmd == "search":
        Search(bench).go()
    else:
        {"choose": choose, "test": test, "analyse": analyse}[cmd](bench)
    sys.stdout.flush()
    os._exit(0)
