"""Test-set comparison of every method in one results directory, paired task by task against a reference method.

Reads `<results_dir>/<prefix>_<bench>.jsonl` for each method given as `name=prefix` (default: h0, b1, b2, b3 and every
`b4*` file present) and keeps the test-phase records (`phase == "test"`, not errored). For each method it prints the
success rate, the mean graded score (fraction of unit tests passed when the benchmark reports it), mean steps and
tokens per episode, and, against the reference, the per-task wins/losses with a two-sided sign test. Tasks run more
than once on test are averaged first.

A method file can hold test records of several harnesses (a B4 run resumed after its final harness changed keeps the
earlier test records). Give `name=prefix:substr` to keep only records whose `root` contains `substr`; without it, a
file with several test roots is reported and every record counts (the last per task and roll).

Usage: python scripts/compare_methods.py <results_dir> <bench> [--ref b4v8] [name=prefix[:root_substr] ...]
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


def graded(rec: dict) -> float:
    info = (rec.get("extra") or {}).get("eval_info") or {}
    t = info.get("tests") or {}
    if isinstance(t, dict) and t:
        n = sum(int(t.get(k, 0) or 0) for k in ("passed", "failed", "error", "errors"))
        if n:
            return int(t.get("passed", 0) or 0) / n
    p, f = info.get("passes"), info.get("failures")
    p = len(p) if isinstance(p, list) else p
    f = len(f) if isinstance(f, list) else f
    if isinstance(p, (int, float)) and isinstance(f, (int, float)) and p + f > 0:
        return float(p) / (p + f)
    return 1.0 if rec.get("success") else 0.0


def load(path: Path, root: str = "") -> dict[str, list[dict]]:
    """Test records by task. A re-run of the same task and roll (an infra-error redo, a fresh pass) replaces the
    earlier record: the last one in the file counts. `root` keeps only records whose harness root contains it."""
    last: dict[tuple, dict] = {}
    roots: dict[str, int] = defaultdict(int)
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("phase") == "test" and root in str(r.get("root") or ""):
                last[(r["task_id"], r.get("roll", 1))] = r
                roots[Path(str(r.get("root") or "")).name] += 1
    if len(roots) > 1 and not root:
        print(f"note: {path.name} holds test records of {len(roots)} harnesses {dict(roots)}; "
              f"pick one with name=prefix:root_substr")
    out: dict[str, list[dict]] = defaultdict(list)
    for (t, _), r in last.items():
        if not r.get("error"):
            out[t].append(r)
    return out


def sign_p(w: int, lo: int) -> float:
    n = w + lo
    if not n:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(w, lo) + 1)) / 2 ** n)


def mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results_dir")
    ap.add_argument("bench")
    ap.add_argument("--ref", default=None, help="method name the others are paired against (default: last b4*)")
    ap.add_argument("methods", nargs="*", help="name=prefix pairs; default h0 b1 b2 b3 + every b4* file")
    a = ap.parse_args()
    d = Path(a.results_dir)
    pairs = [m.split("=", 1) for m in a.methods] if a.methods else \
        [[m, m] for m in ("h0", "b1", "b2", "b3")] + \
        [[p.name[: -len(f"_{a.bench}.jsonl")]] * 2 for p in sorted(d.glob(f"b4*_{a.bench}.jsonl"))]
    runs = {}
    for name, prefix in pairs:
        prefix, _, root = prefix.partition(":")
        f = d / f"{prefix}_{a.bench}.jsonl"
        if f.exists():
            recs = load(f, root)
            if recs:
                runs[name] = recs
    if not runs:
        raise SystemExit("no test records")
    ref = a.ref or next((n for n in reversed(list(runs)) if n.startswith("b4")), list(runs)[-1])
    print(f"{a.bench}: test, paired against {ref}")
    print(f"{'method':10s} {'n':>4s} {'success':>8s} {'graded':>7s} {'steps':>6s} {'tok/ep':>8s}   vs {ref}: W/L (p)")
    for name, recs in runs.items():
        eps = [r for rs in recs.values() for r in rs]
        per = {t: mean(bool(r.get("success")) for r in rs) for t, rs in recs.items()}
        line = (f"{name:10s} {len(per):4d} {mean(per.values()):8.3f} "
                f"{mean(mean(graded(r) for r in rs) for rs in recs.values()):7.3f} "
                f"{mean(r.get('steps') or 0 for r in eps):6.1f} {mean(r.get('tokens') or 0 for r in eps):8.0f}")
        if name != ref and ref in runs:
            rp = {t: mean(bool(r.get("success")) for r in rs) for t, rs in runs[ref].items()}
            common = set(per) & set(rp)
            w = sum(1 for t in common if rp[t] > per[t])
            lo = sum(1 for t in common if rp[t] < per[t])
            line += f"   {w}/{lo} (p={sign_p(w, lo):.2f}, n={len(common)})"
        print(line)


if __name__ == "__main__":
    main()
