"""I-80: the promising versions on the official test tasks, asked for by the user. Rules: docs/ideas_backlog.md.

  python scripts/i80_test.py freeze BENCH          copies the versions to be measured; they do not change afterwards
  python scripts/i80_test.py answer BENCH          the last step (I-77) on the stored test runs of the main table: each run with and without it
  python scripts/i80_test.py replace BENCH         one new roll of the table's DiffFork harness for the roll whose stored files were overwritten
  python scripts/i80_test.py runs BENCH ARM...     complete test runs, roll by roll, then the last step on each of them
  python scripts/i80_test.py analyse BENCH
Nothing measured here goes back to any search, and no version is chosen by it. Task ids and texts are never printed.
"""
from __future__ import annotations

import collections
import contextlib
import json
import os
import random
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i69_run as I  # noqa: E402
import i76_run as R  # noqa: E402
import i77_run as K  # noqa: E402
from baselines import b4_answer as A  # noqa: E402
from baselines import b4_bigmove as G  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines import common as C  # noqa: E402

WS = Path(os.environ.get("I80_WS", C.ROOT / "results" / "i80"))
MAIN = C.ROOT / "results" / "medium_luna6low"          # the runs of the main table
ROLLS, ALPHA = 3, 0.025
# (version, what it is compared with, on which runs): Holm over these; everything else is description
PRIMARY = [("table:DiffFork+answer", "table:DiffFork"), ("current+tool", "current"), ("current+tool+answer", "current"), ("MR", "current")]


def test_ids(bench):
    return C.protocol_tasks(bench, C.MEDIUM)["test"]


def refused(r):
    return str(r.get("error") or "").startswith("LLMError: the gateway")


def clean(rows):
    """The last run per (arm, roll, task) that the gateway did not refuse."""
    return {(r["method"], r["k"], r["task_id"]): r for r in rows if not refused(r)}


def best(items, score):
    return max(items, key=score, default=None)  # the earliest wins a tie


def freeze(bench):
    """The best version each laboratory has by its own registered score, after its registered check on questions the agent never saw."""
    d, info = WS / bench / "roots", {}
    d.mkdir(parents=True, exist_ok=True)
    D, L = json.loads((R.WS / "data.json").read_text()), R.WS / bench / "L"
    key = lambda s: s["met"] + s["answer"]
    ts = [(f"s{s}t{t['i']}", t) for s in range(1, 4) if (L / f"tool_session{s}.json").exists()
          for t in json.loads((L / f"tool_session{s}.json").read_text())["done"]]
    rs = [r for r in D["runs"] if r["task"] in set(D["select"])]
    for i, t in sorted(ts, key=lambda x: -key(x[1]["stats"])):
        if key(t["stats"]) <= key(D["base"]["fit"]):
            break
        out = T.replay_procs(t["code"], [r["queries"] for r in rs], 2)
        s = T.score(rs, out, D["evidence"], D["answers"], D["short"])
        if key(s) > key(D["base"]["select"]):
            (d / T.FILE).write_text(t["code"], encoding="utf-8")
            info["tool"] = {"id": i, "fit": T.line(t["stats"], D["base"]["fit"]), "select": T.line(s, D["base"]["select"])}
            break
    cur = Path(json.loads(I.CURRENT[bench].read_text())["root"])
    info["roots"] = {"H0": str(C.H0_ROOT), "current": str(cur),
                     "MR": json.loads((I.C.ROOT / "results" / "i69" / bench / "MR" / "final.json").read_text())["root"]}
    if "tool" in info:
        src = (d / T.FILE).read_text(encoding="utf-8")
        info["roots"] |= {"H0+tool": str(T.root_of(src, d / "h0_tool", C.H0_ROOT)), "current+tool": str(T.root_of(src, d / "current_tool", cur))}
    (WS / bench / "frozen.json").write_text(json.dumps(info, indent=1))
    print("tool", info.get("tool"), "\narms", sorted(info["roots"]))
    print("DONE freeze", flush=True)


def stage(bench):
    """The last step: the laboratory's finalist with the highest registered score, frozen the first time it is asked for."""
    f = WS / bench / "roots" / "answer_stage.py"
    if not f.exists():
        final = json.loads((K.WS / bench / "L" / "lab.json").read_text())["final"]
        t = best(final, lambda t: t["stats"]["solved"])
        if t is None:
            return None
        f.write_text(t["code"], encoding="utf-8")
        print(f"  last step frozen: {t['id']}; fit {t['stats']['before']:.1%} -> {t['stats']['solved']:.1%}, "
              f"unseen {t['select']['before']:.1%} -> {t['select']['solved']:.1%}", flush=True)
    return f.read_text(encoding="utf-8")


def finish_runs(bench, client, rows, host):
    """The last step on complete runs; runs without an answer keep their verdict."""
    src = stage(bench)
    if src is None:
        return
    cs = {}
    for r in rows:
        c = A.case(r, "finish")
        if c:
            cs[c["path"]] = {**c, "kind": "new"}
    K.Judge(bench, client, WS / bench / "answer.jsonl").all(src, cs, {"host": host}, 2 * I.WORKERS)
    print(f"  last step on {host}: {len(cs)} of {len(rows)} runs handed in an answer", flush=True)


def table_runs(bench):
    """The three stored test runs per method behind the main table."""
    from multi_run_compare import runs_of
    root = next(r["root"] for r in I.rows_of(MAIN / f"rerun_{bench}.jsonl") if r.get("run_tag") == f"b4_{bench}_test_r2")
    m = runs_of(MAIN, bench, root)
    b4 = next(k for k in m if k.startswith("B4"))
    mine = lambda x: all(A.own(r, json.loads(Path(r["trajectory_path"]).read_text())) for r in x)
    return {"table:" + n: [r for x in m[k][:ROLLS] if mine(x) for r in x] for n, k in (("H0", "H0"), ("DiffFork", b4))}


def replace(bench):
    """One new run per task of the main table's DiffFork harness, in place of the roll whose files a later run overwrote (see table_runs)."""
    root = table_runs(bench)["table:DiffFork"][0]["root"]
    split, ids = test_ids(bench)
    P.memo_search(bench)
    client, out, a = I.Meter(I.MODEL), WS / bench / "runs.jsonl", "table:DiffFork"
    mine = lambda: {t: r for (m, _, t), r in clean(I.rows_of(out)).items() if m == a}
    with open(WS / bench / "replace.log", "a") as log, contextlib.redirect_stdout(log):
        for _ in range(5):
            left = [t for t in ids if t not in mine()]
            if not left:
                break
            G.evaluate(bench, split, left, root, client, "i80_table_DiffFork_k0", out, I.WORKERS, {"phase": "test", "method": a, "k": 0})
    finish_runs(bench, client, list(mine().values()), a)
    print("DONE replace", flush=True)


def answer(bench):
    client = I.Meter(I.MODEL)
    for h, rs in table_runs(bench).items():
        finish_runs(bench, client, rs, h)
    print("DONE answer", flush=True)


def runs(bench, arms):
    split, ids = test_ids(bench)
    P.memo_search(bench)
    roots, client, out = json.loads((WS / bench / "frozen.json").read_text())["roots"], I.Meter(I.MODEL), WS / bench / "runs.jsonl"
    log = open(WS / bench / "runs.log", "a")
    for a in arms:
        if (Path(roots[a]) / T.FILE).exists():
            T.live((Path(roots[a]) / T.FILE).read_text(encoding="utf-8"))
    for k in range(ROLLS):
        for a in arms:
            for _ in range(5):  # runs the gateway refused are run again
                have = clean(I.rows_of(out))
                left = [t for t in ids if (a, k, t) not in have]
                if not left:
                    break
                with contextlib.redirect_stdout(log):
                    G.evaluate(bench, split, left, roots[a], client, f"i80_{a}_k{k}", out, I.WORKERS, {"phase": "test", "method": a, "k": k})
            print(f"  test runs {a} roll {k + 1} done", flush=True)
        for a in arms:
            finish_runs(bench, client, [r for (m, j, _), r in clean(I.rows_of(out)).items() if m == a and j == k], a)
    print("DONE runs " + " ".join(arms), flush=True)


def table(bench):
    """version -> task -> verdicts of its runs"""
    v = collections.defaultdict(lambda: collections.defaultdict(list))
    src, got = stage(bench), {}
    if src:
        h = K.hashlib.sha256(src.encode()).hexdigest()[:12]
        got = {r["key"]: r for r in I.rows_of(WS / bench / "answer.jsonl") if r["code"] == h}
    groups = table_runs(bench)
    for (m, _, _), r in clean(I.rows_of(WS / bench / "runs.jsonl")).items():
        groups.setdefault(m, []).append(r)
    for m, rs in groups.items():
        part = any(r["trajectory_path"] in got for r in rs)
        for r in rs:
            v[m][r["task_id"]].append(bool(r["success"]))
            if part:
                x = got.get(r["trajectory_path"])
                if x is None and A.case(r, "finish"):
                    continue  # not measured yet: seen in the number of runs
                v[m + "+answer"][r["task_id"]].append(bool(x["ok"]) if x else bool(r["success"]))
    return v


def compare(a, b, ids, seed=0, draws=20000):
    """One-sided sign-flip test on task means; bootstrap interval."""
    mean = lambda x: sum(x) / len(x)
    d, rng = [mean(a[t]) - mean(b[t]) for t in ids], random.Random(seed)
    obs = sum(d)
    p = (1 + sum(sum(x if rng.random() < .5 else -x for x in d) >= obs - 1e-9 for _ in range(draws))) / (draws + 1)
    bs = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(5000))
    return obs / len(d), bs[125], bs[4874], p, sum(x > 0 for x in d), sum(x < 0 for x in d)


def analyse(bench):
    ids, v = test_ids(bench)[1], table(bench)
    full = lambda m: all(len(v[m][t]) == ROLLS for t in ids) if m in v else False
    for m, x in v.items():
        n = sum(map(len, x.values()))
        print(f"{m}: {sum(sum(y) / len(y) for y in x.values()) / len(x):.1%} ({n} runs{'' if n == ROLLS * len(ids) else ', NOT COMPLETE'})")
    res = [(compare(v[a], v[b], ids), a, b) for a, b in PRIMARY if full(a) and full(b)]
    if len(res) < len(PRIMARY):
        print(f"{len(PRIMARY) - len(res)} registered comparisons still lack runs: no verdict yet")
    ok = True
    for j, ((m, lo, hi, p, w, l), a, b) in enumerate(sorted(res, key=lambda x: x[0][3])):
        ok = ok and p <= ALPHA / (len(PRIMARY) - j)
        print(f"{a} - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}, "
              f"threshold {ALPHA / (len(PRIMARY) - j):.4f}: {('pass' if ok else 'no') if len(res) == len(PRIMARY) else 'open'}")
    for a, b in (("table:H0+answer", "table:H0"), ("H0+tool", "H0"), ("H0+tool+answer", "H0"), ("current+answer", "current"), ("MR+answer", "current")):
        if full(a) and full(b):
            m, lo, hi, p, w, l = compare(v[a], v[b], ids)
            print(f"described: {a} - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    {"freeze": freeze, "answer": answer, "analyse": analyse, "replace": replace}[cmd](bench) if cmd != "runs" else runs(bench, sys.argv[3:])
    os._exit(0)  # the tool processes end with this one
