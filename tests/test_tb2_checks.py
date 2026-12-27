"""The verifier's messages (training tasks of Terminal-Bench 2 only) in short lines for the pipeline's designers."""
from benchmarks.terminal_bench2.adapter import failed_checks

SAID = """============================= test session starts ==============================
collected 3 items
=================================== FAILURES ===================================
_________________________________ test_first __________________________________

    def test_first():
>       assert f() == 3
E       AssertionError: two is not three
E       assert 2 == 3

../tests/test_outputs.py:12: AssertionError
=========================== short test summary info ============================
FAILED ../tests/test_outputs.py::test_first - AssertionError: two is not three
FAILED ../tests/test_outputs.py::test_second - Timeout
========================= 2 failed, 1 passed in 0.10s ==========================
"""


def test_every_failed_check_once():
    got = failed_checks(SAID)
    assert len(got) == 2
    assert got[0] == "check test_first failed: AssertionError: two is not three / assert 2 == 3"
    assert got[1] == "check test_second failed: Timeout"


def test_no_summary():
    assert failed_checks("bash: x: not found\n") == ["the checks ended with: bash: x: not found"]
