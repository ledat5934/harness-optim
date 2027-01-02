import json
from types import SimpleNamespace

from scripts import suffix_judge as S


def write_run(tmp_path, name, n_calls, check_at=None):
    ev = [{"type": "task", "instruction": "do the thing"}]
    for i in range(n_calls):
        if check_at == i:
            ev.append({"type": "llm", "check": True, "content": "aux"})
        ev.append({"type": "llm", "content": f"think {i}"})
        ev.append({"type": "step", "tool": "bash", "args": {"cmd": f"cmd{i}"}, "observation": f"out{i}"})
    p = tmp_path / name
    p.write_text(json.dumps({"events": ev}), encoding="utf-8")
    return str(p), ev


def test_split_at_call_counts_agent_responses_only(tmp_path):
    _, ev = write_run(tmp_path, "a.json", 5, check_at=1)
    i = S.split_at_call(ev, 2)
    assert ev[i]["type"] == "llm" and ev[i]["content"] == "think 2" and "check" not in ev[i]
    assert S.split_at_call(ev, 9) == len(ev)


def test_split_digest_puts_the_marker_before_the_divergent_call(tmp_path):
    p, _ = write_run(tmp_path, "a.json", 6)
    d = S.split_digest(p, 4)
    above, below = d.split(S.MARK)
    assert "cmd3" in above and "cmd4" not in above
    assert "cmd4" in below and "cmd5" in below and "[step 5]" in below  # numbering goes on across the marker
    assert d.startswith("TASK: do the thing")


def test_split_digest_keeps_only_the_end_of_a_long_prefix(tmp_path):
    p, _ = write_run(tmp_path, "a.json", 30)
    above = S.split_digest(p, 25, prefix_events=4).split(S.MARK)[0]
    assert "earlier events omitted" in above and "cmd24" in above and "cmd10" not in above


def test_split_digest_of_a_run_that_ends_at_the_divergence_point(tmp_path):
    p, _ = write_run(tmp_path, "a.json", 3)
    assert "(no steps: the run ended here)" in S.split_digest(p, 3)


def test_tally_counts_a_mistake_that_went_away_as_predicted():
    t = S.tally([(1, 0), (1, 0), (1, 1), (0, 1), (None, 0), (0, 0)], "down")
    assert t == {"n": 5, "as_predicted": 2, "opposite": 1, "ties": 2, "tie_rate": 0.4, "p": t["p"]}
    assert S.tally([(0, 1)], "up")["as_predicted"] == 1


def test_judge_caches_per_run_measure_and_call(tmp_path):
    p, _ = write_run(tmp_path, "a.json", 4)
    calls = []

    class Client:
        def chat(self, msgs, **kw):
            calls.append(msgs[0]["content"])
            return SimpleNamespace(content='{"shows": true, "step": 3, "why": "x"}')
    cache = tmp_path / "c.jsonl"
    j = S.Judge(Client(), {"m": {"definition": "a mistake", "signature": "sig"}}, cache)
    assert j(p, "m", 2) is True and j(p, "m", 2) is True and len(calls) == 1
    assert S.MARK in calls[0] and "a mistake" in calls[0]
    assert j(p, "m", 3) is True and len(calls) == 2           # another divergence point is another question
    j2 = S.Judge(Client(), {}, cache)                          # read back from the file: no new call
    assert j2(p, "m", 2) is True and len(calls) == 2


def test_judge_leaves_out_an_unreadable_answer(tmp_path):
    p, _ = write_run(tmp_path, "a.json", 2)

    class Client:
        def chat(self, msgs, **kw):
            return SimpleNamespace(content="no json here")
    assert S.Judge(Client(), {}, None)(p, "m", 1) is None
