"""I-82, no model calls: how good is a choice among 12 combinations on 50 training tasks? Success per task follows a logistic model whose spread over
tasks is set to BrowseComp-Plus (two rolls agree far more often than chance); every part has a mean effect and an effect of its own per task."""
from __future__ import annotations

import math
import random

SPREAD, OWN, BASE = 2.6, 1.0, -2.6     # sd of task difficulty, sd of a part's effect over tasks, difficulty of the mean task (logits)
sig = lambda x: 1 / (1 + math.exp(-x))
# mean effect in logits of: current, MR, tool, last step
WORLDS = {"every part helps": (.9, 1.3, .4, .5), "the tool hurts": (.9, 1.3, -.4, .5), "the tool hurts MR only": (.9, 1.3, .4, .5),
          "nothing but the bases helps": (.9, 1.3, 0, 0)}


def world(e, rng, n, clash=0.0):
    """version -> true success probability per task"""
    P = {}
    d = [rng.gauss(BASE, SPREAD) for _ in range(n)]
    own = {k: [rng.gauss(0, OWN) for _ in range(n)] for k in ("current", "MR", "tool", "answer")}
    for b, eb in (("H0", None), ("current", e[0]), ("MR", e[1])):
        for t in (0, 1):
            for a in (0, 1):
                P[b, t, a] = [sig(d[i] + (0 if eb is None else eb + own[b][i]) + t * (e[2] + own["tool"][i] + (clash if b == "MR" else 0)) + a * (e[3] + .3 * own["answer"][i]))
                              for i in range(n)]
    return P


def one(e, clash, rng, first, kept, more, n=50):
    train, new = world(e, rng, n, clash), world(e, rng, 1500, clash)
    true = {m: sum(p) / len(p) for m, p in new.items()}
    got = {m: 0 for m in train}

    def run(arms, k):
        for b, t in arms:
            for i in range(n):
                for _ in range(k):
                    u = rng.random()  # the last step acts on the same run
                    for a in (0, 1):
                        got[b, t, a] += u < train[b, t, a][i]
    arms = [(b, t) for b in ("H0", "current", "MR") for t in (0, 1)]
    run(arms, first)
    order = lambda ms: sorted(ms, key=lambda m: (-got[m], (m[0] != "H0") + m[1] + m[2]))
    lead = list(dict.fromkeys((b, t) for b, t, _ in order(got)))[:kept]
    run(lead, more)
    pick = order([m for m in got if m[:2] in lead])[0]
    return true[pick], max(true.values()), true["MR", 1, 1], true["MR", 0, 0], true["current", 0, 0]


if __name__ == "__main__":
    for name, e in WORLDS.items():
        clash = -1.0 if "MR only" in name else 0.0
        for plan in ((2, 2, 3), (3, 3, 3), (5, 3, 5)):
            rng = random.Random(82)
            x = [one(e, clash, rng, *plan) for _ in range(300)]
            m = [sum(c) / len(x) for c in zip(*x)]
            print(f"{name}, rolls {plan}: picked {m[0]:.1%}, best possible {m[1]:.1%}, all parts together {m[2]:.1%}, best base alone {m[3]:.1%}, "
                  f"current {m[4]:.1%}; picked is worse than current in {sum(a[0] < a[4] - .001 for a in x) / len(x):.0%}", flush=True)
