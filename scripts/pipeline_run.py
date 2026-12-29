"""The pipeline of docs/pipeline_design.md.

  python scripts/pipeline_run.py optimise BENCH    steps 1 to 6 from H0
  python scripts/pipeline_run.py test BENCH        step 7, once
env: PIPE_WS (default results/v30), PIPE_MEASURE (harnesses in complete runs at the same time), I69_WORKERS (runs of one harness at a time).
Task ids and texts are never printed; what the runs print goes to a file that is not shown."""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
WS = Path(os.environ.get("PIPE_WS", ROOT / "results" / "v30"))

if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    (WS / bench).mkdir(parents=True, exist_ok=True)
    if cmd == "test":
        for k in ("TB2_TRAIN_CHECKS", "APPWORLD_TRAIN_CHECKS"):
            os.environ.pop(k, None)
    t0 = time.time()
    sys.stdout = open(WS / bench / f"{cmd}.log", "a", buffering=1)
    from pipeline import run
    {"optimise": run.optimise, "test": run.test}[cmd](bench, WS)
    run.say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
