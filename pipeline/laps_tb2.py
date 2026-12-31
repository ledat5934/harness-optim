"""v31 on Terminal-Bench 2: what v30 found from H0 is compared with the harness in use, on the sealed tasks of v30. Rules: docs/ideas_backlog.md, I-111.

  present           the harness an earlier search of this pipeline delivered from H0
  v30               the harness v30 delivered from H0
  present with v30  the present harness with the parts of v30 that fit into it

EACH runs of every version on every sealed task, side by side; the present harness stays unless another version solves at least GAIN more.
No model writes anything here and no text is edited.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import harness as HN
from pipeline import laps as L
from pipeline.decide import Sealed
from pipeline.explore import ROLLS
from pipeline.tasks import C, P, mean, say

import i83_run as E  # noqa: E402
from baselines import b4_core as K  # noqa: E402

EACH = 8                     # there are 19 sealed tasks, not 40: twice the runs per task
V30 = L.RES / "v30"


def on_top(dest: Path, root: Path, parts: list[dict]) -> tuple[Path | None, list[str]]:
    """`root` with those of `parts` that fit into it, and their ids; None if none does. A small edit fits only on the component it was written on."""
    C.new_candidate(dest, root, {"method": "pipeline"})
    used = []
    for p in parts:
        if p["kind"] in HN.FILES:
            (dest / HN.FILES[p["kind"]]).write_text(p["code"], encoding="utf-8")
        elif p["kind"] == "core":
            K.write(p["code"], dest)
        elif HN.component(dest, p["slot"]) == p["on"]:
            f = dest / "bundle.json"
            (dest / "variants" / p["slot"] / f"{p['vname']}.py").write_text(p["code"], encoding="utf-8")
            b = json.loads(f.read_text()) if f.exists() else {}
            f.write_text(json.dumps(b | {p["slot"]: {"name": p["vname"], "config": {}}}, indent=1), encoding="utf-8")
        else:
            continue
        used.append(p["id"])
    return (dest if used and not K.gate(dest) else None), used


def runs(tk, arms: dict, ks) -> dict:
    """`ks` runs of every version on every sealed task, side by side; what is stored is not run again"""
    out = tk.d / "sealed.jsonl"
    for tasks, fetched in Sealed(tk).batches():
        have = {(r["cand"], r["k"], r["task_id"]) for r in tk.raw(out)}
        todo = [(n, k) for k in ks for n in arms if any((n, k, t) not in have for t in tasks)]
        if not todo:
            continue

        def one(x):
            with ROLLS:
                tk.runs(x[0], arms[x[0]], tasks, x[1], out, f"v31_{tk.bench}_sealed")
        with ThreadPoolExecutor(len(todo)) as ex:
            list(ex.map(one, todo))
        if fetched:   # images that were not here before the run
            for t in tasks:
                subprocess.run(["docker", "rmi", tk.image(t)], capture_output=True)
    return {n: [r for r in tk.rows(out, n) if r["k"] in ks] for n in arms}


def lap(tk) -> dict:
    P.memo_search(tk.bench)
    st = json.loads((V30 / tk.bench / "state.json").read_text())["final"]
    if not st:
        raise RuntimeError("v30 has not delivered its harness yet")
    if not (tk.d / "here.json").exists():
        shutil.copy2(V30 / tk.bench / "here.json", tk.d / "here.json")
    now = {"id": "present", "root": str(E.current(tk.bench)), "new": False}
    if not st["parts"]:
        say("v30 found nothing that holds: the harness stays")
        return now
    arms = {"present": Path(now["root"]), "v30": Path(st["root"])}
    f = tk.d / "roots" / "both"
    both, used = (f, json.loads((f / "used.json").read_text())) if (f / "used.json").exists() else on_top(f, arms["present"], st["parts"])
    if both:
        (f / "used.json").write_text(json.dumps(used))
        arms["present with v30"] = both
    say(f"{len(tk.sealed)} sealed tasks, {EACH} runs of each: {', '.join(arms)}; parts of v30: {', '.join(p['id'] for p in st['parts'])}; in the present harness: {', '.join(used) or 'none fits'}")
    s = {n: mean(v, "ok") for n, v in runs(tk, arms, range(EACH)).items()}
    for n in s:
        say(f"  {n}: {s[n]:.1%} solved")
    w = L.best(s, "present")
    return now | {"id": w, "root": str(arms[w]), "new": w != "present", "sealed": s}
