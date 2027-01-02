"""I-80: judging both answers of a run again (scripts/i80_rejudge.py)."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def J(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i80_rejudge
    return i80_rejudge


def rows(J, draft, new, commit=("ONE", "ONE"), first=(False, True), n=10):
    have = {}
    for t in range(n):
        for side, v, c, f in (("draft", draft, commit[0], first[0]), ("new", new, commit[1], first[1])):
            for i in range(J.PASSES + 1):
                have["h", f"p{t}", side, i] = {"task": str(t), "v": c if i == J.PASSES else v, "first": f}
    return have


def gains(text):
    return [l.split(": ")[1].split(" ")[0] for l in text.splitlines() if l.startswith("  gain")]


def test_a_gain_that_only_comes_from_judging_again_disappears(J, capsys):
    J.report("h", rows(J, True, True))
    assert gains(capsys.readouterr().out) == ["+0.0%", "+0.0%"]


def test_an_answer_naming_several_candidates_does_not_count_in_the_strict_line(J, capsys):
    J.report("h", rows(J, False, True, ("NONE", "SEVERAL")))
    out = capsys.readouterr().out
    assert gains(out) == ["+100.0%", "+0.0%"] and "'NONE': 10" in out


def test_the_last_named_verdict_is_read(J):
    client = lambda s: SimpleNamespace(chat=lambda *a, **k: SimpleNamespace(content=s))
    assert J.commits(client("Not NONE, so ONE"), "x") == "ONE"
    assert J.commits(client(""), "x") == "?"


def test_rows_of_runs_that_are_no_longer_valid_are_left_out(J, capsys):
    J.report("h", rows(J, False, True), {f"p{t}" for t in range(4)})
    assert "h: 4 runs" in capsys.readouterr().out
