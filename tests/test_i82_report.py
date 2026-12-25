"""scripts/i82_report.py: the three groups of runs."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def Q(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i82_report
    return i82_report


def test_groups_and_the_price_of_a_wrong_answer(Q, monkeypatch, capsys):
    monkeypatch.setattr(Q.Z.A, "case", lambda r, f: {"draft": r["d"]} if r["d"] else None)
    rows = [{"method": "current", "task_id": t, "success": ok, "trajectory_path": t, "d": d}
            for t, ok, d in (("a", True, "x"), ("b", False, "cannot tell"), ("c", False, "y"), ("d", False, ""))]
    rs = Q.runs(rows, {"b": {"ok": False, "text": "a guess"}, "c": {"ok": True, "text": "z"}})
    v = Q.groups(rs, {"x": "ONE", "cannot tell": "NONE", "y": "ONE", "a guess": "ONE", "z": "NONE", "": "NONE"})
    flat = lambda m: [v[m][t][0] for t in "abcd"]
    assert flat("current") == ["right", "none", "wrong", "none"] and flat("current+answer") == ["right", "wrong", "right", "none"]
    Q.show(v, "current")
    out = capsys.readouterr().out.splitlines()
    assert out[1].startswith("current | 25.0% | 25.0% | 50.0% | 50.0%") and out[2].startswith("current+answer | 50.0% | 25.0% | 25.0% | 66.7% | +25.0%")


def test_a_text_is_asked_about_once(Q, monkeypatch, tmp_path):
    n = []
    monkeypatch.setattr(Q.J, "commits", lambda client, s: n.append(s) or "ONE")
    f = tmp_path / "c.jsonl"
    assert Q.ask(["x", "x", " "], f, None) == {"x": "ONE", " ": "NONE"} and Q.ask(["x"], f, None) == {"x": "ONE"} and n == ["x"]
    assert "x" not in json.loads(f.read_text())["v"]
