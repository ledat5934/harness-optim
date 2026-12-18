import random

from scripts import sham_rules as S


def test_sign_p():
    assert S.sign_p(3, 0) == 1 / 8
    assert S.sign_p(0, 0) == 1.0


def test_constant_pools_never_accept():
    row = {"m": 1, "pools": [[1.0, 1.0, 1.0]] * 20 + [[0.0, 0.0]] * 20}
    rng = random.Random(0)
    assert not any(any(S.fec_sham(row, rng, 180)) for _ in range(200))


def test_paired_sham_calibrated_on_noisy_pools():
    rng = random.Random(1)
    row = {"m": 1, "pools": [[float(rng.random() < 0.5) for _ in range(4)] for _ in range(60)]}
    acc = [S.fec_sham(row, rng, 180) for _ in range(3000)]
    assert sum(a for a, _ in acc) / len(acc) <= 0.13
    assert sum(b for _, b in acc) / len(acc) <= 0.11


def test_naive_rules_accept_noise_often():
    rng = random.Random(2)
    pt = {f"t{i}": [0.0, 1.0] for i in range(10)} | {f"u{i}": [1.0, 1.0] for i in range(30)}
    fa1 = sum(S.val_mean_accepts(pt, rng, 1) for _ in range(2000)) / 2000
    fa8 = sum(S.val_mean_accepts(pt, rng, 8) for _ in range(2000)) / 2000
    assert 0.3 < fa1 < 0.5 and fa8 > fa1
    assert sum(S.batch_gate_accepts(pt, rng, 1) for _ in range(2000)) / 2000 > 0.4
