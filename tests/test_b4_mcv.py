"""B4 v18: Monte-Carlo decisive-step localisation (resample failed runs from their own states)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from baselines import b4_comp as M
from baselines import b4_diff as D


def _traj(tmp_path: Path, name: str, n: int, ok: bool, tag: str = "a") -> str:
    ev = [{"type": "task"}]
    for i in range(n):
        ev.append({"type": "llm", "content": f"{tag} thought {i}", "tool_calls": [{"name": "search"}], "pt": 1, "ct": 1})
        ev.append({"type": "step", "n": i + 1, "tool": "search", "args": {"q": f"{tag}{i}"}, "observation": f"{tag} obs {i}"})
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"success": ok, "events": ev}))
    return str(p)


def test_a_forced_fork_serves_the_saved_responses_up_to_the_call_then_goes_live():
    ev = [{"type": "llm", "content": f"r{i}"} for i in range(5)]
    live = []
    real = SimpleNamespace(chat=lambda msgs, tools=None, tag="", **kw: live.append(tag) or SimpleNamespace(content="new"))
    msgs = lambda i: [{"role": "user", "content": f"m{i}"}]  # noqa: E731
    ref = [D.req_hash(msgs(i), None, {}) for i in range(5)]
    bl = D.DiffLLM(real, ev, ref, force_at=2)
    got = [bl.chat(msgs(i), tag="h:agent").content for i in range(4)]
    assert got == ["r0", "r1", "new", "new"] and bl.fork_call == 2 and len(live) == 2
    plain = D.DiffLLM(real, ev, ref)  # without force_at the same requests replay the saved run
    assert [plain.chat(msgs(i), tag="h:agent").content for i in range(5)] == [f"r{i}" for i in range(5)]
    beyond = D.DiffLLM(real, ev, ref, force_at=3, limit=2)  # past the repeatable prefix: no fork
    try:
        [beyond.chat(msgs(i), tag="h:agent") for i in range(4)]
        raise AssertionError("a fork past the faithful prefix must stop")
    except D.DryStop:
        assert beyond.beyond


def test_fork_points_are_inside_the_run_and_distinct():
    assert M.fork_points(12) == [3, 6, 9]
    assert M.fork_points(2) == [1]
    assert M.fork_points(1) == [] and M.fork_points(0) == []
    assert M.fork_points(4, (0.1, 0.25, 0.9)) == [1, 3]


def test_split_at_call_and_render(tmp_path):
    p = _traj(tmp_path, "r", 4, False)
    ev = M.V.load_events(p)
    pre, rest = M.split_at_call(ev, 2)
    assert sum(e["type"] == "step" for e in pre) == 2 and rest[0]["type"] == "llm" and rest[0]["content"] == "a thought 2"
    text = M.render_events(rest)
    assert "[3] search" in text and "a obs 3" in text and "a thought 2" in text
    assert "omitted" in M.render_events(ev, first=1, last=1)


def test_decisive_case_is_the_last_point_a_resample_still_succeeds(tmp_path, monkeypatch):
    runs = [{"task_id": f"t{i}", "success": False, "trajectory_path": _traj(tmp_path, f"f{i}", 8, False)}
            for i in range(4)]
    okp = _traj(tmp_path, "ok", 8, True, tag="b")
    # run 0: resamples succeed at points 2 and 4, not at 6 -> decisive at 4, drop 1.0 - 0.0
    # run 1: succeed only at point 2 (half) -> decisive at 2, next point 0.0
    # run 2: never at 2/4/6 -> resampled at the early point 1, where it succeeds -> decisive at 1
    # run 3: its task was never solved -> not resampled at all
    wins = {(0, 2): [1, 1], (0, 4): [1, 1], (0, 6): [0, 0], (1, 2): [1, 0], (1, 4): [0, 0], (1, 6): [0, 0],
            (2, 1): [0, 1]}
    idx = {r["trajectory_path"]: i for i, r in enumerate(runs)}
    asked = []

    def fake_diff(bench, split, srcs, root, src_root, client, tag, out, cache, k=0, workers=1, label=None, dry=False):
        assert Path(root) == Path(src_root)  # a resample: the same harness
        asked.extend((idx[s["trajectory_path"]], s["fork_at"]) for s in srcs)
        return [{"fork_of": s["trajectory_path"], "fork_call": s["fork_at"], "live": True, "error": None,
                 "success": bool(wins.get((idx[s["trajectory_path"]], s["fork_at"]), [0, 0])[k]),
                 "trajectory_path": okp} for s in srcs]
    monkeypatch.setattr(M.D, "run_diff", fake_diff)
    monkeypatch.setattr(M, "ref_cache", lambda *a: tmp_path)
    known = [{"task_id": f"t{i}", "success": True, "trajectory_path": okp} for i in range(3)]
    dec = M.mc_decisive("toy", "train", runs, tmp_path, None, None, {"workers": 1}, "s1", known=known)
    by = {c["src"]["task_id"]: c for c in dec["cases"]}
    assert set(by) == {"t0", "t1", "t2"} and 3 not in {i for i, _ in asked}
    assert by["t0"]["at"] == 4 and by["t0"]["v"] == 1.0 and by["t0"]["v_next"] == 0.0
    assert by["t1"]["at"] == 2 and by["t1"]["v"] == 0.5
    assert by["t2"]["at"] == 1 and by["t2"]["v"] == 0.5 and by["t2"]["v_next"] == 0.0
    assert {p for i, p in asked if i in (0, 1)} == {2, 4, 6}  # only the all-zero run gets the early point
    assert dec["cases"][0]["src"]["task_id"] == "t0"  # the larger drop first
    assert dec["stats"]["runs"] == 3 and dec["stats"]["early"] == 1 and dec["stats"]["forks"] == 3 * 3 * 2 + 2
    sg = M.decisive_sig(dec)
    assert sg["family"] == "decisive" and len(sg["runs"]) == 3 and sg["code"] is None


def test_decisive_design_reads_both_futures_and_later_designs_read_other_pairs(tmp_path, monkeypatch):
    sent = []

    class Client:
        def chat(self, msgs, tag="", **kw):
            sent.append((tag, msgs[0]["content"]))
            return SimpleNamespace(content=json.dumps({
                "name": "branch", "slot": "context_mgmt", "edit_type": "control",
                "hypothesis": "the failed futures keep searching one wording; the successful ones vary it",
                "mechanism": "when three calls in a row return nothing new, the next request shows the queries so far"}))
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")
    cases = []
    for i in range(4):
        src = {"task_id": f"t{i}", "success": False, "trajectory_path": _traj(tmp_path, f"f{i}", 6, False, tag="a")}
        cases.append({"src": src, "at": 3, "v": 0.5, "v_next": 0.0, "n_calls": 6,
                      "ok": _traj(tmp_path, f"ok{i}", 6, True, tag=f"s{i}x")})
    sg = M.decisive_sig({"cases": cases, "stats": {"runs": 8, "cases": 4, "v_by_point": {"0.50": 0.2}}})
    first = M.sig_design(Client(), "toy", sg, "l1d", tmp_path, [], tmp_path, None)
    tag, text = sent[-1]
    assert tag == "b4:toy:mcvdesign" and "Same state, two futures" in text
    assert "Continuation A" in text and "(FAILED)" in text and "Continuation B" in text and "(SUCCEEDED)" in text
    assert "s0x thought 3" in text and "a thought 3" in text and "a thought 2" in text  # both futures and the history
    assert "decisive states" in first["sig_block"]
    M.sig_design(Client(), "toy", sg, "l1d2", tmp_path, [], tmp_path, None, prior=[first])
    tag, text = sent[-1]
    assert tag == "b4:toy:mcvdesign_alt" and "s3x thought 3" in text and "works differently" in text


def test_a_decisive_design_must_state_a_precondition_that_holds_at_the_decisive_states(tmp_path, monkeypatch):
    replies = iter([{"when": "is_error == 1"}, {"when": "step >= 3"}])
    sent = []

    class Client:
        def chat(self, msgs, tag="", **kw):
            sent.append([m["content"] for m in msgs])
            return SimpleNamespace(content=json.dumps({
                "name": "check", "slot": "verifier", "edit_type": "acceptance", **next(replies),
                "hypothesis": "the failed futures commit before looking at what they found",
                "mechanism": "at that moment the next request shows the last result again with its size"}))
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")

    def rows(path):
        r = []
        for i in range(1, 7):
            f = {k: 0 for k in M.STEP_FEATURES}
            f.update(step=i, step_frac=i / 10, steps_left=10 - i)
            r.append(f)
        return r
    cases, recs = [], []
    for i in range(3):
        src = {"task_id": f"t{i}", "success": False, "trajectory_path": _traj(tmp_path, f"f{i}", 6, False)}
        recs.append(src)
        cases.append({"src": src, "at": 3, "v": 0.5, "v_next": 0.0, "next_at": None, "n_calls": 6,
                      "ok": _traj(tmp_path, f"ok{i}", 6, True, tag="s")})
    assert len(M.decisive_window(cases[0], rows)) == 4  # from the state (after 3 calls) to the run's end
    assert M.decisive_hits("step >= 3", cases, rows) == 3 and M.decisive_hits("step >= 9", cases, rows) == 0
    sg = M.decisive_sig({"cases": cases, "stats": {"runs": 3, "cases": 3, "v_by_point": {}}})
    cand = M.sig_design(Client(), "toy", sg, "l1d", tmp_path, recs, tmp_path, rows)
    assert len(sent) == 2 and "Step-level features at the state: step=3" in sent[0][0]
    assert "holds between the state and the next resampled point in 0 of 3" in sent[1][-1]
    assert cand["when"] == "step >= 3" and "`step >= 3`" in cand["sig_block"] and cand["when_obs"]["runs"] == 3
    never = iter([{"when": "is_error == 1"}] * 5)
    replies = never
    try:
        M.sig_design(Client(), "toy", sg, "l1e", tmp_path, recs, tmp_path, rows)
        raise AssertionError("a design whose moment never comes at the decisive states must not be built")
    except ValueError as e:
        assert "no measured precondition" in str(e)


# ---------------------------------------------------------------- v19: controlled, population-weighted screen
def test_controlled_screen_credits_the_edit_only_beyond_resampling_luck(tmp_path, monkeypatch):
    """Live forks get a control (the current harness resampled at the same call); terminal forks are judged against
    the saved outcome. A failure the control also turns into a success is luck, not a win."""
    rtr = [{"trajectory_path": f"f{i}", "success": False, "task_id": f"t{i}"} for i in range(6)] + \
          [{"trajectory_path": f"s{i}", "success": True, "task_id": f"u{i}"} for i in range(30)]
    dry = [{"branched": True} for _ in rtr]
    calls = []
    cand_ok = {"f0", "f1", "f2", "f3"}   # the candidate's forks that succeed (its forks of successes all fail)
    ctrl_ok = {"f0", "f1", "f2"}         # the current harness's resamples that succeed (its successes fail too)

    def fake_diff(bench, split, srcs, root, src_root, client, tag, out, cache, k=0, workers=1, label=None, dry=False):
        calls.append((tag, [dict(s) for s in srcs], label))
        if "_ctl_" in tag:
            assert root == src_root and all("fork_at" in s for s in srcs)
            return [{"fork_of": s["trajectory_path"], "src_success": s["success"], "branched": True, "live": True,
                     "fork_call": s["fork_at"], "success": s["trajectory_path"] in ctrl_ok} for s in srcs]
        return [{"fork_of": s["trajectory_path"], "src_success": s["success"], "branched": True,
                 "live": s["trajectory_path"] != "f3", "terminal": s["trajectory_path"] == "f3", "fork_call": 4,
                 "success": s["trajectory_path"] in cand_ok} for s in srcs]
    monkeypatch.setattr(M.D, "run_diff", fake_diff)
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "SIG_SCREEN", 6)
    monkeypatch.setattr(M, "SCREEN_CTRL", True)
    monkeypatch.setattr(M, "SCREEN_STRATA", False)  # v19's sampling (two thirds failures); v19b below
    monkeypatch.setattr(M, "ref_cache", lambda *a: tmp_path)
    sg = {"runs": ["f0", "f1", "f2", "f3"]}
    x = M.sig_screen("toy", "train", {"id": "l1a"}, {"root": tmp_path / "r", "dry": dry}, tmp_path, rtr, sg, None,
                     None, {"workers": 1})
    assert x["failed"] == 4 and x["solved"] == 2
    assert x["raw"] == {"W": 4, "L": 2}      # against the saved outcomes: four fixes, two breaks
    tag, ctl, label = calls[1]
    assert "_ctl_l1a" in tag and label["phase"] == "sig_screen_ctrl"
    forked = {s["trajectory_path"] for s in ctl}
    assert {"f0", "f1", "f2"} <= forked and "f3" not in forked  # f3 is terminal: the saved outcome is its control
    assert all(s["fork_at"] == 4 for s in ctl)
    # f0-f2 tie with their control (luck), f3 is a real fix; the two successes fail under both harnesses (luck)
    assert (x["W"], x["L"]) == (1, 0)
    assert x["mean_diff"] == {"failed": 0.25, "solved": 0.0} and x["touched"] == {"failed": 6, "solved": 30}
    assert x["delta"] == 1.5 and x["pass"]


def test_controlled_effect_weights_strata_by_touched_runs():
    recs = [{"fork_of": "f0", "src_success": False, "branched": True, "live": True, "success": True},
            {"fork_of": "f1", "src_success": False, "branched": True, "live": True, "success": True},
            {"fork_of": "s0", "src_success": True, "branched": True, "live": True, "success": False},
            {"fork_of": "s1", "src_success": True, "branched": False, "success": True},
            {"fork_of": "f2", "src_success": False, "branched": True, "live": True, "success": True}]
    ctrl = {"f0": 0.0, "f1": 1.0, "s0": 1.0}   # f2 has no control: left out
    M.X.DENSE = False
    try:
        e = M.controlled_effect(recs, ctrl, {"failed": 10, "solved": 40})
    finally:
        M.X.DENSE = M.os.environ.get("B4_DENSE", "1") == "1"
    assert e["W"] == 1 and e["L"] == 1 and e["missing"] == 1
    assert e["mean_diff"] == {"failed": 0.5, "solved": -0.5} and e["pairs"] == {"failed": 2, "solved": 2}
    assert e["delta"] == 10 * 0.5 + 40 * -0.5    # one fix in ten failures vs one break in forty successes: worse


def test_allocation_is_proportional_with_a_floor_and_never_exceeds_a_stratum():
    assert M.allocate({"flagged": 4, "failed": 9, "solved": 70}, 12) == {"flagged": 2, "failed": 2, "solved": 8}
    assert M.allocate({"flagged": 30, "failed": 40, "solved": 5}, 12) == {"flagged": 4, "failed": 6, "solved": 2}
    assert M.allocate({"flagged": 1, "failed": 0, "solved": 3}, 12) == {"flagged": 1, "failed": 0, "solved": 3}
    a = M.allocate({"flagged": 3, "failed": 2, "solved": 200}, 12)
    assert a == {"flagged": 2, "failed": 2, "solved": 8} and sum(a.values()) == 12
    assert sum(M.allocate({"a": 1, "b": 1, "c": 1, "d": 50}, 3).values()) == 3


def test_stratified_screen_weights_each_stratum_by_its_own_size_and_reports_a_standard_error(tmp_path, monkeypatch):
    """Flagged failures are forked with their own weight: favouring them no longer biases the estimate."""
    rtr = [{"trajectory_path": f"g{i}", "success": False, "task_id": f"a{i}"} for i in range(4)] + \
          [{"trajectory_path": f"f{i}", "success": False, "task_id": f"t{i}"} for i in range(20)] + \
          [{"trajectory_path": f"s{i}", "success": True, "task_id": f"u{i}"} for i in range(60)]
    dry = [{"branched": True} for _ in rtr]
    calls = []

    def fake_diff(bench, split, srcs, root, src_root, client, tag, out, cache, k=0, workers=1, label=None, dry=False):
        calls.append([s["trajectory_path"] for s in srcs])
        if "_ctl_" in tag:  # the current harness never succeeds from these states
            return [{"fork_of": s["trajectory_path"], "src_success": s["success"], "branched": True, "live": True,
                     "fork_call": s["fork_at"], "success": s["success"] and False} for s in srcs]
        # the edit fixes every flagged failure, nothing else; successes stay successes at a terminal fork
        return [{"fork_of": s["trajectory_path"], "src_success": s["success"], "branched": True,
                 "live": not s["success"], "terminal": s["success"], "fork_call": 3,
                 "success": s["trajectory_path"].startswith(("g", "s"))} for s in srcs]
    monkeypatch.setattr(M.D, "run_diff", fake_diff)
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "SIG_SCREEN", 12)
    monkeypatch.setattr(M, "SCREEN_CTRL", True)
    monkeypatch.setattr(M, "SCREEN_STRATA", True)
    monkeypatch.setattr(M, "SCREEN_Z", 0.0)
    monkeypatch.setattr(M, "ref_cache", lambda *a: tmp_path)
    x = M.sig_screen("toy", "train", {"id": "l1a"}, {"root": tmp_path / "r", "dry": dry}, tmp_path, rtr,
                     {"runs": [f"g{i}" for i in range(4)]}, None, None, {"workers": 1})
    assert x["touched"] == {"flagged": 4, "failed": 20, "solved": 60}
    assert x["pairs"] == {"flagged": 2, "failed": 3, "solved": 7}
    assert x["mean_diff"] == {"flagged": 1.0, "failed": 0.0, "solved": 0.0}
    assert x["delta"] == 4.0          # the four flagged failures, not 2/3 of all 24 failures
    assert x["se"] == 0.0 and x["pass"]
    assert all(p.startswith(("g", "f")) for p in calls[1])  # controls only for live forks


def test_screen_z_turns_the_screen_into_a_harm_filter(monkeypatch):
    recs = [{"fork_of": f"f{i}", "src_success": False, "branched": True, "live": True, "success": i < 2}
            for i in range(4)]
    ctrl = {"f0": 1.0, "f1": 0.0, "f2": 1.0, "f3": 0.0}   # differences 0, +1, -1, 0: mean 0
    monkeypatch.setattr(M.X, "DENSE", False)
    e = M.controlled_effect(recs, ctrl, {"failed": 40})
    assert e["delta"] == 0.0 and e["se"] > 0
    assert not (e["delta"] > M.X.EPS)                    # Z = 0: a positive estimate is needed
    assert e["delta"] + 1.0 * e["se"] > M.X.EPS          # Z = 1: passes, not clearly harmful


def test_resume_does_not_reuse_runs_of_another_harness_built_into_a_root_of_the_same_name(tmp_path, monkeypatch):
    from baselines import b4_repertoire as R
    root = tmp_path / "l1b2_a1"
    M.C.new_candidate(root, M.C.H0_ROOT)
    h = M.C.tree_hash(root)
    out = tmp_path / "res.jsonl"
    rec = {"run_tag": "t", "task_id": "x", "root": str(root), "success": True, "error": None}
    out.write_text("\n".join(json.dumps({**rec, **extra}) for extra in
                             ({"root_hash": "000000000000"}, {}, {"root_hash": h, "task_id": "y"})) + "\n")
    ran = []
    monkeypatch.setattr(R, "RESUME", True)
    monkeypatch.setattr(R.C, "evaluate", lambda b, s, todo, *a, **k: ran.extend(todo) or
                        [{"task_id": t, "success": False} for t in todo])
    got = R._evaluate("toy", "val", ["x", "y"], root, None, "t", out)
    # x: the hashed record is another harness's, but the legacy record without a hash still counts; y: same content
    assert ran == [] and [g["task_id"] for g in got] == ["x", "y"]
    out.write_text(json.dumps({**rec, "root_hash": "000000000000"}) + "\n")
    ran.clear()
    R._evaluate("toy", "val", ["x"], root, None, "t", out)
    assert ran == ["x"]


# ---------------------------------------------------------------- balanced control (B4_CTRL_BOTH)
def test_balanced_control_averages_resample_and_saved_outcome_and_keeps_forks_without_a_resample(monkeypatch):
    recs = [{"fork_of": "f0", "src_success": False, "branched": True, "live": True, "success": True},
            {"fork_of": "f1", "src_success": False, "branched": True, "live": True, "success": True},
            {"fork_of": "s0", "src_success": True, "branched": True, "live": True, "success": False}]
    ctrl = {"f0": 1.0, "s0": 0.0}   # f1's resample is missing
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "CTRL_BOTH", False)
    e = M.controlled_effect(recs, ctrl, {"failed": 2, "solved": 1})
    assert e["missing"] == 1 and e["pairs"] == {"failed": 1, "solved": 1}
    monkeypatch.setattr(M, "CTRL_BOTH", True)
    e = M.controlled_effect(recs, ctrl, {"failed": 2, "solved": 1})
    assert e["missing"] == 0 and e["pairs"] == {"failed": 2, "solved": 1}
    # f0: 1 - (1 + 0)/2 = 0.5; f1: 1 - 0 (saved only) = 1; s0: 0 - (0 + 1)/2 = -0.5
    assert e["mean_diff"] == {"failed": 0.75, "solved": -0.5}
    assert e["delta"] == 2 * 0.75 + 1 * -0.5


def test_balanced_control_is_unbiased_and_less_noisy_than_the_resample_alone(monkeypatch):
    """Simulated screens: touched runs with heterogeneous success chances, saved outcomes drawn from them, forks of
    the edit and resamples of the current harness drawn independently. Both controls estimate the realised effect
    without bias; the balanced one has the smaller spread."""
    import random
    import statistics as stt
    monkeypatch.setattr(M.X, "DENSE", False)
    rng = random.Random(7)
    err = {False: [], True: []}
    for _ in range(1500):
        h = [rng.choice([0.03, 0.03, 0.03, 0.4, 0.4, 0.9]) for _ in range(40)]
        g = [min(1.0, x + 0.3) if i % 5 == 0 else x for i, x in enumerate(h)]
        s = [rng.random() < x for x in h]
        theta = sum(g) - sum(h)
        strata = {"failed": [i for i in range(40) if not s[i]], "solved": [i for i in range(40) if s[i]]}
        alloc = M.allocate({k: len(v) for k, v in strata.items()}, 12)
        picks = [i for k, v in strata.items() for i in rng.sample(v, alloc[k])]
        recs = [{"fork_of": f"r{i}", "src_success": s[i], "branched": True, "live": True,
                 "success": rng.random() < g[i]} for i in picks]
        ctrl = {f"r{i}": float(rng.random() < h[i]) for i in picks}
        touched = {k: len(v) for k, v in strata.items()}
        for both in (False, True):
            monkeypatch.setattr(M, "CTRL_BOTH", both)
            err[both].append(M.controlled_effect(recs, ctrl, touched)["delta"] - theta)
    for both in (False, True):
        assert abs(stt.mean(err[both])) < 3 * stt.pstdev(err[both]) / len(err[both]) ** 0.5 + 0.05
    assert stt.pstdev(err[True]) < 0.95 * stt.pstdev(err[False])


def test_saved_outcome_is_an_unbiased_control_under_the_three_strata_of_v19b(monkeypatch):
    """v19b strata are defined by the saved outcome itself (flagged failures, other failures, successes), so within a
    stratum the saved outcome is a constant. Weighted by each stratum's touched count the total stays unbiased: the
    strata are a stratified sample of saved runs, and the saved outcome is a fixed property of each run. Checked for
    the resample alone, the saved outcome alone (no resample) and their mean."""
    import random
    import statistics as stt
    monkeypatch.setattr(M.X, "DENSE", False)
    rng = random.Random(11)
    err = {"resample": [], "saved": [], "both": []}
    for _ in range(2000):
        h = [rng.choice([0.03, 0.03, 0.2, 0.5, 0.9]) for _ in range(50)]
        g = [min(1.0, x + 0.4) if i % 6 == 0 else max(0.0, x - 0.1) if i % 7 == 0 else x for i, x in enumerate(h)]
        s = [rng.random() < x for x in h]
        flag = [not s[i] and h[i] < 0.1 and rng.random() < 0.5 for i in range(50)]  # a signature on some failures
        theta = sum(g) - sum(h)
        strata = {"flagged": [i for i in range(50) if flag[i]],
                  "failed": [i for i in range(50) if not s[i] and not flag[i]],
                  "solved": [i for i in range(50) if s[i]]}
        alloc = M.allocate({k: len(v) for k, v in strata.items()}, 12)
        picks = {k: rng.sample(v, alloc[k]) for k, v in strata.items()}
        label = {f"r{i}": k for k, v in picks.items() for i in v}
        recs = [{"fork_of": f"r{i}", "src_success": s[i], "branched": True, "live": True,
                 "success": rng.random() < g[i]} for v in picks.values() for i in v]
        ctrl = {f"r{i}": float(rng.random() < h[i]) for v in picks.values() for i in v}
        touched = {k: len(v) for k, v in strata.items()}
        for name, both, c in (("resample", False, ctrl), ("saved", True, {}), ("both", True, ctrl)):
            monkeypatch.setattr(M, "CTRL_BOTH", both)
            err[name].append(M.controlled_effect(recs, c, touched, label)["delta"] - theta)
    for name, e in err.items():
        assert abs(stt.mean(e)) < 3 * stt.pstdev(e) / len(e) ** 0.5 + 0.05, name
    assert stt.pstdev(err["both"]) < min(stt.pstdev(err["resample"]), stt.pstdev(err["saved"]))


def test_footprint_gate_drops_only_designs_that_change_no_saved_held_out_run(tmp_path, monkeypatch):
    """v19c: a design whose dry replay changes none of the current harness's saved held-out runs is not raced; one
    that changes some, or whose replay is too often unfaithful to tell, is."""
    inc = tmp_path / "inc"
    inc.mkdir()
    saved = []
    for i in range(10):
        t = tmp_path / f"t{i}.json"
        t.write_text("{}")
        saved.append({"trajectory_path": str(t), "task_id": f"v{i}", "success": i % 2 == 0})
    saved.append(dict(saved[0]))  # the same run listed twice counts once
    monkeypatch.setattr(M.NC, "saved_runs", lambda out, root, split, ids: saved)
    monkeypatch.setattr(M, "ref_cache", lambda bench, root: tmp_path / "cache")
    plan = {"null": (0, 0), "narrow": (2, 0), "blind": (0, 3)}  # design -> (touched, unfaithful)

    def fake(bench, split, srcs, root, src_root, client, tag, out, cache, dry=False, workers=4, **kw):
        assert dry and out is None and len(srcs) == 10
        hit, bad = plan[Path(root).name]
        return [{"fork_of": s["trajectory_path"], "branched": i < hit, "unfaithful": hit <= i < hit + bad}
                for i, s in enumerate(srcs)]
    monkeypatch.setattr(M.D, "run_diff", fake)
    built = [({"id": n}, {"root": str(tmp_path / n)}, 0) for n in plan]
    keep, log = M.fp_gate("bench", "val", ["v"], built, inc, None, tmp_path / "out.jsonl", {"workers": 2})
    assert [b[0]["id"] for b in keep] == ["narrow", "blind"]
    assert log["saved_runs"] == 10
    assert log["null"] == {"touched": 0, "faithful": 10, "coverage": 1.0, "share": 0.0, "raced": False,
                           "rate_bound": 0.3}  # rule of three: it fires on at most ~3/n of such runs
    assert log["narrow"]["touched"] == 2 and log["narrow"]["share"] == 0.2 and log["narrow"]["raced"]
    assert log["blind"]["coverage"] == 0.7 and log["blind"]["raced"]  # below FP_COVER: effect unknown, raced
    monkeypatch.setattr(M.NC, "saved_runs", lambda out, root, split, ids: [])
    assert M.fp_gate("bench", "val", ["v"], built, inc, None, None, {"workers": 2}) == (built, {"saved_runs": 0})


def test_backfit_keeps_an_inert_piece_without_racing_its_removal(tmp_path, monkeypatch):
    """v19c in the backfit: the removal of a piece that changes no saved held-out run is not raced; the piece stays."""
    inc = tmp_path / "inc"
    inc.mkdir()
    monkeypatch.setattr(M, "FP_GATE", True)
    monkeypatch.setattr(M, "FP_PRUNE", True)
    monkeypatch.setattr(M, "root_bundle_raw", lambda root: {"a": {"name": "x"}, "b": {"name": "y"}})
    monkeypatch.setattr(M, "harness_layers", lambda b: [("a", 0), ("b", 0)])
    monkeypatch.setattr(M, "without_layer", lambda b, slot, d: {k: v for k, v in b.items() if k != slot})
    monkeypatch.setattr(M, "layer_name", lambda b, slot, d: f"{slot}:piece")
    monkeypatch.setattr(M.C, "new_candidate", lambda dest, base, meta=None: Path(dest).mkdir(parents=True, exist_ok=True))
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    monkeypatch.setattr(M, "val_saved", lambda out, root, split, ids, extra=(): [{"trajectory_path": "p"}])

    def gate(bench, split, ids, built, inc_root, client, out, cfg, srcs=None, drys=None):
        log = {b[0]["id"]: {"touched": 0 if b[0]["id"] == "a:piece" else 3, "raced": b[0]["id"] != "a:piece"}
               for b in built}
        return [b for b in built if b[0]["id"] != "a:piece"], {"saved_runs": 1, **log}
    monkeypatch.setattr(M, "fp_gate", gate)
    raced = []

    def race(bench, split, ids, contenders, client, out, cfg, rolls, ref=None, keep=None):
        raced.append([c for c, _ in contenders])
        return {"ref": {rolls: (0.5, 0.5, 10)},
                "rows": {c: {"score": 0.4, "solve": 0.4, "n": 10, "out_at": None} for c, _ in contenders}}
    monkeypatch.setattr(M, "race", race)
    root, blog = M.backfit("bench", "val", ["v"], inc, None, tmp_path, None, {"workers": 1}, 1, "h")
    assert raced == [["prune:b:piece"]] and root == inc
    rows = blog["passes"][0]["without"]
    assert {"piece": "a:piece", "inert": True} in rows and blog["passes"][0]["footprint"]["a:piece"]["touched"] == 0


def test_early_stop_rounds_are_read_from_the_environment(monkeypatch):
    """B4_STALL_ROUNDS / B4_MIN_ROUNDS set the core loop's early stop (defaults 2 and 3, as before)."""
    import importlib
    from baselines import b4_repertoire as R
    monkeypatch.setenv("B4_STALL_ROUNDS", "1")
    monkeypatch.setenv("B4_MIN_ROUNDS", "2")
    try:
        importlib.reload(R)
        assert (R.STALL_ROUNDS, R.MIN_ROUNDS) == (1, 2)
    finally:
        monkeypatch.delenv("B4_STALL_ROUNDS")
        monkeypatch.delenv("B4_MIN_ROUNDS")
        importlib.reload(R)
    assert (R.STALL_ROUNDS, R.MIN_ROUNDS) == (2, 3)


def test_a_precondition_too_costly_to_judge_by_forks_is_measured_back_to_the_designer(tmp_path, monkeypatch):
    """I-24: where `when` holds on the saved held-out runs sets what judging the edit footprint-exactly costs."""
    sent = []

    def client(replies):
        class Client:
            def chat(self, msgs, tag="", **kw):
                sent.append([m["content"] for m in msgs])
                return SimpleNamespace(content=json.dumps({
                    "name": "check", "slot": "verifier", "edit_type": "acceptance", **next(replies),
                    "hypothesis": "the failed futures commit before looking at what they found",
                    "mechanism": "at that moment the next request shows the last result again with its size"}))
        return Client()
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")
    monkeypatch.setattr(M, "WHEN_COST", True)
    monkeypatch.setattr(M, "FEC_BUDGET", 2.0)
    monkeypatch.setattr(M, "RACE_ROLLS", 3)
    monkeypatch.setattr(M, "FEC_K", 2)
    marked = {"h0", "h1"}  # the only held-out runs where the narrow situation comes

    def rows(path):
        name, r = Path(path).stem, []
        for i in range(1, 7):
            f = {k: 0 for k in M.STEP_FEATURES}
            f.update(step=i, step_frac=i / 10, steps_left=10 - i,
                     is_error=int(i >= 3 and (name.startswith("f") or name in marked)))
            r.append(f)
        return r
    cases, recs = [], []
    for i in range(3):
        src = {"task_id": f"t{i}", "success": False, "trajectory_path": _traj(tmp_path, f"f{i}", 6, False)}
        recs.append(src)
        cases.append({"src": src, "at": 3, "v": 0.5, "v_next": 0.0, "next_at": None, "n_calls": 6,
                      "ok": _traj(tmp_path, f"ok{i}", 6, True, tag="s")})
    held = [{"task_id": f"v{i % 5}", "success": True, "trajectory_path": str(tmp_path / f"h{i}.json")}
            for i in range(30)]
    sg = M.decisive_sig({"cases": cases, "stats": {"runs": 3, "cases": 3, "v_by_point": {}}})
    w = M.when_cost("step >= 3", held, rows)  # holds in every run, from a third of it: 30 x 2/3 x (2 + 1) = 60
    assert (w["runs"], w["n"], w["cost"], w["cap"]) == (30, 30, 60.0, 30.0)
    cand = M.sig_design(client(iter([{"when": "step >= 3"}, {"when": "is_error == 1"}])), "toy", sg, "l1d",
                        tmp_path, recs, tmp_path, rows, held=held)
    assert len(sent) == 2 and "holds in 30 of 30 saved held-out runs" in sent[1][-1] and "about 60 full runs" in sent[1][-1]
    assert cand["when"] == "is_error == 1" and cand["when_cost"]["runs"] == 2 and cand["when_cost"]["tries"] == 2
    cand = M.sig_design(client(iter([{"when": "step >= 3"}] * 3)), "toy", sg, "l1e", tmp_path, recs, tmp_path, rows,
                        held=held)  # never narrowed: kept as before, with what it costs
    assert cand["when"] == "step >= 3" and cand["when_cost"]["cost"] == 60.0
    sent.clear()
    cand = M.sig_design(client(iter([{"when": "step >= 3"}])), "toy", sg, "l1f", tmp_path, recs, tmp_path, rows)
    assert len(sent) == 1 and "when_cost" not in cand  # no held-out runs: nothing to measure, as before


def test_i27_the_source_harness_helper_calls_are_replayed_not_a_divergence():
    """I-27: a helper (check) call the source harness made gets its saved answer when the request is the same; a
    helper request that differs, or one the source never made, is the divergence point."""
    ev = []
    for i in range(4):
        ev.append({"type": "llm", "content": f"r{i}"})
        if i in (1, 2):
            ev.append({"type": "llm", "content": f"c{i}", "check": "helper"})
    live = []
    real = SimpleNamespace(chat=lambda msgs, tools=None, tag="", **kw: live.append(tag) or SimpleNamespace(content="new"))
    m = lambda i: [{"role": "user", "content": f"m{i}"}]  # noqa: E731
    h = lambda i, x="": [{"role": "user", "content": f"assess {i}{x}"}]  # noqa: E731

    def drive(bl, helper=h):  # the harness: an agent call, then (after calls 1 and 2) a helper call
        out = []
        for i in range(4):
            out.append(bl.chat(m(i), tag="h:x").content)
            if i in (1, 2):
                out.append(bl.chat(helper(i), tag="h:x:check").content)
        return out

    rec = D.DiffLLM(None, ev)  # the reference: the helper gets its saved answer, its request is hashed
    assert drive(rec) == ["r0", "r1", "c1", "r2", "c2", "r3"] and len(rec.check_hashes) == 2
    same = D.DiffLLM(real, ev, rec.hashes, checks=rec.check_hashes)
    assert drive(same) == ["r0", "r1", "c1", "r2", "c2", "r3"] and not same.live and not live
    other = D.DiffLLM(real, ev, rec.hashes, checks=rec.check_hashes)  # the second helper request differs
    got = drive(other, helper=lambda i: h(i, " more" if i == 2 else ""))
    assert got[:4] == ["r0", "r1", "c1", "r2"] and got[4] == "new" and other.fork_call == 3
    old = D.DiffLLM(real, ev, rec.hashes)  # a reference without helper hashes: the first helper call diverges
    live.clear()
    assert drive(old)[:2] == ["r0", "r1"] and old.fork_call == 2 and live
    forced = D.DiffLLM(real, ev, rec.hashes, checks=rec.check_hashes, force_at=2)  # the state at call 2 holds c1
    live.clear()
    assert drive(forced)[:3] == ["r0", "r1", "c1"] and forced.fork_call == 2
