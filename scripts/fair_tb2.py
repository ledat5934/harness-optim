"""Fair TB2 test re-measurement on B's machine, read as pre-registered in collab B-0110 (test numbers only: nothing
here changes any method).

  python scripts/fair_tb2.py [--b-dir results/tb2mid_luna6lowB] [--a-dir <dir with A's records>]
      [--rolls 11-15] [--arm b4v17] [--ref h0]

Primary: per-task full-solve share over B's interleaved rolls, arm vs ref, paired permutation (sign flip per task,
two-sided) over the test tasks, with a bootstrap 95% CI of the mean difference.
Secondary 1: pooled over machines: per task, the mean of A's difference (A's rolls 1-5) and B's difference.
Secondary 2: drift: B's ref rolls 1-5 against B's interleaved ref rolls.
Secondary 3: tokens and executed steps per task, both arms.
Errors: a run whose infrastructure failed is left out; the arm's own errors (its harness raised) count as failures,
as in the earlier tables (scripts/paired_perm.py), and the launcher's second pass does not undo them (the first valid
draw decides). Both conventions are printed.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def by_roll(recs: list[dict], prefix: str, rolls) -> dict[int, list[dict]]:
    """{roll: records} of run tags `<prefix>_test_r<roll>` for the rolls asked."""
    out: dict[int, list[dict]] = defaultdict(list)
    for r in recs:
        tag = r.get("run_tag", "")
        if tag.startswith(prefix + "_test_r"):
            try:
                k = int(tag.rsplit("_r", 1)[1])
            except ValueError:
                continue
            if k in rolls:
                out[k].append(r)
    return out


INFRA = ("LLMError", "RuntimeError: docker", "RuntimeError: copy tests", "BudgetExceeded")


def infra(r: dict) -> bool:
    """An infrastructure failure (the model service, docker, the budget), not something the harness did."""
    return bool(r.get("error")) and str(r["error"]).startswith(INFRA)


def share(runs: dict[int, list[dict]], err_fail: bool) -> dict[str, float]:
    """Per task, the share of rolls fully solved. Per roll and task the first valid draw decides: infrastructure
    failures are left out (the launcher's second pass draws again), and with `err_fail` an error the harness raised
    is a failure that a later draw does not undo; without it every error record is left out."""
    first: dict[tuple, bool] = {}
    for k, rs in runs.items():
        for r in rs:
            key = (k, r["task_id"])
            if key in first or infra(r) or (r.get("error") and not err_fail):
                continue
            first[key] = bool(r.get("success")) and not r.get("error")
    s: dict[str, list[bool]] = defaultdict(list)
    for (k, t), ok in first.items():
        s[t].append(ok)
    return {t: sum(v) / len(v) for t, v in s.items() if v}


def perm(ds: list[float], n: int = 20000, seed: int = 0) -> tuple[float, float, tuple[float, float]]:
    """(mean difference, two-sided sign-flip p, bootstrap 95% CI)."""
    if not ds:
        return 0.0, 1.0, (0.0, 0.0)
    rng = random.Random(seed)
    obs = sum(ds) / len(ds)
    hit = sum(1 for _ in range(n)
              if abs(sum(x if rng.random() < .5 else -x for x in ds) / len(ds)) >= abs(obs) - 1e-12)
    bs = sorted(sum(rng.choice(ds) for _ in ds) / len(ds) for _ in range(5000))
    return obs, (hit + 1) / (n + 1), (bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs)) - 1])


def diffs(a: dict[str, float], b: dict[str, float]) -> dict[str, float]:
    return {t: a[t] - b[t] for t in a if t in b}


def cost(runs: dict[int, list[dict]]) -> tuple[float, float, int]:
    rs = [r for v in runs.values() for r in v if not r.get("error")]
    if not rs:
        return 0.0, 0.0, 0
    return (sum(r.get("tokens") or 0 for r in rs) / len(rs), sum(r.get("steps") or 0 for r in rs) / len(rs), len(rs))


def line(name: str, ds: dict[str, float]) -> str:
    m, p, (lo, hi) = perm(list(ds.values()))
    return f"{name}: {100 * m:+.1f} pts (p={p:.3f}; CI {100 * lo:+.1f}..{100 * hi:+.1f}) over {len(ds)} tasks"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b-dir", default="results/tb2mid_luna6lowB")
    ap.add_argument("--a-dir", default=None, help="A's TB2 records (rerun_*.jsonl, h0_*.jsonl, the B4 run's jsonl)")
    ap.add_argument("--a-b4-run", default="b4tb2v8", help="A's pipeline run whose own test roll is v17's roll 1")
    ap.add_argument("--arm-hash", default="5dd4d1b4cfcc", help="tree hash of the arm's harness in that run")
    ap.add_argument("--rolls", default="11-15")
    ap.add_argument("--arm", default="b4v17")
    ap.add_argument("--ref", default="h0")
    a = ap.parse_args(argv)
    lo, hi = (int(x) for x in a.rolls.split("-"))
    rolls = set(range(lo, hi + 1))
    bdir = Path(a.b_dir)
    brr = load(bdir / "rerun_terminal_bench2.jsonl")
    arm_b = by_roll(brr, f"{a.arm}_terminal_bench2", rolls)
    ref_b = by_roll(brr, f"{a.ref}_terminal_bench2", rolls)
    print(f"B rolls {sorted(rolls)}: {a.arm} {sorted(arm_b)} ({sum(map(len, arm_b.values()))} runs), "
          f"{a.ref} {sorted(ref_b)} ({sum(map(len, ref_b.values()))} runs)")
    for err_fail, label in ((True, "arm errors = failures"), (False, "errors left out")):
        db = diffs(share(arm_b, err_fail), share(ref_b, False))
        print(" primary [" + label + "] " + line(f"{a.arm} - {a.ref}", db))
    ta, sa, na = cost(arm_b)
    tr, sr, nr = cost(ref_b)
    print(f" cost: {a.arm} {ta / 1e3:.0f}k tokens, {sa:.1f} steps per run (n={na}); "
          f"{a.ref} {tr / 1e3:.0f}k, {sr:.1f} (n={nr})")
    ref_old = by_roll(load(bdir / "h0_terminal_bench2.jsonl"), "h0_terminal_bench2", set(range(1, 6)))
    if ref_old and a.ref == "h0":
        print(" drift " + line("H0 rolls 11-15 - H0 rolls 1-5", diffs(share(ref_b, False), share(ref_old, False))))
    if a.a_dir:
        adir = Path(a.a_dir)
        arr = load(adir / "rerun_terminal_bench2.jsonl")
        arm_a = by_roll(arr, f"{a.arm}_terminal_bench2", set(range(2, 6)))
        own = [r for r in load(adir / f"{a.a_b4_run}_terminal_bench2.jsonl")
               if r.get("split") == "test" and r.get("run_tag") == f"{a.a_b4_run}_terminal_bench2_test"
               and r.get("root_hash") == a.arm_hash]
        if own:
            arm_a[1] = own
        ref_a = by_roll(load(adir / "h0_terminal_bench2.jsonl") + arr, "h0_terminal_bench2", set(range(1, 6)))
        da = diffs(share(arm_a, True), share(ref_a, False))
        db = diffs(share(arm_b, True), share(ref_b, False))
        print(" machine A " + line(f"{a.arm} - {a.ref} (A rolls {sorted(arm_a)} / {sorted(ref_a)})", da))
        pooled = {t: (da[t] + db[t]) / 2 for t in da if t in db}
        print(" pooled " + line("mean of A and B differences", pooled))

if __name__ == "__main__":
    main()
