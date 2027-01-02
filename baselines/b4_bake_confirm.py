"""B4 I-40 CONFIRM-FIRST (collab B-0095, A-0086): a bake-off winner is run again before anything is built on it
(flag B4_BAKE_CONFIRM, default off).

The bake-off keeps the finalist with the best held-out mean, and that mean was chosen for being high. On b4B8 (TB2)
the winner scored 0.681 in the bake-off and 0.613 when run again, below fresh runs of the incumbent (0.624); the
backfit undid it, but only after a refine round (76 runs) had measured a revision against the inflated 0.681. Here:
  1. right after a switch, the winner and the incumbent are both run again on the held-out tasks, side by side (the
     backfit's fresh-run tags and roll count, so the backfit reuses the winner's runs). The winner stays under the
     backfit's own rule (the incumbent does not score at least as well with, under the guard, no fewer full solves);
     otherwise the incumbent is kept and nothing is refined;
  2. a refine revision is measured against the winner's FRESH runs and must clear the K=1 null of b4_nullcal (one
     comparison, no selection: as `b4_nullcal.confirm`), not merely score higher (A-0086, condition 1);
  3. drift guard (A-0086, condition 2): the incumbent's fresh runs are compared per task with its saved held-out
     runs; when they differ by more than DRIFT_Z standard errors, the revision is not compared with runs of another
     batch: the winner is run once more, side by side with the revision.
Only the order of existing measurements and their reference change; nothing is written into a harness.
"""
from __future__ import annotations

import math
import os

ON = os.environ.get("B4_BAKE_CONFIRM", "0") == "1"
DRIFT_Z = float(os.environ.get("B4_BAKE_CONFIRM_DRIFT_Z", "2.0"))


def summary(recs: list[dict]) -> dict:
    from baselines import b4_v8 as X
    return {"score": round(X.mean_score(recs), 4), "solve": round(X.solve_rate(recs), 4),
            "n": sum(1 for x in recs if not x.get("error"))}


def keeps(win: dict, inc: dict, guard: bool) -> bool:
    """The backfit's rule, seen from the winner: the incumbent replaces it when it scores at least as well and,
    under the guard, fully solves no fewer runs."""
    return not (inc["score"] >= win["score"] and not (guard and inc["solve"] < win["solve"]))


def drift(fresh: list[dict], saved: list[dict]) -> dict:
    """Paired per-task difference of mean outcome, fresh minus saved runs of the same harness, and its z."""
    from baselines import b4_nullcal as NC

    def per_task(rs):
        return {t: sum(s for s, _ in v) / len(v) for t, v in NC.per_task(rs).items() if v}
    a, b = per_task(fresh), per_task(saved)
    ds = [a[t] - b[t] for t in a if t in b]
    n = len(ds)
    if n < 3:
        return {"n": n, "diff": None, "se": None, "z": None, "drift": False}
    mu = sum(ds) / n
    sd = math.sqrt(sum((x - mu) ** 2 for x in ds) / (n - 1))
    se = sd / math.sqrt(n)
    z = mu / se if se > 0 else (0.0 if mu == 0 else math.copysign(math.inf, mu))
    return {"n": n, "diff": round(mu, 4), "se": round(se, 4), "z": round(z, 2), "drift": abs(z) > DRIFT_Z}


def confirm(run, saved_inc: list[dict], guard: bool) -> dict:
    """run() -> (winner's fresh runs, incumbent's fresh runs), run side by side by the caller."""
    w, r = run()
    ws, rs = summary(w), summary(r)
    return {"keep": bool(w and r) and keeps(ws, rs, guard), "winner": ws, "incumbent": rs,
            "drift": drift(r, saved_inc), "_winner_runs": w}


def revision_passes(rev: list[dict], ref: list[dict], rolls: int, guard: bool) -> dict:
    """A refine revision against the winner's fresh runs: its margin must exceed the K=1 null (b4_nullcal)."""
    from baselines import b4_nullcal as NC
    need = NC.threshold(ref, 1, rolls, halving=False, arms=rev)
    a, b = summary(rev), summary(ref)
    ok = bool(rev and ref) and a["score"] - b["score"] > need and not (guard and a["solve"] < b["solve"])
    return {"pass": ok, "score": a["score"], "solve": a["solve"], "n": a["n"], "ref": b, "need": need}


def public(log: dict) -> dict:
    return {k: v for k, v in log.items() if not k.startswith("_")}
