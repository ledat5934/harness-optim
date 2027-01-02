"""I-107: the second place of BrowseComp-Plus for the small-step search (baselines/b4_evolve.py): after the search tool (I-105) a program that
accompanies the whole run (baselines/b4_beside.py). One model in every role. Rules: docs/ideas_backlog.md.

  python scripts/i107_run.py search browsecomp_plus   on the 50 training questions of B1-B3, in H0 with the search tool the pipeline has by then
  python scripts/i107_run.py choose browsecomp_plus   on the 30 validation questions, first there, then inside the harness I-105 delivered
  python scripts/i107_run.py test browsecomp_plus     100 official test questions, once, only if a new version is delivered
env: I107_WS (default results/i107), I106_SEEDS, I106_STEPS, I106_TOGETHER, I106_MEASURE, I69_WORKERS. Question ids and texts are never printed.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

os.environ.setdefault("I106_SEEDS", "32")
os.environ.setdefault("I106_STEPS", "80")
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i105_run as O  # noqa: E402
import i106_run as X  # noqa: E402

A, C, I, J, Q, R, S, T, U, BS = O.A, X.C, X.I, O.J, O.Q, O.R, O.S, O.T, O.U, X.BS
WS = Path(os.environ.get("I107_WS", C.ROOT / "results" / "i107"))
VAL_ROLLS, TEST_ROLLS, ALPHA = 4, 3, 0.025
say = X.say


def before(bench) -> tuple[Path, Path]:
    """(H0 with the best search tool of I-105 on the validation questions, the harness I-105 delivered)"""
    d = O.WS / bench
    acc = lambda a: U.solved(Q.verdicts(d / "val.jsonl")[a])
    ts = [t["id"] for t in json.loads((d / "L" / "final.json").read_text())]
    main = Path(O.delivered(bench)["root"])
    if not ts:  # I-105 ended without a program: the tool from before
        prepare, start = O.adopted(bench)
        return S.root_of(prepare + "\n" + start, d / "roots" / "p0", d / "L" / "roots" / "h0"), main
    return d / "roots" / max(["p0"] + ts, key=lambda a: (round(acc(a), 9), a == "p0")), main


class Place(X.Place):
    tag = "i107"

    def __init__(self, bench):
        self.lab = R.Lab(bench)
        self.D, self.stored = self.lab.D, []
        X.P.memo_search(bench)
        host = before(bench)[0]
        for mod in (T, S):
            f = Path(host) / mod.FILE
            if f.exists():
                mod.live(f.read_text(encoding="utf-8"))
        super().__init__(bench, WS, host)
        assert set(self.ids) <= set(self.D["fit"] + self.D["select"])
        self.docids = {str(x) for v in self.D["evidence"].values() for x in v}

    def h0_runs(self):
        return [r for r in I.rows_of(C.ROOT / "results/medium_luna6low" / f"h0_{self.bench}.jsonl")
                if r.get("phase") == "train" and r["task_id"] in set(self.ids) and Path(r["trajectory_path"]).is_file()]

    def harness(self):
        parts = [(f, w) for f, w in ((S.FILE, "answers the tool `search`"), (T.FILE, "answers the tool `search`"), (A.FILE, "runs when an answer is handed in"))
                 if (self.host / f).exists()]
        return super().harness() + "".join(f"\n\n### FILE: {f} ({w})\n{(self.host / f).read_text(encoding='utf-8')}" for f, w in parts)

    def describe(self, r):
        d, t = super().describe(r), r["task_id"]
        x = S.reading(r["trajectory_path"], self.D["evidence"][t], self.D["answers"][t])
        if not d["ok"]:
            read = f"the reference answer was in the result of tool call {x['at']}" if x["at"] else "the reference answer was in no result of a tool call" if x["known"] else ""
            d["objects"] = "; ".join(y for y in (read, f"the evidence documents are {', '.join(map(str, self.D['evidence'][t]))}") if y)
        return {**d, "at": x["at"], "met": x["met"]}

    def lint_text(self, t):
        if set(re.findall(r"\w+", t)) & {d for d in self.docids if len(d) >= 3}:
            return "it names a particular document"
        return self.lab.lint_text(t)

    def check(self, code):
        X.P.MAX_LITERAL = X.G.MAX_LITERAL
        try:
            why = BS.check(code, X.P.IMPORTS, self.lab.lint)
        except SyntaxError as e:
            return f"SyntaxError: {e}"
        bad = {str(v) for v in re.findall(r"\w+", code)} & {d for d in self.docids if len(d) >= 4}
        return why or ("it names a particular document" if bad else "")


def choose(bench):
    split, ids = C.protocol_tasks(bench, C.MEDIUM)["val"]
    d, client, out = WS / bench, I.Meter(I.MODEL), WS / bench / "val.jsonl"
    final = json.loads((d / "L" / "final.json").read_text())
    if not final:
        return say("DONE choose: no program beats the start")
    h0, main = before(bench)
    code = {t["id"]: t["code"] for t in final}
    arms = {"p0": h0} | {i: BS.root_of(c, d / "roots" / i, h0) for i, c in code.items()}
    Q.seek_rolls(bench, split, ids, arms, range(VAL_ROLLS), out, "i107v", client)
    acc = lambda a: U.solved(Q.verdicts(out)[a])
    f = d / "kept.json"
    if not f.exists():
        f.write_text(json.dumps(sorted(code, key=lambda a: -round(acc(a), 9))[:X.KEPT]))
    more = {"main": main} | {i + " main": BS.root_of(code[i], d / "roots" / f"{i}_main", main) for i in json.loads(f.read_text())}
    Q.seek_rolls(bench, split, ids, more, range(VAL_ROLLS), out, "i107v", client)
    arms |= more
    for a in sorted(arms, key=lambda a: -acc(a)):
        say(f"  {a}: {acc(a):.1%} ({len(Q.of(out, a))} runs)")
    win = max(arms, key=lambda a: (round(acc(a), 9), a == "main"))
    (d / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win])}))
    say(f"DONE choose, winner {win}, tokens {client.used}")


def test(bench):
    import i91_test as N
    f = WS / bench / "final.json"
    Z, won = N.Z, json.loads(f.read_text()) if f.exists() else {"id": "main"}
    if won["id"] == "main":
        return say("DONE test: the harness from before stays, its test result is known")
    split, qs = Z.test_ids(bench)
    out = WS / bench / "test.jsonl"
    Q.seek_rolls(bench, split, qs, {"new": Path(won["root"])}, range(TEST_ROLLS), out, "i107t", I.Meter(I.MODEL))
    new, old = Q.verdicts(out)["new"], {"H0": dict(N.table(bench))["H0"]}
    if O.delivered(bench)["id"] == "merged":
        Z.WS = N.MERGED
        old["before"] = Z.table(bench)["merged+answer"]
    else:
        old["before"] = Q.verdicts(O.WS / bench / "test.jsonl")["new"]
    if any(len(v.get(t, [])) != TEST_ROLLS for v in (new, *old.values()) for t in qs):
        return say("not complete: no verdict")
    share = lambda v: sum(sum(v[t]) / len(v[t]) for t in qs) / len(qs)
    say(f"new ({won['id']}): {share(new):.1%}; H0 {share(old['H0']):.1%}; the harness from before {share(old['before']):.1%}")
    res, ok = sorted(((Z.compare(new, old[b], qs), b) for b in old), key=lambda x: x[0][3]), True
    for j, ((m, lo, hi, p, w, l), b) in enumerate(res):
        ok = ok and p <= ALPHA / (len(res) - j)
        say(f"new - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}: {'pass' if ok else 'no'}")
    say("DONE test")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench / "L").mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sys.stdout = open(WS / bench / f"{cmd}.log", "a", buffering=1)  # what the runs print holds question ids: into a file that is never shown
    if cmd == "search":
        I.WS = J.WS = WS
        sys.stderr = open(WS / "search.log", "a", buffering=1)
        X.search(bench, Place(bench))
    else:
        {"choose": choose, "test": test}[cmd](bench)
    say(f"  {(time.time() - t0) / 60:.0f} min")
    for p in (*S._LIVE.values(), *T._LIVE.values()):
        p.close()
    os._exit(0)
