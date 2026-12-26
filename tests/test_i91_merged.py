"""I-91: the harness of the merge step on the test questions (scripts/i91_test.py merged), with made-up runs."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def M(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i82_merge
    import i91_test
    for name in ("OLD", "WS", "MERGED"):
        monkeypatch.setattr(i91_test, name, tmp_path / name)
    monkeypatch.setattr(i82_merge, "WS", tmp_path / "U")
    (tmp_path / "OLD/b/roots").mkdir(parents=True)
    (tmp_path / "U/b").mkdir(parents=True)
    (tmp_path / "OLD/b/roots/answer_stage.py").write_text("old step\n")
    ids = [str(t) for t in range(40)]
    monkeypatch.setattr(i91_test.Z, "test_ids", lambda b: ("s", ids))
    monkeypatch.setattr(i91_test.Z, "WS", tmp_path / "OLD")
    say = lambda n: {t: [int(t) < n] * i91_test.Z.ROLLS for t in ids}
    monkeypatch.setattr(i91_test, "table", lambda b: {"H0": say(8), "current+tool+answer": say(16), "current+index+answer": say(20)})
    ran = []
    monkeypatch.setattr(i91_test.Z, "runs", lambda b, arms: ran.append((i91_test.Z.WS.name, arms)))
    monkeypatch.setattr(i91_test.Z, "table", lambda b: {"merged": say(30), "merged+answer": say(30)})

    def won(i, step):
        (tmp_path / "U/b/final.json").write_text(json.dumps({"id": i, "arm_root": "/r", "root": "/r2"}))
        monkeypatch.setattr(i82_merge, "parts", lambda b: ({}, "tool", step))
    return i91_test, won, ran


def test_a_new_harness_is_frozen_and_run(M, tmp_path, capsys):
    m, won, ran = M
    won("lap2+tool+answer", "new step")
    m.merged("b")
    out = capsys.readouterr().out
    assert ran == [("MERGED", ["merged"])] and "merged+answer: 75.0%" in out and out.count(": pass") == 2 and "DONE merged" in out
    assert json.loads((tmp_path / "MERGED/b/frozen.json").read_text())["roots"] == {"merged": "/r"}
    assert (tmp_path / "MERGED/b/roots/answer_stage.py").read_text() == "new step"


def test_a_harness_with_complete_runs_is_not_run_again(M, capsys):
    m, won, ran = M
    won("current+tool+answer", "old step")
    m.merged("b")
    assert not ran and "current+index+answer: 50.0%" in capsys.readouterr().out
    won("current+tool+answer", "another step")
    m.merged("b")
    assert ran  # the same loop and tool, but another last step
