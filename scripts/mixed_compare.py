"""The pre-registered analysis of the mixed benchmark (docs/luna_results.md section 40). Run only once every method
has its 3 test rolls.

Per method and task: the share of its test runs that fully solve the task (runs with an infrastructure error are left
out; the runners re-run those). Per pair A - B: d(task) = share_A - share_B over the tasks both have. Statistic: the
equal-weight mean over the three benchmarks of the per-benchmark mean d. Null: the sign of each task's d flipped
independently; two-sided p. 95% bootstrap CI (tasks resampled within each benchmark). Prints numbers only.

  python3 scripts/mixed_compare.py            (methods whose runs exist; B4+I42b = B4 when the router kept F)
"""
from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "results" / "mixed"
BENCHES = ("appworld", "browsecomp_plus", "terminal_bench2")


def load(name: str) -> list[dict]:
    p = D / name
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def runs() -> dict[str, list[list[dict]]]:
    rr = load("rerun_mixed.jsonl")
    tag = lambda recs, t: [r for r in recs if r.get("run_tag") == t]  # noqa: E731
    out: dict[str, list[list[dict]]] = {}
    out["H0"] = [tag(rr, f"h0_mixed_test_r{k}") for k in (1, 2, 3)]
    b2 = load("b2_mixed.jsonl")
    out["B2"] = [tag(b2, "b2_mixed_test")] + [tag(rr, f"b2_mixed_test_r{k}") for k in (2, 3)]
    b4 = load("b4mix_mixed.jsonl")
    fin = json.loads((D / "runs" / "b4mix" / "mixed" / "final.json").read_text())["root"] \
        if (D / "runs" / "b4mix" / "mixed" / "final.json").exists() else None
    out["B4"] = [[r for r in b4 if r.get("phase") == "test" and r.get("root") == fin]] + \
        [tag(rr, f"b4mix_mixed_test_r{k}") for k in (2, 3)]
    i42 = D / "runs" / "b4mix" / "mixed" / "i42b.json"
    if i42.exists():
        routes = json.loads(i42.read_text()).get("routes") or {}
        out["B4+I42b"] = out["B4"] if not routes else [tag(rr, f"i42b_mixed_test_r{k}") for k in (1, 2, 3)]
    return {m: [x for x in v if x] for m, v in out.items() if any(v)}


def shares(rs: list[list[dict]]) -> dict[str, float]:
    s = defaultdict(list)
    for run in rs:
        for r in run:
            if not r.get("error"):
                s[r["task_id"]].append(bool(r.get("success")))
    return {t: sum(v) / len(v) for t, v in s.items()}


def bench_of(recs) -> dict[str, str]:
    return {r["task_id"]: r.get("benchmark") for run in recs for r in run}


def compare(a: dict, b: dict, bo: dict, rng: random.Random) -> str:
    groups = [[a[t] - b[t] for t in a if t in b and bo.get(t) == x] for x in BENCHES]
    groups = [g for g in groups if g]
    stat = lambda gs: sum(sum(g) / len(g) for g in gs) / len(gs)  # noqa: E731
    obs = stat(groups)
    n, hit = 20000, 0
    for _ in range(n):
        if abs(stat([[x if rng.random() < .5 else -x for x in g] for g in groups])) >= abs(obs) - 1e-12:
            hit += 1
    bs = sorted(stat([[rng.choice(g) for _ in g] for g in groups]) for _ in range(5000))
    per = " ".join(f"{x[:3]}={sum(g) / len(g) * 100:+.1f}" for x, g in
                   zip([x for x in BENCHES if any(bo.get(t) == x for t in a)], groups))
    return (f"{obs * 100:+.1f} pts (tasks {'/'.join(str(len(g)) for g in groups)}), two-sided p={hit / n:.4f}, "
            f"95% CI [{bs[125] * 100:+.1f}, {bs[4875] * 100:+.1f}]; per benchmark {per}")


def main() -> None:
    R = runs()
    bo = {}
    for v in R.values():
        bo.update(bench_of(v))
    S = {m: shares(v) for m, v in R.items()}
    for m, v in R.items():
        per = {x: [sum(1 for r in run if r.get("benchmark") == x and r.get("success") and not r.get("error"))
                   for run in v] for x in BENCHES}
        print(f"{m}: rolls={len(v)} solved per roll " + " ".join(f"{x[:3]}={per[x]}" for x in BENCHES) +
              f" errors={sum(1 for run in v for r in run if r.get('error'))}")
    rng = random.Random(0)
    pairs = [("B4+I42b", "B4"), ("B4+I42b", "H0"), ("B4+I42b", "B2"), ("B4", "H0"), ("B4", "B2")]
    for a, b in pairs:
        if a in S and b in S:
            print(f"{a} - {b}: {compare(S[a], S[b], bo, rng)}")


if __name__ == "__main__":
    sys.exit(main())
