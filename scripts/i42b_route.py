"""I-42b: a last pipeline stage that keeps several harness versions and routes each task to the version of its group
(the user's idea I-42, made testable where tasks differ). Runs after a B4 run, from its saved runs; pre-registered in
docs/luna_results.md section 40. Nothing here is written for a benchmark or a task: groups are learned from the
train + val task texts, versions come from the B4 run, and every adoption is measured on held-out (val) runs with the
same null-calibrated rule as B4's own bake-off, then confirmed on fresh runs.

Steps
 1. Groups: spherical k-means of tf-idf hashed bags of words of the train + val instructions (h0/route.py features);
    k in 2..6 by mean silhouette (cosine), best of 5 seeds each.
 2. Library: B4's final harness F (the default), the bake-off finalists (full val runs already saved), and up to
    N_SPEC group specialists: tested edits whose train screen forks, restricted to one group, won at least MIN_NET more
    than they lost (W - L >= MIN_NET, W > L). A specialist is run ROLLS times on its group's val tasks only.
 3. F gets ROLLS full val runs (saved ones are reused).
 4. Per group with >= MIN_VAL val tasks: the contender with the best mean val outcome on the group's tasks is chosen if
    its margin over F exceeds the null-calibrated threshold (b4_nullcal.threshold, q=B4_NULLCAL_Q, contenders' runs
    pooled into the null) and it fully solves no fewer runs; then CONFIRM fresh rolls of it and of F on the group's val
    tasks must pass b4_nullcal.confirm. Otherwise the group keeps F.
 5. The router root (<ws>/i42b_router): frozen copies of F and the routed versions under routes/, router.json.

  B4_TAG=b4mix python3 scripts/i42b_route.py [--plan]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from baselines import common as C  # noqa: E402
from h0 import route as RT  # noqa: E402

DIM = int(os.environ.get("I42B_DIM", "2048"))
KS = tuple(int(x) for x in os.environ.get("I42B_KS", "2,3,4,5,6").split(","))
ROLLS = int(os.environ.get("I42B_ROLLS", "2"))
CONFIRM = int(os.environ.get("I42B_CONFIRM", "2"))
N_SPEC = int(os.environ.get("I42B_N_SPEC", "4"))
MIN_NET = int(os.environ.get("I42B_MIN_NET", "2"))
MIN_VAL = int(os.environ.get("I42B_MIN_VAL", "5"))


# ---------------------------------------------------------------- groups
def instructions(recs: list[dict]) -> dict[str, str]:
    out = {}
    for r in recs:
        if r["task_id"] in out or not r.get("trajectory_path"):
            continue
        try:
            ev = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8")).get("events", [])
        except Exception:
            continue
        t = next((e for e in ev if e.get("type") == "task"), None)
        if t is not None:
            out[r["task_id"]] = str(t.get("instruction") or "")
    return out


def fit_groups(texts: list[str], seed: int = 0) -> dict:
    tfm = np.array([RT.tf(t, DIM) for t in texts])
    df = (tfm > 0).sum(0)
    idf = np.log((1 + len(texts)) / (1 + df)) + 1.0
    X = tfm * idf
    X = X / np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-12)
    best = None
    for k in KS:
        for s in range(5):
            rng = np.random.default_rng(seed * 100 + s)
            cen = X[rng.choice(len(X), k, replace=False)]
            for _ in range(100):
                lab = (X @ cen.T).argmax(1)
                new = np.array([X[lab == j].sum(0) if (lab == j).any() else cen[j] for j in range(k)])
                new = new / np.maximum(np.linalg.norm(new, axis=1, keepdims=True), 1e-12)
                if np.allclose(new, cen):
                    break
                cen = new
            lab = (X @ cen.T).argmax(1)
            if len(set(lab.tolist())) < k:
                continue
            D = 1 - X @ X.T
            sil = []
            for i in range(len(X)):
                a = D[i, lab == lab[i]].sum() / max(1, (lab == lab[i]).sum() - 1)
                b = min(D[i, lab == j].mean() for j in range(k) if j != lab[i])
                sil.append((b - a) / max(a, b, 1e-12))
            m = float(np.mean(sil))
            if best is None or m > best["silhouette"] + 1e-9:
                best = {"k": k, "silhouette": round(m, 4), "centroids": cen, "labels": lab.tolist()}
    best["idf"] = idf.tolist()
    return best


# ---------------------------------------------------------------- runs
def load(out: Path) -> list[dict]:
    return [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()] if out.exists() else []


def runs_of(recs, root: Path, ids, phase_ok=None) -> dict[str, list[dict]]:
    h = C.tree_hash(root)
    by = defaultdict(list)
    for r in recs:
        if r.get("error") or r.get("fork_of") or r.get("split") != "val" or r.get("task_id") not in ids:
            continue
        if r.get("root") != str(root) or r.get("root_hash") not in (None, h):
            continue
        if phase_ok and r.get("phase") not in phase_ok:
            continue
        by[r["task_id"]].append(r)
    return by


def outcome(r) -> tuple[float, bool]:
    from baselines import b4_nullcal as NC
    return NC.outcome(r)


def stats(runs: list[dict]) -> tuple[float, float]:
    o = [outcome(r) for r in runs]
    return (sum(x for x, _ in o) / max(1, len(o)), sum(1 for _, s in o if s) / max(1, len(o)))


def freeze(src: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "meta.json"))
    return dest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="groups, library and saved evidence only; no new runs")
    a = ap.parse_args()
    cfg = C.PROTOCOLS["mixed"]
    C.use_protocol(cfg)
    os.environ.setdefault("B4_NULLCAL", "1")
    from baselines import b4_nullcal as NC
    from benchmarks.mixed import adapter as M
    tag = os.environ["B4_TAG"]
    ws = C.RUNS / tag / "mixed"
    out = C.OUT / f"{tag}_mixed.jsonl"
    log = json.loads((ws / "log.json").read_text(encoding="utf-8"))
    F = Path(log["final"]["root"])
    tasks = C.protocol_tasks("mixed", cfg)
    tr_ids, val_ids = list(tasks["train"][1]), list(tasks["val"][1])
    h0 = load(C.OUT / "h0_mixed.jsonl")
    texts = instructions(h0)
    ids = [t for t in tr_ids + val_ids if t in texts]
    g = fit_groups([texts[t] for t in ids])
    group = dict(zip(ids, g["labels"]))
    comp = defaultdict(lambda: defaultdict(int))
    for t in ids:
        comp[group[t]][M.bench_of(t)] += 1
    print(f"groups: k={g['k']} silhouette={g['silhouette']}")
    for j in sorted(comp):
        print(f"  group {j}: " + ", ".join(f"{b}={n}" for b, n in sorted(comp[j].items())) +
              f"; val tasks {sum(1 for t in val_ids if group.get(t) == j)}")
    recs = load(out)
    client = None

    def ensure(root: Path, tids: list[str], cid: str, rolls: int = ROLLS, phase_ok=None) -> dict[str, list[dict]]:
        nonlocal client, recs
        have = runs_of(recs, root, set(tids), phase_ok)
        for k in range(rolls):
            todo = [t for t in tids if len(have.get(t, [])) <= k]
            if not todo:
                continue
            if a.plan:
                print(f"  (plan) {cid}: {len(todo)} val runs to make for roll {k + 1}")
                continue
            if client is None:
                import llm as llm_mod
                client = llm_mod.LLM()
            new = C.evaluate("mixed", "val", todo, root, client, f"{tag}_mixed_i42b_{cid}_r{k + 1}", out,
                             workers=cfg["workers"], label={"method": "b4", "phase": "i42b", "cand": cid})
            for r in new:
                if not r.get("error"):
                    have[r["task_id"]].append(r)
        return have

    # library: finalists of the bake-off (their full val runs), then group specialists from the train screens
    fin_roots = {}
    for r in recs:
        if r.get("phase") == "bakeoff" and r.get("root"):
            fin_roots.setdefault(r.get("cand"), Path(r["root"]))
    lib = {f"fin_{c}": p for c, p in fin_roots.items() if p.exists() and p.resolve() != F.resolve()}
    wl = defaultdict(lambda: [0, 0])
    croot = {}
    for r in recs:
        if r.get("phase") != "screen" or not r.get("branched") or r.get("error") or r["task_id"] not in group:
            continue
        key = (r.get("cand"), group[r["task_id"]])
        croot[r.get("cand")] = Path(r["root"])
        if r["success"] and not r["src_success"]:
            wl[key][0] += 1
        elif r["src_success"] and not r["success"]:
            wl[key][1] += 1
    specs = sorted(((w - l, c, j) for (c, j), (w, l) in wl.items() if w - l >= MIN_NET and w > l
                    and croot[c].exists() and croot[c].resolve() not in {p.resolve() for p in lib.values()}
                    and croot[c].resolve() != F.resolve()), reverse=True)[:N_SPEC]
    print(f"library: F + {len(lib)} bake-off finalists + {len(specs)} group specialists "
          f"{[(c, j, net) for net, c, j in specs]}")
    Fruns = ensure(F, val_ids, "F", phase_ok=None)
    groups_val = defaultdict(list)
    for t in val_ids:
        if t in group:
            groups_val[group[t]].append(t)
    arm_runs = {name: ensure(p, val_ids, name) for name, p in lib.items()}  # finalists: saved runs only, as a rule
    spec_runs = {}
    for net, c, j in specs:
        spec_runs[(f"spec_{c}", j)] = (croot[c], ensure(croot[c], groups_val[j], f"spec_{c}_g{j}"))
    routes, report = {}, {}
    for j, vt in sorted(groups_val.items()):
        if len(vt) < MIN_VAL:
            report[j] = {"skipped": f"{len(vt)} val tasks < {MIN_VAL}"}
            continue
        ref = [x for t in vt for x in Fruns.get(t, [])]
        cont = {n: (lib[n], [x for t in vt for x in rr.get(t, [])]) for n, rr in arm_runs.items()}
        cont.update({n: (p, [x for t in vt for x in rr.get(t, [])]) for (n, jj), (p, rr) in spec_runs.items() if jj == j})
        cont = {n: v for n, v in cont.items() if v[1] and {x["task_id"] for x in v[1]} >= set(vt)}
        fs, fo = stats(ref)
        row = {"val_tasks": len(vt), "F": {"score": round(fs, 4), "solve": round(fo, 4), "n": len(ref)},
               "contenders": {n: dict(zip(("score", "solve"), map(lambda x: round(x, 4), stats(v[1]))))
                              for n, v in cont.items()}}
        if not cont or a.plan:
            report[j] = row
            continue
        best = max(cont, key=lambda n: stats(cont[n][1])[0])
        bs, bo = stats(cont[best][1])
        need = NC.threshold(ref, len(cont), ROLLS, halving=False, fixed_ref=True,
                            arms=[x for v in cont.values() for x in v[1]])
        row.update(best=best, need=round(need, 4), margin=round(bs - fs, 4))
        if bs - fs > need and bo >= fo:
            def roll(side, k, best=best, vt=vt, j=j):
                root = cont[best][0] if side == "winner" else F
                name = best if side == "winner" else "F"
                return [x for x in C.evaluate("mixed", "val", vt, root, client, f"{tag}_mixed_i42b_conf_g{j}_{name}_r{k + 1}",
                                              out, workers=cfg["workers"],
                                              label={"method": "b4", "phase": "i42b_confirm", "cand": name})
                        if not x.get("error")]
            if client is None:
                import llm as llm_mod
                client = llm_mod.LLM()
            row["confirm"] = NC.confirm(roll, CONFIRM)
            if row["confirm"]["pass"]:
                routes[j] = best
        report[j] = row
        print(f"  group {j}: {json.dumps(row, default=str)[:600]}", flush=True)
    res = {"k": g["k"], "silhouette": g["silhouette"], "routes": routes, "groups": report,
           "library": {n: str(p) for n, p in lib.items()},
           "specialists": [(c, j, net) for net, c, j in specs]}
    if a.plan:
        print(json.dumps(res, indent=1, default=str)[:4000])
        return
    dest = ws / "i42b_router"
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "routes").mkdir(parents=True)
    names = {"F": F, **{n: lib.get(n) or next(p for (nn, _), (p, _) in spec_runs.items() if nn == n)
                        for n in set(routes.values())}}
    hashes = {n: C.tree_hash(freeze(p, dest / "routes" / n)) for n, p in names.items()}
    cen = [list(map(float, c)) for c in g["centroids"]]
    (dest / "router.json").write_text(json.dumps({"dim": DIM, "idf": g["idf"], "centroids": cen,
                                                  "routes": {str(j): n for j, n in routes.items()}, "default": "F",
                                                  "hashes": hashes}), encoding="utf-8")
    # the router's own groups must be the ones measured: re-route every train + val task through it
    agree = sum(RT.route_of(dest, texts[t])[1] == group[t] for t in ids)
    res.update(router=str(dest), router_hash=C.tree_hash(dest), group_agreement=f"{agree}/{len(ids)}")
    (ws / "i42b.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print("I42B", json.dumps({k: res[k] for k in ("k", "routes", "router_hash", "group_agreement")}), flush=True)


if __name__ == "__main__":
    main()
