"""How often does each acceptance rule accept an edit that does nothing? (review round 12, Part 1: sham edits)

A sham edit IS the current harness, so its true effect is 0 and every acceptance is a false one. No new episodes and
no task text: only saved outcomes.

Unpaired rules, judged on full held-out runs (per-task outcomes bootstrapped from saved runs of one harness):
  - "val-mean" (as in Causal Improvement Graph, arXiv 2610.05039): K candidates, each run once on the held-out tasks;
    the best replaces the current harness when its mean is strictly above the current harness's own run.
  - "batch-gate" (as in HarnessEvolve, arXiv 2609.00829): a candidate passes when its mean on a batch of 40 tasks is not
    below the current harness's (delta = 0) and, on 2 other batches of 40, it loses at most 2.5 points. K candidates
    are tried; the rate is that of at least one passing.
Paired rule, judged on fork pairs (B4's FEC, baselines/b4_fec.py: estimate + select with B4_FEC_KIND=resample):
  - for every edit FEC judged in a saved run, the sham replaces its forks by one control resample drawn at the same call
    of the same saved run, and its control by the mean of the other control resamples there (a call with fewer than 2
    resamples contributes 0, like an untouched run). The decision is FEC's: delta - z * se > 0, z one-sided Bonferroni
    at alpha 0.1 over the edits judged in that round.
  - an exact one-sided sign test at alpha 0.1 / m (I-42c's test) on sham pairs of two distinct resamples at each call.

    python3 scripts/sham_rules.py              # mixed H0 val runs + every saved FEC round
    python3 scripts/sham_rules.py --sims 4000
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


# ---------------------------------------------------------------- unpaired rules
def pools_mixed_h0(path: Path) -> dict[str, list[float]]:
    """task -> outcomes of every saved H0 val run (mixed protocol)."""
    pt: dict[str, list[float]] = collections.defaultdict(list)
    seen = set()
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        if r.get("phase") != "val" or r.get("error"):
            continue
        key = (r["task_id"], r.get("roll", 1))
        if key in seen:
            continue
        seen.add(key)
        pt[r["task_id"]].append(float(bool(r["success"])))
    return dict(pt)


def draw(pt: dict[str, list[float]], rng) -> dict[str, float]:
    return {t: rng.choice(v) for t, v in pt.items()}


def mean_on(x: dict[str, float], ids) -> float:
    return sum(x[t] for t in ids) / len(ids)


def val_mean_accepts(pt, rng, k: int) -> bool:
    ids = list(pt)
    cur = mean_on(draw(pt, rng), ids)
    return max(mean_on(draw(pt, rng), ids) for _ in range(k)) > cur + 1e-12


def batch_gate_accepts(pt, rng, k: int, batch: int = 40, replay: int = 2, eps: float = 0.025) -> bool:
    ids = list(pt)
    b = min(batch, len(ids))
    cur = draw(pt, rng)  # the current harness's stored runs
    for _ in range(k):
        cand = draw(pt, rng)
        new = rng.sample(ids, b)
        if mean_on(cand, new) < mean_on(cur, new) - 1e-12:
            continue
        if all(mean_on(cur, s) - mean_on(cand, s) <= eps + 1e-12 for s in (rng.sample(ids, b) for _ in range(replay))):
            return True
    return False


# ---------------------------------------------------------------- paired rule (FEC) on control resamples
def sign_p(kp: int, km: int) -> float:
    n = kp + km
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) for i in range(kp, n + 1)) / 2 ** n


def load_fec() -> list[dict]:
    """One row per edit FEC judged: its file, round, touched calls and the control pool at each call."""
    ctrl = collections.defaultdict(list)    # (file, saved run, call) -> control outcomes (pooled over designs)
    touched = collections.defaultdict(set)  # (file, round, cand) -> {(saved run, call)}
    seen = set()
    for f in sorted(glob.glob(str(ROOT / "results" / "**" / "b4*.jsonl"), recursive=True)):
        if "medium_ag2" in f:
            continue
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
            if r["phase"] == "fec_ctrl":
                ctrl[(f, r["fork_of"], r.get("fork_call"))].append(float(bool(r["success"])))
            else:
                touched[(f, r.get("round"), r.get("cand"))].add((r["fork_of"], r.get("fork_call")))
    m_of = collections.Counter((f, rnd) for f, rnd, _ in touched)
    rows = []
    for (f, rnd, cand), calls in touched.items():
        pools = [ctrl.get((f, p, c), []) for p, c in sorted(calls, key=str)]
        rows.append({"file": f, "bench": Path(f).stem.split("_", 1)[1] if "_" in Path(f).stem else "?",
                     "round": rnd, "m": m_of[(f, rnd)], "pools": pools})
    return rows


def fec_sham(row: dict, rng, n_runs: int, alpha: float = 0.1) -> tuple[bool, bool]:
    """(FEC z-rule accepts, sign test accepts) for one sham draw of this edit."""
    v, w = [], []  # v: FEC's form (one resample vs the mean of the others); w: two distinct resamples (symmetric)
    for pool in row["pools"]:
        if len(pool) < 2:
            continue
        i, j = rng.sample(range(len(pool)), 2)
        rest = pool[:i] + pool[i + 1:]
        v.append(pool[i] - sum(rest) / len(rest))
        w.append(pool[i] - pool[j])
    n = max(n_runs, len(v))
    tot = sum(v)
    mean = tot / n
    var = (sum((a - mean) ** 2 for a in v) + (n - len(v)) * mean ** 2) / (n - 1)
    se = math.sqrt(var / n)
    z = NormalDist().inv_cdf(1 - alpha / max(1, row["m"]))
    # the sign of v is not symmetric under the null when a pool is unbalanced (one 1 among three 0s gives + w.p. 1/4,
    # - w.p. 3/4), so the sign test uses w, whose sign is symmetric because the resamples are exchangeable
    kp, km = sum(a > 1e-9 for a in w), sum(a < -1e-9 for a in w)
    return mean - z * se > 1e-9, sign_p(kp, km) <= alpha / max(1, row["m"])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sims", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n-runs", type=int, default=180, help="saved held-out runs per FEC round (untouched add zeros)")
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    out = {"unpaired": {}, "paired": {}}
    pt = pools_mixed_h0(ROOT / "results" / "mixed" / "h0_mixed.jsonl")
    mixed_tasks = sum(1 for v in pt.values() if 0 < sum(v) < len(v))
    out["unpaired"]["data"] = {"tasks": len(pt), "runs_per_task": round(sum(map(len, pt.values())) / max(1, len(pt)), 2),
                               "tasks_with_mixed_outcomes": mixed_tasks}
    for k in (1, 4, 8):
        out["unpaired"][f"val_mean_K{k}"] = round(sum(val_mean_accepts(pt, rng, k) for _ in range(a.sims)) / a.sims, 3)
        out["unpaired"][f"batch_gate_K{k}"] = round(sum(batch_gate_accepts(pt, rng, k) for _ in range(a.sims))
                                                    / a.sims, 3)
    rows = load_fec()
    by = collections.defaultdict(list)
    for row in rows:
        usable = sum(len(p) >= 2 for p in row["pools"])
        z_acc = sign_acc = 0
        sims = max(1, a.sims // 10)
        for _ in range(sims):
            zt, st = fec_sham(row, rng, a.n_runs)
            z_acc += zt
            sign_acc += st
        by[row["bench"]].append({"usable_calls": usable, "touched_calls": len(row["pools"]), "m": row["m"],
                                 "fa_z": z_acc / sims, "fa_sign": sign_acc / sims})
    for bench, xs in sorted(by.items()):
        ok = [x for x in xs if x["usable_calls"] >= 1]
        out["paired"][bench] = {
            "edits": len(xs), "edits_with_usable_calls": len(ok),
            "usable_calls_median": sorted(x["usable_calls"] for x in ok)[len(ok) // 2] if ok else 0,
            "fa_fec_z_mean": round(sum(x["fa_z"] for x in ok) / len(ok), 3) if ok else None,
            "fa_fec_z_max": round(max(x["fa_z"] for x in ok), 3) if ok else None,
            "fa_sign_mean": round(sum(x["fa_sign"] for x in ok) / len(ok), 3) if ok else None,
            "fa_sign_max": round(max(x["fa_sign"] for x in ok), 3) if ok else None}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
