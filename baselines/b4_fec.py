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
            "median_position": round(pos[len(pos) // 2], 2) if pos else None}


def estimate(dry: list[dict], forks: dict, ctrls: dict, saved: dict, kind: str = "both") -> dict:
    """Effect of the edit on the faithful saved runs, in runs and in mean score.

    `dry`: the dry-replay records (one per saved run, keyed by `fork_of`); `forks`: saved run -> outcomes of the
    edit's forks at its divergence point; `ctrls`: saved run -> outcome of H resampled there (live, non-terminal
    divergences only); `saved`: saved run -> its own outcome. `kind`: "both" (mean of saved outcome and resample),
    "saved" (saved outcome only), "resample" (resample only, as v19; the saved outcome where none exists).
    A touched run with no fork outcome is left out (`missing`). The standard error treats the faithful runs as
    independent units, untouched ones contributing 0."""
    ok = [x for x in dry if not x.get("unfaithful") and not x.get("error")]
    d, missing, wins, losses = [], 0, 0, 0
    for x in ok:
        p = x["fork_of"]
        if not x.get("branched"):
            d.append(0.0)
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
    n = len(d)
    tot = sum(d)
    mean = tot / n if n else 0.0
    var = sum((a - mean) ** 2 for a in d) / (n - 1) if n > 1 else 0.0
    return {"kind": kind, "n": n, "missing": missing, "delta_runs": round(tot, 3), "delta": round(mean, 4),
            "se": round(math.sqrt(var / n), 4) if n else 0.0, "W": wins, "L": losses}


def select(rows: dict, alpha: float = 0.1, min_coverage: float = 0.7, max_share: float = 0.3) -> dict:
    """The edits whose estimate clears the family-wise bound, best first. `rows`: id -> {"est": estimate(...),
    "map": footprint(...)}. An edit replayed faithfully on too few runs, or touching too many, is not judged here
    (`fallback`: the race decides it)."""
    judged = {k: r for k, r in rows.items() if r["map"]["coverage"] >= min_coverage and r["map"]["share"] <= max_share}
    z = bonferroni_z(len(judged), alpha) if judged else None
    passed = sorted((k for k, r in judged.items() if r["est"]["delta"] - z * r["est"]["se"] > 1e-9),
                    key=lambda k: -(judged[k]["est"]["delta"] - z * judged[k]["est"]["se"]))
    return {"z": round(z, 3) if z is not None else None, "judged": sorted(judged), "passed": passed,
            "fallback": sorted(k for k in rows if k not in judged)}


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
