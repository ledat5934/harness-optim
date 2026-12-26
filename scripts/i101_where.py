"""Where the runs of the one-shot programs and of the first laboratory program (I-101) still lose, on the 45 unseen questions (training and validation, never
test). Diagnosis for the write-up only: nothing of it goes to an agent. Only totals are printed."""
from __future__ import annotations

import collections
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i101_run as N  # noqa: E402

X, S, C, I = N.X, N.S, N.C, N.I


def main(bench="browsecomp_plus"):
    from baselines.b4_oracle import bcp_refs
    ids = X.R.unseen_ids(bench)
    ev, ref = {t: set(x["evidence"]) for t, x in bcp_refs(ids).items()}, C.adapter(bench).references(ids)
    rows = [r for f in ("blind.jsonl", "unseen.jsonl") for r in I.rows_of(N.WS / bench / f) if not X.R.refused(r)]
    got = collections.defaultdict(list)
    for r in rows:
        got[r["task_id"]].append({"ok": bool(r["success"]), **S.reading(r["trajectory_path"], ev[r["task_id"]], ref[r["task_id"]])})
    share = {t: sum(x["ok"] for x in v) / len(v) for t, v in got.items()}
    for name, keep in {"solved in at most half of the runs": lambda s: s <= .5, "the others": lambda s: s > .5}.items():
        v = [x for t, w in got.items() if keep(share[t]) for x in w]
        known = [x for x in v if x["known"]]
        print(f"{name}: {sum(keep(s) for s in share.values())} questions, {len(v)} runs; right {sum(x['ok'] for x in v) / len(v):.1%}; evidence listed "
              f"{sum(x['met'] > 0 for x in v) / len(v):.1%}; reference answer in the text {sum(x['at'] > 0 for x in known) / max(1, len(known)):.1%}; "
              f"{sum(x['searches'] for x in v) / len(v):.1f} searches, {sum(x['inner'] for x in v) / len(v):.1f} inner calls")
        print("   lost runs:", dict(collections.Counter(("evidence" if x["met"] else "no evidence") + (", answer in text" if x["at"] else ", answer not in text")
                                                        for x in v if not x["ok"])))


if __name__ == "__main__":
    main(*sys.argv[1:])
