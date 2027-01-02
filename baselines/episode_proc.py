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
import itertools
import json
import os
import subprocess
import sys
import tempfile
import threading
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
        if req.get("guarded"):  # I-69: the environment's budgets are enforced outside the harness's code
            from baselines.b4_bigmove import Guarded
            h = Guarded(req["root"], req.get("budget"))
        elif req.get("reopen"):  # I-83: a stored run brought back to its end, then the part under test
            from baselines.b4_close import Reopen
            h = Reopen(req["reopen"]["path"], req["reopen"]["src"])
        else:
            h = C.LazyHarness(req["root"])
        r = ad.run_episode(req["task_id"], h, client, split=req["split"], run_tag=req["run_tag"])
        rec = dataclasses.asdict(r)
        if getattr(h, "last", None) is not None:
            rec["bundle"] = h.last.bundle
            rec["composer_meta"] = h.last.meta
    Path(req["result"]).write_text(json.dumps(rec, default=str), encoding="utf-8")


def supervise(p, mark: Path, limit: float, poll: float = 15.0, grace: float | None = None, clock=None,
              sleep=None) -> bool:
    """Wait for the child `p`; kill it once it has worked `limit` seconds. Time while it waits for the quota (its
    LLM client touches `mark` before each wait, at most LLM_QUOTA_WAIT_MAX apart) is not counted: a quota window that
    closes for hours must not kill episodes that were only waiting. True when the child was killed."""
    import time
    clock = clock or time.time
    grace = float(os.environ.get("LLM_QUOTA_WAIT_MAX", "120")) + 60 if grace is None else grace

    def nap():  # returns as soon as the child exits (no latency added to a finished episode)
        if sleep is not None:
            return sleep(poll)
        try:
            p.wait(timeout=poll)
        except subprocess.TimeoutExpired:
            pass
    worked, last = 0.0, clock()
    while p.poll() is None:
        nap()
        now = clock()
        try:
            waiting = now - mark.stat().st_mtime <= grace
        except OSError:
            waiting = False
        if not waiting:
            worked += now - last
        last = now
        if worked > limit:
            p.kill()
            p.wait()
            return True
    return False


def warm() -> None:
    """`python -m baselines.episode_proc --warm`: loads AppWorld's modules once and makes each episode a fork of this process, which so far has
    opened no world, read no task and imported nothing of the project. A line {"id", "req", "env", "err"} on stdin starts an episode; "id pid" and
    then "id exit code" lines come back. Importing takes about two thirds of the time of a short episode."""
    import gc
    import random
    import select

    from appworld.apps import get_all_apps
    from appworld.common.utils import import_apis_module
    for app in get_all_apps():
        import_apis_module(app)
    assert threading.active_count() == 1
    gc.collect()
    gc.freeze()
    jobs, buf = {}, b""
    print("ready", flush=True)
    while True:
        if select.select([0], [], [], 0.1)[0]:
            got = os.read(0, 1 << 16)
            if not got:
                return
            buf += got
        *lines, buf = buf.split(b"\n")
        for line in lines:
            m = json.loads(line)
            pid = os.fork()
            if pid == 0:
                code = 1
                try:
                    out, err = os.open(os.devnull, os.O_RDWR), os.open(m["err"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
                    for fd, to in ((0, out), (1, out), (2, err)):
                        os.dup2(to, fd)
                    os.environ.clear()
                    os.environ.update(m["env"])
                    random.seed()
                    if "numpy" in sys.modules:
                        sys.modules["numpy"].random.seed()
                    main(m["req"])
                    code = 0
                except BaseException:
                    import traceback
                    traceback.print_exc()
                finally:
                    sys.stderr.flush()
                    os._exit(code)
            jobs[pid] = m["id"]
            print(m["id"], pid, flush=True)
        while jobs:
            pid, status = os.waitpid(-1, os.WNOHANG)
            if not pid:
                break
            print(jobs.pop(pid), "exit", os.waitstatus_to_exitcode(status), flush=True)


class Job:
    """An episode of the warm process, with the methods of Popen that `supervise` uses."""

    def __init__(self):
        self.pid, self.returncode, self.over = None, None, threading.Event()

    def end(self, code):
        self.returncode = code
        self.over.set()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if not self.over.wait(timeout):
            raise subprocess.TimeoutExpired("episode", timeout)
        return self.returncode

    def kill(self):
        if self.pid and self.returncode is None:
            try:
                os.kill(self.pid, 9)
            except ProcessLookupError:
                pass


class Warm:
    """The parent's side of `warm`."""

    def __init__(self, env):
        self.p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "baselines.episode_proc", "--warm"], cwd=str(ROOT), env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.jobs, self.n, self.lock = {}, 0, threading.Lock()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            w = line.split()
            job = self.jobs.get(w[0])
            if job and w[1] == "exit":
                job.end(int(w[2]))
            elif job:
                job.pid = int(w[1])
        self.p.wait()
        for job in list(self.jobs.values()):  # the warm process is gone: its episodes left no result
            if job.returncode is None:
                job.kill()
                job.end(-1)

    def start(self, req: str, env: dict, err: str) -> Job:
        with self.lock:
            self.n += 1
            job = self.jobs[str(self.n)] = Job()
            try:
                self.p.stdin.write(json.dumps({"id": str(self.n), "req": req, "env": env, "err": err}) + "\n")
                self.p.stdin.flush()
            except OSError:
                job.end(-1)
        return job


_WARM: list = []
_WARM_LOCK = threading.Lock()


def start_warm(req: str, env: dict, err: str) -> Job:
    with _WARM_LOCK:
        if not _WARM or _WARM[-1].p.poll() is not None:
            _WARM[:] = [Warm(env)]
        w = _WARM[-1]
    return w.start(req, env, err)


def run(req: dict, slot: int) -> dict | None:
    """Run `req` in a child process on AppWorld experiment slot `slot`. None when the child left no result.
    The record carries `wall_s` (the child's wall time)."""
    import time

    import benchmarks.common as bc
    from baselines import common as C
    with tempfile.TemporaryDirectory(prefix="ep_") as d:
        rq = {**req, "result": str(Path(d) / "result.json"), "traj_dir": str(bc.TRAJ_DIR), "out_dir": str(C.OUT)}
        (Path(d) / "req.json").write_text(json.dumps(rq, default=str), encoding="utf-8")
        mark = Path(d) / "quota_wait"
        env = {**os.environ, "APPWORLD_EXPERIMENT": f"{os.environ.get('APPWORLD_EXPERIMENT', 'harnessgraph_smoke')}_p{slot}",
               "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""), "LLM_WAIT_MARK": str(mark)}
        t0 = time.time()
        ef = Path(d) / "stderr.txt"
        if os.environ.get("EPISODE_WARM") == "1":  # AppWorld only: the same episode, forked from a process that has the modules loaded
            p = start_warm(str(Path(d) / "req.json"), env, str(ef))
            killed = supervise(p, mark, TIMEOUT_S)
        else:
            with open(ef, "wb") as f:
                p = subprocess.Popen([sys.executable, "-W", "ignore", "-m", "baselines.episode_proc", str(Path(d) / "req.json")],
                                     cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=f)
                killed = supervise(p, mark, TIMEOUT_S)
        err = ef.read_bytes().decode("utf-8", "replace")[-600:] if p.returncode and ef.exists() else ""
        if killed:
            err = f"child process timed out after {TIMEOUT_S}s of work (time waiting for the quota not counted)"
        f = Path(rq["result"])
        if f.exists():
            return {**json.loads(f.read_text(encoding="utf-8")), "wall_s": round(time.time() - t0, 1)}
        print(f"    [episode_proc] no result ({err.strip().splitlines()[-1] if err.strip() else 'no error text'})",
              flush=True)
        return None


_SLOTS, _BUSY = threading.Lock(), set()


class Seats:
    """At most this many children of one process at a time, over all of its calls: the number in the file EPISODE_SEATS_FILE, which may change while it
    runs. No limit without the file."""

    def __init__(self):
        self.used, self.cond = 0, threading.Condition()

    def free(self) -> bool:
        try:
            return self.used < int(Path(os.environ["EPISODE_SEATS_FILE"]).read_text())
        except (KeyError, OSError, ValueError):
            return True

    def __enter__(self):
        with self.cond:
            while not self.free():
                self.cond.wait(5)
            self.used += 1

    def __exit__(self, *_):
        with self.cond:
            self.used -= 1
            self.cond.notify()


SEATS = Seats()


def pmap(reqs: list[dict], procs: int, base: int = 0) -> list[dict | None]:
    """Run the requests `procs` at a time, each in its own process on the lowest slot from `base` up that nobody in this process uses
    (two calls at the same time never share a slot)."""
    from concurrent.futures import ThreadPoolExecutor

    def one(rq):
        with _SLOTS:
            s = next(n for n in itertools.count(base) if n not in _BUSY)
            _BUSY.add(s)
        try:
            with SEATS:
                return run(rq, s)
        finally:
            with _SLOTS:
                _BUSY.discard(s)

    with ThreadPoolExecutor(max_workers=procs) as ex:
        return list(ex.map(one, reqs))


if __name__ == "__main__":
    warm() if sys.argv[1] == "--warm" else main(sys.argv[1])
