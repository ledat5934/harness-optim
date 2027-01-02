"""Could the share of passed checks guide a search on AppWorld and Terminal-Bench 2, as the milestone did on BrowseComp-Plus? Over the harness
versions the main pipeline measured on training tasks: how well does (a) the share solved and (b) the share of checks passed on one half of the
tasks predict the share solved on the other half? Checks that every stored run of a task passes say nothing and are left out. No model call,
training runs only, prints shares only.

  python scripts/i100_guide.py appworld|terminal_bench2
"""
from __future__ import annotations

import collections
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]


def checks(info: dict):
    """(passed, all) of a run"""
    t = info.get("tests")
    if t:
        n = {k: v for k, v in t.items() if isinstance(v, (int, float))}
        return n.get("passed", 0), n.get("passed", 0) + n.get("failed", 0) + n.get("error", 0) + n.get("errors", 0)
    if info.get("num_tests"):
        p = info.get("passes")
        return (len(p) if isinstance(p, list) else int(p or 0)), int(info["num_tests"])
    return None


def corr(x, y):
    mx, my = sum(x) / len(x), sum(y) / len(y)
    sx, sy = sum((a - mx) ** 2 for a in x) ** .5, sum((b - my) ** 2 for b in y) ** .5
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) if sx and sy else float("nan")


def main():
    import i83_run as R
    for bench in sys.argv[1:]:
        ids = set(R.C.protocol_tasks(bench, R.CFG[bench])["train"][1])
        got, seen = collections.defaultdict(lambda: collections.defaultdict(list)), set()
        files = [(R.TB2 if bench == "terminal_bench2" else R.MED) / f"h0_{bench}.jsonl", R.MAIN[bench][1]]
        for f in files:
            for r in R.I.rows_of(f):
                p = Path(r.get("trajectory_path") or "/none")
                if r.get("error") or r["task_id"] not in ids or not p.is_file() or str(p) in seen:
                    continue
                seen.add(str(p))
                c = checks(json.loads(p.read_text(encoding="utf-8")).get("eval_info") or {})
                if c and c[1]:
                    got[str(r.get("root") or "H0")][r["task_id"]].append((bool(r["success"]), c[0], c[1]))
        low = collections.defaultdict(lambda: 10 ** 9)
        for v in got.values():
            for t, rs in v.items():
                low[t] = min([low[t]] + [c for _, c, _ in rs])
        part = lambda t, r: (r[1] - low[t]) / (r[2] - low[t]) if r[2] > low[t] else float(r[0])
        few = 12 if bench == "terminal_bench2" else 20
        vs = {h: v for h, v in got.items() if len(v) >= few}
        runs = [(t, r) for v in vs.values() for t, rs in v.items() for r in rs]
        print(f"{bench}: {len(vs)} harness versions with at least {few} training tasks, {len(runs)} runs; solved {sum(r[0] for _, r in runs) / max(1, len(runs)):.1%}, "
              f"checks passed beyond the least of any run {sum(part(t, r) for t, r in runs) / max(1, len(runs)):.1%}; of the runs that fail, "
              f"{sum(part(t, r) >= .5 for t, r in runs if not r[0]) / max(1, sum(not r[0] for _, r in runs)):.0%} pass at least half of these")
        if len(vs) < 5:
            continue
        every, rng, out = sorted({t for v in vs.values() for t in v}), random.Random(0), collections.defaultdict(list)
        # versions were measured on different tasks: compare each run with the mean of its task over all versions
        mean = lambda x: sum(x) / len(x)
        ts = {t: [r for v in vs.values() for r in v.get(t, [])] for t in every}
        base = {t: (mean([r[0] for r in rs]), mean([part(t, r) for r in rs])) for t, rs in ts.items()}
        for _ in range(400):
            a = set(rng.sample(every, len(every) // 2))
            rows = []
            for v in vs.values():
                x = [(r[0] - base[t][0], part(t, r) - base[t][1]) for t, rs in v.items() if t in a for r in rs]
                y = [r[0] - base[t][0] for t, rs in v.items() if t not in a for r in rs]
                if len(x) >= 5 and len(y) >= 5:
                    rows.append((mean([k[0] for k in x]), mean([k[1] for k in x]), mean(y)))
            if len(rows) >= 5:
                out["solved"].append(corr([r[0] for r in rows], [r[2] for r in rows]))
                out["checks"].append(corr([r[1] for r in rows], [r[2] for r in rows]))
                out["both"].append(corr([r[0] + r[1] for r in rows], [r[2] for r in rows]))
        for k, v in out.items():
            v = sorted(x for x in v if x == x)
            print(f"   {k} on one half against solved on the other: mean correlation {mean(v):+.2f} ({v[len(v) // 20]:+.2f} to {v[-len(v) // 20]:+.2f})")


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    import os
    os._exit(0)
