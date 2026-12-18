"""TB2 image handling: registry rate limits are waited out, and eviction frees space one image at a time."""
import subprocess

from benchmarks.terminal_bench2 import adapter as A


def _cp(rc, err=""):
    return subprocess.CompletedProcess([], rc, "", err)


def _reset(monkeypatch):
    monkeypatch.setattr(A, "_pulled", set())
    monkeypatch.setattr(A, "_last_used", {})
    monkeypatch.setattr(A.time, "sleep", lambda s: None)


def test_rate_limit_is_waited_out(monkeypatch):
    _reset(monkeypatch)
    calls = []

    def docker(*args, timeout=None, input=None):
        calls.append(args[0])
        if args[0] == "image":
            return _cp(1)
        n = calls.count("pull")
        return _cp(0) if n >= 5 else _cp(1, "unexpected status from HEAD request: 429 Too Many Requests")

    monkeypatch.setattr(A, "_docker", docker)
    monkeypatch.setattr(A, "_free_gb", lambda path="/var/lib/docker": 100.0)
    A._ensure_image("img-a")
    assert calls.count("pull") == 5 and "img-a" in A._pulled


def test_other_pull_errors_fail_after_three(monkeypatch):
    _reset(monkeypatch)
    monkeypatch.setattr(A, "_docker", lambda *a, timeout=None, input=None: _cp(1, "manifest unknown"))
    monkeypatch.setattr(A, "_free_gb", lambda path="/var/lib/docker": 100.0)
    try:
        A._ensure_image("img-b")
        raise AssertionError("expected RuntimeError")
    except RuntimeError as e:
        assert "manifest unknown" in str(e)


def test_rate_limit_gives_up_after_deadline(monkeypatch):
    _reset(monkeypatch)
    monkeypatch.setattr(A, "PULL_RATE_WAIT_S", -1.0)
    monkeypatch.setattr(A, "_docker", lambda *a, timeout=None, input=None: _cp(1, "toomanyrequests"))
    monkeypatch.setattr(A, "_free_gb", lambda path="/var/lib/docker": 100.0)
    try:
        A._ensure_image("img-c")
        raise AssertionError("expected RuntimeError")
    except RuntimeError as e:
        assert "toomanyrequests" in str(e)


def test_eviction_is_lru_and_stops_when_enough_space(monkeypatch):
    _reset(monkeypatch)
    free = {"gb": 1.0}
    removed = []
    monkeypatch.setattr(A, "_pulled", {"old", "mid", "new"})
    monkeypatch.setattr(A, "_last_used", {"old": 1.0, "mid": 2.0, "new": 3.0})
    monkeypatch.setattr(A, "_nontest_images", lambda: set())

    def docker(*args, timeout=None, input=None):
        if args[0] == "rmi":
            removed.append(args[1])
            free["gb"] += 4.0
        return _cp(0)

    monkeypatch.setattr(A, "_docker", docker)
    monkeypatch.setattr(A, "_free_gb", lambda path="/var/lib/docker": free["gb"])
    A._evict_for_space("keep")
    assert removed == ["old", "mid"]  # 1 -> 5 -> 9 GB >= MIN_FREE_GB (5) + 2
