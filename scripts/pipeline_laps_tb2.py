"""v31 on Terminal-Bench 2 (pipeline/laps_tb2.py); same commands and state as scripts/pipeline_laps.py."""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import pipeline_laps as M  # noqa: E402

if __name__ == "__main__":
    cmd, bench = sys.argv[1:3]
    assert bench == "terminal_bench2"
    (M.WS / bench).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    sys.stdout = open(M.WS / bench / f"{cmd}.log", "a", buffering=1)
    from pipeline import laps, laps_tb2
    from pipeline.tasks import say
    laps.lap = laps_tb2.lap
    {"optimise": M.optimise, "test": M.test}[cmd](bench)
    say(f"  {(time.time() - t0) / 60:.0f} min")
    os._exit(0)
