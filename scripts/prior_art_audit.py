"""Independent leak audit of a built I-29 prior-art corpus (collab §8.4 cross-check). Counts only: nothing of a task
or of a chunk is printed.

Checks, on corpus.jsonl(.gz) against the benchmark's tasks available locally:
  - task ids and benchmark terms in a chunk's path, name or text (the build drops such files: expect 0);
  - token shingles shared with task files, at the build's length (8) and a stricter one (6), after removing the
    shingles of common Python code (stdlib + installed packages, as the build does): chunks with >= 1 and >= 3 shared,
    and how many distinct tasks the shared shingles come from (a real leak concentrates on a task);
  - common secret patterns;
  - per-chunk provenance (repo, sha, licence present).

    PYTHONPATH=. python scripts/prior_art_audit.py terminal_bench2 <corpus dir> [--control <dir> ...]
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")
from scripts import prior_art_corpus as P  # noqa: E402

SECRET = re.compile(r"AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{32,}|ghp_[A-Za-z0-9]{30,}|xox[bap]-[A-Za-z0-9-]{20,}|"
                    r"-----BEGIN [A-Z ]*PRIVATE KEY-----\s*\n[A-Za-z0-9+/=]{40,}")


def load(corpus: Path) -> list[dict]:
    f = corpus / "corpus.jsonl.gz"
    op = (lambda: gzip.open(f, "rt", encoding="utf-8")) if f.exists() else \
        (lambda: open(corpus / "corpus.jsonl", encoding="utf-8"))
    with op() as fh:
        return [json.loads(line) for line in fh if line.strip()]


def task_shingles(bench: str, n: int) -> dict[int, set[str]]:
    """shingle -> task names it occurs in (all splits, files available locally); matched against only."""
    out: dict[int, set[str]] = {}
    if bench != "terminal_bench2":
        return out
    from benchmarks.terminal_bench2 import adapter as A
    for p in A.TASK_ROOT.iterdir():
        if not (p / "task.toml").exists():
            continue
        got: set[int] = set()
        for f in p.rglob("*"):
            if f.is_file() and f.stat().st_size <= 200_000 and f.suffix.lower() not in (".jpg", ".png", ".gz"):
                try:
                    got |= P.shingles(f.read_text(encoding="utf-8", errors="ignore"), n)
                except Exception:
                    pass
        for s in got:
            out.setdefault(s, set()).add(p.name)
    return out


def control_shingles(dirs: list[str], n: int) -> set[int]:
    out: set[int] = set()
    for d in dirs:
        for f in Path(d).rglob("*.py"):
            try:
                out |= P.shingles(f.read_text(encoding="utf-8", errors="ignore"), n)
            except Exception:
                pass
    return out


def audit(chunks: list[dict], ids: set[str], tsh: dict[int, set[str]], common: set[int], n: int) -> dict:
    keep = {s: t for s, t in tsh.items() if len(t) < 5 and s not in common}  # the build's boilerplate rule + control
    idre = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in sorted(ids, key=len, reverse=True)) + r")(?![\w-])"
                      ) if ids else None
    c = Counter()
    tasks_hit: Counter = Counter()
    for ch in chunks:
        blob = " ".join(str(ch.get(k) or "") for k in ("path", "name", "text"))
        if idre is not None and idre.search(blob):
            c["task_id"] += 1
        if P.bench_hit(blob):
            c["bench_term"] += 1
        if SECRET.search(ch.get("text") or ""):
            c["secret_pattern"] += 1
        if not (ch.get("repo") and ch.get("sha") and ch.get("licence")):
            c["no_provenance"] += 1
        shared = P.shingles(ch.get("text") or "", n) & keep.keys()
        if shared:
            c["shared>=1"] += 1
            if len(shared) >= 3:
                c["shared>=3"] += 1
            per = Counter(t for s in shared for t in keep[s])
            tasks_hit[max(per.values())] += 1  # largest count of shared shingles with ONE task
    return {"chunks": len(chunks), "repos": len({ch.get("repo") for ch in chunks}), **{k: c[k] for k in (
        "task_id", "bench_term", "secret_pattern", "no_provenance", "shared>=1", "shared>=3")},
        "max_shared_with_one_task": dict(sorted(tasks_hit.items())), "task_shingles_kept": len(keep)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("corpus")
    ap.add_argument("--control", action="append", default=[])
    ap.add_argument("--n", default="8,6")
    a = ap.parse_args(argv)
    chunks = load(Path(a.corpus))
    ids, _ = P.bench_tasks(a.bench)
    for n in (int(x) for x in a.n.split(",")):
        print(f"shingle {n}:", json.dumps(audit(chunks, ids, task_shingles(a.bench, n), control_shingles(a.control, n), n)))


if __name__ == "__main__":
    main()
