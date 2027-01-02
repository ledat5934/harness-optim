"""B4 v12: the end-of-episode review for benchmarks whose episodes end through an environment action."""
import json
from pathlib import Path

from baselines import b4_comp as M
from baselines.b4_variants.agent_loop.end_review import EndReview, _Gate
from benchmarks.common import StepResult, TaskSpec


def _traj(tmp: Path, name: str, stopped: str, calls: list[tuple[str, dict]]) -> dict:
    ev = [{"type": "step", "n": i, "tool": t, "args": a, "observation": ""} for i, (t, a) in enumerate(calls)]
    p = tmp / f"{name}.json"
    p.write_text(json.dumps({"outcome": {"stopped": stopped}, "events": ev}))
    return {"trajectory_path": str(p)}


def test_end_signature_is_the_identifier_only_the_ending_calls_share(tmp_path):
    recs = [_traj(tmp_path, f"r{i}", "done", [("run", {"code": f"lookup_items(page={i})"}),
                                               ("run", {"code": f"save_note({i})"}),
                                               ("run", {"code": f"x = {i}\nservice.close_episode(answer=x)"})])
            for i in range(6)]
    sig = M.end_signature(recs)
    assert sig["tool"] == "run" and sig["token"] == "close_episode" and sig["share"] == 1.0


def test_end_signature_is_none_when_runs_end_by_a_finish_tool_or_too_few_end(tmp_path):
    fin = [_traj(tmp_path, f"f{i}", "finish", [("search", {"q": "a"}), ("finish", {"answer": "b"})]) for i in range(8)]
    assert M.end_signature(fin) is None
    few = [_traj(tmp_path, f"d{i}", "done", [("run", {"code": "close_episode()"})]) for i in range(3)]
    assert M.end_signature(few) is None


class _Env:
    def __init__(self):
        self.calls = []

    def step(self, tool, args):
        self.calls.append((tool, args))
        return StepResult("ok", done="close_episode" in json.dumps(args))


class _Rec:
    def __init__(self):
        self.notes = []

    def note(self, kind, **kw):
        self.notes.append(kind)


def _task(max_steps=30, finish=""):
    return TaskSpec("t", "b", "do it", "", [], finish_tool=finish, max_steps=max_steps)


def test_gate_holds_back_the_first_ending_call_only():
    loop = EndReview(None, {"tool": "run", "token": "close_episode"})
    env, rec = _Env(), _Rec()
    g = _Gate(env, _task(), loop, rec)
    assert g.step("run", {"code": "lookup()"}).observation == "ok"
    held = g.step("run", {"code": "close_episode()"})
    assert not held.done and held.observation.startswith("Not executed")
    assert g.step("run", {"code": "close_episode()"}).done
    assert [a["code"] for _, a in env.calls] == ["lookup()", "close_episode()"] and rec.notes == ["end_review"]


def test_gate_lets_the_ending_through_near_the_step_budget():
    loop = EndReview(None, {"tool": "run", "token": "close_episode"}, min_left=3)
    env = _Env()
    g = _Gate(env, _task(max_steps=5), loop, _Rec())
    g.step("run", {"code": "a()"})
    assert g.step("run", {"code": "close_episode()"}).done  # second call, 5 - 3 = 2 not below: no review


def test_end_review_is_the_inner_loop_unchanged_with_a_finish_tool_or_no_signature():
    class Inner:
        def run(self, task, env, h, llm, rec):
            return env

    env = _Env()
    assert EndReview(Inner(), {"tool": "finish", "token": "finish"}).run(_task(finish="finish"), env, None, None, None) is env
    assert EndReview(Inner(), None).run(_task(), env, None, None, None) is env
    assert isinstance(EndReview(Inner(), {"tool": "run", "token": "close_episode"}).run(_task(), env, None, None, _Rec()),
                      _Gate)
