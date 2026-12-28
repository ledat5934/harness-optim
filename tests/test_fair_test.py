"""The shared measurement: one lock of settings, every arm in every roll, paired comparison."""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "scripts")]
import fair_test as F  # noqa: E402


class Client:
    model, base_url, temperature, max_tokens = "m", "http://x", 0.0, 2048


@pytest.fixture
def bench(tmp_path, monkeypatch):
    calls = []

    def evaluate(bench, split, ids, root, client, tag, out, workers, label, harness_factory):
        calls.append((label["cand"], label["k"], len(ids)))
        with F_LOCK, open(out, "a") as f:
            for i, t in enumerate(ids):
                broken = label["cand"] == "b" and label["k"] == 0 and t == "t1" and sum(c[:2] == ("b", 0) for c in calls) == 1
                f.write(json.dumps({**label, "task_id": t, "success": label["cand"] == "b", "error": "machine" if broken else None}) + "\n")
    import threading
    F_LOCK = threading.Lock()
    monkeypatch.setattr(F.C, "evaluate", evaluate)
    monkeypatch.setattr(F.C, "adapter", lambda b: type("A", (), {"MAX_STEPS": 100}))
    for a in "ab":
        (tmp_path / a / "variants").mkdir(parents=True)
        (tmp_path / a / "variants" / "x.py").write_text(a)
    arms = {a: (tmp_path / a, None) for a in "ab"}
    return F.Test("browsecomp_plus", "s", ["t1", "t2", "t3"], arms, Client(), tmp_path / "ws", "n", 2, say=lambda *_: None), calls


def test_every_roll_has_every_arm_and_a_broken_run_is_repeated(bench):
    t, calls = bench
    assert t.run(8, 3, time.time() - 1) == 3               # the time is over: only the least number of rolls
    rows = F.rows_of(t.out)
    assert F.whole(rows, "ab", t.ids) == [0, 1, 2]
    assert ("b", 0, 1) in calls and len(F.good(rows)) == 18
    assert len({r["settings"] for r in rows}) == 1
    n = len(calls)
    assert t.run(8, 3, time.time() - 1) == 3 and len(calls) == n   # a restart makes nothing again
    c = F.compare(rows, "b", "a", [0, 1, 2])
    assert c["gain"] == 1 and c["better"] == 3 and c["p"] < 0.2


def test_changed_settings_stop_the_measurement(bench, monkeypatch):
    t, calls = bench
    t.run(1, 1, 0)
    monkeypatch.setenv("LLM_TIMEOUT", "1")
    with pytest.raises(SystemExit, match="LLM_TIMEOUT"):
        t.run(2, 2, 0)
    assert all(k == 0 for _, k, _ in calls)


def test_a_changed_harness_stops_it_too(bench, tmp_path):
    t, _ = bench
    t.run(1, 1, 0)
    (tmp_path / "a" / "variants" / "x.py").write_text("other")
    with pytest.raises(SystemExit, match="harnesses"):
        t.run(2, 2, 0)


def test_a_roll_that_one_arm_lacks_does_not_count():
    rows = [{"cand": a, "k": k, "task_id": "t", "success": True, "error": None} for a, k in (("a", 0), ("b", 0), ("a", 1))]
    assert F.whole(rows, "ab", ["t"]) == [0]
