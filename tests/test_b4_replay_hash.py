"""I-46 REPLAY-HASH: a resumed run reads back a saved model answer or branch only for the content it was made for."""
import dataclasses
import json

from baselines import b4_branch as V
from baselines import b4_replay_hash as RH
from baselines import b4_repertoire as B
from baselines import common as C

T = "b4:toy:impl"


def msg(text):
    return [{"role": "user", "content": text}]


class Client:
    """Answers `live:<request>#<n>`, n counting repeats of the same request; remembers what reached it."""

    def __init__(self):
        self.asked = []

    def chat(self, msgs, tag="", **kw):
        self.asked.append(msgs[0]["content"])
        n = self.asked.count(msgs[0]["content"])
        return type("R", (), {"content": f"live:{msgs[0]['content']}#{n}"})()


def mode(monkeypatch, m):
    monkeypatch.setattr(RH, "ON", m == "1")
    monkeypatch.setattr(RH, "CHECK", m in ("1", "check"))


def first_run(monkeypatch, path, requests):
    monkeypatch.setattr(B, "RESUME", False)
    mode(monkeypatch, "0")
    r = B._Replay(Client(), path)
    return [r.chat(msg(q), tag=T).content for q in requests]


def resume(monkeypatch, path, m):
    monkeypatch.setattr(B, "RESUME", True)
    mode(monkeypatch, m)
    c = Client()
    return B._Replay(c, path), c


def test_key_is_the_request():
    assert RH.key(msg("a"), T) == RH.key(msg("a"), T)
    assert RH.key(msg("a"), T) != RH.key(msg("b"), T)
    assert RH.key(msg("a"), T) != RH.key(msg("a"), "b4:toy:critic")
    assert RH.key([{"content": "a", "role": "user"}], T) == RH.key(msg("a"), T)  # key order does not matter


def test_off_writes_hashes_and_reads_by_position(tmp_path, monkeypatch):
    p = tmp_path / "cache.jsonl"
    assert first_run(monkeypatch, p, ["p1", "p2"]) == ["live:p1#1", "live:p2#1"]
    saved = [json.loads(l) for l in p.read_text().splitlines()]
    assert [e["h"] for e in saved] == [RH.key(msg("p1"), T), RH.key(msg("p2"), T)]
    r, c = resume(monkeypatch, p, "0")
    # unchanged: an inserted call of the same kind takes the next saved answer, the shift runs to the end
    assert [r.chat(msg(q), tag=T).content for q in ["p1", "pX", "p2"]] == ["live:p1#1", "live:p2#1", "live:p2#1"]
    assert c.asked == ["p2"]


def test_on_inserted_call_goes_live_and_the_rest_still_match(tmp_path, monkeypatch):
    p = tmp_path / "cache.jsonl"
    first_run(monkeypatch, p, ["p1", "p2"])
    r, c = resume(monkeypatch, p, "1")
    assert [r.chat(msg(q), tag=T).content for q in ["p1", "pX", "p2"]] == ["live:p1#1", "live:pX#1", "live:p2#1"]
    assert c.asked == ["pX"]
    r2, c2 = resume(monkeypatch, p, "1")  # the inserted answer is saved too: a second resume calls nothing
    assert [r2.chat(msg(q), tag=T).content for q in ["p1", "pX", "p2"]] == ["live:p1#1", "live:pX#1", "live:p2#1"]
    assert c2.asked == []


def test_on_dropped_and_changed_calls(tmp_path, monkeypatch):
    p = tmp_path / "cache.jsonl"
    first_run(monkeypatch, p, ["p1", "p2", "p3"])
    r, c = resume(monkeypatch, p, "1")
    assert r.chat(msg("p1"), tag=T).content == "live:p1#1"
    assert r.chat(msg("p3"), tag=T).content == "live:p3#1"  # p2 is no longer asked: its answer stays unused
    assert r.chat(msg("p2'"), tag=T).content == "live:p2'#1"  # a changed request never gets the stale answer
    assert r.chat(msg("p1"), tag="b4:toy:critic").content == "live:p1#1"  # same text, other kind of call: live
    assert c.asked == ["p2'", "p1"]


def test_on_repeats_of_one_request_first_saved_first(tmp_path, monkeypatch):
    p = tmp_path / "cache.jsonl"
    assert first_run(monkeypatch, p, ["p1", "p1"]) == ["live:p1#1", "live:p1#2"]
    r, c = resume(monkeypatch, p, "1")
    assert [r.chat(msg("p1"), tag=T).content for _ in range(3)] == ["live:p1#1", "live:p1#2", "live:p1#1"]
    assert c.asked == ["p1"]


def test_on_answers_saved_before_the_change_are_read_by_position(tmp_path, monkeypatch):
    p = tmp_path / "cache.jsonl"
    p.write_text("".join(json.dumps(e) + "\n" for e in [
        {"tag": T, "content": "old0"}, {"tag": T, "content": "old1"},
        {"tag": T, "content": "new2", "h": RH.key(msg("p2"), T)}]))
    r, c = resume(monkeypatch, p, "1")
    assert [r.chat(msg(q), tag=T).content for q in ["q0", "q1", "p2", "pZ"]] == ["old0", "old1", "new2", "live:pZ#1"]
    assert c.asked == ["pZ"]
    # a tag that differs from the next unhashed answer still drops the tail, as before
    p.write_text(json.dumps({"tag": T, "content": "a"}) + "\n" + json.dumps({"tag": T, "content": "b"}) + "\n")
    r, c = resume(monkeypatch, p, "1")
    assert r.chat(msg("x"), tag="b4:toy:critic").content == "live:x#1"
    assert r.chat(msg("y"), tag=T).content == "live:y#1"
    assert [json.loads(l)["content"] for l in p.read_text().splitlines()] == ["live:x#1", "live:y#1"]


def test_check_reports_and_still_reads_by_position(tmp_path, monkeypatch, capsys):
    p = tmp_path / "cache.jsonl"
    first_run(monkeypatch, p, ["p1"])
    r, c = resume(monkeypatch, p, "check")
    assert r.chat(msg("pX"), tag=T).content == "live:p1#1"
    assert "saved answer 0 was made for another request" in capsys.readouterr().out
    r, c = resume(monkeypatch, p, "check")
    assert r.chat(msg("p1"), tag=T).content == "live:p1#1"
    assert "another request" not in capsys.readouterr().out


def test_stale_branch():
    assert not RH.stale_branch({}, "abc")
    assert not RH.stale_branch({"root_hash": "abc"}, None)
    assert not RH.stale_branch({"root_hash": "abc"}, "abc")
    assert RH.stale_branch({"root_hash": "abc"}, "abd")


@dataclasses.dataclass
class Res:
    success: bool = True
    steps: int = 1
    tokens: int = 0
    error: str = ""


def test_saved_branch_of_other_code_is_run_again(tmp_path, monkeypatch):
    root = tmp_path / "c7_a0"
    (root / "variants" / "verifier").mkdir(parents=True)
    src = root / "variants" / "verifier" / "default.py"
    src.write_text("X = 1\n")
    runs = []

    class Ad:
        @staticmethod
        def run_episode(task_id, h, bl, split="", run_tag=""):
            runs.append(run_tag)
            return Res()

    monkeypatch.setattr(C, "adapter", lambda bench: Ad)
    monkeypatch.setattr(C, "LazyHarness", lambda r: None)
    out = tmp_path / "recs.jsonl"
    srcs = [{"task_id": "t1", "success": False, "trajectory_path": str(tmp_path / "none.json")}]

    def go(m, resume_):
        monkeypatch.setattr(B, "RESUME", resume_)
        mode(monkeypatch, m)
        return V.run_forks("toy", "train", srcs, root, None, "TAG_toy_c7_a0", out, (), workers=1)

    go("0", False)
    assert len(runs) == 1
    rec = json.loads(out.read_text().splitlines()[0])
    assert rec["root_hash"] == C.tree_hash(root)
    go("1", True)  # same code: the saved branch is read back
    assert len(runs) == 1
    src.write_text("X = 2\n")  # other code built into the same attempt directory
    go("0", True)  # unchanged without the flag: the old branch is read back
    assert len(runs) == 1
    go("check", True)
    assert len(runs) == 1
    go("1", True)
    assert len(runs) == 2


def test_default_mode_is_off():
    import importlib
    import os
    old = os.environ.pop("B4_REPLAY_HASH", None)
    try:
        m = importlib.reload(RH)
        assert m.MODE == "0" and not m.ON and not m.CHECK
    finally:
        if old is not None:
            os.environ["B4_REPLAY_HASH"] = old
        importlib.reload(RH)
