"""Does the counterfactual screen predict the race? (B4 v17-v19; the check Claude B proposed in collab B-0002.)

For every response that entered a signature-round race, pair its screen numbers with its race margin: the mean
graded score of its held-out rolls minus that of the reference (fresh runs of the current harness) over the same
rolls. Reads the run log (the screen line and the round's harness) and the results jsonl (per-run graded scores), so
it also covers runs made before the round record was saved to sigboost.json.

usage: python scripts/screen_vs_race.py <results dir> <benchmark> [--tag b4v8]
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import b4_v8 as X  # noqa: E402

SCREEN = re.compile(r"\[b4 (\S+)\] signature round (\d+) screen: (\{.*\})\s*$")
ROUND = re.compile(r"\[b4 (\S+)\] signature round (\d+): \{\"round\": \d+, \"harness\": \"([^\"]+)\"")
HEAD = re.compile(r"^== B4 (\S+)")


def segments(log: Path):
    """(version header, {round: harness}, {round: {cid: screen row}}) per resume segment of the log."""
    cur = ["start", {}, {}]
    out = [cur]
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        m = HEAD.match(line)
        if m:
            cur = [m.group(1), {}, {}]
            out.append(cur)
            continue
        m = SCREEN.search(line)
        if m:
            try:
                cur[2][int(m.group(2))] = ast.literal_eval(m.group(3))
            except Exception:
                pass
            continue
        m = ROUND.search(line)
        if m:
            cur[1][int(m.group(2))] = m.group(3)
    return [s for s in out if s[2]]


def scores(jsonl: Path, tag: str, bench: str) -> dict:
    """run_tag -> graded scores of its runs (bake rolls and fresh reference rolls only)."""
    by = defaultdict(list)
    pre = f"{tag}_{bench}_"
    for line in jsonl.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            r = json.loads(line)
        except Exception:
            continue
        t = str(r.get("run_tag", ""))
        if t.startswith(pre) and re.search(r"_bake\d+(_fresh)?$", t) and not r.get("error"):
            by[t[len(pre):]].append(X.score_rec(r))
    return by


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("bench")
    ap.add_argument("--tag", default="b4v8")
    a = ap.parse_args()
    res = Path(a.results)
    by = scores(res / f"{a.tag}_{a.bench}.jsonl", a.tag, a.bench)
    rows, seen = [], set()
    for ver, harness, screens in segments(res / "logs" / f"{a.tag}_{a.bench}.log"):
        for rnd, scr in sorted(screens.items()):
            ref_name = harness.get(rnd)
            for cid, s in scr.items():
                key = (rnd, cid, json.dumps(s, sort_keys=True))
                if key in seen:  # a resume replays the same screen from its caches
                    continue
                seen.add(key)
                if not s.get("pass"):  # an id is reused across versions: only a passing row raced
                    rows.append((ver, rnd, cid, s, None, None, None))
                    continue
                rolls = {}
                for k, v in by.items():
                    m = re.fullmatch(rf"{re.escape(cid)}_a\d+_bake(\d+)", k)
                    if m:
                        rolls[int(m.group(1))] = v
                if not rolls or not ref_name:
                    rows.append((ver, rnd, cid, s, None, None, None))
                    continue
                ref = {r: by.get(f"{ref_name}_bake{r}_fresh", []) for r in rolls}
                cs = [x for r in sorted(rolls) for x in rolls[r]]
                rs = [x for r in sorted(rolls) for x in ref[r]]
                if not rs:
                    rows.append((ver, rnd, cid, s, len(rolls), None, None))
                    continue
                c, b = sum(cs) / len(cs), sum(rs) / len(rs)
                rows.append((ver, rnd, cid, s, len(rolls), round(c, 4), round(c - b, 4)))
    print("version | round | id | screen (W/L, delta, se) | pass | race rolls | race score | margin vs reference")
    for ver, rnd, cid, s, n, c, m in rows:
        sc = f"{s.get('W')}/{s.get('L')}" + (f", {s['delta']:+.1f}, {s.get('se', 0):.1f}" if "delta" in s else
                                              f", net {s.get('net')}")
        print(f"{ver} | {rnd} | {cid} | {sc} | {s.get('pass')} | {n or '-'} | {c if c is not None else '-'} | "
              f"{m if m is not None else '-'}")
    raced = [(s.get("delta", s.get("net")), m) for _, _, _, s, _, _, m in rows if m is not None]
    if len(raced) >= 3:
        def rank(v):
            o = sorted(range(len(v)), key=lambda i: v[i])
            r = [0.0] * len(v)
            for k, i in enumerate(o):
                r[i] = k
            return r
        x, y = rank([p[0] for p in raced]), rank([p[1] for p in raced])
        n = len(raced)
        mx, my = sum(x) / n, sum(y) / n
        num = sum((a - mx) * (b - my) for a, b in zip(x, y))
        den = (sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)) ** 0.5
        print(f"raced responses: {n}; Spearman(screen, race margin) = {num / den if den else 0:.2f}")


if __name__ == "__main__":
    main()
