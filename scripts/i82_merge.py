"""I-82, the pipeline's merge step: which of the parts that separate searches found from H0 belong in ONE harness? Rules: docs/ideas_backlog.md.

A part is a harness found by a search (the base; I-92 gives one that only exists with the tool), a search tool (I-76, I-89), or a last step
(I-77). Every base is run with and without the tool on the 45 questions that no laboratory session saw (15 hidden training questions, 30
validation questions); the last step acts after the last tool call, so it is measured on those same runs. The share of solved questions decides,
the simpler harness wins a tie, and H0 itself is one of the arms. No person chooses a combination.

  python scripts/i82_merge.py merge BENCH      runs, halving, the choice -> final.json
  python scripts/i82_merge.py confirm BENCH    one batch on the 300 confirmation tasks for I-76 (four arms) and I-82 (the chosen harness against the
                                               main pipeline's harness), all arms side by side; `i76_run.py analyse` reads the same runs
  python scripts/i82_merge.py analyse BENCH
"""
from __future__ import annotations

import collections
import contextlib
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i80_test as M  # noqa: E402

I, R, K, A, G, P, T, C = M.I, M.R, M.K, M.A, M.G, M.P, M.T, M.C
WS = Path(os.environ.get("I82_WS", C.ROOT / "results" / "i82"))
FIRST, KEPT, MORE = 3, 3, 3      # rolls of every arm / arms that go on / their extra rolls
CONFIRM_ROLLS, ALPHA, REF = 2, 0.025, "current"
TOOL, STEP, LAP = "+tool", "+answer", "lap2"


def parts(bench):
    """What the searches delivered, each chosen by its own registered rule on training tasks; no confirmation or test result enters. The whole
    program of I-72 is not a base here: it was built for 100 tool calls per run, everything here has the benchmark's 25."""
    read = lambda f: json.loads(f.read_text()) if f.exists() else None
    bases = {"H0": C.H0_ROOT, REF: json.loads(I.CURRENT[bench].read_text())["root"], 
             "MR": read(C.ROOT / "results/i69" / bench / "MR/final.json")["root"]}
    tool, step = read(R.WS / bench / "L" / "final.json"), K.WS / bench / "L" / "answer_stage.py"
    lap = read(C.ROOT / "results/i92" / bench / "L/final.json")
    if lap and tool:  # a loop written for the harness that already has this tool (I-92): it has no version without it
        assert (Path(lap["root"]) / T.FILE).read_bytes() == (Path(tool["root"]) / T.FILE).read_bytes(), "the second lap was run with another tool"
        bases[LAP] = lap["root"]
    return ({b: Path(r) for b, r in bases.items()}, (Path(tool["root"]) / T.FILE).read_text(encoding="utf-8") if tool else None,
            step.read_text(encoding="utf-8") if step.exists() else None)


def arms_of(bench, bases, tool):
    arms = dict(bases)
    if tool:
        arms |= {b + TOOL: T.root_of(tool, WS / bench / "roots" / f"{b}_tool", r) for b, r in bases.items()}
    arms.pop(LAP, None)
    return arms


def rolls(bench, split, ids, arms, ks, out, tag, client):
    """Every arm once per task and roll, the arms side by side; runs the gateway refused are run again."""
    P.memo_search(bench)
    for a in arms:
        if a.endswith(TOOL):
            T.live((Path(arms[a]) / T.FILE).read_text(encoding="utf-8"))
    with open(out.with_suffix(".log"), "a") as log:
        for k in ks:
            for a, root in arms.items():
                for _ in range(5):
                    have = M.clean(I.rows_of(out))
                    left = [t for t in ids if (a, k, t) not in have]
                    if not left:
                        break
                    with contextlib.redirect_stdout(log):
                        G.evaluate(bench, split, left, root, client, f"{tag}_{a}_k{k}", out, I.WORKERS, {"phase": tag, "method": a, "k": k})
                print(f"  {tag} {a} roll {k + 1} done", flush=True)


def verdicts(bench, out, step, client):
    """version -> task -> verdicts; a version is an arm, or an arm with the last step on the arm's own runs"""
    v = collections.defaultdict(lambda: collections.defaultdict(list))
    rows, cases = list(M.clean(I.rows_of(out)).values()), {}
    for r in rows:
        v[r["method"]][r["task_id"]].append(bool(r["success"]))
        c = A.case(r, "finish") if step else None
        if c:
            cases[c["path"]] = {**c, "kind": "new"}
    if step:
        got = {r["key"]: r["ok"] for r in K.Judge(bench, client, out.with_name("answer.jsonl")).all(step, cases, {"from": out.stem}, 2 * I.WORKERS)}
        for r in rows:
            v[r["method"] + STEP][r["task_id"]].append(bool(got.get(r["trajectory_path"], r["success"])))
    return v


def solved(v):
    return sum(sum(x) / len(x) for x in v.values()) / len(v)


def order(v, names):
    """Best first: the share solved, then fewer parts."""
    return sorted(names, key=lambda m: (-round(solved(v[m]), 9), m.count("+"), m))


def leaders(v, n):
    """The n arms whose better version (with or without the last step) is best."""
    seen = [m.removesuffix(STEP) for m in order(v, v)]
    return list(dict.fromkeys(seen))[:n]


def merge(bench):
    split, ids, client, out = C.protocol_tasks(bench, C.MEDIUM)["train"][0], R.unseen_ids(bench), I.Meter(I.MODEL), WS / bench / "unseen.jsonl"
    bases, tool, step = parts(bench)
    arms = arms_of(bench, bases, tool)
    print(f"arms {list(arms)}; last step {'yes' if step else 'none found'}", flush=True)
    rolls(bench, split, ids, arms, range(FIRST), out, "i82", client)
    f = WS / bench / "kept.json"  # fixed once: a restart must not choose again after more runs
    if not f.exists():
        f.write_text(json.dumps(leaders(verdicts(bench, out, step, client), KEPT)))
    kept = json.loads(f.read_text())
    rolls(bench, split, ids, {a: arms[a] for a in kept}, range(FIRST, FIRST + MORE), out, "i82", client)
    v = verdicts(bench, out, step, client)
    for m in order(v, v):
        print(f"  {m}: {solved(v[m]):.1%} ({sum(map(len, v[m].values()))} runs)", flush=True)
    win = order(v, [m for m in v if m.removesuffix(STEP) in kept])[0]
    root = arms[win.removesuffix(STEP)]
    if win.endswith(STEP):
        root = A.root_of(step, WS / bench / "roots" / "final", root)
    (WS / bench / "final.json").write_text(json.dumps({"id": win, "root": str(root), "arm_root": str(arms[win.removesuffix(STEP)])}))
    print(f"DONE merge, the pipeline delivers {win}, tokens {client.used}", flush=True)


def joint(bench) -> bool:
    """I-76 has a tool to confirm: its four arms and the arm of the merge step are run once, together."""
    return (R.WS / bench / "L" / "final.json").exists()


def confirm_file(bench) -> Path:
    return (R.WS if joint(bench) else WS) / bench / "confirm.jsonl"


def confirm(bench):
    split, ids = R.confirm_ids(bench)
    bases, _, step = parts(bench)
    w, client, out = json.loads((WS / bench / "final.json").read_text()), I.Meter(I.MODEL), confirm_file(bench)
    arms = R.roots(bench) if joint(bench) else {REF: bases[REF]}
    arms.setdefault(w["id"].removesuffix(STEP), Path(w["arm_root"]))
    rolls(bench, split, ids, arms, range(CONFIRM_ROLLS), out, "i82c", client)
    verdicts(bench, out, step, client)
    print("DONE confirm", flush=True)


def analyse(bench):
    """One registered comparison: the merged harness against the main pipeline's harness."""
    ids, w = R.confirm_ids(bench)[1], json.loads((WS / bench / "final.json").read_text())["id"]
    if w == REF:
        print("the merge step delivers the main pipeline's harness unchanged: nothing to compare")
        return
    v = verdicts(bench, confirm_file(bench), parts(bench)[2], I.Meter(I.MODEL))
    if any(len(v[m][t]) != CONFIRM_ROLLS for m in (w, REF) for t in ids):
        print("not complete: no verdict")
        return
    for m in v:
        print(f"{m}: {solved(v[m]):.1%}")
    m, lo, hi, p, up, down = M.compare(v[w], v[REF], ids)
    print(f"{w} - {REF}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {up}, worse on {down}, one-sided p {p:.4f}: {'pass' if p <= ALPHA else 'no'}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    {"merge": merge, "confirm": confirm, "analyse": analyse}[cmd](bench)
    os._exit(0)  # the tool processes end with this one
