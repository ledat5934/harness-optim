"""Round-29 check (aggregate numbers only): does adding strata from held-out TRAIN runs (same population as val,
not used to propose or screen the edit) raise the power of the I-55 two-look exact gate more than spending the same
forks on more draws per val stratum? Strata are duplicated from the stored val pools (same-population model)."""
import collections, json, random, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

from scripts.sham_twolook import holm  # noqa: E402
from scripts.sham_same_pop import load, post, fail_share, strat_hyper_p2  # noqa: E402
from scripts.sham_rules import fit_betabin, lift  # noqa: E402


def two_look(q, qe, k1, k2, rng):
    S = len(q)
    fk = [sum(rng.random() < x for _ in range(k1)) for x in qe]; ct = [sum(rng.random() < x for _ in range(k1)) for x in q]
    if sum(fk) - sum(ct) <= 0:
        return 1.0, S * 2 * k1
    fk2 = [sum(rng.random() < x for _ in range(k2)) for x in qe]; ct2 = [sum(rng.random() < x for _ in range(k2)) for x in q]
    p = strat_hyper_p2(fk + fk2, [a + b for a, b in zip(fk, ct)] + [a + b for a, b in zip(fk2, ct2)],
                       [k1] * S + [k2] * S, [k1] * S + [k2] * S)
    return p, S * 2 * (k1 + k2)


DESIGNS = {"val_G4": (1.0, 2, 4), "val_G8": (1.0, 2, 8), "val+0.5train_G4": (1.5, 2, 4), "val+1train_G4": (2.0, 2, 4),
           "val+1train_1+1_then_4+4": (2.0, 1, 4)}


def main():
    bench = sys.argv[1] if len(sys.argv) > 1 else "appworld"
    sims = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    rng = random.Random(11)
    rows = load(bench)
    prior_s = fit_betabin([(sum(p), len(p)) for r in rows for p in r["pools"] if p])
    res = collections.defaultdict(collections.Counter)
    for r in rows:
        steps = [(sum(p), len(p)) for p in r["pools"]]
        if not steps: continue
        h_den = sum(fail_share(steps, prior_s)) / max(1, r["n_runs"])
        for K in (4, 8):
            for d in (0.0, 0.02, 0.05):
                h = d / h_den if d else 0.0
                if h > 1: continue
                for _ in range(sims):
                    for name, (mult, k1, k2) in DESIGNS.items():
                        extra = int(round((mult - 1) * len(steps)))
                        st = steps + [steps[i % len(steps)] for i in range(extra)]
                        qs = [post(st, prior_s, rng) for _ in range(K)]
                        qes = [list(q) for q in qs]
                        if d: qes[0] = [lift(x, h) for x in qs[0]]
                        got = [two_look(q, qe, k1, k2, rng) for q, qe in zip(qs, qes)]
                        ps = [g[0] for g in got]
                        c = res[f"K{K}_d{d}"]
                        acc = holm(ps, 0.1)
                        c[f"{name}_false"] += any(acc[1:] if d else acc)
                        if d: c[f"{name}_power"] += acc[0]
                        c[f"{name}_cost"] += sum(g[1] for g in got) / (K * len(steps) * 8)
                    res[f"K{K}_d{d}"]["n"] += 1
    out = {k: {kk: round(v / c["n"], 3) for kk, v in sorted(c.items()) if kk != "n"} for k, c in res.items()}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
