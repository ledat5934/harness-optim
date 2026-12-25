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
