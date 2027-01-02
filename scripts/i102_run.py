"""I-102: a laboratory on the questions that the pipeline's present harness still loses. Rules: docs/ideas_backlog.md.

A confirmation set whose verdict has been read becomes the training set of the next lap: its stored runs say which questions the present harness loses, at no
extra cost. The trials of this lap are measured on lost questions, and on questions the present harness gets right only to see that nothing is given up.

  python scripts/i102_run.py split BENCH     after the verdict of I-85: lost / other questions, dealt once to the laboratory and to the choice; which part opens
  python scripts/i102_run.py lab BENCH       three sessions of the strong designer, from the present module
  python scripts/i102_run.py choose BENCH    their best modules, the present one, and three rewrites made without any run, on questions no session saw
  python scripts/i102_run.py confirm BENCH   the winner next to the present harness on 300 other questions
  python scripts/i102_run.py analyse BENCH
Task ids and texts are never printed.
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

import i101_run as N  # noqa: E402

X, S, U, C, I = N.X, N.S, N.U, N.C, N.I
WS = Path(os.environ.get("I102_WS", C.ROOT / "results" / "i102"))
SEED, SESSIONS, TRIALS, CODES, DESIGNER = 102, 3, 7, 12, ("cx/gpt-6.2-sol", "xhigh")
FIT, PICK = (40, 35), (35, 50)       # lost / other questions of the laboratory / of the choice
GUARD = 0.05                         # share of the other questions a module may lose against the present one
AGAIN, BASE_ROLLS, PICK_ROLLS = 2, 2, (3, 2)
TRIAL_ROLLS, AGAIN_ROLLS = 2, (4, 2)  # of a trial on the lost questions / of the best two trials of a session, on lost and on other questions
MIN_GAIN, DRAFTS, ALPHA, PRESENT = 0.02, 3, 0.025, "present"


# ---------------------------------------------------------------- which questions, which part
def strata(v, rolls) -> tuple[list, list]:
    """(lost: wrong in every run, the others) of the present harness's stored verdicts; every question needs all its runs"""
    assert v and all(len(x) == rolls for x in v.values()), "the confirmation is not complete"
    return sorted(t for t, x in v.items() if not any(x)), sorted(t for t, x in v.items() if any(x))


def deal(lost, other, seed=SEED) -> dict:
    """Random and disjoint. With fewer lost questions than planned the laboratory gets its planned share of them."""
    r = random.Random(seed)
    a, b = r.sample(lost, len(lost)), r.sample(other, len(other))
    n = min(FIT[0], round(len(a) * FIT[0] / (FIT[0] + PICK[0])))
    return {"share": len(lost) / (len(lost) + len(other)), "fit_lost": a[:n], "pick_lost": a[n:n + PICK[0]],
            "fit_other": b[:FIT[1]], "pick_other": b[FIT[1]:FIT[1] + PICK[1]]}


def opens(rows) -> tuple[str, float]:
    """The part this lap works on: the tool if in most lost runs the reference answer was in nothing the model could read, else the last step"""
    known = [r for r in rows if r["known"]]
    unread = sum(not r["at"] for r in known) / max(1, len(known))
    return ("search" if unread >= .5 else "last step"), unread


def present(bench) -> Path:
    return Path(json.loads((X.WS / bench / "final.json").read_text())["root"])


def facts(bench, ids) -> tuple[dict, dict]:
    from baselines.b4_oracle import bcp_refs
    return {t: x["evidence"] for t, x in bcp_refs(ids).items()}, C.adapter(bench).references(ids)


def stored(bench) -> list[dict]:
    """The present harness's runs of the confirmation of I-85"""
    return X.of(X.WS / bench / "confirm.jsonl", "agent")


def split(bench):
    f = WS / bench / "split.json"
    if not f.exists():
        d = deal(*strata(X.verdicts(X.WS / bench / "confirm.jsonl")["agent"], X.CONFIRM_ROLLS))
        ids = set(d["fit_lost"])
        ev, ans = facts(bench, ids)
        part, unread = opens([S.reading(r["trajectory_path"], ev[r["task_id"]], ans[r["task_id"]]) for r in stored(bench) if r["task_id"] in ids])
        f.write_text(json.dumps(d | {"opens": part, "unread": unread}))
    d = json.loads(f.read_text())
    print(f"  the present harness loses {d['share']:.1%} of the questions in every run; laboratory {len(d['fit_lost'])} of them and {len(d['fit_other'])} others, "
          f"choice {len(d['pick_lost'])} and {len(d['pick_other'])}; the answer was in nothing the model read in {d['unread']:.0%} of the lost runs: the part is '{d['opens']}'")
    print(f"DONE split, {d['opens']}", flush=True)
    return d


# ---------------------------------------------------------------- the laboratory
START = """The pipeline's search found this module (it replaces the original), and the agent works with it now:
```python
{code}```
You may use any of it, or nothing.

"""
BRIEF = """The agent works in a harness that the pipeline has already improved, with the module above. It gets {right:.0%} of all questions right.
The {n} training questions of your laboratory are ones it got wrong in two earlier runs. Wherever this text says "without your module", it means: with the
module above."""
KEEP = """
A module that is right on more of these questions than the module above also runs on {n} other questions, which the module above gets right in {base:.0%} of the
runs; it does not go on if it is right on fewer than {least:.0%} of them."""


def note(easy, base) -> str:
    return f"on the other questions {easy:.1%} right (the module above {base:.1%})" + ("" if passes(easy, base) else ": too few, this one does not go on")


def passes(easy, base) -> bool:
    return easy >= base - GUARD


def leaders(done, base, n=AGAIN) -> list[dict]:
    """The trials of a session that are measured again: more lost questions right than the present module, and nothing given up elsewhere"""
    ok = [t for t in done if "other" in t["stats"] and passes(t["stats"]["other"], base)]
    return sorted(ok, key=lambda t: -t["stats"]["solved"])[:n]


class Lab(X.Lab):
    TAG = "i102"

    def __init__(self, bench):
        super().__init__(bench)
        d = json.loads((WS / bench / "split.json").read_text())
        assert d["opens"] == "search", "this laboratory writes the tool"
        self.lost, self.other, self.share = sorted(d["fit_lost"]), sorted(d["fit_other"]), d["share"]
        ids = self.lost + self.other
        ev, ans = facts(bench, ids)
        rows = [r for r in stored(bench) if r["task_id"] in set(ids)]
        q = {r["task_id"]: X.R.queries(r["trajectory_path"], ()) for r in rows}
        self.D = {**self.D, "evidence": ev, "answers": ans, "question": {t: x[0] for t, x in q.items()}, "fit": self.lost}
        self.docids = {x for v in ev.values() for x in v}
        runs = lambda t: [X.R.queries(r["trajectory_path"], ())[1] for r in rows if r["task_id"] == t]
        self.examples = [{"question": self.D["question"][t], "runs": runs(t), "evidence": ev[t]} for t in self.lost]
        # a module may quote neither the questions of this laboratory nor those of the earlier ones
        self.linter = X.P.B.Linter([str(e.get("instruction") or "") for x in self.h0 for e in X.P.V.load_events(x["trajectory_path"]) if e["type"] == "task"]
                                   + list(self.D["question"].values()), sorted({*self.ids, *ids}), set(self.ctx["tools"]))
        self.ids35, self.host, self.hosts = self.lost, dict.fromkeys(range(1, SESSIONS + 1), PRESENT), {PRESENT: present(bench)}

    def base(self):
        for k in range(BASE_ROLLS):
            rows = self.roll(PRESENT, self.hosts[PRESENT], k, self.lost + self.other)
        b = {"rows": rows, "lost": S.measure(self.on(rows, self.lost)), "other": S.measure(self.on(rows, self.other))["solved"]}
        print(f"  the present module, {BASE_ROLLS} new rolls: lost questions: {S.line(b['lost'])}\n  other questions: {b['other']:.1%}", flush=True)
        return b

    @staticmethod
    def on(rows, ids):
        keep = set(ids)
        return [r for r in rows if r["task"] in keep]

    def rolls(self, name, ids, n):
        """All runs of a module there are, once these questions have `n` rolls"""
        for k in range(n):
            rows = self.roll(name, self.roots / name, k, ids)
        return rows

    def one(self, s, base):
        def run(code, i):
            self.trial(s, i, code)
            name = self.name(s, i, code)
            rows = self.rolls(name, self.lost, TRIAL_ROLLS)
            m = S.measure(self.on(rows, self.lost))
            if m["solved"] > base["lost"]["solved"]:
                rows = self.rolls(name, self.other, 1)
                m["other"] = S.measure(self.on(rows, self.other))["solved"]
                m["note"] = note(m["other"], base["other"])
            sys.stderr.write(f"  K session {s} trial {i}: {S.line(m)}\n")
            return rows, m
        code = (self.hosts[PRESENT] / S.FILE).read_text(encoding="utf-8")
        right = self.share * base["lost"]["solved"] + (1 - self.share) * base["other"]
        ctx = {k: self.pctx[k] for k in ("tools", "n_docs", "n_chars", "max_literal", "imports")} | {
            "n_fit": len(self.lost), "start": START.format(code=code), "max_steps": self.ctx["max_steps"], "brief": BRIEF.format(right=right, n=len(self.lost)),
            "last_step": X.LAST if (self.hosts[PRESENT] / X.A.FILE).exists() else "",
            "base_line": f"With the module above, {BASE_ROLLS} new runs of each: {S.line(base['lost'])}." + KEEP.format(n=len(self.other), base=base["other"], least=base["other"] - GUARD)}
        writer = I.Designer(*DESIGNER)
        done = S.session(writer, self.bench, ctx, TRIALS, CODES, run, lambda i, c: base["rows"] if i == 0 else self.read_rows(self.rows(self.name(s, i, c))),
                         lambda c: S.analyse(c, self.examples, self.client.chat), lambda c: S.check(c, X.P.IMPORTS, self.lint, self.docids),
                         lambda c: X.T.safe(c, X.P.IMPORTS), self.D["evidence"], self.d / f"seek_session{s}.json", X.PUSH)
        sys.stderr.write(f"  K session {s}: its agent used {writer.used} tokens\n")
        for t in leaders(done, base["other"]):
            name = self.name(s, t["i"], t["code"])
            self.rolls(name, self.lost, AGAIN_ROLLS[0])
            rows = self.rolls(name, self.other, AGAIN_ROLLS[1])
            t["again"] = S.measure(self.on(rows, self.lost)) | {"other": S.measure(self.on(rows, self.other))["solved"]}
            sys.stderr.write(f"  K session {s} trial {t['i']}, {AGAIN_ROLLS[0]} rolls: {S.line(t['again'])}; other questions {t['again']['other']:.1%}\n")
        return done

    def lab(self):
        base = self.base()
        with contextlib.redirect_stdout(self.log), ThreadPoolExecutor(SESSIONS) as ex:
            got = list(ex.map(lambda s: self.one(s, base), range(1, SESSIONS + 1)))
        ts, final = [{**t, "id": f"s{s}t{t['i']}"} for s, d in enumerate(got, 1) for t in d], []
        for s in range(1, SESSIONS + 1):
            final += finalist([t for t in ts if t["id"].startswith(f"s{s}t")], base)
        for t in ts:
            print(f"  {t['id']} {t['name'][:70]}{' *' if t in final else ''}: {S.line(t.get('again') or t['stats'])}", flush=True)
        (self.d / "lab.json").write_text(json.dumps({"final": final, "all": ts, "base": {k: base[k] for k in ("lost", "other")}}, ensure_ascii=False, indent=1))
        print(f"DONE lab, {len(ts)} modules measured, {len(final)} go on, tokens {self.client.used}", flush=True)


def finalist(ts, base) -> list[dict]:
    """The best module of a session by all its rolls, if it still beats the present one on the lost questions and gives nothing up on the others"""
    ok = [t for t in ts if "again" in t and t["again"]["solved"] > base["lost"]["solved"] and passes(t["again"]["other"], base["other"])]
    return sorted(ok, key=lambda t: -t["again"]["solved"])[:1]


# ---------------------------------------------------------------- the choice
def rewrites(bench) -> list[dict]:
    """The control: the same designer, the same words and the present module, but no run, figure or question"""
    f = WS / bench / "rewrites.json"
    have = json.loads(f.read_text()) if f.exists() else []
    if len(have) < DRAFTS:
        L = Lab(bench)
        lab, N.WS = {"lint": L.lint, "docids": L.docids, "split": L.split, "ids": L.lost}, WS
        prompt = N.blind_prompt(json.loads((WS / bench / "L" / "seek_session1.json").read_text())["msgs"][0]["content"])
        while len(have) < DRAFTS:
            code, why = N.draft(I.Designer(*DESIGNER), prompt, lambda c: N.refusal(bench, lab, c, L.client))
            have.append({"id": f"rewrite_{len(have) + 1}", "code": code, "why": why})
            f.write_text(json.dumps(have, ensure_ascii=False, indent=1))
            print(f"  {have[-1]['id']}: {len(code)} characters, {'refused: ' + why[:160] if why else 'accepted'}", flush=True)
    return have


def score(share, lost, other) -> float:
    """The share of all questions that are right, from the two groups"""
    return share * lost + (1 - share) * other


def choose(bench):
    d, final = json.loads((WS / bench / "split.json").read_text()), json.loads((WS / bench / "L" / "lab.json").read_text())["final"]
    if not final:
        print("DONE choose: no module of the laboratory beats the present one", flush=True)
        return
    here, roots = present(bench), WS / bench / "roots"
    arms = {PRESENT: here} | {t["id"]: S.root_of(t["code"], roots / t["id"], here) for t in final}
    arms |= {h["id"]: here if h["why"] else S.root_of(h["code"], roots / h["id"], here) for h in rewrites(bench)}  # a refused one changes nothing
    sp, client, acc = C.protocol_tasks(bench, C.MEDIUM)["train"][0], I.Meter(I.MODEL), {}
    for g, n in zip(("lost", "other"), PICK_ROLLS):
        out = WS / bench / f"pick_{g}.jsonl"
        X.seek_rolls(bench, sp, sorted(d[f"pick_{g}"]), arms, range(n), out, "i102p", client)
        v = X.verdicts(out)
        acc[g] = {a: U.solved(v[a]) for a in arms}
    s = {a: score(d["share"], acc["lost"][a], acc["other"][a]) for a in arms}
    for a in sorted(arms, key=lambda a: -s[a]):
        print(f"  {a}: {s[a]:.1%} of all questions (lost ones {acc['lost'][a]:.1%}, others {acc['other'][a]:.1%})", flush=True)
    win = max((t["id"] for t in final), key=s.get)  # the rewrites are a control and cannot win
    if s[win] < s[PRESENT] + MIN_GAIN:
        print("DONE choose: no module of the laboratory beats the present one", flush=True)
        return
    (WS / bench / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win])}))
    print(f"DONE choose, winner {win}, tokens {client.used}", flush=True)


def confirm(bench):
    sp, ids = CONFIRM_IDS
    f = WS / bench / "final.json"
    if not f.exists():
        print("no module was chosen: nothing to confirm")
        return
    arms = {PRESENT: present(bench), "new": Path(json.loads(f.read_text())["root"])}
    X.seek_rolls(bench, sp, ids, arms, range(X.CONFIRM_ROLLS), WS / bench / "confirm.jsonl", "i102c", I.Meter(I.MODEL))
    print("DONE confirm", flush=True)


def analyse(bench):
    """Registered: new > present, one-sided ALPHA, read once, when every run is there"""
    ids, out = CONFIRM_IDS[1], WS / bench / "confirm.jsonl"
    v = X.verdicts(out)
    if not all(len(v[a][t]) == X.CONFIRM_ROLLS for a in (PRESENT, "new") for t in ids):
        print("not complete, no verdict")
        return
    d, lo, hi, p, up, down = X.M.compare(v["new"], v[PRESENT], ids)
    print(f"new {U.solved(v['new']):.1%}, present {U.solved(v[PRESENT]):.1%}: {d:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {up}, worse on {down}, "
          f"one-sided p {p:.4f}: {'pass' if p <= ALPHA else 'no'}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    CONFIRM_IDS = X.R.confirm_ids(bench)  # before anything below changes the other scripts' settings
    (WS / bench).mkdir(parents=True, exist_ok=True)
    if cmd == "lab" or cmd == "choose":
        I.WS = X.J.WS = WS
        sys.stderr = open(WS / "lab.log", "a", buffering=1)
    if cmd == "lab":
        Lab(bench).lab()
    else:
        {"split": split, "choose": choose, "confirm": confirm, "analyse": analyse}[cmd](bench)
    for p in S._LIVE.values():
        p.close()
    os._exit(0)
