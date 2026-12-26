"""I-85: a search agent written by an agent, in a process of its own (baselines/b4_seeker.py)."""
import json
import threading
import types
from pathlib import Path

import pytest

from baselines import b4_answer as A
from baselines import b4_seeker as S
from baselines import b4_tool as T
from baselines import common as C
from benchmarks.common import Recorder, StepResult, TaskSpec
from llm import LLMError

DOCS = {"a": "x" * 500, "b": "y" * 300 + " blue whale", "c": "short"}
CORPUS = T.Corpus(lambda q, k=5: [(d, 1.0) for d in q.split() if d in DOCS][:k], DOCS.get, lambda: iter(DOCS))
IMPORTS = {"re", "math", "collections"}
HEAD = "def search(query, question, state, corpus, data, chat, chat_many):\n"


class Llm:
    def __init__(self, reply=lambda m: "ok"):
        self.reply, self.asked, self.lock = reply, [], threading.Lock()

    def chat(self, messages, **k):
        with self.lock:
            self.asked.append(messages)
        return types.SimpleNamespace(content=self.reply(messages[-1]["content"]), prompt_tokens=7, completion_tokens=3, cost=0.0, tool_calls=[], tag=k.get("tag"))


class Env:
    def step(self, tool, args):
        return StepResult(f"original {tool}")


@pytest.fixture
def make():
    procs = []

    def f(body, llm=None, head=""):
        p = S.Proc({"src": head + HEAD + body}, CORPUS)
        procs.append(p)
        task = TaskSpec(task_id="t", benchmark="browsecomp_plus", instruction="Question: who?", initial_observation="", tools=[], finish_tool="finish")
        return lambda: S.SeekEnv(Env(), "", task, llm or Llm(), Recorder("browsecomp_plus", "t", "x"), proc=lambda: p)
    yield f
    for p in procs:
        p.close()


def hits(r):
    return json.loads(r.observation)


def test_module_asks_the_model_and_reads_the_collection(make):
    llm = Llm(lambda m: m[-1].upper())
    env = make('''    state["n"] = state.get("n", 0) + 1
    one = chat("say " + question[-4:-1]).content
    two = "".join(r.content for r in chat_many(["p", [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]]))
    return [{"docid": d, "score": s, "snippet": f"{state['n']} {data} {one} {two} " + corpus.text(d)} for d, s in corpus.rank(query)]
''', llm, "def prepare(corpus):\n    return len(list(corpus.ids()))\n")
    e, other = env(), env()
    h = hits(e.step("search", {"query": "b c zz"}))
    assert [x["docid"] for x in h] == ["b", "c"] and h[1] == {"docid": "c", "score": 1.0, "snippet": "1 3 O PQ short"}
    assert hits(e.step("search", {"query": "c"}))[0]["snippet"].startswith("2 ")
    assert hits(other.step("search", {"query": "c"}))[0]["snippet"].startswith("1 ")  # the state belongs to one run
    assert e.n == {"tool_calls": 2, "tool_errors": 0, "tool_llm_calls": 6, "tool_llm_tokens": 60} and e.rec.llm_calls == 6
    note = [x for x in e.rec.events if x["type"] == "search_agent"][0]
    assert note["query"] == "b c zz" and note["calls"][0] == ["say who", "O"] and not note["error"]
    assert e.step("get_document", {"docid": "a"}).observation == "original get_document"


def test_a_failing_call_is_answered_by_the_original_tool(make):
    e = make('''    if query == "many":
        chat_many(["x"] * 99)
    if query == "bad":
        chat([{"role": "tool", "content": "x"}])
    if query == "caught":
        try:
            chat_many(["x"] * 99)
        except Exception:
            pass
    return [{"docid": "a", "snippet": chat(query).content}]
''')()
    assert e.step("search", {"query": "many"}).observation == "original search" and e.n["tool_errors"] == 1
    assert e.step("search", {"query": "bad"}).observation == "original search" and e.n["tool_llm_calls"] == 0
    assert hits(e.step("search", {"query": "caught"})) == [{"docid": "a", "snippet": "ok"}]


def test_the_limit_of_model_calls_is_per_call_of_search(make):
    e = make("    return [{'docid': 'a', 'snippet': ''.join(chat('x').content for _ in range(int(query)))}]\n")()
    assert hits(e.step("search", {"query": str(S.CALLS)}))[0]["snippet"] == "ok" * S.CALLS
    assert hits(e.step("search", {"query": str(S.CALLS)}))[0]["snippet"] == "ok" * S.CALLS
    assert e.step("search", {"query": str(S.CALLS + 1)}).observation == "original search"


def test_the_limit_of_a_run_and_documents_that_do_not_exist(make):
    env = make("""    n = 0
    try:
        while True:
            chat("x")
            n += 1
    except Exception:
        return [{"docid": query, "snippet": str(n)}]
""")
    e, other = env(), env()
    got = [int(hits(e.step("search", {"query": "a"}))[0]["snippet"]) for _ in range(S.RUN_CALLS // S.CALLS + 2)]
    assert sum(got) == S.RUN_CALLS and got[0] == S.CALLS and got[-1] == 0
    r = other.ask("nowhere")
    assert "no document" in r["error"] and other.step("search", {"query": "nowhere"}).observation == "original search"


def test_an_error_names_the_line(make):
    e = make("    x = [1]\n    return x[5]\n")()
    assert e.ask("a")["error"] == "IndexError: list index out of range (line 3, in search)"


def test_a_module_that_hangs_or_dies_costs_one_call(monkeypatch):
    src = HEAD + '''    state["n"] = state.get("n", 0) + 1
    while query == "loop":
        try:
            while True:
                pass
        except Exception:
            pass
    if query == "memory":
        try:
            x = "x" * (4 * 2 ** 30)
        except ValueError:
            pass
    return [{"docid": "a", "snippet": str(state["n"])}]
'''
    code = "import baselines.b4_seeker as S, sys\nS.CALL_S = 1\nS.main(int(sys.argv[1]))"
    popen = S.subprocess.Popen
    monkeypatch.setattr(S.subprocess, "Popen", lambda a, **k: popen([a[0], "-c", code, a[-1]], **k))
    p = S.Proc({"src": src}, CORPUS)
    task = TaskSpec(task_id="t", benchmark="b", instruction="q", initial_observation="", tools=[], finish_tool="finish")
    e, other = (S.SeekEnv(Env(), "", task, Llm(), None, proc=lambda: p) for _ in range(2))
    assert hits(e.step("search", {"query": "a"}))[0]["snippet"] == "1"
    assert "longer than 1 s" in e.ask("loop")["error"]
    assert "MemoryError" in e.ask("memory")["error"]
    assert hits(e.step("search", {"query": "a"}))[0]["snippet"] == "4"  # the run goes on with its state
    assert hits(other.step("search", {"query": "a"}))[0]["snippet"] == "1"
    p.close()
    e.close()
    assert e.step("search", {"query": "a"}).observation == "original search"


def test_a_fault_of_the_gateway_ends_the_run(make):
    def down(m):
        raise LLMError("the gateway is down")
    e = make("    try:\n        chat('x')\n    except Exception:\n        pass\n    return []\n", Llm(down))()
    with pytest.raises(LLMError):
        e.step("search", {"query": "a"})


def test_runs_side_by_side(make):
    from concurrent.futures import ThreadPoolExecutor
    env = make("    state.setdefault('q', []).append(query)\n    return [{'docid': 'a', 'snippet': chat(query).content + ' '.join(state['q'])}]\n", Llm(lambda m: f"<{m}>"))

    def run(i):
        e = env()
        out = [hits(e.step("search", {"query": f"{i}.{j}"}))[0]["snippet"] for j in range(4)]
        e.close()
        return out
    with ThreadPoolExecutor(12) as ex:
        got = list(ex.map(run, range(24)))
    assert all(g[3] == f"<{i}.3>{i}.0 {i}.1 {i}.2 {i}.3" for i, g in enumerate(got))


def test_module_that_cannot_be_prepared():
    with pytest.raises(S.Dead, match="could not be prepared.*ZeroDivision"):
        S.Proc({"src": "def prepare(corpus):\n    return 1 / 0\n" + HEAD + "    return []\n"}, CORPUS)
    with pytest.raises(S.Dead, match="more model calls"):
        S.Proc({"src": HEAD + "    return []\nX = 1\ndef prepare(corpus):\n    return corpus.nothing\n".replace("corpus.nothing", "search('q', 'q', {}, corpus, 0, 0, 0) or CHAT()")
                + "def CHAT():\n    raise ValueError('more model calls')\n"}, CORPUS)


def test_analysis_program():
    llm = Llm()
    code = "print(len(examples), corpus.text('c'), chat('x').content, len(chat_many(['y'] * 3)))\nprint(1 / 0)\n"
    t = S.analyse(code, [{"question": "q"}], llm.chat, CORPUS)
    assert t.startswith("1 short ok 3\n") and "ZeroDivisionError" in t and len(llm.asked) == 4
    assert "more model calls" in S.analyse(f"chat_many(['y'] * {S.CODE_CALLS + 1})", [], llm.chat, CORPUS)


def test_check():
    assert S.check(S.BASE, IMPORTS) == ""
    assert "must take" in S.check(T.BASE, IMPORTS)
    assert "not allowed" in S.check("import os\n" + S.BASE, IMPORTS)
    assert "not allowed" in S.check(S.BASE + "def f(c):\n    return c._ask\n", IMPORTS)


def test_the_original_module_gives_the_original_result(make):
    long = T.Corpus(lambda q, k=5: [("d", 2.5)], lambda d: "z" * 9000, lambda: iter("d"))
    p = S.Proc({"src": S.BASE}, long)
    task = TaskSpec(task_id="t", benchmark="b", instruction="q", initial_observation="", tools=[], finish_tool="finish")
    r = S.SeekEnv(Env(), "", task, Llm(), None, proc=lambda: p).step("search", {"query": "a"})
    assert r.observation == json.dumps([{"docid": "d", "score": 2.5, "snippet": "z" * 2000}], ensure_ascii=False, indent=1)
    p.close()


def test_a_harness_owns_the_part_and_hands_it_on(tmp_path, monkeypatch):
    tool = T.root_of(T.BASE, tmp_path / "tool", C.H0_ROOT)
    src = 'DESCRIPTION = "finds things"\n' + S.BASE
    root = S.root_of(src, tmp_path / "seek", tool)
    both = A.root_of("def answer(q, r, d, c, m):\n    return d\n", tmp_path / "both", root)
    assert (both / S.FILE).read_text() == src and not (both / T.FILE).exists()
    task = TaskSpec(task_id="t", benchmark="b", instruction="q", initial_observation="", finish_tool="finish",
                    tools=[{"type": "function", "function": {"name": n, "description": "old"}} for n in ("search", "finish")])
    e = S.attach(both, task, Env(), Llm(), None)
    assert isinstance(e, S.SeekEnv) and [t["function"]["description"] for t in task.tools] == ["finds things", "old"]
    assert S.attach(tool, task, Env(), Llm(), None) is None


def _stored(tmp_path, name, answer_at, right):
    ev = [{"type": "task", "instruction": "Question: where?"}]
    for i in (1, 2):
        ev += [{"type": "search_agent", "query": f"q{i}", "calls": [["my prompt", "my reply"]], "error": "" if i == 1 else "ValueError: no"},
               {"type": "step", "tool": "search", "args": {"query": f"q{i}"}, "observation": json.dumps([{"docid": f"d{i}", "snippet": "Blue Whale" if i == answer_at else "none"}])}]
    ev += [{"type": "answer_stage", "draft": "a fish", "answer": "Blue whale"}, {"type": "step", "tool": "finish", "args": {"answer": "Blue whale"}, "observation": "ok"}]
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"events": ev}))
    return {"task": name[0], "path": str(p), "ok": right, "own": False, **S.reading(p, ["d2"], "blue whale")}


def test_what_the_runs_read_and_one_shown(tmp_path):
    rows = [_stored(tmp_path, "A1", 2, True), _stored(tmp_path, "A2", 0, False), _stored(tmp_path, "B1", 1, False)]
    assert [(r["at"], r["met"], r["searches"], r["inner"], r["errors"]) for r in rows] == [(2, 2, 2, 2, 1), (0, 2, 2, 2, 1), (1, 2, 2, 2, 1)]
    s = S.measure(rows)
    assert (s["solved"], s["own"], s["answer"], s["met"], s["inner"], s["errors"]) == (0.25, 0, 0.75, 1.0, 1.0, 0.5)
    assert "25.0% of runs are right" in S.line(s) and [S.kind(r) for r in rows] == ["right", "wrong_unread", "wrong_read"]
    t = S.show(rows[0], ["d2"])
    assert "[your model call 1] my prompt" in t and "ValueError: no" in t and "[after the last step: right] Blue whale" in t and "tool call 2]" in t


def test_session_is_resumable(tmp_path):
    rows = [_stored(tmp_path, "A1", 2, True), _stored(tmp_path, "A2", 0, False)]
    ctx = {"tools": "t", "start": "", "max_steps": 25, "brief": "b", "n_docs": 3, "n_chars": 9, "max_literal": 99, "imports": "re", "n_fit": 2, "last_step": "L.", "base_line": "x"}
    call = lambda i, f, **a: {"id": f"c{i}", "type": "function", "function": {"name": f, "arguments": json.dumps(a)}}
    script = [[call(1, "run_code", code="print(1)")], [call(2, "run_trial", name="n", idea="i", code=S.BASE), call(3, "show_run", trial=1, kind="right")],
              [call(4, "run_trial", name="n", idea="i", code="x"), call(5, "show_run", trial=0, kind="wrong_read")], [call(6, "run_trial", name="m", idea="i", code=S.BASE)], []]
    ran = []

    class Client:
        n = 0

        def chat(self, msgs, **k):
            Client.n += 1
            if Client.n == 3:
                Client.n = 2
                raise KeyboardInterrupt
            return types.SimpleNamespace(content="done", tool_calls=script[min(self.step(msgs), 4)])

        def step(self, msgs):
            return sum(m["role"] == "assistant" for m in msgs)

    def go():
        return S.session(Client(), "b", ctx, 2, 1, lambda code, i: (ran.append(i), (rows, S.measure(rows)))[1], lambda i, code: rows, lambda c: "1\n",
                         lambda c: S.check(c, IMPORTS), lambda c: T.safe(c, IMPORTS), {"A": ["d2"]}, tmp_path / "s.json")
    with pytest.raises(KeyboardInterrupt):
        go()
    Client.chat = lambda self, msgs, **k: types.SimpleNamespace(content="done", tool_calls=script[min(self.step(msgs), 4)])
    got = go()
    assert [t["i"] for t in got] == [1, 2] and ran == [1, 2] and go() == got and len(ran) == 2
    said = [m["content"] for m in json.loads((tmp_path / "s.json").read_text())["msgs"] if m["role"] == "tool"]
    assert said[0] == "1\n\n(0 programs left)" and "of runs are right" in said[1] and "my prompt" in said[2]
    assert "does not count" in said[3] and said[4] == "no such run"
    p = json.loads((tmp_path / "s.json").read_text())["msgs"][0]["content"]
    assert "{" not in p.replace('{"docid"', "").replace('{"question"', "") and f"At most {S.CALLS} model calls" in p


def test_wrong_runs_are_pushed_after_a_trial_and_a_hopeless_session_ends(tmp_path):
    good, bad = _stored(tmp_path, "A1", 2, True), _stored(tmp_path, "A2", 0, False)
    ctx = {"tools": "t", "start": "", "max_steps": 25, "brief": "b", "n_docs": 3, "n_chars": 9, "max_literal": 99, "imports": "re", "n_fit": 2, "last_step": "L.", "base_line": "x"}
    call = lambda i: {"id": f"c{i}", "type": "function", "function": {"name": "run_trial", "arguments": json.dumps({"name": "n", "idea": "i", "code": S.BASE})}}
    client = types.SimpleNamespace(chat=lambda msgs, **k: types.SimpleNamespace(content="", tool_calls=[call(len(msgs))]))

    def go(name, **k):
        return S.session(client, "b", ctx, 5, 1, lambda code, i: ([good, bad], S.measure([good, bad])), lambda i, code: [{**good, "ok": False}, {**bad, "ok": True}], None,
                         lambda c: "", lambda c: "", {good["task"]: ["d2"], bad["task"]: ["d2"]}, tmp_path / name, **k)
    assert len(go("a.json", push=1, enough=lambda done: len(done) >= 3)) == 3
    m = json.loads((tmp_path / "a.json").read_text())["msgs"]
    said = [x["content"] for x in m if x["role"] == "tool"]
    assert "without asking" in m[0]["content"] and said[0].count("--- a run of this trial") == 1 and "Right now, but right in less than half" in said[0]
    assert len(go("b.json")) == 5
    m = json.loads((tmp_path / "b.json").read_text())["msgs"]
    assert "without asking" not in m[0]["content"] and "--- a run of this trial" not in str(m)


def test_the_host_of_the_sessions_follows_what_the_merge_step_measured(tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import i85_run as X
    runs = lambda p: {f"t{i}": [i < p] * 3 for i in range(20)}
    v = {"H0": runs(4), "H0+tool": runs(8), "current": runs(6), "current+tool": runs(8)}
    v |= {a + "+answer": x for a, x in v.items()}
    assert X.gains(v) == pytest.approx({"H0": .2, "current": .1})
    runs_of = lambda *xs: [{"stats": {"solved": x}} for x in xs]
    assert X.futile(runs_of(.1, .2, .37, .1), .586) and not X.futile(runs_of(.1, .2, .37), .586) and not X.futile(runs_of(.1, .1, .1, .1), .243)
    v["MR"] = runs(9)
    monkeypatch.setattr(X, "WS", tmp_path)
    monkeypatch.setattr(X.I, "Meter", lambda m: None)
    monkeypatch.setattr(X.U, "parts", lambda b: ({}, None, None))
    for name, cur, want in (("a", 8, {s: "merged" if s in (1, 4) else "H0" for s in range(1, 10)}), ("b", 7, dict.fromkeys(range(1, 10), "merged"))):
        w = v | {"current+tool": runs(cur), "current+tool+answer": runs(cur)}
        monkeypatch.setattr(X.U, "verdicts", lambda *a: w)
        assert X.hosts(name) == want
        monkeypatch.setattr(X.U, "verdicts", lambda *a: 1 / 0)
        assert X.hosts(name) == want  # fixed once
    monkeypatch.setattr(X.U, "verdicts", lambda *a: {"H0": runs(4), "current": runs(6)})  # I-76 delivered no tool
    assert X.gains({"H0": runs(4), "current": runs(6)}) == {} and X.hosts("c")[2] == "H0"


def test_a_module_builds_rankings_that_live_with_the_parent(tmp_path, monkeypatch):
    built = {}

    class Builder:
        def __init__(self, path, made, n):
            path.mkdir()
            self.path, self.pairs = path, []
            made.append(path)

        def add(self, pairs):
            self.pairs += pairs

        def end(self):
            built[str(self.path)] = self.pairs
            return types.SimpleNamespace(path=str(self.path))
    monkeypatch.setattr(T, "DATA", tmp_path)
    monkeypatch.setattr(T, "Builder", Builder)
    monkeypatch.setattr(T, "Index", lambda path: types.SimpleNamespace(rank=lambda q, k, k1, b: [(d, k1) for d, t in built[path] if q in t][:k]))
    src = "def prepare(corpus):\n    n = []\n    ix = corpus.index((n.append(d) or d, corpus.text(d)) for d in corpus.ids())\n    return ix, len(n), corpus.index([('z', 'q')])\n\n\n" \
        + HEAD + '    ix, n, other = data\n    return [{"docid": d, "score": s, "snippet": f"{n} {other.rank(\'q\', 1)}"} for d, s in ix.rank(query, 9, k1=2)]\n'
    monkeypatch.setattr(S, "_OPEN", {})
    for _ in range(2):  # the second process reads what the first one kept
        p = S.Proc({"src": src}, CORPUS)
        line = p.run()
        line.put({"q": "whale", "question": "?"})
        r = S.serve(line, CORPUS, None)
        p.close()
        assert r["hits"] == [{"docid": "b", "score": 2.0, "snippet": "3 [('z', 0.9)]"}] and len(built) == 2
    late = HEAD + "    return corpus.index([('a', 'b')])\n"
    p = S.Proc({"src": late}, CORPUS)
    line = p.run()
    line.put({"q": "whale", "question": "?"})
    assert "`prepare` only" in S.serve(line, CORPUS, None)["error"]
    p.close()
    out = S.analyse("print(corpus.index([('a', 'blue')]).rank('blue', 3))", [], None, CORPUS)
    assert "[('a', 0.9)]" in out and not list(tmp_path.glob("run*"))


def test_a_module_that_is_being_prepared_does_not_hold_up_the_others(monkeypatch):
    import threading
    started, go, made = threading.Event(), threading.Event(), []

    class Slow:
        def __init__(self, job, corpus):
            made.append(job["src"])
            self.p, self.folder = types.SimpleNamespace(poll=lambda: None), Path(job["src"])
            if job["src"] == "slow":
                started.set()
                assert go.wait(10)
    monkeypatch.setattr(S, "Proc", Slow)
    monkeypatch.setattr(S, "_LIVE", {})
    ts = [threading.Thread(target=S.live, args=("slow", "corpus")) for _ in range(3)]
    for t in ts:
        t.start()
    assert started.wait(10)
    assert S.live("quick", "corpus") is S.live("quick", "corpus")  # returns while the slow one is still being prepared
    go.set()
    for t in ts:
        t.join(10)
    assert sorted(made) == ["quick", "slow"]


def test_an_unused_module_gives_back_the_space_of_a_removed_index_and_a_used_one_keeps_it_open(tmp_path, monkeypatch):
    state, made = {}, []

    class Index:
        def __init__(self, path):
            self.path = str(path)

        def open(self):
            state[Path(self.path).name] = "open"
            return self

        def close(self):
            state[Path(self.path).name] = "closed"

    class Fake:
        def __init__(self, job, corpus):
            made.append(job["src"])
            self.p, self.folder = types.SimpleNamespace(poll=lambda: None), tmp_path / f"{job['src']}s"
            (tmp_path / f"{job['src']}s_ix0").mkdir(exist_ok=True)

        def close(self):
            pass
    monkeypatch.setattr(T, "DATA", tmp_path)
    monkeypatch.setattr(T, "Index", Index)
    monkeypatch.setattr(S, "Proc", Fake)
    for n in ("_LIVE", "_OPEN", "_ONE"):
        monkeypatch.setattr(S, n, {})
    a, b, c = (S.live(x, "corpus") for x in "abc")
    assert state == {"as_ix0": "open", "bs_ix0": "open", "cs_ix0": "open"}  # before the first search
    for x in "ab":
        (tmp_path / f"{x}s_ix0").rmdir()
    a.used -= S.IDLE_S + 1
    c.used -= S.IDLE_S + 1  # its folder is still there: closing it would free nothing
    S.live("d", "corpus")
    assert state == {"as_ix0": "closed", "bs_ix0": "open", "cs_ix0": "open", "ds_ix0": "open"} and set(S._LIVE) == {"b", "c", "d"}
    assert S.live("a", "corpus") is not a and made == ["a", "b", "c", "d", "a"] and state["as_ix0"] == "open"


def test_a_walk_through_the_collection_gets_documents_in_groups():
    asked, n = [], S.AHEAD * 2 + 7

    class Line:
        def put(self, d):
            asked.append(d)

        def get(self):
            d = asked[-1]
            return {"v": [f"d{i}" for i in range(n)] if "ids" in d else [f"text of {x}" for x in d["texts"]] if "texts" in d else f"text of {d['text']}"}
    w = S.Worker(Line())
    w.clock.start(30)
    assert w.corpus.text("d5") == "text of d5" and asked == [{"text": "d5"}]
    ids = list(w.corpus.ids())
    assert [w.corpus.text(d) for d in ids] == [f"text of d{i}" for i in range(n)]
    assert [len(d["texts"]) for d in asked[2:]] == [S.AHEAD, S.AHEAD, 7]
    assert w.corpus.text("d106") == "text of d106" and len(asked) == 5  # still at hand
    assert w.corpus.text("d50") == "text of d50" and w.corpus.text("d3") == "text of d3" and w.corpus.text("other") == "text of other"
    assert asked[5:] == [{"text": "d50"}, {"text": "d3"}, {"text": "other"}]
    assert [w.corpus.text(d) for d in ids[4:9]] == [f"text of d{i}" for i in range(4, 9)]
    w.clock.stop()


def test_indexes_are_built_by_a_process_of_their_own(tmp_path, monkeypatch):
    src, seen = "def prepare(corpus):\n    return corpus.index([])\n" + S.BASE, []
    monkeypatch.setattr(S.T, "DATA", tmp_path)
    out = ["noise\nFAILED \"line 3\"\n", ""]
    monkeypatch.setattr(S.subprocess, "run", lambda a, **k: seen.append(k["input"]) or types.SimpleNamespace(stdout=out.pop(0)))
    with pytest.raises(S.Dead, match="line 3"):
        S.build(src)
    S.build(src)  # no word of a failure: the caller goes on
    name = S.T.cache_of(src).stem + "s"
    (tmp_path / f"{name}.seek").write_text("x")
    (tmp_path / f"{name}_ix0").mkdir()
    S.build(src)
    S.build(S.BASE)  # builds nothing
    assert seen == [src] * 2
