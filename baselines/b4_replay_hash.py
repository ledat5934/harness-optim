"""I-46 REPLAY-HASH: a resumed or forked run reads back a saved result only for the content it was made for.

Two read-backs of a resumed run (`B4_RESUME=1`, also every stage fork) are keyed by position and name, not by content:

- `_Replay` (b4_repertoire) hands the i-th saved model answer to the i-th call when the tags agree. A tag names the
  kind of call ("b4:<bench>:impl"), not the request. A change that adds or drops one call of a kind that is used
  again later (a guarded rebuild, a revision that is no longer needed) shifts every later answer of that kind onto
  another request: the next candidate silently gets the previous candidate's code.
- `run_forks` (b4_branch) reuses a saved branch by its run tag: candidate, attempt and source run. A candidate that is
  built again into the same attempt directory with other code gets the old code's branches.

Fix, in three modes (`B4_REPLAY_HASH`):
- "0" (default): new saved answers carry a hash of their request, new branch records the harness hash
  (`common.tree_hash`). Nothing is read differently.
- "check": as "0", and a read-back whose saved hash differs from the current one is reported (it is still used).
  A plain resume with no change that reports nothing shows the requests are stable across processes.
- "1": a saved answer that has a hash is handed out only to a call with the same tag and the same request, first
  saved first. A call that matches none goes to the model and is appended; a saved answer no call asks for stays
  unused. A saved branch whose harness hash differs from the harness now at that path is run again.
Saved answers and branches written before this change have no hash: they are read back by position and name, as
before.
"""
from __future__ import annotations

import hashlib
import json
import os

MODE = os.environ.get("B4_REPLAY_HASH", "0")
ON = MODE == "1"
CHECK = MODE in ("1", "check")


def key(msgs, tag: str) -> str:
    """Hash of one model request: its tag and its messages."""
    blob = json.dumps(msgs, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(f"{tag}\x00{blob}".encode("utf-8")).hexdigest()[:20]


class Index:
    """The saved answers that carry a hash and are not used yet, by (tag, hash), first saved first."""

    def __init__(self, cache: list[dict], start: int = 0):
        self.free: dict[tuple, list[int]] = {}
        for j in range(start, len(cache)):
            e = cache[j]
            if e.get("h"):
                self.free.setdefault((e.get("tag"), e["h"]), []).append(j)

    def take(self, tag: str, h: str) -> int | None:
        q = self.free.get((tag, h))
        return q.pop(0) if q else None


def stale_branch(rec: dict, rh: str | None) -> bool:
    """A saved branch made with other harness content than the harness now at its path (records without a hash
    cannot tell, and count as current)."""
    return bool(rh) and bool(rec.get("root_hash")) and rec.get("root_hash") != rh
