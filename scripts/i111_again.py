"""I-111, the registered repeat on BrowseComp-Plus: H0, the pipeline's earlier harness and the one of v31's lap on the same test tasks in the same hours.

  PIPE_MAIN=scripts/i111_again.py PIPE_WS=results/v31 bash scripts/pipeline_run.sh test browsecomp_plus
Nothing is chosen here: the numbers are reported next to those of the first test, whatever they are. They are read once, when every run is there."""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
ROLLS = 3


def main(bench):
    import fair_test as F
    from pipeline.tasks import C, I, P, protocol, say
    d = ROOT / "results/v31" / bench
    arms = {"H0": (C.H0_ROOT, None), "before": (Path(json.loads((ROOT / "results/i82" / bench / "final.json").read_text())["root"]), None),
            "new": (Path(json.loads((d / "state.json").read_text())["final"]["root"]), None)}
    split, ids = protocol(bench)["test"]
    P.memo_search(bench)
    say(f"{bench}: {', '.join(arms)} side by side, {ROLLS} rolls of {len(ids)} tasks")
    F.Test(bench, split, ids, arms, I.Meter(I.MODEL), d / "again", "v31a", I.WORKERS, say).run(ROLLS, ROLLS, time.time() + 10 ** 6, together=1)
    rows = F.rows_of(d / "again" / "test.jsonl")
    ks = F.whole(rows, list(arms), ids)
    if len(ks) < ROLLS:
        raise SystemExit(f"{len(ks)} whole rolls of {ROLLS}")
    for a, b in (("new", "before"), ("new", "H0"), ("before", "H0")):
        say("  " + F.text(a, b, F.compare(rows, a, b, ks)))
    say(f"DONE again {bench}")


if __name__ == "__main__":
    t0 = time.time()
    (ROOT / "results/v31" / sys.argv[2] / "again").mkdir(parents=True, exist_ok=True)
    sys.stdout = open(ROOT / "results/v31" / sys.argv[2] / "again" / "runs.log", "a", buffering=1)   # per-run lines: not read before the end
    main(sys.argv[2])
    from pipeline.tasks import say
    say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
