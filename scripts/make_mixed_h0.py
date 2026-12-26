"""The shared H0 evidence of the mixed benchmark, from the three benchmarks' own shared H0 runs (same H0 tree hash,
same model): train rolls 1..K and val rolls 1..V of exactly the mixed table's tasks. H0 does not depend on what a
method is trained on, so these are the runs a fresh mixed H0 would make; only missing (task, roll) pairs are run, with
the same harness, through the mixed execution path. Test records are not copied: every method's test, H0's included,
is run fresh in the same period.

  python3 scripts/make_mixed_h0.py [--val-rolls 2] [--run-missing]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from baselines import common as C  # noqa: E402

SRC = {"appworld": ROOT / "results/medium_luna6low/h0_appworld.jsonl",
       "browsecomp_plus": ROOT / "results/medium_luna6low/h0_browsecomp_plus.jsonl",
       "terminal_bench2": ROOT / "results/tb2mid/h0_terminal_bench2.jsonl"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--val-rolls", type=int, default=2)
    ap.add_argument("--run-missing", action="store_true")
    a = ap.parse_args()
    cfg = C.PROTOCOLS["mixed"]
    C.use_protocol(cfg)
    from benchmarks.mixed import adapter as M
    tasks = C.protocol_tasks("mixed", cfg)
    need = {("train", r, t) for t in tasks["train"][1] for r in range(1, cfg["k"] + 1)}
    need |= {("val", r, t) for t in tasks["val"][1] for r in range(1, a.val_rolls + 1)}
    h0 = C.tree_hash(C.H0_ROOT)
    latest = {}
    for b, f in SRC.items():
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            key = (r.get("phase"), int(r.get("roll", 1)), r["task_id"])
            if key in need and r.get("h0_hash") == h0 and M.bench_of(r["task_id"]) == b:
                latest[key] = r  # the latest record per (phase, roll, task), as load_shared keeps it
    out = C.OUT / "h0_mixed.jsonl"
    have = set()
    if out.exists():
        have = {(r.get("phase"), int(r.get("roll", 1)), r["task_id"])
                for r in map(json.loads, out.read_text(encoding="utf-8").splitlines())}
    n_new = 0
    for key in sorted(set(latest) - have, key=str):
        r = latest[key]
        C.append_jsonl(out, {**r, "sub_split": r.get("split"), "split": key[0]})
        n_new += 1
    missing = sorted(need - set(latest) - have, key=str)
    print(f"copied {n_new} H0 records; missing {len(missing)} (phase, roll) pairs: "
          f"{sorted({(p, r) for p, r, _ in missing})}")
    if missing and a.run_missing:
        import llm as llm_mod
        client = llm_mod.LLM()
        for (ph, roll) in sorted({(p, r) for p, r, _ in missing}):
            ids = [t for p, r, t in missing if (p, r) == (ph, roll)]
            print(f"running H0 {ph} roll {roll} on {len(ids)} tasks", flush=True)
            C.evaluate("mixed", ph, ids, C.H0_ROOT, client, f"h0_mixed_{ph}_r{roll}", out, workers=cfg["workers"],
                       label={"phase": ph, "roll": roll, "h0_hash": h0, "method": "h0"})


if __name__ == "__main__":
    main()
