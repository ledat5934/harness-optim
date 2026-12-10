"""B4 I-17 ORACLE in SIGBOOST: the located states as a design source (A-0025 review notes)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from baselines import b4_comp as M
from baselines import b4_oracle as O

TITLE = "The Grand Document About Things"  # a result title the toy runs show (no digits: lint_code passes it)


def _run(tmp_path: Path, task: str, steps: list, ok: bool, k: int = 0) -> dict:
    """A BrowseComp-Plus-like saved run. steps: ("search", [doc ids]) | ("get_document", id) | ("finish", None)."""
    ev = [{"type": "task"}]
    for i, (tool, x) in enumerate(steps):
        ev.append({"type": "llm", "content": f"{task} thought {i}", "tool_calls": [{"name": tool}], "pt": 1, "ct": 1})
        if tool == "search":
            obs = json.dumps([{"docid": d, "score": 1.0, "snippet": f"---\ntitle: {TITLE} {d}\n---\nbody of {d}"}
                              for d in x], indent=1)
            ev.append({"type": "step", "n": i + 1, "tool": tool, "args": {"query": f"query {i}"}, "observation": obs})
        elif tool == "get_document":
            ev.append({"type": "step", "n": i + 1, "tool": tool, "args": {"docid": x},
                       "observation": f"title: {TITLE} {x}\nthe text"})
        else:
            ev.append({"type": "step", "n": i + 1, "tool": "finish", "args": {"answer": "x"}, "observation": "ok"})
    p = tmp_path / f"{task}_{k}.json"
    p.write_text(json.dumps({"success": ok, "events": ev}))
    return {"task_id": task, "success": ok, "trajectory_path": str(p)}


def _found_not_read(tmp_path, task, ref, k=0):
    """The reference document appears at rank 2 of the first result list and is never opened."""
    return _run(tmp_path, task, [("search", ["9001", ref]), ("search", ["9002"]), ("search", ["9003"]),
                                 ("finish", None)], False, k)


def _rows(path):
    out = []
    for i in range(1, 5):
        f = {k: 0 for k in M.STEP_FEATURES}
        f.update(step=i, step_frac=i / 10, steps_left=10 - i)
        out.append(f)
    return out


def test_references_are_refused_for_held_out_or_test_ids():
    with pytest.raises(ValueError, match="only training tasks"):
        O.refs("browsecomp_plus", ["t1", "t2"], forbid=["t2", "z9"])
    assert O.refs("toy", ["t1"], forbid=["z9"]) == {}


def test_calibration_groups_runs_by_what_they_did_with_a_reference_document(tmp_path):
    refs = {t: {"gold": [f"40{i}1"], "evidence": []} for i, t in enumerate(["a", "b", "c", "d"])}
    recs = [_run(tmp_path, "a", [("search", ["4001"]), ("get_document", "4001"), ("finish", None)], True),
            _run(tmp_path, "b", [("search", ["4011"]), ("search", ["9"]), ("get_document", "4011")], True),
            _run(tmp_path, "c", [("search", ["4021"]), ("search", ["9"]), ("finish", None)], False),
            _run(tmp_path, "d", [("search", ["9"]), ("finish", None)], False)]
    load = lambda p: json.loads(Path(p).read_text())["events"]  # noqa: E731
    cal = O.calibration("browsecomp_plus", recs, refs, load)
    assert cal["opened_next"] == {"runs": 1, "solved": 1, "rate": 1.0}
    assert cal["opened_later"]["solved"] == 1 and cal["seen_not_opened"]["runs"] == 1
    assert cal["never_seen"] == {"runs": 1, "solved": 0, "rate": 0.0}
    assert "very next call: 1 of 1" in O.calibration_text(cal) and "never opened it: 0 of 1" in O.calibration_text(cal)
    assert O.calibration("appworld", recs, refs, load) is None


def test_mask_hides_document_ids_and_titles_and_the_guard_finds_what_is_left():
    refs = {"t0": {"gold": ["4021"], "evidence": []}}
    seen = {"ids": {"9001", "4021"}, "titles": {f"{TITLE.lower()} 4021"}}
    raw = (f'[{{"docid": "9001", "snippet": "---\\ntitle: {TITLE} 4021\\n---\\nbody"}}]\n'
           f'model: I will open 4021, it is "{TITLE} 4021"\n'
           'get_document({"docid": "4021"}) and an escaped {\\"docid\\": \\"9001\\"}')
    assert set(O.text_leaks(raw, refs, seen)) >= {"reference document id", "result document id", "document id field",
                                                  "title field", "result title"}
    m = O.mask(raw, refs, seen)
    assert "4021" not in m and "9001" not in m and TITLE.lower() not in m.lower()
    assert '"docid": "<id>"' in m and "title: <title>" in m and '\\"docid\\": \\"<id>\\"' in m
    assert O.text_leaks(m, refs, seen) == []
    assert O.mask("year 1998, 12 results", refs, seen) == "year 1998, 12 results"  # other numbers stay


def test_oracle_source_reads_only_training_references_and_locates_states(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "ORACLE_GATE", {})
    asked = []

    def refs(bench, ids, forbid=()):
        asked.append((bench, list(ids), list(forbid)))
        return {t: {"gold": [f"40{i}1"], "evidence": []} for i, t in enumerate(ids)}
    monkeypatch.setattr(M.O, "refs", refs)
    monkeypatch.setattr(M.O, "CATS", ("found_not_read",))
    train = ["t0", "t1", "t2", "t3"]
    rtr = [_found_not_read(tmp_path, t, f"40{i}1") for i, t in enumerate(train)]
    rtr.append(_run(tmp_path, "t0", [("search", ["4001"]), ("get_document", "4001"), ("finish", None)], True, k=1))
    tasks = {"train": ("s", train), "val": ("s", ["v0"]), "test": ("x", ["z0"])}
    sg, log = M.oracle_source("browsecomp_plus", tasks, rtr, None)
    assert asked == [("browsecomp_plus", train, ["v0", "z0"])]  # val and test ids only as forbidden
    assert sg["family"] == "oracle" and sg["stats"]["cases"] == 4 and len(sg["runs"]) == 4
    assert log["labelled"] == 4 and log["categories"] == {"found_not_read": 4}
    assert (log["shown"], log["check"]) == (2, 2)  # t0, t3 | t1, t2
    assert log["calibration"]["seen_not_opened"]["runs"] == 4 and log["calibration"]["opened_next"]["solved"] == 1
    assert "9001" in M.ORACLE_GATE["seen"]["ids"] and "refs" in M.ORACLE_GATE
    assert "4001" not in json.dumps(log) and TITLE not in json.dumps(log)  # the log holds counts only
    M.oracle_source("browsecomp_plus", tasks, rtr[:2], None)
    assert len(asked) == 1  # the references are read once
    few, flog = M.oracle_source("browsecomp_plus", tasks, rtr[:2], None)
    assert few is None and flog["cases"] == 2  # fewer than MCV_MIN_CASES located states: no design


def test_an_oracle_design_is_cross_fitted_and_shows_no_document_id_or_title(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "ORACLE_GATE", {})
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")
    monkeypatch.setattr(M.O, "refs", lambda b, ids, forbid=(): {t: {"gold": [f"40{i}1"], "evidence": []}
                                                                 for i, t in enumerate(ids)})
    monkeypatch.setattr(M.O, "CATS", ("found_not_read",))
    train = ["t0", "t1", "t2", "t3"]
    rtr = [_found_not_read(tmp_path, t, f"40{i}1") for i, t in enumerate(train)]
    sg, _ = M.oracle_source("browsecomp_plus", {"train": ("s", train), "val": ("s", []), "test": ("x", [])}, rtr, None)
    replies = iter([{"when": "step >= 4"}, {"when": "step <= 2"}])
    sent = []

    class Client:
        def chat(self, msgs, tag="", **kw):
            sent.append((tag, [m["content"] for m in msgs]))
            return SimpleNamespace(content=json.dumps({
                "name": "open_top", "slot": "context_mgmt", "edit_type": "tool results", **next(replies),
                "hypothesis": "the runs move on from a result list without reading what it offers",
                "mechanism": "right after a search the next request lists the results not yet opened, by rank"}))
    cand = M.sig_design(Client(), "browsecomp_plus", sg, "l1e", tmp_path, rtr, tmp_path, _rows)
    tag, msgs = sent[0]
    prompt = msgs[0]
    assert tag == "b4:browsecomp_plus:oracledesign" and len(sent) == 2
    assert "the result at rank 2 is a document that holds the answer or its evidence" in prompt
    assert "t0 thought" in prompt and "t3 thought" in prompt  # half 0 shown
    assert "t1 thought" not in prompt and "t2 thought" not in prompt  # half 1 only checks `when`
    for leak in ("4001", "4011", "4021", "4031", "9001", "9002", TITLE):
        assert leak not in prompt
    assert "<id>" in prompt and "<title>" in prompt and "never opened it: 0 of 4" in prompt
    assert "in 0 of 2 such states of other training tasks (not shown)" in sent[1][1][-1]
    assert cand["oracle"] and cand["when"] == "step <= 2" and "reference" in cand["sig_block"]
    import hashlib  # A-0026: the log names the prompt (the saved file can be checked against it) and what was masked
    saved = (tmp_path / "l1e_design_prompt.txt").read_text(encoding="utf-8")
    assert cand["oracle_prompt"]["sha"] == hashlib.sha256(saved.encode("utf-8")).hexdigest()[:16]
    assert cand["oracle_prompt"]["ids_masked"] > 0 and cand["oracle_prompt"]["titles_masked"] > 0
    assert "`step <= 2`" in cand["sig_block"]
    # A-0025: where `when` holds, the share of calls with a reference document shown and not opened, against all calls
    late = _run(tmp_path, "t4", [("search", ["9"]), ("search", ["9"]), ("search", ["4041"]), ("finish", None)], False)
    M.ORACLE_GATE["refs"]["t4"] = {"gold": ["4041"], "evidence": []}
    p = M.oracle_precision(cand["when"], rtr + [late], _rows)
    assert p == {"holds": 10, "positive": 8, "precision": 0.8, "base": 0.9}
    assert M.oracle_precision("", rtr, _rows) is None


def test_build_refuses_an_oracle_design_whose_code_copies_a_result_title(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "ORACLE_GATE", {"refs": {"t0": {"gold": ["4021"], "evidence": []}},
                                           "seen": {"ids": {"9001"}, "titles": {TITLE.lower()}}})

    def implement(client, bench, cand, parent, dest, feedback="", shapes=None, history=""):
        f = dest / "variants" / cand["slot"] / f"{cand['vname']}.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f'SKIP = "{TITLE}"\n\n\ndef act(x):\n    return x != SKIP\n')
        return True, ""
    monkeypatch.setattr(M, "implement", implement)

    class Replayed(Exception):
        pass

    def run_diff(*a, **k):
        raise Replayed()
    monkeypatch.setattr(M.D, "run_diff", run_diff)
    linter = SimpleNamespace(ids=[], shingles=set())
    cand = {"id": "l1e", "slot": "context_mgmt", "vname": "l1e_x", "oracle": True}
    with pytest.raises(M.Reject) as e:
        M.build(None, "browsecomp_plus", "s", cand, tmp_path / "inc", [], tmp_path, linter, {"workers": 1}, tries=1)
    assert "generalisation gate: the code holds constants copied from the training runs' results" in str(e.value)
    assert TITLE not in str(e.value)  # the message names no value (it is logged)
    with pytest.raises(Replayed):  # the same code from another source passes on to the dry replay
        M.build(None, "browsecomp_plus", "s", {**cand, "oracle": False}, tmp_path / "inc", [], tmp_path, linter,
                {"workers": 1}, tries=1)


def test_the_placebo_moves_each_state_away_from_its_located_step_on_the_same_runs(tmp_path, monkeypatch):
    load = lambda p: json.loads(Path(p).read_text())["events"]  # noqa: E731
    long = [_run(tmp_path, f"t{i}", [("search", ["9001", f"40{i}1"])] + [("search", ["9"])] * 6 + [("finish", None)],
                 False) for i in range(4)]
    refs = {f"t{i}": {"gold": [f"40{i}1"], "evidence": []} for i in range(4)}
    short = _run(tmp_path, "t5", [("search", ["4051"]), ("finish", None)], False)
    refs["t5"] = {"gold": ["4051"], "evidence": []}
    cs = O.cases(long + [short], O.labels("browsecomp_plus", long + [short], refs, load), load)
    assert len(cs) == 5 and all(c["hurt"] == 1 for c in cs)
    pl = O.placebo(cs, load, seed="s1")
    assert len(pl) == 4  # the two-step run has no step away from its located one
    assert [c["src"]["trajectory_path"] for c in pl] == [c["src"]["trajectory_path"] for c in cs[:4]]
    assert all(c["placebo"] and c["hurt"] >= 3 and c["at"] == c["hurt"] and c["rank"] == 2 for c in pl)
    assert [c["at"] for c in O.placebo(cs, load, seed="s1")] == [c["at"] for c in pl]  # deterministic per seed
    monkeypatch.setattr(M, "ORACLE_GATE", {})
    monkeypatch.setattr(M.O, "refs", lambda b, ids, forbid=(): {t: refs[t] for t in ids})
    monkeypatch.setattr(M.O, "PLACEBO", True)
    tasks = {"train": ("s", ["t0", "t1", "t2", "t3"]), "val": ("s", []), "test": ("x", [])}
    sg, log = M.oracle_source("browsecomp_plus", tasks, long, None)
    assert log["placebo"] and log["cases"] == 4 and all(c["placebo"] for c in sg["cases"])
