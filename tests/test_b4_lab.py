"""I-71: the laboratory of baselines/b4_lab.py: limits, milestone measurement, session bookkeeping."""
import json
import types

import pytest

from baselines import b4_lab as L
from baselines import b4_milestone as M
from benchmarks.common import Recorder, StepResult

SRC = '''def explore(task_text, act, ask, budget):
    out = [act("search", {"query": ask("q")}) for _ in range(5)]
    return act("finish", {"answer": "x"}) + out[-1]
'''


class _Env:
    n = 0

    def step(self, tool, args):
        self.n += 1
        return StepResult(f"doc {self.n}")


class _Llm:
    def chat(self, *a, **k):
        return types.SimpleNamespace(content="q", tool_calls=None, prompt_tokens=2, completion_tokens=1, cost=0.0)


def test_program_runs_under_the_limits_and_cannot_finish():
    env, rec, h = _Env(), Recorder("b", "t", "r"), L.LabHarness(SRC)
    task = types.SimpleNamespace(max_steps=3, finish_tool="finish", instruction="i", benchmark="b")
    out = h.run(task, env, _Llm(), rec)
    assert env.n == 3 and out.stopped == "explored" and h.last.meta["limits"]["refused"] == 2
    note = [e for e in rec.events if e["type"] == "lab_notes"][0]["text"]
    assert "not part of this phase" in note and "budget" in note


def _run(tmp_path, i, obs):
    p = tmp_path / f"{i}.json"
    p.write_text(json.dumps({"events": [{"type": "step", "tool": "search", "args": {}, "observation": o} for o in obs]}))
    return {"trajectory_path": str(p), "task_id": "t", "success": False, "steps": len(obs), "tokens": 10}


def test_measure_and_session_resume(tmp_path):
    ms = M.Milestone({"t": "Blue Harbor"}, "finish")
    rs = [_run(tmp_path, 0, ["x", "blue harbor"]), _run(tmp_path, 1, ["x"])]
    s = L.measure(rs, ms)
    assert s["reached"] == 0.5 and s["curve"]["1"] == 0 and s["curve"]["2"] == 0.5
    call = lambda n, a: types.SimpleNamespace(content="", tool_calls=[{"id": n, "function": {
        "name": n.split("_")[0] + "_" + n.split("_")[1], "arguments": json.dumps(a)}}])
    replies = [call("run_trial_1", {"name": "a", "idea": "b", "code": "x = 1"}),
               call("run_trial_2", {"name": "a", "idea": "b", "code": SRC}),
               call("show_run_3", {"trial": 1, "reached": False}),
               types.SimpleNamespace(content="learned", tool_calls=None)]
    seen = []
    client = types.SimpleNamespace(chat=lambda msgs, **k: (seen.append(json.dumps(msgs)), replies.pop(0))[1])
    ctx = {"brief": "b", "h0_line": "h", "max_steps": 3, "tool_text": "t"}
    args = (client, "b", ctx, 1, lambda src: None, lambda *a: (rs, s), ms, 2, {"re"}, tmp_path / "s.json")
    done = L.session(*args, runs_of=lambda i: rs)
    assert [t["i"] for t in done] == [1] and "does not define" in seen[1] and "never appeared" in seen[3]
    assert "harbor" not in seen[2].lower()  # the measured result never shows the reference
    assert L.session(*args, runs_of=lambda i: rs) == done and len(seen) == 4  # finished: nothing is asked again


def test_interrupted_trial_is_continued_not_asked_again(tmp_path):
    ms = M.Milestone({"t": "Blue Harbor"}, "finish")
    rs = [_run(tmp_path, 0, ["x"])]
    s = L.measure(rs, ms)
    call = {"id": "1", "function": {"name": "run_trial", "arguments": json.dumps({"name": "a", "idea": "b", "code": SRC})}}
    replies = [types.SimpleNamespace(content="", tool_calls=[call]), types.SimpleNamespace(content="learned", tool_calls=None)]
    client = types.SimpleNamespace(chat=lambda msgs, **k: replies.pop(0))
    ctx, ran = {"brief": "b", "h0_line": "h", "max_steps": 3, "tool_text": "t"}, []

    def run(i, name, idea, code):
        ran.append(code)
        if len(ran) == 1:
            raise RuntimeError("the machine went away")
        return rs, s
    args = (client, "b", ctx, 1, lambda src: None, run, ms, 2, {"re"}, tmp_path / "s.json")
    with pytest.raises(RuntimeError):
        L.session(*args, runs_of=lambda i: rs)
    assert len(L.session(*args, runs_of=lambda i: rs)) == 1 and ran == [SRC, SRC] and not replies
