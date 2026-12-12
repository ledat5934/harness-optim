"""Cost-tail helpers for the I-26 gate (baselines/b4_tail.py)."""
import json
import os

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


def test_weighted_quantile_matches_and_weights():
    xs = [3, 1, 4, 1, 5, 9, 2, 6]
    for q in (0.1, 0.5, 0.9, 1.0):
        assert T.wquantile([(x, 1) for x in xs], q) == T.quantile(xs, q)
    assert T.wquantile([], 0.9) == 0.0
    assert T.wquantile([(1, 0.5), (100, 0.5)], 0.9) == 100  # the heavy half decides the top decile


def test_balanced_stats_weigh_tasks_equally():
    rs = [{"task_id": "a", "steps": 5, "tokens": 10, "success": True}] * 9 + \
         [{"task_id": "b", "steps": 50, "tokens": 1000, "success": False}]
    plain, bal = T.tail_stats(rs, cap=50), T.tail_stats(rs, cap=50, balanced=True)
    assert plain["p90_tokens"] == 10 and abs(plain["cap_share"] - 0.1) < 1e-9
    assert bal["p90_tokens"] == 1000 and abs(bal["cap_share"] - 0.5) < 1e-9 and bal["tasks"] == 2
    assert abs(bal["solve"] - 0.5) < 1e-9 and abs(bal["mean_tokens"] - 505) < 1e-9
    assert T.tail_stats(rs, cap=lambda r: None)["cap_share"] == 0  # no budget known: never at the cap


def _traj(tmp_path, name, max_steps):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"events": [{"type": "task", "max_steps": max_steps}, {"type": "llm"}]}))
    return str(p)


def test_run_cap_reads_the_task_budget(tmp_path):
    T._CAPS.clear()
    r = {"benchmark": "bx", "task_id": "t1", "trajectory_path": _traj(tmp_path, "t1", 100)}
    assert T.run_cap(r) == 100 and T.at_cap(r) == 99
    assert T.run_cap({"benchmark": "bx", "task_id": "t1", "trajectory_path": "/nonexistent"}) == 100  # cached
    assert T.run_cap({"benchmark": "bx", "task_id": "t2", "trajectory_path": "/nonexistent"}) is None
    assert T.at_cap({"benchmark": "bx", "task_id": "t2"}) is None


def test_fec_pair_replaces_branched_runs_by_their_first_fork():
    srcs = [{"task_id": t, "trajectory_path": p, "steps": 10, "tokens": 100, "success": False, "benchmark": "bx"}
            for t, p in (("a", "s1"), ("b", "s2"), ("c", "s3"), ("d", "s4"))]
    dry = [{"fork_of": "s1", "branched": False}, {"fork_of": "s2", "branched": True},
           {"fork_of": "s3", "branched": True, "unfaithful": True}, {"fork_of": "s4", "branched": True}]
    forks = [{"fork_of": "s2", "k": 1, "branched": True, "steps": 30, "tokens": 900, "trajectory_path": "f2b"},
             {"fork_of": "s2", "k": 0, "branched": True, "steps": 20, "tokens": 500, "trajectory_path": "f2a"},
             {"fork_of": "s4", "k": 0, "branched": True, "error": "boom"}]
    cand, ref = T.fec_pair(srcs, dry, forks)
    assert [r["trajectory_path"] for r in ref] == ["s1", "s2"]  # s3 unfaithful, s4 no usable fork
    assert [(r["trajectory_path"], r["tokens"]) for r in cand] == [("s1", 100), ("f2a", 500)]
    assert all(r["task_id"] in ("a", "b") and r["benchmark"] == "bx" for r in cand)


def test_judge_uses_common_tasks_and_the_cap(tmp_path):
    T._CAPS.clear()
    tp = {t: _traj(tmp_path, t, 40) for t in "abcz"}

    def rec(t, steps, tok):
        return {"benchmark": "bx", "task_id": t, "trajectory_path": tp[t], "steps": steps, "tokens": tok,
                "success": True}
    ref = [rec("a", 10, 100), rec("b", 10, 100), rec("c", 10, 100)]
    capped = [rec("a", 39, 120), rec("b", 10, 100), rec("z", 39, 10 ** 6)]  # z: no reference run, left out
    g = T.judge(capped, ref)
    assert not g["pass"] and g["why"] == "cap share" and g["cand"]["tasks"] == 2
    assert abs(g["cand"]["cap_share"] - 0.5) < 1e-9 and g["ref"]["tasks"] == 2
    ok = [rec("a", 12, 150), rec("b", 11, 120), rec("c", 10, 90)]
    b = T.brief(T.judge(ok, ref))
    assert b["pass"] and b["p90_ratio"] == 1.5 and set(b["cand"]) == {"n", "tasks", "cap_share", "p90_tokens"}


def test_cost_gate_off_by_default_and_hooked():
    import inspect
    from baselines import b4_comp
    assert T.COST_GATE is False or os.environ.get("B4_COST_GATE") == "1"
    src = inspect.getsource(b4_comp.run)
    assert "_cost_ok(row, cand[\"id\"], got[\"root\"], fe)" in src and "_cost_ok(srow, key, sroot, sf)" in src
