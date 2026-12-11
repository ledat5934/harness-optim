"""I-22 (B4_REACT_CTX): a guarded reaction may read the run and make a helper model call where it acts, as a
free-code component can, and the critic reads the pipeline's code that tests the trigger and calls the reaction.
Offline (fake model, toy environment): no network, no spend."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from baselines import b4_guard as GD  # noqa: E402
from baselines import b4_guardrt as GRT  # noqa: E402
from benchmarks.common import run_with_env  # noqa: E402
from test_b4_guard import SIG, events, finish_script, guarded  # noqa: E402
from test_h0_offline import FakeResp, ToyEnv  # noqa: E402


class TagLLM:
    """The agent's requests follow the script; a helper call (tag ending in :check) gets its own numbered answer."""

    def __init__(self, script):
        self.script, self.agent, self.helper = list(script), [], []

    def chat(self, messages, tools=None, tag="", **kw):
        if str(tag).endswith(":check"):
            self.helper.append((messages, tools, tag, kw))
            return FakeResp(f"helper answer {len(self.helper)}")
        self.agent.append(messages)
        return self.script.pop(0)


class AskAtEnd:
    seen: list = []  # (args_text, view) of every ending call, across runs

    def __init__(self):
        self.done = False

    def on_request(self, messages, view):
        return None

    def on_ending(self, args_text, view):
        AskAtEnd.seen.append((args_text, view))
        if self.done or "ask" not in view:
            return None
        self.done = True
        got = [view["ask"]([{"role": "user", "content": f"q{i}"}]) for i in range(3)]
        view["messages"].append({"role": "user", "content": "a change to the copy only"})
        return "Not executed: " + " | ".join(got)


def test_without_ctx_the_reaction_and_its_prompt_are_those_of_i18(monkeypatch):
    AskAtEnd.seen = []
    llm = TagLLM(finish_script("2, but unsure"))
    r = run_with_env("toy", "t1", lambda: ToyEnv("finish"), guarded(AskAtEnd, {"signature": SIG, "fin": "finish"}),
                     llm, run_tag="test_react_ctx")
    assert not llm.helper and len(AskAtEnd.seen) == 1  # no "ask": the reaction let that finish end the run
    assert set(AskAtEnd.seen[0][1]) == {"row", "first", "refused", "steps", "steps_left"}
    monkeypatch.setattr(GD, "CTX", False)
    g = GD.spec({"edit_type": "agent_loop"}, {"family": "wording", "code": SIG}, "finish", None, ("wording",))
    assert "ctx" not in g
    p = GD.prompt({"guard": g, "vname": "v"}, "  step: n", "re", 200)
    assert "no model calls.\n" in p and '"ask"' not in p and '"steps_left": steps left}.' in p


def test_at_an_ending_call_the_reaction_reads_the_request_the_model_answered_and_asks_within_its_cap():
    AskAtEnd.seen = []
    llm = TagLLM(finish_script("2, but unsure", "2"))
    trig = {"signature": SIG, "fin": "finish", "ctx": 2}
    r = run_with_env("toy", "t1", lambda: ToyEnv("finish"), guarded(AskAtEnd, trig), llm, run_tag="test_react_ctx")
    assert r.success  # the second finish (no such words) ended the run
    view = AskAtEnd.seen[0][1]
    assert view["messages"][:-1] == llm.agent[3]  # the request the model answered with the refused finish (a copy)
    assert all(m != {"role": "user", "content": "a change to the copy only"} for m in llm.agent[4])
    assert len(llm.helper) == 2 and all(t[1] is None and t[2] == "h:toy:check" for t in llm.helper)  # cap: 2 calls
    ev = events(r)
    rej = [e for e in ev if e.get("type") == "verifier_reject"]
    assert rej and rej[0]["feedback"] == "Not executed: helper answer 1 | helper answer 2 | "
    asks = [e for e in ev if e.get("type") == "llm" and e.get("check") == "guard_ask"]
    assert len(asks) == 2 and [e["content"] for e in asks] == ["helper answer 1", "helper answer 2"]
    plain = [e for e in ev if not (e.get("type") == "llm" and "check" in e)]
    assert GRT.rows_from_events(ev, "finish") == GRT.rows_from_events(plain, "finish")  # not agent turns


def test_with_ctx_the_spec_carries_the_cap_and_the_prompt_states_only_what_the_reaction_receives(monkeypatch):
    monkeypatch.setattr(GD, "CTX", True)
    monkeypatch.setattr(GD, "ASK_MAX", 3)
    g = GD.spec({"edit_type": "agent_loop"}, {"family": "wording", "code": SIG}, "finish", None, ("wording",))
    assert g["ctx"] == 3
    p = GD.prompt({"guard": g, "vname": "v"}, "  step: n", "re", 200)
    assert 'no model calls other than view["ask"].' in p and "at most 3 times per run" in p
    assert '"messages": a copy of the request the model answered with that call}.' in p
    text = GD.VIEW_CTX.lower()  # A-0041: what the reaction receives, never how to react
    for w in ("obstacle", "another way", "re-read", "requirement", "recompute", "other sources", "search",
              "evidence", "verify", "check", "hedg", "give up", "giving up", "uncertain", "not done", "missing",
              "confiden", "audit", "review"):
        assert w not in text, w


def test_the_critic_reads_where_the_pipeline_calls_the_reaction(tmp_path):
    g = {"when": "", "signature": SIG, "fin": "finish", "ending": None, "ctx": 2}
    cand = {"guard": g, "vname": "l9a_x"}
    react = "class Reaction:\n    def on_request(self, messages, view):\n        return None\n\n" \
            "    def on_ending(self, args_text, view):\n        return 'no'\n"
    GD.write_root(tmp_path, {}, cand, react)
    rt = tmp_path / "variants" / "agent_loop" / GD.RUNTIME_NAME
    rt.write_text(rt.read_text().replace("        if not hit:\n", "        if not hit:  # root copy\n"))
    code = GD.critic_code(tmp_path, cand)
    assert "def ending(self, tool, args)" in code and "self.t.on_commit(args)" in code and "# root copy" in code
    assert "def on_commit(self, args)" in code and "def check(self, task, action, state, env_done)" in code
    assert f"TRIGGER = {g!r}" in code and code.endswith(react)
    ast.parse(GD.runtime_parts(GRT.__loader__.get_source(GRT.__name__)))  # whole methods, as they are written
