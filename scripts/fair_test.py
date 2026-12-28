"""One measurement for all methods: every arm (H0, the baselines, the harness in use, the new one) runs the same tasks in the same hours under one locked set of
settings. Stored runs of an earlier day are not compared with new ones: what the provider serves, and how busy this machine is, can change between days.

  lock(f, now)       the first call writes the shared settings to f; every later call stops the measurement when one of them differs
  Test(...).run()    rolls of all arms, two rolls at a time; a roll counts only when every arm has it
  compare(...)       paired by task, sign flips
A harness may differ in what a pipeline is allowed to write. Everything outside the harness folder is in the lock.
"""
from __future__ import annotations

import ast
import collections
import hashlib
import json
import os
import random
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from baselines import b4_bigmove as G  # noqa: E402
from baselines import common as C  # noqa: E402

SHARED = ["llm.py", "baselines/common.py", "baselines/b4_bigmove.py", "baselines/b4_beside.py", "baselines/episode_proc.py", "h0/__init__.py", "h0/compose.py",
          "h0/protocols.py", "h0/registry.py", "h0/route.py"]        # the code that runs every arm
ENV = ["LLM_REASONING_EFFORT", "LLM_TIMEOUT", "LLM_MAX_RETRIES", "LLM_CONCURRENCY", "LLM_QUOTA_WAIT_MAX", "TB2_MAX_STEPS", "TB2_LARGE_GB", "TB2_START_GB",
       "TB2_MIN_FREE_GB", "TB2_OUT_KEEP", "TB2_TRAIN_CHECKS", "APPWORLD_TRAIN_CHECKS", "AW_PROCS", "B4_END_REVIEW", "B4_GIVEUP_GATE", "B4_END_GIVEUP", "B4_METACOG"]
AGAIN = 4


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:12]


def settings(bench: str, client, ids: list[str], workers: int) -> dict:
    ad = C.adapter(bench)
    files = [C.ROOT / f for f in SHARED] + sorted((C.ROOT / "benchmarks" / bench).glob("*.py"))
    seats = Path(os.environ.get("TB2_SEATS_FILE", "/none"))
    return {"bench": bench, "model": client.model, "gateway": sha(str(client.base_url).encode()), "temperature": client.temperature, "max_tokens": client.max_tokens,
            **{k: os.environ.get(k) for k in ENV}, **{k: getattr(ad, k) for k in ("MAX_STEPS", "DEFAULT_CMD_TIMEOUT", "MAX_CMD_TIMEOUT") if hasattr(ad, k)},
            "calls_per_step": G.CALLS_PER_STEP, "workers": workers, "containers": seats.read_text().strip() if seats.is_file() else os.environ.get("TB2_SEATS"),
            "tasks": f"{len(ids)}, {sha(json.dumps(sorted(ids)).encode())}", "code": {str(f.relative_to(C.ROOT)): sha(f.read_bytes()) for f in files if f.is_file()}}


def lock(f: Path, now: dict) -> str:
    """The short name of the locked settings; an error when `now` is not what was locked."""
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(now, indent=1, ensure_ascii=False))
    was = json.loads(f.read_text())
    if was != (now := json.loads(json.dumps(now))):
        other = [k for k in sorted({*was, *now}) if was.get(k) != now.get(k)]
        raise SystemExit(f"NOT THE SAME SETTINGS, no run is made: {', '.join(other)}")
    return sha(json.dumps(was, sort_keys=True).encode())


def guarded(root, composer=None):
    """The same guards (tool budget, model-call cap) for every arm, also for one that composes its harness per task."""
    def factory():
        from h0.compose import LazyHarness
        g = G.Guarded(root)
        if composer:
            g.h = LazyHarness(root, composer=composer)
        return g
    factory.proc_spec = None if composer else {"guarded": True, "budget": None}
    return factory


def memo_arm(bench: str, runs: Path, client, scratch: Path):
    """B3 as its own test step runs it: the selected bundle, the frozen experience bank, adaptation per task (scripts/b3_eval_split.py)."""
    from baselines import b3_memo as M
    from baselines.vendor.memoharness.core.models import HarnessConfig
    ws = runs / "b3" / bench
    fin = json.loads((ws / "final.json").read_text())
    cfg = HarnessConfig(**(ast.literal_eval(fin["config"]) if isinstance(fin["config"], str) else fin["config"]))
    it = int(fin["iteration"])
    bank = M.BM25ExperienceBank.from_snapshot(ws / "bank.json")
    bank.frozen = True
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)
    shutil.copytree(ws / "bundle_live", scratch / "bundle_live")
    ctl = M.BundleController(bundle_root=scratch / "bundle_live", client=client, bench=bench, workspace=scratch)
    return M.adapt_composer(ctl, bank, (ws / "iterations" / f"it{it}" / "bundle") if it else None, cfg, bench, [], M.TEST_TIME_CASE_ADAPTATION)


def rows_of(f: Path) -> list[dict]:
    return [json.loads(l) for l in f.open(encoding="utf-8")] if f.exists() else []


def good(rows) -> dict:
    """{(arm, roll, task): right?} of the runs that came to a verdict"""
    return {(r["cand"], r["k"], r["task_id"]): bool(r["success"]) for r in rows if not r.get("error")}


class Test:
    def __init__(self, bench, split, ids, arms: dict, client, d: Path, name: str, workers: int, say=print):
        """arms = {name: (root, composer or None)}"""
        self.bench, self.split, self.ids, self.arms, self.client, self.d, self.name, self.workers, self.say = bench, split, ids, arms, client, d, name, workers, say
        self.out, self.stop = d / "test.jsonl", threading.Event()
        d.mkdir(parents=True, exist_ok=True)

    def check(self) -> str:
        own = {a: C.tree_hash(Path(root)) for a, (root, _) in self.arms.items()}
        try:
            return lock(self.d / "settings.json", {**settings(self.bench, self.client, self.ids, self.workers), "harnesses": own})
        except SystemExit:
            self.stop.set()   # no arm goes on alone
            raise

    def arm(self, a: str, k: int):
        root, composer = self.arms[a]
        for _ in range(AGAIN):
            have = {t for (b, j, t) in good(rows_of(self.out)) if (b, j) == (a, k)}
            left = [t for t in self.ids if t not in have]
            if not left:
                return
            key = self.check()
            C.evaluate(self.bench, self.split, left, root, self.client, f"{self.name}_{a}_{k}", self.out, workers=self.workers,
                       label={"phase": "fair", "cand": a, "k": k, "settings": key}, harness_factory=guarded(root, composer))
        raise RuntimeError(f"{len(left)} runs could not be made")

    def roll(self, k: int, least: int, until: float) -> bool:
        if self.stop.is_set() or (k >= least and time.time() > until and not any(r["k"] == k for r in rows_of(self.out))):
            return False       # the clock alone decides how many rolls there are; no result is looked at
        names = list(self.arms)
        names = names[k % len(names):] + names[:k % len(names)]      # every arm is first in line equally often
        with ThreadPoolExecutor(len(names)) as ex:
            list(ex.map(lambda a: self.arm(a, k), names))
        self.say(f"  roll {k + 1}: all {len(names)} arms done")
        return True

    def run(self, rolls: int, least: int, until: float, together: int = 2) -> int:
        self.check()
        with ThreadPoolExecutor(together) as ex:
            return sum(ex.map(lambda k: self.roll(k, least, until), range(rolls)))


def whole(rows, arms, ids) -> list[int]:
    """The rolls that every arm has on every task"""
    g = good(rows)
    return [k for k in sorted({k for _, k, _ in g}) if all((a, k, t) in g for a in arms for t in ids)]


def share(rows, a, ks) -> dict:
    v = collections.defaultdict(list)
    for (b, k, t), ok in good(rows).items():
        if b == a and k in ks:
            v[t].append(ok)
    return {t: sum(x) / len(x) for t, x in v.items()}


def compare(rows, a: str, b: str, ks, n: int = 20000, ks_b=None) -> dict:
    """a against b, paired by task: gain, 95% interval over tasks, one-sided p of sign flips"""
    x, y = share(rows, a, ks), share(rows, b, ks if ks_b is None else ks_b)
    ts, rng, m = sorted(x), random.Random(0), lambda v: sum(v) / len(v)
    d = [x[t] - y[t] for t in ts]
    p = (1 + sum(sum(e if rng.random() < .5 else -e for e in d) >= sum(d) - 1e-9 for _ in range(n))) / (n + 1)
    bs = sorted(m(rng.choices(d, k=len(d))) for _ in range(5000))
    return {"a": m(list(x.values())), "b": m(list(y.values())), "gain": m(d), "low": bs[125], "high": bs[4874], "p": p, "better": sum(e > 0 for e in d),
            "worse": sum(e < 0 for e in d), "tasks": len(ts)}


def text(name_a, name_b, c, alpha=None) -> str:
    return (f"{name_b} {c['b']:.1%} -> {name_a} {c['a']:.1%}: {c['gain']:+.1%} (95% {c['low']:+.1%} to {c['high']:+.1%}), better on {c['better']}, worse on {c['worse']} of "
            f"{c['tasks']} tasks, one-sided p {c['p']:.4f}" + (f", threshold {alpha}: {'pass' if c['p'] <= alpha else 'no'}" if alpha else ""))
