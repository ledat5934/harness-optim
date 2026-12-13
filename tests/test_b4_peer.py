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
