"""After I-89: is the room that is left in the tool or in the loop? Stored complete runs on the 45 unseen questions (never test), no model call,
aggregates only; nothing printed here goes to an agent.

  1. pooled runs: over k runs of one harness, how often one of them is right, the answer stands in what they read, the most frequent answer is right
  2. runs that never met an evidence document: where the winning tool's own ranking puts the first one, over the queries of the run

  python scripts/i89_room.py BENCH
"""
from __future__ import annotations

import collections
import itertools
import json
import os
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import i76_run as R  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines import common as C  # noqa: E402
from baselines.b4_milestone import norm  # noqa: E402
from baselines.b4_oracle import bcp_refs  # noqa: E402

DEEP, CUT = 3000, (5, 10, 20, 50, 100, 300)


def main(bench):
    ids = R.unseen_ids(bench)
    ev, ref = {t: set(map(str, x["evidence"])) for t, x in bcp_refs(ids).items()}, C.adapter(bench).references(ids)
    arms = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in map(json.loads, open(ROOT / "results" / "i89" / bench / "L" / "runs.jsonl")):
        d = json.loads(Path(r["trajectory_path"]).read_text())
        steps = [e for e in d["events"] if e["type"] == "step"]
        text = norm(" ".join(str(e.get("observation") or "") for e in steps))
        docs = {x for e in steps for x in re.findall(r'"docid": "([^"]+)"', str(e.get("observation") or ""))}
        m = re.search(r"exact answer:\s*(.+)", str((d.get("outcome") or {}).get("final_answer") or ""), re.I)
        arms[r["cand"]][r["task_id"]].append({
            "ok": bool(r["success"]), "seen": norm(ref[r["task_id"]]) in text, "met": bool(docs & ev[r["task_id"]]),
            "say": norm(m[1] if m else str((d.get("outcome") or {}).get("final_answer") or ""))[:80],
            "q": [str((e.get("args") or {}).get("query") or "") for e in steps if e["tool"] == "search"]})
    mean = lambda x: sum(x) / max(1, len(x))
    rng = random.Random(0)
    for name in ("H0", "s3t8", "s1t8"):
        for k in (1, 2, 3, 6):
            got = []
            for v in arms[name].values():
                sets = list(itertools.combinations(range(len(v)), k))
                for c in rng.sample(sets, min(15, len(sets))):
                    x = [v[i] for i in c]
                    top = collections.Counter(y["say"] for y in x if y["say"]).most_common(1)
                    vote = mean([y["ok"] for y in x if y["say"] == top[0][0]]) if top else 0
                    got.append((1 / min(15, len(sets)), any(y["ok"] for y in x), any(y["seen"] for y in x), any(y["met"] for y in x), vote))
            w = sum(g[0] for g in got)
            print(f"{name}, {k} runs: one is right {sum(g[0] * g[1] for g in got) / w:.1%}, answer read {sum(g[0] * g[2] for g in got) / w:.1%}, "
                  f"evidence met {sum(g[0] * g[3] for g in got) / w:.1%}, most frequent answer right {sum(g[0] * g[4] for g in got) / w:.1%}", flush=True)
    # the winning tool's ranking, deeper than what it shows
    src = (Path(json.loads((ROOT / "results" / "i89" / bench / "L" / "final.json").read_text())["root"]) / T.FILE).read_text()
    assert T.stored(T.cache_of(src)), "the index is not on disk"
    sys.modules["__main__"].Index = T.Index  # the stored index was written by `python -m baselines.b4_tool`
    tool = T.Tool(src, T.bcp_corpus(), T.cache_of(src))
    where, runs = {}, [(t, x) for t, v in arms["s3t8"].items() for x in v]
    for t, x in runs:
        for q in x["q"]:
            if (t, q) not in where:
                docs = list(dict.fromkeys(k.rsplit("_", 1)[0] for k, _ in tool.data.rank(q, DEEP))) if q.strip() else []
                where[t, q] = min((docs.index(d) + 1 for d in ev[t] if d in docs), default=10 ** 9)
    miss = [(t, x) for t, x in runs if not x["met"]]
    best = [min((where[t, q] for q in x["q"]), default=10 ** 9) for t, x in miss]
    print(f"{len(where)} different queries; {len(miss)} of {len(runs)} runs never met an evidence document; the best place over the queries of such a run:")
    print("   ", {f"first {k}": f"{mean([b <= k for b in best]):.0%}" for k in CUT}, flush=True)
    alone = collections.defaultdict(list)
    for (t, q), p in where.items():
        alone[t].append(p)
    print("    one query, all runs:", {f"first {k}": f"{mean([mean([p <= k for p in v]) for v in alone.values()]):.0%}" for k in CUT})
    print("    every query of all six runs of a question:", {f"first {k}": f"{mean([min(v) <= k for v in alone.values()]):.0%}" for k in CUT})


if __name__ == "__main__":
    main(sys.argv[1])
    sys.stdout.flush()
    os._exit(0)
