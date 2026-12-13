"""I-29 PRIOR-ART: build the corpus of open-source agent-harness code the signature stage may borrow from.

    PYTHONPATH=. python scripts/prior_art_corpus.py terminal_bench2 [--out third_party/prior_art]

The corpus is chosen by a fixed rule (RULE below, frozen in the manifest before the first run; not changed after a
result is seen), never by hand:
  - repositories from the GitHub search API for a few generic agent topics, Python, sorted by stars; no forks;
  - permissive licences only (MIT, Apache-2.0, BSD), recorded with the commit;
  - each repository is taken at its last commit BEFORE the benchmark's first public release (a repository younger
    than that is left out): code written after a benchmark exists may be tuned to it without naming it;
  - an agent loop must be there: at least MIN_LOC lines of Python, with model chat calls and tool-call handling;
  - at most PER_REPO chunks per repository (a deterministic sample), so no framework fills the index;
  - leak filters, automatic, counts only (nothing of a task is printed or written):
      a repository whose name, description, topics or README mention a benchmark, or that belongs to a benchmark's
      organisation, is left out; a file whose path or text holds a benchmark name or a task id of the benchmark is
      left out; a file sharing SHINGLE-token sequences with any task of the benchmark (instruction, solution, tests,
      as available locally) is left out, and a repository with LEAK_FILES such files, that are also LEAK_SHARE of its
      Python files, is left out whole. Sequences that common Python code (this machine's standard library and
      site-packages) also holds are not counted: tasks quote library code (B-0070);
  - the licence file at the commit taken must be permissive too (a repository may have changed licence since).
Each kept Python file is cut into chunks (top-level functions and classes; long classes by method). Output, per
benchmark: `corpus.jsonl` (repo, path, sha, licence, kind, name, text) and `manifest.json` (the rule, the
repositories kept and left out with the reason, counts). Network is used only here, never while the pipeline runs.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

RULE = {
    "topics": ["llm-agent", "ai-agents", "coding-agent", "autonomous-agents"],
    "language": "python", "sort": "stars", "per_topic": 100, "n": 30,
    "licences": ["0bsd", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "mit"],
    # first public release of each benchmark (Terminal-Bench: 2025-05-19; TB2 reuses and extends its tasks)
    "cutoff": {"terminal_bench2": "2025-05-18", "appworld": "2024-07-17", "browsecomp_plus": "2025-08-05"},
    "min_loc": 3000, "per_repo": 2000, "shingle": 8, "leak_files": 3,
    # B-0070: a task's shingles also found in common Python code (this machine's standard library and site-packages)
    # are shared words, not a leak; a repository is left out whole only when its leak files are also a share of it
    "control": "python stdlib + site-packages", "leak_share": 0.03, "licence_at_commit": True,
    "bench_terms": ["terminal-bench", "terminal_bench", "terminalbench", "tbench", "t-bench", "terminus",
                    "appworld", "app-world", "browsecomp", "browse-comp", "browse_comp"],
    "bench_orgs": ["laude-institute", "harbor-framework", "stonybrooknlp", "texttron"],
}
SKIP_DIRS = re.compile(r"(^|/)(tests?|testing|benchmarks?|evals?|evaluation|node_modules|\.git)(/|$)", re.I)
CHAT = re.compile(r"chat\.completions|completions?\.create|\.chat\(|litellm\.|\.messages\.create|acompletion|\.invoke\(")
TOOLS = re.compile(r"tool_calls|function_call|tool_call|tool_use")
MIN_CHARS, MAX_CHARS = 200, 6000


def gh_search(topic: str, per_page: int) -> list[dict]:
    q = urllib.parse.quote(f"topic:{topic} language:{RULE['language']}")
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={per_page}"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "corpus-builder"})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8")).get("items") or []
        except Exception:
            time.sleep(10 * (i + 1))
    return []


def bench_hit(text: str) -> str | None:
    t = (text or "").lower()
    return next((b for b in RULE["bench_terms"] if b in t), None)


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", (text or "").lower())


def shingles(text: str, n: int) -> set[int]:
    w = words(text)
    return {hash(" ".join(w[i:i + n])) for i in range(max(0, len(w) - n + 1))}


def bench_tasks(bench: str) -> tuple[set[str], set[int]]:
    """Task ids (all splits) and the token shingles of the benchmark's task files available locally (common
    boilerplate, in 5 tasks or more, dropped). Only matched against; nothing is printed or written."""
    ids: set[str] = set()
    sh: Counter = Counter()
    if bench == "terminal_bench2":
        from benchmarks.terminal_bench2 import adapter as A
        for p in A.TASK_ROOT.iterdir():
            if not (p / "task.toml").exists():
                continue
            ids.add(p.name)
            got: set[int] = set()
            for f in p.rglob("*"):
                if f.is_file() and f.stat().st_size <= 200_000 and f.suffix.lower() not in (".jpg", ".png", ".gz"):
                    try:
                        got |= shingles(f.read_text(encoding="utf-8", errors="ignore"), RULE["shingle"])
                    except Exception:
                        pass
            sh.update(got)
    return {i for i in ids if len(i) >= 6}, {s for s, c in sh.items() if c < 5}


def control_shingles(task_sh: set[int]) -> set[int]:
    """The task shingles that common Python code (standard library, site-packages) also holds."""
    import sysconfig
    roots = {sysconfig.get_paths()[k] for k in ("stdlib", "purelib", "platlib") if sysconfig.get_paths().get(k)}
    hit: set[int] = set()
    for r in sorted(roots):
        for f in Path(r).rglob("*.py"):
            try:
                if f.stat().st_size <= 1_000_000:
                    hit |= shingles(f.read_text(encoding="utf-8", errors="ignore"), RULE["shingle"]) & task_sh
            except Exception:
                pass
    return hit


PERMISSIVE = [re.compile(p, re.I | re.S) for p in (
    r"permission is hereby granted, free of charge",                                        # MIT
    r"apache license.{0,40}version 2\.0",                                                   # Apache-2.0
    r"redistribution and use in source and binary forms",                                   # BSD
    r"permission to use, copy, modify, and/or distribute this software for any purpose")]   # 0BSD/ISC


def chunks(src: str) -> list[tuple[str, str, str]]:
    """(kind, name, text) for top-level functions and classes; a long class is cut by method."""
    try:
        tree = ast.parse(src)
    except Exception:
        return []
    lines = src.splitlines()
    out = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        start = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno]) - 1
        text = "\n".join(lines[start:node.end_lineno])
        if isinstance(node, ast.ClassDef) and len(text) > MAX_CHARS:
            head = "\n".join(lines[start:node.body[0].lineno - 1]) if node.body else ""
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    ms = min([d.lineno for d in m.decorator_list] + [m.lineno]) - 1
                    t = head + "\n" + "\n".join(lines[ms:m.end_lineno])
                    if MIN_CHARS <= len(t) <= MAX_CHARS:
                        out.append(("method", f"{node.name}.{m.name}", t))
            continue
        if MIN_CHARS <= len(text) <= MAX_CHARS:
            out.append(("class" if isinstance(node, ast.ClassDef) else "function", node.name, text))
    return out


def git(dest: Path, *args: str, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(dest), *args], capture_output=True, text=True, timeout=timeout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bench")
    ap.add_argument("--out", default="third_party/prior_art")
    a = ap.parse_args()
    out = Path(a.out) / a.bench
    (out / "repos").mkdir(parents=True, exist_ok=True)
    cutoff = RULE["cutoff"][a.bench]
    seen, cands = set(), []
    for topic in RULE["topics"]:
        for it in gh_search(topic, RULE["per_topic"]):
            if it["full_name"] not in seen:
                seen.add(it["full_name"])
                cands.append(it)
        time.sleep(7)  # unauthenticated search: 10 requests a minute
    cands.sort(key=lambda it: (-int(it.get("stargazers_count") or 0), it["full_name"]))
    ids, task_sh = bench_tasks(a.bench)
    common = control_shingles(task_sh)
    task_sh -= common
    idre = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in sorted(ids, key=len, reverse=True)) + r")(?![\w-])"
                      ) if ids else None
    kept, left, n_chunks_all = [], [], 0
    with (out / "corpus.jsonl").open("w", encoding="utf-8") as fh:
        for it in cands:
            if len(kept) >= RULE["n"]:
                break
            name = it["full_name"]
            lic = ((it.get("license") or {}).get("spdx_id") or "").lower()
            meta = " ".join([name, it.get("description") or "", " ".join(it.get("topics") or [])])
            why = ("fork" if it.get("fork") else None) or \
                (("licence " + (lic or "none")) if lic not in RULE["licences"] else None) or \
                ("benchmark organisation" if name.split("/")[0].lower() in RULE["bench_orgs"] else None) or \
                (f"mentions a benchmark ({bench_hit(meta)})" if bench_hit(meta) else None) or \
                ("younger than the cutoff" if str(it.get("created_at") or "9")[:10] > cutoff else None)
            if why:
                left.append({"repo": name, "why": why})
                continue
            dest = out / "repos" / name.replace("/", "__")
            shutil.rmtree(dest, ignore_errors=True)
            r = subprocess.run(["git", "clone", "-q", "--filter=blob:limit=300k", "--no-checkout",
                                f"https://github.com/{name}.git", str(dest)], capture_output=True, timeout=900)
            sha = git(dest, "rev-list", "-1", f"--before={cutoff}T23:59:59Z", "HEAD").stdout.strip() \
                if r.returncode == 0 else ""
            if not sha or git(dest, "checkout", "-q", sha).returncode != 0:
                left.append({"repo": name, "why": "clone failed" if r.returncode else "no commit before the cutoff"})
                shutil.rmtree(dest, ignore_errors=True)
                continue
            readme = next((p for p in dest.glob("README*") if p.is_file()), None)
            hit = bench_hit(readme.read_text(encoding="utf-8", errors="ignore")) if readme else None
            files = [f for f in sorted(dest.rglob("*.py")) if not SKIP_DIRS.search(f.relative_to(dest).as_posix())]
            srcs = {}
            for f in files:
                try:
                    srcs[f.relative_to(dest).as_posix()] = f.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    pass
            loc = sum(s.count("\n") for s in srcs.values())
            body = "\n".join(srcs.values())
            why = (f"README mentions a benchmark ({hit})" if hit else None) or \
                (f"{loc} lines of Python (< {RULE['min_loc']})" if loc < RULE["min_loc"] else None) or \
                ("no agent loop (model chat calls and tool-call handling)" if not (CHAT.search(body) and TOOLS.search(body))
                 else None)
            if why:
                left.append({"repo": name, "why": why})
                shutil.rmtree(dest, ignore_errors=True)
                continue
            lic_text = next((p.read_text(encoding="utf-8", errors="ignore") for p in sorted(dest.glob("LICEN[CS]E*"))
                             if p.is_file()), "")
            if not any(r.search(lic_text) for r in PERMISSIVE):  # B-0070: the licence AT the commit taken
                left.append({"repo": name, "why": "no permissive licence file at the commit taken"})
                shutil.rmtree(dest, ignore_errors=True)
                continue
            rows, leak_files, drop_term = [], 0, 0
            for rel, src in srcs.items():
                if bench_hit(rel) or bench_hit(src) or (idre is not None and (idre.search(rel) or idre.search(src))):
                    drop_term += 1
                    continue
                if task_sh and len(shingles(src, RULE["shingle"]) & task_sh) >= 3:
                    leak_files += 1
                    continue
                for kind, cname, text in chunks(src):
                    rows.append({"repo": name, "path": rel, "sha": sha, "licence": lic, "kind": kind, "name": cname,
                                 "text": text})
            if leak_files >= RULE["leak_files"] and leak_files >= RULE["leak_share"] * max(1, len(srcs)):
                left.append({"repo": name, "why": f"{leak_files} files share token sequences with benchmark tasks"})
                shutil.rmtree(dest, ignore_errors=True)
                continue
            total = len(rows)
            if total > RULE["per_repo"]:  # a deterministic sample
                rows = sorted(rows, key=lambda x: hashlib.sha1(f"{x['path']}:{x['name']}".encode()).hexdigest())
                rows = rows[:RULE["per_repo"]]
            for x in rows:
                fh.write(json.dumps(x, ensure_ascii=False) + "\n")
            n_chunks_all += len(rows)
            kept.append({"repo": name, "sha": sha, "licence": lic, "stars": it.get("stargazers_count"), "loc": loc,
                         "chunks": len(rows), "chunks_before_cap": total, "files_dropped_term_or_id": drop_term,
                         "files_dropped_shingle": leak_files})
            (out / "licences").mkdir(exist_ok=True)
            (out / "licences" / f"{name.replace('/', '__')}.txt").write_text(lic_text, encoding="utf-8")
            print(f"  kept {name} ({lic}) @{sha[:8]} chunks={len(rows)}/{total} dropped_files={drop_term}+{leak_files}",
                  flush=True)
            shutil.rmtree(dest, ignore_errors=True)
    (out / "manifest.json").write_text(json.dumps({"rule": RULE, "bench": a.bench, "n_task_ids": len(ids),
                                                   "n_task_shingles": len(task_sh), "n_common_shingles": len(common), "kept": kept, "left_out": left,
                                                   "chunks": n_chunks_all}, indent=1), encoding="utf-8")
    print(json.dumps({"kept": len(kept), "left_out": len(left), "chunks": n_chunks_all}))


if __name__ == "__main__":
    sys.exit(main())
