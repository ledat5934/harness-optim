from scripts import fair_tb2 as F


def rec(tag, task, ok=False, err=None, tokens=10, steps=2):
    return {"run_tag": tag, "task_id": task, "success": ok, "error": err, "tokens": tokens, "steps": steps}


def test_by_roll_keeps_only_the_asked_rolls_and_test_tags():
    recs = [rec("b4v17_terminal_bench2_test_r11", "a"), rec("b4v17_terminal_bench2_test_r3", "a"),
            rec("b4v17_terminal_bench2_testctrl", "a"), rec("h0_terminal_bench2_test_r11", "a")]
    got = F.by_roll(recs, "b4v17_terminal_bench2", {11, 12})
    assert sorted(got) == [11] and len(got[11]) == 1


def test_first_valid_draw_decides_and_a_harness_error_is_not_undone_by_the_second_pass():
    t = "b4v17_terminal_bench2_test_r11"
    runs = {11: [rec(t, "a", err="LLMError: failed after 3 retries"),       # infrastructure: left out
                 rec(t, "a", err="ValueError: embedded null byte"),         # the harness raised: a failure
                 rec(t, "a", ok=True),                                      # second pass: does not count
                 rec(t, "b", err="RuntimeError: docker run failed: x"),     # infrastructure only: no draw
                 rec(t, "c", err="RuntimeError: copy tests failed: x"), rec(t, "c", ok=True)]}
    assert F.share(runs, err_fail=True) == {"a": 0.0, "c": 1.0}
    assert F.share(runs, err_fail=False) == {"a": 1.0, "c": 1.0}


def test_share_is_per_task_over_rolls():
    runs = {11: [rec("x_test_r11", "a", ok=True)], 12: [rec("x_test_r12", "a")],
            13: [rec("x_test_r13", "a", ok=True)], 14: [rec("x_test_r14", "a", ok=True)]}
    assert F.share(runs, err_fail=True) == {"a": 0.75}


def test_perm_null_and_clear_effect():
    m, p, ci = F.perm([0.0] * 10)
    assert m == 0 and p == 1.0
    m, p, (lo, hi) = F.perm([0.2] * 12, n=4000)
    assert abs(m - 0.2) < 1e-9 and p < 0.01 and lo - 1e-9 <= 0.2 <= hi + 1e-9


def test_main_reads_both_machines(tmp_path, capsys):
    import json
    b, a = tmp_path / "b", tmp_path / "a"
    b.mkdir(), a.mkdir()
    rows_b = [rec(f"b4v17_terminal_bench2_test_r{k}", t, ok=(t == "t1")) for k in range(11, 13) for t in ("t1", "t2")]
    rows_b += [rec(f"h0_terminal_bench2_test_r{k}", t) for k in range(11, 13) for t in ("t1", "t2")]
    (b / "rerun_terminal_bench2.jsonl").write_text("\n".join(map(json.dumps, rows_b)))
    rows_a = [rec(f"b4v17_terminal_bench2_test_r{k}", t, ok=True) for k in range(2, 6) for t in ("t1", "t2")]
    rows_a += [rec(f"h0_terminal_bench2_test_r{k}", t) for k in range(2, 6) for t in ("t1", "t2")]
    (a / "rerun_terminal_bench2.jsonl").write_text("\n".join(map(json.dumps, rows_a)))
    (a / "h0_terminal_bench2.jsonl").write_text("\n".join(json.dumps(rec("h0_terminal_bench2_test_r1", t))
                                                          for t in ("t1", "t2")))
    own = [dict(rec("b4tb2v8_terminal_bench2_test", t, ok=True), split="test", root_hash="5dd4d1b4cfcc")
           for t in ("t1", "t2")]
    own += [dict(rec("b4tb2v8_terminal_bench2_test", t), split="test", root_hash=None) for t in ("t1", "t2")]
    (a / "b4tb2v8_terminal_bench2.jsonl").write_text("\n".join(map(json.dumps, own)))
    F.main(["--b-dir", str(b), "--a-dir", str(a), "--rolls", "11-12"])
    out = capsys.readouterr().out
    assert "b4v17 - h0: +50.0 pts" in out                       # B: t1 always, t2 never, H0 never
    assert "A rolls [1, 2, 3, 4, 5] / [1, 2, 3, 4, 5]): +100.0 pts" in out  # the other root's records are left out
    assert "mean of A and B differences: +75.0 pts" in out
