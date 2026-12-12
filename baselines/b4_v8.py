"""B4 v8 additions to the v7 pipeline (baselines/b4_comp.py), each behind a flag:

- Graded outcome (B4_DENSE, default 1). A run is scored by the share of the grader's checks it passed (1.0 when it
  succeeds; the counts only, never which check or why). A branch wins when it passes more checks than the saved run
  it forks, loses when it passes fewer. On tasks the harness never solves, a binary outcome almost never moves (one
  win in 137 such branches on Terminal-Bench 2), while about half of those runs already pass some checks: the graded
  outcome sees progress there. Benchmarks without check counts fall back to success (score 0 or 1).
- Fidelity critic (B4_CRITIC, default 1). A second model, which did not write the code, reads the hypothesis, the
  code and what the code actually did in the dry replay of the saved runs (where it first acted, what the model was
  sent there, on how many of the runs where its precondition holds), and lists defects: acting on fewer or other
  situations than the precondition, repeating an action meant to happen once, refusing or cutting something a
  correct run needs. Defects go back to the writer before any agent run is paid for. It catches what made v7 waste
  its probes: an action re-fired at every step after a count crossed its threshold, a check narrower than its idea.
- Target order (B4_TARGET, default 1). The probe forks first the failed runs that already pass some checks (where
  the graded outcome can move), then the runs of tasks solved on some rolls, then the rest; runs of tasks solved on
  every roll come last (the sentinel still places some of them in the screen).
"""
from __future__ import annotations

import json
import os
from collections import Counter
from functools import lru_cache

from baselines import b4_branch as V

DENSE = os.environ.get("B4_DENSE", "1") == "1"
CRITIC = os.environ.get("B4_CRITIC", "1") == "1"
CRITIC_TRIES = int(os.environ.get("B4_CRITIC_TRIES", "2"))  # rewrites a critic may ask for, per candidate build
TARGET = os.environ.get("B4_TARGET", "1") == "1"
EPS = 1e-9


def _score_info(info: dict | None, success) -> float | None:
    if success:
        return 1.0
    info = info or {}
    t = info.get("tests") or {}
    if isinstance(t, dict) and t:
        n = sum(int(t.get(k, 0) or 0) for k in ("passed", "failed", "error", "errors"))
        return int(t.get("passed", 0) or 0) / n if n else None
    # graders that report pass/fail counts at the top level (unit-test style: passes, failures, num_tests)
    p, f = info.get("passes"), info.get("failures")
    if isinstance(p, list):
        p = len(p)
    if isinstance(f, list):
        f = len(f)
    if isinstance(p, (int, float)) and isinstance(f, (int, float)) and p + f > 0:
        return float(p) / (p + f)
    return None


@lru_cache(maxsize=200_000)
def score_path(path: str) -> float:
    """Graded score of a saved run: 1.0 if it succeeded, else the share of the grader's checks it passed (0.0 when
    the grader reports no counts)."""
    try:
        d = json.loads(open(path, encoding="utf-8").read())
    except Exception:
        return 0.0
    info = d.get("eval_info")
    if isinstance(info, str):
        try:
            info = json.loads(info.replace("'", '"').replace("True", "true").replace("False", "false").replace("None", "null"))
        except Exception:
            info = {}
    s = _score_info(info if isinstance(info, dict) else {}, str(d.get("success")) == "True" or d.get("success") is True)
    return 0.0 if s is None else s


def score_rec(x: dict) -> float:
    s = _score_info(((x.get("extra") or {}).get("eval_info")), x.get("success"))
    if s is None and x.get("trajectory_path"):
        return score_path(x["trajectory_path"]) if not x.get("success") else 1.0
    return 0.0 if s is None else s


def tally(recs: list[dict]) -> dict:
    """Paired graded outcome of branches against the saved runs they fork, with the same keys as `V.tally` (so every
    decision built on W, L, p reads it unchanged) and the binary tally under "bin"."""
    b = V.distinct(recs)
    d = [(score_rec(x) - score_path(x["fork_of"]), x) for x in b]
    w = sum(1 for v, _ in d if v > EPS)
    lo = sum(1 for v, _ in d if v < -EPS)
    wt = sum(1 for v, x in d if v > EPS and x.get("terminal"))
    lt = sum(1 for v, x in d if v < -EPS and x.get("terminal"))
    binary = V.tally(recs)
    return {**binary, "W": w, "L": lo, "p": round(V.sign_p(w, lo), 4), "Wt": wt, "Lt": lt, "graded": True,
            "mean_delta": round(sum(v for v, _ in d) / len(d), 4) if d else 0.0,
            "bin": {k: binary[k] for k in ("W", "L", "n", "p", "Wt", "Lt")}}


def order_key(st: dict, x: dict) -> tuple:
    """Probe order: failed runs that pass some checks, then tasks solved on some rolls, then failed runs passing no
    check, then tasks solved on every roll. Within a group, runs closer to success first."""
    s, n = st.get(x["task_id"], (0, 1))
    sc = 1.0 if x.get("success") else score_path(x["trajectory_path"])
    if not x.get("success") and sc > 0:
        g = 0
    elif n >= 2 and 0 < s < n:
        g = 1
    elif not x.get("success"):
        g = 2
    else:
        g = 3
    return (g, -sc)


def graded_view(recs: list[dict], budget_of) -> str:
    """For the proposer: how far the failed saved runs got (share of checks passed) and how much of the step budget
    they used. Counts only."""
    fail = [x for x in recs if not x.get("success")]
    if not fail:
        return ""
    sc = [score_path(x["trajectory_path"]) for x in fail]
    frac = [min(1.0, (x.get("steps") or 0) / max(1, budget_of(x))) for x in fail]
    near = sum(1 for v in sc if v >= 0.5)
    some = sum(1 for v in sc if 0 < v < 0.5)
    early = sum(1 for f in frac if f < 0.3)
    early_near = sum(1 for v, f in zip(sc, frac) if v > 0 and f < 0.3)
    return (f"Graded outcome of the {len(fail)} failed runs (share of the grader's hidden checks passed; which checks "
            f"is not known): {near} passed at least half, {some} passed some but less than half, "
            f"{len(fail) - near - some} passed none. {early} of them stopped before using 30% of their step budget, "
            f"{early_near} of those while already passing some checks: they ended with most of their budget unused "
            "and part of the work wrong or missing.")


CRITIC_PROMPT = """You review code written by someone else: one edit of a harness component (the scaffolding around an
AI agent; the agent model is fixed). Before it is tested on real runs, check that the code does what the edit says,
where it says, as often as it says. You see what the code did when the saved runs of the current harness were
replayed under it (each replay stops at the first point where the edit changed something).

## The edit ({slot})
hypothesis: {hypothesis}
mechanism: {mechanism}
precondition (`when`, measured per executed call): {when}
{when_defs}
The precondition holds in {when_runs} of {n_runs} saved runs; the code changed {touched} of {n_dry} replayed runs.

## What the code did where it first acted (up to {k} runs)
{firings}

## Code
```python
{code}
```

## Check (fill every field from the code itself, not from the description)
- condition_in_code: the exact condition under which the code acts, as the code tests it.
- vs_precondition: compared with the precondition above, that condition is "same", "narrower" (acts in fewer
  situations, e.g. only when the LATEST result is an error while the precondition says an error happened at some
  point), "broader" or "different". The numbers above help: a code that changed far fewer runs than the
  precondition holds in is narrower.
- after_first_action: once the code has acted, does it act again at every later step while its condition still
  holds ("every_step"), a bounded number of times ("bounded"), or once ("once")? A count of the run so far never
  goes down: a condition on it stays true.
- meant_to_repeat: does the mechanism text ask for the action at every such step (true) or once / at a moment (false)?
- shown_text_quality: is what the model is sent where the code acts informative and taken from the run ("good"), or
  generic, garbled, truncated beyond use, or flooded with irrelevant output ("poor")? Judge from the views above.
- can_block_good_run: could it keep a run that is going well from finishing or from seeing what it needs (refusing a
  final answer with no limit, wiping the task or recent results from the context, an endless loop)? true/false.
- defects: every real defect found by the fields above, as "<what the code does> -> <what it should do>".
JSON only: {{"condition_in_code": "...", "vs_precondition": "same|narrower|broader|different",
"after_first_action": "once|bounded|every_step", "meant_to_repeat": true|false, "shown_text_quality": "good|poor",
"can_block_good_run": true|false, "defects": ["..."]}}"""


def firings(dry: list[dict], cur: list[dict], k: int = 6) -> str:
    out = []
    for s, x in zip(cur, dry):
        if x.get("branched") and x.get("fork_view"):
            out.append(f"- run of {'a solved' if s.get('success') else 'a failed'} task, first change at agent call "
                       f"{x.get('fork_call')} of {x.get('n_saved')}:\n{x['fork_view']}")
        if len(out) >= k:
            break
    return "\n".join(out) or "(no view recorded)"


GUARDED = """The code is a reaction (I-18 GUARD): the pipeline calls it only where this trigger holds, and tests the
trigger itself:
{trigger}
{measured}The trigger was measured by the pipeline and is not under review: judge only what the code does where it is
called, and answer vs_precondition "same"."""


def critic(client, bench: str, cand: dict, code: str, dry: list[dict], cur: list[dict], dmap: dict, when_defs: str,
           ask) -> dict:
    w = cand.get("when_obs") or {}
    when, runs = cand.get("when") or "(none)", w.get("runs", "?")
    from baselines import b4_signatures as S
    g = cand.get("guard") if S.ACTION_POINT else None
    if g:  # I-21: a guarded reaction never tests its trigger; the critic reads it as measured, not as code to judge
        from baselines import b4_guard as GD
        when = "(the trigger below)"
        when_defs = GUARDED.format(trigger=GD.trigger_text(g, when_view=""), measured=(
            f"As measured: {cand['trigger_note']}.\n" if cand.get("trigger_note") else ""))
        trig = cand.get("trigger") or {}
        runs = sum(1 for s in cur if s.get("trajectory_path") in trig) if trig else runs
    d = ask(client, CRITIC_PROMPT.format(
        slot=cand["slot"], hypothesis=cand["hypothesis"], mechanism=cand["mechanism"], when=when,
        when_defs=when_defs, when_runs=runs, n_runs=w.get("n_runs", len(cur)), touched=dmap.get("touched"),
        n_dry=dmap.get("n"), k=6, firings=firings(dry, cur), code=code[:14000]), f"b4:{bench}:critic", max_tokens=6000)
    if not d or d.get("_error"):  # no usable review: the build is not held back by a missing answer
        return {"ok": True, "defects": [], "fields": {}, "unanswered": str(d.get("_error") or "empty")[:200]}
    defects = [str(x)[:400] for x in (d.get("defects") or []) if str(x).strip()][:5]
    # the fields decide, not the reviewer's overall mood: each failed field is a defect even if not listed
    rules = [(not g and str(d.get("vs_precondition", "same")).lower() not in ("same", ""),
              f"the code acts when `{str(d.get('condition_in_code'))[:200]}`, which is {d.get('vs_precondition')} than "
              "the precondition: make it act exactly where the precondition holds"),
             (str(d.get("after_first_action", "")).lower() == "every_step" and d.get("meant_to_repeat") is False,
              "the action repeats at every later step once its condition holds, while it is meant to happen once: "
              "act on the step where the condition starts to hold, or reset what it counts"),
             (str(d.get("shown_text_quality", "good")).lower() == "poor",
              "what the model is shown where the code acts is generic, garbled or flooded: show the information the "
              "mechanism describes, taken from the run and cut to what matters"),
             (d.get("can_block_good_run") is True,
              "it can keep a run that is going well from finishing or from seeing what it needs: bound it (a limit "
              "on refusals or restarts, keep the task and the latest results)")]
    defects += [m for bad, m in rules if bad and m not in defects]
    return {"ok": not defects, "defects": defects[:6], "fields": {k: d.get(k) for k in (
        "condition_in_code", "vs_precondition", "after_first_action", "meant_to_repeat", "shown_text_quality",
        "can_block_good_run")}}


# ---------------------------------------------------------------- rehearsal of each idea on real failed runs
SIM = os.environ.get("B4_SIM", "1") == "1"
SIM_PANEL = int(os.environ.get("B4_SIM_PANEL", "2"))   # independent rehearsals per idea, on different runs
SIM_RUNS = int(os.environ.get("B4_SIM_RUNS", "4"))     # failed runs per rehearsal (closest to success first)

SIM_PROMPT = """You rehearse an idea for a change of an AI agent's harness (its scaffolding; the agent model is fixed)
on real runs of the current harness, before anyone writes code for it. For each run below, read what the agent did
and decide what the change would have done there if it had been in place.

## The idea ({slot})
hypothesis: {hypothesis}
mechanism: {mechanism}
precondition (`when`): {when}

## Runs (end of each run; the grader's hidden checks decide success)
{runs}

For each run answer: does the mechanism act in this run (at which executed call), what would the agent then see,
and the most likely effect on the outcome: "fix" (the run would now succeed), "help" (closer to success, more checks
likely passed), "none", or "harm" (a run that was going well, or partly right, is now worse). Be concrete and
sceptical: a reminder the agent ignores changes nothing; a change that acts after the decisive mistake is too late.
JSON only: {{"runs": [{{"run": <number>, "acts_at": <call number or null>, "effect": "fix|help|none|harm",
"why": "<one sentence>"}}, ...], "where_it_matters": "<one sentence: the situation in these runs where the mechanism
must act to make a difference>"}}"""

_W = {"fix": 2, "help": 1, "none": 0, "harm": -2}


def sim_pool(recs: list[dict], seed: int) -> tuple[list[dict], list[dict]]:
    """Failed runs closest to success (graded score, then short runs with budget left), and successful runs (a
    rehearsal also shows a working run, to see harm)."""
    import random
    fail = [x for x in recs if not x.get("success")]
    rng = random.Random(seed)
    rng.shuffle(fail)
    fail.sort(key=lambda x: -score_path(x["trajectory_path"]))
    ok = [x for x in recs if x.get("success")]
    rng.shuffle(ok)
    return fail, ok


def rehearse(client, bench: str, hyps: list[dict], recs: list[dict], excerpt, seed: int, ask) -> None:
    """Each idea is rehearsed by SIM_PANEL independent reviewers, each on its own SIM_RUNS failed runs (closest to
    success first) and one successful run. Adds `sim` = {score, votes, notes} to every hypothesis: the score orders
    which ideas get code; the notes (where it matters) go to whoever writes the code."""
    fail, ok = sim_pool(recs, seed)
    for h in hyps:
        votes, notes = Counter(), []
        for j in range(SIM_PANEL):
            fs = fail[j * SIM_RUNS:(j + 1) * SIM_RUNS] or fail[:SIM_RUNS]
            pick = fs + ok[j:j + 1]
            runs = "\n\n".join(
                f"### Run {i + 1} ({'succeeded' if x.get('success') else 'failed; passed %.0f%% of the checks' % (100 * score_path(x['trajectory_path']))},"
                f" {x.get('steps')} executed calls)\n{excerpt(x['trajectory_path'])}" for i, x in enumerate(pick))
            d = ask(client, SIM_PROMPT.format(slot=h["slot"], hypothesis=h["hypothesis"], mechanism=h["mechanism"],
                                              when=h.get("when") or "(none)", runs=runs), f"b4:{bench}:sim",
                    max_tokens=6000)
            for v in d.get("runs") or []:
                e = str((v or {}).get("effect", "none")).lower().strip()
                votes[e if e in _W else "none"] += 1
            if d.get("where_it_matters"):
                notes.append(str(d["where_it_matters"])[:300])
        h["sim"] = {"score": sum(_W[k] * n for k, n in votes.items()), "votes": dict(votes), "notes": notes}



# ---------------------------------------------------------------- finalist bake-off (v9)
# The merge gate asks for significant pooled evidence on forks, which a benchmark with few tasks rarely gives: an edit
# with a real but modest effect is then never adopted. The bake-off is the last step of a run: the incumbent and the
# strongest runners-up (edits with more wins than losses on the forks that were not adopted, and the blind
# equal-steps rule when it beat the saved runs on the same forks) are each run in full on the held-out tasks, and the
# best mean outcome is kept. Only held-out outcomes decide, as in a validation-selected search.
BAKEOFF = os.environ.get("B4_BAKEOFF", "1") == "1"
BAKE_N = int(os.environ.get("B4_BAKE_N", "3"))          # runners-up run in full on the held-out tasks
BAKE_ROLLS = int(os.environ.get("B4_BAKE_ROLLS", "0"))  # full runs per held-out task (0: as many as the incumbent has)
BAKE_MIN = float(os.environ.get("B4_BAKE_MIN", "0.0"))  # mean held-out gain over the incumbent needed to switch
# a graded winner must not solve fewer held-out runs outright: the reported metric is the binary one, and a gain in
# partial credit alone can come with fewer full solves
BAKE_GUARD = os.environ.get("B4_BAKE_GUARD", "1") == "1"
# A control rule (`control_min_steps_finish`) is written by hand: it only tests whether an edit's gain comes from making
# the agent take more steps. It is a measuring device, never a finalist, so the final harness holds only what the
# pipeline found by itself (B4_BAKE_CONTROLS=1 restores the earlier behaviour, in which a control could be chosen).
BAKE_CONTROLS = os.environ.get("B4_BAKE_CONTROLS", "0") == "1"


def mean_score(recs: list[dict]) -> float:
    rs = [x for x in recs if not x.get("error")]
    if not rs:
        return 0.0
    return sum(score_rec(x) if DENSE else float(bool(x.get("success"))) for x in rs) / len(rs)


def solve_rate(recs: list[dict]) -> float:
    rs = [x for x in recs if not x.get("error")]
    return sum(bool(x.get("success")) for x in rs) / len(rs) if rs else 0.0


def runners_up(rows: list[dict], n: int = BAKE_N) -> list[dict]:
    """Edits not adopted whose fork evidence still leans positive (more wins than losses, not flagged harmful), and
    (only with BAKE_CONTROLS) equal-steps rules that beat the saved runs; strongest net evidence first."""
    out = []
    for r in rows:
        t = r.get("outcome") or {}
        bad = (r.get("sentinel") or {}).get("bad") or str(r.get("verdict", "")).startswith(("HARMFUL", "REFUTED"))
        if r.get("status") != "merged" and r.get("_root") and not bad and t.get("W", 0) > t.get("L", 0):
            out.append({"kind": "edit", "id": r["id"], "row": r, "net": t["W"] - t["L"]})
        vc = r.get("vs_control") or {}
        if BAKE_CONTROLS and vc.get("needed") and vc.get("ctrl_W", 0) > vc.get("ctrl_L", 0):
            out.append({"kind": "control", "id": f"control_n{vc['min_step']}", "min_step": vc["min_step"],
                        "net": vc["ctrl_W"] - vc["ctrl_L"]})
    seen, uniq = set(), []
    for f in sorted(out, key=lambda f: -f["net"]):
        if f["id"] not in seen:
            seen.add(f["id"])
            uniq.append(f)
    return uniq[:n]
