"""scripts/val_noise.py: arms keyed by label and root, paired differences by task, control-fork flips."""
import importlib.util
import math
from pathlib import Path

spec = importlib.util.spec_from_file_location("val_noise", Path(__file__).resolve().parents[1] / "scripts" / "val_noise.py")
vn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vn)


def run(cand, root, task, ok, split="val", **kw):
    return {"cand": cand, "root": root, "task_id": task, "success": ok, "split": split, **kw}


def test_same_label_on_two_roots_is_two_arms_and_two_labels_of_one_root_too():
    rows = [run("lessons", "r1", "t1", True), run("lessons", "r2", "t1", False),
            run("x", "r3", "t1", True), run("x:fresh", "r3", "t1", False),
            run("x", "r3", "t2", True, split="train"), {**run("x", "r3", "t1", True), "error": "boom"},
            {**run("x", "r3", "t1", True), "fork_of": "p"}]
    a = vn.arms(rows, "val")
    assert sorted(a) == ["lessons [root 0]", "lessons [root 1]", "x [root 2]", "x:fresh [root 2]"]
    assert a["x [root 2]"]["t1"] == [1.0]
    r = vn.roots(rows, "val")
    assert r["r3"]["x"][:2] == [1, 1] and r["r3"]["x:fresh"][:2] == [1, 0]


def test_paired_difference_and_se_over_tasks():
    ref = {"a": 0.5, "b": 1.0, "c": 0.0}
    other = {"a": 1.0, "b": 1.0, "c": 0.5, "d": 1.0}  # d is not shared: left out
    m, se, n = vn.paired(ref, other)
    assert n == 3 and math.isclose(m, 1 / 3)
    assert math.isclose(se, math.sqrt(((1 / 6) ** 2 * 2 + (1 / 3) ** 2) / 2) / math.sqrt(3))


def test_control_flips_count_only_control_forks():
    rows = [{"fork_of": "p1", "cand": "control_n28", "src_success": True, "success": False, "terminal": True},
            {"fork_of": "p2", "run_tag": "t_control_x_k0", "src_success": False, "success": True},
            {"fork_of": "p3", "cand": "l1a", "src_success": False, "success": True},
            {"fork_of": "p4", "cand": "control", "src_success": False, "success": False, "error": "x"}]
    c = vn.flips(rows, None)
    assert c[(True, False)] == 1 and c[(False, True)] == 1 and c["terminal"] == 1
    assert sum(v for k, v in c.items() if k != "terminal") == 2


def test_main_prints_numbers(tmp_path, capsys):
    import json
    rows = [run("incumbent:fresh", "r1", t, ok) for t, ok in [("a", True), ("a", False), ("b", True), ("b", True)]]
    rows += [run("cand", "r2", t, ok) for t, ok in [("a", True), ("a", True), ("b", True), ("b", False)]]
    p = tmp_path / "x.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assert vn.main([str(p), "--min-runs", "2"]) == 0
    out = capsys.readouterr().out
    assert "1/2 tasks always or never solved" in out and "cand [root 1]" in out and "diff=+0.000" in out
