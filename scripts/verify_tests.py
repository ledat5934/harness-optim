"""Recompute a benchmark's multi-roll test comparison (docs/luna_results.md section 38) from the committed records
alone: no `runs/` directory is needed, the final B4 root is named on the command line (a suffix of its path).

Same statistic as scripts/paired_perm.py: per task, d = share_B4 - share_X (solve share averaged over the rolls),
statistic = mean d, two-sided sign-flip p (exchangeable labels within a task). An error record counts as a failure
for B4 (a harness-caused error, as section 37.8) and is skipped for the baselines, as paired_perm.py does. Prints
numbers only: no task content.

    python3 scripts/verify_tests.py <results dir> <bench> <b4 tag> <final root suffix> <b4 rerun name>
    e.g. python3 scripts/verify_tests.py results/tb2mid terminal_bench2 b4tb2v8 roots/c6_rev_a3 b4v17
"""
from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def share(runs: list[list[dict]], err_fail: bool) -> dict:
    """task -> solve share over the rolls. An error record is a failure when `err_fail`, else it is skipped."""
    s = defaultdict(list)
    for run in runs:
        for r in run:
            if r.get("error") and not err_fail:
                continue
            s[str(r["task_id"])].append(bool(r.get("success")) and not r.get("error"))
    return {t: sum(v) / len(v) for t, v in s.items()}


def paired(b4: dict, other: dict, draws: int = 20000, seed: int = 0) -> dict:
    """Mean per-task difference (in points), two-sided sign-flip p, and the tasks each side does better on."""
    ds = [b4[t] - other[t] for t in b4 if t in other]
    if not ds:
        return {"diff": 0.0, "p": 1.0, "n": 0, "better": 0, "worse": 0}
    obs = sum(ds) / len(ds)
    rng = random.Random(seed)
    hit = sum(abs(sum(x if rng.random() < .5 else -x for x in ds) / len(ds)) >= abs(obs) - 1e-12 for _ in range(draws))
    return {"diff": 100 * obs, "p": hit / draws, "n": len(ds), "better": sum(x > 0 for x in ds),
            "worse": sum(x < 0 for x in ds)}


def roll_rates(runs: list[list[dict]]) -> list[float]:
    return [100 * sum(bool(r.get("success")) and not r.get("error") for r in run) / max(1, len(run)) for run in runs]


def main(argv=None) -> int:
    import multi_run_compare as M
    d, bench, b4, suffix, rr = (argv or sys.argv[1:])[:5]
    d = Path(d)
    recs = [json.loads(line) for line in open(d / f"{b4}_{bench}.jsonl") if line.strip()]
    roots = {r.get("root") for r in recs if r.get("phase") == "test" and str(r.get("root", "")).endswith(suffix)}
    if len(roots) != 1:
        print(f"the suffix names {len(roots)} test roots, not one")
        return 1
    fin = roots.pop()
    runs = M.runs_of(d, bench, fin, b4, rr, None)
    runs["B4"][0] = [r for r in recs if r.get("root") == fin and r.get("phase") == "test"]  # errors kept: failures
    for m, rs in runs.items():
        rates = roll_rates(rs)
        print(f"{bench} {m}: {len(rs)} rolls of {[len(x) for x in rs]} tasks; solve per roll "
              f"{[round(x, 1) for x in rates]}; mean {sum(rates) / max(1, len(rates)):.1f}%")
    b = share(runs["B4"], True)
    for m in ("H0", "B1", "B2", "B3"):
        o = paired(b, share(runs[m], False))
        print(f"  B4 - {m}: {o['diff']:+.1f} points over {o['n']} tasks, sign-flip p {o['p']:.3f}, "
              f"tasks B4 better/worse {o['better']}/{o['worse']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
