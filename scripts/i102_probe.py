"""Early test of I-102 (rules: docs/ideas_backlog.md): can the questions that every program still loses be won at all? Diagnosis only: nothing of it goes
into a harness or to an agent. On the 45 unseen questions (training and validation, never test). Prints totals only.

  python scripts/i102_probe.py ceiling BENCH   the fixed model gets the question and the full evidence documents
  python scripts/i102_probe.py wall BENCH      best rank of an evidence document for the queries that stored runs wrote, and for the question itself
"""
from __future__ import annotations

import collections
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import i101_run as N  # noqa: E402

X, S, C, I = N.X, N.S, N.C, N.I
WS, ROLLS, CHARS, DEPTH = C.ROOT / "results" / "i102", 2, 600_000, 1000
ASK = """Answer the question from the documents below. They were selected because they hold the evidence for it.

Question: {q}

{docs}

Question again: {q}
Reason briefly, then end with one line: `Exact Answer: ...`"""


def stored():
    """question -> stored runs of the one-shot programs and of the first laboratory program"""
    got = collections.defaultdict(list)
    for f in ("blind.jsonl", "unseen.jsonl"):
        for r in I.rows_of(N.WS / "browsecomp_plus" / f):
            if not X.R.refused(r) and Path(r["root"]).name in ("blind_1", "blind_2", "blind_3", N.EARLY):
                got[r["task_id"]].append(r)
    return got


def hard(got) -> set:
    return {t for t, v in got.items() if sum(bool(r["success"]) for r in v) / len(v) <= .5}


def packed(texts, chars=CHARS) -> str:
    """The documents, each cut to an equal share of the room only if they do not fit"""
    if sum(map(len, texts)) > chars:
        texts = [t[:chars // len(texts)] for t in texts]
    return "\n\n".join(f"--- document {i} ---\n{t}" for i, t in enumerate(texts, 1))


def ceiling(bench):
    from baselines.b4_oracle import bcp_refs
    got, client, ad = stored(), I.Meter(I.MODEL), C.adapter(bench)
    refs, out, text = bcp_refs(got), WS / bench / "ceiling.jsonl", lambda d: json.loads(ad.searcher().doc_raw(d) or '{"contents": ""}')["contents"]
    out.parent.mkdir(parents=True, exist_ok=True)
    have = {(r["task_id"], r["k"]) for r in I.rows_of(out)}

    def one(job):
        t, k = job
        env = ad.BCPEnv(t, client)
        docs = [text(d) for d in sorted({*refs[t]["evidence"], *refs[t]["gold"]})]
        env.answer = client.chat([{"role": "user", "content": ASK.format(q=env.row["query"], docs=packed(docs))}], tag="i102:ceiling", max_tokens=8192).content
        return {"task_id": t, "k": k, "ok": bool(env.evaluate()[0]), "docs": len(docs), "chars": sum(map(len, docs))}
    jobs = [(t, k) for t in sorted(got) for k in range(ROLLS) if (t, k) not in have]
    with ThreadPoolExecutor(6) as ex:
        for r in ex.map(one, jobs):
            with open(out, "a") as f:
                f.write(json.dumps(r) + "\n")
    rows, H = I.rows_of(out), hard(got)
    for name, keep in {"hard": lambda t: t in H, "easy": lambda t: t not in H}.items():
        v = collections.defaultdict(list)
        for r in rows:
            if keep(r["task_id"]):
                v[r["task_id"]].append(r)
        a = [sum(r["ok"] for r in w) / len(w) for w in v.values()]
        print(f"{name}: {len(v)} questions, right {sum(a) / len(a):.1%}; in every run {sum(x == 1 for x in a)}, in none {sum(x == 0 for x in a)}; "
              f"{sum(w[0]['docs'] for w in v.values()) / len(v):.1f} documents, {sum(w[0]['chars'] for w in v.values()) / len(v):.0f} characters")
    print(f"DONE ceiling, tokens {client.used}")


def wall(bench):
    from baselines.b4_oracle import bcp_refs
    got, ad = stored(), C.adapter(bench)
    refs, H, find = bcp_refs(got), hard(got), ad.searcher()._s.search  # the ids alone: the texts of a thousand documents per query take minutes
    rank = lambda q, ev: next((i for i, h in enumerate(find(str(q)[:4000], DEPTH), 1) if h.docid in ev), None)
    best = {}
    for t, v in got.items():
        qs = {str((e.get("args") or {}).get("query") or "") for r in v for e in json.loads(Path(r["trajectory_path"]).read_text())["events"]
              if e["type"] == "step" and e["tool"] == "search"} - {""}
        ev = set(refs[t]["evidence"])
        own = [x for x in (rank(q, ev) for q in qs) if x]
        best[t] = (min(own, default=None), rank(ad.BCPEnv(t, None).row["query"], ev))
    for name, keep in {"hard": lambda t: t in H, "easy": lambda t: t not in H}.items():
        for j, what in enumerate(("queries of the runs", "the question itself")):
            v = [best[t][j] for t in best if keep(t)]
            print(f"{name}, {what}: " + ", ".join(f"in the first {n}: {sum(bool(x) and x <= n for x in v)}" for n in (5, 50, 200, DEPTH)) + f", of {len(v)}")
    print("DONE wall")


if __name__ == "__main__":
    {"ceiling": ceiling, "wall": wall}[sys.argv[1]](sys.argv[2])
