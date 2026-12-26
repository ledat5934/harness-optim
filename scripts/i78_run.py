"""I-78, first test: does an agent find by itself, and again and again, where runs are lost (baselines/b4_lossmap.py)?

  python scripts/i78_run.py data BENCH        stored training runs -> runs_fit.json, runs_unseen.json
  python scripts/i78_run.py maps BENCH        five independent sessions
  python scripts/i78_run.py analyse           the registered rule over all benchmarks
Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import json
import os
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i69_run as I  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_lossmap as M  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines import common as C  # noqa: E402

WS = Path(os.environ.get("I78_WS", C.ROOT / "results" / "i78"))
SRC = {"browsecomp_plus": "results/medium_luna6low/{}_browsecomp_plus.jsonl", "appworld": "results/medium_luna6low/{}_appworld.jsonl",
       "terminal_bench2": "results/tb2mid/{}_terminal_bench2.jsonl"}
OWN = {"browsecomp_plus": "b4v8", "appworld": "b4v8", "terminal_bench2": "b4tb2v9"}
FULL = ("sig_train", "inc_train")  # phases of the main pipeline whose runs are complete and on training tasks
SESSIONS, SEED, UNSEEN, H0_RUNS, OWN_RUNS, CUT = 5, 78, 0.3, 3, 5, 12000


def rows(bench):
    ok = lambda r: not r.get("error") and r.get("trajectory_path") and Path(r["trajectory_path"]).exists()
    h0 = [r for r in I.rows_of(C.ROOT / SRC[bench].format("h0")) if r.get("phase") == "train" and ok(r)]
    ids = {r["task_id"] for r in h0}
    return h0, [r for r in I.rows_of(C.ROOT / SRC[bench].format(OWN[bench])) if r.get("phase") in FULL and r["task_id"] in ids and ok(r)]


def record(r, task, fin, ref):
    ins, steps, sub, said = "", [], None, ""
    traj = json.loads(Path(r["trajectory_path"]).read_text())
    for e in traj["events"]:
        if e["type"] == "task":
            ins = str(e.get("instruction") or "")
        elif e["type"] == "llm":
            said = str(e.get("content") or "")
        elif e["type"] == "step":
            args = {k: v if isinstance(v, (int, float, bool)) else str(v)[:CUT] for k, v in (e.get("args") or {}).items()}
            if e["tool"] == fin:
                sub = {"tool": e["tool"], "args": args}
            else:
                steps.append({"tool": e["tool"], "args": args, "text": str(e.get("observation") or "")[:CUT], "said": said[:4000]})
            said = ""
    if sub is None and steps and (traj.get("outcome") or {}).get("stopped") == "done":  # no finish tool: the call that ended the run
        x = steps.pop()
        sub = {"tool": x["tool"], "args": x["args"]}
    return {"task": task, "instruction": ins, "reference": ref, "steps": steps, "submitted": sub, "ok": bool(r["success"])}


def finish_of(bench, h0):
    return P.B.resolve_finish(bench, h0)


def data(bench):
    h0, own = rows(bench)
    ids = sorted({r["task_id"] for r in h0})
    ref = C.adapter(bench).references(ids) if bench == "browsecomp_plus" else {}
    random.Random(SEED).shuffle(ids)
    num, cut = {t: i for i, t in enumerate(ids, 1)}, round(len(ids) * (1 - UNSEEN))
    fin, out = finish_of(bench, h0), {"fit": [], "unseen": []}
    for name, rs, n in (("h0", h0, H0_RUNS), ("own", own, OWN_RUNS)):
        for t in ids:
            mine = [r for r in rs if r["task_id"] == t]
            for r in random.Random(f"{name}{num[t]}").sample(mine, min(n, len(mine))):
                out["fit" if num[t] <= cut else "unseen"].append(record(r, num[t], fin, ref.get(t, "")))
    d = WS / bench
    d.mkdir(parents=True, exist_ok=True)
    for k, v in out.items():
        (d / f"runs_{k}.json").write_text(json.dumps(v))
        by = collections.defaultdict(list)
        for r in v:
            by[r["task"]].append(r["ok"])
        print(f"{bench} {k}: {len(v)} runs of {len(by)} tasks, solved {sum(r['ok'] for r in v) / len(v):.0%}, tasks with both kinds of runs "
              f"{sum(0 < sum(x) < len(x) for x in by.values())}, nothing submitted {sum(r['submitted'] is None for r in v)}")


def maps(bench):
    d = WS / bench
    sys.stderr = open(d / "maps.log", "a", buffering=1)
    fit = json.loads((d / "runs_fit.json").read_text())
    h0, _ = rows(bench)
    ids, client = sorted({r["task_id"] for r in h0}), I.Meter(I.MODEL)
    used = sorted({s["tool"] for r in fit for s in r["steps"]})
    linter = P.B.Linter(sorted({r["instruction"] for r in fit}), ids, set(used))
    fin, ad = finish_of(bench, h0), C.adapter(bench)
    tl = "\n".join(f"  {t['function']['name']}({', '.join(t['function']['parameters'].get('properties', {}))}): {t['function']['description']}"
                   for t in ad.TOOLS if t["function"]["name"] != fin)
    ctx = {"tools": tl, "n_runs": len(fit), "n_tasks": len({r["task"] for r in fit}), "solved": sum(r["ok"] for r in fit) / len(fit),
           "reference": "the reference answer" if bench == "browsecomp_plus" else '"" (there is none)', "imports": ", ".join(sorted(P.IMPORTS))}
    P.MAX_LITERAL = G.MAX_LITERAL

    def check(code, final):
        return T.safe(code, P.IMPORTS) or (final and P.lint_code(code, linter, [bench, bench.split("_")[0]])) or ""

    def one(s):
        done = M.session(client, bench, ctx, d / "runs_fit.json", check, d / f"map_session{s}.json")
        best = max(done, key=lambda m: (m["stats"]["located"], -m["i"]), default=None)
        if best is None:
            return None
        u = M.measure(best["code"], d / "runs_unseen.json", strict=False)
        return {"s": s, "map": best["i"], "seen": best["stats"], "unseen": u, "all_tops": [m["stats"]["top"] for m in done]}
    with ThreadPoolExecutor(SESSIONS) as ex:
        got = [x for x in ex.map(one, range(1, SESSIONS + 1)) if x]
    (d / "maps.json").write_text(json.dumps(got, ensure_ascii=False, indent=1))
    print(f"DONE maps, {len(got)} sessions, tokens {client.used}", flush=True)


def analyse():
    """Registered: a session holds if at least half of the checkpoints valid on the seen tasks are valid on the unseen ones. A benchmark is
    settled if 4 of 5 sessions hold and 4 of 5 name the same part first. Go on if at least 2 of 3 benchmarks are settled."""
    n = 0
    for b in SRC:
        f = WS / b / "maps.json"
        if not f.exists():
            print(b, "not complete")
            return
        holds, tops = 0, collections.Counter()
        for x in json.loads(f.read_text()):
            good = [i for i, c in enumerate(x["seen"]["checkpoints"]) if c["valid"]]
            again = [i for i in good if "refused" not in x["unseen"] and x["unseen"]["checkpoints"][i]["valid"]]
            h = bool(good) and 2 * len(again) >= len(good)
            holds += h
            tops[x["seen"]["top"]] += 1
            print(f"  {b} session {x['s']}: valid {len(good)}, again on unseen tasks {len(again)}, holds {h}; located {x['seen']['located']:.0%} of runs, failed "
                  f"{x['seen']['failed']:.0%}; value {x['seen']['value']}; first {x['seen']['top']}")
        top, m = tops.most_common(1)[0]
        ok = holds >= 4 and m >= 4
        n += ok
        print(f"{b}: {holds} of {SESSIONS} sessions hold, {m} name '{top}' first: {'settled' if ok else 'not settled'}")
    print("GO" if n >= 2 else "STOP", f"({n} of {len(SRC)} benchmarks settled)")


if __name__ == "__main__":
    {"data": lambda: data(sys.argv[2]), "maps": lambda: maps(sys.argv[2]), "analyse": analyse}[sys.argv[1]]()
    os._exit(0)
