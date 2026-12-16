"""I-42 step 1 (0 new runs): how much choosing, for each task, one of the harness versions a B4 run already built
could gain on its held-out tasks, and how much of that is noise.

The versions are the harness roots with full (not forked) held-out runs in a run's records (bake-off, races,
confirmations), plus H0 from its own records. On a balanced table (T tasks x V versions x r rolls per cell):

  anova      two-way with replication: F of the task x version interaction against the within-cell (roll-to-roll)
             noise, its approximate p, and sigma_int, the spread of true per-task version effects that roll noise does
             not explain (0 when the interaction is no larger than the noise);
  oracle_in  mean over tasks of (best version's mean - the default's mean): the naive per-task ceiling;
  single_in  the same for one version for all tasks (best mean over tasks);
  oracle_cf  the per-task choice made on half of each cell's rolls and scored on the other half (cross-fitted over
             random halvings; a tie keeps the default): what a choice made from that much evidence gains;
  single_cf  one version for all tasks chosen and scored the same way;
  null       every statistic again with the rolls of each task shuffled across its versions (no version effect).

A per-task router can only gain what oracle_cf gains beyond single_cf. Where oracle_in sits inside its null, the
mixed results a router would learn from are roll noise, not strengths and weaknesses of versions.

    python scripts/task_router_bound.py RECORDS.jsonl [--h0 H0.jsonl [--h0-any-split]] [--rolls 2,4]
        [--default ROOT] [--binary] [--select k|loo] [--json OUT]

Only held-out (decision split) runs are read. Prints counts and statistics only: no task text and no task ids.
"""
from __future__ import annotations

import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HELD_OUT = {"bakeoff", "val", "inc_val", "inherit"}  # phases of full held-out runs


def score(rec: dict, binary: bool = False) -> float:
    """1.0 for a solved run; else, unless `binary`, the share of grader checks passed when the record carries them."""
    if rec.get("success"):
        return 1.0
    if binary:
        return 0.0
    from baselines.b4_v8 import _score_info
    s = _score_info((rec.get("extra") or {}).get("eval_info"), rec.get("success"))
    return 0.0 if s is None else float(s)


def read(path: str | Path) -> list[dict]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def held_split(recs: list[dict]) -> str | None:
    """The split of a run's held-out (bake-off) runs."""
    for r in recs:
        if r.get("phase") == "bakeoff" and not r.get("fork_of") and r.get("split"):
            return r["split"]
    return None


def cells(recs: list[dict], h0: list[dict] | None = None, split: str | None = None,
          binary: bool = False, h0_any_split: bool = False) -> dict[str, dict[str, list[float]]]:
    """{task: {version: [outcome per roll, in record order]}} from full, error-free held-out runs on `split`; the H0
    records' full runs of those tasks are the version "h0" (on `split`; with `h0_any_split` also its training runs,
    for held-out tasks drawn from the training split, B4_HOLDOUT)."""
    split = split or held_split(recs)
    out: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in recs:
        if r.get("split") != split or r.get("fork_of") or r.get("error") or r.get("phase") not in HELD_OUT:
            continue
        v = Path(str(r.get("root") or "")).name
        if v:
            out[str(r["task_id"])][v].append(score(r, binary))
    for r in h0 or []:
        t = str(r.get("task_id"))
        if r.get("fork_of") or r.get("error") or t not in out:
            continue
        if (r.get("split") == split and r.get("phase") in HELD_OUT) or (h0_any_split and r.get("phase") == "train"):
            out[t]["h0"].append(score(r, binary))
    return {t: dict(v) for t, v in out.items()}


def balanced(c: dict[str, dict[str, list[float]]], r: int = 2, share: float = 0.8) -> dict:
    """The largest simple balanced table: versions with >= r rolls on at least `share` of the tasks, then the tasks on
    which every such version has >= r rolls; each cell keeps its first r rolls. {"tasks", "versions", "y"}."""
    tasks = sorted(c)
    if not tasks:
        return {"tasks": [], "versions": [], "y": {}}
    count = defaultdict(int)
    for t in tasks:
        for v, ys in c[t].items():
            count[v] += len(ys) >= r
    vs = sorted(v for v, n in count.items() if n >= share * len(tasks))
    ts = [t for t in tasks if all(len(c[t].get(v, [])) >= r for v in vs)]
    return {"tasks": ts, "versions": vs, "y": {t: {v: list(c[t][v][:r]) for v in vs} for t in ts}}


def _betacf(a: float, b: float, x: float) -> float:
    m, eps, tiny = 200, 3e-14, 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for i in range(1, m + 1):
        m2 = 2 * i
        aa = i * (b - i) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c if abs(1 + aa / c) > tiny else tiny
        h *= d * c
        aa = -(a + i) * (qab + i) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > tiny else tiny)
        c = 1 + aa / c if abs(1 + aa / c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lb) * _betacf(a, b, x) / a
    return 1 - math.exp(lb) * _betacf(b, a, 1 - x) / b


def f_sf(f: float, d1: float, d2: float) -> float:
    """P(F(d1, d2) > f)."""
    if f <= 0:
        return 1.0
    return betainc(d2 / 2, d1 / 2, d2 / (d2 + d1 * f))


def anova(tab: dict) -> dict:
    """Two-way ANOVA with replication on a balanced table: the task x version interaction against roll noise."""
    ts, vs, y = tab["tasks"], tab["versions"], tab["y"]
    T, V = len(ts), len(vs)
    if T < 2 or V < 2:
        return {}
    r = len(y[ts[0]][vs[0]])
    m = {t: {v: sum(y[t][v]) / r for v in vs} for t in ts}
    mt = {t: sum(m[t].values()) / V for t in ts}
    mv = {v: sum(m[t][v] for t in ts) / T for v in vs}
    g = sum(mt.values()) / T
    ss_int = r * sum((m[t][v] - mt[t] - mv[v] + g) ** 2 for t in ts for v in vs)
    ss_w = sum((a - m[t][v]) ** 2 for t in ts for v in vs for a in y[t][v])
    ss_v = r * T * sum((mv[v] - g) ** 2 for v in vs)
    df_i, df_w, df_v = (T - 1) * (V - 1), T * V * (r - 1), V - 1
    ms_i, ms_w = ss_int / df_i, (ss_w / df_w if df_w else float("nan"))
    out = {"T": T, "V": V, "r": r, "ms_int": round(ms_i, 5), "ms_within": round(ms_w, 5),
           "ms_version": round(ss_v / df_v, 5)}
    if df_w and ms_w > 0:
        f = ms_i / ms_w
        out.update(F_int=round(f, 3), p_int=round(f_sf(f, df_i, df_w), 4),
                   F_version=round(ss_v / df_v / ms_w, 3), p_version=round(f_sf(ss_v / df_v / ms_w, df_v, df_w), 4),
                   sigma_int=round(math.sqrt(max(0.0, (ms_i - ms_w) / r)), 4))
    elif df_w:  # no roll noise at all: any interaction is real
        out.update(F_int=float("inf") if ms_i > 0 else 0.0, p_int=0.0 if ms_i > 0 else 1.0,
                   sigma_int=round(math.sqrt(ms_i / r), 4) if ms_i > 0 else 0.0)
    return out


def _mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def in_sample(tab: dict, d: str) -> dict:
    ts, vs, y = tab["tasks"], tab["versions"], tab["y"]
    m = {t: {v: _mean(y[t][v]) for v in vs} for t in ts}
    base = _mean(m[t][d] for t in ts)
    best = max(vs, key=lambda v: (_mean(m[t][v] for t in ts), v == d))
    return {"default": round(base, 4), "oracle_in": round(_mean(max(m[t].values()) for t in ts) - base, 4),
            "single_in": round(_mean(m[t][best] for t in ts) - base, 4), "best_single": best}


def _pick(means: dict[str, float], d: str, order: list[str]) -> str:
    top = max(means.values())
    if means[d] >= top - 1e-12:
        return d
    return next(v for v in order if means[v] >= top - 1e-12)


def cross_fit(tab: dict, d: str, rng: random.Random, splits: int = 200, k: int | None = None) -> dict:
    """Choose on k of each cell's r rolls (default half), score on the others; averaged over random splits."""
    ts, vs, y = tab["tasks"], tab["versions"], tab["y"]
    r = len(y[ts[0]][vs[0]]) if ts else 0
    if r < 2:
        return {}
    k = min(r - 1, max(1, k if k else r // 2))
    per_task = {t: [] for t in ts}
    single = []
    for _ in range(splits):
        a, b = {}, {}
        for t in ts:
            a[t], b[t] = {}, {}
            for v in vs:
                idx = list(range(r))
                rng.shuffle(idx)
                a[t][v] = _mean(y[t][v][i] for i in idx[:k])
                b[t][v] = _mean(y[t][v][i] for i in idx[k:])
        for t in ts:
            per_task[t].append(b[t][_pick(a[t], d, vs)] - b[t][d])
        tot = {v: _mean(a[t][v] for t in ts) for v in vs}
        s = _pick(tot, d, vs)
        single.append(_mean(b[t][s] - b[t][d] for t in ts))
    g = [_mean(per_task[t]) for t in ts]
    return {"select_rolls": k, "oracle_cf": round(_mean(g), 4),
            "oracle_cf_se": round(statistics.stdev(g) / math.sqrt(len(g)), 4) if len(g) > 1 else None,
            "single_cf": round(_mean(single), 4)}


def shuffled(tab: dict, rng: random.Random) -> dict:
    """The rolls of each task shuffled across its versions (every version effect removed, task difficulty kept)."""
    ts, vs, y = tab["tasks"], tab["versions"], tab["y"]
    r = len(y[ts[0]][vs[0]]) if ts else 0
    out = {}
    for t in ts:
        pool = [a for v in vs for a in y[t][v]]
        rng.shuffle(pool)
        out[t] = {v: pool[i * r:(i + 1) * r] for i, v in enumerate(vs)}
    return {"tasks": ts, "versions": vs, "y": out}


def analyze(tab: dict, d: str, seed: int = 0, splits: int = 200, perms: int = 300, k: int | None = None) -> dict:
    rng = random.Random(seed)
    if len(tab["tasks"]) < 2 or len(tab["versions"]) < 2 or d not in tab["versions"]:
        return {"tasks": len(tab["tasks"]), "versions": len(tab["versions"]), "skipped": "too small or no default"}
    out = {"tasks": len(tab["tasks"]), "versions": len(tab["versions"]), "default_version": d,
           "anova": anova(tab), **in_sample(tab, d), **cross_fit(tab, d, rng, splits, k)}
    nulls = defaultdict(list)
    for _ in range(perms):
        s = shuffled(tab, rng)
        nulls["oracle_in"].append(in_sample(s, d)["oracle_in"])
        nulls["single_in"].append(in_sample(s, d)["single_in"])
        cf = cross_fit(s, d, rng, max(1, splits // 20), k)
        nulls["oracle_cf"].append(cf.get("oracle_cf", 0.0))
    out["null"] = {k: {"mean": round(_mean(v), 4), "q95": round(sorted(v)[int(0.95 * (len(v) - 1))], 4)}
                   for k, v in nulls.items()}
    out["p_oracle_in"] = round((1 + sum(x >= out["oracle_in"] - 1e-12 for x in nulls["oracle_in"])) / (1 + perms), 4)
    if out["oracle_in"] > 0:
        out["noise_share"] = round(min(1.0, out["null"]["oracle_in"]["mean"] / out["oracle_in"]), 3)
    if "oracle_cf" in out:
        out["router_over_single_cf"] = round(out["oracle_cf"] - out["single_cf"], 4)
    return out


def default_version(tab: dict, c: dict, want: str = "") -> str:
    vs = tab["versions"]
    if want:
        hit = [v for v in vs if want in v]
        if hit:
            return hit[0]
    if "h0" in vs:
        return "h0"
    n = {v: sum(len(c[t].get(v, [])) for t in c) for v in vs}
    return max(vs, key=lambda v: (n[v], v)) if vs else ""


def main(argv: list[str]) -> dict:
    args = list(argv)

    def opt(name, default=None):
        if name in args:
            i = args.index(name)
            val = args[i + 1]
            del args[i:i + 2]
            return val
        return default
    h0p, out_json, want = opt("--h0"), opt("--json"), opt("--default", "")
    rolls = [int(x) for x in opt("--rolls", "2").split(",")]
    sel = opt("--select")  # selection rolls per cell: a number, "loo" (r - 1) or half (default)
    binary, any_split = "--binary" in args, "--h0-any-split" in args
    args = [a for a in args if a not in ("--binary", "--h0-any-split")]
    recs = [r for p in args for r in read(p)]
    c = cells(recs, read(h0p) if h0p else None, binary=binary, h0_any_split=any_split)
    res = {"inputs": [Path(p).name for p in args], "h0": Path(h0p).name if h0p else None, "binary": binary,
           "held_out_tasks": len(c), "by_rolls": {}}
    for r in rolls:
        tab = balanced(c, r)
        d = default_version(tab, c, want)
        a = analyze(tab, d, k=(r - 1 if sel == "loo" else int(sel)) if sel else None)
        res["by_rolls"][r] = a
        an = a.get("anova", {})
        print(f"r={r}: T={a.get('tasks')} V={a.get('versions')} default={d[:30]} "
              f"F_int={an.get('F_int')} p={an.get('p_int')} sigma_int={an.get('sigma_int')} "
              f"F_ver={an.get('F_version')} p={an.get('p_version')} | oracle_in={a.get('oracle_in')} "
              f"(null {a.get('null', {}).get('oracle_in', {}).get('mean')}, q95 "
              f"{a.get('null', {}).get('oracle_in', {}).get('q95')}, p {a.get('p_oracle_in')}) single_in="
              f"{a.get('single_in')} | oracle_cf={a.get('oracle_cf')}±{a.get('oracle_cf_se')} single_cf="
              f"{a.get('single_cf')} router-single={a.get('router_over_single_cf')}", flush=True)
    if out_json:
        Path(out_json).write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    main(sys.argv[1:])
