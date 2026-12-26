"""I-85: an agent that writes the agent behind the harness's `search` tool (baselines/b4_seeker.py). Rules: docs/ideas_backlog.md.

  python scripts/i85_run.py base BENCH      complete runs of the laboratory's host harnesses as they are, on the 35 laboratory questions
  python scripts/i85_run.py lab BENCH       six laboratory sessions; every trial is a set of complete runs on those questions
  python scripts/i85_run.py choose BENCH    the leaders inside the merged harness of I-82, on the 45 questions no session saw -> final.json
  python scripts/i85_run.py confirm BENCH   merged harness, and the same with the search agent, on 250 unused questions
  python scripts/i85_run.py analyse BENCH
  python scripts/i85_run.py control BENCH   only if the first comparison passes: the merged harness with as many model calls; then `analyse` again
env: I85_WS (default results/i85), I69_WORKERS (per session). Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import contextlib
import hashlib
import json
import math
import os
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i82_merge as U  # noqa: E402
from baselines import b4_seeker as S  # noqa: E402

I, R, K, A, G, P, T, C, M = U.I, U.R, U.K, U.A, U.G, U.P, U.T, U.C, U.M
J = R.J
WS = Path(os.environ.get("I85_WS", C.ROOT / "results" / "i85"))
SESSIONS, AT_ONCE, TRIALS, CODES = 9, 3, int(os.environ.get("I85_TRIALS", "7")), int(os.environ.get("I85_CODES", "12"))
BASE_ROLLS, ROLLS, AGAIN, SMOKE, SENT_BACK = 4, 2, 2, 3, 3   # AGAIN: trials of a session that get a second roll, after its last trial
HOSTS = {1: "merged", 2: "H0", 3: "H0", 4: "merged", 5: "H0", 6: "H0", 7: "H0", 8: "H0", 9: "H0"}   # the harness a session's trials run in, if a gain in H0 carries over (`hosts`)
CARRIES = 0.5
STARTED = (1, 2, 4, 5, 7, 8)     # sessions that are shown the best tool of I-76; the others are shown the original only
PER_SESSION, FIRST, KEPT, MORE = 1, 1, 4, 3    # finalists of a session / rolls of every arm / arms that go on / their extra rolls
# I-101: sessions whose agent is a stronger model than the one that does the tasks: (model, reasoning level); PUSH: wrong runs of each kind it gets after a
# trial without asking. The model of the runs and of every call inside a module stays the same.
DESIGNER, PUSH = dict.fromkeys((7, 8, 9), ("cx/gpt-6.2-sol", "xhigh")), 1
FUTILE = (4, 0.15)               # a session ends after that many trials if its best one is still that far below its own starting harness
CONFIRM_ROLLS, ALPHA, REF, MORE_CALLS, IN_H0 = 2, 0.025, "merged", "merged, more calls", " in H0"
_lock = threading.Lock()


def reader(bench) -> str:
    """The fixed reading step of every trial: the part of I-77 with the best result on the 35 laboratory questions. Not the one I-77 chose: that
    choice used questions this search must not learn from."""
    ts = json.loads((K.WS / bench / "L" / "lab.json").read_text())["all"]
    return M.best(ts, lambda t: t["stats"]["solved"])["code"]


def started(bench):
    """The tool I-76 delivers, or None"""
    f = R.WS / bench / "L" / "final.json"
    return (Path(json.loads(f.read_text())["root"]) / T.FILE).read_text(encoding="utf-8") if f.exists() else None


def gains(v) -> dict:
    """What the I-76 tool adds to a harness in the merge step's runs, without and with the last step, averaged: {"H0": ..., "current": ...}"""
    g = lambda b: sum(U.solved(v[b + U.TOOL + x]) - U.solved(v[b + x]) for x in xs) / len(xs)
    xs = [x for x in ("", U.STEP) if all(b + y + x in v for b in ("H0", U.REF) for y in ("", U.TOOL))]
    return {b: g(b) for b in ("H0", U.REF)} if xs else {}


def hosts(bench) -> dict:
    """Fixed once, by the merge step's runs: if the tool found in H0 brings the main pipeline's harness less than CARRIES of what it brings H0, a
    laboratory in H0 looks for the wrong thing and every session works in the merged harness."""
    f = WS / bench / "hosts.json"
    if not f.exists():
        g = gains(U.verdicts(bench, U.WS / bench / "unseen.jsonl", U.parts(bench)[2], I.Meter(I.MODEL)))
        same = not g or g[U.REF] >= CARRIES * g["H0"]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"gains": g, "hosts": HOSTS if same else dict.fromkeys(HOSTS, "merged")}))
    d = json.loads(f.read_text())
    print(f"  the tool of I-76 adds {({k: round(x, 3) for k, x in d['gains'].items()}) or 'nothing that was measured'}; sessions work in {d['hosts']}", flush=True)
    old = {int(k): x for k, x in d["hosts"].items()}
    return {s: old.get(s, h if "H0" in old.values() else "merged") for s, h in HOSTS.items()}  # sessions added later follow the same rule


START = """The pipeline's search for tools that cannot call the model found this module (its `search` gets no `question`, `chat` or `chat_many`):
```python
{code}```
{line}You may use any of it, or nothing.

"""
LAST = "After the loop a fixed last step, which is not yours, gives the final answer from the complete results of all tool calls. "


def futile(done, base: float) -> bool:
    return len(done) >= FUTILE[0] and max(t["stats"]["solved"] for t in done) < base - FUTILE[1]


class Lab(R.Lab):
    TAG = "i85"

    def __init__(self, bench):
        super().__init__(bench)
        self.roots, self.seen = self.d / "roots", {r["path"]: r["own"] for r in I.rows_of(self.d / "own.jsonl")}
        self.ids35 = sorted(self.D["fit"])
        self.host = hosts(bench)
        self.hosts = {"H0": A.root_of(reader(bench), self.roots / "h0", C.H0_ROOT)}
        if "merged" in self.host.values():
            self.hosts["merged"] = merged(bench)

    def rows(self, name):
        return [r for r in I.rows_of(self.runs_f) if r["cand"] == name and not R.refused(r)]

    def roll(self, name, root, k, ids):
        """One complete run per question; what the gateway refused is run again."""
        for _ in range(5):
            left = [t for t in ids if t not in {r["task_id"] for r in self.rows(name) if r["k"] == k}]
            if not left:
                break
            self.episodes(root, left, f"{self.TAG}_{name}_k{k}", self.runs_f, {"phase": "lab", "cand": name, "k": k})
        return self.read_rows(self.rows(name))

    def read_rows(self, rs):
        with ThreadPoolExecutor(8) as ex:
            return list(ex.map(self.row, rs))

    def row(self, r):
        t, p = r["task_id"], r["trajectory_path"]
        return {"task": t, "path": p, "ok": bool(r["success"]), "own": self.own(r), **S.reading(p, self.D["evidence"][t], self.D["answers"][t])}

    def own(self, r) -> bool:
        """Was the answer right that the agent itself wrote, before the reading step?"""
        p = r["trajectory_path"]
        if p not in self.seen:
            e = next((e for e in json.loads(Path(p).read_text())["events"] if e["type"] == "answer_stage"), None)
            ok = bool(r["success"])
            if e and e["draft"] != e["answer"]:
                env = C.adapter(self.bench).BCPEnv(r["task_id"], self.client)
                env.answer = e["draft"]
                ok = bool(env.evaluate()[0])
            with _lock:
                self.seen[p] = ok
                with open(self.d / "own.jsonl", "a") as f:
                    f.write(json.dumps({"path": p, "own": ok}) + "\n")
        return self.seen[p]

    def base(self):
        out, code = {}, started(self.bench)
        for h, root in self.hosts.items():
            for k in range(BASE_ROLLS):
                out[h] = self.roll(h, root, k, self.ids35)
        if code:
            for k in range(ROLLS):
                out["H0+tool"] = self.roll("H0_tool", T.root_of(code, self.roots / "h0_tool", self.hosts["H0"]), k, self.ids35)
        for k, v in out.items():
            print(f"  {k}: {S.line(S.measure(v))}", flush=True)
        print(f"DONE base, tokens {self.client.used}", flush=True)
        return out

    def name(self, s, i, code):
        """The program is in the name: a module that is sent back shares nothing with the one that takes its place."""
        return f"s{s}t{i}_{hashlib.sha256(code.encode()).hexdigest()[:8]}"

    def trial(self, s, i, code):
        S.live(code)  # prepared before the clock of a run starts; a module that cannot be is sent back
        name = self.name(s, i, code)
        root = S.root_of(code, self.roots / name, self.hosts[self.host[s]])
        first = random.Random(name).sample(self.ids35, SMOKE)
        rows = [r for r in self.roll(name, root, 0, first) if r["task"] in first]
        tried = {r["cand"] for r in I.rows_of(self.runs_f) if r["cand"].startswith(f"s{s}t{i}_")}
        bad = next((r["error"] for r in rows if r["error"]), "")
        if bad and len(tried) <= SENT_BACK:
            raise S.Dead(f"{sum(r['errors'] for r in rows)} of {sum(r['searches'] for r in rows)} searches of the first {SMOKE} runs raised; the first: {bad}")
        return self.roll(name, root, 0, self.ids35)

    def one(self, s, base):
        host = self.host[s]
        b = S.measure(base[host])

        def run(code, i):
            rows = self.trial(s, i, code)
            m = S.measure(rows)
            sys.stderr.write(f"  K session {s} trial {i}: {S.line(m)}\n")
            return rows, m
        rows_of = lambda i, code: base[host] if i == 0 else self.read_rows(self.rows(self.name(s, i, code)))
        start, code = "", started(self.bench)
        if s in STARTED and code:
            start = START.format(code=code, line=f"With it in the place of the original tool: {S.line(S.measure(base['H0+tool']))}.\n" if host == "H0" else "")
        ctx = {k: self.pctx[k] for k in ("tools", "n_docs", "n_chars", "max_literal", "imports", "n_fit")} | {
            "start": start, "max_steps": self.ctx["max_steps"], "base_line": f"Without your module: {S.line(b)}.",
            "brief": self.pctx["brief"] if host == "H0" else "The agent works in a harness that the pipeline has already improved: " + S.line(b) + ".",
            "last_step": LAST if (Path(self.hosts[host]) / A.FILE).exists() else ""}
        writer = I.Designer(*DESIGNER[s]) if s in DESIGNER else self.client
        done = S.session(writer, self.bench, ctx, TRIALS, CODES, run, rows_of, lambda c: S.analyse(c, self.examples, self.client.chat),
                         lambda c: S.check(c, P.IMPORTS, self.lint, self.docids), lambda c: T.safe(c, P.IMPORTS), self.D["evidence"],
                         self.d / f"seek_session{s}.json", PUSH if s in DESIGNER else 0, lambda d: futile(d, b["solved"]))
        if s in DESIGNER:
            sys.stderr.write(f"  K session {s}: its agent used {writer.used} tokens\n")
        if futile(done, b["solved"]):
            sys.stderr.write(f"  K session {s} ended after {len(done)} trials, far below its starting harness\n")
            return done
        for t in sorted(done, key=lambda t: -t["stats"]["solved"])[:AGAIN]:
            name = self.name(s, t["i"], t["code"])
            for k in range(ROLLS):
                rows = self.roll(name, self.roots / name, k, self.ids35)
            t["again"] = S.measure(rows)
            sys.stderr.write(f"  K session {s} trial {t['i']}, {ROLLS} rolls: {S.line(t['again'])}\n")
        return done

    def lab(self):
        base = self.base()
        with contextlib.redirect_stdout(self.log), ThreadPoolExecutor(AT_ONCE) as ex:  # once for all threads: episode lines hold task ids
            got = list(ex.map(lambda s: self.one(s, base), range(1, SESSIONS + 1)))
        ts, final = [{**t, "id": f"s{s}t{t['i']}"} for s, d in enumerate(got, 1) for t in d], []
        for s in range(1, SESSIONS + 1):
            b = S.measure(base[self.host[s]])["solved"]
            if self.host[s] == "H0" and "H0+tool" in base:  # the merged harness has a tool at least as good as this one already
                b = max(b, S.measure(base["H0+tool"])["solved"])
            mine = [t for t in ts if t["id"].startswith(f"s{s}t") and "again" in t and t["again"]["solved"] > b]
            final += sorted(mine, key=lambda t: -t["again"]["solved"])[:PER_SESSION]
        for t in ts:
            print(f"  {t['id']} {t['name'][:70]}{' *' if t in final else ''}: {S.line(t.get('again') or t['stats'])}", flush=True)
        (self.d / "lab.json").write_text(json.dumps({"final": final, "all": ts}, ensure_ascii=False, indent=1))
        print(f"DONE lab, {len(ts)} modules measured, {len(final)} go on, tokens {self.client.used}", flush=True)


# ---------------------------------------------------------------- the choice
def merged(bench) -> Path:
    return Path(json.loads((U.WS / bench / "final.json").read_text())["root"])


def seek_rolls(bench, split, ids, arms, ks, out, tag, client, budgets=None):
    """Every arm once per question and roll, the arms side by side; `arms`: name -> root."""
    P.memo_search(bench)
    for root in arms.values():
        for mod in (T, S):
            f = Path(root) / mod.FILE
            if f.exists():
                mod.live(f.read_text(encoding="utf-8"))
    with open(out.with_suffix(".log"), "a") as log:
        for k in ks:
            for a, root in arms.items():
                for _ in range(5):
                    have = M.clean(I.rows_of(out))
                    left = [t for t in ids if (a, k, t) not in have]
                    if not left:
                        break
                    with contextlib.redirect_stdout(log):
                        G.evaluate(bench, split, left, root, client, f"{tag}_{re.sub('[^a-z0-9]+', '_', a)}_k{k}", out, I.WORKERS,
                                   {"phase": tag, "method": a, "k": k}, (budgets or {}).get(a))
                print(f"  {tag} {a} roll {k + 1} done", flush=True)


def verdicts(out):
    v = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in M.clean(I.rows_of(out)).values():
        v[r["method"]][r["task_id"]].append(bool(r["success"]))
    return v


def spent(rows) -> dict:
    """Means per run: model calls and tokens of the loop, of the search agent and of the last step together, and the agent's tool calls."""
    n, l = max(1, len(rows)), [I.limits(r) for r in rows]
    s = lambda *ks: sum(x.get(k, 0) or 0 for x in l for k in ks) / n
    return {"calls": s("calls", "tool_llm_calls", "answer_calls"), "tokens": s("tokens", "tool_llm_tokens", "answer_tokens"), "actions": s("actions")}


def of(out, arm):
    return [r for r in M.clean(I.rows_of(out)).values() if r["method"] == arm]


def placed(bench, final) -> dict:
    """Every finalist in the merged harness, and also where the sessions in H0 measured it: a loop found for a weaker tool may stand in its way."""
    homes = {"": merged(bench), IN_H0: A.root_of(reader(bench), WS / bench / "roots" / "h0", C.H0_ROOT)}
    return {t["id"] + x: S.root_of(t["code"], WS / bench / "roots" / (t["id"] + x.replace(" ", "_")), h) for t in final for x, h in homes.items()}


def choose(bench):
    split, ids, client, out = C.protocol_tasks(bench, C.MEDIUM)["train"][0], R.unseen_ids(bench), I.Meter(I.MODEL), WS / bench / "unseen.jsonl"
    final = json.loads((WS / bench / "L" / "lab.json").read_text())["final"]
    arms = {REF: merged(bench)} | placed(bench, final)
    seek_rolls(bench, split, ids, arms, range(FIRST), out, "i85u", client)
    f = WS / bench / "kept.json"  # fixed once: a restart must not choose again after more runs
    acc = lambda a: U.solved(verdicts(out)[a])
    if not f.exists():
        f.write_text(json.dumps([REF] + sorted((a for a in arms if a != REF), key=lambda a: -round(acc(a), 9))[:KEPT]))
    kept = json.loads(f.read_text())
    seek_rolls(bench, split, ids, {a: arms[a] for a in kept}, range(FIRST, FIRST + MORE), out, "i85u", client)
    for a in sorted(arms, key=lambda a: -acc(a)):
        s = spent(of(out, a))
        print(f"  {a}: {acc(a):.1%} ({len(of(out, a))} runs); per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens, {s['actions']:.0f} tool calls", flush=True)
    win = max(kept[1:], key=acc, default=None)
    if win is None or acc(win) <= acc(REF):
        print("DONE choose: no search agent beats the merged harness", flush=True)
        return
    (WS / bench / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win])}))
    print(f"DONE choose, winner {win}, tokens {client.used}", flush=True)


def budget(x) -> list[int]:
    """(tool calls, model calls) of the control: the merged harness's own limits, times what the search agent spends of its model calls"""
    x = max(1.0, x)
    return [math.ceil(25 * x), math.ceil(25 * G.CALLS_PER_STEP * x)]


def confirm_ids(bench):
    """Every question outside train / validation / test, outside the 300 confirmation questions and outside the early test of I-72. 150 of them were kept
    for a confirmation of I-72 that has not been run."""
    import i72_run as W
    split, early = W.early_ids(bench)
    used = set(R.confirm_ids(bench)[1]) | set(early) | set(C.protocol_tasks(bench, C.MEDIUM)["test"][1])
    return split, sorted(t for t in C.adapter(bench).list_tasks("heldout") if t not in used)


def confirm(bench):
    split, ids = CONFIRM_IDS
    if not (WS / bench / "final.json").exists():
        print("no search agent was chosen: nothing to confirm")
        return
    arms = {"H0": C.H0_ROOT, REF: merged(bench), "agent": Path(json.loads((WS / bench / "final.json").read_text())["root"])}
    seek_rolls(bench, split, ids, arms, range(CONFIRM_ROLLS), WS / bench / "confirm.jsonl", "i85c", I.Meter(I.MODEL))
    print("DONE confirm", flush=True)


def complete(v, m):
    return all(len(v[m][t]) == CONFIRM_ROLLS for t in CONFIRM_IDS[1])


def control(bench):
    split, ids = CONFIRM_IDS
    out = WS / bench / "confirm.jsonl"
    v = verdicts(out)
    if not (complete(v, REF) and complete(v, "agent") and M.compare(v["agent"], v[REF], ids)[3] <= ALPHA):
        print("the first comparison has not passed: no control runs")
        return
    x = spent(of(out, "agent"))["calls"] / spent(of(out, REF))["calls"]
    if x <= 1:
        print(f"DONE control: the merged harness already makes more model calls ({1 / x:.1f} times as many), its own runs are the control", flush=True)
        return
    seek_rolls(bench, split, ids, {MORE_CALLS: merged(bench)}, range(CONFIRM_ROLLS), out, "i85c", I.Meter(I.MODEL), {MORE_CALLS: tuple(budget(x))})
    print(f"DONE control, limits {budget(x)}", flush=True)


def analyse(bench):
    """Registered, in this order, each only if the one before passes: agent > H0; agent > merged harness; agent > merged harness with as many model calls
    (not run where the merged harness makes more of them anyway)."""
    ids, out = CONFIRM_IDS[1], WS / bench / "confirm.jsonl"
    v, go = verdicts(out), True
    for m in ("H0", REF, *([MORE_CALLS] if MORE_CALLS in v else [])):
        if not go:
            break
        if not (complete(v, m) and complete(v, "agent")):
            print(f"against '{m}': not complete, no verdict")
            break
        for a in (m, "agent"):
            s = spent(of(out, a))
            print(f"{a}: {U.solved(v[a]):.1%}; per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens, {s['actions']:.0f} tool calls; "
                  f"searches that raised {sum(I.limits(r).get('tool_errors', 0) for r in of(out, a))}")
        d, lo, hi, p, up, down = M.compare(v["agent"], v[m], ids)
        go = p <= ALPHA
        print(f"agent - {m}: {d:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {up}, worse on {down}, one-sided p {p:.4f}: {'pass' if go else 'no'}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    if cmd in ("confirm", "control", "analyse"):
        CONFIRM_IDS = confirm_ids(bench)  # before anything below changes the other scripts' settings
    (WS / bench).mkdir(parents=True, exist_ok=True)
    if cmd in ("base", "lab"):
        I.WS = J.WS = WS
        sys.stderr = open(WS / "lab.log", "a", buffering=1)
        getattr(Lab(bench), cmd)()
    else:
        {"choose": choose, "confirm": confirm, "control": control, "analyse": analyse}[cmd](bench)
    for p in S._LIVE.values():
        p.close()
    os._exit(0)
