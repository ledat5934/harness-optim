"""B4_CONFINE (I-14): a signature response is measured, on its build's dry replay, against where its trigger holds."""
import json
from pathlib import Path

from baselines import b4_comp as M
from baselines import b4_fec as F


def _traj(tmp, name, steps, max_steps=10, checks=0):
    ev = [{"type": "task", "instruction": "q", "max_steps": max_steps}]
    for i, (tool, args, obs) in enumerate(steps):
        ev += [{"type": "llm", "content": "t", "tool_calls": [1], "step": i}]
        ev += [{"type": "llm", "content": "", "check": True}] * checks  # auxiliary calls are not agent calls
        ev += [{"type": "step", "n": i + 1, "tool": tool, "args": args, "observation": obs}]
    p = tmp / f"{name}.json"
    p.write_text(json.dumps({"events": ev}))
    return str(p)


def _runs(tmp):
    """Four saved runs: two end with a hedged answer, one repeats a call at step 2, one is plain."""
    a = _traj(tmp, "a", [("look", {"q": "x"}, "r" * 50), ("look", {"q": "y"}, "s" * 50),
                         ("done", {"answer": "I could not determine it"}, "ok")], checks=1)
    b = _traj(tmp, "b", [("look", {"q": "x"}, "r" * 50), ("look", {"q": "x"}, "r" * 50),
                         ("done", {"answer": "unknown"}, "ok")])
    c = _traj(tmp, "c", [("look", {"q": "z"}, "t" * 900), ("done", {"answer": "Paris"}, "ok")])
    d = _traj(tmp, "d", [("look", {"q": "w"}, "u" * 90), ("read", {"id": 1}, "v" * 10),
                         ("done", {"answer": "Rome"}, "ok")])
    return [{"trajectory_path": p, "success": ok, "task_id": str(i)}
            for i, (p, ok) in enumerate(((a, False), (b, False), (c, True), (d, True)))]


def _events(p):
    return json.loads(Path(p).read_text())["events"]


def test_steps_before_counts_executed_actions_before_each_agent_call(tmp_path):
    recs = _runs(tmp_path)
    assert F.steps_before(_events(recs[0]["trajectory_path"])) == [0, 1, 2, 3]  # check calls are skipped
    assert F.steps_before(_events(recs[2]["trajectory_path"])) == [0, 1, 2]
    x = {"fork_of": recs[0]["trajectory_path"]}
    assert F.change_step({**x, "fork_call": 0}, _events) == 0
    assert F.change_step({**x, "fork_call": 2}, _events) == 2
    assert F.change_step({**x, "fork_call": 9}, _events) == 3  # past the last saved response
    assert F.change_step({**x, "fork_call": None}, _events) == 3  # no divergent request: after the last action


def test_trigger_steps_from_a_precondition_and_from_an_end_call_signature(tmp_path):
    recs = _runs(tmp_path)
    rows = lambda p: M.step_rows(p, "done")  # noqa: E731
    a, b, c, d = (x["trajectory_path"] for x in recs)
    assert M.trigger_steps({"when": "is_repeat == 1"}, {}, recs, rows) == {b: 2}
    assert M.trigger_steps({"when": "is_finish and answer_hedged"}, {}, recs, rows) == {a: 3, b: 3}
    sg = {"family": "wording", "code": "def flagged(args): ...", "runs": [a, b, "elsewhere"]}
    assert M.trigger_steps({"when": ""}, sg, recs, rows) == {a: 3, b: 3}  # the call that ends the run
    assert M.trigger_steps({"when": ""}, {"family": "decisive", "code": None, "runs": [a]}, recs, rows) is None


def _dry(recs, touched: dict):
    """Dry-replay records: `touched` maps a run's index to the agent call where the replay first changed it."""
    return [{"fork_of": x["trajectory_path"], "src_success": x["success"], "branched": i in touched,
             "fork_call": touched.get(i), "n_saved": 3, "terminal": False, "fork_view": f"view {i}"}
            for i, x in enumerate(recs)]


def test_confine_sorts_the_changed_runs_by_where_the_trigger_holds(tmp_path):
    recs = _runs(tmp_path)
    a, b, c, d = (x["trajectory_path"] for x in recs)
    trig = {a: 3, b: 3}  # a hedged answer at the call that ends the run
    wide = F.confine(_dry(recs, {0: 0, 1: 2, 2: 0, 3: 1}), recs, trig, _events)
    assert (wide["target"], wide["touched"], wide["hit"]) == (2, 4, 2)
    assert (wide["inside"], wide["early"], wide["outside"]) == (0, 2, 2)
    assert wide["precision"] == 0.0 and wide["recall"] == 1.0
    assert [e["first"] for e in wide["examples"]] == [None, None]  # runs outside come first
    narrow = F.confine(_dry(recs, {0: 3, 1: None}), recs, trig, _events)
    assert (narrow["inside"], narrow["early"], narrow["outside"], narrow["precision"]) == (2, 0, 0, 1.0)
    unfaithful = _dry(recs, {0: 3, 2: 0})
    unfaithful[2]["unfaithful"] = True  # a run that cannot be replayed is in no count
    u = F.confine(unfaithful, recs, trig, _events)
    assert (u["n"], u["touched"], u["outside"], u["precision"]) == (3, 1, 0, 1.0)
    assert F.confine(_dry(recs, {}), recs, trig, _events)["precision"] == 1.0  # nothing changed: nothing outside


def test_an_edit_acting_beyond_its_trigger_is_sent_back(tmp_path, monkeypatch):
    recs = _runs(tmp_path)
    a, b, c, d = (x["trajectory_path"] for x in recs)
    w = {"runs": 2, "n_runs": 4, "steps": 2, "n_steps": 11, "in_failed": 1.0, "in_success": 0.0, "first_step": 3}
    cand = {"when": "is_finish and answer_hedged", "when_obs": w}
    cf = F.confine(_dry(recs, {0: 0, 1: 2, 2: 0, 3: 1}), recs, {a: 3, b: 3}, _events)
    monkeypatch.setattr(M, "CONFINE", False)
    assert M.confine_gap(cand, cf) == ""  # off by default
    monkeypatch.setattr(M, "CONFINE", True)
    why = M.confine_gap(cand, cf)
    assert "changed 4 of 4 saved runs" in why and "holds in 2 of them" in why and "in 2 of the changed runs" in why
    assert "2 more the first change comes before" in why and "answer_hedged: " in why and "view 2" in why
    assert "never holds" in why
    narrow = F.confine(_dry(recs, {0: 3, 1: 3}), recs, {a: 3, b: 3}, _events)
    assert M.confine_gap(cand, narrow) == "" and M.confine_gap(cand, None) == ""
    end = M.confine_gap({"when": ""}, cf)  # an end-call signature: the reference code is the trigger
    assert "the call that ends the run" in end
    # a build confined to its trigger ranks first, then by the runs it changes inside it
    rank = lambda cf: M.build_rank({"map": {"touched": cf["touched"]}, "confine": cf})  # noqa: E731
    assert rank(narrow) > rank(cf)
    monkeypatch.setattr(M, "CONFINE", False)
    assert rank(cf) > rank(narrow)  # without CONFINE: the widest build, as before


def test_build_asks_for_a_confined_rewrite_and_keeps_it(tmp_path, monkeypatch):
    recs = _runs(tmp_path)
    a, b, c, d = (x["trajectory_path"] for x in recs)
    plans = [{0: 0, 1: 0, 2: 0, 3: 0}, {0: 3, 1: 3}]  # attempt 0 acts from the first call; attempt 1 at the end
    seen = []

    def implement(client, bench, cand, inc_root, root, feedback, shapes, history):
        seen.append(feedback)
        f = Path(root) / "variants" / cand["slot"] / f"{cand['vname']}.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("X = 1\n")
        return True, ""

    calls = iter(plans * 3)
    monkeypatch.setattr(M, "implement", implement)
    monkeypatch.setattr(M, "lint_code", lambda *a, **k: "")
    monkeypatch.setattr(M, "ref_cache", lambda *a, **k: tmp_path)
    monkeypatch.setattr(M.D, "run_diff", lambda *a, **k: _dry(recs, next(calls)))
    monkeypatch.setattr(M.X, "CRITIC", False)
    inc = tmp_path / "inc"
    (inc / "variants").mkdir(parents=True)
    cand = {"id": "s1a", "slot": "verifier", "vname": "s1a_check", "when": "", "trigger": {a: 3, b: 3}}
    cfg = {"workers": 1}
    monkeypatch.setattr(M, "CONFINE", True)
    got = M.build(None, "bench", "train", cand, inc, recs, tmp_path / "ws", None, cfg)
    assert got["attempts"] == 2 and got["confine"]["precision"] == 1.0
    assert "acts beyond the situation" in seen[1] and "Your previous file" in seen[1]
    monkeypatch.setattr(M, "CONFINE", False)
    calls = iter(plans * 3)
    got = M.build(None, "bench", "train", {**cand, "id": "s1b"}, inc, recs, tmp_path / "ws", None, cfg)
    assert got["attempts"] == 1 and "confine" not in got  # off: the first build that passes every gate


# ---------------------------------------------------------------- B4_FEC / B4_FP_GATE in the signature stage
def _val_runs(tmp, n=10):
    out = []
    for i in range(n):
        p = _traj(tmp, f"v{i}", [("look", {"q": str(i)}, "r" * 40), ("look", {"q": "z"}, "s" * 40),
                                 ("done", {"answer": "x"}, "ok")])
        out.append({"trajectory_path": p, "success": i % 2 == 0, "task_id": str(i % 5)})
    return out


def _fake_diff(srcs_all, plan):
    """b4_diff.run_diff stand-in. plan: root name -> (indices of the saved runs it changes, outcome of its forks)."""
    idx = {x["trajectory_path"]: i for i, x in enumerate(srcs_all)}

    def run_diff(bench, split, srcs, root, src_root, client, tag, out, cache, k=0, workers=4, label=None, dry=False):
        name = Path(root).name
        recs = []
        for s in srcs:
            i, p = idx[s["trajectory_path"]], s["trajectory_path"]
            base = {"fork_of": p, "src_success": s["success"], "task_id": s["task_id"], "root": str(root), "k": k,
                    "n_saved": 3, "error": None}
            if s.get("fork_at") is not None:  # the current harness resampled at the call: as the saved run went
                recs.append({**base, "branched": True, "live": True, "terminal": False, "fork_call": s["fork_at"],
                             "success": s["success"]})
                continue
            hit, win = plan[name]
            b = i in hit
            rec = {**base, "branched": b, "live": b, "terminal": False, "fork_call": 1 if b else None}
            if not dry:
                rec["success"] = win if b else s["success"]
            recs.append(rec)
        return recs
    return run_diff


def test_fec_judges_narrow_responses_on_the_gate_replays_and_leaves_wide_ones_to_the_race(tmp_path, monkeypatch):
    srcs = _val_runs(tmp_path)
    plan = {"silent": ([], False), "narrow": ([1, 3, 5], True), "wide": (list(range(8)), True)}
    calls = []
    fake = _fake_diff(srcs, plan)

    def counting(*a, **k):
        calls.append(k.get("dry", False))
        return fake(*a, **k)
    monkeypatch.setattr(M.D, "run_diff", counting)
    monkeypatch.setattr(M, "ref_cache", lambda *a, **k: tmp_path)
    monkeypatch.setattr(M.X, "DENSE", False)
    built = [({"id": n}, {"root": tmp_path / n}, 0) for n in plan]
    drys = {}
    kept, log = M.fp_gate("bench", "val", ["0"], built, tmp_path / "inc", None, None, {"workers": 1}, srcs=srcs,
                          drys=drys)
    assert [b[0]["id"] for b in kept] == ["narrow", "wide"] and not log["silent"]["raced"]
    assert sorted(drys) == ["narrow", "silent", "wide"] and calls.count(True) == 3
    cont = [(b[0]["id"], b[1]["root"]) for b in kept]
    fe = M.fec_judge("bench", "val", srcs, cont, tmp_path / "inc", None, None, {"workers": 1}, drys=drys)
    assert calls.count(True) == 3  # the gate's replays are reused: no second dry replay
    assert fe["sel"]["judged"] == ["narrow"] and "wide" not in fe["rows"]
    row, est = fe["rows"]["narrow"], fe["log"]["narrow"]["est"]
    # three failed saved runs turned into successes by every fork; control = (saved 0 + resample 0) / 2
    assert est["delta_runs"] == 3.0 and est["n"] == 10 and est["W"] == 3 and est["L"] == 0
    assert row["base"] == (0.5, 0.5) and row["score"] == 0.8 and row["fec"] and 0 < row["need"] < 0.3
    assert fe["sel"]["passed"] == ["narrow"]
    assert fe["log"]["narrow"]["forks"] == 2 * 3 and fe["log"]["narrow"]["controls"] == 3
    assert fe["log"]["wide"]["map"]["share"] == 0.8 and "est" not in fe["log"]["wide"]
    alone = M.fec_judge("bench", "val", srcs, [("silent", tmp_path / "silent")], tmp_path / "inc", None, None,
                        {"workers": 1})  # without the gate: judged, exactly zero, can never win
    assert alone["rows"]["silent"]["score"] == 0.5 and alone["rows"]["silent"]["need"] == 0.0


def test_fec_harmful_narrow_response_is_not_selected(tmp_path, monkeypatch):
    srcs = _val_runs(tmp_path)
    plan = {"harm": ([0, 2, 4], False)}  # breaks three solved runs
    monkeypatch.setattr(M.D, "run_diff", _fake_diff(srcs, plan))
    monkeypatch.setattr(M, "ref_cache", lambda *a, **k: tmp_path)
    monkeypatch.setattr(M.X, "DENSE", False)
    fe = M.fec_judge("bench", "val", srcs, [("harm", tmp_path / "harm")], tmp_path / "inc", None, None,
                     {"workers": 1})
    assert fe["sel"]["judged"] == ["harm"] and fe["sel"]["passed"] == []
    assert fe["log"]["harm"]["est"]["delta_runs"] == -3.0 and fe["rows"]["harm"]["score"] == 0.2


def test_val_saved_keeps_one_record_per_existing_trajectory(tmp_path, monkeypatch):
    srcs = _val_runs(tmp_path, 4)
    gone = {"trajectory_path": str(tmp_path / "missing.json"), "success": True, "task_id": "9"}
    monkeypatch.setattr(M.NC, "saved_runs", lambda *a, **k: srcs[:3] + [gone])
    got = M.val_saved(None, tmp_path, "val", ["0", "1"], extra=srcs[2:] + [{**srcs[0], "error": "x"}])
    assert [x["trajectory_path"] for x in got] == [x["trajectory_path"] for x in srcs]


def test_fec_budget_judges_a_wide_response_whose_forks_cost_no_more_than_its_race(tmp_path, monkeypatch):
    srcs = _val_runs(tmp_path)  # 10 saved runs of 5 held-out tasks
    plan = {"wide": (list(range(8)), True)}  # touches 8 of 10 at call 1 of 3: 8 * 2/3 of a run left
    monkeypatch.setattr(M.D, "run_diff", _fake_diff(srcs, plan))
    monkeypatch.setattr(M, "ref_cache", lambda *a, **k: tmp_path)
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "RACE_ROLLS", 3)  # its race: 3 rolls of 5 tasks = 15 runs
    args = ("bench", "val", srcs, [("wide", tmp_path / "wide")], tmp_path / "inc", None, None, {"workers": 1})
    monkeypatch.setattr(M, "FEC_BUDGET", 1.0)
    fe = M.fec_judge(*args)
    assert fe["log"]["wide"]["cost"] == {"fec": 15.99, "cap": 15.0} and fe["sel"]["judged"] == []
    monkeypatch.setattr(M, "FEC_BUDGET", 1.2)
    fe = M.fec_judge(*args)
    assert fe["sel"]["judged"] == ["wide"] and fe["rows"]["wide"]["fec"]
    assert fe["log"]["wide"]["est"]["delta_runs"] == 4.0  # the four failed runs it touches now succeed
    monkeypatch.setattr(M, "FEC_BUDGET", 0.0)
    assert M.fec_judge(*args)["sel"]["judged"] == []  # off: the share rule alone, as before


def test_pooled_controls_average_the_resamples_of_designs_that_diverge_at_the_same_call(tmp_path, monkeypatch):
    """I-14c: two designs change the same three failed runs at the same call; the resamples drawn for one of them
    happen to succeed there, those drawn for the other fail. Alone, each design is judged against its own draws;
    pooled, both against their mean, and the difference between the two designs is unchanged."""
    srcs = _val_runs(tmp_path)
    plan = {"a": ([1, 3, 5], True), "b": ([1, 3, 5], True)}
    base = _fake_diff(srcs, plan)

    def run_diff(*a, **k):
        recs = base(*a, **k)
        return [{**r, "success": True} for r in recs] if a[6].endswith("fecctl_a") else recs
    monkeypatch.setattr(M.D, "run_diff", run_diff)
    monkeypatch.setattr(M, "ref_cache", lambda *a, **k: tmp_path)
    monkeypatch.setattr(M.X, "DENSE", False)
    monkeypatch.setattr(M, "FEC_KIND", "resample")
    args = ("bench", "val", srcs, [("a", tmp_path / "a"), ("b", tmp_path / "b")], tmp_path / "inc", None, None,
            {"workers": 1})
    fe = M.fec_judge(*args)
    assert fe["log"]["a"]["est"]["delta_runs"] == 0.0 and fe["log"]["b"]["est"]["delta_runs"] == 3.0
    assert fe["log"]["a"]["est"]["kind"] == "resample" and "pooled" not in fe["log"]["a"]
    monkeypatch.setattr(M, "FEC_POOL", True)
    fp = M.fec_judge(*args)
    assert fp["log"]["a"]["est"]["delta_runs"] == 1.5 and fp["log"]["b"]["est"]["delta_runs"] == 1.5
    assert fp["log"]["a"]["pooled"] == 6 and fp["log"]["a"]["controls"] == 3  # 2 draws per state, 3 states
    monkeypatch.setattr(M, "FEC_KIND", "both")  # the saved outcome (failed) joins the pooled resample (0.5)
    assert M.fec_judge(*args)["log"]["a"]["est"]["delta_runs"] == 2.25
