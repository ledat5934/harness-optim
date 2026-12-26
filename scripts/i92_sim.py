"""I-92, before its first run: how should a session spend its runs, on more programs or on running the leading programs again?
Made-up programs around the starting point's own per-question success rates (stored runs, 45 unseen questions); no model call, aggregates only.

  python scripts/i92_sim.py BENCH
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SESSIONS, N, UNSEEN, REPS = 4, 35, 45, 3000
# plan: trials, leaders run again, extra rolls each, programs per session that go to the 45 unseen questions, rolls there
PLANS = {"registered: 10 trials, 1 leader": (10, 0, 0, 1, 3), "10 trials, 2 leaders go on": (10, 0, 0, 2, 3), "16 trials, 1 leader": (16, 0, 0, 1, 3),
         "10 trials, 3 leaders 2 rolls more": (10, 3, 2, 1, 3), "10 trials, 3 leaders 1 roll more": (10, 3, 1, 1, 3),
         "7 trials, 3 leaders 1 roll more": (7, 3, 1, 1, 3), "10 trials, 3 leaders 2 rolls more, 2 go on": (10, 3, 2, 2, 3),
         "10 trials, 1 leader, 6 rolls unseen": (10, 0, 0, 1, 6)}


def main(bench):
    v = collections.defaultdict(list)
    for r in map(json.loads, open(ROOT / "results" / "i89" / bench / "L" / "runs.jsonl")):
        if r["cand"] == "s3t8":
            v[r["task_id"]].append(bool(r["success"]))
    p = np.array([(sum(x) + .3) / (len(x) + 1) for x in v.values()])  # slightly pulled to 0.3: six rolls cannot show 0 or 1
    base = np.log(p / (1 - p))
    rng = np.random.default_rng(92)
    sig = lambda x: 1 / (1 + np.exp(-x))
    print(f"starting point {p.mean():.1%}; one roll of {N} questions has a standard error of {np.sqrt((p * (1 - p)).mean() / N):.1%}")
    for mu, tau, own in ((-.3, .5, .5), (0, .5, .8), (-.3, 1., .8)):
        print(f"programs: mean shift {mu}, spread {tau}, per question {own} (log-odds)")
        for name, (trials, lead, more, go, rolls) in PLANS.items():
            gain, best = [], []
            for _ in range(REPS):
                q, u = rng.choice(base, N), rng.choice(base, UNSEEN)
                d = rng.normal(mu, tau, (SESSIONS, trials))
                fit = sig(q + d[..., None] + rng.normal(0, own, (SESSIONS, trials, N)))
                s = rng.binomial(1, fit).mean(-1)
                n = np.ones_like(s)
                for j in range(SESSIONS if lead else 0):
                    for t in np.argsort(-s[j], kind="stable")[:lead]:
                        s[j, t] = (s[j, t] + rng.binomial(more, fit[j, t]).mean()) / (1 + more)
                        n[j, t] = 2
                key = s + 10 * (n == n.max(1, keepdims=True))  # a leader that was run again goes before the others
                cand = [d[j, t] for j in range(SESSIONS) for t in np.argsort(-key[j], kind="stable")[:go]] + [None]
                true = [sig(u + (0 if x is None else x) + (0 if x is None else rng.normal(0, own, UNSEEN))) for x in cand]
                seen = [rng.binomial(rolls, t).mean() / rolls for t in true]
                k = max(range(len(cand)), key=lambda i: (seen[i], cand[i] is None))
                pop = lambda x: 0. if x is None else float(sig(base[:, None] + x + own * Z).mean() - p.mean())
                gain.append(pop(cand[k]))
            print(f"  {name}: true gain of what is chosen {np.mean(gain):+.1%} (10% worst {np.quantile(gain, .1):+.1%}); "
                  f"runs {SESSIONS * N * (trials + lead * more) + UNSEEN * rolls * (SESSIONS * go + 1)}", flush=True)


Z = np.random.default_rng(1).normal(0, 1, 200)
if __name__ == "__main__":
    main(sys.argv[1])
