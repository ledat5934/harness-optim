"""I-104: the program of the pipeline that accompanies a whole run."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]

from baselines import b4_beside as BS  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import common as C  # noqa: E402
from benchmarks.common import StepResult, TaskSpec, run_with_env  # noqa: E402

HEAD = "def beside(event, task, steps, act, chat, chat_many, tools, left, memo):\n"


def tool(n):
    return {"type": "function", "function": {"name": n, "description": n, "parameters": {"type": "object", "properties": {"x": {"type": "string"}}}}}


class Env:
    """Solved when the last hand-in equals the number of `add` calls. `fin` False: the call `finish` is an ordinary tool whose result says done."""
    fin = True

    def __init__(self):
        self.count, self.said = 0, None

    def reset(self):
        return TaskSpec(task_id="t", benchmark="toy", instruction="count", initial_observation="", tools=[tool("add"), tool("finish")], guidance="",
                        finish_tool="finish" if self.fin else "", max_steps=6)

    def step(self, name, args):
        if name == "finish":
            self.said = args.get("x")
            return StepResult("handed in", done=True)
        self.count += 1
        return StepResult(f"now {self.count}")

    def evaluate(self):
        return self.said == str(self.count), {}

    def close(self):
        pass


class Open(Env):
    fin = False


class Model:
    """add, add, hands in 7; told "again" it hands in 2."""
    model = "toy"

    def __init__(self):
        self.asked, self.turns = [], 0

    def chat(self, msgs, tools=None, tag="", **kw):
        self.asked.append(msgs)
        if not tools:
            return NS(content="own", tool_calls=[], message={}, prompt_tokens=1, completion_tokens=1, cost=0.0, latency_s=0.0, raw={}, tag=tag)
        self.turns += 1
        name, x = ("add", "") if self.turns < 3 else ("finish", "2" if "again" in str(msgs[-1]["content"]) else "7")
        return NS(content=f"turn {self.turns}", tool_calls=[{"id": str(self.turns), "type": "function", "function": {"name": name, "arguments": json.dumps({"x": x})}}],
                  message={}, prompt_tokens=1, completion_tokens=1, cost=0.0, latency_s=0.0, raw={}, tag=tag)


@pytest.fixture(autouse=True)
def out(tmp_path, monkeypatch):
    import benchmarks.common as bc
    monkeypatch.setattr(bc, "TRAJ_DIR", tmp_path / "traj")


def go(tmp_path, body, env=Env, name="r"):
    root = BS.root_of(HEAD + body, tmp_path / name, C.H0_ROOT) if body else C.H0_ROOT
    h, m = G.Guarded(root), Model()
    r = run_with_env("toy", "t", env, h, m, run_tag=name)
    return r, h.last.meta["limits"], m


@pytest.mark.parametrize("env", [Env, Open])
def test_a_part_that_says_nothing_changes_nothing(tmp_path, env):
    r0, l0, m0 = go(tmp_path, "", env, "none")
    r1, l1, m1 = go(tmp_path, "    return None\n", env)
    assert not r1.error and (r0.success, r0.steps, l0["actions"], m0.asked) == (r1.success, r1.steps, l1["actions"], m1.asked) and not r1.success
    assert l1["beside_events"] == 4 and l1["beside_errors"] == 0  # start, two results, end


@pytest.mark.parametrize("env", [Env, Open])
def test_a_text_at_the_end_sends_the_agent_on(tmp_path, env):
    r, lim, m = go(tmp_path, "    if event == 'end' and not memo:\n        memo['x'] = 1\n        assert steps[-1]['ended'] and steps[-1]['args'] == {'x': '7'}\n        return 'again'\n", env)
    assert not r.error and r.success and lim["beside_go_on"] == 1 and m.turns == 4 and lim["beside_errors"] == 0


@pytest.mark.parametrize("env", [Env, Open])
def test_the_part_may_hand_in_itself_and_its_last_hand_in_stands(tmp_path, env):
    r, lim, m = go(tmp_path, "    if event == 'end':\n        act('finish', {'x': str(sum(s['tool'] == 'add' for s in steps))})\n", env)
    assert not r.error and r.success and m.turns == 3


def test_text_at_the_start_and_in_place_of_a_result_reaches_every_later_turn(tmp_path):
    r, lim, m = go(tmp_path, "    if event == 'start':\n        assert not steps and left == 6\n        return 'HELLO'\n    if event == 'result':\n        return 'RESULT ' + steps[-1]['text'] + steps[-1]['said']\n")
    turns = [str(a) for a in m.asked]
    assert all(t.count("HELLO") == 1 for t in turns) and "RESULT now 1turn 1" in turns[1] and "RESULT now 1turn 1" in turns[2] and lim["beside_errors"] == 0


def test_tool_calls_of_both_count_together_and_model_calls_are_limited(tmp_path, monkeypatch):
    monkeypatch.setattr(BS, "CALLS", 3)
    r, lim, m = go(tmp_path, "    if event == 'start':\n        got = [act('add') for _ in range(9)]\n        assert 'limit' in got[-1] and got[5] == 'now 6'\n        assert chat('a').content == 'own' and len(chat_many(['b', 'c'])) == 2\n        chat('d')\n")
    assert lim["actions"] == 6 and lim["beside_calls"] == 3 and "CallCap" in lim["beside_error"] and "in beside" in lim["beside_error"]


def test_a_part_that_raises_is_asked_again_and_a_gateway_fault_is_not_its_result(tmp_path):
    r, lim, m = go(tmp_path, "    1 / 0\n")
    assert not r.error and lim["beside_errors"] == 4 and "ZeroDivisionError" in lim["beside_error"]

    class LLMError(RuntimeError):
        pass

    class Down(Model):
        def chat(self, msgs, tools=None, **kw):
            if not tools:
                raise LLMError("down")
            return super().chat(msgs, tools, **kw)
    root = BS.root_of(HEAD + "    try:\n        chat('x')\n    except Exception:\n        pass\n", tmp_path / "g", C.H0_ROOT)
    assert run_with_env("toy", "t", Env, G.Guarded(root), Down(), run_tag="g").error.startswith("LLMError")


def test_what_the_agent_was_told_about_its_hand_in_stays_in_its_history(tmp_path):
    class Goes(Model):
        def chat(self, msgs, tools=None, tag="", **kw):
            r = super().chat(msgs, tools, tag, **kw)
            if "NOT YET" in str(msgs[-1]["content"]) and self.turns == 4:  # it works on before it hands in again
                r.tool_calls[0]["function"] = {"name": "add", "arguments": "{}"}
            return r
    root = BS.root_of(HEAD + "    if event == 'end' and not memo:\n        memo['x'] = 1\n        return 'NOT YET'\n", tmp_path / "r", C.H0_ROOT)
    m = Goes()
    run_with_env("toy", "t", Env, G.Guarded(root), m, run_tag="r")
    assert m.turns == 5 and "you were told: NOT YET" in str(m.asked[-1]) and "now 3" in str(m.asked[-1])


def test_mid_run_hand_in_by_the_part_ends_the_run(tmp_path):
    r, lim, m = go(tmp_path, "    if event == 'result':\n        act('finish', {'x': str(len(steps))})\n")
    assert r.success and m.turns == 1


def test_the_part_belongs_to_the_harness_and_check(tmp_path):
    root = BS.root_of(HEAD + "    return None\n", tmp_path / "r", C.H0_ROOT)
    assert BS.source(C.new_candidate(tmp_path / "child", root)) and BS.source(C.H0_ROOT) is None
    assert BS.check(HEAD + "    return None\n", P.IMPORTS) == "" and "beside" in BS.check("x = 1\n", P.IMPORTS)


def test_a_part_cannot_hang_a_run(tmp_path, monkeypatch):
    monkeypatch.setattr(BS, "TURNS", 50)
    with pytest.raises(RuntimeError, match="does not end"):
        BS.module(HEAD + "    while True:\n        pass\n")["beside"]("start", "", [], None, None, None, [], 5, {})
    assert BS.module(HEAD + "    n = 0\n    while n < 40:\n        n += 1\n    return str(n)\n")["beside"]("start", "", [], None, None, None, [], 5, {}) == "40"


def test_tool_calls_beyond_the_limit_end_the_event():
    task = TaskSpec(task_id="t", benchmark="toy", instruction="count", initial_observation="", tools=[], guidance="", finish_tool="finish", max_steps=2)
    part = BS.Beside(HEAD + "    while True:\n        act('add', {})\n", task, None, NS(model="toy"), NS(note=lambda *a, **k: None), lambda: 2)
    assert part.event("start") is None and part.n["errors"] == 1 and "used up" in part.n["error"]



def part(src, model):
    rec = NS(llm=lambda *a, **k: None, note=lambda *a, **k: None, step=lambda *a, **k: None, steps=0)
    return BS.Beside(HEAD + src, Env().reset(), Env(), model, rec, lambda: 0)


def test_malformed_messages_are_a_fault_of_the_part_not_of_the_gateway():
    """A batch of tuples once made the gateway answer 500 again and again, and the run was repeated as if the gateway were down."""
    m = Model()
    p = part("    chat_many([('hello', None)])\n", m)
    assert p.event("start") is None and not m.asked
    assert p.n["errors"] == 1 and "`messages` must be" in p.n["error"]


def test_messages_the_gateway_refuses_while_a_plain_question_works():
    class LLMError(Exception):
        pass

    class Odd(Model):
        def chat(self, msgs, **k):
            if msgs[0]["role"] == "odd" or self.down:
                raise LLMError("failed after 5 retries: HTTP 500: ")
            return super().chat(msgs, **k)
    m = Odd()
    m.down = False
    p = part("    chat([{'role': 'odd', 'content': 'x'}])\n", m)
    assert p.event("start") is None and "refuses these messages" in p.n["error"]
    m.down = True
    with pytest.raises(LLMError):   # the gateway itself is down: the run is repeated
        part("    chat('x')\n", m).event("start")
