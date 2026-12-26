"""How many failed training runs were right at an earlier step and then spoiled it? A ceiling for "stop earlier" or "go back". No model call.

A stored run is brought back by executing its tool calls again (as I-83 does); the grader is asked after every step. Runs that do not end with the
stored verdict are left out. A measurement for the docs: nothing of it goes to an agent or into a harness.

  python scripts/i83_earlier.py list BENCH [PER_TASK]        paths of the failed runs that I-83 could bring back
  python scripts/i83_earlier.py one BENCH PATH OUT           one run, one line appended to OUT
  python scripts/i83_earlier.py sum OUT
"""
from __future__ import annotations

import collections
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
LONGEST = 25 * 60
READS = re.compile(r"^\s*(ls|cat|head|tail|pwd|find|grep|which|file|wc|stat|echo|env|ps|df|du)\b[^>;&|]*$")  # a command that only reads: the state is graded already


def runs(bench, per_task=None):
    base = [json.loads(l) for l in open(ROOT / "results/i83" / bench / "base.jsonl")]
    exact, by = bench != "terminal_bench2", collections.defaultdict(list)
    for r in base:
        if not r.get("error") and r["ok"] == r["before"] and not r["ok"] and (r["same"] == r["steps"] or not exact):
            by[r["task"]].append(r["key"])
    return [k for t in sorted(by) for k in sorted(by[t])[:per_task]]


def one(bench, path, out):
    from baselines import b4_close as CL
    from baselines import common as C
    traj, t0 = json.loads(Path(path).read_text(encoding="utf-8")), time.time()
    task = traj["task_id"]
    if bench == "appworld":
        from benchmarks.appworld import adapter as A
        env = A.AppWorldEnv(task, "train")
    else:
        from benchmarks.terminal_bench2 import adapter as A
        env = A.TB2Env(task)
    steps, seen, n, cut = CL.saved_steps(traj["events"]), [], 0, False
    try:
        env.reset()
        env.agent_timeout = 10 ** 6  # the graders' time is not the agent's
        for i, s in enumerate(steps):
            env.step(s["tool"], s["args"])
            last = i == len(steps) - 1
            if bench == "terminal_bench2" and not last and READS.match(str((s["args"] or {}).get("command") or "")):
                continue
            if time.time() - t0 > LONGEST and not last:
                cut = True
                continue
            if bench == "terminal_bench2":
                A._docker("exec", "-u", "root", env.name, "sh", "-c", "rm -f /logs/verifier/reward.*", timeout=60)
            ok, info = env.evaluate()
            n += 1
            p, f = (info.get("passes"), info.get("failures")) if bench == "appworld" else ((info.get("tests") or {}).get("passed", 0), (info.get("tests") or {}).get("failed", 0))
            seen.append([i, bool(ok), p, f])
        row = {"n": len(steps), "graded": n, "seen": seen, "cut": cut, "s": round(time.time() - t0)}
    except Exception as e:  # noqa: BLE001
        row = {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    finally:
        env.close()
    with open(out, "a") as fh:
        fh.write(json.dumps(row) + "\n")  # no task and no path


def total(out):
    rows = [json.loads(l) for l in open(out)]
    good = [r for r in rows if r.get("seen") and not r["seen"][-1][1]]
    early = [r for r in good if any(ok for _, ok, _, _ in r["seen"][:-1])]
    more = [r for r in good if max((p or 0) for _, _, p, _ in r["seen"]) > (r["seen"][-1][2] or 0)]
    print(f"{len(rows)} runs, {sum('error' in r for r in rows)} not executed, {len(rows) - len(good) - sum('error' in r for r in rows)} ended right this time; of {len(good)}: "
          f"right at an earlier step {len(early)}; more checks passed at an earlier step than at the end {len(more)}; grading stopped early in {sum(r['cut'] for r in good)}")


if __name__ == "__main__":
    cmd, a = sys.argv[1], sys.argv[2:]
    if cmd == "list":
        print("\n".join(runs(a[0], int(a[1]) if len(a) > 1 else None)))
    elif cmd == "one":
        one(*a)
        sys.stdout.flush()
        os._exit(0)
    else:
        total(a[0])
