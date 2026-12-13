"""I-29 PRIOR-ART: build the corpus of open-source agent-harness code the signature stage may borrow from.

    PYTHONPATH=. python scripts/prior_art_corpus.py [--n 40] [--out third_party/prior_art]

The corpus is chosen by a fixed rule, not by hand:
  - repositories from the GitHub search API for a few generic agent topics, Python, sorted by stars;
  - permissive licences only (MIT, Apache-2.0, BSD), recorded with the commit;
  - leak filters, automatic: a repository whose name, description, topics or README mention one of the
    benchmarks (or belongs to a benchmark's organisation) is left out; a code chunk that mentions a benchmark or any
    task id of the benchmarks' splits is left out (the ids are only matched, never written anywhere).
Each kept Python file is cut into chunks (top-level functions and classes; long classes by method). Output:
`corpus.jsonl` (one chunk per line: repo, path, sha, licence, kind, name, text) and `manifest.json` (the repositories
kept and left out, with the reason). Network is used only here, never while the pipeline runs.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

TOPICS = ("llm-agent", "ai-agents", "coding-agent", "autonomous-agents")
LICENCES = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "0bsd"}
BENCH_TERMS = ("terminal-bench", "terminal_bench", "terminalbench", "tbench", "t-bench", "terminus",
               "appworld", "app-world", "browsecomp", "browse-comp", "browse_comp")
BENCH_ORGS = ("laude-institute", "stonybrooknlp", "texttron")  # organisations that publish the benchmarks
SKIP_DIRS = re.compile(r"(^|/)(tests?|testing|benchmarks?|evals?|evaluation|examples?/.*bench|node_modules|\.git)(/|$)",
                       re.I)
MIN_CHARS, MAX_CHARS = 200, 6000


def gh_search(topic: str, per_page: int = 50) -> list[dict]:
    q = urllib.parse.quote(f"topic:{topic} language:python")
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
    return next((b for b in BENCH_TERMS if b in t), None)


def task_ids() -> set[str]:
    """Task ids of every split of the benchmarks with distinctive ids (matched as whole tokens; never printed)."""
    out: set[str] = set()
    try:
        from baselines import common as C
        ad = C.adapter("terminal_bench2")
        for v in C.SPLITS["terminal_bench2"].values():
            for name in (v, f"{v}2"):
                try:
                    out.update(ad.list_tasks(name))
                except Exception:
                    pass
    except Exception:
        pass
    try:
        from baselines import common as C
        ad = C.adapter("appworld")
        for v in C.SPLITS["appworld"].values():
            try:
                out.update(ad.list_tasks(v))
            except Exception:
                pass
    except Exception:
        pass
    return {t for t in out if len(t) >= 6}  # short ids would match ordinary words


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--out", default="third_party/prior_art")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "repos").mkdir(parents=True, exist_ok=True)
    seen, cands = set(), []
    for topic in TOPICS:
        for it in gh_search(topic):
            if it["full_name"] not in seen:
                seen.add(it["full_name"])
                cands.append(it)
        time.sleep(7)  # unauthenticated search: 10 requests a minute
    cands.sort(key=lambda it: -int(it.get("stargazers_count") or 0))
    ids = task_ids()
    idre = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in sorted(ids, key=len, reverse=True)) + r")(?![\w-])"
                      ) if ids else None
    kept, left = [], []
    with (out / "corpus.jsonl").open("w", encoding="utf-8") as fh:
        for it in cands:
            if len(kept) >= a.n:
                break
            name = it["full_name"]
            lic = ((it.get("license") or {}).get("spdx_id") or "").lower()
            meta = " ".join([name, it.get("description") or "", " ".join(it.get("topics") or [])])
            why = ("licence " + (lic or "none")) if lic not in LICENCES else \
                ("benchmark organisation" if name.split("/")[0].lower() in BENCH_ORGS else None) or \
                (f"mentions a benchmark ({bench_hit(meta)})" if bench_hit(meta) else None)
            if why:
                left.append({"repo": name, "why": why})
                continue
            dest = out / "repos" / name.replace("/", "__")
            if not dest.exists():
                r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:limit=300k",
                                    f"https://github.com/{name}.git", str(dest)], capture_output=True, timeout=600)
                if r.returncode != 0:
                    left.append({"repo": name, "why": "clone failed"})
                    shutil.rmtree(dest, ignore_errors=True)
                    continue
            readme = next((p for p in dest.glob("README*") if p.is_file()), None)
            hit = bench_hit(readme.read_text(encoding="utf-8", errors="ignore")) if readme else None
            if hit:
                left.append({"repo": name, "why": f"README mentions a benchmark ({hit})"})
                shutil.rmtree(dest, ignore_errors=True)
                continue
            sha = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True,
                                 text=True).stdout.strip()
            n_chunks = n_drop = 0
            for f in sorted(dest.rglob("*.py")):
                rel = f.relative_to(dest).as_posix()
                if SKIP_DIRS.search(rel):
                    continue
                try:
                    src = f.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue
                for kind, cname, text in chunks(src):
                    if bench_hit(text) or (idre is not None and idre.search(text)):
                        n_drop += 1
                        continue
                    fh.write(json.dumps({"repo": name, "path": rel, "sha": sha, "licence": lic, "kind": kind,
                                         "name": cname, "text": text}, ensure_ascii=False) + "\n")
                    n_chunks += 1
            kept.append({"repo": name, "sha": sha, "licence": lic, "stars": it.get("stargazers_count"),
                         "chunks": n_chunks, "chunks_dropped_leak": n_drop})
            print(f"  kept {name} ({lic}) chunks={n_chunks} dropped={n_drop}", flush=True)
            shutil.rmtree(dest, ignore_errors=True)  # the corpus keeps the chunks; the clone is not needed
    (out / "manifest.json").write_text(json.dumps({"rule": {"topics": TOPICS, "licences": sorted(LICENCES),
                                                            "n": a.n, "bench_terms": BENCH_TERMS,
                                                            "bench_orgs": BENCH_ORGS, "n_task_ids": len(ids)},
                                                   "kept": kept, "left_out": left}, indent=1), encoding="utf-8")
    print(json.dumps({"kept": len(kept), "left_out": len(left), "chunks": sum(k["chunks"] for k in kept)}))


if __name__ == "__main__":
    sys.exit(main())
