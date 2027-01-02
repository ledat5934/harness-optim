"""Steps 1 and 2: the runs of the present harness, the two parts of the tasks, and what can be learned from the runs without spending any."""
from __future__ import annotations

import collections
import contextlib
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "scripts")) if p not in sys.path]

import i104_run as N  # noqa: E402

BS, C, E, G, H, I, L, P = N.BS, N.C, N.E, N.G, N.H, N.I, N.L, N.P

SEED = 300
SOLVED = 0.75       # a solved run counts 1; one that is not counts up to a quarter for the checks it newly passes, down to minus a quarter for those it breaks
AWAY = 10           # training tasks that go to the sealed part besides the validation tasks
WAITS, PAUSE = 12, 180   # rounds and seconds between them while the gateway or the machine spoils runs
GUARDS = 3          # always solved tasks that every program is also run on
STORED = {"terminal_bench2": ROOT / "results/tb2mid/h0_terminal_bench2.jsonl"}
TESTS = {"browsecomp_plus": 3, "appworld": 5, "terminal_bench2": 8}   # rolls of the last test, as for the methods compared with
LABELS = ROOT / "results/i76/data.json"    # BrowseComp-Plus: evidence and answers of the training questions
LEFT_OUT = ROOT / "results/i108/left_out.json"   # Terminal-Bench 2: tasks that do not fit on this machine's disk


def protocol(bench) -> dict:
    return C.protocol_tasks(bench, E.CFG[bench])


def shares(rows, key="score") -> dict:
    by = collections.defaultdict(list)
    for r in rows:
        by[r["task"]].append(float(r[key]))
    return {t: sum(v) / len(v) for t, v in by.items()}


def mean(rows, key="score") -> float:
    s = shares(rows, key)
    return sum(s.values()) / max(1, len(s))


def stratified(ids, share: dict, n: int, seed) -> set:
    """`n` of `ids`, spread evenly over never / sometimes / always solved"""
    ts = sorted(random.Random(seed).sample(sorted(ids), len(ids)), key=lambda t: 0 if share[t] == 0 else 2 if share[t] == 1 else 1)
    n = min(n, len(ts))
    return {ts[int((j + .5) * len(ts) / n)] for j in range(n)}


def split(train, val, share: dict) -> dict:
    away = stratified(train, share, min(AWAY, len(train) // 3), SEED)
    return {"search": sorted(set(train) - away), "sealed": sorted(set(val) | away)}


def part_of(passed, total, passed0, total0) -> float:
    """What a run that is not right moved: 1 all checks that the untouched state fails now pass, -1 all that it passes are broken"""
    if not total:
        return 0.0
    a, a0 = passed / total, passed0 / total0 if total0 else 0.0
    if a >= a0:
        return (a - a0) / (1 - a0) if a0 < 1 else 0.0
    return (a - a0) / a0


def score_of(ok: bool, part: float) -> float:
    return 1.0 if ok else (1 - SOLVED) * max(-1.0, min(1.0, part))


class Tasks:
    """One benchmark for the pipeline: its tasks, its stored runs, how a run is described and scored."""

    def __init__(self, bench: str, ws: Path):
        self.bench, self.d, self.lock, self.seen = bench, Path(ws) / bench, threading.Lock(), {}
        self.d.mkdir(parents=True, exist_ok=True)
        pr = protocol(bench)
        self.split_of = {t: s for ph in ("train", "val") for s, ids in [pr[ph]] for t in ids}
        self.train, self.val = [sorted(t for t in pr[ph][1] if self.fits(t)) for ph in ("train", "val")]
        self.client = I.Meter(I.MODEL)
        self.labels = json.loads(LABELS.read_text()) if bench == "browsecomp_plus" else None
        self.first = self.start()
        f = self.d / "tasks.json"
        if not f.exists():
            f.write_text(json.dumps(split(self.train, self.val, shares([self.describe(r, brief=True) for r in self.h0(self.train)], "ok"))))
        d = json.loads(f.read_text())
        self.search, self.sealed = d["search"], d["sealed"]
        self.no = {t: i for i, t in enumerate(random.Random(SEED).sample(self.search, len(self.search)), 1)}

    # ------------------------------------------------ tasks
    def fits(self, t) -> bool:
        if self.bench != "terminal_bench2":
            return True
        from benchmarks.terminal_bench2 import adapter as A
        return not A.large(t) and t not in (json.loads(LEFT_OUT.read_text()) if LEFT_OUT.exists() else [])

    @staticmethod
    def images() -> set:
        return set(subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"], capture_output=True, text=True).stdout.split())

    def image(self, t) -> str:
        from benchmarks.terminal_bench2 import adapter as A
        return A.task_config(t)["environment"]["docker_image"]

    def h0(self, ids) -> list[dict]:
        """The stored runs of H0, as the runner wrote them"""
        f, ids = STORED.get(self.bench, ROOT / f"results/medium_luna6low/h0_{self.bench}.jsonl"), set(ids)
        return [r for r in I.rows_of(f) if r.get("phase") in ("train", "val") and r["task_id"] in ids and not r.get("error") and Path(r["trajectory_path"]).exists()]

    # ------------------------------------------------ scores
    @staticmethod
    def counts(r) -> tuple[int, int]:
        x = (r.get("extra") or {}).get("eval_info") or {}
        t = x.get("tests") or {}
        if t:
            p = t.get("passed", 0)
            return p, p + t.get("failed", 0) + t.get("error", 0) + t.get("errors", 0)
        size = lambda v: len(v) if isinstance(v, (list, tuple, dict)) else int(v or 0)
        return size(x.get("passes")), size(x.get("num_tests"))

    def start(self) -> dict:
        """{task: [checks passed, checks]} of the state no agent has touched"""
        if self.bench == "browsecomp_plus":
            return {}
        f = self.d / "start.json"
        old = json.loads(f.read_text()) if f.exists() else json.loads((ROOT / "results/i108/start.json").read_text()) if self.bench == "terminal_bench2" else {}
        ids = self.train

        def grade(t):
            env = self.env(t)
            try:
                env.reset()
                return self.counts({"extra": {"eval_info": env.evaluate()[1]}})
            finally:
                env.close()
        for t in [t for t in ids if t not in old]:
            old[t] = grade(t)
            f.write_text(json.dumps(old))
        if not f.exists():
            f.write_text(json.dumps(old))
        return old

    def env(self, t):
        if self.bench == "terminal_bench2":
            from benchmarks.terminal_bench2.adapter import TB2Env
            return TB2Env(t)
        from benchmarks.appworld.adapter import AppWorldEnv
        return AppWorldEnv(t, self.split_of[t])

    def describe(self, r: dict, brief=False) -> dict:
        """The row of one run. `brief`: only what the stored line itself says."""
        t, ok = r["task_id"], bool(r["success"])
        if brief:
            return {"task": t, "ok": ok}
        p = r["trajectory_path"]
        with self.lock:
            if p in self.seen:
                return self.seen[p]
        x = N.limits(r)
        d = N.row(r, collections.defaultdict(int, self.no)) | {"k": r.get("k", r.get("roll")), "tokens": r.get("tokens") or 0, "limits": x}
        d["error"] = r.get("error") or next((x[k] for k in ("beside_error", "newtool_error") if x.get(k)), "")
        d["errors"] = sum(x.get(k) or 0 for k in ("beside_errors", "newtool_errors", "tool_errors", "answer_errors"))
        d["calls"] = sum(x.get(k) or 0 for k in ("beside_calls", "newtool_calls", "tool_llm_calls", "answer_calls"))
        if self.labels and t in self.labels["evidence"]:
            from baselines import b4_seeker as S
            e = S.reading(p, self.labels["evidence"][t], self.labels["answers"][t])
            part = (bool(e["met"]) + bool(e["at"])) / 2
            d |= {k: e[k] for k in ("met", "at", "searches", "inner")}
            if not ok:
                d["objects"] = (f"a document with the evidence was listed in tool call {e['met']}" if e["met"] else "no document with the evidence was ever listed") + "; " + (
                    f"the right answer was in what the agent could read of tool call {e['at']}" if e["at"] else "the right answer was in nothing the agent could read")
        else:
            part = part_of(*self.counts(r), *(self.first.get(t) or (0, 0)))
        d |= {"part": 1.0 if ok else part, "score": score_of(ok, part)}
        with self.lock:
            self.seen[p] = d
        return d

    # ------------------------------------------------ step 2
    def classes(self, rows) -> dict:
        """The tasks of the search part by the runs of the present harness"""
        s = shares([r for r in rows if r["task"] in set(self.search)], "ok")
        out = {"never": [t for t in self.search if s[t] == 0], "always": [t for t in self.search if s[t] == 1]}
        return out | {"sometimes": [t for t in self.search if t not in out["never"] and t not in out["always"]]}

    def open_and_guards(self, rows, seed) -> tuple[list, list]:
        c = self.classes(rows)
        return sorted(c["never"] + c["sometimes"]), sorted(random.Random(f"{SEED}g{seed}").sample(c["always"], min(GUARDS, len(c["always"]))))

    def signals(self, rows) -> dict:
        """What the stored runs say about each group of components, in [0, 1]; it only decides which group is started first."""
        rows = [r for r in rows if r["task"] in set(self.search)]
        bad = [r for r in rows if not r["ok"]]
        if not bad:
            return {"A": 0.0, "B": 0.0, "C": 0.0}
        faults = lambda r: any(re.search(r"\b(error|exception|traceback|not found|failed)\b", str(e.get("observation") or "")[:400], re.I)
                               for e in json.loads(Path(r["path"]).read_text(encoding="utf-8"))["events"] if e["type"] == "step")
        lacks = (lambda r: not r["met"]) if self.labels else faults
        s, limit = shares(rows, "ok"), max(1, max(r["steps"] or 0 for r in rows))
        return {"A": sum(map(lacks, bad)) / len(bad), "B": sum(v > 0 for v in s.values()) / len(s) - sum(s.values()) / len(s),
                "C": sum((r["steps"] or 0) < limit / 2 and r["end"] not in ("max_steps", "no_progress") for r in bad) / len(bad)}

    # ------------------------------------------------ complete runs
    def runs(self, name: str, root: Path, ids, k: int, out: Path, tag: str) -> list[dict]:
        """One roll of a harness on `ids`; what is stored is not run again."""
        by = collections.defaultdict(list)
        for t in ids:
            by[self.split_of[t]].append(t)
        with contextlib.ExitStack() as st:
            for src in self.searchers(root):
                st.enter_context(alive(src))
            for again in range(WAITS):
                try:
                    with ThreadPoolExecutor(len(by)) as ex:
                        list(ex.map(lambda x: N.episodes(self.bench, x[0], x[1], root, self.client, f"{tag}_{re.sub('[^a-zA-Z0-9]+', '_', name)}_{k}", out, name, k), by.items()))
                    break
                except RuntimeError as e:   # runs spoiled by the gateway or the machine are still missing
                    if again + 1 == WAITS:
                        raise
                    say(f"  runs are missing ({type(e).__name__}); trying again in {PAUSE} s")
                    time.sleep(PAUSE)
        return self.rows(out, name)

    def references(self, raws: list[dict], root: Path) -> None:
        """AppWorld: what replays of these runs are compared with. It takes the real environment, which works only in the main thread, one run at a time."""
        from baselines import b4_diff as D
        if self.bench != "appworld":
            return
        cache, bad = P.ref_cache(self.bench, root), 0
        for r in raws:
            bad += not D.reference(self.bench, r["split"], r, root, cache)["faithful"]
            D.task_spec(self.bench, r["split"], r["task_id"], cache)
        say(f"  {len(raws)} runs can be replayed" + (f", {bad} of them not faithfully" if bad else ""))

    @staticmethod
    def searchers(root) -> list[str]:
        f = Path(root) / "search_agent.py"
        return [f.read_text(encoding="utf-8")] if f.exists() else []

    def raw(self, out: Path, name=None) -> list[dict]:
        return [r for r in H.clean(I.rows_of(out)) if name is None or r["cand"] == name]

    def rows(self, out: Path, name: str) -> list[dict]:
        return [self.describe(r) for r in self.raw(out, name)]


USERS, LOCK = collections.Counter(), threading.Lock()


@contextlib.contextmanager
def alive(src: str):
    """The process of a search program, shared by every run that uses it now and ended with the last of them"""
    from baselines import b4_seeker as S
    with LOCK:
        USERS[src] += 1
    try:
        yield S.live(src)
    finally:
        with LOCK:
            USERS[src] -= 1
            p = S._LIVE.pop(src, None) if not USERS[src] else None
        if p:
            p.close()


def say(t: str) -> None:
    """The only output meant to be read: counts and names of programs, never of tasks"""
    print(t, file=sys.__stdout__, flush=True)
