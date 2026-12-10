"""AppWorld episodes in processes of their own (baselines/episode_proc.py): an execution setting only."""
from __future__ import annotations

import threading
import time

from baselines import common as C
from baselines import episode_proc as P


def test_pmap_never_runs_two_requests_on_one_slot_and_keeps_the_order(monkeypatch):
    busy, lock, seen = set(), threading.Lock(), []

    def fake_run(req, slot):
        with lock:
            assert slot not in busy
            busy.add(slot)
            seen.append(slot)
        time.sleep(0.01)
        with lock:
            busy.discard(slot)
        return {"i": req["i"]}
    monkeypatch.setattr(P, "run", fake_run)
    got = P.pmap([{"i": i} for i in range(9)], 3)
    assert [g["i"] for g in got] == list(range(9)) and set(seen) <= {0, 1, 2}


def test_evaluate_sends_appworld_episodes_to_processes_and_reruns_a_lost_one_here(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "AW_PROCS", 4)
    sent = []

    def fake_pmap(reqs, procs):
        sent.append((len(reqs), procs))
        return [None if r["task_id"] == "b" else {"success": True, "steps": 3, "tokens": 5, "cost": 0.0,
                                                   "trajectory_path": "p", "error": None, "task_id": r["task_id"],
                                                   "wall_s": 1.0} for r in reqs]
    monkeypatch.setattr(P, "pmap", fake_pmap)

    class Ad:
        @staticmethod
        def run_episode(tid, h, client, split, run_tag):
            from benchmarks.common import Result
            return Result(success=False, steps=1, tokens=1, cost=0.0, trajectory_path="q", task_id=tid)
    monkeypatch.setattr(C, "adapter", lambda bench: Ad)
    monkeypatch.setattr(C, "LazyHarness", lambda *a, **k: object())
    recs = C.evaluate("appworld", "train", ["a", "b", "c"], tmp_path, None, "tag", tmp_path / "o.jsonl", workers=2)
    assert sent == [(3, 2)]  # at most `workers` at once
    assert [r["task_id"] for r in recs] == ["a", "b", "c"] and [r["success"] for r in recs] == [True, False, True]
    assert recs[0]["wall_s"] == 1.0 and len((tmp_path / "o.jsonl").read_text().splitlines()) == 3


def test_client_spec_carries_no_key():
    class Cl:
        model, base_url, temperature, max_tokens, api_key = "m", "u", 0.0, 10, "secret"
    assert P.client_spec(Cl()) == {"model": "m", "base_url": "u", "temperature": 0.0, "max_tokens": 10}
