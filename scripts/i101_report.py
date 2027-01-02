"""Description of the finished test of I-101, no test and no choice: right / wrong / no answer, and what a run spends.

  python scripts/i101_report.py BENCH    H0 and the merged harness from their stored test runs; prints shares only
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i82_report as R  # noqa: E402
import i101_run as T  # noqa: E402

N, Z, X = T.N, T.N.Z, T.X


def handed_in(row) -> str:
    """the text after the last step that ran inside the run"""
    ev = [e for e in json.loads(Path(row["trajectory_path"]).read_text(encoding="utf-8"))["events"] if e["type"] == "answer_stage"]
    return str(ev[-1].get("answer") or "") if ev else ""


def texts(bench):
    """[(version, task, right, text)]"""
    out = [(T.EARLY, r["task_id"], bool(r["success"]), handed_in(r)) for r in X.of(T.WS / bench / "test.jsonl", T.EARLY)]
    got = {r["key"]: r for r in Z.I.rows_of(N.MERGED / bench / "answer.jsonl")}
    for ws, m in ((N.OLD, "H0"), (N.MERGED, "merged")):
        for (k, _, _), r in Z.clean(Z.I.rows_of(ws / bench / "runs.jsonl")).items():
            if k == m:
                x, c = got.get(r["trajectory_path"]) if m == "merged" else None, Z.A.case(r, "finish")
                out.append((m, r["task_id"], x["ok"] if x else bool(r["success"]), x["text"] if x else c["draft"] if c else ""))
    return out


if __name__ == "__main__":
    rs = texts(sys.argv[1])
    v = R.groups(rs, R.ask([x[3] for x in rs], T.WS / sys.argv[1] / "commits.jsonl", X.I.Meter(X.I.MODEL)))
    R.show(v, "H0")
    print({m: sum(map(len, x.values())) for m, x in v.items()})
    s = X.spent(X.of(T.WS / sys.argv[1] / "test.jsonl", T.EARLY))
    print("per run of", T.EARLY, {k: round(x, 1) for k, x in s.items()})
