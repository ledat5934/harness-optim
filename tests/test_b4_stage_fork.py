"""scripts/b4_stage_fork.py: a run forked at the start of its signature stage keeps everything before it."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import b4_stage_fork as SF  # noqa: E402


def _rec(tag, phase, cand, root="/x/runs/b4B1/bench/roots/c1_a0", **kw):
    return {"run_tag": tag, "phase": phase, "cand": cand, "method": "b4", "root": root, **kw}


def test_fork_keeps_the_core_loop_and_drops_everything_a_design_shaped(tmp_path):
    out = tmp_path
    ws = out / "runs" / "b4B1" / "bench"
    for d in ("roots/c1_a0", "roots/l1a_a0", "roots/s2b3_a1", "roots/stack_l1a_l1b_on_ab", "roots/bake_lessonsx_on_cd"):
        (ws / d).mkdir(parents=True)
        (ws / d / "f.py").write_text("X = 1\n")
    calls = [{"tag": t, "content": "c"} for t in ("b4:bench:hyp", "b4:bench:impl", "b4:bench:lessons",
                                                    "b4:bench:sigdesign", "b4:bench:impl", "b4:bench:sigdesign_alt")]
    (ws / "llm_cache.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    (ws / "sigboost.json").write_text("{}")
    (ws / "l1a_design_prompt.txt").write_text("p")
    (ws / "graph.json").write_text("{}")
    recs = [_rec("b4B1_bench_c1_a0_k0_aa", "screen", "c1"),
            _rec("b4B1_bench_x_bake0", "bakeoff", "c1"),
            _rec("b4B1_bench_x_bake0", "bakeoff", "lessons_wf"),  # a lessons candidate: not a design
            _rec("b4B1_bench_x_sigtrain0", "sig_train", None, round="s1"),
            _rec("b4B1_bench_l1a_a0_k0_bb", "sig_screen", "l1a", root="/x/runs/b4B1/bench/roots/l1a_a0"),
            _rec("b4B1_bench_x_bake0_fresh", "bakeoff", "c1:fresh"),
            _rec("b4B1_bench_l1a_a0_bake0", "bakeoff", "l1a")]
    (out / "b4B1_bench.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    got = SF.fork(out, "bench", "b4B1", "b4B2")
    assert (got["records"], got["kept"], got["cache"], got["cache_kept"]) == (7, 4, 6, 3)
    new = [json.loads(l) for l in (out / "b4B2_bench.jsonl").read_text().splitlines()]
    assert [r["run_tag"] for r in new] == ["b4B2_bench_c1_a0_k0_aa", "b4B2_bench_x_bake0", "b4B2_bench_x_bake0",
                                           "b4B2_bench_x_sigtrain0"]
    assert all(r["root"] == "/x/runs/b4B2/bench/roots/c1_a0" for r in new)
    nws = out / "runs" / "b4B2" / "bench"
    assert sorted(p.name for p in (nws / "roots").iterdir()) == ["bake_lessonsx_on_cd", "c1_a0"]
    assert [json.loads(l)["tag"] for l in (nws / "llm_cache.jsonl").read_text().splitlines()] == \
        ["b4:bench:hyp", "b4:bench:impl", "b4:bench:lessons"]
    assert not (nws / "sigboost.json").exists() and not (nws / "l1a_design_prompt.txt").exists()
    assert (nws / "graph.json").exists()
    assert len((out / "b4B1_bench.jsonl").read_text().splitlines()) == 7  # the source is left as it was
    assert (ws / "roots" / "l1a_a0").exists() and len((ws / "llm_cache.jsonl").read_text().splitlines()) == 6
    try:
        SF.fork(out, "bench", "b4B1", "b4B2")
        raise AssertionError("overwrote an existing TAG")
    except SystemExit:
        pass


def test_a_confirmation_run_is_design_dependent():
    assert SF.design_dependent({"run_tag": "b4B1_bench_c1_bake0_confirm_l1a", "phase": "bakeoff", "cand": "c1:fresh"})
    assert SF.design_dependent({"phase": "fec", "cand": "l1a"}) and SF.design_dependent({"phase": "bakeoff",
                                                                                          "cand": "stack:l1a+l1b"})
    assert not SF.design_dependent({"phase": "bakeoff", "cand": "c2"})
    assert not SF.design_dependent({"phase": "bakeoff", "cand": "prune:c1"})


def test_a_source_still_running_is_forked_only_once_it_reached_its_designs(tmp_path):
    ws = tmp_path / "runs" / "b4B1" / "bench"
    (ws / "roots" / "c1_a0").mkdir(parents=True)
    cache = ws / "llm_cache.jsonl"
    cache.write_text(json.dumps({"tag": "b4:bench:hyp"}) + "\n" + json.dumps({"tag": "b4:bench:impl"}) + "\n")
    out = tmp_path / "b4B1_bench.jsonl"
    out.write_text(json.dumps(_rec("b4B1_bench_c1_a0_k0_aa", "screen", "c1")) + "\n" + '{"run_tag": "b4B1_ben')
    try:
        SF.fork(tmp_path, "bench", "b4B1", "b4B2")
        raise AssertionError("forked a run still in its core loop")
    except SystemExit:
        pass
    assert not (tmp_path / "runs" / "b4B2").exists() and not (tmp_path / "b4B2_bench.jsonl").exists()
    with cache.open("a") as f:
        f.write(json.dumps({"tag": "b4:bench:mcvdesign"}) + "\n" + '{"tag": "b4:be')
    got = SF.fork(tmp_path, "bench", "b4B1", "b4B2")
    assert (got["kept"], got["cache_kept"]) == (1, 2)  # the half-written record is left out
    assert len((tmp_path / "runs" / "b4B2" / "bench" / "llm_cache.jsonl").read_text().splitlines()) == 2


def test_every_design_family_is_a_fork_point():
    for t in ("sigdesign", "mcvdesign", "oracledesign", "oracledesign_alt", "sigdesign_alt"):
        assert SF.FIRST_DESIGN.match(f"b4:browsecomp_plus:{t}")
    assert not SF.FIRST_DESIGN.match("b4:browsecomp_plus:impl")


def test_whole_fork_keeps_every_call_and_record_but_only_of_a_stage_that_adopted_nothing(tmp_path):
    out = tmp_path
    ws = out / "runs" / "b4B1" / "bench"
    (ws / "roots" / "l1a_a0").mkdir(parents=True)
    calls = [{"tag": t, "content": "c"} for t in ("b4:bench:hyp", "b4:bench:sigdesign", "b4:bench:impl")]
    (ws / "llm_cache.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    recs = [_rec("b4B1_bench_x_sigtrain0", "sig_train", None),
            _rec("b4B1_bench_l1a_a0_bake0", "fec", "l1a", root="/x/runs/b4B1/bench/roots/l1a_a0"),
            _rec("b4B1_bench_x_bake0_confirm_l1a+l1b", "bakeoff", "l1a+l1b"),
            _rec("b4B1_bench_test", "test", None, root="/x/runs/b4B1/bench/roots/c1_a0")]
    (out / "b4B1_bench.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    (ws / "sigboost.json").write_text(json.dumps({"rounds": [{"round": 1, "chosen": "l1a"}]}))
    try:
        SF.fork(out, "bench", "b4B1", "b4B2", whole=True)
        raise AssertionError("forked a stage that adopted a design: its later rounds would be read back")
    except SystemExit:
        assert not (out / "b4B2_bench.jsonl").exists()
    (ws / "sigboost.json").write_text(json.dumps({"rounds": [{"round": 1, "chosen": None}]}))
    got = SF.fork(out, "bench", "b4B1", "b4B2", whole=True)
    assert (got["records"], got["kept"], got["cache"], got["cache_kept"]) == (4, 4, 3, 3)
    new = [json.loads(l) for l in (out / "b4B2_bench.jsonl").read_text().splitlines()]
    assert new[1]["root"] == "/x/runs/b4B2/bench/roots/l1a_a0" and new[3]["run_tag"] == "b4B2_bench_test"
    nws = out / "runs" / "b4B2" / "bench"
    assert not (nws / "roots" / "l1a_a0").exists() and not (nws / "sigboost.json").exists()


def test_whole_fork_can_reset_the_saved_held_out_runs_of_one_harness(tmp_path):
    out = tmp_path
    ws = out / "runs" / "b4B1" / "bench"
    ws.mkdir(parents=True)
    (ws / "llm_cache.jsonl").write_text(json.dumps({"tag": "b4:bench:sigdesign", "content": "c"}) + "\n")
    (ws / "sigboost.json").write_text(json.dumps({"rounds": [{"round": 1, "chosen": "l1a"}, {"round": 2}]}))
    r1 = "/x/runs/b4B1/bench/roots/l1a_a2"
    recs = [_rec("b4B1_bench_l1a_a2_sigtrain0", "sig_train", None, root=r1),          # training runs: kept
            _rec("b4B1_bench_l1a_a2_bake0_fresh", "bakeoff", "x:fresh", root=r1),      # its held-out runs: reset
            _rec("b4B1_bench_l2b_a1_fec_k0_ab", "fec", "l2b", root="/x/runs/b4B1/bench/roots/l2b_a1",
                 fork_of="/tr/a"),
            _rec("b4B1_bench_c1_bake0", "bakeoff", "c1")]                              # another harness: kept
    (out / "b4B1_bench.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    try:
        SF.fork(out, "bench", "b4B1", "b4B2", whole=True)
        raise AssertionError("an adopting source needs --reset-val")
    except SystemExit:
        pass
    got = SF.fork(out, "bench", "b4B1", "b4B2", whole=True, reset_val="l1a_a2")
    assert (got["records"], got["kept"]) == (4, 3)
    new = [json.loads(l)["run_tag"] for l in (out / "b4B2_bench.jsonl").read_text().splitlines()]
    assert new == ["b4B2_bench_l1a_a2_sigtrain0", "b4B2_bench_l2b_a1_fec_k0_ab", "b4B2_bench_c1_bake0"]


def test_fork_at_a_model_call_redoes_the_named_candidates(tmp_path):
    out = tmp_path
    ws = out / "runs" / "b4B8" / "tb2"
    for d in ("roots/c6_a0", "roots/c7_a0", "roots/c7_rev_a0", "roots/c8_a0", "roots/c10_a0", "roots/l1a_a0"):
        (ws / d).mkdir(parents=True)
        (ws / d / "f.py").write_text("X = 1\n")
    (ws / "roots" / "c8_a0_reply.txt").write_text("code")
    calls = [{"tag": t, "content": str(i)} for i, t in enumerate(("b4:tb2:hyp", "b4:tb2:impl", "b4:tb2:impl",
                                                                  "b4:tb2:impl", "b4:tb2:impl"))]
    (ws / "llm_cache.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
    (ws / "sigboost.json").write_text(json.dumps({"rounds": [{"chosen": ["l1a"]}]}))  # adopted: --whole refuses
    recs = [_rec("b4B8_tb2_c6_a0_k0_aa", "screen", "c6", root="/x/runs/b4B8/tb2/roots/c6_a0"),
            _rec("b4B8_tb2_c7_a0_k0_aa", "screen", "c7", root="/x/runs/b4B8/tb2/roots/c7_a0"),
            _rec("b4B8_tb2_c7_rev_a0_k0_aa", "screen", "c7", root="/x/runs/b4B8/tb2/roots/c7_rev_a0"),
            _rec("b4B8_tb2_c8_a0_k0_aa", "screen", "c8", root="/x/runs/b4B8/tb2/roots/c8_a0"),
            _rec("b4B8_tb2_c10_a0_k0_aa", "screen", "c10", root="/x/runs/b4B8/tb2/roots/c10_a0"),
            _rec("b4B8_tb2_x_bake0", "bakeoff", "lessons_wf")]
    (out / "b4B8_tb2.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    import pytest
    with pytest.raises(SystemExit):
        SF.fork(out, "tb2", "b4B8", "bad", at_call=3)  # no --redo
    with pytest.raises(SystemExit):
        SF.fork(out, "tb2", "b4B8", "bad", at_call=9, redo=("c8",))  # past the source's calls
    got = SF.fork(out, "tb2", "b4B8", "b4B8sg", at_call=3, redo=("c7_rev", "c8"))
    assert (got["records"], got["kept"], got["cache"], got["cache_kept"]) == (6, 4, 5, 3)
    new = [json.loads(l)["run_tag"] for l in (out / "b4B8sg_tb2.jsonl").read_text().splitlines()]
    assert new == ["b4B8sg_tb2_c6_a0_k0_aa", "b4B8sg_tb2_c7_a0_k0_aa", "b4B8sg_tb2_c10_a0_k0_aa", "b4B8sg_tb2_x_bake0"]
    roots = sorted(p.name for p in (out / "runs" / "b4B8sg" / "tb2" / "roots").iterdir())
    assert roots == ["c10_a0", "c6_a0", "c7_a0"]  # c1 of "c10" is not "c1": prefixes end at "_"
    cache = (out / "runs" / "b4B8sg" / "tb2" / "llm_cache.jsonl").read_text().splitlines()
    assert [json.loads(l)["content"] for l in cache] == ["0", "1", "2"]
    assert not (out / "runs" / "b4B8sg" / "tb2" / "sigboost.json").exists()
