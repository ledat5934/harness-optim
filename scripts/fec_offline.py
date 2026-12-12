"""I-14 step 1, offline: footprint-exact evaluation (baselines/b4_fec.py) of the responses a signature round built,
on the saved held-out runs of the harness they were built on, next to the race's verdict on the same responses.

  PYTHONPATH=. B4_TAG=<tag> RESULTS_SUFFIX=<suffix> [B4_PROTOCOL=medium] \
      <venv python> scripts/fec_offline.py <bench> [--round 1] [--ids l1a,l1a3] [--kf 2] [--dry-only] [--workers 4]

Everything is read from the run's own records (results/<protocol>_<suffix>/<tag>_<bench>.jsonl):
  - the round's current harness: the root of the last `sig_train` runs of that round (or --inc <root name>);
  - each design: the root its screen forks ran under (phase sig_screen), forks of that harness's training runs;
    designs that never reached the screen are found from their race runs (phase bakeoff);
  - the current harness's saved full held-out runs (every roll it has: b4_nullcal.saved_runs).
Per design:
  1. a dry replay on those runs (no model call): footprint, coverage, divergence position;
  2. unless --dry-only: `kf` forks of every touched run at its divergence point, and one resample of the current
     harness there for live, non-terminal divergences (the second control draw);
  3. the estimate with the balanced, saved-outcome and resample controls (b4_fec.estimate), and the family-wise
     selection over the designs (b4_fec.select);
  4. the race's verdict from the records: the design's held-out score over the rolls it ran, and the fresh runs of
     the current harness over the same rolls.
Forks go to <results>/fec_<tag>_<bench>.jsonl (resumable with B4_RESUME=1), the summary to
<results>/fec_<tag>_<bench>_r<round>.json; a table is printed. Nothing of the pipeline's own state is changed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import common as C  # noqa: E402

C.MEDIUM = C.PROTOCOLS[os.environ.get("B4_PROTOCOL", "medium")]
C.use_protocol(C.MEDIUM)

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_diff as D  # noqa: E402
from baselines import b4_fec as F  # noqa: E402
from baselines import b4_nullcal as NC  # noqa: E402
from baselines import b4_repertoire as B  # noqa: E402
from baselines import b4_v8 as X  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--ids", default="", help="comma-separated design ids (default: every design of the round)")
    ap.add_argument("--inc", default=None, help="root name of the current harness (default: from sig_train runs)")
    ap.add_argument("--kf", type=int, default=2, help="forks of the edit per touched run")
    ap.add_argument("--dry-only", action="store_true", help="footprints only: no model call")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    bench = a.bench
    out = C.OUT / f"{B.TAG}_{bench}.jsonl"
    recs = F.load(out)
    inc = F.current_root(recs, a.round, a.inc)
    found = F.designs(recs, inc, a.round, {s for s in a.ids.split(",") if s})
    from scripts.run_baselines import load_shared
    tasks = load_shared(bench, C.MEDIUM, allow_stale=True)["tasks"]
    val_split, val_ids = tasks["val"][0], list(tasks["val"][1])
    seen, srcs = set(), []
    for x in NC.saved_runs(out, inc, val_split, val_ids):  # the current harness's saved held-out runs, each once
        p = x.get("trajectory_path")
        if p and p not in seen and Path(p).exists():
            seen.add(p)
            srcs.append(x)
    print(f"[fec] {bench} round {a.round}: current harness {inc.name}; {len(srcs)} saved held-out runs; "
          f"designs {list(found)}", flush=True)
    import llm as llm_mod
    client = llm_mod.LLM()
    cache = M.ref_cache(bench, inc)
    fout = C.OUT / f"fec_{B.TAG}_{bench}.jsonl"
    saved = {x["trajectory_path"]: M._saved_score(x["trajectory_path"], bool(x["success"])) for x in srcs}
    rows = {}
    for cid, root in found.items():
        if not root.is_dir():
            print(f"[fec] {cid}: root {root} is missing, skipped", flush=True)
            continue
        dry = D.run_diff(bench, val_split, srcs, root, inc, client, f"{B.TAG}_{bench}_{root.name}_fecval", None,
                         cache, dry=True, workers=a.workers)
        fp = F.footprint(dry)
        row = {"root": str(root), "map": fp, "race": F.race_view(recs, cid, root, inc, X.mean_score)}
        print(f"[fec] {cid}: {fp}", flush=True)
        if not a.dry_only and fp["touched"]:
            hit = {x["fork_of"] for x in dry if x.get("branched") and not x.get("unfaithful") and not x.get("error")}
            tsrcs = [s for s in srcs if s["trajectory_path"] in hit]
            forks: dict[str, list] = defaultdict(list)
            first: dict[str, dict] = {}
            for k in range(a.kf):
                got = D.run_diff(bench, val_split, tsrcs, root, inc, client, f"{B.TAG}_{bench}_{root.name}_fec", fout,
                                 cache, k=k, workers=a.workers, label={"method": "b4", "phase": "fec", "cand": cid})
                for x in got:
                    if not x.get("error") and not x.get("unfaithful"):
                        forks[x["fork_of"]].append(M._fork_score(x) if x.get("branched") else saved[x["fork_of"]])
                        first.setdefault(x["fork_of"], x)
            need = [{**s, "fork_at": int(first[s["trajectory_path"]]["fork_call"])} for s in tsrcs
                    if s["trajectory_path"] in first and first[s["trajectory_path"]].get("live")
                    and not first[s["trajectory_path"]].get("terminal")
                    and first[s["trajectory_path"]].get("fork_call") is not None]
            ctrls = {}
            if need:
                got = D.run_diff(bench, val_split, need, inc, inc, client, f"{B.TAG}_{bench}_{inc.name}_fecctl_{cid}",
                                 fout, cache, k=0, workers=a.workers,
                                 label={"method": "b4", "phase": "fec_ctrl", "cand": cid})
                ctrls = {x["fork_of"]: M._fork_score(x) for x in got if x.get("live") and not x.get("error")}
            # the forks' own record of terminality decides the control (a dry record may differ on a live run)
            view = [{**d, "terminal": (first.get(d["fork_of"]) or d).get("terminal")} for d in dry]
            row["est"] = F.estimate(view, forks, ctrls, saved, "both")
            row["est_saved"] = F.estimate(view, forks, ctrls, saved, "saved")
            row["est_resample"] = F.estimate(view, forks, ctrls, saved, "resample")
            row["cost"] = {"forks": sum(len(v) for v in forks.values()), "resamples": len(ctrls)}
            print(f"[fec] {cid}: both {row['est']} | saved {row['est_saved']['delta']} | resample "
                  f"{row['est_resample']['delta']} | race {row['race']}", flush=True)
        rows[cid] = row
    judged = {c: r for c, r in rows.items() if "est" in r}
    summary = {"bench": bench, "round": a.round, "current": inc.name, "saved_runs": len(srcs), "kf": a.kf,
               "designs": rows, "select": F.select(judged) if judged else None}
    dest = C.OUT / f"fec_{B.TAG}_{bench}_r{a.round}.json"
    dest.write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    print(f"\n| design | touched / faithful | coverage | terminal | FEC delta (SE), balanced | saved only | "
          f"resample only | race margin (rolls) |")
    print("|---|---|---|---|---|---|---|---|")
    for cid, r in rows.items():
        m, e = r["map"], r.get("est")
        rc = r.get("race") or {}
        print(f"| {cid} | {m['touched']} / {m['forkable']} | {m['coverage']} | {m['terminal']} | "
              + (f"{e['delta']:+.4f} ({e['se']:.4f}) | {r['est_saved']['delta']:+.4f} | "
                 f"{r['est_resample']['delta']:+.4f}" if e else "- | - | -")
              + f" | {rc.get('margin', '-')} ({rc.get('rolls', '-')}) |")
    if summary["select"]:
        print(f"\nselection (z = {summary['select']['z']}): passed {summary['select']['passed']}; "
              f"left to the race {summary['select']['fallback']}")
    print(f"[fec] summary: {dest}")


if __name__ == "__main__":
    main()
