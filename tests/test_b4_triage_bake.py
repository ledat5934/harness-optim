"""I-37 TRIAGE hooked into the bake-off (B4_TRIAGE=1; collab B-0074, A-0065): later rolls of a finalist only where
they can move the comparison, the stratified estimate as its score, and the null run through the same procedure."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_nullcal as NC  # noqa: E402
from baselines import b4_triage as TG  # noqa: E402
from baselines import b4_v8 as X  # noqa: E402

IDS = [f"v{i}" for i in range(10)]


def _rows(tmp_path, inc):
    return [{"id": "c1", "status": "rejected", "_root": str(tmp_path / "c1"), "_parent": str(inc),
             "outcome": {"W": 3, "L": 1}, "verdict": "INCONCLUSIVE"}]


def _setup(tmp_path, monkeypatch, solved_by_cand, triage=True, rolls=2):
    """Incumbent: v0-v4 always solved, v5-v9 never (3 saved runs each). The finalist solves `solved_by_cand`."""
    inc = tmp_path / "inc"
    inc.mkdir(exist_ok=True)
    calls = []

    def ev(bench, split, ids, root, client, tag, out, **kw):
        calls.append((tag, list(ids)))
        return [{"task_id": t, "success": t in solved_by_cand} for t in ids]
    monkeypatch.setattr(M.B, "_evaluate", ev)
    monkeypatch.setattr(X, "DENSE", False)
    monkeypatch.setattr(X, "BAKE_ROLLS", rolls)
    monkeypatch.setattr(TG, "ON", triage)
    curv = [{"task_id": t, "success": i < 5, "trajectory_path": f"/s/{t}_{r}"} for r in range(3)
            for i, t in enumerate(IDS)]
    return inc, curv, calls


def test_bake_arm_runs_a_later_roll_on_the_informative_tasks_and_the_audit_only():
    inc = {t: [i < 5] * 3 for i, t in enumerate(IDS)}
    asked = []

    def run_roll(k, ids):
        asked.append((k, list(ids)))
        return [{"task_id": t, "success": (t in IDS[:5]) or t == "v5"} for t in ids]
    r = TG.bake_arm(run_roll, IDS, inc, "c1", 2, NC.outcome)
    assert asked[0] == (0, IDS)
    later = asked[1][1]
    assert "v5" in later and len(later) == 1 + 2  # v5 differs from the incumbent; audit: ceil(0.2 * 9) = 2
    assert r["runs"] == 13 and r["full_runs"] == 20 and len(r["recs"]) == 13
    assert TG.log_row(r) == {"runs": 13, "full_runs": 20, "audit": r["audit"], "full_from": None}
    assert abs(r["solve"] - 0.6) < 1e-9  # roll 1: 6/10; roll 2: v5 solved again, audited tasks unchanged


def test_bake_arm_leaves_errored_runs_out():
    inc = {t: [True] * 3 for t in IDS}

    def run_roll(k, ids):
        return [{"task_id": t, "success": True, "error": "infra" if t == "v0" else None} for t in ids]
    r = TG.bake_arm(run_roll, IDS, inc, "c1", 2, NC.outcome)
    assert r["solve"] == 1.0  # the errored run is missing, not a failure


def test_bake_arm_is_unbiased_where_the_incumbent_never_varies():
    inc = {t: [True] * 3 for t in IDS}  # the incumbent always solves; the finalist solves with p = 0.5
    rng, tot, sims = random.Random(3), 0.0, 3000

    for s in range(sims):
        def run_roll(k, ids):
            return [{"task_id": t, "success": rng.random() < 0.5} for t in ids]
        tot += TG.bake_arm(run_roll, IDS, inc, f"c{s}", 2, NC.outcome)["solve"]
    assert abs(tot / sims - 0.5) < 0.02


def test_bakeoff_with_triage_runs_fewer_held_out_runs_and_logs_them(tmp_path, monkeypatch):
    inc, curv, calls = _setup(tmp_path, monkeypatch, set(IDS[:5]) | {"v5", "v6"})
    root, res = M.bakeoff("toy", "val", IDS, _rows(tmp_path, inc), inc, curv, None, tmp_path, None, {"workers": 1})
    bake1 = [ids for tag, ids in calls if tag.endswith("_bake1")]
    assert len(bake1) == 1 and set(bake1[0]) >= {"v5", "v6"} and len(bake1[0]) < len(IDS)
    t = res["triage"]["c1"]
    assert t["runs"] == 10 + len(bake1[0]) and t["full_runs"] == 20
    assert res["c1"]["n"] == t["runs"] and res["c1"]["solve"] == 0.7
    assert res["chosen"] == "c1" and Path(root).name == "c1"


def test_bakeoff_without_triage_is_unchanged(tmp_path, monkeypatch):
    inc, curv, calls = _setup(tmp_path, monkeypatch, set(IDS[:5]) | {"v5", "v6"}, triage=False)
    root, res = M.bakeoff("toy", "val", IDS, _rows(tmp_path, inc), inc, curv, None, tmp_path, None, {"workers": 1})
    assert [len(ids) for _, ids in calls] == [10, 10] and "triage" not in res
    assert res["c1"]["n"] == 20 and res["chosen"] == "c1"


def test_bakeoff_with_triage_and_nullcal_calibrates_the_margin_by_the_same_procedure(tmp_path, monkeypatch):
    inc, curv, calls = _setup(tmp_path, monkeypatch, set(IDS[:5]))  # the finalist is the incumbent's twin
    monkeypatch.setattr(NC, "NULLCAL", True)
    monkeypatch.setattr(NC, "SIMS", 50)
    seen = []
    real = TG.threshold

    def spy(ref_pt, inc_solve, inc_score, k, rolls, q, sims, floor, guard, **kw):
        seen.append((sorted(ref_pt), inc_score, k, rolls, sims))
        return real(ref_pt, inc_solve, inc_score, k, rolls, q, sims, floor, guard, **kw)
    monkeypatch.setattr(TG, "threshold", spy)
    root, res = M.bakeoff("toy", "val", IDS, _rows(tmp_path, inc), inc, curv, None, tmp_path, None, {"workers": 1})
    assert seen and seen[0][0] == sorted(IDS) and seen[0][1] == (0.5, 0.5) and seen[0][2:] == (1, 2, 50)
    assert res["need"] >= X.BAKE_MIN and res["chosen"] == "incumbent" and root == inc
