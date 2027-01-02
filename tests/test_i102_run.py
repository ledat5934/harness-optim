"""The laboratory on lost questions (I-102). No API calls, no benchmark packages."""
import json
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from baselines import b4_seeker as S

SRC = Path(__file__).resolve().parents[1].joinpath("scripts/i102_run.py").read_text()
NS = {"random": random, "json": json, "Path": Path, "S": S}
exec(SRC[SRC.index("SEED, SESSIONS"):SRC.index("def present(")], NS)
exec(SRC[SRC.index("START = "):SRC.index("class Lab(")], NS)
exec(SRC[SRC.index("def finalist"):SRC.index("# ----", SRC.index("def finalist"))], NS)
exec(SRC[SRC.index("def score"):SRC.index("def choose")], NS)
G = SimpleNamespace(**NS)


def test_a_question_is_lost_only_if_every_run_is_wrong_and_all_runs_are_there():
    assert G.strata({"a": [False, False], "b": [True, False], "c": [True, True]}, 2) == (["a"], ["b", "c"])
    with pytest.raises(AssertionError):
        G.strata({"a": [False]}, 2)


def test_laboratory_and_choice_share_no_question():
    lost, other = [f"l{i}" for i in range(80)], [f"o{i}" for i in range(170)]
    d = G.deal(lost, other)
    assert [len(d[k]) for k in ("fit_lost", "pick_lost", "fit_other", "pick_other")] == [40, 35, 35, 50] and d["share"] == .32
    assert not set(d["fit_lost"]) & set(d["pick_lost"]) and not set(d["fit_other"]) & set(d["pick_other"])
    assert set(d["fit_lost"] + d["pick_lost"]) <= set(lost) and d == G.deal(lost, other)
    few = G.deal(lost[:45], other)
    assert (len(few["fit_lost"]), len(few["pick_lost"])) == (24, 21)


def test_the_part_that_opens_follows_the_lost_runs():
    r = lambda at, known=True: {"at": at, "known": known}
    assert G.opens([r(0), r(0), r(3)])[0] == "search"
    assert G.opens([r(0), r(2), r(3), r(0, False), r(0, False)]) == ("last step", 1 / 3)


def test_a_trial_that_gives_up_other_questions_does_not_go_on():
    t = lambda i, solved, other=None, again=None: {"i": i, "stats": {"solved": solved} | ({} if other is None else {"other": other})} | ({"again": again} if again else {})
    ts = [t(1, .1), t(2, .5, .80), t(3, .3, .95), t(4, .4, .92), t(5, .2, .97)]
    assert [x["i"] for x in G.leaders(ts, .96)] == [4, 3]
    assert "does not go on" in G.note(.80, .96) and "does not" not in G.note(.92, .96)
    base = {"lost": {"solved": .15}, "other": .96}
    ts = [t(1, .4, .9, {"solved": .30, "other": .90}), t(2, .3, .95, {"solved": .25, "other": .95}), t(3, .3, .95, {"solved": .15, "other": .97})]
    assert [x["i"] for x in G.finalist(ts, base)] == [2] and G.finalist(ts[2:], base) == []


def test_the_two_groups_count_as_often_as_they_occur():
    assert G.score(.25, .4, .96) == pytest.approx(.82)


def test_the_first_message_says_how_things_are_measured_and_the_control_gets_no_figure():
    n101 = Path(__file__).resolve().parents[1].joinpath("scripts/i101_run.py").read_text()
    ns = {"re": None, "X": SimpleNamespace(SENT_BACK=3)}
    exec(n101[n101.index("GOAL = "):n101.index("def draft")], ns)
    s = {"solved": .1, "own": .1, "answer": .3, "met": .5, "searches": 2., "inner": 3., "errors": 0., "error": "", "runs": 80, "tasks": 40}
    ctx = {"tools": "search(query)", "n_docs": 9, "n_chars": 9, "max_literal": 1500, "imports": "re", "n_fit": 40, "max_steps": 25, "last_step": "",
           "start": G.START.format(code="def search(): {}\n"), "brief": G.BRIEF.format(right=.75, n=40),
           "base_line": f"With the module above: {S.line(s)}." + G.KEEP.format(n=35, base=.96, least=.91)}
    t = S.PROMPT.format(**ctx, trials=7, codes=12, pushed="", **S.fields())
    assert "def search(): {}" in t and "fewer than 91% of them" in t and "wrong in two earlier runs" in t
    blind = ns["blind_prompt"](t)
    assert "def search(): {}" in blind and "75%" not in blind and "earlier runs" not in blind and "of runs are right" not in blind


def test_the_note_is_part_of_what_a_trial_returns():
    s = {"solved": .4, "own": .4, "answer": .5, "met": .5, "searches": 2., "inner": 3., "errors": 0., "error": "", "runs": 40, "tasks": 40, "note": G.note(.8, .96)}
    assert S.line(s).endswith("this one does not go on") and "other questions" not in S.line({k: v for k, v in s.items() if k != "note"})
