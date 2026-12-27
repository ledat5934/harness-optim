"""The search of I-105 with a stand-in place and a stand-in model: what it measures, keeps, tells and resumes."""
import json
import random
import re
import types

import pytest

from baselines import b4_evolve as V

START = "def f(x):\n    a = x + 1\n    b = a * 2\n    return b  # 40 0\n"


class Place:
    """A program's quality and level stand in its comment: `# quality level`."""
    bench, text, size, PAPER_CALLS, open_levels = "b", "PLACE", 20, 3, [1, 2]
    whole, fixed, trial = "the complete module", "", "a few stored inputs"

    def __init__(self):
        self.store, self.calls = {}, []

    def rows(self, i):
        return list(self.store.get(i, []))

    def rolls(self, i):
        return len(self.rows(i)) // self.size

    def measure(self, i, code, tasks=None, more=0):
        q, lv = map(int, re.search(r"# (\d+) (\d+)", code).groups())
        have = {(r["task"], r["k"]) for r in self.rows(i)}
        k0 = next(k for k in range(9) if any((t, k) not in have for t in range(self.size)))
        todo = [(t, 0) for t in tasks] if tasks else [(t, k) for k in range(k0, k0 + more) for t in range(self.size)]
        self.calls.append((i, len(todo)))
        rng = random.Random(f"{i}{k0}")
        self.store.setdefault(i, []).extend({"task": t, "k": k, "ok": rng.random() < q / 100, "lv": lv} for t, k in todo if (t, k) not in have)
        return self.rows(i)

    level = staticmethod(lambda rows: rows[0]["lv"])
    use = staticmethod(lambda rows: "use")
    line = staticmethod(lambda rows: f"{len(rows)} runs")
    want = staticmethod(lambda level: f"WANT {level}")
    misses = staticmethod(lambda level, use: "" if use == level else f"MISSED {level}")
    shown = staticmethod(lambda code, full=True: code)
    wrong = staticmethod(lambda rows, rng, n: "WRONG")
    lint_text = staticmethod(lambda t: "names a thing" if "secret" in t else "")
    check = staticmethod(lambda code: "" if "def f" in code else "no f")
    inputs = staticmethod(lambda rng: [1])
    halves = staticmethod(lambda i: (range(10), range(10, 20)))

    def dry(self, code, inputs):
        return "DRY", "boom" in code, int(re.search(r"# \d+ (\d+)", code)[1])


class Model:
    """Answers by role; every tenth changed program is better than its parent."""

    def __init__(self):
        self.n, self.asked = 0, []

    def chat(self, msgs, tag="", **k):
        self.n += 1
        self.asked.append((tag, msgs[-1]["content"], k))
        role = tag.split(":")[-1]
        if role == "ideas":
            lv = re.search(r"WANT (\d)", msgs[0]["content"])[1]
            t = json.dumps([{"name": f"idea {self.n} {j} {lv}", "fault": "x", "program": "y"} for j in range(4)])
        elif msgs[-1]["content"].startswith("The pipeline ran"):
            t = "OK"
        else:
            m = msgs[0]["content"]
            q = int(re.search(r"# (\d+)", m)[1]) + (10 if self.n % 10 == 0 else -5)
            lv = (re.search(r"WANT (\d)", m) or re.search(r"# \d+ (\d)", m))[1]
            t = f"FAULT: it fails\nCHANGE: it works {self.n}\n```python\n" + START.replace("# 40 0", f"# {q} {lv}") + f"# v{self.n}\n```"
        return types.SimpleNamespace(content=t, tool_calls=None)


def search(tmp_path, seeds=8, steps=30, model=None, place=None):
    place = place or Place()
    a = V.Archive(place, tmp_path / "a.json")
    if "p0" not in a.programs:
        a.add({"id": "p0", "parent": None, "from": "adopted", "name": "start", "idea": "", "want": 0, "code": START})
        a.runs("p0", place.measure("p0", START, more=4))
    out = []
    return V.Search(model or Model(), place, a, seeds, steps, 1, None, out.append), a, place, out


def test_the_whole_search_runs_keeps_every_level_and_resumes(tmp_path):
    s, a, place, out = search(tmp_path)
    s.run(3)
    assert len(a.steps) == 30 and len(out) == 30
    assert set(a.elites()) == {0, 1, 2} or set(a.elites()) == {1, 2, 0}
    assert all(p["parent"] in a.programs for i, p in a.programs.items() if i != "p0")
    n = s.client.n
    s2, b, _, _ = search(tmp_path, model=Model(), place=place)
    s2.run(3)
    assert s2.client.n == 0 and b.programs == a.programs and n > 0


def test_ideas_are_asked_for_each_open_level_in_turn(tmp_path):
    s, a, _, _ = search(tmp_path, seeds=16)
    got = [s.idea(i)["level"] for i in range(16)]
    assert got == [1] * 4 + [2] * 4 + [1] * 4 + [2] * 4


def test_a_program_that_is_far_below_its_level_gets_half_the_tasks_only(tmp_path):
    s, a, place, _ = search(tmp_path)
    a.add({"id": "p1", "parent": "p0", "from": "runs", "name": "bad", "idea": "", "want": 1, "code": START.replace("40 0", "0 1")})
    s.race("p1")
    assert len(a.rows["p1"]) == 10
    a.add({"id": "p2", "parent": "p0", "from": "runs", "name": "good", "idea": "", "want": 1, "code": START.replace("40 0", "100 1")})
    s.race("p2")
    assert len(a.rows["p2"]) == 60


def test_few_runs_are_pulled_to_the_parent(tmp_path):
    s, a, place, _ = search(tmp_path)
    a.add({"id": "p1", "parent": "p0", "from": "runs", "name": "x", "idea": "", "want": 1, "code": START.replace("40 0", "100 1")})
    a.runs("p1", place.measure("p1", a.programs["p1"]["code"], tasks=range(10)))
    assert a.raw("p0") < a.est("p1") < a.raw("p1")
    one = a.est("p1")
    a.runs("p1", place.measure("p1", a.programs["p1"]["code"], more=3))
    assert a.est("p1") > one


def test_a_change_must_keep_most_of_its_parent():
    old = "".join(f"    x{i} = g(x{i - 1}, {i})\n" for i in range(1, 30))
    assert V.kept(old, old + "    y = 1\n") == 1
    assert V.kept(old, "def other(z):\n    return z\n") < .1
    assert .7 < V.kept(old, old[:int(len(old) * .8)]) < .9


def test_a_program_that_breaks_its_parent_or_the_rules_is_sent_back(tmp_path):
    s, a, place, _ = search(tmp_path)
    said = []

    class Bad:
        turns = iter(["no code", "```python\nx = 1\n```", "```python\ndef f(): return 7 # 1 0\n```", *["```python\n" + START + "# boom\n```"] * V.ROUNDS])

        def chat(self, msgs, **k):
            said.append(msgs[-1]["content"])
            return types.SimpleNamespace(content=next(self.turns), tool_calls=None)
    s.client = Bad()
    msgs = [{"role": "user", "content": "go"}]
    assert s.write(msgs, random.Random(1), "changer", old=START) is None
    assert "complete module" in said[1] and "no f" in said[2] and said[3] == "go" and "did not work" in said[4]   # after a rewrite it is asked anew
    assert len(said) == 3 + V.ROUNDS   # answers that never ran do not use up a trial


def test_the_level_that_was_missed_is_told(tmp_path):
    s, *_ = search(tmp_path)
    msgs = [{"role": "user", "content": "WANT 2 # 40 0"}]

    class One:
        turns = iter(["```python\n" + START.replace("40 0", "40 1") + "```", "OK"])

        def chat(self, msgs, **k):
            return types.SimpleNamespace(content=next(self.turns), tool_calls=None)
    s.client = One()
    got = s.write(msgs, random.Random(1), "coder", level=2)
    assert "MISSED 2" in msgs[2]["content"] and "40 1" in got[0]


def test_ideas_must_be_general_and_complete(tmp_path):
    with pytest.raises(ValueError):
        V.objects('[{"name": "a", "fault": "b"}]', 1)
    s, *_ = search(tmp_path)

    class M:
        turns = iter(["nothing", json.dumps([{"name": "secret", "fault": "x", "program": "y"}] * 4), json.dumps([{"name": "a", "fault": "x", "program": "y"}] * 4)])

        def chat(self, msgs, **k):
            return types.SimpleNamespace(content=next(self.turns), tool_calls=None)
    s.client = M()
    assert [x["name"] for x in s.ask(0)] == ["a"] * 4


def test_an_interrupted_program_is_measured_not_written_again(tmp_path):
    s, a, place, _ = search(tmp_path, seeds=1, steps=1)
    a.add({"id": "p1", "parent": "p0", "from": "runs", "name": "x", "idea": "", "want": 1, "code": START.replace("40 0", "50 1")})
    s.step(0)
    assert s.client.n == 0 and a.rows["p1"] and "0" in a.steps


def test_new_programs_go_on_between_the_changes_when_asked(tmp_path):
    s, _, _, _ = search(tmp_path, seeds=8)
    assert s.seed_no(7) == 7 and s.seed_no(8) is None and s.seed_no(29) is None
    s.later = 4
    assert [s.seed_no(i) for i in range(7, 17)] == [7, 8, None, None, None, 9, None, None, None, 10]


def test_tasks_left_out_because_they_tell_nothing_count_as_no_difference(tmp_path):
    s, a, place, _ = search(tmp_path)
    a.rows = {"p0": [{"task": t, "k": 0, "ok": t < 5, "lv": 0} for t in range(20)], "p1": [{"task": t, "k": 0, "ok": True, "lv": 1} for t in range(4, 8)]}
    a.programs["p1"] = {"id": "p1", "parent": "p0"}
    assert a.raw("p1") == 0.25 + 0.75
    place.SAME = True
    assert a.raw("p1") == 0.25 + 3 / 20


def test_a_program_may_hold_the_mark_that_ends_a_code_block():
    code = 'def f():\n    return "```".join(["a", "b"]) if "```\\n" else 1\n'
    assert V.code_of(f"FAULT: x\n```python\n{code}```\nDone.") == code
    assert V.code_of("```python\nold = 1\n```\ntext\n```python\nnew = 2\n```") == "new = 2\n"
    assert V.code_of("```python\nx = 1```") == "x = 1\n"


def test_a_rewritten_program_is_asked_for_anew(tmp_path):
    s, a, place, _ = search(tmp_path)
    old = START + "".join(f"value_{i} = {i}\n" for i in range(40))
    asked = []

    def chat(msgs, role, **k):
        asked.append(len(msgs))
        t = {1: "```python\ndef f(): pass  # 1 0\n```", 2: f"FAULT: a\nCHANGE: b\n```python\n{old}# more\n```"}.get(len(asked), "OK")
        return types.SimpleNamespace(content=t, tool_calls=None)
    s.chat = chat
    got = s.write([{"role": "user", "content": "x"}], random.Random(0), "changer", old=old)
    assert got[0].endswith("# more\n") and got[1].startswith("FAULT: a") and asked == [1, 1, 3]
