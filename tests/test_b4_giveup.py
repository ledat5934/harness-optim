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
