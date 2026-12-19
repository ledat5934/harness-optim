"""I-42c acceptance statistics (scripts/i42c_graft.py): pure functions only."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("i42c_graft", ROOT / "scripts" / "i42c_graft.py")
G = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(G)


def test_group_stat_counts_untouched_tasks_as_zero():
    d = {"a": [1.0, 1.0, 0.0], "b": [0.0, 0.0, 0.0]}
    assert abs(G.group_stat(d, 4) - (2 / 3) / 4) < 1e-9


def test_sign_p_is_the_exact_binomial_tail_over_pairs_that_differ():
    d = {"a": [1.0, 1.0, 0.0], "b": [1.0, -1.0, 0.0], "c": [0.0, 0.0, 0.0]}  # K+ = 3, K- = 1
    assert abs(G.sign_p(d) - 5 / 16) < 1e-12
    assert G.sign_p({"a": [0.0, 0.0]}) == 1.0
    assert abs(G.sign_p({f"t{i}": [1.0] for i in range(7)}) - 1 / 128) < 1e-12


def test_min_pairs_is_the_fewest_all_win_pairs_that_can_pass():
    assert G.min_pairs(3) == 7 and G.min_pairs(2) == 6 and G.min_pairs(1) == 5
    for m in (1, 2, 3):
        k = G.min_pairs(m)
        assert 0.5 ** k <= G.ALPHA / m < 0.5 ** (k - 1)


def test_breadth():
    d = {"a": [1.0, 0.0], "b": [-1.0, 0.0], "c": [0.0, 0.0], "e": [1.0, 1.0]}
    assert G.breadth(d) == (2, 1)


def test_select_uses_all_rolls_and_breaks_ties_by_gate_rank():
    c = {"x": {"a": [1.0, 1.0, -1.0]}, "y": {"a": [0.0, 1.0, 1.0]}, "z": {"a": [1.0, 0.0, 1.0]}}
    assert G.select(c, 10) == "y"


def test_rank_key_prefers_later_round_then_clean_wins():
    rows = [("old", G.rank_key(1, 6, 0)), ("churn", G.rank_key(2, 12, 10)), ("clean", G.rank_key(2, 2, 0))]
    assert [n for n, k in sorted(rows, key=lambda x: x[1])] == ["clean", "churn", "old"]


def test_decide_accepts_broad_gain_and_rejects_single_task_fluke():
    broad = {f"t{i}": [1.0, 1.0, 1.0] for i in range(6)}
    dec = G.decide(broad, 30, 3, 3, big=True)
    assert dec["accept"] and dec["rolls_up"] == 3
    fluke = {"t0": [1.0, 1.0, 1.0, 1.0, 1.0]}
    dec = G.decide(fluke, 10, 5, 2, big=False)
    assert not dec["accept"] and not dec["checks"]["breadth"]


def test_decide_needs_a_gain_on_at_least_half_the_rolls():
    d = {f"t{i}": [1.0, 0.0, 0.0] for i in range(9)}  # every gain on one roll: p and D pass, the rolls check fails
    dec = G.decide(d, 30, 3, 1, big=True)
    assert dec["checks"]["p"] and dec["checks"]["gain"] and not dec["checks"]["rolls"] and not dec["accept"]
    d = {f"t{i}": [1.0, 1.0, 0.0] for i in range(8)}  # the last roll flat: still passes (no held-out roll now)
    assert G.decide(d, 30, 3, 1, big=True)["accept"]


def test_interference_counts_edits_that_win_in_one_group_and_lose_in_another():
    wl = {("e1", 0): [3, 0], ("e1", 1): [0, 2], ("e2", 0): [3, 0], ("e2", 1): [1, 1], ("e3", 2): [0, 0]}
    got = G.interference(wl)
    assert got == {"edits": 3, "conflicting": 1, "share": round(1 / 3, 4)}
