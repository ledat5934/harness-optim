"""I-89 INDEX LAB: the tool laboratory of I-76 with one more thing the program may do: build full-text rankings of its own.

The tools I-76 writes can only re-order what the benchmark's ranking of whole documents returns. Here `prepare` gets `corpus.index(items)`: a ranking
function of the same kind over any texts the program yields (baselines/b4_tool.py). And a result keeps the original tool's size, 5 documents with at
most 2000 characters each, so the cheap score cannot be raised by listing many short snippets: only by finding other documents and other passages.

No model is called by the tool, neither in `prepare` nor in `search`. The prompt describes the interface and the measurement, and no way to use it.
"""
from __future__ import annotations

import re

from baselines import b4_tool as T

RESULTS = 5, 2000                # documents of one result, characters of one snippet
LIMIT = "\nRESULTS = %d, %d\n" % RESULTS
PART = 1000                      # documents of the try-out before every full measurement


def _swap(text, *pairs):
    for a, b in pairs:
        assert text.count(a) == 1, a
        text = text.replace(a, b)
    return text


PROMPT = _swap(
    T.PROMPT,
    ("- Optional `def prepare(corpus)`: runs once before all runs; what it returns is `data`. At most {prepare_min} minutes, 5 GB of memory.\n",
     "- Optional `def prepare(corpus)`: runs once before all runs; what it returns is `data`. At most {prepare_min} minutes, 5 GB of memory.\n"
     "- `corpus.index(items)`, in `prepare` only: builds a new ranking function of the same kind as the original one (BM25, the same analysis of\n"
     "  the text) over texts of your own. `items` yields pairs (key, text) of strings; keys need not be unique. It returns an object with\n"
     "  `.rank(query, k, k1=0.9, b=0.4)`: a list of (key, score), k at most 1000. It can be part of `data`, and there can be several of them.\n"
     "  Together at most {index_n} million entries and {index_mb} MB on disk (an index takes about a sixth of the size of its texts). {read_all}\n"),
    ("- One result returns at most {show} characters of snippets; what is longer is cut off. A call takes at most {call_s} s, {mean_s} s on average.\n",
     "- One result holds at most {n_results} documents with at most {n_snippet} characters of snippet each; what is more is cut off. A call takes at most\n"
     "  {call_s} s, {mean_s} s on average.\n"),
    ("  minutes). `examples` is a list", "  minutes; `corpus.index` works there too, within that time). `examples` is a list"),
    ("  is called, so the queries do not react to what your tool returns. {trials} measurements.\n",
     "  is called, so the queries do not react to what your tool returns. {trials} measurements. A new `prepare` is first tried on {part} documents: a\n"
     "  module that fails there, or would need too much time or disk for all of them, is sent back and does not count. A module whose `prepare` did not\n"
     "  change is not prepared again.\n"),
)

ONE_SHOT = """

There is no laboratory this time: `run_code` and `score_tool` are not available. Write the module at once and answer with it alone, in one ```python block."""


def ctx(base: dict, read_all: str) -> dict:
    return base | {"prepare_min": T.INDEX_S // 60, "index_n": T.INDEX_N // 10 ** 6, "index_mb": T.INDEX_MB, "n_results": RESULTS[0], "n_snippet": RESULTS[1],
                   "part": PART, "read_all": read_all}


def check(src, imports, lint=lambda s: None, docids=()) -> str:
    why = T.check(src, imports, lint, docids)
    return why or ("the name RESULTS is taken" if re.search(r"\bRESULTS\b", src) else "")


def finished(src) -> str:
    """The module as it is measured and delivered."""
    return src.rstrip() + "\n" + LIMIT


def try_out(src, n_docs, query) -> str:
    """Why a module cannot be prepared on the whole collection, or ''; learned from a part of it."""
    if T.cache_of(src).exists():
        return ""
    try:
        p = T.Proc(src, cache=False, part=PART)
    except T.Dead as e:
        return f"tried on {PART} documents: {e}"
    try:
        r, f = p.ask("r", query), n_docs / PART
        if "error" in r:
            return f"tried on {PART} documents: the first query raised {r['error']}"
        s, mb, n = p.prepare_s * f, p.made.get("mb", 0) * f, p.made.get("n", 0) * f
        most = T.INDEX_S if T.builds(src) else T.PREPARE_S  # the index of a small part is about 1.4 times as large as its share of the whole
        if s > most or mb > 1.4 * T.INDEX_MB or n > T.INDEX_N:
            return (f"from {PART} documents, `prepare` would take about {s / 60:.0f} minutes, {n / 1e6:.1f} million entries and {mb:.0f} MB on all {n_docs}; "
                    f"at most {most // 60} minutes, {T.INDEX_N // 10 ** 6} million and {T.INDEX_MB} MB")
        return ""
    finally:
        p.close()


def one_shot(client, bench, ctx_, tag) -> str:
    """The control: the same description, no laboratory."""
    text = PROMPT.format(**ctx_, trials=0, codes=0) + ONE_SHOT
    r = client.chat([{"role": "user", "content": text}], tag=f"b4:{bench}:{tag}", max_tokens=16000).content or ""
    m = re.findall(r"```(?:python)?\n(.*?)```", r, re.S)
    return m[-1] if m else r


def interface(ctx_) -> str:
    """What may be written, without the laboratory: the same words for a baseline that gets the same right."""
    t = PROMPT.format(**ctx_, trials=0, codes=0)
    start, what = t.index("The original `search` is this module:"), t.index("## What you write")
    return t[start:t.index("## The agent's runs so far")] + t[what + len("## What you write\n"):t.index("## Your laboratory")]
