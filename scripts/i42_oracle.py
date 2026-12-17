"""I-42 step 1: how much would choosing a harness version per task help, using only saved val runs (no model calls).

Arms = full val runs of harness versions a B4 pipeline built from H0 (bake-off arms) plus H0's own val runs.
Hand-written mechanisms and measuring devices are excluded (control_n*, giveup_*, end_giveup_*, end_review_*, metacog_*).
Prints per-arm means, the in-sample oracle, and an honest split-half oracle (choose on one roll, score on others).
Task ids are replaced by indices; nothing from the task text is printed.

usage: i42_oracle.py RESULTS.jsonl H0.jsonl|- SPLIT [--min-rolls 2]   ("-": records written by scripts/i42_runs.py)
"""
import json, re, sys, collections, random
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from baselines.b4_v8 import score_rec

RES, H0F, VSPLIT = sys.argv[1:4]
MINR = int(sys.argv[sys.argv.index("--min-rolls") + 1]) if "--min-rolls" in sys.argv else 2
EXCL = re.compile(r"control_n\d+|giveup_|end_review|metacog")

runs = collections.defaultdict(lambda: collections.defaultdict(list))  # arm -> task -> [(roll, score, ok)]
val_tasks = set()
for l in open(RES):
    try:
        r = json.loads(l)
    except Exception:
        continue
    if r.get("method") == "i42":  # i42_runs.py records: arm = version name, roll = roll number
        if r.get("split") != VSPLIT:
            continue
        val_tasks.add(r["task_id"])
        if not r.get("error"):
            runs[r["version"]][r["task_id"]].append((int(r["roll"]), score_rec(r), bool(r.get("success"))))
        continue
    if r.get("split") != VSPLIT or r.get("phase") != "bakeoff":
        continue
    val_tasks.add(r["task_id"])
    if r.get("error"):
        continue
    t = re.sub(r"_[0-9a-f]{8}$", "", r.get("run_tag", ""))
    t = re.sub(r"^b4\w*?_(appworld|browsecomp_plus|terminal_bench2)_", "", t)
    if EXCL.search(t):
        continue
    m = re.search(r"_bake(\d+)", t)
    roll = (int(m.group(1)), "_fresh" in t)
    arm = re.sub(r"_bake\d+|_fresh", "", t)
    runs[arm][r["task_id"]].append((roll, score_rec(r), bool(r.get("success"))))
for l in (open(H0F) if H0F != "-" else []):  # "-": no separate H0 file (i42 runs carry their own default arm)
    r = json.loads(l)
    m = re.search(r"_val_r(\d+)", r.get("run_tag", ""))
    if r.get("split") != VSPLIT or not m or r.get("error") or r["task_id"] not in val_tasks:
        continue
    runs["H0"][r["task_id"]].append((int(m.group(1)), score_rec(r), bool(r.get("success"))))

tasks = sorted(val_tasks)
arms = [a for a in runs if all(len(runs[a][t]) >= MINR for t in tasks)]
DEFAULT = "H0" if "H0" in arms else ("default" if "default" in arms else None)
print(f"val tasks={len(tasks)}  arms with >={MINR} rolls on every task={len(arms)}  (reference arm: {DEFAULT})")


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def am(a, t, k=1):
    return mean([x[k] for x in runs[a][t]])


rows = sorted(((mean([am(a, t) for t in tasks]), mean([am(a, t, 2) for t in tasks]), a) for a in arms), reverse=True)
for s, f, a in rows:
    print(f"  {a[:46]:46s} score={s:.3f} solve={f:.3f} rolls/task={min(len(runs[a][t]) for t in tasks)}")

ref = DEFAULT or rows[0][2]
print(f"reference arm: {DEFAULT if DEFAULT else 'best single arm on val (no H0 with enough rolls)'}")
orc = mean([max(am(a, t) for a in arms) for t in tasks])
print(f"ref={mean([am(ref, t) for t in tasks]):.3f}  best single (chosen on val itself)={rows[0][0]:.3f}  in-sample per-task oracle={orc:.3f}")
gain = collections.Counter(round(max(am(a, t) for a in arms) - am(ref, t), 1) for t in tasks)
print("per-task oracle gain over ref (gain: n tasks):", dict(sorted(gain.items())))

# honest split-half: per task, pick on one random roll of every arm, score the pick on that arm's other rolls.
# ties -> the reference arm (the default when unsure)
rng = random.Random(0)
res = collections.defaultdict(list)
for rep in range(300):
    pick, held = {}, {}
    for a in arms:
        for t in tasks:
            rs = list(runs[a][t])
            rng.shuffle(rs)
            pick[a, t], held[a, t] = rs[0][1], mean([x[1] for x in rs[1:]])
    sel = []
    for t in tasks:
        best = max(pick[a, t] for a in arms)
        cands = [a for a in arms if pick[a, t] == best]
        sel.append(held[ref if ref in cands else rng.choice(cands), t])
    res["per_task_choice"].append(mean(sel))
    single = max(arms, key=lambda a: (mean([pick[a, t] for t in tasks]), a == ref))
    res["single_best"].append(mean([held[single, t] for t in tasks]))
    res["ref"].append(mean([held[ref, t] for t in tasks]))
    res["per_task_minus_single"].append(res["per_task_choice"][-1] - res["single_best"][-1])
for k, v in res.items():
    v = sorted(v)
    n = len(v)
    print(f"split-half {k:22s} mean={mean(v):+.3f}  [5%..95%]=[{v[n // 20]:+.3f}..{v[n - 1 - n // 20]:+.3f}]")
