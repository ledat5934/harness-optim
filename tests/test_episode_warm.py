"""episode_proc: an episode forked from the warm process ends like a child process of its own (stand-in for AppWorld's modules)."""
import json
import os
import subprocess
import sys

import pytest

from baselines import episode_proc as P


@pytest.fixture
def warm(tmp_path, monkeypatch):
    app = tmp_path / "appworld"
    (app / "apps").mkdir(parents=True)
    (app / "common").mkdir()
    (app / "__init__.py").write_text("")
    (app / "apps" / "__init__.py").write_text("def get_all_apps():\n    return ['a']\n")
    (app / "common" / "__init__.py").write_text("")
    (app / "common" / "utils.py").write_text("def import_apis_module(a):\n    import json\n")
    (tmp_path / "stand_in.py").write_text(
        "import json, os, sys, time\nfrom pathlib import Path\nimport baselines.episode_proc as P\n"
        "def main(path):\n    r = json.loads(Path(path).read_text())\n    time.sleep(r.get('sleep', 0))\n"
        "    if r.get('bad'):\n        raise ValueError('broken')\n    Path(r['result']).write_text(json.dumps({'env': os.environ.get('MARK'), 'pid': os.getpid()}))\n"
        "P.main = main\nP.warm()\n")
    real = subprocess.Popen
    monkeypatch.setattr(P.subprocess, "Popen", lambda cmd, **k: real([sys.executable, str(tmp_path / "stand_in.py")], **k))
    w = P.Warm({**os.environ, "PYTHONPATH": f"{tmp_path}{os.pathsep}{P.ROOT}"})
    yield w, tmp_path
    w.p.stdin.close()
    w.p.wait(10)


def start(w, d, name, mark, **req):
    (d / f"{name}.req").write_text(json.dumps({"result": str(d / f"{name}.res"), **req}))
    return w.start(str(d / f"{name}.req"), {**os.environ, "MARK": mark}, str(d / f"{name}.err"))


def test_each_episode_is_a_process_with_its_own_environment(warm):
    w, d = warm
    jobs = [start(w, d, f"r{i}", f"m{i}") for i in range(3)]
    assert [j.wait(20) for j in jobs] == [0, 0, 0]
    got = [json.loads((d / f"r{i}.res").read_text()) for i in range(3)]
    assert [g["env"] for g in got] == ["m0", "m1", "m2"] and len({g["pid"] for g in got}) == 3


def test_a_failing_and_a_killed_episode_leave_no_result(warm):
    w, d = warm
    bad, slow = start(w, d, "bad", "", bad=True), start(w, d, "slow", "", sleep=60)
    assert bad.wait(20) == 1 and "ValueError: broken" in (d / "bad.err").read_text() and not (d / "bad.res").exists()
    with pytest.raises(subprocess.TimeoutExpired):
        slow.wait(0.5)
    slow.kill()
    assert slow.wait(20) == -9
    assert start(w, d, "next", "n").wait(20) == 0  # the warm process goes on


def test_when_the_warm_process_dies_its_episodes_are_over(warm):
    w, d = warm
    job = start(w, d, "slow", "", sleep=60)
    while job.pid is None:
        pass
    w.p.kill()
    assert job.wait(20) == -1
