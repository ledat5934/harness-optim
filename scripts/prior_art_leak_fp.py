"""False-positive rate of the I-29 shingle leak filter (scripts/prior_art_corpus.py), measured on negative controls:
code that cannot hold a benchmark's solutions, such as the Python standard library and installed packages. Counts
only: nothing of a task is printed or written.

For each control corpus it reports the files the filter would drop (>= k task shingles shared) and the top-level
packages that would be dropped whole (>= leak_files such files), with the filter as it is and with the shingles that
also occur in the OTHER control corpus removed from the task shingles (library code that tasks ship or quote: shared
text, not a leak). Cross-fitting the two controls keeps the second number honest.

    PYTHONPATH=. python scripts/prior_art_leak_fp.py terminal_bench2 <control_dir_a> <control_dir_b> [--k 3,5,10]
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")
from scripts import prior_art_corpus as P  # noqa: E402


def control_files(root: Path, n: int) -> list[tuple[str, set[int]]]:
    """(top-level package, shingles) for each Python file of a control corpus, skipping the corpus rule's dirs."""
    out = []
    for f in sorted(root.rglob("*.py")):
        rel = f.relative_to(root)
        if P.SKIP_DIRS.search(rel.as_posix()):
            continue
        try:
            out.append((rel.parts[0], P.shingles(f.read_text(encoding="utf-8", errors="ignore"), n)))
        except Exception:
            pass
    return out


def drop_counts(files: list[tuple[str, set[int]]], task_sh: set[int], k: int, leak_files: int) -> dict:
    hit = Counter(pkg for pkg, s in files if len(s & task_sh) >= k)
    n = len(files)
    return {"files": n, "dropped": sum(hit.values()), "rate": round(sum(hit.values()) / max(1, n), 4),
            "packages_dropped_whole": sum(1 for c in hit.values() if c >= leak_files),
            "packages": len({pkg for pkg, _ in files})}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--k", default="3,5,10")
    a = ap.parse_args(argv)
    _, task_sh = P.bench_tasks(a.bench)
    n, lf = P.RULE["shingle"], P.RULE["leak_files"]
    fa, fb = control_files(Path(a.a), n), control_files(Path(a.b), n)
    ua = set().union(*(s for _, s in fa)) if fa else set()
    ub = set().union(*(s for _, s in fb)) if fb else set()
    print({"task_shingles": len(task_sh), "also_in_a": len(task_sh & ua), "also_in_b": len(task_sh & ub)})
    for k in (int(x) for x in a.k.split(",")):
        print(f"k={k} a: as is {drop_counts(fa, task_sh, k, lf)}; minus b's shingles {drop_counts(fa, task_sh - ub, k, lf)}")
        print(f"k={k} b: as is {drop_counts(fb, task_sh, k, lf)}; minus a's shingles {drop_counts(fb, task_sh - ua, k, lf)}")


if __name__ == "__main__":
    main()
