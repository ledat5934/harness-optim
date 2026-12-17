"""I-42 specialist experiment: run named harness versions (roots a B4 pipeline built from H0) on every task of one
phase (train or val) for one roll. Resume-safe: runs already in the output without an infrastructure error are kept.

  RESULTS_SUFFIX=luna6low python scripts/i42_runs.py appworld train 1 medium name1=ROOT1 name2=ROOT2 ...

Writes results/<suffix>/i42_<bench>.jsonl with run_tag i42_<name>_<phase>_r<roll>. Nothing here changes any method;
the runs are the data the per-task chooser is learned from (train) and checked on (val). Test is not allowed here.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import common as C  # noqa: E402
import llm as llm_mod  # noqa: E402


def done_runs(out: Path, tag: str) -> dict[str, dict]:
    have = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("run_tag") == tag and not r.get("error"):
                have[r["task_id"]] = r
    return have


def main(bench: str, phase: str, roll: int, protocol: str, pairs: list[str]) -> None:
    if phase not in ("train", "val"):
        raise SystemExit("phase must be train or val")
    cfg = C.PROTOCOLS[protocol]
    C.use_protocol(cfg)
    split, ids = C.protocol_tasks(bench, cfg)[phase]
    out = C.OUT / f"i42_{bench}.jsonl"
    for pair in pairs:
        name, root = pair.split("=", 1)
        tag = f"i42_{name}_{phase}_r{roll}"
        have = done_runs(out, tag)
        new = C.evaluate(bench, split, [t for t in ids if t not in have], Path(root), llm_mod.LLM(), tag, out,
                         workers=int(os.environ.get("WORKERS", cfg["workers"])),
                         label={"method": "i42", "phase": f"i42_{phase}", "version": name, "roll": roll})
        recs = list(have.values()) + new
        ok = [r for r in recs if not r.get("error")]
        print(f"DONE {name} {bench} {phase} r{roll}: {sum(bool(r['success']) for r in ok)}/{len(ok)} "
              f"(errors {len(recs) - len(ok)})", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5:])
