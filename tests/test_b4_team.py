"""I-73: programs of I-72 used together by a new program (baselines/b4_team.py)."""
import json

from baselines import b4_bigmove as G
from baselines import b4_lab as LB
from baselines import b4_team as T
from benchmarks.common import Recorder, TaskSpec
from tests.test_b4_solve import TOOL, _Env, _Llm

A = '''def solve(messages, act, chat, chat_many, tools, budget):
    act("search", {"query": chat(messages).content})
    act("search", {"query": "again"})
    return "from a"
'''
BAD = '''def solve(messages, act, chat, chat_many, tools, budget):
    raise ValueError("no")
'''
TEAM = '''def solve(messages, programs, act, chat, chat_many, tools, budget):
    x, y = programs["a"](), programs["bad"]()
    programs["a"]()
    act("search", {"query": "mine"})
    chat("q")
    return f"{x.answer}|{len(x.steps)}|{x.steps[0]['tool']}|{y.answer}|{budget}"
'''


def _run(root, budget):
    env, rec = _Env(), Recorder("b", "t", "r")
    task = TaskSpec(task_id="t", benchmark="b", instruction="i", initial_observation="", tools=[TOOL("search", "query"), TOOL(
        "finish", "answer")], guidance="", finish_tool="finish", max_steps=25)
    h = G.Guarded(root, budget)
    return env, rec, h, h.run(task, env, _Llm(), rec)


def test_live_team_runs_the_programs_with_limits_of_their_own(tmp_path):
    root = T.root_of(TEAM, tmp_path / "r", {"a": A, "bad": BAD}, (1, 5), 2)
    env, rec, h, out = _run(root, T.whole((1, 5), 2))
    assert out.final_answer == "from a|1|search||1"          # the second search of `a` exceeds its own limit
    assert [c[1].get("query") for c in env.calls[:-1]] == ["q", "mine"] and env.calls[-1][0] == "finish"
    assert h.last.meta["limits"]["calls"] == 2
    ev = [e for e in rec.events if e["type"] == "program"]
    assert [(e["name"], e["answer"]) for e in ev] == [("a", "from a"), ("bad", "")] and "ValueError" in ev[1]["error"]


def test_member_cap(tmp_path):
    import pytest
    root = T.root_of(TEAM, tmp_path / "r", {"a": A, "bad": BAD}, (5, 5), 1)
    with pytest.raises(RuntimeError, match="more than 1 programs"):
        _run(root, T.whole((5, 5), 1))


def test_laboratory_replays_stored_runs_and_measures_what_was_available(tmp_path):
    store = {"t": {"a": [], "bad": []}}
    for n in ("a", "bad"):
        for k in range(2):
            p = tmp_path / f"{n}{k}.json"
            p.write_text(json.dumps({"outcome": {"final_answer": f"{n}{k}"}, "events": [
                {"type": "step", "tool": "search", "args": {}, "observation": "doc"},
                {"type": "step", "tool": "finish", "args": {}, "observation": ""}]}))
            store["t"][n].append(str(p))
    (tmp_path / "store.json").write_text(json.dumps(store))
    seen = set()
    for roll in (0, 1):
        root = T.root_of(TEAM, tmp_path / f"r{roll}", {"a": A, "bad": BAD}, (1, 5), 2, tmp_path / "store.json", roll)
        env, rec, h, out = _run(root, T.whole((1, 5), 2))
        assert [c[0] for c in env.calls] == ["search", "finish"]   # only the new part calls tools
        seen.add(out.final_answer.split("|")[0])
        assert out.final_answer.split("|")[1] == "1"
    assert seen == {"a0", "a1"}                                    # another roll draws another stored run
    f = tmp_path / "traj.json"
    f.write_text(json.dumps({"events": rec.events}))
    path = next(e["path"] for e in rec.events if e["type"] == "program")
    r = {"trajectory_path": str(f), "task_id": "t", "success": False, "composer_meta": {"limits": {"actions": 1, "calls": 1}}}
    m = T.measure([dict(r)], {path})
    assert m["available"] == 1 and m["if_available"] == 0 and m["used"] == {"a": 1, "bad": 1}
    pick = T.picker({path})
    assert pick([dict(r)], {"kind": "missed"}, None) and not pick([dict(r)], {"kind": "none"}, None)
    assert "solved 0.0% of 1 runs" in T.line(m)
    r2 = {**r, "success": True}
    assert "ITS ANSWER: a" in LB.transcript(r2, None)


def test_prompt_and_check():
    ok = lambda s: None
    assert T.check(TEAM, ok) == "" and "must take" in T.check(A, ok)
    runs = {"a": [{"task_id": "t", "success": True}, {"task_id": "u", "success": False}], "b": [{"task_id": "t", "success": True}]}
    text = T.members_text({n: {"idea": "i", "code": "x = {1: 2}"} for n in runs}, runs)
    assert "Solves 50% of its runs; 0% of the tasks" in text and "50% of the tasks." in text.splitlines()[-1]
    p = T.spec(set(), text, 3, 5).prompt.format(code="", old_steps=1, brief="", h0="", max_steps=1, max_calls=1, tools="",
                                             max_literal=1, imports="", n_tasks=1, trials=1, shows=1, se=.1, extra="")
    assert "x = {1: 2}" in p and "At most 5 different programs" in p and '"missed"' in p and "one of the programs it ran" in p
    assert "milestone" not in p.split("## The programs you can use")[1]


def _store(right):
    """right(program, task, run) -> bool"""
    store = {f"t{i}": {m: [f"{m}/{i}/{k}" for k in range(3)] for m in "abcd"} for i in range(40)}
    return store, {p for i in range(40) for m in "abcd" for k, p in enumerate(store[f"t{i}"][m]) if right(m, i, k)}


def test_a_laboratory_for_teams_opens_only_for_programs_that_solve_different_tasks():
    g = T.gap(*_store(lambda m, i, k: i % 4 == "abcd".index(m)))   # each solves its own quarter, always
    assert g["open"] and g["team"] > 0.6 and g["copies"] < 0.35
    g = T.gap(*_store(lambda m, i, k: i % 4 == 0))                  # all solve the same quarter
    assert not g["open"] and g["team"] == g["copies"]
    import random
    rng = random.Random(1)
    luck = {(m, i, k): rng.random() < .3 for m in "abcd" for i in range(40) for k in range(3)}
    g = T.gap(*_store(lambda m, i, k: luck[m, i, k]))              # luck only: three runs of one do as well
    assert not g["open"]
    store, good = _store(lambda m, i, k: k == 0)
    assert T.union(store, good, ["a"], ["t0"]) == 1 / 3 or abs(T.union(store, good, ["a"], ["t0"]) - 1 / 3) < 1e-9
    assert T.union(store, good, ["a", "a", "a"], ["t0"]) == 1.0
