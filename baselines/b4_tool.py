"""I-76 TOOL LAB, tier 1: score a search tool written by an agent on queries that stored training runs wrote, with no model call.

The agent's module defines `search(query, state, corpus, data)` -> list of {"docid", "snippet"}; `state` is a dict that lives for one
run, and `data` is what an optional `prepare(corpus)` returned (built once). The tool runs in its own process, which gets the source
and the queries only; labels and references stay with the scorer. What a tool may show per call is bounded by the size of the
original tool's output, so a tool cannot score by printing the corpus. The score says how often a run would have been shown an
evidence document (or the reference answer); it is a filter before full runs, never the final judge.
"""
from __future__ import annotations

import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHOW = 5 * 2000        # characters of snippets one call may show: the original tool's 5 x 2000
MIN_SNIPPET = 200      # a document shown with less text than this does not count as shown (unless the document is shorter)
CALL_S, PREPARE_S = 30, 1800
END = "\x00tool-lab "  # marks the worker's own lines on stdout


def check(src: str, lint=lambda s: "") -> str:
    """Why the module is refused, or ''."""
    try:
        compile(src, "tool", "exec")
    except SyntaxError as e:
        return f"syntax error: {e}"
    if "__" in src:
        return "names with double underscores are not allowed"
    if re.search(r"\.\s*_\w", src):
        return "private attributes are not allowed"
    return lint(src) or ("" if re.search(r"^def search\(", src, re.M) else "the module does not define `search`")


class Corpus:
    """What a tool may do with the collection. `rank` is the original ranking function."""

    def __init__(self, rank, text, ids):
        self.rank, self.text, self.ids = rank, text, ids


def bcp_corpus() -> Corpus:
    from benchmarks.browsecomp_plus import adapter as A
    s = A.searcher()
    body = lambda raw: json.loads(raw)["contents"]

    def text(docid):
        raw = s.doc_raw(str(docid))
        return None if raw is None else body(raw)

    def ids():
        for i in range(s._s.get_total_num_docs()):
            with s._lock:
                d = s._s.doc(i)
                x = None if d is None else d.get("id")
            if x is not None:
                yield x
    return Corpus(lambda q, k=5: [(d, sc) for d, sc, _ in s.search(str(q)[:2000], max(1, min(int(k), 1000)))], text, ids)


BASE = '''def search(query, state, corpus, data):
    return [{"docid": d, "snippet": corpus.text(d)[:2000]} for d, score in corpus.rank(query, 5)]
'''


class _Late(Exception):
    pass


def _limited(seconds, f, *a):
    def late(*_):
        raise _Late(f"took longer than {seconds} s")
    old = signal.signal(signal.SIGALRM, late)
    signal.alarm(seconds)
    try:
        return f(*a)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def clip(hits) -> list[dict]:
    """The part of a tool's answer that is shown: documents in order until the size limit."""
    out, left = [], SHOW
    for h in hits or []:
        if left <= 0:
            break
        s = str(h["snippet"])[:left]
        out.append({"docid": str(h["docid"]), "snippet": s})
        left -= max(len(s), 1)
    return out


def serve(src: str, corpus: Corpus, runs):
    """Yields one list per run: for each query {"hits": [...]} or {"error": str}."""
    ns: dict = {}
    exec(compile(src, "tool", "exec"), ns)
    data = _limited(PREPARE_S, ns["prepare"], corpus) if "prepare" in ns else None
    for qs in runs:
        state, out = {}, []
        for q in qs:
            try:
                out.append({"hits": clip(_limited(CALL_S, ns["search"], q, state, corpus, data))})
            except Exception as e:
                out.append({"error": f"{type(e).__name__}: {e}"[:300]})
        yield out


def replay(src: str, runs: list[list[str]], python=sys.executable, corpus="bcp", timeout=7200) -> list[list[dict]]:
    """`serve` in a process of its own that never sees labels, references or task ids."""
    p = subprocess.run([python, "-m", "baselines.b4_tool", corpus], input=json.dumps({"src": src, "runs": runs}), text=True,
                       capture_output=True, cwd=ROOT, timeout=timeout)
    got = [json.loads(l[len(END):]) for l in p.stdout.splitlines() if l.startswith(END)]
    if len(got) != len(runs):
        raise RuntimeError(f"the tool process stopped after {len(got)} of {len(runs)} runs: {p.stderr[-400:]}")
    return got


def score(runs: list[dict], shown: list[list[dict]], evidence: dict, answers: dict | None = None, length=None) -> dict:
    """runs: {"task", "queries"}; the task is the unit. `length(docid)` lets short documents count when shown whole."""
    from baselines.b4_milestone import norm
    by, err, n = {}, 0, 0
    for r, out in zip(runs, shown):
        ev, ref = evidence[r["task"]], norm((answers or {}).get(r["task"], ""))
        met = first = ans = 0
        for i, o in enumerate(out):
            n += 1
            err += "error" in o
            for h in o.get("hits", []):
                full = len(h["snippet"]) >= MIN_SNIPPET or (length is not None and len(h["snippet"]) >= (length(h["docid"]) or 0))
                if h["docid"] in ev and full and not met:
                    met, first = 1, i + 1
                ans |= bool(ref) and ref in norm(h["snippet"])
        by.setdefault(r["task"], []).append((met, int(met and first <= 3), int(ans)))
    m = lambda j: sum(sum(x[j] for x in v) / len(v) for v in by.values()) / max(1, len(by))
    return {"tasks": len(by), "runs": len(runs), "met": m(0), "met_in_3": m(1), "answer_shown": m(2), "errors": err / max(1, n),
            "by_task": {t: sum(x[0] for x in v) / len(v) for t, v in by.items()}}


def main():
    job, t0 = json.load(sys.stdin), time.time()
    out, sys.stdout = sys.stdout, sys.stderr  # a tool that prints cannot disturb the protocol
    for r in serve(job["src"], bcp_corpus(), job["runs"]):
        out.write(END + json.dumps(r) + "\n")
        out.flush()
    print(f"done in {time.time() - t0:.0f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
