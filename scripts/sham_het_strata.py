"""Round-29 check (aggregate numbers only), after Gemini's objection: under a zero-mean task-level effect (het_zero of
scripts/sham_same_pop.py: each task gets a random sign, the edit moves its chance by sign * c * min(x, 1 - x)), does
buying power with more draws per validation call (2+2 then 8+8) admit such an edit more often than buying it with
more distinct tasks (strata from extra tasks of the same population, 2+2 then 4+4)? Each edit alone (m = 1, alpha
0.1); gates: the exact two-look test alone, and with the I-49c task-level sign-flip test as an extra condition (when
the edit touches >= 6 tasks). Every admission under het_zero is a false claim of a gain that carries over."""
import collections, json, random, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.sham_same_pop import load, post, fail_share, strat_hyper_p2, flip_p  # noqa: E402
from scripts.sham_rules import fit_betabin, lift  # noqa: E402

DESIGNS = {"val_G4": (1.0, 4), "val_G8": (1.0, 8), "val+0.5tasks_G4": (1.5, 4), "val+1tasks_G4": (2.0, 4)}
ALPHA, TASK_MIN = 0.1, 6


def judge(q, qe, step_task, k2, rng, nrng):
    """(exact two-look admits, exact and task sign-flip admits)."""
    S = len(q)
    fk = [sum(rng.random() < x for _ in range(2)) for x in qe]; ct = [sum(rng.random() < x for _ in range(2)) for x in q]
    if sum(fk) - sum(ct) <= 0:
        return False, False
    fk2 = [sum(rng.random() < x for _ in range(k2)) for x in qe]; ct2 = [sum(rng.random() < x for _ in range(k2)) for x in q]
    p = strat_hyper_p2(fk + fk2, [a + b for a, b in zip(fk, ct)] + [a + b for a, b in zip(fk2, ct2)],
                       [2] * S + [k2] * S, [2] * S + [k2] * S)
    ok = p <= ALPHA
    by = collections.defaultdict(float)
    for i, ti in enumerate(step_task):
        by[ti] += (fk[i] + fk2[i]) / (2 + k2) - (ct[i] + ct2[i]) / (2 + k2)
    if len(by) >= TASK_MIN:
        return ok, ok and flip_p(np.array(list(by.values())), nrng) <= ALPHA
    return ok, ok


def main():
    bench = sys.argv[1] if len(sys.argv) > 1 else "appworld"
    sims = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    rng, nrng = random.Random(5), np.random.default_rng(5)
    rows = load(bench)
    prior_s = fit_betabin([(sum(p), len(p)) for r in rows for p in r["pools"] if p])
    res = collections.defaultdict(collections.Counter)
    for r in rows:
        steps = [(sum(p), len(p)) for p in r["pools"]]
        if not steps: continue
        nt = len(r["tasks"])
        h_den = sum(fail_share(steps, prior_s)) / max(1, r["n_runs"])
        for name, (mult, k2) in DESIGNS.items():
            extra = int(round((mult - 1) * len(steps)))
            st = steps + [steps[i % len(steps)] for i in range(extra)]
            stt = list(r["step_task"]) + [nt + r["step_task"][i % len(steps)] for i in range(extra)]  # new tasks
            for c_het in (0.5, 1.0):
                for _ in range(sims):
                    sgn = [rng.choice((-1.0, 1.0)) for _ in range(2 * nt + 1)]
                    q = post(st, prior_s, rng)
                    qe = [x + sgn[ti] * c_het * min(x, 1 - x) for x, ti in zip(q, stt)]
                    a, b = judge(q, qe, stt, k2, rng, nrng)
                    c = res[f"het_zero_c{c_het}"]; c[f"{name}_exact"] += a; c[f"{name}_exact+task"] += b; c[f"n_{name}"] += 1
            h = 0.02 / h_den
            if h <= 1:
                for _ in range(sims):
                    q = post(st, prior_s, rng)
                    a, b = judge(q, [lift(x, h) for x in q], stt, k2, rng, nrng)
                    c = res["true_+2pts"]; c[f"{name}_exact"] += a; c[f"{name}_exact+task"] += b; c[f"n_{name}"] += 1
    out = {k: {kk: round(v / c[f"n_{kk.rsplit('_exact', 1)[0]}"], 3) for kk, v in sorted(c.items()) if not kk.startswith("n_")}
           for k, c in res.items()}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
