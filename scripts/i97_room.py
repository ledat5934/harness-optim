"""I-97, zero-token room on stored TRAIN and VALIDATION runs: would several drafts of the same task, compared before anything is changed, raise the share solved?

  python scripts/i97_room.py BENCH

Independent runs of one harness on one task stand in for drafts. Three numbers per harness, for groups of 3 runs (all groups of 3 of a task, mean over tasks):
one run; the majority is right (wrong runs all agree with each other: the worst case); at least two agree on the right result or, if wrong runs never agree,
two right ones suffice (the same number), and any right one could be picked (the ceiling of a perfect chooser). My own probe, aggregate numbers only."""
from __future__ import annotations

import collections
import itertools
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i83_run as Z  # noqa: E402

C, I = Z.C, Z.I


def room(rows, k=3):
    by = collections.defaultdict(list)
    for r in rows:
        by[r["task_id"]].append(bool(r["success"]))
    by = {t: v for t, v in by.items() if len(v) >= k}
    if not by:
        return None
    m = lambda f: sum(sum(map(f, g)) / len(g) for g in (list(itertools.combinations(v, k)) for v in by.values())) / len(by)
    p = [sum(v) / len(v) for v in by.values()]
    return {"tasks": len(by), "runs": sum(map(len, by.values())), "one": m(lambda g: sum(g) / k), "majority": m(lambda g: sum(g) * 2 > k), "any": m(any),
            "always": sum(x == 1 for x in p), "never": sum(x == 0 for x in p), "mixed, mostly right": sum(.5 < x < 1 for x in p), "mixed, mostly wrong": sum(0 < x <= .5 for x in p)}


if __name__ == "__main__":
    bench = sys.argv[1]
    for name, ids, get in (("train", C.protocol_tasks(bench, Z.CFG[bench])["train"][1][:I.N_TRAIN], Z.stored), ("val", C.protocol_tasks(bench, Z.CFG[bench])["val"][1], Z.stored_val)):
        by = collections.defaultdict(list)
        for host, r in get(bench, set(ids)):
            by[host].append(r)
        for host, rows in by.items():
            x = room(rows)
            if x:
                print(name, host or "on the way", {a: round(b, 3) for a, b in x.items()}, flush=True)
    os._exit(0)
