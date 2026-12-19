"""Checks for the exact stratified test, the t tail and the task-level rules in scripts/sham_same_pop.py."""
import importlib.util
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("sham_same_pop", ROOT / "scripts" / "sham_same_pop.py")
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)
from scripts.sham_rules import sign_p  # noqa: E402


def test_hyper_pmf_sums_to_one_and_is_symmetric():
    for kf in (1, 2, 4, 8):
        for t in range(2 * kf + 1):
            pmf = H.hyper_pmf(t, kf)
            assert abs(pmf.sum() - 1) < 1e-12
            # swapping the edit and control labels maps a -> t - a
            for a in range(kf + 1):
                if 0 <= t - a <= kf:
                    assert abs(pmf[a] - pmf[t - a]) < 1e-12


def test_strat_hyper_is_mcnemar_at_one_fork():
    rng = random.Random(0)
    for _ in range(50):
        f = [rng.randint(0, 1) for _ in range(30)]
        c = [rng.randint(0, 1) for _ in range(30)]
        kp = sum(x > y for x, y in zip(f, c))
        km = sum(x < y for x, y in zip(f, c))
        p = H.strat_hyper_p(f, [x + y for x, y in zip(f, c)], 1)
        assert abs(p - sign_p(kp, km)) < 1e-9


def test_t_sf_known_values():
    for t, df, want in ((2.0, 10, 0.03669), (1.0, 3, 0.19550), (3.0, 30, 0.00269), (0.0, 7, 0.5)):
        assert abs(H.t_sf(t, df) - want) < 5e-5


def test_fork_rules_hold_level_without_effect():
    rng, nrng = random.Random(3), np.random.default_rng(3)
    hits = {}
    n = 1500
    for _ in range(n):
        q = [rng.random() for _ in range(30)]
        st = [i % 15 for i in range(30)]
        for k, v in H.fork_rules(q, q, 45, st, rng, 1, nrng, 4, task_runs=[3] * 15).items():
            hits[k] = hits.get(k, 0) + bool(v)
    for k in ("pair_sign", "step_flip", "strat_hyper", "task_flip", "task_t", "hyper_and_task_t"):
        assert hits[k] / n <= 0.13, (k, hits[k] / n)


def test_strat_hyper_p2_matches_equal_sizes_and_race_holds_level():
    rng = random.Random(1)
    a = [rng.randint(0, 4) for _ in range(15)]
    c = [rng.randint(0, 4) for _ in range(15)]
    t = [x + y for x, y in zip(a, c)]
    assert abs(H.strat_hyper_p(a, t, 4) - H.strat_hyper_p2(a, t, [4] * 15, [4] * 15)) < 1e-12
    hits = 0
    for _ in range(800):
        p = [rng.random() for _ in range(20)]
        hits += H.race_hyper(p, p, [5] * 20, rng, 1, 2)
    assert hits / 800 <= 0.13


def test_cost_x_var_prefers_forks_for_small_footprint():
    prior = (1.0, 1.0)
    base = {"n_runs": 60, "tasks": [(3, 6)] * 10, "live": 0.5}
    small = dict(base, pools=[[0, 1]] * 6)
    broad = dict(base, pools=[[0, 1]] * 60, live=1.0)
    assert H.cost_x_var(small, prior, prior)["pick"] == "fork"
    assert H.cost_x_var(broad, prior, prior)["sd_fork"] > H.cost_x_var(small, prior, prior)["sd_fork"]
    # a race with a huge budget per task gets precise; the stored runs of the current harness bound it otherwise
    tiny = dict(base, pools=[[0, 1]] * 60, live=1.0, n_runs=60)
    assert H.cost_x_var(tiny, prior, prior)["budget"] == 480.0


def test_assay_gate_rule():
    assert abs(H.binom_half_cdf(4, 5) - 31 / 32) < 1e-12
    # 3 rescues, 0 regressions in 4 states: Pr[Bin(4, 1/2) <= 3] = 15/16 >= 0.9 -> admitted
    assert H.assay_gate([(1, 0)] * 3 + [(0, 0)], [0, 1, 2, 3])
    # 2 rescues: 7/8 < 0.9, on the boundary, no states left -> rejected
    assert not H.assay_gate([(1, 0)] * 2 + [(0, 0)] * 2, [0, 1, 2, 3])
    # one per task first: task 0's three wins come last within the plan of 20 only if there are other tasks
    assert H.ASSAY_N[-1] == 4


def test_eproc_level_and_power():
    rnd = random.Random(3)
    a, n_sim = 0.05, 400
    null = sum(H.eproc([[(int(rnd.random() < .5), int(rnd.random() < .5)) for _ in range(4)] for _ in range(40)], a)
               for _ in range(n_sim)) / n_sim
    assert null <= a + 0.03
    strong = sum(H.eproc([[(int(rnd.random() < .7), int(rnd.random() < .3)) for _ in range(4)] for _ in range(40)], a)
                 for _ in range(100)) / 100
    assert strong > 0.9
    assert 0 < min(H.EPROC_USED) and max(H.EPROC_USED) <= 1
    H.EPROC_USED.clear()
