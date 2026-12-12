"""B4_COST_GATE (I-26) verdicts, after the fact, on the designs a B4 run judged footprint-exactly (FEC). Reads saved
records only: val phases and forks, never test. The saved runs a design was judged on are rebuilt as the full runs
that share the root, phase, contender and split of the runs its forks branched from; a saved run with no fork counts
as untouched (the same on both sides). Trajectories, where present, give the step budget (else no cap is counted).
  python3 scripts/cost_gate_retro.py results/medium_luna6lowB/b4B5_browsecomp_plus.jsonl \
      results/medium_luna6lowB/h0_browsecomp_plus.jsonl results/medium_luna6lowB/b4B4_browsecomp_plus.jsonl
The first file holds the forks (phase "fec"); every file is searched for the saved runs.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_tail as T  # noqa: E402


def load(path: str):
    for line in open(path, encoding="utf-8"):
        if line.strip():
            yield json.loads(line)


def main(argv=None) -> int:
    files = argv or sys.argv[1:]
    saved = {}
    for f in files:
        for r in load(f):
            if r.get("trajectory_path") and not r.get("fork_of") and not str(r.get("phase") or "").startswith("test"):
                saved.setdefault(r["trajectory_path"], r)
    forks = defaultdict(list)
    for r in load(files[0]):
        if r.get("phase") == "fec" and r.get("fork_of"):
            forks[r.get("cand")].append(r)
    for cid, fs in forks.items():
        touched = {f["fork_of"] for f in fs}
        tsrc = [saved[p] for p in touched if p in saved]
        if not tsrc:
            print(f"{cid}: the saved runs it branched from are not in these files")
            continue
        key = Counter((r.get("root"), r.get("phase"), r.get("cand"), r.get("split")) for r in tsrc).most_common(1)[0][0]
        srcs = [r for r in saved.values() if (r.get("root"), r.get("phase"), r.get("cand"), r.get("split")) == key]
        dry = [{"fork_of": r["trajectory_path"], "branched": r["trajectory_path"] in touched} for r in srcs]
        g = T.judge(*T.fec_pair(srcs, dry, fs))
        print(f"{cid}: saved runs {len(srcs)}, touched {len(tsrc)}, forks {len(fs)}: {json.dumps(T.brief(g))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
