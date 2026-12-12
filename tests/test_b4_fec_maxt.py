"""I-26a: max-T adjusted p-values for the designs FEC selects among (b4_fec.maxt_p, select(pvals=...))."""
import random

from baselines import b4_fec as F


def _vals(n, nonzero, seed=0):
    rng = random.Random(seed)
    return {f"r{i}": (rng.choice(nonzero) if i < len(nonzero) * 3 else 0.0) for i in range(n)}


def test_three_wins_out_of_thirty_is_one_in_eight():
    v = {f"r{i}": (0.5 if i < 3 else 0.0) for i in range(30)}
    p = F.maxt_p({"a": v}, draws=20000, seed=1)["a"]
    assert abs(p - 0.125) < 0.01  # exact sign test: all three of one sign
    v4 = {f"r{i}": (0.5 if i < 4 else 0.0) for i in range(30)}
    assert abs(F.maxt_p({"a": v4}, draws=20000, seed=1)["a"] - 0.0625) < 0.008


def test_identical_designs_cost_nothing_and_independent_ones_cost_about_bonferroni():
    rng = random.Random(3)
    base = {f"r{i}": (1.0 if i < 14 else -1.0 if i < 20 else 0.0) for i in range(120)}  # t about 1.8
    one = F.maxt_p({"a": base}, draws=4000, seed=2)["a"]
    twin = F.maxt_p({"a": base, "b": dict(base)}, draws=4000, seed=2)
    assert abs(twin["a"] - one) < 0.02 and twin["a"] == twin["b"]
    # an independent second design (other runs) roughly doubles a small p, as Bonferroni would
    other = {f"s{i}": rng.choice([-1.0, 0.0, 1.0]) for i in range(120)}
    both = F.maxt_p({"a": base, "c": other}, draws=4000, seed=2)
    assert one < both["a"] <= min(1.0, 2 * one + 0.03)


def test_no_effect_rarely_passes():
    rng = random.Random(7)
    passes = 0
    for t in range(40):
        vals = {d: {f"r{i}": rng.choice([-1.0, 0.0, 0.0, 1.0]) for i in range(60)} for d in ("a", "b", "c")}
        p = F.maxt_p(vals, draws=800, seed=t)
        passes += min(p.values()) <= 0.1
    assert passes <= 9  # family-wise level 0.1 over 40 null families (expected 4)


def test_estimate_per_run_and_select_with_pvals():
    dry = [{"fork_of": "a", "branched": True, "terminal": True}, {"fork_of": "b", "branched": False},
           {"fork_of": "c", "branched": True, "terminal": True}]
    est = F.estimate(dry, {"a": [1.0, 1.0], "c": [0.0, 1.0]}, {}, {"a": 0.0, "b": 0.0, "c": 0.0}, per_run=True)
    assert est["values"] == {"a": 1.0, "b": 0.0, "c": 0.5}
    assert "values" not in F.estimate(dry, {"a": [1.0, 1.0], "c": [0.0, 1.0]}, {}, {"a": 0.0, "b": 0.0, "c": 0.0})
    m = {"coverage": 1.0, "share": 0.1}
    rows = {"x": {"map": m, "est": {"delta": 0.05, "se": 0.031}}, "y": {"map": m, "est": {"delta": 0.08, "se": 0.05}}}
    assert F.select(rows)["passed"] == []  # Bonferroni, z 1.645 for two: neither clears it
    sel = F.select(rows, pvals={"x": 0.06, "y": 0.2})
    assert sel["passed"] == ["x"] and sel["maxt_p"] == {"x": 0.06, "y": 0.2}
    neg = {"z": {"map": m, "est": {"delta": -0.01, "se": 0.001}}}
    assert F.select(neg, pvals={"z": 0.01})["passed"] == []  # a negative estimate never passes
