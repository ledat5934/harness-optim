"""How much can a pipeline's val stage see? Noise figures from a run's committed records (no new run).

Reads the records of one pipeline run (results/<protocol>/<tag>_<bench>.jsonl) and prints, for the split given:
  1. every harness root evaluated there: runs, tasks and solve rate, under each label it was run with (a root run
     again under a second label, such as "x" and "x:fresh", shows the same harness measured twice);
  2. the reference arm (default: the label with the most runs that starts with "incumbent"): how many of its tasks
     are always or never solved (they carry no information about a change), and the mean binomial variance;
  3. every other arm with at least --min-runs runs: its difference from the reference, paired by task, with the
     standard error over tasks, and the smallest effect seen with power 1/2 at one-sided z = 1.282 (one design
     judged) and z = 1.834 (three designs judged, Bonferroni at alpha 0.1);
  4. control forks (no design: label or run tag containing "control"): how often the outcome flips against the saved
     run's, i.e. the noise of re-running only the suffix.
Prints numbers only: no task id, instruction or trajectory content.
Usage: python3 scripts/val_noise.py results/tb2mid/b4tb2v8_terminal_bench2.jsonl [--split val] [--ref LABEL]
"""
from __future__ import annotations

import argparse
import json
import math
import statistics as st
from collections import Counter, defaultdict

Z1, Z3 = 1.282, 1.834


def load(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def arms(rows: list[dict], split: str) -> dict:
    """arm -> task -> outcomes (full runs of the split, no forks, no errors). An arm is a label on one root: two
    harnesses run under the same label are kept apart, and so are two labels of the same harness."""
    ids = {}
    a = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r.get("fork_of") or r.get("error") or r.get("split") != split:
            continue
        root = str(r.get("root", ""))
        ids.setdefault(root, len(ids))
        a[f"{r.get('cand') or r.get('method') or '?'} [root {ids[root]}]"][r.get("task_id")].append(
            float(bool(r.get("success"))))
    return a


def roots(rows: list[dict], split: str) -> dict:
    """root -> label -> [runs, solved, tasks]."""
    out = defaultdict(lambda: defaultdict(lambda: [0, 0, set()]))
    for r in rows:
        if r.get("fork_of") or r.get("error") or r.get("split") != split:
            continue
        v = out[str(r.get("root", ""))][str(r.get("cand") or r.get("method") or "?")]
        v[0] += 1
        v[1] += bool(r.get("success"))
        v[2].add(r.get("task_id"))
    return out


def rates(per_task: dict) -> dict:
    return {t: sum(v) / len(v) for t, v in per_task.items() if v}


def paired(ref: dict, other: dict) -> tuple[float, float, int]:
    """Mean over shared tasks of (other - ref) solve rate, its SE over tasks, number of tasks."""
    d = [other[t] - ref[t] for t in ref if t in other]
    if len(d) < 2:
        return (d[0] if d else 0.0), float("nan"), len(d)
    return st.mean(d), st.stdev(d) / math.sqrt(len(d)), len(d)


def flips(rows: list[dict], split: str | None) -> Counter:
    c = Counter()
    for r in rows:
        if not r.get("fork_of") or r.get("error") or (split and r.get("split") != split):
            continue
        lab = f"{r.get('cand', '')} {r.get('run_tag', '')}".lower()
        if "control" not in lab:
            continue
        c[(bool(r.get("src_success")), bool(r.get("success")))] += 1
        c["terminal"] += bool(r.get("terminal"))
    return c


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--split", default="val")
    ap.add_argument("--ref", default="")
    ap.add_argument("--min-runs", type=int, default=30)
    a = ap.parse_args(argv)
    rows = load(a.path)
    A = arms(rows, a.split)
    if not A:
        print(f"no full runs of split {a.split}")
        return 1
    print(f"== roots evaluated on {a.split} (runs, solved, tasks per label)")
    order = {}
    for r in rows:  # the root numbers of arms(): order of first appearance
        if not (r.get("fork_of") or r.get("error") or r.get("split") != a.split):
            order.setdefault(str(r.get("root", "")), len(order))
    for root, labs in sorted(roots(rows, a.split).items(), key=lambda kv: order[kv[0]]):
        cells = "; ".join(f"{lab}: {v[1]}/{v[0]} ({v[1] / v[0]:.1%}), {len(v[2])} tasks" for lab, v in labs.items())
        print(f"  root {order[root]}: {cells}")
    ref = a.ref or max((k for k in A if k.startswith("incumbent")), key=lambda k: sum(map(len, A[k].values())),
                       default=max(A, key=lambda k: sum(map(len, A[k].values()))))
    R = rates(A[ref])
    n_ref = sum(map(len, A[ref].values()))
    fixed = sum(1 for p in R.values() if p in (0.0, 1.0))
    print(f"== reference {ref}: {n_ref} runs on {len(R)} tasks, solve {st.mean(R.values()):.1%}; "
          f"{fixed}/{len(R)} tasks always or never solved; mean p(1-p) {st.mean(p * (1 - p) for p in R.values()):.3f}")
    print(f"== other arms with >= {a.min_runs} runs, paired by task against the reference")
    for k in sorted(A, key=lambda k: -sum(map(len, A[k].values()))):
        n = sum(map(len, A[k].values()))
        if k == ref or n < a.min_runs:
            continue
        m, se, nt = paired(R, rates(A[k]))
        print(f"  {k[:44]:44s} runs={n:4d} diff={m:+.3f} se={se:.3f} tasks={nt} "
              f"MDE(z={Z1})={Z1 * se:.3f} MDE(z={Z3})={Z3 * se:.3f}")
    c = flips(rows, None)
    n = sum(v for k, v in c.items() if k != "terminal")
    if n:
        sf, ss, fs, ff = c[(True, False)], c[(True, True)], c[(False, True)], c[(False, False)]
        print(f"== control forks (no design), all splits: {n}, terminal {c['terminal']}; flipped {sf + fs}/{n} "
              f"({(sf + fs) / n:.0%}): solved->failed {sf}/{sf + ss}, failed->solved {fs}/{fs + ff}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
