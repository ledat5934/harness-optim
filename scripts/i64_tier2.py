"""I-64 rescue, tier 2 (pre-registered in docs/ideas_backlog.md I-64, round 42): paired forks on FRESH val runs.

For one old B4 run and its tier-1 survivors (guarded rebuilds in <ws>/i64/nest_<id>_on_<hash>):
 1. R fresh full val runs of the run's final harness F per val task (phase i64_src; saved ones of that phase reused).
 2. Dry replay of each candidate on them: the runs it touches and where (fork_call).
 3. At each touched run, forks of the candidate (k = 0..) and resamples of F at the same call (control, fork_at),
    in two looks: 2 + 2, then 4 + 4 only if the first look has fork wins >= control wins.
 4. Exact one-sided test stratified by touched run (fork vs control successes, hypergeometric within each run,
    convolved), Holm over the candidates at ALPHA. Accept also needs: no harm (states F solved on every control:
    candidate losses there, one-sided sign p > 0.10) and token ratio fork / control <= 1.25 (I-61).
 D (reported) = mean over all fresh runs of touched * (fork mean - control mean).

  python3 scripts/i64_tier2.py tb2mid/terminal_bench2/b4tb2v8j c8 c3
"""
from __future__ import annotations

import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("B4_RESUME", "1")
R = int(os.environ.get("I64_R", "4"))
ALPHA, HARM_P, TOK_MAX = 0.05, 0.10, 1.25


def hyper_upper(strata: list[tuple[int, int, int, int]]) -> float:
    """P(total fork successes >= observed) under exchangeability of fork/control labels within each stratum.
    stratum = (forks n1, controls n0, fork successes s1, total successes s)."""
    dist = {0: 1.0}
    obs = 0
    for n1, n0, s1, s in strata:
        obs += s1
        n = n1 + n0
        pk = {k: math.comb(n1, k) * math.comb(n0, s - k) / math.comb(n, s)
              for k in range(max(0, s - n0), min(s, n1) + 1)}
        new = defaultdict(float)
        for a, pa in dist.items():
            for k, p in pk.items():
                new[a + k] += pa * p
        dist = new
    return sum(p for a, p in dist.items() if a >= obs)


def main() -> None:
    from baselines import common as C
    spec, cids = sys.argv[1], sys.argv[2:]
    proto, bench, tag = spec.split("/")
    name, _, suffix = proto.partition(":")
    if suffix:
        os.environ["RESULTS_SUFFIX"] = suffix
    cfg = C.PROTOCOLS[name]
    C.use_protocol(cfg)
    from baselines import b4_comp as BC
    from baselines import b4_diff as D
    import llm
    client = llm.LLM()
    ws = C.RUNS / tag / bench
    log = json.loads((ws / "log.json").read_text(encoding="utf-8"))
    F = Path(log["final"]["root"])
    out = C.OUT / f"{tag}_{bench}.jsonl"
    tasks = C.protocol_tasks(bench, cfg)
    val_split, val_ids = tasks["val"][0], list(tasks["val"][1])
    cache = BC.ref_cache(bench, F)
    W = cfg.get("workers", 4)

    def load(phase):
        got = []
        if out.exists():
            for line in out.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("phase") == phase and not r.get("error"):
                    got.append(r)
        return got

    # 1. fresh F val runs
    have = defaultdict(list)
    for r in load("i64_src"):
        if r.get("task_id") in val_ids and Path(r.get("trajectory_path", "")).exists():
            have[r["task_id"]].append(r)
    for k in range(R):
        todo = [t for t in val_ids if len(have[t]) <= k]
        if todo:
            for x in C.evaluate(bench, val_split, todo, F, client, f"{tag}_{bench}_i64_F_r{k + 1}", out, workers=W,
                                label={"method": "b4", "phase": "i64_src"}):
                if not x.get("error"):
                    have[x["task_id"]].append(x)
    srcs = [x for t in val_ids for x in sorted(have[t], key=lambda x: x["run_tag"])[:R]]
    print(f"fresh F val runs: {len(srcs)} ({sum(bool(x['success']) for x in srcs)} solved)", flush=True)

    res = {}
    for cid in cids:
        root = next(iter(sorted((ws / "i64").glob(f"nest_{cid}_on_*"))), None)
        dry = D.run_diff(bench, val_split, srcs, root, F, None, f"{tag}_{bench}_i64t2_{cid}", None, cache, dry=True,
                         workers=W)
        hit = [x for x in dry if x.get("branched") and not x.get("unfaithful") and not x.get("error")]
        by = {x["fork_of"]: x for x in hit}
        hsrc = [dict(s, fork_at=by[s["trajectory_path"]]["fork_call"]) for s in srcs if s["trajectory_path"] in by]
        forks, ctrls = defaultdict(list), defaultdict(list)
        ftok, ctok = [], []

        def look(ks):
            for k in ks:
                for x in D.run_diff(bench, val_split, [dict(s, fork_at=None) for s in hsrc], root, F, client,
                                    f"{tag}_{bench}_i64t2_{cid}_fork", out, cache, k=k, workers=W,
                                    label={"method": "b4", "phase": "i64_fork", "cand": cid}):
                    if not x.get("error") and x.get("branched", True):
                        forks[x["fork_of"]].append(float(bool(x["success"])))
                        ftok.append(x.get("tokens") or 0)
                for x in D.run_diff(bench, val_split, hsrc, F, F, client, f"{tag}_{bench}_i64t2_{cid}_ctrl", out,
                                    cache, k=k, workers=W, label={"method": "b4", "phase": "i64_ctrl", "cand": cid}):
                    if not x.get("error"):
                        ctrls[x["fork_of"]].append(float(bool(x["success"])))
                        ctok.append(x.get("tokens") or 0)
        look([0, 1])
        fw, cw = sum(map(sum, forks.values())), sum(map(sum, ctrls.values()))
        if fw >= cw:
            look([2, 3])
        strata, harm_l, harm_n = [], 0, 0
        for p in by:
            f, c = forks.get(p, []), ctrls.get(p, [])
            if not f or not c:
                continue
            strata.append((len(f), len(c), int(sum(f)), int(sum(f) + sum(c))))
            if all(c):  # a state F solved on every control
                harm_n += 1
                harm_l += sum(f) / len(f) < 1
        p = hyper_upper(strata) if strata else 1.0
        p_harm = sum(math.comb(harm_n, i) for i in range(harm_l, harm_n + 1)) / 2 ** harm_n if harm_n else 1.0
        D_ = sum((sum(forks[q]) / len(forks[q]) - sum(ctrls[q]) / len(ctrls[q]))
                 for q in by if forks.get(q) and ctrls.get(q)) / max(1, len(srcs))
        tok = (sum(ftok) / max(1, len(ftok))) / max(1.0, sum(ctok) / max(1, len(ctok)))
        res[cid] = {"touched_runs": len(by), "strata": len(strata), "fork_wins": fw, "ctrl_wins": cw,
                    "fork_succ": sum(map(sum, forks.values())), "fork_n": sum(map(len, forks.values())),
                    "ctrl_succ": sum(map(sum, ctrls.values())), "ctrl_n": sum(map(len, ctrls.values())),
                    "p": round(p, 5), "D": round(D_, 4), "harm": [harm_l, harm_n, round(p_harm, 4)],
                    "token_ratio": round(tok, 3)}
        print(f"  {cid}: {res[cid]}", flush=True)
    order = sorted(res, key=lambda c: res[c]["p"])
    for i, c in enumerate(order):  # Holm
        res[c]["holm_alpha"] = round(ALPHA / (len(order) - i), 4)
        res[c]["accept"] = (all(res[o]["p"] <= ALPHA / (len(order) - j) for j, o in enumerate(order[:i + 1]))
                            and res[c]["harm"][2] > HARM_P and res[c]["token_ratio"] <= TOK_MAX)
    print(json.dumps({"run": spec, "R": R, "results": res}, indent=1))


if __name__ == "__main__":
    main()
