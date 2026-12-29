"""What a large edit (3b) may be. A place says what is written, checks a program, tries it, and measures it on stored runs where that is possible (4b, 4c).
The texts say where a program acts, what it may use and how it is measured; they never say how an agent should work."""
from __future__ import annotations

import ast
import collections
import json
import re
import string
from pathlib import Path

from pipeline import harness as HN
from pipeline.tasks import BS, C, E, G, I, L, P, ROOT, alive, stratified
from baselines import b4_answer as A
from baselines import b4_core as K
from baselines import b4_newtool as NT
from baselines import b4_seeker as S
from baselines import b4_tool as T
from benchmarks.common import truncate

INTRO = "The agent works on a task by calling tools until it ends the run; the final state is graded. "
PARTS = {"search": "You write what stands behind its tool `search`: a program that searches the collection and may itself call the model.",
         "tool": "You write new tools for the agent: programs that it can call beside or instead of the tools it has.",
         "core": "You write components of its core: the loop, the context the model gets, what is recalled into it, how tools are offered and results shown.",
         "beside": "You write a program that accompanies the whole run and stands between the agent and its tools.",
         "answer": "You write the last part of its runs: the step from what the run has read to the answer that is submitted."}
STUB = {"tool": "# the agent has no tools besides those of the environment\n", "core": "# the components shown above\n",
        "beside": "def beside(event, task, steps, act, chat, chat_many, tools, left, memo):\n    return None\n",
        "answer": "def answer(question, results, draft, chat, chat_many):\n    return draft\n"}
OLD_QUERIES, CASES = 3, {"lost": 40, "kept": 24, "dark": 16}   # stored runs per question that are searched again / stored runs of each sort whose end is done again
_between = lambda t, a, b: t[t.index(a):t.index(b)]


def filled(text: str, **k) -> str:
    """`text.format`, with nothing where the pipeline has no such section"""
    names = {f for _, f, _, _ in string.Formatter().parse(text) if f}
    return text.format(**{n: k.get(n, "") for n in names})


# ---------------------------------------------------------------- nothing particular in a program
WORD = re.compile(r"(?<![\w/.\-])[A-Za-z][\w.]*[A-Za-z0-9_](?![\w/])")
CAPITALS = re.compile(r"(?<![\w/.\-])[A-Z][A-Za-z]*[A-Z][A-Za-z]*(?![\w/])")
idents = lambda s: {w.lower() for w in WORD.findall(s) if re.search(r"[a-z0-9]_|_[a-z0-9]|[A-Za-z]\.[a-z_]|[a-z][A-Z]|[A-Za-z]\d", w)}
capitals = lambda s: {w.lower() for w in CAPITALS.findall(s) if len(w) >= 3}
PAPERS = ROOT / "results/i69/papers"   # what was fetched before is not fetched again


def ordinary() -> set[str]:
    n = collections.Counter()
    for f in PAPERS.rglob("*"):
        if f.is_file():
            n.update(set(re.findall(r"(?<![\w/.\-])[a-z]{3,}(?![\w/])", f.read_text(encoding="utf-8", errors="replace"))))
    return {w for w, k in n.items() if k >= 2}


class Leaks:
    """Names that only one or two tasks have: files, code words, names in capitals, checks (Terminal-Bench 2, whose tasks have little in common)"""

    def __init__(self, tk, rows):
        from benchmarks.terminal_bench2 import adapter as A2
        text = {t: (A2.TASK_ROOT / t / "instruction.md").read_text(encoding="utf-8") for t in tk.search}
        n = collections.Counter(w for x in text.values() for w in {w.rstrip(".").lower() for w in re.findall(r"/[\w.\-]+(?:/[\w.\-]+)+|\b[\w\-]{3,}\.[A-Za-z]\w{0,6}\b", x)})
        by, caps = collections.defaultdict(set), collections.defaultdict(set, {t: capitals(x) for t, x in text.items()})
        for r in rows:
            x = L.show(r, chars=10 ** 7)
            by[r["task"]] |= idents(x)
            caps[r["task"]] |= capitals(x)
        few = lambda d: {w for w, k in collections.Counter(w for s in d.values() for w in s).items() if k <= 2}
        checks = {m.split("[")[0].split(".")[-1].lower() for r in rows for m in re.findall(r"check ([\w.\[\]:-]+) failed", r.get("objects") or "")}
        self.names = {w for w, k in n.items() if k <= 2 and len(w) >= 6} | {c for c in checks if len(c) >= 8}
        self.rare, self.caps = few(by), few(caps) - ordinary()

    def __call__(self, texts) -> str:
        for s in texts:
            w = set(re.findall(r"/?[\w.\-]+(?:/[\w.\-]+)*", s.lower()))
            w |= {x.split("/")[-1] for x in w}
            hit = sorted(w & self.names | (idents(s) & self.rare | set(re.findall(r"(?<![\w/.\-])[a-z]{3,}(?![\w/])", s.lower())) & self.caps if " " in s else set()))
            if hit:
                return f"it names something particular from the runs ({hit[0]}); say what holds for any task"
        return ""


# ---------------------------------------------------------------- the places
class Place:
    """One kind of large edit, written for the harness `host`. `rows`: the runs of `host` on the search part, `h0`: raw stored runs of H0 there."""
    whole, fixed, trial = "the complete module", "", "two complete tasks"

    def __init__(self, kind, tk, host: list[dict], root: Path, rows, folder: Path, leaks=None):
        self.kind, self.tk, self.host, self.root0, self.rows0, self.d, self.bench = kind, tk, host, root, rows, folder, tk.bench
        self.d.mkdir(parents=True, exist_ok=True)
        part = HN.of(host, kind)
        self.start = part["code"] if part else S.BASE if kind == "search" else STUB[kind]
        ev = [json.loads(Path(r["path"]).read_text(encoding="utf-8"))["events"] for r in rows]
        head = [e for x in ev for e in x if e["type"] == "task"]
        self.fin = next((e["finish_tool"] for e in head if e.get("finish_tool")), "")
        ad = C.adapter(self.bench)
        self.offered = {t["function"]["name"] for t in ad.TOOLS}
        self.linter = P.B.Linter(sorted({str(e.get("instruction") or "") for e in head}), tk.search, self.offered | {e["tool"] for x in ev for e in x if e["type"] == "step"})
        self.leaks = leaks or (lambda texts: "")
        self.docids = {str(x) for v in tk.labels["evidence"].values() for x in v} if tk.labels else set()
        limit = max(int(e.get("max_steps") or 0) for e in head)
        self.text = self.words(ad, limit)

    # ------------------------------------------------ the text about the place
    def words(self, ad, limit) -> str:
        rules = dict(max_literal=G.MAX_LITERAL, imports=", ".join(sorted(P.IMPORTS)))
        tools = "\n".join(f"  {t['function']['name']}({', '.join(t['function']['parameters'].get('properties', {}))}): {t['function']['description']}" for t in ad.TOOLS)
        lab = filled(L.PROMPT, tools=G.mask(tools), guidance=G.mask(ad.GUIDANCE), harness=G.mask(C.tree_text(self.root0, None)), limit=limit, go_on=BS.GO_ON, calls=BS.CALLS, **rules,
                     fin=f"; the run is handed in with `{self.fin}`, which does not count" if self.fin else "")
        agent, rule = _between(lab, "## The agent", "## What you write"), _between(lab, "## Rules", "## Your laboratory")
        if self.kind == "beside":
            what = _between(lab, "## What you write", "## Rules") + rule
        elif self.kind == "tool":
            what = "## What you write\n" + NT.interface() + "\n\n" + rule
        elif self.kind == "core":
            what = "## What you write\n" + K.interface(limit) + "\n\n" + rule
        elif self.kind == "answer":
            what = _between(filled(A.PROMPT, read=T.READ, calls=A.CALLS, **rules), "## What you write", "## Your laboratory")
        else:
            D = self.tk.labels
            what = "## What you write\n" + S.interface({**dict.fromkeys(("tools", "brief", "start", "last_step", "base_line", "extra", "n_fit"), ""), **rules, "n_docs": D["n_docs"], "n_chars": D["n_chars"],
                                                        "max_steps": limit})
        return INTRO + PARTS[self.kind] + " The model, the environment, the tasks and the rest of the harness are not yours to change.\n\n" + agent + what.rstrip() + "\n" + E.FACTS.get(self.bench, "")

    @staticmethod
    def shown(code, full=True):
        return code

    def use(self, rows) -> str:
        return f"{sum(r['calls'] for r in rows) / max(1, len(rows)):.1f} model calls of its own per run"

    def misses(self, level, use) -> str:
        return ""

    def wrong(self, rows, rng, n) -> str:
        """Wrong runs of different tasks; next to the first that has one, a right run of the same harness on the same task"""
        by = collections.defaultdict(list)
        for r in rng.sample(rows, len(rows)):
            by[r["task"]].append(r)
        bad = [t for t in by if any(not r["ok"] for r in by[t])]
        both = [t for t in bad if any(r["ok"] for r in by[t])][:1]
        out = []
        for i, t in enumerate((both + [t for t in bad if t not in both])[:n], 1):
            out.append(f"--- run {i}\n" + G.mask(L.show(next(r for r in by[t] if not r["ok"]), chars=12000)))
            if t in both:
                out.append(f"--- for comparison: another run on the same task as run {i}, which ended right\n" + G.mask(L.show(next(r for r in by[t] if r["ok"]), chars=8000)))
        return "\n\n".join(out) or "None."

    # ------------------------------------------------ checks
    def lint(self, src):
        return P.lint_code(src, self.linter, [self.bench, self.bench.split("_")[0]])

    def lint_text(self, t):
        if set(re.findall(r"\w+", t)) & {d for d in self.docids if len(d) >= 3}:
            return "it names a particular document"
        return self.lint("X = 1\n# " + " ".join(t.split())) or self.leaks([t])

    def check(self, code) -> str:
        P.MAX_LITERAL = G.MAX_LITERAL
        try:
            bad = {"beside": lambda: BS.check(code, P.IMPORTS, self.lint), "tool": lambda: NT.check(code, P.IMPORTS, self.lint, self.fin), "core": lambda: K.check(code, self.lint),
                   "answer": lambda: A.check(code, P.IMPORTS, self.lint), "search": lambda: S.check(code, P.IMPORTS, self.lint, self.docids)}[self.kind]()
            bad = bad or self.leaks([n.value for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Constant) and isinstance(n.value, str)] + re.findall(r"#(.*)", code))
        except SyntaxError as e:
            return f"SyntaxError: {e}"
        if not bad and self.kind == "core":   # the module on top of the present components, loaded and run in a toy environment
            dest = self.d / "gate" / K.name_of(code)
            if not dest.exists():
                C.new_candidate(dest, self.root0, {})
                K.write(code, dest)
            bad = K.gate(dest)
        return bad or ""

    def harness(self, code, pid) -> list[dict]:
        return HN.put(self.host, {"kind": self.kind, "id": pid, "code": code})

    # ------------------------------------------------ a try that does not count
    def inputs(self, rng) -> list:
        s = collections.defaultdict(list)
        for r in self.rows0:
            s[r["task"]].append(r["ok"])
        some = lambda xs, n: rng.sample(xs, min(n, len(xs)))
        ts = some(sorted(t for t, v in s.items() if not all(v)) or sorted(s), 3)
        if self.kind == "search":
            q = self.queries()
            return [{"task": t, "queries": rng.choice([r["queries"] for r in q if r["task"] == t] or [[self.tk.labels["question"][t][:200]]])[:2]} for t in ts]
        if self.kind == "answer":
            cs = self.cases()
            return some([c for c in cs if c["kind"] != "kept"], 2) + some([c for c in cs if c["kind"] == "kept"], 1)
        return ts[:2]

    def dry(self, code, inputs):
        """-> (what the program did, was there a fault, model calls)"""
        if self.kind == "search":
            return self.dry_search(code, inputs)
        if self.kind == "answer":
            out, bad = [], False
            for i, c in enumerate(inputs, 1):
                log = []
                text, n = A.apply(code, c["question"], c["results"], c["draft"], self.tk.client.chat, f"h:{self.bench}:check", lambda m, r: log.append([str(m), r.content or ""]))
                bad |= "error" in n
                out.append(f"--- run {i}\n" + G.mask(A.show(c, {"log": log, "text": text, "ok": None if text != c["draft"] else c["ok"], "error": n.get("error", "")}, 14000)))
            return "\n\n".join(out).replace("\n[wrong]", ""), bad, 0
        h, root = HN.fitting(self.harness(code, "try"), self.d / "roots")
        k = HN.key(h)
        try:
            rows = [r for r in self.tk.runs(k, root, inputs, 0, self.d / "tries.jsonl", f"v30_{self.bench}_try_{k}") if r["task"] in inputs]
        except RuntimeError as e:
            last = next((str(r["error"]) for r in reversed(I.rows_of(self.d / "tries.jsonl")) if r["cand"] == k and r.get("error")), "")
            return f"The runs could not be completed ({e}). The last error: {G.mask(last)[:400]}", True, 0
        return "\n\n".join(f"--- run {i}\n" + G.mask(L.show(r, chars=16000)) for i, r in enumerate(rows, 1)), any(r["errors"] or r["error"] for r in rows), 0

    def dry_search(self, code, inputs):
        D, out, bad, n = self.tk.labels, [], False, 0
        cut = lambda t, m: t if len(t) <= m else t[:m * 2 // 3] + f" ...[{len(t) - m} characters left out]... " + t[-(m // 3):]
        try:
            with alive(code) as p:
                for x in inputs:
                    line, ev = p.run(), set(map(str, D["evidence"][x["task"]]))
                    try:
                        for q in x["queries"]:
                            log, n = [], n + 1
                            chat = S.asker(self.tk.client.chat, f"b4:{self.bench}:dry", lambda m, r: log.append(("\n".join(str(y.get("content")) for y in m), r.content or "")))
                            line.put({"q": q, "question": D["question"][x["task"]]})
                            r = S.serve(line, p.corpus, chat)
                            t = f"--- search {n}\nquestion: {cut(D['question'][x['task']], 1500)}\nquery: {q}\n"
                            t += "".join(f"[model call {i}] {cut(m, 1500)}\n[reply {i}] {cut(a, 700)}\n" for i, (m, a) in enumerate(log, 1))
                            if "error" in r or any(p.corpus.text(h["docid"]) is None for h in r["hits"]):
                                bad, t = True, t + f"it raised: {r.get('error') or 'a docid that is not in the collection'}\n"
                            else:
                                read = truncate(T.render(r["hits"]), T.READ)
                                t += f"returned {len(r['hits'])} results; what the agent can read: {cut(read, 2500)}\nan evidence document is listed there: " + (
                                    "yes" if set(re.findall(r'"docid": "([^"]+)"', read)) & ev else "no") + "\n"
                            out.append(t)
                    finally:
                        line.close()
        except S.Dead as e:
            return "\n".join(out) + f"\nstopped: {e}", True, 0
        return "\n".join(out)[:40000], bad, 0

    # ------------------------------------------------ 4b: the stored queries once more, 4c: the end of the stored runs once more
    def queries(self) -> list[dict]:
        import i76_run as R76
        if not hasattr(self, "_q"):
            by, D = collections.defaultdict(list), self.tk.labels
            for r in self.rows0:
                q = R76.queries(r["path"], D["evidence"][r["task"]])[1]
                if q and len(by[r["task"]]) < OLD_QUERIES:
                    by[r["task"]].append({"task": r["task"], "queries": q})
            self._q = [x for t in sorted(by) for x in by[t]]
        return self._q

    def cases(self) -> list[dict]:
        if not hasattr(self, "_c"):
            D, raw = self.tk.labels, {r["trajectory_path"]: r for r in self.raw0}
            cs = [c for r in self.rows0 if r["path"] in raw for c in [A.case(raw[r["path"]], self.fin)] if c]
            for c in cs:
                c["kind"] = A.kind(c, D["answers"][c["task"]])
            n = collections.Counter(c["kind"] for c in cs)
            self.weight = {k: n[k] / len(cs) for k in A.KINDS}
            pick = []
            for k, m in CASES.items():
                v = sorted((c for c in cs if c["kind"] == k), key=lambda c: c["path"])
                share = {c["path"]: 0 for c in v}
                keep = stratified(share, share, m, 1) if v else set()
                pick += [c for c in v if c["path"] in keep]
            self._c = pick
        return self._c

    raw0: list = []   # the lines of the runs of the present harness, as the runner wrote them

    def screen(self, code) -> dict | None:
        """{"score", "base", "line"} on stored runs, or None where only complete runs can tell"""
        if self.kind == "search":
            D, q = self.tk.labels, self.queries()
            f = self.d / "old_queries.json"
            if not f.exists():
                f.write_text(json.dumps(self.replay(self.start, q)))
            old = json.loads(f.read_text())
            try:
                new = self.replay(code, q)
            except (T.Dead, S.Dead) as e:
                return {"score": 0.0, "base": old["met"] + old["answer"], "line": f"stopped: {e}"}
            return {"score": new["met"] + new["answer"], "base": old["met"] + old["answer"], "line": T.line(new, old)}
        if self.kind == "answer":
            from i77_run import Judge
            cs = {c["path"]: c for c in self.cases()}
            rows, w = Judge(self.bench, self.tk.client, self.d / "judged.jsonl").all(code, cs, {}), self.weight
            s = A.estimate(rows, w)
            return {"score": s["solved"], "base": s["before"], "line": A.line(s)}
        return None

    def replay(self, src, q) -> dict:
        D = self.tk.labels
        out = []
        with alive(src) as p:
            from llm import pooled

            def one(x):
                line, got = p.run(), []
                try:
                    for s in x["queries"]:
                        line.put({"q": s, "question": D["question"][x["task"]]})
                        got.append(S.serve(line, p.corpus, S.asker(self.tk.client.chat, f"b4:{self.bench}:replay")))
                        if "hits" in got[-1] and any(p.corpus.text(h["docid"]) is None for h in got[-1]["hits"]):
                            got[-1] = {"error": "a docid that is not in the collection", "s": got[-1]["s"]}
                finally:
                    line.close()
                return got
            out = pooled(one, q)
        return T.score(q, out, D["evidence"], D["answers"], D["short"])


KINDS = {"browsecomp_plus": {"A": ["search"], "B": ["core"], "C": ["beside", "answer"]}}


def kinds(bench) -> dict:
    return KINDS.get(bench, {"A": ["tool"], "B": ["core"], "C": ["beside"]})
