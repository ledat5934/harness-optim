"""I-68: the investigator's tools and contract check, on two tiny synthetic runs."""
import json

import pytest

from baselines import b4_comp as P
from baselines import b4_investigate as I


def _run(tmp, name, results, ok, task="t"):
    ev = [{"type": "task", "instruction": "x", "max_steps": 20}]
    for i, r in enumerate(results, 1):
        ev += [{"type": "llm", "content": f"thought {i}"},
               {"type": "step", "n": i, "tool": "look", "args": {"q": i if ok else 1}, "observation": r}]
    p = tmp / f"{name}.json"
    p.write_text(json.dumps({"events": ev}))
    return {"trajectory_path": str(p), "task_id": task, "success": ok}


@pytest.fixture
def runs(tmp_path):
    recs = [_run(tmp_path, "a", ["one", "one", "one"], False), _run(tmp_path, "b", ["one", "two", "three"], True),
            _run(tmp_path, "c", ["one"], True, task="u")]
    return I.Runs(recs, lambda p: P.step_rows(p, None))


def test_find_counts_failed_and_successful(runs):
    out = runs.call("find", {"when": "is_repeat == 1"})
    assert "failed runs: 1 of 1 (100%)" in out and "successful runs: 0 of 2 (0%)" in out


def test_grep_read_compare(runs):
    assert "successful runs: 1 of 2" in runs.call("grep", {"pattern": "thr.e", "where": "result"})
    assert "steps 3-3 of 3" in runs.call("read", {"run": "R1", "first": -1, "last": -1})
    assert "The first 1 calls are the same" in runs.call("compare", {"run_a": "R1", "run_b": "R2"})


def test_errors_are_answers(runs):
    for name, args in [("grep", {"pattern": "(", "where": "args"}), ("read", {"run": "R9", "first": 1, "last": 1}),
                       ("compare", {"run_a": "R1", "run_b": "R3"}), ("find", {"when": "__import__('os')"}), ("nope", {})]:
        assert runs.call(name, args).startswith("error"), name


def test_contract_needs_steps_where_when_holds(runs):
    c = {"when": "is_repeat == 1"}
    ok = runs.contract(c, {"must_act": [{"run": "R1", "step": 2}, {"run": "R1", "step": 3}],
                           "must_not_act": [{"run": "R2", "step": 1}]})
    assert len(ok["must_act"]) == 2 and len(ok["must_not_act"]) == 1
    assert "one" not in I.contract_block(ok).split()  # features only, no task content
    with pytest.raises(ValueError):
        runs.contract(c, {"must_act": [{"run": "R2", "step": 1}, {"run": "R2", "step": 2}]})


def test_no_task_id_reaches_the_model(runs):
    for x in runs.recs:
        assert x["task_id"] not in runs.label(x)[3:]
