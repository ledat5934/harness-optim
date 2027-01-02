"""baselines/episode_proc.supervise: a child's time limit counts work, not time spent waiting for the quota."""
from __future__ import annotations

import os

from baselines import episode_proc as P


class Child:
    def __init__(self, ends_at: float | None, clock):
        self.ends_at, self.clock, self.killed, self.returncode = ends_at, clock, False, None

    def poll(self):
        if self.killed or (self.ends_at is not None and self.clock() >= self.ends_at):
            self.returncode = -9 if self.killed else 0
            return self.returncode
        return None

    def kill(self):
        self.killed = True

    def wait(self):
        return self.poll()


def _run(tmp_path, waits: list[tuple[float, float]], ends_at: float | None, limit: float):
    """waits: (start, end) intervals of fake time during which the child touches its mark every 60 s."""
    t = [0.0]
    clock = lambda: t[0]  # noqa: E731
    mark = tmp_path / "quota_wait"

    def sleep(dt):
        t[0] += dt
        for a, b in waits:
            if a <= t[0] <= b:
                mark.touch()
                os.utime(mark, (t[0] - (t[0] - a) % 60,) * 2)  # last touch: the latest 60 s tick of the wait
    child = Child(ends_at, clock)
    return P.supervise(child, mark, limit, poll=15, grace=180, clock=clock, sleep=sleep), child, t[0]


def test_a_child_that_only_works_is_killed_at_the_limit(tmp_path):
    killed, child, at = _run(tmp_path, [], None, limit=600)
    assert killed and child.killed and 600 < at <= 615


def test_time_waiting_for_the_quota_is_not_counted(tmp_path):
    # 3 hours of quota wait inside a run that works 500 s in all: it finishes, it is not killed
    killed, child, at = _run(tmp_path, [(200, 200 + 3 * 3600)], 3 * 3600 + 600, limit=600)
    assert not killed and not child.killed and at >= 3 * 3600 + 600


def test_a_child_hung_after_a_quota_wait_is_still_killed(tmp_path):
    killed, child, at = _run(tmp_path, [(100, 1000)], None, limit=600)
    assert killed and at > 1000 + 600 - 200


def test_the_llm_client_marks_its_quota_waits(tmp_path, monkeypatch):
    import llm
    mark = tmp_path / "m"
    monkeypatch.delenv("LLM_WAIT_MARK", raising=False)
    llm._mark_wait()  # no mark asked for: nothing happens
    assert not mark.exists()
    monkeypatch.setenv("LLM_WAIT_MARK", str(mark))
    llm._mark_wait()
    assert mark.exists()
