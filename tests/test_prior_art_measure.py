import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("pam", Path(__file__).resolve().parents[1] / "scripts" / "prior_art_measure.py")
pam = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pam)


def test_parse_id_and_alternation_rule():
    assert pam.parse_id("l1a") == ("l1a", 0, 0)
    assert pam.parse_id("l1a3") == ("l1a", 0, 2)
    assert pam.parse_id("s2b2") == ("s2b", 1, 1)
    assert pam.parse_id("c3") is None
    # A-0061: l1a on, l1a2 off, l1a3 on; l1b off, l1b2 on
    arms = {c: pam.arm_of({"id": c}, True, True)[0] for c in ("l1a", "l1a2", "l1a3", "l1b", "l1b2")}
    assert arms == {"l1a": "pa", "l1a2": "none", "l1a3": "pa", "l1b": "none", "l1b2": "pa"}


def test_arm_field_wins_and_runs_without_flag_are_none():
    assert pam.arm_of({"id": "l1a", "prior_art": {"arm": "off"}}, True, True) == ("none", False)
    assert pam.arm_of({"id": "l1b", "prior_art": {"arm": True}}, True, False) == ("pa", False)
    assert pam.arm_of({"id": "l1a"}, False, False) == ("none", False)  # paired run without I-29
    assert pam.arm_of({"id": "l1a"}, True, False) == ("unknown", False)


def _sig():
    built = [
        {"id": "l1a", "touched": 5, "n": 40, "prior_art": {"arm": "on", "shown": 5, "used": ["k1"], "verbatim": 0.2}},
        {"id": "l1a2", "touched": 0, "n": 40, "prior_art": {"arm": "off"}},
        {"id": "l1b", "touched": 3, "n": 40, "prior_art": {"arm": "off"}},
        {"id": "l1b2", "touched": 4, "n": 40, "prior_art": {"arm": "on", "shown": 5, "used": []}},
    ]
    not_built = [{"id": "l1a3", "why": "changed nothing", "prior_art": {"arm": "on", "shown": 5, "used": ["k2"]}}]
    screen = {"l1a": {"forks": 3, "W": 2, "L": 0, "pass": True}, "l1a2": {"forks": 0, "W": 0, "L": 0, "pass": False},
              "l1b": {"forks": 3, "W": 0, "L": 1, "pass": False},
              "l1b2": {"forks": 3, "raw": {"W": 1, "L": 1}, "W": 9, "L": 9, "delta": 0.5, "pass": False}}
    return {"rounds": [{"round": 1, "built": built, "not_built": not_built, "screen": screen}]}


def _rec(cand, src, ok, **kw):
    return {"phase": "sig_screen", "cand": cand, "fork_of": src, "success": ok, "branched": True, **kw}


def test_designs_m1_counts_unbuilt_as_zero_and_reads_raw_screen():
    ds = {d["id"]: d for d in pam.designs(_sig())}
    assert ds["l1a"]["m1"] == 1.0 and ds["l1a2"]["m1"] == 0.0 and ds["l1a3"]["m1"] == 0.0
    assert ds["l1a3"]["built"] is False and ds["l1a3"]["arm"] == "pa"
    assert (ds["l1b2"]["W"], ds["l1b2"]["L"], ds["l1b2"]["delta"]) == (1, 1, 0.5)  # raw W/L, not controlled
    assert ds["l1a"]["used"] == 1 and ds["l1b2"]["used"] == 0 and ds["l1a"]["verbatim"] == 0.2


def test_peer_adjust_subtracts_other_designs_on_same_source():
    rows = [{"cand": "l1a", "src": "s1", "y": 1.0}, {"cand": "l1b", "src": "s1", "y": 0.0},
            {"cand": "l1b2", "src": "s1", "y": 0.0}, {"cand": "l1a", "src": "s2", "y": 1.0}]
    adj = pam.peer_adjust(rows, {"l1a": 1, "l1b": 1, "l1b2": 1})
    assert adj["l1a"] == [1.0]  # s2 is forked by l1a alone: no peer, left out
    assert adj["l1b"] == [-0.5]


def test_fork_rows_skip_unbranched_errors_and_other_phases():
    recs = [_rec("l1a", "s1", True), _rec("l1a", "s2", True, branched=False), _rec("l1a", "s3", False, error="x"),
            {**_rec("l1a", "s4", True), "phase": "sig_screen_ctrl"}, _rec("l1b", "s1", False, error=None)]
    rows = pam.fork_rows(recs)
    assert [(r["cand"], r["src"]) for r in rows] == [("l1a", "s1"), ("l1b", "s1")]


def test_timeout_detection():
    assert pam.is_timeout({"error": "agent timed out after 900s"})
    assert pam.is_timeout({"extra": {"eval_info": {"timed_out": True}}})
    assert not pam.is_timeout({"error": None, "success": False})


def test_measure_summary_and_verdict():
    recs = [_rec("l1a", "s1", True), _rec("l1b", "s1", False), _rec("l1b2", "s1", True),
            _rec("l1a", "s2", True), _rec("l1b", "s2", False, error="Timeout"), _rec("l1b2", "s2", False)]
    res = pam.measure([(_sig(), recs)])
    pa, no = res["arms"]["pa"], res["arms"]["none"]
    assert pa["designs"] == 3 and no["designs"] == 2
    assert pa["m1"] == round(2 / 3, 3) and no["m1"] == 0.5
    assert pa["m3"] == round(2 / 3, 3) and pa["m3_n"] == 3
    assert res["verdict"].startswith("direction holds")
    assert set(res["perm_p"]) == {"m1", "net", "adj"}


def test_low_m3_flags_retrieval():
    sig = _sig()
    for e in sig["rounds"][0]["built"] + sig["rounds"][0]["not_built"]:
        if e.get("prior_art", {}).get("arm") == "on":
            e["prior_art"]["used"] = []
    res = pam.measure([(sig, [])])
    assert res["arms"]["pa"]["m3"] == 0.0
    assert res["verdict"].startswith("retrieval is the bottleneck")


def test_perm_p_exact_and_needs_both_arms_in_a_stratum():
    rows = [{"sig": "a", "arm": "pa", "m1": 1.0}, {"sig": "a", "arm": "none", "m1": 0.0},
            {"sig": "b", "arm": "pa", "m1": 1.0}, {"sig": "b", "arm": "none", "m1": 0.0}]
    assert pam.perm_p(rows, "m1") == 0.25  # 4 equally likely labelings, only the observed one reaches +1
    assert pam.perm_p([{"sig": "a", "arm": "pa", "m1": 1.0}], "m1") is None


def test_run_without_flag_is_all_none_arm():
    sig = {"rounds": [{"round": 1, "built": [{"id": "l1a", "touched": 2}], "not_built": [], "screen": {}}]}
    res = pam.measure([(sig, [])])
    assert list(res["arms"]) == ["none"] and res["verdict"] is None


def test_holds_and_null_pass():
    rows = [{"sig": "a", "arm": "pa", "m1": 1.0, "adj": 0.5, "net": 1},
            {"sig": "a", "arm": "none", "m1": 0.0, "adj": -0.5, "net": -1},
            {"sig": "b", "arm": "pa", "m1": 1.0, "adj": 0.5, "net": 1},
            {"sig": "b", "arm": "none", "m1": 0.0, "adj": -0.5, "net": -1}]
    assert pam.holds(rows)
    assert pam.null_pass(rows) == 0.25  # 4 relabelings; only the observed one makes both measures higher
    tie = [{**r, "m1": 1.0} for r in rows]
    assert not pam.holds(tie) and pam.null_pass(tie) == 0.0  # m1 tied in every relabeling: the rule cannot pass


def test_first_position_and_m3_when_shown():
    sig = _sig()
    sig["rounds"][0]["built"][3]["prior_art"]["shown"] = []  # l1b2: arm on, nothing retrieved
    res = pam.measure([(sig, [])])
    pa, no = res["arms"]["pa"], res["arms"]["none"]
    assert pa["first"]["designs"] == 1 and no["first"]["designs"] == 1  # l1a (pa) and l1b (none)
    assert pa["first"]["m1"] == 1.0 and no["first"]["m1"] == 1.0
    assert pa["m3"] == round(2 / 3, 3)  # l1a, l1a3 used; l1b2 not
    assert pa["m3_when_shown"] == 1.0 and pa["m3_when_shown_n"] == 2  # l1a, l1a3; l1b2 had nothing shown


def test_errored_forks_are_counted_per_arm_and_left_out():
    recs = [_rec("l1a", "s1", True), _rec("l1a", "s2", False, error="HTTP 500"),
            {**_rec("l1c", "s3", False, error="HTTP 500"), "phase": "sig_screen_ctrl"},
            _rec("l1b", "s1", False, error="HTTP 500")]
    res = pam.measure([(_sig(), recs)])
    assert res["arms"]["pa"]["errored_forks"] == {"screen": 1, "control": 0}
    assert res["arms"]["none"]["errored_forks"] == {"screen": 1, "control": 0}
    assert all(d["adj_n"] == 0 for d in res["designs"])  # only l1a has a usable fork: no peer on s1


def test_traj_timeouts_read_from_the_trajectory(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("pam", "scripts/prior_art_measure.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    hit = tmp_path / "a.json"
    hit.write_text('{"events": [{"text": "[agent time limit of 1800s reached]"}]}')
    miss = tmp_path / "b.json"
    miss.write_text('{"events": [{"text": "done"}]}')
    recs = [{"phase": "sig_screen", "branched": True, "cand": "l1a", "fork_of": "s", "success": False,
             "trajectory_path": str(p)} for p in (hit, miss, tmp_path / "gone.json")]
    assert [r["timeout"] for r in m.fork_rows(recs)] == [False, False, False]
    assert [r["timeout"] for r in m.fork_rows(recs, traj=True)] == [True, False, False]
