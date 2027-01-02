"""I-20 SLIP, pilot: the agent call where a failed run became unrecoverable.

MCV (b4_comp.mc_decisive) resamples a failed training run of the current harness at a few points (MCV_POINTS) and
finds the last point p from which a resample still succeeds, and the next resampled point q (or the run's end) from
which none did. The run lost its chance somewhere in between: a window of about a quarter of the run. SLIP narrows
that window to one agent call by bisection (resample at the middle, keep the half where success turns into failure)
and checks the boundary with fresh resamples on each side. The saved response at the last recoverable call is then
the slip: the step that turned a run that could still succeed into one that could not.

The pilot question (B-0024, criteria fixed in advance with A-0038): do failed runs have such a clean boundary?
  - a probe with a success moves the low end: one success proves V > 0 there. A probe with none draws EXTRA more
    resamples before it moves the high end (no success in 2 is likely even at V = 0.3); the extra draws are counted:
    many of them mean V is too noisy for bisection to be of use;
  - clean: the low end has >= NEED of CONFIRM fresh resamples succeed and the high end none of CONFIRM (2/3 and 0/3
    by default: at a constant V = 0.3 that pattern has probability 0.216 x 0.343 = 0.07);
  - the shuffled clean share: per run, the chance that the same criterion holds when its fresh resamples are dealt
    to the two ends at random (the labels shuffled). The clean share means something only well above it.
A boundary at the run's end (the last agent call can still succeed when resampled; past it the saved run failed) is
counted apart: there the high end needs no draw and there is nothing to shuffle. Nothing here names a benchmark, a
task or a tool.
"""
from __future__ import annotations

from collections import defaultdict
from math import comb

K, EXTRA, CONFIRM, NEED = 2, 1, 3, 2
RETRY = 2  # further rounds of draws for resamples that failed to run, before a point counts as not measured


def mcv_points(recs: list[dict], rnd=None) -> dict[str, dict[int, list[bool]]]:
    """The MCV resamples among saved records: {failed run's trajectory path: {agent call: [success of each]}}."""
    out: dict = defaultdict(lambda: defaultdict(list))
    for r in recs:
        if r.get("phase") != "mcv" or r.get("error") or r.get("fork_call") is None or not r.get("live", True):
            continue
        if rnd is not None and str(r.get("round")) != str(rnd):
            continue
        out[r["fork_of"]][int(r["fork_call"])].append(bool(r["success"]))
    return {p: dict(v) for p, v in out.items()}


def windows(points: dict[str, dict[int, list[bool]]], n_calls: dict[str, int]) -> list[dict]:
    """Per failed run with a recovering point: the last such point p (a resample from it succeeded) and the first
    later point q from which none did (None: the run's end). Ordered by path, for a reproducible pick."""
    out = []
    for path in sorted(points):
        v = points[path]
        good = [c for c, s in v.items() if any(s)]
        if not good or path not in n_calls:
            continue
        p = max(good)
        later = sorted(c for c, s in v.items() if c > p and not any(s))
        out.append({"path": path, "p": p, "q": later[0] if later else None, "n_calls": n_calls[path]})
    return out


def bisect(sample, p: int, q: int | None, n_calls: int, k: int = K, extra: int = EXTRA, confirm: int = CONFIRM,
           need: int = NEED) -> dict:
    """Narrow the window (p, q) to adjacent agent calls (lo, hi = lo + 1): a resample from lo can succeed, from hi
    none did. `sample(call, n)` -> success flags of n new resamples from that agent call (fewer if some failed to
    run: those are drawn again, RETRY more rounds at most). q None: the run's end, after its last agent call, where
    the saved run itself failed. A point where fewer resamples than fixed ran (k + extra for a probe without a
    success, confirm at each end) decides nothing: the run gets an "error" and is left out of the share.
    Returns {"lo", "hi", "at_end", "clean", "probes": {call: flags}, "fresh_lo", "fresh_hi", "draws", "extra",
    "lost": resamples that failed to run}."""
    probes: dict[int, list[bool]] = {}
    count = {"draws": 0, "extra": 0, "lost": 0}

    def draw(c: int, n: int) -> list[bool]:
        """n resamples that ran: those that failed to run are drawn again, up to RETRY more rounds (counted)."""
        got: list[bool] = []
        for _ in range(1 + RETRY):
            if len(got) >= n:
                break
            more = [bool(x) for x in sample(c, n - len(got))]
            count["lost"] += n - len(got) - len(more)
            count["draws"] += len(more)
            got += more
        return got

    lo, hi = p, (n_calls if q is None else q)

    def failed(c: int, why: str = "no resample ran") -> dict:  # the run is left out, not bisected on too little
        return {"lo": lo, "hi": hi, "at_end": hi >= n_calls, "clean": False, "probes": probes, "fresh_lo": [],
                "fresh_hi": [], "error": f"{why} at agent call {c}", **count}

    while hi - lo > 1:
        mid = (lo + hi) // 2
        probes[mid] = draw(mid, k)
        if not probes[mid]:
            return failed(mid)
        if not any(probes[mid]) and extra:  # no success yet: not proof of V = 0, draw more before moving hi
            more = draw(mid, extra)
            count["extra"] += len(more)
            probes[mid] += more
        if any(probes[mid]):
            lo = mid
        elif len(probes[mid]) < k + extra:  # "no success" on fewer resamples than fixed is no evidence of V = 0
            return failed(mid, f"{len(probes[mid])} of {k + extra} resamples ran")
        else:
            hi = mid
    at_end = hi >= n_calls
    fresh_lo = draw(lo, confirm)
    if len(fresh_lo) < confirm:
        return failed(lo, f"{len(fresh_lo)} of {confirm} confirming resamples ran")
    fresh_hi = [] if at_end else draw(hi, confirm)
    if not at_end and len(fresh_hi) < confirm:
        return failed(hi, f"{len(fresh_hi)} of {confirm} confirming resamples ran")
    clean = len(fresh_lo) >= confirm and sum(fresh_lo) >= need and \
        (at_end or (len(fresh_hi) >= confirm and not any(fresh_hi)))
    return {"lo": lo, "hi": hi, "at_end": at_end, "clean": clean, "probes": probes, "fresh_lo": fresh_lo,
            "fresh_hi": fresh_hi, **count}


def shuffled_clean(fresh_lo: list[bool], fresh_hi: list[bool], need: int = NEED) -> float | None:
    """The chance that the clean criterion holds when the run's fresh resamples are dealt to the two ends at random
    (exact: the successes among the pooled draws, placed uniformly). None at the run's end (nothing to shuffle)."""
    if not fresh_hi:
        return None
    n_lo, n = len(fresh_lo), len(fresh_lo) + len(fresh_hi)
    s = sum(fresh_lo) + sum(fresh_hi)
    if s > n_lo:
        return 0.0  # some success must land on the high end
    # all s successes on the low end, and at least `need` of them
    return comb(n_lo, s) / comb(n, s) if s >= need else 0.0


def summary(rows: list[dict]) -> dict:
    """The pilot's answer: the clean share of the interior boundaries next to their shuffled clean share, the
    boundaries at the run's end apart, and what it cost (draws, and the extra draws that noise asked for)."""
    errs = [r for r in rows if r.get("error")]
    rows = [r for r in rows if not r.get("error")]
    inner = [r for r in rows if not r.get("at_end")]
    end = [r for r in rows if r.get("at_end")]
    sh = [shuffled_clean(r["fresh_lo"], r["fresh_hi"]) for r in inner]
    n = len(inner)
    return {"runs": len(rows), "errors": len(errs), "inner": n, "inner_clean": sum(1 for r in inner if r["clean"]),
            "inner_clean_share": round(sum(1 for r in inner if r["clean"]) / n, 3) if n else None,
            "shuffled_clean_share": round(sum(x for x in sh if x is not None) / n, 3) if n else None,
            "at_end": len(end), "at_end_clean": sum(1 for r in end if r["clean"]),
            "draws": sum(r.get("draws", 0) for r in rows + errs),
            "extra_draws": sum(r.get("extra", 0) for r in rows + errs),
            "lost_draws": sum(r.get("lost", 0) for r in rows + errs)}
