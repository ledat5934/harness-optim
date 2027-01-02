"""B4 v15: residual signature boosting. The miner (statistics only) and the design step (one LLM call)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from baselines import b4_comp as M
from baselines import b4_signatures as S


def _row(step, budget=20, **kw):
    r = {k: 0 for k in M.STEP_FEATURES}
    r.update(step=step, step_frac=step / budget, steps_left=budget - step)
    r.update(kw)
    return r


def _info(i, ok, task=None, rows=None, commit_text="", instr="", commit=True):
    rows = rows or [_row(s) for s in range(1, 6)]
    return {"path": f"p{i}", "task": task or f"t{i % 12}", "ok": ok, "rows": rows, "commit": commit,
            "commit_text": commit_text, "said": "", "instr": set(S.WORD.findall(instr.lower()))}


def _tasks_in_both_halves(n=40):
    """Task ids spread over both halves of the split."""
    return [f"t{i}" for i in range(n)]


def test_split_half_replication_is_required():
    ts = _tasks_in_both_halves()
    h0 = [t for t in ts if S._half(t) == 0]
    h1 = [t for t in ts if S._half(t) == 1]
    # flagged failures only in half 0: overall strong, but it does not replicate
    infos = [_info(i, False, task=h0[i % len(h0)]) for i in range(8)]
    infos += [_info(100 + i, i % 2 == 0, task=(h0 + h1)[i % 30]) for i in range(30)]
    flags = [i < 8 for i in range(len(infos))]
    st = S.stats(flags, infos)
    assert st["flagged"] == 8 and st["fail_flagged"] == 1.0 and not st["admitted"]
    infos2 = [_info(i, False, task=(h0[i // 2] if i % 2 else h1[i // 2])) for i in range(8)] + infos[8:]
    assert S.stats(flags, infos2)["admitted"]


def test_step_state_finds_a_repeated_result_and_skips_what_holds_everywhere():
    ts = _tasks_in_both_halves()
    infos = []
    for i in range(12):  # stuck runs: a result seen again at step 3, then failed
        rows = [_row(s, dup_result=int(s == 3), new_tool=0) for s in range(1, 8)]
        infos.append(_info(i, False, task=ts[i], rows=rows))
    for i in range(24):
        rows = [_row(s, new_tool=0) for s in range(1, 8)]
        infos.append(_info(50 + i, i % 3 != 0, task=ts[12 + i % 28], rows=rows))
    sigs = S.step_state(infos, M.STEP_FEATURES, finish=True)
    whens = {x["when"] for x in sigs}
    assert "dup_result == 1" in whens
    assert not any(w.startswith("new_tool") for w in whens)  # holds in every run: separates nothing
    dup = next(x for x in sigs if x["when"] == "dup_result == 1")
    assert dup["stats"]["actionable"] == 1.0 and len(dup["runs"]) == 12


def test_a_signature_only_at_the_last_step_is_not_actionable():
    ts = _tasks_in_both_halves()
    infos = []
    for i in range(12):
        rows = [_row(s, budget=6, is_error=int(s == 6)) for s in range(1, 7)]  # error at the very last step
        infos.append(_info(i, False, task=ts[i], rows=rows))
    infos += [_info(50 + i, i % 3 != 0, task=ts[12 + i % 28], rows=[_row(s, budget=6) for s in range(1, 7)])
              for i in range(24)]
    assert not any("is_error" in x["when"] for x in S.step_state(infos, M.STEP_FEATURES, finish=True))


def test_self_report_learns_the_widest_threshold_and_its_code_agrees():
    ts = _tasks_in_both_halves()
    infos = [_info(i, False, task=ts[i], commit_text=f"Answer: x\nConfidence: {5 + 3 * i}%") for i in range(12)]
    infos += [_info(50 + i, i % 4 != 0, task=ts[12 + i % 28], commit_text=f"Answer: y\nConfidence: {80 + i % 15}%")
              for i in range(24)]
    sigs = S.self_report(infos)
    low = [x for x in sigs if "<" in x["text"]]
    assert len(low) == 1 and "confidence" in low[0]["text"]
    th = int(low[0]["text"].rsplit("<", 1)[1])
    assert 40 <= th <= 80  # every stated value below it failed, the confident ones are above it
    ns: dict = {}
    exec(low[0]["code"], ns)  # noqa: S102 - the generated reference code
    for x in infos:
        assert ns["signature_holds"](x["commit_text"]) == (x["path"] in low[0]["runs"])


def test_wording_learns_a_lexicon_without_task_words_or_function_words():
    ts = _tasks_in_both_halves()
    infos = [_info(i, False, task=ts[i], commit_text="I could not determine the value from the results",
                   instr="Find the value of the gizmo") for i in range(14)]
    infos += [_info(50 + i, i % 4 != 0, task=ts[14 + i % 26], commit_text="The value is 42, confirmed by two results",
                    instr="Find the value of the gizmo") for i in range(26)]
    sigs = S.wording(infos)
    assert len(sigs) == 1
    lex = sigs[0]["lexicon"]
    assert any("could" in w or "determine" in w for w in lex)
    assert not any("value" in w.split() for w in lex)  # a word of the task's own text
    assert "the" not in lex and "from the" not in lex
    ns: dict = {}
    exec(sigs[0]["code"], ns)  # noqa: S102
    for x in infos:
        assert ns["signature_holds"](x["commit_text"]) == (x["path"] in sigs[0]["runs"])


def test_mine_merges_signatures_of_the_same_failures():
    ts = _tasks_in_both_halves()
    infos = []
    for i in range(12):
        rows = [_row(s, dup_result=int(s == 3), same_tool_run=int(s == 3) * 5) for s in range(1, 8)]
        infos.append(_info(i, False, task=ts[i], rows=rows, commit_text="unable to finish"))
    for i in range(24):
        infos.append(_info(50 + i, i % 3 != 0, task=ts[12 + i % 28], rows=[_row(s) for s in range(1, 8)],
                           commit_text="done and checked"))
    res = S.mine(infos, M.STEP_FEATURES, finish=True, k=5)
    assert res["admitted"] >= 2
    assert len(res["kept"]) == 1  # all flag the same twelve failed runs


# ---- the design step and the implementer's prompt

class _Client:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def chat(self, msgs, **kw):
        self.prompts.append(msgs[0]["content"])
        return SimpleNamespace(content=self.reply)


def _saved(tmp, i, ok):
    p = tmp / f"r{i}.json"
    ev = [{"type": "task", "instruction": "do it", "max_steps": 10}, {"type": "llm", "content": "go"},
          {"type": "step", "n": 1, "tool": "finish", "args": {"answer": "could not"}, "observation": "ok"}]
    p.write_text(json.dumps({"events": ev, "outcome": {"stopped": "finish"}}))
    return {"trajectory_path": str(p), "task_id": f"t{i % 3}", "success": ok}


def test_design_returns_a_buildable_candidate_with_the_signature(tmp_path):
    recs = [_saved(tmp_path, i, i % 2 == 0) for i in range(6)]
    sg = {"family": "wording", "when": "", "text": "the commit uses one of these words: \"could not\"",
          "code": "def signature_holds(commit_text):\n    return 'could not' in commit_text\n",
          "stats": {"flagged": 3, "tasks": 3, "fail_flagged": 1.0, "fail_plain": 0.2, "actionable": 1.0},
          "runs": [r["trajectory_path"] for r in recs if not r["success"]]}
    reply = json.dumps({"name": "Retry Gap", "slot": "verifier", "edit_type": "acceptance",
                        "hypothesis": "runs that commit admitting a gap fail because the gap is never filled",
                        "mechanism": "refuse such a commit once and ask which requirement is missing and how to get it"})
    cl = _Client(reply)
    root = M.C.H0_ROOT
    cand = M.sig_design(cl, "b", sg, "s1a", root, recs, tmp_path, lambda p: [])
    assert cand["slot"] == "verifier" and cand["vname"] == "s1a_retry_gap" and cand["edit_type"] == "acceptance"
    assert "could not" in cand["sig_block"] and "Reference code" in cand["sig_block"]
    assert "Failed run 1" in cl.prompts[0] and "successful run of the same task" in cl.prompts[0]
    bad = _Client(json.dumps({"name": "x", "slot": "memory", "edit_type": "control", "hypothesis": "h" * 30,
                              "mechanism": "m" * 30}))
    try:
        M.sig_design(bad, "b", sg, "s1b", root, recs, tmp_path, lambda p: [])
        raise AssertionError("a slot outside the editable ones must be refused")
    except ValueError:
        pass


def test_implementer_sees_the_signature_without_a_measured_precondition(tmp_path):
    seen = []

    class _C:
        def chat(self, msgs, **kw):
            seen.append(msgs[0]["content"])
            return SimpleNamespace(content="no file")

    cand = {"id": "s1a", "slot": "verifier", "vname": "s1a_x", "hypothesis": "h" * 30, "mechanism": "m" * 30,
            "behaviour": "b", "direction": "down", "when": "", "sig_block": "failure signature the edit responds to: X.\n"}
    ok, why = M.implement(_C(), "b", cand, M.C.H0_ROOT, tmp_path / "s1a_a0")
    assert not ok and "failure signature the edit responds to: X." in seen[0]


# ---- leave-one-out backfitting: every piece must earn its place

def test_layers_and_removal_of_a_wrapper_chain_and_lessons():
    b = {"verifier": {"name": "control_min_steps_finish",
                      "config": {"min_step": 13, "base": "c5_x", "base_config": {}}},
         "agent_loop": {"name": "c6_y", "config": {}},
         "context_mgmt": {"name": "default", "config": {"extra_system": "lessons"}}}
    ls = M.harness_layers(b)
    assert set(ls) == {("verifier", 0), ("verifier", 1), ("agent_loop", 0), ("context_mgmt", -1)}
    assert M.without_layer(b, "verifier", 0)["verifier"] == {"name": "c5_x", "config": {}}
    w1 = M.without_layer(b, "verifier", 1)["verifier"]
    assert w1 == {"name": "control_min_steps_finish", "config": {"min_step": 13, "base": "default", "base_config": {}}}
    assert "agent_loop" not in M.without_layer(b, "agent_loop", 0)  # back to H0's selection
    assert "context_mgmt" not in M.without_layer(b, "context_mgmt", -1)
    assert M.layer_name(b, "verifier", 1) == "verifier:c5_x" and M.layer_name(b, "context_mgmt", -1).endswith("text")
    assert b["verifier"]["config"]["base"] == "c5_x"  # the input is not changed


def test_removing_a_variant_keeps_the_lessons_of_its_slot():
    b = {"context_mgmt": {"name": "c3_z", "config": {"extra_system": "lessons", "keep": 4}}}
    assert set(M.harness_layers(b)) == {("context_mgmt", -1), ("context_mgmt", 0)}
    assert M.without_layer(b, "context_mgmt", 0)["context_mgmt"] == {"name": "default",
                                                                     "config": {"extra_system": "lessons"}}


def test_backfit_drops_a_piece_that_does_not_help(tmp_path, monkeypatch):
    inc = tmp_path / "inc"
    M.C.new_candidate(inc, M.C.H0_ROOT)
    (inc / "bundle.json").write_text(json.dumps({"verifier": {"name": "control_min_steps_finish",
                                                              "config": {"min_step": 5, "base": "default",
                                                                         "base_config": {}}}}))
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    monkeypatch.setattr(M.X, "DENSE", False)

    def runs(rate):
        return [{"task_id": f"t{i}", "success": i < rate * 20} for i in range(20)]

    def fake_roll(bench, split, ids, root, client, out, cfg, k, cid, fresh=""):
        b = json.loads((Path(root) / "bundle.json").read_text())
        return runs(0.6 if not b else 0.5)  # without the rule it does better

    monkeypatch.setattr(M, "_roll", fake_roll)
    root, log = M.backfit("b", "val", ["t"], inc, None, tmp_path, None, {"workers": 1}, 2, "inc")
    assert json.loads((root / "bundle.json").read_text()) == {}
    assert log["passes"][0]["dropped"] == "verifier:control_min_steps_finish"
    assert log["passes"][0]["fresh"] == {"score": 0.5, "solve": 0.5, "n": 40}
    # a piece that helps stays
    def helps(bench, split, ids, root, client, out, cfg, k, cid, fresh=""):
        b = json.loads((Path(root) / "bundle.json").read_text())
        return runs(0.4 if not b else 0.5)
    monkeypatch.setattr(M, "_roll", helps)
    root2, log2 = M.backfit("b", "val", ["t"], inc, None, tmp_path, None, {"workers": 1}, 2, "inc")
    assert root2 == inc and "dropped" not in log2["passes"][0]


# ---------------------------------------------------------------- v17: portfolio, screen, race, stack
def _rate_roll(rates, calls):
    def roll(bench, split, ids, root, client, out, cfg, k, cid, fresh=""):
        calls.append((cid, k, fresh))
        r = rates[cid] if not fresh else rates["ref"]
        r = r[k] if isinstance(r, list) else r
        return [{"task_id": t, "success": i < round(r * len(ids))} for i, t in enumerate(ids)]
    return roll


def test_race_halves_the_field_each_roll_and_runs_the_survivor_to_full_strength(monkeypatch):
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "RACE", True)
    calls = []
    rates = {"a": 0.5, "b": 0.3, "c": 0.6, "d": 0.2, "ref": 0.4}
    monkeypatch.setattr(M, "_roll", _rate_roll(rates, calls))
    ids = [f"v{i}" for i in range(10)]
    rr = M.race("toy", "val", ids, [(c, Path(c)) for c in "abcd"], None, None, {"workers": 1}, 3,
                ref=("inc", Path("inc")), keep=0.5)
    rows = rr["rows"]
    assert rows["b"]["out_at"] == 1 and rows["d"]["out_at"] == 1 and rows["b"]["rolls"] == 1
    assert rows["c"]["rolls"] == 3 and rows["c"]["out_at"] is None  # the leader runs every roll
    assert rows["a"]["out_at"] == 2  # cut after roll 2 (0.5 against 0.6: more than one run behind)
    assert rr["order"][0] == "c" and set(rr["ref"]) == {1, 2, 3} and rr["ref"][3][2] == 30
    assert sum(1 for c, k, f in calls if f) == 3  # the reference runs every roll
    assert len([1 for c, k, f in calls if not f]) == 4 + 2 + 1  # 7 contender rolls instead of 12


def test_race_keeps_a_contender_within_one_run_of_the_leader(monkeypatch):
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "RACE", True)
    rates = {"a": 0.5, "b": 0.4, "c": 0.0, "ref": 0.4}
    monkeypatch.setattr(M, "_roll", _rate_roll(rates, []))
    rr = M.race("toy", "val", [f"v{i}" for i in range(10)], [(c, Path(c)) for c in "abc"], None, None,
                {"workers": 1}, 2, keep=0.3)
    assert rr["rows"]["b"]["out_at"] is None and rr["rows"]["c"]["out_at"] == 1 and rr["ref"] == {}


def test_race_rounds_the_reference_as_its_rows_so_a_tie_is_a_tie(monkeypatch):
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "RACE", True)
    rates = {"a": 7 / 9, "ref": 7 / 9}  # 0.7777...: rounded on one side only, a tie would read as fewer solves
    monkeypatch.setattr(M, "_roll", _rate_roll(rates, []))
    rr = M.race("toy", "val", [f"v{i}" for i in range(9)], [("a", Path("a"))], None, None, {"workers": 1}, 1,
                ref=("inc", Path("inc")))
    assert rr["rows"]["a"]["solve"] == rr["ref"][1][1] and not rr["rows"]["a"]["solve"] < rr["ref"][1][1]


def test_without_racing_every_contender_runs_every_roll(monkeypatch):
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "RACE", False)
    rates = {"a": 0.9, "b": 0.0, "ref": 0.4}
    monkeypatch.setattr(M, "_roll", _rate_roll(rates, []))
    rr = M.race("toy", "val", ["v0", "v1"], [("a", Path("a")), ("b", Path("b"))], None, None, {"workers": 1}, 3)
    assert all(x["rolls"] == 3 and x["out_at"] is None for x in rr["rows"].values())


def test_a_later_design_is_shown_the_earlier_ones_and_asked_to_differ(tmp_path, monkeypatch):
    sent = []

    class Client:
        def chat(self, msgs, tag="", **kw):
            sent.append((tag, msgs[0]["content"]))
            return type("R", (), {"content": json.dumps({
                "name": "alt", "slot": "context_mgmt", "edit_type": "control",
                "hypothesis": "the agent stops before it has checked anything at all",
                "mechanism": "when the condition holds, the next request carries a short note on what is left"})})()
    monkeypatch.setattr(M.S, "design_prompt", lambda *a, **k: "BASE PROMPT")
    monkeypatch.setattr(M, "sig_excerpts", lambda *a, **k: "")
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")
    sg = {"text": "a signature", "when": "", "runs": [], "code": "", "stats": {}}
    recs = [{"trajectory_path": "p", "success": False, "task_id": "t"}]
    first = M.sig_design(Client(), "toy", sg, "l1a", tmp_path, recs, tmp_path, None)
    assert sent[-1] == ("b4:toy:sigdesign", "BASE PROMPT")
    second = M.sig_design(Client(), "toy", sg, "l1a2", tmp_path, recs, tmp_path, None, prior=[first])
    tag, text = sent[-1]
    assert tag == "b4:toy:sigdesign_alt" and text.startswith("BASE PROMPT") and "works differently" in text
    assert "slot context_mgmt, control: when the condition holds" in text and second["id"] == "l1a2"


def test_screen_forks_flagged_failures_first_and_passes_on_net_wins(tmp_path, monkeypatch):
    rtr = [{"trajectory_path": f"f{i}", "success": False, "task_id": f"t{i}"} for i in range(10)] + \
          [{"trajectory_path": f"s{i}", "success": True, "task_id": f"u{i}"} for i in range(10)]
    dry = [{"branched": True} for _ in rtr]
    seen = []

    def fake_diff(bench, split, srcs, root, src_root, client, tag, out, cache, k=0, workers=1, label=None, dry=False):
        seen.extend(srcs)
        return [{"fork_of": x["trajectory_path"], "src_success": x["success"], "branched": True,
                 "success": x["trajectory_path"] in ("f7", "f8", "s0")} for x in srcs]
    monkeypatch.setattr(M.D, "run_diff", fake_diff)
    monkeypatch.setattr(M, "otally", lambda recs: {"W": sum(r["success"] and not r["src_success"] for r in recs),
                                                   "L": sum(r["src_success"] and not r["success"] for r in recs)})
    monkeypatch.setattr(M, "SIG_SCREEN", 6)
    monkeypatch.setattr(M, "SCREEN_CTRL", False)  # the v17 screen; v19's controlled one: tests/test_b4_mcv.py
    monkeypatch.setattr(M, "ref_cache", lambda *a: tmp_path)
    sg = {"runs": ["f7", "f8", "f9"]}
    x = M.sig_screen("toy", "train", {"id": "l1a"}, {"root": tmp_path / "r", "dry": dry}, tmp_path, rtr, sg, None,
                     None, {"workers": 1})
    fails = [s["trajectory_path"] for s in seen if not s["success"]]
    assert x["forks"] == 6 and x["failed"] == 4 and x["solved"] == 2
    assert set(fails[:3]) == {"f7", "f8", "f9"}  # the runs the signature flags are forked first
    assert x["W"] == 2 and x["pass"] == (x["W"] > x["L"])


def test_stack_puts_winners_of_different_slots_together_and_skips_a_taken_slot(tmp_path, monkeypatch):
    inc = tmp_path / "inc"
    M.C.new_candidate(inc, M.C.H0_ROOT)
    monkeypatch.setattr(M.C, "static_gate", lambda root: (True, ""))
    roots = {}
    for cid, slot in (("l1a", "agent_loop"), ("l1b", "verifier"), ("l1c", "agent_loop")):
        r = tmp_path / cid
        M.C.new_candidate(r, inc)
        (r / "variants" / slot).mkdir(parents=True, exist_ok=True)
        (r / "variants" / slot / f"{cid}_x.py").write_text("X = 1\n")
        (r / "bundle.json").write_text(json.dumps({slot: {"name": f"{cid}_x", "config": {}}}))
        roots[cid] = ({"id": cid, "slot": slot, "vname": f"{cid}_x"}, r)
    root, ids = M.stack_root(tmp_path, [roots["l1a"], roots["l1b"], roots["l1c"]], inc)
    assert ids == ["l1a", "l1b"]
    b = json.loads((root / "bundle.json").read_text())
    assert b["agent_loop"]["name"] == "l1a_x" and b["verifier"]["name"] == "l1b_x"


# ---------------------------------------------------------------- v16: length proxies and lineage-pooled residuals
def test_a_count_that_never_resets_is_a_length_proxy():
    infos = []
    for i in range(20):
        n = 4 + i % 9
        rows = [_row(s, since_error=s, dup_result=int(s == 2), result_chars=(37 * s + 11 * i) % 50) for s in
                range(1, n + 1)]
        infos.append(_info(i, i % 2 == 0, rows=rows))
    signs = S.length_signs(infos, M.STEP_FEATURES)
    assert signs["step"] == 1 and signs["steps_left"] == -1 and signs["since_error"] == 1
    assert "dup_result" not in signs and "result_chars" not in signs  # binary / unrelated to the step number


def test_long_runs_are_not_a_signature_but_an_early_finish_is():
    ts = _tasks_in_both_halves()
    infos = []
    for i in range(12):  # long runs that fail: "the run went on" flags them all, and no component can help
        rows = [_row(s, since_error=s) for s in range(1, 19)]
        infos.append(_info(i, False, task=ts[i], rows=rows))
    for i in range(12):  # early finishes that fail: a component can keep them going
        rows = [_row(s, since_error=s) for s in range(1, 4)]
        infos.append(_info(20 + i, False, task=ts[12 + i], rows=rows))
    for i in range(24):
        rows = [_row(s, since_error=s) for s in range(1, 10)]
        infos.append(_info(50 + i, i % 4 != 0, task=ts[(24 + i) % 40], rows=rows))
    whens = {x["when"] for x in S.step_state(infos, M.STEP_FEATURES, finish=True)}
    assert not any(w.startswith(("since_error", "step ", "step_frac")) for w in whens)  # no "any step" length rule
    late = ("step >=", "step_frac >=", "since_error >=", "history_chars >=", "steps_left <=")
    assert not any(x in w for w in whens for x in late)  # nor "it ended late"
    assert {"is_finish == 1 and step <= 3", "is_finish == 1 and steps_left >= 17"} <= whens  # "it ended early" is kept


def test_mine_keeps_only_signatures_the_current_harness_still_has():
    ts = _tasks_in_both_halves()
    old = [_info(i, False, task=ts[i], commit_text="I could not determine it") for i in range(12)]  # an ancestor
    old += [_info(20 + i, i % 3 != 0, task=ts[(12 + i) % 40], commit_text="the answer is x") for i in range(24)]
    res = S.mine(old, M.STEP_FEATURES, True, k=5)
    assert res["kept"] and res["kept"][0]["family"] == "wording"
    cur = {f"p{i}" for i in range(20, 44) if (i - 20) % 3 == 0}  # the current harness's failures: never give-up words
    res2 = S.mine(old, M.STEP_FEATURES, True, k=5, current=cur)
    assert all(x["family"] != "wording" for x in res2["kept"]) and res2["gone"] >= 1
    still = cur | {"p0"}
    res3 = S.mine(old, M.STEP_FEATURES, True, k=5, current=still)
    w = next(x for x in res3["kept"] if x["family"] == "wording")
    assert w["stats"]["current_failed_flagged"] == 1


def test_design_prompt_says_where_the_runs_come_from():
    sig = {"text": "t", "when": "dup_result == 1", "code": "",
           "stats": {"flagged": 9, "tasks": 5, "fail_flagged": 0.9, "fail_plain": 0.2, "actionable": 1.0,
                     "current_failed_flagged": 3}}
    p = S.design_prompt(sig, 250, 48, "x", "tree", ["finish"], "kinds", ["agent_loop"], "defs",
                        source="of the current harness and of the harnesses it was built from")
    assert "built from" in p and "3 failed runs of the current harness" in p
    p2 = S.design_prompt({**sig, "stats": {k: v for k, v in sig["stats"].items() if k != "current_failed_flagged"}},
                         100, 20, "x", "tree", ["finish"], "kinds", ["agent_loop"], "defs")
    assert "CURRENT harness" in p2 and "failed runs of the current harness" not in p2
