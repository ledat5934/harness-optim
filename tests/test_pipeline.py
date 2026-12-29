"""The rules of pipeline/: the split, the score, harnesses as lists of parts, what the sealed part accepts, the merge and the pruning."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "tests")]

import pytest  # noqa: E402

from pipeline import decide as DE  # noqa: E402
from pipeline import harness as HN  # noqa: E402
from pipeline import tasks as TK  # noqa: E402
from test_pipeline_parts import CORE, TOOL  # noqa: E402

BESIDE = "def beside(event, task, steps, act, chat, chat_many, tools, left, memo):\n    return 'x' + event\n"
part = lambda kind, i, code, **k: {"kind": kind, "id": i, "code": code, **k}


def test_split_is_stratified():
    share = {f"t{i}": [0, .5, 1][i % 3] for i in range(30)}
    s = TK.split(list(share), ["v1", "v2"], share)
    away = set(s["sealed"]) - {"v1", "v2"}
    assert len(away) == 10 and not away & set(s["search"]) and len(s["search"]) == 20
    assert [sum(share[t] == x for t in away) for x in (0, .5, 1)] in ([3, 4, 3], [4, 3, 3], [3, 3, 4])


def test_score():
    assert TK.score_of(True, 0) == 1 and TK.score_of(False, 1) == .25 and TK.score_of(False, -1) == -.25
    assert TK.part_of(5, 10, 2, 10) == pytest.approx(3 / 8) and TK.part_of(1, 10, 2, 10) == pytest.approx(-.5) and TK.part_of(0, 0, 0, 0) == 0
    rows = [{"task": "a", "score": 1.0}, {"task": "a", "score": 0.0}, {"task": "b", "score": 0.0}]
    assert TK.mean(rows) == .25


def test_harness(tmp_path):
    h = [part("core", "k1", CORE), part("beside", "b1", BESIDE)]
    r = HN.assemble(h, tmp_path)
    assert (r / "beside_part.py").exists() and HN.component(r, "memory").startswith("core_") and HN.assemble(h, tmp_path) == r
    small = part("small", "s1", (ROOT / "h0/variants/verifier/default.py").read_text().replace('"default"', '"s1_x"'), slot="verifier", vname="s1_x", on="default")
    r2 = HN.assemble([small, *h], tmp_path)
    assert HN.component(r2, "verifier") == "s1_x"
    lost = part("small", "s2", small["code"].replace("s1_x", "s2_x"), slot="verifier", vname="s2_x", on="core_gone")
    assert HN.assemble([lost, *h], tmp_path) is None and HN.fitting([lost, *h], tmp_path)[0] == h
    new = HN.put(h, part("beside", "b2", BESIDE + "\n"))
    assert [p["id"] for p in new] == ["k1", "b2"] and HN.name(new) == "H0+k1+b2"
    assert HN.assemble([], tmp_path) == TK.C.H0_ROOT


def test_subsets_hold_one_part_of_a_kind():
    a, b, c = part("beside", "b1", "x"), part("beside", "b2", "y"), part("small", "s", "z")
    assert sorted(HN.name(h) for h in HN.subsets([a, b, c])) == sorted(["H0", "H0+b1", "H0+b2", "H0+s", "H0+b1+s", "H0+b2+s"])


def test_smaller_versions():
    h = [part("tool", "t1", TOOL), part("beside", "b1", BESIDE)]
    got = HN.smaller(h)
    assert [w for w, _ in got] == ["t1", "b1", "b1 at start", "b1 at result", "b1 at end"]
    twice = HN.smaller(got[2][1])[-1][1]
    ns = {}
    exec(HN.of(twice, "beside")["code"], ns)
    call = lambda e: ns["beside"](e, "", [], None, None, None, [], 1, {})
    assert [call(e) for e in ("start", "result", "end")] == [None, "xresult", None]
    assert [w for w, _ in HN.smaller(twice)] == ["t1", "b1-start-end"]


class Fake:
    """Runs whose result is given by the harness's name"""
    bench = "toy"

    def __init__(self, d, share):
        self.d, self.sealed, self.share, self.store, self.made = d, [f"t{i}" for i in range(20)], share, {}, []

    def runs(self, name, root, tasks, k, out, tag):
        self.made.append((name, k, Path(out).name))
        self.store.setdefault((str(out), name), []).extend({"task": t, "task_id": t, "k": k, "cand": name, "ok": i < self.share(name, Path(out).name) * 20, "score": float(i < self.share(name, Path(out).name) * 20)}
                                                            for i, t in enumerate(tasks))

    def raw(self, out, name=None):
        return [r for (o, n), v in self.store.items() if o == str(out) and name in (None, n) for r in v]

    rows = raw


def sealed(tmp_path, monkeypatch, shares):
    keys = {}
    monkeypatch.setattr(HN, "assemble", lambda h, d: Path(tmp_path))
    tk = Fake(tmp_path, lambda n, f: shares[keys[n]])
    names = {n: [part("beside" if c == "b" else "tool" if c == "t" else "core", c, c) for c in n] for n in shares}
    keys.update({HN.key(h): n for n, h in names.items()})
    return DE.Sealed(tk), names, tk


def test_accepts_only_a_clear_gain(tmp_path, monkeypatch):
    s, h, tk = sealed(tmp_path, monkeypatch, {"": .5, "b": .5, "t": .55, "c": .6})
    assert s.accept(h[""], [h["b"]]) == h[""] and s.left() == 7
    assert s.accept(h[""], [h["t"], h["c"]]) == h["c"] and s.left() == 5
    n = len(tk.made)
    assert s.accept(h[""], [h["t"]]) == h["t"] and len(tk.made) == n and s.left() == 5   # nothing is run or counted twice
    assert DE.Sealed(tk).left() == 5


def test_merge_takes_the_best_and_the_smaller_on_a_tie(tmp_path, monkeypatch):
    s, h, tk = sealed(tmp_path, monkeypatch, {"": .5, "b": .6, "t": .55, "bt": .6})
    s.accept(h[""], [h["b"], h["t"]])
    assert s.merge([{**h["b"][0], "gain": .1}, {**h["t"][0], "gain": .05}], h["b"])[0]["id"] == "b"
    assert s.left() == 5


def test_merge_leaves_out_rejected_parts(tmp_path, monkeypatch):
    s, h, tk = sealed(tmp_path, monkeypatch, {"": .5, "b": .6, "bt": .65})
    monkeypatch.setattr(DE, "GAIN", .08)
    s.accept(h[""], [h["b"]])
    assert s.accept(h["b"], [h["bt"]]) == h["b"]
    assert [p["id"] for p in s.merge([{**h["b"][0], "gain": .1}], h["b"])] == ["b"]


def test_pruning(tmp_path, monkeypatch):
    s, h, tk = sealed(tmp_path, monkeypatch, {"": .4, "c": .6, "t": .5, "ct": .6})
    monkeypatch.setattr(HN, "smaller", lambda x: [(p["id"], [q for q in x if q is not p]) for p in x])
    assert [p["id"] for p in s.prune(h["ct"])] == ["c"]
    assert {f for *_, f in tk.made} == {"prune0.jsonl", "prune1.jsonl"}
