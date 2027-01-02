"""scripts/source_flips.py: screen flips per candidate on typical and flagged saved runs (I-41, A-0091)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import source_flips as SF  # noqa: E402


def _x(cand, src, ok, src_ok, rnd="1", phase="screen", live=True):
    return {"phase": phase, "round": rnd, "cand": cand, "fork_of": src, "success": ok, "src_success": src_ok,
            "branched": True, "error": None, "live": live, "terminal": False, "fork_call": 2, "root": cand, "k": 0}


def _write(tmp_path, recs):
    p = tmp_path / "recs.jsonl"
    p.write_text("".join(json.dumps(x) + "\n" for x in recs))
    return str(p)


def test_split_typical_and_flagged_and_count_against_the_resample(tmp_path, monkeypatch):
    monkeypatch.setattr(SF.P.X, "DENSE", False)
    recs = []
    for c in ("c1", "c2", "c3"):
        recs.append(_x(c, "a", False, True))  # every candidate loses a: flagged
    recs += [_x("c1", "d", True, False), _x("c1", "e", True, False), _x("c2", "d", False, False),
             _x("c3", "e", False, False)]
    recs.append({**_x("ctl", "a", False, True, phase="peer_ctrl"), "cand": "c1"})  # the resample fails a too
    recs.append(_x("c1", "z", True, False, rnd="2"))
    rep = SF.report(_write(tmp_path, recs))
    r1 = rep["1"]
    assert r1["flagged"] == 1 and r1["flags"] == {"W": 0, "L": 1} and r1["resampled"] == 1 and r1["agree"] == 1
    c1 = r1["cands"]["c1"]
    assert c1["typical"] == {"n": 2, "W": 2, "L": 0} and c1["flagged"] == {"n": 1, "W": 0, "L": 1}
    assert (c1["vs_resample"]["W"], c1["vs_resample"]["L"], c1["vs_resample"]["controlled"]) == (2, 0, 1)
    assert c1["peer"]["mean"] > 0
    assert rep["2"]["flagged"] == 0 and rep["2"]["resampled"] == 0 and "vs_resample" not in rep["2"]["cands"]["c1"]


def test_main_prints_and_writes_json(tmp_path, capsys):
    recs = [_x(c, "a", False, True) for c in ("c1", "c2", "c3")]
    out = tmp_path / "rep.json"
    SF.main([_write(tmp_path, recs), "--json", str(out)])
    text = capsys.readouterr().out
    assert "round 1: flagged 1" in text and "c1: typical 0/0 of 0 | flagged 0/1 of 1" in text
    assert json.loads(out.read_text())["1"]["flagged"] == 1
