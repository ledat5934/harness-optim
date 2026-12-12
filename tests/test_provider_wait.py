"""Time a model call spends before its answering request (quota windows, retries) is the provider's, not the agent's:
llm.provider_waited counts it per thread, and the Terminal-Bench 2 agent time limit leaves it out."""
import threading
import time

import llm


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = body if isinstance(body, str) else ""

    def json(self):
        return self._body


def test_quota_wait_and_retries_count_as_provider_time_but_the_answer_does_not(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")
    c = llm.LLM(model="m", base_url="http://gw")
    seq = [_Resp(429, "The usage limit has been reached (reset after 3s)"), _Resp(502, "bad gateway"),
           _Resp(200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                       "usage": {"prompt_tokens": 1, "completion_tokens": 1}})]
    clock = {"t": 1000.0}
    slept = []

    def post(*a, **k):
        r = seq.pop(0)
        clock["t"] += 7.0 if r.status_code == 200 else 0.5  # the answering request takes 7 s
        return r
    monkeypatch.setattr(c._session, "post", post)
    monkeypatch.setattr(llm.time, "time", lambda: clock["t"])
    monkeypatch.setattr(llm.time, "sleep", lambda s: (slept.append(s), clock.__setitem__("t", clock["t"] + s)))
    monkeypatch.setattr(llm.random, "random", lambda: 0.0)
    monkeypatch.setattr(c, "_finish", lambda data, latency, tag, body=None: latency)
    monkeypatch.setattr(c, "_check_budget", lambda: None)
    before = llm.provider_waited()
    assert c._chat([{"role": "user", "content": "x"}], None, "t", None, None, None, None, None) == 7.0
    # the quota wait (its reset time and a margin) + 1 s backoff + two failed requests of 0.5 s; the 7 s answer is
    # the model's own time
    assert len(slept) == 2 and slept[0] >= 3 and slept[1] == 1.0
    assert abs(llm.provider_waited() - before - (sum(slept) + 1.0)) < 1e-9


def test_provider_time_is_counted_per_thread():
    got = {}

    def other():
        llm._waited(50.0)
        got["other"] = llm.provider_waited()
    base = llm.provider_waited()
    t = threading.Thread(target=other)
    t.start()
    t.join()
    assert got["other"] == 50.0 and llm.provider_waited() == base


def test_terminal_bench_agent_time_leaves_out_provider_time(monkeypatch):
    from benchmarks.terminal_bench2 import adapter as A
    env = A.TB2Env.__new__(A.TB2Env) if hasattr(A, "TB2Env") else None
    if env is None:  # the adapter's environment class, whatever its name
        cls = next(v for v in vars(A).values() if isinstance(v, type) and hasattr(v, "elapsed") and hasattr(v, "step"))
        env = cls.__new__(cls)
    now = time.time()
    env.t0, env.w0 = now - 1000.0, llm.provider_waited()
    llm._waited(900.0)  # 900 of those 1000 s were a quota window
    assert 99.0 < env.elapsed() < 102.0


REVOKED = ('{"error":{"message":"[codex/m] [401]: {\\n  \\"error\\": {\\n    \\"message\\": \\"Encountered invalidated '
           'oauth token for user, failing request\\",\\n    \\"code\\": \\"token_revoked\\"}}"}}')
OK = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}


def _client(monkeypatch, seq):
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy")
    c = llm.LLM(model="m", base_url="http://gw")
    clock, slept = {"t": 1000.0}, []

    def post(*a, **k):
        r = seq.pop(0)
        clock["t"] += 2.0 if r.status_code == 200 else 0.5
        return r
    monkeypatch.setattr(c._session, "post", post)
    monkeypatch.setattr(llm.time, "time", lambda: clock["t"])
    monkeypatch.setattr(llm.time, "sleep", lambda s: (slept.append(s), clock.__setitem__("t", clock["t"] + s)))
    monkeypatch.setattr(llm.random, "random", lambda: 0.0)
    monkeypatch.setattr(c, "_finish", lambda data, latency, tag, body=None: latency)
    monkeypatch.setattr(c, "_check_budget", lambda: None)
    return c, slept


def test_an_account_that_lost_its_sign_in_is_waited_for_like_a_quota_window(monkeypatch):
    c, slept = _client(monkeypatch, [_Resp(503, REVOKED), _Resp(503, REVOKED), _Resp(200, OK)])
    before = llm.provider_waited()
    assert c._chat([{"role": "user", "content": "x"}], None, "t", None, None, None, None, None) == 2.0
    assert slept == [llm.AUTH_WAIT, llm.AUTH_WAIT]  # no retry attempt spent: a plain 503 would back off 1, 2 s
    assert abs(llm.provider_waited() - before - (2 * llm.AUTH_WAIT + 1.0)) < 1e-9  # provider time, not the agent's


def test_accounts_that_keep_refusing_fail_the_call_and_the_gateways_own_401_is_no_wait(monkeypatch):
    monkeypatch.setattr(llm, "AUTH_WAIT_MAX_N", 3)
    c, slept = _client(monkeypatch, [_Resp(503, REVOKED) for _ in range(4)])
    try:
        c._chat([{"role": "user", "content": "x"}], None, "t", None, None, None, None, None)
        raise AssertionError("expected LLMError")
    except llm.LLMError as e:
        assert "refused 3 times" in str(e)
    assert slept == [llm.AUTH_WAIT] * 3
    c, slept = _client(monkeypatch, [_Resp(401, '{"error": "invalid api key"}')])
    try:
        c._chat([{"role": "user", "content": "x"}], None, "t", None, None, None, None, None)
        raise AssertionError("expected LLMError")
    except llm.LLMError:
        pass
    assert slept == []
