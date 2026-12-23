"""I-76 tier 1: a search tool scored on stored queries (baselines/b4_tool.py)."""
from baselines import b4_tool as T

DOCS = {"a": "x" * 500, "b": "y" * 3000 + " blue whale", "c": "short"}
CORPUS = T.Corpus(lambda q, k=5: [(d, 1.0) for d in q.split() if d in DOCS][:k], DOCS.get, lambda: iter(DOCS))
RUNS = [{"task": "1", "queries": ["a", "a b"]}, {"task": "1", "queries": ["a"]}, {"task": "2", "queries": ["c"]}]
EV = {"1": {"b"}, "2": {"c"}}


def _score(src, **k):
    shown = list(T.serve(src, CORPUS, [r["queries"] for r in RUNS]))
    return T.score(RUNS, shown, EV, {"1": "Blue Whale", "2": "nothing here"}, **k), shown


def test_original_tool_is_scored_by_task():
    s, _ = _score(T.BASE, length=lambda d: len(DOCS[d]))
    assert (s["met"], s["by_task"], s["answer_shown"], s["errors"]) == (0.75, {"1": 0.5, "2": 1.0}, 0.0, 0.0)
    assert _score(T.BASE)[0]["by_task"]["2"] == 0  # a five-character snippet counts only when it is the whole document


def test_state_lives_for_one_run_and_prepare_runs_once():
    src = '''def prepare(corpus):
    return {"n": len(list(corpus.ids()))}

def search(query, state, corpus, data):
    state["k"] = state.get("k", 0) + 1
    return [{"docid": "b", "snippet": f"{state['k']} {data['n']}" + corpus.text("b")[-300:]}]
'''
    s, shown = _score(src)
    assert [[o["hits"][0]["snippet"][:3] for o in r] for r in shown] == [["1 3", "2 3"], ["1 3"], ["1 3"]]
    assert s["answer_shown"] == 0.5 and s["met_in_3"] == 0.5


def test_output_is_bounded_and_errors_count_as_nothing_shown():
    flood = 'def search(query, state, corpus, data):\n    return [{"docid": d, "snippet": "z" * 6000} for d in "acb"]\n'
    s, shown = _score(flood)
    assert [len(h["snippet"]) for h in shown[0][0]["hits"]] == [6000, 4000] and s["by_task"] == {"1": 0.0, "2": 1.0}
    s, _ = _score("def search(query, state, corpus, data):\n    return 1 / 0\n")
    assert s["errors"] == 1.0 and s["met"] == 0


def test_check():
    assert T.check(T.BASE) == ""
    assert "syntax" in T.check("def search(:")
    assert "underscores" in T.check(T.BASE + "x = ().__class__\n")
    assert "private" in T.check(T.BASE + "def f(c):\n    return c._s\n")
    assert "define" in T.check("x = 1\n")
    assert T.check(T.BASE, lambda s: "leak") == "leak"
