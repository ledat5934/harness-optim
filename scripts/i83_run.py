"""I-83: an agent that writes the last part of a run with the tools still open (baselines/b4_close.py). Rules: docs/ideas_backlog.md.

  python scripts/i83_run.py base BENCH        stored training runs brought back to their end; which of them does the environment reproduce? no model call
  python scripts/i83_run.py keep terminal_bench2   the end states of these runs kept as images, so that a trial need not repeat their commands; no model call
  python scripts/i83_run.py testbase BENCH    the control of `test` in advance: the stored official test rolls brought back; no model call, no result shown
  python scripts/i83_run.py lab BENCH         the laboratory sessions
  python scripts/i83_run.py choose BENCH      the leaders at the end of stored runs of the two host harnesses, on tasks no session saw (AppWorld) -> final.json
  python scripts/i83_run.py confirm BENCH     complete runs of the main pipeline's harness on unused tasks, then the winner at the end of the same runs
  python scripts/i83_run.py analyse BENCH
  python scripts/i83_run.py test BENCH        the winner at the end of the stored official test rolls of the main pipeline's harness; report
env: I83_WS (default results/i83), I83_WORKERS, I83_DESIGNER ("model:effort": who writes the parts, I-103; the model that works on the tasks and
that a part calls stays the same). Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import contextlib
import dataclasses
import hashlib
import json
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i69_run as I  # noqa: E402
from baselines import b4_answer as A  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_close as CL  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import common as C  # noqa: E402

WS = Path(os.environ.get("I83_WS", C.ROOT / "results" / "i83"))
WORKERS = int(os.environ.get("I83_WORKERS", "6"))  # of one session
SESSIONS, TRIALS, SEED = {"appworld": 4, "terminal_bench2": 3}, int(os.environ.get("I83_TRIALS", "8")), 83
PAIRED = {("appworld", 2), ("appworld", 4)}  # sessions that may also look at a wrong and a right run of the same task (TB2 has four such tasks)
# stored runs per trial; on AppWorld right runs weigh about six times as much, so the error of their share matters more; on Terminal-Bench 2 as much
SAMPLES = {"terminal_bench2": {"failed": 30, "kept": 24}}
SAMPLE = {"failed": 40, "kept": 60}
FIRST, PER_SESSION, ALPHA, CONFIRM_ROLLS, N_CONFIRM = 6, 2, 0.025, 2, 250
VAL_RUNS = 3
MED = C.ROOT / "results/medium_luna6low"
# the main pipeline: its final harness, and the files with complete training runs of the harnesses it held on the way there
TB2 = C.ROOT / "results/tb2mid"
MAIN = {"appworld": (MED / "runs/b4v8i/appworld/final.json", MED / "b4v8i_appworld.jsonl"),
        "terminal_bench2": (TB2 / "runs/b4tb2v8/terminal_bench2/final.json", TB2 / "b4tb2v8_terminal_bench2.jsonl")}
CFG = collections.defaultdict(lambda: C.MEDIUM, terminal_bench2=C.TB2MID)
DESIGNER = os.environ.get("I83_DESIGNER", "")
KEEP_MB, KEEP_FROM_S, KEEP_ALL_MB = 200, 20, float(os.environ.get("I83_KEEP_ALL_MB", "900"))  # largest state, shortest run and all states together, for `keep`
BY_HAND = "end_giveup"  # runs of a harness with a rule written by a person (v13) are not material for the pipeline
_lock = threading.Lock()
SEATS = threading.BoundedSemaphore(int(os.environ.get("I83_SEATS", "6")))  # runs of all sessions at the same time (AppWorld: 0.7 GB of memory each; TB2: disk)


def current(bench) -> Path:
    return Path(json.loads(MAIN[bench][0].read_text())["root"])


def stored(bench, ids, h0="train", main=("sig_train", "inc_train")):
    """Complete runs whose file still belongs to the row: [(host, row)]; host "" for harnesses on the way."""
    out, cur, seen = [], str(current(bench)), set()
    ok = lambda r: (not r.get("error") and r["task_id"] in ids and Path(r.get("trajectory_path") or "/none").is_file() and r["trajectory_path"] not in seen
                    and A.own(r, json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))))
    for r in I.rows_of((TB2 if bench == "terminal_bench2" else MED) / f"h0_{bench}.jsonl"):
        if r.get("phase") == h0 and ok(r):
            seen.add(r["trajectory_path"])
            out.append(("H0", r))
    for r in I.rows_of(MAIN[bench][1]):
        if r.get("phase") in main and BY_HAND not in str(r.get("root")) and ok(r):
            seen.add(r["trajectory_path"])
            out.append(("current" if str(r["root"]) == cur else "", r))
    return out


def stored_val(bench, ids):
    """The validation runs of H0 and of the final harness, VAL_RUNS per question and host: only `choose` uses them, no session sees them."""
    n, out = collections.Counter(), []
    for h, r in sorted(stored(bench, ids, "val", ("bakeoff",)), key=lambda x: x[1]["trajectory_path"]):
        n[h, r["task_id"]] += 1
        if h and n[h, r["task_id"]] <= VAL_RUNS:
            out.append((h, r))
    return out


def objections(info: dict) -> str:
    """What the grader says about a run: the failed checks (AppWorld, training tasks only) or how many of its hidden tests failed (TB2)."""
    n = {k: v for k, v in (info.get("tests") or {}).items() if k in ("passed", "failed", "error", "errors")}
    return "; ".join(info.get("failed_checks") or []) or (", ".join(f"{v} hidden tests {k}" for k, v in sorted(n.items())) if n and info.get("reward") != 1 else "")


# a fact about the environment that the agent of the laboratory cannot see in the tools
FACTS = {"terminal_bench2": "A task also has a limit of real time, for the agent and your part together; when it is used up, every tool call is refused and the state is graded.\n"}


class Forks:
    """Stored runs brought back to their end, with a part (or none). One row per part and stored run; finished rows are never made again."""

    def __init__(self, bench, split, client, out: Path):
        self.bench, self.split, self.client, self.out = bench, split, client, out
        self.kept = {r["key"]: r for r in I.rows_of(WS / bench / "kept.jsonl") if not r["why"] and image_there(r["image"])}
        out.parent.mkdir(parents=True, exist_ok=True)
        self.have = {(r["code"], r["key"]): r for r in I.rows_of(out)}
        self.given: dict = {}  # (part, run) -> what the model said to the part before its first tool call

    def hear(self, src, h, todo: dict, label: dict, workers=8):
        """The part at the end of these runs with the model but without an environment (`CL.rehearse`). Where it makes no tool call the row is written at
        once, and the run need not be brought back; the others get the same replies when they are."""
        ad, d = C.adapter(self.bench), self.out.parent / "heard"
        d.mkdir(exist_ok=True)

        def one(k):
            c, state = todo[k], self.kept.get(k)
            texts = state and [(s["text"], e) for s, e in zip(CL.saved_steps(json.loads(Path(state["path"]).read_text(encoding="utf-8"))["events"]), state["ended"], strict=True)]
            task = types.SimpleNamespace(benchmark=self.bench, instruction=c["task_text"], tools=ad.TOOLS, finish_tool="finish")
            r = CL.rehearse(src, c, task, self.client, texts)
            if r is None:
                return
            if r["acts"]:
                self.given[h, k] = r["given"]
                return
            f, m = d / f"{h}_{hashlib.sha1(k.encode()).hexdigest()[:10]}.json", r["meta"]
            f.write_text(json.dumps({"events": r["events"]}, ensure_ascii=False), encoding="utf-8")
            self.keep_row({"code": h, "key": k, "task": c["task"], "kind": c["kind"], "before": c["ok"], "ok": c["ok"], "path": str(f), "objects": c.get("objection", ""),
                           "steps": c["used"], "same": c["used"], "ended": c["last_ended"], "calls": m["calls"], "tokens": m["tokens"], "actions": 0, "acted": False,
                           "heard": True, **label, **({"error": m["error"][:300]} if m.get("error") else {})})
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(one, [k for k in todo if (h, k) not in self.given]))

    def raw(self, src, todo: dict, slot: int, workers: int):
        """(key, record) as the runs finish. AppWorld: a process per run, each on an experiment folder of its own."""
        h = hashlib.sha256((src or "").encode()).hexdigest()[:12]
        slots: queue.Queue = queue.Queue()
        for i in range(workers):
            slots.put(100 * slot + i)

        def one(k):
            tag, task = f"i83_{h}_{hashlib.sha1(k.encode()).hexdigest()[:10]}", todo[k]["task"]
            if self.bench == "appworld":
                from baselines import episode_proc as EP
                at = slots.get()
                try:
                    with SEATS:
                        return k, EP.run({"kind": "episode", "bench": self.bench, "split": self.split, "task_id": task, "root": "", "run_tag": tag,
                                          "client": EP.client_spec(self.client), "reopen": {"path": k, "src": src}}, at)
                finally:
                    slots.put(at)
            state = self.kept.get(k) if src else None  # a run without a part is always brought back by its commands
            again = CL.Reopen(k, src, state, self.given.get((h, k), ()))
            with SEATS:
                r = dataclasses.asdict(C.adapter(self.bench).run_episode(task, again, self.client, split=self.split, run_tag=tag, **({"image": state["image"]} if state else {})))
            return k, {**r, "composer_meta": again.last.meta if again.last else {}}
        with ThreadPoolExecutor(workers) as ex:
            for f in as_completed([ex.submit(one, k) for k in todo]):
                yield f.result()

    def all(self, src, cases: dict, label: dict, slot=0, workers=WORKERS) -> list[dict]:
        h = hashlib.sha256((src or "").encode()).hexdigest()[:12]
        for turn in range(5):  # what the gateway, the machine or a dead child process spoiled is run again
            todo = {k: c for k, c in cases.items() if (h, k) not in self.have}
            if turn == 0 and src is not None:  # a run at whose end the part does nothing stays as it is stored: no need to bring it back
                quiet = [k for k, c in todo.items() if "last_ended" in c and CL.silent(src, c, C.adapter(self.bench).TOOLS)]
                for k in quiet:
                    c = todo.pop(k)
                    self.keep_row({"code": h, "key": k, "task": c["task"], "kind": c["kind"], "before": c["ok"], "ok": c["ok"], "path": k, "objects": c.get("objection", ""),
                                   "steps": c["used"], "same": c["used"], "ended": c["last_ended"], "calls": 0, "tokens": 0, "actions": 0, "silent": True, **label})
            if todo and src is not None and self.bench != "appworld" and all("last_ended" in c for c in todo.values()):
                self.hear(src, h, todo, label)
                todo = {k: c for k, c in todo.items() if (h, k) not in self.have}
            if turn == 0 and src is not None:
                for k in [k for k in todo if self.too_big(k)]:
                    c = todo.pop(k)
                    self.keep_row({"code": h, "key": k, "task": c["task"], "kind": c["kind"], "before": c["ok"], "ok": c["ok"], "path": k, "objects": TOO_BIG, "steps": c.get("used"),
                                   "same": c.get("used"), "ended": c.get("last_ended"), "calls": 0, "tokens": 0, "actions": 0, "acted": True, "lost": True, "untried": True, **label})
            if not todo:
                break
            for k, r in self.raw(src, todo, slot, workers if turn < 2 else 1):  # what the machine could not hold side by side runs alone
                if r is None:
                    continue
                c, m, err = cases[k], CL.closing(r), str(r.get("error") or "")
                if err.startswith(("LLMError", "BudgetExceeded")) or (LOST.search(err) and turn < 4):
                    continue
                info = (r.get("extra") or {}).get("eval_info") or {}
                n = {x: m.get(x, 0) for x in ("calls", "tokens", "actions")}
                idle = not err and src is not None and not n["actions"] and not self.handed(r)
                row = {"code": h, "key": k, "task": c["task"], "kind": c["kind"], "before": c["ok"], "ok": c["ok"] if idle else bool(r["success"]), "path": r["trajectory_path"],
                       "objects": objections(info), "steps": m.get("steps"), "same": m.get("same"), "ended": m.get("ended"), "acted": src is not None and bool(n["actions"] or LOST.search(err) or (not err and self.handed(r))), **n, **label}
                if LOST.search(err) and src is not None:  # its container was ended for lack of disk space, five times: nothing is known about the part here
                    row |= {"ok": c["ok"], "lost": True}
                elif err or m.get("error"):
                    row["error"] = (m.get("error") or err)[:300]
                self.keep_row(row)
        miss = [k for k in cases if (h, k) not in self.have]
        if miss:
            raise RuntimeError(f"{len(miss)} of {len(cases)} runs could not be made")
        return [self.have[h, k] for k in cases]

    def too_big(self, k) -> bool:
        """The machine could not hold this run for most earlier parts, whatever they did (its grading needs gigabytes of disk). Every further try fills
        the disk, ends the runs beside it and then counts as unchanged all the same."""
        old = [r for (_, x), r in list(self.have.items()) if x == k and not r.get("untried")]
        lost = sum("lost" in r for r in old)
        return lost >= 3 and lost > sum("lost" not in r and not r.get("heard") and not r.get("silent") and r["code"] != EMPTY for r in old)

    def keep_row(self, row):
        with _lock:
            self.have[row["code"], row["key"]] = row
            with open(self.out, "a") as f:
                f.write(json.dumps(row) + "\n")

    @staticmethod
    def handed(r):
        return any(e.get("by") == "closing_part" for e in json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))["events"])


LOST = re.compile("the disk was full while the run was graded|the container was gone before the grading ended|No such container|RWLayer|docker run failed|docker pull failed|no space left", re.I)


TOO_BIG = "(this machine cannot hold this run with a part: counted as unchanged)"
EMPTY = hashlib.sha256(b"").hexdigest()[:12]  # the rows of runs brought back without a part


def image_there(tag) -> bool:
    return subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0


def by_agent(t) -> bool:
    """The agent ended the run (it handed in, or stopped calling tools), not a limit of steps or time."""
    how = (t.get("outcome") or {}).get("stopped")
    own_call = any(e["type"] == "task" and e.get("finish_tool") for e in t["events"])  # then "done" is a time limit
    return how in ("finish", "no_progress") or (how == "done" and not own_call)


def cases_of(rows):
    """{path: case} of stored runs; `used`: executed tool calls."""
    out = {}
    for host, r in rows:
        t = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))
        ev = t["events"]
        head = next((e for e in ev if e["type"] == "task"), {})
        left = max(0, int(head.get("max_steps") or 0) - sum(e["type"] == "step" and e["tool"] != (head.get("finish_tool") or None) for e in ev))
        out[r["trajectory_path"]] = {"left": left,
            "task": r["task_id"], "path": r["trajectory_path"], "host": host, "ok": bool(r["success"]), "kind": "kept" if r["success"] else "failed",
            "task_text": next((str(e.get("instruction") or "") for e in ev if e["type"] == "task"), ""), "used": sum(e["type"] == "step" for e in ev),
            "ended": by_agent(t), "objects": ""}
    return out


def spread(cases, tasks, seed, sample=SAMPLE):
    """`sample` runs of each kind, spread over the tasks."""
    out = {}
    for k, n in sample.items():
        rng, by = random.Random(f"{seed}{k}"), collections.defaultdict(list)
        for key, c in sorted(cases.items()):
            if c["kind"] == k and c["task"] in tasks:
                by[c["task"]].append(key)
        order = sorted((j, rng.random(), key) for v in by.values() for j, key in enumerate(rng.sample(v, len(v))))
        out |= {key: cases[key] for _, _, key in order[:n]}
    return out


def shares(cases):
    by = collections.defaultdict(list)
    for c in cases.values():
        by[c["task"]].append(c["kind"])
    return {k: sum(v.count(k) / len(v) for v in by.values()) / max(1, len(by)) for k in CL.KINDS}


def divide(cases):
    """70% of the tasks for the agent, 30% hidden from it; tasks with a wrong run are divided separately, so both sides have them."""
    wrong = {c["task"] for c in cases.values() if not c["ok"]}
    fit, hid = set(), set()
    for ts in (sorted(wrong), sorted({c["task"] for c in cases.values()} - wrong)):
        random.Random(SEED).shuffle(ts)
        n = round(0.7 * len(ts))
        fit |= set(ts[:n])
        hid |= set(ts[n:])
    return {"fit": fit, "select": hid}


class Lab:
    def __init__(self, bench):
        self.bench, self.d, self.exact = bench, WS / bench, bench != "terminal_bench2"
        self.d.mkdir(parents=True, exist_ok=True)
        self.client = I.Meter(I.MODEL)
        self.split, ids = C.protocol_tasks(bench, CFG[bench])["train"]
        self.ids = sorted(ids[:I.N_TRAIN])
        P.memo_search(bench)
        only = Path(os.environ["I83_ONLY"]).read_text().split() if os.environ.get("I83_ONLY") else self.ids  # e.g. the tasks whose images are here
        self.rows = stored(bench, set(self.ids) & set(only))
        self.cases = cases_of(self.rows)
        self.base = Forks(bench, self.split, self.client, self.d / "base.jsonl")
        self.forks = Forks(bench, self.split, self.client, self.d / "trials.jsonl")

    def run_base(self):
        rows = self.base.all(None, self.cases, {"set": "base"})
        for h in ("H0", "current", ""):
            mine = [r for r in rows if self.cases[r["key"]]["host"] == h]
            good = [r for r in mine if self.good(r, self.exact)]
            print(f"  {h or 'on the way'}: {len(mine)} runs, brought back {len(good)}; observations differ in {sum(r['same'] != r['steps'] for r in mine)}, the verdict "
                  f"in {sum(r['ok'] != r['before'] for r in mine)}; wrong runs among those kept {sum(not r['before'] for r in good)}", flush=True)
        self.prepare().places()
        print("DONE base", flush=True)

    def keep(self):
        """The end states of the runs that trials and the choice start from, the slowest first, while there is disk space. A state is used only if the
        grader gives the stored verdict on a container started from it."""
        self.prepare()
        out, A = self.d / "kept.jsonl", C.adapter(self.bench)
        wall = {r["key"]: (json.loads(Path(r["path"]).read_text(encoding="utf-8")).get("eval_info") or {}).get("agent_wall_s") or 0 for r in self.base.have.values() if r["key"] in self.pool}
        known = {r["key"] for r in I.rows_of(out)}
        first = {k for s in self.sets.values() for k in s}

        def one(k):
            room = KEEP_ALL_MB - sum(r["mb"] for r in I.rows_of(out) if not r["why"])
            c, tag = self.pool[k], f"hxkept:{hashlib.sha1(k.encode()).hexdigest()[:16]}"
            h, name = CL.Keep(k, tag, min(KEEP_MB, room)), f"i83keep_{tag[7:]}"
            with SEATS:
                r = A.run_episode(c["task"], h, self.client, split=self.split, run_tag=name)
                if not h.why and (r.error or bool(r.success) != c["ok"]):
                    h.why = "another verdict"
                if not h.why:
                    ended = [bool(s["ended"]) for s in h.steps]
                    t = CL.Reopen(k, None, {"path": r.trajectory_path, "ended": ended})
                    again = A.run_episode(c["task"], t, self.client, split=self.split, run_tag=name + "b", image=tag)
                    if again.error or bool(again.success) != c["ok"]:
                        h.why = "another verdict from the kept state"
            if h.why:
                subprocess.run(["docker", "rmi", "-f", tag], capture_output=True)
            if LOST.search(str(r.error)):
                return
            with _lock, open(out, "a") as f:
                f.write(json.dumps({"key": k, "image": tag, "why": h.why, "mb": h.mb, "wall": wall.get(k), "path": r.trajectory_path, "ended": [bool(s["ended"]) for s in getattr(h, "steps", [])]}) + "\n")
        todo = sorted((k for k in self.pool if k not in known and wall.get(k, 0) >= KEEP_FROM_S), key=lambda k: (k not in first, -wall[k]))
        with ThreadPoolExecutor(int(os.environ.get("I83_SEATS", "3"))) as ex:
            list(ex.map(one, todo))
        rows = I.rows_of(out)
        left = sum(wall[k] for k in self.pool) - sum(r["wall"] for r in rows if not r["why"])
        print(f"DONE keep: {sum(not r['why'] for r in rows)} of {len(self.pool)} states kept, not kept {dict(collections.Counter(r['why'] for r in rows if r['why']))}; "
              f"bringing all runs back takes {sum(wall[k] for k in self.pool) / 3600:.1f} h, now {left / 3600:.1f} h", flush=True)

    @staticmethod
    def good(r, exact=True):
        """The same verdict and, where results do not hold times and sizes of a real machine, the same results."""
        return not r.get("error") and (r["same"] == r["steps"] or not exact) and r["ok"] == r["before"]

    def prepare(self):
        base = {r["key"]: dict(r) for r in self.base.all(None, self.cases, {"set": "base"})}
        for r in base.values():
            if not r["objects"] and not r["ok"]:
                r["objects"] = objections(json.loads(Path(r["path"]).read_text(encoding="utf-8")).get("eval_info") or {})
        self.pool = {k: {**c, "last_ended": base[k]["ended"], "objection": base[k]["objects"], "objects": "The grader objects: " + base[k]["objects"] if base[k]["objects"] else ""} for k, c in self.cases.items() if self.good(base[k], self.exact)}
        self.part = divide(self.pool)
        self.sets = {w: spread(self.pool, ts, SEED, SAMPLES.get(self.bench, SAMPLE)) for w, ts in self.part.items()}
        self.weight = {w: shares({k: c for k, c in self.pool.items() if c["task"] in ts}) for w, ts in self.part.items()}
        ad, events = C.adapter(self.bench), [json.loads(Path(k).read_text(encoding="utf-8"))["events"] for k in list(self.pool)[:150]]
        names = {e["tool"] for ev in events for e in ev if e["type"] == "step"}
        self.linter = P.B.Linter(sorted({c["task_text"] for c in self.pool.values()}), self.ids, names)
        limit = max(int(e.get("max_steps") or 0) for ev in events for e in ev if e["type"] == "task")
        fit = {k: c for k, c in self.pool.items() if c["task"] in self.part["fit"]}
        self.ctx = {"tools": G.mask("\n".join(f"  {t['function']['name']}({', '.join(t['function']['parameters'].get('properties', {}))}): {t['function']['description']}" for t in ad.TOOLS)),
                    "guidance": G.mask(ad.GUIDANCE), "losses": CL.losses(fit, limit), "max_literal": G.MAX_LITERAL, "imports": ", ".join(sorted(P.IMPORTS)),
                    "n_fit": len(self.part["fit"]), "extra": FACTS.get(self.bench, "")}
        return self

    def lint(self, src):
        P.MAX_LITERAL = G.MAX_LITERAL
        return P.lint_code(src, self.linter, [self.bench, self.bench.split("_")[0]])

    def measure(self, src, which, label, slot):
        cs = self.sets[which]
        first = random.Random(SEED).sample(list(cs), min(FIRST, len(cs)))
        rows = self.forks.all(src, {k: cs[k] for k in first}, label, slot)
        if not all(r.get("error") for r in rows):
            rows = self.forks.all(src, cs, label, slot)
        return rows, CL.estimate(rows, self.weight[which])

    def one(self, s):
        fit = {k: c for k, c in self.pool.items() if c["task"] in self.part["fit"]}

        def run(code, i):
            rows, m = self.measure(code, "fit", {"set": "fit", "s": s, "i": i}, s)
            sys.stderr.write(f"  C session {s} trial {i}: {CL.line(m)}\n")
            return rows, m

        def unfit(code):
            return CL.unfit(code, list(self.sets["fit"].values()), C.adapter(self.bench).TOOLS)
        writer = I.Designer(*DESIGNER.split(":")) if DESIGNER else self.client
        done = CL.session(writer, self.bench, self.ctx, TRIALS, run, self.sets["fit"], lambda c: CL.check(c, P.IMPORTS, self.lint), self.d / f"session{s}.json",
                          [(fit[a], fit[b]) for a, b in CL.pairs_of(fit)] if (self.bench, s) in PAIRED else (), unfit)
        if DESIGNER:
            sys.stderr.write(f"  K session {s}: its agent used {writer.used} tokens\n")
        return done

    def lab(self):
        self.prepare()
        with ThreadPoolExecutor(SESSIONS[self.bench]) as ex:
            got = list(ex.map(self.one, range(1, SESSIONS[self.bench] + 1)))
        ts, final = [{**t, "id": f"s{s}t{t['i']}"} for s, d in enumerate(got, 1) for t in d], []
        for s in range(1, SESSIONS[self.bench] + 1):
            for t in sorted((t for t in ts if t["id"].startswith(f"s{s}t")), key=lambda t: -t["stats"]["solved"])[:PER_SESSION]:
                if t["stats"]["solved"] <= t["stats"]["before"]:
                    continue
                _, t["select"] = self.measure(t["code"], "select", {"set": "select", "s": s, "i": t["i"]}, s)
                t["kept"] = t["select"]["solved"] > t["select"]["before"]
                print(f"  {t['id']}\n    fit    {CL.line(t['stats'])}\n    select {CL.line(t['select'])}\n    kept {t['kept']}", flush=True)
                final += [t] * t["kept"]
        (self.d / "lab.json").write_text(json.dumps({"final": final, "all": ts}, ensure_ascii=False, indent=1))
        print(f"DONE lab, {len(ts)} parts measured, {len(final)} go on, tokens {self.client.used}", flush=True)

    def places(self):
        """[(forks, {host: cases})] the choice is made on. AppWorld: only tasks no session saw, the hidden training tasks and the validation tasks.
        Terminal-Bench 2: every training task, because the images of its validation tasks do not fit on this machine."""
        hosts = lambda cs: {h: {k: c for k, c in cs.items() if c["host"] == h} for h in ("H0", "current")}
        if self.bench == "terminal_bench2":
            return [(self.forks, hosts(self.pool))]
        split, ids = C.protocol_tasks(self.bench, CFG[self.bench])["val"]
        cs = cases_of(stored_val(self.bench, set(ids)))
        os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
        base = Forks(self.bench, split, self.client, self.d / "base_val.jsonl").all(None, cs, {"set": "base"}, 0, 2 * WORKERS)
        good = {r["key"] for r in base if self.good(r, self.exact)}
        print(f"  validation: {len(cs)} stored runs, brought back {len(good)}", flush=True)
        return [(self.forks, hosts({k: c for k, c in self.pool.items() if c["task"] in self.part["select"]})),
                (Forks(self.bench, split, self.client, self.d / "choose_val.jsonl"), hosts({k: c for k, c in cs.items() if k in good}))]

    def choose(self):
        """Stored runs of the two host harnesses that the environment reproduces, with and without the part: the mean gain decides."""
        self.prepare()
        final, g, places = json.loads((self.d / "lab.json").read_text())["final"], {}, self.places()
        for t in final:
            for h in ("H0", "current"):
                rows = [r for f, cs in places for r in f.all(t["code"], cs[h], {"set": f"host_{h}"}, 0, 2 * WORKERS)]
                g[t["id"], h] = d = gain(rows)
                new = gain([r for r in rows if r["task"] not in self.part["fit"]])
                print(f"  {t['id']} on {h}: {d['before']:.1%} -> {d['after']:.1%} ({len(rows)} runs of {len(d['d'])} tasks); on tasks no session saw "
                      f"{new['before']:.1%} -> {new['after']:.1%}; raised {sum('error' in r for r in rows)}", flush=True)
        key = lambda t: sum(g[t["id"], h]["after"] - g[t["id"], h]["before"] for h in ("H0", "current"))
        # I-103: a part that changes nothing at the end of runs of the harness it will be added to cannot help there
        ok = [t for t in final if not DESIGNER or g[t["id"], "current"]["after"] > g[t["id"], "current"]["before"]]
        win = max(ok, key=key, default=None)
        if win is None or key(win) <= 0:
            print("DONE choose: no part beats doing nothing", flush=True)
            return
        root = CL.root_of(win["code"], self.d / "roots" / "final", current(self.bench))
        (self.d / "final.json").write_text(json.dumps({"id": win["id"], "root": str(root)}))
        print(f"DONE choose, winner {win['id']}, mean gain {key(win) / 2:+.1%}, tokens {self.client.used}", flush=True)


def gain(rows):
    by = collections.defaultdict(list)
    for r in rows:
        by[r["task"]].append((r["before"], r["ok"]))
    m = lambda j: sum(sum(x[j] for x in v) / len(v) for v in by.values()) / max(1, len(by))
    return {"before": m(0), "after": m(1), "d": {t: sum(b - a for a, b in v) / len(v) for t, v in by.items()}}


def confirm_tasks(bench) -> dict:
    """{split: ids} outside every train / validation / test set of this project."""
    used = {t for _, ids in C.protocol_tasks(bench, CFG[bench]).values() for t in ids}
    free = {s: sorted(set(C.adapter(bench).list_tasks(s)) - used) for s in ("train", "dev", "test_normal", "test_challenge")}
    n = N_CONFIRM - sum(len(free[s]) for s in ("train", "dev", "test_normal"))
    return {**free, "test_challenge": sorted(random.Random(SEED).sample(free["test_challenge"], n))}


def confirm(bench):
    """Complete runs of the main pipeline's harness, then the part at the end of these very runs."""
    client, out, d = I.Meter(I.MODEL), WS / bench / "confirm.jsonl", WS / bench
    src = CL.source(json.loads((d / "final.json").read_text())["root"])
    os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
    for split, ids in confirm_tasks(bench).items():
        for k in range(CONFIRM_ROLLS):
            for _ in range(5):
                have = {(r["split"], r["k"], r["task_id"]) for r in I.rows_of(out) if not r.get("error")}
                left = [t for t in ids if (split, k, t) not in have]
                if not left:
                    break
                with open(d / "confirm.log", "a") as log, contextlib.redirect_stdout(log):
                    G.evaluate(bench, split, left, current(bench), client, f"i83c_{split}_k{k}", out, 2 * WORKERS, {"phase": "confirm", "method": "current", "k": k})
        cs = cases_of([("current", r) for r in I.rows_of(out) if r["split"] == split and not r.get("error")])
        Forks(bench, split, client, d / "confirm_base.jsonl").all(None, cs, {"set": split}, 0, 2 * WORKERS)
        Forks(bench, split, client, d / "confirm_part.jsonl").all(src, cs, {"set": split}, 0, 2 * WORKERS)
        print(f"  confirm {split}: {len(cs)} runs", flush=True)
    print(f"DONE confirm, tokens {client.used}", flush=True)


# the complete official test rolls of the main pipeline's final harness whose run files are still theirs
ROLLS = {"appworld": [(MED / "b4v8i_appworld.jsonl", "b4v8i_appworld_test")] + [(MED / "rerun_appworld.jsonl", f"b4v21i_appworld_test_r{k}") for k in range(2, 6)],
         "terminal_bench2": [(TB2 / "rerun_terminal_bench2.jsonl", f"b4v17_terminal_bench2_test_r{k}") for k in range(2, 10)]}


def test_rows(bench) -> list[dict]:
    name, out = current(bench).name, []
    for f, tag in ROLLS[bench]:
        rs = [r for r in I.rows_of(f) if r.get("run_tag") == tag and Path(str(r.get("root"))).name in (name, bench) and not r.get("error")]
        rs = [r for r in rs if Path(r["trajectory_path"]).is_file() and A.own(r, json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8")))]
        out += rs
    want = len({r["task_id"] for r in out}) * len(ROLLS[bench])
    if len(out) != want or len({r["trajectory_path"] for r in out}) != want:
        raise RuntimeError(f"{len(out)} of {want} stored test runs")
    return out


def testbase(bench):
    os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
    rows = test_rows(bench)
    cs = cases_of([("current", r) for r in rows])
    Forks(bench, rows[0]["split"], I.Meter(I.MODEL), WS / bench / "test_base.jsonl").all(None, cs, {"set": "test"}, 0, 2 * WORKERS)
    print(f"DONE testbase, {len(cs)} runs", flush=True)


def ended(path) -> bool:
    """Had the environment ended the stored run at its last call: the agent handed in, or the time was used up?"""
    ev = json.loads(Path(path).read_text(encoding="utf-8"))["events"]
    steps, fin = CL.saved_steps(ev), next((e.get("finish_tool") for e in ev if e["type"] == "task"), None)
    return bool(steps) and (steps[-1]["tool"] == fin or str(steps[-1]["text"]).startswith("[agent time limit of "))


def test(bench):
    os.environ.pop("APPWORLD_TRAIN_CHECKS", None)
    client, d = I.Meter(I.MODEL), WS / bench
    src, rows = CL.source(json.loads((d / "final.json").read_text())["root"]), test_rows(bench)
    cs = {k: {**c, "last_ended": ended(k), "objection": ""} for k, c in cases_of([("current", r) for r in rows]).items()}
    part = Forks(bench, rows[0]["split"], client, d / "test_part.jsonl").all(src, cs, {"set": "test"}, 0, 2 * WORKERS)
    acts = {r["key"] for r in part if CL.acted(r)}  # only for these does it matter whether the environment brings the run back
    Forks(bench, rows[0]["split"], client, d / "test_base.jsonl").all(None, {k: c for k, c in cs.items() if k in acts}, {"set": "test"}, 0, 2 * WORKERS)
    print(f"  the part acts at the end of {len(acts)} of {len(cs)} runs", flush=True)
    print(f"DONE test, tokens {client.used}", flush=True)
    report(bench, "test", len(cs))


def analyse(bench):
    report(bench, "confirm", CONFIRM_ROLLS * sum(len(ids) for ids in confirm_tasks(bench).values()))


def report(bench, name, n):
    """One registered comparison: the same runs with and without the part; runs the environment does not bring back count as they were."""
    d = WS / bench
    base, part = ({r["key"]: r for r in I.rows_of(d / f"{name}_{f}.jsonl")} for f in ("base", "part"))
    if len(part) != n or not {k for k, r in part.items() if CL.acted(r) or r.get("lost")} <= set(base):
        print("not complete: no verdict")
        return
    good = {k: k not in base or Lab.good(base[k], bench != "terminal_bench2") for k in part}  # where the part did not act its run stays as stored
    g = gain([{**r, "ok": r["ok"] if good[k] else r["before"]} for k, r in part.items()])
    v, rng = [g["d"][t] for t in sorted(g["d"])], random.Random(0)
    obs = sum(v)
    p = (1 + sum(sum(x if rng.random() < .5 else -x for x in v) >= obs - 1e-9 for _ in range(20000))) / 20001
    bs = sorted(sum(rng.choices(v, k=len(v))) / len(v) for _ in range(5000))
    rs = list(part.values())
    print(f"{len(rs)} runs of {len(v)} tasks, usable {sum(good.values())}: {g['before']:.1%} -> {g['after']:.1%}, {obs / len(v):+.1%} (95% {bs[125]:+.1%} to "
          f"{bs[4874]:+.1%}), better on {sum(x > 0 for x in v)} tasks, worse on {sum(x < 0 for x in v)}, one-sided p {p:.4f}, threshold {ALPHA}: "
          f"{'pass' if p <= ALPHA else 'no'}; tool calls {sum(r['actions'] for r in rs) / len(rs):.1f}, model calls {sum(r['calls'] for r in rs) / len(rs):.1f}, raised {sum('error' in r for r in rs)}, "
          f"lost by the machine {sum('lost' in r for r in rs)}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    WS.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if cmd in ("base", "keep", "lab", "choose"):
        sys.stderr = open(WS / f"{cmd}.log", "a", buffering=1)
        lab = Lab(bench)
        {"base": lab.run_base, "keep": lab.keep, "lab": lab.lab, "choose": lab.choose}[cmd]()
    else:
        {"confirm": confirm, "analyse": analyse, "test": test, "testbase": testbase}[cmd](bench)
    print(f"  {(time.time() - t0) / 60:.0f} min", flush=True)
    os._exit(0)
