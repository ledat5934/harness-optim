"""Run B3's frozen final harness on another split, exactly as its test step does (b3_memo.run, after selection):
the bundle of the selected iteration, the frozen experience bank, per-case test-time adaptation.

B3 selects on train and has no held-out phase; this measures it on the held-out (val) tasks the other methods select
on, so its harness can be compared with theirs there without another look at test. Nothing is written back to the
bank. One roll per call; run several in parallel (AppWorld episodes are sequential within a process).
  RESULTS_SUFFIX=luna6low python scripts/b3_eval_split.py appworld val 1
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b3_memo as M  # noqa: E402
from baselines import common as C  # noqa: E402
from baselines.vendor.memoharness.core.models import HarnessConfig  # noqa: E402
import llm as llm_mod  # noqa: E402
from scripts.rerun_test import done_runs  # noqa: E402


def main(bench: str, phase: str, roll: int, protocol: str = "medium") -> None:
    pcfg = C.PROTOCOLS[protocol]
    C.use_protocol(pcfg)
    ws = C.RUNS / "b3" / bench
    fin = json.loads((ws / "final.json").read_text())
    cfg = fin["config"]
    cfg = HarnessConfig(**(ast.literal_eval(cfg) if isinstance(cfg, str) else cfg))
    it = int(fin["iteration"])
    root = (ws / "iterations" / f"it{it}" / "bundle") if it else None
    bank = M.BM25ExperienceBank.from_snapshot(ws / "bank.json")
    bank.frozen = True
    n = len(bank.entries)
    scratch = ws / f"eval_{phase}{roll}"           # the controller's workspace; the bundle is copied, never edited
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)
    live = scratch / "bundle_live"
    shutil.copytree(ws / "bundle_live", live)
    client = llm_mod.LLM()
    ctl = M.BundleController(bundle_root=live, client=client, bench=bench, workspace=scratch)
    tasks = C.protocol_tasks(bench, pcfg)
    split, ids = tasks[phase]
    out = C.OUT / f"b3eval_{bench}.jsonl"
    alog: list = []
    tag = f"b3_{bench}_{phase}_r{roll}"
    have = done_runs(out, tag)
    recs = list(have.values()) + C.evaluate(
        bench, split, [t for t in ids if t not in have], C.H0_ROOT, client, tag, out,
        composer=M.adapt_composer(ctl, bank, root, cfg, bench, alog, M.TEST_TIME_CASE_ADAPTATION),
        workers=int(os.environ.get("WORKERS", pcfg["workers"])), label={"method": "b3", "phase": phase, "roll": roll, "harness": fin["global"]})
    assert bank.frozen and len(bank.entries) == n
    ok = [r for r in recs if not r.get("error")]
    print(f"DONE b3 {bench} {phase} r{roll}: {sum(bool(r['success']) for r in ok)}/{len(ok)} "
          f"(errors {len(recs) - len(ok)}, adaptation failures {sum(1 for a in alog if a.get('error'))})", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), *sys.argv[4:5])
