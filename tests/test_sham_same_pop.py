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
