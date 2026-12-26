"""I-98, zero-token test before a third lap (docs/ideas_backlog.md): where does the winning index put the evidence for the queries the new loop asks?

  python scripts/i98_depth.py BENCH

Runs of I-92 on the 45 questions no session saw (3 per arm; training and validation, never test). For runs that met no evidence document: the best
rank, over the queries of the run, of any evidence document in the winning index (the tool shows ranks 1 to 5). Aggregate numbers only."""
from __future__ import annotations

import collections
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

DEPTH, CUTS = 200, ((1, 5), (6, 20), (21, 50), (51, 200))


def main(bench):
    import i76_run as R
    from baselines import b4_tool as T
    from baselines.b4_oracle import bcp_refs
    from i89_where import look
    ids = R.unseen_ids(bench)
    ev = {t: set(map(str, x["evidence"])) for t, x in bcp_refs(ids).items()}
    src = (Path(json.loads((R.WS / bench / "L" / "final.json").read_text())["root"]) / T.FILE).read_text(encoding="utf-8")
    assert T.stored(T.cache_of(src)), "the index is not on disk"
    sys.modules["__main__"].Index = T.Index  # the index was written by the tool process, whose main module is b4_tool
    tool = T.Tool(src, T.bcp_corpus(), T.cache_of(src))
    memo = {}

    def ranks(q):
        if q not in memo:
            seen = []
            for key, _ in tool.data.rank(q, 6 * DEPTH):
                d = key.rsplit("_", 1)[0]
                if d not in seen:
                    seen.append(d)
            memo[q] = {d: i for i, d in enumerate(seen[:DEPTH], 1)}
        return memo[q]
    arms = collections.defaultdict(list)
    for r in map(json.loads, open(ROOT / "results/i92" / bench / "L" / "unseen.jsonl")):
        if not r.get("error") and r["method"] in ("H0+tool", "s3t2+tool", "s1t5+tool"):
            arms[r["method"]].append(r)
    for a, rs in arms.items():
        c, n = collections.Counter(), 0
        for r in rs:
            if look(r["trajectory_path"], ev[r["task_id"]], "")["met"]:
                continue
            n += 1
            qs = [str((e.get("args") or {}).get("query") or "") for e in json.loads(Path(r["trajectory_path"]).read_text())["events"] if e["type"] == "step" and e["tool"] == "search"]
            best = min((ranks(q).get(d, 10 ** 9) for q in qs if q for d in ev[r["task_id"]]), default=10 ** 9)
            c[next((f"{lo}-{hi}" for lo, hi in CUTS if lo <= best <= hi), f"not in the first {DEPTH}")] += 1
        print(f"{a}: {n} of {len(rs)} runs met no evidence; best rank of an evidence document over the run's queries: " + ", ".join(f"{k}: {v / n:.0%}" for k, v in sorted(c.items(), key=lambda x: (x[0][0] == "n", int(re.match(r"\d+", x[0])[0]) if x[0][0] != "n" else 0))), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
    os._exit(0)
