"""Offline check, no model calls: does an edit's effect change SIGN across tasks of one benchmark beyond roll noise?
(docs/luna_results.md section 42; design from the round-5 review with Gemini.) Prints counts and aggregates only.

Data: B4's FEC records (B4_FEC_KIND=resample). For an edit e and a saved val run, FEC drew FEC_K forks of the edit at
its divergence step and FEC_K resamples of the current harness at the same step. Pair them by order:
d = success(edit fork) - success(control resample), both from the identical state, so d is symmetric when the edit
does nothing there. A cell = (edit, task), the forks of all its saved runs pooled. Cells with >= 2 pairs are used;
edits with >= MIN_CELLS cells are tested.

Per edit (exact split-roll antagonism test, Berger's intersection-union test):
  half A = pairs 1, 3, ...; half B = pairs 2, 4, ...
  S+ = tasks whose half-A mean d > 0, S- = those < 0 (from half A only)
  p+ = one-sided exact sign test on half-B pairs of S+ (wins), p- = the same for losses on S-
  p_antag = max(p+, p-); Benjamini-Hochberg over the tested edits of a benchmark.
  A_e = min(P_e, N_e): half-B mean gain on S+ and mean loss on S- (each / n_e), averaged over 50 random splits.
  tau2_e = unbiased variance across tasks of the edit's true effect (cross-roll products).
Pre-registered reading (per benchmark): kill within-benchmark selection if 0 edits have BH q <= 0.10, or
max A_e < 0.02; justify it if >= 2 edits have q <= 0.10 and A_e >= 0.03; otherwise inconclusive.

  python3 scripts/het_offline.py [--min-cells 10]
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CALLS: dict[tuple, list] = {}  # (bench, file, edit) -> model call (1 = first) at which each edit fork diverged
RUNS: dict[tuple, list[int]] = {}  # (bench, file, edit, task) -> saved-run index of each pair (for --split run)


def sign_p(kp: int, km: int) -> float:
    k = kp + km
    return sum(math.comb(k, i) for i in range(kp, k + 1)) / 2 ** k if k else 1.0


def antag(cells: dict[str, list[int]], a_idx, b_idx) -> tuple[float, float, float, float]:
    """(p_antag, A, P, N) for one split: a_idx / b_idx pick the pair positions of halves A and B."""
    n = len(cells)
    sp, sm = [], []
    for t, d in cells.items():
        a = [d[i] for i in a_idx(len(d))]
        if a and sum(a) > 0:
            sp.append(t)
        elif a and sum(a) < 0:
            sm.append(t)
    def half_b(ts):
        kp = km = 0
        tot = 0.0
        for t in ts:
            b = [cells[t][i] for i in b_idx(len(cells[t]))]
            kp += sum(1 for x in b if x > 0)
            km += sum(1 for x in b if x < 0)
            tot += sum(b) / len(b) if b else 0.0
        return kp, km, tot / max(1, n)
    kp, km, P = half_b(sp)
    p_plus = sign_p(kp, km)
    kp2, km2, Nn = half_b(sm)
    p_minus = sign_p(km2, kp2)
    N = -Nn
    return max(p_plus, p_minus), min(P, N), P, N


def antag_by(cells: dict[str, list[int]], pa, pb) -> tuple[float, float, float, float]:
    """antag with per-task halves (pa(t), pb(t) give the index pickers of task t)."""
    out = None
    fake = {}
    for t, d in cells.items():
        fake[t] = ([d[i] for i in pa(t)(len(d))], [d[i] for i in pb(t)(len(d))])
    a_cells = {t: x[0] + x[1] for t, x in fake.items()}
    na = {t: len(x[0]) for t, x in fake.items()}
    out = antag_cut(a_cells, na)
    return out


def antag_cut(cells: dict[str, list[int]], na: dict[str, int]) -> tuple[float, float, float, float]:
    n = len(cells)
    sp = [t for t, d in cells.items() if sum(d[:na[t]]) > 0]
    sm = [t for t, d in cells.items() if sum(d[:na[t]]) < 0]
    def half_b(ts):
        kp = km = 0
        tot = 0.0
        for t in ts:
            b = cells[t][na[t]:]
            kp += sum(1 for x in b if x > 0)
            km += sum(1 for x in b if x < 0)
            tot += sum(b) / len(b) if b else 0.0
        return kp, km, tot / max(1, n)
    kp, km, P = half_b(sp)
    kp2, km2, Nn = half_b(sm)
    return max(sign_p(kp, km), sign_p(km2, kp2)), min(P, -Nn), P, -Nn


def tau2(cells: dict[str, list[int]]) -> float:
    """Unbiased Var_i(Delta_i): mean of within-cell cross-roll products minus the squared-mean cross term."""
    c, m = [], []
    for d in cells.values():
        r = len(d)
        s = sum(d)
        c.append((s * s - sum(x * x for x in d)) / (r * (r - 1)))
        m.append(s / r)
    n = len(c)
    if n < 2:
        return float("nan")
    cross = (sum(m) ** 2 - sum(x * x for x in m)) / (n * (n - 1))
    return sum(c) / n - cross


def bh(ps: list[float]) -> list[float]:
    n = len(ps)
    order = sorted(range(n), key=lambda i: ps[i])
    q = [0.0] * n
    best = 1.0
    for rank in range(n, 0, -1):
        i = order[rank - 1]
        best = min(best, ps[i] * n / rank)
        q[i] = best
    return q


def load() -> dict[str, dict[tuple, dict[str, list[int]]]]:
    """bench -> (file, edit) -> task -> paired d list."""
    forks = defaultdict(list)    # (bench, file, cand, task) -> [((saved run, call), k, success)]
    ctrl = defaultdict(list)     # (bench, saved run, call) -> [success]: the current harness resampled at that call
    seen = set()
    for f in sorted(glob.glob(str(ROOT / "results" / "**" / "b4*.jsonl"), recursive=True)):
        if "medium_ag2" in f:
            continue
        bench = Path(f).stem.split("_", 1)[1] if "_" in Path(f).stem else "?"
        for line in open(f, encoding="utf-8"):
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("phase") not in ("fec", "fec_ctrl") or r.get("error") or not r.get("fork_of"):
                continue
            tp = r.get("trajectory_path")
            if tp in seen:
                continue
            seen.add(tp)
            if r["phase"] == "fec":
                CALLS.setdefault((bench, Path(f).name, r.get("cand")), []).append(r.get("fork_call"))
                forks[(bench, Path(f).name, r.get("cand"), r.get("task_id"))].append(
                    ((r["fork_of"], r.get("fork_call")), int(r.get("k") or 0), int(bool(r["success"]))))
            else:
                ctrl[(bench, r["fork_of"], r.get("fork_call"))].append(int(bool(r["success"])))
    out = defaultdict(lambda: defaultdict(dict))
    for (bench, fn, cand, task), xs in forks.items():
        d, run_of = [], []
        by = defaultdict(list)
        for src, k, y in sorted(xs, key=lambda x: (str(x[0]), x[1])):
            by[src].append(y)
        for src, ys in by.items():
            cs = ctrl.get((bench, *src), [])
            got = [ye - yc for ye, yc in zip(ys, cs)]
            run_of += [len(set(run_of)) if not run_of else (run_of[-1] + 1)] * len(got) if got else []
            d += got
        if len(d) >= 2:
            out[bench][(fn, cand)][task] = d
            RUNS[(bench, fn, cand, task)] = run_of
    return out


def first_share(bench: str, key: tuple) -> float:
    """Share of the edit's forks that diverge at the first model call: there the only state a gate can read is the
    task itself, so a gate is a per-task version chooser (the step-0 case of I-42e)."""
    c = CALLS.get((bench, *key), [])
    return round(sum(1 for x in c if x == 1) / len(c), 3) if c else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-cells", type=int, default=10)
    ap.add_argument("--splits", type=int, default=50)
    ap.add_argument("--split", choices=["pairs", "run"], default="pairs",
                    help="run: half A = the first saved run's pairs, half B = the other saved runs' pairs (robustness:"
                         " the halves then share no fork state); tasks with one saved run are dropped")
    a = ap.parse_args()
    data = load()
    odd = lambda r: list(range(0, r, 2))    # noqa: E731  pairs 1, 3, ...
    even = lambda r: list(range(1, r, 2))   # noqa: E731  pairs 2, 4, ...
    res = {}
    for bench, edits in sorted(data.items()):
        rows = []
        for key, cells in sorted(edits.items()):
            if len(cells) < a.min_cells:
                continue
            if a.split == "run":
                cells = {}
                for t, d in edits[key].items():
                    ro = RUNS[(bench, *key, t)]
                    if len(set(ro)) >= 2:
                        cells[t] = [x for x, r in zip(d, ro) if r == 0] + [x for x, r in zip(d, ro) if r != 0]
                        RUNS[("cut", bench, *key, t)] = [sum(1 for r in ro if r == 0)]
                if len(cells) < a.min_cells:
                    continue
                cut = {t: RUNS[("cut", bench, *key, t)][0] for t in cells}
                pa = lambda t: (lambda r: list(range(cut[t])))       # noqa: E731
                pb = lambda t: (lambda r: list(range(cut[t], r)))    # noqa: E731
                p = antag_by(cells, pa, pb)
                rows.append({"tasks": len(cells), "pairs": sum(len(d) for d in cells.values()),
                             "first_call_share": first_share(bench, key),
                             "mean_d": round(sum(sum(d) / len(d) for d in cells.values()) / len(cells), 4),
                             "p_antag": round(p[0], 4), "A": round(p[1], 4)})
                continue
            p, _, _, _ = antag(cells, odd, even)
            rng = random.Random(0)
            As = []
            for _ in range(a.splits):
                perm = {t: rng.sample(range(len(d)), len(d)) for t, d in cells.items()}
                sh = {t: [d[i] for i in perm[t]] for t, d in cells.items()}
                As.append(antag(sh, odd, even)[1])
            n_pairs = sum(len(d) for d in cells.values())
            mean_d = sum(sum(d) / len(d) for d in cells.values()) / len(cells)
            rows.append({"tasks": len(cells), "pairs": n_pairs, "mean_d": round(mean_d, 4),
                         "first_call_share": first_share(bench, key),
                         "tau2": round(tau2(cells), 4), "p_antag": round(p, 4),
                         "A": round(sum(As) / len(As), 4)})
        if not rows:
            res[bench] = {"tested_edits": 0, "edits_with_cells": len(edits)}
            continue
        for r, q in zip(rows, bh([r["p_antag"] for r in rows])):
            r["q"] = round(q, 4)
        sig = [r for r in rows if r["q"] <= 0.10]
        maxA = max(r["A"] for r in rows)
        if not sig or maxA < 0.02:
            verdict = "kill"
        elif sum(1 for r in sig if r["A"] >= 0.03) >= 2:
            verdict = "justify"
        else:
            verdict = "inconclusive"
        res[bench] = {"tested_edits": len(rows), "edits_with_cells": len(edits), "q<=0.10": len(sig),
                      "max_A": maxA, "verdict": verdict, "edits": rows}
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
