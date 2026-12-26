"""The control "written without data" of I-101. No API calls, no benchmark packages."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

from baselines import b4_seeker as S
from baselines import b4_tool as T

SRC = Path(__file__).resolve().parents[1].joinpath("scripts/i101_run.py").read_text()


def part(*names):
    """these functions alone: the script itself needs the benchmark's packages"""
    ns = {"re": re, "json": json, "X": SimpleNamespace(SENT_BACK=3)}
    exec(SRC[SRC.index("GOAL = "):SRC.index("def refusal")], ns)
    return [ns[n] for n in names]


def test_the_blind_prompt_holds_nothing_of_the_laboratory():
    prompt, = part("blind_prompt")
    ctx = {"tools": "search(query)", "n_docs": 9, "n_chars": 9, "max_literal": 1500, "imports": "re", "n_fit": 35, "start": "", "max_steps": 25,
           "base_line": "SECRET LINE", "brief": "SECRET BRIEF", "last_step": ""}
    seen = S.PROMPT.format(**ctx, trials=7, codes=9, pushed="", **S.fields())
    t = prompt(seen)
    assert "SECRET" not in t and "run_trial" not in t and "examples" not in t and "training questions" not in t
    assert "chat_many(batch" in t and "corpus.index(items)" in t and "## Rules" in t and t.count("The original `search` is this module") == 1
    assert T.READ and t.endswith("```python block.")


def test_a_refusal_is_sent_back_and_the_last_one_counts():
    draft, = part("draft")
    asked = []

    class W:
        def chat(self, msgs, **k):
            asked.append([m["content"] for m in msgs])
            return SimpleNamespace(content=f"text\n```python\nv{len(asked)}\n```")
    assert draft(W(), "P", lambda c: "" if c == "v2\n" else "too slow") == ("v2\n", "")
    assert len(asked) == 2 and "too slow" in asked[1][-1]
    asked.clear()
    assert draft(W(), "P", lambda c: "no") == ("v4\n", "no") and len(asked) == 4
