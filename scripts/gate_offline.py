"""I-25 GATE, offline: for every design FEC judged in a run, the cross-fitted effect of "learn where it acts, then
act only there" (baselines/b4_gate.py), from the forks and controls the run already drew. No model call.

  PYTHONPATH=. B4_TAG=<tag> RESULTS_SUFFIX=<suffix> [B4_PROTOCOL=medium] [B4_GUARD=1] \
      <venv python> scripts/gate_offline.py <bench> [--designs l1a,l1b2] [--folds 2] [--terms 1] [--min-keep 3]

Read from the run's records (results/<protocol>_<suffix>/<tag>_<bench>.jsonl):
  - FEC forks (phase fec) and controls (phase fec_ctrl) of each design; v per touched run as b4_comp.fec_judge
    computes it (B4_FEC_KIND, B4_FEC_POOL);
  - the state at each divergence point: STEP_FEATURES of the saved run (b4_guardrt.rows_from_events, the ending
    call as it is decided when B4_GUARD=1) at the actions it had executed there (b4_fec.change_step);
  - the number of saved runs FEC used: the round's FEC log line (or --runs).
The rule (b4_gate.passes) uses a Bonferroni bound over the designs' FEC tests and their gated tests (2 x designs),
since a gate is a second look at a design FEC already judged.
Prints one line per design (numbers and gate expressions only) and writes <results>/gate_<tag>_<bench>.json.
Nothing of the pipeline's state is changed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import common as C  # noqa: E402

C.MEDIUM = C.PROTOCOLS[os.environ.get("B4_PROTOCOL", "medium")]
C.use_protocol(C.MEDIUM)

from baselines import b4_branch as V  # noqa: E402
from baselines import b4_comp as M  # noqa: E402
from baselines import b4_fec as F  # noqa: E402
from baselines import b4_gate as G  # noqa: E402
from baselines import b4_guardrt as GRT  # noqa: E402
from baselines import b4_repertoire as B  # noqa: E402


def design_values(fec: list[dict], ctl: list[dict], kind: str, pool: bool) -> dict:
    """{design: {saved run: (v, fork_call, task id)}}, as b4_comp.fec_judge forms them."""
    last = {}
    for r in ctl:
        last[(r["cand"], r["fork_of"])] = r  # resample_at keeps one control per saved run
    pooled = defaultdict(list)
    for (cand, p), r in last.items():
        pooled[(p, r.get("fork_call"))].append(M._fork_score(r))
    forks = defaultdict(lambda: defaultdict(list))
    first = {}
    for r in fec:
        forks[r["cand"]][r["fork_of"]].append(M._fork_score(r))
        first.setdefault((r["cand"], r["fork_of"]), r)
    out = {}
    for cand, by in forks.items():
        out[cand] = {}
        for p, fs in by.items():
            r = first[(cand, p)]
            s = M._saved_score(p, bool(r.get("src_success")))
            c = last.get((cand, p))
            if r.get("terminal") or c is None:
                ctrl = s
            else:
                cs = pooled[(p, c.get("fork_call"))] if pool else [M._fork_score(c)]
                cr = sum(cs) / len(cs)
                ctrl = s if kind == "saved" else cr if kind == "resample" else (s + cr) / 2
            out[cand][p] = (sum(fs) / len(fs) - ctrl, r.get("fork_call"), r.get("task_id"))
    return out


def fec_info(log: Path) -> dict[int, dict]:
    """{signature round: {"runs": saved runs FEC used, "passed": designs FEC passed}}, from the run's log (the last
    FEC line of each round)."""
    got = {}
    if log.exists():
        pat = r"signature round (\d+) FEC: \{\"runs\": (\d+), \"judged\": \[([^\]]*)\], \"z\": [^,]+, \"passed\": \[([^\]]*)\]"
        for m in re.finditer(pat, log.read_text(errors="replace")):
            got[int(m.group(1))] = {"runs": int(m.group(2)), "passed": re.findall(r'"([^"]+)"', m.group(4))}
    return got


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("--designs", default="", help="comma-separated design ids (default: every FEC-judged design)")
    ap.add_argument("--folds", type=int, default=G.FOLDS)
    ap.add_argument("--terms", type=int, default=G.TERMS)
    ap.add_argument("--min-keep", type=int, default=G.MIN_KEEP)
    ap.add_argument("--runs", type=int, default=0, help="saved runs FEC used (default: from the log)")
    ap.add_argument("--alpha", type=float, default=M.FEC_ALPHA)
    ap.add_argument("--family", type=int, default=0,
                    help="tests the family-wise bound covers (default: 2 x designs, their FEC tests and the gated ones)")
    ap.add_argument("--salt", default="")
    a = ap.parse_args()
    bench = a.bench
    out = C.OUT / f"{B.TAG}_{bench}.jsonl"
    recs = F.load(out)
    ok = [r for r in recs if not r.get("error") and not r.get("unfaithful") and r.get("fork_of")]
    fec = [r for r in ok if r.get("phase") == "fec"]
    ctl = [r for r in ok if r.get("phase") == "fec_ctrl"]
    only = {s for s in a.designs.split(",") if s}
    vals = {c: v for c, v in design_values(fec, ctl, M.FEC_KIND, M.FEC_POOL).items() if not only or c in only}
    from scripts.run_baselines import load_shared
    shared = load_shared(bench, C.MEDIUM, allow_stale=True)
    n_tasks = len(shared["tasks"]["val"][1])
    usable = [x for x in shared["h0_train"] + shared["h0_val"] if x.get("trajectory_path")
              and Path(x["trajectory_path"]).exists() and not x.get("error")]
    fin = B.resolve_finish(bench, usable)
    esig = None if fin else M.end_signature([x for x in shared["h0_train"] if x in usable])
    info = fec_info(C.OUT / "logs" / f"{B.TAG}_{bench}.log")
    z = F.bonferroni_z(a.family or 2 * len(vals), a.alpha) if vals else None
    rows_cache: dict = {}
    summary = {"bench": bench, "tag": B.TAG, "kind": M.FEC_KIND, "pool": M.FEC_POOL, "folds": a.folds,
               "terms": a.terms, "min_keep": a.min_keep, "z": z, "designs": {}}
    print(f"[gate] {bench} {B.TAG}: {len(vals)} FEC-judged designs, val tasks {n_tasks}, finish tool {fin!r}, "
          f"decide={M.GD.GUARD}, z={z and round(z, 3)}", flush=True)
    for cand in sorted(vals):
        rnd = int(re.match(r"^[ls](\d+)", cand).group(1)) if re.match(r"^[ls](\d+)", cand) else 0
        n_runs = a.runs or info.get(rnd, {}).get("runs") or 0
        fec_passed = cand in info.get(rnd, {}).get("passed", [])
        if not n_runs:
            print(f"  {cand}: number of saved runs unknown (pass --runs)", flush=True)
            continue
        cases = []
        for p, (v, call, task) in vals[cand].items():
            if p not in rows_cache:
                ev = V.load_events(p)
                rows_cache[p] = (ev, GRT.rows_from_events(ev, fin, esig, decide=M.GD.GUARD))
            ev, rows = rows_cache[p]
            k = F.change_step({"fork_of": p, "fork_call": call}, lambda _q, ev=ev: ev)
            cases.append({"task": task, "run": p, "v": v, "row": G.state_row(rows, k)})
        res = G.crossfit(cases, n_runs, n_tasks, a.folds, a.terms, a.min_keep, a.salt)
        res.update(touched=len(cases), runs=n_runs, passes=G.passes(res, z), fec_passed=fec_passed,
                   counts=(not fec_passed) and G.passes(res, z))  # the pre-registered rule (B-0034)
        summary["designs"][cand] = res
        pl = res["plain"]
        print(f"  {cand}: touched {len(cases)}/{n_runs} | plain {pl['delta']:+.4f} ± {pl['se']:.4f} | gated "
              f"{res['delta']:+.4f} ± {res['se']:.4f} (task-clustered {res['se_task']}) W{res['W']}/L{res['L']} "
              f"kept {res['kept']} | folds {[f['gate'] for f in res['folds']]} | gate on all: {res['gate']} | "
              f"passes at z {z:.3f}: {res['passes']} | FEC passed: {fec_passed} | counts for I-25: {res['counts']}", flush=True)
    dest = C.OUT / f"gate_{B.TAG}_{bench}.json"
    dest.write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")
    print(f"[gate] written {dest}", flush=True)


if __name__ == "__main__":
    main()
