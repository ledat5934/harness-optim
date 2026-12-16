"""What the committed pipeline logs say about core-round candidates (0 new runs).

    python scripts/core_yield.py [glob of logs, default results/*/logs/*.log]

1. Predictors known before any build: does the share of runs where a candidate's precondition holds, or how much
   more often it holds in failed runs, rank the candidates that end SUPPORTED (or pass the behaviour probe) above
   the others? AUC per benchmark; 0.5 is no information.
2. Yield per slot and benchmark from the final round lines (resume repeats removed): merged, not confirmed,
   dead code, ineffective.
3. Reach gap: built cover below a quarter of the precondition's share of runs.
"""
from __future__ import annotations

import ast
import collections
import glob
import re
import sys

PROP = re.compile(r"\] round (\d+) (c\d+) ([a-z_]+)/[^:]*: `([^`]*)` (up|down) .*? when=`([^`]*)` (\{.*?\})\s*$")
RES = re.compile(r"\] round (\d+) (c\d+): cover=([\d.]+) shift=(\{.*?\}) outcome=(\{.*?\}) -> (.*)$")
ROUND = re.compile(r"\[b4 ([a-z_0-9]+)\] round (\d+): (\[\(.*?\)\]) ->")


TAG = re.compile(r"\[b4 ([a-z_0-9]+)\]")


def bench_of(text: str) -> str:
    """Benchmark of a log line (its `[b4 <bench>]` tag), else of the log's name."""
    m = TAG.search(text)
    t = m.group(1) if m else text
    return next((b for k, b in (("terminal", "tb2"), ("browsecomp", "bcp"), ("appworld", "aw")) if k in t), "other")


def verdict(text: str) -> str:
    return text.split(":")[0].split(" (")[0].strip()


def probed(paths: list[str]) -> list[dict]:
    """Core candidates with their precondition statistics (proposal line) and probe verdict (result line)."""
    rows = []
    for f in paths:
        props, res = {}, {}
        for line in open(f, errors="ignore"):
            m = PROP.search(line)
            if m:
                try:
                    w = ast.literal_eval(m.group(7))
                except Exception:
                    continue
                props[(bench_of(line), int(m.group(1)), m.group(2))] = dict(
                    slot=m.group(3), dir=m.group(5), when=m.group(6), w=w)
            m = RES.search(line)
            if m:
                res[(bench_of(line), int(m.group(1)), m.group(2))] = (float(m.group(3)), verdict(m.group(6)))
        for k, (cov, v) in res.items():
            if k in props and props[k]["w"].get("n_runs"):
                rows.append(dict(bench=k[0], log=f, key=k[1:], cover=cov, v=v, **props[k]))
    return rows


def finals(paths: list[str]) -> list[dict]:
    """Final verdict of every core candidate from the round lines, each (log, round line) once."""
    seen, rows = set(), []
    for f in paths:
        for line in open(f, errors="ignore"):
            m = ROUND.search(line)
            if not m or (f, m.group(0)) in seen:
                continue
            seen.add((f, m.group(0)))
            try:
                items = ast.literal_eval(m.group(3))
            except Exception:
                continue
            rows += [dict(bench=bench_of(line), log=f, round=int(m.group(2)), cid=t[0], slot=t[1], v=t[2])
                     for t in items if len(t) >= 3]
    return rows


def kind(v: str) -> str:
    if "MERGED" in v:
        return "merged"
    if v.startswith("SUPPORTED"):
        return "supported_train"
    if v.startswith("NOT CONFIRMED"):
        return "not_confirmed"
    return verdict(v)


def auc(pos: list[float], neg: list[float]) -> float:
    if not pos or not neg:
        return float("nan")
    s = sum(1.0 if a > b else 0.5 if a == b else 0.0 for a in pos for b in neg)
    return s / (len(pos) * len(neg))


FEATS = {
    "share": lambda r: r["w"]["runs"] / max(1, r["w"]["n_runs"]),
    "fail_frac": lambda r: r["w"]["in_failed"] / max(1e-9, r["w"]["in_failed"] + r["w"]["in_success"]),
    "fail_minus_success": lambda r: r["w"]["in_failed"] - r["w"]["in_success"],
    "cover_built": lambda r: r["cover"],
}


def main(pattern: str = "results/*/logs/*.log") -> None:
    paths = sorted(glob.glob(pattern))
    rows = probed(paths)
    print(f"1. {len(rows)} probed core candidates in {len({r['log'] for r in rows})} logs")
    for target, hit in (("SUPPORTED", lambda r: r["v"].startswith("SUPPORTED")),
                        ("not INEFFECTIVE", lambda r: r["v"] != "INEFFECTIVE")):
        for b in ("tb2", "aw", "bcp", "other", "all"):
            sel = [r for r in rows if b == "all" or r["bench"] == b]
            pos, neg = [r for r in sel if hit(r)], [r for r in sel if not hit(r)]
            cells = " ".join(f"{n}={auc([g(r) for r in pos], [g(r) for r in neg]):.2f}" for n, g in FEATS.items())
            print(f"   {target:15s} {b:5s} n={len(sel):3d} pos={len(pos):3d} AUC {cells}")
    fin = finals(paths)
    print(f"2. {len(fin)} core candidates (final round lines)")
    for b in sorted({r["bench"] for r in fin}):
        c = collections.defaultdict(collections.Counter)
        for r in fin:
            if r["bench"] == b:
                c[r["slot"]][kind(r["v"])] += 1
        for s, cc in sorted(c.items()):
            n = sum(cc.values())
            print(f"   {b:5s} {s:13s} n={n:3d} merged={cc['merged']:2d} not_confirmed={cc['not_confirmed']:2d} "
                  f"supported_train={cc['supported_train']:2d} dead={cc['DEAD CODE']:2d} ineffective={cc['INEFFECTIVE']:2d}")
    gap = collections.Counter((r["bench"], r["cover"] < 0.25 * r["w"]["runs"] / r["w"]["n_runs"]) for r in rows)
    print("3. reach gap (built cover < 1/4 of the precondition's share):",
          {b: f"{gap[(b, True)]}/{gap[(b, True)] + gap[(b, False)]}" for b in sorted({k[0] for k in gap})})


if __name__ == "__main__":
    main(*sys.argv[1:2])
