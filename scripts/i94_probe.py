"""I-94, the kill test before any laboratory (docs/ideas_backlog.md): is there room in joining several attempts at the same question?

  python scripts/i94_probe.py run|show

My own probe on the 35 questions that sessions may see, 3 stored runs each of the seed harness with the winning tool of I-89 (the base of I-92).
(b) the plain re-reading call of I-77's control on one attempt, (c) the same call over everything the three attempts read, three times.
Nothing of it goes into a harness or a prompt. Prints aggregate numbers only."""
from __future__ import annotations

import collections
import os
import random
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i76_run as I  # noqa: E402
import i77_run as J  # noqa: E402

from baselines import b4_answer as A  # noqa: E402
from baselines import common as C  # noqa: E402

BENCH, WS, PLAIN = "browsecomp_plus", C.ROOT / "results/i94", Path(__file__).with_name("i77_plain.py")


def cases():
    by = collections.defaultdict(list)
    for r in I.rows_of(C.ROOT / f"results/i92/{BENCH}/L/base.jsonl"):
        if not r.get("error"):
            by[r["task_id"]].append(r)
    one, all3 = {}, {}
    for t, rs in by.items():
        assert len(rs) == 3
        got = [(r, A.case(r, "finish")) for r in sorted(rs, key=lambda r: r["k"])]
        for r, c in got:
            if c:
                one[c["path"]] = {**c, "kind": "one"}
        cs = [c for _, c in got if c]
        for k in range(3):
            all3[f"{t}|{k}"] = {"task": t, "path": "", "question": cs[0]["question"], "results": [x for c in cs for x in c["results"]], "draft": cs[k % len(cs)]["draft"],
                                "ok": cs[k % len(cs)]["ok"], "kind": "all"}
    return by, one, all3


def diff(x, y):
    """Mean over questions of x - y, with a bootstrap over questions."""
    v, rng = [x[t] - y[t] for t in sorted(x)], random.Random(0)
    bs = sorted(sum(rng.choices(v, k=len(v))) / len(v) for _ in range(5000))
    return f"{sum(v) / len(v):+.1%} (95% {bs[125]:+.1%} to {bs[4874]:+.1%}), better on {sum(a > 0 for a in v)}, worse on {sum(a < 0 for a in v)}"


def main(cmd):
    by, one, all3 = cases()
    judge = J.Judge(BENCH, I.Meter(I.MODEL), WS / "probe.jsonl")
    src = PLAIN.read_text(encoding="utf-8")
    if cmd == "run":
        judge.all(src, one | all3, {}, 8)
    rows = {k: r for (_, k), r in judge.have.items()}
    if set(one | all3) - set(rows):
        return print("not complete")
    mean = lambda v: sum(v := list(v)) / len(v)
    a = {t: mean([bool(r["success"]) for r in rs]) for t, rs in by.items()}
    b = {t: mean([rows[r["trajectory_path"]]["ok"] if r["trajectory_path"] in rows else bool(r["success"]) for r in rs]) for t, rs in by.items()}
    c = {t: mean([rows[f"{t}|{k}"]["ok"] for k in range(3)]) for t in by}
    top = {t: float(any(r["success"] for r in rs)) for t, rs in by.items()}
    print(f"{len(by)} questions; one attempt {mean(a.values()):.1%}; (b) one attempt re-read {mean(b.values()):.1%}; (c) three attempts re-read together {mean(c.values()):.1%}; "
          f"at least one of three right {mean(top.values()):.1%}")
    print("(c) - (b):", diff(c, b))
    print("(b) - one attempt:", diff(b, a))
    print(f"tokens {judge.client.used}")
    print("DONE probe", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
    os._exit(0)
