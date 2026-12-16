"""Offline tests of I-43 METRIC-SEES (B4_STRUCT_FEATS): refusals counted from the run's structure, and revision
feedback for a measure of recorded events that cannot see the component. Run: python tests/test_b4_metric_sees.py"""
from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_metric_sees as MS  # noqa: E402


def _llm(step, *tools, check=None, native=True):
    calls = [{"function": {"name": t}} if native else {"name": t} for t in tools]
    e = {"type": "llm", "step": step, "tool_calls": calls, "content": ""}
    if check:
        e["check"] = check
    return e


def _step(n, tool, **args):
    return {"type": "step", "n": n, "tool": tool, "args": args, "observation": "ok"}


def _refused_once():
    """A component refused the first final answer under its own event name; the second was executed."""
    return [{"type": "task", "max_steps": 30}, _llm(0, "bash"), _step(1, "bash", cmd="ls"),
            _llm(1, "finish"), {"type": "verification_required"}, _llm(2, "bash"), _step(2, "bash", cmd="cat"),
            _llm(3, "finish"), _step(3, "finish", answer="")]


def test_a_refusal_under_any_name_is_counted():
    ev = _refused_once()
    assert sum(1 for e in ev if e.get("type") == "verifier_reject") == 0  # what the old measure saw
    assert MS.finish_requests(ev, "finish") == 2 and MS.finish_rejects(ev, "finish") == 1


def test_a_recorded_refusal_is_not_counted_twice_and_no_finish_tool_keeps_the_old_count():
    ev = [_llm(0, "finish"), {"type": "verifier_reject", "feedback": "x", "step": 0}, _llm(1, "finish"),
          _step(1, "finish", answer="a")]
    assert MS.finish_rejects(ev, "finish") == 1
    assert MS.finish_rejects(ev, None) == 1 and MS.finish_rejects(_refused_once(), None) == 0
    # the harness's own check calls are not the agent asking to finish; plain {"name": ...} tool calls count too
    ev2 = [_llm(0, "finish", check="review"), _llm(1, "finish", native=False), _step(1, "finish", answer="a")]
    assert MS.finish_requests(ev2, "finish") == 1 and MS.finish_rejects(ev2, "finish") == 0
    assert MS.call_names({"tool_calls": [{"function": {"name": "a"}}, {"name": "b"}, "junk", {}]}) == ["a", "b"]


def _live(i, err=None):
    return {"trajectory_path": f"/b{i}", "live": True, "branched": True, "error": err}


def test_blind_needs_a_recorded_measure_a_flat_reading_and_live_branches():
    flat = {"n": 12, "before": 0.0, "after": 0.0, "as_predicted": 0, "opposite": 0}
    recs = [_live(i) for i in range(3)]
    assert MS.blind(flat, recs, "finish_rejects") and MS.blind(flat, recs, "check_calls / max(1, steps)")
    assert not MS.blind(flat, recs, "answered")  # a flat measure of what the agent does is a null result
    assert not MS.blind(flat, recs, "n('finish_rejects_tool')")  # a word boundary, not a substring
    assert not MS.blind({**flat, "as_predicted": 1}, recs, "finish_rejects")  # it moved
    assert not MS.blind({**flat, "n": 2}, recs, "finish_rejects")  # too few pairs
    assert not MS.blind(flat, recs[:2] + [_live(1)], "finish_rejects")  # a repeat is one branch
    assert not MS.blind(flat, recs[:2] + [_live(5, err="timeout")], "finish_rejects")
    assert not MS.blind(flat, recs[:2] + [{**_live(6), "live": False}], "finish_rejects")
    assert not MS.blind({}, recs, "finish_rejects")


def test_feedback_names_how_the_recorder_sees_the_component():
    sh = {"n": 12, "before": 0.0, "after": 0.0}
    fb = MS.feedback(9, 40, sh, "finish_rejects")
    assert "9 of 40" in fb and "all 12 pairs" in fb and 'rec.note("verifier_reject"' in fb and "check=" not in fb
    fb2 = MS.feedback(9, 40, sh, "check_calls + finish_rejects")
    assert 'rec.note("verifier_reject"' in fb2 and 'check="<purpose>"' in fb2 and fb2.rstrip().endswith(".")


def test_the_flag_is_off_by_default_and_features_use_it_only_when_on():
    old = os.environ.pop("B4_STRUCT_FEATS", None)
    try:
        assert importlib.reload(MS).ON is False
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "t.json")
            p.write_text(json.dumps({"success": False, "tokens": 5, "outcome": {"stopped": "finish"},
                                     "events": _refused_once()}))
            assert M.features(str(p), "finish")["finish_rejects"] == 0
            MS.ON = True
            assert M.features(str(p), "finish")["finish_rejects"] == 1
    finally:
        if old is not None:
            os.environ["B4_STRUCT_FEATS"] = old
        importlib.reload(MS)
        M.MS = MS


if __name__ == "__main__":
    fns = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for f in fns:
        f()
        print("ok", f.__name__)
    print(f"{len(fns)} passed")
