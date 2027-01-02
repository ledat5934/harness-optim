"""I-99, the test before anything is built: do the loops the pipeline has found lose at different places, so that one program could have the
strengths of two? Uses the merge step's stored runs on the 45 unseen questions (training and validation, never test); no model call; prints
shares only.

  python scripts/i99_cross.py BENCH

A loop that meets evidence only on easy questions looks good at concluding, so conclusions are compared on the same questions only.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]


def main(bench):
    import random

    import i76_run as R
    import i89_where as W
    from baselines import common as C
    from baselines.b4_oracle import bcp_refs
    ids, d = R.unseen_ids(bench), ROOT / "results" / "i82" / bench
    ev, ref = {t: set(x["evidence"]) for t, x in bcp_refs(ids).items()}, C.adapter(bench).references(ids)
    arms = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in map(json.loads, open(d / "unseen.jsonl")):
        if r.get("error") or r["task_id"] not in ev:
            continue
        arms[r["method"]][r["task_id"]].append({**W.look(r["trajectory_path"], ev[r["task_id"]], ref[r["task_id"]]), "ok": bool(r["success"])})
    mean, rng = lambda x: sum(x) / len(x) if x else float("nan"), random.Random(0)

    def pair(a, b, given, what):
        """`what` in the runs that `given` holds for, on the questions where both have such runs"""
        A, B = ({t: mean([x[what] for x in v if given(x)]) for t, v in arms[m].items() if any(map(given, v))} for m in (a, b))
        ts = sorted(set(A) & set(B))
        diff = [B[t] - A[t] for t in ts]
        bs = sorted(mean(rng.choices(diff, k=len(diff))) for _ in range(4000))
        return f"{len(ts)} questions: {mean([A[t] for t in ts]):.1%} / {mean([B[t] for t in ts]):.1%}, difference {mean(diff):+.1%} ({bs[100]:+.1%} to {bs[3899]:+.1%})"
    for a, b in (("MR+tool", "lap2+tool"), ("current+tool", "lap2+tool"), ("H0+tool", "lap2+tool"), ("MR+tool", "current+tool")):
        print(f"{a} / {b}")
        print("   meets evidence, all questions:                ", pair(a, b, lambda x: True, "met"))
        print("   right, evidence and answer in the text:       ", pair(a, b, lambda x: x["met"] and x["seen"], "ok"))
        print("   right, evidence met but answer not in the text:", pair(a, b, lambda x: x["met"] and not x["seen"], "ok"))
    # what one program would reach that meets evidence as often as the best and concludes as the best does on the same question
    names = [a for a in arms if a.endswith("+tool")]
    best = {}
    for t in arms[names[0]]:
        best[t] = ({a: mean([x["met"] for x in arms[a][t]]) for a in names},
                   {a: mean([x["ok"] for x in arms[a][t] if x["met"]]) for a in names if any(x["met"] for x in arms[a][t])})
    print("share right", {a: f"{mean([mean([x['ok'] for x in arms[a][t]]) for t in best]):.1%}" for a in names})
    for f in names:
        for g in names:
            if f != g:
                print(f"   {f} meets the evidence, {g} concludes: {mean([r[f] * c.get(g, c.get(f, 0)) for r, c in best.values()]):.1%}")


if __name__ == "__main__":
    main(sys.argv[1])
    sys.stdout.flush()
    import os
    os._exit(0)
