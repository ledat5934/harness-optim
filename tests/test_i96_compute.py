"""I-96: attempts are packed within the benchmark's tool calls."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_pack():
    import i96_compute as Z
    a = [{"n": i, "results": [0] * n} for i, n in enumerate((5, 9, 7, 6))]
    names = lambda first: [x["n"] for x in Z.pack(a, first)]
    assert names(0) == [0, 1, 2]        # 21 calls, the fourth would make 27
    assert names(2) == [2, 3, 0]        # 18 calls, then 27
    assert [x["n"] for x in Z.pack([{"n": 0, "results": [0] * 30}, {"n": 1, "results": []}], 0)] == [0]  # the first one always counts
    assert len(Z.pack([{"results": [0] * 5}] * 4, 0)) == 4
