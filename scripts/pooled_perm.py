"""Secondary analysis (chosen after the per-benchmark tests): B4 vs each baseline pooled over the three benchmarks.
Per task d = share_B4 - share_X (same per-task shares as paired_perm.py). Statistic = equal-weight mean over the
benchmarks of the per-benchmark mean d. Null: flip the sign of each task's d independently (stratified: a task only
ever pairs with itself). Prints counts and numbers only."""
import json, sys, random
from pathlib import Path
from collections import defaultdict
sys.path.insert(0, "scripts")
import multi_run_compare as M

SETS_ALL = [("results/medium_luna6low", "browsecomp_plus", "b4v8", "b4"),
        ("results/medium_luna6low", "appworld", "b4v8g2", "b4v21g2"),
        ("results/tb2mid", "terminal_bench2", "b4tb2v8", "b4v17")]
import os
for kv in filter(None, os.environ.get("RUNS", "").split(",")):  # bench=b4tag:reruntag, e.g. appworld=b4v8i:b4v21i
    k, v = kv.split("=")
    SETS_ALL = [(s[0], s[1], *v.split(":")) if s[1] == k else s for s in SETS_ALL]
SETS = [s for s in SETS_ALL if s[1] not in os.environ.get("SKIP", "").split(",")]


def share(rs, err_fail):
    s = defaultdict(list)
    for run in rs:
        for r in run:
            if r.get("error") and not err_fail: continue
            s[r["task_id"]].append(bool(r.get("success")) and not r.get("error"))
    return {t: sum(v) / len(v) for t, v in s.items()}


per = {}
for d, bench, b4, rr in SETS:
    d = Path(d)
    fin = json.loads((d / "runs" / b4 / bench / "final.json").read_text())["root"]
    runs = M.runs_of(d, bench, fin, b4, rr, None)
    if bench == "terminal_bench2":
        recs = [json.loads(l) for l in open(d / f"{b4}_{bench}.jsonl") if l.strip()]
        runs["B4"][0] = [r for r in recs if r.get("root") == fin and r.get("phase") == "test"]
    b = share(runs["B4"], True)
    per[bench] = {m: [b[t] - o[t] for o in [share(runs[m], False)] for t in b if t in o] for m in ("H0", "B1", "B2", "B3")}

rng = random.Random(0)
for m in ("H0", "B1", "B2", "B3"):
    groups = [per[k][m] for k in per]
    obs = sum(sum(g) / len(g) for g in groups) / len(groups)
    n, hit = 20000, 0
    for _ in range(n):
        st = sum(sum(x if rng.random() < .5 else -x for x in g) / len(g) for g in groups) / len(groups)
        if st >= obs - 1e-12: hit += 1  # one-sided: B4 better
    bs = sorted(sum(sum(rng.choice(g) for _ in g) / len(g) for g in groups) / len(groups) for _ in range(5000))
    print(f"pooled B4-{m}: {obs*100:+.1f} pts (n={'/'.join(str(len(g)) for g in groups)} tasks), "
          f"one-sided p={hit/n:.4f}, two-sided p~{min(1, 2*hit/n):.4f}, 95% CI [{bs[125]*100:+.1f}, {bs[4875]*100:+.1f}]")
