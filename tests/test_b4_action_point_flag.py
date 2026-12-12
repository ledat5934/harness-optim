"""B4_ACTION_POINT (default on): with it off, every I-21 path behaves as before I-21, so runs made on that code (A's
v21g2/v21g3/v21i) can be replicated with the current code. Checked path by path: design prompt, ending signature,
portfolio note, critic note, critic of a guarded build."""
from baselines import b4_comp as M
from baselines import b4_signatures as S
from baselines import b4_v8 as X

SIG = {"family": "wording", "text": "the arguments of the call that ends the run use one of these words: \"x\"",
       "code": "def signature_holds(commit_text: str) -> bool:\n    return 'x' in commit_text\n",
       "stats": {"flagged": 9, "tasks": 5, "fail_flagged": 0.9, "fail_plain": 0.4, "actionable": 1.0}}
PRIOR = [{"slot": "agent_loop", "edit_type": "add_component", "mechanism": "first design"}]


def prompt(sig):
    return S.design_prompt(sig, 100, 40, "(excerpts)", "(tree)", ["search", "finish"], "(edit types)",
                           ["agent_loop"])


def test_default_is_on():
    assert S.ACTION_POINT is True


def test_design_prompt_with_and_without(monkeypatch):
    on = prompt(SIG)
    assert S.ENDING_WHERE.strip() in on and "the call that ends the run comes while" in on
    monkeypatch.setattr(S, "ACTION_POINT", False)
    off = prompt(SIG)
    assert S.ENDING_WHERE.strip() not in off and "flagged failed runs it first holds while" in off
    assert off.replace("it first holds", "") == on.replace(S.ENDING_WHERE, "").replace(
        "the call that ends the run comes", "")


def test_ending_signature_and_portfolio(monkeypatch):
    assert M.ending_sig(SIG)
    assert M.portfolio_note(SIG, PRIOR) == M.PORTFOLIO_END.format(
        prior="- slot agent_loop, add_component: first design")
    monkeypatch.setattr(S, "ACTION_POINT", False)
    assert not M.ending_sig(SIG)
    assert M.portfolio_note(SIG, PRIOR) == M.PORTFOLIO.format(prior="- slot agent_loop, add_component: first design")
    assert M.portfolio_note(SIG, []) == ""
    assert M.ending_dead({"id": "c", "trigger": {}}, []) == ""  # no ending_sig on the candidate: the old feedback


def critic_run(cand, reply):
    seen = {}

    def ask(client, text, tag, max_tokens=0):
        seen["prompt"] = text
        return reply
    res = X.critic(None, "bench", cand, "code", [], [], {"touched": 1, "n": 2}, "(defs)", ask)
    return seen["prompt"], res


def test_critic_of_a_guarded_build(monkeypatch):
    cand = {"slot": "agent_loop", "hypothesis": "h", "mechanism": "m", "when": "is_finish == 1",
            "guard": {"signature": SIG["code"], "fin": "finish"}, "trigger_note": "measured on 100 training runs"}
    reply = {"vs_precondition": "broader", "condition_in_code": "always", "defects": []}
    p_on, r_on = critic_run(cand, reply)
    assert "not under review" in p_on and "measured on 100 training runs" in p_on
    assert not any("precondition" in d for d in r_on["defects"])  # the trigger is not judged
    monkeypatch.setattr(S, "ACTION_POINT", False)
    p_off, r_off = critic_run(cand, reply)
    assert "not under review" not in p_off and "is_finish == 1" in p_off and "(defs)" in p_off
    assert any("precondition" in d for d in r_off["defects"])  # as before I-21: the code is judged against it
