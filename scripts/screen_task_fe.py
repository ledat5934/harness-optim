"""Core-round screen outcomes with task effects removed (offline, 0 runs).

The core-round outcome test counts forks that solved a task their source failed (W) against the reverse (L). A
source whose saved outcome is atypical for its task (solved by chance, or failed by chance) flips back under ANY
change: every candidate then 'wins' (or 'loses') there. With several candidates forking the same saved runs in one
round, the other candidates' forks of the same source estimate that task effect for free.

For each candidate c and source run s: d(c,s) = y(c,s) - mean over the other candidates c' of y(c',s), where y is
the fork's outcome (graded with --graded). Prints per candidate: raw W/L against the source, the mean adjusted d over
its forks, and a sign-flip p over sources. Usage: python scripts/screen_task_fe.py <records.jsonl> [--graded]
"""
import json
import random
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from baselines import b4_v8 as X  # noqa: E402


def load(path, graded):
    rows = []
    for line in open(path, encoding="utf-8"):
        x = json.loads(line)
        if x.get("phase") != "screen" or not x.get("branched") or x.get("error"):  # screen forks: training tasks
            continue
        y = X.score_rec(x) if graded else float(bool(x.get("success")))
        rows.append({"round": x.get("round"), "cand": x.get("cand"), "src": x.get("fork_of"), "y": y,
                     "src_ok": bool(x.get("src_success"))})
    return rows


def adjusted(rows):
    by = defaultdict(lambda: defaultdict(list))  # (round, src) -> cand -> ys
    for r in rows:
        by[(r["round"], r["src"])][r["cand"]].append(r["y"])
    out = defaultdict(list)  # cand -> [(d, raw)]
    for (rnd, src), cs in by.items():
        for c, ys in cs.items():
            others = [sum(v) / len(v) for c2, v in cs.items() if c2 != c]
            if not others:
                continue
            out[(rnd, c)].append(sum(ys) / len(ys) - sum(others) / len(others))
    return out


def flip_p(ds, n=20000, seed=0):
    rng = random.Random(seed)
    obs = sum(ds)
    hit = sum(1 for _ in range(n) if sum(d if rng.random() < .5 else -d for d in ds) >= obs - 1e-12)
    return hit / n


def main(path, graded):
    rows = load(path, graded)
    raw = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        k = (r["round"], r["cand"])
        raw[k][2] += 1
        if r["y"] >= 1 and not r["src_ok"]:
            raw[k][0] += 1
        if r["y"] < 1 and r["src_ok"]:
            raw[k][1] += 1
    adj = adjusted(rows)
    for k in sorted(raw, key=lambda k: (str(k[0]), str(k[1]))):
        ds = adj.get(k, [])
        m = sum(ds) / len(ds) if ds else float("nan")
        print(f"round {k[0]} {k[1]}: forks {raw[k][2]}, raw W/L {raw[k][0]}/{raw[k][1]}; shared sources {len(ds)}, "
              f"adjusted mean {m:+.3f}, sign-flip p(>=) {flip_p(ds) if ds else float('nan'):.3f}")


if __name__ == "__main__":
    main(sys.argv[1], "--graded" in sys.argv)
