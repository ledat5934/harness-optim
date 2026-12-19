"""B4 I-36 PEER: core-round candidates judged against the other candidates of their round on the same saved runs."""
from __future__ import annotations

import importlib
from pathlib import Path

from baselines import b4_peer as P


def _f(src: str, ok: bool, branched: bool = True, error=None) -> dict:
    return {"fork_of": src, "success": ok, "branched": branched, "error": error, "k": 0}


def _rows():
    # run s1 flips to a win for every candidate (its saved run failed by chance): no candidate earns it.
    # only c1 also wins s2 and s3 where the others do not.
    c1 = {"id": "c1", "status": "admitted", "_recs": [_f("s1", True), _f("s2", True), _f("s3", True)]}
    c2 = {"id": "c2", "status": "admitted", "_recs": [_f("s1", True), _f("s2", False), _f("s3", False)]}
    c3 = {"id": "c3", "status": "admitted", "_recs": [_f("s1", True), _f("s2", False), _f("s4", True)]}
    return [c1, c2, c3]


def test_peer_removes_what_every_candidate_shows_on_a_run(monkeypatch):
    monkeypatch.setattr(P.X, "DENSE", False)
    got = P.peer(_rows())
    assert got["c1"]["n"] == 3 and got["c1"]["mean"] == round((0 + 1 + 1) / 3, 4)
    assert got["c2"]["mean"] == round((0 - 0.5 - 1) / 3, 4)
    assert got["c3"]["n"] == 2  # s4 is its own: no peer forked it
    assert got["c1"]["p"] < got["c2"]["p"]


def test_unbranched_and_failed_forks_do_not_count_and_a_lone_row_gets_nothing(monkeypatch):
    monkeypatch.setattr(P.X, "DENSE", False)
    rows = [{"id": "a", "_recs": [_f("s", True), _f("t", True, branched=False)]},
            {"id": "b", "_recs": [_f("s", False), _f("t", False, error="boom")]}, {"id": "d"}]
    got = P.peer(rows)
    assert got == {"a": {"n": 1, "mean": 1.0, "p": 0.5}, "b": {"n": 1, "mean": -1.0, "p": 1.0}}
    assert P.peer([{"id": "x", "_recs": [_f("s", True)]}]) == {}


def test_flip_p_exact_and_sampled():
    assert P.flip_p([]) == 1.0
    assert P.flip_p([1.0]) == 0.5 and P.flip_p([1.0, 1.0, 1.0]) == 0.125
    assert P.flip_p([0.0, 0.0]) == 1.0
    big = [1.0] * 20
    assert P.flip_p(big) < 0.001


def test_off_by_default_changes_nothing(monkeypatch):
    monkeypatch.delenv("B4_PEER", raising=False)
    importlib.reload(P)
    rows = _rows()
    P.annotate(rows)
    assert not any("peer" in r for r in rows) and not any(P.last(r) or P.blocks(r) for r in rows)


def test_order_and_gate(monkeypatch):
    monkeypatch.setenv("B4_PEER", "order")
    importlib.reload(P)
    monkeypatch.setattr(P.X, "DENSE", False)
    rows = _rows()
    P.annotate(rows)
    assert [r["id"] for r in rows if P.last(r)] == ["c2", "c3"] and sorted(rows, key=P.last)[0]["id"] == "c1"
    assert not any(P.blocks(r) for r in rows)  # order only: nothing is skipped
    monkeypatch.setenv("B4_PEER", "gate")
    monkeypatch.setenv("B4_PEER_MIN", "3")
    importlib.reload(P)
    monkeypatch.setattr(P.X, "DENSE", False)
    rows = _rows()
    P.annotate(rows)
    assert [r["id"] for r in rows if P.blocks(r)] == ["c2"]  # c3 has mean <= 0 too, but on 2 shared runs only
    monkeypatch.setenv("B4_PEER", "bogus")
    importlib.reload(P)
    assert P.MODE == ""
    monkeypatch.delenv("B4_PEER")
    monkeypatch.delenv("B4_PEER_MIN")
    importlib.reload(P)


def test_hooks_in_the_core_round_confirmation():
    src = (Path(P.__file__).parent / "b4_comp.py").read_text(encoding="utf-8")
    assert "PR.annotate(rows)" in src and "key=lambda x: (PR.last(x)," in src and "if PR.blocks(row):" in src


# ---------------------------------------------------------------- I-41 (B4_PEER=or)
def _g(src: str, ok: bool, src_ok: bool, call: int = 3, live: bool = True, terminal: bool = False) -> dict:
    return {"fork_of": src, "success": ok, "src_success": src_ok, "branched": True, "error": None, "k": 0,
            "live": live, "terminal": terminal, "fork_call": call, "root": "r"}


def _round():
    # saved runs a, b were solved, and every candidate's forks of them fail (lucky saved runs, or a real shared harm);
    # c1 also wins three runs its saved source failed. Raw: c1 3 wins / 2 losses, not enough to pass the screen.
    lose = lambda: [_g("a", False, True, call=2), _g("b", False, True, call=5)]  # noqa: E731
    c1 = {"id": "c1", "status": "rejected", "verdict": "INCONCLUSIVE: x", "outcome": {"W": 3, "L": 2},
          "_recs": lose() + [_g(f"d{i}", True, False) for i in range(3)] + [_g("e", False, False)]}
    c2 = {"id": "c2", "status": "rejected", "verdict": "HARMFUL: x", "outcome": {"W": 0, "L": 2},
          "_recs": lose() + [_g(f"d{i}", False, False) for i in range(3)] + [_g("e", False, False)]}
    c3 = {"id": "c3", "status": "admitted", "verdict": "SUPPORTED on training runs (x)", "outcome": {"W": 9, "L": 2},
          "_recs": lose() + [_g(f"d{i}", False, False) for i in range(3)] + [_g("e", True, False)]}
    return [c1, c2, c3]


def test_a_run_most_candidates_flip_the_same_way_is_flagged(monkeypatch):
    monkeypatch.setattr(P, "FLAG_MIN", 3)
    monkeypatch.setattr(P, "FLAG_SHARE", 0.8)
    f = P.flagged(_round())
    assert set(f) == {"a", "b"} and f["a"] == {"dir": "L", "cands": 3, "flipped": 3}
    assert "e" not in f and "d0" not in f  # one of three flips e; d0 is flipped by one candidate
    two = [r for r in _round() if r["id"] != "c3"]
    assert P.flagged(two) == {}  # two candidates are not enough to call a run atypical


def test_one_resample_per_flagged_run_at_its_earliest_live_fork_within_the_cap(monkeypatch):
    monkeypatch.setattr(P, "CTRL_SHARE", 0.2)  # 18 screen forks: at most 3 resamples
    rows = _round()
    rows[1]["_recs"][0] = _g("a", False, True, call=1)  # c2 forked a earlier
    rows[2]["_recs"][1] = _g("b", False, True, call=9, terminal=True)
    forks = P.control_forks(rows, P.flagged(rows))
    assert len(forks) == 2 and {x["fork_of"] for x in forks} == {"a", "b"}
    assert [x["fork_call"] for x in forks if x["fork_of"] == "a"] == [1]
    assert all(not x["terminal"] for x in forks)
    monkeypatch.setattr(P, "CTRL_SHARE", 0.01)
    assert len(P.control_forks(rows, P.flagged(rows))) == 1  # at least one, at most the cap
    assert P.control_forks(rows, {}) == []


def test_retally_compares_forks_of_a_resampled_run_with_the_resample(monkeypatch):
    monkeypatch.setattr(P.X, "DENSE", False)
    recs = _round()[0]["_recs"]
    raw = P.retally(recs, {})
    assert (raw["W"], raw["L"], raw["controlled"]) == (3, 2, 0)
    lucky = P.retally(recs, {"a": {"success": False}, "b": {"success": False}})
    assert (lucky["W"], lucky["L"], lucky["controlled"]) == (3, 0, 2)
    real = P.retally(recs, {"a": {"success": True}, "b": {"success": True}})
    assert (real["W"], real["L"]) == (3, 2)  # the resample solves it too: the losses stand
    term = [_g("a", False, True, terminal=True)]
    assert P.retally(term, {"a": {"success": False}})["L"] == 1  # a terminal fork keeps its exact control


def test_reroute_only_adds_routes(monkeypatch):
    monkeypatch.setattr(P.X, "DENSE", False)
    monkeypatch.setattr(P, "MODE", "or")
    monkeypatch.setattr(P, "CTRL_SHARE", 0.2)
    rows = _round()
    asked = []
    log = P.reroute(rows, lambda forks: asked.extend(forks) or {x["fork_of"]: {"success": False} for x in forks})
    c1, c2, c3 = rows
    assert log["flagged"] == 2 and log["resampled"] == 2 and log["agree"] == 2 and log["routed"] == {"c1": "resample"}
    assert len(asked) == 2
    assert c1["status"] == "admitted" and c1["basis"] == "success" and c1["route_peer"] == "resample"
    assert (c1["outcome"]["W"], c1["outcome"]["L"]) == (3, 0) and c1["outcome_saved"] == {"W": 3, "L": 2}
    assert "I-41" in c1["review"]["reason"]
    assert c2["status"] == "rejected"  # its re-counted evidence has no wins
    assert c3["status"] == "admitted" and c3["outcome"] == {"W": 9, "L": 2}  # admitted rows keep their evidence


def test_reroute_keeps_a_shared_harm_and_is_off_unless_or(monkeypatch):
    monkeypatch.setattr(P.X, "DENSE", False)
    monkeypatch.setattr(P, "MODE", "or")
    monkeypatch.setattr(P, "CTRL_SHARE", 0.2)
    rows = _round()
    log = P.reroute(rows, lambda forks: {x["fork_of"]: {"success": True} for x in forks})
    # the resample solves a and b too: the losses stand, and the peer comparison there is against the resample
    assert log["routed"] == {} and log["agree"] == 0 and rows[0]["status"] == "rejected"
    assert rows[0]["peer_ctrl"]["mean"] < P.peer(_round())["c1"]["mean"]
    rows = _round()
    rows[0]["sentinel"] = {"bad": True}
    P.reroute(rows, lambda forks: {x["fork_of"]: {"success": False} for x in forks})
    assert rows[0]["status"] == "rejected"  # harmful on tasks solved on every roll: never rerouted
    for mode in ("", "order", "gate"):
        monkeypatch.setattr(P, "MODE", mode)
        rows = _round()
        assert P.reroute(rows, lambda forks: 1 / 0) == {} and rows[0]["status"] == "rejected"


def test_i41_hook_in_the_core_round():
    src = (Path(P.__file__).parent / "b4_comp.py").read_text(encoding="utf-8")
    i, j = src.index('if PR.MODE == "or":'), src.index("for row in sorted([x for x in rows if x[\"status\"] == \"admitted\"]")
    assert src.index("PR.annotate(rows)") < i < j and "PR.reroute(rows" in src[i:j] and "resample_at(" in src[i:j]


def test_a_candidate_beating_its_peers_at_p_01_goes_on_with_held_out_runs_alone(monkeypatch):
    monkeypatch.setattr(P.X, "DENSE", False)
    monkeypatch.setattr(P, "MODE", "or")
    monkeypatch.setattr(P, "P_ROUTE", 0.1)
    c1 = {"id": "c1", "status": "rejected", "verdict": "INCONCLUSIVE: x", "outcome": {"W": 1, "L": 1},
          "_recs": [_g(f"s{i}", True, True) for i in range(5)]}
    c2 = {"id": "c2", "status": "rejected", "verdict": "HARMFUL: x", "outcome": {"W": 0, "L": 5},
          "_recs": [_g(f"s{i}", False, True) for i in range(5)]}
    log = P.reroute([c1, c2], lambda forks: 1 / 0)  # two candidates: nothing flagged, nothing resampled
    assert log["flagged"] == 0 and log["routed"] == {"c1": "peers"}
    assert c1["peer_ctrl"]["p"] <= 0.1 and c1["outcome"]["W"] == c1["outcome"]["L"] == c1["outcome"]["n"] == 0
    assert c1["outcome_saved"] == {"W": 1, "L": 1} and "only its held-out runs count" in c1["review"]["reason"]
    assert c2["status"] == "rejected"
    monkeypatch.setattr(P, "P_ROUTE", 0.01)
    c1["status"] = "rejected"
    assert P.reroute([c1, c2], lambda forks: 1 / 0)["routed"] == {}  # 5 runs: p = 1/32 > 0.01
