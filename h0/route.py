"""Per-task routing between harness roots (I-42b): a root that holds `router.json` runs each task under the root of
the task's group. Infrastructure, like a composer: which groups exist, and which root each group gets, are learned
by the pipeline (scripts/i42b_route.py) and stored in router.json; nothing here names a benchmark or a task.

A task's group is the nearest centroid (cosine) of its instruction's hashed bag of words (tf-idf weights learned with
the centroids). Unknown words only change the hashing bucket they fall in; a task always gets a group.

router.json: {"dim": D, "idf": [D floats], "centroids": [[D floats] per group], "routes": {group: route dir name},
              "default": route dir name, "hashes": {route dir name: tree hash}}; route dirs live in <root>/routes/.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from functools import lru_cache
from pathlib import Path

_TOK = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return [t for t in _TOK.findall(str(text or "").lower()) if len(t) >= 2]


def bucket(tok: str, dim: int) -> int:
    return int(hashlib.md5(tok.encode("utf-8")).hexdigest()[:8], 16) % dim


def tf(text: str, dim: int) -> list[float]:
    v = [0.0] * dim
    for t in tokens(text):
        v[bucket(t, dim)] += 1.0
    return [math.log1p(x) for x in v]


def unit(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def vector(text: str, idf: list[float]) -> list[float]:
    return unit([a * b for a, b in zip(tf(text, len(idf)), idf)])


def nearest(v: list[float], centroids: list[list[float]]) -> int:
    return max(range(len(centroids)), key=lambda i: sum(a * b for a, b in zip(v, centroids[i])))


def is_router(root) -> bool:
    return (Path(root) / "router.json").exists()


@lru_cache(maxsize=16)
def _load(root: str) -> dict:
    return json.loads((Path(root) / "router.json").read_text(encoding="utf-8"))


def route_of(root, instruction: str) -> tuple[Path, int]:
    """(root to run the task under, its group)."""
    r = _load(str(Path(root).resolve()))
    g = nearest(vector(instruction, r["idf"]), r["centroids"])
    name = r["routes"].get(str(g)) or r["default"]
    return Path(root) / "routes" / name, g
