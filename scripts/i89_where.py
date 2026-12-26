"""Where the complete runs of I-89 on the 45 unseen questions (training and validation, never test) still lose: was an evidence document named in
a result, did the reference answer stand in the text the model read, was the answer right. Prints shares only.

  python scripts/i89_where.py BENCH [runs.jsonl of another laboratory, for example results/i92/BENCH/L/unseen.jsonl]
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]


def look(path, evidence, answer) -> dict:
    """What one stored run saw."""
    from baselines.b4_milestone import norm
    met = seen = False
    tools = collections.Counter()
    for e in json.loads(Path(path).read_text())["events"]:
        if e["type"] != "step":
            continue
        o = str(e.get("observation") or "")
        tools[e["tool"]] += 1
        met |= bool(set(re.findall(r'"docid": "([^"]+)"', o)) & evidence)
        seen |= bool(norm(answer)) and norm(answer) in norm(o)
    return {"met": met, "seen": seen, **{t: tools[t] for t in ("search", "get_document")}}


def main(bench, runs=None):
    import i76_run as R
    from baselines import common as C
    from baselines.b4_oracle import bcp_refs
    ids = R.unseen_ids(bench)
    ev, ref = {t: set(x["evidence"]) for t, x in bcp_refs(ids).items()}, C.adapter(bench).references(ids)
    arms = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in map(json.loads, open(runs or ROOT / "results" / "i89" / bench / "L" / "runs.jsonl")):
        if r.get("error"):
            continue
        arms[r.get("cand") or r["method"]][r["task_id"]].append({**look(r["trajectory_path"], ev[r["task_id"]], ref[r["task_id"]]), "ok": bool(r["success"])})
    mean = lambda x: sum(x) / len(x) if x else float("nan")
    over = lambda a, f: mean([mean([f(x) for x in v]) for v in a.values()])  # means over questions
    for name, a in arms.items():
        runs = [x for v in a.values() for x in v]
        part = {}
        for k, f in {"no evidence": lambda x: not x["met"], "evidence, answer not in the text": lambda x: x["met"] and not x["seen"],
                     "evidence and answer in the text": lambda x: x["met"] and x["seen"]}.items():
            s = [x for x in runs if f(x)]
            part[k] = f"{len(s) / len(runs):.1%} of runs, {mean([x['ok'] for x in s]):.1%} right"
        print(f"{name}: right {over(a, lambda x: x['ok']):.1%}, evidence {over(a, lambda x: x['met']):.1%}, answer in the text {over(a, lambda x: x['seen']):.1%}; "
              f"searches {over(a, lambda x: x['search']):.1f}, documents opened {over(a, lambda x: x['get_document']):.1f}")
        for k, v in part.items():
            print(f"    {k}: {v}")
        some = [t for t, v in a.items() if any(x["ok"] for x in v)]
        print(f"    questions right at least once {len(some)}, in every run {sum(all(x['ok'] for x in v) for v in a.values())}, of {len(a)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
    sys.stdout.flush()
    import os
    os._exit(0)
