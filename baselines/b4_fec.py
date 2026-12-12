"""Footprint-exact evaluation of an edit on saved held-out runs (I-14, collab B-0004..B-0007).

An edit is replayed on saved runs of the current harness H (no model call): where every request it sends is the one H
sent, it behaves as H. On a run where it first sends another request (the divergence point d), the run's prefix up to
d is a draw of H's own prefix, so

    E[score(H + edit)] - E[score(H)] = E_runs[ 1{d exists} * (E[edit continues from d] - E[H continues from d]) ].

Untouched runs contribute exactly zero. On a touched run the edit's side is estimated by forks at d (`kf` of them).
H's side has two independent draws: the saved run itself (its continuation after d was drawn from H) and, for a live
non-terminal fork, a resample of H at d. The estimate uses their mean (the balanced control of B4_CTRL_BOTH); a
terminal divergence (after the saved run's last response) has a certain control, the saved outcome. Runs whose
replay is not faithful cannot be forked: the share that can (`coverage`) is reported, and the estimate holds for
them only.

This is the estimator of b4_diff.estimate (v7) with a second control draw, an uncertainty, and a selection rule over
several edits (`bonferroni_z`). What makes it cheap is a small footprint: the edit's variance and cost scale with the
runs it touches, not with every held-out run.
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import NormalDist


def bonferroni_z(m: int, alpha: float = 0.1) -> float:
    """One-sided critical value for the best of `m` estimates at family-wise level `alpha`."""
    return NormalDist().inv_cdf(1 - alpha / max(1, m))


def group_key(bench: str, task_id) -> str:
    """I-29 (collab B-0039): the unit a held-out decision generalizes over. The test holds new tasks, so evidence is
    counted in tasks, not in runs: several saved runs of one task share its difficulty and its failure. On AppWorld a
    task id is `<scenario>_<variant>` and the official train/dev/test splits are disjoint by scenario (the variants
    of one scenario share its apps, data and solution shape), so there the unit is the scenario. Elsewhere: the
    task. Reads the id format only; no task is named."""
    t = str(task_id)
    if bench == "appworld" and "_" in t:
        return t.rsplit("_", 1)[0]
    return t


def cluster_stats(paths: list, d: list[float], group: dict) -> dict:
    """I-29: the CR1 standard error of the mean run-level delta, runs clustered by `group` (saved run -> unit; a run
    without one is its own unit), and how many units gain or lose. SE^2 = G/(G-1) * sum_g (S_g - n_g*mean)^2 / n^2,
    S_g the delta summed over unit g's n_g runs (untouched runs add 0 to S_g and 1 to n_g). With fewer than two
    units the error is undefined: 1.0, wider than any possible delta, so nothing passes on one unit."""
    n = len(d)
    S, N = defaultdict(float), defaultdict(int)
    for p, v in zip(paths, d):
        g = group.get(p, p)
        S[g] += v
        N[g] += 1
    G = len(S)
    mean = sum(d) / n if n else 0.0
    if G < 2:
        se = 1.0
    else:
        se = math.sqrt(G / (G - 1) * sum((S[g] - N[g] * mean) ** 2 for g in S)) / n
    return {"G": G, "se_cluster": round(se, 4), "cW": sum(1 for s in S.values() if s > 1e-9),
            "cL": sum(1 for s in S.values() if s < -1e-9)}


def footprint(dry: list[dict]) -> dict:
    """What a dry replay says about an edit on the saved runs: how many could be replayed faithfully, how many it
    touches among those, how many of its divergences are terminal, and where it first diverges (share of the run)."""
    total = len(dry)
    ok = [x for x in dry if not x.get("unfaithful") and not x.get("error")]
    hit = [x for x in ok if x.get("branched")]
    pos = sorted((x["fork_call"] if x.get("fork_call") is not None else x.get("n_saved") or 0)
                 / max(1, x.get("n_saved") or 1) for x in hit)
    return {"runs": total, "forkable": len(ok), "coverage": round(len(ok) / total, 3) if total else 0.0,
            "touched": len(hit), "share": round(len(hit) / len(ok), 3) if ok else 0.0,
            "terminal": sum(1 for x in hit if x.get("terminal")),
            "at_first_call": sum(1 for x in hit if x.get("fork_call") == 0),
            "median_position": round(pos[len(pos) // 2], 2) if pos else None,
            # I-14b: the touched runs' share left after the divergence point, summed (full-run equivalents)
            "remaining": round(sum(max(0.0, 1.0 - q) for q in pos), 2)}


def fec_cost(m: dict, k: int) -> float:
    """Full-run equivalents FEC spends on an edit with footprint `m`: `k` forks and one resample (the control) of
    each touched run, each from its divergence point to the end."""
    return round(m.get("remaining", m.get("touched", 0)) * (k + 1), 2)


def estimate(dry: list[dict], forks: dict, ctrls: dict, saved: dict, kind: str = "both",
             per_run: bool = False, group: dict | None = None) -> dict:
    """Effect of the edit on the faithful saved runs, in runs and in mean score.

    `dry`: the dry-replay records (one per saved run, keyed by `fork_of`); `forks`: saved run -> outcomes of the
    edit's forks at its divergence point; `ctrls`: saved run -> outcome of H resampled there (live, non-terminal
    divergences only); `saved`: saved run -> its own outcome. `kind`: "both" (mean of saved outcome and resample),
    "saved" (saved outcome only), "resample" (resample only, as v19; the saved outcome where none exists).
    A touched run with no fork outcome is left out (`missing`). The standard error treats the faithful runs as
    independent units, untouched ones contributing 0. I-29: with `group` (saved run -> unit, group_key), `se` is the
    error clustered by unit (cluster_stats; the run-level one stays as `se_run`), so a gain carried by the runs of a
    few tasks is weighed as the few tasks it is."""
    ok = [x for x in dry if not x.get("unfaithful") and not x.get("error")]
    d, paths, missing, wins, losses = [], [], 0, 0, 0
    for x in ok:
        p = x["fork_of"]
        if not x.get("branched"):
            d.append(0.0)
            paths.append(p)
            continue
        f = forks.get(p) or []
        if not f:
            missing += 1
            continue
        s = saved[p]
        c = ctrls.get(p)
        if x.get("terminal") or c is None:
            ctrl = s
        elif kind == "saved":
            ctrl = s
        elif kind == "resample":
            ctrl = c
        else:
            ctrl = (s + c) / 2
        v = sum(f) / len(f) - ctrl
        wins, losses = wins + (v > 1e-9), losses + (v < -1e-9)
        d.append(v)
        paths.append(p)
    n = len(d)
    tot = sum(d)
    mean = tot / n if n else 0.0
    var = sum((a - mean) ** 2 for a in d) / (n - 1) if n > 1 else 0.0
    out = {"kind": kind, "n": n, "missing": missing, "delta_runs": round(tot, 3), "delta": round(mean, 4),
           "se": round(math.sqrt(var / n), 4) if n else 0.0, "W": wins, "L": losses}
    if group is not None and n:  # I-29: the error at the unit the decision generalizes over
        cs = cluster_stats(paths, d, group)
        out["se_run"], out["se"] = out["se"], cs.pop("se_cluster")
        out.update(cs)
    if per_run:  # I-26a: the run-level values, for a joint calibration over several edits (maxt_p)
        out["values"] = dict(zip(paths, d))
    return out


def unit_view(dry: list[dict], forks: dict, ctrls: dict, saved: dict, kind: str, group: dict,
              draws: int = 20000, seed: int = 0) -> dict:
    """I-29 shadow: what the evidence of one edit looks like in units (group: saved run -> unit), for the log only.
    Units gaining and losing, the clustered error, and the exact sign-flip p over units (one edit alone)."""
    est = estimate(dry, forks, ctrls, saved, kind=kind, per_run=True, group=group)
    p = maxt_p({"e": est.pop("values")}, draws=draws, seed=seed, group=group)["e"] if est["n"] else 1.0
    return {k: est.get(k) for k in ("delta", "se", "se_run", "G", "cW", "cL")} | {"p_unit": p}


def maxt_p(values: dict, draws: int = 20000, seed: int = 0, group: dict | None = None) -> dict:
    """I-26a: single-step max-T adjusted p-values (Westfall-Young) of several edits judged on the same saved runs.

    `values`: edit -> {saved run: its run-level delta} (estimate(per_run=True)["values"]). A run one edit does not
    hold (untouched, unfaithful, missing) counts 0 for it, so every edit has a value on the union of runs. Null: no
    edit changes the expected outcome of any run, so each run's deltas are symmetric about 0; a draw flips the sign
    of every run, jointly for all edits, which keeps their dependence (the same runs, the same saved controls).
    p(edit) = (1 + #draws whose largest t over the edits reaches the edit's own t) / (1 + draws), t = mean / SE.
    Bonferroni treats the edits as independent; this does not, and on few non-zero runs it is exact where a normal
    bound is not (three runs of one sign out of thirty give p = 1/8 for one edit, whatever their size).
    I-29: with `group` (saved run -> unit), the deltas are first summed per unit and a draw flips each unit's sign,
    so runs of one task move together: gains from the runs of two units can reach p = 1/4 at best."""
    import random as _random
    ids = sorted(values)
    runs = sorted({r for v in values.values() for r in v})
    if group is not None:
        units = defaultdict(lambda: [0.0] * len(ids))
        for r in runs:
            u = units[group.get(r, r)]
            for j, i in enumerate(ids):
                u[j] += float(values[i].get(r, 0.0))
        x = [units[g] for g in sorted(units, key=str)]
    else:
        x = [[float(values[i].get(r, 0.0)) for i in ids] for r in runs]
    n = len(x)
    if not ids or n < 2:
        return {i: 1.0 for i in ids}
    q = [sum(row[j] ** 2 for row in x) for j in range(len(ids))]
    live = [row for row in x if any(abs(a) > 1e-12 for a in row)]

    def tmax(sums) -> list[float]:
        out = []
        for j, s in enumerate(sums):
            var = (q[j] - s * s / n) / (n - 1)
            out.append((s / n) / math.sqrt(var / n) if var > 1e-15 else (math.inf if s > 1e-12 else 0.0))
        return out
    obs = tmax([sum(row[j] for row in x) for j in range(len(ids))])
    rng = _random.Random(seed)
    hits = [0] * len(ids)
    for _ in range(draws):
        bits = rng.getrandbits(max(1, len(live)))
        sums = [0.0] * len(ids)
        for k, row in enumerate(live):
            sg = 1.0 if (bits >> k) & 1 else -1.0
            for j, a in enumerate(row):
                sums[j] += sg * a
        m = max(tmax(sums))
        for j, t in enumerate(obs):
            hits[j] += m >= t - 1e-9
    return {i: round((1 + h) / (1 + draws), 5) for i, h in zip(ids, hits)}


def eligible(m: dict, min_coverage: float = 0.7, max_share: float = 0.3, max_cost: float | None = None,
             k: int = 2) -> bool:
    """Whether FEC judges an edit with footprint `m`: replayed faithfully on at least `min_coverage` of the saved
    runs, and touching at most `max_share` of them, or (I-14b, `max_cost` set) costing at most `max_cost` full-run
    equivalents (fec_cost): a wide edit that diverges late is cheap to judge on its footprint."""
    if m["coverage"] < min_coverage:
        return False
    return m["share"] <= max_share or (max_cost is not None and fec_cost(m, k) <= max_cost)


def select(rows: dict, alpha: float = 0.1, min_coverage: float = 0.7, max_share: float = 0.3,
           max_cost: float | None = None, k: int = 2, pvals: dict | None = None) -> dict:
    """The edits whose estimate clears the family-wise bound, best first. `rows`: id -> {"est": estimate(...),
    "map": footprint(...)}. An edit replayed faithfully on too few runs, or touching too many (and, with `max_cost`,
    too costly to judge: `eligible`), is not judged here (`fallback`: the race decides it)."""
    judged = {i: r for i, r in rows.items() if eligible(r["map"], min_coverage, max_share, max_cost, k)}
    z = bonferroni_z(len(judged), alpha) if judged else None
    if pvals is not None:  # I-26a: max-T adjusted p-values (maxt_p) decide; the order stays the bound's
        ok = {i for i in judged if pvals.get(i, 1.0) <= alpha and judged[i]["est"]["delta"] > 1e-9}
    else:
        ok = {i for i, r in judged.items() if r["est"]["delta"] - z * r["est"]["se"] > 1e-9}
    passed = sorted(ok, key=lambda i: -(judged[i]["est"]["delta"] - z * judged[i]["est"]["se"]))
    out = {"z": round(z, 3) if z is not None else None, "judged": sorted(judged), "passed": passed,
           "fallback": sorted(i for i in rows if i not in judged)}
    if pvals is not None:
        out["maxt_p"] = {i: pvals.get(i) for i in sorted(judged)}
    return out


# ---------------------------------------------------------------- B4_CONFINE: where an edit acts vs its trigger
def steps_before(events: list[dict]) -> list[int]:
    """Actions a saved run had executed before each of its agent model calls, in order, and one more entry (all of
    its actions) for any call past its last saved response."""
    out, n = [], 0
    for e in events:
        if e.get("type") == "llm" and "check" not in e:
            out.append(n)
        elif e.get("type") == "step":
            n += 1
    return out + [n]


def change_step(x: dict, events) -> int:
    """Actions the saved run of the dry-replay record `x` had executed where the replay first changed it. A changed
    request sent after action k gives k. A changed action k (the harness executes another action than the saved
    one: b4_diff.ReplayEnv puts the divergence at the next request) gives k or more. A change with no divergent
    request counts as after the last action."""
    sb = steps_before(events(x["fork_of"]))
    c = x.get("fork_call")
    return sb[-1] if c is None else sb[min(int(c), len(sb) - 1)]


def confine(dry: list[dict], cur: list[dict], trig: dict, events, n_examples: int = 2) -> dict:
    """Where an edit acts (its dry replay `dry` on the saved runs `cur`, in the same order) against where the trigger
    it responds to holds. `trig`: {trajectory path: first step (1-based, as step_rows counts) where the trigger holds,
    or None when only the run is known}; runs where it never holds are absent. `events(path)` -> the saved events.

    A touched run is `inside` when the trigger holds in it and the first change comes once it holds (the request
    after that step, or an action from it on), `early` when the trigger holds but the change comes before, and
    `outside` when the trigger never holds in it. precision = inside / touched; recall = touched runs where the
    trigger holds / runs where it holds. Runs that cannot be replayed faithfully are left out of every count."""
    rows = {"inside": [], "early": [], "outside": []}
    target = hit = n = 0
    for s, x in zip(cur, dry):
        if x.get("unfaithful") or x.get("error"):
            continue
        n += 1
        p = s["trajectory_path"]
        target += p in trig
        if not x.get("branched"):
            continue
        hit += p in trig
        at = change_step(x, events)
        if p not in trig:
            k = "outside"
        elif trig[p] is not None and at < trig[p]:
            k = "early"
        else:
            k = "inside"
        rows[k].append({"path": p, "success": bool(s.get("success")), "at": at, "first": trig.get(p),
                        "view": str(x.get("fork_view") or "")})
    touched = sum(len(v) for v in rows.values())
    return {"n": n, "target": target, "touched": touched, "hit": hit,
            **{k: len(v) for k, v in rows.items()},
            "precision": round(len(rows["inside"]) / touched, 3) if touched else 1.0,
            "recall": round(hit / target, 3) if target else 0.0,
            "examples": [r for k in ("outside", "early") for r in rows[k]][:n_examples]}


# ---------------------------------------------------------------- reading a run's records (scripts/fec_offline.py)
def load(out: Path) -> list[dict]:
    recs = []
    for line in out.read_text(encoding="utf-8").splitlines():
        try:
            recs.append(json.loads(line))
        except Exception:
            continue
    return recs


def current_root(recs: list[dict], rnd: int, name: str | None) -> Path:
    """The round's current harness: the root of its training runs (the last ones of that round label)."""
    roots = [x["root"] for x in recs if x.get("phase") == "sig_train" and x.get("round") == f"s{rnd}" and x.get("root")]
    if name:
        roots = [r for r in roots if Path(r).name == name]
    if not roots:
        raise ValueError(f"no sig_train runs for round {rnd}" + (f" under {name}" if name else ""))
    return Path(roots[-1])


def designs(recs: list[dict], inc: Path, rnd: int, only: set) -> dict[str, Path]:
    """{design id: root} of the designs of round `rnd` built on `inc`: from their screen forks of inc's training
    runs, else from their race runs recorded after inc's first training run of that round (records are appended in
    time order; an earlier version's designs of the same round label are not this round's)."""
    pre = re.compile(rf"^[ls]{rnd}[a-z]\d*$")
    out: dict[str, Path] = {}
    mark = f"_{inc.name}_sigtrain"
    start = next((i for i, x in enumerate(recs) if x.get("phase") == "sig_train" and x.get("round") == f"s{rnd}"
                  and x.get("root") == str(inc)), len(recs))
    for x in recs:
        c = x.get("cand") or ""
        if x.get("phase") == "sig_screen" and pre.match(c) and mark in str(x.get("fork_of") or ""):
            out[c] = Path(x["root"])
    for x in recs[start:]:
        c = x.get("cand") or ""
        if x.get("phase") == "bakeoff" and pre.match(c) and c not in out and x.get("root"):
            out[c] = Path(x["root"])
    return {c: r for c, r in sorted(out.items()) if not only or c in only}


def race_view(recs: list[dict], cid: str, root: Path, inc: Path, mean_score) -> dict | None:
    """The race's verdict on `cid`: its held-out mean over the rolls it ran, and the current harness's fresh runs
    over the same rolls (run tags as b4_comp._roll gives them)."""
    by_roll = defaultdict(list)
    ref = defaultdict(list)
    for x in recs:
        if x.get("error") or x.get("fork_of"):
            continue
        tag = str(x.get("run_tag") or "")
        m = re.search(r"_bake(\d+)(_fresh)?$", tag)
        if not m:
            continue
        if x.get("root") == str(root) and not m.group(2) and x.get("cand") == cid:
            by_roll[int(m.group(1))].append(x)
        elif x.get("root") == str(inc) and m.group(2):
            ref[int(m.group(1))].append(x)
    if not by_roll:
        return None
    rolls = sorted(by_roll)
    mine = [x for k in rolls for x in by_roll[k]]
    theirs = [x for k in rolls for x in ref.get(k, [])]
    row = {"rolls": len(rolls), "score": round(mean_score(mine), 4), "n": len(mine)}
    if theirs:
        row.update(ref=round(mean_score(theirs), 4), ref_n=len(theirs),
                   margin=round(mean_score(mine) - mean_score(theirs), 4))
    return row
