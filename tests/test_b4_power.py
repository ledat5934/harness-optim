"""Offline tests of the B4 evaluation-power changes (v7t): replays compared modulo volatile tokens and forked before
the first difference, ranking of universal preconditions by the state at the step, the decoupled probe gate, the raw
excerpts for the proposer and the blind equal-steps control. No LLM call, no benchmark."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_diff as D  # noqa: E402
from baselines import common as C  # noqa: E402


def test_volatile_norm_masks_times_ids_and_padding():
    a = "drwxr-xr-x 1 root root 4096 Nov 28 07:44 .git\npid 3141 sha 9f2c4e1ab"
    b = "drwxr-xr-x 1 root root  512 Nov 28 09:54 .git\npid 27 sha 0be77d93c4"
    assert a != b and D.volatile_norm(a) == D.volatile_norm(b)
    assert D.volatile_norm("Nov 28 07:44 Fri") == D.volatile_norm("Dec 3 09:54 Thu")  # saved last month
    assert D.volatile_norm("Monitor") == "Monitor"  # only whole calendar words
    assert D.volatile_norm("file not found") != D.volatile_norm("file found")  # words are kept


def test_req_hash_ignores_volatile_tokens_only():
    m1 = [{"role": "user", "content": "took 1.83s at 07:44"}]
    m2 = [{"role": "user", "content": "took 0.20s at 09:54"}]
    m3 = [{"role": "user", "content": "failed after 0.20s at 09:54"}]
    assert D.req_hash(m1, None, {}) == D.req_hash(m2, None, {})
    assert D.req_hash(m1, None, {}) != D.req_hash(m3, None, {})


def _ev(obs: list[str]):
    out = [{"type": "task"}]
    for i, o in enumerate(obs):
        out += [{"type": "llm"}, {"type": "step", "n": i + 1, "tool": "sh", "observation": o}]
    return out + [{"type": "llm"}]


def test_faithful_prefix_counts_requests_before_the_first_real_difference():
    old = _ev(["ls at 07:44", "ok", "result 1", "done"])
    assert D.faithful_prefix(_ev(["ls at 09:54", "ok", "result 1", "done"]), old) == 5  # only times differ
    assert D.faithful_prefix(_ev(["ls at 09:54", "ok", "other", "done"]), old) == 3  # 3 requests saw identical history


def test_diffllm_stops_past_the_prefix_without_a_model_call():
    class Real:
        calls = 0

        def chat(self, *a, **k):
            Real.calls += 1
            return SimpleNamespace(content="live", tool_calls=[], message={}, prompt_tokens=0, completion_tokens=0,
                                   cost=0.0, latency_s=0.0, raw={})
    ev = [{"type": "llm", "content": f"r{i}", "tool_calls": []} for i in range(4)]
    ref = [D.req_hash([{"role": "user", "content": f"q{i}"}], None, {}) for i in range(4)]
    bl = D.DiffLLM(Real(), ev, ref, limit=2)
    for i in range(2):
        assert bl.chat([{"role": "user", "content": f"q{i}"}], tag="h:agent").content == f"r{i}"
    with pytest.raises(D.DryStop):  # differs at request 2 = the prefix: may be the environment's doing
        bl.chat([{"role": "user", "content": "different"}], tag="h:agent")
    assert bl.beyond and not bl.live and Real.calls == 0
    bl2 = D.DiffLLM(Real(), ev, ref, limit=2)
    bl2.chat([{"role": "user", "content": "q0"}], tag="h:agent")
    assert bl2.chat([{"role": "user", "content": "edited"}], tag="h:agent").content == "live"  # inside: the edit's
    assert bl2.fork_call == 1 and Real.calls == 1


def test_universal_precondition_ranked_by_state_at_the_step():
    fail = [{k: 0 for k in M.STEP_FEATURES} | {"step_frac": 0.1 + i / 100} for i in range(6)]
    good = [{k: 0 for k in M.STEP_FEATURES} | {"step_frac": 0.5 + i / 100} for i in range(6)]
    c = M.content_disc(fail, good)
    assert c["feature"] == "step_frac" and c["d"] == 1.0
    w = {"in_failed": 1.0, "in_success": 1.0, "content": c}
    assert M.when_disc(w) == 1.0                      # occurrence says nothing; the state at the step does
    assert M.when_disc({**w, "content": {**c, "d": 0.1}}) == 0.0
    assert M.when_disc({"in_failed": 0.5, "in_success": 0.1, "content": c}) == 0.4  # occurrence itself separates
    assert M.content_disc(fail[:2], good) is None


def test_probe_gate_decoupled_from_the_predicted_behaviour(monkeypatch):
    no = {"shifted": False}
    monkeypatch.setattr(M, "DECOUPLE", True)
    assert M.probe_passes(no, {"W": 1, "L": 0}) and not M.probe_passes(no, {"W": 1, "L": 1})
    assert M.probe_passes({"shifted": True}, {"W": 0, "L": 0})
    monkeypatch.setattr(M, "DECOUPLE", False)
    assert not M.probe_passes(no, {"W": 1, "L": 0}) and M.probe_passes(no, {"W": 2, "L": 0})


def _run(d: Path, name: str, ok: bool, task: str, n: int = 3) -> dict:
    ev = [{"type": "task", "instruction": f"instruction of {task}"}]
    for i in range(n):
        ev += [{"type": "llm", "content": f"thinking {i}"},
               {"type": "step", "n": i + 1, "tool": "sh", "args": {"cmd": f"c{i}"}, "observation": f"out {i}"}]
    p = d / f"{name}.json"
    p.write_text(json.dumps({"events": ev}))
    return {"task_id": task, "success": ok, "trajectory_path": str(p)}


def test_raw_view_pairs_both_outcomes_of_a_task_and_stays_bounded():
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        recs = [_run(d, "a1", True, "ta"), _run(d, "a2", False, "ta"), _run(d, "b1", False, "tb"),
                _run(d, "c1", True, "tc")]
        v = M.raw_view(recs, seed=0, max_chars=100000)
        assert "RUN A (succeeded)" in v and "RUN B (failed)" in v and "instruction of ta" in v
        assert "instruction of tb" in v and "instruction of tc" not in v  # solved-only tasks are not shown
        assert "sh({\"cmd\": \"c2\"})" in v and "model: thinking 2" in v
        assert len(M.raw_view(recs, seed=0, max_chars=300)) <= 300


def test_control_root_wraps_the_incumbent_verifier():
    with tempfile.TemporaryDirectory() as t:
        inc = C.new_candidate(Path(t) / "inc", C.H0_ROOT, {})
        (inc / "bundle.json").write_text(json.dumps({"verifier": {"name": "evolved", "config": {"a": 1}}}))
        root = M.control_root(inc, 12, Path(t) / "ctrl")
        b = json.loads((root / "bundle.json").read_text())
        assert b["verifier"] == {"name": "control_min_steps_finish",
                                 "config": {"min_step": 12, "base": "evolved", "base_config": {"a": 1}}}
        assert (root / "variants" / "verifier" / "min_steps_finish.py").exists()


def test_vs_control_only_for_clearly_longer_edits():
    feats = {"s1": {"steps": 10}, "b1": {"steps": 11}}
    row = {"id": "c1", "_recs": [{"branched": True, "trajectory_path": "b1", "fork_of": "s1", "k": 0,
                                  "success": True, "src_success": False}]}
    vc = M.vs_control("x", "train", row, [], Path("."), None, Path("."), None, {"workers": 1}, feats.__getitem__, "finish")
    assert vc["needed"] is False and vc["cand_steps"] == 11
    assert M.vs_control("x", "train", row, [], Path("."), None, Path("."), None, {}, feats.__getitem__, None)["needed"] is False


def test_dry_replay_without_environment_matches_the_real_one(monkeypatch):
    """A dry replay that serves the saved observations (no environment) finds the same divergence as one that runs
    the environment; an edit that changes an executed action is a change of the run."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_b4_diff as T
    tmp, src = T._setup()
    calls = {"env": 0}

    class Counting(T.Env):
        def reset(self):
            calls["env"] += 1
            return super().reset()
    monkeypatch.setattr(T, "Env", Counting)
    for slot, name in (("tool_policy", "fit_items"), ("verifier", "unread_items")):
        root = T._root(tmp, slot, name)
        monkeypatch.setattr(D, "REPLAY_ENV", False)
        real = D.run_diff("toy", None, [src], root, C.H0_ROOT, T.Script([]), "t", None, tmp / "ref", dry=True)[0]
        monkeypatch.setattr(D, "REPLAY_ENV", True)
        D.task_spec("toy", None, "t1", tmp / "ref")  # one reset per task, cached
        n0 = calls["env"]
        rep = D.run_diff("toy", None, [src], root, C.H0_ROOT, T.Script([]), "t2", None, tmp / "ref", dry=True)[0]
        assert calls["env"] == n0, "the dry replay started the environment"
        assert (rep["branched"], rep["fork_call"], rep["terminal"]) == (real["branched"], real["fork_call"], real["terminal"])
    same = D.run_diff("toy", None, [src], C.H0_ROOT, C.H0_ROOT, T.Script([]), "t3", None, tmp / "ref", dry=True)[0]
    assert not same["branched"]


def test_replay_env_flags_an_action_the_saved_run_did_not_take():
    ev = [{"type": "step", "tool": "sh", "args": {"cmd": "ls"}, "observation": "a b"}]
    spec = {"task_id": "t", "benchmark": "x", "instruction": "i", "initial_observation": "", "tools": []}
    env = D.ReplayEnv(spec, ev)
    assert env.reset().instruction == "i" and env.step("sh", {"cmd": "ls"}).observation == "a b"
    with pytest.raises(D.DryStop):
        env.step("sh", {"cmd": "rm"})
    assert env.diverged


def test_runaway_flags_branches_stuck_at_step_limit(monkeypatch):
    from baselines import b4_comp as M
    f = {"a": {"loop_frac": 0.3}, "b": {"loop_frac": 1.0}}
    recs = [{"fork_of": "a", "trajectory_path": "b", "task_id": f"t{i}", "branched": True} for i in range(4)]
    monkeypatch.setattr(M.V, "distinct", lambda r: r)
    assert "step limit" in M.runaway(recs, f.__getitem__)
    same = [{"fork_of": "b", "trajectory_path": "b", "task_id": f"t{i}"} for i in range(4)]
    assert M.runaway(same, f.__getitem__) == ""
    mixed = recs[:2] + [{"fork_of": "a", "trajectory_path": "a"}] * 3  # 2 of 5 timely runs ran away: not a runaway
    assert M.runaway(mixed, f.__getitem__) == ""
    assert "never decreases" in M.when_defs("errors_so_far >= 3")
