import random

from baselines import b4_triage as TR


def test_constant_and_informative():
    assert TR.constant([1.0, 1.0]) == 1.0 and TR.constant([0.0, 1.0]) is None and TR.constant([]) is None
    assert not TR.informative([1.0, 1.0], [1.0])  # concordant: another roll repeats a known value
    assert TR.informative([1.0, 1.0], [0.0])  # contender differs
    assert TR.informative([0.0, 1.0], [1.0])  # incumbent mixed
    assert TR.informative([], [1.0])  # no incumbent outcome: run it


def test_plan_first_roll_all_then_informative_plus_audit():
    tasks = ["a", "b", "c"]
    inc = {"a": [1.0, 1.0], "b": [0.0, 0.0], "c": [0.0, 1.0]}
    got = {"a": [1.0], "b": [1.0], "c": [0.0]}
    assert TR.plan(tasks, inc, got, "x", 0) == tasks
    assert TR.plan(tasks, inc, got, "x", 1, share=0.0) == ["b", "c"]
    assert TR.plan(tasks, inc, got, "x", 1, share=1.0) == tasks


def test_task_mean_weights_tasks_not_runs():
    assert TR.task_mean({"a": [1.0, 1.0, 1.0], "b": [0.0]}) == 0.5
    assert TR.task_mean({}) == 0.0


def test_simulate_skips_concordant_and_counts_audit_flips():
    rows = {"a": [1.0, 1.0], "b": [1.0, 0.0], "c": [0.0, 1.0]}
    inc = {"a": [1.0, 1.0], "b": [1.0, 1.0], "c": [1.0, 1.0]}
    kept, n, st = TR.simulate(rows, inc, 0.0, random.Random(0))
    assert kept == {"a": [1.0], "b": [1.0], "c": [0.0, 1.0]} and n == 4 and st["audited"] == 0
    kept, n, st = TR.simulate(rows, inc, 1.0, random.Random(0))
    assert n == 6 and st == {"audited": 2, "audit_flips": 1}  # b flipped under audit


def test_audit_draw_is_deterministic():
    assert TR.audited("c:t:1", 0.5) == TR.audited("c:t:1", 0.5)
    assert not TR.audited("c:t:1", 0.0) and TR.audited("c:t:1", 1.0)
