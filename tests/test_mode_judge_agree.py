"""scripts/mode_judge_agree.py: test-retest agreement of the `mode:` judge."""
import importlib.util

spec = importlib.util.spec_from_file_location("mja", "scripts/mode_judge_agree.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)


def test_kappa():
    assert M.kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert M.kappa([True, True, False, False], [True, False, True, False]) == 0.0
    assert M.kappa([], []) is None
    assert M.kappa([True, True], [True, True]) is None  # no variation: undefined


def test_summarize_counts():
    rows = [{"path": "p1", "mode": "m", "shows": True, "again": [True]},
            {"path": "p2", "mode": "m", "shows": True, "again": [False]},
            {"path": "p3", "mode": "m", "shows": False, "again": [False]},
            {"path": "p4", "mode": "m", "shows": False, "again": [None]},
            {"path": "p5", "mode": "x", "shows": False, "again": [True]}]
    assign = {"p1": {"cluster": "m"}, "p2": {"cluster": "other"}}
    outcome = {"p1": False, "p2": False, "p3": True}
    s = M.summarize(rows, assign, outcome)["m"]
    assert s["n"] == 4 and s["pairs"] == 3 and s["agree"] == round(2 / 3, 3)
    assert s["flip_true_to_false"] == 1 and s["flip_false_to_true"] == 0
    assert s["members_shows"] == (1, 1) and s["failed_shows"] == (2, 2) and s["solved_shows"] == (0, 1)


def test_rejudge_uses_the_pipeline_prompt(tmp_path, monkeypatch):
    seen = {}

    class C:
        def chat(self, msgs, tag="", max_tokens=None, fallback_no_reasoning=False):
            seen["msg"] = msgs[0]["content"]

            class R:
                content = '{"shows": true, "step": 3, "why": "x"}'
            return R()
    monkeypatch.setattr(M.BC, "digest", lambda p: "DIGEST")
    reg = {"m": {"definition": "the agent edits without checking", "signature": "edit then submit"}}
    assert M.rejudge(C(), reg, "p", "m") is True
    assert "DIGEST" in seen["msg"] and "edits without checking" in seen["msg"] and "edit then submit" in seen["msg"]
