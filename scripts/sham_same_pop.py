"""Acceptance rules on one population (review round 14): every rule judged on the same benchmark's val tasks and the
same saved runs of the current harness that B4's FEC forked from, with each real edit's own footprint and measured
cost.

For each edit FEC judged on the benchmark (saved FEC records, b4*_<bench>.jsonl):
  - population: the saved val runs FEC forked from in that round (their task and outcome are on every fork record);
    per task, a success chance drawn from the beta-binomial posterior of its saved outcomes (prior fitted over all
    (round, task) units); per touched step, a continuation chance drawn from the posterior of the control resamples
    stored there (prior fitted over all steps).
  - footprint: the saved runs the edit touched (share t_i of task i's runs; f = touched / saved runs).
  - cost (full-run equivalents): measured live share of a fork = (tokens - tokens replayed) / tokens, averaged over
    the edit's forks; paired rules cost touched x (forks + controls) x that share; full-run rules cost one run per
    val task per candidate run (the current harness's runs are the stored ones).
  - planted gain Delta (mean over the val runs): full runs, task i's chance p_i -> p_i + t_i * g * (1 - p_i); forks,
    each touched step's chance q -> q + h * (1 - q); g and h set so that the expected overall gain is Delta in both.
Rules (K candidates per round, Bonferroni 0.1 / K where calibrated):
  - val_mean: best of K one-run means strictly above the current harness's run (as Causal Improvement Graph);
  - batch_gate: 3 disjoint batches (40 tasks, or a third of the val tasks if fewer): gain >= 0 on the first, loss
    <= 2.5 points on the others (as HarnessEvolve);
  - unpaired_sign_R: exact sign test over tasks on solved counts in R runs per arm, R = the paired rule's cost / val
    tasks (at least 1);
  - fec_z: B4's FEC now (4 forks vs 1 control resample per touched step, z-test);
  - pair_sign: 4 forks + 4 controls per step paired 1:1, exact sign test over discordant pairs;
  - step_flip: 4 forks + 4 controls per step, statistic sum over steps of (mean forks - mean controls), one-sided
    sign-flip test over steps (2000 random flips; exact in distribution under no effect, uses magnitudes, does not
    depend on how forks and controls are paired).
  - alloc_sign_half (I-50): half of pair_sign's pairs; 1 + 1 at every touched step, the rest where outcomes vary
    (alloc_once), exact sign test on all pairs; alloc_flip_half: the same forks, sign-flip test over steps on the
    per-step mean difference (each step weighs the same).
Extra scenario het_harm: a harmful edit (net -2 points) that helps steps that mostly fail and hurts steps that mostly
succeed; every acceptance there is a false one.

    python3 scripts/sham_same_pop.py [--bench appworld] [--sims 1000]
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

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.sham_rules import (ALPHA, batch_gate, fit_betabin, lift, mean, sign_p,  # noqa: E402
                                unpaired_sign, val_mean)

K_F = 4  # forks and controls per touched step
FLIPS = 2000


def load(bench: str) -> list[dict]:
    """One row per FEC-judged edit: its round's saved runs per task, its touched runs and steps, the control pool at each
    touched step, and its forks' measured live share."""
    saved = collections.defaultdict(dict)   # file -> saved run -> (task, solved)
    ctrl = collections.defaultdict(list)    # (file, saved run, call) -> control outcomes
    edits = collections.defaultdict(lambda: {"steps": set(), "live": []})
    seen = set()
    for f in sorted(glob.glob(str(ROOT / "results" / "**" / f"b4*_{bench}.jsonl"), recursive=True)):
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
            saved[f][r["fork_of"]] = (r["task_id"], int(bool(r.get("src_success"))))
            if r["phase"] == "fec_ctrl":
                ctrl[(f, r["fork_of"], r.get("fork_call"))].append(int(bool(r["success"])))
            else:
                e = edits[(f, r.get("round"), r.get("cand"))]
                e["steps"].add((r["fork_of"], r.get("fork_call")))
                if r.get("tokens"):
                    e["live"].append(max(0.0, (r["tokens"] - (r.get("tokens_replayed") or 0)) / r["tokens"]))
    m_of = collections.Counter((f, rnd) for f, rnd, _ in edits)
    rows = []
    for (f, rnd, cand), e in edits.items():
        runs_of = collections.defaultdict(list)
        for run, (task, y) in saved[f].items():
            runs_of[task].append((run, y))
        touched_runs = {p for p, _ in e["steps"]}
        tasks = sorted(runs_of)
        rows.append({
            "m": m_of[(f, rnd)], "n_runs": len(saved[f]),
            "tasks": [(sum(y for _, y in runs_of[t]), len(runs_of[t])) for t in tasks],
            "t_share": [sum(p in touched_runs for p, _ in runs_of[t]) / len(runs_of[t]) for t in tasks],
            "pools": [ctrl.get((f, p, c), []) for p, c in sorted(e["steps"], key=str)],
            "live": mean(e["live"]) if e["live"] else 0.5})
    return rows


def post(counts, prior, rng):
    a, b = prior
    return [rng.betavariate(a + s, b + n - s) for s, n in counts]


def fail_share(counts, prior):
    a, b = prior
    return [(b + n - s) / (a + b + n) for s, n in counts]


def forks_once(q, qe, n_runs, rng, m, nrng) -> tuple[bool, bool, bool]:
    v, dbar, kp, km = [], [], 0, 0
    for x, xe in zip(q, qe):
        fk = [int(rng.random() < xe) for _ in range(K_F)]
        ct = [int(rng.random() < x) for _ in range(K_F)]
        v.append(sum(fk) / K_F - ct[0])
        dbar.append((sum(fk) - sum(ct)) / K_F)
        kp += sum(a > b for a, b in zip(fk, ct))
        km += sum(a < b for a, b in zip(fk, ct))
    a = ALPHA / max(1, m)
    n = max(n_runs, len(v))
    mu = sum(v) / n
    var = (sum((x - mu) ** 2 for x in v) + (n - len(v)) * mu ** 2) / (n - 1)
    fec = mu - NormalDist().inv_cdf(1 - a) * math.sqrt(var / n) > 1e-9
    d = np.array([x for x in dbar if x != 0.0])
    if len(d) == 0:
        flip = False
    else:
        t = d.sum()
        perm = (nrng.choice((-1.0, 1.0), size=(FLIPS, len(d))) @ d)
        flip = t > 1e-12 and (1 + (perm >= t - 1e-12).sum()) / (FLIPS + 1) <= a
    return fec, sign_p(kp, km) <= a, flip


def alloc_once(q, qe, pools, prior, rng, m, budget_pairs: int, cap: int = 2 * K_F, nrng=None):
    """I-50: one edit fork and one control at every touched step, then the rest of the pair budget allocated in
    proportion to sqrt(q(1-q)), q the posterior mean from the stored control resamples at the step and the UNSIGNED
    stage-1 outcomes (their sum, never which side won), at most `cap` pairs per step. Returns (exact sign test on all
    pairs, sign-flip test over steps on the per-step mean difference: every touched step weighs the same whatever
    its allocation, so a step the allocation starved still counts in full)."""
    a0, b0 = prior
    kp = km = 0
    w, sf, sc, ns = [], [], [], []
    for x, xe, pool in zip(q, qe, pools):
        f, c = int(rng.random() < xe), int(rng.random() < x)
        kp, km = kp + (f > c), km + (f < c)
        sf.append(f)
        sc.append(c)
        ns.append(1)
        s, n = sum(pool) + f + c, len(pool) + 2
        qh = (a0 + s) / (a0 + b0 + n)
        w.append(math.sqrt(qh * (1 - qh)))
    left = max(0, budget_pairs - len(q))
    tot = sum(w) or 1.0
    raw = [left * x / tot for x in w]
    extra = [min(cap - 1, int(r)) for r in raw]
    rem = left - sum(extra)
    for i in sorted(range(len(q)), key=lambda i: -(raw[i] - int(raw[i]))):
        if rem <= 0:
            break
        if extra[i] < cap - 1:
            extra[i] += 1
            rem -= 1
    for i, (x, xe, e) in enumerate(zip(q, qe, extra)):
        for _ in range(e):
            f, c = int(rng.random() < xe), int(rng.random() < x)
            kp, km = kp + (f > c), km + (f < c)
            sf[i] += f
            sc[i] += c
            ns[i] += 1
    a = ALPHA / max(1, m)
    d = np.array([(f - c) / n for f, c, n in zip(sf, sc, ns) if f != c])
    flip = False
    if len(d) and nrng is not None:
        t = d.sum()
        perm = nrng.choice((-1.0, 1.0), size=(FLIPS, len(d))) @ d
        flip = t > 1e-12 and (1 + (perm >= t - 1e-12).sum()) / (FLIPS + 1) <= a
    return sign_p(kp, km) <= a, flip


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="appworld")
    ap.add_argument("--sims", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    rng, nrng = random.Random(a.seed), np.random.default_rng(a.seed)
    rows = load(a.bench)
    prior_t = fit_betabin([c for r in rows for c in r["tasks"]])
    prior_s = fit_betabin([(sum(p), len(p)) for r in rows for p in r["pools"] if p])
    out = {"bench": a.bench, "edits": len(rows), "task_prior": [round(x, 3) for x in prior_t],
           "step_prior": [round(x, 3) for x in prior_s], "per_edit": [], "mean": {}}
    cells = [(k, d) for k in (1, 8) for d in (0.0, 0.02, 0.05)]
    for r in rows:
        steps = [(sum(p), len(p)) for p in r["pools"]]
        n_t = len(r["tasks"])
        cost_pair = len(steps) * 2 * K_F * r["live"]
        cost_fec = len(steps) * (K_F + 1) * r["live"]
        rr = max(1, round(cost_pair / n_t))
        ed = {"tasks": n_t, "runs": r["n_runs"], "touched": len(steps),
              "f": round(len(steps) / max(1, r["n_runs"]), 3), "live": round(r["live"], 3),
              "cost_full_runs": {"val_mean": n_t, "unpaired_sign_R": rr * n_t, "fec_z": round(cost_fec, 1),
                                 "pair_sign": round(cost_pair, 1), "step_flip": round(cost_pair, 1)},
              "R": rr, "cells": {}}
        g_den = sum(t * fs for t, fs in zip(r["t_share"], fail_share(r["tasks"], prior_t))) / n_t
        h_den = sum(fail_share(steps, prior_s)) / max(1, r["n_runs"])
        for k, delta in cells:
            g = delta / g_den if delta else 0.0
            h = delta / h_den if delta else 0.0
            if g > 1 or h > 1:
                ed["cells"][f"K{k}_d{delta}"] = "not reachable"
                continue
            acc = collections.Counter()
            for _ in range(a.sims):
                p = post(r["tasks"], prior_t, rng)
                pe = [lift(x, t * g) for x, t in zip(p, r["t_share"])]
                acc["val_mean"] += val_mean(p, pe, rng, k)
                acc["batch_gate"] += batch_gate(p, pe, rng, k)
                acc["unpaired_sign_R"] += unpaired_sign(p, pe, rng, k, rr)
                q = post(steps, prior_s, rng)
                qe = [lift(x, h) for x in q]
                any3 = [False, False, False]
                al = af = False
                for _ in range(k):
                    res = forks_once(q, qe, r["n_runs"], rng, k, nrng)
                    any3 = [x or y for x, y in zip(any3, res)]
                    x1, x2 = alloc_once(q, qe, r["pools"], prior_s, rng, k, (K_F * len(q)) // 2, nrng=nrng)
                    al, af = al or x1, af or x2
                acc["fec_z"] += any3[0]
                acc["pair_sign"] += any3[1]
                acc["step_flip"] += any3[2]
                acc["alloc_sign_half"] += al
                acc["alloc_flip_half"] += af
            ed["cells"][f"K{k}_d{delta}"] = {x: round(c / a.sims, 3) for x, c in acc.items()}
        # harmful edit with opposite signs across steps (Gemini round 15 trap): halves the failures at steps that
        # mostly fail, and removes successes at steps that mostly succeed, net -2 points over the val runs
        qm = [(prior_s[0] + s_) / (prior_s[0] + prior_s[1] + n_) for s_, n_ in steps]
        up = sum(0.5 * (1 - x) for x in qm if x < 0.5)
        dn_base = sum(x for x in qm if x >= 0.5)
        dn = (up + 0.02 * r["n_runs"]) / dn_base if dn_base else None
        if dn is not None and dn <= 1:
            acc = collections.Counter()
            for _ in range(a.sims):
                q = post(steps, prior_s, rng)
                qe = [lift(x, 0.5) if m_ < 0.5 else x * (1 - dn) for x, m_ in zip(q, qm)]
                res = forks_once(q, qe, r["n_runs"], rng, 1, nrng)
                acc["fec_z"] += res[0]
                acc["pair_sign"] += res[1]
                acc["step_flip"] += res[2]
                x1, x2 = alloc_once(q, qe, r["pools"], prior_s, rng, 1, (K_F * len(q)) // 2, nrng=nrng)
                acc["alloc_sign_half"] += x1
                acc["alloc_flip_half"] += x2
            ed["cells"]["het_harm_K1_d-0.02"] = {x: round(c / a.sims, 3) for x, c in acc.items()}
        else:
            ed["cells"]["het_harm_K1_d-0.02"] = "not reachable"
        out["per_edit"].append(ed)
    for key in [f"K{k}_d{delta}" for k, delta in cells] + ["het_harm_K1_d-0.02"]:
        got = [e["cells"][key] for e in out["per_edit"] if isinstance(e["cells"].get(key), dict)]
        if got:
            out["mean"][key] = {"edits": len(got), **{x: round(mean(c[x] for c in got), 3) for x in got[0]}}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
