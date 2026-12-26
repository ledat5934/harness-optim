"""I-96, the control with the same amount of compute (docs/ideas_backlog.md): is the delivered harness better than spending its calls without a plan?

On the 300 confirmation questions, after the joint confirmation of I-82. The control is written by me and never enters a harness or a prompt:
H0 with the winning tool tries the question again and again from the start, up to four times and never above the benchmark's 25 tool calls in all,
then one plain call (scripts/i77_plain.py) reads everything the attempts returned and answers. Two of the four attempts are the rolls of the joint
confirmation, two are fresh. The question is answered twice, starting from another attempt each time.

  python scripts/i96_compute.py run|analyse BENCH
"""
from __future__ import annotations

import collections
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import i82_merge as J  # noqa: E402

R, I, M, K, A = J.R, J.I, J.M, J.K, J.A
WS, ARM, ATTEMPTS, READS, CAP, ALPHA = ROOT / "results" / "i96", "H0+tool", 4, 2, 25, 0.025
PLAIN = ROOT / "scripts" / "i77_plain.py"


def seen(r) -> dict:
    """What one stored run read and handed in; unlike b4_answer.case it also takes runs without an answer."""
    t, q, res, draft = json.loads(Path(r["trajectory_path"]).read_text()), "", [], ""
    if not A.own(r, t):
        raise ValueError("a trajectory file was written by another run than its row")
    for e in t["events"]:
        if e["type"] == "task":
            q = str(e.get("instruction") or "")
        elif e["type"] == "step" and e.get("tool") == "finish":
            draft = str(A.tool_arg(e.get("args") or {}, "answer", "final_answer", "exact_answer") or "")
        elif e["type"] == "step":
            res.append({"tool": e["tool"], "args": e.get("args") or {}, "text": str(e.get("observation") or "")})
    return {"question": q, "results": res, "draft": draft, "ok": bool(r["success"])}


def pack(attempts: list, first: int, cap: int = CAP) -> list:
    """The attempts in turn, starting at `first`, as long as their tool calls together stay within the cap; the first one always counts."""
    out, n = [], 0
    for a in attempts[first:] + attempts[:first]:
        if out and n + len(a["results"]) > cap:
            break
        out.append(a)
        n += len(a["results"])
    return out


def attempts(bench) -> dict:
    by = collections.defaultdict(dict)
    for f in (J.confirm_file(bench), WS / bench / "more.jsonl"):
        for r in M.clean(I.rows_of(f)).values():
            if r["method"] == ARM:
                by[r["task_id"]][r["k"]] = r
    return by


def cases(bench, ids) -> dict:
    by, out = attempts(bench), {}
    for t in ids:
        if sorted(by[t]) != list(range(ATTEMPTS)):
            raise SystemExit(f"a question has {len(by[t])} of {ATTEMPTS} attempts: not complete")
        a = [seen(by[t][k]) for k in range(ATTEMPTS)]
        for i in range(READS):
            p = pack(a, i * ATTEMPTS // READS)
            out[f"{t}|{i}"] = {"task": t, "question": p[0]["question"], "results": [x for c in p for x in c["results"]], "draft": p[0]["draft"], "ok": p[0]["ok"],
                               "kind": f"{len(p)} attempts"}
    return out


def run(bench):
    if "DONE confirm" not in (ROOT / "results/i82/confirm.out").read_text():
        raise SystemExit("the joint confirmation has to be over first")
    split, ids = R.confirm_ids(bench)
    client, d = I.Meter(I.MODEL), WS / bench
    d.mkdir(parents=True, exist_ok=True)
    J.rolls(bench, split, ids, {ARM: R.roots(bench)[ARM]}, range(J.CONFIRM_ROLLS, ATTEMPTS), d / "more.jsonl", "i96", client)
    K.Judge(bench, client, d / "plain.jsonl").all(PLAIN.read_text(encoding="utf-8"), cases(bench, ids), {}, 2 * I.WORKERS)
    print(f"DONE run, tokens {client.used}", flush=True)


def analyse(bench):
    ids = R.confirm_ids(bench)[1]
    cs = cases(bench, ids)
    got = {r["key"]: bool(r["ok"]) for r in I.rows_of(WS / bench / "plain.jsonl")}
    if set(cs) - set(got):
        return print("not complete: no verdict")
    ctrl = {t: [got[f"{t}|{i}"] for i in range(READS)] for t in ids}
    mine = J.verdicts(bench, J.confirm_file(bench), J.parts(bench)[2], I.Meter(I.MODEL))
    w = json.loads((J.WS / bench / "final.json").read_text())["id"]
    print(f"control: {J.solved(ctrl):.1%}; tool calls {sum(len(c['results']) for c in cs.values()) / len(cs):.1f}, {dict(collections.Counter(c['kind'] for c in cs.values()))}")
    for m in mine:
        d, lo, hi, p, up, down = M.compare(mine[m], ctrl, ids)
        tail = f", one-sided p {p:.4f}: {'pass' if p <= ALPHA else 'no'} (registered)" if m == w else ""
        print(f"  {m} {J.solved(mine[m]):.1%}, minus the control {d:+.1%} (95% {lo:+.1%} to {hi:+.1%}), better on {up}, worse on {down}{tail}")


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]](sys.argv[2])
    os._exit(0)
