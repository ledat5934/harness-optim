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
