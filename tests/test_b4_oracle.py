"""I-17 ORACLE (baselines/b4_oracle.py): references of training tasks localise where a failed run went wrong.
Synthetic data only: a two-row dataset shard with encrypted ids, a two-app API documentation, toy trajectories."""
import base64
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from baselines import b4_oracle as O  # noqa: E402
from benchmarks.browsecomp_plus.prepare_subset import CANARY  # noqa: E402


def _enc(s: str) -> str:  # the dataset's scheme (prepare_subset._decrypt is its inverse)
    raw = s.encode()
    h = hashlib.sha256(CANARY.encode()).digest()
    key = h * (len(raw) // len(h)) + h[: len(raw) % len(h)]
    return base64.b64encode(bytes(a ^ b for a, b in zip(raw, key))).decode()


def test_bcp_refs_read_only_the_ids_asked_for(tmp_path):
    import pytest
    pa = pytest.importorskip("pyarrow")  # installed where BrowseComp-Plus runs
    import pyarrow.parquet as pq
    doc = lambda i: {"docid": _enc(i), "text": "body", "url": ""}  # noqa: E731
    pq.write_table(pa.Table.from_pylist([
        {"query_id": "7", "query": "q", "answer": "a", "gold_docs": [doc("11")], "negative_docs": [],
         "evidence_docs": [doc("11"), doc("12")]},
        {"query_id": "8", "query": "q", "answer": "a", "gold_docs": [doc("21")], "negative_docs": [],
         "evidence_docs": [doc("21")]}]), tmp_path / "s.parquet")
    got = O.bcp_refs(["7"], files=[tmp_path / "s.parquet"])
    assert got == {"7": {"gold": ["11"], "evidence": ["11", "12"]}}  # query 8 is never read into the result


def test_aw_refs_name_the_reference_solution_apis(tmp_path):
    docs = tmp_path / "data" / "api_docs" / "standard"
    docs.mkdir(parents=True)
    (docs / "spotify.json").write_text(json.dumps({
        "show_song": {"app_name": "spotify", "api_name": "show_song", "method": "GET", "path": "/spotify/songs/{song_id}"},
        "login": {"app_name": "spotify", "api_name": "login", "method": "POST", "path": "/spotify/auth/token"}}))
    (docs / "supervisor.json").write_text(json.dumps({
        "complete_task": {"app_name": "supervisor", "api_name": "complete_task", "method": "POST",
                          "path": "/supervisor/complete_task"}}))
    gt = tmp_path / "data" / "tasks" / "t1" / "ground_truth"
    gt.mkdir(parents=True)
    (gt / "api_calls.json").write_text(json.dumps([
        {"method": "POST", "url": "/spotify/auth/token", "data": {}},
        {"method": "GET", "url": "/spotify/songs/12", "data": {}},
        {"method": "POST", "url": "/supervisor/complete_task", "data": {}}]))
    assert O.aw_refs(["t1", "t2"], root=tmp_path) == {"t1": {"apis": ["spotify.login", "spotify.show_song"]}}


def _search(*ids):
    return {"type": "step", "tool": "search", "args": {"query": "x"},
            "observation": json.dumps([{"docid": d, "score": 1.0, "snippet": "s"} for d in ids])}


def _open(d):
    return {"type": "step", "tool": "get_document", "args": {"docid": d}, "observation": "{}"}


FIN = {"type": "step", "tool": "finish", "args": {"answer": "x"}, "observation": "ok"}
REF = {"gold": ["11"], "evidence": ["11", "12"]}


def test_bcp_labels_say_what_went_wrong_and_where():
    lab = lambda ev, ok=False: O.label("browsecomp_plus", ev, ok, REF)  # noqa: E731
    assert lab([_search("1", "2"), _search("3"), FIN]) == {
        "category": "not_found", "hurt": 3, "progress": [0, 0, 0], "rank": None}
    got = lab([_search("1"), _search("5", "12"), _search("4"), FIN])
    assert (got["category"], got["hurt"], got["rank"], got["progress"]) == ("found_not_read", 2, 2, [0, 1, 1, 1])
    got = lab([_search("11"), _open("11"), FIN])
    assert (got["category"], got["hurt"], got["progress"]) == ("read_not_solved", 3, [1, 2, 2])
    assert lab([_search("11"), _open("11"), FIN], ok=True) is None
    assert O.label("browsecomp_plus", [FIN], False, None) is None


def test_aw_labels_from_the_code_the_run_executed():
    ref = {"apis": ["spotify.login", "spotify.show_song"]}
    code = lambda c: {"type": "step", "tool": "execute", "args": {"code": c}, "observation": ""}  # noqa: E731
    ev = [code("apis.spotify.login(username=u)"), code("apis.supervisor.complete_task()")]
    got = O.label("appworld", ev, False, ref)
    assert (got["category"], got["hurt"], got["missing"], got["progress"]) == ("missing_call", 2, 1, [0.5, 0.5])
    ev = [code("t = apis.spotify.login(username=u)\ns = apis.spotify.show_song (song_id=1)"),
          code("apis.supervisor.complete_task()")]
    assert O.label("appworld", ev, False, ref)["category"] == "calls_made_not_solved"


def test_timed_actionability_needs_the_condition_before_the_damage():
    labs = {"a": {"hurt": 2}, "b": {"hurt": 5}}
    row = lambda s, left=9: {"step": s, "steps_left": left}  # noqa: E731
    pairs = [({"path": "a", "ok": False}, row(3)),          # one step after the hurt step: still in time
             ({"path": "b", "ok": False}, row(7)),          # two steps after: too late
             ({"path": "c", "ok": False}, row(1)),          # no label: not counted
             ({"path": "a", "ok": True}, row(1)),           # solved: not counted
             ({"path": "b", "ok": False}, None)]            # never holds: not counted
    assert O.timed(pairs, labs) == 0.5
    assert O.timed([({"path": "a", "ok": False}, row(1, left=2))], labs) == 0.0  # in time, but no steps left
    assert O.timed([], labs) is None


def test_profile_names_categories_and_never_task_content():
    labs = {"a": {"category": "not_found"}, "b": {"category": "found_not_read"}, "c": {"category": "not_found"}}
    prof = O.profile(["a", "b", "c", "d"], labs, "browsecomp_plus")
    assert prof == {"labelled": 3, "categories": {"not_found": 2, "found_not_read": 1}}
    text = O.profile_text(prof, "browsecomp_plus")
    assert "- 2 of 3: no document holding the answer" in text and "- 1 of 3: such a document appeared" in text
    assert O.profile_text({"labelled": 0}, "browsecomp_plus") == ""


def test_a_design_holding_a_reference_id_or_a_seen_title_is_caught():
    refs = {"7": REF, "8": {"gold": ["4021"], "evidence": []}}
    assert O.leaks('if docid == "12": open_it()', refs) == ["12"]
    assert O.leaks("n = 12  # twelve results", refs) == []          # a small number is a threshold
    assert O.leaks("limit = 4021", refs) == ["4021"] and O.leaks("limit = 4000", refs) == []
    ev = {"r": [{"type": "step", "tool": "search", "args": {"query": "x"}, "observation": json.dumps(
        [{"docid": "30523", "score": 1.0, "snippet": "---\ntitle: The Long History of Example Valley\n---\nbody"}])}]}
    seen = O.observed([{"trajectory_path": "r"}], ev.__getitem__)
    assert seen == {"ids": {"30523"}, "titles": {"the long history of example valley"}}
    assert O.leaks('d = "30523"', refs, seen) == ["30523"] and O.leaks("d = 30523", refs, seen) == []
    assert O.leaks('t = "The Long History of Example Valley"', refs, seen) == ["The Long History of Example Valley"]
    assert O.leaks('t = "history of example valley"', refs, seen) == ["history of example valley"]
    assert O.leaks('t = "history"', refs, seen) == []                # a common word is not a title
    assert O.leaks("def f(:", refs, seen) == []                       # code that does not parse: quoted strings only


def test_oracle_cases_are_decisive_states_found_without_forks():
    llm = {"type": "llm", "content": ""}
    ev = {"a": [llm, _search("1"), llm, _search("12"), llm, _search("3"), llm, FIN],   # seen at step 2, never opened
          "b": [llm, _search("1"), llm, FIN],                                           # never seen
          "c": [llm, _search("12"), llm, _open("12"), llm, FIN]}                        # opened, still wrong
    recs = [{"task_id": t, "trajectory_path": p, "success": False} for t, p in (("7", "a"), ("7", "b"), ("7", "c"))]
    labs = O.labels("browsecomp_plus", recs, {"7": REF}, ev.__getitem__)
    cs = O.cases(recs, labs, ev.__getitem__)
    assert [(c["src"]["trajectory_path"], c["at"], c["next_at"], c["hurt"], c["rank"]) for c in cs] == [("a", 2, 3, 2, 1)]
    both = O.cases(recs, labs, ev.__getitem__, categories=("found_not_read", "read_not_solved"))
    assert [(c["category"], c["at"], c["next_at"]) for c in both] == [("found_not_read", 2, 3), ("read_not_solved", 2, None)]
    sig = O.oracle_sig(cs, "browsecomp_plus", n_runs=3)
    assert sig["family"] == "oracle" and sig["runs"] == ["a"] and sig["stats"]["categories"] == {"found_not_read": 1}
    h0, h1 = O.halves(both)
    assert sorted(map(id, h0 + h1)) == sorted(map(id, both))


def test_state_precision_counts_where_opening_a_shown_document_is_the_progress():
    ev = {"a": [_search("1"), _search("12"), _search("3"), FIN]}
    rows = {"a": [{"step": i} for i in range(1, 5)]}
    got = O.state_precision(lambda r: r["step"] >= 2, [{"task_id": "7", "trajectory_path": "a"}], {"7": REF},
                            rows.__getitem__, ev.__getitem__)
    assert got == {"holds": 3, "positive": 3, "precision": 1.0}
    got = O.state_precision(lambda r: True, [{"task_id": "7", "trajectory_path": "a"}], {"7": REF},
                            rows.__getitem__, ev.__getitem__)
    assert got == {"holds": 4, "positive": 3, "precision": 0.75}


def test_lookahead_scores_progress_against_the_saved_run_from_the_fork_point():
    llm = {"type": "llm", "content": ""}
    saved = [llm, _search("1"), llm, _search("12"), llm, FIN]           # evidence seen at step 2, never opened
    better = [llm, _search("1"), llm, _open("12")]                       # the fork opens it at step 2
    worse = [llm, _search("1"), llm, _search("3")]                       # the fork misses it at step 2
    none = [llm, _search("1")]                                           # the fork made no new step
    ev = {"s": saved, "b": better, "w": worse, "n": none}
    fork = lambda p: {"task_id": "7", "branched": True, "trajectory_path": p, "fork_of": "s", "fork_call": 1}  # noqa: E731
    got = O.lookahead("browsecomp_plus", [fork("b"), fork("w"), fork("n"), {**fork("b"), "task_id": "9"}],
                      {"7": REF}, ev.__getitem__)
    assert got == {"n": 2, "up": 1, "down": 1, "net": 0, "mean": 0.0}


def test_proxy_strength_on_the_current_runs():
    ev = {"a": [_search("11"), _open("11"), FIN], "b": [_search("11"), _open("11"), FIN], "c": [_search("1"), FIN]}
    recs = [{"task_id": "7", "trajectory_path": p, "success": ok} for p, ok in (("a", True), ("b", False), ("c", False))]
    got = O.proxy_strength("browsecomp_plus", recs, {"7": REF}, ev.__getitem__)
    assert got == {"reached": 2, "not_reached": 1, "p_solved_reached": 0.5, "p_solved_not": 0.0}
