from scripts import prior_art_leak_fp as F
from scripts import prior_art_corpus as P


def test_drop_counts_files_and_whole_packages():
    task = P.shingles("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu", 8)
    same = P.shingles("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu", 8)
    other = P.shingles("one two three four five six seven eight nine ten eleven twelve", 8)
    files = [("pkg1", same), ("pkg1", same), ("pkg1", same), ("pkg2", same), ("pkg3", other)]
    got = F.drop_counts(files, task, k=3, leak_files=3)
    assert got["files"] == 5 and got["dropped"] == 4 and got["packages_dropped_whole"] == 1 and got["packages"] == 3
    assert F.drop_counts(files, task - same, k=3, leak_files=3)["dropped"] == 0  # shared library text removed


def test_control_files_skips_rule_dirs(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("x = 1\n" * 3)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t.py").write_text("y = 2\n")
    got = F.control_files(tmp_path, 8)
    assert [p for p, _ in got] == ["pkg"]
