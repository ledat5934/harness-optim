"""B4_HOLDOUT: part of the training tasks decide and never propose (baselines/b4_holdout.py)."""
import pytest

from baselines import b4_holdout as HO


def recs(outcomes: dict, rolls: int = 2):
    """H0 training records: task -> list of successes per roll."""
    return [{"task_id": t, "roll": i + 1, "success": s, "phase": "train"}
            for t, ss in outcomes.items() for i, s in enumerate(ss[:rolls])]


def test_default_off(monkeypatch):
    import importlib
    monkeypatch.delenv("B4_HOLDOUT", raising=False)
    assert importlib.reload(HO).HOLDOUT is False


def test_split_is_a_deterministic_partition_in_order():
    ids = [f"t{i}" for i in range(40)]
    h0 = recs({t: [i % 3 == 0, i % 5 == 0] for i, t in enumerate(ids)})
    p1, h1, _ = HO.split_ids("terminal_bench2", ids, h0, 0.5, 0)
    p2, h2, _ = HO.split_ids("terminal_bench2", ids, h0, 0.5, 0)
    assert (p1, h1) == (p2, h2)
    assert set(p1) | set(h1) == set(ids) and not set(p1) & set(h1)
    assert p1 == [t for t in ids if t in set(p1)] and h1 == [t for t in ids if t in set(h1)]
    assert abs(len(h1) - 20) <= 2
    p3, h3, _ = HO.split_ids("terminal_bench2", ids, h0, 0.5, 1)
    assert set(h3) != set(h1)  # another seed, another partition


def test_each_stratum_gives_about_half():
    never = {f"n{i}": [False, False] for i in range(10)}
    always = {f"a{i}": [True, True] for i in range(6)}
    mixed = {f"m{i}": [True, False] for i in range(4)}
    allo = {**never, **always, **mixed}
    _, hold, counts = HO.split_ids("terminal_bench2", list(allo), recs(allo), 0.5, 0)
    assert sum(t.startswith("n") for t in hold) == 5
    assert sum(t.startswith("a") for t in hold) == 3
    assert sum(t.startswith("m") for t in hold) == 2
    assert counts["mixed"] == {"units": 4, "decide_units": 2, "decide_tasks": 2, "tasks": 4}


def test_appworld_variants_of_a_scenario_stay_together():
    ids = [f"sc{s}_{v}" for s in range(12) for v in (1, 2, 3)]
    h0 = recs({t: [True, False] for t in ids})
    prop, hold, counts = HO.split_ids("appworld", ids, h0, 0.5, 0)
    scen = lambda xs: {t.rsplit("_", 1)[0] for t in xs}  # noqa: E731
    assert not scen(prop) & scen(hold)
    assert len(scen(hold)) == 6 and counts["mixed"]["decide_tasks"] == 18


def test_bad_fraction():
    with pytest.raises(ValueError):
        HO.split_ids("terminal_bench2", ["a", "b"], [], 1.0)


def shared_fixture(n_train=20, val_rolls=2, train_rolls=3):
    tr = [f"t{i}" for i in range(n_train)]
    val = ["v0", "v1", "v2"]
    out = {"tasks": {"train": ("train", tr), "val": ("val", val), "test": ("test", ["x0", "x1"])},
           "h0_train": recs({t: [i % 2 == 0, i % 4 == 0, True] for i, t in enumerate(tr)}, rolls=train_rolls),
           "h0_val": [{"task_id": v, "roll": r, "success": True, "phase": "val"} for v in val
                      for r in range(1, val_rolls + 1)],
           "h0_test": []}
    return out


def test_apply_moves_tasks_and_h0_runs():
    sh = shared_fixture()
    tr0 = list(sh["tasks"]["train"][1])
    log = HO.apply("terminal_bench2", sh, 0.5, 0)
    prop, (vs, vids) = sh["tasks"]["train"][1], sh["tasks"]["val"]
    hold = vids[3:]
    assert vs == "val" and vids[:3] == ["v0", "v1", "v2"]
    assert set(prop) | set(hold) == set(tr0) and not set(prop) & set(hold)
    assert {r["task_id"] for r in sh["h0_train"]} == set(prop)  # the proposer side sees only its own runs
    moved = [r for r in sh["h0_val"] if r["task_id"] in set(hold)]
    assert len(moved) == 2 * len(hold) and {r["roll"] for r in moved} == {1, 2}  # val's roll count, first rolls
    assert log["decision_tasks_added"] == len(hold) and log["val_tasks_now"] == 3 + len(hold)
    assert sh["tasks"]["test"] == ("test", ["x0", "x1"])


def test_apply_refuses_an_overlap_with_test():
    sh = shared_fixture()
    sh["tasks"]["test"] = ("test", list(sh["tasks"]["train"][1]))
    with pytest.raises(SystemExit):
        HO.apply("terminal_bench2", sh, 0.5, 0)


def test_apply_keeps_a_late_test_reader():
    class Late(dict):
        def get(self, k, d=None):
            return "late" if k == "h0_test" else super().get(k, d)
    sh = Late(shared_fixture())
    HO.apply("terminal_bench2", sh, 0.5, 0)
    assert sh.get("h0_test") == "late" and len(sh["tasks"]["val"][1]) > 3
