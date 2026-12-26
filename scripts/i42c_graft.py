"""I-42c: graft, not route. A last pipeline stage after a B4 run on the mixed benchmark (the user's idea I-42, in the
form found with Gemini's review, docs/ideas_backlog.md I-42c; pre-registered in docs/luna_results.md section 41).

I-42b routes a group of tasks to a whole other harness, which loses everything B4's final harness F learned after that
harness was built. I-42c keeps F as the shared trunk and grafts one screened edit onto it, switched on only for the
tasks of one group: tasks of group g run F + e, every other task runs F. Nothing is written by hand: groups come from
the task texts (as I-42b), edits come from B4's own screen, and B4's `compose` places them on F.

Steps (per group g with >= MIN_VAL val tasks; R = R_BIG rolls if the group has >= BIG val tasks, else R_SMALL;
M_g = M_BIG or M_SMALL contenders). Revised after Gemini's review of the statistics (round 3), before any I-42c number.
 1. Candidates: every edit B4 screened on train forks (any round), with its train fork W/L inside group g.
    Kept if W - L >= MIN_NET, W >= MIN_W, compose(e, F) passes the static gate, and F does not already hold e
    (the graft's tree differs from F's). MIN_W and M_BIG = 2 are the rounds 38-40 amendment (section 41).
 2. Sources: R fresh full val runs of F per val task of g (phase i42c_src). F's earlier val runs are never used: they
    helped choose F (bake-off, prune), and a run picked for being lucky or unlucky biases d.
 3. Gate 0, no model calls: dry replay of F + e on every source. Kept if touched tasks >= max(3, ceil(0.1 n_g)) and
    touched (task, roll) pairs >= min_pairs(M_g) (fewer cannot reach p <= ALPHA / M_g even if every one is a win).
    Rank: later round first, then train W - 1.5 L, then W; the first M_g go on.
 4. Live paired forks: F + e forked from each touched source at its divergence step (b4_diff.run_diff); the step is
    the first request that differs, known before the model answers. d[i][r] = success(fork) - success(source); 0
    for an untouched source (both runs are the same run there).
 5. e* = the contender with the best D (all R rolls); a tie goes to the higher Gate 0 rank.
 6. Accept e* iff (i) exact one-sided sign test over the pairs that differ (K+ fork-only wins, K- source-only wins,
    p = P(Binomial(K+ + K-, 1/2) >= K+), a paired roll-noise null) has p <= ALPHA / (number of contenders);
    (ii) D = mean over the group's val tasks of the task's mean d >= GAIN_BIG or GAIN_SMALL; (iii) tasks with
    mean d > 0 >= BREADTH_BIG / BREADTH_SMALL and that count minus tasks with mean d < 0 >= 2; (iv) the mean d of a
    roll is > 0 on at least ceil(R / 2) of the R rolls.
 7. Diagnostics, not used to accept: (a) interference: share of screened edits with train W - L >= +2 in one group
    and <= -1 in another; (b) F + e* ungated, forked on fresh F val runs of the other groups (DIAG_ROLLS rolls):
    D_other.
 8. Output <ws>/i42c_router: group g -> F + e*_g when accepted, else F (h0/route.py router, as I-42b; the group
    centroids are fitted on train + val only and frozen, a test task goes to its nearest centroid), and
    <ws>/i42c_ungated: F with every accepted e* stacked on it, for the test ablation. When two accepted edits change
    the same slot they cannot be stacked: that is recorded as a slot collision and the ablation is F + the accepted
    e* with the highest D alone. No accepted group: I-42c is F (nothing is loosened).

  B4_TAG=b4mix python3 scripts/i42c_graft.py [--plan]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("B4_RESUME", "1")  # run_diff and evaluate pick up saved records after a restart

from baselines import common as C  # noqa: E402
from h0 import route as RT  # noqa: E402

_spec = importlib.util.spec_from_file_location("i42b_route", ROOT / "scripts" / "i42b_route.py")
IB = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(IB)

MIN_NET = int(os.environ.get("I42C_MIN_NET", "2"))
MIN_VAL = int(os.environ.get("I42C_MIN_VAL", "5"))
BIG = int(os.environ.get("I42C_BIG", "20"))
R_BIG, R_SMALL = int(os.environ.get("I42C_R_BIG", "3")), int(os.environ.get("I42C_R_SMALL", "5"))
M_BIG, M_SMALL = int(os.environ.get("I42C_M_BIG", "2")), int(os.environ.get("I42C_M_SMALL", "2"))
MIN_W = int(os.environ.get("I42C_MIN_W", "3"))  # rounds 38-40 amendment: at least MIN_W train fork wins in the group
ALPHA = float(os.environ.get("I42C_ALPHA", "0.033"))
GAIN_BIG, GAIN_SMALL = float(os.environ.get("I42C_GAIN_BIG", "0.05")), float(os.environ.get("I42C_GAIN_SMALL", "0.12"))
BREADTH_BIG, BREADTH_SMALL = int(os.environ.get("I42C_BREADTH_BIG", "3")), int(os.environ.get("I42C_BREADTH_SMALL", "2"))
DIAG_ROLLS = int(os.environ.get("I42C_DIAG_ROLLS", "2"))


# ---------------------------------------------------------------- statistics (pure; tests/test_i42c.py)
def group_stat(d: dict[str, list[float]], n_tasks: int) -> float:
    """D: mean over the group's n_tasks val tasks of each task's mean d (a task with no entry counts 0)."""
    return sum(sum(v) / len(v) for v in d.values() if v) / max(1, n_tasks)


def min_pairs(m: int) -> int:
    """Fewest pairs that differ for which the sign test can reach p <= ALPHA / m (all of them wins: 0.5 ** k)."""
    return math.ceil(math.log2(max(1, m) / ALPHA) - 1e-9)


def sign_p(d: dict[str, list[float]]) -> float:
    """Exact one-sided sign test (McNemar) over the (task, roll) pairs that differ: P(Binomial(K+ + K-, 1/2) >= K+).
    A fork and its own source are exchangeable when the edit changes nothing, so each such pair is a fair coin; the
    same as flipping each d independently. It tests roll noise on these tasks, not task sampling."""
    kp = sum(1 for v in d.values() for x in v if x > 0)
    km = sum(1 for v in d.values() for x in v if x < 0)
    k = kp + km
    return sum(math.comb(k, i) for i in range(kp, k + 1)) / 2 ** k if k else 1.0


def breadth(d: dict[str, list[float]]) -> tuple[int, int]:
    """(tasks whose mean d > 0, tasks whose mean d < 0)."""
    m = [sum(v) / len(v) for v in d.values() if v]
    return sum(1 for x in m if x > 0), sum(1 for x in m if x < 0)


def rolls_up(d: dict[str, list[float]], n_rolls: int) -> int:
    """Rolls whose mean d over the group's tasks is > 0."""
    return sum(1 for r in range(n_rolls) if sum(v[r] for v in d.values() if len(v) > r) > 0)


def decide(d: dict[str, list[float]], n_tasks: int, n_rolls: int, m: int, big: bool) -> dict:
    """The pre-registered acceptance of one group's chosen contender. d[task] = list of length n_rolls (0 where the
    source was not touched); m = number of contenders that went to live forks (Bonferroni)."""
    D = group_stat(d, n_tasks)
    p = sign_p(d)
    w, l = breadth(d)
    up = rolls_up(d, n_rolls)
    gain, need_w = (GAIN_BIG, BREADTH_BIG) if big else (GAIN_SMALL, BREADTH_SMALL)
    checks = {"p": p <= ALPHA / max(1, m), "gain": D >= gain, "breadth": w >= need_w and w - l >= 2,
              "rolls": up >= math.ceil(n_rolls / 2)}
    return {"D": round(D, 4), "p": round(p, 5), "alpha": round(ALPHA / max(1, m), 5), "tasks_up": w, "tasks_down": l,
            "pairs_up": sum(1 for v in d.values() for x in v if x > 0),
            "pairs_down": sum(1 for v in d.values() for x in v if x < 0), "rolls_up": up,
            "checks": checks, "accept": all(checks.values())}


def select(contenders: dict[str, dict[str, list[float]]], n_tasks: int) -> str | None:
    """e*: best D over all rolls (Bonferroni over the contenders holds for any choice among them); a tie goes to
    the first contender, i.e. the higher Gate 0 rank."""
    return max(contenders, key=lambda c: group_stat(contenders[c], n_tasks)) if contenders else None


def rank_key(rnd: int, w: int, l: int) -> tuple:
    """Gate 0 order: later round first, then train W - 1.5 L (a clean 2/0 above a churning 12/10), then W."""
    return (-rnd, -(w - 1.5 * l), -w)


def interference(wl: dict[tuple[str, int], list[int]]) -> dict:
    """Share of screened edits that won (W - L >= +2) in one group and lost (W - L <= -1) in another."""
    by = defaultdict(dict)
    for (c, g), (w, l) in wl.items():
        by[c][g] = w - l
    conf = [c for c, v in by.items() if any(x >= 2 for x in v.values()) and any(x <= -1 for x in v.values())]
    return {"edits": len(by), "conflicting": len(conf), "share": round(len(conf) / max(1, len(by)), 4)}


# ---------------------------------------------------------------- pipeline stage
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="groups, candidates, Gate 0 only; no live runs")
    a = ap.parse_args()
    cfg = C.PROTOCOLS["mixed"]
    C.use_protocol(cfg)
    from baselines import b4_comp as BC
    from baselines import b4_diff as D
    from benchmarks.mixed import adapter as M
    tag = os.environ["B4_TAG"]
    ws = C.RUNS / tag / "mixed"
    out = C.OUT / f"{tag}_mixed.jsonl"
    log = json.loads((ws / "log.json").read_text(encoding="utf-8"))
    F = Path(os.environ.get("I42C_F") or log["final"]["root"])  # I42C_F: the frozen final harness, before log.json has it
    tasks = C.protocol_tasks("mixed", cfg)
    tr_ids, val_ids = list(tasks["train"][1]), list(tasks["val"][1])
    texts = IB.instructions(IB.load(C.OUT / "h0_mixed.jsonl"))
    ids = [t for t in tr_ids + val_ids if t in texts]
    g = IB.fit_groups([texts[t] for t in ids])
    group = dict(zip(ids, g["labels"]))
    comp = defaultdict(lambda: defaultdict(int))
    for t in ids:
        comp[group[t]][M.bench_of(t)] += 1
    print(f"groups: k={g['k']} silhouette={g['silhouette']}", flush=True)
    for j in sorted(comp):
        print(f"  group {j}: " + ", ".join(f"{b}={n}" for b, n in sorted(comp[j].items())), flush=True)
    recs = IB.load(out)
    gws = ws / "i42c"
    gws.mkdir(parents=True, exist_ok=True)
    cache = BC.ref_cache("mixed", F)
    client = None

    def get_client():
        nonlocal client
        if client is None:
            import llm as llm_mod
            client = llm_mod.LLM()
        return client

    # 1. candidates and their train W/L per group
    wl = defaultdict(lambda: [0, 0])
    croot, cround = {}, {}
    for r in recs:
        if r.get("phase") != "screen" or not r.get("branched") or r.get("error") or r["task_id"] not in group:
            continue
        key = str(r["root"])
        croot[key], cround[key] = Path(r["root"]), int(r.get("round") or 0)
        if r["success"] and not r["src_success"]:
            wl[(key, group[r["task_id"]])][0] += 1
        elif r["src_success"] and not r["success"]:
            wl[(key, group[r["task_id"]])][1] += 1
    inter = interference(wl)
    print(f"interference: {inter}", flush=True)
    grafts = {}

    def graft(key: str) -> Path | None:
        if key not in grafts:
            src = croot[key]
            try:
                meta = json.loads((src / "meta.json").read_text(encoding="utf-8"))
            except Exception:
                grafts[key] = None
                return None
            if not meta.get("slot") or not meta.get("variant") or not meta.get("parent"):
                grafts[key] = None
                return None
            row = {"slot": meta["slot"], "variant": meta["variant"], "_parent": Path(meta["parent"]),
                   "id": meta.get("cand") or src.name, "guard": bool(meta.get("guard"))}
            grafts[key] = BC.compose(src, row, F, gws / "roots" / f"graft_{src.name}")
        return grafts[key]

    def ensure_src(vt: list[str], R: int) -> dict[str, list[dict]]:
        """R fresh F val runs per task (phase i42c_src; saved ones of that phase reused after a restart)."""
        have = IB.runs_of(IB.load(out), F, set(vt), phase_ok={"i42c_src"})
        for k in range(R):
            todo = [t for t in vt if len(have.get(t, [])) <= k]
            if not todo:
                continue
            if a.plan:
                print(f"  (plan) {len(todo)} fresh F val runs to make for roll {k + 1}", flush=True)
                continue
            for x in C.evaluate("mixed", "val", todo, F, get_client(), f"{tag}_mixed_i42c_F_r{k + 1}", out,
                                workers=cfg["workers"], label={"method": "b4", "phase": "i42c_src"}):
                if not x.get("error"):
                    have[x["task_id"]].append(x)
        return {t: sorted(have.get(t, []), key=lambda x: x["run_tag"])[:R] for t in vt}

    groups_val = defaultdict(list)
    for t in val_ids:
        if t in group:
            groups_val[group[t]].append(t)
    report, accepted = {}, {}
    for j, vt in sorted(groups_val.items()):
        n = len(vt)
        if n < MIN_VAL:
            report[j] = {"skipped": f"{n} val tasks < {MIN_VAL}"}
            continue
        big = n >= BIG
        R, M_g = (R_BIG, M_BIG) if big else (R_SMALL, M_SMALL)
        cands = [k for (k, jj), (w, l) in wl.items() if jj == j and w - l >= MIN_NET and w >= MIN_W]
        # rounds 38-40 amendment: only edits F does not already hold (grafting one gives back F's own tree)
        cands = [k for k in cands if graft(k) is not None and C.tree_hash(graft(k)) != C.tree_hash(F)]
        row = {"val_tasks": n, "rolls": R, "candidates": len(cands)}
        # 2. sources: R fresh F val runs per task (a plan previews Gate 0 on F's saved val runs instead)
        srcs = ensure_src(vt, R)
        if a.plan:
            prev = IB.runs_of(recs, F, set(vt))
            srcs = {t: sorted(prev.get(t, []), key=lambda x: x["run_tag"])[:R] for t in vt}
        flat = [x for t in vt for x in srcs[t]]
        # 3. Gate 0
        gate = []
        for k in cands:
            dry = D.run_diff("mixed", "val", flat, graft(k), F, get_client(),
                             f"{tag}_mixed_i42c_{croot[k].name}_g{j}", None, cache, dry=True, workers=cfg["workers"])
            br = {x["fork_of"] for x in dry if x.get("branched")}
            touched = {x["task_id"] for x in dry if x.get("branched")}
            w, l = wl[(k, j)]
            if len(touched) >= max(3, math.ceil(0.1 * n)) and len(br) >= min_pairs(M_g):
                gate.append((rank_key(cround[k], w, l), k, br))
            print(f"  group {j} gate0 {croot[k].name}: touched {len(touched)}/{n} tasks, {len(br)}/{len(flat)} "
                  f"pairs, train W/L {w}/{l}", flush=True)
        gate.sort(key=lambda x: x[0])
        gate = gate[:M_g]
        row["gate0"] = [croot[k].name for _, k, _ in gate]
        if a.plan or not gate:
            report[j] = row
            continue
        # 4. live paired forks
        conts = {}
        for _, k, br in gate:
            todo = [x for x in flat if x["trajectory_path"] in br]
            got = {x["fork_of"]: x for x in D.run_diff("mixed", "val", todo, graft(k), F, get_client(),
                                                         f"{tag}_mixed_i42c_{croot[k].name}_g{j}", out, cache,
                                                         workers=cfg["workers"],
                                                         label={"method": "b4", "phase": "i42c", "cand": croot[k].name})}
            d = {}
            for t in vt:
                v = []
                for s in srcs[t]:
                    f = got.get(s["trajectory_path"])
                    v.append(0.0 if f is None or f.get("error") or not f.get("branched")
                             else float(bool(f["success"])) - float(bool(s["success"])))
                d[t] = v
            conts[k] = d
        # 5-6. e* by D over all rolls; Bonferroni over the contenders that went to live forks
        best = select(conts, n)
        dec = decide(conts[best], n, R, len(conts), big)
        row.update(best=croot[best].name, decision=dec,
                   contenders={croot[k].name: round(group_stat(v, n), 4) for k, v in conts.items()})
        if dec["accept"]:
            accepted[j] = best
        report[j] = row
        print(f"  group {j}: {json.dumps(row, default=str)[:700]}", flush=True)
    res = {"k": g["k"], "silhouette": g["silhouette"], "interference": inter, "groups": report,
           "accepted": {str(j): croot[k].name for j, k in accepted.items()}}
    if a.plan:
        print(json.dumps(res, indent=1, default=str)[:4000])
        return
    # 7b. diagnostic: each accepted edit ungated, on the other groups' val sources
    diag = {}
    for j, k in accepted.items():
        others = [t for jj, vt in groups_val.items() if jj != j for t in vt]
        osrc = ensure_src(others, DIAG_ROLLS)
        flat = [x for t in others for x in osrc[t]]
        dry = D.run_diff("mixed", "val", flat, graft(k), F, get_client(), f"{tag}_mixed_i42c_{croot[k].name}_off{j}",
                         None, cache, dry=True, workers=cfg["workers"])
        br = {x["fork_of"] for x in dry if x.get("branched")}
        got = {x["fork_of"]: x for x in D.run_diff("mixed", "val", [x for x in flat if x["trajectory_path"] in br],
                                                     graft(k), F, get_client(), f"{tag}_mixed_i42c_{croot[k].name}_off{j}",
                                                     out, cache, workers=cfg["workers"],
                                                     label={"method": "b4", "phase": "i42c_diag", "cand": croot[k].name})}
        d = defaultdict(list)
        for s in flat:
            f = got.get(s["trajectory_path"])
            d[s["task_id"]].append(0.0 if f is None or f.get("error") or not f.get("branched")
                                   else float(bool(f["success"])) - float(bool(s["success"])))
        diag[str(j)] = {"edit": croot[k].name, "D_other": round(group_stat(d, len(others)), 4),
                        "touched_other": len({s["task_id"] for s in flat if s["trajectory_path"] in br}),
                        "other_tasks": len(others)}
    res["diag_ungated"] = diag
    # 8. outputs
    dest = ws / "i42c_router"
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "routes").mkdir(parents=True)
    names = {"F": F, **{f"graft_g{j}": graft(k) for j, k in accepted.items()}}
    hashes = {nm: C.tree_hash(IB.freeze(p, dest / "routes" / nm)) for nm, p in names.items()}
    cen = [list(map(float, c)) for c in g["centroids"]]
    (dest / "router.json").write_text(json.dumps({"dim": IB.DIM, "idf": g["idf"], "centroids": cen,
                                                  "routes": {str(j): f"graft_g{j}" for j in accepted}, "default": "F",
                                                  "hashes": hashes}), encoding="utf-8")
    agree = sum(RT.route_of(dest, texts[t])[1] == group[t] for t in ids)
    res.update(router=str(dest), router_hash=C.tree_hash(dest), group_agreement=f"{agree}/{len(ids)}")
    if accepted:  # the ablation: the accepted edits on F for every task (no group gate), highest D first
        order = sorted(accepted, key=lambda j: -report[j]["decision"]["D"])
        metas = {j: json.loads((croot[accepted[j]] / "meta.json").read_text(encoding="utf-8")) for j in order}
        wins = [({"id": croot[accepted[j]].name, "slot": metas[j]["slot"], "vname": metas[j]["variant"],
                  "guard": bool(metas[j].get("guard"))}, graft(accepted[j])) for j in order]
        ung, stacked = BC.stack_root(gws, wins, F)
        if len(stacked) < len(wins):  # two accepted edits change the same slot: a structural conflict
            ung, stacked = wins[0][1], [wins[0][0]["id"]]
            res["slot_collision"] = [w[0]["id"] for w in wins]
        res.update(ungated=str(IB.freeze(ung, ws / "i42c_ungated")), ungated_stacked=stacked)
    (ws / "i42c.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("I42C", json.dumps({k: res.get(k) for k in ("k", "accepted", "router_hash", "group_agreement",
                                                      "interference", "diag_ungated")}), flush=True)


if __name__ == "__main__":
    main()
