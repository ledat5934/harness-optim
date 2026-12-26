"""B4 v14: metacognitive commit control (agent_loop/metacog): doubt signals, the ladder, the shared step budget."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

from benchmarks.common import StepResult, TaskSpec
from h0.protocols import Action, LoopOutcome, LoopState, Verdict

_ROOT = Path(__file__).resolve().parents[1] / "baselines" / "b4_variants"


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, _ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MC = _load("agent_loop/metacog.py", "_metacog")
GG = _load("verifier/giveup_gate.py", "_giveup_gate")


class _Rec:
    def __init__(self):
        self.events = []

    def note(self, kind, **kw):
        self.events.append({"type": kind, **kw})

    def step(self, tool, args, observation, **kw):
        self.events.append({"type": "step", "tool": tool, "args": args, "observation": observation})

    def llm(self, content):
        self.events.append({"type": "llm", "content": content})


class _Env:
    def __init__(self):
        self.calls = []

    def step(self, tool, args):
        self.calls.append((tool, args))
        return StepResult("ok", done=tool == "finish" or "complete_task" in str(args))


class _Accept:
    def check(self, task, action, state, env_done):
        return Verdict(True)


class _Script:
    """A fake agent loop: each attempt plays the next script, a list of ("call", tool, args) items. A finish goes
    through the verifier like H0's loop; an ending action is a plain env call whose `done` ends the attempt."""

    def __init__(self, scripts):
        self.scripts, self.seen = list(scripts), []

    def run(self, task, env, h, llm, rec):
        self.seen.append(task)
        state = LoopState(step=0, history=[{"role": "user", "content": task.instruction}])
        for tool, args in self.scripts.pop(0):
            if state.step >= task.max_steps:
                break
            rec.llm(str(args))
            state.history.append({"role": "assistant", "content": str(args)})
            if task.finish_tool and tool == task.finish_tool:
                v = h.verifier.check(task, Action(tool=tool, args=args), state, env_done=False)
                if not v.accept:
                    state.history.append({"role": "user", "content": v.feedback})
                    state.step += 1
                    continue
                env.step(tool, args)
                state.step += 1
                return LoopOutcome("finish", state.step, llm_calls=state.step)
            sr = env.step(tool, args)
            state.step += 1
            if sr.done:
                return LoopOutcome("done", state.step, llm_calls=state.step)
        return LoopOutcome("max_steps", state.step, llm_calls=state.step)


def _task(finish="finish", max_steps=25):
    return TaskSpec(task_id="t", benchmark="b", instruction="Do the task.", initial_observation="", tools=[],
                    finish_tool=finish, max_steps=max_steps)


def _h():
    return SimpleNamespace(verifier=_Accept())


LOW = {"answer": "Explanation: weak.\nExact Answer: X\nConfidence: 20%"}
HIGH = {"answer": "Explanation: found it.\nExact Answer: Y\nConfidence: 90%"}


def test_giveup_words_equal_the_verifier_gate():
    assert MC.GIVEUP.pattern == GG.GIVEUP.pattern


def test_doubt_signals():
    d = {"giveup": True, "conf_below": 50, "literals": ["fail"]}
    assert MC.doubt_hit(LOW, [], d) and MC.doubt_hit(HIGH, [], d) is None
    assert MC.doubt_hit({"summary": "done"}, ["I could not build it."], d)
    assert MC.doubt_hit({"code": "complete_task(status='fail')"}, [], d)
    assert MC.doubt_hit({"code": "complete_task(status='fail')"}, [], {"giveup": True}) is None
    assert MC.doubt_hit(LOW, [], {"giveup": True}) is None   # confidence only counts when it was learned
    assert MC.confidence(HIGH) == 90.0 and MC.confidence({"summary": "x"}) is None


def test_finish_ladder_diagnose_then_restart_then_commit_plain():
    inner = _Script([[("search", {}), ("finish", LOW), ("search", {}), ("finish", LOW)],
                     [("search", {}), ("finish", HIGH)]])
    env, rec = _Env(), _Rec()
    loop = MC.Metacog(inner, {"conf_below": 50}, diagnose=1, restarts=1, min_left=5)
    out = loop.run(_task(), env, _h(), None, rec)
    finishes = [a for t, a in env.calls if t == "finish"]
    assert finishes == [HIGH] and out.stopped == "finish" and out.steps == 6
    kinds = [e["type"] for e in rec.events if e["type"].startswith("metacog")]
    assert kinds == ["metacog_diagnose", "metacog_hold", "metacog_restart"]
    assert "Hand-off note" in inner.seen[1].instruction and inner.seen[1].max_steps == 25 - 4


class _Seen:
    """A base verifier that records the step and budget it is shown, and accepts."""

    def __init__(self):
        self.seen = []

    def check(self, task, action, state, env_done):
        self.seen.append((state.step, task.max_steps))
        return Verdict(True)


def test_base_rules_see_the_whole_task_after_a_restart():
    inner = _Script([[("search", {}), ("finish", LOW), ("search", {}), ("finish", LOW)],
                     [("search", {}), ("finish", HIGH)]])
    ver = _Seen()
    MC.Metacog(inner, {"conf_below": 50}, diagnose=1, restarts=1, min_left=5).run(
        _task(), _Env(), SimpleNamespace(verifier=ver), None, _Rec())
    # attempt 1 at its steps 1 and 3 (budget 25); attempt 2 at its step 1 = step 5 of the task, budget still 25
    assert ver.seen == [(1, 25), (3, 25), (5, 25)]


def test_all_attempts_doubted_commits_the_most_confident():
    mid = {"answer": "Exact Answer: Z\nConfidence: 40%"}
    inner = _Script([[("finish", mid), ("finish", mid)], [("finish", LOW), ("finish", LOW)]])
    env, rec = _Env(), _Rec()
    out = MC.Metacog(inner, {"conf_below": 50}, diagnose=1, restarts=1, min_left=5).run(_task(), env, _h(), None, rec)
    assert [a for t, a in env.calls if t == "finish"] == [mid] and out.stopped == "finish"
    assert any(e["type"] == "metacog_commit" for e in rec.events)


def test_no_restart_without_budget_the_doubted_commit_goes_through():
    inner = _Script([[("finish", LOW), ("finish", LOW)]])
    env, rec = _Env(), _Rec()
    MC.Metacog(inner, {"conf_below": 50}, diagnose=1, restarts=1, min_left=30).run(_task(), env, _h(), None, rec)
    assert [a for t, a in env.calls if t == "finish"] == [LOW]
    assert not any(e["type"] in ("metacog_hold", "metacog_restart") for e in rec.events)


def test_ending_action_refused_then_restarted_then_latest_commit():
    fail = {"code": "apis.supervisor.complete_task(status='fail')"}
    ok = {"code": "apis.supervisor.complete_task(answer='42')"}
    inner = _Script([[("execute_python", {"code": "x = 1"}), ("execute_python", fail), ("execute_python", fail)],
                     [("execute_python", ok)]])
    env, rec = _Env(), _Rec()
    loop = MC.Metacog(inner, {"giveup": True, "literals": ["fail"]},
                      signature={"tool": "execute_python", "token": "complete_task"}, min_left=5)
    out = loop.run(_task(finish="", max_steps=40), env, _h(), None, rec)
    ends = [a for t, a in env.calls if "complete_task" in a.get("code", "")]
    assert ends == [ok] and out.stopped == "done"


def test_plain_commits_and_disabled_doubt_are_untouched():
    inner = _Script([[("finish", HIGH)]])
    env = _Env()
    MC.Metacog(inner, {"conf_below": 50}).run(_task(), env, _h(), None, _Rec())
    assert env.calls == [("finish", HIGH)]
    inner = _Script([[("finish", LOW)]])
    env = _Env()
    MC.Metacog(inner, {}).run(_task(), env, _h(), None, _Rec())
    assert env.calls == [("finish", LOW)]


# ---- the pipeline side: which doubt signals are learned, and the harness that carries them

from baselines import b4_comp as M  # noqa: E402


def _saved(tmp, i, success, args, tool="finish", said=""):
    p = tmp / f"s{i}.json"
    ev = [{"type": "llm", "content": said}, {"type": "step", "tool": tool, "args": args}]
    p.write_text(json.dumps({"events": ev, "outcome": {"stopped": "finish"}}))
    return {"trajectory_path": str(p), "success": success}


def test_profile_learns_a_confidence_threshold_only_where_it_marks_failures(tmp_path):
    recs = [_saved(tmp_path, i, False, {"answer": f"Exact Answer: x\nConfidence: {20 + i}%"}) for i in range(8)]
    recs += [_saved(tmp_path, 20 + i, i % 4 != 0, {"answer": f"Exact Answer: y\nConfidence: {85 + i}%"})
             for i in range(8)]
    p = M.doubt_profile(recs, "finish", conf_min_fail=0.9)
    assert p["runs"] == 16 and p["confidence"]["stated"] == 16
    th = p["confidence"]["threshold"]
    assert th is not None and 30 <= th <= 80  # every commit under it failed; none of the confident ones are under it
    assert p["doubt"]["conf_below"] == th and p["on"] and not p["doubt"]["giveup"]
    # confidence stated by too few commits: no threshold
    few = recs[:3] + [_saved(tmp_path, 50 + i, i % 2 == 0, {"answer": "y"}) for i in range(10)]
    assert M.doubt_profile(few, "finish")["confidence"]["threshold"] is None


def test_profile_reads_give_up_words_after_a_newline(tmp_path):
    recs = [_saved(tmp_path, i, False, {"summary": "Done.\nCould not build the tool."}) for i in range(6)]
    recs += [_saved(tmp_path, 10 + i, i % 2 == 0, {"summary": "Built it and checked it."}) for i in range(10)]
    p = M.doubt_profile(recs, "finish")
    assert p["giveup"]["flagged"] == 6 and p["doubt"]["giveup"] and p["on"]


def test_profile_learns_failure_literals_on_an_ending_action(tmp_path):
    sig = {"tool": "run", "token": "close_episode"}
    recs = [_saved(tmp_path, i, False, {"code": "svc.close_episode(status='fail')"}, tool="run") for i in range(6)]
    recs += [_saved(tmp_path, 10 + i, i % 2 == 0, {"code": "svc.close_episode()"}, tool="run") for i in range(10)]
    p = M.doubt_profile(recs, None, sig, ["fail"])
    assert p["literals"]["admitted"] and p["doubt"]["literals"] == ["fail"] and p["on"]
    assert M.doubt_profile(recs, None, sig, [])["doubt"]["literals"] == []


def test_metacog_root_unwraps_the_v13_gates(tmp_path):
    inc = tmp_path / "inc"
    M.C.new_candidate(inc, M.C.H0_ROOT)
    (inc / "bundle.json").write_text(json.dumps({
        "agent_loop": {"name": "default", "config": {"max_no_action": 3}},
        "verifier": {"name": "giveup_gate", "config": {"base": "default", "base_config": {}}}}))
    doubt = {"giveup": True, "conf_below": 50, "literals": []}
    r = M.metacog_root(inc, tmp_path / "m", doubt, None)
    assert r is not None
    b = json.loads((Path(r) / "bundle.json").read_text())
    assert b["verifier"] == {"name": "default", "config": {}}
    al = b["agent_loop"]
    assert al["name"] == "metacog" and al["config"]["base"] == "default"
    assert al["config"]["base_config"] == {"max_no_action": 3} and al["config"]["doubt"] == doubt
    assert (Path(r) / "variants" / "agent_loop" / "metacog.py").exists()
    # an ending-action harness: end_giveup is replaced by the loop it wraps, and the signature is carried
    inc2 = tmp_path / "inc2"
    M.C.new_candidate(inc2, M.C.H0_ROOT)
    (inc2 / "bundle.json").write_text(json.dumps({"agent_loop": {"name": "end_giveup", "config": {
        "base": "default", "base_config": {"max_no_action": 2}, "signature": {"tool": "run", "token": "x"}}}}))
    r2 = M.metacog_root(inc2, tmp_path / "m2", {"giveup": True, "conf_below": None, "literals": ["fail"]},
                        {"tool": "run", "token": "x", "extra": 1})
    b2 = json.loads((Path(r2) / "bundle.json").read_text())
    assert b2["agent_loop"]["config"]["base_config"] == {"max_no_action": 2}
    assert b2["agent_loop"]["config"]["signature"] == {"tool": "run", "token": "x"}
