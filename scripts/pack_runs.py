"""Pack stored run files of finished experiments to get disk space back; nothing is lost.

    python3 scripts/pack_runs.py pack results/trajectories/appworld [...]     files -> results/packed/<name>/<n>.tar.xz
    python3 scripts/pack_runs.py restore results/trajectories/appworld [...]  every packed file back to its place (the packs stay)
    python3 scripts/pack_runs.py list

A group of files is removed only after its pack was written to the disk, read back, and every file in it found equal (SHA-256)
to the file it came from. A file that changed in the meantime, a link, or anything else that is not a plain file stays where it is.
Restoring never overwrites a file that exists. --keep DIR|FILE: a run file named in one of these .json/.jsonl files stays (work that goes on
reads it); --days N: only files at least N days old.
"""
import argparse
import hashlib
import os
import re
import sys
import tarfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "packed"
GROUP, MIN_AGE = 64 << 20, 1800   # bytes of files in one pack; a file younger than this many seconds may still be written


def sha(f) -> str:
    h = hashlib.sha256()
    while b := f.read(1 << 20):
        h.update(b)
    return h.hexdigest()


def name(d: Path) -> str:
    return "__".join(d.relative_to(ROOT).parts)


def groups(d: Path, now: float, keep=frozenset(), age=MIN_AGE):
    out, size = [], 0
    for root, _, files in os.walk(d):
        for f in sorted(files):
            p = Path(root) / f
            st = p.lstat()
            if p.is_symlink() or st.st_nlink > 1 or now - st.st_mtime < age or str(p) in keep:
                continue
            out.append(p)
            size += st.st_size
            if size >= GROUP:
                yield out
                out, size = [], 0
    if out:
        yield out


def pack(job) -> tuple[int, int, int]:
    """Writes one pack, checks it, removes what it holds: (files, bytes freed, bytes of the pack)."""
    target, files = job
    part = target.with_suffix(".part")
    with tarfile.open(part, "w:xz", preset=2) as t:
        for p in files:
            t.add(p, arcname=str(p.relative_to(ROOT)), recursive=False)
    with open(part, "rb") as f:
        os.fsync(f.fileno())
    same = []
    with tarfile.open(part, "r:xz") as t:
        for m in t:
            p = ROOT / m.name
            with open(p, "rb") as f:
                if sha(f) == sha(t.extractfile(m)) and p.stat().st_size == m.size:
                    same.append(p)
    os.replace(part, target)
    freed = 0
    for p in same:
        freed += p.stat().st_blocks * 512
        p.unlink()
    return len(same), freed, target.stat().st_size


def named(places) -> frozenset:
    """Every path of a run file that the .json/.jsonl files in these places name."""
    out = set()
    for d in map(Path, places):
        for f in [d] if d.is_file() else [*d.rglob("*.json"), *d.rglob("*.jsonl")]:
            out |= {str(ROOT / m.lstrip("/")) if not m.startswith(str(ROOT)) else m for m in re.findall(r'"([^"\s]*trajectories/[^"\s]+\.json)"', f.read_text(encoding="utf-8", errors="replace"))}
    return frozenset(out)


def do_pack(dirs, workers, keep=(), days=0.0):
    keep = named(keep)
    for d in dirs:
        d = Path(d).resolve()
        home = OUT / name(d)
        home.mkdir(parents=True, exist_ok=True)
        first = 1 + max([int(p.name.split(".")[0]) for p in home.glob("*.tar.xz")], default=-1)
        jobs = [(home / f"{first + i:04d}.tar.xz", g) for i, g in enumerate(groups(d, time.time(), keep, max(MIN_AGE, days * 86400)))]
        with ProcessPoolExecutor(workers) as ex:
            r = list(ex.map(pack, jobs))
        print(f"{d.relative_to(ROOT)}: {sum(x[0] for x in r)} files in {len(r)} packs, {sum(x[1] for x in r) / 1e6:.0f} MB -> {sum(x[2] for x in r) / 1e6:.0f} MB", flush=True)


def do_restore(dirs):
    for d in dirs:
        d, n = Path(d).resolve(), 0
        for a in sorted((OUT / name(d)).glob("*.tar.xz")):
            with tarfile.open(a, "r:xz") as t:
                for m in t:
                    if m.isfile() and not (ROOT / m.name).exists():
                        t.extract(m, ROOT, filter="data")
                        n += 1
        print(f"{d.relative_to(ROOT)}: {n} files back")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["pack", "restore", "list"])
    ap.add_argument("dirs", nargs="*")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--keep", nargs="*", default=[])
    ap.add_argument("--days", type=float, default=0)
    a = ap.parse_args()
    if a.what == "pack":
        do_pack(a.dirs, a.workers, a.keep, a.days)
    elif a.what == "restore":
        do_restore(a.dirs)
    else:
        for h in sorted(OUT.glob("*")):
            print(h.name, len(list(h.glob("*.tar.xz"))), "packs", sum(p.stat().st_size for p in h.glob("*.tar.xz")) // 10**6, "MB")


if __name__ == "__main__":
    sys.exit(main())
