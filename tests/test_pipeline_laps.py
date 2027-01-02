"""The rules of pipeline/laps.py: where the present harness loses, which programs go on, when it is replaced."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from pipeline import laps as L  # noqa: E402

TOOL = "def search(query, state, corpus, data):\n    return []\n"


def run(t, ok, met=0, at=0):
    return {"task": t, "ok": ok, "met": met, "at": at}


def test_losses():
    x = L.losses([run("a", True, 1, 1), run("a", False, 0, 0), run("b", False, 2, 3), run("b", False, 2, 0)])
    assert x == {"right": .25, "unseen": .25, "lost": .25, "between": .25}
    assert L.place({"unseen": .3, "lost": .1}) == "search tool" and L.place({"unseen": .1, "lost": .3}) == "answer"


def t(s, i, met, answer):
    return {"id": f"s{s}t{i}", "session": s, "code": "", "stats": {"met": met, "answer": answer}}


def test_which_programs_go_on():
    base = {"met": .5, "answer": .4}
    ts = [t(1, i, .5, .4 + i / 100) for i in range(6)] + [t(2, 1, .1, .1), t(3, 1, .9, .4)]
    go = L.onward(ts, base)
    assert [x["id"] for x in go] == ["s1t5", "s1t4", "s1t3", "s3t1"]     # session 2 beats nothing
    score = {"present": base, "s1t5": {"met": .4, "answer": .4}, "s1t4": {"met": .6, "answer": .4}, "s1t3": {"met": .55, "answer": .4}, "s3t1": {"met": .8, "answer": .4}}
    assert L.finalists(go, score) == ["s3t1", "s1t4"]


def test_the_present_harness_stays_without_a_clear_gain():
    assert L.best({"present": .5, "x": .52}, "present") == "present"
    assert L.best({"present": .5, "x": .53, "y": .6}, "present") == "y" and L.best({"present": .5}, "present") == "present"


def test_a_search_tool_replaces_the_one_that_is_there():
    files = {L.T.FILE: "old", "answer_stage.py": "a"}
    assert L.swap(files, {"kind": "search", "code": "new"}) == {"answer_stage.py": "a", L.S.FILE: "new"}
    assert L.swap(files, {"kind": "ranker", "code": "new"}) == {"answer_stage.py": "a", L.T.FILE: "new"}
    assert L.swap(files, {"kind": "beside", "code": "b"}) == {**files, L.HN.FILES["beside"]: "b"}


def test_build(tmp_path):
    from pipeline.tasks import C
    r = L.build(tmp_path / "a", C.H0_ROOT, {L.T.FILE: TOOL})
    assert L.parts_of(r) == {L.T.FILE: TOOL}
    r2 = L.build(tmp_path / "b", r, {"answer_stage.py": "def answer(question, results, draft, chat, chat_many):\n    return draft\n"})
    assert set(L.parts_of(r2)) == {"answer_stage.py"}                    # nothing of the loop's old parts is left


def test_race_fixes_who_goes_on(tmp_path):
    share = {"base": .5, "x": .6, "y": .4, "z": .7}

    class Fake:
        def __call__(self, arms, ids, ks):
            return {a: [{"task": i, "ok": j < share[a] * 10, "k": k} for k in ks for j, i in enumerate(ids)] for a in arms}
    s = L.race(Fake(), {a: None for a in share}, "base", list(range(10)), tmp_path / "kept.json")
    assert set(s) == {"base", "x", "z"} and json.loads((tmp_path / "kept.json").read_text()) == ["z", "x"]


def test_the_agent_is_told_that_the_tool_is_the_present_one():
    assert "{base}" in L.LAP and "The present tool: {base_line}." in L.LAP and "The original tool" not in L.LAP
    assert L.bare("def f():\n    pass\n\nRESULTS = 5, 2000\n") == "def f():\n    pass\n"
    assert L.bare(L.X.finished(TOOL)) == TOOL
