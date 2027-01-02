import random

from scripts import sham_rules as S


def test_sign_p():
    assert S.sign_p(3, 0) == 1 / 8
    assert S.sign_p(0, 0) == 1.0


def test_betabin_fit_recovers_spread():
    rng = random.Random(0)
    counts = []
    for _ in range(400):
        p = rng.betavariate(2, 2)
        counts.append((sum(rng.random() < p for _ in range(6)), 6))
    a, b = S.fit_betabin(counts)
    assert 0.4 < a / (a + b) < 0.6 and 1.5 < a + b < 8


def test_fec_sham_never_accepts_without_noise():
    rng = random.Random(1)
    q = [1.0] * 30 + [0.0] * 30
    assert not any(any(S.fec_rules(q, q, 180, rng, 1)) for _ in range(300))


def test_sign_rule_calibrated_and_powered():
    rng = random.Random(2)
    q = [rng.random() for _ in range(60)]
    fa = sum(S.fec_rules(q, q, 180, rng, 1)[1] for _ in range(2000)) / 2000
    assert fa <= 0.11
    up = [S.lift(x, 0.5) for x in q]
    assert sum(S.fec_rules(q, up, 180, rng, 1)[1] for _ in range(200)) / 200 > 0.9


def test_naive_rules_accept_noise_often():
    rng = random.Random(3)
    p = [0.5] * 10 + [0.95] * 30
    fa1 = sum(S.val_mean(p, p, rng, 1) for _ in range(2000)) / 2000
    fa8 = sum(S.val_mean(p, p, rng, 8) for _ in range(2000)) / 2000
    assert 0.3 < fa1 < 0.5 and fa8 > fa1
    assert sum(S.unpaired_sign(p, p, rng, 1) for _ in range(2000)) / 2000 <= 0.11
