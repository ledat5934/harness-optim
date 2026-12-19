"""The finish tool is read from saved runs, not from a per-benchmark table."""
import json

import pytest

from baselines import b4_repertoire as B


def _traj(tmp_path, name, steps, stopped, task_extra=None):
    ev = [{"type": "task", "instruction": "q", "max_steps": 10, **(task_extra or {})}]
    ev += [{"type": "step", "tool": t, "args": {}, "observation": "ok"} for t in steps]
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"events": ev, "outcome": {"stopped": stopped}}))
    return {"trajectory_path": str(p)}


def test_finish_tool_inferred_from_runs_that_stopped_by_finishing(tmp_path):
    recs = [_traj(tmp_path, "a", ["bash", "bash", "submit"], "finish"),
            _traj(tmp_path, "b", ["bash", "submit"], "finish"),
            _traj(tmp_path, "c", ["bash"] * 10, "max_steps")]
    assert B.resolve_finish("anybench", recs) == "submit"
    assert B.FINISH["anybench"] == "submit"
    assert "finish 2" in B.finish_check("anybench", recs, "submit")


def test_environment_ending_tasks_have_no_finish_tool(tmp_path):
    recs = [_traj(tmp_path, "a", ["run_code", "run_code"], "done")]
    assert B.resolve_finish("envbench", recs) is None
    assert "envbench" not in B.FINISH
    B.finish_check("envbench", recs, None)  # consistent: no run stopped by finishing


def test_task_event_name_wins(tmp_path):
    recs = [_traj(tmp_path, "a", ["bash"], "max_steps", {"finish_tool": "done_tool"})]
    assert B.resolve_finish("named", recs) == "done_tool"


def test_check_refuses_features_that_contradict_the_runs(tmp_path):
    recs = [_traj(tmp_path, "a", ["bash", "submit"], "finish")]
    with pytest.raises(SystemExit):
        B.finish_check("x", recs, None)       # runs finished, but features would say "never answered"
    with pytest.raises(SystemExit):
        B.finish_check("x", recs, "other")    # the named tool never ends a finished run
