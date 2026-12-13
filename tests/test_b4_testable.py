"""B4 I-38 TESTABLE (baselines/b4_testable.py)."""
import math

import pytest

from baselines import b4_testable as TS


def test_need_matches_the_probe_rule():
    # b4_comp: net pairs >= 3 and one-sided sign p <= 0.1 -> 4 pairs all the predicted way (p = 1/16)
    assert TS.need(3, 0.1) == 4
    assert TS.need(3, 0.05) == 5
    assert TS.need(1, 0.5) == 1
    assert TS.sign_p(4, 0) == 1 / 16


def test_bounds_binary_and_counts():
    assert TS.bounds([0.0, 1.0, 1.0]) == (0.0, 1.0)
    assert TS.bounds([0.0, 0.0]) == (0.0, 1.0)  # a never-seen binary event can still go up to 1
    lo, hi = TS.bounds([3.0, 7.0, None, 12.0])
    assert lo == 3.0 and hi == math.inf
    assert TS.bounds([2.0, 5.0], binary=True) == (0.0, 1.0)


def test_room_by_direction():
    assert TS.room(1.0, "down", 0.0, 1.0) and not TS.room(0.0, "down", 0.0, 1.0)
    assert TS.room(0.0, "up", 0.0, 1.0) and not TS.room(1.0, "up", 0.0, 1.0)
    assert TS.room(9.0, "up", 0.0, math.inf)
    assert not TS.room(None, "up", 0.0, math.inf)


def test_stage0_rejects_a_behaviour_with_no_room_where_the_precondition_holds():
    # repeated calls in 2 of 40 runs; the precondition holds in 18 of them, including both
    vals = [7.0, 1.0] + [0.0] * 38
    mask = [True, True] + [True] * 16 + [False] * 22
    with pytest.raises(ValueError) as e:
        TS.stage0("n_actions - distinct_actions", "down", vals, mask, 4)
    msg = str(e.value)
    assert "only 2 of the 18" in msg and "at least 4" in msg
    # the same metric predicted to go up has room in all 18
    out = TS.stage0("n_actions - distinct_actions", "up", vals, mask, 4)
    assert out["room"] == 18 and out["when_runs"] == 18


def test_stage0_counts_only_runs_where_the_precondition_holds():
    vals = [1.0] * 10 + [0.0] * 10  # a binary event, present in 10 runs
    mask = [False] * 8 + [True] * 12  # the precondition holds in 2 of those 10 only
    with pytest.raises(ValueError):
        TS.stage0("mode:x", "down", vals, mask, 4, binary=True)
    mask2 = [True] * 4 + [False] * 16
    assert TS.stage0("mode:x", "down", vals, mask2, 4, binary=True)["room"] == 4


def test_after_build_uses_bounds_of_every_saved_run():
    allv = [0.0, 5.0, 9.0, 12.0, 30.0]
    touched_vals = [0.0, 5.0, 9.0, 12.0, 30.0]
    touched = [True, True, False, False, False]
    chk = TS.after_build(touched_vals, touched, "down", 4, all_values=allv)
    assert chk == {"room": 1, "touched": 2, "need": 4, "ok": False}
    assert "changed 2 saved runs" in TS.verdict(chk) and "only 1 of them" in TS.verdict(chk)
    assert "2 wins / 1 losses" in TS.verdict(chk, {"W": 2, "L": 1})
    chk2 = TS.after_build(touched_vals, [True] * 5, "up", 4)
    assert chk2["ok"] and chk2["room"] == 5


def test_holds_skips_rows_that_raise():
    rows = [{"a": 0}, {"b": 1}, {"a": 3}]
    assert TS.holds(rows, lambda f: f["a"] > 2)
    assert not TS.holds(rows, lambda f: f["a"] > 5)
    assert not TS.holds([], lambda f: True)


def test_flag_off_by_default():
    assert TS.TESTABLE is False


def test_b4_comp_hooks(monkeypatch):
    from baselines import b4_comp as BC
    from baselines import b4_cluster as K

    recs = [{"trajectory_path": f"r{i}"} for i in range(10)]
    vals, binary = BC.testable_values(K.ModeMetric("x"), "down", recs, lambda p: {})
    assert binary is True and vals == [1.0] * 10  # judged on branches only: room not counted
    assert BC.testable_values(K.ModeMetric("x"), "up", recs, lambda p: {})[0] == [0.0] * 10
    code = BC.compile_metric("n_actions")
    vals, binary = BC.testable_values(code, "down", recs, lambda p: {"n_actions": int(p[1:])})
    assert binary is None and vals == [float(i) for i in range(10)]
    # stage 0 through the real precondition compiler: `step >= 2` holds in every run with two steps
    fmap = {x["trajectory_path"]: {"n_actions": 0.0 if i < 8 else 3.0} for i, x in enumerate(recs)}
    srows = lambda p: [{**{k: 0 for k in BC.STEP_FEATURES}, "step": s} for s in (1, 2)]  # noqa: E731
    with pytest.raises(ValueError):
        BC.check_testable({"behaviour": "n_actions", "direction": "down", "when": "step >= 2"}, recs, srows, fmap)
    c = {"behaviour": "n_actions", "direction": "up", "when": "step >= 2"}
    assert BC.check_testable(c, recs, srows, fmap)["room"] == 10 and c["testable"]["need"] == 4


def test_offline_sources_come_from_the_last_build_only():
    import importlib.util
    spec = importlib.util.spec_from_file_location("testable_offline", "scripts/testable_offline.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    recs = ([{"phase": "screen", "cand": "c5", "round": 1, "root": "roots/c5_a1", "fork_of": f"s{i}"} for i in range(12)]
            + [{"phase": "screen", "cand": "c5", "round": 1, "root": "roots/c5_rev_a2", "fork_of": f"s{i}"} for i in (0, 3, 7)]
            + [{"phase": "screen", "cand": "c6", "round": 1, "root": "roots/c6_a1", "fork_of": "s9"}])
    assert m.last_build_sources(recs, "c5", 1) == ["s0", "s3", "s7"]
    assert m.last_build_sources(recs, "c6", 1) == ["s9"]
    assert m.last_build_sources(recs, "c7", 1) == []
