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
