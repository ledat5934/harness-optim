import json
from pathlib import Path

import scripts.i75_stage2 as S
from baselines import b4_comp as P
from baselines import common as C


def test_start_root(monkeypatch, tmp_path):
    monkeypatch.delenv("B4_START_ROOT", raising=False)
    assert P.start_root() == Path(C.H0_ROOT)
    monkeypatch.setenv("B4_START_ROOT", str(tmp_path))
    assert P.start_root() == tmp_path


def test_start_runs_complete_resumable_and_never_the_test_set(monkeypatch, tmp_path):
    tasks = {"train": ("tr", ["a", "b"]), "val": ("va", ["c"]), "test": ("te", ["z"])}
    monkeypatch.setattr(C, "protocol_tasks", lambda *a: tasks)
    monkeypatch.setattr(C, "tree_hash", lambda p: "hash0000")
    out, calls, fail = tmp_path / "o.jsonl", [], {"b"}

    def ev(bench, split, ids, root, client, tag, o, workers, label):
        calls.append((split, tuple(ids), label["roll"]))
        with open(o, "a") as f:
            for t in ids:
                err = "LLMError: x" if t in fail else None
                f.write(json.dumps({"task_id": t, "success": True, "error": err, "root_hash": "hash0000", **label}) + "\n")
        fail.clear()
    monkeypatch.setattr(C, "evaluate", ev)
    cfg = {"name": "medium", "k": 2, "workers": 1}
    S.start_runs("x", tmp_path, out, None, cfg, 2)
    n = len(calls)
    s = S.start_runs("x", tmp_path, out, None, cfg, 2)
    assert calls[n:] == [("tr", ("b",), 1)]  # only the run that raised is run again
    assert len(s["h0_train"]) == 4 and len(s["h0_val"]) == 2 and s["h0_test"] == []
    assert all(c[0] != "te" for c in calls)


def test_a_start_harness_that_does_not_replay_stops_the_stage(monkeypatch, tmp_path):
    import pytest
    runs = [{"task_id": str(i), "error": None} for i in range(20)]
    bad = {"n": 0}
    monkeypatch.setattr(P, "ref_cache", lambda *a: tmp_path)
    monkeypatch.setattr(P.D, "run_diff", lambda b, s, srcs, *a, **k: [{"branched": i < bad["n"]} for i in range(len(srcs))])
    assert S.replays_itself("x", "tr", runs, tmp_path, None) == (16, 16)
    bad["n"] = 5
    with pytest.raises(SystemExit):
        S.replays_itself("x", "tr", runs, tmp_path, None)


def test_recorder_marks_auxiliary_calls_by_their_tag():
    from types import SimpleNamespace as N

    from benchmarks.common import Recorder
    rec = Recorder("b", "t", "r")
    r = lambda **k: N(content="", tool_calls=[], prompt_tokens=1, completion_tokens=1, cost=0.0, message={}, **k)
    rec.llm(r(tag="h:b"), step=0)
    rec.llm(r(tag="check:audit"), step=0)      # recorded like an agent turn by the harness: still told apart
    rec.llm(r(tag="check:audit"), step=0, check="mine")
    rec.llm(r(tag="h:b:check"), step=0)
    rec.llm(r(), step=0)                       # a client that sets no tag: as before
    assert [e.get("check") for e in rec.events] == [None, "check:audit", "mine", "h:b:check", None]


def test_a_replay_serves_an_auxiliary_answer_only_to_the_auxiliary_call():
    ev = [{"type": "llm", "content": "agent 1"}, {"type": "llm", "content": "audit", "check": "check:audit"},
          {"type": "llm", "content": "agent 2"}]
    calls = [("h:b", "agent 1"), ("check:audit", "audit"), ("h:b", "agent 2")]
    ref = P.D.DiffLLM(None, ev)
    assert [ref.chat([{"role": "user", "content": t}], tag=t).content for t, _ in calls] == [c for _, c in calls]
    again = P.D.DiffLLM(None, ev, ref=ref.hashes, dry=True, checks=ref.check_hashes)
    out = [again.chat([{"role": "user", "content": t}], tag=t) for t, _ in calls]
    assert [o.content for o in out] == [c for _, c in calls] and [o.tag for o in out] == [t for t, _ in calls]
    assert not again.live
