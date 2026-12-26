"""I-78: an agent writes checkpoints of a run; a program decides which are true (baselines/b4_lossmap.py)."""
import json
import types

import pytest

from baselines import b4_lossmap as M


def _rows(n=6):
    """per task: a solved run, one lost at checkpoint 1, one that passes both and fails"""
    return [{"task": t, "ok": ok, "cp": cp} for t in range(n) for ok, cp in ((True, [True, True]), (False, [False, False]), (False, [True, True]))]


def test_judge_locates_and_values():
    s = M.judge(_rows(), ["a", "b"], ["tool", "loop"])
    a, b = s["checkpoints"]
    assert a["valid"] and a["solved_pass"] == 1 and a["gain"] == .5 and a["lost"] == round(1 / 3, 4) and a["after"] == .5
    assert b["valid"] and b["lost"] == 0  # its runs were already lost at the first
    assert s["located"] == round(1 / 3, 4) and s["failed"] == round(2 / 3, 4)
    assert s["value"] == {"tool": round(1 / 6, 4), "loop": 0.0, "last": round(1 / 3, 4)} and s["top"] == "last"


def test_a_false_checkpoint_locates_nothing():
    rows = [{**r, "cp": [i % 2 == 0, r["cp"][0]]} for i, r in enumerate(_rows())]  # the first is a coin
    s = M.judge(rows, ["coin", "true"], ["loop", "tool"])
    assert [c["valid"] for c in s["checkpoints"]] == [False, True]
    assert s["value"]["loop"] == 0 and s["located"] == round(1 / 3, 4)  # those the coin took are located by the next one
    everyone = M.judge([{**r, "cp": [True]} for r in _rows()], ["all pass"], ["tool"])
    assert not everyone["checkpoints"][0]["valid"] and everyone["value"]["last"] == round(2 / 3, 4)


SRC = '''NAMES = ["saw it"]
PARTS = ["tool"]
def checkpoints(run, others):
    assert "ok" not in run and "submitted" not in run and all("ok" in o for o in others) and len(others) == 2
    run["steps"].clear() if False else None
    return [any("x" in s["text"] for s in run["steps"])]
'''


def _file(tmp_path):
    f = tmp_path / "runs.json"
    f.write_text(json.dumps([{"task": t, "ok": ok, "submitted": None, "steps": [{"text": x}]} for t in range(5) for ok, x in ((True, "x"), (False, ""), (False, "x"))]))
    return f


def test_measure_in_its_own_process(tmp_path):
    f = _file(tmp_path)
    s = M.measure(SRC, f)
    assert s["valid"] == 1 and s["top"] == "last" and "VALID" in M.text(s)
    assert "same length" in M.measure("NAMES=['a']\nPARTS=[]\ndef checkpoints(r, o): return [True]", f)["refused"]
    assert "KeyError" in M.measure(SRC.replace('return [', 'return [run["ok"] or '), f)["refused"]  # the outcome cannot be read
    assert M.program("study", "print(len(runs)); 1/0", f)["text"] == "15\n\nZeroDivisionError: division by zero"


def test_session(tmp_path, monkeypatch):
    call = lambda n, **a: {"id": n, "function": {"name": n, "arguments": json.dumps(a)}}
    monkeypatch.setattr(M, "MAPS", 1)
    replies, n = [[call("study", code="print(1)")], [call("measure_map", name="m", code="bad"), call("measure_map", name="m", code=SRC)], None], [0]

    def chat(msgs, **k):
        n[0] += 1
        return types.SimpleNamespace(content="ok", tool_calls=replies[n[0] - 1])
    ctx = {"tools": "", "n_runs": 1, "n_tasks": 1, "solved": .5, "reference": "", "imports": ""}
    run = lambda: M.session(types.SimpleNamespace(chat=chat), "b", ctx, _file(tmp_path), lambda c, final: "bad code" if c == "bad" else "", tmp_path / "l")
    assert [m["stats"]["valid"] for m in run()] == [1] and n[0] == 3 and len(run()) == 1 and n[0] == 3


@pytest.mark.parametrize("word", ["evidence", "retriev", "document", "contains", "answer appears", "found the", "verif", "search", "api", "test suite", "shell"])
def test_prompt_names_no_checkpoint(word):
    assert word not in M.PROMPT.lower()
