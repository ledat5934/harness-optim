"""I-89, the two comparisons that say what earned a gain on BrowseComp-Plus once the tool and its index may be changed (docs/ideas_backlog.md).

On the 300 confirmation questions, after the joint confirmation of I-82 has been analysed:
  1. the harness the pipeline delivers against B1 with the same right (B1_TOOL, three independent repeats, their mean): same H0, same interface.
  2. H0 with the tool of the laboratory against H0 with a tool written once from the same description, without a laboratory (the mean of the four draws;
     a draw that was refused counts as the original tool).
The rows of the pipeline's own arms come from the joint confirmation; one fresh roll of H0 with the winning tool shows whether the model changed since.

  python scripts/i89_ladder.py run|analyse BENCH
"""
from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import i82_merge as J  # noqa: E402
from baselines import b4_index as X  # noqa: E402
from baselines import b4_tool as T  # noqa: E402
from baselines import common as C  # noqa: E402

R, I, M = J.R, J.I, J.M
WS, REPEATS, PER_QUESTION, ALPHA = ROOT / "results" / "i89", ("b1t", "b1ts1", "b1ts2"), 2, 0.025
AGAIN = "H0+tool again"


def assign(ids, draws, per_question=PER_QUESTION) -> dict:
    """roll -> draw -> questions: every question meets `per_question` different draws, every draw meets equally many questions."""
    order = random.Random(89).sample(sorted(ids), len(ids))
    out = {k: {d: [] for d in draws} for k in range(per_question)}
    for i, t in enumerate(order):
        for k in range(per_question):
            # the second draw of a question is the first one's neighbour at a distance that changes, so all pairs occur
            out[k][draws[(i + k * (1 + (i // len(draws)) % (len(draws) - 1))) % len(draws)]].append(t)
    return out


def b1_roots() -> dict:
    runs = ROOT / "results/medium_luna6low/runs"
    return {m: Path(json.loads((runs / m / "browsecomp_plus/final.json").read_text())["final_root"]) for m in REPEATS}


def oneshot_roots(bench) -> dict:
    out = {}
    for o in json.loads((WS / bench / "L" / "oneshot.json").read_text()):
        code = None if o["why"] else X.finished(o["code"])
        try:
            if code:
                T.live(code)
        except T.Dead:
            code = None
        out[o["id"]] = T.root_of(code, WS / bench / "L" / "roots" / o["id"], C.H0_ROOT) if code else C.H0_ROOT
    return out


def run(bench):
    if not (WS / bench / "read_joint").exists():
        raise SystemExit("the joint confirmation has to be analysed first (then: touch results/i89/BENCH/read_joint)")
    split, ids = R.confirm_ids(bench)
    client, out = I.Meter(I.MODEL), WS / bench / "ladder.jsonl"
    arms, shots = b1_roots(), oneshot_roots(bench)
    for root in arms.values():
        if (root / T.FILE).exists():
            T.live((root / T.FILE).read_text(encoding="utf-8"))
    plan = assign(ids, sorted(shots))
    arms[AGAIN] = R.roots(bench)["H0+tool"]
    for a, root in arms.items():
        J.rolls(bench, split, ids, {a: root}, range(1), out, "i89b", client)
        k = list(arms).index(a)
        if k < PER_QUESTION:  # side by side with the others
            for d, part in plan[k].items():
                J.rolls(bench, split, part, {d: shots[d]}, [k], out, "i89b", client)
    print(f"DONE ladder, tokens {client.used}", flush=True)


def analyse(bench):
    ids, v = R.confirm_ids(bench)[1], {}
    for r in M.clean(I.rows_of(WS / bench / "ladder.jsonl")).values():
        v.setdefault(r["method"], {}).setdefault(r["task_id"], []).append(bool(r["success"]))
    b1 = {t: [x for m in REPEATS for x in v.get(m, {}).get(t, [])] for t in ids}
    shot = {t: [x for m in v if m not in (*REPEATS, AGAIN) for x in v[m].get(t, [])] for t in ids}
    if any(len(b1[t]) != len(REPEATS) or len(shot[t]) != PER_QUESTION for t in ids):
        return print("not complete: no verdict")
    w = json.loads((J.WS / bench / "final.json").read_text())["id"]
    mine = J.verdicts(bench, J.confirm_file(bench), J.parts(bench)[2], I.Meter(I.MODEL))
    for m in REPEATS:
        print(f"{m}: {J.solved(v[m]):.1%}")
    print(f"H0 {J.solved(mine['H0']):.1%}, H0+tool {J.solved(mine['H0+tool']):.1%}, the same again {J.solved(v[AGAIN]):.1%}, delivered {w} {J.solved(mine[w]):.1%}")
    for name, a, b in ((f"{w} - B1 with the same right (mean of {len(REPEATS)})", mine[w], b1), ("tool of the laboratory - tool written once", mine["H0+tool"], shot)):
        m, lo, hi, p, up, down = M.compare(a, b, ids)
        print(f"{name}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {up}, worse on {down}, one-sided p {p:.4f}: {'pass' if p <= ALPHA else 'no'}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    {"run": run, "analyse": analyse}[cmd](bench)
    os._exit(0)
