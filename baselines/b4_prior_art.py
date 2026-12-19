"""I-29 PRIOR-ART: retrieval of open-source agent-harness code for the signature stage ("borrow widely, verify
strictly").

The corpus (scripts/prior_art_corpus.py) is built once by a fixed rule and filtered for leaks; nothing goes to the
network while the pipeline runs. A design answer's hypothesis and mechanism are the query (BM25 over identifiers,
docstrings and comments); the top chunks, a few repositories at most, are shown to the designer, who may revise the
design to adapt or reuse one, and to the build, which may reuse its code within the usual rules (imports, literal
size, no task text). Whatever is borrowed is then judged like any other design: dry replay, CONFINE/GUARD, screen,
footprint, FEC or race, confirmation. Each design records the chunks it was shown and those it says it used.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import pickle
import re
from collections import Counter
from pathlib import Path

MODE = os.environ.get("B4_PRIOR_ART", "0")
ON = MODE in ("1", "alt")
ALT = MODE == "alt"  # B-0068: half the designs (alternating, see arm()) get prior art, the other half do not
K = int(os.environ.get("B4_PRIOR_ART_K", "5"))
PER_REPO = 2
CHARS = int(os.environ.get("B4_PRIOR_ART_CHARS", "2500"))  # per chunk shown
# I-29 pilot (A-0074, B-0084): what the retrieval query is made of, and where the prior art enters the design.
# QUERY: full = slot + edit_type + hypothesis + mechanism (v8k); nomech = without the mechanism; designer = a short
# query the designer writes (baselines/b4_pa_query.py). AT: revise = after the design (v8k); design = in the design
# prompt, before a mechanism is chosen (the query then comes from the designer, from the prompt alone).
QUERY = os.environ.get("B4_PRIOR_ART_QUERY", "full")
AT = os.environ.get("B4_PRIOR_ART_AT", "revise")
CORPUS = Path(os.environ.get("B4_PRIOR_ART_CORPUS", str(Path(__file__).resolve().parents[1] / "third_party" / "prior_art")))
# one corpus per benchmark (its repositories are taken before that benchmark's first release): CORPUS / <bench>

_STOP = set("""self cls return def class import from none true false if else elif for while in is not and or try except
finally with as pass raise lambda yield async await the a an of to and in is it this that be on for with by args kwargs
str int dict list bool float any optional typing get set""".split())
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9_]*", text or ""):
        for p in _CAMEL.sub("_", w).lower().split("_"):
            if len(p) > 2 and p not in _STOP:
                out.append(p)
    return out


class Index:
    """BM25 (k1 1.5, b 0.75) over the corpus chunks; near-duplicate chunks (same normalised text) kept once."""

    def __init__(self, docs: list[dict]):
        self.docs, seen = [], set()
        for d in docs:
            h = hashlib.sha1(re.sub(r"\s+", " ", d["text"]).encode("utf-8")).hexdigest()
            if h not in seen:
                seen.add(h)
                self.docs.append(d)
        self.tf = [Counter(tokens(d["name"] + " " + d["path"] + " " + d["text"])) for d in self.docs]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(1, len(self.len))
        df = Counter()
        for c in self.tf:
            df.update(c.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.post: dict[str, list[int]] = {}
        for i, c in enumerate(self.tf):
            for t in c:
                self.post.setdefault(t, []).append(i)

    def search(self, query: str, k: int = K, per_repo: int = PER_REPO) -> list[tuple[float, dict]]:
        q = Counter(tokens(query))
        score: dict[int, float] = {}
        for t in q:
            for i in self.post.get(t, ()):
                f = self.tf[i][t]
                score[i] = score.get(i, 0.0) + self.idf[t] * f * 2.5 / (f + 1.5 * (0.25 + 0.75 * self.len[i] / self.avg))
        out, by = [], Counter()
        for i in sorted(score, key=lambda i: -score[i]):
            d = self.docs[i]
            if by[d["repo"]] >= per_repo:
                continue
            by[d["repo"]] += 1
            out.append((score[i], d))
            if len(out) >= k:
                break
        return out


_IDX: dict = {}  # one index per benchmark ("" = the corpus last given explicitly)


def arm(cid: str) -> bool:
    """Whether design `cid` gets prior art. All of them with B4_PRIOR_ART=1; with `alt`, designs alternate within a
    signature (l1a yes, l1a2 no, l1a3 yes) and the starting arm alternates between signatures (l1b no, l1b2 yes)."""
    if not ON:
        return False
    if not ALT:
        return True
    m = re.match(r"^[ls]\d+([a-z])(\d*)$", cid or "")
    if not m:
        return int(hashlib.sha1((cid or "").encode()).hexdigest(), 16) % 2 == 1
    return (ord(m.group(1)) - 97 + int(m.group(2) or 1)) % 2 == 1


def index(corpus: Path | None = None, bench: str = "") -> Index | None:
    if corpus is None and bench in _IDX:
        return _IDX[bench]
    corpus = corpus or (CORPUS / bench if bench else CORPUS)
    f = corpus / "corpus.jsonl"
    if not f.exists():
        return None
    pk = corpus / f"index_{hashlib.sha1(f'{f.stat().st_size}:{f.stat().st_mtime_ns}'.encode()).hexdigest()[:8]}.pkl"
    idx = None
    if pk.exists():
        try:
            idx = pickle.loads(pk.read_bytes())
        except Exception:
            idx = None
    if idx is None:
        docs = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
        idx = Index(docs)
        try:
            pk.write_bytes(pickle.dumps(idx))
        except Exception:
            pass
    _IDX[bench] = idx
    return idx


def chunk_id(d: dict) -> str:
    return hashlib.sha1(f"{d['repo']}:{d['path']}:{d['name']}".encode()).hexdigest()[:8]


def retrieve(query: str, k: int = K, bench: str = "") -> list[dict]:
    idx = index(bench=bench)
    if idx is None:
        return []
    return [{**d, "id": chunk_id(d), "score": round(s, 2)} for s, d in idx.search(query, k)]


def by_id(ids: list[str], bench: str = "") -> list[dict]:
    """The chunks with these ids, in that order (a design keeps only ids; the build reads the code again)."""
    idx = index(bench=bench)
    if idx is None:
        return []
    want = {i: n for n, i in enumerate(ids)}
    got = [{**d, "id": chunk_id(d)} for d in idx.docs if chunk_id(d) in want]
    return sorted(got, key=lambda d: want[d["id"]])


QUERY_FIELDS = {"full": ("slot", "edit_type", "hypothesis", "mechanism"), "nomech": ("slot", "edit_type", "hypothesis")}


def query_text(d: dict | None, mode: str = "", client=None, problem: str = "") -> str:
    """The retrieval query for design `d` (None at design time). `designer` asks the designer for it (one short call)."""
    return query(d, mode, client, problem)[0]


def query(d: dict | None, mode: str = "", client=None, problem: str = "") -> tuple[str, bool]:
    """(query, fell back): a designer query that comes back empty falls back to the `full` fields when there is a
    design (B-0085); at design time there is none, so the query stays empty (nothing is retrieved)."""
    mode = mode or QUERY
    if mode == "designer" or d is None:
        from baselines import b4_pa_query as PQ
        q = PQ.designer_query(client, problem, d)
        if q or d is None:
            return q, not q
        mode = "full"
        return " ".join(str(d.get(k) or "") for k in QUERY_FIELDS[mode]), True
    return " ".join(str(d.get(k) or "") for k in QUERY_FIELDS.get(mode, QUERY_FIELDS["full"])), False


def render(items: list[dict], chars: int = CHARS) -> str:
    out = []
    for it in items:
        t = it["text"] if len(it["text"]) <= chars else it["text"][:chars] + "\n# ... (cut)"
        out.append(f"### [{it['id']}] {it['repo']} :: {it['path']} :: {it['name']} (licence {it['licence']})\n"
                   f"```python\n{t}\n```")
    return "\n\n".join(out)


DESIGN = """
## Prior art: code from open-source agent harnesses
The pipeline retrieved these components from open-source agent harnesses (permissive licences) for the mechanism you
proposed. They were written for other agents and other tasks. If one of them, or an idea in it, would serve the
failure above better than your design, revise the design to adapt or reuse it: the edit still goes into ONE slot of
THIS harness, under the same rules. If none fits, keep your design.

{items}

Answer again with the whole JSON object, with one more field: "prior_art": [the ids of the items your design uses,
or [] for none].{keep_when}"""

SECOND_LOOK = """
## Second look
Look at your design once more. If a different mechanism would serve the failure above better than your design, revise
the design: the edit still goes into ONE slot of THIS harness, under the same rules. If not, keep your design.

Answer again with the whole JSON object, with one more field: "prior_art": [].{keep_when}"""
# B-0070: the arm without prior art gets the same second call, without the code, so the arms differ only in the code

KEEP_WHEN = " Keep the same `when`: the pipeline measured it already."

DESIGN_TIME = """

## Prior art: code from open-source agent harnesses
The pipeline retrieved these components from open-source agent harnesses (permissive licences) for the failure above.
They were written for other agents and other tasks. You may adapt or reuse one of them, or an idea in one, in your
design: the edit still goes into ONE slot of THIS harness, under the same rules.

{items}

Add one more field to your JSON object: "prior_art": [the ids of the items your design uses, or [] for none]."""

DESIGN_TIME_NONE = """

## Prior art
No components were retrieved for this design. Add one more field to your JSON object: "prior_art": []."""
# AT=design: the arm without prior art gets the same section without the code (as SECOND_LOOK for AT=revise)

BUILD = """
## Prior art the design draws on
The design adapts the components below from open-source agent harnesses. You may reuse their code, adapted to this
harness's interfaces and to the rules above (allowed imports, string constants, no network or files); keep a comment
naming the source (repository and path).

{items}
"""


def similarity(code: str, items: list[dict]) -> dict:
    """Share of the built file's token 4-grams found in each item (how much of the build is borrowed text)."""
    def grams(t):
        w = tokens(t)
        return {tuple(w[i:i + 4]) for i in range(max(0, len(w) - 3))}
    g = grams(code)
    return {it["id"]: round(len(g & grams(it["text"])) / max(1, len(g)), 3) for it in items}
