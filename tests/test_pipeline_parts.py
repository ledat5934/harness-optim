"""New tools (b4_newtool) and core modules (b4_core): checks, the run, and a replay of a run whose harness owns parts."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import test_h0_offline as t  # noqa: E402
from baselines import b4_comp as P  # noqa: E402
from baselines import b4_core as K  # noqa: E402
from baselines import b4_diff as D  # noqa: E402
from baselines import b4_newtool as NT  # noqa: E402
from baselines import common as C  # noqa: E402
from baselines.b4_bigmove import Guarded  # noqa: E402
from benchmarks.common import run_with_env  # noqa: E402

TOOL = '''TOOLS = [{"name": "twice", "description": "does it twice", "parameters": {"type": "object", "properties": {"n": {"type": "integer"}}, "required": []}}]

def call(name, args, task, steps, act, chat, chat_many, left, memo):
    a = act("inc", {})
    r = [x.content for x in chat_many(["one", "two"])]
    memo["n"] = memo.get("n", 0) + 1
    return f"{a} | {act('inc', {})} | {r} | {len(steps)} {memo['n']} {left}"
'''
CORE = '''class Memory:
    def __init__(self, old):
        self.old = old

    def recall(self, task):
        return "look first"


class Tools:
    def __init__(self, old):
        self.old = old

    def tools(self, task):
        return self.old.tools(task)

    def parse(self, resp, task):
        return self.old.parse(resp, task)

    def format_observation(self, action, result, task):
        return "seen: " + self.old.format_observation(action, result, task)
'''


class Env(t.ToyEnv):
    """The toy counter that ends at three"""

    def step(self, tool, args):
        r = super().step(tool, args)
        r.done = self.n >= 3
        return r


def root_with(tmp_path, tool=None, core=None):
    r = C.new_candidate(tmp_path / "r", C.H0_ROOT, {})
    if tool:
        (r / NT.FILE).write_text(tool)
    if core:
        K.write(core, r)
    return r


def test_tool_rules():
    assert NT.check(TOOL, P.IMPORTS) == ""
    assert "literal" in NT.check(TOOL.replace("TOOLS = [", "TOOLS = list([").replace('"required": []}}]', '"required": []}}])'), P.IMPORTS)
    assert "cannot be replaced" in NT.check(TOOL.replace('"twice"', '"finish"'), P.IMPORTS, finish="finish")
    assert "call(name" in NT.check(TOOL.replace("def call(name,", "def call(nam,"), P.IMPORTS)


def test_core_rules():
    assert K.check(CORE) == "" and K.classes(CORE) == ["Memory", "Tools"]
    assert "none of the classes" in K.check("class Other:\n    pass\n")
    assert "does not define recall" in K.check("class Memory:\n    def __init__(self, old):\n        pass\n")
    assert "exactly one argument" in K.check("class Memory:\n    def __init__(self):\n        pass\n    def recall(self, task):\n        return ''\n")


def test_core_in_a_root(tmp_path):
    r = root_with(tmp_path, core=CORE)
    assert K.gate(r) == ""
    llm = t.FakeLLM([t.FakeResp("", [t.tc(1, "inc", {})])] * 50)
    res = run_with_env("toy", "t1", lambda: t.ToyEnv(), Guarded(r), llm, run_tag="core")
    assert res.error is None and "look first" in json.dumps(llm.calls[0], default=str) and "seen: " in json.dumps(llm.calls[1], default=str)
    b = json.loads((r / "bundle.json").read_text())
    assert b["memory"]["name"] == b["tool_policy"]["name"] == K.name_of(CORE)


def test_core_on_top_of_a_core(tmp_path):
    r = root_with(tmp_path, core=CORE)
    K.write(CORE.replace("look first", "then act").replace("return \"then act\"", "return self.old.recall(task) + ' then act'"), r)
    assert K.gate(r) == ""
    llm = t.FakeLLM([t.FakeResp("", [t.tc(1, "inc", {})])] * 50)
    run_with_env("toy", "t1", lambda: t.ToyEnv(), Guarded(r), llm, run_tag="core2")
    assert "look first then act" in json.dumps(llm.calls[0], default=str)


def run_tool(tmp_path, monkeypatch):
    import benchmarks.common as bc
    monkeypatch.setattr(bc, "TRAJ_DIR", tmp_path / "traj")
    r = root_with(tmp_path, tool=TOOL)

    class Llm(t.FakeLLM):
        def chat(self, msgs, **k):
            self.tags = getattr(self, "tags", []) + [k.get("tag")]
            if str(k.get("tag")).endswith(":check"):
                return t.FakeResp("re " + msgs[0]["content"], [])
            return super().chat(msgs, **k)
    llm = Llm([t.FakeResp("a", [t.tc(1, "twice", {"n": 1})]), t.FakeResp("b", [t.tc(2, "inc", {})])] + [t.FakeResp("c", [t.tc(3, "inc", {})])] * 50)
    h = Guarded(r)
    return r, llm, h, run_with_env("toy", "t1", lambda: Env(), h, llm, run_tag="tool")


def test_new_tool_run(tmp_path, monkeypatch):
    _, llm, h, res = run_tool(tmp_path, monkeypatch)
    ev = json.loads(Path(res.trajectory_path).read_text())["events"]
    st = [e for e in ev if e["type"] == "step"]
    assert res.error is None
    assert [(e["tool"], e.get("by"), e.get("own")) for e in st[:4]] == [("inc", "tool_part", None), ("inc", "tool_part", None), ("twice", None, True), ("inc", None, None)]
    assert "['re one', 're two']" in st[2]["observation"] and " 0 1 " in st[2]["observation"]
    lim = h.last.meta["limits"]
    assert lim["newtool_used"] == 1 and lim["newtool_calls"] == 2 and lim["newtool_actions"] == 2 and lim["newtool_errors"] == 0


def test_replay_of_a_run_with_a_part(tmp_path, monkeypatch):
    r, _, _, res = run_tool(tmp_path, monkeypatch)
    ev = json.loads(Path(res.trajectory_path).read_text())["events"]
    ref = D.DiffLLM(None, ev)
    a = run_with_env("toy", "t1", lambda: Env(), D.harness(r), ref, run_tag="ref")
    new = json.loads(Path(a.trajectory_path).read_text())["events"]
    assert a.error is None and D._steps(new) == D._steps(ev) and ref.i == len(ref.saved) and ref.j == 2
    bl = D.DiffLLM(None, ev, ref.hashes, dry=True, checks=ref.check_hashes)
    b = run_with_env("toy", "t1", lambda: Env(), D.harness(r), bl, run_tag="same")
    assert b.error is None and not bl.live and bl.i == len(bl.saved)
    env = Env()
    renv = D.ReplayEnv(json.loads(json.dumps(env.reset().__dict__, default=str)), ev)   # without the environment: calls the harness answered itself are not asked of it
    bl2 = D.DiffLLM(None, ev, ref.hashes, dry=True, checks=ref.check_hashes)
    renv.bl = bl2
    renv.done_last = True
    c = run_with_env("toy", "t1", lambda: renv, D.harness(r), bl2, run_tag="dry")
    assert not renv.diverged and c.error is None and not bl2.live
