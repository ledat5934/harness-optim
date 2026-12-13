"""B4 I-39 OUTCOME-PROXY (collab B-0090, A-0081): a failure-cluster behaviour that is the outcome in disguise, or that
does not separate failed from solved runs, is not a behaviour target (flag B4_OUTCOME_PROXY, default off).

Stage 0 checks a `mode:<cluster>` behaviour against the incumbent's own runs, judged blind by the same cluster judge
(b4_cluster.Clusters, cached and reused by the probes later):
  (a) OUTCOME-PROXY: Cohen's kappa between "judged present" and "the run failed" >= KAPPA (0.6, the threshold already
      written down for "two labels are one"; <= -KAPPA for a behaviour to raise), with >= MIN_N judged runs and
      >= MIN_EACH of each outcome. The probe's
      behaviour route would then be a second outcome route (b4B8: incomplete_artifact_analysis, 66/69 failed vs 11/32
      solved, kappa 0.657; both core candidates aimed at it were INEFFECTIVE / INCONCLUSIVE).
  (b) NON-DISCRIMINATIVE: the behaviour is judged present on the side the direction calls bad no more often than on
      the other side (for `down`: P(shows | failed) <= P(shows | solved)), with >= MIN_EACH failed and >= MIN_SOLVED_B
      solved runs (v8:
      unvalidated_heuristic_revision, 22/22 failed and 2/2 solved; its candidate moved 0 pairs, W1/L4).
A rejected hypothesis goes back to the proposer with what was measured (as b4_testable's stage 0). The messages state
a measured property of the target only, never how the harness should react. Counts only; no task text.
"""
from __future__ import annotations

import hashlib
import os

ON = os.environ.get("B4_OUTCOME_PROXY", "0") == "1"
KAPPA = float(os.environ.get("B4_OUTCOME_PROXY_KAPPA", "0.6"))
MIN_N, MIN_EACH = 10, 2
MIN_SOLVED_B = 4  # (b) compares against the solved runs: at least 4 of them (collab A-0082: false block 0.047 at 0.8/0.3)
SAMPLE = int(os.environ.get("B4_OUTCOME_PROXY_SAMPLE", "12"))  # judged runs per outcome at most (new judge calls)


def kappa(a: list[bool], b: list[bool]) -> float | None:
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe >= 1 else (po - pe) / (1 - pe)


def failed(x: dict) -> bool:
    return not (bool(x.get("success")) and not x.get("error"))


def sample(recs: list[dict], k: int = SAMPLE) -> list[dict]:
    """Up to k failed and k solved runs, in a fixed order (hash of the trajectory path): the runs to judge."""
    key = lambda x: hashlib.sha1(str(x.get("trajectory_path")).encode()).hexdigest()  # noqa: E731
    rs = sorted((x for x in recs if x.get("trajectory_path")), key=key)
    return [x for x in rs if failed(x)][:k] + [x for x in rs if not failed(x)][:k]


def check(pairs: list[tuple[bool, bool]], direction: str = "down") -> dict:
    """pairs: (judged present, run failed) on the incumbent's runs. Returns the counts and which rule fires."""
    sh = [s for s, _ in pairs]
    fl = [f for _, f in pairs]
    nf, ns = sum(fl), len(fl) - sum(fl)
    fs = sum(1 for s, f in pairs if s and f)
    ss = sum(1 for s, f in pairs if s and not f)
    k = kappa(sh, fl)
    # (a) for `down` the behaviour goes with failure; for `up` (a behaviour to raise) with success (A-0083)
    proxy = (len(pairs) >= MIN_N and nf >= MIN_EACH and ns >= MIN_EACH and k is not None
             and (k >= KAPPA if direction == "down" else k <= -KAPPA))
    if nf >= MIN_EACH and ns >= MIN_SOLVED_B:
        pf, ps = fs / nf, ss / ns
        nondisc = pf <= ps if direction == "down" else ps <= pf
    else:
        nondisc = False
    return {"n": len(pairs), "failed": [fs, nf], "solved": [ss, ns], "kappa": None if k is None else round(k, 3),
            "proxy": proxy, "nondisc": nondisc}


def reject(name: str, direction: str, chk: dict) -> str:
    """The proposer's repair message, or '' when the target passes."""
    (fs, nf), (ss, ns) = chk["failed"], chk["solved"]
    seen = f"judged present in {fs}/{nf} failed and {ss}/{ns} solved runs of the current harness"
    if chk["proxy"]:
        return (f"the behaviour `mode:{name}` is {seen} (agreement with the outcome: kappa {chk['kappa']:.2f}); it "
                "names how most failed runs end, so moving it is the outcome itself, not a behaviour. Target a step "
                "that precedes it")
    if chk["nondisc"]:
        side = "solved runs as in failed ones" if direction == "down" else "failed runs as in solved ones"
        return f"the behaviour `mode:{name}` is {seen}: present at least as often in {side}; it does not separate them"
    return ""
