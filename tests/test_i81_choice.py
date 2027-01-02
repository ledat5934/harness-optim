"""I-81 kill test: the two choice rules on made-up scores (scripts/i81_choice.py)."""
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def K(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import i81_choice
    return i81_choice


def scores(tools, n=(35, 15, 300), seed=0):
    """tools: name -> (gain on seen, gain on unseen) per metric as probabilities on top of a base of 0.3"""
    rng = random.Random(seed)
    S = {"original": {}}
    for j, p in enumerate(("fit", "hidden", "confirm")):
        S["original"][p] = {f"{p}{t}": {"met": .3, "answer": .3} for t in range(n[j])}
        for i, g in tools.items():
            S.setdefault(i, {})[p] = {t: {m: float(rng.random() < .3 + g[m][p != "fit"]) for m in ("met", "answer")} for t in S["original"][p]}
    return S


def test_a_tool_that_only_learned_the_seen_questions_is_left_out_by_the_hidden_rule(K):
    S = scores({"s1t1": {"met": (.6, .0), "answer": (.6, .05)}, "s1t2": {"met": (.3, .4), "answer": (.3, .4)}, "s2t1": {"met": (.5, .02), "answer": (.6, .02)}})
    _, C, got, pick = K.table(S, draws=200)
    assert pick["B"] == "s1t2" and min(got["B"][m] - got["A"][m] for m in K.METRICS) > .05
    assert K.verdict({m: got["B"][m] - got["A"][m] for m in K.METRICS})


def test_a_loss_in_one_score_is_not_paid_for_by_the_other(K):
    S = scores({"s1t1": {"met": (.6, .6), "answer": (.0, -.3)}, "s1t2": {"met": (.3, .3), "answer": (.3, .3)}})
    pick = K.table(S, draws=1)[3]
    assert pick["met only"] == "s1t1" and pick["B"] == "s1t2"


def test_no_tool_is_picked_when_none_is_better(K):
    S = scores({"s1t1": {"met": (-.3, -.3), "answer": (-.3, -.3)}})
    _, _, got, pick = K.table(S, draws=5)
    assert pick == {"A": None, "B": None, "met only": None} and got["B"]["met"] == 0


def test_the_registered_limits(K):
    assert K.verdict({"met": .01, "answer": -.01}) and not K.verdict({"met": .009, "answer": .009}) and not K.verdict({"met": .2, "answer": -.011})


def test_rank_agreement(K):
    assert K.spearman([1, 2, 3], [2, 4, 9]) == pytest.approx(1) and K.spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1) and K.spearman([1, 1, 1], [1, 2, 3]) == 0
