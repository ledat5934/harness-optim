"""B4 I-29 pilot helpers (collab A-0074): the retrieval query written by the designer, and a blind relevance judge.

I-29 (baselines/b4_prior_art.py) retrieves open-source agent-harness code with a BM25 query made of the design's own
fields (slot, kind, hypothesis, mechanism). Those fields speak the pipeline's vocabulary (measured step features such
as `reply_chars`), while the corpus speaks the vocabulary of agent frameworks; on b4tb2v8k 4 of 5 designs shown code
used none of it (collab A-0073). Two functions for the pilot that decides which query a TB2 run gets (A-0074):

  - `designer_query(client, problem, design)`: the same designer, in the same conversation, names what code in agent
    frameworks calls the PROBLEM (not its own mechanism); its short answer is the query. `design=None` asks before the
    design exists (variant (b), prior art at design time); otherwise after it (variant (c)).
  - `judge(client, problem, item)`: a separate call that sees only the problem and one retrieved chunk (as the
    designer is shown it) and says whether the chunk deals with the same problem. It sees neither the variant nor the
    mechanism. None when it cannot say.

The flag (`B4_PRIOR_ART_QUERY`) and the hook in sig_design are in b4_prior_art / b4_comp (A's side). Only how code is
looked for, and how relevance is measured, live here: nothing reads task text or writes into a harness.
"""
from __future__ import annotations

import json
import re

MAX_TERMS = 30
CHARS = 2500  # as b4_prior_art.CHARS: the judge sees a chunk as the designer is shown it (kept here: no import cycle)
PROBLEM_CHARS = 12000
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,40}")
_LABEL = re.compile(r"^\s*(search\s+words?|query|keywords?)\s*:\s*", re.I)

_ASK = """## Search words
Before you go on: the pipeline will search code from open-source LLM agent frameworks for components that deal with
{what}. Name, as such code would, the functions, classes and concepts for that problem (the situation and the
failure{notmech}). Answer with one line of at most 30 search words: identifiers or plain words, no sentences, no JSON."""
ASK_AFTER = _ASK.format(what="the problem your design addresses", notmech=", not your mechanism")
ASK_BEFORE = _ASK.format(what="the problem described above, before you design anything", notmech="")

JUDGE = """A component of an LLM agent harness is being designed for this problem:
<problem>
{problem}
</problem>

Here is a code chunk from an open-source agent framework:
<chunk source="{repo} :: {path} :: {name}">
{code}
</chunk>

Does this chunk deal with the same kind of problem (the same situation or failure), so that a designer of that
component could build on it? Judge only the problem, not how well the code is written. Answer with JSON only:
{{"relevant": true}} or {{"relevant": false}}."""


def terms(text: str, cap: int = MAX_TERMS) -> str:
    """The search words of an answer: identifier-like words in order, without repeats, at most `cap`."""
    out, seen = [], set()
    for w in _WORD.findall(_LABEL.sub("", text or "")):
        k = w.lower()
        if k not in seen:
            seen.add(k)
            out.append(w)
        if len(out) >= cap:
            break
    return " ".join(out)


def designer_query(client, problem: str, design: dict | None, tag: str = "") -> str:
    """A short BM25 query in the designer's own words ('' when the call fails or gives no word: the caller falls
    back). `problem`: the design prompt as the designer saw it; `design`: its design (None: ask before designing)."""
    if design is None:
        msgs = [{"role": "user", "content": f"{problem}\n\n{ASK_BEFORE}"}]
    else:
        msgs = [{"role": "user", "content": problem},
                {"role": "assistant", "content": json.dumps(design, ensure_ascii=False)},
                {"role": "user", "content": ASK_AFTER}]
    try:
        r = client.chat(msgs, tag=tag or "b4:prior_art_query", max_tokens=300, fallback_no_reasoning=True)
    except Exception:  # noqa: BLE001 - the caller searches with its own query
        return ""
    return terms(getattr(r, "content", "") or "")


def _verdict(text: str) -> bool | None:
    from baselines.proposer_io import extract_json
    j = extract_json(text or "", key="relevant")
    if isinstance(j, dict) and isinstance(j.get("relevant"), bool):
        return j["relevant"]
    m = re.findall(r'"?relevant"?\s*[:=]\s*(true|false)', text or "", re.I)
    return (m[-1].lower() == "true") if m else None


def judge(client, problem: str, item: dict, tag: str = "", chars: int = CHARS) -> bool | None:
    """Is the retrieved chunk about the same problem? The chunk is cut as b4_prior_art.render cuts it."""
    t = item.get("text") or ""
    code = t if len(t) <= chars else t[:chars] + "\n# ... (cut)"
    msg = JUDGE.format(problem=(problem or "")[:PROBLEM_CHARS], repo=item.get("repo", ""), path=item.get("path", ""),
                       name=item.get("name", ""), code=code)
    try:
        r = client.chat([{"role": "user", "content": msg}], tag=tag or "b4:prior_art_judge", max_tokens=200,
                        fallback_no_reasoning=True)
    except Exception:  # noqa: BLE001
        return None
    return _verdict(getattr(r, "content", "") or "")
