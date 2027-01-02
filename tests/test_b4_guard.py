"""I-18 GUARD: a signature response confined, by construction, to where the trigger the pipeline measured holds.
Offline (fake model, toy environments): no network, no spend."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from baselines import b4_guard as GD  # noqa: E402
from baselines import b4_guardrt as GRT  # noqa: E402
from benchmarks.common import StepResult, TaskSpec, run_with_env  # noqa: E402
from h0.compose import LazyHarness, compose  # noqa: E402
from test_h0_offline import FakeLLM, FakeResp, ToyEnv, tc  # noqa: E402

SIG = ('import re\n_W = re.compile(r"\\b(?:unsure|give up)\\b", re.I)\n\n\n'
       'def signature_holds(commit_text: str) -> bool:\n    return bool(_W.search(commit_text or ""))\n')


class Note:
    """Appends a note to every request it sees, and edits its copy of the first user message in place."""

    def on_request(self, messages, view):
        messages[1]["content"] += " EDITED"
        messages.append({"role": "user", "content": f"note: first={view['first']} steps={view['steps']}"})
        return messages

    def on_ending(self, args_text, view):
        return None


class RefuseOnce:
    seen: list = []  # (args_text, view) of every call, across runs

    def __init__(self):
        self.mine = 0

    def on_request(self, messages, view):
        return None

    def on_ending(self, args_text, view):
        RefuseOnce.seen.append((args_text, view))
        if view["refused"] or self.mine:
            return None
        self.mine += 1
        return "Not executed yet: check the result once more."


class EndEnv:
    """`act` runs code; an `act` whose code holds `wrap_up` ends the run. Records every call it executes."""

    def __init__(self):
        self.n, self.ended, self.calls = 0, False, []

    def reset(self):
        tools = [{"type": "function", "function": {"name": "act", "description": "run code", "parameters": {
            "type": "object", "properties": {"code": {"type": "string"}}}}}]
        return TaskSpec("t2", "toy", "Count to 2, then wrap up.", "n=0", tools, finish_tool="", max_steps=8)

    def step(self, tool, args):
        self.calls.append(args.get("code"))
        if "wrap_up" in str(args.get("code")):
            self.ended = True
            return StepResult("ended", done=True)
        self.n += 1
        return StepResult(f"n={self.n}")

    def evaluate(self):
        return self.ended and self.n >= 2, {"n": self.n}

    def close(self):
        pass


def guarded(reaction, trigger):
    h = compose(None)
    h.agent_loop = GRT.GuardedLoop(h.agent_loop, reaction, trigger)
    return h


def finish_script(*answers):
    s = [FakeResp("a", [tc(1, "inc", {})]), FakeResp("b", [tc(2, "inc", {})]), FakeResp("c", [tc(3, "inc", {})])]
    return s + [FakeResp("f", [tc(10 + i, "finish", {"answer": a})]) for i, a in enumerate(answers)]


def events(r) -> list[dict]:
    return json.loads(Path(r.trajectory_path).read_text(encoding="utf-8"))["events"]


def test_rows_are_the_pipelines_own(tmp_path):
    from baselines import b4_comp as BC
    from baselines import b4_signatures as S
    from baselines.hg import runtime as R
    assert GRT.HEDGE.pattern == R._HEDGE.pattern and GRT.ERR.pattern == BC._ERR.pattern
    assert GRT.ERR_MAX_CHARS == BC.ERR_MAX_CHARS
    for a in ({"answer": "x\ny", "n": 3}, "raw", [1, 2], {"q": {"a": 1}}):
        assert GRT.args_text(a) == S.args_text(a)
    ev = [{"type": "task", "max_steps": 10},
          {"type": "llm", "content": "look", "tool_calls": [1]}, {"type": "step", "tool": "s", "args": {"q": "a"},
                                                                  "observation": "r1"},
          {"type": "llm", "content": "", "tool_calls": []}, {"type": "llm", "content": "again", "tool_calls": [1]},
          {"type": "step", "tool": "s", "args": {"q": "a"}, "observation": "r1"},
          {"type": "llm", "content": "x", "tool_calls": [1]}, {"type": "step", "tool": "g", "args": {"id": 1},
                                                               "observation": "Error: not found"},
          {"type": "llm", "content": "done", "tool_calls": [1]},
          {"type": "step", "tool": "finish", "args": {"answer": "I could not find it"}, "observation": "ok"}]
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"events": ev}), encoding="utf-8")
    rows = GRT.rows_from_events(ev, "finish")
    assert BC.step_rows(str(p), "finish") == rows
    assert [r["is_repeat"] for r in rows] == [0, 1, 0, 0] and rows[1]["no_call_replies"] == 1
    assert rows[2]["is_error"] == 1 and rows[3]["answer_hedged"] == 1 and rows[3]["is_last"] == 1


def test_nothing_changes_before_the_trigger_and_the_loop_history_never_does():
    plain = FakeLLM(finish_script("2"))
    r1 = run_with_env("toy", "t1", lambda: ToyEnv("finish"), compose(None), plain, run_tag="test_guard")
    llm = FakeLLM(finish_script("2"))
    r2 = run_with_env("toy", "t1", lambda: ToyEnv("finish"), guarded(Note, {"when": "step >= 2", "fin": "finish"}),
                      llm, run_tag="test_guard")
    assert r1.success and r2.success and len(plain.calls) == len(llm.calls) == 4
    assert llm.calls[:2] == plain.calls[:2]  # requests up to the step where the trigger first holds: the loop's own
    for steps, a, b in zip((2, 3), plain.calls[2:], llm.calls[2:]):  # from the request after it: the reaction's
        assert b[-1] == {"role": "user", "content": f"note: first=2 steps={steps}"}
        assert b[1]["content"] == a[1]["content"] + " EDITED"  # edited once: the copy, never the loop's history
        assert b[:1] == a[:1] and b[2:-1] == a[2:]
    assert sum(e.get("type") == "guard_trigger" for e in events(r2)) == 1


def test_a_finish_where_the_signature_holds_is_refused_through_the_verifier():
    RefuseOnce.seen = []
    llm = FakeLLM(finish_script("2, but unsure", "2"))
    r = run_with_env("toy", "t1", lambda: ToyEnv("finish"), guarded(RefuseOnce, {"signature": SIG, "fin": "finish"}),
                     llm, run_tag="test_guard")
    ev = events(r)
    assert r.success  # the second finish (no such words) ended the run
    rej = [e for e in ev if e.get("type") == "verifier_reject"]
    assert len(rej) == 1 and "check the result once more" in rej[0]["feedback"]
    assert len(RefuseOnce.seen) == 1 and RefuseOnce.seen[0][0] == "2, but unsure"  # never called where it fails
    assert RefuseOnce.seen[0][1]["row"]["is_finish"] == 1 and RefuseOnce.seen[0][1]["first"] == 4
    plain = FakeLLM(finish_script("2"))
    run_with_env("toy", "t1", lambda: ToyEnv("finish"), compose(None), plain, run_tag="test_guard")
    assert llm.calls[:4] == plain.calls[:4]  # up to the refused call, the run is the loop's own


def test_an_ending_action_where_the_signature_holds_is_not_executed():
    RefuseOnce.seen = []
    script = [FakeResp("", [tc(1, "act", {"code": "x = 1"})]), FakeResp("", [tc(2, "act", {"code": "wrap_up('give up')"})]),
              FakeResp("", [tc(3, "act", {"code": "x = 2"})]), FakeResp("", [tc(4, "act", {"code": "wrap_up('2')"})])]
    env = EndEnv()
    trig = {"signature": SIG, "fin": "", "ending": {"tool": "act", "token": "wrap_up"}}
    r = run_with_env("toy", "t2", lambda: env, guarded(RefuseOnce, trig), FakeLLM(script), run_tag="test_guard")
    assert r.success and env.calls == ["x = 1", "x = 2", "wrap_up('2')"]  # the refused call never reached it
    steps = [e for e in events(r) if e.get("type") == "step"]
    assert steps[1]["observation"] == "Not executed yet: check the result once more."
    assert [e.get("type") for e in events(r)].count("guard_refused") == 1


def test_a_when_on_the_ending_call_reads_that_calls_row_and_each_run_gets_a_fresh_reaction():
    RefuseOnce.seen = []
    h = guarded(RefuseOnce, {"when": "is_finish == 1 and answer_len < 3", "fin": "finish"})
    for _ in range(2):
        r = run_with_env("toy", "t1", lambda: ToyEnv("finish"), h, FakeLLM(finish_script("2", "2")),
                         run_tag="test_guard")
        assert r.success and [e.get("type") for e in events(r)].count("verifier_reject") == 1
    # each run: the first finish refused (its own row holds the `when`), the second let through (refused once)
    assert [v["refused"] for _, v in RefuseOnce.seen] == [0, 1, 0, 1]
    assert all(v["first"] == 4 and v["row"]["answer_len"] == 1 for _, v in RefuseOnce.seen)


def test_an_ending_calls_row_is_the_state_it_is_decided_in():
    ev = [{"type": "task", "max_steps": 10},
          {"type": "llm", "content": "a", "tool_calls": [1]},
          {"type": "step", "tool": "s", "args": {"q": "a"}, "observation": "r1"},
          {"type": "llm", "content": "b", "tool_calls": [1]},
          {"type": "step", "tool": "s", "args": {"q": "b"}, "observation": "r1"},
          {"type": "llm", "content": "c", "tool_calls": [1]},
          {"type": "step", "tool": "finish", "args": {"answer": "x"}, "observation": "ok"}]
    plain, dec = GRT.rows_from_events(ev, "finish"), GRT.rows_from_events(ev, "finish", decide=True)
    assert plain[:2] == dec[:2] and plain[2]["calls_since_new"] == 0  # the saved finish result was new ...
    assert dec[2]["calls_since_new"] == 1  # ... but the call was decided one call after anything new
    assert all(dec[2][k] == dec[1][k] for k in GRT.OBS_FEATURES) and dec[2]["is_last"] == 1
    for obs in ("", "anything", "Error: no such page"):  # what the ending call returns never changes its row
        assert GRT.rows_from_events(ev[:-1] + [{**ev[-1], "observation": obs}], "finish", decide=True) == dec
    ev2 = [{"type": "task", "max_steps": 10}, {"type": "step", "tool": "act", "args": {"code": "x"}, "observation": "n=1"},
           {"type": "step", "tool": "act", "args": {"code": "wrap_up()"}, "observation": "Not executed yet"},
           {"type": "step", "tool": "act", "args": {"code": "y"}, "observation": "n=1"}]
    p2 = GRT.rows_from_events(ev2, None)
    d2 = GRT.rows_from_events(ev2, None, {"tool": "act", "token": "wrap_up"}, decide=True)
    assert d2[0] == p2[0] and d2[2] == p2[2]  # a refused ending call's result still enters the rows after it
    assert d2[1]["result_chars"] == p2[0]["result_chars"] and d2[1]["is_last"] == 1


def test_the_guard_tests_a_finish_on_the_state_it_is_decided_in():
    plain = FakeLLM(finish_script("2"))
    run_with_env("toy", "t1", lambda: ToyEnv("finish"), compose(None), plain, run_tag="test_guard")
    RefuseOnce.seen = []  # every result was new: a finish is never decided after a call that brought nothing new
    llm = FakeLLM(finish_script("2"))
    r = run_with_env("toy", "t1", lambda: ToyEnv("finish"),
                     guarded(RefuseOnce, {"when": "calls_since_new >= 1 and step >= 2", "fin": "finish"}), llm,
                     run_tag="test_guard")
    assert r.success and RefuseOnce.seen == [] and llm.calls == plain.calls
    assert not any(e.get("type", "").startswith("guard_") for e in events(r))
    r = run_with_env("toy", "t1", lambda: ToyEnv("finish"),  # the result the finish was decided after: "n=3"
                     guarded(RefuseOnce, {"when": "is_finish == 1 and result_chars == 3", "fin": "finish"}),
                     FakeLLM(finish_script("2", "2")), run_tag="test_guard")
    assert r.success and len(RefuseOnce.seen) == 2 and RefuseOnce.seen[0][1]["first"] == 4
    assert [e.get("type") for e in events(r)].count("verifier_reject") == 1


def test_spec_keeps_tools_and_untestable_triggers_on_the_free_path():
    end = ("wording", "self-report")
    sg = {"family": "wording", "code": SIG}
    assert GD.spec({"edit_type": "composite tool"}, sg, "finish", None, end) is None
    assert GD.spec({"edit_type": "control"}, sg, None, None, end) is None  # no way to tell the ending call
    assert GD.spec({"edit_type": "control"}, {"family": "decisive"}, "finish", None, end) is None
    g = GD.spec({"edit_type": "control"}, sg, None, {"tool": "act", "token": "wrap_up", "share": 1.0}, end)
    assert g == {"when": "", "signature": SIG, "fin": "", "ending": {"tool": "act", "token": "wrap_up"}}
    g = GD.spec({"edit_type": "phases", "when": "calls_since_new >= 3"}, {"family": "decisive"}, "finish", None, end)
    assert g == {"when": "calls_since_new >= 3", "signature": "", "fin": "finish", "ending": None}
    assert GD.reaction_issue("class Reaction:\n    def on_request(self, m, v):\n        return m\n") \
        == "`Reaction` must define `on_ending(self, ...)`"
    assert GD.reaction_issue(REACTION) == ""


REACTION = '''class Reaction:
    def __init__(self):
        self.n = 0

    def on_request(self, messages, view):
        return messages + [{"role": "user", "content": "Mind the open question."}]

    def on_ending(self, args_text, view):
        if self.n:
            return None
        self.n += 1
        return "Check once more."
'''


def test_generated_roots_pass_the_gate_and_guarded_responses_nest(tmp_path):
    from baselines import b4_comp as BC
    from baselines import common as C
    r1, r2 = tmp_path / "g1", tmp_path / "g2"
    c1 = {"id": "l1a", "vname": "l1a_check", "guard": {"when": "step >= 1", "signature": "", "fin": "finish",
                                                       "ending": None}}
    C.new_candidate(r1, C.H0_ROOT)
    GD.write_root(r1, BC.root_bundle_raw(C.H0_ROOT), c1, REACTION)
    assert C.static_gate(r1)[0]
    c2 = {"id": "l2a", "vname": "l2a_more", "guard": {"when": "", "signature": SIG, "fin": "finish", "ending": None}}
    C.new_candidate(tmp_path / "b2", C.H0_ROOT)
    GD.write_root(tmp_path / "b2", BC.root_bundle_raw(C.H0_ROOT), c2, REACTION)
    got = BC.compose(tmp_path / "b2", {"slot": "agent_loop", "variant": "l2a_more", "_parent": C.H0_ROOT, "id": "l2a",
                                       "guard": True}, r1, r2)
    assert got == r2
    b = json.loads((r2 / "bundle.json").read_text(encoding="utf-8"))["agent_loop"]
    assert b == {"name": "l2a_more", "config": {"inner": "l1a_check", "inner_config": {"inner": "default",
                                                                                       "inner_config": {}}}}
    llm = FakeLLM(finish_script("2, unsure", "2, unsure", "2"))
    r = run_with_env("toy", "t1", lambda: ToyEnv("finish"), LazyHarness(r2), llm, run_tag="test_guard")
    # the inner response (its `when` holds) refuses the first finish once; the outer one refuses the second, where
    # its signature holds; the third ends the run
    assert r.success and [e.get("type") for e in events(r)].count("verifier_reject") == 2
    assert llm.calls[0][-1]["content"] != "Mind the open question."  # before any trigger: the loop's own request
    assert llm.calls[1][-1]["content"] == "Mind the open question."  # the request after step 1: the inner response


def test_parallel_forks_of_a_new_guarded_root_each_get_a_whole_runtime(tmp_path):
    """Forks of one root start in parallel threads, and each thread loads the root's variants. The runtime must be
    whole for every thread: a thread that took it from sys.modules while another was still running it raised
    AttributeError and the fork was lost."""
    import threading
    from baselines import b4_comp as BC
    from baselines import common as C
    from h0.compose import compose as H0compose
    from h0.registry import load_registry
    r1 = tmp_path / "g1"
    c1 = {"id": "l1a", "vname": "l1a_check", "guard": {"when": "step >= 1", "signature": "", "fin": "finish",
                                                       "ending": None}}
    C.new_candidate(r1, C.H0_ROOT)
    GD.write_root(r1, BC.root_bundle_raw(C.H0_ROOT), c1, REACTION)
    (r1 / "bundle.json").write_text(json.dumps({"agent_loop": {"name": "l1a_check", "config": {}}}), encoding="utf-8")
    rt = r1 / "variants" / "agent_loop" / GD.RUNTIME_NAME
    src = rt.read_text(encoding="utf-8")
    head = "from __future__ import annotations\n"
    rt.write_text(src.replace(head, head + "import time\ntime.sleep(0.3)\n", 1), encoding="utf-8")  # a slow load
    errs, go = [], threading.Barrier(6)

    def one():
        try:
            go.wait()
            reg = load_registry(r1)
            reg.instantiate("agent_loop", "l1a_check", {})
        except Exception as e:  # noqa: BLE001
            errs.append(f"{type(e).__name__}: {e}")

    ts = [threading.Thread(target=one) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert errs == []
    assert H0compose(None, r1) is not None
