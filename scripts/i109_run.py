"""I-109: the last two steps of the pipeline for the program I-108 delivered on Terminal-Bench 2: merge it with the harness in use, and prune it.
Rules: docs/ideas_backlog.md. No model writes anything here and no text is edited:

  merge   the program placed in the harness in use (it was found and chosen in H0)
  prune   the program without one kind of event ("start", "result", "end"): it is not called there

Five versions, new runs of all of them side by side on the tasks of I-108's choice; the version with the highest share solved is delivered.

  python scripts/i109_run.py run
Task ids and texts are never printed.
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i108_run as M  # noqa: E402

BS, C, E, H, I, N, V, BENCH = M.BS, M.C, M.E, M.H, M.I, M.N, M.V, M.BENCH
WS, ROLLS = C.ROOT / "results" / "i109", 3
EVENTS = ("start", "result", "end")
say = M.say


def without(src: str, event: str) -> str:
    """The same program, not called at one kind of event."""
    return src.rstrip() + f'''


_whole = beside


def beside(event, task, steps, act, chat, chat_many, tools, left, memo):
    return None if event == "{event}" else _whole(event, task, steps, act, chat, chat_many, tools, left, memo)
'''


def versions() -> dict[str, Path]:
    """In the order that settles ties: fewer parts first."""
    won = json.loads((M.WS / "final.json").read_text())
    src = (Path(won["root"]) / BS.FILE).read_text(encoding="utf-8")
    return {f"without {e}": BS.root_of(without(src, e), WS / "roots" / f"without_{e}", C.H0_ROOT) for e in EVENTS} | {
        "whole": BS.root_of(src, WS / "roots" / "whole", C.H0_ROOT), "whole main": BS.root_of(src, WS / "roots" / "whole_main", E.current(BENCH))}


def run():
    os.environ.pop("TB2_TRAIN_CHECKS", None)
    out, client, parts, arms = WS / "runs.jsonl", I.Meter(I.MODEL), M.groups(), versions()

    def acc(a, split=None):
        rs = [r for r in H.clean(I.rows_of(out)) if r["cand"] == a and (split is None or (r["split"] == "train") == (split == "train"))]
        return sum(V.shares([{"task": r["task_id"], "ok": r["success"]} for r in rs]).values()) / max(1, len({r["task_id"] for r in rs}))

    for i, (split, ids) in enumerate(parts):
        with ThreadPoolExecutor(ROLLS * len(arms)) as ex:   # one roll of every version, then the next roll
            list(ex.map(lambda x: N.episodes(BENCH, split, ids, arms[x[1]], client, f"i109_{x[1].replace(' ', '_')}_{x[0]}", out, x[1], x[0]),
                        [(k, a) for k in range(ROLLS) for a in arms]))
        say(f"  part {i + 1} of {len(parts)} ({split}, {len(ids)} tasks) done")
        if split != "train" and i + 1 < len(parts):
            M.drop(ids)
    n = sum(len(ids) for _, ids in parts)
    for a in arms:
        rs = [r for r in H.clean(I.rows_of(out)) if r["cand"] == a]
        assert len({(r["task_id"], r["k"]) for r in rs}) == ROLLS * n, "not complete"
        say(f"  {a}: {acc(a):.1%} (training {acc(a, 'train'):.1%}, validation {acc(a, 'val'):.1%}), {sum(r['steps'] for r in rs) / len(rs):.1f} tool calls per run")
    win = max(arms, key=lambda a: round(acc(a), 9))         # the first of the highest
    (WS / "final.json").write_text(json.dumps({"id": win, "root": str(arms[win])}))
    say(f"DONE run, winner {win}, tokens {client.used}")


if __name__ == "__main__":
    WS.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sys.stdout = open(WS / f"{sys.argv[1]}.log", "a", buffering=1)  # what the runs print holds task ids: into a file that is never shown
    {"run": run}[sys.argv[1]]()
    say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
