"""B1 with the right to write the search tool and its index (B1_TOOL=1): same interface as I-89, off by default. No API calls."""
import importlib
import re

import pytest

from baselines import b4_index as X
from baselines import b4_tool as T

CTX = {"tools": "", "base": T.BASE, "read": 8000, "brief": "SECRET BRIEF", "n_docs": 1000, "n_chars": 10, "call_s": 30, "mean_s": 3.0, "show": 10000,
       "max_literal": 1500, "imports": "re", "code_min": 5, "n_fit": 35, "base_line": "SECRET LINE", "extra": ""}


@pytest.fixture
def b1(monkeypatch):
    from baselines import b1_freeform as B
    monkeypatch.setenv("B1_TOOL", "1")
    B = importlib.reload(B)
    monkeypatch.setattr(B, "tool_context", lambda: X.ctx(dict(CTX), "Reading all documents once takes about 1 minutes."))
    yield B
    monkeypatch.delenv("B1_TOOL")
    importlib.reload(B)


def test_off_by_default():
    from baselines import b1_freeform as B
    B = importlib.reload(B)
    assert B.TAG == "b1" and B.tool_section() == ""


def test_same_words_as_the_laboratory_without_the_laboratory(b1):
    t = b1.tool_section()
    lab = X.PROMPT.format(**b1.tool_context(), trials=12, codes=30)
    body = X.interface(b1.tool_context())
    first, second = body.split("A Python module with")
    assert first.strip() in lab and ("A Python module with" + second).strip() in lab
    assert "corpus.index(items)" in t and "SECRET" not in t and "score_tool" not in t and "laboratory" not in t.lower()
    assert b1.TAG == "b1t"


def test_only_the_tool_file_is_allowed_in_addition(b1):
    ok = b1.ALLOWED_TOOL
    assert ok.match("search_tool.py") and ok.match("variants/memory/default.py") and ok.match("bundle.json")
    for bad in ("search_agent.py", "answer_stage.py", "h0/search_tool.py", "search_tool.py.txt", "variants/x/default.py"):
        assert not ok.match(bad)


def test_gate_refuses_then_accepts_and_fixes_the_size_once(b1, tmp_path, monkeypatch):
    monkeypatch.setattr(X, "try_out", lambda src, n, q: "")
    lived = []
    monkeypatch.setattr(T, "live", lived.append)
    f = tmp_path / T.FILE
    f.write_text("def search(query, state, corpus, data):\n    open('x')\n    return []\n")
    assert "open" in b1.tool_gate(tmp_path) and not lived
    f.write_text("def search(query, state, corpus, data):\n    return []\n")
    assert b1.tool_gate(tmp_path) == "" and b1.tool_gate(tmp_path) == ""  # a child may repeat the parent's finished file
    assert len(re.findall("RESULTS", f.read_text())) == 1 and lived[0] == lived[1] == f.read_text()
    monkeypatch.setattr(T, "live", lambda src: (_ for _ in ()).throw(T.Dead("too slow")))
    assert "too slow" in b1.tool_gate(tmp_path)


def test_draws_are_spread_evenly_over_the_questions():
    import collections
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    src = Path(__file__).resolve().parents[1].joinpath("scripts/i89_ladder.py").read_text()
    ns = {"random": __import__("random"), "PER_QUESTION": 2}
    exec(src[src.index("def assign"):src.index("def b1_roots")], ns)  # the script itself needs the benchmark's packages
    ids, draws = [f"q{i}" for i in range(300)], ["o1", "o2", "o3", "o4"]
    plan = ns["assign"](ids, draws)
    got = collections.defaultdict(list)
    for k in plan:
        assert [len(plan[k][d]) for d in draws] == [75] * 4
        for d, ts in plan[k].items():
            for t in ts:
                got[t].append(d)
    assert set(got) == set(ids) and all(len(set(x)) == 2 for x in got.values())
    assert len({frozenset(x) for x in got.values()}) == 6 and plan == ns["assign"](ids, draws)
