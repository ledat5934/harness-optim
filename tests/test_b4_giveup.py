"""B4 v13: the give-up gate (verifier) and the training-run signal that decides whether it is tried."""
from __future__ import annotations

import json
from types import SimpleNamespace

from baselines import b4_comp as M
from h0.protocols import Action, LoopState, Verdict

G = M._giveup_module()


class _Accept:
    def check(self, task, action, state, env_done):
        return Verdict(True)


def _task(max_steps=100):
    return SimpleNamespace(finish_tool="finish", max_steps=max_steps)


def _state(step=5, said=""):
    return LoopState(step=step, history=[{"role": "user", "content": "do it"},
                                         {"role": "assistant", "content": said}])


def test_refuses_admitted_failure_twice_then_passes_through():
    gate = G.GiveUpGate(_Accept(), refusals=2, min_left=10)
    st = _state(said="I could not build the tool, so the output file has not been created.")
    act = Action(tool="finish", args={"summary": "done"})
    v1 = gate.check(_task(), act, st, env_done=False)
    v2 = gate.check(_task(), act, st, env_done=False)
    v3 = gate.check(_task(), act, st, env_done=False)
    assert not v1.accept and not v2.accept and v3.accept
    assert "could not" in v1.feedback and st.notes["giveup_refusals"] == 2


def test_plain_finish_and_other_tools_go_to_the_base():
    gate = G.GiveUpGate(_Accept())
    assert gate.check(_task(), Action(tool="finish", args={"summary": "Wrote the file and the tests pass."}),
                      _state(said="All checks pass."), env_done=False).accept
    assert gate.check(_task(), Action(tool="bash", args={"command": "echo could not"}), _state(), env_done=False).accept


def test_no_refusal_near_the_step_budget():
    gate = G.GiveUpGate(_Accept(), min_left=10)
    act = Action(tool="finish", args={"answer": "I was unable to find it."})
    assert gate.check(_task(max_steps=100), act, _state(step=95), env_done=False).accept
    assert not gate.check(_task(max_steps=100), act, _state(step=50), env_done=False).accept


def _run(tmp_path, i, success, final_args, said):
    p = tmp_path / f"r{i}.json"
    ev = [{"type": "llm", "content": said}, {"type": "step", "tool": "finish", "args": final_args}]
    p.write_text(json.dumps({"events": ev, "outcome": {"stopped": "finish"}}))
    return {"trajectory_path": str(p), "success": success}


def test_signal_enabled_only_when_the_words_mark_failures(tmp_path):
    recs = [_run(tmp_path, i, False, {"summary": "Could not finish; placeholder written."}, "") for i in range(6)]
    recs += [_run(tmp_path, 10 + i, i % 2 == 0, {"summary": "Wrote it and checked it."}, "ok") for i in range(10)]
    s = M.giveup_signal(recs, "finish")
    assert s["flagged"] == 6 and s["fail_flagged"] == 1.0 and s["enabled"]
    assert not M.giveup_signal(recs, None)["enabled"]  # no finish tool: never
    # the words appear as often in successful runs: not enabled
    recs2 = [_run(tmp_path, 30 + i, i % 2 == 0, {"summary": "unable to verify, but done"}, "") for i in range(10)]
    assert not M.giveup_signal(recs2, "finish")["enabled"]


def test_root_with_the_gate_keeps_the_verifier_rules(tmp_path):
    from pathlib import Path
    inc = tmp_path / "inc"
    M.C.new_candidate(inc, M.C.H0_ROOT)
    (inc / "bundle.json").write_text(json.dumps({"agent_loop": {"name": "default", "config": {"max_no_action": 3}},
                                                 "verifier": {"name": "default", "config": {}}}))
    r = M.giveup_root(inc, tmp_path / "g", root_loop=True)
    assert r is not None
    b = json.loads((Path(r) / "bundle.json").read_text())
    assert b["verifier"]["name"] == "giveup_gate" and b["verifier"]["config"]["base"] == "default"
    assert "agent_loop" not in b


# ---- v13 on an ending action (no finish tool): agent_loop/end_giveup

E = M._end_giveup_module()
SIG = {"tool": "run", "token": "close_episode"}


def test_end_gate_words_match_the_verifier_rule():
    assert E.GIVEUP.pattern == G.GIVEUP.pattern and E.GIVEUP.flags == G.GIVEUP.flags


def test_literals_in_reads_values_and_quoted_literals_in_code():
    lits = E.literals_in({"code": "x = 3\nservice.close_episode(status='fail', note=\"left over\")", "mode": "quick"})
    assert {"fail", "left over", "quick"} <= lits and "x = 3" not in lits


class _Env:
    def __init__(self):
        self.calls = []

    def step(self, tool, args):
        from benchmarks.common import StepResult
        self.calls.append((tool, args))
        return StepResult("ok", done="close_episode" in json.dumps(args))


class _Rec:
    def __init__(self, said=""):
        self.events, self.notes = [{"type": "llm", "content": said}], []

    def note(self, kind, **kw):
        self.notes.append((kind, kw))


def _spec(max_steps=30):
    from benchmarks.common import TaskSpec
    return TaskSpec("t", "b", "do it", "", [], finish_tool="", max_steps=max_steps)


def test_end_gate_holds_back_a_giving_up_ending_twice_then_runs_it():
    loop = E.EndGiveUp(None, SIG, literals=["fail"], refusals=2, min_left=10)
    env, rec = _Env(), _Rec()
    g = E._Gate(env, _spec(), loop, rec)
    end = {"code": "service.close_episode(status='fail')"}
    r1, r2 = g.step("run", end), g.step("run", end)
    assert not r1.done and r1.observation.startswith("Not executed") and "fail" in r1.observation and not r2.done
    assert g.step("run", end).done and env.calls == [("run", end)]
    assert [k for k, _ in rec.notes] == ["end_giveup", "end_giveup"]


def test_end_gate_reads_the_agents_last_words_and_lets_a_plain_ending_run():
    env = _Env()
    g = E._Gate(env, _spec(), E.EndGiveUp(None, SIG), _Rec(said="I couldn't find the record, so I stop here."))
    assert not g.step("run", {"code": "service.close_episode()"}).done  # the words alone
    env2 = _Env()
    g2 = E._Gate(env2, _spec(), E.EndGiveUp(None, SIG, literals=["fail"]), _Rec(said="Saved; all three updated."))
    assert g2.step("run", {"code": "service.close_episode(answer='ok')"}).done
    assert g2.step("run", {"code": "lookup(status='fail')"}).observation == "ok"  # not the ending call


def test_end_gate_lets_the_ending_run_near_the_step_budget():
    env = _Env()
    g = E._Gate(env, _spec(max_steps=12), E.EndGiveUp(None, SIG, literals=["fail"], min_left=10), _Rec())
    for _ in range(3):
        g.step("run", {"code": "lookup()"})
    assert g.step("run", {"code": "service.close_episode(status='fail')"}).done


def _end_run(tmp_path, i, task, success, code, said=""):
    p = tmp_path / f"e{i}.json"
    ev = [{"type": "llm", "content": said}, {"type": "step", "tool": "run", "args": {"code": "lookup()"}},
          {"type": "llm", "content": said}, {"type": "step", "tool": "run", "args": {"code": code}}]
    p.write_text(json.dumps({"events": ev, "outcome": {"stopped": "done"}}))
    return {"trajectory_path": str(p), "success": success, "task_id": task}


def test_fail_literals_and_signal_on_ending_calls(tmp_path):
    recs = [_end_run(tmp_path, i, f"t{i % 4}", False, "service.close_episode(status='fail')") for i in range(8)]
    recs += [_end_run(tmp_path, 20 + i, f"t{i}", True, f"service.close_episode(answer='v{i}')") for i in range(20)]
    recs += [_end_run(tmp_path, 50 + i, f"u{i}", False, "service.close_episode(answer='wrong')") for i in range(2)]
    lits = M.fail_literals(recs, SIG)
    assert lits == ["fail"]  # 'wrong' is in failed endings of only 2 tasks; answers of successful runs never count
    s = M.giveup_signal(recs, None, sig=SIG, lits=lits)
    assert s["flagged"] == 8 and s["fail_flagged"] == 1.0 and s["enabled"]
    assert not M.giveup_signal(recs, None, sig=SIG, lits=[])["enabled"]  # nothing flagged without the literal
    assert M.fail_literals(recs, None) == []


def test_end_root_wraps_the_loop_and_keeps_its_config(tmp_path):
    from pathlib import Path
    inc = tmp_path / "inc"
    M.C.new_candidate(inc, M.C.H0_ROOT)
    (inc / "bundle.json").write_text(json.dumps({"agent_loop": {"name": "default", "config": {"max_no_action": 3}}}))
    r = M.giveup_end_root(inc, tmp_path / "eg", SIG, ["fail"])
    assert r is not None
    b = json.loads((Path(r) / "bundle.json").read_text())
    assert b["agent_loop"]["name"] == "end_giveup" and b["agent_loop"]["config"]["base_config"] == {"max_no_action": 3}
    assert b["agent_loop"]["config"]["literals"] == ["fail"] and b["agent_loop"]["config"]["signature"] == SIG
    assert (Path(r) / "variants" / "agent_loop" / "end_giveup.py").exists()
