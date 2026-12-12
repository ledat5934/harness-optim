"""I-29 (collab B-0039): FEC evidence counted in the units a held-out decision generalizes over."""
import math

from baselines import b4_fec as F


def _dry(paths, touched):
    return [{"fork_of": p, "branched": p in touched} for p in paths]


def test_group_key():
    assert F.group_key("appworld", "abc1234_2") == "abc1234"
    assert F.group_key("appworld", "abc1234") == "abc1234"
    assert F.group_key("browsecomp_plus", "781") == "781"
    assert F.group_key("terminal_bench2", "some_task_name") == "some_task_name"


def test_cluster_se_matches_run_se_with_one_run_per_unit():
    paths = [f"r{i}" for i in range(10)]
    touched = {"r0", "r1", "r2", "r3"}
    forks = {"r0": [1.0], "r1": [1.0], "r2": [1.0], "r3": [0.0]}
    saved = {p: 0.0 for p in paths}
    run = F.estimate(_dry(paths, touched), forks, {}, saved, kind="saved")
    cl = F.estimate(_dry(paths, touched), forks, {}, saved, kind="saved", group={p: p for p in paths})
    assert cl["delta"] == run["delta"] and cl["se_run"] == run["se"]
    # CR1 with singleton units is the run-level error up to the factor sqrt(n/(n-1)) * sqrt((n-1)/n) = 1
    assert math.isclose(cl["se"], run["se"], rel_tol=1e-3)
    assert (cl["G"], cl["cW"], cl["cL"]) == (10, 3, 0)


def test_gain_from_few_units_widens_the_error():
    # 40 saved runs of 10 tasks (4 each); the edit touches all 4 runs of 2 tasks and wins on every one
    paths = [f"t{t}_r{k}" for t in range(10) for k in range(4)]
    group = {p: p.split("_")[0] for p in paths}
    touched = {p for p in paths if group[p] in ("t0", "t1")}
    forks = {p: [1.0] for p in touched}
    saved = {p: 0.0 for p in paths}
    run = F.estimate(_dry(paths, touched), forks, {}, saved, kind="saved")
    cl = F.estimate(_dry(paths, touched), forks, {}, saved, kind="saved", group=group)
    assert run["W"] == 8 and cl["cW"] == 2 and cl["G"] == 10
    assert cl["se"] > 1.5 * run["se"]
    z = F.bonferroni_z(1, 0.1)
    assert run["delta"] - z * run["se"] > 0          # runs as units: passes
    assert cl["delta"] - z * cl["se"] > 0            # 2 of 10 tasks, all runs won: still passes the normal bound
    one = F.estimate(_dry(paths, touched), forks, {}, saved, kind="saved", group={p: "all" for p in paths})
    assert one["G"] == 1 and one["se"] == 1.0         # a single unit cannot pass


def test_maxt_by_unit_is_exact_on_few_units():
    paths = [f"t{t}_r{k}" for t in range(10) for k in range(4)]
    group = {p: p.split("_")[0] for p in paths}
    vals = {p: (1.0 if group[p] in ("t0", "t1") else 0.0) for p in paths}
    p_run = F.maxt_p({"e": vals}, draws=4000, seed=1)["e"]
    p_unit = F.maxt_p({"e": vals}, draws=4000, seed=1, group=group)["e"]
    assert p_run < 0.01                 # 8 runs of one sign: 1/256
    assert 0.2 < p_unit < 0.3           # 2 units of one sign: 1/4


def test_estimate_without_group_is_unchanged():
    paths = ["a", "b", "c"]
    out = F.estimate(_dry(paths, {"a"}), {"a": [1.0]}, {}, {p: 0.0 for p in paths}, kind="saved")
    assert "se_run" not in out and "G" not in out


def test_unit_view_is_log_only_and_counts_units():
    paths = [f"t{t}_r{k}" for t in range(10) for k in range(4)]
    group = {p: p.split("_")[0] for p in paths}
    touched = {p for p in paths if group[p] in ("t0", "t1")}
    forks = {p: [1.0] for p in touched}
    saved = {p: 0.0 for p in paths}
    before = F.estimate(_dry(paths, touched), forks, {}, saved, kind="saved")
    v = F.unit_view(_dry(paths, touched), forks, {}, saved, "saved", group, draws=4000, seed=1)
    after = F.estimate(_dry(paths, touched), forks, {}, saved, kind="saved")
    assert before == after
    assert (v["G"], v["cW"], v["cL"]) == (10, 2, 0) and v["delta"] == before["delta"]
    assert 0.2 < v["p_unit"] < 0.3 and v["se"] > v["se_run"]
