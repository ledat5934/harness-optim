"""Terminal-Bench 2.0 adapter (plain Docker, same task dirs and verifier as Harbor).

Task dirs come from `harbor download terminal-bench@2.0 --export -o data/tb2` (89 tasks). Each episode:
  reset    -> `docker run` the task's prebuilt image (task.toml [environment].docker_image, cpus, memory),
              `sleep infinity`, like Harbor's docker-compose-prebuilt.yaml; /logs/{agent,verifier} created.
  step     -> tool `bash(command, timeout_sec)`: one `docker exec bash -c` per call. The working directory
              persists between calls (a fresh process each time, so `export`s do not; write them to a file).
  evaluate -> copy tests/ to /tests, run /tests/test.sh as Harbor does (stdout to /logs/verifier/test-stdout.txt),
              reward = /logs/verifier/reward.txt (or reward.json "reward"); success = reward >= 1.
The agent wall-clock limit is task.toml [agent].timeout_sec (as in Harbor); steps are capped at MAX_STEPS.

Sandbox infra (same for every compared harness, see scripts/tb2_infra.sh): outbound TLS is re-terminated here,
so the sandbox CA is mounted read-only and the usual CA env vars point at it.
Splits: benchmarks/terminal_bench2/splits.json (scripts/make_tb2_splits.py: seeded shuffle, no hand-picking).
"""
from __future__ import annotations

import contextlib
import heapq
import io
import itertools
import tarfile

import json
import locale
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
import tomllib
import uuid
from pathlib import Path

import llm
from benchmarks.common import BAD_ARGS, Result, StepResult, TaskSpec, run_with_env, tool_arg

BENCH = "terminal_bench2"
ROOT = Path(__file__).resolve().parents[2]
TASK_ROOT = Path(os.environ.get("TB2_TASK_ROOT", ROOT / "data" / "tb2" / "terminal-bench"))
SPLITS_FILE = Path(__file__).with_name("splits.json")
MAX_STEPS = int(os.environ.get("TB2_MAX_STEPS", "100"))
DEFAULT_CMD_TIMEOUT = 180
MAX_CMD_TIMEOUT = 1800
CA_HOST = os.environ.get("TB2_CA_FILE", "/root/.ccr/ca-bundle.crt")
CA_CT = "/usr/local/share/sandbox-proxy-ca.crt"
CA_VARS = ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "PIP_CERT", "NODE_EXTRA_CA_CERTS",
           "GIT_SSL_CAINFO")
MIN_FREE_GB = float(os.environ.get("TB2_MIN_FREE_GB", "5"))
CWD_FILE = "/tmp/.agent_cwd"

GUIDANCE = """You are an autonomous agent solving a task inside a Linux container, using a bash shell.
- Use the `bash` tool to run commands. Each call runs in a fresh bash process; the working directory persists
  between calls, environment variables do not (put them in a file and `source` it if you need them).
- Commands time out after `timeout_sec` (default 180 s, max 1800 s). Start long-running services in the background
  with `nohup ... > /tmp/x.log 2>&1 &` so the call returns.
- There is no interactive terminal: do not start editors or pagers; write files with heredocs or scripts.
- Explore before acting, verify your result yourself (run the program, check the files the task asks for).
- When the task is complete, call `finish`. The container is graded after you finish, by hidden tests."""

TOOLS = [
    {"type": "function", "function": {
        "name": "bash",
        "description": "Run a bash command in the task container. Returns combined stdout/stderr and the exit code.",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string", "description": "The bash command(s) to run."},
            "timeout_sec": {"type": "integer", "description": "Timeout in seconds (default 180, max 1800)."}},
            "required": ["command"]}}},
    {"type": "function", "function": {
        "name": "finish",
        "description": "Declare the task complete. The container is then graded.",
        "parameters": {"type": "object", "properties": {
            "summary": {"type": "string", "description": "One-line summary of what was done."}}}}},
]

_pull_lock = threading.Lock()
_pulled: set[str] = set()
_last_used: dict[str, float] = {}  # image -> last time an episode asked for it (eviction order)
PULL_RATE_WAIT_S = float(os.environ.get("TB2_PULL_RATE_WAIT_S", "3600"))


def _docker(*args: str, timeout: float | None = None, input: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, input=input,
                          errors="replace")


OUT_KEEP = int(os.environ.get("TB2_OUT_KEEP", str(2 << 20)))  # bytes kept from each end of one output stream


class _Capped:
    """One output stream of a command, read as it arrives: all of it up to 2*keep bytes, beyond that the first and
    the last `keep` bytes. A command that prints gigabytes (an endless loop, a binary file) cannot fill the memory of
    the process that runs the episodes; whatever a harness shows of an observation is cut from far smaller ends."""

    def __init__(self, keep: int):
        self.keep, self.head, self.tail, self.n = keep, bytearray(), bytearray(), 0

    def feed(self, b: bytes) -> None:
        self.n += len(b)
        room = 2 * self.keep - len(self.head)
        if room > 0:
            self.head += b[:room]
            b = b[room:]
        if b:
            self.tail += b
            if len(self.tail) > 2 * self.keep:
                del self.tail[:-self.keep]

    def text(self) -> str:
        if not self.tail:
            data = bytes(self.head)
        elif len(self.head) + len(self.tail) <= 2 * self.keep:
            data = bytes(self.head + self.tail)
        else:
            tail = self.tail[-self.keep:]
            data = (bytes(self.head[:self.keep]) + f"\n[... {self.n - self.keep - len(tail)} bytes of output "
                    f"dropped by the environment ...]\n".encode() + bytes(tail))
        return data.decode(locale.getpreferredencoding(False), "replace").replace("\r\n", "\n").replace("\r", "\n")


def _run_capped(cmd: list[str], timeout: float, keep: int = 0) -> subprocess.CompletedProcess:
    """subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout), with each output
    stream bounded by _Capped. Same result whenever a stream is at most 2*keep bytes."""
    keep = keep or OUT_KEEP
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    bufs = (_Capped(keep), _Capped(keep))

    def pump(f, buf):
        for b in iter(lambda: f.read1(1 << 16), b""):
            buf.feed(b)
    ts = [threading.Thread(target=pump, args=(f, b), daemon=True) for f, b in zip((p.stdout, p.stderr), bufs)]
    for t in ts:
        t.start()
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        for t in ts:
            t.join(5)
        raise subprocess.TimeoutExpired(cmd, timeout, bufs[0].text(), bufs[1].text()) from None
    for t in ts:
        t.join()
    return subprocess.CompletedProcess(cmd, p.returncode, bufs[0].text(), bufs[1].text())


def list_tasks(split: str) -> list[str]:
    if split == "all":
        return sorted(p.name for p in TASK_ROOT.iterdir() if (p / "task.toml").exists())
    return list(json.loads(SPLITS_FILE.read_text(encoding="utf-8"))[split])


def task_config(task_id: str) -> dict:
    return tomllib.loads((TASK_ROOT / task_id / "task.toml").read_text(encoding="utf-8"))


def _free_gb(path: str = "/var/lib/docker") -> float:
    try:
        return shutil.disk_usage(path).free / 1e9
    except Exception:
        return 1e9


def _nontest_images() -> set[str]:
    """Docker images of the train/val tasks of splits.json."""
    try:
        sp = json.loads(SPLITS_FILE.read_text())
    except Exception:
        return set()
    test = set(sp.get("test", []))
    out = set()
    for ph in ("train", "val"):
        for t in sp.get(ph, []):
            if t in test:
                continue
            try:
                out.add(tomllib.loads((TASK_ROOT / t / "task.toml").read_text())["environment"]["docker_image"])
            except Exception:
                pass
    return out


def _evict_for_space(keep: str) -> None:
    """Remove train/val images one at a time, least recently used first, until MIN_FREE_GB + 2 GB is free. Removing all
    of them at once (the old behaviour) made the next tasks pull everything again and ran into registry rate limits.
    `docker rmi` refuses images a container uses; besides the images this process pulled, only train/val images are
    candidates (other runs here grade on test tasks)."""
    for img in sorted((_pulled | _nontest_images()) - {keep}, key=lambda im: _last_used.get(im, 0.0)):
        if _free_gb() >= MIN_FREE_GB + 2:
            break
        if _docker("rmi", img, timeout=600).returncode == 0:
            _pulled.discard(img)
            _last_used.pop(img, None)


def _rate_limited(stderr: str) -> bool:
    s = stderr.lower()
    return "429" in s or "toomanyrequests" in s or "too many requests" in s


def _ensure_image(image: str) -> None:
    """Make `image` present. A registry rate limit (HTTP 429) is waited out with backoff, for at most
    TB2_PULL_RATE_WAIT_S seconds, instead of failing the episode; other pull errors get 3 attempts. The lock is not held
    while waiting, so episodes whose image is already present are not blocked."""
    deadline = time.time() + PULL_RATE_WAIT_S
    attempt = 0
    while True:
        with _pull_lock:
            _last_used[image] = time.time()
            if _free_gb() < MIN_FREE_GB:
                _evict_for_space(image)
            if image in _pulled or _docker("image", "inspect", image, timeout=60).returncode == 0:
                _pulled.add(image)
                return
            p = _docker("pull", "-q", image, timeout=1800)
            if p.returncode == 0:
                _pulled.add(image)
                return
        attempt += 1
        limited = _rate_limited(p.stderr)
        if (limited and time.time() >= deadline) or (not limited and attempt >= 3):
            raise RuntimeError(f"docker pull failed: {p.stderr[-500:]}")
        time.sleep(min(60 * 2 ** (attempt - 1), 600) if limited else 10 * attempt)


class TB2Env:
    def __init__(self, task_id: str, image: str | None = None):
        """`image`: a state kept by `freeze`, instead of the image of the task."""
        self.task_id, self.image = task_id, image
        self.dir = TASK_ROOT / task_id
        self.cfg = task_config(task_id)
        self.name = f"hx_{uuid.uuid4().hex[:12]}"
        self.started = False
        self.t0 = None
        self.agent_timeout = float(self.cfg.get("agent", {}).get("timeout_sec", 900))
        self.counts = {"bash": 0, "timeouts": 0}
        self.finished = False

    # ---------------------------------------------------------------- lifecycle
    def _ca_args(self) -> list[str]:
        if not Path(CA_HOST).exists():
            return []
        out = ["-v", f"{CA_HOST}:{CA_CT}:ro"]
        for k in CA_VARS:
            out += ["-e", f"{k}={CA_CT}"]
        return out

    def reset(self) -> TaskSpec:
        env = self.cfg.get("environment", {})
        image = self.image or env["docker_image"]
        _ensure_image(image)
        args = ["run", "-d", "--name", self.name, "--label", "harness-optim=tb2"]
        if env.get("cpus"):
            args += ["--cpus", str(env["cpus"])]
        if env.get("memory"):
            args += ["--memory", str(env["memory"]).replace("G", "g").replace("M", "m")]
        args += self._ca_args() + [image, "sh", "-c", "sleep infinity"]
        p = _docker(*args, timeout=300)
        if p.returncode != 0:
            raise RuntimeError(f"docker run failed: {p.stderr[-500:]}")
        self.started = True
        _docker("exec", "-u", "root", self.name, "sh", "-c", "mkdir -p /logs/agent /logs/verifier && chmod 777 /logs "
                "/logs/agent /logs/verifier", timeout=60)
        self.t0, self.w0 = time.time(), llm.provider_waited()
        instruction = (self.dir / "instruction.md").read_text(encoding="utf-8")
        first = self._exec("pwd; ls -la", 60)
        return TaskSpec(task_id=self.task_id, benchmark=BENCH, instruction=instruction,
                        initial_observation=f"$ pwd; ls -la\n{first}", tools=TOOLS, guidance=GUIDANCE,
                        finish_tool="finish", max_steps=MAX_STEPS,
                        meta={"agent_timeout_sec": self.agent_timeout,
                              "category": self.cfg.get("metadata", {}).get("category")})

    def close(self) -> None:
        if self.started:
            _docker("rm", "-f", self.name, timeout=120)
            self.started = False

    # ---------------------------------------------------------------- actions
    def _exec(self, command: str, timeout: int) -> str:
        wrapped = (f'cd "$(cat {CWD_FILE} 2>/dev/null || pwd)" 2>/dev/null; '
                   f'{command}\n__ec=$?; pwd > {CWD_FILE} 2>/dev/null; exit $__ec')
        inner = f"timeout -k 5 {timeout} bash -c {shlex.quote(wrapped)}"
        script = f"if command -v timeout >/dev/null 2>&1; then {inner}; else bash -c {shlex.quote(wrapped)}; fi"
        try:
            p = _run_capped(["docker", "exec", self.name, "bash", "-c", script], timeout=timeout + 30)
        except subprocess.TimeoutExpired:
            self.counts["timeouts"] += 1
            return f"[command timed out after {timeout}s]"
        out = (p.stdout or "") + (p.stderr or "")
        if p.returncode == 124:
            self.counts["timeouts"] += 1
            return f"{out}\n[command timed out after {timeout}s]"
        return f"{out}\n[exit code {p.returncode}]"

    def elapsed(self) -> float:
        """Agent wall-clock time so far, without the time its model calls waited on the provider (quota windows,
        retries, concurrency slots: llm.provider_waited) in this thread since reset."""
        return time.time() - (self.t0 or time.time()) - (llm.provider_waited() - getattr(self, "w0", 0.0))

    def set_elapsed(self, seconds: float) -> None:
        """A stored run brought back by executing its commands again (no model call) goes on at the time the stored run had used."""
        self.t0 -= max(0.0, seconds - self.elapsed())

    def refused(self, observation: str) -> bool:
        """Did the time limit refuse this call of a stored run? Then it is not executed when the run is brought back."""
        return str(observation).startswith("[agent time limit of ")

    def freeze(self, tag: str, most_mb: float) -> tuple[str, float]:
        """Keep the container's files as image `tag`: ('' or why this would not be the whole state or is too large, its size in MB)."""
        p = _docker("inspect", "-s", "--format", "{{.SizeRw}} {{range .Mounts}}{{.Type}} {{end}}", self.name, timeout=300)
        if p.returncode != 0:
            return "no container", 0
        size, *mounts = p.stdout.split()
        mb = int(size) / 1e6
        if "volume" in mounts:
            return "a volume", mb
        alive = [x for x in _docker("top", self.name, "-eo", "pid,stat,args", timeout=60).stdout.splitlines()[1:]
                 if x.split()[1][0] != "Z" and "sleep infinity" not in x]
        if alive:
            return "processes are running", mb
        if mb > most_mb:
            return "too large", mb
        return "" if _docker("commit", self.name, tag, timeout=600).returncode == 0 else "not kept", mb

    def step(self, tool: str, args: dict) -> StepResult:
        elapsed = self.elapsed()
        if elapsed > self.agent_timeout:
            return StepResult(f"[agent time limit of {int(self.agent_timeout)}s reached; the task is graded now]",
                              done=True, info={"timeout": True})
        if tool == "finish":
            self.finished = True
            return StepResult("Task marked complete; it will be graded now.", done=True)
        if tool != "bash":
            return StepResult(f"Unknown tool '{tool}'. Use `bash` or `finish`.")
        cmd = tool_arg(args, "command", "cmd", "script", "keystrokes")
        if cmd is None:
            return StepResult(BAD_ARGS)
        try:
            to = int(args.get("timeout_sec") or DEFAULT_CMD_TIMEOUT)
        except (TypeError, ValueError):
            to = DEFAULT_CMD_TIMEOUT
        to = max(1, min(MAX_CMD_TIMEOUT, to, int(self.agent_timeout - elapsed) + 1))
        self.counts["bash"] += 1
        return StepResult(self._exec(str(cmd), to))

    # ---------------------------------------------------------------- grading
    def _read(self, path: str) -> str:
        """A file of the container via `docker cp` (no process inside it: works when the container is overloaded)."""
        try:
            p = subprocess.run(["docker", "cp", f"{self.name}:{path}", "-"], capture_output=True, timeout=120)
            if p.returncode != 0:
                return ""
            with tarfile.open(fileobj=io.BytesIO(p.stdout)) as tf:
                m = tf.next()
                f = tf.extractfile(m) if m else None
                return f.read().decode("utf-8", "replace") if f else ""
        except (subprocess.TimeoutExpired, tarfile.TarError):
            return ""

    def evaluate(self) -> tuple[bool, dict]:
        info = {"tool_counts": dict(self.counts), "finished": self.finished,
                "agent_wall_s": round(time.time() - (self.t0 or time.time()), 1), "agent_s": round(self.elapsed(), 1)}
        tests = self.dir / "tests"
        p = _docker("cp", f"{tests}/.", f"{self.name}:/tests", timeout=300)
        if p.returncode != 0:
            _docker("exec", "-u", "root", self.name, "mkdir", "-p", "/tests", timeout=60)
            p = _docker("cp", f"{tests}/.", f"{self.name}:/tests", timeout=300)
            if p.returncode != 0:
                raise RuntimeError(f"copy tests failed: {p.stderr[-300:]}")
        vcfg = self.cfg.get("verifier", {})
        vt = int(float(vcfg.get("timeout_sec", 900)))
        envargs = []
        for k, v in (vcfg.get("env") or {}).items():
            envargs += ["-e", f"{k}={v}"]
        if Path(CA_HOST).exists():
            for k in CA_VARS:
                envargs += ["-e", f"{k}={CA_CT}"]
        _docker("exec", "-u", "root", self.name, "chmod", "+x", "/tests/test.sh", timeout=60)
        with _room(self.task_id):
            t0 = time.time()
            try:
                _docker("exec", *envargs, self.name, "bash", "-c",
                        "bash /tests/test.sh > /logs/verifier/test-stdout.txt 2>&1", timeout=vt + 60)
            except subprocess.TimeoutExpired:
                info["verifier_timeout"] = True
            info["verifier_wall_s"] = round(time.time() - t0, 1)
            if not info.get("verifier_timeout"):  # a grading that this machine broke off is not a verdict
                if _docker("inspect", "-f", "{{.State.Running}}", self.name, timeout=60).stdout.strip() != "true":
                    raise RuntimeError("the container was gone before the grading ended")
                if "No space left on device" in self._read("/logs/verifier/test-stdout.txt") and _free_gb() < 1.5:
                    raise RuntimeError("the disk was full while the run was graded")
        r = (self._read("/logs/verifier/reward.txt") or self._read("/logs/verifier/reward.json")).strip()
        reward = 0.0
        try:
            reward = float(r)
        except ValueError:
            try:
                reward = float(json.loads(r).get("reward", 0))
            except Exception:
                info["reward_parse_error"] = r[:200]  # no reward file (e.g. a wedged verifier) grades as 0
        # Only aggregate counts are kept: the hidden tests' messages never reach the trajectory or any proposer. The one exception is asked for by
        # name and holds for training tasks only (I-108): the names and short messages of the failed checks, for the pipeline's designers.
        said = self._read("/logs/verifier/test-stdout.txt")
        counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|error|errors)\b", said[-400:])}
        info.update({"reward": reward, "tests": counts})
        if reward < 1 and os.environ.get("TB2_TRAIN_CHECKS") == "1" and self.task_id in {*list_tasks("train"), *list_tasks("train2")}:
            info["failed_checks"] = failed_checks(said)
        return reward >= 1.0, info


_LARGE, _large_lock = re.compile(r"(?<![\w.])(torch|tensorflow|transformers|vllm|jax)\b"), threading.Lock()
LARGE_GB = float(os.environ.get("TB2_LARGE_GB", "0"))  # > 0: gradings that install a machine-learning library go one at a time and wait for this much free disk


def large(task_id) -> bool:
    """The grading installs a machine-learning library (5 to 7 GB in the container)."""
    files = [f for f in (TASK_ROOT / task_id / "tests").rglob("*") if f.suffix in (".sh", ".py", ".toml", ".txt") and f.stat().st_size < 200_000]
    return any(_LARGE.search(f.read_text(encoding="utf-8", errors="replace")) for f in files)


@contextlib.contextmanager
def _room(task_id):
    if not LARGE_GB or not large(task_id):
        yield
        return
    with _large_lock:
        end = time.time() + 1200
        while _free_gb() < LARGE_GB and time.time() < end:
            time.sleep(5)
        yield


def failed_checks(said: str, most=8) -> list[str]:
    """Of a verifier's output: one line for every failed check, with the first lines of its message."""
    said = re.sub(r"\x1b\[[0-9;]*m", "", said)
    out, cur = {}, None
    for line in said.splitlines():
        m = re.match(r"_{3,} (?:ERROR at \w+ of )?([\w.\[\]:-]+) _{3,}$", line)
        if m:
            cur = out.setdefault(m[1], [])
        elif cur is not None and line.startswith("E  ") and len(cur) < 4:
            cur.append(line[2:].strip()[:260])
        elif line.startswith("==="):
            cur = None
    for m in re.finditer(r"^(?:FAILED|ERROR) \S*?::(\S+)(?: - (.*))?$", said, re.M):
        if not any(k.split(".")[-1] == m[1].split("::")[-1] for k in out):
            out[m[1]] = [(m[2] or "")[:260]]
    return [f"check {k} failed: {' / '.join(x for x in v if x)}"[:700] for k, v in list(out.items())[:most]] or [f"the checks ended with: {said.strip()[-500:]}"]


class _Seats:
    """At most `n` containers of this process at a time (the number in the file TB2_SEATS_FILE, if there is one, which may change while it runs);
    a run whose tag holds FIRST (a short trial somebody waits for) goes before the others."""

    def __init__(self, n: int):
        self.n, self.used, self.cond, self.line, self.no = n, 0, threading.Condition(), [], itertools.count()

    def free(self) -> bool:
        try:
            n = int(Path(os.environ["TB2_SEATS_FILE"]).read_text())
        except (KeyError, OSError, ValueError):
            n = self.n
        return self.used < n and (self.used == 0 or START_GB <= 0 or _free_gb() >= START_GB)   # running containers grow: none is added when the disk is short

    @contextlib.contextmanager
    def seat(self, run_tag: str):
        with self.cond:
            me = (0 if FIRST and FIRST in run_tag else 1, next(self.no))
            heapq.heappush(self.line, me)
            while not (self.line[0] == me and self.free()):
                self.cond.wait(30)
            heapq.heappop(self.line)
            self.used += 1
            self.cond.notify_all()
        try:
            yield
        finally:
            with self.cond:
                self.used -= 1
                self.cond.notify_all()


FIRST = os.environ.get("TB2_FIRST", "")
START_GB = float(os.environ.get("TB2_START_GB", "0"))
_SEATS = _Seats(int(os.environ["TB2_SEATS"])) if os.environ.get("TB2_SEATS") else None


def run_episode(task_id: str, harness, llm, split: str = "train", run_tag: str = "adhoc",
                max_steps: int | None = None, image: str | None = None) -> Result:
    with _SEATS.seat(run_tag) if _SEATS else contextlib.nullcontext():
        return run_with_env(BENCH, task_id, lambda: TB2Env(task_id, image), harness, llm, run_tag=run_tag, max_steps=max_steps)
