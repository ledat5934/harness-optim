"""I-65 (A), Gemini round 46: is there a real (source run x candidate) interaction INSIDE one slot, which whole-harness
checks could miss? Zero calls: saved FEC forks (phase "fec", forks k0 and k1 of the same candidate at the same saved
run). For sources forked by >= 2 candidates: residual r(s,c,k) = y - source mean - candidate mean + grand mean, computed
separately on half k0 and half k1; sigma2_int = mean r0*r1 (cross-half, so roll noise cancels). Permutation null:
shuffle half k1 among the candidates of the same source. ICC = sigma2_int / (sigma2_int + sigma2_roll), sigma2_roll
from (y0 - y1)^2 / 2. Ids are never printed.

usage: i65_fork_icc.py RESULTS.jsonl [...]
"""
import json, sys, random, collections, statistics as st


def load(path):
    Y = collections.defaultdict(dict)  # (src, cand) -> {k: y}
    for l in open(path):
        try:
            r = json.loads(l)
        except Exception:
            continue
        if r.get("phase") != "fec" or r.get("error") or not r.get("branched", True):
            continue
        Y[(r.get("fork_of"), r.get("cand"))][int(r.get("k", 0))] = float(bool(r.get("success")))
    cells = {sc: (v[0], v[1]) for sc, v in Y.items() if 0 in v and 1 in v}
    by_src = collections.defaultdict(list)
    for (s, c) in cells:
        by_src[s].append(c)
    keep = {s: cs for s, cs in by_src.items() if len(cs) >= 2}
    return {(s, c): cells[(s, c)] for s, cs in keep.items() for c in cs}, keep


def resid(cells, keep, h):
    sm = {s: st.mean(cells[(s, c)][h] for c in cs) for s, cs in keep.items()}
    cand = collections.defaultdict(list)
    for (s, c), y in cells.items():
        cand[c].append(y[h] - sm[s])
    cm = {c: st.mean(v) for c, v in cand.items()}
    return {(s, c): y[h] - sm[s] - cm[c] for (s, c), y in cells.items()}


for path in sys.argv[1:]:
    cells, keep = load(path)
    if len(keep) < 5:
        print(f"{path.split('/')[-1]}: too few sources forked by >=2 candidates ({len(keep)})")
        continue
    r0, r1 = resid(cells, keep, 0), resid(cells, keep, 1)
    s_int = st.mean(r0[k] * r1[k] for k in cells)
    s_roll = st.mean((y[0] - y[1]) ** 2 / 2 for y in cells.values())
    rng = random.Random(0); null = []
    for _ in range(2000):
        perm = {}
        for s, cs in keep.items():
            ys = [cells[(s, c)][1] for c in cs]; rng.shuffle(ys)
            for c, y in zip(cs, ys):
                perm[(s, c)] = (cells[(s, c)][0], y)
        p1 = resid(perm, keep, 1)
        null.append(st.mean(r0[k] * p1[k] for k in cells))
    p = sum(n >= s_int for n in null) / len(null)
    icc = max(s_int, 0) / (max(s_int, 0) + s_roll) if s_roll else 0.0
    ncand = len({c for _, c in cells})
    print(f"{path.split('/')[-1]}: sources={len(keep)} cells={len(cells)} cands={ncand} "
          f"sigma2_int={s_int:+.4f} null_mean={st.mean(null):+.4f} p={p:.3f} sigma2_roll={s_roll:.4f} ICC={icc:.3f}")


def split_gain(cells, keep):
    """Honest size: per source pick the candidate best on half h, score it on the other half; compare with the one
    candidate best overall on half h. Both directions averaged. Ties -> the overall best."""
    out = []
    for h, o in ((0, 1), (1, 0)):
        cand = collections.defaultdict(list)
        for (s, c), y in cells.items():
            cand[c].append(y[h])
        best = max(cand, key=lambda c: st.mean(cand[c]))
        g = []
        for s, cs in keep.items():
            top = max(cells[(s, c)][h] for c in cs)
            pick = best if best in cs and cells[(s, best)][h] == top else next(c for c in cs if cells[(s, c)][h] == top)
            base = best if best in cs else pick
            g.append(cells[(s, pick)][o] - cells[(s, base)][o])
        out.append(st.mean(g))
    return st.mean(out)


if __name__ == "__main__" and "--gain" in sys.argv:
    pass
