"""Offline tests of I-44 CORE-GUARD (B4_CORE_GUARD): a core edit with a measured step precondition is built as a
guarded response. Run: python tests/test_b4_core_guard.py"""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_core_guard as CG  # noqa: E402


def _cand(**kw):
    c = {"id": "c3", "vname": "c3_check_before_finish", "slot": "verifier", "edit_type": "acceptance",
         "when": "is_finish and errors_so_far >= 1", "when_obs": {"runs": 49, "n_runs": 76},
         "failure_mode": "f", "hypothesis": "h", "mechanism": "m"}
    c.update(kw)
    return c


def test_a_measured_precondition_becomes_the_trigger_and_the_slot_is_kept():
    c = _cand()
    assert CG.convert(c, "finish", on=True)
    assert c["slot"] == "agent_loop" and c["core_slot"] == "verifier"
    assert c["guard"]["when"] == "is_finish and errors_so_far >= 1" and c["guard"]["fin"] == "finish"
    assert c["guard"]["signature"] == "" and c["guard"]["ending"] is None
    assert not CG.convert(c, "finish", on=True)  # already guarded: unchanged
    assert c["core_slot"] == "verifier"


def test_only_edits_a_reaction_can_express_are_converted():
    for kind in ("tool calls", "tool set", "composite tool", "harness tool"):
        assert not CG.eligible(_cand(edit_type=kind, slot="tool_policy"), "finish", ctx=True)
    for kind in CG.REQUEST_KINDS:
        assert CG.eligible(_cand(edit_type=kind, slot="context_mgmt"), "finish", ctx=False)
    for kind in CG.CTX_KINDS:  # these need the reaction's helper model call
        assert not CG.eligible(_cand(edit_type=kind, slot="agent_loop"), "finish", ctx=False)
        assert CG.eligible(_cand(edit_type=kind, slot="agent_loop"), "finish", ctx=True)


def test_no_measured_precondition_or_no_way_to_tell_an_ending_keeps_the_free_code_path():
    assert not CG.eligible(_cand(when=""), "finish", ctx=False)
    assert not CG.eligible(_cand(when_obs={"runs": 0, "n_runs": 76}), "finish", ctx=False)
    assert not CG.eligible(_cand(when_obs=None), "finish", ctx=False)
    assert not CG.eligible(_cand(), None, ctx=False)  # an acceptance edit without a finish tool
    assert not CG.eligible(_cand(edit_type="control"), None, ctx=False)  # a verifier slot likewise
    assert CG.eligible(_cand(edit_type="context", slot="context_mgmt"), None, ctx=False)


def test_the_flag_is_off_by_default_and_the_reaction_prompt_reads_the_core_edit():
    old = os.environ.pop("B4_CORE_GUARD", None)
    try:
        assert importlib.reload(CG).ON is False
        c = _cand()
        assert not CG.convert(c, "finish") and "guard" not in c and c["slot"] == "verifier"
    finally:
        if old is not None:
            os.environ["B4_CORE_GUARD"] = old
        importlib.reload(CG)
        M.CG = CG
    c = _cand(edit_type="context", slot="context_mgmt", failure_mode="lost the error text",
              hypothesis="keeping it helps", mechanism="show the last error again")
    assert CG.convert(c, "finish", on=True)
    p = CG.GD.prompt(c, "  step: n", "json, re", 120, "holds on 49 of 76 saved runs")
    assert "`is_finish and errors_so_far >= 1`" in p and "holds on 49 of 76 saved runs" in p
    assert "lost the error text" in p and "keeping it helps" in p and "show the last error again" in p
    assert "A call that would end the run is a call of the finish tool `finish`." in p


REACTION = '''class Reaction:
    def __init__(self):
        self.n = 0

    def on_request(self, messages, view):
        return None

    def on_ending(self, args_text, view):
        if self.n:
            return None
        self.n += 1
        return "Run one more check first."
'''


class _Client:
    """The proposer: answers the reaction prompt with one reaction file, and remembers the prompt."""

    def __init__(self, rel):
        self.rel, self.prompts = rel, []

    def chat(self, messages, **kw):
        self.prompts.append(messages[-1]["content"])
        return type("R", (), {"content": f"### FILE: {self.rel}\n```python\n{REACTION}```\n"})()


def test_a_converted_core_edit_builds_composes_and_refuses_where_its_precondition_holds(tmp_path):
    import json
    from baselines import b4_guard as GD
    from baselines import common as C
    from benchmarks.common import run_with_env
    from h0.compose import LazyHarness
    from test_b4_guard import FakeLLM, ToyEnv, events, finish_script
    c = _cand(when="step >= 2", when_obs={"runs": 5, "n_runs": 8, "steps": 20, "n_steps": 40, "first_step": 2,
                                         "in_failed": 0.6, "in_success": 0.7})
    assert CG.convert(c, "finish", on=True)
    cl = _Client(GD.reaction_rel(c["vname"]))
    ok, why = M.implement_guard(cl, "toy", c, C.H0_ROOT, tmp_path / "c3_a0")
    assert ok, why
    assert "`step >= 2` holds at 20 of 40 executed calls, in 5 of 8 saved runs" in cl.prompts[0]
    assert "hypothesis: h" in cl.prompts[0]
    r = run_with_env("toy", "t1", lambda: ToyEnv("finish"), LazyHarness(tmp_path / "c3_a0"),
                     FakeLLM(finish_script("2", "2")), run_tag="test_core_guard")
    ev = events(r)
    assert sum(1 for e in ev if e.get("type") == "verifier_reject") == 1  # refused once, through the verifier
    assert sum(1 for e in ev if e.get("type") == "step" and e.get("tool") == "finish") == 1
    row = {"slot": c["slot"], "variant": c["vname"], "_parent": C.H0_ROOT, "id": c["id"], "guard": True}
    got = M.compose(tmp_path / "c3_a0", row, tmp_path / "c3_a0", tmp_path / "on_itself")
    b = json.loads((got / "bundle.json").read_text(encoding="utf-8"))["agent_loop"]
    assert b["name"] == c["vname"] and b["config"]["inner"] == c["vname"]  # guarded responses nest


class _No(Exception):
    pass


def _b(touched, n=40):
    return {"map": {"touched": touched, "n": n}, "root": f"r{touched}"}


def test_short_compares_shares_not_counts():
    w = {"runs": 55, "n_runs": 76}  # the precondition holds in 72% of saved runs
    assert CG.short({"touched": 5, "n": 40}, w) and not CG.short({"touched": 20, "n": 40}, w)
    assert not CG.short({"touched": 0, "n": 0}, w) and not CG.short({"touched": 1, "n": 40}, None)


def test_only_a_short_build_gets_a_guarded_second_build_and_the_wider_one_is_kept():
    calls = []

    def rebuild(touched):
        def f():
            calls.append(touched)
            return _b(touched)
        return f
    c = _cand(when_obs={"runs": 55, "n_runs": 76})
    assert CG.fallback(_b(30), c, "finish", rebuild(35), _No, on=True)["root"] == "r30" and not calls  # not short
    assert "guard" not in c and c["slot"] == "verifier"
    got = CG.fallback(_b(5), c, "finish", rebuild(29), _No, on=True)
    assert got["root"] == "r29" and c["slot"] == "agent_loop" and c["guard"]["when"] == c["when"]
    assert c["guard_fallback"] == {"free": 5, "guarded": 29, "n": 40}
    c2 = _cand(when_obs={"runs": 55, "n_runs": 76})
    assert CG.fallback(_b(5), c2, "finish", rebuild(3), _No, on=True)["root"] == "r5"  # the guarded one reached less
    assert "guard" not in c2 and c2["slot"] == "verifier" and "core_slot" not in c2

    def fails():
        raise _No("not built")
    c3 = _cand(when_obs={"runs": 55, "n_runs": 76})
    assert CG.fallback(_b(5), c3, "finish", fails, _No, on=True)["root"] == "r5" and "guard" not in c3
    c4 = _cand(edit_type="tool set", slot="tool_policy", when_obs={"runs": 55, "n_runs": 76})
    assert CG.fallback(_b(5), c4, "finish", rebuild(29), _No, on=True)["root"] == "r5"  # a reaction cannot do it
    assert CG.fallback(_b(5), _cand(when_obs={"runs": 55, "n_runs": 76}), "finish", rebuild(29), _No,
                       on=False)["root"] == "r5"


def test_dead_code_gets_one_guarded_build():
    c = _cand()
    assert CG.rescue(c, "finish", lambda: _b(12), _No, on=True)["root"] == "r12"
    assert c["guard_fallback"] == {"free": 0, "guarded": 12, "n": 40} and c["slot"] == "agent_loop"

    def fails():
        raise _No("dead again")
    c2 = _cand()
    assert CG.rescue(c2, "finish", fails, _No, on=True) is None and "guard" not in c2 and c2["slot"] == "verifier"
    assert CG.rescue(_cand(), "finish", lambda: _b(12), _No, on=False) is None


if __name__ == "__main__":
    fns = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for f in fns:
        f()
        print("ok", f.__name__)
    print(f"{len(fns)} passed")
