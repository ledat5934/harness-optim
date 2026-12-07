"""B4 v10: lessons distilled from training runs as a bake-off finalist (baselines/b4_lessons.py)."""
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_lessons as LS  # noqa: E402
from baselines import b4_repertoire as B  # noqa: E402
from baselines import b4_v8 as X  # noqa: E402

INSTR = ["Send the monthly report to Alice Moreno before the review on Friday.",
         "Find the cheapest flight on Skyhop leaving after noon and book it for the team offsite."]


def _linter(tools=("execute",)):
    return B.Linter(INSTR, ["task_0042", "task_0043"], set(tools))


def test_gate_drops_task_specific_lessons_and_keeps_general_ones():
    raw = [
        {"when": "a call returns a list", "do": "Check whether more pages exist and fetch them all before counting.",
         "evidence": 4},
        {"when": "When booking", "do": "Prefer Skyhop because it is cheapest.", "evidence": 6},           # entity
        {"when": "at the start", "do": "Send the monthly report to Alice Moreno first.", "evidence": 5},  # copy
        {"when": "before finishing", "do": "Search for 'cheapest flight on Skyhop' again.", "evidence": 2},
        {"when": "task_0042 starts", "do": "Do X.", "evidence": 9},                                      # task id
        {"when": "an error is returned", "do": "Read the error, fix the call, retry once.", "evidence": "3"},
        {"when": "", "do": "nothing", "evidence": 1},
    ]
    kept, dropped = LS.gate(raw, _linter(), INSTR, {"execute"})
    assert [k["do"][:5] for k in kept] == ["Check", "Read "]  # strongest evidence first
    assert kept[0]["when"] == "a call returns a list" and kept[1]["evidence"] == 3
    whys = " | ".join(d["why"] for d in dropped)
    assert "Skyhop" in whys and "task id" in whys and "empty" in whys
    assert len(dropped) == 5
    # a leading "When" is not doubled in the rendered text
    txt = LS.render([{"when": "booking", "do": "Confirm the date.", "evidence": 1},
                     {"when": "before finishing", "do": "Check the state.", "evidence": 1}])
    assert "- When booking: Confirm the date." in txt and "- Before finishing: Check the state." in txt


def test_entity_words_are_mid_sentence_capitals_only():
    ents = LS.entity_words(INSTR)
    assert {"Alice", "Moreno", "Skyhop", "Friday"} <= ents
    assert "Send" not in ents and "Find" not in ents


def test_entity_words_exempt_ordinary_words_capitalised_in_a_title():
    ins = [f"find the year of the Call {i} event and call the office {i}" for i in range(6)] + \
          ["who wrote the Moreno report"]
    ents = LS.entity_words(ins, min_tasks=4)
    assert "Moreno" in ents and "Call" not in ents


def _run(tmp, name, task, ok):
    p = tmp / f"{name}.json"
    p.write_text(json.dumps({"events": [{"type": "task", "instruction": f"do {task}"}]}))
    return {"task_id": task, "success": ok, "trajectory_path": str(p)}


def test_pairs_contrast_runs_of_the_same_task_and_never_solved_tasks(tmp_path):
    recs = [_run(tmp_path, "a1", "a", True), _run(tmp_path, "a2", "a", False),
            _run(tmp_path, "b1", "b", True), _run(tmp_path, "b2", "b", True),
            _run(tmp_path, "c1", "c", False), _run(tmp_path, "c2", "c", False),
            {"task_id": "d", "success": False, "trajectory_path": str(tmp_path / "missing.json")}]
    pr, fl = LS.pairs(recs, random.Random(0))
    assert [(s["task_id"], f["task_id"], s["success"], f["success"]) for s, f in pr] == [("a", "a", True, False)]
    assert [f["task_id"] for f in fl] == ["c"]


class _Client:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def chat(self, messages, **kw):
        self.prompts.append(messages[0]["content"])
        return type("R", (), {"content": self.reply})()


def test_distill_builds_a_gated_text_from_training_contrast_only(tmp_path):
    recs = [_run(tmp_path, f"{t}{i}", t, i == 0) for t in "abc" for i in range(2)]
    reply = json.dumps({"lessons": [{"when": "a list is returned", "do": "Fetch every page.", "evidence": 3},
                                    {"when": "booking", "do": "Use Skyhop.", "evidence": 5}]})
    cl = _Client(reply)
    res = LS.distill(cl, "toy", recs, "finish", {"execute"}, _linter(), INSTR,
                     lambda path, **kw: f"(run {Path(path).stem})", tmp_path)
    assert res["pairs"] == 3 and len(res["lessons"]) == 1 and len(res["dropped"]) == 1
    assert res["text"].endswith("- When a list is returned: Fetch every page.")
    assert "SOLVED run" in cl.prompts[0] and "FAILED run" in cl.prompts[0]
    assert json.loads((tmp_path / "lessons.json").read_text())["lessons"][0]["do"] == "Fetch every page."
    few = LS.distill(_Client(reply), "toy", recs[:2], "finish", {"execute"}, _linter(), INSTR, lambda p, **kw: "",
                     tmp_path)
    assert few["text"] == "" and "skipped" in few


def _h0_like(tmp_path, name="inc"):
    root = tmp_path / name
    (root / "variants" / "context_mgmt").mkdir(parents=True)
    (root / "variants" / "context_mgmt" / "default.py").write_text("def f(extra_system=''): pass\n")
    (root / "bundle.json").write_text(json.dumps({"context_mgmt": {"name": "default",
                                                                   "config": {"extra_system": "old"}}}))
    return root


def test_lessons_root_appends_to_the_system_text(tmp_path, monkeypatch):
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    inc = _h0_like(tmp_path)
    root = M.lessons_root(inc, "LESSONS", tmp_path / "out")
    b = json.loads((root / "bundle.json").read_text())
    assert b["context_mgmt"]["config"]["extra_system"] == "old\n\nLESSONS"
    (inc / "variants" / "context_mgmt" / "default.py").write_text("def f(): pass\n")
    assert M.lessons_root(inc, "LESSONS", tmp_path / "out2") is None  # takes no extra system text
    assert M.lessons_root(inc, "", tmp_path / "out3") is None


def test_bakeoff_runs_the_lessons_finalist_and_stacks_it_on_a_winner(tmp_path, monkeypatch):
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    monkeypatch.setattr(X, "DENSE", False)
    monkeypatch.setattr(X, "BAKE_GUARD", True)
    inc = _h0_like(tmp_path)
    c1 = _h0_like(tmp_path, "c1")  # the edit: marked by a setting its bundle carries
    (c1 / "bundle.json").write_text(json.dumps({"context_mgmt": {"name": "default", "config": {"keep_turns": 7}}}))
    rows = [{"id": "c1", "status": "rejected", "_root": str(c1), "_parent": str(inc),
             "outcome": {"W": 3, "L": 1}, "verdict": "INCONCLUSIVE"}]
    gain = {"edit": 0.3, "lessons": 0.1}

    def ev(bench, split, ids, root, client, tag, out, **kw):
        cfg = json.loads((Path(root) / "bundle.json").read_text())["context_mgmt"]["config"]
        r = 0.5 + gain["edit"] * (cfg.get("keep_turns") == 7) + gain["lessons"] * ("LESSONS" in cfg.get("extra_system", ""))
        return [{"task_id": t, "success": i < round(r * len(ids))} for i, t in enumerate(ids)]
    monkeypatch.setattr(M.B, "_evaluate", ev)
    ids = [f"v{i}" for i in range(10)]
    curv = [{"task_id": t, "success": i < 5} for i, t in enumerate(ids)]  # incumbent 0.5
    root, res = M.bakeoff("toy", "val", ids, rows, inc, curv, None, tmp_path, None, {"workers": 1}, lessons="LESSONS")
    assert res["c1"]["score"] == 0.8 and res["lessons"]["score"] == 0.6
    assert res["chosen"] == "lessons+c1" and res["lessons+c1"]["score"] == 0.9
    b = json.loads((Path(root) / "bundle.json").read_text())["context_mgmt"]["config"]
    assert b["keep_turns"] == 7 and b["extra_system"].endswith("LESSONS")
    # lessons that beat everything are chosen alone (no stacking run)
    gain.update(edit=0.1, lessons=0.3)
    root, res = M.bakeoff("toy", "val", ids, rows, inc, curv, None, tmp_path, None, {"workers": 1}, lessons="LESSONS")
    assert res["chosen"] == "lessons" and not any(k.startswith("lessons+") for k in res)
    # lessons that do not beat the incumbent are not stacked
    gain.update(edit=0.3, lessons=0.0)
    root, res = M.bakeoff("toy", "val", ids, rows, inc, curv, None, tmp_path, None, {"workers": 1}, lessons="LESSONS")
    assert res["chosen"] == "c1" and not any(k.startswith("lessons+") for k in res)
    # no lessons: no lessons finalist
    root, res = M.bakeoff("toy", "val", ids, rows, inc, curv, None, tmp_path, None, {"workers": 1})
    assert "lessons" not in res


def test_evaluate_resume_reuses_only_runs_of_the_same_root(tmp_path, monkeypatch):
    out = tmp_path / "o.jsonl"
    out.write_text("\n".join(json.dumps({"run_tag": "t", "task_id": k, "root": r, "success": True})
                              for k, r in (("a", "/x"), ("b", "/y"))))
    monkeypatch.setattr(B, "RESUME", True)
    ran = []
    monkeypatch.setattr(B.C, "evaluate", lambda bench, split, todo, root, *a, **k:
                        ran.extend(todo) or [{"task_id": t, "success": False} for t in todo])
    recs = B._evaluate("toy", "s", ["a", "b"], Path("/x"), None, "t", out)
    assert ran == ["b"] and recs[0]["success"] and not recs[1]["success"]


def test_evidence_stays_within_budget_dropping_never_solved_runs_first(tmp_path):
    pr = [(_run(tmp_path, f"s{i}", f"t{i}", True), _run(tmp_path, f"f{i}", f"t{i}", False)) for i in range(3)]
    fl = [_run(tmp_path, f"n{i}", f"n{i}", False) for i in range(3)]
    ex = lambda path, **kw: "x" * 100  # noqa: E731
    full = LS.evidence(pr, fl, ex, max_chars=10 ** 6)
    assert full.count("### Pair") == 3 and full.count("### Never-solved") == 3
    cut = LS.evidence(pr, fl, ex, max_chars=800)
    assert cut.count("### Never-solved") == 0 and 1 <= cut.count("### Pair") <= 3 and len(cut) <= 900


def test_names_that_recur_across_many_task_statements_count_as_environment():
    ins = [f"please log into Shopwise and pay {who} back" for who in ("Ana", "Bo", "Cy", "Di", "Ed")]
    ents = LS.entity_words(ins)
    assert "Shopwise" not in ents and {"Ana", "Bo"} <= ents
    assert "Shopwise" in LS.entity_words(ins, min_tasks=6)
    assert "Shopwise" not in LS.entity_words(ins + ins)  # repeated statements (several rolls) count once
    assert len(LS.entity_words(ins + ins)) == 5


class _Seq:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def chat(self, messages, **kw):
        self.prompts.append(messages[0]["content"])
        return type("R", (), {"content": self.replies.pop(0)})()


def test_workflows_from_solved_runs_are_gated_and_appended(tmp_path, monkeypatch):
    monkeypatch.setattr(LS, "WORKFLOWS", True)
    recs = [_run(tmp_path, f"{t}{i}", t, i == 0) for t in "abcd" for i in range(2)]
    lessons = json.dumps({"lessons": [{"when": "a list is returned", "do": "Fetch every page.", "evidence": 3}]})
    wfs = json.dumps({"workflows": [
        {"when": "a payment task", "steps": ["List the payments with <page>", "Pay <amount> to <name>",
                                             "Check the balance"], "evidence": 3},
        {"when": "a booking task", "steps": ["Book on Skyhop for <date>"], "evidence": 4}]})
    cl = _Seq(lessons, wfs)
    res = LS.distill(cl, "toy", recs, None, {"execute"}, _linter(), INSTR, lambda p, **kw: "(run)", tmp_path)
    assert res["solved_runs"] == 4 and len(res["workflows"]) == 1 and "Skyhop" in res["wf_dropped"][0]["why"]
    assert res["workflows"][0]["steps"][-1] == "Check the balance"
    assert "- When a list is returned: Fetch every page." in res["text"]
    assert "1. A payment task:\n   - List the payments with <page>" in res["text"]
    assert "before finishing the task" in cl.prompts[1] and "SOLVED run" in cl.prompts[1]


def test_a_path_from_few_task_statements_is_dropped():
    ins = ["move the files in ~/notes/old to the archive", "clean ~/tmp please", "x", "y", "z"]
    raw = [{"when": "archiving", "do": "List ~/notes/old first.", "evidence": 2},
           {"when": "archiving", "do": "List the directory with /bin/ls first.", "evidence": 1}]
    kept, dropped = LS.gate(raw, B.Linter(ins, [], {"execute"}), ins, {"execute"})
    assert [d["why"][:24] for d in dropped] == ["names a path from a task"] and kept[0]["do"].startswith("List the")


def test_each_lessons_text_gets_its_own_root(tmp_path, monkeypatch):
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    monkeypatch.setattr(X, "DENSE", False)
    inc = _h0_like(tmp_path)
    monkeypatch.setattr(M.B, "_evaluate", lambda bench, split, ids, root, *a, **k:
                        [{"task_id": t, "success": True} for t in ids])
    ids = [f"v{i}" for i in range(4)]
    curv = [{"task_id": t, "success": False} for t in ids]
    r1, _ = M.bakeoff("toy", "val", ids, [], inc, curv, None, tmp_path, None, {"workers": 1}, lessons="TEXT ONE")
    r2, _ = M.bakeoff("toy", "val", ids, [], inc, curv, None, tmp_path, None, {"workers": 1}, lessons="TEXT TWO")
    assert r1 != r2 and json.loads((r2 / "bundle.json").read_text())["context_mgmt"]["config"]["extra_system"].endswith("TEXT TWO")


def test_rules_alone_and_rules_with_workflows_are_separate_finalists(tmp_path, monkeypatch):
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    monkeypatch.setattr(X, "DENSE", False)
    monkeypatch.setattr(X, "BAKE_GUARD", True)
    inc = _h0_like(tmp_path)
    rate = {"RULES": 0.6, "RULES WF": 0.8}

    def ev(bench, split, ids, root, *a, **k):
        es = json.loads((Path(root) / "bundle.json").read_text())["context_mgmt"]["config"]["extra_system"]
        r = max([v for t, v in rate.items() if es.endswith(t)] or [0.5])
        return [{"task_id": t, "success": i < round(r * len(ids))} for i, t in enumerate(ids)]
    monkeypatch.setattr(M.B, "_evaluate", ev)
    ids = [f"v{i}" for i in range(10)]
    curv = [{"task_id": t, "success": i < 5} for i, t in enumerate(ids)]
    texts = {"lessons": "RULES", "lessons+wf": "RULES WF"}
    root, res = M.bakeoff("toy", "val", ids, [], inc, curv, None, tmp_path, None, {"workers": 1}, lessons=texts)
    assert res["chosen"] == "lessons+wf" and res["lessons"]["score"] == 0.6
    rate.update({"RULES": 0.7, "RULES WF": 0.4})  # the workflows hurt here: the rules alone are kept
    root, res = M.bakeoff("toy", "val", ids, [], inc, curv, None, tmp_path, None, {"workers": 1}, lessons=texts)
    assert res["chosen"] == "lessons" and res["lessons+wf"]["guard"]


def test_distill_revises_the_current_text_and_marks_its_runs(tmp_path):
    recs = [_run(tmp_path, f"{t}{i}", t, i == 0) for t in "abc" for i in range(2)]
    reply = json.dumps({"lessons": [{"when": "a list is returned", "do": "Fetch every page.", "evidence": 3}]})
    cl = _Client(reply)
    LS.distill(cl, "toy", recs, "finish", {"execute"}, _linter(), INSTR, lambda path, **kw: "(run)",
               tmp_path / "r", current="- When X: do Y.", marked=frozenset({recs[0]["trajectory_path"]}))
    p = cl.prompts[0]
    assert "## Instructions the agent already has" in p and "- When X: do Y." in p
    assert p.count(LS.MARK) >= 2  # the header names the mark, and the marked solved run carries it
    assert (tmp_path / "r" / "lessons.json").exists()


def test_refine_replaces_the_winning_text_only_when_its_revision_does_better(tmp_path, monkeypatch):
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    monkeypatch.setattr(X, "DENSE", False)
    monkeypatch.setattr(X, "BAKE_GUARD", True)
    inc = _h0_like(tmp_path)
    win = M.lessons_root(inc, "RULES WF", tmp_path / "roots" / "win")
    rate = {"RULES WF": 0.7, "RULES WF V2": 0.9}
    seen = {}

    def ev(bench, split, ids, root, *a, **k):
        es = json.loads((Path(root) / "bundle.json").read_text())["context_mgmt"]["config"]["extra_system"]
        r = max([v for t, v in rate.items() if es.endswith(t)] or [0.5])
        seen.setdefault(split, []).append(es)
        return [{"task_id": t, "success": i < round(r * len(ids)), "trajectory_path": f"{split}/{t}.json"}
                for i, t in enumerate(ids)]
    monkeypatch.setattr(M.B, "_evaluate", ev)
    got = {}

    def distill(recs, current, marked):
        got.update(n=len(recs), current=current, marked=marked)
        return {"text": "RULES WF V2", "text_rules": "RULES", "lessons": [1], "workflows": [1, 2]}
    bk = {"rolls": 1, "lessons+wf": {"score": 0.7, "solve": 0.7}}
    tr_ids, val_ids = [f"t{i}" for i in range(4)], [f"v{i}" for i in range(10)]
    h0 = [{"task_id": "t0", "success": True, "trajectory_path": "h0/t0.json"}]
    root, log = M.refine("toy", "train", tr_ids, "val", val_ids, win, inc, "lessons+wf", "RULES WF", bk, h0, distill,
                         None, tmp_path, None, {"workers": 1})
    assert root is not None and log["chosen"] and log["score"] == 0.9 and log["workflows"] == 2
    assert got["n"] == 1 + 4 and got["current"] == "RULES WF" and got["marked"] == {f"train/{t}.json" for t in tr_ids}
    assert seen["train"][0].endswith("RULES WF")  # the winning harness made the new training runs
    rate["RULES WF V2"] = 0.6  # worse revision: the winner stays (and the guard names why)
    root, log = M.refine("toy", "train", tr_ids, "val", val_ids, win, inc, "lessons+wf", "RULES WF", bk, h0, distill,
                         None, tmp_path, None, {"workers": 1})
    assert root is None and "guard" in log
    root, log = M.refine("toy", "train", tr_ids, "val", val_ids, win, inc, "lessons+wf", "RULES WF", bk, h0,
                         lambda *a: {"text": "RULES WF"}, None, tmp_path, None, {"workers": 1})
    assert root is None and log["skipped"] == "no revised text"


def test_workflows_in_batches_are_merged_into_one_list(tmp_path, monkeypatch):
    monkeypatch.setattr(LS, "WORKFLOWS", True)
    recs = [_run(tmp_path, f"{t}{i}", t, i == 0) for t in "abcdef" for i in range(2)]
    lessons = json.dumps({"lessons": [{"when": "a list is returned", "do": "Fetch every page.", "evidence": 3}]})
    wf = lambda w: json.dumps({"workflows": [{"when": w, "steps": ["List <items>", "Check them"], "evidence": 2}]})  # noqa: E731
    cl = _Seq(lessons, wf("a listing task"), wf("a paying task"), wf("a merged task"))
    ex = lambda p, **kw: "x" * 400  # noqa: E731  (each solved run ~0.45k chars: two per batch of 1k)
    monkeypatch.setattr(LS, "WF_CHARS", 1000)
    assert len(LS.wf_batches(LS.solved(recs, random.Random(0), n=6), ex, max_chars=1000, n=3)) == 3
    res = LS.distill(cl, "toy", recs, None, {"execute"}, _linter(), INSTR, ex, tmp_path, n_solved=6, wf_batches_n=2,
                     n_workflows=5)
    assert res["wf_batches"] == 2 and [w["when"] for w in res["workflows"]] == ["a merged task"]
    assert "a listing task" in cl.prompts[3] and "a paying task" in cl.prompts[3]  # the merge sees both batches
