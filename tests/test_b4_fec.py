import random
import statistics as stt

from baselines import b4_fec as F


def _dry(path, branched=True, terminal=False, unfaithful=False, fork_call=3, n_saved=10):
    return {"fork_of": path, "branched": branched, "terminal": terminal, "unfaithful": unfaithful,
            "fork_call": fork_call, "n_saved": n_saved}


def test_footprint_counts_faithful_touched_terminal_runs():
    dry = [_dry("a"), _dry("b", terminal=True, fork_call=9), _dry("c", branched=False),
           _dry("d", branched=False, unfaithful=True), _dry("e", fork_call=0)]
    m = F.footprint(dry)
    assert (m["runs"], m["forkable"], m["touched"], m["terminal"], m["at_first_call"]) == (5, 4, 3, 1, 1)
    assert m["coverage"] == 0.8 and m["share"] == 0.75 and m["median_position"] == 0.3


def test_estimate_counts_untouched_runs_as_zero_and_uses_the_right_control():
    dry = [_dry("u", branched=False), _dry("t", terminal=True), _dry("l"), _dry("m"), _dry("x", unfaithful=True)]
    forks = {"t": [1.0, 1.0], "l": [1.0, 0.0], "m": []}   # m: touched, no fork outcome -> left out
    ctrls = {"l": 1.0}
    saved = {"u": 1.0, "t": 0.0, "l": 0.0, "m": 0.0, "x": 1.0}
    both = F.estimate(dry, forks, ctrls, saved, "both")
    # u: 0; t: terminal, 1 - 0 = 1; l: 0.5 - (0 + 1)/2 = 0
    assert both["n"] == 3 and both["missing"] == 1 and both["delta_runs"] == 1.0 and both["delta"] == round(1 / 3, 4)
    assert F.estimate(dry, forks, ctrls, saved, "saved")["delta_runs"] == 1.5     # l: 0.5 - 0
    assert F.estimate(dry, forks, ctrls, saved, "resample")["delta_runs"] == 0.5  # l: 0.5 - 1


def test_all_three_controls_are_unbiased_and_the_balanced_one_is_least_noisy():
    rng = random.Random(3)
    err = {"both": [], "saved": [], "resample": []}
    for _ in range(1500):
        n = 60
        h = [rng.choice([0.05, 0.05, 0.3, 0.6, 0.9]) for _ in range(n)]
        touched = [rng.random() < 0.2 for _ in range(n)]
        g = [min(1.0, h[i] + 0.3) if touched[i] and i % 2 else h[i] for i in range(n)]
        truth = sum(g[i] - h[i] for i in range(n)) / n
        dry = [_dry(f"r{i}", branched=touched[i]) for i in range(n)]
        saved = {f"r{i}": float(rng.random() < h[i]) for i in range(n)}
        forks = {f"r{i}": [float(rng.random() < g[i]) for _ in range(2)] for i in range(n) if touched[i]}
        ctrls = {f"r{i}": float(rng.random() < h[i]) for i in range(n) if touched[i]}
        for k in err:
            err[k].append(F.estimate(dry, forks, ctrls, saved, k)["delta"] - truth)
    for k, e in err.items():
        assert abs(stt.mean(e)) < 3 * stt.pstdev(e) / len(e) ** 0.5 + 0.002, k
    assert stt.pstdev(err["both"]) < 0.95 * min(stt.pstdev(err["saved"]), stt.pstdev(err["resample"]))


def test_select_judges_narrow_faithful_edits_with_a_family_wise_bound():
    rows = {
        "narrow_good": {"est": {"delta": 0.05, "se": 0.015}, "map": {"coverage": 0.9, "share": 0.1}},
        "narrow_noise": {"est": {"delta": 0.02, "se": 0.015}, "map": {"coverage": 0.9, "share": 0.1}},
        "wide": {"est": {"delta": 0.2, "se": 0.01}, "map": {"coverage": 0.9, "share": 0.8}},
        "unfaithful": {"est": {"delta": 0.2, "se": 0.01}, "map": {"coverage": 0.4, "share": 0.1}},
    }
    s = F.select(rows)
    assert s["judged"] == ["narrow_good", "narrow_noise"] and s["fallback"] == ["unfaithful", "wide"]
    assert abs(s["z"] - F.bonferroni_z(2)) < 1e-3 and s["passed"] == ["narrow_good"]
    assert F.bonferroni_z(1) < F.bonferroni_z(6) and abs(F.bonferroni_z(6) - 2.128) < 1e-3


# ---------------------------------------------------------------- reading a run's records
def _recs():
    inc_old, inc = "/w/roots/inc_old", "/w/roots/inc_new"
    return [
        {"phase": "sig_train", "round": "s1", "root": inc_old, "run_tag": "T_b_inc_old_sigtrain0"},
        {"phase": "sig_train", "round": "s1", "root": inc, "run_tag": "T_b_inc_new_sigtrain0"},
        # screen forks: l1a of the old round, l1a and l1b of the new one
        {"phase": "sig_screen", "cand": "l1a", "root": "/w/roots/l1a_a0",
         "fork_of": "/t/T_b_inc_old_sigtrain0/1.json"},
        {"phase": "sig_screen", "cand": "l1a", "root": "/w/roots/l1a_a2",
         "fork_of": "/t/T_b_inc_new_sigtrain1/1.json"},
        {"phase": "sig_screen", "cand": "l1b2", "root": "/w/roots/l1b2_a0",
         "fork_of": "/t/T_b_inc_new_sigtrain0/2.json"},
        {"phase": "sig_screen", "cand": "l2a", "root": "/w/roots/l2a_a0",
         "fork_of": "/t/T_b_inc_new_sigtrain0/2.json"},
        # race runs of l1a (two rolls) and the fresh reference runs of the current harness
        *[{"phase": "bakeoff", "cand": "l1a", "root": "/w/roots/l1a_a2", "run_tag": f"T_b_l1a_a2_bake{k}",
           "task_id": t, "success": s} for k, t, s in ((0, "x", True), (0, "y", False), (1, "x", True), (1, "y", True))],
        *[{"phase": "bakeoff", "cand": "inc:fresh", "root": inc, "run_tag": f"T_b_inc_new_bake{k}_fresh",
           "task_id": t, "success": s} for k, t, s in ((0, "x", True), (0, "y", False), (1, "x", False),
                                                       (1, "y", False), (2, "x", True), (2, "y", True))],
        # a race design that never reached the screen
        {"phase": "bakeoff", "cand": "l1c", "root": "/w/roots/l1c_a1", "run_tag": "T_b_l1c_a1_bake0",
         "task_id": "x", "success": True},
    ]


def test_round_harness_and_designs_are_found_from_the_records():
    recs = _recs()
    inc = F.current_root(recs, 1, None)
    assert inc.name == "inc_new" and F.current_root(recs, 1, "inc_old").name == "inc_old"
    got = F.designs(recs, inc, 1, set())
    assert {k: v.name for k, v in got.items()} == {"l1a": "l1a_a2", "l1b2": "l1b2_a0", "l1c": "l1c_a1"}
    assert list(F.designs(recs, inc, 1, {"l1b2"})) == ["l1b2"]
    try:
        F.current_root(recs, 2, None)
        raise AssertionError("a round without training runs must be reported")
    except ValueError:
        pass


def test_race_view_compares_the_same_rolls_of_the_fresh_reference():
    recs = _recs()
    mean = lambda xs: sum(bool(x["success"]) for x in xs) / len(xs)  # noqa: E731
    v = F.race_view(recs, "l1a", F.Path("/w/roots/l1a_a2"), F.Path("/w/roots/inc_new"), mean)
    assert v == {"rolls": 2, "score": 0.75, "n": 4, "ref": 0.25, "ref_n": 4, "margin": 0.5}
    assert F.race_view(recs, "l1b2", F.Path("/w/roots/l1b2_a0"), F.Path("/w/roots/inc_new"), mean) is None


def test_a_wide_edit_that_diverges_late_is_judged_when_its_forks_cost_no_more_than_its_race():
    late = [_dry(str(i), fork_call=8, n_saved=10) for i in range(10)]     # touches all, 0.2 of each run left
    early = [_dry(str(i), fork_call=0, n_saved=10) for i in range(10)]    # touches all from the first call
    ml, me = F.footprint(late), F.footprint(early)
    assert ml["share"] == 1.0 and ml["remaining"] == 2.0 and me["remaining"] == 10.0
    assert F.fec_cost(ml, 2) == 6.0 and F.fec_cost(me, 2) == 30.0
    assert not F.eligible(ml) and not F.eligible(me)                       # share rule alone: both race
    assert F.eligible(ml, max_cost=10) and not F.eligible(me, max_cost=10)
    assert not F.eligible({**ml, "coverage": 0.5}, max_cost=100)           # never on unfaithful replays
    rows = {"late": {"est": {"delta": 0.02, "se": 0.004}, "map": ml},
            "early": {"est": {"delta": 0.02, "se": 0.004}, "map": me}}
    s = F.select(rows, max_cost=10)
    assert s["judged"] == ["late"] and s["fallback"] == ["early"] and s["passed"] == ["late"]
