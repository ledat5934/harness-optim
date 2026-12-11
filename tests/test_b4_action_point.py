"""I-21 ACTION POINT: a signature tested on the call that ends the run can be acted on only at that call. The design
prompt, the portfolio, the dead-code feedback, the guarded reaction's prompt and the critic say where the response
acts (whether that call runs, what the agent receives), never how to react. Offline: no model, no environment."""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_comp as M  # noqa: E402
from baselines import b4_guard as GD  # noqa: E402
from baselines import b4_signatures as S  # noqa: E402
from baselines import b4_v8 as X  # noqa: E402

CODE = "def signature_holds(commit_text):\n    return 'could not' in commit_text\n"
STATS = {"flagged": 198, "tasks": 43, "fail_flagged": 1.0, "fail_plain": 0.08, "actionable": 1.0}
ENDING = {"family": "wording", "when": "", "code": CODE, "text": "the arguments of the call that ends the run use "
          "one of these words: \"could not\"", "stats": STATS}
STEP = {"family": "step state", "when": "dup_result == 1", "code": "", "text": "a result repeats", "stats": STATS}
PRIOR = [{"slot": "verifier", "edit_type": "acceptance", "mechanism": "m" * 30}]


def test_a_signature_on_the_ending_call_is_designed_with_where_it_can_act():
    p = S.design_prompt(ENDING, 250, 202, "x", "tree", ["finish"], "kinds", ["agent_loop"])
    assert "Where an edit can act on it" in p and "the call that ends the run comes while at least" in p
    q = S.design_prompt(STEP, 250, 202, "x", "tree", ["finish"], "kinds", ["agent_loop"], "defs")
    assert "Where an edit can act on it" not in q and "it first holds while at least" in q


def test_the_portfolio_of_an_ending_signature_asks_for_no_earlier_moment():
    end = M.portfolio_note(ENDING, PRIOR)
    assert "whether the call runs" in end and "another moment" not in end and "slot verifier, acceptance" in end
    assert "another moment of the run (for example earlier" in M.portfolio_note(STEP, PRIOR)
    assert M.portfolio_note(ENDING, []) == ""
    assert M.ending_sig(ENDING) and not M.ending_sig(STEP) and not M.ending_sig({**ENDING, "family": "decisive"})


def test_a_dead_response_to_an_ending_signature_is_told_how_many_runs_ended_at_it():
    cur = [{"trajectory_path": p} for p in ("a", "b", "c")]
    note = M.ending_dead({"ending_sig": True, "trigger": {"a": 3, "b": 5, "z": 1}}, cur)
    assert "ended 2 of these runs" in note and "let that call end the run" in note
    assert M.ending_dead({"trigger": {"a": 3}}, cur) == ""


def test_a_guarded_reaction_is_not_asked_to_copy_the_signature():
    cand = {"vname": "l1a_x", "failure_mode": "f", "hypothesis": "h" * 30, "mechanism": "m" * 30,
            "sig_block": S.sig_block(ENDING), "guard_sig_block": S.sig_block(ENDING, guarded=True),
            "guard": {"when": "", "signature": CODE, "fin": "finish", "ending": None}}
    p = GD.prompt(cand, "features", "imports", 200)
    assert "does not test it again" in p and "copy it into your file" not in p and "could not" in p
    assert "copy it into your file" in GD.prompt({k: v for k, v in cand.items() if k != "guard_sig_block"},
                                                 "features", "imports", 200)


def test_the_critic_of_a_guarded_reaction_reads_the_trigger_as_measured_and_does_not_judge_it():
    seen = []

    def ask(client, prompt, tag, max_tokens=0):
        seen.append(prompt)
        return {"condition_in_code": "always", "vs_precondition": "different", "after_first_action": "once",
                "meant_to_repeat": False, "shown_text_quality": "good", "can_block_good_run": False, "defects": []}
    note = "measured on 250 training runs: it holds in 198 runs of 43 tasks; 100% of those failed, against 8% of " \
           "the other runs"
    cand = {"slot": "agent_loop", "hypothesis": "h", "mechanism": "m", "when": "", "trigger": {"a": 4},
            "guard": {"when": "", "signature": CODE, "fin": "finish", "ending": None}, "trigger_note": note}
    cur = [{"trajectory_path": "a"}, {"trajectory_path": "b"}]
    cv = X.critic(None, "toy", cand, "code", [], cur, {"touched": 1, "n": 2}, "", ask)
    assert cv["ok"], cv  # "different" from a trigger the code never tests is no defect of a reaction
    assert "not under review" in seen[0] and "198 runs" in seen[0] and "'could not'" in seen[0]
    assert "holds in 1 of 2 saved runs" in seen[0]
    plain = {k: v for k, v in cand.items() if k not in ("guard", "trigger_note")}
    assert not X.critic(None, "toy", {**plain, "when": "is_finish"}, "code", [], cur, {"touched": 1, "n": 2}, "",
                        ask)["ok"]


def _hand_written() -> list[str]:
    """The messages of the hand-written mechanisms that are off (v12 end_review, v13 giveup_gate and end_giveup)."""
    out = []
    root = Path(M.__file__).resolve().parent / "b4_variants"
    for f, name in (("agent_loop/end_review.py", "REVIEW"), ("verifier/giveup_gate.py", "MESSAGE"),
                    ("agent_loop/end_giveup.py", "MESSAGE")):
        tree = ast.parse((root / f).read_text(encoding="utf-8"))
        out += [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                and any(getattr(t, "id", "") == name for t in n.targets)]
    assert len(out) == 3
    return out


def _grams(text: str, n: int = 4) -> set[tuple]:
    w = re.findall(r"[a-z]+", text.lower())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def test_no_text_of_i21_says_how_to_react_or_repeats_a_hand_written_mechanism():
    ours = [S.ENDING_WHERE, M.PORTFOLIO_END, S.sig_block(ENDING, guarded=True), X.GUARDED,
            M.ending_dead({"ending_sig": True, "trigger": {"a": 1}}, [{"trajectory_path": "a"}])]
    hand = set().union(*(_grams(t) for t in _hand_written()))
    for t in ours:
        assert not (_grams(t) & hand), (_grams(t) & hand)
        low = t.lower()
        for w in ("obstacle", "another way", "re-read", "requirement", "recompute", "other sources", "search",
                  "evidence", "verify", "check", "hedg", "give up", "giving up", "uncertain", "not done",
                  "missing", "confiden"):
            assert w not in low, (w, t[:80])
