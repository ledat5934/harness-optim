"""I-91: the winner of I-89 on the official test questions as soon as it is known, asked for by the user. Rules: docs/ideas_backlog.md.

  python scripts/i91_test.py freeze BENCH          copies the winning tool into the starting harness and into the main pipeline's harness
  python scripts/i91_test.py runs BENCH ARM...     complete test runs (H0+index, current+index), then the last step frozen in I-80 on each
  python scripts/i91_test.py analyse BENCH         next to the runs of I-80; a verdict only when every arm is complete
  python scripts/i91_test.py merged BENCH          the harness the merge step (I-82) delivers, frozen and run as soon as it is known; then its analysis
Nothing measured here goes back to any search, and no version is chosen, changed or stopped by it. Task ids and texts are never printed.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i80_test as Z  # noqa: E402

C, T = Z.C, Z.T
OLD, WS = Z.WS, Path(os.environ.get("I91_WS", C.ROOT / "results" / "i91"))
WINNER = Path(os.environ.get("I89_WS", C.ROOT / "results" / "i89"))
ARMS = ["H0+index", "current+index"]
MERGED = Path(os.environ.get("I91M_WS", C.ROOT / "results" / "i91m"))
PRIMARY = [("current+index+answer", "H0"), ("H0+index", "H0"), ("current+index+answer", "current+tool+answer")]


def freeze(bench):
    d, old = WS / bench / "roots", json.loads((OLD / bench / "frozen.json").read_text())["roots"]
    won = json.loads((WINNER / bench / "L" / "final.json").read_text())
    src = (Path(won["root"]) / T.FILE).read_text(encoding="utf-8")
    if src.strip() == (OLD / bench / "roots" / T.FILE).read_text(encoding="utf-8").strip():
        return print("DONE freeze: nothing new, I-80 already measured this tool", flush=True)
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OLD / bench / "roots" / "answer_stage.py", d / "answer_stage.py")
    roots = {"H0+index": str(T.root_of(src, d / "h0_index", C.H0_ROOT)), "current+index": str(T.root_of(src, d / "current_index", Path(old["current"])))}
    (WS / bench / "frozen.json").write_text(json.dumps({"tool": won["id"], "roots": roots}, indent=1))
    print(f"DONE freeze, tool {won['id']}", flush=True)


def runs(bench, arms):
    Z.WS = WS
    Z.runs(bench, arms)


def table(bench):
    """version -> task -> verdicts, the runs of I-80 and the new ones"""
    Z.WS = OLD
    v = dict(Z.table(bench))
    if not (WS / bench / "frozen.json").exists():  # I-80 would choose and freeze a last step of its own
        return v
    Z.WS = WS
    return v | {m: x for m, x in Z.table(bench).items() if m.startswith(tuple(ARMS))}


def analyse(bench):
    ids, v = Z.test_ids(bench)[1], table(bench)
    full = lambda m: m in v and all(len(v[m].get(t, [])) == Z.ROLLS for t in ids)
    for m in ("H0", "H0+answer", "H0+tool", "H0+tool+answer", "current", "current+answer", "current+tool", "current+tool+answer", *(a + x for a in ARMS for x in ("", "+answer"))):
        if full(m):
            print(f"{m}: {sum(sum(v[m][t]) / len(v[m][t]) for t in ids) / len(ids):.1%} ({Z.ROLLS * len(ids)} runs)")
        else:
            print(f"{m}: not complete")
    if not all(full(a) and full(b) for a, b in PRIMARY):
        return print("no verdict yet")
    res, ok = [(Z.compare(v[a], v[b], ids), a, b) for a, b in PRIMARY], True
    for j, ((m, lo, hi, p, w, l), a, b) in enumerate(sorted(res, key=lambda x: x[0][3])):
        ok = ok and p <= Z.ALPHA / (len(PRIMARY) - j)
        print(f"{a} - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}, "
              f"threshold {Z.ALPHA / (len(PRIMARY) - j):.4f}: {'pass' if ok else 'no'}")


def freeze_merged(bench) -> str:
    """The name of an arm that already has complete test runs of exactly this harness, or '' after freezing the new one."""
    import i82_merge as U
    d, won, step = MERGED / bench, json.loads((U.WS / bench / "final.json").read_text()), U.parts(bench)[2]
    old = (OLD / bench / "roots" / "answer_stage.py").read_text(encoding="utf-8")
    base, plain = won["id"].removesuffix(U.STEP), not won["id"].endswith(U.STEP)
    done = {"H0": "H0", "current": "current", "MR": "MR", "H0+tool": "H0+index", "current+tool": "current+index"}
    if base in done and (plain or step.strip() == old.strip()):
        return done[base] + ("" if plain else "+answer")
    if not (d / "frozen.json").exists():
        (d / "roots").mkdir(parents=True, exist_ok=True)
        (d / "roots" / "answer_stage.py").write_text(step or old, encoding="utf-8")
        (d / "frozen.json").write_text(json.dumps({"id": won["id"], "roots": {"merged": won["arm_root"]}}, indent=1))
    return ""


def merged(bench):
    name = freeze_merged(bench)
    v, ids = table(bench), Z.test_ids(bench)[1]
    if not name:
        Z.WS = MERGED
        Z.runs(bench, ["merged"])
        got = Z.table(bench)
        name = "merged" + ("+answer" if json.loads((MERGED / bench / "frozen.json").read_text())["id"].endswith("+answer") else "")
        v = v | {name: got[name]}
    if any(len(v[m].get(t, [])) != Z.ROLLS for m in (name, "H0", "current+tool+answer") for t in ids):
        return print("not complete: no verdict", flush=True)
    share = lambda m: sum(sum(v[m][t]) / len(v[m][t]) for t in ids) / len(ids)
    res, ok = sorted(((Z.compare(v[name], v[b], ids), b) for b in ("H0", "current+tool+answer")), key=lambda x: x[0][3]), True
    print(f"{name}: {share(name):.1%}; H0 {share('H0'):.1%}; current+tool+answer of I-80 {share('current+tool+answer'):.1%}")
    for j, ((m, lo, hi, p, w, l), b) in enumerate(res):
        ok = ok and p <= Z.ALPHA / (len(res) - j)
        print(f"{name} - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}, "
              f"threshold {Z.ALPHA / (len(res) - j):.4f}: {'pass' if ok else 'no'}")
    print("DONE merged", flush=True)


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    {"freeze": freeze, "analyse": analyse, "merged": merged}[cmd](bench) if cmd != "runs" else runs(bench, sys.argv[3:])
    sys.stdout.flush()
    os._exit(0)  # the tool processes end with this one
