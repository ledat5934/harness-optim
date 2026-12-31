"""The rules of pipeline/laps_tb2.py: what of v30 goes into the harness in use, and that the harness stays without a clear gain."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from pipeline import harness as HN  # noqa: E402
from pipeline import laps_tb2 as L  # noqa: E402
from pipeline.tasks import C  # noqa: E402

BESIDE = "def beside(event, task, steps, act, chat, chat_many, tools, left, memo):\n    return None\n"


def host(tmp, loop="default"):
    root = C.new_candidate(tmp / "host", C.H0_ROOT)
    if loop != "default":
        (root / "bundle.json").write_text(json.dumps({"agent_loop": {"name": loop, "config": {}}}))
    return root


def test_a_companion_program_goes_on_top_and_the_host_is_not_touched(tmp_path, monkeypatch):
    monkeypatch.setattr(L.K, "gate", lambda root: "")
    root = host(tmp_path, "other")
    both, used = L.on_top(tmp_path / "both", root, [{"kind": "beside", "id": "b1", "code": BESIDE}])
    assert used == ["b1"] and (both / HN.FILES["beside"]).read_text() == BESIDE
    assert not (root / HN.FILES["beside"]).exists() and HN.component(both, "agent_loop") == "other"


def test_a_small_edit_fits_only_on_its_own_component(tmp_path, monkeypatch):
    monkeypatch.setattr(L.K, "gate", lambda root: "")
    edit = {"kind": "small", "id": "e1", "slot": "agent_loop", "on": "default", "vname": "x", "code": "pass\n"}
    assert L.on_top(tmp_path / "a", host(tmp_path, "other"), [edit]) == (None, [])
    both, used = L.on_top(tmp_path / "b", host(tmp_path), [edit])
    assert used == ["e1"] and HN.component(both, "agent_loop") == "x"


def test_a_harness_that_does_not_load_is_no_version(tmp_path, monkeypatch):
    monkeypatch.setattr(L.K, "gate", lambda root: "broken")
    assert L.on_top(tmp_path / "both", host(tmp_path), [{"kind": "beside", "id": "b1", "code": BESIDE}])[0] is None
