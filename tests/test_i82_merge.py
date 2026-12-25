"""I-82: the merge step (scripts/i82_merge.py) with made-up runs instead of model calls."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def Z(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i82_merge
    monkeypatch.setattr(i82_merge, "WS", tmp_path)
    (tmp_path / "b").mkdir()
    return i82_merge


def v(**share):
    return {m.replace("_", "+"): {str(t): [t < 10 * s] for t in range(10)} for m, s in share.items()}


def test_the_simpler_harness_wins_a_tie(Z):
    x = v(H0=.2, current=.5, current_tool=.5, current_tool_answer=.5)
    assert Z.order(x, x)[0] == "current"


def test_an_arm_goes_on_by_its_better_version_and_is_counted_once(Z):
    x = v(H0=.2, H0_answer=.9, current=.5, current_answer=.6, MR=.1, MR_answer=.1)
    assert Z.leaders(x, 2) == ["H0", "current"]


def fake(Z, monkeypatch, tmp_path, good):
    """Every arm solves the tasks below its number; the last step adds one task."""
    n = []
    monkeypatch.setattr(Z.C, "protocol_tasks", lambda *a: {"train": ("s", ["a training question"])})
    monkeypatch.setattr(Z.R, "unseen_ids", lambda b: [str(t) for t in range(10)])
    monkeypatch.setattr(Z, "parts", lambda b: ({"H0": tmp_path / "H0", "current": tmp_path / "cur"}, "tool code", "step code"))
    monkeypatch.setattr(Z, "arms_of", lambda b, bases, tool: {a: tmp_path / a for a in good})
    monkeypatch.setattr(Z.P, "memo_search", lambda b: None)
    monkeypatch.setattr(Z.T, "live", lambda s: None)
    monkeypatch.setattr(Z.I, "Meter", lambda m: type("X", (), {"used": 0})())
    for a in good:
        (tmp_path / a).mkdir()
        (tmp_path / a / Z.T.FILE).write_text("x")

    def evaluate(bench, split, ids, root, client, tag, out, workers, label):
        n.append((label["method"], label["k"], len(ids)))
        with open(out, "a") as f:
            for t in ids:
                bad = len(n) == 1 and t == "3"  # the gateway refuses one run of the first batch
                f.write(json.dumps({**label, "task_id": t, "success": int(t) < good[label["method"]] and not bad, "trajectory_path": f"{tag}/{t}",
                                    **({"error": "LLMError: the gateway"} if bad else {})}) + "\n")
    monkeypatch.setattr(Z.G, "evaluate", evaluate)
    monkeypatch.setattr(Z.A, "case", lambda r, f: {"path": r["trajectory_path"], "task": r["task_id"], "ok": r["success"], "m": r["method"]})

    class Judge:
        def __init__(self, *a):
            pass

        def all(self, src, cases, label, workers):
            return [{"key": k, "ok": c["ok"] or int(c["task"]) == good[c["m"]]} for k, c in cases.items()]
    monkeypatch.setattr(Z.K, "Judge", Judge)
    monkeypatch.setattr(Z.A, "root_of", lambda src, dest, parent: dest)
    return n


def test_merge_runs_all_arms_then_the_leaders_and_delivers_the_best(Z, monkeypatch, tmp_path, capsys):
    n = fake(Z, monkeypatch, tmp_path, {"H0": 2, "current": 5, "H0+tool": 3, "current+tool": 6})
    Z.merge("b")
    w = json.loads((tmp_path / "b" / "final.json").read_text())
    assert w["id"] == "current+tool+answer" and w["root"].endswith("roots/final") and w["arm_root"].endswith("current+tool")
    assert ("H0", 0, 1) in n  # the refused run was run again
    assert sum(k < Z.FIRST for _, k, _ in n) == 4 * Z.FIRST + 1 and {m for m, k, _ in n if k >= Z.FIRST} == {"current+tool", "current", "H0+tool"}
    before = len(n)
    Z.merge("b")
    assert len(n) == before  # a restart runs nothing again


def test_h0_is_delivered_when_no_part_helps(Z, monkeypatch, tmp_path):
    fake(Z, monkeypatch, tmp_path, {"H0": 5, "current": 5, "H0+tool": 4, "current+tool": 2})
    monkeypatch.setattr(Z, "parts", lambda b: ({"H0": tmp_path / "H0"}, "tool", None))
    Z.merge("b")
    assert json.loads((tmp_path / "b" / "final.json").read_text())["id"] == "H0"


def test_one_confirmation_serves_the_tool_and_the_merge(Z, monkeypatch, tmp_path, capsys):
    good = {"H0": 2, "H0+tool": 3, "current": 4, "current+tool": 6, "MR+tool": 9}
    n = fake(Z, monkeypatch, tmp_path, good)
    monkeypatch.setattr(Z.R, "WS", tmp_path / "i76")
    monkeypatch.setattr(Z.R, "confirm_ids", lambda b: ("s", [str(t) for t in range(10)]))
    monkeypatch.setattr(Z.R, "roots", lambda b: {a: tmp_path / a for a in good if a != "MR+tool"})
    (tmp_path / "i76/b/L").mkdir(parents=True)
    (tmp_path / "b/final.json").write_text(json.dumps({"id": "MR+tool", "root": "", "arm_root": str(tmp_path / "MR+tool")}))
    assert Z.confirm_file("b") == tmp_path / "b/confirm.jsonl"  # I-76 has nothing to confirm
    (tmp_path / "i76/b/L/final.json").write_text("{}")
    Z.confirm("b")
    assert {m for m, _, _ in n} == set(good) and {k for _, k, _ in n} == set(range(Z.CONFIRM_ROLLS))
    Z.analyse("b")
    assert "MR+tool - current: +50.0%" in capsys.readouterr().out
    monkeypatch.setattr(Z.R, "earlier", lambda b, base: {str(t): 0 for t in range(10)})
    monkeypatch.setattr(Z.R.I, "stats", lambda x: len(x))
    monkeypatch.setattr(Z.R.I, "limits", lambda r: {})
    Z.R.analyse("b")
    assert "current+tool - current: +20.0%" in capsys.readouterr().out  # the refused run and the fifth arm do not get in the way


def test_finalists_are_the_best_of_each_session_by_either_score(Z):
    x = lambda met, answer: {"met": met, "answer": answer}
    have = {"original": x(.4, .2), "s1t1": x(.5, .3), "s1t2": x(.6, .1), "s1t10": x(.55, .28), "s1t3": x(.3, .9), "s2t1": x(.4, .9), "s3t4": x(.41, .1)}
    assert Z.R.finalists(have) == ["s1t2", "s1t1", "s1t10", "s3t4"]  # by evidence, by answers, by the sum; at or below the original: out
