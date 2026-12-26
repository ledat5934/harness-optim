"""I-89: a tool that may build rankings of its own (baselines/b4_index.py and the index part of baselines/b4_tool.py)."""
import json
import types

import pytest

from baselines import b4_index as X
from baselines import b4_tool as T

IMPORTS = {"re", "math", "collections"}
SRC = '''import re
SIZE = 7
NOTE = "a"


def pieces(t):
    return [t[i:i + SIZE] for i in range(0, len(t), SIZE)]


def prepare(corpus):
    return corpus.index((d, x) for d in corpus.ids() for x in pieces(corpus.text(d)))


def search(query, state, corpus, data):
    return [{"docid": d, "snippet": NOTE + corpus.text(d)} for d, _ in data.rank(query, 9)]
'''
CTX = {"tools": "", "base": T.BASE, "read": 1, "brief": "", "n_docs": 9, "n_chars": 1, "prepare_min": 1, "show": 1, "call_s": 1, "mean_s": 1, "max_literal": 1,
       "imports": "re", "code_min": 1, "n_fit": 1, "base_line": "", "extra": ""}


def test_modules_that_prepare_the_same_share_it():
    a = T.cache_of(SRC)
    assert T.builds(SRC) and not T.builds(T.BASE)
    assert T.cache_of(SRC.replace('NOTE = "a"', 'NOTE = "b"').replace("query, 9", "query, 5")) == a
    assert T.cache_of(SRC.replace("SIZE = 7", "SIZE = 8")) != a  # a constant that a helper of `prepare` reads
    assert T.cache_of(SRC.replace("import re\n", "import math\n")) != a
    plain = SRC.replace("corpus.index", "list")
    assert T.cache_of(plain) != T.cache_of(plain.replace('NOTE = "a"', 'NOTE = "b"'))  # other modules keep the name of their whole text


class Fake:
    """`corpus.index` without a search engine"""

    def __init__(self, items):
        self.items = list(items)

    def rank(self, q, k):
        return [(d, 1.0) for d, x in self.items if q in x][:k]


DOCS = {"a": "one whale", "b": "two" * 1500}
CORPUS = lambda: T.Corpus(None, DOCS.get, lambda: iter(DOCS))


def test_index_is_for_prepare_only_and_a_result_keeps_its_size(tmp_path, monkeypatch):
    made = []

    def indexer(folder):
        f = lambda items: Fake(items)
        f.n, f.made = [4], made
        return f
    monkeypatch.setattr(T, "indexer", indexer)
    t = T.Tool(SRC, CORPUS(), tmp_path / "x.pkl")
    assert t.made == {"n": 4, "mb": 0.0} and [h["docid"] for h in t.ask("r", "whale"[:2])["hits"]] == ["a"]
    many = SRC.replace("for d, _ in data.rank(query, 9)", 'for d in "b" * 9')
    assert [len(h["snippet"]) for h in T.Tool(many, CORPUS()).ask("r", "q")["hits"]] == [4501, 4501, 998]
    assert [len(h["snippet"]) for h in T.Tool(X.finished(many), CORPUS()).ask("r", "q")["hits"]] == [2000] * 5
    late = SRC.replace("data.rank(query, 9)", "corpus.index([]).rank(query, 9)")
    assert "`prepare` only" in T.Tool(late, CORPUS()).ask("r", "q")["error"]


def test_what_was_removed_for_room_is_built_again(tmp_path, monkeypatch):
    n = []

    def indexer(folder):
        def f(items):
            n.append(1)
            p = tmp_path / "x_ix0"
            p.mkdir(exist_ok=True)
            f.made = [p]
            return Fake(items)
        f.n, f.made = [1], []
        return f
    monkeypatch.setattr(T, "indexer", indexer)
    for want in (1, 1):
        assert T.Tool(SRC, CORPUS(), tmp_path / "x.pkl").data.items and len(n) == want
    (tmp_path / "x_ix0").rmdir()
    T.Tool(SRC, CORPUS(), tmp_path / "x.pkl")
    assert len(n) == 2


def test_oldest_indexes_go_first(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(T, "DATA", tmp_path)
    monkeypatch.setattr(T, "KEEP_MB", T.INDEX_MB + 0.0025)
    monkeypatch.setattr(T.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=1e12))
    for i in range(4):
        d = tmp_path / f"t{i}_ix0"
        d.mkdir()
        (d / "f").write_bytes(b"x" * 1000)
        os.utime(d, (i, i))
    T.make_room([tmp_path / "t0_ix0"])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["t0_ix0", "t2_ix0", "t3_ix0"]
    monkeypatch.setattr(T.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=1e6))
    with pytest.raises(OSError):
        T.make_room()


def test_the_prompt_names_the_interface_and_no_way_to_use_it():
    text = X.PROMPT.format(**X.ctx(CTX, "Reading takes 1 minute."), trials=3, codes=4)
    assert "corpus.index(items)" in text and "at most 5 documents with at most 2000 characters" in text
    assert not any(w in text.lower() for w in ("passage", "chunk", "piece", "split", "paragraph", "title", "overlap", "fusion"))
    assert X.check(SRC, IMPORTS) == "" and "RESULTS" in X.check(SRC + "RESULTS = 9, 9\n", IMPORTS)
    assert T.results(X.finished(SRC)) == (5, 2000) and T.results(SRC) is None


def test_try_out(monkeypatch, tmp_path):
    monkeypatch.setattr(T, "DATA", tmp_path)
    p = types.SimpleNamespace(prepare_s=3.0, made={"n": 20000, "mb": 6.0}, close=lambda: None, ask=lambda run, q: {"hits": []})
    monkeypatch.setattr(T, "Proc", lambda src, cache, part: p)
    assert X.try_out(SRC, 100000, "q") == ""
    p.made = {"n": 90000, "mb": 6.0}
    assert "9.0 million entries" in X.try_out(SRC, 100000, "q")
    p.made, p.prepare_s = {}, 60.0
    assert "100 minutes" in X.try_out(SRC, 100000, "q")
    p.prepare_s, p.ask = 1.0, lambda run, q: {"error": "KeyError: 1"}
    assert "KeyError" in X.try_out(SRC, 100000, "q")
    T.cache_of(SRC).write_bytes(b"")
    assert X.try_out(SRC, 100000, "q") == ""  # prepared before


def test_one_shot_takes_the_last_block():
    seen = []

    def chat(msgs, **k):
        seen.append(msgs[0]["content"])
        return types.SimpleNamespace(content="so\n```python\nA = 1\n```\nand\n```python\nB = 2\n```")
    assert X.one_shot(types.SimpleNamespace(chat=chat), "b", X.ctx(CTX, ""), "t") == "B = 2\n" and "no laboratory" in seen[0]


def test_session_with_the_prompt_of_this_laboratory(tmp_path):
    calls = [{"id": "1", "type": "function", "function": {"name": "score_tool", "arguments": json.dumps({"name": "n", "idea": "i", "code": SRC})}}]
    replies = iter([types.SimpleNamespace(content="", tool_calls=calls), types.SimpleNamespace(content="done", tool_calls=[])])
    client = types.SimpleNamespace(chat=lambda msgs, **k: next(replies))
    done = T.session(client, "b", X.ctx(CTX, ""), 1, 1, lambda c: ({"error": ""}, "line"), None, lambda c: "", None, tmp_path / "s.json", X.PROMPT)
    assert [t["code"] for t in done] == [SRC] and "corpus.index" in json.loads((tmp_path / "s.json").read_text())["msgs"][0]["content"]
