"""Build the task table of the mixed benchmark (benchmarks/mixed/adapter.py): each benchmark's own protocol ids
(baselines.common.protocol_tasks, read in that benchmark's interpreter), interleaved per phase. Ids only; nothing of
a test task is read. Writes results/mixed/runs/tasks.json (gitignored) and prints counts only.

  python3 scripts/make_mixed_tasks.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from baselines import mixed_exec as X  # noqa: E402

SUBS = {"browsecomp_plus": "medium", "appworld": "medium", "terminal_bench2": "tb2mid"}
ORDER = ("appworld", "browsecomp_plus", "terminal_bench2")
PHASES = ("train", "val", "test")


def sub_tasks(bench: str, protocol: str) -> dict:
    code = ("import json, sys; sys.path.insert(0, %r); from baselines import common as C; "
            "print('@@' + json.dumps(C.protocol_tasks(%r, C.PROTOCOLS[%r])))" % (str(ROOT), bench, protocol))
    env = {**os.environ, **X.CHILD_ENV.get(bench, {}), "PYTHONPATH": str(ROOT)}
    p = subprocess.run([X.INTERP[bench], "-W", "ignore", "-c", code], cwd=str(ROOT), env=env, capture_output=True,
                       text=True, timeout=900)
    line = next((l for l in p.stdout.splitlines() if l.startswith("@@")), None)
    if p.returncode or line is None:
        raise SystemExit(f"{bench}: protocol tasks failed (exit {p.returncode}): {p.stderr[-800:]}")
    return {ph: {"split": s, "ids": ids} for ph, (s, ids) in json.loads(line[2:]).items()}


def main() -> None:
    subs = {b: {"protocol": p, "phases": sub_tasks(b, p)} for b, p in SUBS.items()}
    bench_of: dict[str, str] = {}
    for b, d in subs.items():
        for ph in PHASES:
            for t in d["phases"][ph]["ids"]:
                if bench_of.get(t, b) != b:
                    raise SystemExit("a task id occurs in two benchmarks: the mixed pool needs unique ids")
                bench_of[t] = b
    phases = {}
    for ph in PHASES:
        lists = [list(subs[b]["phases"][ph]["ids"]) for b in ORDER]
        out, i = [], 0
        while any(i < len(l) for l in lists):  # round robin, so a prefix of a phase holds all three benchmarks
            out += [l[i] for l in lists if i < len(l)]
            i += 1
        phases[ph] = out
    dest = ROOT / "results" / "mixed" / "runs" / "tasks.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"subs": subs, "phases": phases, "bench_of": bench_of}, indent=0), encoding="utf-8")
    for ph in PHASES:
        per = {b: len(subs[b]["phases"][ph]["ids"]) for b in ORDER}
        print(f"{ph}: {len(phases[ph])} tasks {per}")


if __name__ == "__main__":
    main()
