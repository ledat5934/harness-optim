import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pack_runs as P


def test_pack_and_restore(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "ROOT", tmp_path)
    monkeypatch.setattr(P, "OUT", tmp_path / "results" / "packed")
    monkeypatch.setattr(P, "GROUP", 3000)
    d = tmp_path / "results" / "runs_x"
    old = time.time() - 9999
    want = {}
    for i in range(7):
        p = d / f"t{i % 3}" / f"{i}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"{i} ờ" * 300, encoding="utf-8")
        os.utime(p, (old, old))
        want[p] = p.read_bytes()
    new, link = d / "new.json", d / "link.json"
    new.write_text("being written")
    link.symlink_to(d / "t0" / "0.json")
    P.do_pack([d], 2)
    assert not any(p.exists() for p in want) and new.exists() and link.is_symlink()
    assert len(list((P.OUT / P.name(d)).glob("*.tar.xz"))) > 1 and not list(P.OUT.rglob("*.part"))
    new.write_text("newer")
    P.do_restore([d])
    assert {p: p.read_bytes() for p in want} == want and new.read_text() == "newer"
    assert all(abs(p.stat().st_mtime - old) < 2 for p in want)
    P.do_pack([d], 2)   # a second round adds packs and overwrites none
    P.do_restore([d])
    assert {p: p.read_bytes() for p in want} == want


def test_files_that_are_still_used_or_young_stay(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "ROOT", tmp_path)
    monkeypatch.setattr(P, "OUT", tmp_path / "results" / "packed")
    d = tmp_path / "results" / "trajectories" / "b"
    d.mkdir(parents=True)
    for n, days in (("used", 9), ("used_rel", 9), ("old", 9), ("young", 1)):
        (d / f"{n}.json").write_text(n)
        os.utime(d / f"{n}.json", (time.time() - days * 86400,) * 2)
    rows = tmp_path / "results" / "v" / "rows.jsonl"
    rows.parent.mkdir()
    rows.write_text('{"trajectory_path": "%s"}\n{"trajectory_path": "results/trajectories/b/used_rel.json"}\n' % (d / "used.json"))
    P.do_pack([d], 1, [rows.parent], 3)
    assert sorted(p.stem for p in d.glob("*.json")) == ["used", "used_rel", "young"]
