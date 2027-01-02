"""A harness: H0 and, in order, the parts the pipeline accepted.

A part is a dict {"kind", "id", "code", ...}. The kinds:
  small                       one component of a slot, "when X then do Y"; "slot", "vname", "on" (the component it was written on top of)
  core                        a core module (baselines/b4_core.py), on top of the components that are there
  search tool beside answer   a file of its own (search_agent.py, tool_part.py, beside_part.py, answer_stage.py); at most one of each kind
"""
from __future__ import annotations

import hashlib
import itertools
import json
import shutil
import threading
from pathlib import Path

from pipeline.tasks import BS, C
from baselines import b4_answer as A
from baselines import b4_core as K
from baselines import b4_newtool as NT
from baselines import b4_seeker as S

FILES = {"search": S.FILE, "tool": NT.FILE, "beside": BS.FILE, "answer": A.FILE}
LARGE = ("core", *FILES)
_LOCK = threading.Lock()


def key(h: list[dict]) -> str:
    return hashlib.sha256(json.dumps([[p["kind"], p.get("slot"), p["code"]] for p in h]).encode()).hexdigest()[:12] if h else "h0"


def name(h: list[dict]) -> str:
    return "+".join(["H0", *(p["id"] for p in h)])


def of(h: list[dict], kind: str) -> dict | None:
    return next((p for p in h if p["kind"] == kind), None)


def put(h: list[dict], part: dict) -> list[dict]:
    """`part` added; a large one takes the place of the one of its kind."""
    return [p for p in h if p["kind"] == "small" or p["kind"] != part["kind"]] + [part]


def component(root: Path, slot: str) -> str:
    f = Path(root) / "bundle.json"
    v = (json.loads(f.read_text()) if f.exists() else {}).get(slot, "default")
    return v if isinstance(v, str) else v["name"]


def assemble(h: list[dict], folder: Path) -> Path | None:
    """The root of a harness, or None if its parts do not fit together."""
    if not h:
        return C.H0_ROOT
    dest = Path(folder) / key(h)
    with _LOCK:
        if (dest / "ready").exists():
            return dest
        shutil.rmtree(dest, ignore_errors=True)
        C.new_candidate(dest, C.H0_ROOT, {"method": "pipeline", "parts": [p["id"] for p in h]})
        for p in h:
            if p["kind"] in FILES:
                (dest / FILES[p["kind"]]).write_text(p["code"], encoding="utf-8")
            elif p["kind"] == "core":
                K.write(p["code"], dest)
            else:
                if component(dest, p["slot"]) != p["on"]:
                    return None   # written on top of a component that is not there
                f = dest / "bundle.json"
                (dest / "variants" / p["slot"] / f"{p['vname']}.py").write_text(p["code"], encoding="utf-8")
                b = json.loads(f.read_text()) if f.exists() else {}
                f.write_text(json.dumps(b | {p["slot"]: {"name": p["vname"], "config": {}}}, indent=1), encoding="utf-8")
        if K.gate(dest):
            return None
        (dest / "ready").write_text("")
    return dest


def fitting(h: list[dict], folder: Path) -> tuple[list[dict], Path]:
    """`h` without the small edits that no longer find the component they were written on, and its root"""
    while True:
        root = assemble(h, folder)
        if root is not None:
            return h, root
        small = [p for p in h if p["kind"] == "small"]
        if not small:
            raise ValueError("the harness does not load")
        h = [p for p in h if p is not small[-1]]


def subsets(h: list[dict]) -> list[list[dict]]:
    """Every combination of the parts, in their order, with at most one large part of a kind; the empty one is H0."""
    one = lambda c: len({p["kind"] for p in c if p["kind"] != "small"}) == sum(p["kind"] != "small" for p in c)
    return [list(c) for n in range(len(h) + 1) for c in itertools.combinations(h, n) if one(c)]


# ---------------------------------------------------------------- smaller versions of one part, made without a model
def without_event(src: str, event: str) -> str:
    """A companion program that is not called at one kind of event"""
    return src.rstrip("\n") + f'''


_except_{event} = beside


def beside(event, task, steps, act, chat, chat_many, tools, left, memo):
    return None if event == "{event}" else _except_{event}(event, task, steps, act, chat, chat_many, tools, left, memo)
'''


def off(src: str) -> list[str]:
    return [e for e in ("start", "result", "end") if f'return None if event == "{e}" else' in src]


def smaller(h: list[dict]) -> list[tuple[str, list[dict]]]:
    """(what is missing, the harness without it): each part, and each kind of event of a companion program"""
    out = [(p["id"], [q for q in h if q is not p]) for p in h]
    b = of(h, "beside")
    gone = off(b["code"]) if b else []
    if b and len(gone) < 2:
        for e in ("start", "result", "end"):
            if e not in gone:
                out.append((f"{b['id']} at {e}", [{**p, "id": f"{p['id']}-{e}", "code": without_event(p["code"], e)} if p is b else p for p in h]))
    return out
