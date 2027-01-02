"""B4 I-39 OUTCOME-PROXY: baselines/b4_outcome_proxy.py and its stage-0 hook in b4_comp (counts only)."""
import pytest

from baselines import b4_comp as M
from baselines import b4_outcome_proxy as OP


def pairs(fs, nf, ss, ns):
    return [(True, True)] * fs + [(False, True)] * (nf - fs) + [(True, False)] * ss + [(False, False)] * (ns - ss)


def test_outcome_proxy_cluster_is_blocked():  # b4B8 incomplete_artifact_analysis (A-0081 table)
    chk = OP.check(pairs(66, 69, 11, 32))
    assert chk["kappa"] == pytest.approx(0.657, abs=1e-3) and chk["proxy"] and not chk["nondisc"]
    msg = OP.reject("iaa", "down", chk)
    assert "66/69 failed and 11/32 solved" in msg and "kappa 0.66" in msg and "precedes" in msg


def test_strong_proxy_with_a_high_ratio_is_blocked_too():  # the case B's ratio rule let through (A-0081 point 2)
    chk = OP.check(pairs(66, 69, 3, 32))
    assert chk["proxy"] and chk["kappa"] > 0.8


def test_discriminative_behaviour_passes():  # b4B8 unverified_context_edit, unavailable_validation_tool
    for p in (pairs(11, 40, 3, 20), pairs(11, 33, 0, 4)):
        chk = OP.check(p)
        assert not chk["proxy"] and not chk["nondisc"] and OP.reject("x", "down", chk) == ""


def test_non_discriminative_behaviour_is_blocked():  # v8 unvalidated_heuristic_revision, judged on 4 solved runs
    chk = OP.check(pairs(22, 22, 4, 4))
    assert not chk["proxy"] and chk["nondisc"]
    assert "does not separate them" in OP.reject("uhr", "down", chk)
    assert not OP.check(pairs(22, 22, 2, 2))["nondisc"]  # 2 solved runs only (A-0082: at least 4)
    assert OP.check(pairs(22, 22, 4, 4), "up")["nondisc"]  # up: present no more often in solved runs (1.0 <= 1.0)
    assert not OP.check(pairs(2, 20, 8, 10), "up")["nondisc"]  # up: more often in solved runs: it separates them


def test_proxy_follows_the_direction():  # A-0083: for `up`, the proxy goes with success
    p = pairs(1, 20, 18, 20)  # present on solved runs, absent on failed ones
    up, down = OP.check(p, "up"), OP.check(p, "down")
    assert up["kappa"] < -0.6 and up["proxy"] and not down["proxy"]
    assert down["nondisc"]  # down: it is more common in solved runs, so lowering it has no reason to help
    assert not OP.check(pairs(66, 69, 11, 32), "up")["proxy"]  # goes with failure: not a proxy for `up` (b fires)


def test_too_few_runs_never_block():  # v8 false_positive_validation: n=4 (kappa 0.5 by chance)
    chk = OP.check(pairs(1, 2, 0, 2))
    assert not chk["proxy"] and not chk["nondisc"]
    assert not OP.check(pairs(5, 5, 0, 1))["nondisc"]  # one solved run: no comparison


def test_sample_is_stratified_and_fixed():
    recs = [{"trajectory_path": f"p{i}", "success": i % 3 == 0} for i in range(60)]
    s = OP.sample(recs, k=5)
    assert len(s) == 10 and sum(OP.failed(x) for x in s) == 5 and s == OP.sample(list(reversed(recs)), k=5)


def test_hook_judges_a_sample_and_raises(monkeypatch):
    class CL:
        def __init__(self):
            self.asked = []

        def prejudge(self, client, bench, paths, name):
            self.asked += paths

        def judged(self, p, name):
            i = int(p[1:])
            return float(i % 3 != 0) if i < 30 else None  # failed runs show it, solved ones do not
    cl = CL()
    cl.reg = {"incomplete_x": {"definition": "d"}}
    monkeypatch.setattr(M, "CL", cl)
    monkeypatch.setattr(M, "CLUSTER", True)
    recs = [{"trajectory_path": f"p{i}", "success": i % 3 == 0} for i in range(40)]
    c = {"behaviour": "mode:incomplete_x", "direction": "down"}
    with pytest.raises(ValueError, match="the outcome itself"):
        M.check_outcome_proxy(c, recs, None, "terminal_bench2")
    assert len(cl.asked) == 2 * OP.SAMPLE and c["outcome_proxy"]["proxy"] and c["outcome_proxy"]["n"] == 30
    assert M.check_outcome_proxy({"behaviour": "n_actions", "direction": "down"}, recs, None, "x") is None


def test_flag_default_off():
    assert OP.ON is False
