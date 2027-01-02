"""I-72: complete runs written by the laboratory agent (baselines/b4_solve.py)."""
import json
import types

from baselines import b4_bigmove as G
from baselines import b4_milestone as M
from baselines import b4_solve as S
from benchmarks.common import Recorder, StepResult, TaskSpec

SRC = '''def solve(messages, act, chat, chat_many, tools, budget):
    seen = [act("search", {"query": r.content}) for r in chat_many(["a", "b"]) + [chat(messages)]]
    assert [t["function"]["name"] for t in tools] == ["search"]
    return f"{len(seen)} {budget} {seen[-1][:4]} {act('finish', {})[:10]}"
'''
TOOL = lambda n, a: {"type": "function", "function": {"name": n, "description": "", "parameters": {
    "type": "object", "properties": {a: {"type": "string"}}}}}


class _Env:
    def __init__(self):
        self.calls = []

    def step(self, tool, args):
        self.calls.append((tool, args))
        return StepResult("doc", done=tool == "finish")


class _Llm:
    model = "m"

    def chat(self, *a, **k):
        return types.SimpleNamespace(content="q", tool_calls=None, prompt_tokens=2, completion_tokens=1, cost=0.0)


def _run(tmp_path, src, budget):
    root = S.root_of(src, tmp_path / "r")
    env, rec = _Env(), Recorder("b", "t", "r")
    task = TaskSpec(task_id="t", benchmark="b", instruction="i", initial_observation="", tools=[TOOL("search", "query"), TOOL(
        "finish", "answer")], guidance="", finish_tool="finish", max_steps=25)
    h = G.Guarded(root, budget)
    out = h.run(task, env, _Llm(), rec)
    return env, rec, h, out


def test_program_becomes_a_harness_and_the_budget_holds(tmp_path):
    env, rec, h, out = _run(tmp_path, SRC, (2, 10))
    assert [c[0] for c in env.calls] == ["search", "search", "finish"]  # the third search is refused by the budget
    assert env.calls[-1][1] == {"answer": out.final_answer} and out.final_answer.startswith("3 2 The ")
    assert h.last.meta["limits"] == {"actions": 2, "refused": 1, "calls": 3, "tokens": 9}
    assert sum(e["type"] == "llm" for e in rec.events) == 3


def test_model_call_cap_stops_the_run(tmp_path):
    import pytest
    with pytest.raises(G.CallCap):
        _run(tmp_path, SRC, (5, 2))


def test_check_and_measure_and_prompt(tmp_path):
    ok = lambda src: None
    assert S.check(SRC, ok) == "" and "solve" in S.check("x = 1", ok) and "syntax" in S.check("def solve(:", lambda s: compile(s, "", "exec") and None)
    ms = M.Milestone({"t": "Blue Harbor"}, "finish")
    rs = []
    for i, (obs, good) in enumerate([("blue harbor", True), ("blue harbor", False), ("x", False)]):
        p = tmp_path / f"{i}.json"
        p.write_text(json.dumps({"events": [{"type": "step", "tool": "search", "args": {}, "observation": obs}]}))
        rs.append({"trajectory_path": str(p), "task_id": "t", "success": good, "steps": 1, "tokens": 1})
    m = S.measure(rs, ms)
    assert m["success"] == 0.3333 and m["reached"] == 0.6667 and m["if_reached"] == 0.5
    assert [len(S.pick(rs, {"kind": k}, ms)) for k in ("solved", "reached", "never")] == [1, 1, 1]
    text = S.PROMPT.format(code="", old_steps=1, brief="", h0="", max_steps=1, max_calls=1, tools="", max_literal=1,
                           imports="", n_tasks=1, trials=1, shows=1, se=.1, extra="")
    assert '{"id": ..., "function": {"name": ..., "arguments": "<JSON text>"}}' in text


def test_broken_check_runs():
    ok, no = {"extra": {"eval_info": {"status": "completed"}}}, {"extra": {"eval_info": {"status": "no_answer"}}}
    assert S.broken([ok, ok, ok, no]) == "" and "2 returned an empty" in S.broken([ok, ok, no, no])
    assert "boom" in S.broken([ok, ok, no, {"error": "boom", "extra": {"eval_info": {}}}])


def test_empty_replies_are_counted_and_reported(tmp_path):
    class Silent(_Llm):
        def chat(self, *a, **k):
            return types.SimpleNamespace(content="", tool_calls=None, prompt_tokens=0, completion_tokens=0, cost=0.0)
    stats = {"actions": 0, "refused": 0, "calls": 0, "tokens": 0}
    _, llm = G._limits(_Env(), Silent(), types.SimpleNamespace(max_steps=5, finish_tool="finish"), stats)
    llm.chat([])
    assert stats["empty"] == 1
    s = {"success": 0, "runs": 1, "reached": 0, "if_reached": 0, "if_not": 0, "curve": {}, "actions": 1, "calls": 3, "errors": 0}
    assert "2.0 of them came back with no text" in S.line({**s, "empty": 2.0}) and "of them" not in S.line(s)
    assert "a run ends only when `solve` returns" in S.PROMPT
