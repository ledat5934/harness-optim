"""I-70: baselines/b4_milestone.py measures where runs stop, for training tasks only."""
import json

import pytest

from baselines import b4_milestone as M


def _run(tmp_path, name, obs, ok, task="t1"):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"events": [{"type": "step", "tool": "search", "observation": o} for o in obs]
                             + [{"type": "step", "tool": "finish", "observation": "Blue Harbor"}]}))
    return {"trajectory_path": str(p), "task_id": task, "success": ok}


def test_tally_and_labels(tmp_path):
    m = M.Milestone({"t1": "Blue Harbor", "t2": "ab"}, "finish")
    rs = [_run(tmp_path, "a", ["x", "the blue-harbor inn"], True), _run(tmp_path, "b", ["blue harbors"], False),
          _run(tmp_path, "c", ["BLUE HARBOR"], False), _run(tmp_path, "d", ["ab"], False, "t2")]
    assert [m.at(r) for r in rs] == [2, 0, 1, None]
    t = m.tally(rs)
    assert t["n"] == 3 and t["reached"] == 0.667 and t["success_if_reached"] == 0.5 and t["success_if_not"] == 0
    assert "never" in m.label(rs[1]) and "still failed" in m.label(rs[2]) and m.label(rs[3]) == ""
    assert "harbor" not in (m.text(rs) + "".join(map(m.label, rs))).lower()  # the reference is never shown


def test_only_training_ids():
    with pytest.raises(ValueError):
        M.for_training("browsecomp_plus", ["1", "9"], ["1"], "finish")
