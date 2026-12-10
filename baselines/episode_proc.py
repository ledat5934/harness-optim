"""One episode (or one fork of a saved run) in a process of its own: `python -m baselines.episode_proc <request.json>`.

An execution setting, it changes no episode. AppWorld's timeouts are signal based (they need a main thread) and its
safety guard and frozen clock are process global, so in one process its episodes can only run one after another.
Here each episode gets a process (its main thread), several at a time, each with its own AppWorld experiment folder
(`APPWORLD_EXPERIMENT` + slot), so two episodes never share an output folder even on the same task.

The request names the harness root, the task and the run tag; the result (the record `common.evaluate` or
`b4_diff.run_diff` would have made, without writing it) goes to the request's `result` file. The parent writes it.
"""
from __future__ import annotations

import dataclasses
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT_S = int(os.environ.get("EPISODE_PROC_TIMEOUT_S", "5400"))


def _client(req: dict):
    import llm
    c = req.get("client") or {}
    kw = {k: c[k] for k in ("model", "base_url", "temperature", "max_tokens") if c.get(k) is not None}
    return llm.LLM(**kw)


def client_spec(client) -> dict:
    """What a child needs to build the same model client (no key: the child reads it from its environment)."""
    return {k: getattr(client, k, None) for k in ("model", "base_url", "temperature", "max_tokens")}


def main(path: str) -> None:
    req = json.loads(Path(path).read_text(encoding="utf-8"))
    import benchmarks.common as bc
    from baselines import common as C
    if req.get("traj_dir"):
        bc.TRAJ_DIR = Path(req["traj_dir"])
    if req.get("out_dir"):
        C.OUT = Path(req["out_dir"])
        C.RUNS = C.OUT / "runs"
    client = _client(req)
    if req["kind"] == "fork":
        from baselines import b4_diff as D
        f = req["fork"]
        rec = D.run_diff(req["bench"], req["split"], [f["src"]], req["root"], f["src_root"], client, f["tag"], None,
                         Path(f["cache"]), k=f["k"], workers=1, label=req.get("label"),
                         lookahead=int(f.get("lookahead") or 0))[0]
    else:
        ad = C.adapter(req["bench"])
        h = C.LazyHarness(req["root"])
        r = ad.run_episode(req["task_id"], h, client, split=req["split"], run_tag=req["run_tag"])
        rec = dataclasses.asdict(r)
        if getattr(h, "last", None) is not None:
            rec["bundle"] = h.last.bundle
            rec["composer_meta"] = h.last.meta
    Path(req["result"]).write_text(json.dumps(rec, default=str), encoding="utf-8")


def run(req: dict, slot: int) -> dict | None:
    """Run `req` in a child process on AppWorld experiment slot `slot`. None when the child left no result.
    The record carries `wall_s` (the child's wall time)."""
    import time

    import benchmarks.common as bc
    from baselines import common as C
    with tempfile.TemporaryDirectory(prefix="ep_") as d:
        rq = {**req, "result": str(Path(d) / "result.json"), "traj_dir": str(bc.TRAJ_DIR), "out_dir": str(C.OUT)}
        (Path(d) / "req.json").write_text(json.dumps(rq, default=str), encoding="utf-8")
        env = {**os.environ, "APPWORLD_EXPERIMENT": f"{os.environ.get('APPWORLD_EXPERIMENT', 'harnessgraph_smoke')}_p{slot}",
               "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        t0 = time.time()
        try:
            p = subprocess.run([sys.executable, "-W", "ignore", "-m", "baselines.episode_proc", str(Path(d) / "req.json")],
                               cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                               timeout=TIMEOUT_S)
            err = p.stderr.decode("utf-8", "replace")[-600:] if p.returncode else ""
        except subprocess.TimeoutExpired:
            err = f"child process timed out after {TIMEOUT_S}s"
        f = Path(rq["result"])
        if f.exists():
            return {**json.loads(f.read_text(encoding="utf-8")), "wall_s": round(time.time() - t0, 1)}
        print(f"    [episode_proc] no result ({err.strip().splitlines()[-1] if err.strip() else 'no error text'})",
              flush=True)
        return None


def pmap(reqs: list[dict], procs: int) -> list[dict | None]:
    """Run the requests `procs` at a time, each in its own process (slot i % procs never runs two at once)."""
    from concurrent.futures import ThreadPoolExecutor
    from queue import Queue
    slots: Queue = Queue()
    for i in range(procs):
        slots.put(i)

    def one(rq):
        s = slots.get()
        try:
            return run(rq, s)
        finally:
            slots.put(s)

    with ThreadPoolExecutor(max_workers=procs) as ex:
        return list(ex.map(one, reqs))


if __name__ == "__main__":
    main(sys.argv[1])
