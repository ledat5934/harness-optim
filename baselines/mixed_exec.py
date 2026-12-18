"""Execution of the mixed benchmark (benchmarks/mixed/adapter.py): one `common.evaluate` or `b4_diff.run_diff` call
on mixed tasks is split by benchmark. The benchmark whose interpreter is this process's runs here (a plain call with
the benchmark's own name and split); each other one runs the same call in a child process of its own interpreter
(`python -m baselines.mixed_exec <request.json>`). The groups run at the same time; the result keeps the call's order.

An execution setting, it changes no episode: each episode runs under its own benchmark's adapter, split and Python
environment, exactly as in that benchmark's own runs. Records keep the mixed phase as `split` (the call's label), so a
method sees one pool of tasks. Children append their records to the same result file (common.append_jsonl locks it).
"""
from __future__ import annotations

import itertools
import json
import os
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INTERP = {
    "appworld": os.environ.get("MIXED_PY_APPWORLD", "/root/aw-venv/bin/python"),
    "browsecomp_plus": os.environ.get("MIXED_PY_BCP", "/root/bcp-venv/bin/python"),
    "terminal_bench2": os.environ.get("MIXED_PY_TB2", sys.executable),
}
# extra environment of a child, per benchmark (as each benchmark's own launch scripts set it)
CHILD_ENV = {
    "appworld": {"APPWORLD_ROOT": os.environ.get("MIXED_APPWORLD_ROOT", "/root/appworld_root")},
    "browsecomp_plus": {"JAVA_HOME": os.environ.get("MIXED_JAVA_HOME", "/usr/lib/jvm/java-21-openjdk-amd64")},
    "terminal_bench2": {},
}
# AppWorld experiment folders: a child call holds one name of this pool, so calls that run at once never share one
_AW_LOCK = threading.Lock()
_AW_FREE = [f"m{i}" for i in range(16)]
_SEQ = itertools.count()


def _wait(bench: str) -> None:
    """MIXED_WAIT_<BENCH>=<file>: live episodes of that benchmark wait until the file exists (another measurement is
    using the machine for that benchmark). Only when the work runs changes; dry replays do not wait."""
    f = os.environ.get(f"MIXED_WAIT_{bench.upper()}")
    if not f or Path(f).exists():
        return
    print(f"    [mixed] {bench} episodes wait for {Path(f).name}", flush=True)
    import time
    while not Path(f).exists():
        time.sleep(60)


def local(bench: str) -> bool:
    # not realpath: a venv's interpreter is a link to the base one, and the venv is what differs
    return os.path.abspath(INTERP[bench]) == os.path.abspath(sys.executable)


def _ad():
    from benchmarks.mixed import adapter as M
    return M


def _groups(items, task_of) -> dict[str, list]:
    M = _ad()
    out: dict[str, list] = {}
    for it in items:
        out.setdefault(M.bench_of(task_of(it)), []).append(it)
    return out


def _sub_split(bench: str, split: str) -> str:
    return _ad().table()["subs"][bench]["phases"][split]["split"]


def call(bench: str, fn: str, kwargs: dict, client, composer: dict | None = None) -> list[dict]:
    """Run `fn` (evaluate / run_diff) with `kwargs` in a child of `bench`'s interpreter; its returned records."""
    import benchmarks.common as bc
    from baselines import common as C
    from baselines import episode_proc as P
    exp = None
    if bench == "appworld":
        with _AW_LOCK:
            if not _AW_FREE:
                raise RuntimeError("mixed: no free AppWorld experiment name (more than 16 AppWorld calls at once)")
            exp = _AW_FREE.pop(0)
    try:
        with tempfile.TemporaryDirectory(prefix="mx_") as d:
            req = {"fn": fn, "kwargs": kwargs, "client": P.client_spec(client), "composer": composer,
                   "traj_dir": str(bc.TRAJ_DIR), "out_dir": str(C.OUT), "result": str(Path(d) / "result.json")}
            (Path(d) / "req.json").write_text(json.dumps(req, default=str), encoding="utf-8")
            env = {**os.environ, **CHILD_ENV.get(bench, {}),
                   "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")}
            if exp is not None:
                env["APPWORLD_EXPERIMENT"] = f"{os.environ.get('APPWORLD_EXPERIMENT', 'mixed')}_{exp}"
            p = subprocess.Popen([INTERP[bench], "-W", "ignore", "-m", "baselines.mixed_exec", str(Path(d) / "req.json")],
                                 cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                 errors="replace")
            tail: list[str] = []
            for line in p.stdout:  # the child's progress lines, as if it ran here
                print(line, end="", flush=True)
                tail = (tail + [line])[-20:]
            p.wait()
            f = Path(req["result"])
            if p.returncode != 0 or not f.exists():
                raise RuntimeError(f"mixed: {bench} child for {fn} failed (exit {p.returncode}): "
                                   + "".join(tail)[-1500:])
            return json.loads(f.read_text(encoding="utf-8"))
    finally:
        if exp is not None:
            with _AW_LOCK:
                _AW_FREE.append(exp)


def _composer_spec(composer) -> dict | None:
    if composer is None:
        return None
    spec = getattr(composer, "mixed_spec", None)
    if spec is None:
        raise RuntimeError("mixed: this composer cannot be rebuilt in a child process (no mixed_spec)")
    return spec


def _run_groups(groups: dict[str, list], run) -> dict[str, list[dict]]:
    if len(groups) == 1:
        (b, items), = groups.items()
        return {b: run(b, items)}
    with ThreadPoolExecutor(max_workers=len(groups)) as ex:
        futs = {b: ex.submit(run, b, items) for b, items in groups.items()}
        return {b: f.result() for b, f in futs.items()}


def evaluate(split: str, task_ids: list[str], root, client, run_tag: str, out_jsonl: Path, composer=None,
             memory=None, workers: int = 3, label: dict | None = None, harness_factory=None) -> list[dict]:
    """`common.evaluate` on mixed tasks."""
    from baselines import common as C
    lab = {**(label or {}), "split": split}

    def run(b, ids):
        ss = _sub_split(b, split)
        _wait(b)
        if local(b):
            return C.evaluate(b, ss, ids, root, client, run_tag, out_jsonl, composer=composer, memory=memory,
                              workers=workers, label=lab, harness_factory=harness_factory)
        if memory is not None or harness_factory is not None:
            raise RuntimeError(f"mixed: a memory or harness factory cannot be sent to a {b} child process")
        return call(b, "evaluate", {"bench": b, "split": ss, "task_ids": ids, "root": str(root), "run_tag": run_tag,
                                    "out_jsonl": str(out_jsonl), "workers": workers, "label": lab},
                    client, composer=_composer_spec(composer))
    got = _run_groups(_groups(task_ids, lambda t: t), run)
    by = {r["task_id"]: r for recs in got.values() for r in recs}
    return [by[t] for t in task_ids if t in by]


def run_diff(split: str, srcs: list[dict], root, src_root, client, tag: str, out: Path | None, cache: Path,
             k: int = 0, workers: int = 4, label: dict | None = None, dry: bool = False,
             lookahead: int = 0) -> list[dict]:
    """`b4_diff.run_diff` on saved runs of mixed tasks."""
    from baselines import b4_diff as D
    lab = {**(label or {}), "split": split}

    def run(b, ss_srcs):
        ss = _sub_split(b, split)
        if not dry:
            _wait(b)
        if local(b):
            return D.run_diff(b, ss, ss_srcs, root, src_root, client, tag, out, cache, k=k, workers=workers,
                              label=lab, dry=dry, lookahead=lookahead)
        return call(b, "run_diff", {"bench": b, "split": ss, "srcs": ss_srcs, "root": str(root),
                                    "src_root": str(src_root), "tag": tag, "out": str(out) if out else None,
                                    "cache": str(cache), "k": k, "workers": workers, "label": lab, "dry": dry,
                                    "lookahead": lookahead}, client)
    got = _run_groups(_groups(srcs, lambda s: s["task_id"]), run)
    by = {}
    for b, recs in got.items():
        for s, r in zip(_groups(srcs, lambda s: s["task_id"])[b], recs):
            by[s["trajectory_path"]] = r
    return [by[s["trajectory_path"]] for s in srcs]


# ---------------------------------------------------------------- child
def main(path: str) -> None:
    req = json.loads(Path(path).read_text(encoding="utf-8"))
    import benchmarks.common as bc
    from baselines import common as C
    from baselines import episode_proc as P
    bc.TRAJ_DIR = Path(req["traj_dir"])
    C.OUT = Path(req["out_dir"])
    C.RUNS = C.OUT / "runs"
    client = P._client(req)
    kw = req["kwargs"]
    if req["fn"] == "evaluate":
        composer = None
        if (req.get("composer") or {}).get("kind") == "b2":
            from baselines.b2_modular import llm_composer_factory
            composer = llm_composer_factory(client, req["composer"].get("bench", "mixed"), [])
        recs = C.evaluate(kw["bench"], kw["split"], kw["task_ids"], kw["root"], client, kw["run_tag"],
                          Path(kw["out_jsonl"]), composer=composer, workers=kw["workers"], label=kw["label"])
    elif req["fn"] == "run_diff":
        from baselines import b4_diff as D
        recs = D.run_diff(kw["bench"], kw["split"], kw["srcs"], kw["root"], kw["src_root"], client, kw["tag"],
                          Path(kw["out"]) if kw["out"] else None, Path(kw["cache"]), k=kw["k"], workers=kw["workers"],
                          label=kw["label"], dry=kw["dry"], lookahead=kw["lookahead"])
    else:
        raise SystemExit(f"unknown fn {req['fn']}")
    Path(req["result"]).write_text(json.dumps(recs, default=str), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
