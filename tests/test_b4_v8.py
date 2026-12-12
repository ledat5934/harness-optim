"""B4 v8: graded outcome, target order, fidelity critic, rehearsal (baselines/b4_v8.py)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_diff as D  # noqa: E402
from baselines import b4_v8 as X  # noqa: E402


def _traj(tmp, name, success, tests=None, steps=5):
    p = tmp / f"{name}.json"
    p.write_text(json.dumps({"success": success, "steps": steps, "eval_info": {"tests": tests or {}}, "events": []}))
    X.score_path.cache_clear()
    return str(p)


def test_score_counts_checks_and_success_is_one(tmp_path):
    assert X.score_path(_traj(tmp_path, "a", False, {"passed": 3, "failed": 1})) == 0.75
    assert X.score_path(_traj(tmp_path, "b", True, {"passed": 2, "failed": 1})) == 1.0
    assert X.score_path(_traj(tmp_path, "c", False, {})) == 0.0
    p = tmp_path / "d.json"  # eval_info stored as a repr string
    p.write_text(json.dumps({"success": "False", "eval_info": "{'tests': {'passed': 1, 'failed': 3}}"}))
    X.score_path.cache_clear()
    assert X.score_path(str(p)) == 0.25


def test_graded_tally_sees_progress_that_success_misses(tmp_path):
    src = _traj(tmp_path, "src", False, {"passed": 1, "failed": 3})
    up = {"fork_of": src, "trajectory_path": "x", "success": False, "branched": True, "root": "r",
          "src_success": False, "extra": {"eval_info": {"tests": {"passed": 3, "failed": 1}}}, "live": True}
    down = {**up, "fork_of": _traj(tmp_path, "src2", False, {"passed": 2, "failed": 2}),
            "extra": {"eval_info": {"tests": {"passed": 1, "failed": 3}}}}
    t = X.tally([up, dict(up, fork_of=_traj(tmp_path, "src3", False, {"passed": 0, "failed": 4})), down])
    assert (t["W"], t["L"]) == (2, 1) and (t["bin"]["W"], t["bin"]["L"]) == (0, 0) and t["graded"]
    assert "passed more checks" in M.outcome_line(t) and "net change" in M.outcome_line(t["bin"])


def test_target_order_puts_near_misses_first(tmp_path):
    st = {"a": [0, 2], "b": [1, 2], "c": [2, 2], "d": [0, 2]}
    near = {"task_id": "a", "success": False, "trajectory_path": _traj(tmp_path, "n", False, {"passed": 1, "failed": 1})}
    mixed = {"task_id": "b", "success": True, "trajectory_path": _traj(tmp_path, "m", True)}
    solved = {"task_id": "c", "success": True, "trajectory_path": _traj(tmp_path, "s", True)}
    zero = {"task_id": "d", "success": False, "trajectory_path": _traj(tmp_path, "z", False, {"failed": 2})}
    xs = sorted([solved, zero, mixed, near], key=lambda x: X.order_key(st, x))
    assert [x["task_id"] for x in xs] == ["a", "b", "d", "c"]


def test_critic_fields_decide_and_a_missing_answer_does_not_block():
    cand = {"slot": "verifier", "hypothesis": "h", "mechanism": "m once", "when": "is_finish", "when_obs": {"runs": 50, "n_runs": 70}}
    seen = []

    def ask(client, prompt, tag, max_tokens=0):
        seen.append(prompt)
        return {"condition_in_code": "latest result is an error", "vs_precondition": "narrower",
                "after_first_action": "every_step", "meant_to_repeat": False, "shown_text_quality": "good",
                "can_block_good_run": False, "defects": []}
    cv = X.critic(None, "toy", cand, "code", [], [], {"touched": 6, "n": 56}, "", ask)
    assert not cv["ok"] and any("narrower" in d for d in cv["defects"]) and any("every later step" in d for d in cv["defects"])
    assert "changed 6 of 56" in seen[0]
    cv = X.critic(None, "toy", cand, "code", [], [], {"touched": 6, "n": 56}, "", lambda *a, **k: {"_error": "down"})
    assert cv["ok"] and cv["unanswered"]


def test_rehearsal_scores_ideas_and_orders_code(tmp_path):
    recs = [{"task_id": f"t{i}", "success": i == 0, "steps": 4,
             "trajectory_path": _traj(tmp_path, f"r{i}", i == 0, {"passed": i, "failed": 3})} for i in range(6)]
    hyps = [{"name": "good", "slot": "verifier", "hypothesis": "h", "mechanism": "m", "when": "w",
             "observational": {"agree": 0, "disagree": 0}},
            {"name": "bad", "slot": "agent_loop", "hypothesis": "h", "mechanism": "m", "when": "w",
             "observational": {"agree": 0, "disagree": 0}}]

    def ask(client, prompt, tag, max_tokens=0):
        eff = "fix" if "verifier" in prompt.split("## Runs")[0] else "harm"
        return {"runs": [{"run": 1, "effect": eff}, {"run": 2, "effect": "none"}], "where_it_matters": "at the finish"}
    X.rehearse(None, "toy", hyps, recs, lambda p: "excerpt", 0, ask)
    assert hyps[0]["sim"]["score"] > 0 > hyps[1]["sim"]["score"] and hyps[0]["sim"]["notes"]
    assert M.select(hyps[::-1])[0] == 1  # the rehearsed-well idea gets code first


def test_request_view_shows_what_the_harness_sent():
    v = D.request_view([{"role": "user", "content": "task"}, {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "finish"}}]}, {"role": "tool", "content": "Not accepted yet: " + "x" * 2000}],
        [{"function": {"name": "bash"}}, {"function": {"name": "finish"}}], 7)
    assert v.startswith("agent call 7: 3 messages, tools ['bash', 'finish']") and "Not accepted yet" in v and len(v) < 1700


def test_score_info_unit_test_counts():
    # graders that report top-level pass/fail counts (lists or ints) are graded too; no counts -> None
    assert X._score_info({"num_tests": 4, "passes": 3, "failures": 1}, False) == 0.75
    assert X._score_info({"passes": ["a"], "failures": ["b", "c", "d"]}, False) == 0.25
    assert X._score_info({"tests": {"passed": 1, "failed": 3}}, False) == 0.25
    assert X._score_info({}, False) is None and X._score_info({"passes": 0, "failures": 0}, False) is None
    assert X._score_info({}, True) == 1.0


def test_runners_up_keep_leaning_positive_edits_and_a_winning_rule(monkeypatch):
    monkeypatch.setattr(X, "BAKE_CONTROLS", True)
    rows = [{"id": "c1", "status": "rejected", "_root": "r1", "outcome": {"W": 3, "L": 1}, "verdict": "INCONCLUSIVE"},
            {"id": "c2", "status": "merged", "_root": "r2", "outcome": {"W": 9, "L": 0}, "verdict": "SUPPORTED"},
            {"id": "c3", "status": "rejected", "_root": "r3", "outcome": {"W": 4, "L": 0}, "verdict": "HARMFUL x"},
            {"id": "c4", "status": "not_confirmed", "_root": "r4", "outcome": {"W": 2, "L": 2}, "verdict": "x",
             "vs_control": {"needed": True, "min_step": 20, "ctrl_W": 5, "ctrl_L": 1}},
            {"id": "c5", "status": "admitted", "_root": "r5", "outcome": {"W": 2, "L": 1}, "verdict": "x",
             "sentinel": {"bad": True}}]
    got = X.runners_up(rows, n=5)
    assert [f["id"] for f in got] == ["control_n20", "c1"]  # merged, harmful, tied and sentinel-flagged ones are out
    assert X.runners_up(rows, n=1)[0]["kind"] == "control"


def test_runners_up_never_offer_a_hand_written_control_by_default():
    rows = [{"id": "c1", "status": "rejected", "_root": "r1", "outcome": {"W": 3, "L": 1}, "verdict": "INCONCLUSIVE"},
            {"id": "c4", "status": "not_confirmed", "_root": "r4", "outcome": {"W": 2, "L": 2}, "verdict": "x",
             "vs_control": {"needed": True, "min_step": 20, "ctrl_W": 5, "ctrl_L": 1}}]
    assert not X.BAKE_CONTROLS
    assert [f["id"] for f in X.runners_up(rows, n=5)] == ["c1"]


def test_bakeoff_switches_only_to_a_better_held_out_mean(tmp_path, monkeypatch):
    inc = tmp_path / "inc"
    inc.mkdir()
    rows = [{"id": "c1", "status": "rejected", "_root": str(tmp_path / "c1"), "_parent": str(inc),
             "outcome": {"W": 3, "L": 1}, "verdict": "INCONCLUSIVE"},
            {"id": "c2", "status": "rejected", "_root": str(tmp_path / "c2"), "_parent": str(inc),
             "outcome": {"W": 2, "L": 1}, "verdict": "INCONCLUSIVE"}]
    rate = {"c1": 0.4, "c2": 0.8}

    def ev(bench, split, ids, root, client, tag, out, **kw):
        name = Path(root).name
        return [{"task_id": t, "success": i < rate[name] * len(ids)} for i, t in enumerate(ids)]
    monkeypatch.setattr(M.B, "_evaluate", ev)
    monkeypatch.setattr(X, "DENSE", False)
    curv = [{"task_id": f"v{i}", "success": i < 5} for i in range(10)]  # incumbent: 0.5
    root, res = M.bakeoff("toy", "val", [f"v{i}" for i in range(10)], rows, inc, curv, None, tmp_path, None,
                          {"workers": 1})
    assert res["chosen"] == "c2" and Path(root).name == "c2" and res["incumbent"]["score"] == 0.5
    rate["c2"] = 0.5  # a tie keeps the incumbent
    root, res = M.bakeoff("toy", "val", [f"v{i}" for i in range(10)], rows, inc, curv, None, tmp_path, None,
                          {"workers": 1})
    assert res["chosen"] == "incumbent" and root == inc


def test_bakeoff_runs_an_edit_of_an_occupied_slot_as_its_own_harness(tmp_path, monkeypatch):
    inc, old = tmp_path / "inc", tmp_path / "h0"
    inc.mkdir()
    old.mkdir()
    rows = [{"id": "c3", "status": "rejected", "_root": str(tmp_path / "c3"), "_parent": str(old), "slot": "agent_loop",
             "variant": "v", "outcome": {"W": 3, "L": 1}, "verdict": "INCONCLUSIVE"}]
    monkeypatch.setattr(M, "compose", lambda *a, **k: None)  # its slot is taken on the incumbent
    monkeypatch.setattr(M.B, "_evaluate", lambda bench, split, ids, root, *a, **k:
                        [{"task_id": t, "success": True} for t in ids])
    monkeypatch.setattr(X, "DENSE", False)
    curv = [{"task_id": f"v{i}", "success": i < 5} for i in range(10)]
    root, res = M.bakeoff("toy", "val", [f"v{i}" for i in range(10)], rows, inc, curv, None, tmp_path, None,
                          {"workers": 1})
    assert res["chosen"] == "c3" and res["standalone"] == ["c3"] and Path(root).name == "c3"


def test_bakeoff_guard_keeps_the_incumbent_over_partial_credit_with_fewer_solves(tmp_path, monkeypatch):
    inc = tmp_path / "inc"
    inc.mkdir()
    rows = [{"id": "c1", "status": "rejected", "_root": str(tmp_path / "c1"), "_parent": str(inc),
             "outcome": {"W": 3, "L": 1}, "verdict": "INCONCLUSIVE"}]
    # the challenger raises partial credit everywhere but fully solves fewer runs
    monkeypatch.setattr(M.B, "_evaluate", lambda bench, split, ids, root, *a, **k: [
        {"task_id": t, "success": i < 3, "extra": {"eval_info": {"passes": 9 if i >= 3 else 10, "failures": 1 if i >= 3 else 0}}}
        for i, t in enumerate(ids)])
    monkeypatch.setattr(X, "DENSE", True)
    ids = [f"v{i}" for i in range(10)]
    curv = [{"task_id": t, "success": i < 5, "extra": {"eval_info": {"passes": 10 if i < 5 else 0, "failures": 0 if i < 5 else 10}}}
            for i, t in enumerate(ids)]
    monkeypatch.setattr(X, "BAKE_GUARD", True)
    root, res = M.bakeoff("toy", "val", ids, rows, inc, curv, None, tmp_path, None, {"workers": 1})
    assert res["c1"]["score"] > res["incumbent"]["score"] and res["chosen"] == "incumbent" and root == inc
    assert "guard" in res["c1"]
    monkeypatch.setattr(X, "BAKE_GUARD", False)
    root, res = M.bakeoff("toy", "val", ids, rows, inc, curv, None, tmp_path, None, {"workers": 1})
    assert res["chosen"] == "c1"


def test_replay_waits_out_a_provider_outage(tmp_path, monkeypatch):
    from baselines import b4_repertoire as B
    slept = []
    monkeypatch.setattr(B.time, "sleep", lambda s: slept.append(s))

    class Flaky:
        n = 0

        def chat(self, msgs, tag="", **kw):
            self.n += 1
            if self.n < 3:
                raise RuntimeError("failed after 5 retries: HTTP 503")
            return type("R", (), {"content": "ok"})()

    r = B._Replay(Flaky(), tmp_path / "cache.jsonl")
    assert r.chat([{"role": "user", "content": "x"}], tag="b4:t:impl").content == "ok"
    assert slept == [60, 180]

    class Bad:
        def chat(self, msgs, tag="", **kw):
            raise ValueError("bad request")

    import pytest
    with pytest.raises(ValueError):
        B._Replay(Bad(), tmp_path / "c2.jsonl").chat([], tag="b4:t:impl")
