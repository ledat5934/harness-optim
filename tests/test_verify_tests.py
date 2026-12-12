import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_tests as V  # noqa: E402


def rec(t, ok, err=None):
    return {"task_id": t, "success": ok, "error": err}


def test_share_counts_errors_as_failures_only_when_asked():
    runs = [[rec("a", True), rec("b", True, err="boom")], [rec("a", False), rec("b", True)]]
    assert V.share(runs, err_fail=True) == {"a": 0.5, "b": 0.5}
    assert V.share(runs, err_fail=False) == {"a": 0.5, "b": 1.0}


def test_paired_zero_difference_gives_p_one():
    s = {"a": 0.4, "b": 0.6}
    o = V.paired(s, dict(s), draws=200)
    assert o["diff"] == 0.0 and o["p"] == 1.0 and o["better"] == o["worse"] == 0


def test_paired_all_tasks_better_is_rare_under_sign_flips():
    b4 = {str(i): 1.0 for i in range(12)}
    other = {str(i): 0.0 for i in range(12)}
    o = V.paired(b4, other, draws=4000, seed=1)
    assert o["diff"] == 100.0 and o["better"] == 12 and o["p"] < 0.01  # exact two-sided p = 2/4096


def test_paired_uses_shared_tasks_only():
    o = V.paired({"a": 1.0, "b": 0.0}, {"a": 0.0}, draws=100)
    assert o["n"] == 1 and o["diff"] == 100.0


def test_roll_rates():
    assert V.roll_rates([[rec("a", True), rec("b", False)], [rec("a", True, err="x")]]) == [50.0, 0.0]
