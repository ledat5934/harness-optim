"""I-77: an agent that writes the last part of a run, from what was read to the final answer (baselines/b4_answer.py).

  python scripts/i77_run.py lab BENCH        three laboratory sessions on stored training runs
  python scripts/i77_run.py choose BENCH     the leaders on stored runs of two host harnesses, on questions no session saw -> final.json
  python scripts/i77_run.py confirm BENCH    the winner on stored runs of 300 unused tasks: each run with and without it
  python scripts/i77_run.py analyse BENCH
  python scripts/i77_run.py control BENCH    after `analyse`: one plain re-reading call on the same stored runs, against the winner (measurement only)
env: I77_WS (default results/i77), I69_WORKERS (per session). Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import hashlib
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
import i76_run as R  # noqa: E402
from baselines import b4_answer as A  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines import common as C  # noqa: E402

WS = Path(os.environ.get("I77_WS", C.ROOT / "results" / "i77"))
SESSIONS, TRIALS = 3, int(os.environ.get("I77_TRIALS", "10"))
SAMPLE = {"lost": 40, "kept": 24, "dark": 16}   # stored runs per trial
SEED, FIRST, PER_SESSION, ALPHA = 77, 6, 2, 0.025
_lock = threading.Lock()


class Judge:
    """Applies a part to stored runs and judges what it submits; rows are kept, an unchanged answer keeps its verdict."""

    def __init__(self, bench, client, out: Path):
        self.ad, self.client, self.out = C.adapter(bench), client, out
        out.parent.mkdir(parents=True, exist_ok=True)
        self.have = {(r["code"], r["key"]): r for r in I.rows_of(out)}

    def one(self, src, key, c, label):
        h = hashlib.sha256(src.encode()).hexdigest()[:12]
        if (h, key) in self.have:
            return self.have[h, key]
        log = []
        text, n = A.apply(src, c["question"], c["results"], c["draft"], self.client.chat, f"h:{self.ad.BENCH}",
                          lambda m, r: log.append(["\n".join(str(x.get("content")) for x in m)[-3000:], (r.content or "")[:3000]]))
        ok = c["ok"]
        if text != c["draft"]:
            env = self.ad.BCPEnv(c["task"], self.client)
            env.answer = text
            ok = bool(env.evaluate()[0])
        r = {"code": h, "key": key, "task": c["task"], "kind": c["kind"], "before": c["ok"], "ok": ok, "text": text, "log": log[:6], **n, **label}
        with _lock:
            self.have[h, key] = r
            with open(self.out, "a") as f:
                f.write(json.dumps(r) + "\n")
        return r

    def all(self, src, cases: dict, label, workers=I.WORKERS):
        with ThreadPoolExecutor(workers) as ex:
            return list(ex.map(lambda k: self.one(src, k, cases[k], label), cases))


def cases_of(rows, answers):
    """{path: case} for runs that handed in an answer."""
    out = {}
    for r in rows:
        c = A.case(r, "finish")
        if c:
            c["kind"] = A.kind(c, answers[c["task"]])
            out[c["path"]] = c
    return out


def shares(cases):
    """Natural size of the groups: means over tasks."""
    by = collections.defaultdict(list)
    for c in cases.values():
        by[c["task"]].append(c["kind"])
    return {k: sum(v.count(k) / len(v) for v in by.values()) / len(by) for k in A.KINDS}


def spread(cases, tasks, seed):
    """SAMPLE runs of each kind, spread over the tasks."""
    out = {}
    for k, n in SAMPLE.items():
        rng, by = random.Random(f"{seed}{k}"), collections.defaultdict(list)
        for key, c in sorted(cases.items()):
            if c["kind"] == k and c["task"] in tasks:
                by[c["task"]].append(key)
        order = sorted((j, rng.random(), key) for v in by.values() for j, key in enumerate(rng.sample(v, len(v))))
        out |= {key: cases[key] for _, _, key in order[:n]}
    return out


class Lab(J.Lab):
    def __init__(self, bench):
        super().__init__(bench)
        self.D = json.loads((R.WS / "data.json").read_text())  # the same 35 / 15 tasks as I-76
        h0, own = R.stored(bench, set(self.ids))
        root = json.loads(I.CURRENT[bench].read_text())["root"]
        self.hosts = {"H0": cases_of(h0, self.D["answers"]),
                      "current": cases_of([r for r in own if r["root"] == root and r.get("phase") == "sig_train"], self.D["answers"])}
        self.pool = cases_of([r for r in h0 + own if r.get("phase") != "mcv"], self.D["answers"])  # mcv: runs forked in the middle
        self.sets = {w: spread(self.pool, set(self.D[w]), SEED) for w in ("fit", "select")}
        self.weight = {w: shares({k: c for k, c in self.pool.items() if c["task"] in set(self.D[w])}) for w in ("fit", "select")}
        self.judge = Judge(bench, self.client, self.d / "trials.jsonl")
        w, ad = self.weight["fit"], C.adapter(bench)
        fin = next(t["function"] for t in ad.TOOLS if t["function"]["name"] == "finish")
        losses = (f"Of {sum(c['task'] in set(self.D['fit']) for c in self.pool.values())} stored runs of the starting harness and of harnesses tried so far, "
                  f"{w['kept']:.0%} were right; in {w['lost']:.0%} the reference answer was in a tool result and the final answer was wrong; in "
                  f"{w['dark']:.0%} the reference answer was in no tool result.")
        self.pctx = {"tools": self.ctx["tool_text"], "finish": f"{fin['name']}: {fin['description']}\nWhat the agent was told about it: {ad.GUIDANCE}",
                     "losses": losses, "read": T.READ, "max_literal": G.MAX_LITERAL, "imports": ", ".join(sorted(P.IMPORTS)),
                     "n_fit": len(self.D["fit"]), "extra": ""}

    def measure(self, src, which, label):
        cs = self.sets[which]
        keys = list(cs)
        first = random.Random(SEED).sample(keys, FIRST)
        rows = self.judge.all(src, {k: cs[k] for k in first}, label)
        if not all(r.get("error") for r in rows):
            rows = self.judge.all(src, cs, label)
        return rows, A.estimate(rows, self.weight[which])

    def one(self, s):
        def run(code, i):
            rows, m = self.measure(code, "fit", {"set": "fit", "s": s, "i": i})
            sys.stderr.write(f"  A session {s} trial {i}: {A.line(m)}\n")
            return rows, m
        return A.session(self.client, self.bench, self.pctx, TRIALS, run, self.sets["fit"],
                         lambda c: A.check(c, P.IMPORTS, self.lint), self.d / f"answer_session{s}.json")

    def lab(self):
        with ThreadPoolExecutor(SESSIONS) as ex:
            got = list(ex.map(self.one, range(1, SESSIONS + 1)))
        ts, final = [{**t, "id": f"s{s}t{t['i']}"} for s, d in enumerate(got, 1) for t in d], []
        for s in range(1, SESSIONS + 1):
            mine = sorted((t for t in ts if t["id"].startswith(f"s{s}t")), key=lambda t: -t["stats"]["solved"])[:PER_SESSION]
            for t in mine:
                if t["stats"]["solved"] <= t["stats"]["before"]:
                    continue
                _, t["select"] = self.measure(t["code"], "select", {"set": "select", "s": s, "i": t["i"]})
                t["kept"] = t["select"]["solved"] > t["select"]["before"]
                print(f"  {t['id']} {t['name']}\n    fit    {A.line(t['stats'])}\n    select {A.line(t['select'])}\n    kept {t['kept']}", flush=True)
                final += [t] * t["kept"]
        (self.d / "lab.json").write_text(json.dumps({"final": final, "all": ts}, ensure_ascii=False, indent=1))
        print(f"DONE lab, {len(ts)} parts measured, {len(final)} go on, tokens {self.client.used}", flush=True)

    def choose(self):
        """Stored runs of both hosts on questions no session saw (15 hidden training questions, 30 validation questions), each run with and without
        the part: the mean gain over the two hosts decides."""
        final, g = json.loads((self.d / "lab.json").read_text())["final"], {}
        hosts = {h: {c["path"]: {**c, "kind": "new"} for c in (A.case(r, "finish") for r in rs) if c} for h, rs in R.unseen_rows(self.bench).items()}
        for t in final:
            for h, cs in hosts.items():
                rows = self.judge.all(t["code"], cs, {"set": f"unseen_{h}"}, 2 * I.WORKERS)
                g[t["id"], h] = d = gain(rows)
                print(f"  {t['id']} on {h}: {d['before']:.1%} -> {d['after']:.1%} ({len(rows)} runs of {len(d['d'])} questions no session saw); "
                      f"raised {sum('error' in r for r in rows)}", flush=True)
        key = lambda t: sum(g[t["id"], h]["after"] - g[t["id"], h]["before"] for h in hosts)
        win = max(final, key=key, default=None)
        if win is None or key(win) <= 0:
            print("DONE choose: no part beats the draft", flush=True)
            return
        (self.d / "answer_stage.py").write_text(win["code"], encoding="utf-8")
        (self.d / "final.json").write_text(json.dumps({"id": win["id"], "name": win["name"], "file": str(self.d / "answer_stage.py")}))
        print(f"DONE choose, winner {win['id']} {win['name']}, mean gain {key(win) / len(hosts):+.1%}, tokens {self.client.used}", flush=True)


def gain(rows):
    by = collections.defaultdict(list)
    for r in rows:
        by[r["task"]].append((r["before"], r["ok"]))
    m = lambda j: sum(sum(x[j] for x in v) / len(v) for v in by.values()) / max(1, len(by))
    return {"before": m(0), "after": m(1), "d": {t: sum(b - a for a, b in v) / len(v) for t, v in by.items()}}


def stored_confirm(bench):
    """Runs of H0 and the current harness on the 300 tasks of the I-69 and I-71 confirmations: made before this search existed, never shown to it."""
    split, ids = R.confirm_ids(bench)
    out = {m: [] for m in ("current", "H0")}
    for f in ("i69", "i71"):
        for r in I.rows_of(C.ROOT / "results" / f / bench / "confirm.jsonl"):
            if r["method"] in out:
                out[r["method"]].append(r)
    for m, rs in out.items():
        assert len(rs) == 2 * len(ids) and {r["task_id"] for r in rs} == set(ids), m
    return ids, out


def confirm(bench):
    ids, runs = stored_confirm(bench)
    src = (WS / bench / "L" / "answer_stage.py").read_text(encoding="utf-8")
    judge = Judge(bench, I.Meter(I.MODEL), WS / bench / "confirm.jsonl")
    for m, rs in runs.items():
        cs = {}
        for r in rs:
            c = A.case(r, "finish")
            if c:
                cs[c["path"]] = {**c, "kind": "new"}
        judge.all(src, cs, {"host": m}, 2 * I.WORKERS)
        print(f"  confirm {m}: {len(cs)} of {len(rs)} runs handed in an answer", flush=True)
    print("DONE confirm", flush=True)


def analyse(bench):
    """One-sided sign-flip test on the task means of run-by-run differences. Registered: current harness (decides), then H0."""
    ids, runs = stored_confirm(bench)
    got = {r["key"]: r for r in I.rows_of(WS / bench / "confirm.jsonl")}
    go = True
    for m, rs in runs.items():
        rows = []
        for r in rs:
            x = got.get(r["trajectory_path"])
            if x is None and A.case(r, "finish"):
                print("not complete")
                return
            rows.append({"task": r["task_id"], "before": bool(r["success"]), "ok": x["ok"] if x else bool(r["success"])})
        g, rng = gain(rows), random.Random(0)
        d = [g["d"][t] for t in ids]
        obs = sum(d)
        p = (1 + sum(sum(v if rng.random() < .5 else -v for v in d) >= obs - 1e-9 for _ in range(20000))) / 20001
        bs = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(5000))
        go = go and p <= ALPHA
        mine = [got[r["trajectory_path"]] for r in rs if r["trajectory_path"] in got]
        print(f"{m}: {g['before']:.1%} -> {g['after']:.1%}, {obs / len(d):+.1%} (95% {bs[125]:+.1%} to {bs[4874]:+.1%}), one-sided p {p:.4f}, "
              f"threshold {ALPHA}: {'pass' if go else 'no'}; wrong to right {sum(r['ok'] and not r['before'] for r in mine)}, right to wrong "
              f"{sum(r['before'] and not r['ok'] for r in mine)}, calls {sum(r['calls'] for r in mine) / max(1, len(mine)):.1f}, raised {sum('error' in r for r in mine)}")


def control(bench):
    """On the runs of the current harness. Descriptive: the registered verdict of I-77 is that of `analyse`."""
    ids, runs = stored_confirm(bench)
    won = {r["key"]: r for r in I.rows_of(WS / bench / "confirm.jsonl")}
    cs = {c["path"]: {**c, "kind": "new"} for c in (A.case(r, "finish") for r in runs["current"]) if c}
    if set(cs) - set(won):
        print("the confirmation is not complete")
        return
    rows = Judge(bench, I.Meter(I.MODEL), WS / bench / "control.jsonl").all(Path(__file__).with_name("i77_plain.py").read_text(encoding="utf-8"), cs, {"host": "current"}, 2 * I.WORKERS)
    plain = {r["key"]: r for r in rows}
    d = gain([{"task": c["task"], "before": plain[k]["ok"], "ok": won[k]["ok"]} for k, c in cs.items()])
    p, v, rng = gain(rows), [d["d"][t] for t in sorted(d["d"])], random.Random(0)
    bs = sorted(sum(rng.choices(v, k=len(v))) / len(v) for _ in range(5000))
    print(f"plain re-reading call: {p['before']:.1%} -> {p['after']:.1%}; the agent's part {d['after']:.1%}, difference {sum(v) / len(v):+.1%} (95% {bs[125]:+.1%} to "
          f"{bs[4874]:+.1%}), better on {sum(x > 0 for x in v)} tasks, worse on {sum(x < 0 for x in v)}; raised {sum('error' in r for r in rows)}")
    print("DONE control", flush=True)


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    ids76 = R.confirm_ids(bench)
    R.confirm_ids = lambda b: ids76  # fixed before anything below changes the other scripts' settings
    I.WS = J.WS = WS
    WS.mkdir(parents=True, exist_ok=True)
    if cmd in ("lab", "choose"):
        sys.stderr = open(WS / "lab.log", "a", buffering=1)
        getattr(Lab(bench), cmd)()
    else:
        {"confirm": confirm, "analyse": analyse, "control": control}[cmd](bench)
    os._exit(0)
