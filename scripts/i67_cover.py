"""I-67 closing experiment for the pool idea (pre-registered in docs/ideas_backlog.md, I-65, Gemini rounds 44-45).

One proposer round of the B4 pipeline aimed at COVERAGE instead of the mean: from the frozen mixed-run harness F,
the pipeline proposes K edits judged only on the train tasks F failed on both of its saved runs (search and AppWorld
groups; terminal dropped, narrowed scope as recorded). Then every candidate and F itself (re-run control) run
2 rolls on exactly those tasks, interleaved by roll.

Stop rule 1 (recorded before any number): per candidate, exact one-sided stratified test by task (candidate vs F
re-run, 2 + 2 runs per task), Holm over K at alpha 0.05, AND solve-rate difference >= +0.06, AND >= 4 tasks where the
candidate solves 2/2 while the F re-run solves 0/2. None -> close the pool direction (no val runs).

usage:
  python scripts/i67_cover.py propose      # one proposer round + code, writes results/i67/cands.json
  python scripts/i67_cover.py run          # 2 rolls of F + every built candidate on the target tasks
  python scripts/i67_cover.py analyse      # stop rule 1
Task ids and task text are never printed.
"""
from __future__ import annotations

import collections
import json
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("B4_N_HYP", "8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import b4_comp as P  # noqa: E402
from baselines import common as C  # noqa: E402
import llm as llm_mod  # noqa: E402

K = int(os.environ.get("I67_K", "6"))
GROUPS = ("appworld", "browsecomp_plus")
SRC = C.ROOT / "results" / "mixed" / "b4mix_mixed.jsonl"
WS = C.ROOT / "results" / "i67"
F_ROOT = Path((Path("/tmp/claude-0/s/390154584389/scratchpad/F_root.txt").read_text().strip()
               if not os.environ.get("I67_F") else os.environ["I67_F"]))
OUT = WS / "runs.jsonl"


def f_train():
    recs = []
    for l in open(SRC):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if r.get("split") == "train" and not r.get("error") and (r.get("root_hash") or "").startswith("c9a8dd72") \
                and r.get("benchmark") in GROUPS and r.get("trajectory_path") and Path(r["trajectory_path"]).exists():
            recs.append(r)
    by = collections.defaultdict(list)
    for r in recs:
        by[r["task_id"]].append(r)
    target = sorted(t for t, v in by.items() if len(v) >= 2 and not any(x["success"] for x in v))
    return recs, target


def propose():
    WS.mkdir(parents=True, exist_ok=True)
    client = llm_mod.LLM()
    cur, target = f_train()
    print(f"F train runs={len(cur)} target tasks={len(target)}", flush=True)
    bench = "mixed"
    fin = P.B.resolve_finish(bench, cur)
    scache, fcache = {}, {}

    def srows(p):
        if p not in scache:
            scache[p] = P.step_rows(p, fin)
        return scache[p]

    def feats(p):
        if p not in fcache:
            fcache[p] = P.features(p, fin)
        return fcache[p]
    tools = set()
    for rec in cur:
        for e in P.V.load_events(rec["trajectory_path"]):
            if e["type"] == "step" and e.get("tool"):
                tools.add(e["tool"])
    P.TOOLS_SEEN.clear(); P.TOOLS_SEEN.update(tools)
    rng = random.Random(P.B.SEED * 1000 + 67)
    sigs = {x["trajectory_path"]: P.R.trajectory_signals(x["trajectory_path"], fin) for x in cur}
    tfails = [x for x in cur if x["task_id"] in set(target)]
    reps = P.B.reports(client, tfails + [x for x in cur if x["success"]], sigs, rng, bench)
    labelled = [{"task_id": x["task_id"], "label": str(h.get("failure_label") or h.get("why") or "")[:120],
                 "why": str(h.get("why") or "")[:200], "cause": h.get("cause"), "rule_modes": x["modes"]}
                for x in reps if not x["success"] for h in [x.get("hindsight") or {}] if h.get("cause")]
    registry = P.G.discover_modes(client, bench, labelled, {}, tools, P.B._ask_json)
    mode_info = P.G.mode_counts(registry, P.G.mode_tasks(registry, tfails, sigs), set())
    modes = "Failure modes (from run reviews): " + json.dumps(mode_info, default=str)[:2500]
    fmap = {x["trajectory_path"]: feats(x["trajectory_path"]) for x in cur}
    dig = list(tfails); rng.shuffle(dig)
    goal = (f"\n  THIS ROUND IS JUDGED ON COVERAGE ONLY: {len(target)} of the {len({x['task_id'] for x in cur})} "
            f"training tasks were failed by the current harness on every saved run ({len(tfails)} runs). An edit is "
            "judged only by how many of THOSE tasks it solves, compared with the current harness re-run on them; "
            "what it does on the other tasks is not counted (it will be used as an alternative to the current "
            "harness, not in place of it). The digests below are runs of those tasks.")
    ctx = {"tree": C.tree_text(F_ROOT, None), "n_runs": len(cur), "succ": f"{C.score(cur):.1%}",
           "feat_table": P.feat_table(cur, fmap), "modes": modes,
           "facts": P.run_facts(cur, fmap) + goal, "reports": P.reports_view(reps), "tools": tools,
           "digests": [C.summarize_trajectory(x["trajectory_path"], max_events=24, max_chars=300, task_chars=400)
                       for x in dig[:5]],
           "step_facts": P.step_facts(cur, srows), "raw": P.raw_view(cur, P.B.SEED * 1000 + 67), "graph": ""}
    hyps, why = [], ""
    for ask in range(2):
        d = P.propose(client, bench, ctx, [], 1, WS, feedback=why)
        bad = []
        for h in (d.get("candidates") or []):
            try:
                c = P.validate_hyp(h, [])
                P.check_when(c, cur, srows)
                hyps.append(c)
            except Exception as e:
                bad.append(f"- {str((h or {}).get('name'))[:40]}: rejected ({str(e)[:300]})")
        if len(hyps) >= K:
            break
        why = "\n".join(bad) or "- no usable candidates"
    print(f"usable hypotheses: {len(hyps)}", flush=True)
    built = []
    for i, h in enumerate(hyps[:K], 1):
        cand = {**h, "id": f"v{i}"}
        cand["vname"] = f"v{i}_{cand['name']}"[:60]
        dest = WS / "roots" / cand["id"]
        fb, ok = "", False
        for t in range(P.IMPL_TRIES):
            ok, fb = P.implement(client, bench, cand, F_ROOT, dest, feedback=fb)
            if ok:
                break
        print(f"  {cand['id']} {cand['slot']}/{cand['name']}: built={ok}", flush=True)
        if ok:
            built.append({"id": cand["id"], "slot": cand["slot"], "name": cand["name"], "root": str(dest),
                          "when": cand.get("when"), "edit_type": cand.get("edit_type")})
    (WS / "cands.json").write_text(json.dumps({"target_n": len(target), "built": built}, indent=1))
    print(f"built {len(built)}/{min(K, len(hyps))}", flush=True)


def run():
    _, target = f_train()
    cands = json.loads((WS / "cands.json").read_text())["built"]
    arms = [("F", F_ROOT)] + [(c["id"], Path(c["root"])) for c in cands]
    cfg = C.PROTOCOLS["mixed"]
    C.use_protocol(cfg)
    have = collections.Counter()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if not r.get("error"):
                have[(r["run_tag"], r["task_id"])] += 1
    for roll in (0, 1):
        order = arms[:] if roll == 0 else arms[::-1]
        for name, root in order:
            tag = f"i67_{name}_r{roll}"
            todo = [t for t in target if not have[(tag, t)]]
            if not todo:
                continue
            new = C.evaluate("mixed", "train", todo, root, llm_mod.LLM(), tag, OUT,
                             workers=int(os.environ.get("WORKERS", cfg["workers"])),
                             label={"method": "i67", "phase": "i67", "arm": name, "roll": roll})
            ok = [r for r in new if not r.get("error")]
            print(f"DONE {tag}: {sum(bool(r['success']) for r in ok)}/{len(ok)} errors {len(new) - len(ok)}",
                  flush=True)


def hyper_upper(strata):
    """One-sided exact p for 'candidate solves more' given per-task totals: convolution of hypergeometrics."""
    dist = {0: 1.0}
    obs = 0
    for a, na, b, nb in strata:
        m = a + b
        obs += a
        tot = math.comb(na + nb, m)
        h = {k: math.comb(na, k) * math.comb(nb, m - k) / tot for k in range(max(0, m - nb), min(na, m) + 1)}
        nd = collections.defaultdict(float)
        for x, px in dist.items():
            for k, pk in h.items():
                nd[x + k] += px * pk
        dist = nd
    return sum(p for x, p in dist.items() if x >= obs)


def analyse():
    _, target = f_train()
    Y = collections.defaultdict(lambda: collections.defaultdict(list))
    for l in OUT.read_text().splitlines():
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if r.get("error"):
            continue
        Y[r["arm"]][r["task_id"]].append(float(bool(r["success"])))
    res = {}
    for arm in sorted(a for a in Y if a != "F"):
        st_, dif, clean = [], [], 0
        for t in target:
            a, b = Y[arm].get(t, []), Y["F"].get(t, [])
            if not a or not b:
                continue
            st_.append((int(sum(a)), len(a), int(sum(b)), len(b)))
            dif.append(sum(a) / len(a) - sum(b) / len(b))
            clean += len(a) == 2 and sum(a) == 2 and len(b) == 2 and sum(b) == 0
        res[arm] = {"tasks": len(st_), "cand_solved": sum(s[0] for s in st_), "cand_n": sum(s[1] for s in st_),
                    "F_solved": sum(s[2] for s in st_), "F_n": sum(s[3] for s in st_),
                    "diff": round(sum(dif) / len(dif), 4) if dif else None, "clean_2v0": clean,
                    "p": round(hyper_upper(st_), 5) if st_ else 1.0}
    order = sorted(res, key=lambda a: res[a]["p"])
    for i, a in enumerate(order):  # Holm
        res[a]["holm_alpha"] = round(0.05 / (len(order) - i), 5)
        res[a]["pass"] = (all(res[o]["p"] <= res[o]["holm_alpha"] for o in order[:i + 1])
                          and (res[a]["diff"] or 0) >= 0.06 and res[a]["clean_2v0"] >= 4)
    for a in order:
        print(f"  {a}: {res[a]}")
    (WS / "stage1.json").write_text(json.dumps({"target_n": len(target), "results": res,
                                                "decision": "continue to val" if any(r["pass"] for r in res.values())
                                                else "close pool direction"}, indent=1))


if __name__ == "__main__":
    {"propose": propose, "run": run, "analyse": analyse}[sys.argv[1]]()
