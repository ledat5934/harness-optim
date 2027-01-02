"""I-64 rescue, tier 1 (docs/ideas_backlog.md I-64, pre-registered round 42). No live forks.

For every finalist of an old B4 run that its bake-off could not compose (the log's `standalone` list: its slot held an
adopted edit), the pipeline rebuilds it as a guarded response on that run's frozen final harness (nest_as_guard, one
guard-implementer call) and replays it dry on the final harness's saved val runs. A candidate passes tier 1 when it
builds, touches >= 3 val tasks, and its testability floor holds: p_min = 0.5 ** (touched saved runs) <= alpha / M,
M = the number of rescue candidates of that run (I-58). The branch stops if fewer than 2 candidates pass in all.

  python3 scripts/i64_rescue.py RUN [RUN ...]    RUN = protocol[:suffix]/bench/tag, e.g. tb2mid/terminal_bench2/b4tb2v8j
"""
from __future__ import annotations

import ast
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("B4_SLOT_NEST", "1")
os.environ.setdefault("B4_GUARD", "1")
ALPHA = 0.05


def standalone(log_path: Path) -> list[str]:
    """The ids the run's last bake-off had to race alone, read from its log line."""
    ids = []
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "bake-off:" in line and "'standalone'" in line:
            try:
                ids = ast.literal_eval(line.split("bake-off:", 1)[1].strip()).get("standalone", [])
            except Exception:
                pass
    return ids


def main() -> None:
    from baselines import common as C
    results = {}
    for spec in sys.argv[1:]:
        proto, bench, tag = spec.split("/")
        name, _, suffix = proto.partition(":")
        if suffix:
            os.environ["RESULTS_SUFFIX"] = suffix
        else:
            os.environ.pop("RESULTS_SUFFIX", None)
        C.use_protocol(C.PROTOCOLS[name])
        from baselines import b4_comp as BC
        from baselines import b4_diff as D
        from baselines import b4_nullcal as NC
        import llm
        ws = C.RUNS / tag / bench
        log = json.loads((ws / "log.json").read_text(encoding="utf-8"))
        F = Path(log["final"]["root"])
        out = C.OUT / f"{tag}_{bench}.jsonl"
        ids = standalone(C.OUT / "logs" / f"{tag}_{bench}.log")
        rows = {c["id"]: c for r in log["rounds"] for c in r.get("candidates", []) if isinstance(c, dict)}
        tasks = C.protocol_tasks(bench, C.PROTOCOLS[name])
        val_split, val_ids = tasks["val"][0], list(tasks["val"][1])
        srcs = [x for x in NC.saved_runs(out, F, val_split, val_ids) if Path(x.get("trajectory_path", "")).exists()]
        M = max(1, len(ids))
        rep = {"final": F.name, "saved_val_runs": len(srcs), "candidates": {}}
        for cid in ids:
            row = dict(rows.get(cid) or {})
            if not row:
                rep["candidates"][cid] = {"pass": False, "why": "no ledger row"}
                continue
            dest = ws / "i64" / f"nest_{cid}_on_{C.tree_hash(F)[:8]}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            root = dest if (dest / "bundle.json").exists() else BC.nest_as_guard(llm.LLM(), bench, row, F, dest)
            if root is None:
                rep["candidates"][cid] = {"pass": False, "why": "not rebuilt as a guarded response",
                                          "edit_type": row.get("edit_type")}
                continue
            dry = D.run_diff(bench, val_split, srcs, root, F, None, f"{tag}_{bench}_i64_{cid}", None,
                             BC.ref_cache(bench, F), dry=True, workers=4)
            ok = [x for x in dry if not x.get("unfaithful") and not x.get("error")]
            hit = [x for x in ok if x.get("branched")]
            tt = {x["task_id"] for x in hit}
            p_min = 0.5 ** len(hit)
            passed = len(tt) >= 3 and p_min <= ALPHA / M
            rep["candidates"][cid] = {"pass": passed, "faithful": len(ok), "touched_runs": len(hit),
                                      "touched_tasks": len(tt), "p_min": round(p_min, 6), "alpha_M": ALPHA / M}
            print(f"  {spec} {cid}: {rep['candidates'][cid]}", flush=True)
        results[spec] = rep
    n_pass = sum(c.get("pass", False) for r in results.values() for c in r["candidates"].values())
    print(json.dumps({"runs": results, "passed": n_pass, "branch": "continue" if n_pass >= 2 else "stop"}, indent=1))


if __name__ == "__main__":
    main()
