"""B4 I-34 TUTOR: a hint tried on a training run at a chosen call, against a plain resample of the same state."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from baselines import b4_diff as D
from baselines import b4_tutor as T


def _traj(tmp_path: Path, name: str, n: int, ok: bool, check: bool = False) -> str:
    ev = [{"type": "task", "instruction": "do the thing"}]
    for i in range(n):
        ev.append({"type": "llm", "content": f"thought {i}", "tool_calls": [{"name": "bash"}], "pt": 1, "ct": 1})
        if check and i == 1:  # an auxiliary call of the harness: not an agent call
            ev.append({"type": "llm", "check": "x", "content": "aux"})
        ev.append({"type": "step", "n": i + 1, "tool": "bash", "args": {"command": f"c{i}"}, "observation": f"o{i}"})
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"success": ok, "events": ev}))
    return str(p)


def _rec(path: str, task: str, ok: bool, passed: int = 0, failed: int = 1, **kw) -> dict:
    return {"task_id": task, "success": ok, "trajectory_path": path,
            "extra": {"eval_info": {"tests": {"passed": passed, "failed": failed}}}, **kw}


def test_the_hint_enters_at_the_fork_and_stays_at_its_position():
    ev = [{"type": "llm", "content": f"r{i}"} for i in range(5)]
    sent = []
    real = SimpleNamespace(chat=lambda msgs, tools=None, tag="", **kw: sent.append(msgs) or SimpleNamespace(content="new"))
    hist = lambda i: [{"role": "user", "content": "task"}] + [{"role": "tool", "content": f"o{j}"} for j in range(i)]  # noqa: E731
    ref = [D.req_hash(hist(i), None, {}) for i in range(5)]
    bl = D.DiffLLM(real, ev, ref, force_at=2, inject="HINT")
    got = [bl.chat(hist(i), tag="h:agent").content for i in range(4)]
    assert got == ["r0", "r1", "new", "new"] and bl.fork_call == 2
    # at the fork: the history as it was, then the hint; at the next call the hint keeps its place
    assert sent[0] == hist(2) + [{"role": "user", "content": "HINT"}]
    assert sent[1] == hist(2) + [{"role": "user", "content": "HINT"}] + hist(3)[3:]
    assert bl.inject_at == 3


def test_without_a_hint_the_fork_sends_the_harness_messages_unchanged():
    ev = [{"type": "llm", "content": f"r{i}"} for i in range(3)]
    sent = []
    real = SimpleNamespace(chat=lambda msgs, tools=None, tag="", **kw: sent.append(msgs) or SimpleNamespace(content="new"))
    m = lambda i: [{"role": "user", "content": f"m{i}"}]  # noqa: E731
    bl = D.DiffLLM(real, ev, [D.req_hash(m(i), None, {}) for i in range(3)], force_at=1)
    [bl.chat(m(i), tag="h:agent") for i in range(3)]
    assert sent == [m(1), m(2)] and bl.inject_at is None


def test_a_hint_never_reaches_a_replayed_call_or_an_auxiliary_one():
    ev = [{"type": "llm", "content": f"r{i}"} for i in range(4)]
    sent = []
    real = SimpleNamespace(chat=lambda msgs, tools=None, tag="", **kw: sent.append((tag, msgs)) or SimpleNamespace(content="x"))
    m = lambda i: [{"role": "user", "content": f"m{i}"}]  # noqa: E731
    bl = D.DiffLLM(real, ev, [D.req_hash(m(i), None, {}) for i in range(4)], force_at=2, inject="H")
    assert bl.chat(m(0), tag="h:agent").content == "r0" and bl.inject_at is None
    bl.chat(m(1), tag="h:agent")
    bl.chat(m(2), tag="h:agent")
    bl.chat(m(2), tag="h:agent:check")  # an auxiliary call of the harness after the fork: no hint
    assert sent[0][1][-1]["content"] == "H" and sent[1] == ("h:agent:check", m(2))


def test_calls_are_numbered_as_the_fork_counts_them(tmp_path):
    p = _traj(tmp_path, "a", 4, False, check=True)
    ev = json.loads(Path(p).read_text())["events"]
    calls = T.agent_calls(ev)
    assert len(calls) == 4 == len(D.DiffLLM(None, ev).saved)  # the auxiliary call is not an agent call
    assert [c["steps"][0]["args"]["command"] for c in calls] == ["c0", "c1", "c2", "c3"]
    r = T.render(calls)
    assert "[#0] model: thought 0" in r and "[#3]" in r and "-> o2" in r
    small = T.render(T.agent_calls(json.loads(Path(_traj(tmp_path, "b", 40, False)).read_text())["events"]),
                     max_chars=2500)
    assert "[#0]" in small and "[#39]" in small and "middle calls omitted" in small and len(small) < 3500


def test_choose_takes_never_solved_tasks_best_graded_run_first(tmp_path):
    recs = [_rec(_traj(tmp_path, "s", 3, True), "solved", True),
            _rec(_traj(tmp_path, "f", 3, False), "solved", False),          # a task with a solved run: skipped
            _rec(_traj(tmp_path, "a1", 3, False), "a", False, 1, 3),
            _rec(_traj(tmp_path, "a2", 3, False), "a", False, 2, 2),        # a's best run
            _rec(_traj(tmp_path, "b1", 3, False), "b", False, 3, 1),        # b is closer to success
            _rec(str(tmp_path / "missing.json"), "c", False, 1, 0),         # no trajectory file
            _rec(_traj(tmp_path, "d", 3, False), "d", False, error="boom")]
    got = T.choose(recs)
    assert [(x["task_id"], Path(x["trajectory_path"]).stem) for x in got] == [("b", "b1"), ("a", "a2")]
    assert len(T.choose(recs, n=1)) == 1


def test_parse_keeps_a_valid_call_and_cuts_the_message():
    assert T.parse('{"call": 2, "message": "check the output file", "why": "w"}', 4) == \
        {"call": 2, "message": "check the output file", "why": "w"}
    assert T.parse('```json\n{"call": 0, "message": "x"}\n```', 1)["call"] == 0
    assert T.parse('{"call": 4, "message": "x"}', 4) is None          # no such call
    assert T.parse('{"call": 1, "message": "  "}', 4) is None         # nothing to say
    assert T.parse('{"call": "two", "message": "x"}', 4) is None
    assert T.parse("no json here", 4) is None
    assert len(T.parse(json.dumps({"call": 1, "message": "y" * 5000}), 4)["message"]) == T.MSG_CHARS


def test_prompt_shows_the_run_and_the_share_and_ask_retries(tmp_path):
    src = _rec(_traj(tmp_path, "a", 3, False), "a", False, 1, 3)
    p, n = T.prompt(src)
    assert n == 3 and "25%" in p and "do the thing" in p and "[#2]" in p and "from 0 to 2" in p
    replies = iter(["not json", '{"call": 1, "message": "look again"}'])
    client = SimpleNamespace(chat=lambda msgs, tag="", **kw: SimpleNamespace(content=next(replies)))
    assert T.ask(client, src) == {"call": 1, "message": "look again", "why": "", "n_calls": 3}
    none = SimpleNamespace(chat=lambda msgs, tag="", **kw: SimpleNamespace(content="{}"))
    assert T.ask(none, src) is None


def test_forks_verdict_and_summary():
    src = {"task_id": "a", "trajectory_path": "p", "success": False}
    h, c = T.forks(src, {"call": 3, "message": "M"})
    assert h == {**src, "fork_at": 3, "inject": "M"} and c == {**src, "fork_at": 3} and "inject" not in src
    ok = {"success": True, "branched": True}
    no = {"success": False, "branched": True, "extra": {"eval_info": {"tests": {"passed": 1, "failed": 1}}}}
    v1 = T.verdict(ok, no)
    assert v1["validated"] and v1["better"] and v1["forked"] and v1["ctrl_score"] == 0.5
    v2 = T.verdict(no, ok)
    assert not v2["validated"] and v2["worse"]
    v3 = T.verdict({"success": False, "branched": False}, no)  # an unforkable source: not a pair
    s = T.summary([v1, v2, v3])
    assert s["pairs"] == 2 and s["unforked"] == 1 and s["validated"] == 1 and s["hint_solved"] == 1 \
        and s["ctrl_solved"] == 1 and s["better"] == 1 and s["worse"] == 1


def test_the_flag_is_off_by_default_and_run_diff_passes_the_hint():
    assert T.TUTOR is False or __import__("os").environ.get("B4_TUTOR") == "1"
    src = Path(D.__file__).read_text(encoding="utf-8")
    assert 'inject=src.get("inject")' in src


def test_stage2_rewrites_a_proven_hint_and_the_lessons_gate_decides(tmp_path):
    from baselines import b4_lessons as LS
    from baselines import b4_repertoire as B
    src = _rec(_traj(tmp_path, "a", 5, False), "task-alpha", False, 1, 3)
    hint = {"call": 3, "message": "the key is at offset 31457 in /data/x.bin"}
    p = T.gen_prompt(src, hint)
    assert "offset 31457" in p and "[#2]" in p and "[#3]" not in p  # the run up to the call, not past it
    assert "had not started" in T.gen_prompt(src, {"call": 0, "message": "m"})
    ins = ["do the thing with the Zorbex archive"] * 5
    linter = B.Linter(ins, ["task-alpha"], {"bash"})
    gate = lambda les: LS.gate(les, linter, ins, {"bash"})  # noqa: E731
    replies = iter(['{"when": "a search finds nothing", "do": "look at offset 31457"}',  # a long number: dropped
                    '{"when": "a search finds nothing", "do": "inspect the raw bytes before concluding"}'])
    c = SimpleNamespace(chat=lambda msgs, tag="", **kw: SimpleNamespace(content=next(replies)))
    g = T.generalize(c, src, hint, gate)
    assert g == {"when": "a search finds nothing", "do": "inspect the raw bytes before concluding",
                 "message": "When a search finds nothing: inspect the raw bytes before concluding"}
    leak = SimpleNamespace(chat=lambda msgs, tag="", **kw: SimpleNamespace(
        content='{"when": "x happens", "do": "open the Zorbex archive"}'))
    assert "entity" in T.generalize(leak, src, hint, gate)["dropped"]
