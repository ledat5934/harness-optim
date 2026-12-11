"""Paired permutation test on per-task solve share (B4 vs each baseline): per task, d = share_B4 - share_X;
statistic = mean d; null: flip the sign of each task's d (exchangeable labels within a task). Also a bootstrap CI."""
import json, sys, random
from pathlib import Path
from collections import defaultdict
sys.path.insert(0, "scripts")
import multi_run_compare as M
d, bench, b4, rr = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
fin = json.loads((d / "runs" / b4 / bench / "final.json").read_text())["root"]
runs = M.runs_of(d, bench, fin, b4, rr, None)
if bench == "terminal_bench2":  # B4's harness-caused error counts as a failure
    recs = [json.loads(l) for l in open(d / f"{b4}_{bench}.jsonl") if l.strip()]
    runs["B4"][0] = [r for r in recs if r.get("root") == fin and r.get("phase") == "test"]
def share(rs, err_fail):
    s = defaultdict(list)
    for run in rs:
        for r in run:
            if r.get("error") and not err_fail: continue
            s[r["task_id"]].append(bool(r.get("success")) and not r.get("error"))
    return {t: sum(v) / len(v) for t, v in s.items()}
b = share(runs["B4"], True)
rng = random.Random(0)
for m in ("H0", "B1", "B2", "B3"):
    o = share(runs[m], False)
    ds = [b[t] - o[t] for t in b if t in o]
    obs = sum(ds) / len(ds)
    n, hit = 20000, 0
    for _ in range(n):
        if abs(sum(x if rng.random() < .5 else -x for x in ds) / len(ds)) >= abs(obs) - 1e-12: hit += 1
    bs = sorted(sum(rng.choice(ds) for _ in ds) / len(ds) for _ in range(5000))
    print(f"{bench} B4-{m}: mean diff {obs*100:+.1f} pts over {len(ds)} tasks, permutation p={hit/n:.3f}, "
          f"95% bootstrap CI [{bs[125]*100:+.1f}, {bs[4875]*100:+.1f}]")
