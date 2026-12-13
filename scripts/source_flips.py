"""Core-round screen flips per candidate, on typical and on flagged saved runs (I-41, B-0102 / A-0091; 0 runs).

A saved run is flagged as b4_peer.flagged flags it (at least FLAG_MIN candidates of the round fork it, at least
FLAG_SHARE of them flipping its outcome the same way). For each round and candidate it reports the wins and losses
of its forks against the saved outcome, split into typical and flagged runs; where the run's records hold the
resamples B4_PEER=or drew (phase "peer_ctrl"), also the screen re-counted against them (b4_peer.retally) and the
comparison with its peers anchored on them (b4_peer.peer). Binary outcomes unless --graded.

Usage: python scripts/source_flips.py <records.jsonl> [--graded] [--json out.json]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import b4_peer as P  # noqa: E402


def _ok(x: dict) -> bool:
    return bool(x.get("fork_of")) and bool(x.get("branched")) and not x.get("error")


def load(path: str) -> tuple[dict, dict]:
    """({round: [row]}, {round: {saved run: resample record}}) from a run's records."""
    recs = defaultdict(lambda: defaultdict(list))
    ctrl = defaultdict(dict)
    for line in open(path, encoding="utf-8"):
        x = json.loads(line)
        ph, r = x.get("phase"), str(x.get("round"))
        if ph == "screen" and x.get("cand"):
            recs[r][x["cand"]].append(x)
        elif ph == "peer_ctrl" and x.get("fork_of") and not x.get("error"):
            ctrl[r][x["fork_of"]] = x
    rows = {r: [{"id": c, "_recs": v} for c, v in cs.items()] for r, cs in recs.items()}
    return rows, ctrl


def count(row: dict, flags: dict) -> dict:
    out = {"typical": [0, 0, 0], "flagged": [0, 0, 0]}  # forks, wins, losses
    for x in row["_recs"]:
        if not _ok(x):
            continue
        y, s = P.outcome(x), (P.X.score_path(x["fork_of"]) if P.X.DENSE else float(bool(x.get("src_success"))))
        v = out["flagged" if x["fork_of"] in flags else "typical"]
        v[0] += 1
        v[1] += y - s > P.X.EPS
        v[2] += y - s < -P.X.EPS
    return {k: {"n": a, "W": w, "L": lo} for k, (a, w, lo) in out.items()}


def report(path: str) -> dict:
    rows, ctrl = load(path)
    out = {}
    for r in sorted(rows, key=lambda s: (len(s), s)):
        rr, cr = rows[r], ctrl.get(r, {})
        flags = P.flagged(rr)
        peers = P.peer(rr, cr)
        got = {"flagged": len(flags), "flags": {"W": sum(f["dir"] == "W" for f in flags.values()),
                                                "L": sum(f["dir"] == "L" for f in flags.values())},
               "resampled": len(cr), "agree": sum(1 for s, c in cr.items() if s in flags
                                                  and bool(c.get("success")) == (flags[s]["dir"] == "W")),
               "cands": {}}
        for row in rr:
            c = count(row, flags)
            if cr:
                t = P.retally(row["_recs"], cr)
                c["vs_resample"] = {k: t[k] for k in ("W", "L", "n", "p", "controlled")}
            if row["id"] in peers:
                c["peer"] = peers[row["id"]]
            got["cands"][row["id"]] = c
        out[r] = got
    return out


def main(argv: list[str]) -> None:
    if "--graded" not in argv:
        P.X.DENSE = False
    rep = report(argv[0])
    for r, got in rep.items():
        print(f"round {r}: flagged {got['flagged']} (W {got['flags']['W']} / L {got['flags']['L']}), "
              f"resampled {got['resampled']}, resample agrees with the flip {got['agree']}")
        for cid, c in sorted(got["cands"].items(), key=lambda kv: (len(kv[0]), kv[0])):
            t, f = c["typical"], c["flagged"]
            extra = ""
            if "vs_resample" in c:
                v = c["vs_resample"]
                extra += f" | vs resample {v['W']}/{v['L']} p={v['p']} ({v['controlled']} controlled)"
            if "peer" in c:
                extra += f" | peer {c['peer']['mean']:+.3f} p={c['peer']['p']} ({c['peer']['n']})"
            print(f"  {cid}: typical {t['W']}/{t['L']} of {t['n']} | flagged {f['W']}/{f['L']} of {f['n']}{extra}")
    if "--json" in argv:
        Path(argv[argv.index("--json") + 1]).write_text(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
