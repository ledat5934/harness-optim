"""I-104: a laboratory for a program that accompanies the whole run (baselines/b4_beside.py, b4_beside_lab.py). Rules: docs/ideas_backlog.md.

  python scripts/i104_run.py base BENCH     runs of the host harness on the training tasks that have none stored
  python scripts/i104_run.py lab BENCH      the laboratory sessions
  python scripts/i104_run.py choose BENCH   the best program of every session and the host harness, side by side -> final.json
  python scripts/i104_run.py test BENCH     only if a program was chosen: the official test tasks, against stored test runs of the host harness
  python scripts/i104_run.py analyse BENCH
env: I104_WS (default results/i104), I69_WORKERS (runs at a time in one measurement), I104_TOGETHER (measurements at a time), I104_ONLY (file with
the training tasks whose images are on this machine). Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i69_run as I  # noqa: E402
import i83_run as E  # noqa: E402
import i100_run as H  # noqa: E402
from baselines import b4_beside as BS  # noqa: E402
from baselines import b4_beside_lab as L  # noqa: E402

C, G, P = I.C, I.G, I.P
WS = Path(os.environ.get("I104_WS", C.ROOT / "results" / "i104"))
DESIGNER = ("cx/gpt-6.2-sol", "xhigh")
SESSIONS, TRIALS, CHANGES, SEED, ALPHA = 4, 2, 4, 104, 0.025  # free sessions, their trials, trials of the later session that changes the best programs
AGAIN_K, REPEATED, GIVEN = 10, 2, 3  # the rolls of a second measurement; programs measured twice; programs the later session starts from
BASE_ROLLS, OPEN_ROLLS, RIGHT, FIRST = 2, 2, {"appworld": 15, "terminal_bench2": 7}, 3
CHOOSE_ROLLS, TEST_ROLLS, EARLY = 3, {"appworld": 5, "terminal_bench2": 8}, 0.03
GO_ON = {"appworld": 3, "terminal_bench2": 2}  # programs that reach the choice
AGAIN = 6
MEASURE = threading.BoundedSemaphore(int(os.environ.get("I104_TOGETHER", "1")))
OUT = sys.stdout


def say(t):
    print(t, file=OUT, flush=True)


def host(bench) -> Path:
    """The main pipeline's harness, with the closing part that I-103 chose (on training and validation runs), if it chose one."""
    f = C.ROOT / "results/i103" / bench / "final.json"
    return Path(json.loads(f.read_text())["root"]) if f.exists() else E.current(bench)


def train(bench) -> tuple[str, list[str]]:
    """AppWorld: every public training task. Terminal-Bench 2: the training tasks whose images are on this machine."""
    split, ids = C.protocol_tasks(bench, E.CFG[bench])["train"]
    if bench == "appworld":
        return split, sorted(set(C.adapter(bench).list_tasks(split)))
    only = os.environ.get("I104_ONLY")
    return split, sorted(set(ids) & set(Path(only).read_text().split())) if only else sorted(ids)


def unseen(bench) -> tuple[str, list[str]]:
    """Where the choice is made. AppWorld: every task of the public development split, no session sees one. Terminal-Bench 2: the training tasks,
    because the images of other tasks do not fit on this machine."""
    if bench != "appworld":
        return train(bench)
    split = C.protocol_tasks(bench, E.CFG[bench])["val"][0]
    return split, sorted(C.adapter(bench).list_tasks(split))


def episodes(bench, split, ids, root, client, tag, out, name, k):
    for _ in range(AGAIN):
        have = {r["task_id"] for r in H.clean(I.rows_of(out)) if r["cand"] == name and r["k"] == k}
        left = [t for t in ids if t not in have]
        if not left:
            return
        G.evaluate(bench, split, left, root, client, tag, out, I.WORKERS, {"phase": "i104", "cand": name, "k": k})
    raise RuntimeError(f"{len(left)} runs could not be made")


def limits(r) -> dict:
    return (r.get("composer_meta") or {}).get("limits") or {}


def row(r, no) -> dict:
    x, info, out = limits(r), (r.get("extra") or {}).get("eval_info") or {}, {}
    try:
        out = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8")).get("outcome") or {}
    except (OSError, ValueError):
        pass
    d = {"task": r["task_id"], "no": no[r["task_id"]], "ok": bool(r["success"]), "path": r["trajectory_path"], "steps": r["steps"], "end": out.get("stopped"),
         "objects": "" if r["success"] else E.objections(info), "error": x.get("beside_error") or r.get("error") or ""}
    if "beside_events" in x:
        d |= {k: x["beside_" + k] for k in ("calls", "actions", "texts", "go_on", "events", "errors", "tokens")}
    return d


class Lab:
    def __init__(self, bench):
        self.bench, self.root, self.d = bench, host(bench), WS / bench
        (self.d / "roots").mkdir(parents=True, exist_ok=True)
        self.split, self.ids = train(bench)
        self.client = I.Meter(I.MODEL)

    def stored(self) -> list[dict]:
        """Complete training runs of the host harness: from the main pipeline, and those of `base`."""
        old = [r for h, r in E.stored(self.bench, set(self.ids)) if h == "current"] if self.root == E.current(self.bench) else []
        return old + H.clean([r for r in I.rows_of(self.d / "base.jsonl") if r["cand"] == self.root.name])

    def base(self):
        n = collections.Counter(r["task_id"] for r in self.stored())
        for k in range(BASE_ROLLS):
            episodes(self.bench, self.split, [t for t in self.ids if n[t] < BASE_ROLLS], self.root, self.client, f"i104b_{self.bench}_{k}", self.d / "base.jsonl", self.root.name, k)
        self.prepare()
        o = [v for v in self.tasks.values() if v["open"]]
        say(f"DONE base: {len(self.rows0)} runs of {len(self.tasks)} tasks, {sum(v['share'] for v in self.tasks.values()) / len(self.tasks):.1%} right; {len(o)} tasks not "
            f"always solved, {sum(v['share'] == 0 for v in o)} never; tokens {self.client.used}")

    def prepare(self):
        by = collections.defaultdict(list)
        rs = self.stored()
        for r in rs:
            by[r["task_id"]].append(bool(r["success"]))
        if set(by) != set(self.ids):
            raise RuntimeError(f"{len(set(self.ids) - set(by))} tasks have no run without a part: `base` first")
        no = {t: i for i, t in enumerate(random.Random(SEED).sample(self.ids, len(self.ids)), 1)}
        self.no, self.tasks = no, {t: {"open": not all(v), "share": sum(v) / len(v)} for t, v in by.items()}
        self.rows0 = sorted((row(r, no) for r in rs), key=lambda r: (r["no"], r["path"]))
        opened = sorted(t for t, v in self.tasks.items() if v["open"])
        right = random.Random(SEED).sample(sorted(set(self.ids) - set(opened)), min(RIGHT[self.bench], len(self.ids) - len(opened)))
        self.first = right[:FIRST]
        # a task that was never solved without the part adds no noise: one run is enough to see a change
        self.plan = [opened + right] + [[t for t in opened if self.tasks[t]["share"] > 0]] * (OPEN_ROLLS - 1)
        ev = [json.loads(Path(r["path"]).read_text(encoding="utf-8"))["events"] for r in self.rows0[:60]]
        head = [e for x in ev for e in x if e["type"] == "task"]
        ad = C.adapter(self.bench)
        texts = {str(e.get("instruction") or "") for e in head} | {next((str(e.get("instruction") or "") for e in json.loads(Path(r["path"]).read_text(encoding="utf-8"))["events"]
                                                                       if e["type"] == "task"), "") for r in self.rows0}
        self.linter = P.B.Linter(sorted(texts), self.ids, {e["tool"] for x in ev for e in x if e["type"] == "step"})
        fin = next((e["finish_tool"] for e in head if e.get("finish_tool")), "")
        self.ctx = {"tools": G.mask("\n".join(f"  {t['function']['name']}({', '.join(t['function']['parameters'].get('properties', {}))}): {t['function']['description']}" for t in ad.TOOLS)),
                    "guidance": G.mask(ad.GUIDANCE), "harness": G.mask(C.tree_text(self.root, None) + self.closing()), "limit": max(int(e.get("max_steps") or 0) for e in head),
                    "fin": f"; the run is handed in with `{fin}`, which does not count" if fin else "", "max_literal": G.MAX_LITERAL, "imports": ", ".join(sorted(P.IMPORTS)),
                    "n_open": len(opened), "n_right": len(self.ids) - len(opened), "extra": E.FACTS.get(self.bench, "")}
        return self

    def closing(self):
        src = E.CL.source(self.root)
        return f"\n\n### FILE: {E.CL.FILE} (runs after the last \"end\")\n{src}" if src else ""

    def check(self, src):
        P.MAX_LITERAL = G.MAX_LITERAL
        return BS.check(src, P.IMPORTS, lambda s: P.lint_code(s, self.linter, [self.bench, self.bench.split("_")[0]]))

    def measure(self, src, again=False):
        """The runs of a program and their numbers; `again`: with a second, fresh set of runs added."""
        h, out = hashlib.sha256(src.encode()).hexdigest()[:12], self.d / "trials.jsonl"
        root = BS.root_of(src, self.d / "roots" / h, self.root)
        got = lambda: [row(r, self.no) for r in H.clean(I.rows_of(out)) if r["cand"] == h]
        with MEASURE:
            episodes(self.bench, self.split, self.first, root, self.client, f"i104_{self.bench}_{h}_0", out, h, 0)
            rows = got()
            if all(r.get("events") and r["errors"] == r["events"] for r in rows):
                return rows, {}
            for k, ids in [(k + j, ids) for j in ((0, AGAIN_K) if again else (0,)) for k, ids in enumerate(self.plan)]:
                episodes(self.bench, self.split, ids, root, self.client, f"i104_{self.bench}_{h}_{k}", out, h, k)
        rows = sorted((r if "calls" in r else {**r, **dict.fromkeys(("calls", "actions", "texts", "go_on", "events", "errors", "tokens"), 0)} for r in got()), key=lambda r: (r["no"], r["path"]))
        return rows, L.weigh(self.tasks, rows)

    def one(self, s, given=()):
        writer = I.Designer(*DESIGNER)

        def run(code, i):
            rows, m = self.measure(code)
            if m:
                say(f"  session {s} trial {i}: {L.line(m)}")
            return rows, m
        done = L.session(writer, self.bench, self.ctx, CHANGES if given else TRIALS, run, self.rows0, self.check, self.d / f"session{s}.json", given)
        say(f"  session {s} over, its agent used {writer.used} tokens")
        return [{**t, "id": f"s{s}t{t['i']}", "s": s} for t in done]

    def lab(self):
        """Independent sessions; the best two programs once more; then one session that may only change the best three."""
        self.prepare()
        score = lambda t: t["stats"]["solved"]
        with ThreadPoolExecutor(SESSIONS) as ex:
            free = [t for d in ex.map(self.one, range(1, SESSIONS + 1)) for t in d]
        free.sort(key=score, reverse=True)
        final, later = [], []
        if any(score(t) >= t["stats"]["before"] + EARLY for t in free):
            for t in free[:REPEATED]:
                t["first"], t["stats"] = t["stats"], self.measure(t["code"], again=True)[1]
                say(f"  {t['id']} with fresh runs added: {L.line(t['stats'])}")
            free[:REPEATED] = sorted(free[:REPEATED], key=score, reverse=True)
            later = self.one("L", free[:GIVEN])
            final = finalists(free, later)[:GO_ON[self.bench]]
        (self.d / "lab.json").write_text(json.dumps({"final": final, "all": free + later}, ensure_ascii=False, indent=1))
        say(f"DONE lab, {len(free) + len(later)} programs measured, {len(final)} go on" + ("" if later else ", stopped early") + f", tokens {self.client.used}")

    def choose(self):
        final, (split, ids), out = json.loads((self.d / "lab.json").read_text())["final"], unseen(self.bench), self.d / "choose.jsonl"
        arms = {"host": self.root} | {t["id"]: BS.root_of(t["code"], self.d / "roots" / hashlib.sha256(t["code"].encode()).hexdigest()[:12], self.root) for t in final}
        if len(arms) == 1:
            say("DONE choose: no program beats the harness without one in the laboratory")
            return
        os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
        for k in range(CHOOSE_ROLLS):
            for a, root in arms.items():
                episodes(self.bench, split, ids, root, self.client, f"i104c_{self.bench}_{a}_{k}", out, a, k)
                say(f"  {a} roll {k + 1} done")
        acc = {a: I.acc([r for r in H.clean(I.rows_of(out)) if r["cand"] == a]) for a in arms}
        say("  " + ", ".join(f"{a} {x:.1%}" for a, x in acc.items()) + f" on {len(ids)} tasks, {CHOOSE_ROLLS} rolls")
        win = max(acc, key=lambda a: (acc[a], a == "host"))
        if win == "host":
            say("DONE choose: the harness stays as it is")
            return
        (self.d / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win]), "host": str(self.root)}))
        say(f"DONE choose, winner {win}, tokens {self.client.used}")


def finalists(free, later) -> list[dict]:
    """The best changed program, the best of the programs measured twice and the best of another free session; only what beats the harness without one."""
    score = lambda t: t["stats"]["solved"]
    head = free[0]
    other = next((t for t in free if t["s"] != head["s"]), None)
    best = max(later, key=score, default=None)
    return [t for t in (best, head, other) if t and score(t) > t["stats"]["before"]]


def control(bench) -> dict:
    """{task: [right?]} of the stored official test runs of the host harness"""
    v = collections.defaultdict(list)
    if host(bench) != E.current(bench):  # the same stored runs, with the closing part of I-103 at their end
        for r in I.rows_of(C.ROOT / "results/i103" / bench / "test_part.jsonl"):
            v[r["task"]].append(bool(r["ok"]))
    else:
        for r in E.test_rows(bench):
            v[r["task_id"]].append(bool(r["success"]))
    return v


def test(bench):
    f = WS / bench / "final.json"
    os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
    split, ids = C.protocol_tasks(bench, E.CFG[bench])["test"]
    for k in range(TEST_ROLLS[bench]):
        episodes(bench, split, ids, json.loads(f.read_text())["root"], I.Meter(I.MODEL), f"i104x_{bench}_{k}", WS / bench / "test.jsonl", "new", k)
        say(f"  test roll {k + 1} done")
    say("DONE test")
    analyse(bench)


def analyse(bench):
    """The one registered comparison, once, when complete."""
    old, new = control(bench), collections.defaultdict(list)
    for r in H.clean(I.rows_of(WS / bench / "test.jsonl")):
        new[r["task_id"]].append(bool(r["success"]))
    if set(new) != set(old) or not all(len(v) == TEST_ROLLS[bench] for v in new.values()):
        say("not complete: no verdict")
        return
    m, rng, ts = lambda v: sum(v) / len(v), random.Random(0), sorted(old)
    d = [m(new[t]) - m(old[t]) for t in ts]
    p = (1 + sum(sum(x if rng.random() < .5 else -x for x in d) >= sum(d) - 1e-9 for _ in range(20000))) / 20001
    bs = sorted(m(rng.choices(d, k=len(d))) for _ in range(5000))
    say(f"{len(ts)} test tasks: {m([m(old[t]) for t in ts]):.1%} -> {m([m(new[t]) for t in ts]):.1%}, {m(d):+.1%} (95% {bs[125]:+.1%} to {bs[4874]:+.1%}), better on "
        f"{sum(x > 0 for x in d)} tasks, worse on {sum(x < 0 for x in d)}, one-sided p {p:.4f}, threshold {ALPHA}: {'pass' if p <= ALPHA else 'no'}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if cmd != "analyse":  # what the runs print holds task ids: into a file that is never shown
        sys.stdout = open(WS / bench / f"{cmd}.log", "a", buffering=1)
    if cmd in ("base", "lab", "choose"):
        getattr(Lab(bench), cmd)()
    else:
        {"test": test, "analyse": analyse}[cmd](bench)
    say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
