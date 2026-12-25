"""I-92: the second lap (scripts/i92_run.py) and the hooks it needs in the laboratory for complete runs."""
import json
import sys
import types
from pathlib import Path

import pytest

from baselines import b4_lab as LB
from baselines import b4_solve as S
from baselines import b4_tool as T
from baselines import common as C

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = "def solve(messages, act, chat, chat_many, tools, budget):\n    return 'x'\n"


@pytest.fixture
def L(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i92_run
    return i92_run


def test_a_program_is_put_into_the_harness_that_has_the_tool(tmp_path):
    start = T.root_of("def search(query, state, corpus, data):\n    return []\n", tmp_path / "start", C.H0_ROOT)
    r = S.root_of(PROGRAM, tmp_path / "r", start)
    assert (r / T.FILE).read_bytes() == (start / T.FILE).read_bytes()
    assert json.loads((r / "bundle.json").read_text())["agent_loop"]["name"] == S.NAME
    assert not (S.root_of(PROGRAM, tmp_path / "h0") / T.FILE).exists()  # without `start` it is H0, as before


def lap(L, tmp_path, used):
    x = object.__new__(L.Lap)
    x.d, x.lab_f, x.ids = tmp_path, tmp_path / "lab_runs.jsonl", ["a", "b"]
    x.h0 = [{"tokens": 10}] * 2 * L.BASE_ROLLS
    x.lab_f.write_text("".join(json.dumps({"s": s, "tokens": n}) + "\n" for s, n in used))
    return x


def test_the_capacity_of_a_session_is_counted_and_ends_it(L, monkeypatch, tmp_path):
    monkeypatch.setattr(L, "ALLOW", 100)
    x = lap(L, tmp_path, [(1, 50), (1, 35), (2, 10)])
    assert x.left(1) == 15 and x.full(1) and not x.full(2)  # one more pass of the starting point needs 20
    rs = [{"tokens": 30}, {"tokens": 30}]
    monkeypatch.setattr(L.W.Whole, "check", lambda self, code, s: rs)
    assert x.check("code", 2) == rs  # 60 of 90
    with pytest.raises(ValueError, match="does not count as a trial"):
        x.check("code", 1)


def test_a_session_without_capacity_ends_before_its_number_of_trials(tmp_path):
    call = {"id": "1", "function": {"name": "run_trial", "arguments": json.dumps({"name": "n", "idea": "i", "code": PROGRAM})}}
    said, ran = [], []

    def chat(msgs, **k):
        said.append(msgs[-1]["content"])
        return types.SimpleNamespace(content="learned", tool_calls=[call] if len(said) < 3 else [])

    def run(i, name, idea, code):
        ran.append(i)
        return [], {"success": 0, "runs": 1, "reached": 0, "if_reached": 0, "if_not": 0, "curve": {}, "actions": 1, "calls": 1, "errors": 0, "tokens": 5,
                    "left": 2e6}
    ctx = {"brief": "", "h0_line": "", "max_steps": 25, "tool_text": ""}
    done = LB.session(types.SimpleNamespace(chat=chat), "b", ctx, 9, lambda s: "", run, None, 35, {"json"}, tmp_path / "s.json", spec=S.Solve,
                      enough=lambda: bool(ran))
    assert ran == [1] and len(done) == 1 and "2.0 million are left for this session" in said[1] and said[2] == "no trials left"
    assert json.loads((tmp_path / "s.json").read_text())["over"]


def test_one_complete_trial_of_each_session_goes_on(L):
    t = lambda s, i, ok, reached=0.5, runs=35: {"s": s, "i": i, "stats": {"runs": runs, "success": ok, "reached": reached}}
    ts = [t(1, 1, .4), t(1, 2, .5, .6), t(1, 3, .5, .7), t(1, 4, .5, .7), t(2, 1, .9, runs=20), t(2, 2, .1), t(3, 1, 0.0)]
    assert [(x["s"], x["i"]) for x in L.finalists(ts, 35)] == [(1, 3), (2, 2)]


def test_the_merge_step_takes_the_second_lap_only_with_the_tool(L, monkeypatch, tmp_path):
    U = L.U
    monkeypatch.setattr(U, "WS", tmp_path / "i82")
    monkeypatch.setattr(U.T, "root_of", lambda src, dest, parent: dest)
    arms = U.arms_of("b", {"H0": tmp_path, U.LAP: tmp_path / "lap"}, "tool")
    assert set(arms) == {"H0", "H0+tool", U.LAP + "+tool"}


def test_the_readers_get_the_best_program_of_each_session_and_the_names_of_the_others(L):
    stats = {"runs": 35, "reached": .5, "if_reached": .5, "if_not": 0, "curve": {}, "actions": 4, "calls": 5, "errors": 0, "tokens": 9000, "left": 1e6}
    t = lambda s, i, ok: {"s": s, "i": i, "name": f"p{s}{i}", "idea": f"idea {s}{i}", "code": f"CODE{s}{i}", "stats": {**stats, "success": ok}}
    ts = [t(1, 1, .4), t(1, 2, .5), t(2, 1, .3)]
    x = L.notes(ts, 35)
    assert "CODE12" in x and "CODE21" in x and "CODE11" not in x and "p11: idea 11 -> solved 40%" in x
    assert "measured once" in x and "left for this session" not in x and "left" in ts[0]["stats"]


def test_choose_gives_more_rolls_to_the_leaders_of_the_first_and_a_tie_to_the_starting_point(L, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(L, "WS", tmp_path)
    d = tmp_path / "b" / "L"
    d.mkdir(parents=True)
    ts = [{"s": s, "i": 1, "stats": {"runs": 35, "success": .5, "reached": .5}} for s in range(1, 7)]
    (d / "lab.json").write_text(json.dumps({"all": ts}))
    for name, x in (("fit_ids", lambda: range(35)), ("start", lambda b: tmp_path)):
        monkeypatch.setattr(L, name, x)
    monkeypatch.setattr(L.C, "protocol_tasks", lambda *a: {"train": ("s", [])})
    monkeypatch.setattr(L.R, "unseen_ids", lambda b: list("abcdefghij"))
    monkeypatch.setattr(L.I, "Meter", lambda m: types.SimpleNamespace(used=0))
    monkeypatch.setattr(L.I, "stats", lambda rs: len(rs))
    monkeypatch.setattr(L.U.M, "clean", lambda rows: {(r["method"], r["k"], r["task_id"]): r for r in rows})
    good = {L.BASE: 3, "s1t1+tool": 1, "s2t1+tool": 5, "s3t1+tool": 4, "s4t1+tool": 2, "s5t1+tool": 6, "s6t1+tool": 0}

    def rolls(bench, split, ids, arms, ks, out, tag, client):
        with open(out, "a") as f:
            for k in ks:
                for a in arms:
                    for j, t in enumerate(ids):
                        f.write(json.dumps({"method": a, "k": k, "task_id": t, "success": j < good[a]}) + "\n")
    monkeypatch.setattr(L.U, "rolls", rolls)
    L.choose("b")
    out = capsys.readouterr().out
    assert json.loads((d / "final.json").read_text())["id"] == "s5t1"
    assert [out.split(f"{a}: ")[1].split()[0] for a in ("s2t1+tool", "s4t1+tool", L.BASE)] == ["30", "10", "30"]
    (d / "unseen.jsonl").unlink()
    good.update({a: 3 for a in good})
    L.choose("b")
    assert "no program beats the starting point" in capsys.readouterr().out


def test_a_session_sees_runs_of_its_starting_point_and_some_sessions_see_pairs(L, monkeypatch, tmp_path):
    x = lap(L, tmp_path, [])
    row = lambda t, k, ok: {"task_id": t, "k": k, "success": ok, "trajectory_path": f"{t}{k}", "tokens": 1}
    x.h0 = [row("a", 0, False), row("a", 1, True), row("a", 2, False), *(row("b", k, True) for k in range(3))]
    x.ms = None
    monkeypatch.setattr(L.LB, "transcript", lambda r, ms, n: f"<{r['trajectory_path']}>")
    assert [(a["trajectory_path"], b["trajectory_path"]) for a, b in x.pairs()] == [("a0", "a1")]
    assert "show_pair" not in x.told(1) and "n is 1 to 1" in x.told(2) and "one of its 6 runs" in x.told(1)
    assert x.seen(1)["more"] == [] and x.seen(1)["zero"] == x.h0
    (tool, f), = x.seen(2)["more"]
    assert tool["function"]["name"] == "show_pair" and f({"n": 2}) == "n is 1 to 1"
    said = f({"n": 1})
    assert said.index("<a0>") < said.index("<a1>") and "the wrong run" in said


def test_trial_zero_and_further_tools_in_a_session(monkeypatch, tmp_path):
    call = lambda i, name, **a: {"id": str(i), "function": {"name": name, "arguments": json.dumps(a)}}
    turns = [[call(i, "show_run", trial=0, kind="solved") for i in range(LB.ZERO_SHOWS + 1)], [call(9, "look", n=3)], []]
    said, offered = [], []

    def chat(msgs, tools=None, **k):
        offered.append([t["function"]["name"] for t in tools])
        said[:] = [m["content"] for m in msgs if m["role"] == "tool"]
        return types.SimpleNamespace(content="", tool_calls=turns[len(offered) - 1])
    monkeypatch.setattr(LB, "transcript", lambda *a: "text")
    look = {"type": "function", "function": {"name": "look"}}
    ctx = {"brief": "", "h0_line": "", "max_steps": 25, "tool_text": ""}
    LB.session(types.SimpleNamespace(chat=chat), "b", ctx, 1, lambda s: "", None, None, 35, {"json"}, tmp_path / "s.json", spec=S.Solve,
               enough=lambda: True, zero=[{"success": True}], more=[(look, lambda a: f"n={a['n']}")])
    assert offered[0] == ["run_trial", "show_run", "look"]
    assert said[:LB.ZERO_SHOWS] == ["text"] * LB.ZERO_SHOWS and "at most 6 transcripts of trial 0" in said[LB.ZERO_SHOWS] and said[-1] == "n=3"
