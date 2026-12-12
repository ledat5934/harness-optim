"""I-29 (collab B-0039): re-judge past FEC decisions with the evidence counted in tasks (and AppWorld scenarios).

Reads a run's committed records (phase fec / fec_ctrl) and its log ("signature round R FEC: {...}" lines) and, for
every design FEC judged, rebuilds the run-level solve deltas of b4_fec.estimate (kind=resample, pooled controls; a
terminal fork's control is the saved outcome). Untouched saved runs add 0 and are spread evenly over the held-out
tasks, as the saved rolls are. Prints, per design, the run-level bound FEC used and the same bound with the error
clustered by task and by b4_fec.group_key, plus exact sign-flip p-values at each level. Numbers only: no task
content, ids or text are printed.

    python3 scripts/fec_cluster_replay.py <bench> <records.jsonl> <run.log> [--tasks N]
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import b4_fec as F  # noqa: E402


def fec_lines(log: Path) -> list[dict]:
    out = []
    for line in log.read_text(errors="replace").splitlines():
        m = re.search(r"signature round (\d+) FEC: (\{.*)$", line)
        if not m:
            continue
        txt = m.group(2)
        try:
            d = json.loads(txt)
        except json.JSONDecodeError:
            try:
                d = ast.literal_eval(txt)
            except (ValueError, SyntaxError):  # the log cuts long lines: the head holds what is needed
                runs = re.search(r'"runs": (\d+)', txt)
                lists = {k: re.search(rf'"{k}": (\[[^\]]*\])', txt) for k in ("judged", "passed")}
                if not runs or not lists["judged"]:
                    continue
                d = {"runs": int(runs.group(1)), **{k: json.loads(v.group(1)) for k, v in lists.items() if v}}
        d["round"] = int(m.group(1))
        out.append(d)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("records")
    ap.add_argument("log")
    ap.add_argument("--tasks", type=int, default=0, help="held-out tasks (default: those seen in the records)")
    ap.add_argument("--alpha", type=float, default=0.1)
    a = ap.parse_args(argv)
    forks = defaultdict(lambda: defaultdict(list))  # design -> (saved run, call) -> fork outcomes
    ctrl = defaultdict(list)                         # (saved run, call) -> resample outcomes (pooled over designs)
    info, tasks = {}, set()
    for line in open(a.records):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        ph = r.get("phase")
        if ph in ("val", "bakeoff"):  # the held-out tasks: those the val rolls and the bake-off ran on
            tasks.add(str(r.get("task_id")))
        if ph not in ("fec", "fec_ctrl") or r.get("error") or r.get("unfaithful"):
            continue
        key = (r.get("fork_of"), r.get("fork_call"))
        info[r.get("fork_of")] = (str(r.get("task_id")), bool(r.get("src_success")))
        if ph == "fec":
            forks[r.get("cand")][key].append(1.0 if r.get("success") else 0.0)
            info[key] = bool(r.get("terminal"))
        else:
            ctrl[key].append(1.0 if r.get("success") else 0.0)
    T = a.tasks or len(tasks)
    print(f"{a.bench}: {len(forks)} designs with forks; held-out tasks T={T}")
    for d in fec_lines(Path(a.log)):
        judged, N = d.get("judged") or [], int(d.get("runs") or 0)
        if not judged or not N:
            continue
        z = F.bonferroni_z(len(judged), a.alpha)
        print(f"round {d['round']}: saved runs {N}, judged {len(judged)} (z {z:.3f}), passed then: {d.get('passed')}")
        for cid in judged:
            vals, grp_t, grp_g = {}, {}, {}
            for (src, call), f in forks.get(cid, {}).items():
                tid, ok = info[src]
                c = ctrl.get((src, call))
                base = (1.0 if ok else 0.0) if info.get((src, call)) or not c else sum(c) / len(c)
                vals[src] = sum(f) / len(f) - base
                grp_t[src], grp_g[src] = tid, F.group_key(a.bench, tid)
            if not vals:
                print(f"  {cid}: no fork records")
                continue
            # untouched runs: 0, spread evenly over the held-out tasks (their ids are not in the records)
            per = max(1, round(N / T))
            seen = defaultdict(int)
            for src in vals:
                seen[grp_t[src]] += 1
            pool = sorted(tasks) + [f"_task{i}" for i in range(max(0, T - len(tasks)))]
            k = 0
            for t in pool:
                for j in range(max(0, per - seen.get(t, 0))):
                    if len(vals) >= N:
                        break
                    p = f"_u{k}"
                    k += 1
                    vals[p], grp_t[p], grp_g[p] = 0.0, t, F.group_key(a.bench, t) if not t.startswith("_task") else t
            paths, dd = list(vals), list(vals.values())
            n = len(dd)
            mean = sum(dd) / n
            se_run = (sum((x - mean) ** 2 for x in dd) / (n - 1) / n) ** 0.5
            ct, cg = F.cluster_stats(paths, dd, grp_t), F.cluster_stats(paths, dd, grp_g)
            pr = F.maxt_p({cid: vals}, draws=20000, seed=0)[cid]
            pt = F.maxt_p({cid: vals}, draws=20000, seed=0, group=grp_t)[cid]
            pg = F.maxt_p({cid: vals}, draws=20000, seed=0, group=grp_g)[cid]
            touched = sum(1 for x in dd if abs(x) > 1e-12)

            def verdict(se):
                return "pass" if mean - z * se > 1e-9 else "fail"
            print(f"  {cid}: runs {n} (non-zero {touched}), solve delta {mean:+.4f}")
            print(f"     runs     : se {se_run:.4f} -> {verdict(se_run)}; sign-flip p {pr:.4f}")
            print(f"     tasks    : se {ct['se_cluster']:.4f} -> {verdict(ct['se_cluster'])}; units {ct['G']} "
                  f"(gain {ct['cW']}, loss {ct['cL']}); sign-flip p {pt:.4f}")
            if a.bench == "appworld":
                print(f"     scenarios: se {cg['se_cluster']:.4f} -> {verdict(cg['se_cluster'])}; units {cg['G']} "
                      f"(gain {cg['cW']}, loss {cg['cL']}); sign-flip p {pg:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
