"""I-109: a program with one kind of event off behaves like the whole program at the others."""
import importlib.util
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / "scripts" / "i109_run.py").read_text(encoding="utf-8")


def _without():
    ns: dict = {}
    exec(re.search(r"^def without\(.*?^'''\n", SRC, re.S | re.M).group(0), ns)
    return ns["without"]


def test_one_event_is_off():
    src = "def beside(event, task, steps, act, chat, chat_many, tools, left, memo):\n    memo[event] = 1\n    return event\n"
    for off in ("start", "result", "end"):
        ns: dict = {}
        exec(_without()(src, off), ns)
        memo: dict = {}
        said = [ns["beside"](e, "", [], None, None, None, [], 1, memo) for e in ("start", "result", "end")]
        assert said == [None if e == off else e for e in ("start", "result", "end")]
        assert off not in memo and len(memo) == 2
