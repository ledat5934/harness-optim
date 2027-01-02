"""I-80: bookkeeping of the test measurement (scripts/i80_test.py)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def X(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i80_test
    return i80_test


def test_refused_runs_are_not_counted_and_are_run_again(X):
    row = lambda k, t, e=None, ok=True: {"method": "a", "k": k, "task_id": t, "error": e, "success": ok}
    rows = [row(0, "t", "LLMError: the gateway's accounts refused"), row(0, "u", "ValueError: x", False), row(0, "t", ok=False)]
    have = X.clean(rows)
    assert set(have) == {("a", 0, "t"), ("a", 0, "u")} and have["a", 0, "t"]["success"] is False
    assert ("a", 0, "t") not in X.clean(rows[:2])  # an error of the harness itself stays a failed run


def test_first_of_equal_scores_is_taken(X):
    assert X.best([{"i": 1, "s": 1}, {"i": 2, "s": 2}, {"i": 3, "s": 2}], lambda t: t["s"])["i"] == 2
    assert X.best([], lambda t: 0) is None


def test_comparison_pairs_the_tasks(X):
    ids = [str(i) for i in range(30)]
    a, b = {t: [True, False, True] for t in ids}, {t: [False, False, True] for t in ids}
    m, lo, hi, p, w, l = X.compare(a, b, ids, draws=2000)
    assert abs(m - 1 / 3) < 1e-9 and p < .01 and (w, l) == (30, 0) and lo <= m <= hi
    assert X.compare(a, a, ids, draws=200)[3] == 1.0


def test_no_verdict_before_every_registered_comparison_is_complete(X, monkeypatch, capsys):
    ids = [str(i) for i in range(20)]
    v = {"current": {t: [False] * 3 for t in ids}, "current+tool": {t: [True] * 3 for t in ids}, "MR": {t: [True] for t in ids}}
    monkeypatch.setattr(X, "test_ids", lambda b: ("s", ids))
    monkeypatch.setattr(X, "table", lambda b: v)
    X.analyse("b")
    out = capsys.readouterr().out
    assert "3 registered comparisons still lack runs" in out and ": open" in out and "pass" not in out and "MR: 100.0% (20 runs, NOT COMPLETE)" in out
