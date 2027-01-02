"""I-83: the part that goes on, with the tools, where a run ended."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "scripts")]

from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_close as CL  # noqa: E402
from baselines import common as C  # noqa: E402
from benchmarks.common import StepResult, TaskSpec, run_with_env  # noqa: E402

TOOLS = [{"type": "function", "function": {"name": n, "description": n, "parameters": {"type": "object", "properties": {"x": {"type": "string"}}}}} for n in ("add", "finish")]


class Env:
    """Solved when the last hand-in equals the number of `add` calls."""

    def __init__(self):
        self.count, self.said = 0, None

    def reset(self):
        return TaskSpec(task_id="t", benchmark="toy", instruction="count", initial_observation="", tools=TOOLS, guidance="", finish_tool="finish", max_steps=5)

    def step(self, tool, args):
        if tool == "finish":
            self.said = args.get("x")
            return StepResult("handed in", done=True)
        self.count += 1
        return StepResult(f"now {self.count}")

    def evaluate(self):
        return self.said == str(self.count), {}

    def close(self):
        pass


class Model:
    """Adds twice, then hands in a wrong count; what comes after is the part's."""
    model = "toy"

    def __init__(self):
        self.seen = []

    def chat(self, msgs, tools=None, tag="", **kw):
        self.seen.append(tag)
        i = len(self.seen)
        name, x = ("add", "") if i < 3 else ("finish", "7")
        calls = [{"id": str(i), "type": "function", "function": {"name": name, "arguments": json.dumps({"x": x})}}] if i <= 3 else []
        return NS(content=f"turn {i}", tool_calls=calls, message={}, prompt_tokens=1, completion_tokens=1, cost=0.0, latency_s=0.0, raw={}, tag=tag)


FIX = '''
def close(task, steps, act, chat, chat_many, tools, left):
    assert [s["tool"] for s in steps] == ["add", "add", "finish"] and steps[-1]["ended"] and steps[0]["said"] == "turn 1"
    seen = [act("add", {}) for _ in range(left + 1)]
    assert "limit" in seen[-1] and "limit" not in seen[-2]
    chat("why")
    chat_many(["a", "b"])
    act("finish", {"x": str(2 + left)})
'''


@pytest.fixture(autouse=True)
def out(tmp_path, monkeypatch):
    import benchmarks.common as bc
    monkeypatch.setattr(bc, "TRAJ_DIR", tmp_path / "traj")


def whole(tmp_path, src):
    root = CL.root_of(src, tmp_path / "r", C.H0_ROOT) if src else C.H0_ROOT
    h, m = G.Guarded(root), Model()
    return run_with_env("toy", "t", Env, h, m, run_tag="whole" + ("p" if src else "")), h, m


def test_a_complete_run_with_the_part(tmp_path):
    r, h, m = whole(tmp_path, FIX)
    lim = h.last.meta["limits"]
    assert r.error is None and r.success and "closing_error" not in lim
    assert lim["closing_actions"] == 3 and lim["closing_calls"] == 3 and lim["actions"] == 2


def test_without_the_file_nothing_changes(tmp_path):
    r, h, m = whole(tmp_path, None)
    assert not r.success and len(m.seen) == 3 and not any(k.startswith("closing") for k in h.last.meta["limits"])


def test_a_stored_run_is_brought_back_and_the_part_gives_the_same_result(tmp_path):
    r, _, _ = whole(tmp_path, None)
    h = CL.Reopen(r.trajectory_path, None)
    b = run_with_env("toy", "t", Env, h, None, run_tag="base")
    rec = {"composer_meta": h.last.meta, "error": b.error, "success": b.success}
    assert CL.reproduced(rec, False) and not CL.reproduced(rec, True)
    m = Model()
    m.seen = [""] * 3
    h = CL.Reopen(r.trajectory_path, FIX)
    p = run_with_env("toy", "t", Env, h, m, run_tag="part")
    c = h.last.meta["closing"]
    assert p.success and "error" not in c and c["actions"] == 3 and c["calls"] == 3
    # the part's own calls are marked, so a later replay does not take them for turns of the agent
    ev = json.loads(Path(p.trajectory_path).read_text())["events"]
    assert all(e.get("check") == "closing_part" for e in ev if e["type"] == "llm") and sum(e.get("by") == "closing_part" for e in ev) == 4


def test_a_part_that_raises_leaves_what_it_reached_and_a_gateway_fault_is_not_its_result(tmp_path):
    r, h, _ = whole(tmp_path, 'def close(task, steps, act, chat, chat_many, tools, left):\n    act("finish", {"x": "2"})\n    raise ValueError("x")\n')
    assert r.success and h.last.meta["limits"]["closing_error"] == "ValueError: x (line 3, in close)"

    class LLMError(RuntimeError):
        pass

    class Down(Model):
        def chat(self, *a, **k):
            if len(self.seen) >= 3:
                raise LLMError("refused")
            return super().chat(*a, **k)
    h = G.Guarded(CL.root_of('def close(task, steps, act, chat, chat_many, tools, left):\n    try:\n        chat("a")\n    except Exception:\n        pass\n', tmp_path / "d", C.H0_ROOT))
    assert run_with_env("toy", "t", Env, h, Down(), run_tag="down").error.startswith("LLMError")


def test_the_part_is_a_part_of_the_harness(tmp_path):
    a, b = CL.root_of(FIX, tmp_path / "a", C.H0_ROOT), CL.root_of(FIX + "\n", tmp_path / "b", C.H0_ROOT)
    assert C.tree_hash(a) != C.tree_hash(b) != C.tree_hash(C.H0_ROOT)
    assert CL.source(C.new_candidate(tmp_path / "c", a)) == FIX


def test_check_and_prompt_name_no_benchmark():
    assert "close" in CL.check("x = 1", {"json"}) and not CL.check(FIX, {"json"}) and CL.check("import os\n" + FIX, {"json"})
    t = (CL.PROMPT + CL.PAIRS).lower()
    assert not any(w in t for w in ("appworld", "browsecomp", "terminal", "verify", "review", "double-check", "supervisor", "docker"))


def test_estimate_weighs_the_groups_by_their_natural_size():
    rows = [{"kind": k, "ok": ok, "calls": 1, "actions": 2, "tokens": 3} for k, ok in [("failed", True), ("failed", False), ("kept", True), ("kept", True)]]
    s = CL.estimate(rows, {"failed": 0.2, "kept": 0.8})
    assert s["solved"] == 0.9 and s["before"] == 0.8 and "50% are now right" in CL.line(s)


def test_session_counts_trials_and_shows_cases(tmp_path):
    r, _, _ = whole(tmp_path, None)
    case = {"task": "t", "path": r.trajectory_path, "ok": False, "kind": "failed", "task_text": "count", "objects": "The grader objects: 2"}
    turns = iter([("run_trial", {"name": "a", "idea": "b", "code": "x = 1"}), ("run_trial", {"name": "a", "idea": "b", "code": FIX}),
                  ("show_case", {"trial": 0, "kind": "still_failed"}), ("show_case", {"trial": 1, "kind": "kept"}), None])

    class Client:
        def chat(self, msgs, **k):
            t = next(turns)
            return NS(content="ok", tool_calls=[{"id": "1", "function": {"name": t[0], "arguments": json.dumps(t[1])}}] if t else None)
    row = {"key": "k", "kind": "failed", "ok": True, "path": r.trajectory_path, "calls": 0, "actions": 1, "tokens": 0}
    ctx = {"tools": "", "guidance": "", "losses": CL.losses({"k": {**case, "used": 3, "ended": True}}, 5), "max_literal": 1, "imports": "json", "n_fit": 1, "extra": ""}
    done = CL.session(Client(), "toy", ctx, 1, lambda c, i: ([row], CL.estimate([row], {"failed": 1, "kept": 0})), {"k": case}, lambda c: CL.check(c, {"json"}), tmp_path / "s.json")
    said = [m["content"] for m in json.loads((tmp_path / "s.json").read_text())["msgs"] if m["role"] == "tool"]
    assert len(done) == 1 and "does not count" in said[0] and said[1].startswith("trial 1") and "it was wrong] The grader objects: 2" in said[2] and said[3] == "no such case"


def test_tasks_with_wrong_runs_are_on_both_sides():
    import i83_run as M
    cases = {f"{t}{j}": {"task": t, "ok": not (t in "abc" and j == 0), "kind": "kept"} for t in "abcdefghij" for j in range(2)}
    d = M.divide(cases)
    assert len(d["fit"]) == 7 and not d["fit"] & d["select"] and len(d["fit"] & set("abc")) == 2


def test_who_ended_a_run_and_what_counts_as_brought_back():
    import i83_run as M
    t = lambda how, fin: {"outcome": {"stopped": how}, "events": [{"type": "task", "finish_tool": fin}]}
    assert [M.by_agent(t(*x)) for x in [("finish", "finish"), ("no_progress", "finish"), ("done", None), ("done", "finish"), ("max_steps", None)]] == [True, True, True, False, False]
    r = {"same": 3, "steps": 4, "ok": True, "before": True}
    assert not M.Lab.good(r) and M.Lab.good(r, False) and not M.Lab.good({**r, "ok": False}, False) and M.Lab.good({**r, "same": 4})


def test_what_the_grader_says():
    import i83_run as M
    assert M.objections({"failed_checks": ["a", "b"]}) == "a; b" and M.objections({}) == "" and M.objections({"tests": {"passed": 3}, "reward": 1.0}) == ""
    assert M.objections({"tests": {"passed": 3, "failed": 1}, "reward": 0.0}) == "1 hidden tests failed, 3 hidden tests passed"


def test_the_wait_of_parallel_calls_is_waiting_of_the_run():
    """A clock that leaves out waiting for the provider reads it in the thread of the run, not in the threads of `chat_many`."""
    import llm
    before = llm.provider_waited()

    def call(x):
        llm._waited(100 * x)
        return x
    assert llm.pooled(call, [1, 2, 3], workers=3) == [1, 2, 3]
    got = llm.provider_waited() - before
    assert 300 <= got <= 600  # at least the longest wait, at most all of them in one thread

    def bad(x):
        llm._waited(50)
        raise ValueError(x)
    with pytest.raises(ValueError):
        llm.pooled(bad, [1])
    assert llm.provider_waited() - before == pytest.approx(got + 50)


def test_the_part_is_not_charged_for_waiting():
    import llm

    class Slow:
        def chat(self, messages, **k):
            llm._waited(1000)
            return NS(content="ok", tool_calls=None, prompt_tokens=1, completion_tokens=1)
    rec = NS(steps=0, llm=lambda *a, **k: None, step=lambda *a, **k: None, note=lambda *a, **k: None)
    task = NS(instruction="x", tools=[], finish_tool="finish", benchmark="toy")
    t0 = llm.provider_waited()
    n = CL.apply("def close(task, steps, act, chat, chat_many, tools, left):\n    chat_many(['a'])\n    chat('b')\n", task, [], Env(), Slow(), rec, 3)
    assert n["calls"] == 2 and "error" not in n
    assert llm.provider_waited() - t0 == pytest.approx(2000)


def test_the_choice_is_made_on_tasks_no_session_saw(tmp_path, monkeypatch):
    import collections
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import i83_run as X
    rows = [(h, {"task_id": t, "trajectory_path": f"{h}{t}{k}"}) for h in ("H0", "current", "") for t in ("v1", "v2") for k in range(5)]
    monkeypatch.setattr(X, "stored", lambda bench, ids, h0, main: rows if (h0, main) == ("val", ("bakeoff",)) else [])
    val = X.stored_val("appworld", {"v1", "v2"})
    assert collections.Counter((h, r["task_id"]) for h, r in val) == {(h, t): X.VAL_RUNS for h in ("H0", "current") for t in ("v1", "v2")}
    monkeypatch.setattr(X, "cases_of", lambda rs: {r["trajectory_path"]: {"task": r["task_id"], "host": h} for h, r in rs})
    monkeypatch.setattr(X.C, "protocol_tasks", lambda *a: {"val": ("dev", ["v1", "v2"])})

    class Forks:
        def __init__(self, bench, split, client, out):
            self.split = split

        def all(self, src, cs, label, slot, workers):
            return [{"key": k, "same": 1, "steps": 1, "ok": True, "before": k != "H0v10"} for k in cs]
    monkeypatch.setattr(X, "Forks", Forks)
    lab = X.Lab.__new__(X.Lab)
    lab.bench, lab.d, lab.exact, lab.client, lab.forks = "appworld", tmp_path, True, None, "train forks"
    lab.pool = {"a": {"task": "seen", "host": "H0"}, "b": {"task": "hidden", "host": "H0"}, "c": {"task": "hidden", "host": ""}}
    lab.part = {"fit": {"seen"}, "select": {"hidden"}}
    (train, a), (f, b) = lab.places()
    assert train == "train forks" and a == {"H0": {"b": lab.pool["b"]}, "current": {}}
    assert f.split == "dev" and len(b["H0"]) == 2 * X.VAL_RUNS - 1 and len(b["current"]) == 2 * X.VAL_RUNS  # one run was not brought back


def test_pairs_are_runs_of_one_task_and_of_one_harness_where_possible():
    c = lambda t, k, h: {"task": t, "kind": k, "host": h}
    cases = {"a1": c("a", "failed", "H0"), "a2": c("a", "kept", ""), "a3": c("a", "kept", "H0"), "b1": c("b", "failed", "H0"), "b2": c("b", "kept", "current"), "d1": c("d", "failed", "H0"), "e1": c("e", "kept", "H0")}
    assert CL.pairs_of(cases) == [("a1", "a3"), ("b1", "b2")]


def test_a_session_may_look_at_pairs_only_when_it_gets_them(tmp_path, monkeypatch):
    r, _, _ = whole(tmp_path, None)
    monkeypatch.setattr(CL, "MOST_PAIRS", 1)
    case = {"task": "t", "path": r.trajectory_path, "ok": False, "kind": "failed", "task_text": "count", "objects": ""}
    pair, ctx = (case, {**case, "ok": True, "kind": "kept"}), {"tools": "", "guidance": "", "losses": "", "max_literal": 1, "imports": "json", "n_fit": 1, "extra": ""}

    def go(pairs, log):
        seen, turns = {}, iter([1, 1, 2, 3, None, None, None, None, None, None])

        class Client:
            def chat(self, msgs, tools, **k):
                seen["tools"], n = [t["function"]["name"] for t in tools], next(turns)
                return NS(content="ok", tool_calls=[{"id": "1", "function": {"name": "show_pair", "arguments": json.dumps({"n": n})}}] if n else None)
        CL.session(Client(), "toy", ctx, 1, None, {"k": case}, lambda c: "", log, pairs)
        ms = json.loads(log.read_text())["msgs"]
        return seen["tools"], ms[0]["content"], [m["content"] for m in ms if m["role"] == "tool"]
    names, prompt, said = go([pair, pair], tmp_path / "p.json")
    assert "show_pair" in names and "number n (1 to 2)" in prompt and said[0] == said[1] and "it was wrong]" in said[0] and "it was right]" in said[0]
    assert said[2] == "at most 1 pairs" and said[3] == "n is 1 to 2"
    names, prompt, said = go((), tmp_path / "q.json")
    assert "show_pair" not in names and "show_pair" not in prompt and said[0] == "unknown tool"


def test_a_kept_state_needs_no_second_execution_of_the_calls(tmp_path):
    r, h, m = whole(tmp_path, None)
    first = CL.Reopen(r.trajectory_path, None)
    b = run_with_env("toy", "t", Env, first, Model(), run_tag="b")
    done = []

    class Kept(Env):  # starts where the run ended
        def __init__(self):
            super().__init__()
            self.count, self.said = 2, "7"

        def step(self, tool, args):
            done.append(tool)
            return super().step(tool, args)
    see = 'def close(task, steps, act, chat, chat_many, tools, left):\n    assert [s["text"] for s in steps] == ["now 1", "now 2", "handed in"] and steps[-1]["ended"]\n' \
          '    act("finish", {"x": "2"})\n'
    k = CL.Reopen(r.trajectory_path, see, {"path": b.trajectory_path, "ended": [s["ended"] for s in first.steps]})
    got = run_with_env("toy", "t", Kept, k, Model(), run_tag="k")
    c = k.last.meta["closing"]
    assert got.success and done == ["finish"] and c["same"] == c["steps"] == 3 and c["ended"] and "error" not in c


def test_a_run_without_time_left_gives_the_part_none(tmp_path):
    class Timed(Env):
        """The third call of the stored run came after the limit of 10 seconds."""
        now = 0.0

        def step(self, tool, args):
            if self.now > 10:
                return StepResult("[refused]", done=True)
            return super().step(tool, args)

        def set_elapsed(self, s):
            self.now = max(self.now, s)

        def refused(self, text):
            return text == "[refused]"

        def evaluate(self):
            return self.count > 2, {"agent_s": 10.0}
    f = tmp_path / "t.json"
    f.write_text(json.dumps({"eval_info": {"agent_s": 10.0}, "events": [{"type": "step", "tool": "add", "args": {}, "observation": x} for x in ("now 1", "now 2", "[refused]")]}))
    more = 'def close(task, steps, act, chat, chat_many, tools, left):\n    act("add", {})\n'
    h = CL.Reopen(str(f), more)
    r = run_with_env("toy", "t", Timed, h, Model(), run_tag="late")
    assert not r.success and h.last.meta["closing"]["same"] == 3 and h.steps[-1]["ended"]


def test_a_run_the_machine_lost_says_nothing_about_the_part(tmp_path, monkeypatch):
    import i83_run as R
    monkeypatch.setattr(R, "WS", tmp_path)
    n = []

    def raw(self, src, todo, slot, workers):
        for k in todo:
            n.append(k)
            (tmp_path / "t.json").write_text(json.dumps({"events": [{"by": "closing_part"}]}))
            yield k, {"error": "RuntimeError: copy tests failed: No such container: x", "success": False, "trajectory_path": str(tmp_path / "t.json"), "extra": {}, "composer_meta": {}}
    monkeypatch.setattr(R.Forks, "raw", raw)
    f = R.Forks("toy", "train", None, tmp_path / "o.jsonl")
    case = {"a": {"task": "t", "kind": "kept", "ok": True}}
    row = f.all("src", case, {})[0]
    assert len(n) == 5 and row["ok"] and row["lost"] and "error" not in row
    assert not f.all(None, case, {})[0]["ok"]



def test_a_run_the_machine_never_holds_is_not_tried_for_ever(tmp_path, monkeypatch):
    import i83_run as R
    monkeypatch.setattr(R, "WS", tmp_path)
    tried = []

    def raw(self, src, todo, slot, workers):
        for k in todo:
            tried.append((src, k))
            (tmp_path / "t.json").write_text(json.dumps({"events": [{"by": "closing_part"}]}))
            bad = {"error": "RuntimeError: No such container: x"} if k == "big" else {}
            yield k, {"success": False, "trajectory_path": str(tmp_path / "t.json"), "extra": {}, "composer_meta": {}, **bad}
    monkeypatch.setattr(R.Forks, "raw", raw)
    f = R.Forks("toy", "train", None, tmp_path / "o.jsonl")
    cases = {k: {"task": k, "kind": "kept", "ok": True} for k in ("big", "small")}
    for i in range(5):
        rows = f.all(f"part {i}", cases, {})
        assert rows[0]["ok"] and rows[0]["lost"] and not rows[1]["ok"]
    assert sum(k == "big" for _, k in tried) == 3 * 5 and sum(k == "small" for _, k in tried) == 5
    assert rows[0]["untried"] and rows[0]["objects"] == R.TOO_BIG


def test_a_part_that_does_nothing_is_no_trial(tmp_path):
    ev = [{"type": "task", "instruction": "do it", "max_steps": 9}, {"type": "step", "tool": "go", "args": {}, "observation": "ok"}, {"type": "step", "tool": "end", "args": {}, "observation": "bye"}]
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"events": ev}), encoding="utf-8")
    c = {"path": str(p), "task_text": "do it", "last_ended": True, "left": 7, "kind": "failed", "ok": False, "objects": ""}
    head = "def close(task, steps, act, chat, chat_many, tools, left):\n    "
    q = lambda body, **k: CL.silent(head + body, {**c, **k}, [], 5)
    assert q("return None")
    assert q("if steps[-1]['ended']: return\n    act('go')") and not q("if steps[-1]['ended']: return\n    act('go')", last_ended=False)
    assert q("if left > 7 or steps[0]['ended']: chat('x')")
    assert not q("chat('x')") and not q("raise ValueError") and not q("chat_many(['a'])")
    assert not q("try:\n        act('go')\n    except Exception:\n        pass")
    assert not q("while True:\n        try:\n            act('go')\n        except:\n            pass")

    codes = [head + "return None", head + "act('go')"]

    class Client:
        n = 0

        def chat(self, msgs, **k):
            Client.n += 1
            call = {"id": str(Client.n), "function": {"name": "run_trial", "arguments": json.dumps({"name": "x", "idea": "y", "code": codes[Client.n - 1]})}} if Client.n <= 2 else None
            return NS(content="done", tool_calls=[call] if call else None)
    row = {"key": "k", "kind": "failed", "ok": True, "calls": 0, "actions": 1, "tokens": 0, "path": str(p)}
    ran = []
    ctx = {"tools": "", "guidance": "", "losses": "", "max_literal": 1, "imports": "", "n_fit": 1, "extra": ""}
    go = lambda log: CL.session(Client(), "toy", ctx, 1, lambda code, i: (ran.append(code), ([row], CL.estimate([row], {"failed": 1, "kept": 0})))[1], {"k": c}, lambda s: "", log,
                                unfit=lambda code: CL.unfit(code, [c], []))
    done = go(tmp_path / "s.json")
    assert ran == [codes[1]] and [t["i"] for t in done] == [1]
    # a session that had counted such a part gets the trial back
    log = tmp_path / "old.json"
    log.write_text(json.dumps({"msgs": [{"role": "user", "content": "p"}], "done": [{"i": 1, "name": "x", "idea": "y", "code": codes[0], "stats": {}}], "shown": {}, "over": False}))
    Client.n = 1
    done = go(log)
    assert [(t["i"], bool(t["stats"]["acted"])) for t in done] == [(1, False), (2, True)]


def test_a_part_that_fails_before_its_first_call_is_no_trial(tmp_path):
    ev = [{"type": "task", "instruction": "do it", "max_steps": 9}, {"type": "step", "tool": "go", "args": {}, "observation": "ok"}]
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"events": ev}), encoding="utf-8")
    cases = [{"path": str(p), "task_text": "do it", "last_ended": False, "left": n} for n in range(5)]
    head = "def close(task, steps, act, chat, chat_many, tools, left):\n    "
    q = lambda body: CL.unfit(head + body, cases, [])
    why = q("if left < 3: json.dumps(task)\n    act('go')")
    assert "at the end of 3 of the 5 runs: NameError" in why and "(line 2)" in why
    assert not q("if left < 2: json.dumps(task)\n    act('go')")  # it fails at 2 of 5: a trial like any other
    assert not q("act('go')\n    json.dumps(task)")  # what comes after the first call can only be seen by bringing the runs back
    assert not q("try:\n        act('go')\n    except:\n        json.dumps(task)")
    assert "no tool call and no model call" in q("if left < 2: json.dumps(task)")


def _reply(text, calls=None):
    return NS(content=text, tool_calls=calls, prompt_tokens=3, completion_tokens=1, cost=0.0, tag="")


def test_a_part_is_heard_without_an_environment_up_to_its_first_tool_call(tmp_path):
    from benchmarks.common import Recorder
    ev = [{"type": "task", "instruction": "do it", "max_steps": 9}, {"type": "step", "tool": "go", "args": {}, "observation": "ok"}]
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"events": ev}), encoding="utf-8")
    c = {"path": str(p), "task_text": "do it", "last_ended": True, "left": 7}
    task = NS(benchmark="toy", instruction="do it", tools=[], finish_tool="finish", max_steps=9)
    head = "def close(task, steps, act, chat, chat_many, tools, left):\n    "
    asked = []

    class Llm:
        def chat(self, m, **k):
            asked.append(m[-1]["content"])
            return _reply(f"answer {len(asked)}")
    hear = lambda body, **k: CL.rehearse(head + body, c, task, Llm(), **k)
    r = hear("chat('a')\n    chat_many(['b'])\n    raise ValueError('x')")
    assert not r["acts"] and r["meta"]["calls"] == 2 and r["meta"]["actions"] == 0 and "ValueError: x" in r["meta"]["error"]
    assert [e["content"] for e in r["events"] if e["type"] == "llm"] == ["answer 1", "answer 2"] and all(e.get("check") == "closing_part" for e in r["events"] if e["type"] == "llm")
    assert hear("if steps[0]['text'] == 'other' and not steps[0]['ended']: act('go')", texts=[("other", False)])["acts"]
    assert not hear("if steps[0]['text'] == 'other' or not steps[0]['ended']: act('go')")["acts"]
    assert not CL.rehearse(head + "act('go')", {**c, "left": 0}, task, Llm())["acts"]  # no steps are left: the call never reaches an environment
    assert hear("try:\n        act('go')\n    except:\n        chat('z')")["acts"] and "z" not in asked

    # brought back, it hears the same first and the model only after that
    asked.clear()
    src = head + "a = chat('q1').content\n    b = chat_many(['q2', 'q3'])[1].content\n    act('go', {'x': a + b})\n    act('go', {'x': chat('q4').content})"
    r = CL.rehearse(src, c, task, Llm())
    assert r["acts"] and asked == ["q1", "q2", "q3"] and [type(g) for g in r["given"]] == [dict, list]
    made = []

    class Env:
        def step(self, tool, args):
            made.append(args["x"])
            return NS(observation="ok", done=False)
    rec, first = Recorder("toy", "t", "r"), r["given"][0]["content"] + r["given"][1][1]["content"]
    n = CL.apply(src, task, [], Env(), Llm(), rec, 7, json.loads(json.dumps(r["given"])))
    assert asked == ["q1", "q2", "q3", "q4"] and made == [first, "answer 4"] and n["calls"] == 4 and n["tokens"] == 16 and n["actions"] == 2
    assert sum(e["type"] == "llm" for e in rec.events) == 4

    class LLMError(Exception):
        pass

    class Down:
        def chat(self, *a, **k):
            raise LLMError("gateway")
    assert CL.rehearse(head + "chat('a')", c, task, Down()) is None


def test_runs_at_whose_end_the_part_only_asks_the_model_are_not_brought_back(tmp_path, monkeypatch):
    import i83_run as R
    monkeypatch.setattr(R, "WS", tmp_path)
    monkeypatch.setattr(R.C, "adapter", lambda b: NS(TOOLS=[]))
    cases = {}
    for i in range(4):
        p = tmp_path / f"r{i}.json"
        p.write_text(json.dumps({"events": [{"type": "task", "instruction": f"q{i}", "max_steps": 9}, {"type": "step", "tool": "go", "args": {}, "observation": "ok"}]}))
        cases[str(p)] = {"path": str(p), "task_text": f"q{i}", "task": f"t{i}", "kind": "failed", "ok": False, "used": 1, "left": 8, "last_ended": True, "objection": "o"}

    class Llm:
        def chat(self, m, **k):
            return _reply("act" if m[-1]["content"] in ("q1", "q2") else "leave it")
    f = R.Forks("toy", "train", Llm(), tmp_path / "toy" / "trials.jsonl")
    brought = []

    def raw(src, todo, slot, workers):
        for k in todo:
            brought.append((k, f.given[R.hashlib.sha256(src.encode()).hexdigest()[:12], k]))
            traj = tmp_path / "out.json"
            traj.write_text(json.dumps({"events": []}))
            yield k, {"success": True, "trajectory_path": str(traj), "composer_meta": {"closing": {"calls": 1, "tokens": 4, "actions": 1, "steps": 1, "same": 1, "ended": True}}}
    f.raw = raw
    src = "def close(task, steps, act, chat, chat_many, tools, left):\n    if chat(task).content == 'act': act('go')\n"
    rows = f.all(src, cases, {"set": "fit"})
    assert len(brought) == 2 and all(g[0]["content"] == "act" for _, g in brought)
    assert [(r["acted"], r["ok"], r["calls"]) for r in rows] == [(False, False, 1), (True, True, 1), (True, True, 1), (False, False, 1)]
    s = CL.estimate(rows, {"failed": 1, "kept": 0})
    assert s["acted"] == .5 and s["failed"] == .5
    assert "leave it" in CL.show({**cases[rows[0]["key"]], "objects": ""}, rows[0])
    assert len(R.Forks("toy", "train", Llm(), tmp_path / "toy" / "trials.jsonl").all(src, cases, {"set": "fit"})) == 4 and len(brought) == 2


def test_parts_that_act_nowhere_do_not_use_up_the_trials(tmp_path):
    ev = [{"type": "task", "instruction": "do it", "max_steps": 9}, {"type": "step", "tool": "go", "args": {}, "observation": "ok"}]
    p = tmp_path / "r.json"
    p.write_text(json.dumps({"events": ev}), encoding="utf-8")
    c = {"path": str(p), "task_text": "do it", "last_ended": True, "left": 7, "kind": "failed", "ok": False, "objects": ""}
    ctx = {"tools": "", "guidance": "", "losses": "", "max_literal": 1, "imports": "", "n_fit": 1, "extra": ""}
    told = []

    class Client:
        n = 0

        def chat(self, msgs, **k):
            told.append(msgs[-1]["content"])
            self.n += 1
            return NS(content="", tool_calls=[{"id": str(self.n), "function": {"name": "run_trial", "arguments": json.dumps({"name": "x", "idea": "y", "code": f"c{self.n}"})}}])

    def go(acts, name):
        def run(code, i):
            row = {"key": "k", "kind": "failed", "ok": False, "calls": 1, "actions": int(acts(i)), "tokens": 0, "path": str(p)}
            return [row], CL.estimate([row], {"failed": 1, "kept": 0})
        told.clear()
        return CL.session(Client(), "toy", ctx, 2, run, {"k": c}, lambda s: "", tmp_path / name)
    done = go(lambda i: i > 1, "a.json")
    assert [t["stats"]["acted"] for t in done] == [0, 1, 1] and "does not count as a trial" in told[1] and "(2 trials left)" in told[1] and "(1 trials left)" in told[2]
    assert len(go(lambda i: False, "b.json")) == 4  # not without end: as often as there are trials, then they count
