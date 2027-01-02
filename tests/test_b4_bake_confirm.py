"""B4 I-40 CONFIRM-FIRST: a bake-off winner runs again beside the incumbent before refine (baselines/b4_bake_confirm.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_bake_confirm as BCF  # noqa: E402
from baselines import b4_comp as M  # noqa: E402


def _runs(pattern: dict, rolls: int, tag: str) -> list[dict]:
    """pattern {task: [success of roll 0, roll 1, ...]} -> held-out runs (binary outcomes)."""
    return [{"task_id": t, "success": bool(v[k % len(v)]), "trajectory_path": f"{tag}/{t}/{k}"}
            for k in range(rolls) for t, v in pattern.items()]


def _pattern(n_solved: int, n_flaky: int, n_tasks: int = 28) -> dict:
    return {f"t{i}": ([1] if i < n_solved else [1, 0] if i < n_solved + n_flaky else [0]) for i in range(n_tasks)}


def test_the_backfit_rule_seen_from_the_winner():
    # b4B8 (TB2): fresh winner 0.6132 / 0.50, fresh incumbent 0.6239 / 0.50 -> the incumbent is kept
    assert not BCF.keeps({"score": 0.6132, "solve": 0.5}, {"score": 0.6239, "solve": 0.5}, guard=True)
    assert BCF.keeps({"score": 0.70, "solve": 0.5}, {"score": 0.62, "solve": 0.5}, guard=True)
    # a tie goes to the incumbent; under the guard a winner with more full solves stays
    assert not BCF.keeps({"score": 0.6, "solve": 0.5}, {"score": 0.6, "solve": 0.5}, guard=True)
    assert BCF.keeps({"score": 0.60, "solve": 0.55}, {"score": 0.62, "solve": 0.50}, guard=True)
    assert not BCF.keeps({"score": 0.60, "solve": 0.55}, {"score": 0.62, "solve": 0.50}, guard=False)


def test_drift_is_a_paired_per_task_z(monkeypatch):
    monkeypatch.setattr(BCF, "DRIFT_Z", 2.0)
    monkeypatch.setattr(M.X, "DENSE", False)
    saved = _runs(_pattern(10, 8), 2, "s")
    same = _runs(_pattern(10, 8), 2, "f")
    d = BCF.drift(same, saved)
    assert d["n"] == 28 and d["diff"] == 0.0 and not d["drift"]
    worse = _runs(_pattern(4, 8), 2, "f")  # six always-solved tasks now always fail
    d = BCF.drift(worse, saved)
    assert d["diff"] < 0 and d["z"] < -2 and d["drift"]
    assert not BCF.drift(same[:2], saved)["drift"]  # fewer than 3 shared tasks: no verdict


def test_confirm_keeps_the_incumbent_when_the_winner_falls_back(monkeypatch):
    monkeypatch.setattr(M.X, "DENSE", False)
    saved = _runs(_pattern(12, 6), 2, "s")
    win, inc = _runs(_pattern(11, 6), 2, "w"), _runs(_pattern(12, 6), 2, "i")
    log = BCF.confirm(lambda: (win, inc), saved, guard=True)
    assert not log["keep"] and log["winner"]["score"] < log["incumbent"]["score"]
    assert "_winner_runs" not in BCF.public(log) and log["_winner_runs"] is win
    up = _runs(_pattern(16, 6), 2, "w")
    assert BCF.confirm(lambda: (up, inc), saved, guard=True)["keep"]
    assert not BCF.confirm(lambda: ([], inc), saved, guard=True)["keep"]  # no runs: nothing confirmed


def test_a_revision_must_clear_the_k1_null_against_fresh_runs(monkeypatch):
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M.X, "BAKE_MIN", 0.0)
    ref = _runs(_pattern(10, 10), 2, "w")
    small = _runs({**_pattern(10, 10), "t10": [1]}, 2, "r")  # one flaky task now always solved: +1/56
    v = BCF.revision_passes(small, ref, 2, guard=True)
    assert v["score"] > v["ref"]["score"] and v["need"] > v["score"] - v["ref"]["score"] and not v["pass"]
    big = _runs(_pattern(18, 6), 2, "r")
    v = BCF.revision_passes(big, ref, 2, guard=True)
    assert v["score"] - v["ref"]["score"] > v["need"] and v["pass"]
    assert not BCF.revision_passes([], ref, 2, guard=True)["pass"]


def _refine(monkeypatch, tmp_path, rev_pat, drift):
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M.X, "BAKE_GUARD", True)
    monkeypatch.setattr(M.B, "_evaluate", lambda *a, **k: [])
    monkeypatch.setattr(M.C, "tree_hash", lambda p: "0" * 16)
    rev_root = tmp_path / "rev"
    monkeypatch.setattr(M, "lessons_root", lambda base, text, path: rev_root)
    calls = []

    def runs(bench, split, ids, root, client, out, cfg, rolls, cid, fresh=""):
        calls.append((Path(root).name, cid, fresh, rolls))
        return _runs(rev_pat if Path(root) == rev_root else _pattern(10, 10), rolls, f"{Path(root).name}{fresh}")
    monkeypatch.setattr(M, "held_out_runs", runs)
    win = tmp_path / "win"
    cf = {"rolls": 2, "drift": {"drift": drift}, "_winner_runs": _runs(_pattern(10, 10), 2, "win_fresh")}
    root, log = M.refine("b", "train", ["a"], "val", ["t0"], win, tmp_path / "base", "lessons", "old text",
                         {"lessons": {"score": 0.99, "solve": 0.9}}, [], lambda recs, cur, marked: {"text_rules": "new"},
                         None, tmp_path, tmp_path, {"workers": 1}, fresh_ref=cf)
    return root, log, calls


def test_refine_measures_the_revision_against_the_winners_fresh_runs(monkeypatch, tmp_path):
    # the bake-off score (0.99) is not the reference: the winner's fresh runs are, past the K=1 null
    root, log, calls = _refine(monkeypatch, tmp_path, _pattern(18, 6), drift=False)
    assert root == tmp_path / "rev" and log["chosen"] and not log["rerun_winner"]
    assert calls == [("rev", "lessons:r2", "", 2)]
    root, log, _ = _refine(monkeypatch, tmp_path, {**_pattern(10, 10), "t10": [1]}, drift=False)
    assert root is None and "chosen" not in log and log["need"] > 0


def test_after_drift_the_winner_runs_again_beside_the_revision(monkeypatch, tmp_path):
    root, log, calls = _refine(monkeypatch, tmp_path, _pattern(18, 6), drift=True)
    assert log["rerun_winner"] and root is not None
    assert sorted(calls) == [("rev", "lessons:r2", "", 2), ("win", "lessons:fresh2", "_fresh2", 2)]


def test_off_by_default():
    import importlib
    import os
    assert os.environ.get("B4_BAKE_CONFIRM", "0") != "1" and not importlib.reload(BCF).ON
