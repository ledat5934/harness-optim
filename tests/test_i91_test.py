"""I-91: the index winner of I-89 on the official test questions (scripts/i91_test.py)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def Y(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i80_test
    import i91_test
    for k, d in (("OLD", "i80"), ("WS", "i91"), ("WINNER", "i89")):
        monkeypatch.setattr(i91_test, k, tmp_path / d)
    monkeypatch.setattr(i80_test, "WS", tmp_path / "i80")
    return i91_test


def test_freeze_copies_the_winner_and_the_old_last_step(Y, tmp_path):
    old, won = tmp_path / "i80" / "b" / "roots", tmp_path / "i89" / "b" / "L" / "w"
    old.mkdir(parents=True), won.mkdir(parents=True), (tmp_path / "i91" / "b").mkdir(parents=True)
    (old / Y.T.FILE).write_text("OLD = 1\n"), (old / "answer_stage.py").write_text("LAST = 1\n"), (won / Y.T.FILE).write_text("NEW = 1\n")
    (old.parent / "frozen.json").write_text(json.dumps({"roots": {"current": str(Y.C.H0_ROOT)}}))
    (won.parent / "final.json").write_text(json.dumps({"root": str(won), "id": "s1t1"}))
    Y.freeze("b")
    d = json.loads((tmp_path / "i91" / "b" / "frozen.json").read_text())
    assert sorted(d["roots"]) == sorted(Y.ARMS) and all((Path(r) / Y.T.FILE).read_text() == "NEW = 1\n" for r in d["roots"].values())
    assert (tmp_path / "i91" / "b" / "roots" / "answer_stage.py").read_text() == "LAST = 1\n"


def test_a_tool_already_measured_is_not_measured_again(Y, tmp_path, capsys):
    old, won = tmp_path / "i80" / "b" / "roots", tmp_path / "i89" / "b" / "L" / "w"
    old.mkdir(parents=True), won.mkdir(parents=True)
    (old / Y.T.FILE).write_text("SAME = 1"), (won / Y.T.FILE).write_text("SAME = 1\n")
    (old.parent / "frozen.json").write_text(json.dumps({"roots": {}}))
    (won.parent / "final.json").write_text(json.dumps({"root": str(won), "id": "x"}))
    Y.freeze("b")
    assert "nothing new" in capsys.readouterr().out and not (tmp_path / "i91").exists()


def test_verdict_only_when_every_arm_is_complete(Y, monkeypatch, capsys):
    ids = [str(i) for i in range(20)]
    arm = lambda x, n=3: {t: [x] * n for t in ids}
    v = {"H0": arm(False), "current+tool+answer": arm(False), "H0+index": arm(True), "current+index": arm(True), "current+index+answer": arm(True, 2)}
    monkeypatch.setattr(Y.Z, "test_ids", lambda b: ("s", ids))
    monkeypatch.setattr(Y, "table", lambda b: v)
    Y.analyse("b")
    out = capsys.readouterr().out
    assert "no verdict yet" in out and "pass" not in out and "current+index+answer: not complete" in out and "H0+index: 100.0%" in out
    v["current+index+answer"] = arm(True)
    Y.analyse("b")
    assert capsys.readouterr().out.count(": pass") == 3
