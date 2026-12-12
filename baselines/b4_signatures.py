"""B4 v15, residual signature boosting: find where the current harness still fails before asking an LLM to change it.

Each boosting round reads the training runs of the CURRENT harness (its residual failures, the way boosting fits the
residuals of the model so far) and mines FAILURE SIGNATURES. A failure signature is a condition that a harness
component can check on the running trajectory, and that holds in failed runs far more often than in successful ones.
No LLM takes part in this step. Three families of conditions are searched, all read from the trajectory:
  - step state: a step-level feature (b4_comp.STEP_FEATURES) against a threshold, either anywhere in the run or at
    the commit (the call that ends the run: the finish tool, or the ending call learned from the runs);
  - self-report: a number that the agent states next to a label in its commit ("<label>: <number>"), below or
    above a threshold; only labels stated in at least half of the commits are searched;
  - wording: words of the agent's own commit (the ending call's arguments), learned as a lexicon. Only n-grams
    spread over many tasks and absent from the run's own instruction are used, so the lexicon holds no task
    content; n-grams of function words only are skipped.
A signature is kept when it passes the v13 signal test on all runs: enough flagged runs of enough tasks, nearly
all of them failed, far more than the rest, and not nearly every run (a condition that holds everywhere separates
nothing). It must also REPLICATE on each of two disjoint halves of the training
tasks (split-half replication: a pattern that is only chance in one half does not show in the other). And it must
be actionable: in most flagged failed runs it first holds while steps are left. When two signatures flag mostly the
same failed runs, the stronger is kept. The kept signatures are ranked by the failed runs they localise times their
lift.
An LLM is then given one signature at a time and asked only for the response: what a component should do when it
holds. It receives the condition as code, its statistics and paired excerpts. The pipeline builds, gates and
evaluates the result like any other candidate (b4_comp, stage B4_SIGBOOST).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter, defaultdict

MIN_FLAGGED, MIN_TASKS, MIN_FAIL, MIN_LIFT = 5, 3, 0.7, 0.2   # the v13 signal test, on all runs
MAX_SHARE = 0.85      # a condition that holds in nearly every run says nothing about which runs fail
HALF_FLAGGED, HALF_FAIL, HALF_LIFT = 2, 0.6, 0.1              # ... and on each half of the tasks
MIN_LEFT = int(os.environ.get("B4_SIG_MIN_LEFT", "3"))  # steps left where a signature first holds: actionable
ACTIONABLE = 0.5      # share of the flagged failed runs that must be actionable
MAX_OVERLAP = 0.6     # Jaccard of the flagged failed runs above which two signatures are the same failure
PROXY_RHO = float(os.environ.get("B4_SIG_PROXY_RHO", "0.9"))  # |rank corr.| with the step number: a length proxy
# I-21 ACTION POINT (default on): a signature tested on the call that ends the run is described as acting only at that
# call (design prompt, portfolio, dead-build feedback), and the critic reads a guarded trigger as measured instead of
# judging it. B4_ACTION_POINT=0 gives the behaviour before I-21, to replicate runs made on that code.
ACTION_POINT = os.environ.get("B4_ACTION_POINT", "1") == "1"
LEX_SPREAD = 0.15     # least share of the training tasks whose commits use a lexicon n-gram
LEX_MAX = 12          # n-grams in a lexicon
LENGTH_FEATURES = ("step", "step_frac", "steps_left", "history_chars")  # the run's length: only read at the commit
SKIP = ("is_last", "is_finish")
QUANTS_HI, QUANTS_LO = (0.5, 0.75, 0.9), (0.1, 0.25, 0.5)
WORD = re.compile(r"[a-z][a-z']+")
LABELLED = re.compile(r"\b([a-z][a-z_]{2,20})\s*[:=]\s*(\d{1,3}(?:\.\d+)?)(?![\d.])\s*%?")


def _half(task_id) -> int:
    return int(hashlib.sha1(str(task_id).encode()).hexdigest()[:8], 16) % 2


def args_text(args) -> str:
    """A call's arguments as plain text: string values as they are (a JSON dump would turn line breaks into "\\n"
    and hide the word boundary after them), other values as JSON."""
    if isinstance(args, str):
        return args
    if isinstance(args, dict):
        return "\n".join(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
                         for v in args.values())
    return json.dumps(args, ensure_ascii=False, default=str)


def run_info(rec: dict, events: list[dict], rows: list[dict], is_commit) -> dict:
    """What the miner reads of one saved run: its outcome, step rows, and (when it ends with a commit) the commit's
    words and the agent's last two messages. `is_commit(step_event)` says whether a call ends the run."""
    steps = [e for e in events if e.get("type") == "step"]
    task = next((e for e in events if e.get("type") == "task"), {})
    commit = bool(steps) and bool(rows) and len(rows) == len(steps) and bool(is_commit(steps[-1]))
    said = [str(e.get("content") or "") for e in events if e.get("type") == "llm" and "check" not in e]
    return {"path": rec["trajectory_path"], "task": rec["task_id"], "ok": bool(rec.get("success")), "rows": rows,
            "commit": commit, "commit_text": args_text(steps[-1].get("args")) if commit else "",
            "said": "\n".join(said[-2:]) if commit else "",
            "instr": set(WORD.findall(str(task.get("instruction") or "").lower()))}


def stats(flags: list[bool], infos: list[dict]) -> dict:
    """The signal test for a condition that holds in the runs `flags` marks (of `infos`), overall and per half."""
    def part(idx):
        fl = [infos[i]["ok"] for i in idx if flags[i]]
        pl = [infos[i]["ok"] for i in idx if not flags[i]]
        ff = sum(not o for o in fl) / len(fl) if fl else 0.0
        fp = sum(not o for o in pl) / len(pl) if pl else 0.0
        return len(fl), ff, fp
    idx = range(len(infos))
    n, ff, fp = part(idx)
    tasks = {infos[i]["task"] for i in idx if flags[i]}
    halves = [part([i for i in idx if _half(infos[i]["task"]) == h]) for h in (0, 1)]
    ok = (n >= MIN_FLAGGED and len(tasks) >= MIN_TASKS and ff >= MIN_FAIL and ff - fp >= MIN_LIFT
          and n <= MAX_SHARE * len(infos) and len(infos) - n >= MIN_FLAGGED
          and all(hn >= HALF_FLAGGED and hf >= HALF_FAIL and hf - hp >= HALF_LIFT for hn, hf, hp in halves))
    return {"flagged": n, "tasks": len(tasks), "fail_flagged": round(ff, 3), "fail_plain": round(fp, 3),
            "halves": [{"flagged": a, "fail_flagged": round(b, 3), "fail_plain": round(c, 3)} for a, b, c in halves],
            "admitted": ok, "failed_flagged": sum(1 for i in idx if flags[i] and not infos[i]["ok"])}


def _actionable(pairs) -> float:
    """pairs: (run, step row where the condition first holds or None). Share of the flagged failed runs where that
    step still has MIN_LEFT steps left."""
    act = [r["steps_left"] >= MIN_LEFT for x, r in pairs if r is not None and not x["ok"]]
    return round(sum(act) / len(act), 3) if act else 0.0


def _thresholds(vals: list[float]) -> list[tuple[str, float]]:
    vs = sorted(vals)
    if not vs:
        return []
    if set(vs) <= {0, 1}:
        return [("==", 1), ("==", 0)]
    q = lambda p: vs[min(len(vs) - 1, int(p * len(vs)))]  # noqa: E731
    return sorted({(">=", q(p)) for p in QUANTS_HI} | {("<=", q(p)) for p in QUANTS_LO})


def _holds(v, op: str, t) -> bool:
    return v >= t if op == ">=" else v <= t if op == "<=" else v == t


def _num(t):
    return int(t) if float(t).is_integer() else round(float(t), 3)


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float:
    if len(a) < 3:
        return 0.0
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    va, vb = sum((x - ma) ** 2 for x in ra), sum((y - mb) ** 2 for y in rb)
    if va <= 0 or vb <= 0:
        return 0.0
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (va * vb) ** 0.5


def length_signs(infos: list[dict], features: dict) -> dict[str, int]:
    """+1 or -1 for every feature that tracks how far the run has gone: the length features, and any feature whose
    rank correlation with the step number over every executed call is at least PROXY_RHO in size (a count that
    rarely resets, say). The sign is the direction of a long run."""
    rows = [r for x in infos for r in x["rows"]]
    steps = [r.get("step", 0) for r in rows]
    out = {}
    for f in features:
        if f in SKIP:
            continue
        vals = [r[f] for r in rows if f in r]
        if len(vals) != len(rows):
            continue
        if f not in LENGTH_FEATURES and set(vals) <= {0, 1}:
            continue
        rho = spearman(vals, steps)
        if f in LENGTH_FEATURES or abs(rho) >= PROXY_RHO:
            out[f] = 1 if rho >= 0 else -1
    return out


def step_state(infos: list[dict], features: dict, finish: bool) -> list[dict]:
    """Step-level features against thresholds (quantiles of their values), anywhere in the run or at the commit."""
    out = []
    commits = [x for x in infos if x["commit"]]
    lengthy = length_signs(infos, features)
    for feat in features:
        if feat in SKIP:
            continue
        for anchor in ("any", "commit"):
            if anchor == "any" and feat in lengthy:  # "the run has gone on for a while" holds in every long run
                continue
            sub = infos if anchor == "any" else commits
            vals = [r[feat] for x in sub for r in (x["rows"] if anchor == "any" else x["rows"][-1:])]
            for op, t in _thresholds(vals):
                if feat in lengthy and (op == ">=") == (lengthy[feat] > 0):
                    continue  # a run that ended late cannot be given more steps; one that ended early can go on
                first = [next((r for r in (x["rows"] if anchor == "any" else x["rows"][-1:]) if _holds(r[feat], op, t)),
                              None) for x in sub]
                flags = [r is not None for r in first]
                st = stats(flags, sub)
                if not st["admitted"]:
                    continue
                st["actionable"] = _actionable(zip(sub, first))
                if st["actionable"] < ACTIONABLE:
                    continue
                cond = f"{feat} {op} {_num(t)}"
                expr = cond if anchor == "any" else (f"is_finish == 1 and {cond}" if finish else f"is_last == 1 and {cond}")
                where = "at some executed call of the run" if anchor == "any" else "at the call that ends the run"
                out.append({"family": "step state", "when": expr, "code": "",
                            "text": f"{where}, `{cond}` ({feat}: {features[feat]})", "stats": st,
                            "runs": sorted(x["path"] for x, f in zip(sub, flags) if f)})
    return out


def _reported(x: dict) -> dict:
    d: dict = {}
    for lab, v in LABELLED.findall(x["commit_text"].lower()):
        d.setdefault(lab, float(v))  # the first statement of each label
    return d


def self_report(infos: list[dict]) -> list[dict]:
    """A number stated next to a label in the commit, below or above a threshold. For each label and direction,
    the widest admitted threshold."""
    commits = [x for x in infos if x["commit"]]
    per = [_reported(x) for x in commits]
    labs = Counter(lab for d in per for lab in d)
    out = []
    for lab, n in sorted(labs.items()):
        vals = [d[lab] for d in per if lab in d]
        if n < 0.5 * len(commits) or sum(v <= 100 for v in vals) < 0.9 * len(vals):
            continue
        for op in ("<", ">="):
            ths = range(90, 0, -10) if op == "<" else range(10, 100, 10)
            for th in ths:
                flags = [lab in d and (d[lab] < th if op == "<" else d[lab] >= th) for d in per]
                st = stats(flags, commits)
                if not st["admitted"]:
                    continue
                st["actionable"] = _actionable((x, x["rows"][-1] if f else None) for x, f in zip(commits, flags))
                if st["actionable"] < ACTIONABLE:
                    continue
                code = ("import re\n"
                        f"_LABEL = re.compile(r\"\\b{lab}\\s*[:=]\\s*(\\d{{1,3}}(?:\\.\\d+)?)(?![\\d.])\", re.I)\n\n\n"
                        "def signature_holds(commit_text: str) -> bool:\n"
                        f"    \"\"\"The ending call's arguments (string values joined by newlines) state `{lab}` "
                        f"{op} {th}.\"\"\"\n"
                        "    m = _LABEL.search(commit_text or \"\")\n"
                        f"    return bool(m) and float(m.group(1)) {op} {th}\n")
                out.append({"family": "self-report", "when": "", "code": code,
                            "text": f"the call that ends the run states `{lab}: <number>` with the number {op} {th}",
                            "stats": st, "runs": sorted(x["path"] for x, f in zip(commits, flags) if f)})
                break
    return out


# function words carry no signal of their own; negations and modals are kept (they carry giving up)
FUNCTION_WORDS = frozenset("""a an the this that these those it its is are was were be been being am and or but if
then than so as of in on at to for from by with into onto about over under up down out off now here there also just
very rather which who whom what when where while how i you he she we they me my your our their them us his her do
does did has have had will would shall should may might must""".split())


def _grams(x: dict) -> set[str]:
    """n-grams (1, 2 words) of the commit's own words: the ending call's arguments. Not the reasoning before it:
    failed runs reason at greater length, so any common word of the reasoning would seem to mark failure."""
    toks = [t.strip("'") for t in WORD.findall(x["commit_text"].lower())]
    g = set(toks) | {a + " " + b for a, b in zip(toks, toks[1:])}
    keep = set()
    for w in g:
        content = [t for t in w.split() if t not in FUNCTION_WORDS]
        if content and not any(t in x["instr"] for t in content):  # a word of the task's own text is content
            keep.add(w)
    return keep


def wording(infos: list[dict]) -> list[dict]:
    """A lexicon of the agent's own words in the commit: n-grams admitted one by one, then joined greedily while
    the union still passes the test (most failing first)."""
    commits = [x for x in infos if x["commit"]]
    if not commits:
        return []
    ntask = len({x["task"] for x in infos})
    grams = [_grams(x) for x in commits]
    spread = defaultdict(set)
    for x, g in zip(commits, grams):
        for w in g:
            spread[w].add(x["task"])
    scored = []
    for w, ts in spread.items():
        if len(ts) < max(MIN_TASKS, LEX_SPREAD * ntask):
            continue
        st = stats([w in g for g in grams], commits)
        if st["admitted"]:
            scored.append((-st["fail_flagged"], -st["flagged"], w))
    lex: list[str] = []
    flags = [False] * len(commits)
    for _, _, w in sorted(scored):
        ws = set(w.split())
        if any(ws <= set(v.split()) or set(v.split()) <= ws for v in lex):
            continue
        nf = [f or (w in g) for f, g in zip(flags, grams)]
        if stats(nf, commits)["admitted"]:
            lex.append(w)
            flags = nf
        if len(lex) >= LEX_MAX:
            break
    if not lex:
        return []
    st = stats(flags, commits)
    st["actionable"] = _actionable((x, x["rows"][-1] if f else None) for x, f in zip(commits, flags))
    if st["actionable"] < ACTIONABLE:
        return []
    alt = "|".join(r"\s+".join(re.escape(t) for t in w.split()) for w in sorted(lex))
    code = ("import re\n"
            f"_WORDS = re.compile(r\"\\b(?:{alt})\\b\", re.I)\n\n\n"
            "def signature_holds(commit_text: str) -> bool:\n"
            "    \"\"\"The ending call's arguments (string values joined by newlines) use one of the words.\"\"\"\n"
            "    return bool(_WORDS.search(commit_text or \"\"))\n")
    return [{"family": "wording", "when": "", "code": code, "lexicon": sorted(lex),
             "text": "the arguments of the call that ends the run use one of these words: "
                     + ", ".join(f'"{w}"' for w in sorted(lex)),
             "stats": st, "runs": sorted(x["path"] for x, f in zip(commits, flags) if f)}]


def mine(infos: list[dict], features: dict, finish: bool, k: int = 3, current: set | None = None) -> dict:
    """All admitted signatures of the three families, merged when they flag the same failures, ranked by the failed
    runs they localise times their lift. Returns {"kept": top k, "admitted": how many, "runs": ...}.
    `current`: when the runs pool several harnesses, the failed runs of the current one; a signature that flags none
    of them describes a failure the current harness no longer has, and is dropped (counted in "gone")."""
    cands = step_state(infos, features, finish) + self_report(infos) + wording(infos)
    gone = 0
    if current is not None:
        live = []
        for c in cands:
            c["stats"]["current_failed_flagged"] = len(current & set(c["runs"]))
            if c["stats"]["current_failed_flagged"]:
                live.append(c)
        gone, cands = len(cands) - len(live), live
    ok = {x["path"]: x["ok"] for x in infos}
    for c in cands:
        st = c["stats"]
        c["score"] = round(st["failed_flagged"] * (st["fail_flagged"] - st["fail_plain"]), 3)
        c["failed"] = {p for p in c["runs"] if not ok.get(p, True)}
    cands.sort(key=lambda c: (-c["score"], c["family"], c["text"]))
    kept: list[dict] = []
    for c in cands:
        if any(len(c["failed"] & d["failed"]) / max(1, len(c["failed"] | d["failed"])) >= MAX_OVERLAP for d in kept):
            continue
        kept.append(c)
    for c in cands:
        c.pop("failed", None)
    res = {"runs": len(infos), "failed": sum(not x["ok"] for x in infos), "commits": sum(x["commit"] for x in infos),
           "admitted": len(cands), "kept": kept[:k], "families": dict(Counter(c["family"] for c in cands))}
    if current is not None:
        res["current_failed"], res["gone"] = len(current), gone
    return res


def public(sig: dict) -> dict:
    """A signature as logged: without the list of runs."""
    return {k: v for k, v in sig.items() if k not in ("runs",)}


DESIGN = """You improve the harness of an LLM agent (the code around the model: its loop, tools, context, checks). The
agent model is fixed. The pipeline has measured, on training runs ({source}), a FAILURE SIGNATURE: a
condition a harness component can check while the agent runs, which holds in failed runs far more often than in
successful ones. It was found by statistics alone and verified on two disjoint halves of the training tasks.

## The signature
{text}
Measured on {n_runs} training runs ({n_failed} failed): it holds in {flagged} runs of {tasks}
tasks; {fail_flagged:.0%} of those failed, against {fail_plain:.0%} of the other runs. In {actionable:.0%} of the
flagged failed runs {first} while at least {min_left} steps are left.{current}
{how}{where}
## Runs where it holds (training runs; the end of each run as it happened)
{excerpts}

## The current harness
{tree}
Tools the model is offered: {tools}

## Kinds of edit
{edit_types}

## Your task
Design ONE edit of ONE slot ({slots}) that changes what happens when the signature holds, so that more of these
runs end in success. The edit acts only where the signature holds (or as a direct consequence of it holding), it is
general (no task text, entities or answers), and it adds no standing advice to the prompt. Think about WHY runs in
this situation fail and what the agent would need at that moment: more evidence, a check, another approach, a fresh
start, a different tool or view of the results.
Answer with one JSON object:
{{"name": "<short_snake_case>", "slot": "<one of {slots}>", "edit_type": "<one kind of edit above>",
  "hypothesis": "<why runs fail when the signature holds, and why the edit makes them succeed>",
  "mechanism": "<exactly what the component does: when it acts (the signature), what it changes, what the model sees>"}}"""


# I-21: a signature tested on the call that ends the run can be acted on only at that call. Without this, designs
# "from the first matching call onward" that let the call end the run changed nothing (BCP b4B2/b4B4 and AppWorld
# b4v8g: 2 of 3 portfolio designs for such a signature were dead code). A fact of the trigger, not advice.
ENDING_WHERE = """Where an edit can act on it: the condition is tested on the arguments of the call that ends the run, so
it holds only once the agent makes that call; before that call there is nothing to test. An edit for it can change a
run only at that call: it lets the call end the run (as now), or it does not execute the call and gives the agent a
reply as the call's result, so that the run goes on; whatever else it changes (requests, tools, context) reaches
only runs it kept going that way. An edit that waits for the condition and then lets that call end the run changes
nothing.
"""


def design_prompt(sig: dict, n_runs: int, n_failed: int, excerpts: str, tree: str, tools, edit_types: str,
                  slots, when_defs: str = "", source: str = "all of the CURRENT harness") -> str:
    st = sig["stats"]
    cur = (f" It holds in {st['current_failed_flagged']} failed runs of the current harness."
           if "current_failed_flagged" in st else "")
    how = ("How to check it, as the pipeline measured it (the component must test the same thing on what it "
           "receives; copy this code or reimplement it exactly):\n```python\n" + sig["code"] + "```\n"
           if sig.get("code") else
           f"As the pipeline measured it, at each executed call: `{sig['when']}`, where\n{when_defs}\n")
    ending = ACTION_POINT and bool(sig.get("code"))  # with code: tested on the call that ends the run
    return DESIGN.format(text=sig["text"], n_runs=n_runs, n_failed=n_failed, flagged=st["flagged"], tasks=st["tasks"],
                         fail_flagged=st["fail_flagged"], fail_plain=st["fail_plain"],
                         first="the call that ends the run comes" if ending else "it first holds",
                         where=ENDING_WHERE if ending else "",
                         actionable=st.get("actionable", 0.0), min_left=MIN_LEFT, how=how, excerpts=excerpts,
                         tree=tree, tools=", ".join(sorted(t for t in tools if t)), edit_types=edit_types,
                         slots=", ".join(slots), source=source, current=cur)


def sig_block(sig: dict, when_defs: str = "", guarded: bool = False) -> str:
    """The signature as the implementer sees it: the component must act where it holds. `guarded` (I-18 GUARD, I-21):
    the pipeline tests the signature and calls the reaction only where it holds, so the reaction must not test it."""
    if sig.get("code") and guarded:
        return ("failure signature the edit responds to (measured on training runs): " + sig["text"] + ". The "
                "pipeline tests it on the call that would end the run and calls `on_ending` only where it holds: your "
                "code does not test it again.\n")
    if sig.get("code"):
        return ("failure signature the edit responds to (measured on training runs): "
                + sig["text"] + ". The component must act where it holds, tested on what the component receives "
                "(the arguments of the call that ends the run). Reference code of the condition, as the "
                "pipeline measured it (copy it into your file):\n```python\n" + sig["code"] + "```\n")
    return ("failure signature the edit responds to (measured on training runs): "
            + sig["text"] + ".\n")
