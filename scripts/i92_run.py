"""I-92, the second lap: a laboratory has replaced the search tool, so the place where runs fail has moved; the loop around the model is searched
again, now from the harness that has the new tool, instead of keeping a loop that was improved for the old one. Rules: docs/ideas_backlog.md.

  python scripts/i92_run.py base BENCH      complete runs of the starting point (H0 with the tool the pipeline found, I-89) on the 35 laboratory questions
  python scripts/i92_run.py lab BENCH       independent sessions of the laboratory of I-72, then sessions that read the notes of the first ones;
                                            a trial is one complete run per laboratory question
  python scripts/i92_run.py choose BENCH    the best program of each session against the starting point on the 45 questions no session saw -> final.json;
                                            the merge step (I-82) takes it as one more base
env: I92_WS (default results/i92), I69_WORKERS (per session), I92_DESIGNER ("model:effort": who writes the programs, I-102; the model that does the
tasks stays the same). Task ids and texts are never printed.
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i72_run as W  # noqa: E402
import i82_merge as U  # noqa: E402

I, J, S, G, P, C, R, T, LB = W.I, W.J, W.S, W.G, W.P, W.C, U.R, U.T, W.LB
WS = Path(os.environ.get("I92_WS", C.ROOT / "results" / "i92"))
FREE, READERS, W.TRIALS = 4, 2, int(os.environ.get("I92_TRIALS", "7"))  # sessions that know nothing of each other / that read their notes
SESSIONS = FREE + READERS
ALLOW = float(os.environ.get("I92_TOKENS", "30e6"))  # the capacity of one session: a physical limit, no program is judged by it
DESIGNER = os.environ.get("I92_DESIGNER", "")
BASE_ROLLS, ROLLS, KEPT, BASE = 3, 3, 3, "H0" + U.TOOL
PAIRED, MOST_PAIRS = (2, 4, 6), 12  # sessions that may also look at a wrong and a right run of the same question / how many of these pairs
ZERO = """Trial 0 is the harness you start from: `show_run(0, kind)` shows one of its {n} runs on the training tasks, at most {most} of them.
"""
PAIRS = """`show_pair(n)`: two runs of the harness you start from on the same training task, one that did not solve it and one that did; n is 1 to {n}, at most
{most} pairs.
"""
CAPACITY = """The capacity of the laboratory is {m:.0f} million tokens for all trials of this session together. It is a limit, not a goal: programs are
compared by the share of solved tasks only. Every result says what is left. A program that needs more for a full trial than what is left is sent
back after its first check.
"""


def start(bench) -> Path:
    return Path(json.loads((C.ROOT / "results" / "i89" / bench / "L" / "final.json").read_text())["root"])


def fit_ids() -> set:
    return set(json.loads((R.WS / "data.json").read_text())["fit"])


def tokens(rs) -> int:
    return sum(I.limits(r).get("tokens", r["tokens"]) for r in rs)


class Lap(W.Whole):
    name, budget = "i92", None

    def __init__(self, bench):
        self.start = start(bench)
        self.writer = I.Designer(*DESIGNER.split(":")) if DESIGNER else None
        super().__init__(bench)
        self.ctx["code"] += f"\n\n### FILE: {T.FILE} (answers the calls of `search`; not yours to change)\n{(self.start / T.FILE).read_text(encoding='utf-8')}"

    def context(self):
        """Everything the agent is told comes from the starting point's own runs on the laboratory questions."""
        fit = fit_ids()
        self.ids = [t for t in self.ids if t in fit]
        self.h0 = list(U.M.clean(I.rows_of(self.d / "base.jsonl")).values())
        assert len(self.h0) == BASE_ROLLS * len(self.ids), "run `base` first"
        super().context()

    def runs(self, s, i, k=None):
        return [r for r in super().runs(s, i, k) if not R.refused(r)]

    def part(self, s, i, code, k, ids):
        for _ in range(5):  # what the gateway refused is run again
            super().part(s, i, code, k, ids)
            if set(ids) <= {r["task_id"] for r in self.runs(s, i, k)}:
                break

    def left(self, s) -> float:
        return ALLOW - tokens(r for f in (self.lab_f, self.d / "check_runs.jsonl") for r in I.rows_of(f) if r["s"] == s)

    def full(self, s):
        return self.left(s) < tokens(self.h0) / BASE_ROLLS  # not even the starting point could be run once more

    def stats(self, s, rs):
        return {**super().stats(s, rs), "left": max(0.0, self.left(s))}

    def check(self, code, s):
        rs = super().check(code, s)
        need, left = tokens(rs) / len(rs) * len(self.ids), self.left(s)
        if need > left:
            raise ValueError(f"not tried on the training tasks (this does not count as a trial): from its {len(rs)} check runs a trial of this program "
                             f"would take about {need / 1e6:.1f} million tokens; {max(0.0, left) / 1e6:.1f} million are left")
        return rs

    def pairs(self) -> list[tuple]:
        """(a wrong run, a right run) of every laboratory question the starting point solved in some of its rolls, in a fixed order that tells nothing"""
        by = {t: sorted((r for r in self.h0 if r["task_id"] == t), key=lambda r: r["k"]) for t in self.ids}
        got = [(next(r for r in rs if not r["success"]), next(r for r in rs if r["success"])) for rs in by.values() if len({bool(r["success"]) for r in rs}) == 2]
        return W.random.Random(W.SEED).sample(got, len(got))

    def show_pair(self, a, seen):
        ps, n = self.pairs(), int(a["n"])
        if not 1 <= n <= len(ps):
            return f"n is 1 to {len(ps)}"
        seen.add(n)
        if len(seen) > MOST_PAIRS:
            seen.discard(n)
            return f"at most {MOST_PAIRS} pairs"
        return "\n\n".join(f"=== {w} run ===\n{G.mask(LB.transcript(r, self.ms, S.Solve.chars))}" for w, r in zip(("the wrong", "the right"), ps[n - 1]))

    def seen(self, s):
        seen, tool = set(), G._tool("show_pair", "Show a wrong and a right run of the starting harness on the same training task.", {"n": {"type": "integer"}}, ["n"])
        return {"zero": self.h0, "more": [(tool, lambda a: self.show_pair(a, seen))] if s in PAIRED and self.pairs() else []}

    def told(self, s) -> str:
        n = len(self.pairs())
        return (ZERO.format(n=len(self.h0), most=LB.ZERO_SHOWS) + (PAIRS.format(n=n, most=MOST_PAIRS) if s in PAIRED and n else "")
                + CAPACITY.format(m=ALLOW / 1e6))

    def lab(self):
        with contextlib.redirect_stdout(self.log):  # once for all threads: episode lines hold task ids
            ts = self.sessions(range(1, FREE + 1), self.told)
            f = self.d / "notebook.md"
            if not f.exists():  # fixed once: a resumed session must continue the conversation it began
                f.write_text(notes(ts, len(self.ids)), encoding="utf-8")
            ts = ts + self.sessions(range(FREE + 1, SESSIONS + 1), lambda s: f.read_text(encoding="utf-8") + self.told(s))
        (self.d / "lab.json").write_text(json.dumps({"all": ts}, ensure_ascii=False, indent=1))
        base = I.acc(self.h0)
        for t in ts:
            print(f"  s{t['s']}t{t['i']} {t['name'][:60]}: {S.line({k: v for k, v in t['stats'].items() if k != 'left'})}", flush=True)
        print(f"DONE lab, {len(ts)} trials, the starting point solves {base:.1%}, tokens {self.client.used}"
              + (f", of the designer {self.writer.used}" if self.writer else ""), flush=True)


def notes(ts, n) -> str:
    """The best program of each free session with its code, the other trials in one line each; numbers as the sessions saw them."""
    best = finalists(ts, n)
    show = [{**t, "stats": {k: v for k, v in t["stats"].items() if k != "left"}} for t in best]
    return S.notebook(show, [t for t in ts if t not in best], "measured once")


def finalists(ts, n) -> list[dict]:
    """The best complete trial of each session by the share solved, then by the milestone, then the earlier one."""
    out = []
    for s in range(1, SESSIONS + 1):
        mine = [t for t in ts if t["s"] == s and t["stats"]["runs"] == n and t["stats"]["success"] > 0]
        out += sorted(mine, key=lambda t: (-t["stats"]["success"], -t["stats"]["reached"], t["i"]))[:1]
    return out


def base(bench):
    split, ids = C.protocol_tasks(bench, C.MEDIUM)["train"][0], sorted(fit_ids())
    client, d = I.Meter(I.MODEL), WS / bench / "L"
    d.mkdir(parents=True, exist_ok=True)
    U.rolls(bench, split, ids, {BASE: start(bench)}, range(BASE_ROLLS), d / "base.jsonl", "i92b", client)
    rs = U.M.clean(I.rows_of(d / "base.jsonl")).values()
    print(f"DONE base, {I.acc(rs):.1%} of {len(rs)} runs, tokens {client.used}", flush=True)


def choose(bench):
    split, ids = C.protocol_tasks(bench, C.MEDIUM)["train"][0], R.unseen_ids(bench)
    client, d = I.Meter(I.MODEL), WS / bench / "L"
    final = finalists(json.loads((d / "lab.json").read_text())["all"], len(fit_ids()))
    arms = {BASE: start(bench)} | {f"s{t['s']}t{t['i']}{U.TOOL}": d / "roots" / f"s{t['s']}t{t['i']}" for t in final}
    out = d / "unseen.jsonl"
    rs = lambda a, ks: [r for r in U.M.clean(I.rows_of(out)).values() if r["method"] == a and r["k"] in ks]
    U.rolls(bench, split, ids, arms, range(1), out, "i92u", client)
    lead = sorted((a for a in arms if a != BASE), key=lambda a: -round(I.acc(rs(a, (0,))), 9))[:KEPT]  # by the first roll alone: a restart keeps them
    U.rolls(bench, split, ids, {a: arms[a] for a in (BASE, *lead)}, range(1, ROLLS), out, "i92u", client)
    for a in arms:
        print(f"  {a}: {I.stats(rs(a, range(ROLLS)))}", flush=True)
    win = max((BASE, *lead), key=lambda a: round(I.acc(rs(a, range(ROLLS))), 9))  # the starting point comes first, so it wins a tie
    if win == BASE:
        return print(f"DONE choose: no program beats the starting point, tokens {client.used}", flush=True)
    (d / "final.json").write_text(json.dumps({"root": str(arms[win]), "id": win.removesuffix(U.TOOL), "unseen": I.stats(rs(win, range(ROLLS))), "start": I.stats(rs(BASE, range(ROLLS)))}))
    print(f"DONE choose, winner {win.removesuffix(U.TOOL)}, tokens {client.used}", flush=True)


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    I.WS = J.WS = WS
    (WS / bench / "L").mkdir(parents=True, exist_ok=True)
    if cmd == "lab":
        sys.stderr = open(WS / "lab.log", "a", buffering=1)
        Lap(bench).lab()
    else:
        {"base": base, "choose": choose}[cmd](bench)
    sys.stdout.flush()
    os._exit(0)  # the tool processes end with this one
