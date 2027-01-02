"""B4 I-29 pilot helpers: baselines/b4_pa_query.py (designer query, blind relevance judge)."""
from baselines import b4_pa_query as QY
from baselines import b4_prior_art as PA

D = {"slot": "agent_loop", "edit_type": "control", "hypothesis": "runs stall after long replies",
     "mechanism": "when reply_chars > 4000, ask for a summary"}
ITEM = {"id": "r1", "repo": "org/fw", "path": "agent/memory.py", "name": "truncate", "licence": "MIT",
        "text": "def truncate(history):\n    return history[-10:]\n" + "x" * 3000}


class Fake:
    def __init__(self, content="", fail=False):
        self.content, self.fail, self.seen = content, fail, None

    def chat(self, msgs, tag="", max_tokens=None, fallback_no_reasoning=False):
        if self.fail:
            raise RuntimeError("gateway down")
        self.seen = msgs

        class R:
            pass
        r = R()
        r.content = self.content
        return r


def test_designer_query_after_the_design_uses_the_same_conversation():
    c = Fake("Search words: ContextWindow, truncate_history, summarize_messages; token_limit, truncate_history!")
    q = QY.designer_query(c, "design prompt", D)
    assert q == "ContextWindow truncate_history summarize_messages token_limit"
    assert c.seen[0] == {"role": "user", "content": "design prompt"}
    assert c.seen[1]["role"] == "assistant" and '"mechanism"' in c.seen[1]["content"]
    assert c.seen[2]["content"] == QY.ASK_AFTER and "not your mechanism" in QY.ASK_AFTER


def test_designer_query_before_the_design_is_one_message():
    c = Fake("loop_detection repeated_action")
    assert QY.designer_query(c, "design prompt", None) == "loop_detection repeated_action"
    assert len(c.seen) == 1 and c.seen[0]["content"].startswith("design prompt") and QY.ASK_BEFORE in c.seen[0]["content"]
    assert "mechanism" not in QY.ASK_BEFORE


def test_designer_query_empty_on_failure_or_no_words():
    assert QY.designer_query(Fake(fail=True), "p", D) == ""
    assert QY.designer_query(Fake("... ! ?"), "p", D) == ""


def test_terms_cap_and_dedupe():
    assert QY.terms("a1 B2 b2 c3", cap=2) == "a1 B2"
    assert QY.terms("") == ""


def test_judge_is_blind_and_sees_the_chunk_as_shown():
    c = Fake('```json\n{"relevant": true}\n```')
    assert QY.judge(c, "runs stall after long replies", ITEM) is True
    msg = c.seen[0]["content"]
    assert "runs stall" in msg and "def truncate" in msg and "# ... (cut)" in msg
    assert "reply_chars" not in msg  # the mechanism is not shown (the caller passes the problem only)
    assert QY.CHARS == PA.CHARS


def test_judge_parses_or_says_none():
    assert QY.judge(Fake('{"relevant": false}'), "p", ITEM) is False
    assert QY.judge(Fake('relevant: TRUE'), "p", ITEM) is True
    assert QY.judge(Fake("cannot tell"), "p", ITEM) is None
    assert QY.judge(Fake(fail=True), "p", ITEM) is None
