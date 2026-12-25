"""I-77: the last part of a run, written by an agent and measured on stored runs (baselines/b4_answer.py)."""
import json
import types
from pathlib import Path


import pytest

from baselines import b4_answer as A
from baselines import b4_bigmove as G
from baselines import common as C
from benchmarks.common import StepResult, TaskSpec

SRC = '''def answer(question, results, draft, chat, chat_many):
    got = chat_many([r["text"] for r in results])
    return chat(question + draft + "".join(g.content for g in got)).content
'''
IMPORTS = {"re", "json"}


def _chat(messages, **k):
    return types.SimpleNamespace(content=messages[0]["content"].upper(), prompt_tokens=2, completion_tokens=1)


def test_apply_and_its_limits():
    res = [{"tool": "search", "args": {}, "text": "ab"}, {"tool": "search", "args": {}, "text": "c"}]
    assert A.apply(SRC, "q", res, "d", _chat) == ("QDABC", {"calls": 3, "tokens": 9})
    text, n = A.apply("def answer(q, r, d, chat, many):\n    while True:\n        chat('x')\n", "q", res, "d", _chat)
    assert text == "d" and n["calls"] == A.CALLS and "CallCap" in n["error"]
    assert A.apply("def answer(q, r, d, chat, many):\n    r[0]['text'] = ''\n    return ''\n", "q", res, "d", _chat) == (
        "d", {"calls": 0, "tokens": 0, "error": "returned nothing"})
    assert res[0]["text"] == "ab"  # the part cannot change the stored run

    class LLMError(Exception):
        pass

    def refused(*a, **k):
        raise LLMError("the gateway")
    hides = "def answer(q, r, d, chat, many):\n    try:\n        return chat('x').content\n    except Exception:\n        return d\n"
    for src in (SRC, hides):
        with pytest.raises(LLMError):  # not a result of the part: the run is made again
            A.apply(src, "q", res, "d", refused)


def test_check():
    assert A.check(SRC, IMPORTS) == ""
    assert "define" in A.check("x = 1", IMPORTS) and "not allowed" in A.check("import os\n" + SRC, IMPORTS)
    assert A.check(SRC, IMPORTS, lambda s: "leak") == "leak"


def _stored(tmp_path, name, answer, ok, obs):
    ev = [{"type": "task", "instruction": "Q"}, {"type": "step", "tool": "search", "args": {"query": "x"}, "observation": obs}]
    ev += [{"type": "step", "tool": "finish", "args": {"answer": answer}, "observation": "r"}] if answer else []
    f = tmp_path / name
    f.write_text(json.dumps({"events": ev}))
    return {"task_id": "t", "trajectory_path": str(f), "success": ok}


def test_cases_kinds_and_estimate(tmp_path):
    cs = [A.case(_stored(tmp_path, str(i), a, ok, o), "finish") for i, (a, ok, o) in enumerate(
        [("w", False, "it is Blue Whale."), ("blue whale", True, "Blue Whale"), ("w", False, "no"), ("", False, "no")])]
    assert cs[3] is None and cs[0]["results"] == [{"tool": "search", "args": {"query": "x"}, "text": "it is Blue Whale."}]
    assert [A.kind(c, "blue whale") for c in cs[:3]] == ["lost", "kept", "dark"] and [c["at"] for c in cs[:3]] == [1, 1, 0]
    rows = [{"kind": k, "ok": ok, "calls": 1, "tokens": 5} for k, ok in (("lost", 1), ("lost", 0), ("kept", 1), ("dark", 0))]
    e = A.estimate(rows, {"lost": .2, "kept": .3, "dark": .5})
    assert e["solved"] == .4 and e["before"] == .3 and e["n"] == {"lost": 2, "kept": 1, "dark": 1} and "40.0% solved" in A.line(e)


def test_the_part_in_a_harness_does_what_it_did_on_the_stored_run(tmp_path):
    root = A.root_of(SRC, tmp_path / "r", C.H0_ROOT)
    assert C.tree_hash(root) != C.tree_hash(C.H0_ROOT)

    class Env:
        def step(self, tool, args):
            self.last = (tool, args)
            return StepResult("ab", done=tool == "finish")

    class H:
        last = types.SimpleNamespace(meta={})
        def run(self, task, env, llm, rec):
            env.step("search", {"query": "x"})
            llm.chat([{"role": "user", "content": "agent"}])
            return env.step("finish", {"answer": "d"})
    env, h = Env(), H()
    g = G.Guarded(root, (3, 1))
    g.h = types.SimpleNamespace(root=root, run=h.run, last=H.last)
    task = TaskSpec(task_id="t", benchmark="b", instruction="q", initial_observation="", tools=[], guidance="", finish_tool="finish", max_steps=3)
    notes = []
    rec = types.SimpleNamespace(note=lambda kind, **k: notes.append((kind, k)), llm=lambda r, **k: notes.append(("llm", k)), steps=1)
    assert g.run(task, env, types.SimpleNamespace(chat=_chat), rec).done
    assert [k["answer"] for kind, k in notes if kind == "answer_stage"] == ["QDAB"]
    offline = A.apply(SRC, "q", [{"tool": "search", "args": {"query": "x"}, "text": "ab"}], "d", _chat)[0]
    assert env.last == ("finish", {"answer": offline}) and offline == "QDAB"
    lim = g.last.meta["limits"]
    assert (lim["actions"], lim["calls"], lim["answer_calls"], lim["answer_changed"]) == (1, 1, 2, 1)  # its calls do not use the loop's budget


def test_session(tmp_path):
    call = lambda n, **a: {"id": n, "function": {"name": n, "arguments": json.dumps(a)}}
    replies = [[call("show_case", trial=0, kind="lost_failed")], [call("run_trial", name="a", idea="b", code=SRC)],
               [call("show_case", trial=1, kind="lost_fixed"), call("show_case", trial=1, kind="kept_broken")], None]
    n = [0]

    def chat(msgs, **k):
        n[0] += 1
        return types.SimpleNamespace(content="ok", tool_calls=replies[n[0] - 1])
    cases = {"p": {"kind": "lost", "ok": False, "question": "Q?", "results": [{"tool": "s", "args": {}, "text": "T" * 9000}], "draft": "D", "at": 1}}
    row = {"key": "p", "kind": "lost", "ok": True, "text": "new", "log": [["ask", "reply"]], "calls": 1, "tokens": 1}
    ctx = dict.fromkeys("tools finish losses read max_literal imports n_fit extra".split(), "")
    s = A.estimate([row], {"lost": .2, "kept": .3, "dark": .5})
    run = lambda: A.session(types.SimpleNamespace(chat=chat), "b", ctx, 1, lambda c, i: ([row], s), cases, lambda c: "", tmp_path / "l")
    assert len(run()) == 1 and n[0] == 4 and len(run()) == 1 and n[0] == 4
    text = [m["content"] for m in json.loads((tmp_path / "l").read_text())["msgs"] if m["role"] == "tool"]
    assert "[submitted]" not in text[0] and "is in result 1" in text[0] and "[reply 1] reply" in text[2] and text[3] == "no such case"


@pytest.mark.parametrize("word", ["re-read", "reread", "candidate", "verif", "vote", "majority", "condition", "compare each", "best guess", "unknown", "hedg"])
def test_prompt_names_no_mechanism(word):
    assert word not in A.PROMPT.lower()


def test_a_file_overwritten_by_a_later_run_is_refused(tmp_path):
    r = _stored(tmp_path, "0", "x", True, "y")
    f = Path(r["trajectory_path"])
    f.write_text(json.dumps({**json.loads(f.read_text()), "tokens": 7, "success": True}))
    assert A.case({**r, "tokens": 7}, "finish")["ok"]
    for other in ({"tokens": 8}, {"tokens": 7, "success": False}):
        with pytest.raises(ValueError):
            A.case({**r, **other}, "finish")


def test_the_plain_control_reads_everything_once():
    seen = []

    def chat(messages, **k):
        seen.append(messages[0]["content"])
        return types.SimpleNamespace(content="Exact Answer: x", prompt_tokens=1, completion_tokens=1)
    src = (Path(__file__).resolve().parents[1] / "scripts" / "i77_plain.py").read_text()
    out = A.apply(src, "why?", [{"tool": "search", "args": {"query": "a"}, "text": "one"}, {"tool": "search", "args": {}, "text": "two"}], "d", chat)
    assert out == ("Exact Answer: x", {"calls": 1, "tokens": 2})
    assert "Question: why?\n\nBelow" in seen[0] and '### Result 1\n{"query": "a"}\none\n\n### Result 2' in seen[0]
