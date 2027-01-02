"""Description of finished confirmations, no test and no choice (docs/ideas_backlog.md, round 52, points 5 and 6).

  python scripts/i82_report.py answers BENCH    right / wrong / no answer of every version of the joint confirmation, and the score when a wrong answer costs
  python scripts/i82_report.py last BENCH       the same for the confirmation of the last step (I-77), run by run on stored runs
  python scripts/i82_report.py budget BENCH     on the 150 questions of I-69: the harnesses found by one agent that edits the whole harness and is judged by
                                                complete runs, next to H0 with the laboratories' parts; with the tokens each search spent on runs
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i80_rejudge as J  # noqa: E402
import i82_merge as Z  # noqa: E402

COSTS = (0, .5, 1)  # points a wrong answer costs


def runs(rows, stage):
    """[(version, task, right, text handed in)]: every run as it was, and with the last step where `stage` has its row"""
    out = []
    for r in rows:
        c = Z.A.case(r, "finish")
        text, x = c["draft"] if c else "", stage.get(r["trajectory_path"])
        out.append((r["method"], r["task_id"], bool(r["success"]), text))
        if stage:
            out.append((r["method"] + Z.STEP, r["task_id"], x["ok"] if x else bool(r["success"]), x["text"] if x else text))
    return out


def groups(rs, commits):
    """version -> task -> [group]; a right answer is right whatever the reader of the text says"""
    v = collections.defaultdict(lambda: collections.defaultdict(list))
    for m, t, ok, text in rs:
        v[m][t].append("right" if ok else "none" if not text.strip() or commits[text] == "NONE" else "wrong")
    return v


def ask(texts, f, client):
    """Does the text give a final answer? Asked once per text (the question of scripts/i80_rejudge.py)."""
    h, lock = lambda s: hashlib.sha256(s.encode()).hexdigest()[:16], threading.Lock()
    have = {r["h"]: r["v"] for r in Z.I.rows_of(f)}

    def one(s):
        v = J.commits(client, s)
        with lock, open(f, "a") as o:
            have[h(s)] = v
            o.write(json.dumps({"h": h(s), "v": v}) + "\n")
    with ThreadPoolExecutor(20) as ex:
        list(ex.map(one, [s for s in dict.fromkeys(texts) if s.strip() and h(s) not in have]))
    return {s: have.get(h(s), "NONE") for s in texts}


def show(v, ref):
    share = lambda x, g: sum(y.count(g) / len(y) for y in x.values()) / len(x)
    print("version | right | wrong | no answer | right among answered | " + " | ".join(f"wrong costs {c}: gain over {ref} (95%)" for c in COSTS))
    for m, x in v.items():
        r, w, n = (share(x, g) for g in ("right", "wrong", "none"))
        cells = []
        for c in COSTS:
            worth = lambda y: (y.count("right") - c * y.count("wrong")) / len(y)
            d, rng = [worth(x[t]) - worth(v[ref][t]) for t in x], random.Random(0)
            bs = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(5000))
            cells.append(f"{sum(d) / len(d):+.1%} ({bs[125]:+.1%} to {bs[4874]:+.1%})" if m != ref else "")
        print(f"{m} | {r:.1%} | {w:.1%} | {n:.1%} | {r / max(1e-9, r + w):.1%} | " + " | ".join(cells))


def stage_rows(f, code=None):
    h = hashlib.sha256(code.encode()).hexdigest()[:12] if code else None
    return {r["key"]: r for r in Z.I.rows_of(f) if h in (None, r["code"])}


def answers(bench):
    f, step = Z.confirm_file(bench), Z.parts(bench)[2]
    rs = runs(Z.M.clean(Z.I.rows_of(f)).values(), stage_rows(f.with_name("answer.jsonl"), step) if step else {})
    show(groups(rs, ask([x[3] for x in rs], Z.WS / bench / "commits.jsonl", Z.I.Meter(Z.I.MODEL))), Z.REF)


def last(bench):
    stage = stage_rows(Z.K.WS / bench / "confirm.jsonl")
    for m, rows in Z.K.stored_confirm(bench)[1].items():
        rs = runs(rows, stage)
        show(groups(rs, ask([x[3] for x in rs], Z.WS / bench / "commits.jsonl", Z.I.Meter(Z.I.MODEL))), m)


def budget(bench):
    old = Z.I.rows_of(Z.C.ROOT / "results/i69" / bench / "confirm.jsonl")
    ids = {r["task_id"] for r in old}
    v = Z.verdicts(bench, Z.confirm_file(bench), Z.parts(bench)[2], Z.I.Meter(Z.I.MODEL))
    print(f"{len(ids)} questions; the first block ran on 2026-12-23, the second in the joint confirmation")
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in old:
        by[r["method"]][r["task_id"]].append(bool(r["success"]))
    for m, x in by.items():
        f = Z.C.ROOT / "results/i69" / bench / m / "runs.jsonl"
        spent = sum(r.get("tokens") or 0 for r in Z.I.rows_of(f)) if f.exists() else 0
        print(f"  {m}: {Z.solved(x):.1%}" + (f"; its search spent {spent / 1e6:.0f}M tokens on runs" if spent else ""))
    for m, x in v.items():
        print(f"  {m}: {Z.solved({t: y for t, y in x.items() if t in ids}):.1%}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (Z.WS / bench).mkdir(parents=True, exist_ok=True)
    {"answers": answers, "last": last, "budget": budget}[cmd](bench)
    os._exit(0)
