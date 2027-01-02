"""I-100: which runs count, which tasks the search is measured on, and the early stop."""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "scripts")]


@pytest.fixture()
def R(monkeypatch):
    monkeypatch.setenv("I69_ROUNDS", os.environ.get("I69_ROUNDS", "6-0-0,3-2-1"))
    import i100_run
    return i100_run


def row(t, ok, k=0, cand="a", error=None):
    return {"cand": cand, "k": k, "task_id": t, "success": ok, "error": error}


def test_spoiled_runs_are_made_again_and_the_first_good_one_counts(R):
    rows = [row("t", False, error="LLMError: 503"), row("u", False, error="RuntimeError: No such container: x"), row("t", True), row("t", False), row("v", False, error="CallCap: more"),
            row("w", False, error="ChunkedEncodingError: Connection broken"), row("w", True),
            row("x", False, error="RuntimeError: the container was gone before the grading ended")]   # every error the grading raises for this machine's sake
    got = {(r["task_id"], r["success"]) for r in R.clean(rows)}
    assert got == {("t", True), ("v", False), ("w", True)}  # a harness that fails by itself has failed


def test_tasks_every_stored_run_solves_are_left_out(R):
    assert R.telling([row("a", True), row("a", True), row("b", True), row("b", False), row("c", False)]) == {"b", "c"}


def test_the_search_stops_after_the_first_round_without_a_clear_leader(R, monkeypatch, capsys):
    calls = []

    class S(R.Search):
        def __init__(self, best):
            self.ids, self.h0, self.best = ["a"], [row("a", True), row("b", False)], best
            self.client = self.runner = type("C", (), {"used": 0})()

        def run(self):
            calls.append(len(R.I.ROUNDS))

        def leader(self):
            return self.best, R.I.acc(self.h0)
    monkeypatch.setattr(R.I, "ROUNDS", [(6, 0, 0), (3, 2, 1)])
    S(0.54).go()
    assert calls == [1] and "stopped after round 1" in capsys.readouterr().out
    monkeypatch.setattr(R.I, "ROUNDS", [(6, 0, 0), (3, 2, 1)])
    calls.clear()
    S(0.55).go()
    assert calls == [1, 2]


def test_a_tie_goes_to_the_earlier_candidate_not_to_the_cheaper_one(R, tmp_path, monkeypatch):
    s = R.Search.__new__(R.Search)
    s.ms, s.cards_f, s.runs_f = None, tmp_path / "c.jsonl", tmp_path / "r.jsonl"
    s.cards_f.write_text("".join(json.dumps({"id": i, "root": "x"}) + "\n" for i in ("a", "b", "c")))
    traj = tmp_path / "t.json"
    traj.write_text("{}")
    more = {"trajectory_path": str(traj), "steps": 1}
    s.runs_f.write_text("".join(json.dumps({**row("t", ok, cand=c), "tokens": n, **more}) + "\n" for c, ok, n in (("a", False, 1), ("b", True, 900), ("c", True, 5))))
    assert [c["id"] for c in s.ranked()[0]] == ["b", "c", "a"]


def test_the_designer_writes_and_the_small_model_runs_the_tasks(R, monkeypatch):
    s, seen = R.Search.__new__(R.Search), []
    s.client, s.runner = "designer", "small"
    monkeypatch.setattr(R.I.Search, "episodes", lambda self, *a: seen.append(self.client))
    s.episodes("root")
    assert seen == ["small"] and s.client == "designer"


def test_the_reasoning_level_of_the_designer_is_sent_with_every_call(R, monkeypatch):
    got = []
    monkeypatch.setattr(R.I.llm_mod.LLM, "chat", lambda self, messages, *a, **k: got.append(k["reasoning"]))
    d = R.I.Designer.__new__(R.I.Designer)
    d.effort = "xhigh"
    d.chat([], None, "tag")
    d.chat([], reasoning=None)
    d.chat([], reasoning={"enabled": False})
    assert got == [{"effort": "xhigh"}] * 2 + [{"enabled": False}]
