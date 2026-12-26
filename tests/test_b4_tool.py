"""I-76: a search tool written by an agent, scored on stored queries and run inside a harness (baselines/b4_tool.py)."""
import json
import types

import pytest

from baselines import b4_bigmove as G
from baselines import b4_tool as T
from baselines import common as C
from benchmarks.common import StepResult, TaskSpec

DOCS = {"a": "x" * 500, "b": "y" * 3000 + " blue whale", "c": "short"}
CORPUS = T.Corpus(lambda q, k=5: [(d, 1.0) for d in q.split() if d in DOCS][:k], DOCS.get, lambda: iter(DOCS))
RUNS = [{"task": "1", "queries": ["a", "a b"]}, {"task": "1", "queries": ["a"]}, {"task": "2", "queries": ["c"]}]
EV, SHORT = {"1": ["b"], "2": ["c"]}, {"b": 3011, "c": 5}
IMPORTS = {"re", "math", "collections"}


def _score(src, short=SHORT):
    t = T.Tool(src, CORPUS)
    out = T.replay(t.ask, t.end, [r["queries"] for r in RUNS])
    return T.score(RUNS, out, EV, {"1": "Blue Whale", "2": "nothing here"}, short), out


def test_original_tool_is_scored_by_task():
    s, _ = _score(T.BASE)
    assert (s["met"], s["by_task"], s["answer"], s["errors"]) == (0.75, {"1": 0.5, "2": 1.0}, 0.0, 0.0)
    assert _score(T.BASE, {})[0]["by_task"]["2"] == 0  # a five-character snippet counts only when it is the whole document


def test_state_lives_for_one_run_and_prepare_runs_once(tmp_path):
    src = '''def prepare(corpus):
    return {"n": len(list(corpus.ids()))}

def search(query, state, corpus, data):
    state["k"] = state.get("k", 0) + 1
    return [{"docid": "b", "snippet": f"{state['k']} {data['n']}" + corpus.text("b")[-300:]}]
'''
    s, out = _score(src)
    assert [[o["hits"][0]["snippet"][:3] for o in r] for r in out] == [["1 3", "2 3"], ["1 3"], ["1 3"]]
    assert s["answer"] == 0.5 and s["met_in_3"] == 0.5
    f = tmp_path / "d" / "x.pkl"
    T.Tool(src, CORPUS, f)
    assert T.Tool(src.replace("len(list(corpus.ids()))", "0"), CORPUS, f).data == {"n": 3}  # the stored data is read


def test_a_tool_that_must_end_too_slow_is_given_up_early():
    n, end = [0], lambda run: None

    def ask(run, q):
        n[0] += 1
        return {"hits": [], "s": 2 * T.MEAN_S}
    with pytest.raises(T.Dead, match="per call on average"):
        T.replay(ask, end, [["q"] * 5] * 2, most=T.MEAN_S * 10)
    assert n[0] == 6  # after 5 of 10 calls the average can still end at the limit
    assert len(T.replay(lambda r, q: {"hits": [], "s": T.MEAN_S}, end, [["q"] * 5] * 2, most=T.MEAN_S * 10)) == 2


def test_only_what_the_model_can_read_counts():
    mid = 'def search(query, state, corpus, data):\n    return [{"docid": d, "snippet": x * 3300} for d, x in zip("abc", "pqr")]\n'
    s, out = _score(mid)
    ids, text = T.shown(out[0][0]["hits"])
    assert [len(h["snippet"]) for h in out[0][0]["hits"]] == [3300, 3300, 3300] and ids == {"a", "b", "c"} and "truncated" in text
    five = [{"docid": str(i), "score": 1.5, "snippet": f"{i}" * 2000} for i in range(1, 6)]  # the size of the original tool's results
    assert T.shown(five)[0] == {"1", "2", "4", "5"}  # the third is cut out of the middle
    flood = 'def search(query, state, corpus, data):\n    return [{"docid": d, "snippet": "z" * 6000} for d in "acb"]\n'
    s, out = _score(flood)
    assert [len(h["snippet"]) for h in out[0][0]["hits"]] == [6000, 4000] and s["by_task"] == {"1": 0.0, "2": 1.0}


def test_errors_show_nothing():
    s, _ = _score("def search(query, state, corpus, data):\n    return 1 / 0\n")
    assert s["errors"] == 1.0 and s["met"] == 0 and "ZeroDivision" in s["error"]


def test_check():
    ok = lambda src, **k: T.check(src, IMPORTS, **k)
    assert ok(T.BASE) == ""
    assert "syntax" in ok("def search(:")
    assert "not allowed" in ok(T.BASE + "x = ().__class__\n")
    assert "not allowed" in ok(T.BASE + "def f(c):\n    return c._s\n")
    assert "not allowed" in ok("import os\n" + T.BASE)
    assert "not allowed" in ok("def search(q, s, c, d):\n    return open('x')\n")
    assert "define" in ok("x = 1\n")
    assert ok(T.BASE, lint=lambda s: "leak") == "leak"
    assert "document" in ok(T.BASE + "X = {'48121'}\n", docids=["48121"])
    assert "800" in ok(T.BASE + f"DESCRIPTION = {'d' * 900!r}\n")
    assert T.description("DESCRIPTION = ('a '\n 'b')\n" + T.BASE) == "a b"


class _Env:
    def __init__(self):
        self.calls = []

    def step(self, tool, args):
        self.calls.append(tool)
        return StepResult("original", done=tool == "finish")


def test_harness_with_a_tool(tmp_path, monkeypatch):
    src = 'DESCRIPTION = "new words"\ndef search(query, state, corpus, data):\n    state["n"] = 1 + state.get("n", 0)\n' \
          '    return [{"docid": "a", "snippet": f"{state[\'n\']} {1 / (query != \'bad\')}"}]\n'
    root = T.root_of(src, tmp_path / "r", C.H0_ROOT)
    assert C.tree_hash(root) != C.tree_hash(C.H0_ROOT)
    assert (C.new_candidate(tmp_path / "child", root) / T.FILE).read_text() == src  # a harness built from it keeps the tool
    tool = T.Tool(src, CORPUS)
    monkeypatch.setattr(T, "live", lambda s: types.SimpleNamespace(ask=tool.ask))
    seen = []

    class H:
        last = types.SimpleNamespace(meta={})
        def run(self, task, env, llm, rec):
            seen.append(task.tools[0]["function"]["description"])
            seen.extend(env.step(t, a).observation for t, a in (("search", {"query": "x"}), ("search", {"query": "bad"}), ("search", {"query": "y"}),
                                                                ("get_document", {"docid": "a"}), ("search", {"query": "z"})))
    g, env = G.Guarded(root), _Env()
    g.h = types.SimpleNamespace(root=root, run=H().run, last=H.last)
    fn = {"type": "function", "function": {"name": "search", "description": "old", "parameters": {}}}
    task = TaskSpec(task_id="t", benchmark="b", instruction="i", initial_observation="", tools=[fn], guidance="", finish_tool="finish", max_steps=4)
    g.run(task, env, types.SimpleNamespace(), None)
    assert seen[0] == "new words" and fn["function"]["description"] == "old"
    assert json.loads(seen[1]) == [{"docid": "a", "snippet": "1 1.0"}] and seen[2] == "original" and '"3 1.0"' in seen[3]
    assert "budget" in seen[5] and env.calls == ["search", "get_document"]  # the raised call fell back; the fifth call was refused
    assert g.last.meta["limits"] == {"actions": 4, "refused": 1, "calls": 0, "tokens": 0, "tool_calls": 3, "tool_errors": 1}


def test_session_counts_only_measured_tools_and_resumes(tmp_path):
    code = T.BASE
    call = lambda i, n, **a: {"id": str(i), "function": {"name": n, "arguments": json.dumps(a)}}
    replies = [[call(1, "run_code", code="print(1)")], [call(2, "score_tool", name="a", idea="b", code="x = 1")],
               [call(3, "score_tool", name="a", idea="b", code=code)], None, [call(4, "score_tool", name="c", idea="d", code=code)], None]

    class Client:
        n = 0
        def chat(self, msgs, **k):
            r = replies[self.n]
            Client.n += 1
            return types.SimpleNamespace(content="done", tool_calls=r)
    ctx = dict.fromkeys("tools base read brief n_docs n_chars prepare_min show call_s mean_s max_literal imports code_min n_fit base_line extra".split(), "")
    stats = {"met": .5, "answer": .1, "error": ""}
    run = lambda: T.session(Client(), "b", ctx, 2, 3, lambda c: (stats, "line"), lambda c: "1", lambda c: T.check(c, IMPORTS), lambda c: "", tmp_path / "l")
    done = run()
    assert [t["name"] for t in done] == ["a", "c"] and Client.n == 6
    assert run() == done and Client.n == 6
    text = [m["content"] for m in json.loads((tmp_path / "l").read_text())["msgs"] if m["role"] == "tool"]
    assert "does not count" in text[1] and "(1 measurements left)" in text[2]


@pytest.mark.parametrize("word", ["passage", "rerank", "chunk", "already seen", "embedding", "synonym", "stem", "expansion", "window"])
def test_prompt_names_no_mechanism(word):
    assert word not in T.PROMPT.lower()


def test_gain_is_split_by_earlier_runs_and_the_parts_add_up(monkeypatch):
    monkeypatch.syspath_prepend(str(C.ROOT / "scripts"))
    import i76_run as R
    d, solved = {"a": 1.0, "b": 0.0, "c": -0.5, "d": 0.5}, {"a": 0, "b": 0, "c": 2, "d": 1}
    never, once = R.by_history(d, solved)
    assert never[1:] == (2, 0.5, 0.25) and once[1:] == (2, 0.0, 0.0)
    assert abs(never[3] + once[3] - sum(d.values()) / 4) < 1e-9


def test_no_more_tools_compute_than_there_are_slots(tmp_path, monkeypatch):
    import threading
    import time
    monkeypatch.setattr(T, "DATA", tmp_path)
    monkeypatch.setattr(T, "SLOTS", 2)
    now, most, lock = [0], [0], threading.Lock()

    def work():
        with T.slot():
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            time.sleep(.05)
            with lock:
                now[0] -= 1
    ts = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    assert most[0] == 2 and now[0] == 0
    with pytest.raises(ValueError), T.slot():
        raise ValueError
    for _ in range(3):  # a failure inside gave the slot back
        with T.slot():
            pass


def test_slots_are_shared_evenly(tmp_path, monkeypatch):
    import threading
    import time
    monkeypatch.setattr(T, "DATA", tmp_path)
    monkeypatch.setattr(T, "SLOTS", 1)
    got, end = [0] * 4, time.time() + 1.2

    def work(i):
        while time.time() < end:
            with T.slot():
                time.sleep(.004)
                got[i] += 1
    ts = [threading.Thread(target=work, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join(10) for t in ts]
    assert min(got) > .5 * max(got), got


def test_only_a_library_call_that_uses_no_processor_hangs():
    h = T.Hang(100)
    assert not any(h(0, 5.0, t) for t in range(0, 1000, 50))  # waiting for a query or a slot is no hang
    assert not any(h(1, 5.0 + 2 * i, 1000 + 50 * i) for i in range(20))  # slow, but it works
    assert [h(1, 43.0 + .01 * i, 2000 + 50 * i) for i in range(4)] == [False, False, True, True]
    assert not h(0, 43.0, 3000) and not h(1, 43.0, 4000)  # the next call gets its own time


@pytest.mark.parametrize("hangs", [2, 9])
def test_a_hanging_library_is_not_the_fault_of_the_tool(tmp_path, monkeypatch, hangs):
    f = tmp_path / "python"
    f.write_text(f"""#!/bin/bash
echo x >> {tmp_path}/starts
read job
[ $(wc -l < {tmp_path}/starts) -le {hangs} ] && exit {T.STUCK}
printf '\\0tool-lab {{"ready": 1.0}}\\n'
sleep 60
""")
    f.chmod(0o755)
    monkeypatch.setattr(T, "DATA", tmp_path)
    monkeypatch.setattr(T.sys, "executable", str(f))
    if hangs == 2:
        p = T.Proc(T.BASE)
        assert p.prepare_s == 1.0
        p.close()
    else:
        with pytest.raises(RuntimeError, match="every time") as e:
            T.Proc(T.BASE)
        assert not isinstance(e.value, T.Dead)
    assert len((tmp_path / "starts").read_text().split()) == min(hangs + 1, 5)


def test_an_index_removed_for_room_is_built_again_and_never_used_in_part(tmp_path, monkeypatch):
    built, broken = [], [False]

    def indexer(folder):
        def index(items):
            p = tmp_path / f"x{len(built)}_ix0"
            p.mkdir()
            index.made.append(p)
            built.append(p)
            if broken[0]:
                raise MemoryError("heap")
            return str(p)
        index.made, index.n = [], [1]
        return index
    monkeypatch.setattr(T, "indexer", indexer)
    src = '''def prepare(corpus):
    return corpus.index([("a", "text")])

def search(query, state, corpus, data):
    return []
'''
    f = tmp_path / "x.pkl"
    corpus = T.Corpus(CORPUS.rank, CORPUS.text, CORPUS.ids)
    assert not T.stored(None) and not T.stored(f)
    T.Tool(src, corpus, f)
    assert T.stored(f) and T.Tool(src, corpus, f).data == str(built[0]) and len(built) == 1
    built[0].rmdir()
    assert not T.stored(f)  # so the process that builds it again gets the large heap
    broken[0] = True
    with pytest.raises(MemoryError):
        T.Tool(src, corpus, f)
    assert not built[1].exists() and not f.exists()
    broken[0] = False
    assert T.Tool(src, corpus, f).data == str(built[2]) and T.stored(f)
