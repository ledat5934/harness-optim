"""v31 (pipeline/laps.py; rules: docs/ideas_backlog.md, I-111).

  bash scripts/pipeline_run.sh optimise browsecomp_plus     with PIPE_MAIN=scripts/pipeline_laps.py PIPE_WS=results/v31: one lap -> state.json
  bash scripts/pipeline_run.sh test browsecomp_plus         the frozen harness on the test tasks, once, only if the lap changed it
Task ids and texts are never printed; what the runs print goes to a file that is not shown."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
WS = Path(os.environ.get("PIPE_WS", ROOT / "results" / "v31"))


def optimise(bench):
    from pipeline import laps as L
    from pipeline.tasks import Tasks, say
    d = WS / bench
    if (d / "state.json").exists():
        return say("this lap is finished")
    if not (d / "tasks.json").exists():
        shutil.copy2(ROOT / "results/v30" / bench / "tasks.json", d / "tasks.json")   # the split of v30: the sealed part stays sealed
    tk = Tasks(bench, WS)
    final = L.lap(tk) | {"at": time.strftime("%F %T")}
    (d / "state.json").write_text(json.dumps({"final": final}, ensure_ascii=False, indent=1))
    say(f"DONE lap {bench}: {final['id']}, {'new' if final['new'] else 'unchanged'}, tokens {tk.client.used}")


def test(bench):
    import contextlib
    import fair_test as F
    from pipeline.run import stored_tests
    from pipeline.tasks import I, P, TESTS, Tasks, alive, protocol, say
    d = WS / bench
    final = json.loads((d / "state.json").read_text())["final"]
    if not final["new"]:
        return say(f"DONE test {bench}: the harness did not change, so its test result stands and nothing is run")
    split, ids = protocol(bench)["test"]
    P.memo_search(bench)
    root = Path(final["root"])
    say(f"{bench}: test of {final['id']}, {TESTS[bench]} rolls of {len(ids)} tasks")
    with contextlib.ExitStack() as st:
        for src in Tasks.searchers(root):
            st.enter_context(alive(src))
        F.Test(bench, split, ids, {"new": (root, None)}, I.Meter(I.MODEL), d / "fair", "v31f", I.WORKERS, say).run(TESTS[bench], TESTS[bench], time.time() + 10 ** 6)
    rows = F.rows_of(d / "fair" / "test.jsonl")
    ks = F.whole(rows, ["new"], ids)
    say(f"  new: {sum(F.share(rows, 'new', ks).values()) / len(ids):.1%} ({len(ks)} rolls)")
    say("  " + F.text("new", "H0, stored rolls", F.compare(rows + stored_tests(bench, set(ids)), "new", "H0", ks, ks_b=range(1, 99)), None))
    say(f"DONE test {bench}")


if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sys.stdout = open(WS / bench / f"{cmd}.log", "a", buffering=1)
    {"optimise": optimise, "test": test}[cmd](bench)
    from pipeline.tasks import say
    say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
