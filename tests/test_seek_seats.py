"""The memory limit on copies of search programs only makes runs wait."""
import threading
import time

from baselines import b4_seeker as S


def test_without_a_setting_nothing_waits(monkeypatch):
    monkeypatch.delenv("SEEK_SEATS", raising=False)
    s = S.Seats(free=lambda: 0)
    for _ in range(50):
        s.take()
    assert s.used == 50


def test_seats_and_memory(monkeypatch):
    monkeypatch.setenv("SEEK_SEATS", "2")
    monkeypatch.setenv("SEEK_MIN_MB", "1000")
    mem = [5000]
    s = S.Seats(free=lambda: mem[0])
    s.take(); s.take()
    assert not s.may()                       # both seats are taken
    s.give()
    assert s.may()
    mem[0] = 500
    assert not s.may()                       # memory is short
    s.give()
    assert s.may()                           # but one run may always go on
    s.take()
    mem[0] = 1500
    assert not s.may()                       # the last copy may still be growing
    s.last -= 10
    assert s.may()


def test_a_waiting_run_goes_on_when_another_ends(monkeypatch):
    monkeypatch.setenv("SEEK_SEATS", "1")
    s, got = S.Seats(free=lambda: 9e9), []
    s.take()
    t = threading.Thread(target=lambda: (s.take(), got.append(1)))
    t.start()
    time.sleep(0.2)
    assert not got
    s.give()
    t.join(5)
    assert got and s.used == 1


def test_a_run_gives_its_seat_back_once(monkeypatch):
    s = S.Seats()
    monkeypatch.setattr(S, "SEATS", s)

    class Line:
        put = close = lambda self, *a: None

    class P:
        corpus = type("C", (), {"text": staticmethod(lambda d: "t")})
        run = lambda self: Line()

    task = type("T", (), {"benchmark": "b", "instruction": "q"})
    env = S.SeekEnv(None, "", task, type("L", (), {"chat": None}), None, proc=lambda: P())
    monkeypatch.setattr(S, "serve", lambda *a: {"hits": [], "s": 0})
    env.ask("a"); env.ask("b")
    assert s.used == 1
    env.close(); env.close()
    assert s.used == 0
