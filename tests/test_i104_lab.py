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
    t = L.PROMPT.format(**CTX, trials=4, shows=1, shows_0=1, searches=1, calls=1, go_on=1)
    assert not R.G.NAMES.search(t) and "{" not in t.replace('{"', "").replace("{{", "")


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
    rows, s = lab.measure(code, 1, 1)
    assert sorted(lab.ran) == [("a", 0), ("a", 1), ("b", 0), ("c", 0)] and s["solved"] == 1.0 and s["before"] == 0.625 and all(r["ok"] for r in rows)
    assert lab.measure(code, 1, 1)[1] == s and len(lab.ran) == 4


def test_a_program_that_always_raises_is_sent_back_after_its_first_runs(lab):
    rows, s = lab.measure(HEAD + "    1 / 0\n", 1, 1)
    assert s == {} and lab.ran == [("c", 0)] and "ZeroDivisionError" in rows[0]["error"]


def test_the_early_stop_needs_two_trials_of_every_session(lab):
    def write(s, gains):
        (lab.d / f"session{s}.json").write_text(json.dumps({"done": [{"stats": {"solved": 0.5 + g, "before": 0.5}} for g in gains]}))
    for s in (1, 2, 3):
        write(s, [0.0, 0.01])
    assert lab.hopeless()
    write(2, [0.01])
    assert not lab.hopeless()
    write(2, [0.01, 0.04])
    assert not lab.hopeless()
