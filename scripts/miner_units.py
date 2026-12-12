"""I-29 (collab B-0040): does the signature miner's split-half test replicate across task groups, or only across
the variants of one group? Runs b4_signatures.mine offline on saved training runs twice: halves by task (as the
pipeline does) and halves by b4_fec.group_key (AppWorld: the scenario). Prints each admitted signature's flagged
runs, tasks and groups, and its fail rates; for step-state signatures also the predicate over step features.
Numbers only for the text families. No model call.

    python3 scripts/miner_units.py <bench> <records.jsonl> [--split train] [--phase sig_train] [--k 3]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("B4_GUARD", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import b4_comp as C4  # noqa: E402
from baselines import b4_fec as F  # noqa: E402
from baselines import b4_repertoire as B  # noqa: E402
from baselines import b4_signatures as S  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("records")
    ap.add_argument("--split", default="train")
    ap.add_argument("--phase", default=None, help="only records of this phase (e.g. sig_train)")
    ap.add_argument("--k", type=int, default=3)
    a = ap.parse_args(argv)
    recs = []
    for line in open(a.records):
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("split") != a.split or (a.phase and r.get("phase") != a.phase) or r.get("error"):
            continue
        if r.get("trajectory_path") and os.path.exists(r["trajectory_path"]):
            recs.append(r)
    if not recs:
        print("no records with trajectory files")
        return 1
    fin = B.resolve_finish(a.bench, recs)
    esig = None if fin else C4.end_signature(recs)
    cache: dict = {}

    def rows(p):
        if p not in cache:
            cache[p] = C4.step_rows(p, fin, esig, decide=True)
        return cache[p]
    infos = C4.sig_infos(recs, fin, esig, rows)
    task_of = {r["trajectory_path"]: r["task_id"] for r in recs}
    ok = {x["path"]: x["ok"] for x in infos}
    grp = lambda t: F.group_key(a.bench, t)  # noqa: E731
    print(f"{a.bench}: runs {len(infos)}, failed {sum(1 for x in infos if not x['ok'])}, tasks "
          f"{len(set(task_of.values()))}, groups {len({grp(t) for t in task_of.values()})}")
    orig = S._half
    for tag, half in (("task", orig), ("group", lambda t: orig(grp(t)))):
        S._half = half
        try:
            m = S.mine(infos, C4.STEP_FEATURES, bool(fin), k=a.k)
            cands = S.step_state(infos, C4.STEP_FEATURES, bool(fin)) + S.self_report(infos) + S.wording(infos)
        finally:
            S._half = orig
        kept = {(c["family"], c["text"]) for c in m["kept"]}
        print(f"== halves by {tag}: admitted {m['admitted']} {m['families']}; kept {len(m['kept'])}")
        for c in cands:
            ts = {task_of.get(p) for p in c["runs"]} - {None}
            fts = {task_of.get(p) for p in c["runs"] if not ok.get(p, True)} - {None}
            st = c["stats"]
            when = c.get("when") if c["family"] == "step state" else "-"
            print(f"  {c['family']:11s} flagged {len(c['runs'])} runs / {len(ts)} tasks / {len({grp(t) for t in ts})}"
                  f" groups; failed ones in {len(fts)} tasks / {len({grp(t) for t in fts})} groups; fail "
                  f"{st.get('fail_flagged')} vs {st.get('fail_plain')}; when {when}"
                  f"{' (kept)' if (c['family'], c['text']) in kept else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
