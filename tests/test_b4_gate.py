"""I-25 GATE (baselines/b4_gate.py): gates learned from FEC forks, cross-fitted by task."""
import random

from baselines import b4_gate as G


def _cases(n_tasks, f, seed=0, runs_per_task=1):
    rng = random.Random(seed)
    out = []
    for t in range(n_tasks):
        for r in range(runs_per_task):
            row = {"x": rng.randint(0, 9), "y": rng.randint(0, 9), "is_last": 1}
            out.append({"task": f"t{t}", "run": f"t{t}/{r}", "v": f(row, rng), "row": row})
    return out


def test_cuts_and_atoms():
    assert G.cuts([1, 1, 1]) == []
    assert G.cuts([0, 1]) == [0.5]
    assert len(G.cuts(range(100))) == G.N_CUTS
    a = G.atoms([{"x": 0, "is_last": 1}, {"x": 2, "is_last": 1}])
    assert [e for e, _ in a] == ["x <= 1", "x >= 1"]  # is_last is constant where an ending call is decided: skipped


def test_holds_and_gates():
    assert G.holds(("x", ">=", 5), {"x": 5}) and not G.holds(("x", ">=", 5), {"x": 4})
    assert not G.holds(("x", ">=", 5), {})  # a missing feature never holds
    both = (("x", ">=", 5), ("y", "<=", 2))
    assert G.holds(both, {"x": 7, "y": 1}) and not G.holds(both, {"x": 7, "y": 3})
    g = G.gates([{"x": 0, "y": 0}, {"x": 1, "y": 1}], terms=2)
    names = [e for e, _ in g]
    assert names[:2] == ["True", "False"] and "x <= 0.5 and y <= 0.5" in names
    assert not any(e.startswith("x") and " and x" in e for e in names)  # no conjunction on one feature


def test_fit_prefers_the_helpful_region_and_respects_min_keep():
    cases = [{"task": i, "run": i, "v": 1.0 if i >= 6 else -0.5, "row": {"x": i}} for i in range(10)]
    expr, cond = G.fit(cases, G.gates([c["row"] for c in cases]), min_keep=3)
    assert G.holds(cond, {"x": 7}) and not G.holds(cond, {"x": 2}), expr
    # a single helpful case is not enough to stand alone
    one = [{"task": i, "run": i, "v": 1.0 if i == 9 else 0.0, "row": {"x": i}} for i in range(10)]
    expr, _ = G.fit(one, G.gates([c["row"] for c in one]), min_keep=3)
    assert expr == "True"  # ties on the sum go to the gate keeping more runs
    neg = [{"task": i, "run": i, "v": -1.0, "row": {"x": i}} for i in range(10)]
    assert G.fit(neg, G.gates([c["row"] for c in neg]))[0] == "False"


def test_folds_follow_tasks_not_order():
    tasks = [f"t{i}" for i in range(50)]
    a = {t: G.fold_of(t, 2) for t in tasks}
    b = {t: G.fold_of(t, 2) for t in reversed(tasks)}
    assert a == b and set(a.values()) == {0, 1}
    cases = _cases(20, lambda row, rng: 0.0, runs_per_task=3)
    res = G.crossfit(cases, n_runs=60, n_tasks=20)
    assert sum(f["test"] for f in res["folds"]) == 60  # every run is scored once, by a gate not trained on its task


def test_crossfit_recovers_a_real_region():
    # the edit helps where x >= 5 and hurts elsewhere: its plain effect is about 0, the gated one is positive
    cases = _cases(80, lambda row, rng: (1.0 if row["x"] >= 5 else -1.0) * (rng.random() < 0.6))
    res = G.crossfit(cases, n_runs=100, n_tasks=80)
    assert abs(res["plain"]["delta"]) < 0.15
    assert res["delta"] > res["plain"]["delta"] + 0.15
    assert res["gate"].startswith("x >= ") and G.passes(res, 1.282)


def test_crossfit_on_noise_does_not_pass():
    cases = _cases(60, lambda row, rng: rng.choice([-1.0, 0.0, 0.0, 1.0]), seed=3)
    res = G.crossfit(cases, n_runs=60, n_tasks=60)
    assert not G.passes(res, 1.282)
    assert res["delta"] <= res["plain"]["delta"] + 3 * res["se"] + 1e-9


def test_true_only_reproduces_the_plain_estimate():
    cases = _cases(30, lambda row, rng: rng.choice([-1.0, 1.0]), seed=5)
    full = G.crossfit(cases, n_runs=40, n_tasks=30, k=2)
    G_TRUE = [("True", True)]
    orig = G.gates
    try:
        G.gates = lambda rows, terms=1, n=G.N_CUTS: G_TRUE
        res = G.crossfit(cases, n_runs=40, n_tasks=30)
    finally:
        G.gates = orig
    assert res["delta"] == res["plain"]["delta"] == full["plain"]["delta"]
    assert res["se"] == res["plain"]["se"]


def test_passes_needs_a_narrowing_gate():
    res = {"gate": "True", "delta": 0.5, "se": 0.01, "se_task": 0.01}
    assert not G.passes(res, 1.282)  # the edit as it is: FEC's own call
    assert not G.passes({**res, "gate": "False"}, 1.282)
    assert G.passes({**res, "gate": "x >= 5"}, 1.282)
    assert not G.passes({**res, "gate": "x >= 5", "se_task": 0.5}, 1.282)  # the task-clustered SE counts


def test_state_row_maps_actions_to_the_tested_row():
    rows = [{"step": 1}, {"step": 2}, {"step": 3}]
    assert G.state_row(rows, 0) == {}
    assert G.state_row(rows, 2) == {"step": 2}  # the request after action 2: the trigger held at row 2
    assert G.state_row(rows, 3) == {"step": 3}  # terminal: the ending call as it is decided
    assert G.state_row(rows, 9) == {"step": 3}
    assert G.state_row([], 2) == {}
