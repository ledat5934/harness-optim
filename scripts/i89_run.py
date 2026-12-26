"""I-89: the tool laboratory with the right to build rankings of its own (baselines/b4_index.py). Rules: docs/ideas_backlog.md.

  python scripts/i89_run.py lab BENCH      independent sessions on the stored queries of I-76's 35 laboratory questions (no agent runs)
  python scripts/i89_run.py oneshot BENCH  the control: the same description without a laboratory, independent draws
  python scripts/i89_run.py rank BENCH     every tool on stored queries of the questions no session saw (no model call) -> rank.json
  python scripts/i89_run.py full BENCH     the finalists, the best tool of I-76 and H0 in complete runs on those questions -> final.json
env: I89_WS (default results/i89), I69_WORKERS. Task ids and texts are never printed.
"""
from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i76_run as R  # noqa: E402
from baselines import b4_index as X  # noqa: E402

I, J, P, T, C = R.I, R.J, R.P, R.T, R.C
WS = Path(os.environ.get("I89_WS", C.ROOT / "results" / "i89"))
SESSIONS, TRIALS, CODES, DRAWS = 4, int(os.environ.get("I89_TRIALS", "12")), int(os.environ.get("I89_CODES", "30")), 4
FIRST, KEPT, MORE = 3, 2, 3      # rolls of every arm / tools that go on, next to H0 / their extra rolls
READ_ALL = "Reading all documents once takes about {} minutes."
total = lambda x: x["met"] + x["answer"]


class Lab(R.Lab):
    def __init__(self, bench):
        super().__init__(bench)
        f = WS / "read_minutes.json"  # measured once: how long one pass over the collection takes here
        if not f.exists():
            p = T.Proc("def prepare(corpus):\n    return sum(len(corpus.text(d)) for d in corpus.ids())\n\n\n" + T.BASE, cache=False)
            f.write_text(json.dumps(max(1, round(p.prepare_s / 60))))
            p.close()
        self.pctx = X.ctx(self.pctx, READ_ALL.format(json.loads(f.read_text())))

    def check_tool(self, code):
        return X.check(code, P.IMPORTS, self.lint, self.docids)

    def score_it(self, code, s):
        code = X.finished(code)
        why = X.try_out(code, self.D["n_docs"], self.examples[0]["runs"][0][0])
        if why:
            raise T.Dead(why)
        r = self.tier1(code)
        if r["s"] > T.MEAN_S:
            raise T.Dead(f"{r['s']} s per call on average; at most {T.MEAN_S}")
        text = T.line(r, self.D["base"]["fit"])
        sys.stderr.write(f"  X session {s}: {text}\n")
        return r, text

    def one(self, s):
        return T.session(self.client, self.bench, self.pctx, TRIALS, CODES, lambda c: self.score_it(c, s), lambda c: T.analyse(c, self.examples),
                         self.check_tool, lambda c: T.safe(c, P.IMPORTS), self.d / f"tool_session{s}.json", X.PROMPT)

    def lab(self):
        with ThreadPoolExecutor(SESSIONS) as ex:
            got = list(ex.map(self.one, range(1, SESSIONS + 1)))
        for s, ts in enumerate(got, 1):
            for t in ts:
                print(f"  s{s}t{t['i']} {t['name'][:70]}: {T.line(t['stats'], self.D['base']['fit'])}", flush=True)
        print(f"DONE lab, {sum(map(len, got))} tools measured, tokens {self.client.used}", flush=True)

    def oneshot(self):
        """Every draw counts; one that is refused or cannot be prepared counts as the original tool."""
        f = self.d / "oneshot.json"
        have = json.loads(f.read_text()) if f.exists() else []
        while len(have) < DRAWS:
            code = X.one_shot(self.client, self.bench, self.pctx, "oneshot")
            why = self.check_tool(code)
            why = why or X.try_out(X.finished(code), self.D["n_docs"], self.examples[0]["runs"][0][0])
            have.append({"id": f"o{len(have) + 1}", "code": code, "why": why})
            f.write_text(json.dumps(have, ensure_ascii=False, indent=1))
            print(f"  o{len(have)} {'refused: ' + why[:160] if why else 'accepted'}", flush=True)
        print(f"DONE oneshot, tokens {self.client.used}", flush=True)

    def tools(self) -> dict:
        out = {"original": T.BASE}
        for s in range(1, SESSIONS + 1):
            p = json.loads((self.d / f"tool_session{s}.json").read_text())
            assert p["over"], f"session {s} is not finished"
            out |= {f"s{s}t{t['i']}": X.finished(t["code"]) for t in p["done"]}
        f = self.d / "oneshot.json"
        return out | {o["id"]: X.finished(o["code"]) for o in (json.loads(f.read_text()) if f.exists() else []) if not o["why"]}

    def rank(self):
        """Both scores on questions no session saw; the best sum of each session goes on, with the best sum of I-76."""
        runs, D = R.unseen_queries(self.bench)
        f, tools = self.d / "rank_scores.json", self.tools()
        have = json.loads(f.read_text()) if f.exists() else {}
        for i in sorted(tools, key=lambda i: str(T.cache_of(tools[i]))):  # tools that share an index one after the other
            if i not in have:
                try:
                    x = T.score(runs, T.replay_procs(tools[i], [r["queries"] for r in runs], R.PROCS), D["evidence"], D["answers"], D["short"])
                    have[i] = {k: x[k] for k in ("met", "met_in_3", "answer", "errors", "s")}
                except T.Dead as e:
                    have[i] = {"met": 0.0, "met_in_3": 0.0, "answer": 0.0, "errors": 1.0, "s": 0.0, "dead": str(e)[:200]}
                f.write_text(json.dumps(have))
            x = have[i]
            print(f"  {i}: evidence shown in {x['met']:.1%} of runs (first 3 queries {x['met_in_3']:.1%}); reference answer in the shown text in "
                  f"{x['answer']:.1%}; {x['errors']:.1%} of calls raised; {x['s']:.2f} s per call", flush=True)
        final = [{"id": i, "code": tools[i]} for i in finalists(have)]
        old = self.best_of_i76()
        (self.d / "rank.json").write_text(json.dumps(final + ([old] if old else [])))
        print(f"DONE rank, {len(final)} go to complete runs: {' '.join(t['id'] for t in final)}; with {old['id'] if old else 'no tool'} of I-76", flush=True)

    def best_of_i76(self):
        d = R.WS / self.bench / "L"
        have = {k: v for k, v in json.loads((d / "rank_scores.json").read_text()).items() if k != "original"}
        n = sum(len(json.loads(f.read_text())["done"]) for f in d.glob("tool_session*.json"))
        assert len(have) == n, f"I-76 has scored {len(have)} of {n} tools"  # run again when it is done
        s, t = max(have, key=lambda i: total(have[i]))[1:].split("t")
        code = next(x["code"] for x in json.loads((d / f"tool_session{s}.json").read_text())["done"] if x["i"] == int(t))
        return {"id": f"I76s{s}t{t}", "code": code}

    def full(self):
        """All arms side by side, FIRST rolls each; H0 and the KEPT best tools get MORE. The share of right answers alone decides."""
        arms, ids = {"H0": C.H0_ROOT}, R.unseen_ids(self.bench)
        tools = {t["id"]: t for t in json.loads((self.d / "rank.json").read_text())}
        for i, t in tools.items():
            arms[i] = T.root_of(t["code"], self.d / "roots" / i, C.H0_ROOT)
            T.live(t["code"])  # prepared before the clock of a run starts
        rs = lambda i: [r for r in I.rows_of(self.runs_f) if r["cand"] == i and not R.refused(r)]
        acc = lambda i: I.acc(rs(i))

        def roll(i, k):
            for _ in range(5):  # what the gateway refused is run again
                left = [t for t in ids if t not in {r["task_id"] for r in rs(i) if r["k"] == k}]
                if not left:
                    break
                self.episodes(arms[i], left, f"i89_{i}_k{k}", self.runs_f, {"phase": "search", "cand": i, "k": k})
            print(f"  {i} roll {k}: {I.stats(rs(i))}", flush=True)
        for k in range(FIRST):
            for i in arms:
                roll(i, k)
        f = self.d / "kept.json"  # fixed once: a restart must not choose again after more runs
        if not f.exists():
            f.write_text(json.dumps(sorted(tools, key=lambda i: -acc(i))[:KEPT]))
        lead = json.loads(f.read_text())
        for k in range(FIRST, FIRST + MORE):
            for i in ["H0", *lead]:
                roll(i, k)
        for i in arms:
            print(f"  {i} solved {acc(i):.1%} in {len(rs(i))} runs; tool errors {sum(I.limits(r).get('tool_errors', 0) for r in rs(i))}", flush=True)
        win = max(lead, key=acc)
        if acc(win) <= acc("H0"):
            return print("DONE full: no tool beats the original one", flush=True)
        for d in (self.d, R.WS / self.bench / "L"):  # the merge step and all that follows read the tool where I-76 would have left it
            (d / "final.json").write_text(json.dumps({"root": str(arms[win]), "id": win, "unseen": I.stats(rs(win)), "h0": I.stats(rs("H0"))}))
        print(f"DONE full, winner {win}, tokens {self.client.used}", flush=True)


def finalists(have) -> list:
    """The best sum of each session, if it beats the original tool's; the earliest wins a tie. One-shot tools are a control, not candidates."""
    out = []
    for s in range(1, SESSIONS + 1):
        mine = sorted((i for i in have if i.startswith(f"s{s}t") and total(have[i]) > total(have["original"])), key=lambda i: int(i.split("t")[1]))
        out += [max(mine, key=lambda i: total(have[i]))] if mine else []
    return out


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    ids = R.confirm_ids(bench)
    R.confirm_ids = lambda b: ids  # fixed before anything below changes the other scripts' settings
    I.WS = J.WS = WS
    (WS / bench / "L").mkdir(parents=True, exist_ok=True)
    sys.stderr = open(WS / "lab.log", "a", buffering=1)
    getattr(Lab(bench), cmd)()
    os._exit(0)  # the tool processes end with this one
