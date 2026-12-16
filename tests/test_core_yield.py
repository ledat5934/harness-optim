"""scripts/core_yield.py: parsing of the core-round lines of a pipeline log."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("core_yield", Path(__file__).parent.parent / "scripts" / "core_yield.py")
Y = importlib.util.module_from_spec(spec)
spec.loader.exec_module(Y)

LOG = """\
  [b4 terminal_bench2] round 2 c7 verifier/check_claims: `finish_rejects` up obs={'score': 0.0} when=`is_finish == 1` {'runs': 29, 'n_runs': 40, 'in_failed': 0.783, 'in_success': 0.647}
  [b4 terminal_bench2] round 2 c7: cover=0.135 shift={'n': 4} outcome={'W': 0, 'L': 1, 'n': 4, 'p': 1.0} -> INEFFECTIVE: the code did not cause the behaviour
  [b4 terminal_bench2] round 2 c8 agent_loop/explore: `steps` down obs={'score': 0.0} when=`is_finish == 1` {'runs': 40, 'n_runs': 40, 'in_failed': 1.0, 'in_success': 1.0}
  [b4 terminal_bench2] round 2 c8: cover=1.0 shift={'n': 12} outcome={'W': 3, 'L': 0, 'n': 12, 'p': 0.1} -> SUPPORTED on training runs (behaviour changed as predicted)
  [b4 terminal_bench2] round 2: [('c7', 'verifier', 'INEFFECTIVE'), ('c8', 'agent_loop', 'SUPPORTED and MERGED (held-out runs agree)')] -> merged c8
  [b4 terminal_bench2] round 2: [('c7', 'verifier', 'INEFFECTIVE'), ('c8', 'agent_loop', 'SUPPORTED and MERGED (held-out runs agree)')] -> merged c8
"""


def test_parse(tmp_path):
    f = tmp_path / "b4X_terminal_bench2.log"
    f.write_text(LOG)
    rows = Y.probed([str(f)])
    assert [(r["key"], r["slot"], r["v"], r["cover"]) for r in rows] == [
        ((2, "c7"), "verifier", "INEFFECTIVE", 0.135), ((2, "c8"), "agent_loop", "SUPPORTED on training runs", 1.0)]
    assert rows[0]["bench"] == "tb2" and rows[0]["w"]["runs"] == 29
    fin = Y.finals([str(f)])  # the repeated round line (a resume) counts once
    assert [(r["cid"], Y.kind(r["v"])) for r in fin] == [("c7", "INEFFECTIVE"), ("c8", "merged")]
    assert Y.auc([1.0], [0.0]) == 1.0 and Y.auc([0.5], [0.5]) == 0.5
