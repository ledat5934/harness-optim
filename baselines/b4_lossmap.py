"""I-78 LOSS MAP: an agent that finds out where runs are lost, so that the pipeline itself chooses where to open a laboratory.

In I-76 and I-77 a person counted the losses. Here an agent studies stored training runs with programs of its own and writes

    NAMES = [...]                    # one name per checkpoint, in the order a run meets them
    PARTS = [...]                    # "tool" or "loop": the part of the harness that acts between the checkpoint before and this one
    def checkpoints(run, others): return [bool, ...]

A failed run is lost at the first checkpoint it misses; one that passes them all is lost in the last step (what it submits, which
`checkpoints` never sees). No checkpoint is believed: `judge` tests each one on the outcomes, and `run` holds no outcome. The prompt says how
the map is measured. It names no checkpoint and no result of ours.
"""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import threading
from pathlib import Path

from baselines import b4_tool as T

PARTS = ("tool", "loop")
STUDIES, MAPS, CODE_S = 20, 8, 300
SOLVED_PASS, SEEN_LOW, UNSEEN_PASS = 0.9, 5, 0.8  # solved runs that pass; percentile of the bootstrap above 0; solved runs that pass, unseen tasks
MAX_CP = 8


# ---------------------------------------------------------------- measuring a map
def judge(rows: list[dict], names, parts, strict=True) -> dict:
    """rows: {"task", "ok", "cp": [bool]}. Shares are over all runs, each task with the same weight."""
    tasks = sorted({r["task"] for r in rows})
    size = {t: sum(r["task"] == t for r in rows) for t in tasks}
    share = lambda f: sum(sum(bool(f(r)) for r in rows if r["task"] == t) / size[t] for t in tasks) / len(tasks)
    first = lambda r: next((k for k, x in enumerate(r["cp"]) if not x), len(r["cp"]))
    out, solved = [], [r for r in rows if r["ok"]]
    for k, (name, part) in enumerate(zip(names, parts)):
        d = []
        for t in tasks:
            a, b = ([r["ok"] for r in rows if r["task"] == t and bool(r["cp"][k]) == w] for w in (True, False))
            if a and b:
                d.append(sum(a) / len(a) - sum(b) / len(b))
        rng = random.Random(k)
        bs = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(1000)) if d else [0.0]
        gain, low = sum(d) / len(d) if d else 0.0, bs[len(bs) * SEEN_LOW // 100]
        keep = sum(bool(r["cp"][k]) for r in solved) / max(1, len(solved))
        ok = keep >= SOLVED_PASS and len(d) >= 3 and low > 0 if strict else keep >= UNSEEN_PASS and gain > 0
        up = [r["ok"] for r in rows if all(r["cp"][:k + 1])]
        out.append({"name": name, "part": part, "solved_pass": round(keep, 3), "gain": round(gain, 3), "low": round(low, 3), "tasks": len(d), "valid": bool(ok),
                    "lost": round(share(lambda r: not r["ok"] and first(r) == k), 4), "after": round(sum(up) / max(1, len(up)), 3)})
    # a checkpoint that failed its test locates nothing: its runs move on to the next valid checkpoint they miss
    good = [k for k, c in enumerate(out) if c["valid"]]
    where = lambda r: next((k for k in good if not r["cp"][k]), -1)
    value = dict.fromkeys((*PARTS, "last"), 0.0)
    for k in good:
        up = [r["ok"] for r in rows if all(r["cp"][j] for j in good if j <= k)]
        value[out[k]["part"]] += share(lambda r: not r["ok"] and where(r) == k) * sum(up) / max(1, len(up))
    value["last"] = share(lambda r: not r["ok"] and where(r) == -1)
    failed = share(lambda r: not r["ok"])
    return {"checkpoints": out, "failed": round(failed, 4), "located": round(sum(share(lambda r, k=k: not r["ok"] and where(r) == k) for k in good), 4),
            "value": {p: round(v, 4) for p, v in value.items()}, "top": max(value, key=value.get), "valid": len(good)}


def text(s: dict) -> str:
    t = [f"{k}. {c['name']} ({c['part']}): {'VALID' if c['valid'] else 'not valid'}; {c['solved_pass']:.0%} of solved runs pass it; in tasks with both kinds of runs "
         f"({c['tasks']}), runs that pass it are solved {c['gain']:+.0%} more often (lower bound {c['low']:+.0%}); {c['lost']:.0%} of all runs fail and miss "
         "it first" for k, c in enumerate(s["checkpoints"], 1)]
    return "\n".join(t + [f"{s['failed']:.0%} of all runs failed; valid checkpoints locate {s['located']:.0%}. Score: {s['located'] / max(1e-9, s['failed']):.0%} of "
                          "the failures located"])


# ---------------------------------------------------------------- the agent's programs, in a process of their own
def main():
    out, sys.stdout = sys.stdout, sys.stderr
    threading.Thread(target=T._watch, daemon=True).start()
    job = json.loads(sys.stdin.readline())
    runs = json.loads(Path(job["runs"]).read_text(encoding="utf-8"))
    ns: dict = {}
    if job["what"] == "study":
        import io
        sys.stdout = buf = io.StringIO()
        ns["runs"], err = runs, ""
        try:
            T._limited(CODE_S, exec, compile(job["code"], "study", "exec"), ns)
        except Exception as e:
            err = f"\n{type(e).__name__}: {e}"
        t = buf.getvalue()
        r = {"text": (t[:12000] + ("\n[cut]" if len(t) > 12000 else "") + err)[:12500]}
    else:
        try:
            exec(compile(job["code"], "map", "exec"), ns)
            names, parts = [str(x)[:120] for x in ns["NAMES"]], list(ns["PARTS"])
            if not 1 <= len(names) <= MAX_CP or len(parts) != len(names) or set(parts) - set(PARTS):
                raise ValueError(f"NAMES and PARTS must have the same length, 1 to {MAX_CP}, and PARTS only {PARTS}")
            hide = lambda r: {k: json.loads(json.dumps(v)) for k, v in r.items() if k not in ("ok", "submitted")}
            show = lambda r: json.loads(json.dumps(r))
            by: dict = {}
            for i, r in enumerate(runs):
                by.setdefault(r["task"], []).append(i)

            def all_runs():
                got = []
                for i, r in enumerate(runs):
                    c = [bool(x) for x in ns["checkpoints"](hide(r), [show(runs[j]) for j in by[r["task"]] if j != i])]
                    if len(c) != len(names):
                        raise ValueError("checkpoints returned a list of another length than NAMES")
                    got.append(c)
                return got
            r = {"names": names, "parts": parts, "cp": T._limited(CODE_S, all_runs)}
        except Exception as e:
            r = {"refused": f"{type(e).__name__}: {e}"[:400]}
    out.write(T.END + json.dumps(r) + "\n")
    out.flush()


def program(what: str, code: str, runs: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASS", k)}
    try:
        p = subprocess.run([sys.executable, "-W", "ignore", "-m", "baselines.b4_lossmap"], input=json.dumps({"what": what, "code": code, "runs": str(runs)}) + "\n",
                           text=True, capture_output=True, cwd=T.ROOT, timeout=CODE_S + 120, env=env)
        got = [json.loads(l[len(T.END):]) for l in p.stdout.splitlines() if l.startswith(T.END)]
    except subprocess.TimeoutExpired:
        got = []
    return got[0] if got else {"refused": "the program was stopped (too slow, or more than 5 GB of memory)", "text": "the program was stopped"}


def measure(code: str, runs: Path, strict=True) -> dict:
    r = program("map", code, runs)
    if "refused" in r:
        return r
    rows = [{"task": x["task"], "ok": x["ok"], "cp": c} for x, c in zip(json.loads(runs.read_text(encoding="utf-8")), r["cp"])]
    return judge(rows, r["names"], r["parts"], strict)


# ---------------------------------------------------------------- the agent
PROMPT = """An automatic pipeline improves the harness of an LLM agent: the program around a fixed model. Before anything is changed, you find out where its
runs are lost. The pipeline then puts its effort where your map says most is lost.

## The agent
Its tools:
{tools}

## The runs
{n_runs} stored runs of {n_tasks} training tasks, several per task; {solved:.0%} were solved. In your programs `runs` is a list of
{{"task": number, "instruction": text, "reference": {reference}, "steps": [{{"tool": name, "args": dict, "text": what the tool returned, "said": what the
model wrote with the call}}], "submitted": {{"tool": name, "args": dict}} or None, "ok": solved or not}}.

## What you write
```python
NAMES = ["...", ...]   # one short name per checkpoint, in the order in which a run meets them, at most {max_cp}
PARTS = ["tool", ...]  # for each checkpoint the part of the harness that acts between the checkpoint before it and this one:
                       # "tool": what the tools do and return for a given call; "loop": the program that calls the model: what the model sees,
                       # which calls are made, when it goes on and when it stops
def checkpoints(run, others):
    return [True, ...]  # for each checkpoint whether this run reached it
```
`run` is one run without "ok" and "submitted"; `others` is the list of the other runs of the same task, complete. A failed run counts as lost at the first
checkpoint it misses. A failed run that passes every checkpoint counts as lost in the last step, from what it had to what it submitted.

## How the map is measured
A checkpoint is valid if at least {solved_pass:.0%} of the solved runs pass it and if, within the same task, runs that pass it are solved more often than runs that
do not (the lower bound over tasks must be above 0; at least 3 tasks need both kinds of runs). A checkpoint that is not valid locates nothing. Score:
the share of failed runs located by valid checkpoints. The map is then measured once more on tasks you never see, so a checkpoint must hold for any
task of this kind: no task content in the code. A true map is worth more than a high score: a run that had everything it needed and still failed belongs to the last step.

## Your tools
- `study(code)`: runs a Python program on `runs`; what it prints comes back (at most 12000 characters). {studies} programs.
- `measure_map(name, code)`: measures a map. {maps} maps; one that raises does not count.
Allowed imports: {imports}. No file, network or process access. String constants up to {max_literal} characters.
Look at runs themselves, solved and failed ones of the same task, before you write a map. When all maps are measured, answer in plain text which part loses most and why."""


def tools():
    from baselines.b4_bigmove import _tool
    s = {"type": "string"}
    return [_tool("study", "Run a program on the stored runs.", {"code": s}, ["code"]), _tool("measure_map", "Measure a map.", {"name": s, "code": s}, ["name", "code"])]


def session(client, bench: str, ctx: dict, runs: Path, check_it, log: Path) -> list[dict]:
    """[{"name", "code", "stats"}], every measured map. Resumable from `log`."""
    from baselines import b4_bigmove as G
    msgs, done, used = [{"role": "user", "content": PROMPT.format(**ctx, studies=STUDIES, maps=MAPS, max_cp=MAX_CP, solved_pass=SOLVED_PASS,
                                                                  max_literal=G.MAX_LITERAL)}], [], 0
    if log.exists():
        old = json.loads(log.read_text(encoding="utf-8"))
        msgs, done, used = old["msgs"], old["done"], old["used"]
        if old["over"]:
            return done

    def save(over=False):
        tmp = log.with_suffix(".tmp")
        tmp.write_text(json.dumps({"msgs": msgs, "done": done, "used": used, "over": over}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.rename(log)
    idle = 0
    for _ in range(3 * (STUDIES + MAPS)):
        last = msgs[-1]
        if last["role"] == "assistant" and last.get("tool_calls"):
            calls = last["tool_calls"]
        else:
            r = client.chat(msgs, tools=tools(), tag=f"b4:{bench}:lossmap", max_tokens=16000)
            calls = r.tool_calls or []
            if not calls:
                msgs.append({"role": "assistant", "content": r.content or "(no text)"})
                idle += 1
                if len(done) >= MAPS or idle > 3:
                    break
                msgs.append({"role": "user", "content": f"{MAPS - len(done)} maps are left. Continue."})
                continue
            msgs.append({"role": "assistant", "content": r.content or "", "tool_calls": calls})
            save()
        res = []
        for tc in calls:
            try:
                a = json.loads(tc["function"].get("arguments") or "{}")
                code = re.sub(r"^```(?:python)?\n|\n```\s*$", "", str(a["code"]))
                if tc["function"]["name"] == "study":
                    if used >= STUDIES:
                        t = "no programs left"
                    else:
                        why = check_it(code, False)
                        used += not why
                        t = f"not run: {why}" if why else program("study", code, runs)["text"] + f"\n({STUDIES - used} programs left)"
                elif tc["function"]["name"] == "measure_map":
                    why = "no maps left" if len(done) >= MAPS else check_it(code, True)
                    s = {"refused": why} if why else measure(code, runs)
                    if "refused" in s:
                        t = f"not measured (this does not count): {s['refused']}"
                    else:
                        done.append({"i": len(done) + 1, "name": str(a.get("name", "")), "code": code, "stats": s})
                        t = f"map {len(done)}\n{text(s)}\n({MAPS - len(done)} maps left)"
                else:
                    t = "unknown tool"
            except (KeyError, ValueError, TypeError) as e:
                t = f"error: {type(e).__name__}: {str(e)[:300]}"
            res.append({"role": "tool", "tool_call_id": tc["id"], "content": t})
        msgs += res
        save()
    save(True)
    return done


if __name__ == "__main__":
    main()
