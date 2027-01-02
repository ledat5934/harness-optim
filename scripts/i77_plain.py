"""The plain control of I-77: one call that re-reads everything, with the wording of scripts/i77_answer_headroom.py (written by hand on 2026-12-24,
before the laboratory). It answers only "is the agent's part better than the obvious one with extra compute?" and never enters a harness or a prompt."""
import json

from benchmarks.common import truncate


def answer(question, results, draft, chat, chat_many):
    body = "\n\n".join(f"### Result {i}\n" + json.dumps(r["args"], ensure_ascii=False) + "\n" + truncate(r["text"], 8000) for i, r in enumerate(results, 1))[:400000]
    return chat(f"Question: {question}\n\nBelow is everything that searches in a document collection returned.\n\n{body}\n\nAnswer the question from these results. "
                "Go through the possible answers and compare each with every condition of the question; give the best one even if not every condition can be "
                "checked. End with a line `Exact Answer: ...`.", max_tokens=8000).content
