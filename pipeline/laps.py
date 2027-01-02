"""v31: the pipeline keeps what its searches have found, and searches on from there. Rules: docs/ideas_backlog.md, I-111.

  shelf      every part an earlier search of this pipeline found from H0 with the same model and chose by its own registered rule. No test result enters.
  present    the harness made of them that the merge step delivered on tasks no search had seen
  lap        a laboratory for the place where the present harness loses most runs, starting from the part that is in place there; the cheap measure first,
             then complete runs in a cheap host (H0 with the part), then in the present harness
  accept     the present harness stays unless another one solves at least GAIN more of the sealed tasks in runs made side by side

A laboratory sees the search part only. Everything here that decides counts solved tasks; no person chooses a part or a combination.
"""
from __future__ import annotations

import collections
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import harness as HN
from pipeline.tasks import C, G, I, P, ROOT, mean, say

import i71_run as J  # noqa: E402
import i76_run as R  # noqa: E402
from baselines import b4_index as X  # noqa: E402
from baselines import b4_lab as LB  # noqa: E402
from baselines import b4_milestone as MS  # noqa: E402
from baselines import b4_seeker as S  # noqa: E402
from baselines import b4_tool as T  # noqa: E402

RES = ROOT / "results"
GAIN = 0.03                  # share of the sealed tasks a new harness must add
READ_ROLLS = {"present": 2, "host": 2}      # runs per search task whose queries a laboratory replays
SESSIONS, TRIALS, CODES = 6, 12, 30
AT_ONCE = int(os.environ.get("LAP_AT_ONCE", "2"))   # measurements at a time; there is one machine and other runs need it too
RANKED, FINAL = 3, 4         # programs of each session that are replayed on the sealed queries / programs that go on to complete runs
FIRST, KEPT, MORE = 3, 2, 3  # rolls of every version in the cheap host / versions that go on next to the present one / their extra rolls
LAST = 4                     # rolls in the present harness
total = lambda x: x["met"] + x["answer"]


# ---------------------------------------------------------------- what is there
def parts_of(root: Path) -> dict:
    """{file: program} of the parts of a harness that are files of their own"""
    return {f: (Path(root) / f).read_text(encoding="utf-8") for f in (T.FILE, *HN.FILES.values()) if (Path(root) / f).exists()}


def shelf() -> dict:
    """BrowseComp-Plus: the present harness, its loop, and the parts of v30. Each was chosen on training tasks by the rule registered for its search."""
    fin = json.loads((RES / "i82/browsecomp_plus/final.json").read_text())
    loop = json.loads((RES / "i69/browsecomp_plus/MR/final.json").read_text())["root"]
    v30 = {p["id"]: p for x in json.loads((RES / "v30/browsecomp_plus/looks.json").read_text()).values() for p in x["parts"]}
    best = max(json.loads((RES / "v30/browsecomp_plus/looks.json").read_text()).values(), key=lambda x: (round(x["ok"], 9), -len(x["parts"])))
    return {"id": fin["id"], "root": Path(fin["root"]), "loop": Path(loop), "parts": parts_of(fin["root"]), "v30": list(v30.values()), "v30_best": best["parts"]}


def build(dest: Path, loop: Path, files: dict) -> Path:
    """`loop` with these part files and no others"""
    if not ((dest / "ready").exists() and parts_of(dest) == files):
        C.new_candidate(dest, loop, {"method": "pipeline"})
        for f in parts_of(dest):
            (dest / f).unlink()
        for f, src in files.items():
            (dest / f).write_text(src, encoding="utf-8")
        ok, why = C.static_gate(dest)
        if not ok:
            raise ValueError(f"the harness does not load: {str(why)[:300]}")
        (dest / "ready").write_text("")
    return dest


def swap(files: dict, part: dict) -> dict:
    """The part files with `part` in its place: a search tool replaces the one there, whichever way that one is run."""
    f = T.FILE if part["kind"] == "ranker" else HN.FILES[part["kind"]]
    gone = {T.FILE, S.FILE} if f in (T.FILE, S.FILE) else {f}
    return {**{k: v for k, v in files.items() if k not in gone}, f: part["code"]}


# ---------------------------------------------------------------- complete runs
class Runs:
    """Versions of a harness on one part of the tasks, side by side; what is stored is not run again."""

    def __init__(self, tk, out: Path, tag: str):
        self.tk, self.out, self.tag = tk, out, f"v31_{tag}"

    def __call__(self, arms: dict, ids, ks) -> dict:
        for k in ks:
            names = list(arms)
            for n in names[k % len(names):] + names[:k % len(names)]:   # every version is first equally often
                self.tk.runs(n, arms[n], ids, k, self.out, self.tag)
                self.quiet(arms[n])
        return {n: [r for r in self.tk.rows(self.out, n) if r["k"] in ks] for n in arms}

    @staticmethod
    def quiet(root):
        """The process of a search tool ends with the roll: each holds a gigabyte or more."""
        f = Path(root) / T.FILE
        p = T._LIVE.pop(f.read_text(encoding="utf-8"), None) if f.exists() else None
        if p:
            p.close()


def race(runs: Runs, arms: dict, base: str, ids, f: Path) -> dict:
    """{version: share of solved tasks}: FIRST rolls of all, MORE for `base` and the KEPT best others. Who goes on is fixed once."""
    rows = runs(arms, ids, range(FIRST))
    if not f.exists():
        f.write_text(json.dumps(sorted((a for a in arms if a != base), key=lambda a: -mean(rows[a], "ok"))[:KEPT]))
    kept = json.loads(f.read_text())
    rows |= runs({a: arms[a] for a in [base, *kept]}, ids, range(FIRST + MORE))
    s = {a: mean(v, "ok") for a, v in rows.items()}
    for a in sorted(s, key=lambda a: -s[a]):
        say(f"  {a}: {s[a]:.1%} solved ({len(rows[a])} runs)" + (", goes on" if a in kept else ""))
    return {a: s[a] for a in [base, *kept]}


def best(s: dict, base: str, gain=GAIN) -> str:
    """The version that solves most, if that is at least `gain` more than `base`"""
    top = max((a for a in s if a != base), key=lambda a: s[a], default=base)
    return top if s[top] >= s[base] + gain - 1e-9 else base


# ---------------------------------------------------------------- where the present harness loses
def losses(rows: list[dict]) -> dict:
    """Shares of all runs (means over tasks): right; never saw the evidence; saw the answer and was still wrong; the rest"""
    by = collections.defaultdict(list)
    for r in rows:
        by[r["task"]].append("right" if r["ok"] else "unseen" if not r["met"] else "lost" if r["at"] else "between")
    return {k: sum(v.count(k) / len(v) for v in by.values()) / max(1, len(by)) for k in ("right", "unseen", "lost", "between")}


def place(x: dict) -> str:
    """The place that is opened: the search tool for what was never seen, the last step for what was seen and lost"""
    return "search tool" if x["unseen"] >= x["lost"] else "answer"


# ---------------------------------------------------------------- the laboratory of the search tool
LAP = X._swap(
    X.PROMPT,
    ("The original `search` is this module:", "The present `search` is this module. An earlier laboratory of this pipeline wrote it; what you write replaces it:"),
    ("The original tool: {base_line}.", "The present tool: {base_line}."),
)
here = lambda t: t.replace("the original tool", "the present tool")
bare = lambda src: re.sub(r"\nRESULTS = \d+, \d+\n?$", "\n", src.rstrip() + "\n").rstrip() + "\n"   # the line the pipeline itself adds


class Room(I.Search):
    """The laboratory of I-89, with the present tool as its starting point and queries of runs that used it"""

    def __init__(self, tk, tool: str, rows: list[dict], d: Path):
        self.tk, self.bench, self.arm, self.d, self.client = tk, tk.bench, "L", d, tk.client
        (d / "roots").mkdir(parents=True, exist_ok=True)
        self.split, self.ids = tk.split_of[tk.search[0]], tk.search
        self.train_ids, self.h0, self.tool = tk.search, rows, X.finished(bare(tool))
        self.context()
        self.gate, self.lab = threading.Semaphore(AT_ONCE), tk.labels
        self.docids = {x for t in tk.search for x in self.lab["evidence"][t]}
        self.runs = queries(rows, self.lab["evidence"])
        f = d / "base.json"
        if not f.exists():
            f.write_text(json.dumps(self.replay(self.tool)))
        self.base = json.loads(f.read_text())

    def replay(self, code) -> dict:
        return measure(code, self.runs, self.lab)

    def describe(self) -> dict:
        D, ad = self.lab, C.adapter(self.bench)
        fin = P.B.resolve_finish(self.bench, self.h0)
        text = "\n".join(f"  {t['function']['name']}({', '.join(t['function']['parameters'].get('properties', {}))}): {t['function']['description']}"
                         for t in ad.TOOLS if t["function"]["name"] != fin)
        return X.ctx({"tools": text, "base": bare(self.tool), "read": T.READ, "brief": self.ctx["brief"] + "\n" + LB.line(LB.measure(self.h0, self.ms)),
                      "n_docs": D["n_docs"], "n_chars": D["n_chars"], "prepare_min": T.PREPARE_S // 60, "show": T.SHOW, "call_s": T.CALL_S,
                      "mean_s": T.MEAN_S, "max_literal": G.MAX_LITERAL, "imports": ", ".join(sorted(P.IMPORTS)), "code_min": T.CODE_S // 60,
                      "n_fit": len(self.ids), "base_line": T.line(self.base), "extra": ""},
                     f"Reading all documents once takes about {json.loads((RES / 'i89/read_minutes.json').read_text())} minutes.")

    def session(self, s: int) -> list[dict]:
        examples = [{"question": self.lab["question"][t], "runs": [r["queries"] for r in self.runs if r["task"] == t], "evidence": self.lab["evidence"][t]} for t in self.ids]

        def score_it(code):
            code = X.finished(code)
            with self.gate:
                why = X.try_out(code, self.lab["n_docs"], self.runs[0]["queries"][0])
                if why:
                    raise T.Dead(why)
                r = self.replay(code)
            if r["s"] > T.MEAN_S:
                raise T.Dead(f"{r['s']} s per call on average; at most {T.MEAN_S}")
            say(f"  session {s}: evidence {r['met']:.1%}, answer {r['answer']:.1%} (present tool {self.base['met']:.1%}, {self.base['answer']:.1%})")
            return r, here(T.line(r, self.base))

        def study(code):
            with self.gate:
                return T.analyse(code, examples)
        return T.session(self.client, self.bench, self.describe(), TRIALS, CODES, score_it, study, lambda c: X.check(c, P.IMPORTS, self.lint, self.docids),
                         lambda c: T.safe(c, P.IMPORTS), self.d / f"session{s}.json", LAP)

    def go(self) -> list[dict]:
        """Every program that was measured, best first within its session"""
        with ThreadPoolExecutor(SESSIONS) as ex:
            got = list(ex.map(self.session, range(1, SESSIONS + 1)))
        return [{"kind": "ranker", "id": f"s{s}t{t['i']}", "session": s, "code": X.finished(t["code"]), "stats": t["stats"]} for s, d in enumerate(got, 1) for t in d]


def queries(rows, evidence) -> list[dict]:
    out = []
    for r in sorted(rows, key=lambda r: r["trajectory_path"]):
        qs = R.queries(r["trajectory_path"], evidence[r["task_id"]])[1]
        if qs:
            out.append({"task": r["task_id"], "queries": qs})
    return out


def measure(code, runs, D) -> dict:
    return T.score(runs, T.replay_procs(code, [r["queries"] for r in runs], 1), D["evidence"], D["answers"], D.get("short"))


def onward(ts: list[dict], base: dict) -> list[dict]:
    """Of each session, the RANKED best on the search part among those that beat the present tool there; the earliest wins a tie"""
    out = []
    for s in sorted({t["session"] for t in ts}):
        out += sorted((t for t in ts if t["session"] == s and total(t["stats"]) > total(base)), key=lambda t: -total(t["stats"]))[:RANKED]
    return out


def finalists(ts: list[dict], score: dict) -> list[str]:
    """Of each session the best on the sealed queries, if it beats the present tool there; of these the FINAL best"""
    out = []
    for s in sorted({t["session"] for t in ts}):
        mine = [t["id"] for t in ts if t["session"] == s and total(score[t["id"]]) > total(score["present"])]
        out += [max(mine, key=lambda i: total(score[i]))] if mine else []
    return sorted(out, key=lambda i: -total(score[i]))[:FINAL]


def sealed_labels(tk, ids) -> dict:
    """Labels of sealed tasks: a program scores with them, no agent and no person sees them."""
    from baselines.b4_oracle import bcp_refs
    ev, c = {t: x["evidence"] for t, x in bcp_refs(ids).items()}, T.bcp_corpus()
    return {"evidence": ev, "answers": C.adapter(tk.bench).references(ids), "short": {x: len(c.text(x) or "") for v in ev.values() for x in v}}


# ---------------------------------------------------------------- one lap
def lap(tk) -> dict:
    """The whole of it; every step reads what is stored, so it can be started again at any time."""
    P.memo_search(tk.bench)
    P.B.TAG, P.B.RESUME, P.MAX_LITERAL = "v31", True, G.MAX_LITERAL
    now, d = shelf(), tk.d
    roots, tool = d / "roots", now["parts"][T.FILE]
    host = build(roots / "host", C.H0_ROOT, {T.FILE: tool})
    say(f"present harness: {now['id']}; {len(tk.search)} tasks to search on, {len(tk.sealed)} sealed; one model in every role: {I.MODEL}")
    look = Runs(tk, d / "search.jsonl", "search")
    rows = look({"host": host}, tk.search, range(READ_ROLLS["host"])) | look({"present": now["root"]}, tk.search, range(READ_ROLLS["present"]))
    x = losses(rows["present"])
    say(f"search part: host {mean(rows['host'], 'ok'):.1%} solved; present {mean(rows['present'], 'ok'):.1%} solved; of its runs {x['unseen']:.0%} never saw the evidence, "
        f"{x['lost']:.0%} saw the answer and were wrong, {x['between']:.0%} neither; opened: {place(x)}")
    raw = [r for n, m in READ_ROLLS.items() for r in tk.raw(look.out, n) if r["k"] < m]
    room = Room(tk, tool, raw, d / "lab")
    ts = room.go()
    say(f"laboratory: {len(ts)} programs measured, {len(onward(ts, room.base))} go on; tokens {tk.client.used}")

    ask = Runs(tk, d / "queries.jsonl", "queries")    # these runs only give queries; what decides is run afresh, side by side
    ask({"present tool": host}, tk.sealed, range(FIRST))
    D = sealed_labels(tk, tk.sealed)
    qs = queries(tk.raw(ask.out), D["evidence"])
    f, go = d / "rank.json", onward(ts, room.base)
    have = json.loads(f.read_text()) if f.exists() else {}
    for i, code in [("present", tool), *((t["id"], t["code"]) for t in go)]:
        if i not in have:
            try:
                y = measure(code, qs, D)
                have[i] = {k: y[k] for k in ("met", "answer", "errors", "s")}
            except T.Dead:
                have[i] = {"met": 0.0, "answer": 0.0, "errors": 1.0, "s": 0.0}
            f.write_text(json.dumps(have))
        say(f"  sealed queries, {i}: evidence {have[i]['met']:.1%}, answer {have[i]['answer']:.1%}")
    names = finalists(go, have)
    code = {t["id"]: t["code"] for t in go}
    arms = {"present tool": host} | {i: build(roots / i, C.H0_ROOT, {T.FILE: code[i]}) for i in names}
    parts = {i: {"kind": "ranker", "id": i, "code": code[i]} for i in names}
    for p in now["v30"]:      # what v30 found, next to and instead of the present tool
        if p["kind"] in ("search", "beside"):
            arms[p["id"]] = build(roots / p["id"], C.H0_ROOT, swap({T.FILE: tool}, p))
            parts[p["id"]] = p
    say(f"complete runs with the loop of H0: {', '.join(arms)}")
    s = race(Runs(tk, d / "sealed.jsonl", "sealed"), arms, "present tool", tk.sealed, d / "kept.json")
    good = [a for a in s if a != "present tool" and s[a] >= s["present tool"] + GAIN - 1e-9]
    if not good:
        say("nothing beats the present tool: the harness stays")
        return {"id": now["id"], "root": str(now["root"]), "new": False}
    arms = {"present": now["root"]}
    for a in sorted(good, key=lambda a: -s[a]):
        arms[a] = build(roots / f"in_{a}", now["loop"], swap(now["parts"], parts[a]))
    say(f"complete runs in the present harness: {', '.join(arms)}")
    last = Runs(tk, d / "last.jsonl", "last")
    rows = last(arms, tk.sealed, range(LAST))
    s = {a: mean(v, "ok") for a, v in rows.items()}
    for a in s:
        say(f"  {a}: {s[a]:.1%} solved ({len(rows[a])} runs)")
    w = best(s, "present")
    return {"id": now["id"] if w == "present" else f"{now['id']} with {w}", "root": str(arms[w]), "new": w != "present", "sealed": s}
