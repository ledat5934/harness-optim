"""I-104: the laboratory for the program that accompanies the whole run."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "scripts"), str(Path(__file__).resolve().parent)]

import i104_run as R  # noqa: E402
from baselines import b4_beside_lab as L  # noqa: E402
from test_b4_beside import HEAD, Env, Model, go, out  # noqa: E402, F401


def test_groups_count_with_their_natural_size():
    tasks = {"a": {"open": True, "share": 0.5}, "b": {"open": True, "share": 0.0}, "c": {"open": False, "share": 1.0}, "d": {"open": False, "share": 1.0}}
    r = lambda t, ok: {"task": t, "ok": ok, "calls": 1, "actions": 0, "texts": 0, "go_on": 0, "tokens": 5}
    s = L.weigh(tasks, [r("a", True), r("a", False), r("b", True), r("c", False)])
    assert s["before"] == 0.625 and s["open"] == {"tasks": 2, "measured": 2, "before": 0.25, "after": 0.75} and s["right"]["after"] == 0.0 and s["solved"] == 0.375
    assert L.weigh(tasks, [])["solved"] == 0.625 and "62.5%" in L.line(s)


def test_a_run_is_shown_in_order_in_full_or_in_part_and_can_be_searched(tmp_path):
    r, lim, m = go(tmp_path, "    if event == 'result':\n        chat('q')\n        return 'NEW ' + steps[-1]['text']\n    if event == 'end' and not memo:\n        memo['x'] = act('add')\n        return 'again'\n")
    row = {"path": r.trajectory_path, "ok": True, "no": 3, "steps": 3, "objects": "x", "end": "finish"}
    t = L.show(row)
    order = ["[task] count", "[the agent wrote] turn 1", "[the part's model replied] own", "[the part said at \"result\"] NEW now 1", "[instead of the result] now 1", "[tool call 1 of the agent] add",
             "[the part called] add", "[the part said at \"end\"] again", "[the agent handed in, and the part sent it on]", "The grader: x"]
    at = [t.index(x) for x in order]
    assert at == sorted(at) and "NEW now 1" not in L.show(row, 2, 2) and "NEW now 2" in L.show(row, 2, 2)
    assert "found in 1 of 1 runs\nrun 1 (right), at tool call 2: " in L.search([row], "NEW now 2") and L.table([row]).startswith("run 1: task 3, right, 3 tool calls, ended by finish")


def test_long_pieces_share_the_space(tmp_path):
    f = tmp_path / "t.json"
    f.write_text(json.dumps({"events": [{"type": "task", "instruction": "i"}] + [{"type": "step", "tool": "a", "args": {}, "observation": "x" * n} for n in (10, 90000, 30000)]}))
    t = L.show({"path": str(f), "ok": False})
    assert 0.8 * L.CHARS < len(t) <= 1.3 * L.CHARS and "characters left out" in t


def test_the_oldest_views_are_left_out_of_a_long_session():
    ms = [{"role": "user", "content": "p" * 100}] + [{"role": "tool", "tool_call_id": str(i), "content": "x" * 5000} for i in range(20)]
    out = L.forget(ms, 60000)
    assert [len(m["content"]) < 100 for m in out[1:]] == [True] * 9 + [False] * 11 and L.forget(ms, 10 ** 6) == ms and len(ms[1]["content"]) == 5000


class Writer:
    def __init__(self, turns):
        self.turns, self.asked = list(turns), []

    def chat(self, msgs, **kw):
        self.asked.append(msgs)
        calls = self.turns.pop(0) if self.turns else []
        return NS(content="" if calls else "learned", tool_calls=[{"id": f"{len(self.asked)}{j}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}} for j, (n, a) in enumerate(calls)])


CTX = {"tools": "T", "guidance": "G", "harness": "H", "limit": 5, "fin": "", "max_literal": 9, "imports": "re", "n_open": 1, "n_right": 1, "extra": ""}


def test_a_session_counts_trials_and_can_be_resumed(tmp_path):
    r, lim, m = go(tmp_path, "    return None\n")
    row = {"path": r.trajectory_path, "ok": False, "no": 1, "steps": 2, "task": "t"}
    stats = L.weigh({"t": {"open": True, "share": 0.0}}, [])

    def run(code, i):
        ran.append((code, i))
        return ([{**row, "error": "boom"}], {}) if "bad" in code else ([row], stats)
    ran, trial = [], lambda c: ("run_trial", {"name": "n", "idea": "i", "code": c})
    w = Writer([[("list_runs", {"trial": 0}), ("show_run", {"trial": 0, "run": 1}), ("search_runs", {"trial": 0, "pattern": "("})], [trial("refused")], [trial("bad")], [trial("good")],
                [("show_run", {"trial": 1, "run": 9}), ("show_run", {"trial": 2, "run": 1})], [trial("good2")]])
    done = L.session(w, "toy", CTX, 2, run, [row], lambda c: "no" if c == "refused" else "", tmp_path / "s.json")
    said = [m["content"] for m in w.asked[-1] if m["role"] == "tool"]
    assert [d["code"] for d in done] == ["good", "good2"] and said[0].startswith("run 1: task 1, wrong") and "[task] count" in said[1] and said[2].startswith("error: ")
    assert "not measured" in said[3] and "raised at every event" in said[4] and said[5].startswith("trial 1:") and said[6] == "run is 1 to 1" and "there is no trial 2" in said[7]
    assert L.session(Writer([]), "toy", CTX, 2, run, [row], lambda c: "", tmp_path / "s.json") == done
    s = json.loads((tmp_path / "s.json").read_text())
    s["msgs"], s["done"], s["over"] = s["msgs"][:-2], s["done"][:1], False  # interrupted while the last trial ran
    (tmp_path / "s.json").write_text(json.dumps(s))
    assert len(L.session(Writer([]), "toy", CTX, 2, run, [row], lambda c: "", tmp_path / "s.json")) == 2


def test_the_prompt_names_no_benchmark():
    for how, there in ((L.FREE, ""), (L.BOUND, L.THERE.format(n=1, list="P"))):
        t = L.PROMPT.format(**CTX, trials=4, shows=1, shows_0=1, searches=1, calls=1, go_on=1, how=how, there=there)
        assert not R.G.NAMES.search(t) and "{" not in t.replace('{"', "")


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """A laboratory over the toy environment: tasks a, b (never solved), c (always)."""
    x = object.__new__(R.Lab)
    x.bench, x.split, x.ids, x.d, x.root, x.client = "toy", "train", ["a", "b", "c", "d"], tmp_path / "w", R.C.H0_ROOT, None
    x.no, x.tasks = {"a": 1, "b": 2, "c": 3, "d": 4}, {"a": {"open": True, "share": 0.5}, "b": {"open": True, "share": 0.0}, "c": {"open": False, "share": 1.0}, "d": {"open": False, "share": 1.0}}
    x.first, x.plan, x.rows0 = ["c"], [["a", "b", "c"], ["a"]], []
    (tmp_path / "w").mkdir()
    ran = []

    def evaluate(bench, split, ids, root, client, tag, out, workers, label):
        import dataclasses
        for t in ids:
            h = R.G.Guarded(root)
            from benchmarks.common import run_with_env
            res = dataclasses.asdict(run_with_env("toy", t, Env, h, Model(), run_tag=f"{tag}{t}"))
            ran.append((t, label["k"]))
            with open(out, "a") as f:
                f.write(json.dumps({**res, "composer_meta": h.last.meta, **label}) + "\n")
    monkeypatch.setattr(R.G, "evaluate", evaluate)
    x.ran = ran
    return x


def test_a_trial_runs_open_tasks_and_some_right_ones_once_and_never_again(lab):
    code = HEAD + "    if event == 'end':\n        act('finish', {'x': str(len(steps) - 1)})\n"
    rows, s = lab.measure(code)
    assert sorted(lab.ran) == [("a", 0), ("a", 1), ("b", 0), ("c", 0)] and s["solved"] == 1.0 and s["before"] == 0.625 and all(r["ok"] for r in rows)
    assert lab.measure(code)[1] == s and len(lab.ran) == 4


def test_a_program_that_always_raises_is_sent_back_after_its_first_runs(lab):
    rows, s = lab.measure(HEAD + "    1 / 0\n")
    assert s == {} and lab.ran == [("c", 0)] and "ZeroDivisionError" in rows[0]["error"]


def test_a_second_measurement_adds_fresh_runs(lab):
    code = HEAD + "    if event == 'end':\n        act('finish', {'x': str(len(steps) - 1)})\n"
    lab.measure(code)
    rows, s = lab.measure(code, again=True)
    assert len(rows) == s["runs"] == 8 and sorted(k for _, k in lab.ran) == [0, 0, 0, 1, 10, 10, 10, 11]


def test_a_change_must_fit_once_and_keep_most_of_the_program():
    code = "a = 1\nb = 2\nc = 3\nd = 4\n"
    assert L.changed(code, [{"old": "b = 2", "new": "b = 5\nx = 1"}]) == "a = 1\nb = 5\nx = 1\nc = 3\nd = 4\n"
    for bad in ([{"old": " = ", "new": ""}], [{"old": "z", "new": "y"}], [], [{"old": "a = 1", "new": "a = 1"}], [{"old": "a = 1\nb = 2\n", "new": ""}]):
        with pytest.raises(ValueError):
            L.changed(code, bad)


def test_trials_are_compared_task_by_task():
    r = lambda no, ok: {"no": no, "ok": ok}
    assert L.against([r(1, True), r(2, False), r(2, True), r(3, True), r(4, True)], [r(1, False), r(2, True), r(3, True)]) == ([1], [2], 1)


def test_the_later_session_starts_from_the_programs_and_only_changes_them(tmp_path):
    r, lim, m = go(tmp_path, "    return None\n")
    row = {"path": r.trajectory_path, "ok": False, "no": 1, "steps": 2, "task": "t"}
    st = lambda x: {**L.weigh({"t": {"open": True, "share": 0.0}}, []), "solved": x}
    given = [{"id": "s1t2", "s": 1, "i": 2, "name": "A", "idea": "ia", "code": "p = 1\nq = 2\nr = 3\n", "stats": st(0.3)}, {"name": "B", "idea": "ib", "code": "zz\n", "stats": st(0.4)}]
    run = lambda code, i: ([{**row, "ok": "q = 7" in code}], st(0.9 if "q = 7" in code else 0.1))
    change = lambda t, old, new: ("change_trial", {"trial": t, "name": "n", "idea": "i", "edits": [{"old": old, "new": new}]})
    w = Writer([[("run_trial", {"name": "n", "idea": "i", "code": "x"}), ("show_program", {"trial": 2}), change(1, "nope", "x"), change(1, "q = 2", "q = 7")], [change(3, "r = 3", "r = 4")], [change(3, "r = 3", "r = 5")]])
    done = L.session(w, "toy", CTX, 2, run, [row], lambda c: "", tmp_path / "s.json", given)
    said = [m["content"] for m in w.asked[-1] if m["role"] == "tool"]
    assert [d["i"] for d in done] == [3, 4] and done[0]["code"] == "p = 1\nq = 7\nr = 3\n" and "### Trial 2: B" in w.asked[0][0]["content"]
    assert said[0].startswith("only `change_trial`") and said[1] == "zz\n" and said[2].startswith("error: ") and "Next to trial 2, the best before it, right more often on tasks [1]" in said[3]
    assert "Next to trial 3" in said[4] and "no trials left" in said[5]
    assert L.session(Writer([]), "toy", CTX, 2, run, [row], lambda c: "", tmp_path / "s.json", given) == done


def test_what_goes_on_to_the_choice():
    t = lambda i, s, x: {"id": i, "s": s, "stats": {"solved": x, "before": 0.5}}
    free = [t("a", 1, 0.7), t("b", 1, 0.65), t("c", 2, 0.6), t("d", 3, 0.4)]
    assert [x["id"] for x in R.finalists(free, [t("e", "L", 0.6), t("f", "L", 0.8)])] == ["f", "a", "c"]
    assert [x["id"] for x in R.finalists([t("a", 1, 0.55), t("d", 3, 0.4)], [t("e", "L", 0.5)])] == ["a"]
