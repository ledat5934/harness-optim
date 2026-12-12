"""Cost-tail helpers for the I-26 gate (baselines/b4_tail.py)."""
from baselines import b4_tail as T


def runs(spec):
    """spec: list of (steps, tokens, success)."""
    return [{"steps": s, "tokens": t, "success": ok} for s, t, ok in spec]


def test_quantile_nearest_rank():
    assert T.quantile([], 0.9) == 0.0
    assert T.quantile([5], 0.9) == 5
    assert T.quantile(list(range(1, 11)), 0.9) == 9
    assert T.quantile(list(range(1, 11)), 1.0) == 10


def test_tail_stats_skips_errors_and_counts_cap_and_long():
    rs = runs([(40, 100, True), (10, 50, False), (41, 900, False)]) + [{"steps": 40, "tokens": 1, "error": "x"}]
    st = T.tail_stats(rs, cap=40, long_steps=40)
    assert st["n"] == 3 and abs(st["solve"] - 1 / 3) < 1e-9
    assert abs(st["cap_share"] - 2 / 3) < 1e-9 and abs(st["long_share"] - 1 / 3) < 1e-9
    assert st["p90_tokens"] == 900 and abs(st["mean_tokens"] - 350) < 1e-9


def test_gate_blocks_a_token_tail_and_a_cap_tail():
    ref = runs([(10, 100, True)] * 9 + [(12, 150, False)])
    heavy = runs([(10, 100, True)] * 8 + [(30, 400, True), (35, 500, True)])  # p90 400 = 2.67x of 150
    capped = runs([(10, 100, True)] * 9 + [(40, 120, False)])                  # 10% at the cap, ref 0%
    ok = runs([(10, 110, True)] * 9 + [(14, 280, True)])                       # p90 110 <= 2x
    g = T.tail_gate(heavy, ref, cap=40)
    assert not g["pass"] and g["why"] == "p90 tokens" and g["p90_ratio"] > 2
    g = T.tail_gate(capped, ref, cap=40)
    assert not g["pass"] and g["why"] == "cap share"
    assert T.tail_gate(ok, ref, cap=40)["pass"]


def test_gate_boundaries_and_empty_sides():
    ref = runs([(10, 100, True)] * 20)
    at_limit = runs([(10, 200, True)] * 18 + [(40, 200, True)] * 1 + [(10, 100, True)])  # p90 200 = 2.0x, cap 5%
    assert T.tail_gate(at_limit, ref, cap=40)["pass"]
    assert T.tail_gate([], ref, cap=40)["pass"] and T.tail_gate(ref, [], cap=40)["pass"]
