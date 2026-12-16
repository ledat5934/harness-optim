import random

from baselines import b4_triage as TR


def test_constant_needs_enough_runs():
    assert TR.constant([1.0, 1.0, 1.0], 3) == 1.0
    assert TR.constant([1.0, 1.0], 3) is None  # A-0065 section 4: two runs are not a constant
    assert TR.constant([0.0, 1.0, 1.0], 3) is None and TR.constant([], 1) is None


def test_informative():
    inc = [1.0, 1.0, 1.0]
    assert not TR.informative(inc, [1.0], 3)
    assert TR.informative(inc, [0.0], 3)
    assert TR.informative([0.0, 1.0, 1.0], [1.0], 3)
    assert TR.informative(inc, [], 3)


def test_strata_fixed_size_audit_independent_of_outcomes():
    ids = [f"t{i}" for i in range(10)]
    inc = {t: [1.0, 1.0, 1.0] for t in ids}
    got = {t: [1.0] for t in ids}
    got["t0"] = [0.0]
    R, M, S = TR.strata(ids, inc, got, "c", 1, share=0.2, min_n=3)
    assert R == ["t0"] and len(M) == 9 and len(S) == 2 and set(S) <= set(M)
    got2 = {t: [1.0] for t in ids}
    got2["t0"] = [0.0]
    assert TR.strata(ids, inc, got2, "c", 1, share=0.2, min_n=3)[2] == S  # same draw whatever the values
    assert TR.strata(ids, inc, got, "c", 1, full=True) == (ids, [], [])


def _unbiased(p, inc_val, rolls=2, n=12, sims=4000, seed=0):
    """Mean TRIAGE score of a contender solving each task with probability p, where the incumbent always scores
    inc_val (3 saved runs)."""
    rng = random.Random(seed)
    ids = [f"t{i}" for i in range(n)]
    inc = {t: [inc_val] * 3 for t in ids}
    tot = 0.0
    for s in range(sims):
        def draw(k, sel):
            return {t: ((v := float(rng.random() < p)), v) for t in sel}
        tot += TR.procedure(draw, ids, inc, f"c{s}", rolls, share=0.2, min_n=3, flip_max=2.0)["solve"]
    return tot / sims


def test_unbiased_where_incumbent_always_solves_and_always_fails():
    # A-0065: reusing roll 1 gives p + (1-p)p/2 = 0.625 (solves) and p(1+p)/2 = 0.375 (fails) at p = 0.5
    assert abs(_unbiased(0.5, 1.0) - 0.5) < 0.02
    assert abs(_unbiased(0.5, 0.0) - 0.5) < 0.02
    assert abs(_unbiased(0.2, 1.0, rolls=3) - 0.2) < 0.02


def test_procedure_saves_runs_on_concordant_tasks_and_flips_to_full():
    ids = [f"t{i}" for i in range(10)]
    inc = {t: [1.0, 1.0, 1.0] for t in ids}
    res = TR.procedure(lambda k, sel: {t: (1.0, True) for t in sel}, ids, inc, "c", 2, share=0.2, min_n=3)
    assert res["runs"] == 12 and res["score"] == 1.0 and res["audit"] == [(2, 0)] and res["full_from"] is None
    flip = TR.procedure(lambda k, sel: {t: ((1.0, True) if k == 0 else (0.0, False)) for t in sel}, ids, inc, "c", 3,
                        share=0.2, min_n=3, flip_max=0.25)
    assert flip["full_from"] == 2 and flip["plans"][2] == (ids, [], [])


def test_errored_runs_are_missing_not_zero():
    ids = ["a", "b"]
    inc = {t: [0.0, 1.0, 1.0] for t in ids}  # mixed: both in R
    res = TR.procedure(lambda k, sel: {t: (1.0, True) for t in sel if not (k == 1 and t == "b")}, ids, inc, "c", 2)
    assert res["score"] == 1.0


def test_threshold_null_of_the_incumbent_itself():
    ref = {f"t{i}": [(1.0, True)] * 3 if i < 6 else [(0.0, False)] * 3 for i in range(10)}
    inc_solve = {t: [v[1] for v in vs] for t, vs in ref.items()}
    # a deterministic incumbent: every copy scores exactly the incumbent, so the margin is the floor
    assert TR.threshold(ref, inc_solve, (0.6, 0.6), k=3, rolls=2, q=0.95, sims=50, floor=0.0, guard=True) == 0.0
    noisy = {t: [(1.0, True), (0.0, False), (1.0, True)] for t in ref}
    th = TR.threshold(noisy, {t: [1, 0, 1] for t in noisy}, (0.667, 0.667), k=3, rolls=2, q=0.95, sims=300,
                      floor=0.0, guard=False)
    assert th > 0.05  # three noisy copies: the best of them beats the incumbent by chance


def test_simulate_replays_a_full_design():
    rows = {"a": [1.0, 1.0], "b": [0.0, 1.0]}
    inc = {"a": [1.0, 1.0, 1.0], "b": [1.0, 1.0, 1.0]}
    res = TR.simulate(rows, inc, 0.0, random.Random(0))
    assert res["runs"] == 4  # a in M: its audit sample (size 1) still runs; b in R


def test_a_stratum_with_no_value_in_either_roll_is_left_out_not_zero():
    # task "a" errored on roll 1 and roll k: it must not count as a failure (B-0109)
    est = TR.roll_estimate({"b": 1.0}, {"b": 1.0}, ["a"], ["b"], ["b"])
    assert est == 1.0
    assert TR.roll_estimate({}, {}, ["a"], [], []) is None
