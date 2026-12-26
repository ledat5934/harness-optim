"""Bounded command output in the TB2 adapter (_run_capped / _Capped)."""
import subprocess
import sys

import pytest

from benchmarks.terminal_bench2 import adapter as A


def _py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_same_as_subprocess_run_when_small():
    code = "import sys; print('a\\r\\nb\\rc'); sys.stderr.write('err\\xe9\\n'); sys.stdout.buffer.write(b'\\xff'); sys.exit(3)"
    want = subprocess.run(_py(code), capture_output=True, text=True, errors="replace", timeout=30)
    got = A._run_capped(_py(code), timeout=30, keep=1 << 16)
    assert (got.returncode, got.stdout, got.stderr) == (want.returncode, want.stdout, want.stderr)


def test_large_output_keeps_both_ends():
    keep = 1000
    code = "import sys; sys.stdout.write('H' * 1500 + 'M' * 100000 + 'T' * 1500)"
    got = A._run_capped(_py(code), timeout=30, keep=keep)
    assert got.returncode == 0
    head, _, rest = got.stdout.partition("\n[... ")
    assert head == "H" * keep
    assert rest.endswith("T" * keep)
    dropped = int(rest.split(" bytes")[0])
    assert dropped == 103000 - 2 * keep
    assert len(got.stdout) < 3 * keep


def test_output_at_limit_is_whole():
    keep = 1000
    code = f"import sys; sys.stdout.write('x' * {2 * keep})"
    assert A._run_capped(_py(code), timeout=30, keep=keep).stdout == "x" * (2 * keep)


def test_timeout_raises_like_subprocess_run():
    with pytest.raises(subprocess.TimeoutExpired):
        A._run_capped(_py("import time; print('x', flush=True); time.sleep(30)"), timeout=1, keep=1000)


def test_capped_feed_in_pieces():
    c = A._Capped(4)
    for b in (b"ab", b"cdefgh", b"ijkl", b"mnop"):
        c.feed(b)
    assert c.n == 16
    t = c.text()
    assert t.startswith("abcd\n[... 8 bytes") and t.endswith("mnop")


def test_cap_trajectories_rewrites_only_giant_strings(tmp_path):
    import json as _j
    from scripts import cap_trajectories as CT
    keep = 50
    big = "A" * 60 + 'q"\\é\n' * 40 + "Z" * 60
    d = {"task_id": "t", "events": [{"type": "step", "observation": big}, {"type": "step", "observation": "small"}]}
    p = tmp_path / "x.json"
    p.write_text(_j.dumps(d, indent=1))
    assert CT.cap_file(str(p), keep) == 1
    got = _j.loads(p.read_text())
    assert (tmp_path / "x.json.full").exists() and _j.loads((tmp_path / "x.json.full").read_text()) == d
    o = got["events"][0]["observation"]
    assert o.startswith(big[:keep]) and o.endswith(big[-keep:]) and "dropped by the environment" in o
    assert got["events"][1] == d["events"][1] and got["task_id"] == "t"
    assert CT.cap_file(str(p), keep) == 0


def test_cap_trajectories_mid_size_string(tmp_path):
    import json as _j
    from scripts import cap_trajectories as CT
    keep = 50
    big = "".join(chr(65 + i % 26) for i in range(130))  # over 2*keep but under 6*keep raw bytes
    p = tmp_path / "y.json"
    p.write_text(_j.dumps({"events": [{"observation": big}]}, indent=1))
    assert CT.cap_file(str(p), keep) == 1
    o = _j.loads(p.read_text())["events"][0]["observation"]
    assert o.startswith(big[:keep]) and o.endswith(big[-keep:]) and "dropped" in o


def test_cap_trajectories_escape_dense(tmp_path):
    import json as _j
    from scripts import cap_trajectories as CT
    keep = 50
    for big in ("�" * 700, "\\" * 701, "\\�\n" * 333 + "x"):
        p = tmp_path / "z.json"
        for f in (p, tmp_path / "z.json.full"):
            f.unlink(missing_ok=True)
        p.write_text(_j.dumps({"events": [{"observation": big}]}, indent=1))
        assert CT.cap_file(str(p), keep) == 1
        o = _j.loads(p.read_text())["events"][0]["observation"]
        assert o.startswith(big[:keep]) and o.endswith(big[-keep:]) and "dropped" in o
