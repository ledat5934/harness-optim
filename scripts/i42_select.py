"""I-42 step 2 (offline): can a chooser that reads only the task statement pick a better harness version per task
than one best version for all tasks?

Leave-one-group-out on val: the chooser learns from the other tasks' saved runs (all rolls), picks a version for the
held-out task from its statement alone, and is scored on the held-out task's saved runs of that version.
Groups: AppWorld tasks of one scenario form one group (so no sibling of a held-out task is seen); elsewhere one task.
Nothing from task statements or task ids is printed.

usage: i42_select.py RESULTS.jsonl H0.jsonl|- SPLIT   ("-": records written by scripts/i42_runs.py, reference = "default")
"""
import json, re, sys, math, random, collections, statistics as st
exec(open(__import__("pathlib").Path(__file__).with_name("i42_oracle.py")).read().split("tasks = sorted(val_tasks)")[0])
tasks = sorted(val_tasks)
arms = [a for a in runs if all(len(runs[a][t]) >= 2 for t in tasks)]
REF = "H0" if "H0" in arms else ("default" if "default" in arms else None)  # i42 runs: the default version

# task statements (read from saved trajectories; never printed)
text = {}
for l in open(H0F if H0F != "-" else RES):
    r = json.loads(l)
    if r["task_id"] in val_tasks and r["task_id"] not in text and r.get("trajectory_path"):
        try:
            ev = json.load(open(r["trajectory_path"]))["events"]
            text[r["task_id"]] = next((e.get("instruction") or "" for e in ev if e.get("type") == "task"), "")
        except Exception:
            pass
WORD = re.compile(r"[a-z][a-z0-9_]{2,}")
toks = {t: collections.Counter(WORD.findall(text.get(t, "").lower())) for t in tasks}
df = collections.Counter(w for t in tasks for w in toks[t])
N = len(tasks)


def vec(t):
    v = {w: (1 + math.log(c)) * math.log((N + 1) / (df[w] + 0.5)) for w, c in toks[t].items()}
    n = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {w: x / n for w, x in v.items()}


V = {t: vec(t) for t in tasks}


def cos(a, b):
    return sum(x * V[b].get(w, 0.0) for w, x in V[a].items())


group = {t: (t.split("_")[0] if "appworld" in RES else t) for t in tasks}
groups = sorted(set(group.values()))
mean = lambda xs: sum(xs) / len(xs) if xs else 0.0
am = lambda a, t: mean([x[1] for x in runs[a][t]])
print(f"val tasks={len(tasks)} groups={len(groups)} versions={len(arms)} statements found={sum(1 for t in tasks if text.get(t))}")

results = collections.defaultdict(dict)  # chooser -> task -> score
for g in groups:
    held = [t for t in tasks if group[t] == g]
    train = [t for t in tasks if group[t] != g]
    single = max(arms, key=lambda a: mean([am(a, t) for t in train]))
    for t in held:
        results[REF or "H0"][t] = am(REF, t) if REF else float("nan")
        results["single_best"][t] = am(single, t)
        sims = sorted(train, key=lambda u: -cos(t, u))
        for k in (3, 5, 8):
            nb = sims[:k]
            w = {u: max(cos(t, u), 1e-6) for u in nb}
            sc = {a: sum(w[u] * am(a, u) for u in nb) / sum(w.values()) for a in arms}
            best = max(arms, key=lambda a: sc[a])
            results[f"text_knn{k}"][t] = am(best, t)
            # cautious: switch away from the single best only if the neighbours favour another version clearly
            alt = best if sc[best] - sc[single] >= 0.25 else single
            results[f"text_knn{k}_cautious"][t] = am(alt, t)

rng = random.Random(0)
base = results["single_best"]
print(f"{'chooser':24s} mean   minus single_best [95% bootstrap over groups]")
for name, d in results.items():
    m = mean(list(d.values()))
    diffs = {g: mean([d[t] - base[t] for t in tasks if group[t] == g]) for g in groups}
    bs = sorted(mean([diffs[rng.choice(groups)] for _ in groups]) for _ in range(2000))
    print(f"{name:24s} {m:.3f}  {mean(list(diffs.values())):+.3f} [{bs[50]:+.3f}..{bs[1949]:+.3f}]")

# --- roll-split check (no leave-one-out argmax artefact): choose on one roll per (version, task), score on the rest.
# The single best is chosen on roll A of ALL tasks (including the held-out one: this favours it); the text chooser
# sees roll A of other groups only.
print("roll-split check (300 random splits):")
acc = collections.defaultdict(list)
for rep in range(300):
    A, B = {}, {}
    for a in arms:
        for t in tasks:
            rs = list(runs[a][t]); rng.shuffle(rs)
            A[a, t], B[a, t] = rs[0][1], mean([x[1] for x in rs[1:]])
    single = max(arms, key=lambda a: mean([A[a, t] for t in tasks]))
    sb = mean([B[single, t] for t in tasks])
    acc["single_best"].append(sb)
    if REF:
        acc[REF].append(mean([B[REF, t] for t in tasks]))
    for k in (3, 5, 8):
        got, cau = [], []
        for t in tasks:
            nb = sorted([u for u in tasks if group[u] != group[t]], key=lambda u: -cos(t, u))[:k]
            w = {u: max(cos(t, u), 1e-6) for u in nb}
            sc = {a: sum(w[u] * A[a, u] for u in nb) / sum(w.values()) for a in arms}
            best = max(arms, key=lambda a: sc[a])
            got.append(B[best, t])
            cau.append(B[best if sc[best] - sc[single] >= 0.25 else single, t])
        acc[f"text_knn{k}"].append(mean(got))
        acc[f"text_knn{k}_cautious"].append(mean(cau))
for name, v in acc.items():
    d = sorted(x - y for x, y in zip(v, acc["single_best"]))
    print(f"  {name:24s} {mean(v):.3f}  minus single_best {mean(d):+.3f} [5%..95% over splits {d[15]:+.3f}..{d[284]:+.3f}]")
