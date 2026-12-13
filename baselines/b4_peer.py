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
    not sent to held-out confirmation (its training evidence is what every candidate shows on those runs).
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
MODE = MODE if MODE in ("order", "gate") else ""
MIN = int(os.environ.get("B4_PEER_MIN", "8"))  # shared runs needed before the gate may skip a confirmation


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


def peer(rows: list[dict]) -> dict:
    """{row id: {"n", "mean", "p"}} for the rows with forks (`_recs`), each against the others of the list."""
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
