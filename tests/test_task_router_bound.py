import json
import random

from scripts import task_router_bound as TR


def _rec(task, root, ok, split="val", phase="bakeoff", **kw):
    return {"task_id": task, "root": f"/x/runs/T/b/roots/{root}", "success": ok, "split": split, "phase": phase,
            "error": None, **kw}


def test_cells_reads_only_full_held_out_runs():
    recs = [_rec("t1", "a", True), _rec("t1", "a", False), _rec("t1", "b", True),
            _rec("t1", "a", True, fork_of="p"),               # a fork: not a full run
            _rec("t1", "a", True, error="boom"),              # an errored run
            _rec("t1", "a", True, split="train"),             # another split
            _rec("t1", "a", True, phase="screen")]            # not a held-out phase
    h0 = [_rec("t1", "h0root", False, phase="val")]
    c = TR.cells(recs, h0, binary=True)
    assert c == {"t1": {"a": [1.0, 0.0], "b": [1.0], "h0": [0.0]}}


def test_balanced_keeps_versions_with_enough_rolls():
    c = {"t1": {"a": [1, 0, 1], "b": [0, 0], "c": [1]}, "t2": {"a": [1, 1], "b": [1, 0], "c": [0, 0]}}
    tab = TR.balanced(c, 2, share=1.0)
    assert tab["versions"] == ["a", "b"] and tab["tasks"] == ["t1", "t2"]
    assert tab["y"]["t1"]["a"] == [1, 0]


def test_f_sf_matches_tables():
    assert abs(TR.f_sf(2.348, 10, 20) - 0.05) < 0.002   # F(0.95; 10, 20) = 2.348
    assert abs(TR.f_sf(4.351, 1, 20) - 0.05) < 0.002    # F(0.95; 1, 20) = 4.351
    assert TR.f_sf(0.0, 3, 9) == 1.0


def test_pure_noise_has_no_interaction_and_no_cross_fitted_gain():
    rng = random.Random(1)
    y = {f"t{i}": {v: [float(rng.random() < 0.5) for _ in range(4)] for v in ("h0", "a", "b")} for i in range(30)}
    tab = {"tasks": sorted(y), "versions": ["a", "b", "h0"], "y": y}
    res = TR.analyze(tab, "h0", seed=0, splits=60, perms=100)
    assert res["oracle_in"] > 0.1                    # the naive ceiling looks large ...
    assert res["p_oracle_in"] > 0.05                 # ... but sits inside its null
    assert abs(res["oracle_cf"]) < 0.08              # and a choice scored on fresh rolls gains nothing
    assert res["anova"]["p_int"] > 0.01


def test_real_per_task_strengths_show_in_the_cross_fit():
    # version a solves the even tasks, b the odd ones, h0 neither: a per-task choice wins, any single one is half
    y = {f"t{i}": {"h0": [0.0] * 4, "a": [1.0 if i % 2 == 0 else 0.0] * 4, "b": [1.0 if i % 2 else 0.0] * 4}
         for i in range(20)}
    tab = {"tasks": sorted(y), "versions": ["a", "b", "h0"], "y": y}
    res = TR.analyze(tab, "h0", seed=0, splits=20, perms=50)
    assert res["oracle_cf"] == 1.0 and res["single_cf"] == 0.5
    assert res["router_over_single_cf"] == 0.5
    assert res["p_oracle_in"] < 0.05
    assert res["anova"]["sigma_int"] > 0.4


def test_tie_keeps_default():
    assert TR._pick({"a": 1.0, "h0": 1.0}, "h0", ["a", "h0"]) == "h0"
    assert TR._pick({"a": 1.0, "h0": 0.5}, "h0", ["a", "h0"]) == "a"


def test_main_on_files(tmp_path, capsys):
    rng = random.Random(3)
    recs = [_rec(f"t{i}", v, rng.random() < 0.5) for i in range(12) for v in ("a", "b") for _ in range(2)]
    h0 = [_rec(f"t{i}", "h", rng.random() < 0.5, phase="val") for i in range(12) for _ in range(2)]
    p, q, o = tmp_path / "r.jsonl", tmp_path / "h.jsonl", tmp_path / "o.json"
    p.write_text("".join(json.dumps(r) + "\n" for r in recs))
    q.write_text("".join(json.dumps(r) + "\n" for r in h0))
    res = TR.main([str(p), "--h0", str(q), "--binary", "--json", str(o)])
    got = res["by_rolls"][2]
    assert got["tasks"] == 12 and got["versions"] == 3 and got["default_version"] == "h0"
    assert json.loads(o.read_text())["held_out_tasks"] == 12
    assert "t1" not in capsys.readouterr().out    # counts only, no task ids


def test_h0_training_runs_count_for_held_out_training_tasks():
    recs = [_rec("t1", "a", True), _rec("t2", "a", False)]
    h0 = [_rec("t1", "h", False, split="train", phase="train"), _rec("t3", "h", True, split="train", phase="train"),
          _rec("t2", "h", True, phase="val")]
    assert TR.cells(recs, h0, binary=True) == {"t1": {"a": [1.0]}, "t2": {"a": [0.0], "h0": [1.0]}}
    got = TR.cells(recs, h0, binary=True, h0_any_split=True)
    assert got == {"t1": {"a": [1.0], "h0": [0.0]}, "t2": {"a": [0.0], "h0": [1.0]}}   # t3 is not held out


def test_cross_fit_selection_rolls():
    y = {f"t{i}": {"h0": [0.0, 0.0, 0.0], "a": [1.0, 1.0, 0.0]} for i in range(6)}
    tab = {"tasks": sorted(y), "versions": ["a", "h0"], "y": y}
    half = TR.cross_fit(tab, "h0", random.Random(0), splits=50)
    loo = TR.cross_fit(tab, "h0", random.Random(0), splits=50, k=2)
    assert half["select_rolls"] == 1 and loo["select_rolls"] == 2
    assert loo["oracle_cf"] > 0.3   # 2 rolls of 3 always include a solve, so a is chosen: scores 2/3 per held-out roll
