"""The mixed benchmark: the train, val and test tasks of BrowseComp-Plus, AppWorld and Terminal-Bench 2, as one task
pool. A method trained on `mixed` makes ONE harness for all three; its test is the union of the three test sets.

Infrastructure only (like every adapter): no harness, candidate or proposer reads which benchmark a task came from.
The task table (`results/mixed/runs/tasks.json`, gitignored, ids only) is built by `scripts/make_mixed_tasks.py` from
each benchmark's own protocol (`baselines.common.protocol_tasks`), so every task keeps its own split and protocol.
Task ids are unique across the three benchmarks (checked when the table is built).

The three benchmarks need three Python environments (AppWorld and BrowseComp-Plus pin conflicting packages), and an
AppWorld episode patches process-global state. So `common.evaluate` and `b4_diff.run_diff` dispatch a mixed call per
benchmark (`baselines/mixed_exec.py`): episodes of the benchmark whose interpreter is this one run here, the others in a
child process of their own interpreter. `run_episode` here only serves the local benchmark; any other path that would
run a foreign episode in this process fails loudly instead of running it in the wrong environment.
"""
from __future__ import annotations

import importlib
import json
import os
from functools import lru_cache
from pathlib import Path

BENCH = "mixed"
ROOT = Path(__file__).resolve().parents[2]
TABLE = Path(os.environ.get("MIXED_TASKS", ROOT / "results" / "mixed" / "runs" / "tasks.json"))
PHASES = ("train", "val", "test")


@lru_cache(maxsize=1)
def table() -> dict:
    return json.loads(TABLE.read_text(encoding="utf-8"))


def list_tasks(split: str) -> list[str]:
    """The ids of one phase (train / val / test), the three benchmarks interleaved."""
    return list(table()["phases"][split])


def bench_of(task_id: str) -> str:
    return table()["bench_of"][str(task_id)]


def sub_split(task_id: str, split: str) -> str:
    """The benchmark's own split name of a task in phase `split` (e.g. AppWorld val is its `dev`)."""
    return table()["subs"][bench_of(task_id)]["phases"][split]["split"]


def run_episode(task_id: str, harness, llm, split: str = "train", run_tag: str = "adhoc",
                max_steps: int | None = None):
    from baselines import mixed_exec as X
    b = bench_of(task_id)
    if not X.local(b):
        raise RuntimeError(f"mixed: a {b} episode cannot run in this interpreter; it goes through "
                           f"baselines.mixed_exec (common.evaluate / b4_diff.run_diff)")
    ad = importlib.import_module(f"benchmarks.{b}.adapter")
    return ad.run_episode(task_id, harness, llm, split=sub_split(task_id, split), run_tag=run_tag,
                          max_steps=max_steps)
