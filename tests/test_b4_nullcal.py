"""B4 nullcal: held-out adoption thresholds calibrated against the selection's own null (baselines/b4_nullcal.py)."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_nullcal as NC  # noqa: E402


def _runs(pattern: dict, rolls: int, tag: str = "r") -> list[dict]:
    """pattern {task: [success of roll 0, roll 1, ...]} -> held-out runs (binary outcomes)."""
    return [{"task_id": t, "success": bool(v[k % len(v)]), "trajectory_path": f"{tag}/{t}/{k}"}
            for k in range(rolls) for t, v in pattern.items()]


def _flaky(n_tasks=10, n_flaky=4):
    """n_flaky tasks alternate success / failure over rolls, the others always succeed or always fail."""
    return {f"t{i}": ([1, 0] if i < n_flaky else [1] if i % 2 else [0]) for i in range(n_tasks)}


def test_off_the_margin_is_bake_min(monkeypatch):
    monkeypatch.setattr(NC, "NULLCAL", False)
    monkeypatch.setattr(NC.X, "DENSE", False)
    assert NC.margin_needed(_runs(_flaky(), 4), 6, 3) == NC.X.BAKE_MIN


def test_a_reference_that_never_varies_needs_no_margin(monkeypatch):
    monkeypatch.setattr(NC.X, "DENSE", False)
    det = {f"t{i}": [i % 2] for i in range(12)}
    assert NC.threshold(_runs(det, 3), 6, 3, sims=300) == 0.0
    assert NC.threshold(_runs(det, 3), 6, 3, halving=False, fixed_ref=True, sims=300) == 0.0


def test_the_margin_grows_with_the_number_of_contenders(monkeypatch):
    monkeypatch.setattr(NC.X, "DENSE", False)
    ref = _runs(_flaky(), 6)
    t1, t6 = NC.threshold(ref, 1, 3, sims=1500), NC.threshold(ref, 6, 3, sims=1500)
    assert t1 > 0 and t6 >= t1


def test_the_margin_holds_the_false_adoption_rate_near_one_minus_q(monkeypatch):
    monkeypatch.setattr(NC.X, "DENSE", False)
    ref = _runs(_flaky(30, 6), 6)
    pt = NC.per_task(ref)
    for k in (1, 3):
        need = NC.threshold(ref, k, 3, q=0.9, sims=3000, seed=1)
        rng = random.Random(2)
        fp = sum(NC.simulate([pt] * k, pt, 3, rng) > need for _ in range(3000)) / 3000
        raw = sum(NC.simulate([pt] * k, pt, 3, rng) > 0 for _ in range(3000)) / 3000
        assert fp <= 0.13 and raw > 2 * fp  # the uncalibrated rule adopts a copy of the reference far more often


def test_a_true_fix_still_clears_the_margin(monkeypatch):
    monkeypatch.setattr(NC.X, "DENSE", False)
    base = _flaky(30, 6)
    ref = _runs(base, 6)
    pt = NC.per_task(ref)
    fixed = dict(pt)
    for t in [t for t, v in base.items() if v == [0]][:4]:  # four tasks the reference never solves
        fixed[t] = [(1.0, True)]
    need = NC.threshold(ref, 3, 3, sims=2000)
    rng = random.Random(3)
    hits = sum(NC.simulate([fixed, pt, pt], pt, 3, rng) > need for _ in range(1000)) / 1000
    assert hits > 0.9


def test_halving_replays_the_race(monkeypatch):
    """The null's halving cuts the same contenders as `b4_comp.race` on the same roll scores."""
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "RACE", True)
    rates = {"a": 0.5, "b": 0.3, "c": 0.6, "d": 0.2, "ref": 0.4}

    def roll(bench, split, ids, root, client, out, cfg, k, cid, fresh=""):
        r = rates["ref" if fresh else cid]
        return [{"task_id": t, "success": i < round(r * len(ids))} for i, t in enumerate(ids)]
    monkeypatch.setattr(M, "_roll", roll)
    ids = [f"v{i}" for i in range(10)]
    rr = M.race("toy", "val", ids, [(c, Path(c)) for c in "abcd"], None, None, {"workers": 1}, 3,
                ref=("inc", Path("inc")), keep=0.5)
    alive, cut = list("abcd"), {}
    for k in range(2):
        nxt = NC.halve({c: rates[c] for c in alive}, alive, k, len(ids), 0.5)
        cut.update({c: k + 1 for c in alive if c not in nxt})
        alive = nxt
    assert cut == {c: x["out_at"] for c, x in rr["rows"].items() if x["out_at"]}
    assert len(rr["ref_runs"]) == 30  # the race hands the reference's runs to the null


def test_bakeoff_mode_compares_with_the_observed_incumbent(monkeypatch):
    monkeypatch.setattr(NC.X, "DENSE", False)
    pat = _flaky(20, 6)
    saved = _runs(pat, 4)  # every saved held-out run of the incumbent: flaky tasks solved on rolls 0 and 2 only
    need = NC.threshold(saved, 4, 2, halving=False, fixed_ref=True, sims=1500)
    assert need > 0
    # the incumbent's bake-off runs are two of those rolls. Lucky ones (rolls 0, 2: every flaky task solved) are rarely
    # beaten by copies of it, so the margin copies reach is lower than against unlucky ones (rolls 1, 3)
    lucky = [x for x in saved if x["trajectory_path"][-1] in "02"]
    unlucky = [x for x in saved if x["trajectory_path"][-1] in "13"]
    lo = NC.threshold(lucky, 4, 2, halving=False, fixed_ref=True, extra=saved, sims=1500)
    hi = NC.threshold(unlucky, 4, 2, halving=False, fixed_ref=True, extra=saved, sims=1500)
    assert lo < hi


def test_errors_and_repeated_runs_are_left_out(monkeypatch):
    monkeypatch.setattr(NC.X, "DENSE", False)
    runs = [{"task_id": "a", "success": True, "trajectory_path": "p1"},
            {"task_id": "a", "success": True, "trajectory_path": "p1"},
            {"task_id": "a", "success": False, "trajectory_path": "p2", "error": "503"},
            {"task_id": "b", "success": False, "trajectory_path": "p3"}]
    assert NC.per_task(runs) == {"a": [(1.0, True)], "b": [(0.0, False)]}


def test_saved_runs_are_full_held_out_runs_of_that_harness(tmp_path):
    out = tmp_path / "b4.jsonl"
    rows = [{"root": "/r/inc", "split": "val", "task_id": "v1", "success": True},
            {"root": "/r/inc", "split": "val", "task_id": "v2", "success": False, "fork_of": "x"},  # a fork
            {"root": "/r/other", "split": "val", "task_id": "v1", "success": True},
            {"root": "/r/inc", "split": "train", "task_id": "v1", "success": True},
            {"root": "/r/inc", "split": "val", "task_id": "t9", "success": True},  # not a held-out task
            {"root": "/r/inc", "split": "val", "task_id": "v2", "success": True, "error": "503"}]
    out.write_text("\n".join(json.dumps(r) for r in rows) + "\nnot json\n")
    got = NC.saved_runs(out, Path("/r/inc"), "val", ["v1", "v2"])
    assert [(x["task_id"], x["success"]) for x in got] == [("v1", True)]
    assert NC.saved_runs(tmp_path / "none.jsonl", "/r/inc", "val", ["v1"]) == []


def test_confirmation_decides_on_its_own_fresh_runs(monkeypatch):
    monkeypatch.setattr(NC.X, "DENSE", False)
    pat = _flaky(20, 4)
    calls = []

    def roll_same(side, k):
        calls.append((side, k))
        return [{"task_id": t, "success": bool(v[k % len(v)]), "trajectory_path": f"{side}/{t}/{k}"}
                for t, v in pat.items()]
    cf = NC.confirm(roll_same, 2)
    assert not cf["pass"] and cf["rolls"] == 2 and sorted(calls) == [("ref", 0), ("ref", 1), ("winner", 0),
                                                                     ("winner", 1)]

    def roll_better(side, k):
        runs = roll_same(side, k)
        if side == "winner":  # solves four tasks the reference never solves
            never = [t for t, v in pat.items() if v == [0]][:4]
            runs = [dict(x, success=True) if x["task_id"] in never else x for x in runs]
        return runs
    cf = NC.confirm(roll_better, 2)
    assert cf["pass"] and cf["winner"]["solve"] > cf["ref"]["solve"]
