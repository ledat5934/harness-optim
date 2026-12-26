"""I-101: what the first complete program of a strong designer is worth on questions no session saw, while its laboratory goes on. Rules: docs/ideas_backlog.md.

  python scripts/i101_run.py unseen BENCH    the first trial of each session of the strong designer that is there, in the harness of the session, on the 45
                                             questions of every choice; it is also the control "written once, no laboratory"
  python scripts/i101_run.py test BENCH      session 7's first program on the official test questions, if it beat the merged harness on the 45
Nothing measured here goes back to a session, and no version is chosen, changed or stopped by the test. Task ids and texts are never printed.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i85_run as X  # noqa: E402
import i91_test as N  # noqa: E402

S, U, C, I, Z = X.S, X.U, X.C, X.I, N.Z
WS = Path(os.environ.get("I101_WS", C.ROOT / "results" / "i101"))
LAB, ROLLS, TEST_ROLLS, EARLY = X.WS, 2, Z.ROLLS, "first_s7"


def firsts(bench) -> dict:
    """name -> root of the first trial of every session of the strong designer, frozen the first time it is seen"""
    out = {}
    for s in sorted(X.DESIGNER):
        d, f = WS / bench / "roots" / f"first_s{s}", LAB / bench / "L" / f"seek_session{s}.json"
        done = json.loads(f.read_text())["done"] if f.exists() else []
        if not d.is_dir() and done:
            S.root_of(done[0]["code"], d, X.A.root_of(X.reader(bench), WS / bench / "roots" / "host", C.H0_ROOT))
        if d.is_dir():
            out[f"first_s{s}"] = d
    return out


def merged_unseen(bench) -> dict:
    """question -> verdicts of the merged harness in the choice of the merge step"""
    won = json.loads((U.WS / bench / "final.json").read_text())["id"]
    return U.verdicts(bench, U.WS / bench / "unseen.jsonl", U.parts(bench)[2], I.Meter(I.MODEL))[won]


def unseen(bench):
    split, ids, out = C.protocol_tasks(bench, C.MEDIUM)["train"][0], X.R.unseen_ids(bench), WS / bench / "unseen.jsonl"
    X.seek_rolls(bench, split, ids, firsts(bench), range(ROLLS), out, "i101u", I.Meter(I.MODEL))
    ref = merged_unseen(bench)
    print(f"  merged harness, stored: {U.solved(ref):.1%} ({sum(map(len, ref.values()))} runs)", flush=True)
    for a, v in sorted(X.verdicts(out).items()):
        s = X.spent(X.of(out, a))
        print(f"  {a}: {U.solved(v):.1%} ({sum(map(len, v.values()))} runs); per run {s['calls']:.0f} model calls, {s['tokens']:.0f} tokens, {s['actions']:.0f} tool calls", flush=True)
    print(f"DONE unseen {len(firsts(bench))}", flush=True)


def test(bench):
    v, ids = X.verdicts(WS / bench / "unseen.jsonl")[EARLY], X.R.unseen_ids(bench)
    assert all(len(v[t]) == ROLLS for t in ids), "the 45 questions first"
    if U.solved(v) <= U.solved(merged_unseen(bench)):
        return print("DONE test: not better than the merged harness on the unseen questions, so not measured", flush=True)
    split, qs = Z.test_ids(bench)
    out = WS / bench / "test.jsonl"
    X.seek_rolls(bench, split, qs, {EARLY: firsts(bench)[EARLY]}, range(TEST_ROLLS), out, "i101t", I.Meter(I.MODEL))
    analyse(bench)


def analyse(bench):
    qs, new = Z.test_ids(bench)[1], X.verdicts(WS / bench / "test.jsonl")[EARLY]
    old = dict(N.table(bench))
    Z.WS = N.MERGED
    old["merged"] = Z.table(bench)["merged+answer"]
    if any(len(v.get(t, [])) != TEST_ROLLS for v in (new, old["H0"], old["merged"]) for t in qs):
        return print("not complete: no verdict", flush=True)
    share = lambda v: sum(sum(v[t]) / len(v[t]) for t in qs) / len(qs)
    print(f"{EARLY}: {share(new):.1%}; H0 {share(old['H0']):.1%}; merged harness {share(old['merged']):.1%}")
    res, ok = sorted(((Z.compare(new, old[b], qs), b) for b in ("H0", "merged")), key=lambda x: x[0][3]), True
    for j, ((m, lo, hi, p, w, l), b) in enumerate(res):
        ok = ok and p <= Z.ALPHA / (len(res) - j)
        print(f"{EARLY} - {b}: {m:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {w}, worse on {l}, one-sided p {p:.4f}: {'pass' if ok else 'no'}")
    print("DONE test", flush=True)


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    {"unseen": unseen, "test": test, "analyse": analyse}[cmd](bench)
    sys.stdout.flush()
    os._exit(0)  # the module processes end with this one
