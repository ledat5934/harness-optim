"""Fork a B4 run at the start of its signature stage (SIGBOOST): a paired, cheaper comparison of signature-stage
variants (B4_CONFINE, B4_FEC, ...) on the very same core loop.

    PYTHONPATH=. B4_PROTOCOL=medium RESULTS_SUFFIX=luna6lowB python scripts/b4_stage_fork.py browsecomp_plus b4B1 b4B2

The new TAG gets a copy of the source run's workspace and of its output records up to the signature stage's first
design-dependent record, renamed to the new TAG. Run it with B4_RESUME=1 (run_b4.sh sets it) and the same seed:
the core loop, the bake-off and the signature stage's own inputs (the current harness's training runs, the decisive
states) are read back, the method's own model calls are replayed from the copied cache up to the first signature
design, and everything from the designs on is new. Design roots of the source run are not copied (a new design
of the same name must not inherit its files); dry-replay memos are keyed by content, so they are safe to share.
Nothing of the source run is changed.

`--whole --reset-val ROOT` (a change to what a later round starts from, e.g. B4_INHERIT): as `--whole`, also for a
source that adopted designs, but the held-out (val split) runs of the harness root named ROOT are left out, so that
harness starts the next round with no saved held-out run, as the source's did when the round began. Every other
record is kept: they are keyed by root and content hash, so a kept run is read back only for the harness it ran.

`--at-call N --redo c7_rev,c8,...` (a change inside the core loop, e.g. B4_CORE_GUARD or B4_STRUCT_FEATS, whose
first effect is known): the new TAG gets the source's first N model calls and all of its records except those of the
named candidates or attempts (run tags and harness roots that start with one of them), whose roots are not copied
either. Calls are read back by position (`_Replay`), so N must stop before the first call the change adds, drops or
alters; every call after it is made anew, and the named entries must cover every candidate built after it: a branch
is read back by candidate, attempt and source run, not by code, unless both runs set B4_REPLAY_HASH=1 and the
saved branch carries a harness hash.

`--whole` (a change to how a signature stage ends, e.g. B4_STACK_FALLBACK): the new TAG gets ALL of the source's
model calls and records, so the whole signature stage is read back and only what the change decides differently is
new (a test record is read back only for the harness it was run with: `_evaluate` matches its root and root hash).
Not an exact replay where the pipeline pools saved runs: the source's later runs of the current harness (e.g. the
reference side of a confirmation) are saved runs from the start, so FEC, nullcal pools and confirmations see them. Only for a source whose signature stage adopted nothing (a later round or a prune of the
source would have been made under a harness the replay may no longer pick).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

DESIGN = re.compile(r"^(stack:)?[ls]\d+[a-z]\d*")             # signature-stage design ids (and stacks of them)
DESIGN_ROOT = re.compile(r"^([ls]\d+[a-z]\d*(_|$)|stack_)")    # their build roots (<id>_a<attempt>) and stacks
LATE = {"sig_screen", "sig_screen_ctrl", "fec", "fec_ctrl"}  # phases that exist only once designs do
FIRST_DESIGN = re.compile(r"^b4:[^:]+:(sigdesign|mcvdesign|oracledesign)(_alt)?$")


HELD_OUT = {"bakeoff", "val", "inc_val", "inherit"}  # phases of full held-out runs (races, confirmations, inherited)


def _parse(line: str) -> dict | None:
    try:
        rec = json.loads(line)
    except Exception:  # the line a running source is still writing
        return None
    return rec if isinstance(rec, dict) else None


def design_dependent(rec: dict) -> bool:
    """A record that depends on a signature-stage design: its screen, its FEC forks and controls, its race runs."""
    ph, cand = rec.get("phase"), str(rec.get("cand") or "")
    return ph in LATE or (ph == "bakeoff" and bool(DESIGN.match(cand))) or "_confirm_" in str(rec.get("run_tag", ""))


def cut_records(lines: list[str]) -> int:
    """Index of the first output record that depends on a design (len(lines) when none does)."""
    for i, line in enumerate(lines):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if design_dependent(rec):
            return i
    return len(lines)


def cut_cache(lines: list[str]) -> int:
    """Index of the first signature design call in the method's call cache (len(lines) when there is none)."""
    for i, line in enumerate(lines):
        try:
            if FIRST_DESIGN.match(str(json.loads(line).get("tag") or "")):
                return i
        except Exception:
            continue
    return len(lines)


def rename(rec: dict, src: str, new: str) -> dict:
    """The record under the new TAG: its run tag and the harness roots of the source workspace."""
    out = dict(rec)
    if str(out.get("run_tag", "")).startswith(src + "_"):
        out["run_tag"] = new + out["run_tag"][len(src):]
    for k in ("root",):
        if isinstance(out.get(k), str):
            out[k] = out[k].replace(f"/runs/{src}/", f"/runs/{new}/")
    return out


def redone(name: str, redo) -> bool:
    """A record's run tag (after `<TAG>_<bench>_`) or a root's name that belongs to a candidate or attempt to redo."""
    return any(name == p or name.startswith(p + "_") for p in redo)


def fork(out_dir: Path, bench: str, src: str, new: str, whole: bool = False, reset_val: str = "",
         at_call: int | None = None, redo=()) -> dict:
    src_out, new_out = out_dir / f"{src}_{bench}.jsonl", out_dir / f"{new}_{bench}.jsonl"
    src_ws, new_ws = out_dir / "runs" / src / bench, out_dir / "runs" / new / bench
    if new_out.exists() or new_ws.exists():
        raise SystemExit(f"{new_out} or {new_ws} exists: pick another TAG (nothing was changed)")
    if not src_out.exists() or not src_ws.exists():
        raise SystemExit(f"no run {src} on {bench} in {out_dir}")
    c_src = src_ws / "llm_cache.jsonl"
    c_lines = c_src.read_text(encoding="utf-8").splitlines() if c_src.exists() else []
    if at_call is not None:
        if whole or not 0 <= at_call <= len(c_lines) or not redo:
            raise SystemExit("--at-call needs 0 <= N <= the source's model calls and --redo, not --whole "
                             "(nothing was changed)")
    c = at_call if at_call is not None else len(c_lines) if whole else cut_cache(c_lines)
    if at_call is None and whole:
        sb = src_ws / "sigboost.json"
        rounds = json.loads(sb.read_text()).get("rounds", []) if sb.exists() else None
        if rounds is None or (any(r.get("chosen") for r in rounds) and not reset_val):
            raise SystemExit("--whole needs a source whose signature stage ended adopting nothing (nothing was changed)")
    elif at_call is None and c == len(c_lines):  # forking earlier would replay only part of the core loop
        raise SystemExit(f"{src} has not reached its signature designs yet (nothing was changed)")
    lines = src_out.read_text(encoding="utf-8").splitlines()
    k = len(lines) if (whole or at_call is not None) else cut_records(lines)
    pre = f"{src}_{bench}_"

    def reset(r: dict) -> bool:  # a full held-out run of the harness whose saved runs start empty
        return (bool(reset_val) and Path(str(r.get("root") or "")).name == reset_val and not r.get("fork_of")
                and r.get("phase") in HELD_OUT)
    def dropped(r: dict) -> bool:  # a run of a candidate or attempt the fork builds again
        t = str(r.get("run_tag", ""))
        return bool(redo) and t.startswith(pre) and redone(t[len(pre):], redo)
    kept = [json.dumps(rename(r, src, new)) for r in map(_parse, lines[:k])
            if r is not None and not reset(r) and not dropped(r)]  # the source may still run
    shutil.copytree(src_ws, new_ws, ignore=lambda d, names: [
        n for n in names if Path(d).name == "roots" and (DESIGN_ROOT.match(n) or redone(n, redo))])
    (new_ws / "llm_cache.jsonl").write_text("".join(l + "\n" for l in c_lines[:c]), encoding="utf-8")
    for f in new_ws.glob("*"):  # the source's own signature-stage reports
        if f.is_file() and (f.name == "sigboost.json" or DESIGN_ROOT.match(f.name)):
            f.unlink()
    new_out.write_text("".join(l + "\n" for l in kept), encoding="utf-8")
    return {"records": len(lines), "kept": len(kept), "cache": len(c_lines), "cache_kept": c,
            "workspace": str(new_ws), "output": str(new_out)}


if __name__ == "__main__":
    args = sys.argv[1:]
    whole, reset_val, at_call, redo = "--whole" in args, "", None, ()
    for opt in ("--reset-val", "--at-call", "--redo"):
        if opt in args:
            v = args[args.index(opt) + 1]
            args = [a for a in args if a not in (opt, v)]
            if opt == "--reset-val":
                reset_val = v
            elif opt == "--at-call":
                at_call = int(v)
            else:
                redo = tuple(x for x in v.split(",") if x)
    bench, src, new = [a for a in args if a != "--whole"][:3]
    from baselines import common as C
    C.use_protocol(C.PROTOCOLS[os.environ.get("B4_PROTOCOL", "medium")])
    print(json.dumps(fork(Path(C.OUT), bench, src, new, whole, reset_val, at_call, redo), indent=1))
