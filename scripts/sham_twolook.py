"""I-55 (review rounds 24-25) check (aggregate numbers only): fork-budget designs for one FEC round of K edits, on the same-population
model of scripts/sham_same_pop.py (stored AppWorld/TB2 FEC records). One edit of K has a true whole-val effect delta,
the others none (or all none). Designs, judged with Holm over K at alpha:
  F   fixed: 4 edit forks + 4 controls per touched step, exact stratified test (current I-49 gate).
  G   Gemini r25: look 1 with 2+2 per step; drop edits with net <= 0; survivors get 2+2 more; pooled exact test with
      the look as an extra stratum. Same or lower cost than F.
  A   adaptive: look 1 with 2+2; drop net <= 0; the rest of F's budget is split evenly over survivors (look-2 size
      depends on look 1), so the two looks are combined with a pre-fixed inverse-normal combination of the two
      stage-wise exact p-values (valid under any look-2 size rule, as the stages use fresh forks and controls).
  P   like A but pooled test instead of the combination (not guaranteed valid; shows whether it inflates).
Prints false admissions (any null edit admitted) and power (the true edit admitted), plus mean fork cost."""
import collections, json, math, random, sys
from statistics import NormalDist
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from scripts.sham_same_pop import load, post, fail_share, strat_hyper_p, strat_hyper_p2  # noqa: E402
from scripts.sham_rules import fit_betabin, lift  # noqa: E402

ND = NormalDist()


def holm(ps, a):
    o = sorted(range(len(ps)), key=lambda i: ps[i]); m = len(ps); acc = [False] * m
    for j, i in enumerate(o):
        if ps[i] <= a / (m - j): acc[i] = True
        else: break
    return acc


def draw(q, kf, rng):
    fk = [sum(rng.random() < x for _ in range(kf)) for x in q]
    ct = [sum(rng.random() < x for _ in range(kf)) for x in q]
    return fk, ct


def comb(p1, p2):
    z1 = ND.inv_cdf(1 - min(max(p1, 1e-12), 1 - 1e-12)); z2 = ND.inv_cdf(1 - min(max(p2, 1e-12), 1 - 1e-12))
    return 1 - ND.cdf((z1 + z2) / math.sqrt(2))


def one_round(qs, qes, K, rng):
    S = len(qs[0])
    out = {}
    # F
    pf = []
    for q, qe in zip(qs, qes):
        fk = [sum(rng.random() < x for _ in range(4)) for x in qe]; ct = [sum(rng.random() < x for _ in range(4)) for x in q]
        pf.append(strat_hyper_p(fk, [a + b for a, b in zip(fk, ct)], 4))
    out["F"] = (pf, K * S * 8)
    # look 1 shared by G, A, P
    l1 = []
    for q, qe in zip(qs, qes):
        fk = [sum(rng.random() < x for _ in range(2)) for x in qe]; ct = [sum(rng.random() < x for _ in range(2)) for x in q]
        l1.append((fk, ct))
    surv = [sum(fk) - sum(ct) > 0 for fk, ct in l1]
    ns = sum(surv)
    # G
    pg = []
    for (fk, ct), s, q, qe in zip(l1, surv, qs, qes):
        if not s: pg.append(1.0); continue
        fk2 = [sum(rng.random() < x for _ in range(2)) for x in qe]; ct2 = [sum(rng.random() < x for _ in range(2)) for x in q]
        a_s = fk + fk2; t_s = [a + b for a, b in zip(fk, ct)] + [a + b for a, b in zip(fk2, ct2)]
        pg.append(strat_hyper_p(a_s, t_s, 2))
    out["G"] = (pg, K * S * 4 + ns * S * 4)
    # G4 / G6: same as G but a larger FIXED look-2 size (4+4 or 6+6 per step); valid with the pooled exact test, since
    # the look-2 size does not depend on look-1 data and dropping only removes rejections
    for kk in (4, 6):
        pz = []
        for (fk, ct), s, q, qe in zip(l1, surv, qs, qes):
            if not s: pz.append(1.0); continue
            fk2 = [sum(rng.random() < x for _ in range(kk)) for x in qe]; ct2 = [sum(rng.random() < x for _ in range(kk)) for x in q]
            pz.append(strat_hyper_p2(fk + fk2, [a + b for a, b in zip(fk, ct)] + [a + b for a, b in zip(fk2, ct2)],
                                     [2] * S + [kk] * S, [2] * S + [kk] * S))
        out[f"G{kk}"] = (pz, K * S * 4 + ns * S * 2 * kk)
    # A and P: rest of F's budget (K*S*4 fork runs) over survivors, kf2 per side per step, capped at 16
    kf2 = min(16, (2 * K) // ns) if ns else 0
    pa, pp = [], []
    for (fk, ct), s, q, qe in zip(l1, surv, qs, qes):
        if not s or kf2 == 0: pa.append(1.0); pp.append(1.0); continue
        fk2 = [sum(rng.random() < x for _ in range(kf2)) for x in qe]; ct2 = [sum(rng.random() < x for _ in range(kf2)) for x in q]
        p1 = strat_hyper_p(fk, [a + b for a, b in zip(fk, ct)], 2)
        p2 = strat_hyper_p(fk2, [a + b for a, b in zip(fk2, ct2)], kf2)
        pa.append(comb(p1, p2))
        pp.append(strat_hyper_p2(fk + fk2, [a + b for a, b in zip(fk, ct)] + [a + b for a, b in zip(fk2, ct2)],
                                 [2] * S + [kf2] * S, [2] * S + [kf2] * S))
    cost_a = K * S * 4 + (ns * S * 2 * kf2 if ns else 0)
    out["A"] = (pa, cost_a); out["P"] = (pp, cost_a)
    return out


def main():
    bench = sys.argv[1] if len(sys.argv) > 1 else "appworld"
    sims = int(sys.argv[2]) if len(sys.argv) > 2 else 400
    rng = random.Random(7)
    rows = load(bench)
    prior_s = fit_betabin([(sum(p), len(p)) for r in rows for p in r["pools"] if p])
    res = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        steps = [(sum(p), len(p)) for p in r["pools"]]
        if not steps: continue
        h_den = sum(fail_share(steps, prior_s)) / max(1, r["n_runs"])
        for K in (4, 8):
            for d in (0.0, 0.02, 0.05):
                h = d / h_den if d else 0.0
                if h > 1: continue
                key = f"K{K}_d{d}"
                c = res[key]; c["edits"] += 1
                for _ in range(sims):
                    qs = [post(steps, prior_s, rng) for _ in range(K)]
                    qes = [list(q) for q in qs]
                    if d: qes[0] = [lift(x, h) for x in qs[0]]
                    o = one_round(qs, qes, K, rng)
                    for name, (ps, cost) in o.items():
                        for al in (0.10, 0.05):
                            acc = holm(ps, al)
                            nulls = acc[1:] if d else acc
                            c[f"{name}_a{al}_false"] += any(nulls)
                            if d: c[f"{name}_a{al}_power"] += acc[0]
                        c[f"{name}_cost"] += cost / (K * len(steps) * 8)
                    c["n"] += 1
    out = {}
    for key, c in res.items():
        n = c["n"]
        out[key] = {"edits": c["edits"], **{k: round(v / n, 3) for k, v in sorted(c.items()) if k not in ("n", "edits")}}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
