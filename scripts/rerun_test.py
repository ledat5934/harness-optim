"""Run a method's frozen final harness once more on the test tasks (another roll), with the same settings as its
original test run. For methods whose final harness is a plain root (H0, B1, B2 when it ends on H0 without a
composer, B4); B3's per-case adaptation needs scripts/b3_eval_split.py <bench> test <roll>.

Single test runs of one harness differ by several tasks between runs, so the final comparison also uses more runs of
every method; nothing here is used to change any method.
  RESULTS_SUFFIX=luna6low python scripts/rerun_test.py appworld b4 <root> 2
  python scripts/rerun_test.py terminal_bench2 b4 <root> 2 tb2mid      (protocol: 5th argument, default medium)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json  # noqa: E402
import os  # noqa: E402

from baselines import common as C  # noqa: E402
import llm as llm_mod  # noqa: E402


def done_runs(out: Path, tag: str) -> dict[str, dict]:
    """Runs of `tag` already in `out` without an infrastructure error (resume after a restart)."""
    have = {}
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if r.get("run_tag") == tag and not r.get("error"):
                have[r["task_id"]] = r
    return have


def main(bench: str, method: str, root: str, roll: int, protocol: str = "medium") -> None:
    cfg = C.PROTOCOLS[protocol]
    C.use_protocol(cfg)
    split, ids = C.protocol_tasks(bench, cfg)["test"]
    tag, out = f"{method}_{bench}_test_r{roll}", C.OUT / f"rerun_{bench}.jsonl"
    have = done_runs(out, tag)
    client = llm_mod.LLM()
    composer = None
    if os.environ.get("RERUN_COMPOSER") == "b2":  # B2's final harness composes per task (its LLM composer)
        from baselines.b2_modular import llm_composer_factory
        composer = llm_composer_factory(client, bench, [])
    new = C.evaluate(bench, split, [t for t in ids if t not in have], Path(root), client, tag, out,
                     workers=int(os.environ.get("WORKERS", cfg["workers"])), composer=composer,
                     label={"method": method, "phase": "test", "roll": roll})
    recs = list(have.values()) + new
    ok = [r for r in recs if not r.get("error")]
    print(f"DONE {method} {bench} test r{roll}: {sum(bool(r['success']) for r in ok)}/{len(ok)} "
          f"(errors {len(recs) - len(ok)})", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), *sys.argv[5:6])
