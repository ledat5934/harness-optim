"""I-71: an agent with a laboratory for the part of a run before the milestone (baselines/b4_lab.py). Rules: docs/ideas_backlog.md.

  python scripts/i71_run.py lab BENCH        three independent laboratory sessions, then the leaders are measured again
  python scripts/i71_run.py search BENCH     the two best programs -> full harnesses -> full runs -> revisions
  python scripts/i71_run.py confirm BENCH    winner, current harness and H0 on 150 tasks no experiment has used
  python scripts/i71_run.py analyse BENCH
env: I71_WS (default results/i71), I69_WORKERS (per session / process). Task ids and texts are never printed.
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
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_lab as LB  # noqa: E402
from baselines import common as C  # noqa: E402

I.WS = WS = Path(os.environ.get("I71_WS", C.ROOT / "results" / "i71"))
SESSIONS, TRIALS = 3, int(os.environ.get("I71_TRIALS", "20"))
LEADERS, LAB_ROLLS, BUILDS = 3, 3, 3
I.ROUNDS = [(2 * BUILDS, 0, 0), (0, 3, 1), (0, 3, 1)]
SEED = 71


class Lab(I.Search):
    def __init__(self, bench):
        super().__init__("L", bench)
        self.lab_f = self.d / "lab_runs.jsonl"
        ad = C.adapter(bench)
        fin = P.B.resolve_finish(bench, self.h0)
        text = "\n".join(f"  {t['function']['name']}({', '.join(t['function']['parameters'].get('properties', {}))}): "
                         f"{t['function']['description']}" for t in ad.TOOLS if t["function"]["name"] != fin)
        self.ctx |= {"tool_text": text, "h0_line": LB.line(LB.measure(self.h0, self.ms))}
        self.lab_ids = [t for t in self.ids if self.ms.at({"task_id": t, "trajectory_path": next(
            r["trajectory_path"] for r in self.h0 if r["task_id"] == t)}) is not None]  # tasks the milestone can judge

    def trial(self, s, i, name, code, k=0):
        have = {r["task_id"]: r for r in I.rows_of(self.lab_f) if (r["s"], r["i"], r["k"]) == (s, i, k)}
        left = [t for t in self.lab_ids if t not in have]
        if left:
            LB.run_program(self.bench, self.split, left, code, self.client, f"i71_lab_s{s}_t{i}_k{k}", self.lab_f,
                           I.WORKERS, {"phase": "lab", "s": s, "i": i, "k": k})
        return self.runs(s, i, k)

    def runs(self, s, i, k=None):
        return [r for r in I.rows_of(self.lab_f) if (r["s"], r["i"]) == (s, i) and (k is None or r["k"] == k)]

    def lab(self):
        with contextlib.redirect_stdout(self.log):  # once for all threads: episode lines hold task ids
            best, n = self._lab()
        for t in best:
            print(f"  L best s{t['s']}t{t['i']} {t['name']}: {LB.line(t['stats'])}", flush=True)
        print(f"DONE lab, {n} trials, tokens {self.client.used}", flush=True)

    def _lab(self):
        def one(s):
            def run(i, name, idea, code):
                rs = self.trial(s, i, name, code)
                m = LB.measure(rs, self.ms)
                sys.stderr.write(f"  L session {s} trial {i} {name[:50]}: {LB.line(m)}\n")
                return rs, m
            return LB.session(self.client, self.bench, self.ctx, TRIALS, self.lint, run, self.ms, len(self.lab_ids),
                              P.IMPORTS, self.d / f"session{s}.json", runs_of=lambda i: self.runs(s, i, 0))
        with ThreadPoolExecutor(SESSIONS) as ex:
            done = list(ex.map(one, range(1, SESSIONS + 1)))
        ts = [{**t, "s": s} for s, d in enumerate(done, 1) for t in d]
        key = lambda t: (-t["stats"]["reached"], t["stats"]["tokens"])
        for _ in range(LEADERS * LAB_ROLLS):  # the leaders are measured again until they have LAB_ROLLS rolls
            need = [t for t in sorted(ts, key=key)[:LEADERS] if len({r["k"] for r in self.runs(t["s"], t["i"])}) < LAB_ROLLS]
            if not need:
                break
            t = need[0]
            self.trial(t["s"], t["i"], t["name"], t["code"], len({r["k"] for r in self.runs(t["s"], t["i"])}))
            t["stats"] = LB.measure(self.runs(t["s"], t["i"]), self.ms)
        best = sorted((t for t in ts if len({r["k"] for r in self.runs(t["s"], t["i"])}) >= LAB_ROLLS), key=key)
        (self.d / "lab.json").write_text(json.dumps({"best": best, "all": ts}, ensure_ascii=False, indent=1))
        return best, len(ts)

    def plan(self, i, new, a, b, papers):
        if i > 1:
            top = [c["id"] for c in self.ranked()[0][:2]]
            return {"cards": [], "revise": top[:1] * a + top[1:2] * b, "calls": 0}
        cards = []
        for t in json.loads((self.d / "lab.json").read_text())["best"][:2]:
            for n in range(1, BUILDS + 1):
                other = f"\nThis is build {n} of {BUILDS} independent ones that will be compared." if BUILDS > 1 else ""
                cards.append({**LB.card(t), "handover": LB.HANDOVER.format(
                    line=LB.line(t["stats"]), h0=self.ctx["h0_line"], code=t["code"], other=other)})
        return {"cards": cards, "revise": [], "calls": 0}


def confirm_ids(bench):
    """150 tasks outside every train / validation / test set and outside the confirmation set of I-69."""
    split, used = I.confirm_ids(bench)
    test = set(C.protocol_tasks(bench, C.MEDIUM)["test"][1])
    pool = [t for t in C.adapter(bench).list_tasks("heldout") if t not in test | set(used)]
    return split, sorted(random.Random(SEED).sample(pool, I.N_CONFIRM))


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    if cmd == "lab":
        sys.stderr = open(WS / "lab.log", "a", buffering=1) if WS.mkdir(parents=True, exist_ok=True) is None else sys.stderr
        Lab(bench).lab()
    elif cmd == "search":
        Lab(bench).run()
    else:
        ids = confirm_ids(bench)
        I.confirm_ids = lambda b: ids
        I.ARMS = ("L",)
        {"confirm": I.confirm, "analyse": I.analyse}[cmd](bench)
