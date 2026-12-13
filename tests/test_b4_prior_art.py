"""I-29 PRIOR-ART: retrieval of open-source harness code for the signature stage."""
from __future__ import annotations

import json
from types import SimpleNamespace

from baselines import b4_comp as M
from baselines import b4_prior_art as PA
from tests.test_b4_mcv import _traj


def _corpus(tmp_path):
    docs = [
        {"repo": "a/x", "path": "agent/retry.py", "sha": "1", "licence": "mit", "kind": "function", "name": "retry_failed_command",
         "text": "def retry_failed_command(cmd, timeout):\n    '''Run a shell command again with a longer timeout when it timed out.'''\n" + "    pass\n" * 30},
        {"repo": "a/x", "path": "agent/retry2.py", "sha": "1", "licence": "mit", "kind": "function", "name": "retry_timeout",
         "text": "def retry_timeout(cmd):\n    '''timed out command retry with backoff'''\n" + "    pass\n" * 30},
        {"repo": "a/x", "path": "agent/retry3.py", "sha": "1", "licence": "mit", "kind": "function", "name": "command_timeout_retry",
         "text": "def command_timeout_retry(cmd):\n    '''command timeout retry'''\n" + "    pass\n" * 30},
        {"repo": "b/y", "path": "memory/summary.py", "sha": "2", "licence": "apache-2.0", "kind": "class", "name": "ContextSummarizer",
         "text": "class ContextSummarizer:\n    '''Summarise old messages when the context grows too long.'''\n" + "    pass\n" * 30},
    ]
    d = tmp_path / "corpus"
    d.mkdir()
    (d / "corpus.jsonl").write_text("\n".join(json.dumps(x) for x in docs))
    return d


def test_bm25_finds_the_matching_component_and_caps_each_repository(tmp_path, monkeypatch):
    monkeypatch.setattr(PA, "_IDX", {})
    PA.index(_corpus(tmp_path))
    got = PA.retrieve("when a command timed out, retry it with a longer timeout", k=5)
    assert got[0]["name"] == "retry_failed_command" and sum(g["repo"] == "a/x" for g in got) == PA.PER_REPO
    assert PA.by_id([got[0]["id"]])[0]["name"] == "retry_failed_command"
    assert PA.retrieve("summarise long context messages")[0]["name"] == "ContextSummarizer"
    sim = PA.similarity(got[0]["text"], got[:1])
    assert sim[got[0]["id"]] > 0.9 and PA.similarity("x = 1", got[:1])[got[0]["id"]] == 0


def test_design_is_revised_with_prior_art_and_the_build_reads_the_items_it_uses(tmp_path, monkeypatch):
    monkeypatch.setattr(PA, "_IDX", {})
    PA.index(_corpus(tmp_path))
    PA.index(tmp_path / "corpus", bench="toy")  # the run's benchmark has its own corpus
    monkeypatch.setattr(PA, "ON", True)
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")
    sent = []
    first = {"name": "retry", "slot": "tool_policy", "edit_type": "control",
             "hypothesis": "runs fail when a command timed out and is never retried with a longer timeout",
             "mechanism": "when a command timed out, retry it once with a longer timeout before the model sees it"}

    class Client:
        def chat(self, msgs, tag="", **kw):
            sent.append((tag, msgs[-1]["content"]))
            if tag.endswith("_prior"):
                cid = PA.retrieve(first["hypothesis"] + " " + first["mechanism"])[0]["id"]
                return SimpleNamespace(content=json.dumps({**first, "name": "retry_borrowed", "prior_art": [cid, "zzz"]}))
            return SimpleNamespace(content=json.dumps(first))
    cases = []
    for i in range(3):
        src = {"task_id": f"t{i}", "success": False, "trajectory_path": _traj(tmp_path, f"f{i}", 6, False)}
        cases.append({"src": src, "at": 3, "v": 0.5, "v_next": 0.0, "n_calls": 6, "ok": _traj(tmp_path, f"ok{i}", 6, True)})
    sg = M.decisive_sig({"cases": cases, "stats": {"runs": 6, "cases": 3, "v_by_point": {"0.50": 0.2}}})
    cand = M.sig_design(Client(), "toy", sg, "l1d", tmp_path, [], tmp_path, None)
    assert [t for t, _ in sent] == ["b4:toy:mcvdesign", "b4:toy:mcvdesign_prior"] and "Prior art" in sent[-1][1]
    assert cand["name"] == "retry_borrowed" and len(cand["prior_art"]["used"]) == 1  # an unknown id is dropped
    assert cand["prior_art"]["sources"][0]["licence"] == "mit"
    build = M.prior_art_build(cand)
    assert "Prior art the design draws on" in build and "retry_failed_command" in build
    monkeypatch.setattr(PA, "ON", False)
    assert M.prior_art_build(cand) == ""  # off: every build prompt is unchanged


def test_alternating_arms_are_balanced_within_and_across_signatures(monkeypatch):
    monkeypatch.setattr(PA, "ON", True)
    monkeypatch.setattr(PA, "ALT", True)
    arms = [PA.arm(c) for c in ("l1a", "l1a2", "l1a3", "l1b", "l1b2", "l1b3")]
    assert arms == [True, False, True, False, True, False]
    monkeypatch.setattr(PA, "ALT", False)
    assert all(PA.arm(c) for c in ("l1a", "l1a2"))
    monkeypatch.setattr(PA, "ON", False)
    assert not PA.arm("l1a")


def test_the_other_arm_gets_the_same_second_call_without_the_code(tmp_path, monkeypatch):
    """B-0070: with alternating arms, both arms are asked a second time; only the code differs."""
    monkeypatch.setattr(PA, "_IDX", {})
    PA.index(_corpus(tmp_path))
    monkeypatch.setattr(PA, "ON", True)
    monkeypatch.setattr(PA, "ALT", True)
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")
    first = {"name": "retry", "slot": "tool_policy", "edit_type": "control",
             "hypothesis": "runs fail when a command timed out and is never retried with a longer timeout",
             "mechanism": "when a command timed out, retry it once with a longer timeout before the model sees it"}
    sent = []

    class Client:
        def chat(self, msgs, tag="", **kw):
            sent.append((tag, msgs[-1]["content"]))
            if tag.endswith("_second"):
                return SimpleNamespace(content=json.dumps({**first, "name": "retry_second", "prior_art": []}))
            return SimpleNamespace(content=json.dumps(first))
    cases = []
    for i in range(3):
        src = {"task_id": f"t{i}", "success": False, "trajectory_path": _traj(tmp_path, f"f{i}", 6, False)}
        cases.append({"src": src, "at": 3, "v": 0.5, "v_next": 0.0, "n_calls": 6, "ok": _traj(tmp_path, f"ok{i}", 6, True)})
    sg = M.decisive_sig({"cases": cases, "stats": {"runs": 6, "cases": 3, "v_by_point": {"0.50": 0.2}}})
    assert not PA.arm("l1a2")
    cand = M.sig_design(Client(), "toy", sg, "l1a2", tmp_path, [], tmp_path, None)
    assert [t for t, _ in sent] == ["b4:toy:mcvdesign", "b4:toy:mcvdesign_second"]
    assert "Second look" in sent[-1][1] and "Prior art" not in sent[-1][1] and "```python" not in sent[-1][1]
    assert cand["name"] == "retry_second" and cand["prior_art"] == {"arm": False, "revised": True, "shown": [],
                                                                    "used": [], "sources": []}
    assert M.prior_art_build(cand) == ""


def test_corpus_rule_reads_the_licence_file_at_the_commit():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("pac", Path(__file__).resolve().parents[1] / "scripts" / "prior_art_corpus.py")
    P = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(P)
    ok = ["MIT License\n\nPermission is hereby granted, free of charge, to any person",
          "                                 Apache License\n                           Version 2.0, January 2004",
          "Redistribution and use in source and binary forms, with or without modification"]
    assert all(any(r.search(t) for r in P.PERMISSIVE) for t in ok)
    assert not any(r.search(t) for r in P.PERMISSIVE for t in ("", "GNU GENERAL PUBLIC LICENSE Version 3", "All rights reserved."))
    assert P.RULE["leak_share"] > 0 and P.RULE["licence_at_commit"]


def test_query_modes_choose_the_fields_or_ask_the_designer(monkeypatch):
    """A-0074: `nomech` leaves the mechanism out of the query; `designer` (and any query at design time) asks."""
    d = {"slot": "tool_policy", "edit_type": "control", "hypothesis": "hyp words", "mechanism": "mech words"}
    assert PA.query_text(d, "full") == "tool_policy control hyp words mech words"
    assert PA.query_text(d, "nomech") == "tool_policy control hyp words"
    import sys
    asked = []
    fake = SimpleNamespace(designer_query=lambda client, problem, design: asked.append((problem, design)) or "q words")
    monkeypatch.setitem(sys.modules, "baselines.b4_pa_query", fake)
    import baselines
    monkeypatch.setattr(baselines, "b4_pa_query", fake, raising=False)
    assert PA.query_text(d, "designer", None, "the problem") == "q words"
    assert PA.query_text(None, "full", None, "the problem") == "q words"
    assert asked == [("the problem", d), ("the problem", None)]


def test_design_time_prior_art_enters_the_design_prompt_and_the_other_arm_gets_the_section_without_code(tmp_path, monkeypatch):
    """A-0074 (b): with AT=design the arm's design prompt carries the retrieved code before a mechanism exists; the
    other arm's carries the same section without code; there is no second call; `used` keeps only shown ids."""
    import sys
    import baselines
    monkeypatch.setattr(PA, "_IDX", {})
    PA.index(_corpus(tmp_path), bench="toy")
    monkeypatch.setattr(PA, "ON", True)
    monkeypatch.setattr(PA, "ALT", True)
    monkeypatch.setattr(PA, "AT", "design")
    monkeypatch.setattr(M.C, "tree_text", lambda *a, **k: "")
    fake = SimpleNamespace(designer_query=lambda client, problem, design: "retry a command that timed out")
    monkeypatch.setitem(sys.modules, "baselines.b4_pa_query", fake)
    monkeypatch.setattr(baselines, "b4_pa_query", fake, raising=False)
    sent = []

    class Client:
        def chat(self, msgs, tag="", **kw):
            sent.append((tag, msgs[-1]["content"]))
            ids = [ln.split("]")[0].split("[")[-1] for ln in msgs[0]["content"].splitlines() if ln.startswith("### [")]
            return SimpleNamespace(content=json.dumps({
                "name": "retry", "slot": "tool_policy", "edit_type": "control",
                "hypothesis": "runs fail when a command timed out and is never retried with a longer timeout",
                "mechanism": "when a command timed out, retry it once with a longer timeout before the model sees it",
                "prior_art": ids[:1] + ["not-shown"]}))
    cases = []
    for i in range(3):
        src = {"task_id": f"t{i}", "success": False, "trajectory_path": _traj(tmp_path, f"f{i}", 6, False)}
        cases.append({"src": src, "at": 3, "v": 0.5, "v_next": 0.0, "n_calls": 6, "ok": _traj(tmp_path, f"ok{i}", 6, True)})
    sg = M.decisive_sig({"cases": cases, "stats": {"runs": 6, "cases": 3, "v_by_point": {"0.50": 0.2}}})
    assert PA.arm("l1a") and not PA.arm("l1a2")
    cand = M.sig_design(Client(), "toy", sg, "l1a", tmp_path, [], tmp_path, None)
    assert [t for t, _ in sent] == ["b4:toy:mcvdesign"]  # no second call
    assert "## Prior art: code from open-source agent harnesses" in sent[0][1] and "```python" in sent[0][1]
    pa = cand["prior_art"]
    assert pa["at"] == "design" and pa["arm"] and pa["shown"] and pa["used"] == pa["shown"][:1]
    assert pa["query"] == "retry a command that timed out" and not pa["revised"]
    sent.clear()
    cand2 = M.sig_design(Client(), "toy", sg, "l1a2", tmp_path, [], tmp_path, None)
    assert [t for t, _ in sent] == ["b4:toy:mcvdesign"]
    assert "No components were retrieved" in sent[0][1] and "```python" not in sent[0][1]
    assert cand2["prior_art"] == {"arm": False, "at": "design", "query": "", "revised": False, "shown": [],
                                  "used": [], "sources": []}
    monkeypatch.setattr(PA, "ON", False)


def test_an_empty_designer_query_falls_back_to_the_full_fields_and_says_so(monkeypatch):
    """B-0085: '' from the designer falls back to `full` when there is a design; at design time it stays empty."""
    import sys
    import baselines
    fake = SimpleNamespace(designer_query=lambda client, problem, design: "")
    monkeypatch.setitem(sys.modules, "baselines.b4_pa_query", fake)
    monkeypatch.setattr(baselines, "b4_pa_query", fake, raising=False)
    d = {"slot": "s", "edit_type": "e", "hypothesis": "h", "mechanism": "m"}
    assert PA.query(d, "designer") == ("s e h m", True)
    assert PA.query(None, "designer") == ("", True)
    assert PA.query(d, "nomech") == ("s e h", False)
