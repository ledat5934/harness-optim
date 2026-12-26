"""I-69: the limits, the masking of benchmark names, the card checks and the path rules of baselines/b4_bigmove.py."""
import types

import pytest

from baselines import b4_bigmove as G
from benchmarks.common import StepResult


class _Env:
    n = 0
    secret = "answer"

    def step(self, tool, args):
        self.n += 1
        return StepResult("ok")


class _Llm:
    def chat(self, *a, **k):
        return types.SimpleNamespace(prompt_tokens=2, completion_tokens=1)


def _lim(max_steps=2, fin="finish"):
    e, st = _Env(), {"actions": 0, "refused": 0, "calls": 0, "tokens": 0}
    return e, st, *G._limits(e, _Llm(), types.SimpleNamespace(max_steps=max_steps, finish_tool=fin), st)


def test_action_budget_is_enforced_and_finish_still_works():
    raw, st, env, _ = _lim()
    for _ in range(4):
        r = env.step("search", {})
    assert raw.n == 2 and st["refused"] == 2 and "budget" in r.observation
    env.step("finish", {})
    assert raw.n == 3 and not hasattr(env, "secret")


def test_model_calls_are_capped():
    _, st, _, llm = _lim(max_steps=1)
    for _ in range(G.CALLS_PER_STEP):
        llm.chat([])
    with pytest.raises(G.CallCap):
        llm.chat([])
    assert st["tokens"] == 3 * G.CALLS_PER_STEP


def test_benchmark_names_are_refused_and_masked(tmp_path):
    p = G.Papers(tmp_path)
    for q in ("BrowseComp-Plus agents", "App World coding", "Terminal-Bench 2 harness"):
        assert p.search_papers(q).startswith("error")
    assert "browse" not in G.mask("results on BrowseComp and browsecomp-plus").lower()
    assert p.read_paper("2601.00001").startswith("error")


def _card(**k):
    return {**{f: "x" for f in G.FIELDS}, "mechanism": "do this " * 40, "name": "My Card", **k}


def test_cards():
    p = types.SimpleNamespace(seen={"2601.00001": "t"}, read={"2601.00001"})
    c = G._cards({"cards": [_card(sources=["[2601.00001v2]", "9999.00000"])]}, 1, p, None)[0]
    assert c["name"] == "my_card" and c["sources"] == ["2601.00001"]
    for bad in ({"cards": []}, {"cards": [_card(mechanism="short")]}, {"cards": [_card(why="as on AppWorld")]},
                {"cards": [_card(sources=["2601.00002"])]}):
        with pytest.raises(ValueError):
            G._cards(bad, 1, p, None)


def test_paths():
    ok = lambda s: bool(G.ALLOWED.match(s))
    assert ok("variants/agent_loop/x_1.py") and ok("bundle.json")
    assert not ok("variants/other/x.py") and not ok("../h0/registry.py") and not ok("benchmarks/a.py")
