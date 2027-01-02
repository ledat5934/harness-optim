"""Compare methods over several test runs of their frozen final harnesses (docs/luna_results.md §33.9).

Each method = a list of (jsonl file, record filter) sources, one per run. Per method: mean full-solve rate and mean
partial score over runs, per-run solve rates, steps and tokens. Pairwise against a reference method: per task, the
share of its runs that fully solve it (a share, so methods with different numbers of runs compare fairly);
tasks where one side's share is higher are wins/losses (two-sided sign test).
Infrastructure errors are left out (a run's missing tasks are reported).
  python scripts/multi_run_compare.py results/medium_luna6low appworld
  python scripts/multi_run_compare.py results/tb2mid terminal_bench2 b4tb2v8   (B4 result prefix, default b4v8)
  python scripts/multi_run_compare.py results/tb2mid terminal_bench2 b4tb2v8 b4v13 final_v9.json b4
      (B4 reruns tagged b4v13_*; adds a "B4-prev" row for the earlier final harness saved in final_v9.json, whose
       reruns are tagged b4_*; a 7th argument caps the runs per method, e.g. 3 for the 3-run table)
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_methods import graded  # noqa: E402


def _load(path: Path) -> list[dict]:
    out = []
    if path.exists():
        for l in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(l))
            except ValueError:
                continue
    return out


def _partial(r: dict) -> float:
    e = (r.get("extra") or {}).get("eval_info") or {}
    return e["passes"] / e["num_tests"] if e.get("num_tests") else graded(r)  # graded: unit-test counts (TB2)


def sign_p(w: int, l: int) -> float:
    n = w + l
    if not n:
        return 1.0
    k = min(w, l)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def runs_of(d: Path, bench: str, final_b4_root: str, b4: str = "b4v8", b4_rerun: str = "b4",
            prev: tuple[str, str] | None = None) -> dict[str, list[list[dict]]]:
    """method -> runs (lists of test records). The original single test run of each method first."""
    f = lambda name: _load(d / name)  # noqa: E731
    test = lambda recs, **kw: [r for r in recs if r.get("phase") == "test" and not r.get("error")  # noqa: E731
                               and all(r.get(k) == v for k, v in kw.items())]
    rr, b3e = f(f"rerun_{bench}.jsonl"), f(f"b3eval_{bench}.jsonl")
    tag = lambda recs, t: [r for r in recs if r.get("run_tag") == t and not r.get("error")]  # noqa: E731

    def rolls(recs, method):  # the extra rolls (2, 3, ...) of `method` present in `recs`, in roll order
        out_ = []
        for k in range(2, 10):
            run = tag(recs, f"{method}_{bench}_test_r{k}")
            if not run:
                break
            out_.append(run)
        return out_
    h0_new = rolls(rr, "h0")
    b4_recs = test(f(f"{b4}_{bench}.jsonl"))
    b4_first = [r for r in b4_recs if r.get("root") == final_b4_root]
    out = {
        "H0": [test(f(f"h0_{bench}.jsonl"))] + h0_new,
        "B1": [test(f(f"b1_{bench}.jsonl"))] + rolls(rr, "b1"),
        "B2": [test(f(f"b2_{bench}.jsonl"))] + h0_new,  # B2's final harness is H0 (no edit kept, no composer)
        "B3": [test(f(f"b3_{bench}.jsonl"))] + rolls(b3e, "b3"),
        "B4": [b4_first] + rolls(rr, b4_rerun),
    }
    if prev:  # an earlier B4 final harness (its own first test run + reruns), shown for reference only
        root, method = prev
        out["B4-prev"] = [[r for r in b4_recs if r.get("root") == root]] + rolls(rr, method)
    return out


def main(d: str, bench: str, b4: str = "b4v8", b4_rerun: str = "b4", prev_final: str = "",
         prev_rerun: str = "b4", max_runs: str = "9", ref: str = "B4") -> None:
    d = Path(d)
    fin = json.loads((d / "runs" / b4 / bench / "final.json").read_text())["root"]
    prev = None
    if prev_final:
        prev = (json.loads((d / "runs" / b4 / bench / prev_final).read_text())["root"], prev_rerun)
    runs = {m: rs[:int(max_runs)] for m, rs in runs_of(d, bench, fin, b4, b4_rerun, prev).items()}
    ids = sorted({r["task_id"] for rs in runs[ref] for r in rs})
    print(f"{bench}: {len(ids)} test tasks; B4 final harness {Path(fin).name}\n")
    print("| Method | Runs | Solve per run | Mean solve | Mean partial score | Steps | Tokens/task | vs " + ref +
          " (per task, " + ref + " wins/losses) |")
    print("|---|---|---|---|---|---|---|---|")
    cnt = {m: defaultdict(int) for m in runs}
    for m, rs in runs.items():
        for run in rs:
            for r in run:
                cnt[m][r["task_id"]] += bool(r.get("success"))
    for m, rs in runs.items():
        per = [sum(bool(r.get("success")) for r in run) / max(1, len(run)) for run in rs]
        allr = [r for run in rs for r in run]
        miss = [len(ids) - len({r["task_id"] for r in run}) for run in rs]
        nr, nm = len(runs[ref]), len(rs)                # compare shares of runs: cnt_ref/nr vs cnt_m/nm
        w = sum(1 for t in ids if cnt[ref][t] * nm > cnt[m][t] * nr)
        l_ = sum(1 for t in ids if cnt[ref][t] * nm < cnt[m][t] * nr)
        vs = "–" if m == ref else f"{w}/{l_} (p={sign_p(w, l_):.2f})"
        print(f"| {m} | {len(rs)}" + (f" (missing {miss})" if any(miss) else "") +
              f" | {', '.join(f'{p:.1%}' for p in per)} | {sum(per) / len(per):.1%} | "
              f"{sum(map(_partial, allr)) / max(1, len(allr)):.3f} | "
              f"{sum(r.get('steps') or 0 for r in allr) / max(1, len(allr)):.1f} | "
              f"{sum(r.get('tokens') or 0 for r in allr) / max(1, len(allr)) / 1000:.0f}k | {vs} |")


if __name__ == "__main__":
    main(*sys.argv[1:8])
