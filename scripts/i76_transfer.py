"""How well does the laboratory score of I-76 predict questions the agent never saw? Every measured tool is replayed on the 15 select tasks.
Reads training data only, calls no model, and nothing of it is shown to a laboratory session. Prints aggregates.
  python scripts/i76_transfer.py BENCH [MAX_S]     tools slower than MAX_S seconds per call are left out (default 1.0)
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i76_run as R  # noqa: E402
from baselines import b4_tool as T  # noqa: E402


def answer_by_task(runs, out, D):
    """task -> share of its runs whose shown text held the reference answer"""
    return {t: T.score([r for r in runs if r["task"] == t], [o for r, o in zip(runs, out) if r["task"] == t], D["evidence"], D["answers"], D["short"])["answer"]
            for t in {r["task"] for r in runs}}


def main(bench, max_s=1.0):
    D, L, f = json.loads((R.WS / "data.json").read_text()), R.WS / bench / "L", R.WS / "transfer.json"
    runs = [r for r in D["runs"] if r["task"] in set(D["select"])]
    have = json.loads(f.read_text()) if f.exists() else {}
    tools = {"original": (T.BASE, D["base"]["fit"])}
    for s in range(1, R.SESSIONS + 1):
        p = L / f"tool_session{s}.json"
        for t in json.loads(p.read_text())["done"] if p.exists() else []:
            if t["stats"]["s"] <= max_s:
                tools[f"s{s}t{t['i']}"] = (t["code"], t["stats"])
    for i, (code, fit) in tools.items():
        if i not in have:
            out = T.replay_procs(code, [r["queries"] for r in runs], 1)
            s = T.score(runs, out, D["evidence"], D["answers"], D["short"])
            have[i] = {"fit": {k: fit[k] for k in ("met", "answer")}, "select": {k: s[k] for k in ("met", "answer")}, "answer_by_task": answer_by_task(runs, out, D)}
            f.write_text(json.dumps(have))
        h, b = have[i], have["original"]["answer_by_task"]
        d = [h["answer_by_task"][t] - b[t] for t in b]
        print(f"{i}: met fit {h['fit']['met']:.1%} select {h['select']['met']:.1%}; answer fit {h['fit']['answer']:.1%} select {h['select']['answer']:.1%}; "
              f"answer against the original on {len(d)} unseen tasks: more on {sum(x > .01 for x in d)}, less on {sum(x < -.01 for x in d)}, largest loss {min(d):+.0%}", flush=True)
    print("DONE transfer", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], *map(float, sys.argv[2:3]))
    os._exit(0)
