"""scripts/het_offline.py: pure statistics only."""
import importlib.util
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("het_offline", ROOT / "scripts" / "het_offline.py")
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)
ODD = lambda r: list(range(0, r, 2))   # noqa: E731
EVEN = lambda r: list(range(1, r, 2))  # noqa: E731


def test_sign_p_exact():
    assert abs(H.sign_p(3, 1) - 5 / 16) < 1e-12 and H.sign_p(0, 0) == 1.0


def test_tau2_zero_for_constant_effect_and_positive_for_sign_reversal():
    const = {f"t{i}": [1, 1, 1, 1] for i in range(6)}
    assert abs(H.tau2(const)) < 1e-12
    rev = {**{f"a{i}": [1, 1, 1, 1] for i in range(5)}, **{f"b{i}": [-1, -1, -1, -1] for i in range(5)}}
    assert H.tau2(rev) > 0.9


def test_antagonism_found_when_signs_repeat_and_not_for_one_sided_gain():
    rev = {**{f"a{i}": [1, 1, 1, 1] for i in range(6)}, **{f"b{i}": [-1, -1, -1, -1] for i in range(6)}}
    p, A, P, N = H.antag(rev, ODD, EVEN)
    assert p < 0.01 and A > 0.4
    gain = {**{f"a{i}": [1, 1, 1, 1] for i in range(6)}, **{f"z{i}": [0, 0, 0, 0] for i in range(6)}}
    p, A, _, _ = H.antag(gain, ODD, EVEN)
    assert p == 1.0 and A <= 0


def test_antagonism_p_is_not_anti_conservative_under_pure_noise():
    rng = random.Random(1)
    hits, n = 0, 400
    for _ in range(n):
        cells = {f"t{i}": [rng.choice([-1, 0, 0, 1]) for _ in range(4)] for i in range(20)}
        hits += H.antag(cells, ODD, EVEN)[0] <= 0.05
    assert hits / n <= 0.08


def test_bh():
    q = H.bh([0.01, 0.04, 0.03, 0.5])
    assert abs(q[0] - 0.04) < 1e-12 and abs(q[3] - 0.5) < 1e-12
