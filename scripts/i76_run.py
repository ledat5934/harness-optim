"""I-76: an agent that builds the search tool of the harness (baselines/b4_tool.py). Rules: docs/ideas_backlog.md.

  python scripts/i76_run.py data BENCH       stored queries of training runs (H0 and the main pipeline), labels, score of the original tool
  python scripts/i76_run.py lab BENCH        independent laboratory sessions (tier 1: no agent runs)
  python scripts/i76_run.py rank BENCH       every measured tool on stored queries of questions no session saw (no model call); the finalists -> rank.json
  python scripts/i76_run.py full BENCH       tier 2: the finalists in complete runs of H0 on those questions; the winner -> final.json
  python scripts/i76_run.py confirm BENCH    H0, H0 + tool, current harness, current harness + tool, once (`i82_merge.py confirm` runs these and its own arm)
  python scripts/i76_run.py analyse BENCH
env: I76_WS (default results/i76), I69_WORKERS. Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import contextlib
import json
import os
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i69_run as I  # noqa: E402
import i71_run as J  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines import common as C  # noqa: E402

WS = Path(os.environ.get("I76_WS", C.ROOT / "results" / "i76"))
SESSIONS, PARALLEL, TRIALS, CODES = 3, 2, int(os.environ.get("I76_TRIALS", "12")), int(os.environ.get("I76_CODES", "30"))
SEED, N_FIT, OWN, OTHER = 76, 35, 3, 5  # stored runs per task: of H0 / of the main pipeline's search
PER_SESSION, FIRST_ROLLS, LEADERS, ROLLS = 2, 3, 3, 6
RANK_RUNS = 2  # stored runs of the main pipeline's harness per question in `rank`; of H0: all
CONFIRM_ROLLS, ALPHA = 2, 0.025
PROCS = int(os.environ.get("I76_PROCS", "2"))


def refused(r):
    return "LLMError: the gateway" in (r.get("error") or "")


def stored(bench, ids):
    """Training runs of H0 and of the main pipeline's own search from H0: nothing of any other experiment."""
    d = C.ROOT / "results/medium_luna6low"
    ok = lambda r: r["task_id"] in ids and not r.get("error") and Path(r["trajectory_path"]).exists()
    h0 = [r for r in I.rows_of(d / f"h0_{bench}.jsonl") if r.get("phase") == "train" and ok(r)]
    own = [r for r in I.rows_of(d / f"b4v8_{bench}.jsonl") if ok(r)]
    return h0, own


def unseen_ids(bench):
    """The questions every choice between finished parts is made on: training questions hidden from all laboratory sessions, and the validation
    questions, which no session of any laboratory used."""
    p = C.protocol_tasks(bench, C.MEDIUM)
    assert p["train"][0] == p["val"][0]
    return sorted(set(json.loads((WS / "data.json").read_text())["select"]) | set(p["val"][1]))


def unseen_rows(bench):
    """{host: stored runs of H0 / of the main pipeline's harness on those questions}: the training runs a laboratory may use, and the runs the
    main pipeline made on validation"""
    d, ids, cur = C.ROOT / "results/medium_luna6low", set(unseen_ids(bench)), json.loads(I.CURRENT[bench].read_text())["root"]
    ok = lambda r: r["task_id"] in ids and not r.get("error") and Path(r["trajectory_path"]).exists()
    return {"H0": [r for r in I.rows_of(d / f"h0_{bench}.jsonl") if r.get("phase") in ("train", "val") and ok(r)],
            "current": [r for r in I.rows_of(d / f"b4v8_{bench}.jsonl") if r.get("phase") in ("sig_train", "bakeoff") and str(r["root"]) == cur and ok(r)]}


def unseen_queries(bench):
    """Stored search queries on those questions, and the labels to score a tool with. The labels of validation questions are read here, never shown to an agent."""
    from baselines.b4_oracle import bcp_refs
    ids, runs = unseen_ids(bench), []
    ev = {t: x["evidence"] for t, x in bcp_refs(ids).items()}
    for h, rs in unseen_rows(bench).items():
        n = collections.Counter()
        for r in sorted(rs, key=lambda r: r["trajectory_path"]):
            n[r["task_id"]] += 1
            qs = queries(r["trajectory_path"], ev[r["task_id"]])[1] if h == "H0" or n[r["task_id"]] <= RANK_RUNS else []
            if qs:
                runs.append({"task": r["task_id"], "queries": qs, "from": h})
    c = T.bcp_corpus()
    return runs, {"evidence": ev, "answers": C.adapter(bench).references(ids), "short": {x: len(c.text(x) or "") for v in ev.values() for x in v}}


def rank(bench):
    """Every measured tool on stored queries of questions no session saw; `finalists` go on to complete runs."""
    d = WS / bench / "L"
    runs, D = unseen_queries(bench)
    print(f"{len(runs)} stored runs of {len({r['task'] for r in runs})} questions no session saw, {sum(len(r['queries']) for r in runs)} queries", flush=True)
    f = d / "rank_scores.json"
    have = json.loads(f.read_text()) if f.exists() else {}
    tools, over = {"original": T.BASE}, True
    for s in range(1, SESSIONS + 1):
        p = json.loads((d / f"tool_session{s}.json").read_text())
        over = over and bool(p["over"])
        tools |= {f"s{s}t{t['i']}": t["code"] for t in p["done"]}
    for i, code in tools.items():
        if i not in have:
            try:
                x = T.score(runs, T.replay_procs(code, [r["queries"] for r in runs], PROCS), D["evidence"], D["answers"], D["short"])
                have[i] = {k: x[k] for k in ("met", "answer", "errors", "s")}
            except T.Dead as e:
                have[i] = {"met": 0.0, "answer": 0.0, "errors": 1.0, "s": 0.0, "dead": str(e)[:200]}
            f.write_text(json.dumps(have))
        x = have[i]
        print(f"  {i}: evidence shown in {x['met']:.1%} of runs; reference answer in the shown text in {x['answer']:.1%}; {x['errors']:.1%} of calls raised; {x['s']:.2f} s per call", flush=True)
    if not over:
        print("the sessions are not finished: no finalists yet", flush=True)
        return
    final = finalists(have)
    (d / "rank.json").write_text(json.dumps([{"id": i, "code": tools[i]} for i in final]))
    print(f"DONE rank, {len(final)} go to complete runs: {' '.join(final)}", flush=True)


def finalists(have):
    """Of each session, on questions no session saw: the best tool by evidence shown, by answers shown, and by the sum. Neither score is trusted
    alone: a long list of very short snippets shows many documents, and few questions decide the other one. Complete runs decide."""
    out = []
    for s in range(1, SESSIONS + 1):
        mine = sorted((i for i in have if i.startswith(f"s{s}t") and have[i]["met"] > have["original"]["met"]), key=lambda i: int(i.split("t")[1]))
        for key in (lambda x: x["met"], lambda x: x["answer"], lambda x: x["met"] + x["answer"]):
            out += [max(mine, key=lambda i: key(have[i]))] if mine else []  # the earliest wins a tie
    return list(dict.fromkeys(out))


def queries(path, evidence):
    """(question, search queries of a run up to the first result that names an evidence document: later ones know what was found)"""
    ques, qs = None, []
    for e in json.loads(Path(path).read_text())["events"]:
        if e["type"] == "task":
            ques = re.sub(r"^Question: ", "", e["instruction"])
        if e["type"] != "step":
            continue
        q = str((e.get("args") or {}).get("query") or "")
        if e["tool"] == "search" and q.strip():
            qs.append(q)
        if set(re.findall(r'"docid": "([^"]+)"', str(e.get("observation") or ""))) & set(evidence):
            break
    return ques, qs


def data(bench):
    split, ids = C.protocol_tasks(bench, C.MEDIUM)["train"]
    ids = sorted(ids[:I.N_TRAIN])
    ev = {t: a for t, (a, g) in json.loads((WS / "labels.json").read_text()).items()}
    assert set(ev) == set(ids), "labels are read for the training tasks only"
    ad, runs, ques = C.adapter(bench), [], {}
    for name, rows, n in zip(("h0", "main"), stored(bench, set(ids)), (OWN, OTHER)):
        by = collections.defaultdict(list)
        for r in rows:
            by[r["task_id"]].append(r)
        for j, t in enumerate(ids):
            for r in random.Random(f"{name}{j}").sample(by[t], min(n, len(by[t]))):
                ques[t], qs = queries(r["trajectory_path"], ev[t])
                if qs:
                    runs.append({"task": t, "queries": qs, "from": name})
    ts = list(ids)
    random.Random(SEED).shuffle(ts)
    c = T.bcp_corpus()
    n_docs, chars = 0, 0
    for d in c.ids():
        n_docs += 1
        if n_docs % 50 == 0:
            chars += len(c.text(d) or "")
    d = {"runs": runs, "fit": ts[:N_FIT], "select": ts[N_FIT:], "evidence": ev, "answers": ad.references(ids), "question": ques,
         "short": {x: len(c.text(x) or "") for v in ev.values() for x in v}, "n_docs": n_docs, "n_chars": round(chars / (n_docs // 50))}
    out = T.replay_procs(T.BASE, [r["queries"] for r in runs], 4)
    d["base"] = {k: part(d, out, k) for k in ("fit", "select")}
    (WS / "data.json").write_text(json.dumps(d))
    print("runs", len(runs), "queries", sum(len(r["queries"]) for r in runs), "documents", n_docs, "characters", d["n_chars"])
    for k in ("fit", "select"):
        print(k, T.line(d["base"][k]))


def part(d, out, which):
    keep = set(d[which])
    ix = [i for i, r in enumerate(d["runs"]) if r["task"] in keep]
    return T.score([d["runs"][i] for i in ix], [out[i] for i in ix], d["evidence"], d["answers"], d["short"])


class Lab(J.Lab):
    def __init__(self, bench):
        super().__init__(bench)
        self.D = json.loads((WS / "data.json").read_text())
        self.docids = {x for v in self.D["evidence"].values() for x in v}
        fit = set(self.D["fit"])
        self.fit_runs = [r for r in self.D["runs"] if r["task"] in fit]
        self.examples = [{"question": self.D["question"][t], "runs": [r["queries"] for r in self.fit_runs if r["task"] == t],
                          "evidence": self.D["evidence"][t]} for t in self.D["fit"]]
        self.gate = threading.Semaphore(PARALLEL)
        d = self.D
        self.pctx = {"tools": self.ctx["tool_text"], "base": T.BASE, "read": T.READ, "brief": self.ctx["brief"] + "\n" + self.ctx["h0_line"],
                     "n_docs": d["n_docs"], "n_chars": d["n_chars"], "prepare_min": T.PREPARE_S // 60, "show": T.SHOW, "call_s": T.CALL_S,
                     "mean_s": T.MEAN_S, "max_literal": G.MAX_LITERAL, "imports": ", ".join(sorted(P.IMPORTS)), "code_min": T.CODE_S // 60,
                     "n_fit": len(d["fit"]), "base_line": T.line(d["base"]["fit"]), "extra": ""}

    def check_tool(self, code):
        return T.check(code, P.IMPORTS, self.lint, self.docids)

    def tier1(self, code, which="fit"):
        keep = set(self.D[which])
        rs = [r for r in self.D["runs"] if r["task"] in keep]
        out = T.replay_procs(code, [r["queries"] for r in rs], PROCS)
        return T.score(rs, out, self.D["evidence"], self.D["answers"], self.D["short"])

    def one(self, s):
        def score_it(code):
            r = self.tier1(code)
            if r["s"] > T.MEAN_S:
                raise T.Dead(f"{r['s']} s per call on average; at most {T.MEAN_S}")
            text = T.line(r, self.D["base"]["fit"])
            sys.stderr.write(f"  T session {s}: {text}\n")
            return r, text
        with self.gate:
            return T.session(self.client, self.bench, self.pctx, TRIALS, CODES, score_it, lambda c: T.analyse(c, self.examples),
                             self.check_tool, lambda c: T.safe(c, P.IMPORTS), self.d / f"tool_session{s}.json")

    def lab(self):
        with ThreadPoolExecutor(SESSIONS) as ex:
            got = list(ex.map(self.one, range(1, SESSIONS + 1)))
        ts, base = [{**t, "id": f"s{s}t{t['i']}"} for s, d in enumerate(got, 1) for t in d], self.D["base"]
        key = lambda t: -(t["stats"]["met"] + t["stats"]["answer"])
        final = []
        for s in range(1, SESSIONS + 1):
            n = 0
            for t in sorted((t for t in ts if t["id"].startswith(f"s{s}t")), key=key):
                if n == PER_SESSION or key(t) >= key({"stats": base["fit"]}):
                    break
                t["select"] = self.tier1(t["code"], "select")
                t["kept"] = key({"stats": t["select"]}) < key({"stats": base["select"]})
                print(f"  {t['id']} {t['name']}\n    fit    {T.line(t['stats'], base['fit'])}\n    select {T.line(t['select'], base['select'])}\n"
                      f"    kept {t['kept']}", flush=True)
                if t["kept"]:
                    final.append(t)
                n += 1
        (self.d / "lab.json").write_text(json.dumps({"final": final, "all": ts}, ensure_ascii=False, indent=1))
        print(f"DONE lab, {len(ts)} tools measured, {len(final)} go to full runs, tokens {self.client.used}", flush=True)

    # ------------------------------------------------------------ tier 2
    def full(self):
        """H0 and the finalists on the questions no session saw, side by side; the winner is chosen by the share of solved questions only."""
        arms, ids = {"H0": C.H0_ROOT}, unseen_ids(self.bench)
        tools = {t["id"]: t for t in json.loads((self.d / "rank.json").read_text())}
        for i, t in tools.items():
            arms[i] = T.root_of(t["code"], self.d / "roots" / i, C.H0_ROOT)
        for i in arms:
            f = Path(arms[i]) / T.FILE
            if f.exists():
                T.live(f.read_text(encoding="utf-8"))  # prepared before the clock of a run starts
        rs = lambda i: [r for r in I.rows_of(self.runs_f) if r["cand"] == i and not refused(r)]
        acc = lambda i: I.acc(rs(i))

        def roll(i, k):
            for _ in range(5):  # what the gateway refused is run again
                left = [t for t in ids if t not in {r["task_id"] for r in rs(i) if r["k"] == k}]
                if not left:
                    break
                self.episodes(arms[i], left, f"i76_{i}_k{k}", self.runs_f, {"phase": "search", "cand": i, "k": k})
            print(f"  {i} roll {k}: {I.stats(rs(i))}; {self.ms.text(rs(i))[104:240]}", flush=True)
        for k in range(FIRST_ROLLS):
            for i in arms:
                roll(i, k)
        lead = ["H0", *sorted(tools, key=lambda i: -acc(i))[:LEADERS]]
        for k in range(FIRST_ROLLS, ROLLS):
            for i in lead:
                roll(i, k)
        win = max(lead[1:], key=acc, default=None)
        for i in lead:
            print(f"  {i} solved {acc(i):.1%}; tool errors {sum(I.limits(r).get('tool_errors', 0) for r in rs(i))}", flush=True)
        if win is None or acc(win) <= acc("H0"):
            print("DONE full: no tool beats the original one", flush=True)
            return
        (self.d / "final.json").write_text(json.dumps({"root": str(arms[win]), "id": win, "unseen": I.stats(rs(win)), "h0": I.stats(rs("H0"))}))
        print(f"DONE full, winner {win}, tokens {self.client.used}", flush=True)


def confirm_ids(bench):
    """300 tasks outside train / validation / test. I-69 and I-71 measured other harnesses on them; nothing of that reached this search."""
    split, a = I.confirm_ids(bench)
    return split, sorted(set(a) | set(J.confirm_ids(bench)[1]))


def roots(bench):
    cur = Path(json.loads(I.CURRENT[bench].read_text())["root"])
    src = (Path(json.loads((WS / bench / "L" / "final.json").read_text())["root"]) / T.FILE).read_text(encoding="utf-8")
    d = WS / bench / "confirm_roots"
    return {"H0": C.H0_ROOT, "H0+tool": T.root_of(src, d / "h0", C.H0_ROOT), "current": cur, "current+tool": T.root_of(src, d / "current", cur)}


def confirm(bench):
    split, ids = confirm_ids(bench)
    P.memo_search(bench)
    out, client = WS / bench / "confirm.jsonl", I.Meter(I.MODEL)
    log, rt = open(WS / bench / "confirm.log", "a"), roots(bench)
    T.live((Path(rt["H0+tool"]) / T.FILE).read_text(encoding="utf-8"))
    for k in range(CONFIRM_ROLLS):
        for m, root in rt.items():
            left = [t for t in ids if t not in {r["task_id"] for r in I.rows_of(out) if r["method"] == m and r["k"] == k}]
            if left:
                with contextlib.redirect_stdout(log):
                    G.evaluate(bench, split, left, root, client, f"i76_confirm_{m}_k{k}", out, I.WORKERS, {"phase": "confirm", "method": m, "k": k})
            print(f"  confirm {m} k{k} done", flush=True)
    print("DONE confirm", flush=True)


def earlier(bench, base):
    """task -> how many of the two earlier runs of a harness (I-69 and I-71 confirmations, made before this search) solved it."""
    n = collections.Counter({t: 0 for t in confirm_ids(bench)[1]})
    for f in ("i69", "i71"):
        for r in I.rows_of(C.ROOT / "results" / f / bench / "confirm.jsonl"):
            if r["method"] == base:
                n[r["task_id"]] += bool(r["success"])
    return dict(n)


def by_history(d: dict, solved: dict) -> list:
    """Description only, no test: the mean gain where earlier runs of the base harness never / at least once solved the task.
    The split uses earlier runs, not the runs being compared: those would put every lucky or unlucky run in the favourable group."""
    out = []
    for name, ok in (("never solved in the earlier runs", False), ("solved at least once", True)):
        x = [v for t, v in d.items() if bool(solved[t]) == ok]
        out.append((name, len(x), sum(x) / max(1, len(x)), sum(x) / max(1, len(d))))
    return out


def analyse(bench):
    """One-sided sign-flip test on the task means; Holm over the two registered comparisons."""
    rs, ids = {(r["method"], r["k"], r["task_id"]): r for r in I.rows_of(WS / bench / "confirm.jsonl") if not refused(r)}, confirm_ids(bench)[1]
    rs = [r for r in rs.values() if r["method"] in ("H0", "H0+tool", "current", "current+tool")]  # the merge step's own arm is read by i82_merge.py
    n = collections.Counter(r["method"] for r in rs)
    if any(n[m] != len(ids) * CONFIRM_ROLLS for m in ("H0", "H0+tool", "current", "current+tool")):
        print("not complete:", dict(n))
        return
    t = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rs:
        t[r["method"]][r["task_id"]].append(bool(r["success"]))
    for m in t:
        x = [r for r in rs if r["method"] == m]
        print(m, I.stats(x), "tool errors", sum(I.limits(r).get("tool_errors", 0) for r in x))
    rng, res = random.Random(0), []
    for a, b in (("current+tool", "current"), ("H0+tool", "H0")):
        d = [sum(t[a][i]) / CONFIRM_ROLLS - sum(t[b][i]) / CONFIRM_ROLLS for i in ids]
        for name, n_, mean, part_ in by_history(dict(zip(ids, d)), earlier(bench, b)):
            print(f"  {a} - {b}, tasks {name} ({n_}): {mean:+.1%} there, {part_:+.1%} of the whole difference")
        obs = sum(d)
        p = (1 + sum(sum(x if rng.random() < .5 else -x for x in d) >= obs - 1e-9 for _ in range(20000))) / 20001
        bs = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(5000))
        res.append((p, a, b, obs / len(d), bs[125], bs[4874]))
    ok = True
    for j, (p, a, b, m, lo, hi) in enumerate(sorted(res)):
        ok = ok and p <= ALPHA / (len(res) - j)
        print(f"{a} - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), one-sided p {p:.4f}, threshold {ALPHA / (len(res) - j):.4f}: {'pass' if ok else 'no'}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    ids = confirm_ids(bench)
    confirm_ids = lambda b: ids  # fixed before anything below changes the other scripts' settings  # noqa: E731
    I.WS = J.WS = WS
    WS.mkdir(parents=True, exist_ok=True)
    if cmd in ("lab", "full"):
        sys.stderr = open(WS / "lab.log", "a", buffering=1)
        getattr(Lab(bench), cmd)()
    else:
        {"data": data, "rank": rank, "confirm": confirm, "analyse": analyse}[cmd](bench)
    os._exit(0)  # the tool processes end with this one
