"""B4 I-36 PEER: a core-round candidate is judged against the other candidates of its round on the same saved runs
(B4_PEER, default off; collab B-0066, B-0067).

The core-round outcome screen counts forks that solved a run their saved source failed (W) against the reverse (L).
A saved run whose outcome is atypical for its task (failed by chance where the task is usually solved, or the
reverse) flips back under ANY change, so every candidate 'wins' (or 'loses') there. On TB2 (b4B8 round 1) 23 flips
fell on 6 of 19 tasks; one task flipped to a win for all six candidates. That is the source, not the candidate.

The candidates of one round fork the same saved runs, so the other candidates' forks of a run estimate that run's
task effect at no cost: for candidate c and saved run s, d(c, s) = y(c, s) - mean over the other candidates c' of
y(c', s) (y graded with B4_DENSE, as the screen reads it). `peer` reports the mean d over the runs c shares with at
least one other candidate, and a sign-flip p over those runs.

This measures a candidate against its peers, not against the incumbent: an effect every candidate of a round shares
is subtracted too. So PEER only orders and (optionally) skips held-out confirmation; it never admits anything:
  - B4_PEER=order: admitted candidates go to held-out confirmation with those that beat their peers first;
  - B4_PEER=gate: as order, and an admitted candidate whose mean d is <= 0 over at least B4_PEER_MIN shared runs is
    not sent to held-out confirmation (its training evidence is what every candidate shows on those runs);
  - B4_PEER=or (I-41, B-0097/B-0098, A-0088): as order, and a saved run that at least FLAG_MIN candidates fork, with
    at least FLAG_SHARE of them flipping its outcome the same way, is flagged as atypical. The current harness is
    resampled once where a live fork of it diverged (the earliest such call; at most CTRL_SHARE of the round's
    screen forks in all). Each candidate's forks of a resampled run are then compared with the resample's outcome,
    an absolute reference, not with the saved one, and a candidate that was not admitted but whose re-counted
    evidence passes the screen's own test goes to held-out confirmation with that evidence. So does one whose
    comparison with its peers (with the resample on a resampled run, A-0089) is positive at sign-flip p <= B4_PEER_P:
    a relative comparison is no evidence, so that candidate is judged on its held-out runs alone. Nothing is removed:
    a candidate admitted on the saved outcomes keeps its route and evidence. Admission is still the held-out step.
    (A shared harm, e.g. a whole round built on the same merge, stays visible: the resample is the current harness.)
Offline check (scripts/screen_task_fe.py, B-0067): of 643 core-round confirmation runs in AppWorld b4v8i, BCP b4v8
and b4B5, TB2 b4tb2v8i, 275 went to candidates with mean d <= 0; neither merge that held on test (AppWorld c2,
BCP c5) has mean d <= 0.
"""
from __future__ import annotations

import os
import random
from collections import defaultdict

from baselines import b4_v8 as X

MODE = os.environ.get("B4_PEER", "0").strip().lower()
MODE = MODE if MODE in ("order", "gate", "or") else ""
MIN = int(os.environ.get("B4_PEER_MIN", "8"))  # shared runs needed before the gate may skip a confirmation
FLAG_MIN = int(os.environ.get("B4_PEER_FLAG_MIN", "3"))          # I-41: candidates forking a run before it is judged
FLAG_SHARE = float(os.environ.get("B4_PEER_FLAG_SHARE", "0.8"))  # share of them flipping it the same way
CTRL_SHARE = float(os.environ.get("B4_PEER_CTRL_SHARE", "0.1"))  # resamples, as a share of the round's screen forks
P_ROUTE = float(os.environ.get("B4_PEER_P", "0.1"))  # sign-flip p of the peer (or resample) comparison to go on


def outcome(x: dict) -> float:
    """A fork's outcome as the screen reads it (b4_comp._fork_score)."""
    return X.score_rec(x) if X.DENSE else float(bool(x.get("success")))


def flip_p(ds: list[float], n: int = 20000, seed: int = 0) -> float:
    """One-sided sign-flip p of sum(ds) >= observed (exact over all signs when there are at most 16 values)."""
    if not ds:
        return 1.0
    obs = sum(ds) - 1e-12
    if len(ds) <= 16:
        hit = 0
        for mask in range(1 << len(ds)):
            hit += sum(d if mask >> i & 1 else -d for i, d in enumerate(ds)) >= obs
        return hit / (1 << len(ds))
    rng = random.Random(seed)
    return sum(1 for _ in range(n) if sum(d if rng.random() < .5 else -d for d in ds) >= obs) / n


def peer(rows: list[dict], ctrl: dict | None = None) -> dict:
    """{row id: {"n", "mean", "p"}} for the rows with forks (`_recs`), each against the others of the list. I-41
    (A-0089): on a saved run with a resample of the current harness in `ctrl`, against that resample instead (an
    effect every candidate shares there is kept, not subtracted)."""
    ctrl = ctrl or {}
    by = defaultdict(dict)  # source -> row id -> mean outcome of its forks of that source
    for row in rows:
        ys = defaultdict(list)
        for x in row.get("_recs") or []:
            if x.get("fork_of") and x.get("branched") and not x.get("error"):
                ys[x["fork_of"]].append(outcome(x))
        for s, v in ys.items():
            by[s][row["id"]] = sum(v) / len(v)
    ds = defaultdict(list)
    for s, cs in by.items():
        if s in ctrl:
            ref = outcome(ctrl[s])
            for c, y in cs.items():
                ds[c].append(y - ref)
            continue
        if len(cs) < 2:
            continue
        for c, y in cs.items():
            others = [v for c2, v in cs.items() if c2 != c]
            ds[c].append(y - sum(others) / len(others))
    return {c: {"n": len(v), "mean": round(sum(v) / len(v), 4), "p": round(flip_p(v), 4)} for c, v in ds.items()}


def annotate(rows: list[dict]) -> None:
    """Writes row["peer"] for every row that shares runs with another (in place); nothing when PEER is off."""
    if not MODE:
        return
    got = peer(rows)
    for row in rows:
        if row.get("id") in got:
            row["peer"] = got[row["id"]]


def last(row: dict) -> bool:
    """Sort key: False first. With PEER on, a candidate that does not beat its peers goes after those that do."""
    return bool(MODE) and "peer" in row and row["peer"]["mean"] <= 0


def blocks(row: dict) -> bool:
    """B4_PEER=gate: skip held-out confirmation of a candidate whose training evidence its peers show as well."""
    return MODE == "gate" and "peer" in row and row["peer"]["n"] >= MIN and row["peer"]["mean"] <= 0


def _ok(x: dict) -> bool:
    return bool(x.get("fork_of")) and bool(x.get("branched")) and not x.get("error")


def flagged(rows: list[dict]) -> dict:
    """I-41: {saved run: {"dir": "W" | "L", "cands", "flipped"}} for the runs at least FLAG_MIN candidates fork, at
    least FLAG_SHARE of whom flip the saved outcome the same way (a candidate flips a run when at least half of its
    forks of it end the other way)."""
    by, src_ok = defaultdict(lambda: defaultdict(list)), {}
    for row in rows:
        for x in row.get("_recs") or []:
            if _ok(x):
                by[x["fork_of"]][row["id"]].append(bool(x.get("success")))
                src_ok[x["fork_of"]] = bool(x.get("src_success"))
    out = {}
    for s, cs in by.items():
        if len(cs) < FLAG_MIN:
            continue
        ok = src_ok[s]
        flip = sum(1 for v in cs.values() if (sum(v) / len(v) <= 0.5 if ok else sum(v) / len(v) >= 0.5))
        if flip >= FLAG_SHARE * len(cs):
            out[s] = {"dir": "L" if ok else "W", "cands": len(cs), "flipped": flip}
    return out


def control_forks(rows: list[dict], flags: dict) -> list[dict]:
    """One live, non-terminal fork per flagged run (the earliest divergence), where the current harness is resampled;
    at most CTRL_SHARE of the round's screen forks (at least one), the runs most candidates flip first."""
    n = sum(1 for row in rows for x in row.get("_recs") or [] if _ok(x))
    cap = max(1, int(CTRL_SHARE * n)) if flags else 0
    best = {}
    for row in rows:
        for x in row.get("_recs") or []:
            if _ok(x) and x["fork_of"] in flags and x.get("live") and not x.get("terminal") and \
                    x.get("fork_call") is not None:
                if x["fork_of"] not in best or int(x["fork_call"]) < int(best[x["fork_of"]]["fork_call"]):
                    best[x["fork_of"]] = x
    order = sorted(best, key=lambda s: (-flags[s]["flipped"], s))
    return [best[s] for s in order[:cap]]


def retally(recs: list[dict], ctrl: dict) -> dict:
    """The screen's tally (binary, or graded with B4_DENSE: the same keys as b4_v8.tally / b4_branch.tally) with
    each live, non-terminal fork of a resampled run compared with the resample's outcome instead of the saved one
    (a terminal fork keeps the saved outcome: it is its exact control)."""
    from baselines import b4_branch as V
    b = V.distinct(recs)
    w = lo = wt = lt = 0
    deltas = []
    for x in b:
        c = ctrl.get(x["fork_of"]) if x.get("live") and not x.get("terminal") else None
        if X.DENSE:
            base = X.score_rec(c) if c is not None else X.score_path(x["fork_of"])
        else:
            base = float(bool(c.get("success"))) if c is not None else float(bool(x.get("src_success")))
        v = outcome(x) - base
        deltas.append(v)
        if v > X.EPS:
            w += 1
            wt += bool(x.get("terminal"))
        elif v < -X.EPS:
            lo += 1
            lt += bool(x.get("terminal"))
    return {"W": w, "L": lo, "n": len(b), "p": round(V.sign_p(w, lo), 4), "Wt": wt, "Lt": lt,
            "controlled": sum(1 for x in b if x.get("live") and not x.get("terminal") and x["fork_of"] in ctrl),
            "mean_delta": round(sum(deltas) / len(deltas), 4) if deltas else 0.0}


ROUTABLE = ("HARMFUL:", "REFUTED", "INCONCLUSIVE", "INEFFECTIVE")


def reroute(rows: list[dict], resample) -> dict:
    """B4_PEER=or: flags atypical runs, resamples the current harness there (`resample(forks) -> {saved run:
    record}`), and sends a candidate that was not admitted to held-out confirmation when either
      - its screen, re-counted against those resamples, passes the screen's test (b4_branch.reliable): it goes on
        with the re-counted evidence (an absolute reference, pooled with its held-out runs as usual), or
      - its comparison with its peers (with the resample where there is one) is positive at sign-flip p <= P_ROUTE:
        it goes on with no training evidence, so its held-out runs alone must pass the merge test.
    Rows are changed in place; returns the round's log."""
    from baselines import b4_branch as V
    if MODE != "or":
        return {}
    flags = flagged(rows)
    forks = control_forks(rows, flags)
    ctrl = resample(forks) if forks else {}
    log = {"flagged": len(flags), "resampled": len(ctrl), "flags": {"W": sum(f["dir"] == "W" for f in flags.values()),
                                                                    "L": sum(f["dir"] == "L" for f in flags.values())},
           "agree": sum(1 for s, c in ctrl.items() if bool(c.get("success")) == (flags[s]["dir"] == "W")),
           "routed": {}}
    mixed = peer(rows, ctrl)
    for row in rows:
        if not row.get("_recs") or not row.get("outcome") or (row.get("sentinel") or {}).get("bad"):
            continue
        t = retally(row["_recs"], ctrl) if ctrl else {"controlled": 0}
        if t["controlled"]:
            row["outcome_ctrl"] = t
        pm = mixed.get(row.get("id"))
        if pm:
            row["peer_ctrl"] = pm
        if row.get("status") == "admitted" or not str(row.get("verdict", "")).startswith(ROUTABLE):
            continue
        if t["controlled"] and V.reliable(t):
            how, ev = "resample", t
            why = (f"{t['controlled']} of its forks start from saved runs that most candidates of this round flip the "
                   f"same way; against the current harness resampled there it has {t['W']} wins / {t['L']} losses "
                   f"of {t['n']} (p={t['p']})")
        elif pm and pm["mean"] > 0 and pm["p"] <= P_ROUTE:
            how = "peers"
            ev = {"W": 0, "L": 0, "n": 0, "p": 1.0, "Wt": 0, "Lt": 0}
            why = (f"on the {pm['n']} saved runs other candidates of this round forked too (or where the current "
                   f"harness was resampled) it did better by {pm['mean']:+.3f} (sign-flip p={pm['p']}); a relative "
                   f"comparison, so only its held-out runs count")
        else:
            continue
        row.update(status="admitted", basis="success", outcome_saved=row["outcome"], outcome=ev, route_peer=how,
                   review={**(row.get("review") or {}), "reason": f"I-41: {why}"})
        log["routed"][row["id"]] = how
    return log
