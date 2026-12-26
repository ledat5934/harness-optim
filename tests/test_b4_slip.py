"""I-20 SLIP pilot: bisection between a recoverable and an unrecoverable point of a failed run. Offline: a fake
resampler with a known chance of success per agent call; no environment, no model."""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_slip as S  # noqa: E402


def sampler(v, seed=0):
    """Resamples from agent call c succeed with chance v(c)."""
    rng = random.Random(seed)
    return lambda c, n: [rng.random() < v(c) for _ in range(n)]


def test_mcv_records_give_one_window_per_run_with_a_recovering_point():
    recs = [{"phase": "mcv", "round": "s1", "fork_of": "a", "fork_call": c, "success": ok, "live": True}
            for c, ok in ((5, True), (5, False), (10, False), (10, False), (15, False), (15, False))]
    recs += [{"phase": "mcv", "round": "s1", "fork_of": "b", "fork_call": c, "success": ok}
             for c, ok in ((4, False), (8, True), (12, True))]
    recs += [{"phase": "mcv", "round": "s1", "fork_of": "c", "fork_call": 3, "success": False},
             {"phase": "mcv", "round": "s2", "fork_of": "a", "fork_call": 10, "success": True},
             {"phase": "mcv", "round": "s1", "fork_of": "a", "fork_call": 12, "success": True, "error": "x"},
             {"phase": "screen", "fork_of": "a", "fork_call": 12, "success": True}]
    pts = S.mcv_points(recs, "s1")
    assert pts["a"] == {5: [True, False], 10: [False, False], 15: [False, False]}
    w = S.windows(pts, {"a": 20, "b": 16, "c": 9})
    assert w == [{"path": "a", "p": 5, "q": 10, "n_calls": 20}, {"path": "b", "p": 12, "q": None, "n_calls": 16}]


def test_a_sharp_point_of_no_return_is_found_exactly_and_is_clean():
    r = S.bisect(sampler(lambda c: 1.0 if c <= 13 else 0.0), 5, 20, 30)
    assert (r["lo"], r["hi"], r["clean"], r["at_end"]) == (13, 14, True, False)
    # probes 12 (ok), 16 (none: 2 + 1 extra), 14 (none: 2 + 1), 13 (ok); then 3 fresh on each side
    assert r["extra"] == 2 and r["draws"] == 2 + 3 + 3 + 2 + 3 + 3
    assert S.shuffled_clean(r["fresh_lo"], r["fresh_hi"]) == 1 / 20


def test_the_clean_share_separates_a_jump_from_a_constant_chance():
    def share(v, n=2000):
        return sum(S.bisect(sampler(v, seed=i), 2, 18, 24)["clean"] for i in range(n)) / n
    jump = share(lambda c: 0.8 if c <= 9 else 0.0)
    flat = share(lambda c: 0.3)
    assert jump > 0.8  # P(>= 2 of 3 at 0.8) = 0.896; the high end is a true zero
    assert 0.04 < flat < 0.11  # 0.216 x 0.343 = 0.074, whatever path the probes took


def test_a_boundary_at_the_end_needs_no_draw_past_the_last_call_and_has_nothing_to_shuffle():
    r = S.bisect(sampler(lambda c: 1.0), 10, None, 16)
    assert (r["lo"], r["hi"], r["at_end"], r["clean"], r["fresh_hi"]) == (15, 16, True, True, [])
    assert S.shuffled_clean(r["fresh_lo"], r["fresh_hi"]) is None


def test_shuffled_clean_is_exact_and_draws_that_failed_to_run_are_not_counted():
    assert S.shuffled_clean([True, True, False], [False] * 3) == 3 / 15
    assert S.shuffled_clean([True, True, True], [False] * 3) == 1 / 20
    assert S.shuffled_clean([True, False, False], [False] * 3) == 0.0
    assert S.shuffled_clean([True, True, False], [True, False, False]) == 1 / 20
    assert S.shuffled_clean([True, True, False], [True, True, False]) == 0.0
    r = S.bisect(lambda c, n: [True] * (n - 1), 3, 6, 10)  # one draw of every batch failed to run, every time
    # one success moves the low end (4, then 5); the boundary gets 2 of 3 fresh draws after 2 more tries: no row
    assert r["clean"] is False and "2 of 3 confirming resamples ran" in r["error"] and r["lost"] == 9
    # shuffled: both runs have 2 successes in 6 draws, all on the low end with chance 3/15
    rows = [{"at_end": False, "clean": True, "fresh_lo": [True, True, False], "fresh_hi": [False] * 3, "draws": 12,
             "extra": 2},
            {"at_end": False, "clean": False, "fresh_lo": [True, False, False], "fresh_hi": [True, False, False],
             "draws": 10, "extra": 0},
            {"at_end": True, "clean": True, "fresh_lo": [True] * 3, "fresh_hi": [], "draws": 7, "extra": 1}]
    assert S.summary(rows) == {"runs": 3, "errors": 0, "inner": 2, "inner_clean": 1, "inner_clean_share": 0.5,
                               "shuffled_clean_share": 0.2, "at_end": 1, "at_end_clean": 1, "draws": 29,
                               "extra_draws": 3, "lost_draws": 0}


def test_the_pilot_script_bisects_each_window_with_a_fresh_branch_per_draw(tmp_path, monkeypatch):
    import json
    import llm
    from baselines import b4_branch as V
    from baselines import b4_comp as M
    from baselines import b4_diff as D
    from baselines import common as C
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import slip_pilot as P
    root = tmp_path / "roots" / "inc"
    root.mkdir(parents=True)
    runs = {}
    for name, n in (("a", 20), ("b", 16)):
        f = tmp_path / f"{name}.json"
        f.write_text("{}")
        runs[str(f)] = n
    a, b = sorted(runs)
    recs = [{"phase": "sig_train", "trajectory_path": a, "success": False, "split": "train", "task_id": "t1"},
            {"phase": "sig_train", "trajectory_path": b, "success": False, "split": "train", "task_id": "t2"}]
    recs += [{"phase": "mcv", "round": "s1", "root": str(root), "fork_of": a, "fork_call": c, "success": ok,
              "live": True} for c, ok in ((5, True), (5, False), (10, False), (10, False))]
    recs += [{"phase": "mcv", "round": "s1", "root": str(root), "fork_of": b, "fork_call": 12, "success": True,
              "live": True}]
    monkeypatch.setattr(C, "use_protocol", lambda p: None)
    monkeypatch.setattr(C, "OUT", tmp_path)
    from baselines import b4_repertoire as B
    (tmp_path / f"{B.TAG}_appworld.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    monkeypatch.setattr(V, "load_events", lambda p: [{"n": runs[p]}])
    monkeypatch.setattr(M, "agent_calls", lambda ev: ev[0]["n"])
    monkeypatch.setattr(M, "ref_cache", lambda bench, root: tmp_path / "cache")
    monkeypatch.setattr(llm, "LLM", lambda: object())
    seen = []

    def run_diff(bench, split, srcs, root_, src_root, client, tag, out, cache, k=0, workers=4, label=None):
        (src,) = srcs
        seen.append((src["trajectory_path"], src["fork_at"], tag, k))
        ok = src["fork_at"] <= (7 if src["trajectory_path"] == a else 99)  # a: no return after call 7
        return [{"success": ok, "live": True}]
    monkeypatch.setattr(D, "run_diff", run_diff)
    monkeypatch.setattr(sys, "argv", ["slip_pilot.py", "appworld", "--runs", "0", "--par", "2"])
    P.main()
    res = json.loads((tmp_path / f"slip_{B.TAG}_appworld_s1.json").read_text())
    got = {r["p"]: r for r in res["runs"]}
    assert (got[5]["lo"], got[5]["hi"], got[5]["clean"]) == (7, 8, True)
    assert (got[12]["lo"], got[12]["at_end"], got[12]["clean"]) == (15, True, True)
    assert res["summary"]["inner_clean"] == 1 and res["summary"]["at_end_clean"] == 1
    keys = [(p, c, k) for p, c, _, k in seen]
    assert len(keys) == len(set(keys))  # every draw at a call is a new branch index: a fresh resample
    assert all(t.endswith(f"_slip{c}") for _, c, t, _ in seen)


def test_a_run_whose_resamples_all_failed_to_run_is_left_out_not_bisected_on_nothing():
    r = S.bisect(lambda c, n: [], 2, None, 12)
    assert r["error"] and not r["clean"] and r["draws"] == 0
    ok = S.bisect(lambda c, n: [c <= 6] * n, 2, None, 12)
    s = S.summary([{**r, "run": "a"}, {**ok, "run": "b"}])
    assert s["errors"] == 1 and s["runs"] == 1 and s["inner"] == 1 and s["inner_clean"] == 1


def test_draws_that_failed_to_run_are_drawn_again_so_no_decision_rests_on_fewer_resamples_than_fixed():
    calls = []

    def flaky(c, n):  # the first batch at each call loses one draw; draws again run in full
        calls.append((c, n))
        first = sum(1 for x, _ in calls if x == c) == 1
        return [c <= 13] * (n - 1 if first and n > 1 else n)
    r = S.bisect(flaky, 5, 20, 30)
    assert (r["lo"], r["hi"], r["clean"], r["at_end"]) == (13, 14, True, False) and not r.get("error")
    assert r["lost"] == 4 and all(len(v) >= 2 for v in r["probes"].values())  # one lost at 12, 16, 14, 13
    assert len(r["fresh_lo"]) == 3 and len(r["fresh_hi"]) == 3

    ran = set()

    def once(c, n):  # one draw in all runs at each call: "no success" in 1 is no reason to move the end
        if c in ran:
            return []
        ran.add(c)
        return [False]
    h = S.bisect(once, 2, 10, 12)
    assert h["error"] and "1 of 3 resamples ran" in h["error"] and (h["lo"], h["hi"]) == (2, 10)
    assert S.summary([h])["errors"] == 1 and S.summary([h])["lost_draws"] == h["lost"] > 0
