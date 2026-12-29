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


def test_an_appworld_fork_off_the_main_thread_runs_in_a_child_process_on_slots_of_its_thread(monkeypatch):
    """The AppWorld episode's time limit is a signal (main thread only): a fork asked for from a worker thread goes to
    a child process, and two threads never share a slot (an AppWorld experiment directory)."""
    from baselines import b4_diff as D
    monkeypatch.setattr(C, "AW_PROCS", 3)
    seen = []

    def fake_pmap(reqs, procs, base=0):
        seen.append((threading.current_thread().name, procs, base))
        return [None for _ in reqs]
    monkeypatch.setattr(P, "pmap", fake_pmap)
    monkeypatch.setattr(D, "_thread_slot", D._thread_slot)
    bases = []

    def worker():
        try:
            D.run_diff("appworld", "train", [{"trajectory_path": "/nonexistent/x.json", "task_id": "t"}],
                       "/r", "/r", None, "tag", None, "/c/cache.jsonl", workers=1)
        except Exception:
            pass  # the in-process fallback for a child that left no result needs a real run; only the routing matters
        bases.append(D._thread_slot())
    ts = [threading.Thread(target=worker) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(seen) == 2 and all(p == 1 and b >= 100 for _, p, b in seen)
    assert len({b for _, _, b in seen}) == 2 and sorted(bases) == sorted(b for _, _, b in seen)


def test_two_pmaps_at_once_never_share_a_slot(monkeypatch):
    busy, lock = set(), threading.Lock()

    def fake_run(req, slot):
        with lock:
            assert slot not in busy
            busy.add(slot)
        time.sleep(0.005)
        with lock:
            busy.discard(slot)
        return req
    monkeypatch.setattr(P, "run", fake_run)
    got = []
    ts = [threading.Thread(target=lambda j=j: got.append(P.pmap([{"i": i, "j": j} for i in range(12)], 3))) for j in range(3)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert len(got) == 3 and all([r["i"] for r in g] == list(range(12)) for g in got)


def test_off_the_main_thread_a_single_appworld_episode_goes_to_a_process_and_a_lost_one_is_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "AW_PROCS", 4)
    monkeypatch.setattr(P, "pmap", lambda reqs, procs: [None if r["task_id"] == "b" else {"success": True, "steps": 1, "tokens": 1, "cost": 0.0, "task_id": r["task_id"]} for r in reqs])
    monkeypatch.setattr(C, "adapter", lambda bench: None)
    got = {}
    for ids in (["a"], ["b"]):
        t = threading.Thread(target=lambda: got.update({ids[0]: C.evaluate("appworld", "train", ids, tmp_path, None, "t", tmp_path / "o.jsonl", workers=2)}))
        t.start(), t.join()
    assert [r["task_id"] for r in got["a"]] == ["a"] and got["b"] == []


def test_seats_limit_children_over_all_calls(tmp_path, monkeypatch):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from baselines import episode_proc as E
    f = tmp_path / "seats"
    f.write_text("2")
    monkeypatch.setenv("EPISODE_SEATS_FILE", str(f))
    now, most, lock = [0], [0], threading.Lock()

    def run(rq, slot):
        with lock:
            now[0] += 1
            most[0] = max(most[0], now[0])
        time.sleep(.02)
        with lock:
            now[0] -= 1
        return rq
    monkeypatch.setattr(E, "run", run)
    with ThreadPoolExecutor(3) as ex:
        got = list(ex.map(lambda _: E.pmap([1, 2, 3], 3), range(3)))
    assert got == [[1, 2, 3]] * 3 and most[0] == 2
