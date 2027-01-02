"""I-70 MILESTONE: where on the way to a solution do training runs stop?

Pass / fail says that a run failed, not where. For training tasks the pipeline (never the harness) holds the reference
answer, so code can measure an intermediate event of every run: did the reference answer ever appear in a tool result?
    success = P(reached) * P(success | reached) + P(not reached) * P(success | not reached)
The proposer gets these shares and, for each failed run it reads, on which side it failed. The reference itself is
never shown to a model and never written to a file. Tasks without a usable reference count as unknown.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

MIN_CHARS = 4  # shorter references match by chance


def norm(s) -> str:
    t = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def first_seen(path: str, reference: str, finish: str | None) -> int | None:
    """1-based index of the first tool result that holds the reference; 0 = never; None = cannot be measured."""
    a = norm(reference)
    if len(a) < MIN_CHARS:
        return None
    i = 0
    for e in json.loads(Path(path).read_text(encoding="utf-8"))["events"]:
        if e["type"] == "step" and e.get("tool") != finish:
            i += 1
            if f" {a} " in f" {norm(e.get('observation'))} ":
                return i
    return 0


class Milestone:
    def __init__(self, refs: dict[str, str], finish: str | None):
        self._refs, self.finish, self._memo = refs, finish, {}

    def at(self, r: dict) -> int | None:
        p = r["trajectory_path"]
        if p not in self._memo:
            ref = self._refs.get(r["task_id"])
            self._memo[p] = None if ref is None else first_seen(p, ref, self.finish)
        return self._memo[p]

    def tally(self, rs: list[dict]) -> dict:
        k = [(self.at(r), bool(r["success"])) for r in rs]
        k = [(a, s) for a, s in k if a is not None]
        hit, miss = [x for x in k if x[0]], [x for x in k if not x[0]]
        first = sorted(a for a, _ in hit)
        return {"n": len(k), "reached": round(len(hit) / max(1, len(k)), 3),
                "success_if_reached": round(sum(s for _, s in hit) / max(1, len(hit)), 3),
                "success_if_not": round(sum(s for _, s in miss) / max(1, len(miss)), 3),
                "first_at_median": first[len(first) // 2] if first else None}

    def text(self, rs: list[dict]) -> str:
        t = self.tally(rs)
        f = [self.at(r) for r in rs if not r["success"] and self.at(r) is not None]
        return (f"measured with the reference answers of the training tasks (the agent never sees them): the reference "
                f"answer appears in some tool result in {t['reached']:.0%} of the runs, first in tool call "
                f"{t['first_at_median']} (median). Runs in which it appears succeed in {t['success_if_reached']:.0%}, "
                f"the others in {t['success_if_not']:.0%}. Of {len(f)} failed runs, {sum(not a for a in f)} never had it in "
                f"any tool result and {sum(bool(a) for a in f)} had it and still failed")

    def label(self, r: dict) -> str:
        a = self.at(r)
        return ("" if a is None else "[the reference answer never appeared in any tool result of this run]" if a == 0
                else f"[the reference answer was in the result of tool call {a}, and the run still failed]")


def for_training(bench: str, ids: list[str], train_ids: list[str], finish: str | None) -> Milestone | None:
    """Only for training tasks: any other id is an error, not a silent use of its answer."""
    if not set(ids) <= set(train_ids):
        raise ValueError("reference answers may be read for training tasks only")
    from baselines import common as C
    ad = C.adapter(bench)
    if not hasattr(ad, "references"):
        return None
    return Milestone(ad.references(ids), finish)
