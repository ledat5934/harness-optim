"""B4 v7: the optimisation loop proposes edits of harness COMPONENTS (code), each tied to a behaviour hypothesis that
is tested before the outcome is.

Earlier versions (v3-v6) let the proposer add gated reminders to a fixed loop. Here step 3 of the loop is replaced:
the proposer edits a component (how tool results are presented, which tools/descriptions are offered, how calls are
parsed or repaired, how the context is built, what is checked before an answer is accepted, the control loop), as a
new variant file of one slot. Nothing is added to the system prompt.

Every candidate is a falsifiable claim in two parts:
    (a) the edit makes the agent behave differently in a stated, measurable way   (behaviour metric, direction)
    (b) behaving that way raises the success rate
and the loop tests them in order of cost:
    0. hypotheses only (text).  Free check on the saved runs: across the repeated runs of the same task, do the
       successful ones show more of the behaviour?  Only the best-supported hypotheses get code.
    1. code + gates (static gate, generalisation lint, dry replay: the edit must change at least one saved run).
    2. behaviour probe: a few branches of saved runs forked where the edited harness first differs (b4_diff).
       The metric is compared on branch vs saved run. No shift -> the IMPLEMENTATION is ineffective (one revision).
    3. outcome screen: more branches, paired with the saved outcomes. Shift without gain -> the HYPOTHESIS is
       refuted; it is not proposed again.
    4. confirmation on held-out tasks (branches of the val runs), merge, and the saved runs are advanced.
The experiment ledger keeps one row per candidate (behaviour changed? outcome changed?) and is given to the proposer
in later rounds: it accumulates which behaviours are worth causing for this agent model and which are not.

Env: B4_CGRAPH (1: causal map of the ledger, baselines/b4_graph.py, in the prompts), B4_N_HYP (5), B4_N_CAND (3), B4_N_PROBE (16), B4_N_SCREEN (64), B4_K_VAL (3), B4_K_TEST (2), plus B4_TAG,
B4_SEED, B4_RESUME, B4_ALPHA of the earlier versions.
Preconditions: B4_WHEN (1), B4_WHEN_MIN (0.05: least share of saved runs where `when` holds), B4_WHEN_DISC (0.2: gap
between failed and successful runs that orders hypotheses), B4_REACH_MIN (0.5) and B4_REACH_TRIES (2): an edit that
changes fewer than that share of the runs where its precondition holds is sent back for a rewrite.
Breadth: B4_CLOSE_AFTER (2): a behaviour target (metric, direction) that failed that many times and never merged is
closed and listed in the prompt; B4_DIVERSE (1): the candidates that get code in a round are of different kinds of
edit and include a structural one (composite tool, harness tool, helper call, phases, restart, working notes) when
proposed; each round assigns the proposer the B4_N_HYP kinds of edit the ledger has tried least, B4_N_STRUCT (3) of
them structural, one candidate per kind.
Evaluation power (v7t):
  - B4_CONTROL (1): an admitted edit that makes runs clearly longer (>= CONTROL_RATIO x the steps of the runs it
    forks) is also compared, on the same forks, with the blind rule "refuse every final answer before step N" (N =
    the edit's mean steps; baselines/controls/min_steps_finish.py wrapping the incumbent verifier). When the blind
    rule does clearly better (MARGIN), the edit is not merged: its gain is the extra steps, not the idea. The final
    harness is also compared with that rule on the test tasks when it is longer.
  - B4_CONTENT_DISC (0.4): a precondition that holds in nearly every run (e.g. "a final answer is submitted") says
    nothing by its occurrence; its rank then uses how well the state AT that step separates failed from successful
    runs (best step feature, |2 AUC - 1|).
  - B4_DECOUPLE (1): the probe lets an edit go on to the outcome screen when it wins more branches than it loses,
    whether or not the predicted behaviour moved (it may help through another mechanism); without wins and without
    the behaviour, it is revised once as before.
  - B4_RAW (1): the proposer also reads raw excerpts of saved runs, paired where a task has both outcomes (the end
    of a successful and of a failed run of the same task), not only aggregated features.
B4 v12 (B4_END_REVIEW, 1): where the saved runs end through an environment action instead of a finish tool, no
verifier rule can act on the ending (it hears of it only after the environment is done). end_signature reads that
action from the training runs (the last call's tool, and an identifier found in nearly every last call but almost
never earlier); the final harness with that call held back once ("check each requirement against the current state,
then end again"; b4_variants/agent_loop/end_review.py) is run in full on the held-out tasks against fresh runs of the
harness it wraps (that harness won a selection on those tasks, so its earlier runs there overstate it), and replaces
it only when its mean is higher and, with the guard, it fully solves no fewer runs. Benchmarks with a finish tool
are unchanged.
B4 v13 (B4_GIVEUP_GATE, 1): where a finish tool ends the runs, the agent often stops at the first obstacle and says
so in its final answer ("could not", "unable", "was not able", "not created", "placeholder"). giveup_signal measures
on the training runs how strongly those words mark failed runs; when they do (enough flagged runs, nearly all failed,
far more often than unflagged runs), the final harness gets a verifier rule (b4_variants/verifier/giveup_gate.py)
that refuses such a finish, at most twice and only while steps remain, asking for another way to the missing part.
The rule acts where a finish reaches the verifier: when the final harness's held-out runs show that its agent loop
never lets a finish through (no run ended by an accepted finish), the rule is placed with the root's agent loop and
the harness's other slots. As in v12, the result is run in full on the held-out tasks against fresh runs of the
final harness, with at least GIVEUP_MIN_RUNS runs per side (a small held-out set is run more times), and replaces it
only when its mean is higher and, with the guard, it fully solves no fewer runs.
B4 v13, ending action (B4_END_GIVEUP, 1): where no finish tool ends the runs, the same rule sits in front of the
environment's ending action (end_signature, as in v12), in the agent loop (b4_variants/agent_loop/end_giveup.py):
an ending call whose words say the task was not done is not run. Besides the give-up words, the ending call may carry
a short string literal that, in the saved training runs, appeared only in ending calls of failed runs, of at least
three tasks (fail_literals); such literals count as giving up too. Same signal test, same held-out comparison.
B4 v14 (B4_METACOG, 0: off, superseded by v15): metacognitive commit control. The v13 gate reads one hand-written signal (give-up words) and
has one answer (refuse twice). v14 learns which doubt signals hold for the benchmark and answers them with a ladder.
doubt_profile measures, on the saved training runs, three signals read from the commit itself: the give-up words,
a stated confidence below a threshold (the threshold is learned: the largest one under which nearly every commit
failed), and the literals of failed commits (fail_literals). Each is kept only when it marks failures as the v13
signal test asks. The final harness, with its v13 gate taken out, gets agent_loop/metacog in front of its commit
(finish tool or ending action): a doubted commit is (1) refused once with a request for a self-diagnosis (list the
requirements, cite the evidence of each, check the weakest directly), then (2) held back and the attempt restarted in
a fresh context with a hand-off note while budget remains (the environment keeps its state, the attempts share the
step budget), and (3) when no rung is left, the most confident commit seen is made. As in v13, the result is run in
full on the held-out tasks against fresh runs of the final harness (at least GIVEUP_MIN_RUNS per side) and replaces
it only when its mean is higher and it fully solves no fewer runs.
B4 v15 (B4_SIGBOOST, 1): residual signature boosting. v12-v14 each added one hand-designed rule found by reading
failed runs. v15 moves that reading into the pipeline, as boosting fits the residuals of the model so far. Each round
(up to B4_SIG_ROUNDS): (1) the current harness runs on the training tasks (B4_SIG_TRAIN_ROLLS times); (2) failure
signatures are mined from those runs by statistics alone (b4_signatures.py: step-state thresholds, numbers the agent
states in its commit, words of its commit; each must pass the signal test on all runs, replicate on both halves of
the training tasks, and be actionable); (3) for each of the B4_SIG_K strongest, an LLM designs only the response
(the signature is given as code; it writes what a component does when it holds), and the core loop's build gates it
(static gate, generalisation lint, dry replay); (4) every built response runs in full on the held-out tasks against
fresh runs of the current harness, and the best replaces it only when its mean is higher and, with the guard, it
fully solves no fewer runs. A round that adopts nothing ends the boosting.
B4 v15 backfitting (B4_PRUNE, 1): before the boosting, and again after it when it adopted something, every piece of
the final harness (a slot's variant, each variant it wraps, a system-prompt text) is taken out in turn and the result
run in full on the held-out tasks against fresh runs of the harness; the best removal that scores at least as well
(and fully solves no fewer runs) is applied, and the pass repeats on what is left. Pieces that won their merge by
chance, or that a later piece made redundant, are dropped (backward elimination, as in backfitting).
B4 v16 (B4_SIG_POOL, 1): lineage-pooled residuals. Once the harness fits the training tasks well, its own residual
is too small for any signature to pass the tests (AppWorld: 13 failed runs in 100), although the same failure may
still be there. The miner therefore reads the training runs of the whole lineage (H0, each harness the boosting
adopted, the current one): a failure that persists across the lineage shows up in many more runs. A signature is kept
only if it still flags failed runs of the current harness; the response is built on, replayed on and tested with the
current harness as before. The step-state family also drops thresholds that only say a run was long (b4_signatures
length_signs: the length features and any feature whose rank correlation with the step number is at least
B4_SIG_PROXY_RHO): a component can keep a run that ended early going, but cannot give a run that ended late more steps.
Hand-written control rules are measuring devices, never bake-off finalists (b4_v8.BAKE_CONTROLS, 0).
B4 v17: multi-fidelity search per signature, in place of one guess tested once. Localise (the v16 miner) ->
propose a PORTFOLIO (B4_SIG_DESIGNS designs per signature; each later design is shown the earlier ones and must work
differently: another slot, kind of edit or moment of the run) -> SCREEN each built response counterfactually on
forks of the current harness's training runs it changes (B4_SIG_SCREEN forks, failed runs the signature flags first,
a third successful runs; it passes when it turns more failures into successes than the reverse): cheap, and on
training tasks, so the held-out tasks are not spent on responses that do nothing -> RACE the survivors on the
held-out tasks by successive halving (`race`: each roll the better B4_RACE_KEEP share goes on, up to B4_RACE_ROLLS
rolls, contenders side by side) -> STACK the winners of different signatures (`stack_root`: they act on different
failures, so their gains can add; the stack is kept only if it beats the best single winner) -> PRUNE (backfitting,
its removals raced too). The low-fidelity screen decides what is worth held-out runs, the race spends the held-out
runs on the contenders still in contention, and the stack lets one round fix several failures at once.
B4 v18 (B4_MCV): Monte-Carlo decisive-step localisation, a second localisation source of the signature stage. The
mined signatures only see what a feature shows, and on tasks that fail at the commit they all sit at the commit,
too late to act on. Here the value of a state is measured instead of modelled: failed training runs of the current
harness are resampled from their own states at a few points of the run (`mc_decisive`: the same harness, saved
responses up to the agent call, the model live from it; `b4_diff` `fork_at`). The share of successful resamples
estimates the state's value; the last point from which the agent still succeeds is where the run went wrong, and a
successful resample from it is a contrast with the SAME history: one state, two futures. The design LLM reads such
pairs (`DECISIVE`; each portfolio design reads other pairs) and proposes the edit; screen, race, stack and prune
follow unchanged.
B4 v19 (B4_SCREEN_CTRL): the counterfactual screen gets a control arm. v18 showed that the current harness, resampled
from a failed run's own state, often succeeds by itself, so a fork that "fixes" a failure may only be resampling
luck. Each live fork of a response is matched by the current harness resampled at the same agent call
(`screen_controls`), and the screen judges the paired difference, per stratum (failed / successful saved runs),
weighted by how many runs each stratum holds among those the response touches (`controlled_effect`): the
estimated change in solved training runs. It passes when that estimate is positive. v19b (B4_SCREEN_STRATA): three
strata (flagged failures, other failures, successes), forks in proportion to each stratum's size, the estimate's
standard error, and a pass rule delta + B4_SCREEN_Z * SE > 0.
v19c (B4_FP_GATE): before the race, each screened design is replayed dry on the current harness's saved held-out
runs; one that changes none of them (with enough of them replayed faithfully) has no held-out effect and is not raced.
v12-v14 (END_REVIEW, GIVEUP_GATE, END_GIVEUP, METACOG) put rules written by hand into the harness; they are run
off (B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0) whenever B4 is compared with the other methods.
The environment's tool names may appear in a component (they are its public interface); task ids, task text,
answers, long literals and the benchmark's name may not.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

from baselines import b4_branch as V
from baselines import b4_cluster as K
from baselines import b4_diff as D
from baselines import b4_fec as F
from baselines import b4_graph as GR
from baselines import b4_guard as GD
from baselines import b4_guardrt as GRT
from baselines import b4_testable as TS
from baselines import b4_outcome_proxy as OP
from baselines import b4_bake_confirm as BCF
from baselines import b4_peer as PR
from baselines import b4_lessons as LS
from baselines import b4_nullcal as NC
from baselines import b4_prior_art as PA
from baselines import b4_oracle as O
from baselines import b4_modes as G
from baselines import b4_repertoire as B
from baselines import b4_v8 as X
from baselines import b4_signatures as S
from baselines import common as C
from baselines.hg import runtime as R
from baselines.proposer_io import apply_files, extract_json, gate_hint, reply_files

N_HYP = int(os.environ.get("B4_N_HYP", "5"))        # hypotheses asked per round (text only)
N_CAND = int(os.environ.get("B4_N_CAND", "3"))      # hypotheses that get code per round
N_STRUCT = int(os.environ.get("B4_N_STRUCT", "3"))  # of the kinds assigned per round, how many are structural
N_PROBE = int(os.environ.get("B4_N_PROBE", "16"))   # branches of the behaviour probe
N_SCREEN = int(os.environ.get("B4_N_SCREEN", "64"))  # branches of the outcome screen, probe included
K_VAL = int(os.environ.get("B4_K_VAL", "3"))        # branches per touched val run
K_TEST = int(os.environ.get("B4_K_TEST", "2"))      # branches per touched test run
N_REVIEW = int(os.environ.get("B4_N_REVIEW", "3"))  # independent adoption reviews per tested candidate
IMPL_TRIES = int(os.environ.get("B4_IMPL_TRIES", "4"))  # code attempts per candidate (each: 1 call + a free dry replay)
N_TRACE = 12                                        # saved runs replayed under a line trace when an edit changes nothing
EARLY_STOP = os.environ.get("B4_EARLY_STOP", "0") == "1"  # stop after B.STALL_ROUNDS rounds without a merge
MERGE_ALPHA = float(os.environ.get("B4_MERGE_ALPHA", "0.1"))  # sign test level of the pooled evidence at a merge
MULTI_MERGE = os.environ.get("B4_MULTI_MERGE", "1") == "1"   # several edits of different slots may merge in a round
CGRAPH = os.environ.get("B4_CGRAPH", "1") == "1"    # causal map of the ledger in the prompts (0: ledger only)
WHEN = os.environ.get("B4_WHEN", "1") == "1"         # hypotheses state a step-level precondition, measured before code
WHEN_MIN_SHARE = float(os.environ.get("B4_WHEN_MIN", "0.05"))  # least share of saved runs where it must hold
WHEN_DISC = float(os.environ.get("B4_WHEN_DISC", "0.2"))  # in_failed - in_success that moves a hypothesis up (or, negated, down)
REACH_MIN = float(os.environ.get("B4_REACH_MIN", "0.5"))  # share of the runs where `when` holds that the code must change
REACH_TRIES = int(os.environ.get("B4_REACH_TRIES", "2"))  # rewrites asked for an edit that reaches fewer (0: off)
CONFINE = os.environ.get("B4_CONFINE", "0") == "1"  # I-14: a signature response acts only where its trigger holds
# I-64 SLOT-NEST: two edits of one slot cannot both stay (compose needs the incumbent to still run the variant the
# candidate was built on), so a candidate that wins on forks could only race alone, dropping the incumbent's edit.
# With the flag, only when such a collision happens (lazy, Gemini round 42): (a) at the bake-off, a finalist whose slot
# holds an adopted edit and that has a measured precondition `when` is rebuilt, by the pipeline's own guard
# implementer (I-18), as a guarded response on the incumbent, which nests around whatever loop it has, instead of
# racing alone; (b) compose places a free-code agent loop under the incumbent's guarded responses when the innermost
# loop is the one the candidate was built on.
SLOT_NEST = os.environ.get("B4_SLOT_NEST", "0") == "1"
CONFINE_PREC = float(os.environ.get("B4_CONFINE_PREC", "0.5"))  # least share of the runs it changes that are inside
CONFINE_TRIES = int(os.environ.get("B4_CONFINE_TRIES", "2"))  # rewrites asked for an edit that acts beyond it
# A-0034: a build that still acts beyond its trigger after its rewrites is dropped (default: kept, the most precise)
CONFINE_DROP = os.environ.get("B4_CONFINE_DROP", "0") == "1"
END_FAMILIES = ("self-report", "wording")  # signatures tested on the call that ends the run (b4_signatures)
FEC = os.environ.get("B4_FEC", "0") == "1"  # I-14: footprint-exact evaluation on held-out runs in place of the race
FEC_K = int(os.environ.get("B4_FEC_K", "2"))  # forks of a response per held-out run it touches
FEC_ALPHA = float(os.environ.get("B4_FEC_ALPHA", "0.1"))  # family-wise level of the selection over judged responses
FEC_COV = float(os.environ.get("B4_FEC_COV", "0.7"))  # least share of the held-out runs replayed faithfully
FEC_SHARE = float(os.environ.get("B4_FEC_SHARE", "0.3"))  # most share of them a judged response may touch
# I-14b: or, when > 0, FEC judges a design whose forks cost at most this multiple of its race (RACE_ROLLS held-out rolls)
FEC_BUDGET = float(os.environ.get("B4_FEC_BUDGET", "0"))
# I-14b: 0 = a winner FEC judged (its forks are fresh and its bound is family-wise) is not re-run in the fresh
# confirmation rolls of B4_NULLCAL_CONFIRM, which are there for the race's winner's curse
FEC_CONFIRM = os.environ.get("B4_FEC_CONFIRM", "1") == "1"
# I-14c (B-0017): the control of a judged design: "both" (saved outcome and resample, as before), "resample" (only the
# current harness resampled where the design diverges: drawn with the forks, no winner's curse), "saved"
FEC_KIND = os.environ.get("B4_FEC_KIND", "both")
# I-14c: designs that diverge at the same agent call of the same saved run share their control resamples (each still
# draws its own; the estimate uses the mean of all drawn there). Differences between such designs are unchanged.
FEC_POOL = os.environ.get("B4_FEC_POOL", "0") == "1"
OBS_MARGIN = 2                                      # tasks (agree - disagree) for saved runs to move a hypothesis
SHIFT_MARGIN, SHIFT_ALPHA = 3, 0.1                  # behaviour shift: net pairs in the stated direction, sign test
MAX_LITERAL = 400                                   # longest string constant in a component (no prompt edits)
SLOTS = ("tool_policy", "context_mgmt", "verifier", "agent_loop")  # memory (cross-episode) cannot be forked
CLOSE_AFTER = int(os.environ.get("B4_CLOSE_AFTER", "2"))  # failed attempts after which a behaviour target is closed
DIVERSE = os.environ.get("B4_DIVERSE", "1") == "1"   # a round's code goes to different kinds of edit, one structural
LEARN = os.environ.get("B4_LEARN", "0") == "1"       # branch first on tasks the harness solves on some rolls only
SENTINEL = os.environ.get("B4_SENTINEL", "0") == "1"  # regression gate on tasks the harness solves on every roll
N_SENT = int(os.environ.get("B4_N_SENT", "8"))       # such runs branched right after the probe
SENT_Q0 = float(os.environ.get("B4_SENT_Q0", "0.1"))  # loss rate on them that two runs of one harness can show
SENT_ALPHA, SENT_MIN_L = 0.05, 2                     # binomial test of their losses against SENT_Q0
CONTROL = os.environ.get("B4_CONTROL", "1") == "1"   # blind equal-steps rule compared on the same forks before a merge
TEST_CONTROL = os.environ.get("B4_TEST_CONTROL", "1") == "1"  # 0: skip the test-time blind-rule diagnostic
CONTROL_RATIO = float(os.environ.get("B4_CONTROL_RATIO", "1.2"))  # longer than this x the forked runs -> control
CONTROL_SRC = Path(__file__).resolve().parent / "controls" / "min_steps_finish.py"
# B4 v12: where episodes end through an environment action (no finish tool), the final harness with that action held
# back once for a check of the result is one more held-out comparison after the bake-off
END_REVIEW = os.environ.get("B4_END_REVIEW", "1") == "1"
END_SRC = Path(__file__).resolve().parent / "b4_variants" / "agent_loop" / "end_review.py"
GIVEUP_GATE = os.environ.get("B4_GIVEUP_GATE", "1") == "1"
GIVEUP_SRC = Path(__file__).resolve().parent / "b4_variants" / "verifier" / "giveup_gate.py"
GIVEUP_MIN_RUNS = int(os.environ.get("B4_GIVEUP_MIN_RUNS", "40"))  # held-out runs per side, at least
END_GIVEUP = os.environ.get("B4_END_GIVEUP", "1") == "1"  # v13 on an ending action, where there is no finish tool
END_GIVEUP_SRC = Path(__file__).resolve().parent / "b4_variants" / "agent_loop" / "end_giveup.py"
METACOG = os.environ.get("B4_METACOG", "0") == "1"  # v14 (harness-level, off): doubt signals -> diagnose/restart
METACOG_SRC = Path(__file__).resolve().parent / "b4_variants" / "agent_loop" / "metacog.py"
METACOG_RESTARTS = int(os.environ.get("B4_METACOG_RESTARTS", "1"))  # fresh-context restarts per task
CONF_MIN_FAIL = float(os.environ.get("B4_CONF_MIN_FAIL", "0.9"))  # failure share under a learned confidence threshold
PRUNE = os.environ.get("B4_PRUNE", "1") == "1"  # v15: leave-one-out backfitting of the final harness on fresh runs
SIGBOOST = os.environ.get("B4_SIGBOOST", "1") == "1"  # v15: residual signature boosting (b4_signatures.py)
# v16: mine the signatures on the training runs of the whole lineage (H0, every harness adopted since, the current
# one), not only on the current harness's: a failure that persists across the lineage shows up in many more runs than
# the current residual alone holds. Only signatures that still flag failed runs of the current harness are kept.
SIG_POOL = os.environ.get("B4_SIG_POOL", "1") == "1"
SIG_ROUNDS = int(os.environ.get("B4_SIG_ROUNDS", "2"))  # boosting rounds (each: residual runs, mine, design, test)
SIG_K = int(os.environ.get("B4_SIG_K", "3"))  # signatures given an edit per round
SIG_TRAIN_ROLLS = int(os.environ.get("B4_SIG_TRAIN_ROLLS", "2"))  # runs per training task of the current harness
# v17: search, not a single guess, per signature. A portfolio of differently built responses (B4_SIG_DESIGNS), a cheap
# counterfactual screen of each on forks of the current harness's training runs (B4_SIG_SCREEN forks: the failed runs
# the signature flags first, some successful ones to catch harm), a successive-halving race of the survivors on
# held-out runs (B4_RACE: each roll the better B4_RACE_KEEP share goes on, up to B4_RACE_ROLLS rolls, contenders run
# B4_PAR at a time), and the winners of different signatures stacked (B4_SIG_STACK) before backfitting prunes.
SIG_DESIGNS = int(os.environ.get("B4_SIG_DESIGNS", "3"))
SIG_SCREEN = int(os.environ.get("B4_SIG_SCREEN", "12"))
# v19: a controlled, population-weighted screen (B4_SCREEN_CTRL). A live fork continues from a state the current
# harness can continue from too, and resampling the current harness there succeeds often (v18 measured V = 0.1-0.35
# on AppWorld failures): counting fork wins against the saved outcome credits an edit with resampling luck. Each live
# fork gets a control, the current harness resampled at the same agent call, and the screen judges the paired
# difference. The forks oversample failed runs (two thirds) while most runs the edit touches may be successes, so the
# per-stratum mean differences are weighted by how many touched runs each stratum holds: the estimate is the change in
# solved training runs the edit would cause, and the screen passes when it is positive.
SCREEN_CTRL = os.environ.get("B4_SCREEN_CTRL", "1") == "1"
# v19b (with SCREEN_CTRL): three strata of the touched runs (failed runs the signature flags, other failed runs,
# successful runs), forks allocated in proportion to each stratum's size (at least 2 for a non-empty one), and each
# stratum weighted by its own size: favouring the flagged runs no longer biases the estimate, and the strata the edit
# mostly touches get the forks. The estimate comes with its standard error (finite-population corrected); it passes
# when delta + B4_SCREEN_Z * SE > 0 (Z = 0: a positive estimate; Z = 1: not clearly harmful).
SCREEN_STRATA = os.environ.get("B4_SCREEN_STRATA", "1") == "1"
SCREEN_Z = float(os.environ.get("B4_SCREEN_Z", "0"))
# v19c footprint gate: before the race, each screened design is replayed dry (no model call) on the current harness's
# saved held-out runs. A design that changes none of them, with at least FP_COVER of them replayed faithfully, has
# exactly zero effect on those runs (the coupling: the same path up to a divergence that never comes), so it cannot
# clear any positive margin and is not raced. Measured on AppWorld v18 round 1: a design touching 0 of 180 saved val
# runs was raced for 2 rolls and moved the margin by -0.042, all of it race noise.
FP_GATE = os.environ.get("B4_FP_GATE", "1") == "1"
FP_COVER = float(os.environ.get("B4_FP_COVER", "0.9"))
FP_PRUNE = os.environ.get("B4_FP_PRUNE", "1") == "1"  # the gate in the backfit too (inert pieces kept, not raced)
# Balanced control (B4_CTRL_BOTH). A saved run of the current harness is itself a draw of that harness's continuation
# from every state it passed through, so its outcome is an unbiased control for a fork at any divergence point, not
# only at a terminal one (the strata weights above remove the selection on the saved outcome). The resampled control
# is a second, independent draw of the same quantity. With B4_CTRL_BOTH=1 each fork is judged against the mean of the
# two (same model calls as v19, lower variance), and a fork whose resample is missing against the saved outcome alone
# instead of being left out.
CTRL_BOTH = os.environ.get("B4_CTRL_BOTH", "0") == "1"
RACE = os.environ.get("B4_RACE", "1") == "1"
RACE_KEEP = float(os.environ.get("B4_RACE_KEEP", "0.5"))
RACE_ROLLS = int(os.environ.get("B4_RACE_ROLLS", "3"))
RACE_MAX = int(os.environ.get("B4_RACE_MAX", "6"))  # contenders entering a race, best screened first
SIG_STACK = os.environ.get("B4_SIG_STACK", "1") == "1"
# A stack is tried in place of the best single winner it was built on. When the stack fails its own confirmation,
# the single winner is still decided by its own rule, as if no stack had been tried (B4_STACK_FALLBACK=0: the old
# behaviour, where a failed stack confirmation discarded the single winner as well).
STACK_FALLBACK = os.environ.get("B4_STACK_FALLBACK", "1") == "1"
# I-23 run inheritance (B4_INHERIT): a design adopted on its footprint-exact judgment (FEC) has no full held-out run,
# so the next round's footprint gate and FEC would have no saved run to work on. Its saved runs are inherited instead:
# a saved run of the old harness that the design's dry replay did not branch on is a run of the new harness as it is,
# and one it branched on is replaced by a fork of it under the new harness from the divergence point (a complete run:
# the prefix is the same under both). No new run is made.
INHERIT = os.environ.get("B4_INHERIT", "0") == "1"
# I-24 verification-cost feedback (B4_WHEN_COST): before any code is written, a decisive (or oracle) design's measured
# precondition is also measured on the current harness's saved held-out runs: an edit acting where it holds changes
# those runs from there on, and its footprint-exact judgment (FEC) costs FEC_K forks and one resample of each from
# that point. When that cost is above the race it would replace (FEC_BUDGET x RACE_ROLLS x held-out tasks), the
# design could only be raced, where effects of a few runs are not seen: the designer gets the measurement and may
# narrow the precondition (within B4_MCV_WHEN_TRIES). An answer that still costs too much is kept as before.
WHEN_COST = os.environ.get("B4_WHEN_COST", "0") == "1"
PAR =int(os.environ.get("B4_PAR", "3"))
# v18: Monte-Carlo decisive-step localisation (B4_MCV). Failed training runs of the current harness are resampled
# from the state they were in at a few points of the run (the same harness: saved responses up to that agent call,
# the model live from it). The share of resamples that succeed estimates the value V(p) of the state at p. The last
# point from which the agent can still succeed (V > 0) starts the decisive segment, and a successful resample from
# it is a contrast with the SAME prefix as the failed run: one state, two futures. Such pairs are a localisation
# source of the signature stage next to the mined signatures: one response is designed per portfolio slot from
# them, then screened, raced and stacked like any other.
MCV = os.environ.get("B4_MCV", "0") == "1"
MCV_RUNS = int(os.environ.get("B4_MCV_RUNS", "16"))  # failed runs resampled per round
MCV_K = int(os.environ.get("B4_MCV_K", "2"))         # resamples per point
MCV_POINTS = tuple(float(x) for x in os.environ.get("B4_MCV_POINTS", "0.25,0.5,0.75").split(","))
MCV_MIN_CASES = int(os.environ.get("B4_MCV_MIN_CASES", "3"))  # decisive cases needed for a design
MCV_PAIRS = 3                                         # contrast pairs shown per design
# v18b: resample only failed runs of tasks some run of the lineage solved (a task no run ever solved gives V = 0
# everywhere: nothing to localise), and where every point of a run gives V = 0, resample once more at an EARLY point
# (B4_MCV_EARLY of the run): the run may have gone wrong before the first point.
MCV_SOLVED = os.environ.get("B4_MCV_SOLVED", "1") == "1"
MCV_EARLY = float(os.environ.get("B4_MCV_EARLY", "0.08"))
# v18c: a decisive design states WHERE it acts as a step-level `when` (the core loop's precondition language), and the
# pipeline measures it before any code is written: it must hold in the decisive window (from the state to the next
# resampled point) of at least B4_MCV_WHEN_HIT of the decisive cases, and on enough saved runs (check_when). A design
# that misses is answered with what was measured, up to B4_MCV_WHEN_TRIES times. Designs worded in prose only were
# often dead code: their moment never came on the replayed runs.
MCV_WHEN = os.environ.get("B4_MCV_WHEN", "1") == "1"
MCV_WHEN_HIT = float(os.environ.get("B4_MCV_WHEN_HIT", "0.5"))
MCV_WHEN_TRIES = int(os.environ.get("B4_MCV_WHEN_TRIES", "3"))
CONTENT_DISC = float(os.environ.get("B4_CONTENT_DISC", "0.4"))  # |2 AUC - 1| at the step that ranks a universal `when`
DECOUPLE = os.environ.get("B4_DECOUPLE", "1") == "1"  # outcome wins alone carry an edit past the behaviour probe
RAW = os.environ.get("B4_RAW", "1") == "1"            # raw paired excerpts of saved runs in the proposer prompt
RAW_CHARS = int(os.environ.get("B4_RAW_CHARS", "24000"))
CLUSTER = os.environ.get("B4_CLUSTER", "0") == "1"  # every failed run filed in a failure cluster; `mode:<cluster>` is a behaviour
TOOLS_SEEN: set = set()  # tools the environment offered the model in the saved runs
CL: K.Clusters | None = None                         # the registry of the running search (set in run())
_JUDGE = {}                                          # client and bench of the mode judge (set in run())

# ---------------------------------------------------------------- behaviour metrics
FEATURES = {
    "steps": "environment steps taken (tool calls executed, the final answer included)",
    "step_frac": "steps / step budget (0..1)",
    "loop_frac": "share of the step budget the loop consumed, calls it did not execute included (0..1)",
    "unexecuted_calls": "steps spent on a call (native or parsed from text) that the harness did not execute",
    "llm_calls": "model calls made",
    "n_actions": "tool calls other than the final answer",
    "distinct_actions": "different (tool, arguments) pairs among them",
    "distinct_tools": "different tools used",
    "repeat_ratio": "share of tool calls that repeat an earlier identical call",
    "n_errors": "short tool results (an error message, not content) that look like an error",
    "obs_chars": "characters of all tool results returned by the environment",
    "answered": "1 if the run ended with a final answer, else 0",
    "answer_len": "characters of the final answer",
    "answer_hedged": "1 if the final answer says it is unknown / could not be determined",
    "finish_rejects": "final answers refused by the harness before one was accepted",
    "tokens": "tokens used by the run",
    "check_calls": "extra model calls the harness made for itself (recorded with check=...), not the agent's turns",
    "distinct_results": "different non-empty tool results the run received (new information found)",
    "max_tool_streak": "longest run of consecutive calls of the same tool",
    "stale_streak": "longest run of consecutive tool calls whose result was already seen in the run (no new information)",
}
_OK = (ast.Expression, ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.UnaryOp, ast.USub, ast.Not, ast.BoolOp,
       ast.And, ast.Or, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.IfExp, ast.Name,
       ast.Load, ast.Constant, ast.Call)


def compile_metric(expr: str, names=None, calls=("n", "min", "max", "abs"), what: str = "behaviour"):
    """Whitelisted numeric expression over `names` (default FEATURES) and the functions `calls` -> code object.
    Raises ValueError."""
    names = FEATURES if names is None else names
    if names is FEATURES and CLUSTER and isinstance(expr, str) and expr.strip().startswith("mode:"):
        name = expr.strip()[5:].strip()
        if CL is None or name not in CL.reg:
            raise ValueError(f"{what} `{expr.strip()}` names no failure cluster; the clusters are: "
                             + ", ".join(CL.reg if CL else ()))
        return K.ModeMetric(name)
    if not isinstance(expr, str) or not expr.strip() or len(expr) > 200:
        raise ValueError(f"{what} must be a non-empty expression of <= 200 chars")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as e:
        raise ValueError(f"{what} is not an expression: {e.msg}") from None
    for node in ast.walk(tree):
        if not isinstance(node, _OK):
            raise ValueError(f"disallowed syntax in {what}: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in names and node.id not in calls:
            raise ValueError(f"unknown feature {node.id!r} in {what} (known: {', '.join(names)})")
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in calls):
            raise ValueError(f"only {', '.join(c + '()' for c in calls)} may be called in {what}")
    return compile(tree, "<metric>", "eval")


ERR_MAX_CHARS = 400   # an error message is short; a long result that merely mentions "error" is content
_ERR = re.compile(r"\b(error|exception|traceback|failed|failure|invalid|not found|denied|unauthori[sz]ed|forbidden|"
                  r"does not exist|no such|not allowed|missing required|unexpected)\b", re.I)


def _is_error(obs) -> bool:
    o = str(obs or "").strip()
    return len(o) <= ERR_MAX_CHARS and bool(_ERR.search(o))


def features(path: str, fin: str | None) -> dict:
    """End-of-run behaviour features of a saved trajectory."""
    s = R.trajectory_signals(path, fin)
    ev = V.load_events(path)
    steps = [e for e in ev if e.get("type") == "step"]
    acts = [e for e in steps if not (fin and e.get("tool") == fin)]
    keys = [(e.get("tool"), json.dumps(e.get("args"), sort_keys=True, default=str)) for e in acts]
    obs = [str(e.get("observation") or "") for e in acts]
    task = next((e for e in ev if e.get("type") == "task"), {})
    llm = [e for e in ev if e.get("type") == "llm" and "check" not in e]
    budget = max(1, int(task.get("max_steps") or 30))
    # the loop's own step counter also advances on calls it did not execute (tool not offered, answer not accepted)
    loop = max([int(e["step"]) + 1 for e in llm if isinstance(e.get("step"), int)] or [len(steps)])
    return {"steps": len(steps), "step_frac": len(steps) / budget,
            "loop_frac": min(1.0, max(loop, len(steps)) / budget),
            "unexecuted_calls": max(0, loop - len(steps)),
            "llm_calls": sum(1 for e in ev if e.get("type") == "llm"), "n_actions": len(acts),
            "distinct_actions": len(set(keys)), "distinct_tools": len({k[0] for k in keys}),
            "repeat_ratio": float(s.get("repeat_ratio") or 0), "n_errors": float(sum(_is_error(e.get("observation")) for e in acts)),
            "obs_chars": sum(len(str(e.get("observation") or "")) for e in acts),
            "answered": float(bool(s.get("answered"))), "answer_len": float(s.get("answer_len") or 0),
            "answer_hedged": float(bool(s.get("answer_hedged"))),
            "finish_rejects": sum(1 for e in ev if e.get("type") == "verifier_reject"),
            "tokens": float(s.get("tokens") or 0),
            "check_calls": sum(1 for e in ev if e.get("type") == "llm" and "check" in e),
            "distinct_results": len({o for o in obs if o}), "max_tool_streak": _streak([k[0] for k in keys]),
            "stale_streak": _stale(obs), "_tools": dict(Counter(k[0] for k in keys))}


def _streak(tools: list) -> int:
    best = cur = 0
    for i, t in enumerate(tools):
        cur = cur + 1 if i and tools[i - 1] == t else 1
        best = max(best, cur)
    return best


def _stale(obs: list[str]) -> int:
    """Longest run of consecutive calls whose result (empty included) was already seen earlier in the run."""
    seen, best, cur = set(), 0, 0
    for o in obs:
        cur = 0 if (o and o not in seen) else cur + 1
        best = max(best, cur)
        seen.add(o)
    return best


def metric(code, f: dict) -> float | None:
    env = {k: v for k, v in f.items() if k in FEATURES}
    tc = f.get("_tools") or {}
    env.update(n=lambda t: tc.get(t, 0), min=min, max=max, abs=abs)
    try:
        return float(eval(code, {"__builtins__": {}}, env))  # noqa: S307 - whitelisted AST, no builtins
    except Exception:
        return None


# ---------------------------------------------------------------- precondition of an edit, measured on saved runs
STEP_FEATURES = {
    "step": "number of this executed tool call in its run (1 = first)",
    "step_frac": "step / step budget (0..1)",
    "steps_left": "step budget - step",
    "result_chars": "characters of the result this call returned",
    "is_error": "1 if that result is a short error-like message",
    "is_repeat": "1 if the same tool was already called with the same arguments in this run",
    "dup_result": "1 if an earlier call of this run returned exactly the same result",
    "calls_since_new": "executed calls since the last one whose result was new in the run (0: this one was new)",
    "same_tool_run": "consecutive calls of the same tool ending at this one",
    "new_tool": "1 if this tool is used for the first time in the run",
    "tools_so_far": "different tools used so far in the run",
    "history_chars": "characters of all results of the run so far, this one included",
    "no_call_replies": "model replies since the previous executed call that contained no tool call at all",
    "refused_calls": "calls the model made since the previous executed call that the harness did not execute "
                     "(a final answer it refused, a tool not offered at that step)",
    "reply_chars": "characters of text the model wrote together with this call",
    "is_finish": "1 if this call submits the final answer",
    "answer_len": "characters of that final answer (0 if not a final answer)",
    "answer_hedged": "1 if it is a final answer that is empty or admits it has no answer. Measured on the text of ALL "
                     "argument values of the finishing call (first 400 characters), any letter case, straight or "
                     "typographic apostrophe: can't / cannot / could not / couldn't / unable to / not able to / did "
                     "not / didn't, then up to three words, then determine / find / identify / confirm / locate / "
                     "verify / establish; or unknown, not known, insufficient, no (reliable / clear) information or "
                     "evidence, unclear, I don't know, n/a, undetermined, not (be) determined",
    "is_last": "1 if this is the last executed call of the run (is_last and not is_finish: the run ended unanswered)",
    "errors_so_far": "error-like results of the run so far, this call's included",
    "since_error": "executed calls since the last error-like result (0: this one; step number if none yet)",
    "new_so_far": "calls of the run so far whose result was new in the run (new information found)",
}


def step_rows(path: str, fin: str | None, ending: dict | None = None, decide: bool = False) -> list[dict]:
    """STEP_FEATURES at every executed call of a saved run: the state a component could test at that point. The code
    is b4_guardrt.rows_from_events, which a guarded response (I-18) runs on its live run: one measurement for both.
    decide (B4_GUARD): the row of a call that ends the run is the state that call is decided in (see there)."""
    return GRT.rows_from_events(V.load_events(path), fin, ending, decide)


def compile_when(expr: str):
    return compile_metric(expr, STEP_FEATURES, ("min", "max", "abs"), what="when")


def when(code, recs: list[dict], srows) -> dict:
    """Where the precondition of an edit holds on saved runs (free): the runs and steps it could act on, and whether
    those are rather the failed runs. `srows(path)` -> step_rows of that run."""
    runs = steps = total = 0
    hit = {True: 0, False: 0}
    n = {True: 0, False: 0}
    first = []
    trig = {True: [], False: []}  # the state at the first step where it holds, by outcome of the run
    for x in recs:
        rows = srows(x["trajectory_path"])
        total += len(rows)
        at = []
        for f in rows:
            try:
                if eval(code, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs}):  # noqa: S307 - whitelisted AST
                    at.append(f["step"])
            except Exception:
                pass
        ok = bool(x.get("success"))
        n[ok] += 1
        if at:
            runs += 1
            steps += len(at)
            hit[ok] += 1
            first.append(at[0])
            trig[ok].append(rows[at[0] - 1])
    first.sort()
    return {"runs": runs, "n_runs": len(recs), "steps": steps, "n_steps": total,
            "in_failed": round(hit[False] / n[False], 3) if n[False] else None,
            "in_success": round(hit[True] / n[True], 3) if n[True] else None,
            "first_step": first[len(first) // 2] if first else None,
            "content": content_disc(trig[False], trig[True])}


def auc(a: list[float], b: list[float]) -> float:
    """P(a random value of `a` > a random value of `b`), ties counted half."""
    if not a or not b:
        return 0.5
    gt = sum((x > y) + 0.5 * (x == y) for x in a for y in b)
    return gt / (len(a) * len(b))


def content_disc(fail: list[dict], good: list[dict], min_n: int = 3) -> dict | None:
    """How well the state at the step where a precondition first holds separates failed from successful runs: the
    step feature with the largest |2 AUC - 1| (failed vs successful). None with fewer than `min_n` runs per side."""
    if len(fail) < min_n or len(good) < min_n:
        return None
    best = None
    for k in STEP_FEATURES:
        a, b = [float(r.get(k) or 0) for r in fail], [float(r.get(k) or 0) for r in good]
        if len(set(a + b)) < 2:
            continue
        u = auc(a, b)
        d = abs(2 * u - 1)
        if best is None or d > best["d"]:
            best = {"feature": k, "d": round(d, 3), "auc": round(u, 3), "fail_mean": round(sum(a) / len(a), 2),
                    "success_mean": round(sum(b) / len(b), 2), "n_fail": len(a), "n_success": len(b)}
    return best


def when_disc(w: dict | None) -> float:
    """How much more often a precondition holds in failed than in successful saved runs (-1..1; 0 when unknown).
    A precondition that holds in nearly every run (both shares >= 0.8) carries no information by its occurrence:
    then the state at the step where it holds counts, when it clearly separates the outcomes (CONTENT_DISC)."""
    if not w or None in (w.get("in_failed"), w.get("in_success")):
        return 0.0
    d = round(w["in_failed"] - w["in_success"], 3)
    c = w.get("content") or {}
    if abs(d) < WHEN_DISC and min(w["in_failed"], w["in_success"]) >= 0.8 and c.get("d", 0) >= CONTENT_DISC:
        return c["d"]
    return d


def when_defs(expr: str | None) -> str:
    """How each step-level feature named in a precondition is measured (for whoever writes the code)."""
    return "\n".join(f"  {k}: {v}" + (" (never decreases)" if k in CUMULATIVE else "")
                     for k, v in STEP_FEATURES.items() if re.search(r"\b%s\b" % k, expr or ""))


CUMULATIVE = ("tools_so_far", "errors_so_far", "new_so_far", "step_frac")  # step-level features that never decrease


def runaway(recs: list[dict], feats) -> str:
    """A change that keeps acting at every step once its condition holds drives the branches to the step limit.
    Says so when most branches of saved runs that ended in time run to the limit (at least 3 such branches)."""
    pairs = [(feats(x["fork_of"]), feats(x["trajectory_path"])) for x in V.distinct(recs) if x.get("trajectory_path")]
    if not pairs:
        return ""
    old = sum(a["loop_frac"] >= 0.98 for a, _ in pairs)
    new = sum(b["loop_frac"] >= 0.98 for _, b in pairs)
    free = [b["loop_frac"] >= 0.98 for a, b in pairs if a["loop_frac"] < 0.98]  # forks of runs that ended in time
    if len(free) < 3 or sum(free) * 2 <= len(free):
        return ""
    return (f" {new} of {len(pairs)} branched runs ran to the step limit (of the saved runs they fork: {old}): the "
            "action most likely repeats at every step once its condition holds, which keeps the agent from "
            "finishing. Make it act once where the condition starts to hold, or reset what the condition counts.")


def when_view(expr: str, w: dict) -> str:
    c = w.get("content") or {}
    return (f"`{expr}` holds at {w['steps']} of {w['n_steps']} executed calls, in {w['runs']} of {w['n_runs']} saved "
            f"runs" + (f" (first at step {w['first_step']} in the median run; in {w['in_failed']:.0%} of failed and "
                       f"{w['in_success']:.0%} of successful runs)" if w["runs"] and None not in (w["in_failed"], w["in_success"]) else "")
            + (f"; at that step the state differs most in `{c['feature']}`: mean {c['fail_mean']} in failed vs "
               f"{c['success_mean']} in successful runs (separation {c['d']})" if c.get("d", 0) >= 0.2 else ""))


def check_when(c: dict, recs: list[dict], srows) -> dict:
    """Stage 0 gate: a hypothesis must state where it acts, and that situation must exist on saved runs. Sets
    c['when_obs']. Raises ValueError with what was measured (the proposer answers again with it in hand)."""
    if not c.get("when"):
        raise ValueError("`when` is missing: the step-level precondition of the edit")
    w = when(compile_when(c["when"]), recs, srows)
    need = max(2, int(WHEN_MIN_SHARE * w["n_runs"] + 0.999))
    if w["runs"] < need:
        raise ValueError(f"the precondition {when_view(c['when'], w)}; an edit needs a situation found in at least "
                         f"{need} runs. Pick the situation from the step-level table")
    c["when_obs"] = w
    return w


def testable_values(code, direction: str, recs: list[dict], feat) -> tuple[list, bool | None]:
    """B4 I-38 (b4_testable): the behaviour metric on every saved run, free. A cluster measure is judged on branches
    only, so every run counts as having room (only where the edit acts is counted)."""
    if isinstance(code, K.ModeMetric):
        return [0.0 if direction == "up" else 1.0] * len(recs), True
    return [metric(code, feat(x["trajectory_path"])) for x in recs], None


def check_testable(c: dict, recs: list[dict], srows, fmap: dict) -> dict:
    """B4 I-38 stage 0, after `check_when`: enough runs where the precondition holds and the behaviour can move the
    predicted way. Sets c['testable']; raises ValueError with what was measured (the proposer answers again)."""
    vals, binary = testable_values(compile_metric(c["behaviour"]), c["direction"], recs, fmap.__getitem__)
    wc = compile_when(c["when"])
    test = lambda f: eval(wc, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs})  # noqa: E731,S307
    mask = [TS.holds(srows(x["trajectory_path"]), test) for x in recs]
    c["testable"] = TS.stage0(c["behaviour"], c["direction"], vals, mask, TS.need(SHIFT_MARGIN, SHIFT_ALPHA), binary)
    return c["testable"]


def check_outcome_proxy(c: dict, recs: list[dict], client, bench: str) -> dict | None:
    """B4 I-39 stage 0 (b4_outcome_proxy): a `mode:` target judged on a sample of the incumbent's runs (cached, the
    probes reuse it) must not be the outcome in disguise nor fail to separate failed from solved runs. Raises
    ValueError with what was measured (the proposer answers again)."""
    code = compile_metric(c["behaviour"])
    if not isinstance(code, K.ModeMetric) or CL is None:
        return None
    paths = {x["trajectory_path"] for x in OP.sample(recs)}
    CL.prejudge(client, bench, sorted(paths), code.name)
    pairs = [(bool(v), OP.failed(x)) for x in recs if x.get("trajectory_path")
             for v in [CL.judged(x["trajectory_path"], code.name)] if v is not None]  # cached judgements count too
    c["outcome_proxy"] = chk = OP.check(pairs, c["direction"])
    msg = OP.reject(code.name, c["direction"], chk)
    if msg:
        raise ValueError(msg)
    return chk


def step_facts(recs: list[dict], srows) -> str:
    """Base rates of every step-level feature: what situations exist on runs of this harness."""
    per = [srows(x["trajectory_path"]) for x in recs]
    allr = [f for rows in per for f in rows]
    oks = [bool(x.get("success")) for x in recs]

    def split(k):  # share of failed / of successful runs where the feature is above 0 at some call
        sh = {o: [any(f[k] > 0 for f in rows) for rows, ok in zip(per, oks) if ok is o] for o in (False, True)}
        if not sh[False] or not sh[True]:
            return ""
        return (f" ({sum(sh[False]) / len(sh[False]):.0%} of failed, {sum(sh[True]) / len(sh[True]):.0%} of "
                "successful runs)")
    out = []
    for k in STEP_FEATURES if allr else ():
        vals = sorted(f[k] for f in allr)
        if vals[-1] <= 1 and k not in ("step_frac",):
            out.append(f"  {k}: true at {sum(1 for v in vals if v)} of {len(vals)} calls, in "
                       f"{sum(1 for rows in per if any(f[k] for f in rows))} of {len(per)} runs" + split(k))
        else:
            fmt = (lambda v: f"{v:.2f}") if k == "step_frac" else (lambda v: f"{v:.0f}")
            out.append(f"  {k}: median {fmt(vals[len(vals) // 2])}, 90% <= {fmt(vals[(9 * len(vals)) // 10])}, max "
                       f"{fmt(vals[-1])}; above 0 in {sum(1 for rows in per if any(f[k] > 0 for f in rows))} of "
                       f"{len(per)} runs" + split(k))
    return "\n".join(out) or "  (no saved steps)"


def observe(code, direction: str, recs: list[dict], feats: dict) -> dict:
    """Free check of part (b) of a hypothesis on saved runs. Tasks have several runs of the same harness: among the
    tasks with both outcomes, is the metric higher (direction 'up') in the successful runs? Task difficulty is held
    fixed, which a plain success-vs-failure comparison does not do. Correlational: it ranks, it does not decide."""
    if isinstance(code, K.ModeMetric):  # judged per run on branches only: no free observational check
        return {"mean_success": None, "mean_fail": None, "mixed_tasks": 0, "agree": 0, "disagree": 0, "score": 0.0,
                "note": "cluster measure: filed failed runs", "filed_runs": len(CL.members(code.name))}
    sgn = 1 if direction == "up" else -1
    by = defaultdict(lambda: ([], []))
    ok, bad = [], []
    for x in recs:
        v = metric(code, feats[x["trajectory_path"]])
        if v is None:
            continue
        (ok if x["success"] else bad).append(v)
        by[x["task_id"]][0 if x["success"] else 1].append(v)
    agree = disagree = 0
    for a, b in by.values():
        if a and b:
            d = sgn * (sum(a) / len(a) - sum(b) / len(b))
            agree += d > 1e-9
            disagree += d < -1e-9
    mean = lambda xs: round(sum(xs) / len(xs), 3) if xs else None  # noqa: E731
    return {"mean_success": mean(ok), "mean_fail": mean(bad), "mixed_tasks": sum(1 for a, b in by.values() if a and b),
            "agree": agree, "disagree": disagree,
            "score": round((agree - disagree) / max(1, agree + disagree), 3) if agree + disagree else 0.0}


def behaviour_shift(code, direction: str, recs: list[dict], feats) -> dict:
    """Part (a): the metric on each branch against the saved run it forks. Under no effect both are samples of the
    same continuation, so the sign test applies."""
    sgn = 1 if direction == "up" else -1
    up = down = 0
    old, new = [], []
    val = lambda p: metric(code, feats(p))  # noqa: E731
    if isinstance(code, K.ModeMetric):  # blind judge on both runs of each pair (cached per run and cluster)
        prs = [x for x in V.distinct(recs) if x.get("trajectory_path")]
        CL.prejudge(_JUDGE["client"], _JUDGE["bench"], [p for x in prs for p in (x["fork_of"], x["trajectory_path"])],
                    code.name)
        val = lambda p: CL.judged(p, code.name)  # noqa: E731
    for x in V.distinct(recs):  # a repeat of a branch with no new model request is the same pair again
        if not x.get("trajectory_path"):
            continue
        a, b = val(x["fork_of"]), val(x["trajectory_path"])
        if a is None or b is None:
            continue
        old.append(a)
        new.append(b)
        up += sgn * (b - a) > 1e-9
        down += sgn * (b - a) < -1e-9
    p = V.sign_p(up, down)
    return {"n": len(old), "before": round(sum(old) / len(old), 3) if old else None,
            "after": round(sum(new) / len(new), 3) if new else None, "as_predicted": up, "opposite": down,
            "p": round(p, 4), "shifted": bool(up - down >= SHIFT_MARGIN and p <= SHIFT_ALPHA)}


def beh_text(beh: str) -> str:
    """A behaviour as shown to the models: a cluster measure carries its definition."""
    if CLUSTER and CL is not None and str(beh).startswith("mode:") and beh[5:].strip() in CL.reg:
        n = beh[5:].strip()
        return (f"{beh} (1 if a blind judge reading the run finds this mistake in it, else 0: {CL.define(n)}"
                f" Signature: {CL.reg[n].get('signature') or '-'})")
    return beh


def effects(recs: list[dict], feats) -> dict:
    """Every feature (not only the predicted one) on each branch against the saved run it forks: what else the edit
    changed (cost, length of runs, kind of answers). Two-sided sign test per feature."""
    pairs = [(feats(x["fork_of"]), feats(x["trajectory_path"])) for x in V.distinct(recs) if x.get("trajectory_path")]
    out = {}
    for k in FEATURES if pairs else ():
        up = sum(1 for a, b in pairs if b[k] - a[k] > 1e-9)
        down = sum(1 for a, b in pairs if a[k] - b[k] > 1e-9)
        out[k] = {"before": round(sum(a[k] for a, _ in pairs) / len(pairs), 3),
                  "after": round(sum(b[k] for _, b in pairs) / len(pairs), 3), "up": up, "down": down, "n": len(pairs),
                  "clear": bool(abs(up - down) >= SHIFT_MARGIN and min(V.sign_p(up, down), V.sign_p(down, up)) <= SHIFT_ALPHA)}
    return out


def effects_view(eff: dict, only_clear: bool = True) -> str:
    rows = [f"{k}: {e['before']} -> {e['after']} (higher in {e['up']}, lower in {e['down']} of {e['n']} branches)"
            for k, e in (eff or {}).items() if e.get("clear") or not only_clear]
    return "; ".join(rows) or "(no feature changed clearly)"


REVIEW = """You decide whether a tested edit of the scaffolding ("harness") around an AI agent is adopted into the
harness. The agent model is fixed. The measurements below are facts; the decision is a judgement of value.

## The edit ({slot})
hypothesis: {hypothesis}
mechanism: {mechanism}

## Measured on training tasks
Each branch replays a saved run of the current harness under the edited harness up to the first point where the
edit changes something, and continues live from there; it is compared with the saved run it forks (same task).
- share of saved runs the edit changes: {coverage}
- predicted behaviour `{behaviour}` ({direction}): {before} -> {after} ({as_predicted} branches as predicted,
  {opposite} against, of {n_shift})
- {outcome_line} Two runs of the SAME harness on a task also differ now and then, so a few wins and losses in equal
  number are what "no change" looks like.
- reading of the hypothesis: {verdict}
- every feature that changed clearly (mean before -> after): {effects}
Features: {features}

## What the measurements allow (checked by the pipeline, not for you to re-judge)
- adoption for more successes: {can_success}
- adoption for another benefit (e.g. lower cost at equal success): {can_other}

## The current harness
{state}

## Decision
Your part is the judgement of value: is the harness better with this edit than without it? Better can be: more
successes; or the same successes at a clearly lower cost (tokens, steps); or another measured benefit you can name.
A higher cost is acceptable when it buys successes. A large measured benefit outweighs small side effects; an edit
whose only effects are neutral or unwanted is rejected (every component adds complexity).
Whatever you rely on is measured again on held-out tasks before the edit is merged; for a benefit other than
success, `claim` is the measured effect you rely on (it must appear again there, with no loss of success).
{revise}
Answer ONLY with JSON:
{{"decision": "{choices}", "benefit": "success|efficiency|other",
 "claim": {{"behaviour": "<numeric expression over the features>", "direction": "up|down"}},
 "revision": "<only for revise: what the mechanism must do differently, as precondition -> action>",
 "reason": "<2-3 sentences>"}}"""

REVISE = """If the edit has a real measured benefit together with a side effect that moved the wrong way, you may instead
ask for ONE revision of the code that keeps the benefit and removes the side effect (decision "revise"); the revised
edit is measured again from scratch.
"""


def outcome_line(t: dict) -> str:
    b = t.get("bin") or t
    line = (f"success: of {b.get('n')} branches, {b.get('n', 0) - b.get('W', 0) - b.get('L', 0)} ended like the saved run "
            f"they fork, {b.get('W')} succeeded where the saved run failed, {b.get('L')} failed where it succeeded.")
    if t.get("graded"):
        line += (f" Graded (share of the grader's hidden checks passed): {t['W']} branches passed more checks than the "
                 f"saved run, {t['L']} fewer, mean change {t.get('mean_delta'):+.2f}: net {t['W'] - t['L']:+d} "
                 f"(one-sided sign test of a gain: p = {t['p']}).")
    else:
        line = line[:-1] + f": net change {t.get('W', 0) - t.get('L', 0):+d} (one-sided sign test of a gain: p = {t.get('p')})."
    return line


def review(client, bench: str, row: dict, state: str, can_revise: bool = False) -> dict:
    """The adoption decision is a judgement of value (is this trade worth it), made by the LLM from the measured
    effects; `apply_review` and the held-out check keep it inside what the measurements support."""
    sh, t = row.get("shift") or {}, row.get("outcome") or {}
    d = B._ask_json(client, REVIEW.format(
        slot=row["slot"], hypothesis=row["hypothesis"], mechanism=row["mechanism"], coverage=row.get("coverage"),
        behaviour=beh_text(row["behaviour"]), direction=row["direction"], before=sh.get("before"), after=sh.get("after"),
        as_predicted=sh.get("as_predicted"), opposite=sh.get("opposite"), n_shift=sh.get("n"), W=t.get("W"),
        outcome_line=outcome_line(t), revise=REVISE if can_revise else "",
        can_success=("possible: the gain is statistically reliable" + (
            f" ({t.get('Wt', 0)} of the wins came where the saved run had already given its final answer and the "
            "edit alone changed the ending: such a win is caused by the edit, it is not run-to-run variation, so "
            "the sign test above understates the evidence)" if t.get("Wt", 0) - t.get("Lt", 0) >= V.MARGIN else ""))
        if V.reliable(t) else
        "not possible: the gain is not statistically reliable",
        can_other="possible: no net loss of success was measured" if t.get("W", 0) - t.get("L", 0) >= 0 else
        "not possible: more losses than wins",
        choices="adopt|reject|revise" if can_revise else "adopt|reject", verdict=row["verdict"], effects=effects_view(row.get("effects")),
        features="; ".join(f"{k} = {v}" for k, v in FEATURES.items()), state=state), f"b4:{bench}:review")
    dec = str(d.get("decision") or "").strip().lower()
    rv = {"decision": dec if dec == "adopt" or (dec == "revise" and can_revise and d.get("revision")) else "reject",
          "benefit": str(d.get("benefit") or "").strip().lower()[:20] or "other",
          "reason": str(d.get("reason") or d.get("_error") or "no usable answer")[:400]}
    if rv["decision"] == "revise":
        rv["revision"] = str(d["revision"])[:600]
    c = d.get("claim") if isinstance(d.get("claim"), dict) else {}
    beh, direction = str(c.get("behaviour") or "").strip(), str(c.get("direction") or "").strip().lower()
    try:
        compile_metric(beh)
        if direction in ("up", "down"):
            rv["claim"] = {"behaviour": beh, "direction": direction}
    except Exception:
        pass
    return rv


def review_vote(client, bench: str, row: dict, state: str, can_revise: bool = False) -> dict:
    """Single answers to the same evidence differ: N_REVIEW independent reviews, the most frequent decision wins
    (a tie goes to the more cautious one)."""
    rvs = [review(client, bench, row, state, can_revise) for _ in range(N_REVIEW)]
    n = Counter(x["decision"] for x in rvs)
    dec = min(n, key=lambda d: (-n[d], ("reject", "revise", "adopt").index(d)))
    pick = [x for x in rvs if x["decision"] == dec]
    best = Counter(x["benefit"] for x in pick).most_common(1)[0][0]
    rv = next(x for x in pick if x["benefit"] == best and (best == "success" or "claim" in x or dec != "adopt"))\
        if any(x["benefit"] == best and (best == "success" or "claim" in x or dec != "adopt") for x in pick) else pick[0]
    return {**rv, "votes": dict(n)}


def apply_review(row: dict, rv: dict, feats) -> dict:
    """Guard rails around the review. The LLM chooses; it cannot adopt on grounds the training branches do not
    show: 'success' needs reliable wins, any other benefit needs no net loss and its claimed effect measured."""
    t = row["outcome"]
    row["review"] = rv
    if rv["decision"] == "revise":
        row.update(status="revise", decision=f"REVISION ASKED (review): {rv['revision']}")
    elif rv["decision"] != "adopt":
        row.update(status="rejected", decision=f"NOT ADOPTED (review): {rv['reason']}")
    elif rv["benefit"] == "success":
        ok = V.reliable(t)
        row.update(status="admitted" if ok else "rejected", basis="success",
                   decision="" if ok else "NOT ADOPTED: the review relied on a success gain that is not reliable")
    else:
        c = rv.get("claim")
        sh = behaviour_shift(compile_metric(c["behaviour"]), c["direction"], row["_recs"], feats) if c else None
        ok = bool(sh and sh["shifted"] and t["W"] - t["L"] >= 0)
        row.update(status="admitted" if ok else "rejected", basis=rv["benefit"], claim_shift=sh,
                   decision="" if ok else "NOT ADOPTED: the benefit the review relied on is not in the measurements")
    return row


# ---------------------------------------------------------------- generalisation lint for component code
IMPORTS = {"__future__", "json", "re", "math", "collections", "itertools", "functools", "dataclasses", "typing",
           "hashlib", "difflib", "string", "statistics", "copy", "textwrap", "heapq", "h0.protocols",
           "benchmarks.common"}
BANNED_NAMES = {"open", "eval", "exec", "compile", "__import__", "globals", "locals", "input", "breakpoint"}
BANNED_ATTRS = {"evaluate"}  # the environment's grader


def str_consts(src: str) -> set:
    try:
        return {n.value for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    except SyntaxError:
        return set()


def lint_code(src: str, linter: B.Linter, bench_names, known: set = frozenset()) -> str | None:
    """Tier 1 of the generalisation gate (CLAUDE.md, docs/idea_v2.md 3.1), for code: nothing of the tasks may be
    written into a component (task ids, task text, answers, long literals, the benchmark's name). The names of the
    environment's tools are its public interface, like the tool schemas themselves, and may be used."""
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return f"syntax error: {e}"
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body \
                and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant):
            docs.add(id(node.body[0].value))
    patterns = set()  # a pattern handed to `re` is matched against text, never shown to the model
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "re" \
                and isinstance(node.args[0], ast.Constant):
            patterns.add(id(node.args[0]))
    labels = set()  # the description given to reg.register is read by people and the proposer, never by the agent
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "register":
            labels.update(id(a) for a in [*node.args, *(k.value for k in node.keywords)] if isinstance(a, ast.Constant))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in IMPORTS:
                    return f"import of {a.name!r} is not allowed (allowed: {sorted(IMPORTS)})"
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "") not in IMPORTS:
                return f"import from {node.module!r} is not allowed (allowed: {sorted(IMPORTS)})"
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            return f"use of {node.id}() is not allowed"
        elif isinstance(node, ast.Attribute) and node.attr in BANNED_ATTRS:
            return f"access to .{node.attr} is not allowed"
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            s = node.value
            if len(s) > MAX_LITERAL and id(node) not in patterns:
                return (f"the string constant starting {s[:50]!r} has {len(s)} chars, over the limit of "
                        f"{MAX_LITERAL}: long instruction text is a prompt edit, not a component edit; a long "
                        "pattern or table must be shortened or built from shorter pieces")
            if re.search(r"\d{4,}", re.sub(r"\\(?:u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|x[0-9a-fA-F]{2}|N\{[^}]*\})", "", s)) \
                    and s not in known and id(node) not in labels:
                return (f"the string constant {s[:80]!r} contains a number of 4 or more digits, which is treated as "
                        "a task-specific literal: keep numbers in numeric parameters, not inside strings")
    low = src.lower()
    for b in bench_names:
        if b.lower() in low:
            return f"names the benchmark ({b})"
    for t in linter.ids:
        if re.search(r"(?<![\w])%s(?![\w])" % re.escape(t.lower()), low) and not t.isdigit():
            return "contains a task id"
    w = re.findall(r"\w+", low)
    for i in range(len(w) - 5):
        if " ".join(w[i:i + 6]) in linter.shingles:
            return f"copies task text: '{' '.join(w[i:i + 6])}'"
    return None


# ---------------------------------------------------------------- proposer
EDIT_TYPES = """- tool results: how an environment result becomes the text the model reads (which parts are kept when it is too
  long, ordering, de-duplication against earlier results, marking what was cut and how to get it)
- tool calls: repairing or normalising the model's call before it is executed (malformed arguments, an exact repeat
  of an earlier call, a call that cannot succeed)
- tool set: which tools are offered at a step and how their descriptions/parameters are worded
- composite tool: a NEW tool the harness implements from the environment's tools and offers next to them (several
  calls in one, a call followed by opening its best results, a batch over several arguments)
- harness tool: a NEW tool the harness answers itself, in code, without calling the environment, over what this run
  has gathered (a note pad the agent writes to and reads back, finding or filtering earlier results by a word or a
  field, comparing candidate answers against the evidence seen, listing what was already tried and what was not)
- context: what of the history is sent at each step (compaction of old results, a running digest of what was
  found, keeping the task and key evidence visible)
- working notes: structured state the harness keeps during one run and shows to the model (items seen, calls
  tried, candidate answers)
- acceptance: what is checked before a final answer is accepted, and what the agent is told when it is not
- control: the loop itself (step budget use, what happens after an error or a refused answer, when to stop)
- helper call: an extra model call the harness makes for itself, whose output it uses (condense a long result to
  what the task needs, list alternatives after a dead end, extract or compare candidate answers, check an answer
  against the evidence gathered)
- phases: the run in stages (e.g. explore / verify / answer) with a different tool set, context or acceptance rule
  per stage, and a rule observable on the run for moving between them
- restart: when a run is stuck, start the conversation afresh from a summary of what was learned so far (the
  environment itself is not reset), or draft a second answer by another approach and keep the better one by a check"""
STRUCTURAL = ("composite tool", "harness tool", "helper call", "phases", "restart", "working notes")
KINDS = tuple(re.findall(r"^- ([a-z ]+):", EDIT_TYPES, re.M))  # every kind of edit, in the order listed

HYP = """You improve the scaffolding ("harness") around an AI agent by editing its COMPONENTS (Python code). The
agent model is fixed. You do not write advice for the model: adding instructions or reminders to prompts is not
allowed. An edit must change what information reaches the model or what the harness does with the model's output.

## Editable components (slots)
- tool_policy: tools(task) -> tool schemas offered; parse(resp, task) -> actions; format_observation(action, result,
  task) -> the text of a tool result
- context_mgmt: build(system, task, history, memory_notes) -> the messages sent to the model at each step
- verifier: check(task, action, state, env_done) -> accept or refuse (with feedback) a final answer
- agent_loop: run(task, env, h, llm, rec) -> the whole think/act/observe loop
Kinds of edit you may consider:
{edit_types}

## Current harness (complete source)
{tree}

## Evidence from {n_runs} saved runs of the current harness on training tasks (success rate {succ})
Behaviour features, mean over successful runs vs failed runs:
{feat_table}
How the runs look (a precondition that these numbers rule out will never hold):
{facts}
{modes}
Reviews of single runs:
{reports}
Digests of failed runs:
{digests}
{raw}
## Experiment ledger (earlier candidates of this search; "behaviour" = did the agent act differently, "outcome" =
paired wins/losses of branches against the saved runs)
{ledger}
Read the ledger as experimental results. A behaviour marked REFUTED was caused successfully and did not raise
success: do not target it again ("adoption" says whether the edit was kept anyway, e.g. for its lower cost). INEFFECTIVE means the code did not cause the behaviour: the idea is still open, by a clearly different route, but a
behaviour target that failed {close_after} times is closed (listed below the task).
{graph}

## Task
Propose {n} DIFFERENT candidate edits, in at least two different slots. This round the kinds are assigned (the kinds
the ledger has tried least; structural kinds change how a run unfolds or give the agent a new capability, not only
a threshold, a format or a message): give ONE candidate of each of these kinds, in this order: {quota}.
Prefer an idea the ledger has not tried over a variant of a tried one. To find ideas, ask of the evidence: what does
the agent need that it never sees; what does it repeat or waste; what does it forget between steps; what decision
could the harness take for it, or take away from it; what could be checked before a result or an answer is trusted;
what could be done in one call instead of many; when should a run change course or start over.
{closed}Each is a hypothesis in two parts:
(a) the edit makes the agent behave differently in a measurable way, (b) that behaviour raises the success rate
(or keeps it while making runs clearly cheaper: a reviewer weighs every measured effect before an edit is adopted).
`behaviour` is ONE numeric expression computed on ONE run from these end-of-run features (and n('<tool name>') =
calls of that tool; tool names seen: {tools}); `direction` says which way the edit moves it. Only feature names,
numbers, + - * / ( ), min, max, abs: for example `n_actions - distinct_actions` or `obs_chars / max(1, n_actions)`.
No mean(...), no second metric, no words.
{features}
{when_block}Rules:
- Every tool call of the model in the saved runs goes to one of these tools: {tools}. Whatever else the agent uses (functions, APIs,
  documentation, logins) it reaches through their arguments, so an edit that offers, hides, reorders or waits for
  some other tool changes nothing. To give the agent a new tool, the edit must implement it (a composite or harness
  tool); to act on what the agent does inside an argument, read that argument.
- General principle only, of the form "precondition observable during a run -> action of the harness". Nothing
  specific to a task: no entities, answers, task text, task ids. The environment's tool names may be used.
- The edit must act on real runs: say on which share of runs its precondition should hold.
- One slot per candidate; the edit wraps or replaces the current variant of that slot. A composite tool or a
  harness tool is offered and answered by the loop: its slot is agent_loop.

Answer ONLY with JSON:
{{"analysis": "<3-5 sentences: what limits this agent, from the evidence and the ledger>",
 "candidates": [{{"name": "<snake_case, <= 24 chars>", "slot": "tool_policy|context_mgmt|verifier|agent_loop",
   "edit_type": "<the assigned kind, exactly as written above>", "failure_mode": "<the failure mode it targets>",
   "novelty": "<the closest ledger candidate and how this one differs, or 'new'>",
   "hypothesis": "<If the agent ... then it succeeds more often, because ...>",
   "behaviour": "<expression>", "direction": "up|down",{when_field}
   "mechanism": "<precondition -> action, 2-4 sentences: exactly what the component does>"}}, ...]}}"""

MODE_OPTION = """
Or `behaviour` may be a failure cluster listed under "Failure clusters" above, written `mode:<cluster name>` with
direction down: on each branch and on the saved run it forks, a blind judge reading the run says whether it shows
that mistake (1) or not (0). Use it when the failure is in WHAT the agent does (the content of its actions or its
answer), which the counts above do not capture. Each cluster gives a signature (how the mistake shows on a run, from
actions and results only) and examples of the decisive step (what the agent did, what showed it was a mistake, what
was better): a mechanism can check that signature at run time and change what the harness offers, shows or does at
that point (no advice text, as above)."""

IMPL = """You implement ONE edit of a harness component as a new variant file. The agent model is fixed.

## The edit
slot: {slot}
hypothesis: {hypothesis}
expected behaviour change: `{behaviour}` goes {direction}
mechanism: {mechanism}
{when}
## Interfaces (h0/protocols.py and benchmarks/common.py)
{protocols}

class TaskSpec: task_id, benchmark, instruction, initial_observation, tools, guidance, finish_tool (name of the
    tool that submits the final answer), max_steps, meta
    task.tools is a list of OpenAI function schemas, each exactly
    {{"type": "function", "function": {{"name": ..., "description": ..., "parameters": {{...}}}}}}:
    a tool's name is t["function"]["name"] (t.get("name") is always None).
class StepResult: observation (str), done (bool), info (dict)
{shapes}
## Current code (the slot you edit, the loop that calls it, and every edit already adopted in another slot: they
## are active on every run, so your mechanism must work together with them)
{code}

## Requirements
- Write the complete file `variants/{slot}/{vname}.py`. It must define `register(reg)` that calls
  `reg.register("{slot}", "{vname}", lambda c: <YourClass>(...), "<one-line description>")`.
- The slot currently runs variant "{base}" with config {base_cfg}. Keep its behaviour except for your edit: either
  wrap it (`reg.instantiate("{slot}", "{base}", {base_cfg})` inside the factory, then delegate) or copy its code
  into your file and change it. The file is loaded on its own: it cannot import another variant file, `variants`,
  `h0` or any project module (no `from variants...`, no relative imports). Whatever you need from the current code,
  get it through `reg.instantiate` or copy it.
- All parameters have defaults (the factory is called with an empty config).
- Imports allowed: {imports}. No file, network or environment access.
- General: no task text, entities, answers, task ids or benchmark names in the file. The environment's tool names
  may be used directly; `task.tools` (`t["function"]["name"]`, `["description"]`, `["parameters"]`) and
  `task.finish_tool` give them and their parameters at run time.
- No prompt edits: do not add standing advice to the system prompt or to every message. Text shown to the model
  must be produced by the mechanism from the state of the run (e.g. what was cut, what was refused and why), and
  no string constant may exceed {max_literal} characters.
- The mechanism must act on real runs. A component whose condition never holds is rejected.
- A count of the run so far never goes down: once a condition holds through it, it holds at every later step. Act
  on the step where the condition starts to hold (or reset what it depends on after acting), so that an action
  meant to happen once is not repeated at every later step.
- Model calls from agent_loop other than the main one must use `tag=f"h:{{task.benchmark}}:check"` and be recorded
  with `rec.llm(resp, step=state.step, check="<purpose>")` (they count as `check_calls`, not as agent turns).
- A composite tool or a harness tool is an agent_loop edit: at each step add its schema to the list from
  `h.tool_policy.tools(task)`, and handle its calls in the loop before the normal path. A composite tool runs
  through `env.step` calls of the real tools, each recorded with `rec.step(...)` as the current loop does. A harness
  tool is answered in code without `env.step`; it uses a step like any call and is recorded with
  `rec.step(tool, args, observation, harness=True)`.
- Keep per-run state on the instance keyed by task.task_id, or in `state.notes` (a fresh harness object is built
  for every run).
{history}{feedback}
Output exactly one file as text in your answer, nothing else (you do not need any tool: the pipeline saves the
block below itself):
### FILE: variants/{slot}/{vname}.py
```python
<complete file>
```"""


WHEN_BLOCK = """`when` is the situation in which the edit acts: ONE expression that is true or false at ONE executed tool call
of a run, from these step-level features (same syntax as `behaviour`, plus and / or / not and comparisons; no n()):
{step_features}
How often each holds on the saved runs of the current harness:
{step_facts}
The pipeline evaluates `when` on every executed call of the saved runs BEFORE any code is written. A situation that
does not occur there is rejected, however plausible. Hypotheses whose situation is found clearly more often in failed
runs than in successful ones get code FIRST; a situation found in every run says nothing about why runs fail and goes
behind them, one found mostly in successful runs goes last. An edit that acts on every call uses `step >= 1`. If the situation you mean has no exact feature, state the
closest observable one and make the mechanism test exactly that.
"""
WHEN_FIELD = '\n   "when": "<step-level expression>",'


def feat_table(recs: list[dict], feats: dict) -> str:
    rows = []
    for k in FEATURES:
        a = [feats[x["trajectory_path"]][k] for x in recs if x["success"]]
        b = [feats[x["trajectory_path"]][k] for x in recs if not x["success"]]
        rows.append(f"  {k:17s} success={sum(a) / max(1, len(a)):9.2f}  failed={sum(b) / max(1, len(b)):9.2f}")
    return "\n".join(rows)


def _shape(v, depth: int = 0) -> str:
    """Structure of a value without its content: keys, types, sizes."""
    if isinstance(v, dict):
        if depth >= 3:
            return "{...}"
        return "{" + ", ".join(f"{json.dumps(str(k))}: {_shape(x, depth + 1)}" for k, x in list(v.items())[:12]) + "}"
    if isinstance(v, list):
        return f"[{len(v)} x {_shape(v[0], depth + 1)}]" if v else "[]"
    if isinstance(v, str):
        return f"str({len(v)} chars)"
    return type(v).__name__


def obs_shapes(recs: list[dict], per_kind: int = 1, scan: int = 12) -> str:
    """What tool results look like on saved runs, as structure only (field names, types, sizes; no content): the
    implementer must not guess field names. Results are grouped by the argument names of the call, not tool names."""
    seen: dict = {}
    for x in recs[:scan]:
        try:
            ev = V.load_events(x["trajectory_path"])
        except Exception:
            continue
        for e in ev:
            if e.get("type") != "step" or e.get("observation") is None:
                continue
            kind = ", ".join(sorted((e.get("args") or {}).keys())) if isinstance(e.get("args"), dict) else ""
            if len(seen.setdefault(kind, [])) >= per_kind:
                continue
            obs = str(e["observation"])
            try:
                shape = "JSON text: " + _shape(json.loads(obs))
            except (TypeError, ValueError):
                shape = "plain text: " + _shape(obs)
            if shape not in seen[kind]:
                seen[kind].append(shape)
    return "\n".join([f"- result of a call with arguments ({k or 'none'}): {s_[:900]}"
                      for k, v in seen.items() for s_ in v] + reply_shapes(recs))


def reply_shapes(recs: list[dict]) -> list[str]:
    """Form of the model replies that carried no tool call (counts only, no content): code that reads such a reply
    must match the form replies really have, not an assumed markup."""
    n = tagged = as_json = last = 0
    lens = []
    for x in recs:
        try:
            ev = V.load_events(x["trajectory_path"])
        except Exception:
            continue
        llm = [e for e in ev if e.get("type") == "llm" and "check" not in e]
        for i, e in enumerate(llm):
            text = str(e.get("content") or "").strip()
            if e.get("tool_calls"):
                continue
            n += 1
            lens.append(len(text))
            tagged += bool(re.search(r"<([A-Za-z_]+)>.*?</\1>", text, re.S))
            as_json += text[:1] in ("{", "[")
            last += i == len(llm) - 1
    if not n:
        return ["- model replies without a tool call: none on the saved runs"]
    lens.sort()
    return [f"- model replies without a tool call: {n} on {len(recs)} runs ({last} of them are the last reply of their "
            f"run); they are free prose, median {lens[len(lens) // 2]} characters; {tagged} contain an XML-like tag "
            f"pair, {as_json} start as JSON. Do not expect any markup the counts do not show."]


def _budget(f: dict) -> int:
    return int(round(f["steps"] / f["step_frac"])) if f.get("step_frac") else 30


def run_facts(recs: list[dict], feats: dict, budget=None) -> str:
    """Distributions the proposer needs to choose a precondition that actually holds on runs of this harness."""
    def q(xs):
        xs = sorted(xs)
        return "no data" if not xs else f"10% <= {xs[len(xs) // 10]:.0f}, median {xs[len(xs) // 2]:.0f}, 90% <= {xs[(9 * len(xs)) // 10]:.0f}, max {xs[-1]:.0f}"
    fs = [feats[x["trajectory_path"]] for x in recs]
    per = [f["obs_chars"] / f["n_actions"] for f in fs if f["n_actions"]]
    return (f"  steps per run: {q([f['steps'] for f in fs])}" + (f" (step budget {budget})" if budget else "") + "\n"
            f"  characters per tool result (run average): {q(per)}\n"
            f"  repeated identical calls: in {sum(1 for f in fs if f['repeat_ratio'] > 0)} of {len(fs)} runs; "
            f"error-like results: in {sum(1 for f in fs if f['n_errors'] > 0)}; runs ending without a final answer: "
            f"{sum(1 for f in fs if not f['answered'])}; final answers saying 'unknown': "
            f"{sum(1 for f in fs if f['answer_hedged'])}\n" + _endings(fs))


def _endings(fs: list[dict]) -> str:
    """Why runs end without a final answer: a precondition on 'the last step' is dead code when they stop earlier."""
    un = [f for f in fs if not f["answered"]]
    if not un:
        return "  every run ended with a final answer"
    full = sum(1 for f in un if f["loop_frac"] >= 0.95)
    idle = sorted(f["llm_calls"] - f["steps"] for f in un)
    unex = sorted(f["unexecuted_calls"] for f in un)
    by_tools = Counter(f["distinct_tools"] for f in un)
    return (f"  of the {len(un)} runs without a final answer: {full} used the whole step budget of the loop, "
            f"{len(un) - full} stopped before it (the loop gives up after consecutive model replies that call no "
            f"tool). In these runs, median {idle[len(idle) // 2]} model replies led to no executed tool call; median "
            f"{unex[len(unex) // 2]} steps of the budget were spent on a call (native, or parsed from the reply text, "
            f"a final answer included) that the harness did NOT execute because the tool was not offered at that "
            f"step or the answer was not accepted (answered runs: median "
            f"{(sorted(f['unexecuted_calls'] for f in fs if f['answered']) or [0])[len([f for f in fs if f['answered']]) // 2]}). "
            f"Different tools they used: "
            + ", ".join(f"{k} tool(s) in {v} runs" for k, v in sorted(by_tools.items()))
            + " (runs WITH a final answer: "
            + ", ".join(f"{k} in {v}" for k, v in sorted(Counter(f['distinct_tools'] for f in fs if f['answered']).items()))
            + ")")


def _cut(t: str, n: int) -> str:
    return t if len(t) <= n else t[: n // 2] + f" ...[{len(t) - n} chars]... " + t[-(n // 2):]


def raw_excerpt(path: str, last: int = 10, args_chars: int = 400, obs_chars: int = 600) -> str:
    """The end of a saved run as it happened: the model's text before each call, the call, and the raw result."""
    ev = V.load_events(path)
    steps = [e for e in ev if e.get("type") == "step"]
    keep = {id(e) for e in steps[-last:]}
    out = [f"  ({len(steps)} executed calls" + (f"; the first {len(steps) - last} omitted)" if len(steps) > last else ")")]
    said, inwin = "", not steps or len(steps) <= last
    for e in ev:
        if e.get("type") == "llm" and "check" not in e:
            said = str(e.get("content") or "").strip()
        elif e.get("type") == "verifier_reject" and inwin:
            out.append(f"    harness refused the final answer: {_cut(str(e.get('feedback') or ''), 200)}")
        elif e.get("type") == "step" and id(e) in keep:
            inwin = True
            if said:
                out.append(f"    model: {_cut(said, 300)}")
                said = ""
            args = json.dumps(e.get("args"), ensure_ascii=False, default=str)
            out.append(f"  [{e.get('n')}] {e.get('tool')}({_cut(args, args_chars)})\n"
                       f"      -> {_cut(str(e.get('observation') or ''), obs_chars)}")
    return "\n".join(out)


def raw_view(recs: list[dict], seed: int, max_chars: int = RAW_CHARS) -> str:
    """Raw excerpts for the proposer, read like a person would: first tasks with BOTH outcomes among the saved runs
    (a successful and a failed run of the same task: what did one do that the other did not), then failed runs of
    tasks never solved. Training runs only; bounded by `max_chars`."""
    by: dict = defaultdict(lambda: {True: [], False: []})
    for x in recs:
        by[x["task_id"]][bool(x.get("success"))].append(x)
    mixed = sorted(t for t, v in by.items() if v[True] and v[False])
    never = sorted(t for t, v in by.items() if v[False] and not v[True])
    rng = random.Random(seed)
    rng.shuffle(mixed)
    rng.shuffle(never)
    if X.DENSE:  # the failures closest to success first: there the harness most likely made the difference
        never.sort(key=lambda t: -max(X.score_path(x["trajectory_path"]) for x in by[t][False]))

    def _graded(x):
        if not X.DENSE or X.score_path(x["trajectory_path"]) <= 0:
            return ""
        return f"; passed {X.score_path(x['trajectory_path']):.0%} of the grader's hidden checks; {x.get('steps')} steps"

    def task_text(path):
        ins = next((e.get("instruction") for e in V.load_events(path) if e.get("type") == "task"), "") or ""
        return _cut(str(ins), 500)
    parts, used = [], 0
    blocks = [(f"### Same task, two runs of the current harness\nTASK: {task_text(by[t][True][0]['trajectory_path'])}\n"
               f"RUN A (succeeded):\n{raw_excerpt(by[t][True][0]['trajectory_path'])}\n"
               f"RUN B (failed{_graded(by[t][False][0])}):\n{raw_excerpt(by[t][False][0]['trajectory_path'])}") for t in mixed]
    blocks += [(f"### A task no saved run solved\nTASK: {task_text(by[t][False][0]['trajectory_path'])}\n"
                f"RUN (failed{_graded(by[t][False][0])}):\n{raw_excerpt(by[t][False][0]['trajectory_path'])}") for t in never]
    for b in blocks:
        if used + len(b) > max_chars:
            continue
        parts.append(b)
        used += len(b)
    return "\n\n".join(parts)


def reports_view(reps: list[dict]) -> str:
    out = []
    for x in reps:
        h, b = x.get("hindsight") or {}, x.get("blind") or {}
        if h.get("cause"):
            out.append(f"- failed run, cause={h.get('cause')}: {str(h.get('why') or '')[:200]} "
                       f"| fix: {str(h.get('general_fix') or '')[:200]}")
        for o in (b.get("harness_obstacles") or [])[:2] if isinstance(b, dict) and not x.get("label_only") else []:
            out.append(f"- obstacle noted ({'passed' if x['success'] else 'failed'} run): {str(o)[:200]}")
    return "\n".join(out[:30]) or "(none)"


def ledger_view(ledger: list[dict]) -> str:
    if not ledger:
        return "(empty: first round)"
    rows = []
    for e in ledger:
        sh, t, o = e.get("shift") or {}, e.get("outcome") or {}, e.get("observational") or {}
        rows.append(
            f"- [round {e['round']}] {e['slot']}/{e['name']} ({e.get('edit_type') or 'kind not recorded'}): "
            f"{e['hypothesis'][:220]}\n"
            f"    mechanism: {e['mechanism'][:260]}\n"
            f"    metric `{e['behaviour']}` ({e['direction']}); saved runs: {o.get('agree', 0)} tasks agree / "
            f"{o.get('disagree', 0)} disagree; runs touched: {e.get('coverage', '?')}\n"
            + (f"    precondition: {when_view(e['when'], e['when_obs'])}\n" if e.get("when_obs") else "")
            + f"    behaviour: {sh.get('before')} -> {sh.get('after')} ({sh.get('as_predicted', 0)} as predicted / "
            f"{sh.get('opposite', 0)} opposite of {sh.get('n', 0)}); outcome: {t.get('W', 0)} wins / {t.get('L', 0)} "
            f"losses of {t.get('n', 0)} branches\n    verdict on the hypothesis: {e['verdict']}"
            + (f"\n    other clear effects: {effects_view(e['effects'])}" if e.get("effects") else "")
            + (f"\n    adoption: {e['decision']}" if e.get("decision") else ""))
    return "\n".join(rows)


def propose(client, bench: str, ctx: dict, ledger: list[dict], r: int, ws: Path, feedback: str = "") -> dict:
    prompt = HYP.format(edit_types=EDIT_TYPES, tree=ctx["tree"], n_runs=ctx["n_runs"], succ=ctx["succ"],
                        feat_table=ctx["feat_table"], facts=ctx["facts"], modes=ctx["modes"], reports=ctx["reports"],
                        digests="\n\n".join(ctx["digests"]), ledger=ledger_view(ledger), n=N_HYP,
                        raw=("\n## Raw excerpts of saved runs (the end of each run as it happened)\nRead them as a "
                             "person debugging the agent would: where a task has a successful and a failed run, what "
                             "did the successful one do (check, look at, decide) that the failed one did not? Name "
                             "only general situations and actions, never this task's content.\n" + ctx["raw"] + "\n")
                        if ctx.get("raw") else "",
                        graph=("\n## Causal map derived from the ledger (edit -> behaviour change -> outcome)\n"
                               + ctx["graph"] + "\nUse the map: prefer edits that cause a behaviour measured with more "
                               "wins than losses by a NEW route, avoid behaviours measured with more losses, and say in "
                               "`mechanism` how a re-proposed open idea avoids its recorded failure.\n")
                        if ctx.get("graph") else "",
                        tools=sorted(ctx["tools"]),
                        when_block=WHEN_BLOCK.format(
                            step_features="\n".join(f"  {k}: {v}" for k, v in STEP_FEATURES.items()),
                            step_facts=ctx["step_facts"]) if ctx.get("step_facts") else "",
                        when_field=WHEN_FIELD if ctx.get("step_facts") else "",
                        features="\n".join(f"  {k}: {v}" for k, v in FEATURES.items()) + (MODE_OPTION if CLUSTER else ""),
                        quota=", ".join(kind_quota(ledger, r)), close_after=CLOSE_AFTER,
                        closed=closed_view(ledger))
    if feedback:
        prompt += ("\n\nYour previous answer could not be used:\n" + feedback
                   + ("" if "were accepted" in feedback else "\nAnswer again, complete."))
    (ws / f"r{r}_hyp_prompt{'_retry' if feedback else ''}.txt").write_text(prompt, encoding="utf-8")
    d = {}
    for attempt in range(2):
        resp = client.chat([{"role": "user", "content": prompt}], tag=f"b4:{bench}:hyp", max_tokens=6000,
                           fallback_no_reasoning=True)
        (ws / f"r{r}_hyp_reply{'_retry' if feedback else ''}_{attempt}.txt").write_text(resp.content or "", encoding="utf-8")
        d = extract_json(resp.content or "", key="candidates")
        if isinstance(d, dict) and isinstance(d.get("candidates"), list) and d["candidates"]:
            return d
    return d if isinstance(d, dict) else {}


_FAILED = ("REFUTED", "INEFFECTIVE", "DEAD CODE", "NOT BUILT", "INCONCLUSIVE", "HARMFUL", "NOT CONFIRMED")


def _norm(expr: str) -> str:
    return re.sub(r"\s+", "", str(expr or ""))


def closed_targets(ledger: list[dict]) -> dict:
    """(behaviour, direction) -> attempts, for targets that failed CLOSE_AFTER times and were never merged. Trying the
    same measured behaviour again and again is what kept earlier searches narrow; a closed target is rejected."""
    tries, merged = Counter(), set()
    for e in ledger:
        key = (_norm(e.get("behaviour")), e.get("direction"))
        if e.get("status") == "merged":
            merged.add(key)
        elif str(e.get("verdict") or "").startswith(_FAILED):
            tries[key] += 1
    return {k: n for k, n in tries.items() if n >= CLOSE_AFTER and k not in merged} if CLOSE_AFTER > 0 else {}


def closed_view(ledger: list[dict]) -> str:
    c = closed_targets(ledger)
    if not c:
        return ""
    return ("Closed behaviour targets (failed " + str(CLOSE_AFTER) + " or more times; a candidate with the same "
            "`behaviour` and `direction` is rejected): " + "; ".join(f"`{b}` {d} ({n} tries)" for (b, d), n in c.items())
            + "\n")


def quote_tools(expr: str) -> str:
    """n(search) -> n('search'): a tool name written without quotes is still a tool count."""
    return re.sub(r"\bn\(\s*([A-Za-z_][\w.-]*)\s*\)", r"n('\1')", expr)


def norm_kind(k) -> str:
    """The listed kind an `edit_type` names ('' when none): exact, then the one it contains or is contained in."""
    k = re.sub(r"[^a-z ]", " ", str(k or "").lower()).strip()
    k = re.sub(r"\s+", " ", k)
    if not k:
        return ""
    if k in KINDS:
        return k
    hits = [x for x in KINDS if x in k]
    if hits:
        return max(hits, key=len)
    hits = [x for x in KINDS if k in x]  # a shortened name: only when it names one kind
    return hits[0] if len(hits) == 1 else ""


def kind_quota(ledger: list[dict], r: int, n: int = 0, n_struct: int = 0) -> list[str]:
    """The kinds asked for in round r: the least tried in the ledger (ties broken at random per seed and round),
    N_STRUCT of them structural and listed first. Left to choose, the proposer returns to the same few kinds every
    round; a kind that was assigned but got no code stays least tried and is assigned again."""
    n, n_struct = n or N_HYP, min(n_struct or N_STRUCT, n or N_HYP)
    tried = Counter(norm_kind(e.get("edit_type")) for e in ledger)
    rng = random.Random(f"{B.SEED}:{r}")
    key = {k: (tried[k], rng.random()) for k in KINDS}
    st = sorted((k for k in KINDS if k in STRUCTURAL), key=key.get)[:n_struct]
    other = sorted((k for k in KINDS if k not in st), key=key.get)[:n - len(st)]
    return sorted(st, key=key.get) + sorted(other, key=key.get)  # structural first: they get code first


def validate_hyp(h: dict, ledger: list[dict]) -> dict:
    if not isinstance(h, dict):
        raise ValueError("not an object")
    slot = str(h.get("slot") or "").strip()
    if slot not in SLOTS:
        raise ValueError(f"slot must be one of {SLOTS}")
    name = re.sub(r"[^a-z0-9_]", "_", str(h.get("name") or "").strip().lower())[:24].strip("_") or "edit"
    direction = str(h.get("direction") or "").strip().lower()
    if direction not in ("up", "down"):
        raise ValueError("direction must be up or down")
    beh = str(h.get("behaviour") or "").strip()
    if CLUSTER and beh.startswith("mode:"):
        beh = "mode:" + beh[5:].strip()
        if direction != "down":
            raise ValueError("a cluster measure `mode:<cluster>` only goes down (fewer runs show the failure)")
    else:
        beh = quote_tools(beh)
    compile_metric(beh)
    for k in ("hypothesis", "mechanism"):
        if len(str(h.get(k) or "").strip()) < 20:
            raise ValueError(f"{k} is missing")
    norm = _norm(beh)
    n_closed = closed_targets(ledger).get((norm, direction))
    if n_closed:
        raise ValueError(f"behaviour `{beh}` {direction} is closed: it failed in {n_closed} earlier candidates; "
                         "target a different behaviour")
    for e in ledger:
        if e["verdict"].startswith("REFUTED") and re.sub(r"\s+", "", e["behaviour"]) == norm and e["direction"] == direction:
            raise ValueError(f"behaviour `{beh}` {direction} was refuted in round {e['round']}")
    kind = norm_kind(h.get("edit_type"))
    if not kind:
        raise ValueError(f"edit_type {str(h.get('edit_type'))[:40]!r} is not one of the kinds: {', '.join(KINDS)}")
    if kind in ("composite tool", "harness tool"):
        slot = "agent_loop"  # the loop offers the new tool and answers its calls
    wh = str(h.get("when") or "").strip()
    if wh:
        compile_when(wh)
    return {"name": name, "slot": slot, "direction": direction, "behaviour": beh, "when": wh,
            "hypothesis": str(h["hypothesis"]).strip()[:600], "mechanism": str(h["mechanism"]).strip()[:900],
            "edit_type": kind, "failure_mode": str(h.get("failure_mode") or "")[:80],
            "novelty": str(h.get("novelty") or "")[:200]}


def root_bundle_raw(root: Path) -> dict:
    p = Path(root) / "bundle.json"
    try:
        raw = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        raw = {}
    return {s: ({"name": v} if isinstance(v, str) else v) for s, v in raw.items()}


def implement(client, bench: str, cand: dict, parent: Path, dest: Path, feedback: str = "",
              shapes: str = "", history: str = "") -> tuple[bool, str]:
    """One proposer call that writes the variant file into a fresh copy of `parent`, selects it in bundle.json, and
    runs the static gate. Returns (ok, reason)."""
    if cand.get("guard"):  # I-18: the model writes only the reaction; the pipeline writes where it acts
        return implement_guard(client, bench, cand, parent, dest, feedback, shapes, history)
    slot, vname = cand["slot"], cand["vname"]
    cur = root_bundle_raw(parent).get(slot) or {"name": "default", "config": {}}
    files = [parent / "variants" / slot / f"{cur['name']}.py"]
    if slot != "agent_loop":  # how the slot is called
        files.append(parent / "variants" / "agent_loop" / f"{(root_bundle_raw(parent).get('agent_loop') or {'name': 'default'})['name']}.py")
    if cur["name"] != "default":  # a wrapper: show what it wraps
        files.append(parent / "variants" / slot / "default.py")
    for s2, sel in sorted(root_bundle_raw(parent).items()):  # edits already adopted in other slots act on every run
        if isinstance(sel, dict) and sel.get("name") not in (None, "default"):
            f2 = parent / "variants" / s2 / f"{sel['name']}.py"
            if f2 not in files:
                files.append(f2)
    code = "\n\n".join(f"### FILE: {f.relative_to(parent).as_posix()}\n{f.read_text(encoding='utf-8')}"
                       for f in files if f.exists())
    proto = (C.ROOT / "h0" / "protocols.py").read_text(encoding="utf-8")
    proto = proto[proto.find("@dataclass"):proto.find("SLOTS =")]
    prompt = IMPL.format(slot=slot, hypothesis=cand["hypothesis"], behaviour=beh_text(cand["behaviour"]),
                         direction=cand["direction"], mechanism=cand["mechanism"], protocols=proto, code=code,
                         when=(cand.get("sig_block") or "") + (
                             ("precondition, measured on saved runs of the current harness: "
                              + when_view(cand["when"], cand["when_obs"]) + ". The condition in your code must hold "
                              "in that situation, tested on what the component itself receives. How the pipeline "
                              "measures it:\n" + when_defs(cand["when"]) + "\n")
                             + (("Where reviewers who rehearsed the idea on real failed runs say it must act:\n- "
                                 + "\n- ".join(cand["sim"]["notes"]) + "\n") if (cand.get("sim") or {}).get("notes") else "")
                             if cand.get("when_obs") else ""),
                         vname=vname, base=cur["name"], base_cfg=json.dumps(cur.get("config") or {}),
                         imports=", ".join(sorted(IMPORTS - {"__future__"})), max_literal=MAX_LITERAL,
                         shapes=("\n## What tool results look like on saved runs (structure only; read fields by these "
                                 "names, do not guess others)\n" + shapes + "\n") if shapes else "",
                         history=("\n## Earlier edits that aimed at the same behaviour and failed (other code than "
                                  "yours: do not repeat what made them fail)\n" + history + "\n") if history else "",
                         feedback=("\n## Your previous attempt was rejected\n" + feedback + "\n") if feedback else "")
    prompt += prior_art_build(cand)
    C.new_candidate(dest, parent, {"method": "b4", "cand": cand["id"], "slot": slot, "variant": vname})
    resp = client.chat([{"role": "user", "content": prompt}], tag=f"b4:{bench}:impl", max_tokens=12000,
                       fallback_no_reasoning=True)
    (dest.parent / f"{dest.name}_reply.txt").write_text(resp.content or "", encoding="utf-8")
    rel = f"variants/{slot}/{vname}.py"
    got = reply_files(resp)
    body = got.get(rel) or next((v for k, v in got.items() if k.endswith(".py")), None)
    if not body:
        return False, f"no `### FILE: {rel}` block in the answer"
    apply_files(dest, {rel: body})
    bundle = root_bundle_raw(parent)
    bundle[slot] = {"name": vname, "config": {}}
    (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    if not re.search(r"""reg\.register\(\s*["']%s["']\s*,\s*["']%s["']""" % (slot, vname), body):
        return False, f'the file must call reg.register("{slot}", "{vname}", ...)'
    ok, glog = C.static_gate(dest)
    if not ok:
        return False, "validation failed (import / registry / offline toy run):\n" + glog[-1200:] + gate_hint(glog)
    return True, ""


def prior_art_build(cand: dict) -> str:
    """I-29: the prior art a design says it uses, for its build ("" otherwise: the prompt is unchanged)."""
    used = ((cand.get("prior_art") or {}).get("used") or []) if PA.ON else []
    items = PA.by_id(used, bench=cand.get("bench", "")) if used else []
    return PA.BUILD.format(items=PA.render(items)) if items else ""


def implement_guard(client, bench: str, cand: dict, parent: Path, dest: Path, feedback: str = "",
                    shapes: str = "", history: str = "") -> tuple[bool, str]:
    """I-18 GUARD: one proposer call that writes the reaction of a guarded response; the pipeline writes the agent
    loop variant around the parent's loop (b4_guard.write_root) and runs the static gate. Returns (ok, reason)."""
    rel = GD.reaction_rel(cand["vname"])
    feats = "\n".join(f"  {k}: {v}" for k, v in STEP_FEATURES.items())
    wv = when_view(cand["when"], cand["when_obs"]) if cand.get("when") and cand.get("when_obs") else ""
    prompt = GD.prompt(cand, feats, ", ".join(sorted(IMPORTS - {"__future__"})), MAX_LITERAL, wv, shapes, history,
                       feedback)
    prompt += prior_art_build(cand)
    C.new_candidate(dest, parent, {"method": "b4", "cand": cand["id"], "slot": "agent_loop", "variant": cand["vname"],
                                   "guard": True})
    resp = client.chat([{"role": "user", "content": prompt}], tag=f"b4:{bench}:impl", max_tokens=12000,
                       fallback_no_reasoning=True)
    (dest.parent / f"{dest.name}_reply.txt").write_text(resp.content or "", encoding="utf-8")
    got = reply_files(resp)
    body = got.get(rel) or next((v for k, v in got.items() if k.endswith(".py")), None)
    if not body:
        return False, f"no `### FILE: {rel}` block in the answer"
    GD.write_root(dest, root_bundle_raw(parent), cand, body)
    bad = GD.reaction_issue(body)
    if bad:
        return False, bad
    ok, glog = C.static_gate(dest)
    if not ok:
        return False, "validation failed (import / registry / offline toy run):\n" + glog[-1200:] + gate_hint(glog)
    return True, ""


# ---------------------------------------------------------------- evaluation helpers
def ref_cache(bench: str, root) -> Path:
    base = C.RUNS / "diff_ref" / bench
    return base if Path(root).resolve() == Path(C.H0_ROOT).resolve() else base / C.tree_hash(Path(root))


def memo_search(bench: str, cap_chars: int = 300_000_000) -> None:
    """Replays repeat the same environment calls many times: memoise a deterministic search backend in-process."""
    ad = C.adapter(bench)
    if not hasattr(ad, "searcher"):
        return
    s = ad.searcher()
    if getattr(s, "_memo", None) is not None:
        return
    s._memo, size = {}, [0]
    raw = {"search": s.search, "doc_raw": s.doc_raw}

    def wrap(kind):
        def f(*a):
            key = (kind, *a)
            if key in s._memo:
                return s._memo[key]
            v = raw[kind](*a)
            n = len(v or "") if isinstance(v, (str, type(None))) else sum(len(h[2] or "") for h in v)
            if size[0] + n <= cap_chars:
                s._memo[key] = v
                size[0] += n
            return v
        return f
    s.search, s.doc_raw = wrap("search"), wrap("doc_raw")


def pooled(*ts: dict) -> dict:
    t = {k: sum(x.get(k, 0) for x in ts) for k in ("W", "L", "n", "Wt", "Lt")}
    t["p"] = round(V.sign_p(t["W"], t["L"]), 4)
    return t


class Reject(Exception):
    def __init__(self, verdict: str, reason: str):
        super().__init__(reason)
        self.verdict = verdict


def prev_code(root: Path, cand: dict, cap: int = 9000) -> str:
    f = GD.code_file(Path(root), cand)
    if not f.exists():
        return ""
    return ("\nYour previous file (correct it; keep the parts that are right):\n```python\n"
            + f.read_text(encoding="utf-8")[:cap] + "\n```")


def line_trace(bench, split, srcs: list[dict], root: Path, src_root, client, file: Path) -> str:
    """Why an edit changed nothing: replay a few saved runs under it with a line trace of the variant file and
    report which of its functions were never called and which statements never ran. No model call. Line numbers
    and the candidate's own source only."""
    memo = root.parent / f"{root.name}_trace.txt"
    if memo.exists():
        return memo.read_text(encoding="utf-8")
    hit: set = set()

    def local(frame, event, arg):
        if event == "line":
            hit.add(frame.f_lineno)
        return local

    def tracer(frame, event, arg):
        if not frame.f_code.co_filename.endswith(file.name):
            return None
        hit.add(frame.f_lineno)
        return local
    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        D.run_diff(bench, split, srcs, root, src_root, client, f"{B.TAG}_{bench}_{root.name}_trace", None,
                   ref_cache(bench, src_root), dry=True, workers=1)
    except Exception:
        pass
    finally:
        sys.settrace(old)
    base = {ln.strip() for f in (Path(src_root) / "variants" / file.parent.name).glob("*.py")
            for ln in f.read_text(encoding="utf-8").splitlines()}
    text = trace_report(file.read_text(encoding="utf-8"), hit, len(srcs), base)
    memo.write_text(text, encoding="utf-8")
    return text


def trace_report(src: str, hit: set, n_runs: int, base: set = frozenset(), max_rows: int = 10) -> str:
    """`base`: the lines of the code the file started from. A branch copied from it that never runs is the old
    harness's business: when the file has dead branches of its own, only those are reported."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return ""
    lines = src.splitlines()
    show = lambda n: f"L{n}: {lines[n - 1].strip()[:110]}"  # noqa: E731
    never, gaps, own, called = [], [], [], 0
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or fn.name in ("register", "__init__"):
            continue
        inner = {id(x) for sub in ast.walk(fn) if sub is not fn and isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
                 for x in ast.walk(sub)}
        nodes = [x for x in ast.walk(fn) if isinstance(x, ast.stmt) and x is not fn and id(x) not in inner
                 and not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]
        stm = sorted({x.lineno for x in nodes})
        # an early exit that was not taken is not a dead action
        exits = {x.lineno for x in nodes if isinstance(x, (ast.Return, ast.Continue, ast.Break, ast.Raise, ast.Pass))}
        if not stm:
            continue
        if not any(n in hit for n in stm):
            never.append(fn.name)
            continue
        called += 1
        last = None
        for n in stm:
            if n in hit:
                last = n
            elif n in exits:
                continue
            elif last is not None:
                gaps.append(f"    {show(last)}   [ran]\n    {show(n)}   [NEVER ran]")
                if lines[last - 1].strip() not in base or lines[n - 1].strip() not in base:
                    own.append(gaps[-1])
                last = None
    if not hit or not (never or gaps or called):
        return ""
    gaps = own or gaps
    out = [f"Execution trace of your file over the {n_runs} longest saved runs replayed under it:"]
    if never:
        out.append("- functions never called: " + ", ".join(never[:12])
                   + " (the loop does not call them, or the object registered is not the one that defines them)")
    if gaps:
        out.append("- statements that never ran although the line before them did (the condition between them never "
                   "held on these runs, or the function returned first):\n" + "\n".join(sorted(
                       gaps, key=lambda g: int(g.split("L")[1].split(":")[0]))[:max_rows]))
    if not never and not gaps:
        out.append("- every statement ran, yet every request to the model and every executed action stayed identical: "
                   "what the code computes never reaches the messages, the tool list or the executed action")
    return "\n".join(out)


def reach_gap(cand: dict, dmap: dict, reach: int | None = None) -> str:
    """An edit that changes far fewer saved runs than its own precondition holds in tests a narrower idea than the
    hypothesis. Returns what to tell the implementer ('' when the reach is fine or there is no measured precondition).
    `reach`: the changed runs where the precondition holds (B4_CONFINE measures it), else every changed run."""
    w = cand.get("when_obs")
    if not REACH_TRIES or not w or not w.get("runs") or \
            (dmap["touched"] if reach is None else reach) >= REACH_MIN * w["runs"]:
        return ""
    return (f"the edit works but is too narrow: it changed {dmap['touched']} of {dmap['n']} saved runs, while its "
            f"precondition {when_view(cand['when'], w)}. The hypothesis is about ALL of those runs. Make the condition "
            "in the code test the precondition as the pipeline measures it, and act at EVERY call where it holds (not "
            "only the first time, unless the mechanism says so). How the pipeline measures it:\n"
            + when_defs(cand.get("when")))


def trigger_steps(cand: dict, sg: dict, recs: list[dict], srows) -> dict | None:
    """B4_CONFINE: on each saved run of `recs`, the first step where the trigger of a signature response holds,
    {trajectory path: step}; runs where it never holds are absent. The trigger is the design's measured precondition
    (`when`), else, for a signature tested on the call that ends the run, that call. None when nothing the
    component receives can test it while the run goes on (decisive states without `when`)."""
    if cand.get("when"):
        code, out = compile_when(cand["when"]), {}
        for x in recs:
            for f in srows(x["trajectory_path"]):
                try:
                    if eval(code, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs}):  # noqa: S307 - whitelisted AST
                        out[x["trajectory_path"]] = f["step"]
                        break
                except Exception:
                    pass
        return out
    if sg.get("code") and sg.get("family") in END_FAMILIES:
        flagged, out = set(sg.get("runs") or ()), {}
        for x in recs:
            if x["trajectory_path"] in flagged:
                rows = srows(x["trajectory_path"])
                out[x["trajectory_path"]] = next((f["step"] for f in rows if f.get("is_finish")),
                                                 rows[-1]["step"] if rows else 0)
        return out
    return None


def confine_gap(cand: dict, cf: dict | None) -> str:
    """B4_CONFINE: an edit that changes runs where its trigger never holds, or changes them before it holds, acts
    beyond the situation it responds to: there it cannot fix what the signature describes, it only moves runs that
    may have gone right (noise and harm for every later measurement). Returns what to tell the implementer ('' when
    the edit is confined enough, or there is no trigger to measure)."""
    if not CONFINE or not cf or not cf["touched"] or cf["precision"] >= CONFINE_PREC:
        return ""
    how = (f"`{cand['when']}` ({when_view(cand['when'], cand['when_obs'])}), measured at each executed call as:\n"
           + when_defs(cand["when"]) if cand.get("when") and cand.get("when_obs") else
           "the condition of the signature on the call that ends the run (the reference code above)")
    ex = []
    for r in cf.get("examples") or ():
        where = (f"the trigger first holds at step {r['first']}" if r.get("first") is not None else
                 "the trigger never holds")
        ex.append(f"- a saved run where {where}: your code first changed it after {r['at']} executed actions; the "
                  f"request there ends with:\n{r['view'][:900]}")
    return (f"the edit acts beyond the situation it responds to: it changed {cf['touched']} of {cf['n']} saved runs, "
            f"while its trigger holds in {cf['target']} of them; in {cf['outside']} of the changed runs the trigger "
            f"never holds" + (f", and in {cf['early']} more the first change comes before the trigger first holds"
                              if cf["early"] else "")
            + ". There the edit cannot fix what the signature describes; it only changes runs that may have gone "
            "right. Until the trigger holds, leave every model request and every executed action exactly as the "
            "current harness makes them, and change nothing on runs where it never holds. The trigger: " + how
            + ("\nWhere your code acted instead:\n" + "\n".join(ex) if ex else ""))


def confined_or_drop(best: dict) -> dict:
    """B4_CONFINE_DROP (A-0034): the build kept for a candidate must act where its trigger holds; one that still acts
    beyond it after every rewrite is not measured (else the free-code path is a way around the trigger)."""
    cf = best.get("confine")
    if CONFINE and CONFINE_DROP and cf and cf["touched"] and cf["precision"] < CONFINE_PREC:
        raise Reject("NOT CONFINED", f"after its rewrites the edit still acts beyond its trigger: it changed "
                                     f"{cf['touched']} saved runs, {cf['inside']} of them where and after the trigger "
                                     f"holds (precision {cf['precision']}, needed {CONFINE_PREC})")
    return best


def build_rank(got: dict) -> tuple:
    """Which of a candidate's builds to keep: the one that reaches the most saved runs; with B4_CONFINE one confined
    to its trigger first, then the most runs changed inside it (none confined: the most precise)."""
    cf = got.get("confine")
    if not (CONFINE and cf):
        return (got["map"]["touched"],)
    ok = cf["precision"] >= CONFINE_PREC
    return (ok, cf["inside"] if ok else cf["precision"], cf["inside"] - cf["touched"])


def build(client, bench, split, cand, inc_root: Path, cur: list[dict], ws: Path, linter, cfg, tries: int = 0,
          feedback: str = "", suffix: str = "", facts: str = "", history: str = "") -> dict:
    """Code + gates for one candidate: static gate, lint, dry replay on the saved train runs (the edit must change
    at least one, without raising). A failed gate is repaired with the previous file and what the gate measured in
    hand (for an edit that changed nothing: which of its lines never ran); `tries` attempts in total. Attempts cost
    one proposer call each and no agent run."""
    why = ""
    shapes = obs_shapes(cur)
    best, asked = None, 0  # widest-reaching build that passed every gate; rewrites asked for reach
    criticised = confined = 0  # rewrites asked by the fidelity critic (B4_CRITIC); by B4_CONFINE
    for attempt in range(tries or IMPL_TRIES):
        root = ws / "roots" / f"{cand['id']}{suffix}_a{attempt}"
        ok, why = implement(client, bench, cand, inc_root, root, feedback, shapes, history)
        if ok:
            known = set().union(*(str_consts(f.read_text(encoding="utf-8"))
                                  for f in (Path(inc_root) / "variants").rglob("*.py")))
            src = GD.code_file(root, cand).read_text(encoding="utf-8")
            why = lint_code(src, linter, [bench, bench.split("_")[0]], known) or ""
            if not why and cand.get("oracle") and ORACLE_GATE.get("refs") \
                    and O.leaks(src, ORACLE_GATE["refs"], ORACLE_GATE.get("seen")):  # I-17: no data in the code
                why = ("the code holds constants copied from the training runs' results (document ids or titles); a "
                       "component recognises situations, never particular documents")
            if why:
                why = "generalisation gate: " + why
        if not why:
            dry = D.run_diff(bench, split, cur, root, inc_root, client, f"{B.TAG}_{bench}_{root.name}", None,
                             ref_cache(bench, inc_root), dry=True, workers=cfg["workers"])
            dmap = D.divergence_map(dry)
            errs = [x["error"] for x in dry if x.get("error")]
            if len(errs) > max(2, 0.05 * len(dry)):
                why = (f"the component raised on {len(errs)} of {len(dry)} saved runs replayed under it, e.g.: "
                       f"{Counter(str(e)[:300] for e in errs).most_common(1)[0][0]}")
            elif dmap["touched"] == 0:
                longest = [s for s, x in sorted(zip(cur, dry), key=lambda p: -(p[1].get("n_saved") or 0))
                           if not x.get("unfaithful")][:N_TRACE]
                tr = line_trace(bench, split, longest, root, inc_root, client,
                                GD.code_file(root, cand))
                why = (f"the edit changed nothing in any of {dmap['n']} saved runs replayed under it: its condition "
                       "never held, or its action left every model request and every executed action unchanged. "
                       + (ending_dead(cand, cur) or "Make the condition one that holds on ordinary runs of this "
                          "harness. ")
                       + f"The model is offered only these tools: {sorted(TOOLS_SEEN) or '?'}; anything else is "
                       "reached through their arguments."
                       + ("\n" + tr if tr else "")
                       + (f"\nThe situation the edit is for exists: {when_view(cand['when'], cand['when_obs'])}. Your "
                          "code must act there." if cand.get("when_obs") else "")
                       + (" The saved runs look like this:\n" + facts if facts else ""))
            else:
                got = {"root": root, "dry": dry, "map": dmap, "attempts": attempt + 1}
                cf = None
                if (CONFINE or cand.get("guard")) and cand.get("trigger") is not None:  # acts vs. where it holds
                    cf = got["confine"] = F.confine(dry, cur, cand["trigger"], V.load_events)
                short = reach_gap(cand, dmap, cf["hit"] if cf else None)
                wide = "" if cand.get("guard") else confine_gap(cand, cf)  # I-18: confined by construction
                cv = None
                if X.CRITIC and criticised < X.CRITIC_TRIES and attempt + 1 < (tries or IMPL_TRIES):
                    vfile = GD.code_file(root, cand)
                    code = (GD.critic_code(root, cand) if cand.get("guard") and GD.CTX  # I-22: where it is called
                            else vfile.read_text(encoding="utf-8"))
                    cv = X.critic(client, bench, cand, code, dry, cur, dmap, when_defs(cand.get("when")), B._ask_json)
                    got["critic"] = cv
                if best is None or (cv is None or cv["ok"]) and (not (best.get("critic") or {}).get("ok", True)
                                                                 or build_rank(got) > build_rank(best)):
                    best = got  # a build the critic passed is preferred to a wider one it found defects in
                if cv is not None and not cv["ok"]:
                    criticised += 1
                    why = ("a reviewer who read your code and what it did on the replayed runs found defects:\n- "
                           + "\n- ".join(cv["defects"]) + ("\nAlso: " + wide if wide else "")
                           + ("\nAlso: " + short if short else ""))
                elif wide and confined < CONFINE_TRIES:
                    confined, why = confined + 1, wide + ("\nAlso: " + short if short else "")
                elif not short or asked >= REACH_TRIES:
                    return confined_or_drop(best)
                else:
                    asked, why = asked + 1, short
        print(f"    [{cand['id']}] attempt {attempt}: {why[:160]}", flush=True)
        feedback = why + prev_code(root, cand)
    if best:  # a narrow edit that works is still measured
        return confined_or_drop(best)
    raise Reject("NOT BUILT" if "changed nothing" not in why else "DEAD CODE", why[:400])


def ending_dead(cand: dict, cur: list[dict]) -> str:
    """I-21: why a response to a signature on the ending call changed nothing, as measured: the signature held at the
    call that ended so many of the replayed runs, and the code let each of those calls end its run."""
    if not cand.get("ending_sig"):
        return ""
    trig = cand.get("trigger") or {}
    held = sum(1 for s in cur if s.get("trajectory_path") in trig)
    return (f"The signature held at the call that ended {held} of these runs; at each of them your code let that call "
            "end the run, so nothing it does later could run. A response to this signature acts at that call: it "
            "either lets the call end the run or does not execute it and gives the agent a reply as its result. ")


def strata(cur: list[dict]) -> dict:
    """Per task, (solved, rolls) of the current harness's saved runs. The outcome statistics only: no task content."""
    c = defaultdict(lambda: [0, 0])
    for x in cur:
        c[x["task_id"]][0] += bool(x.get("success"))
        c[x["task_id"]][1] += 1
    return c


def learn_rank(st: dict, x: dict) -> int:
    """0: solved on some rolls and not others (an edit can flip it either way, so a branch is most informative),
    1: never solved or a single roll, 2: solved on every roll (a branch can only lose)."""
    s, n = st.get(x["task_id"], (0, 1))
    return 1 if n < 2 or s == 0 else (2 if s == n else 0)


def sentinel_view(recs: list[dict], st: dict) -> dict:
    """Losses on branches of tasks solved on every roll, tested against the loss rate SENT_Q0 that a harness
    shows against itself. A gain elsewhere does not buy a regression on what already works."""
    b = [x for x in V.distinct(recs) if learn_rank(st, x) == 2]
    lo = sum(1 for x in b if x["src_success"] and not x["success"])
    p = sum(math.comb(len(b), i) * SENT_Q0 ** i * (1 - SENT_Q0) ** (len(b) - i) for i in range(lo, len(b) + 1))
    return {"n": len(b), "L": lo, "p": round(p, 4), "bad": lo >= SENT_MIN_L and p <= SENT_ALPHA}


def otally(recs: list[dict]) -> dict:
    """The outcome tally: graded (share of the grader's checks passed) with B4_DENSE, else binary success."""
    return X.tally(recs) if X.DENSE else V.tally(recs)


def probe_passes(sh: dict, t: dict) -> bool:
    """After the behaviour probe: go on to the outcome screen? The predicted behaviour moved, or the branches already
    win clearly; with DECOUPLE also when they win more than they lose (benefit through another mechanism)."""
    return bool(sh.get("shifted")) or t["W"] - t["L"] >= V.MARGIN or (DECOUPLE and t["W"] > t["L"])


def trial(client, bench, split, cand, inc_root: Path, cur: list[dict], ws: Path, out: Path, linter, cfg, rng, fin,
          feats, r: int, facts: str = "", fb: str = "", suffix: str = "", history: str = "") -> dict:
    """Stages 1-3 for one candidate. Returns its ledger row (and private fields `_root`, `_recs`, `_touched`)."""
    code = compile_metric(cand["behaviour"])
    row = {k: cand[k] for k in ("id", "name", "slot", "edit_type", "failure_mode", "hypothesis", "mechanism",
                                "behaviour", "direction", "observational")}
    row.update({k: cand[k] for k in ("when", "when_obs") if cand.get(k)})
    row.update(round=r, verdict="", status="rejected")
    for rev in range(2):
        try:
            b = build(client, bench, split, cand, inc_root, cur, ws, linter, cfg, feedback=fb, suffix=suffix, facts=facts,
                      history=history)
        except Reject as e:
            row.update(verdict=f"{e.verdict}: {e}"[:300] if rev == 0 else
                       "INEFFECTIVE: the code did not cause the behaviour and its revision was not built; "
                       "the hypothesis itself is untested")
            return row
        root, dmap = b["root"], b["map"]
        touched = [s for s, x in zip(cur, b["dry"]) if x.get("branched")]
        row.update(coverage=dmap["coverage"], map=dmap, variant=cand["vname"])
        if TS.TESTABLE:  # I-38: how many changed runs where the behaviour can move
            vals, binary = testable_values(code, cand["direction"], cur, feats)
            row["testable"] = TS.after_build(vals, [bool(x.get("branched")) for x in b["dry"]], cand["direction"],
                                             TS.need(SHIFT_MARGIN, SHIFT_ALPHA), binary=binary)
        if cand.get("when_obs"):  # runs the code changed against runs where its stated situation holds
            row["when_touched"] = f"{dmap['touched']} runs changed / {cand['when_obs']['runs']} where the precondition holds"
        order = list(touched)
        rng.shuffle(order)
        st = strata(cur)
        if X.TARGET:  # failed runs already passing some checks first, solved-on-every-roll last
            order.sort(key=lambda x: X.order_key(st, x))
        elif LEARN:  # stable: the shuffle breaks ties
            order.sort(key=lambda x: learn_rank(st, x))
        if isinstance(code, K.ModeMetric):  # the probe forks runs filed in the cluster: only there can it go down
            mem = CL.members(code.name)
            order.sort(key=lambda x: x["trajectory_path"] not in mem)
        if SENTINEL:  # the first screen branches include runs that can only regress, so a harmful edit stops early
            sen = [x for x in order[N_PROBE:] if learn_rank(st, x) == 2][:N_SENT]
            ids = {id(x) for x in sen}
            order = order[:N_PROBE] + sen + [x for x in order[N_PROBE:] if id(x) not in ids]
        tag = f"{B.TAG}_{bench}_{root.name}"
        label = {"method": "b4", "phase": "screen", "round": r, "cand": cand["id"]}
        recs = D.run_diff(bench, split, order[:N_PROBE], root, inc_root, client, tag, out, ref_cache(bench, inc_root),
                          k=0, workers=cfg["workers"], label=label)
        sh, t = behaviour_shift(code, cand["direction"], recs, feats), otally(recs)
        row.update(shift=sh, outcome=t, _root=root, _recs=recs, _touched=touched, _parent=inc_root)
        if probe_passes(sh, t):
            if not sh["shifted"]:  # on to the screen for its wins, through whatever mechanism
                row["route"] = "outcome without the predicted behaviour"
            break
        if TS.TESTABLE and not row["testable"]["ok"]:  # I-38: the behaviour could not have moved: no revision
            row.update(verdict=TS.verdict(row["testable"], t))
            return row
        if rev == 0:  # the code did not cause the behaviour: one revision, told what was measured
            fb = (f"The component ran and changed {dmap['touched']} of {dmap['n']} saved runs, but the behaviour it was "
                  f"meant to cause did not appear: `{beh_text(cand['behaviour'])}` went from {sh['before']} to {sh['after']} over "
                  f"{sh['n']} branched runs ({sh['as_predicted']} in the predicted direction, {sh['opposite']} against). "
                  f"What did move clearly on those branches: {effects_view(effects(recs, feats))}."
                  f"{runaway(recs, feats)} "
                  "Change the mechanism so that the agent actually behaves differently." + prev_code(root, cand))
            suffix += "_rev"
            continue
        row.update(verdict="INEFFECTIVE: the code did not cause the behaviour (after one revision); "
                           "the hypothesis itself is untested" + ("; it ran away to the step limit"
                                                                  if runaway(recs, feats) else ""))
        return row
    # outcome screen: more branches (other touched runs first, then second branches of the same forks)
    rest, k1 = order[N_PROBE:N_SCREEN], order[:max(0, N_SCREEN - len(order))]
    half = rest[:len(rest) // 2] if len(rest) >= 16 else rest
    for srcs, k in ((half, 0), (rest[len(half):], 0), (k1, 1)):
        if not srcs:
            continue
        recs += D.run_diff(bench, split, srcs, root, inc_root, client, tag, out, ref_cache(bench, inc_root), k=k,
                           workers=cfg["workers"], label=label)
        t = otally(recs)
        if t["L"] - t["W"] >= 3 or (SENTINEL and sentinel_view(recs, st)["bad"]):  # clearly harmful: stop paying
            break
    sh, t = behaviour_shift(code, cand["direction"], recs, feats), otally(recs)
    if SENTINEL:
        row["sentinel"] = sentinel_view(recs, st)
    gain = dmap["coverage"] * (t["W"] - t["L"]) / max(1, t["n"])
    row.update(shift=sh, outcome=t, gain=round(gain, 4), _recs=recs, effects=effects(recs, feats))
    how = "behaviour changed as predicted" if sh["shifted"] else "behaviour did NOT change as predicted"
    sv = row.get("sentinel") or {}
    if sv.get("bad"):
        row.update(verdict=f"HARMFUL ON SOLVED TASKS: {sv['L']} of {sv['n']} branches of tasks solved on every roll "
                           f"failed (p={sv['p']} against a loss rate of {SENT_Q0}); {how}")
    elif V.reliable(t):
        row.update(verdict=f"SUPPORTED on training runs ({how})")
    elif t["L"] > t["W"]:
        row.update(verdict=f"HARMFUL: {how}, more losses than wins" if not sh["shifted"] else
                   "REFUTED: behaviour changed as predicted and success went down")
    elif sh["shifted"] and t["W"] - t["L"] <= 0:
        row.update(verdict="REFUTED: behaviour changed as predicted, success did not")
    else:
        row.update(verdict=f"INCONCLUSIVE: {how}, gain too small to tell from noise")
    return row


def branch_mean(recs, branches) -> float:
    """Success rate of the new harness on `recs`, averaging every branch of a touched run (an untouched run counts as
    itself). Less noisy than the one branch per run that `advance` keeps as the next incumbent."""
    by = defaultdict(list)
    for b in branches:
        if b.get("branched") and not b.get("error"):
            by[b["fork_of"]].append(bool(b.get("success")))
    vals = [sum(by[x["trajectory_path"]]) / len(by[x["trajectory_path"]]) if by.get(x["trajectory_path"])
            else float(bool(x.get("success"))) for x in recs]
    return sum(vals) / max(1, len(vals))


def advance(bench, split, recs, touched_paths: set, have: dict, root, src_root, client, tag, out, cfg, label):
    """Runs of the harness after a merge: an untouched saved run IS a run of the new harness; a touched one is
    replaced by one branch (`have`: branches already run, by source path)."""
    todo = [x for x in recs if x["trajectory_path"] in touched_paths and x["trajectory_path"] not in have]
    got = {x["fork_of"]: x for x in D.run_diff(bench, split, todo, root, src_root, client, tag, out,
                                               ref_cache(bench, src_root), k=0, workers=cfg["workers"],
                                               label=label)} if todo else {}
    res = []
    for x in recs:
        b = have.get(x["trajectory_path"]) or got.get(x["trajectory_path"])
        res.append(b if b and not b.get("error") and b.get("branched") and b.get("trajectory_path") else x)
    return res


def control_root(inc_root: Path, n: int, dest: Path) -> Path:
    """The incumbent harness with its verifier wrapped by the blind rule "refuse every final answer before step n"
    (never a candidate: it answers "is the gain only the extra steps?")."""
    if (dest / "bundle.json").exists():
        return dest
    C.new_candidate(dest, inc_root, {"method": "control", "min_step": n})
    shutil.copy2(CONTROL_SRC, dest / "variants" / "verifier" / CONTROL_SRC.name)
    bundle = root_bundle_raw(inc_root)
    base = bundle.get("verifier") or {"name": "default", "config": {}}
    bundle["verifier"] = {"name": "control_min_steps_finish",
                          "config": {"min_step": int(n), "base": base["name"], "base_config": base.get("config") or {}}}
    (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest


def end_signature(recs, min_share: float = 0.8, max_elsewhere: float = 0.02) -> dict | None:
    """How saved runs end when no finish tool ends them. Among runs the environment ended ("done"): the tool of
    the last step (in at least `min_share` of them), and an identifier in the arguments of at least `min_share` of
    those last calls but of at most `max_elsewhere` of the same tool's earlier calls. None when the runs show no such
    action. Read from the trajectories only; nothing benchmark-specific is assumed."""
    last, other = [], []
    for r in recs:
        try:
            d = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if (d.get("outcome") or {}).get("stopped") != "done":
            continue
        steps = [e for e in d.get("events") or [] if e.get("type") == "step"]
        if steps:
            last.append(steps[-1])
            other += steps[:-1]
    if len(last) < 5:
        return None
    tool, n = Counter(s.get("tool") for s in last).most_common(1)[0]
    if not tool or n < min_share * len(last):
        return None
    toks = lambda s: set(re.findall(r"[A-Za-z_]\w{3,}", json.dumps(s.get("args"), ensure_ascii=False)))  # noqa: E731
    fin = [toks(s) for s in last if s.get("tool") == tool]
    oth = [toks(s) for s in other if s.get("tool") == tool]
    cf, co = Counter(t for ts in fin for t in ts), Counter(t for ts in oth for t in ts)
    cands = [(cf[t] / len(fin), -co[t] / max(1, len(oth)), len(t), t) for t in cf
             if cf[t] >= min_share * len(fin) and co[t] <= max_elsewhere * max(1, len(oth))]
    if not cands:
        return None
    share, rest, _, token = max(cands)
    return {"tool": tool, "token": token, "share": round(share, 3), "elsewhere": round(-rest, 3), "runs": len(last)}


def end_root(inc_root: Path, sig: dict, dest: Path) -> Path | None:
    """The harness with its agent loop wrapped by end_review: the first ending call (`sig`) is held back once and the
    agent asked to check its result. None when the result fails the static gate."""
    if not (dest / "bundle.json").exists():
        C.new_candidate(dest, inc_root, {"method": "b4", "cand": "end_review"})
        shutil.copy2(END_SRC, dest / "variants" / "agent_loop" / END_SRC.name)
        bundle = root_bundle_raw(inc_root)
        base = bundle.get("agent_loop") or {"name": "default", "config": {}}
        bundle["agent_loop"] = {"name": "end_review", "config": {
            "base": base["name"], "base_config": base.get("config") or {},
            "signature": {"tool": sig["tool"], "token": sig["token"]}}}
        (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


def _giveup_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("b4_giveup_gate", GIVEUP_SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _end_giveup_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("b4_end_giveup", END_GIVEUP_SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ends_with(step: dict, fin: str | None, sig: dict | None) -> bool:
    """The step is the run's ending: a call of the finish tool `fin`, or else the ending call `sig`."""
    if fin:
        return step.get("tool") == fin
    return bool(sig) and step.get("tool") == sig.get("tool") and \
        str(sig.get("token") or "") in json.dumps(step.get("args"), ensure_ascii=False)


def fail_literals(recs, sig: dict | None, min_tasks: int = 3) -> list[str]:
    """Short string literals that, in saved runs ending with the ending call `sig`, are in the ending call of failed
    runs of at least `min_tasks` distinct tasks and in the ending call of no successful run."""
    if not sig:
        return []
    E_ = _end_giveup_module()
    bad: dict[str, set] = defaultdict(set)
    good: set[str] = set()
    for r in recs:
        try:
            d = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        steps = [e for e in d.get("events") or [] if e.get("type") == "step"]
        if not steps or not _ends_with(steps[-1], None, sig):
            continue
        lits = E_.literals_in(steps[-1].get("args"))
        if r.get("success"):
            good |= lits
        else:
            for x in lits:
                bad[x].add(r.get("task_id"))
    return sorted(x for x, t in bad.items() if len(t) >= min_tasks and x not in good)


def giveup_signal(recs, fin: str | None, min_flagged: int = 5, min_fail: float = 0.7, min_lift: float = 0.2,
                  sig: dict | None = None, lits=()) -> dict:
    """How strongly a final answer that says the task was not done marks a failed run, on saved runs ending with
    the finish tool `fin` (or, without one, with the ending call `sig`). Reads the same words as the rule (its finish
    arguments and the agent's last two messages; for an ending call, also the literals `lits`).
    `enabled` when at least `min_flagged` runs are flagged, at least `min_fail` of them failed, and that share is at
    least `min_lift` above the failure share of unflagged runs."""
    G_ = _giveup_module()
    E_ = _end_giveup_module() if not fin and sig else None
    n = Counter()
    for r in recs:
        try:
            d = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        ev = d.get("events") or []
        steps = [e for e in ev if e.get("type") == "step"]
        if not steps or not _ends_with(steps[-1], fin, sig):
            continue
        hist = [{"role": "assistant", "content": e.get("content") or ""} for e in ev if e.get("type") == "llm"]
        if E_ is not None:
            said = [h_["content"] for h_ in hist][-2:]
            n[("flag" if E_.giveup_hit(steps[-1].get("args"), said, lits) is not None else "plain",
               bool(r.get("success")))] += 1
            continue

        class _A:  # the finish call as the rule sees it
            args = steps[-1].get("args") if isinstance(steps[-1].get("args"), dict) else {"text": str(steps[-1].get("args"))}
        flag = bool(G_.GIVEUP.search(G_.end_text(_A, hist)))
        n[("flag" if flag else "plain", bool(r.get("success")))] += 1
    nf, npl = n[("flag", True)] + n[("flag", False)], n[("plain", True)] + n[("plain", False)]
    ff = n[("flag", False)] / nf if nf else 0.0
    fp = n[("plain", False)] / npl if npl else 0.0
    return {"flagged": nf, "plain": npl, "fail_flagged": round(ff, 3), "fail_plain": round(fp, 3),
            "enabled": bool(fin or sig) and nf >= min_flagged and ff >= min_fail and ff - fp >= min_lift}


def _metacog_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("b4_metacog", METACOG_SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _admit(rows: list[tuple[bool, bool]], min_flagged: int, min_fail: float, min_lift: float) -> dict:
    """rows: (flagged, success). The v13 signal test: enough flagged runs, nearly all failed, far above the rest."""
    fl = [ok for f, ok in rows if f]
    pl = [ok for f, ok in rows if not f]
    ff = sum(1 for ok in fl if not ok) / len(fl) if fl else 0.0
    fp = sum(1 for ok in pl if not ok) / len(pl) if pl else 0.0
    return {"flagged": len(fl), "plain": len(pl), "fail_flagged": round(ff, 3), "fail_plain": round(fp, 3),
            "admitted": len(fl) >= min_flagged and ff >= min_fail and ff - fp >= min_lift}


def doubt_profile(recs, fin: str | None, sig: dict | None = None, lits=(), min_flagged: int = 5,
                  min_fail: float = 0.7, min_lift: float = 0.2, conf_min_fail: float | None = None) -> dict:
    """Which doubt signals mark failed runs on the saved runs `recs` that end with a commit (the finish tool `fin`,
    or else the ending call `sig`): the give-up words (on the commit and the agent's last two messages), a stated
    confidence below a threshold, and the literals `lits` of failed commits. Read with the rule's own code
    (agent_loop/metacog.doubt_hit). The threshold is the largest of 10, 20, ..., 90 under which at least
    `conf_min_fail` of the commits failed (and the test above holds); it is only looked for when at least half of
    the commits state a confidence. `doubt` is what agent_loop/metacog gets; `on` when any signal is admitted."""
    MC = _metacog_module()
    cmf = CONF_MIN_FAIL if conf_min_fail is None else conf_min_fail
    rows = []
    for r in recs:
        try:
            d = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        ev = d.get("events") or []
        steps = [e for e in ev if e.get("type") == "step"]
        if not steps or not _ends_with(steps[-1], fin, sig):
            continue
        args = steps[-1].get("args")
        said = [str(e.get("content") or "") for e in ev if e.get("type") == "llm"][-2:]
        rows.append((args, said, bool(r.get("success"))))
    out: dict = {"runs": len(rows)}
    g = _admit([(MC.doubt_hit(a, s, {"giveup": True}) is not None, ok) for a, s, ok in rows], min_flagged, min_fail,
               min_lift)
    out["giveup"] = g
    lit = _admit([(MC.doubt_hit(a, [], {"literals": list(lits)}) is not None, ok) for a, s, ok in rows],
                 min_flagged, min_fail, min_lift) if lits else {"admitted": False}
    out["literals"] = {**lit, "values": list(lits)}
    confs = [(MC.confidence(a), ok) for a, s, ok in rows]
    stated = [(c, ok) for c, ok in confs if c is not None]
    out["confidence"] = {"stated": len(stated), "threshold": None}
    if rows and len(stated) >= 0.5 * len(rows):
        for th in range(90, 0, -10):
            t = _admit([(c is not None and c < th, ok) for c, ok in confs], min_flagged, max(min_fail, cmf), min_lift)
            if t["admitted"]:
                out["confidence"] = {"stated": len(stated), "threshold": th, **t}
                break
    out["doubt"] = {"giveup": bool(g["admitted"]), "conf_below": out["confidence"]["threshold"],
                    "literals": list(lits) if lit.get("admitted") else []}
    out["on"] = bool(out["doubt"]["giveup"] or out["doubt"]["conf_below"] is not None or out["doubt"]["literals"])
    return out


def metacog_root(inc_root: Path, dest: Path, doubt: dict, sig: dict | None) -> Path | None:
    """The final harness with its v13 gate taken out (verifier giveup_gate or agent loop end_giveup, replaced by what
    they wrap) and its agent loop wrapped by agent_loop/metacog. None when the result fails the static gate."""
    if not (dest / "bundle.json").exists():
        C.new_candidate(dest, inc_root, {"method": "b4", "cand": "metacog"})
        (dest / "variants" / "agent_loop").mkdir(parents=True, exist_ok=True)
        shutil.copy2(METACOG_SRC, dest / "variants" / "agent_loop" / METACOG_SRC.name)
        bundle = root_bundle_raw(inc_root)
        v = bundle.get("verifier")
        if v and v.get("name") == "giveup_gate":
            cfg = v.get("config") or {}
            bundle["verifier"] = {"name": cfg.get("base", "default"), "config": cfg.get("base_config") or {}}
        al = bundle.get("agent_loop") or {"name": "default", "config": {}}
        if al.get("name") == "end_giveup":
            cfg = al.get("config") or {}
            al = {"name": cfg.get("base", "default"), "config": cfg.get("base_config") or {}}
        bundle["agent_loop"] = {"name": "metacog", "config": {
            "base": al["name"], "base_config": al.get("config") or {}, "doubt": doubt,
            "signature": {"tool": sig["tool"], "token": sig["token"]} if sig else None,
            "diagnose": 1, "restarts": METACOG_RESTARTS}}
        (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


# ---------------------------------------------------------------- v15: leave-one-out backfitting of the final harness
def harness_layers(bundle: dict) -> list[tuple[str, int]]:
    """Every piece the pipeline added to H0 (which selects `default` in every slot), as (slot, depth): the variant
    selected in a slot is depth 0, the variant it wraps (`config.base`) depth 1, and so on; a text added to the
    system prompt (`config.extra_system`, the lessons) is (slot, -1)."""
    out = []
    for slot, sel in sorted(bundle.items()):
        if not isinstance(sel, dict):
            continue
        cfg = sel.get("config") or {}
        if cfg.get("extra_system"):
            out.append((slot, -1))
        d, cur = 0, sel
        while isinstance(cur, dict) and cur.get("name"):
            if cur["name"] != "default":
                out.append((slot, d))
            c = cur.get("config") or {}
            cur = {"name": c["base"], "config": c.get("base_config") or {}} if c.get("base") else None
            d += 1
    return out


def without_layer(bundle: dict, slot: str, depth: int) -> dict:
    """`bundle` with one piece taken out: a wrapper is replaced by what it wraps, an innermost variant by H0's
    `default`, a system-prompt text dropped. A slot left at H0's selection is removed from the bundle."""
    b = json.loads(json.dumps(bundle))
    sel = b[slot]
    if depth == -1:
        sel.setdefault("config", {}).pop("extra_system", None)
    else:
        chain = []
        cur = sel
        while isinstance(cur, dict) and cur.get("name"):
            c = dict(cur.get("config") or {})
            chain.append((cur["name"], {k: v for k, v in c.items() if k not in ("base", "base_config", "extra_system")}))
            cur = {"name": c["base"], "config": c.get("base_config") or {}} if c.get("base") else None
        keep_extra = (sel.get("config") or {}).get("extra_system")  # the lessons stay with the slot
        if depth == len(chain) - 1:
            chain[depth] = ("default", {})  # the innermost variant: H0's takes its place under the wrappers
        else:
            del chain[depth]
        node = {"name": chain[-1][0], "config": chain[-1][1]}
        for name, c in reversed(chain[:-1]):  # rebuild the wrappers around what is left
            node = {"name": name, "config": {**c, "base": node["name"], "base_config": node["config"]}}
        if keep_extra:
            node["config"] = {**node["config"], "extra_system": keep_extra}
        b[slot] = node
    if b[slot].get("name") == "default" and not (b[slot].get("config") or {}):
        del b[slot]
    return b


def layer_name(bundle: dict, slot: str, depth: int) -> str:
    if depth == -1:
        return f"{slot}:system text"
    cur = bundle[slot]
    for _ in range(depth):
        c = cur.get("config") or {}
        cur = {"name": c.get("base"), "config": c.get("base_config") or {}}
    return f"{slot}:{cur.get('name')}"


def backfit(bench, val_split, val_ids, inc_root: Path, client, ws: Path, out, cfg, rolls: int, label: str
            ) -> tuple[Path, dict]:
    """Leave-one-out backfitting: every piece of the harness must earn its place on fresh held-out runs. Each piece
    is taken out in turn (the rest kept) and run in full on the held-out tasks, against fresh runs of the harness.
    The removal that scores best is applied when it scores at least as well and, with the guard, fully solves no
    fewer runs (a piece that does not help is dropped: simpler harness on a tie). Repeated on what is left until no
    removal qualifies. Pieces merged by a selection on these tasks can have won it by chance; this undoes that.
    v17: the removals race (`race`): a removal that falls behind is cut after a roll, and the removals of one roll
    run side by side. v19c (B4_FP_GATE): a removal that changes none of the harness's saved held-out runs is not raced
    and the piece is kept (marked inert): no evidence there, no change; its race would measure noise only."""
    blog: dict = {"passes": []}
    while True:
        bundle = root_bundle_raw(inc_root)
        layers = harness_layers(bundle)
        if not layers:
            break
        p = {"harness": Path(inc_root).name, "without": []}
        cont = []  # (piece name, root without it)
        for slot, depth in layers:
            nb = without_layer(bundle, slot, depth)
            tag = f"{slot}{depth if depth >= 0 else 's'}"
            dest = ws / "roots" / f"prune_{tag}_on_{C.tree_hash(Path(inc_root))[:8]}_{_lid(json.dumps(bundle, sort_keys=True))}"
            if not (dest / "bundle.json").exists() or json.loads((dest / "bundle.json").read_text()) != nb:
                C.new_candidate(dest, inc_root, {"method": "b4", "cand": f"prune:{tag}"})
                (dest / "bundle.json").write_text(json.dumps(nb, indent=1), encoding="utf-8")
            if not C.static_gate(dest)[0]:
                p["without"].append({"piece": layer_name(bundle, slot, depth), "skipped": "fails the static gate"})
                continue
            cont.append((layer_name(bundle, slot, depth), dest))
        if cont and FP_GATE and FP_PRUNE:  # v19c: a piece whose removal changes no saved held-out run is inert there: kept, not raced
            kept, fp = fp_gate(bench, val_split, val_ids, [({"id": n}, {"root": d}, 0) for n, d in cont], inc_root,
                               client, out, cfg, srcs=val_saved(out, inc_root, val_split, val_ids))
            p["footprint"] = fp
            for n, d in cont:
                if not (fp.get(n) or {}).get("raced", True):
                    p["without"].append({"piece": n, "inert": True})
            cont = [(b[0]["id"], b[1]["root"]) for b in kept]
            if not cont:
                blog["passes"].append(p)
                print(f"  [b4 {bench}] backfit: {json.dumps(p, default=str)[:1200]}", flush=True)
                break
        # v17: the removals race (successive halving, run side by side); one whose removal is cut early is a piece
        # that clearly helps. Without B4_RACE every removal runs every roll, as in v15.
        rr = race(bench, val_split, val_ids, [(f"prune:{n}", d) for n, d in cont], client, out, cfg, rolls,
                  ref=(f"{label}:fresh", inc_root))
        rs, ro, rn = rr["ref"][rolls]
        p["fresh"] = {"score": round(rs, 4), "solve": round(ro, 4), "n": rn}
        best = None
        for name, dest in cont:
            x = rr["rows"][f"prune:{name}"]
            row = {"piece": name, "score": x["score"], "solve": x["solve"], "n": x["n"]}
            if x["out_at"]:
                row["raced_out"] = x["out_at"]
            p["without"].append(row)
            if not x["out_at"] and x["score"] >= rs and not (X.BAKE_GUARD and x["solve"] < ro) and (
                    best is None or x["score"] > best[0]):
                best = (x["score"], dest, name)
        blog["passes"].append(p)
        print(f"  [b4 {bench}] backfit: {json.dumps(p, default=str)[:1200]}", flush=True)
        if best is None:
            break
        p["dropped"] = best[2]
        inc_root = best[1]
    return inc_root, blog


# ---------------------------------------------------------------- v15: residual signature boosting (b4_signatures.py)
def sig_infos(recs: list[dict], fin: str | None, sig: dict | None, srows) -> list[dict]:
    """What the signature miner reads of each saved run (outcome, step rows, the commit's words)."""
    out = []
    for r in recs:
        try:
            ev = V.load_events(r["trajectory_path"])
        except (OSError, ValueError):
            continue
        out.append(S.run_info(r, ev, srows(r["trajectory_path"]), lambda st: _ends_with(st, fin, sig)))
    return out


def sig_excerpts(sg: dict, recs: list[dict], n: int = 3, max_chars: int = 9000) -> str:
    """Raw ends of flagged failed runs (one per task, up to `n`), each followed by a successful run of the same task
    when one exists: what the agent did where the signature held, and what it did when it got the task right."""
    by = {x["trajectory_path"]: x for x in recs}
    fails, seen = [], set()
    for p in sg["runs"]:
        x = by.get(p)
        if x is not None and not x["success"] and x["task_id"] not in seen:
            fails.append(x)
            seen.add(x["task_id"])
    out = []
    for i, x in enumerate(fails[:n]):
        out.append(f"### Failed run {i + 1} (the signature holds)\n" + raw_excerpt(x["trajectory_path"]))
        ok = next((y for y in recs if y["task_id"] == x["task_id"] and y["success"]), None)
        if ok is not None:
            out.append(f"### A successful run of the same task\n" + raw_excerpt(ok["trajectory_path"]))
    return _cut("\n\n".join(out), max_chars)


CONFINE_NOTE = """

The pipeline measures where the built code acts: it replays the saved runs under it and finds on each the first
model request or executed action that changes. The response must change nothing on runs where the situation it
responds to never holds, and nothing on any run before that situation first holds; code that acts elsewhere is
sent back. Choose a slot and a mechanism that can act from that moment on and stay idle before it."""

PORTFOLIO = """

A portfolio of responses to this signature is being built; the responses are compared on held-out runs, so one
more that works like an earlier one adds nothing. Responses designed so far:
{prior}
Design a response that works differently from each of them: in another slot or with another kind of edit, or acting
at another moment of the run (for example earlier, while the situation that leads to the signature builds up)."""

# I-21: a signature seen only on the call that ends the run leaves no earlier moment to act at; asking for one made
# 2 of 3 portfolio designs dead code (they waited for the signature, then let the run end).
PORTFOLIO_END = """

A portfolio of responses to this signature is being built; the responses are compared on held-out runs, so one
more that works like an earlier one adds nothing. Responses designed so far:
{prior}
Design a response that works differently from each of them. The signature can be seen only on the call that ends the
run, so this response too acts at that call (see "Where an edit can act on it" above): it can differ in what happens
at that call (whether the call runs, what the agent receives) and in what changes after it (another slot or another
kind of edit)."""


def portfolio_note(sg: dict, prior) -> str:
    """The portfolio paragraph of a design prompt: other responses to the same signature, which this one must differ
    from, within the moments the signature leaves to act at (I-21)."""
    if not prior:
        return ""
    form = PORTFOLIO_END if ending_sig(sg) else PORTFOLIO
    return form.format(prior="\n".join(f"- slot {c['slot']}, {c['edit_type']}: {c['mechanism'][:400]}" for c in prior))


def ending_sig(sg: dict) -> bool:
    """A signature tested on the call that ends the run (its code reads that call's arguments)."""
    return bool(sg.get("code")) and sg.get("family") in END_FAMILIES


def sig_design(client, bench: str, sg: dict, cid: str, inc_root: Path, recs: list[dict], ws: Path,
               srows, pool: list[dict] | None = None, prior: list[dict] = (), held: list[dict] | None = None) -> dict:
    """One LLM call: the response to a verified failure signature, as a candidate the core loop can build.
    `recs`: the current harness's training runs; `pool`: the runs the signature was mined on, when they span the
    lineage (excerpts come from them); `prior` (v17): responses already designed for this signature, which this
    one must differ from. `held` (I-24, B4_WHEN_COST): the current harness's saved held-out runs, on which a
    measured precondition's verification cost is measured. Raises ValueError when the answer is unusable."""
    src = pool or recs
    source = ("of the current harness and of the harnesses it was built from, back to the starting one"
              if pool else "all of the CURRENT harness")
    dec = sg.get("family") == "decisive"
    orc = sg.get("family") == "oracle"  # I-17: states located with the training references
    need_when = (dec or orc) and MCV_WHEN and srows is not None  # v18c: a measured precondition for the moment
    if dec:  # v18: contrast pairs from resampling; each design reads other pairs
        cs = sg["cases"]
        off = (len(prior) * MCV_PAIRS) % max(1, len(cs))
        prompt = decisive_prompt(sg, C.tree_text(inc_root, None), TOOLS_SEEN, EDIT_TYPES, SLOTS,
                                 decisive_pairs(cs[off:] + cs[:off], srows=srows if need_when else None),
                                 facts=step_facts(recs, srows) if need_when else "")
    elif orc:  # cross-fitting (A-0024): states of half the training tasks shown, the other half checks `when`
        shown, cs = O.halves(sg["cases"])
        if not shown or not cs:
            shown = cs = sg["cases"]
        off = (len(prior) * MCV_PAIRS) % max(1, len(shown))
        pairs = oracle_pairs(shown[off:] + shown[:off], srows=srows if need_when else None)
        if not pairs:
            raise ValueError("no oracle state could be shown without a document id or title")
        prompt = oracle_prompt(sg, bench, C.tree_text(inc_root, None), TOOLS_SEEN, EDIT_TYPES, SLOTS, pairs,
                               facts=step_facts(recs, srows) if need_when else "")
    else:
        prompt = S.design_prompt(sg, len(src), sum(not x["success"] for x in src), sig_excerpts(sg, src),
                                 C.tree_text(inc_root, None), TOOLS_SEEN, EDIT_TYPES, SLOTS, when_defs(sg.get("when")),
                                 source=source)
    prompt += portfolio_note(sg, prior)
    if CONFINE and (not dec or need_when):  # B4_CONFINE: how the build of the design will be measured
        prompt += CONFINE_NOTE
    pa_at = None
    if PA.ON and PA.AT == "design":  # I-29 pilot (A-0074): prior art in the design prompt, before a mechanism exists
        on = PA.arm(cid)
        q, fb = PA.query(None, "designer", client, prompt) if on else ("", False)
        items = PA.retrieve(q, bench=bench) if on and q else []
        prompt += PA.DESIGN_TIME.format(items=PA.render(items)) if items else PA.DESIGN_TIME_NONE
        pa_at = {"arm": on, "at": "design", "query": q[:300], **({"query_fallback": True} if fb else {}), "items": items}
    (ws / f"{cid}_design_prompt.txt").write_text(prompt, encoding="utf-8")
    oprompt = {"sha": hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16], "ids_masked": prompt.count("<id>"),
                   "titles_masked": prompt.count("<title>")} if orc else None  # A-0026: the log can check the prompt
    tg = "mcvdesign" if dec else "oracledesign" if orc else "sigdesign"
    msgs = [{"role": "user", "content": prompt}]
    kept, wcost = None, None  # I-24: an answer whose precondition was measured right but costs too much to judge
    for t in range(MCV_WHEN_TRIES if need_when else 1):
        resp = client.chat(msgs, tag=f"b4:{bench}:{tg}{'_alt' if prior else ''}", max_tokens=4000,
                           fallback_no_reasoning=True)
        (ws / f"{cid}_design_reply{'' if not t else t}.txt").write_text(resp.content or "", encoding="utf-8")
        d = extract_json(resp.content or "", key="mechanism")
        if not isinstance(d, dict):
            raise ValueError("no JSON object with a mechanism")
        if not need_when:
            break
        bad = decisive_when_issue(str(d.get("when") or "").strip(), cs, recs, srows, held_out=orc)
        if bad is None and WHEN_COST and held:
            wcost = when_cost(str(d.get("when") or "").strip(), held, srows)
            bad = when_cost_issue(str(d.get("when") or "").strip(), wcost)
            if bad is not None:
                kept = (d, wcost)
        if bad is None:
            break
        msgs += [{"role": "assistant", "content": resp.content or ""},
                 {"role": "user", "content": bad + " Answer again with the whole JSON object."}]
    else:
        if kept is None:
            raise ValueError(f"no measured precondition for the {'oracle' if orc else 'decisive'} states: {bad}")
        d, wcost = kept
    pa = None
    if pa_at is not None:  # AT=design: what the design says it used of what it was shown
        items = pa_at.pop("items")
        shown = [it["id"] for it in items]
        pa = {**pa_at, "revised": False, "shown": shown,
              "used": [i for i in (d.get("prior_art") or []) if isinstance(i, str) and i in shown],
              "sources": [{k: it[k] for k in ("id", "repo", "path", "name", "licence")} for it in items]}
    elif PA.ON:  # I-29: prior art retrieved for the proposed mechanism; the designer may revise the design toward it
        on = PA.arm(cid)
        q, fb = PA.query(d, PA.QUERY, client, prompt) if on else ("", False)
        items = PA.retrieve(q, bench=bench) if on and q else []
        kw = PA.KEEP_WHEN if need_when else ""
        # B-0070: a design of the other arm (or one with nothing retrieved) gets the same second call without the code
        ask = PA.DESIGN.format(items=PA.render(items), keep_when=kw) if items else PA.SECOND_LOOK.format(keep_when=kw)
        m2 = msgs[:1] + [{"role": "assistant", "content": json.dumps(d, ensure_ascii=False)},
                         {"role": "user", "content": ask}]
        r2 = client.chat(m2, tag=f"b4:{bench}:{tg}_{'prior' if items else 'second'}", max_tokens=4000,
                         fallback_no_reasoning=True)
        (ws / f"{cid}_design_{'prior' if items else 'second'}.txt").write_text(r2.content or "", encoding="utf-8")
        d2 = extract_json(r2.content or "", key="mechanism")
        shown = [it["id"] for it in items]
        used = []
        if isinstance(d2, dict):
            used = [i for i in (d2.get("prior_art") or []) if isinstance(i, str) and i in shown]
            if need_when:  # the measured precondition stays as measured
                d2["when"] = d.get("when")
            d = d2
        pa = {"arm": on, "revised": isinstance(d2, dict), "shown": shown, "used": used,
              **({"query": q[:300]} if PA.QUERY != "full" else {}), **({"query_fallback": True} if fb else {}),
              "sources": [{k: it[k] for k in ("id", "repo", "path", "name", "licence")} for it in items]}
    slot = str(d.get("slot") or "").strip()
    kind = norm_kind(d.get("edit_type")) or "control"
    if kind in ("composite tool", "harness tool"):
        slot = "agent_loop"
    if slot not in SLOTS:
        raise ValueError(f"slot {slot!r} is not one of {SLOTS}")
    for k in ("hypothesis", "mechanism"):
        if len(str(d.get(k) or "").strip()) < 20:
            raise ValueError(f"{k} is missing")
    name = re.sub(r"[^a-z0-9_]", "_", str(d.get("name") or "").strip().lower())[:24].strip("_") or "response"
    cand = {"id": cid, "name": name, "slot": slot, "vname": f"{cid}_{name}", "edit_type": kind,
            "hypothesis": str(d["hypothesis"]).strip()[:600], "mechanism": str(d["mechanism"]).strip()[:900],
            "behaviour": "the share of runs where the failure signature holds that end in failure",
            "direction": "down", "when": (str(d.get("when") or "").strip() if need_when else sg.get("when") or ""),
            "failure_mode": sg["text"][:80],
            "sig_block": S.sig_block(sg) if not (dec or orc) else
            ("the edit responds to decisive states the pipeline measured by resampling failed training runs: from "
             "such a state a resample of the agent succeeded while the run as it went failed. The component acts at "
             "the moment the mechanism describes" if dec else
             "the edit responds to states the pipeline located in failed training runs with each task's reference, "
             "which no harness can read: " + sg["text"] + ". The component cannot test for the reference; it acts "
             "at the moment the mechanism describes")
            + (f": where `{d['when']}` holds, with\n{when_defs(d['when'])}\n" if need_when else ".\n")}
    if pa is None and PA.ALT:
        pa = {"arm": False}  # the other arm of the paired comparison (B-0068)
    if pa is not None:
        cand["prior_art"], cand["bench"] = pa, bench
    if orc:
        cand["oracle"], cand["oracle_prompt"] = True, oprompt
    if ending_sig(sg):  # I-21: where the build is told it can act; the reaction of a guarded build does not re-test it
        cand["ending_sig"], cand["guard_sig_block"] = True, S.sig_block(sg, guarded=True)
    st = sg.get("stats") or {}
    if {"flagged", "tasks", "fail_flagged", "fail_plain"} <= set(st):  # the critic reads the trigger as measured
        cand["trigger_note"] = (f"measured on {len(src)} training runs: it holds in {st['flagged']} runs of "
                                f"{st['tasks']} tasks; {st['fail_flagged']:.0%} of those failed, against "
                                f"{st['fail_plain']:.0%} of the other runs")
    if cand["when"]:
        cand["when_obs"] = when(compile_when(cand["when"]), recs, srows)
    if wcost is not None:
        cand["when_cost"] = {**wcost, "tries": t + 1}
    return cand


def when_cost(expr: str, held: list[dict], srows) -> dict:
    """I-24: what judging an edit that acts where `expr` holds would cost on the saved held-out runs `held`: the runs
    where it holds, the share of each run left from the first call where it holds, and FEC's cost from there
    (b4_fec.fec_cost: FEC_K forks and one resample of each touched run), against the race it would replace."""
    code, pos = compile_when(expr), []
    for x in held:
        rows = srows(x["trajectory_path"])
        for i, f in enumerate(rows):
            try:
                hit = eval(code, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs})  # noqa: S307 - whitelisted AST
            except Exception:
                hit = False
            if hit:
                pos.append(i / max(1, len(rows)))
                break
    pos.sort()
    rem = sum(max(0.0, 1.0 - q) for q in pos)
    nv = len({x.get("task_id") for x in held}) or 1
    return {"runs": len(pos), "n": len(held), "median_position": round(pos[len(pos) // 2], 2) if pos else None,
            "cost": F.fec_cost({"remaining": rem}, FEC_K), "cap": FEC_BUDGET * RACE_ROLLS * nv if FEC_BUDGET > 0
            else FEC_SHARE * len(held) * (FEC_K + 1), "per_run": round(rem / len(pos), 3) if pos else 0.0}


def when_cost_issue(expr: str, w: dict) -> str | None:
    """I-24: what to tell the designer when an edit acting where `expr` holds could not be judged footprint-exactly
    (None: it can). Says where the precondition holds and what that costs, not what to do there."""
    if not w["runs"] or w["cost"] <= w["cap"]:
        return None
    fit = int(w["cap"] / ((FEC_K + 1) * max(w["per_run"], 1e-6)))
    return (f"`when` = `{expr}` holds in {w['runs']} of {w['n']} saved held-out runs of the current harness, first "
            f"at a median {w['median_position']:.0%} of the run. An edit that acts where it holds changes those runs "
            f"from that point on; judging it by forking them there costs about {w['cost']:.0f} full runs, more than "
            f"the {w['cap']:.0f} a fresh comparison costs, so it would be compared on fresh runs only, where an "
            f"effect of a few runs is not seen. The decisive states are a few states of failed runs: state the "
            f"situation they share that few other states have (the features at each state are shown above), so "
            f"that `when` holds in about {fit} of the {w['n']} runs or fewer, and still at the decisive states.")


def decisive_when_issue(expr: str, cases: list[dict], recs: list[dict], srows, held_out: bool = False) -> str | None:
    """v18c: what is wrong with a decisive design's precondition, as measured (None: it holds in the decisive window
    of at least MCV_WHEN_HIT of the cases and on enough saved runs). `held_out` (I-17): the cases are states of other
    training tasks than those shown (cross-fitting), said so in the message."""
    if not expr:
        return "`when` is missing: the step-level expression of the moment the edit acts."
    try:
        hits = decisive_hits(expr, cases, srows)
    except ValueError as e:
        return f"`when` could not be evaluated: {e}."
    need = max(1, math.ceil(MCV_WHEN_HIT * len(cases)))
    if hits < need and held_out:
        return (f"`when` = `{expr}` holds at the state or at the call right after it in {hits} of {len(cases)} such "
                f"states of other training tasks (not shown); it must hold in at least {need}. State the situation "
                f"those states share (the features at each state are shown above).")
    if hits < need:
        return (f"`when` = `{expr}` holds between the state and the next resampled point in {hits} of {len(cases)} "
                f"decisive states the pipeline measured; it must hold in at least {need}. State the situation those "
                f"states share (the features at each state are shown above).")
    try:
        check_when({"when": expr}, recs, srows)
    except ValueError as e:
        return f"`when` was measured: {e}."
    return None


def fp_replay(bench, val_split, srcs: list[dict], root: Path, inc_root: Path, client, cfg) -> list[dict]:
    """The dry replay of a design on saved held-out runs of the current harness (no model call)."""
    return D.run_diff(bench, val_split, srcs, root, inc_root, client, f"{B.TAG}_{bench}_{Path(root).name}_fpval", None,
                      ref_cache(bench, inc_root), dry=True, workers=cfg["workers"])


def fp_gate(bench, val_split, val_ids, built: list, inc_root: Path, client, out, cfg, srcs: list | None = None,
            drys: dict | None = None) -> tuple[list, dict]:
    """v19c: replay each design dry on the current harness's saved held-out runs (each run once). Keep a design when it
    changes at least one of them, or when fewer than FP_COVER of them replay faithfully (its effect there is not
    known); drop it otherwise. Returns (kept, {design id: footprint}). `srcs`: those runs, when the caller has them
    (val_saved); `drys`, when given, receives {design id: dry-replay records} (B4_FEC judges on the same replays)."""
    if srcs is None:
        seen, srcs = set(), []
        for x in NC.saved_runs(out, inc_root, val_split, val_ids):
            p = x.get("trajectory_path")
            if p and p not in seen and Path(p).exists():
                seen.add(p)
                srcs.append(x)
    if not srcs:
        return built, {"saved_runs": 0}
    keep, log = [], {"saved_runs": len(srcs)}
    for b in built:
        root = Path(b[1]["root"])
        dry = fp_replay(bench, val_split, srcs, root, inc_root, client, cfg)
        if drys is not None:
            drys[b[0]["id"]] = dry
        ok = [x for x in dry if not x.get("unfaithful") and not x.get("error")]
        hit = sum(1 for x in ok if x.get("branched"))
        cover = len(ok) / len(dry) if dry else 0.0
        drop = hit == 0 and cover >= FP_COVER
        log[b[0]["id"]] = {"touched": hit, "faithful": len(ok), "coverage": round(cover, 3),
                           "share": round(hit / len(ok), 3) if ok else 0.0, "raced": not drop,
                           **({"rate_bound": round(3 / len(ok), 3)} if drop else {})}  # rule of three, 95%
        if not drop:
            keep.append(b)
    return keep, log


def sig_screen(bench, split, cand: dict, got: dict, inc_root: Path, rtr: list[dict], sg: dict, client, out,
               cfg) -> dict:
    """Counterfactual screen of a response (B4 v17), before any held-out run: forks of the current harness's
    training runs the response changes (from the build's dry replay), up to B4_SIG_SCREEN of them: two thirds failed
    runs (those the signature flags first), one third successful runs (where it can only do harm). It passes when
    the forks turn more failures into successes than successes into failures."""
    touched = [x for x, d in zip(rtr, got["dry"]) if d.get("branched")]
    flagged = set(sg.get("runs") or [])
    rng = random.Random(cand["id"])
    fails, goods = [x for x in touched if not x["success"]], [x for x in touched if x["success"]]
    rng.shuffle(fails), rng.shuffle(goods)
    fails.sort(key=lambda x: x["trajectory_path"] not in flagged)  # stable: the shuffle breaks ties
    if SCREEN_CTRL and SCREEN_STRATA:  # v19b: proportional allocation over three strata
        strata = {"flagged": [x for x in fails if x["trajectory_path"] in flagged],
                  "failed": [x for x in fails if x["trajectory_path"] not in flagged], "solved": goods}
        alloc = allocate({k: len(v) for k, v in strata.items()}, SIG_SCREEN)
        picked = {k: v[:alloc[k]] for k, v in strata.items()}
        srcs = [x for v in picked.values() for x in v]
        n_fail, n_ok = alloc["flagged"] + alloc["failed"], alloc["solved"]
        label = {x["trajectory_path"]: k for k, v in picked.items() for x in v}
        sizes = {k: len(v) for k, v in strata.items()}
    else:
        n_fail = min(len(fails), SIG_SCREEN - min(len(goods), SIG_SCREEN // 3))
        n_ok = min(len(goods), SIG_SCREEN - n_fail)
        srcs = fails[:n_fail] + goods[:n_ok]
        label = {x["trajectory_path"]: "solved" if x["success"] else "failed" for x in srcs}
        sizes = {"failed": len(fails), "solved": len(goods)}
    recs = D.run_diff(bench, split, srcs, got["root"], inc_root, client, f"{B.TAG}_{bench}_{Path(got['root']).name}",
                      out, ref_cache(bench, inc_root), k=0, workers=cfg["workers"],
                      label={"method": "b4", "phase": "sig_screen", "cand": cand["id"]}) if srcs else []
    t = otally(recs)
    row = {"forks": len(srcs), "failed": n_fail, "solved": n_ok, "W": t["W"], "L": t["L"], "net": t["W"] - t["L"],
           "pass": t["W"] > t["L"]}
    if not SCREEN_CTRL or not recs:
        return row
    ctrl = screen_controls(bench, split, cand, recs, srcs, inc_root, client, out, cfg)
    est = controlled_effect(recs, ctrl, sizes, label)
    return {**row, "raw": {"W": t["W"], "L": t["L"]}, **est, "pass": est["delta"] + SCREEN_Z * est["se"] > X.EPS}


def allocate(sizes: dict, n: int, floor: int = 2) -> dict:
    """v19b: forks per stratum, `n` in all: at least min(floor, size) for each stratum, the rest in proportion to the
    strata's sizes (largest remainder), never more than a stratum holds."""
    out = {k: min(floor, v) for k, v in sizes.items()}
    total = sum(sizes.values())
    if total <= n:
        return dict(sizes)
    while sum(out.values()) > n:  # fewer forks than floors: drop from the smallest strata
        k = min((k for k in out if out[k] > 0), key=lambda k: (sizes[k], k))
        out[k] -= 1
    left = n - sum(out.values())
    while left > 0:
        room = {k: sizes[k] - out[k] for k in sizes if sizes[k] > out[k]}
        if not room:
            break
        share = {k: left * sizes[k] / sum(sizes[j] for j in room) for k in room}
        add = {k: min(room[k], int(share[k])) for k in room}
        if not sum(add.values()):  # all shares below one fork: largest remainder first
            k = max(room, key=lambda k: (share[k], k))
            add = {k: 1}
        for k, v in add.items():
            out[k] += v
        left -= sum(add.values())
    return out


def _fork_score(x: dict) -> float:
    """Outcome of a fork, graded with B4_DENSE (as otally reads it), else binary."""
    return X.score_rec(x) if X.DENSE else float(bool(x.get("success")))


def _saved_score(path: str, success: bool) -> float:
    return 1.0 if success else (X.score_path(path) if X.DENSE else 0.0)


def screen_controls(bench, split, cand: dict, recs: list[dict], srcs: list[dict], inc_root: Path, client, out,
                    cfg) -> dict:
    """B4 v19: the control arm of the screen, {saved run: control outcome}. A live, non-terminal fork is matched by the
    current harness resampled at the same agent call (v18's forced fork: saved responses up to the call, the model
    live from it). A fork that ended without a new request, or after the saved run's last response, has a certain
    control: the saved outcome. Forks with no usable control are left out."""
    by_path = {s["trajectory_path"]: s for s in srcs}
    ctrl, need = {}, []
    for x in V.distinct(recs):
        p = x["fork_of"]
        if x.get("live") and not x.get("terminal") and x.get("fork_call") is not None and p in by_path:
            need.append({**by_path[p], "fork_at": int(x["fork_call"])})
        else:
            ctrl[p] = _saved_score(p, bool(x["src_success"]))
    if need:
        got = D.run_diff(bench, split, need, inc_root, inc_root, client,
                         f"{B.TAG}_{bench}_{Path(inc_root).name}_ctl_{cand['id']}", out, ref_cache(bench, inc_root),
                         k=0, workers=cfg["workers"],
                         label={"method": "b4", "phase": "sig_screen_ctrl", "cand": cand["id"]})
        for c in got:
            if c.get("live") and not c.get("error"):
                ctrl[c["fork_of"]] = _fork_score(c)
    return ctrl


def controlled_effect(recs: list[dict], ctrl: dict, touched: dict, label: dict | None = None) -> dict:
    """B4 v19: paired fork-minus-control differences, per stratum (`label`: saved run -> stratum; by default the saved
    run failed / succeeded). A fork that did not branch changed nothing (difference 0); a fork with no control is left
    out (with B4_CTRL_BOTH the control is the mean of the resample and the saved outcome, or the saved outcome alone
    when the resample is missing). `delta` weights each stratum's mean difference by its count of touched runs (`touched`): the estimated change
    in solved training runs; `se` is its standard error (finite-population corrected; a stratum with one pair borrows
    the pooled variance)."""
    lab = (lambda x: label.get(x["fork_of"], "solved" if x["src_success"] else "failed")) if label else \
        (lambda x: "solved" if x["src_success"] else "failed")
    d = {k: [] for k in touched}
    W = L = missing = 0
    usable = {id(x) for x in V.distinct(recs)}
    for x in recs:
        if x.get("error") or x.get("unfaithful"):
            continue
        if not x.get("branched"):
            d.setdefault(lab(x), []).append(0.0)
            continue
        if id(x) not in usable:
            continue
        c = ctrl.get(x["fork_of"])
        if CTRL_BOTH:  # the saved outcome is a second draw of the control (see CTRL_BOTH)
            s = _saved_score(x["fork_of"], bool(x["src_success"]))
            c = s if c is None else (c + s) / 2
        if c is None:
            missing += 1
            continue
        v = _fork_score(x) - c
        W, L = W + (v > X.EPS), L + (v < -X.EPS)
        d.setdefault(lab(x), []).append(v)
    mean = {k: (sum(v) / len(v) if v else 0.0) for k, v in d.items()}

    def var(v, m):
        return sum((a - m) ** 2 for a in v) / (len(v) - 1) if len(v) > 1 else None
    every = [a for v in d.values() for a in v]
    pooled = var(every, sum(every) / len(every)) if len(every) > 1 else 0.0
    delta = sum(touched.get(k, 0) * mean[k] for k in d)
    se2 = 0.0
    for k, v in d.items():
        n, big = len(v), touched.get(k, 0)
        if n and big:
            s2 = var(v, mean[k])
            se2 += big * big * (pooled if s2 is None else s2) / n * max(0.0, 1 - n / big)
    return {"W": W, "L": L, "net": round(delta, 3), "delta": round(delta, 3), "se": round(se2 ** 0.5, 3),
            "missing": missing, "mean_diff": {k: round(m, 3) for k, m in mean.items()},
            "pairs": {k: len(v) for k, v in d.items()}, "touched": {k: touched.get(k, 0) for k in d}}


def agent_calls(ev: list[dict]) -> int:
    """Agent model calls of a saved run (the responses a fork can serve back)."""
    return sum(1 for e in ev if e.get("type") == "llm" and "check" not in e)


def fork_points(n: int, points=None) -> list[int]:
    """Agent calls at the relative positions `points` (default MCV_POINTS) of a run with `n` of them: at least 1
    (call 0 would be a fresh run), less than n (a resample of the last call only), no duplicates, in order."""
    return sorted({min(n - 1, max(1, round(q * n))) for q in (points or MCV_POINTS)} if n >= 2 else set())


def split_at_call(ev: list[dict], p: int) -> tuple[list[dict], list[dict]]:
    """A run's events before its p-th agent call (0-based) and from it on."""
    i = 0
    for j, e in enumerate(ev):
        if e.get("type") == "llm" and "check" not in e:
            if i == p:
                return ev[:j], ev[j:]
            i += 1
    return ev, []


def render_events(ev: list[dict], first: int | None = None, last: int | None = None, args_chars: int = 400,
                  obs_chars: int = 500) -> str:
    """Executed calls of an event list as raw_excerpt shows them (the model's text, the call, the result), the
    `first` and/or `last` of them; the omitted middle is counted."""
    steps = [e for e in ev if e.get("type") == "step"]
    keep = set(range(len(steps)))
    if first is not None or last is not None:
        keep = set(range(min(len(steps), first or 0))) | set(range(max(0, len(steps) - (last or 0)), len(steps)))
    out, said, k, gap = [], "", -1, False
    for e in ev:
        if e.get("type") == "llm" and "check" not in e:
            said = str(e.get("content") or "").strip()
        elif e.get("type") == "verifier_reject" and k in keep:
            out.append(f"    harness refused the final answer: {_cut(str(e.get('feedback') or ''), 200)}")
        elif e.get("type") == "step":
            k += 1
            if k not in keep:
                if not gap:
                    out.append(f"  ... ({len(steps) - len(keep)} calls omitted) ...")
                gap, said = True, ""
                continue
            if said:
                out.append(f"    model: {_cut(said, 300)}")
                said = ""
            args = json.dumps(e.get("args"), ensure_ascii=False, default=str)
            out.append(f"  [{e.get('n')}] {e.get('tool')}({_cut(args, args_chars)})\n"
                       f"      -> {_cut(str(e.get('observation') or ''), obs_chars)}")
    if said:
        out.append(f"    model (no call): {_cut(said, 300)}")
    return "\n".join(out) if out else "  (no executed call)"


def mc_decisive(bench: str, split: str, rtr: list[dict], inc_root: Path, client, out, cfg, rnd: str,
                known: list[dict] | None = None) -> dict:
    """B4 v18: resample failed runs of the current harness at fork_points (MCV_K each, the same harness) and find,
    per run, the last point from which a resample succeeds. {"cases": [...], "stats": {...}}; a case holds the failed
    run, the agent call p of that point, V(p) and V at the next point (0 at the run's end), and the trajectory of a
    successful resample from p. Cases are ordered by the drop V(p) - V(next): where the run lost the most.
    v18b: with MCV_SOLVED only runs of tasks solved by some run in `known` (default `rtr`) are resampled, and a run
    with V = 0 at every point is resampled once more at the early point MCV_EARLY."""
    solved = {x["task_id"] for x in (known or rtr) if x["success"]}
    fails = [x for x in rtr if not x["success"] and (not MCV_SOLVED or x["task_id"] in solved)]
    random.Random(f"mcv{rnd}").shuffle(fails)
    seen, pick = set(), []
    for x in fails:  # one run per task first: more tasks, more kinds of failure
        if x["task_id"] not in seen:
            pick.append(x)
            seen.add(x["task_id"])
    pick += [x for x in fails if x not in pick]
    pick = pick[:MCV_RUNS]
    ncalls = {x["trajectory_path"]: agent_calls(V.load_events(x["trajectory_path"])) for x in pick}
    pts = {x["trajectory_path"]: fork_points(ncalls[x["trajectory_path"]]) for x in pick}
    tag = f"{B.TAG}_{bench}_{Path(inc_root).name}_mcv"
    forks: dict = defaultdict(lambda: defaultdict(list))  # source path -> point -> live resamples
    n_forks = 0

    def sample(jobs: list[tuple]) -> None:
        """MCV_K resamples per job (name, {path: agent call}); the tag of a point is its name."""
        nonlocal n_forks

        def one(job):
            (name, at), k = job
            srcs = [{**x, "fork_at": at[x["trajectory_path"]]} for x in pick if x["trajectory_path"] in at]
            return D.run_diff(bench, split, srcs, inc_root, inc_root, client, f"{tag}{name}", out,
                              ref_cache(bench, inc_root), k=k, workers=cfg["workers"],
                              label={"method": "b4", "phase": "mcv", "round": rnd, "point": name}) if srcs else []
        for recs in _pmap(one, [(j, k) for j in jobs for k in range(MCV_K)], 1 if bench == "appworld" else PAR):
            n_forks += len(recs)
            for r in recs:
                if r.get("live") and not r.get("error") and r.get("fork_call") is not None:
                    forks[r["fork_of"]][r["fork_call"]].append(r)

    sample([(j, {x["trajectory_path"]: pts[x["trajectory_path"]][j] for x in pick
                 if len(pts[x["trajectory_path"]]) > j}) for j in range(len(MCV_POINTS))])

    def value(path) -> dict:
        return {p: sum(bool(r["success"]) for r in rs) / len(rs) for p, rs in sorted(forks[path].items()) if rs}

    early = {}
    if MCV_EARLY > 0:  # v18b: no point gave a success: the run may have gone wrong before the first point
        for x in pick:
            path, v = x["trajectory_path"], value(x["trajectory_path"])
            e = fork_points(ncalls[path], (MCV_EARLY,))
            if v and not any(v.values()) and e and e[0] < min(v):
                early[path] = e[0]
        if early:
            sample([("e", early)])
    cases, vals = [], defaultdict(list)
    for x in pick:
        path = x["trajectory_path"]
        v = value(path)
        for j, p in enumerate(pts[path]):
            if p in v:
                vals[f"{MCV_POINTS[j]:.2f}"].append(v[p])
        if path in early and early[path] in v:
            vals[f"{MCV_EARLY:.2f}"].append(v[early[path]])
        good = [p for p in v if v[p] > 0]
        if not good:
            continue
        p = good[-1]
        later = [q for q in v if q > p]
        ok = next(r for r in forks[path][p] if r["success"])
        cases.append({"src": x, "at": p, "v": round(v[p], 3), "v_next": round(v[later[0]], 3) if later else 0.0,
                      "next_at": later[0] if later else None, "ok": ok["trajectory_path"], "n_calls": ncalls[path]})
    cases.sort(key=lambda c: (-(c["v"] - c["v_next"]), c["src"]["trajectory_path"]))
    stats = {"runs": len(pick), "eligible": len(fails), "forks": n_forks,
             "live": sum(len(v) for d in forks.values() for v in d.values()), "early": len(early),
             "cases": len(cases),
             "v_by_point": {q: round(sum(v) / len(v), 3) for q, v in sorted(vals.items()) if v},
             "at_frac": [round(c["at"] / max(1, c["n_calls"]), 2) for c in cases]}
    return {"cases": cases, "stats": stats}


def decisive_sig(dec: dict) -> dict:
    """The decisive cases as a localisation source of the signature stage (family "decisive"): no condition code;
    the flagged runs are the failed runs with a decisive case (the screen forks them first)."""
    st = dec["stats"]
    text = (f"decisive states: in {st['cases']} of {st['runs']} resampled failed training runs, the agent resampled "
            f"from a state of the run itself succeeded at least once, though the run as it went failed")
    return {"family": "decisive", "text": text, "runs": [c["src"]["trajectory_path"] for c in dec["cases"]],
            "cases": dec["cases"], "stats": st, "score": st["cases"], "code": None, "when": None}


DECISIVE = """You improve the harness of an LLM agent (the code around the model: its loop, tools, context, checks). The
agent model is fixed. The pipeline resampled failed training runs of the CURRENT harness from states they passed
through (the same harness and model; the run's own history up to that point, then the model called again). From
the states below the agent CAN still succeed: a resample from exactly that state succeeded, while the run as it
went on from there failed. Same state, two futures. What the harness lets the model see, do or check from there
on decides which future happens more often.

Measured on {runs} failed runs resampled at {points} of each run ({k} resamples per point): {cases} runs had such a
state. Share of resamples that succeeded, by position in the run: {v_by_point}.

{pairs}

## The current harness
{tree}
Tools the model is offered: {tools}

## Kinds of edit
{edit_types}

## Your task
Compare the two continuations of each state. Find what the successful ones did that the failed ones did not (or the
reverse), as a pattern that recurs across states, and design ONE edit of ONE slot ({slots}) that makes runs in such a
state more likely to go the successful way. The edit must act at a moment the component can recognise on the running
trajectory (say exactly how it recognises it), it is general (no task text, entities or answers), and it adds no
standing advice to the prompt.
{when_block}Answer with one JSON object:
{{"name": "<short_snake_case>", "slot": "<one of {slots}>", "edit_type": "<one kind of edit above>",{when_field}
  "hypothesis": "<what differs between the two futures and why the edit makes the successful one more likely>",
  "mechanism": "<exactly what the component does: when it acts (how it recognises the moment), what it changes, what the model sees>"}}"""
DECISIVE_WHEN = """
`when` is the moment the edit acts: ONE expression that is true or false at ONE executed tool call of a run, from
these step-level features (arithmetic, comparisons, and / or / not, min / max / abs):
{step_features}
How often each holds on the saved runs of the current harness:
{step_facts}
The pipeline evaluates `when` BEFORE any code is written: it must hold at a call between the state and the next
resampled point in most of the states shown (and in other such states it measured), and occur on enough saved runs.
The component must test exactly this expression on what it receives.
"""


def decisive_window(c: dict, srows) -> list[dict]:
    """Step rows of the failed run from the decisive state (the last executed call before agent call `at`) up to the
    next resampled point (or the run's end): where an edit must act to change what happened from that state."""
    ev = V.load_events(c["src"]["trajectory_path"])
    rows = srows(c["src"]["trajectory_path"])
    n0 = sum(e.get("type") == "step" for e in split_at_call(ev, c["at"])[0])
    n1 = sum(e.get("type") == "step" for e in split_at_call(ev, c["next_at"])[0]) if c.get("next_at") else len(rows)
    return rows[max(0, n0 - 1): max(n0, n1)]


def decisive_hits(expr: str, cases: list[dict], srows) -> int:
    """Decisive cases whose window holds a step where the precondition `expr` is true."""
    code = compile_when(expr)
    hits = 0
    for c in cases:
        for f in decisive_window(c, srows):
            try:
                if eval(code, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs}):  # noqa: S307 - whitelisted AST
                    hits += 1
                    break
            except Exception:
                continue
    return hits


def _state_view(c: dict, srows) -> str:
    w = decisive_window(c, srows) if srows else []
    if not w:
        return ""
    f = w[0]
    return ("Step-level features at the state: "
            + ", ".join(f"{k}={round(v, 2) if isinstance(v, float) else v}" for k, v in f.items()
                        if k in STEP_FEATURES and v not in (0, None, False)) + "\n")


def decisive_pairs(cases: list[dict], n: int = MCV_PAIRS, max_chars: int = 15000, srows=None) -> str:
    """Contrast pairs for the design prompt: the shared history (its last calls), the failed continuation, and a
    successful resample from the same state (its first calls and its end). With `srows`, the step-level features at
    the state too (what a `when` can test there)."""
    out = []
    for i, c in enumerate(cases[:n]):
        ev = V.load_events(c["src"]["trajectory_path"])
        pre, bad = split_at_call(ev, c["at"])
        _, good = split_at_call(V.load_events(c["ok"]), c["at"])
        out.append(f"### State {i + 1}: after {sum(e.get('type') == 'step' for e in pre)} executed calls "
                   f"(resamples from here succeeded {c['v']:.0%}; from the next resampled point {c['v_next']:.0%})\n"
                   + _state_view(c, srows) +
                   f"History up to the state (its last calls):\n{render_events(pre, last=3)}\n"
                   f"Continuation A, as the run went on (FAILED):\n{render_events(bad, first=6, last=3)}\n"
                   f"Continuation B, a resample from the same state (SUCCEEDED):\n{render_events(good, first=6, last=3)}")
    return _cut("\n\n".join(out), max_chars)


def decisive_prompt(sg: dict, tree: str, tools, edit_types: str, slots, pairs: str, facts: str = "") -> str:
    st = sg["stats"]
    wb = DECISIVE_WHEN.format(step_features="\n".join(f"  {k}: {v}" for k, v in STEP_FEATURES.items()),
                              step_facts=facts) if facts else ""
    return DECISIVE.format(runs=st["runs"], points=", ".join(f"{q:.0%}" for q in MCV_POINTS), k=MCV_K,
                           cases=st["cases"], v_by_point=st["v_by_point"], pairs=pairs, tree=tree,
                           tools=", ".join(sorted(t for t in tools if t)), edit_types=edit_types,
                           slots=", ".join(slots), when_block=wb, when_field=WHEN_FIELD if facts else "")


# ---------------------------------------------------------------- I-17 ORACLE: states located with the references
ORACLE_GATE: dict = {}  # {"refs": training references, "seen": ids and titles of the runs' results}: never logged

ORACLE_DESIGN = """You improve the harness of an LLM agent (the code around the model: its loop, tools, context, checks). The
agent model is fixed. Each training task has a reference that no harness can read: {reference}. The pipeline aligned
failed training runs of the CURRENT harness with their references and found the step where each went wrong. A
component cannot see a reference and must not try to: it can only recognise a situation on the running trajectory.

Measured on {runs} training runs of the current harness:
{calibration}
What went wrong in the {labelled} failed runs:
{profile}

The states below come from failed runs of some of the training tasks (document ids and titles are masked). At each
state the run could still have gone the right way.

{pairs}

## The current harness
{tree}
Tools the model is offered: {tools}

## Kinds of edit
{edit_types}

## Your task
Find what the runs have in common at these states, and design ONE edit of ONE slot ({slots}) that makes a run in such a
state more likely to make the progress it missed. The edit must act at a moment the component can recognise on the
running trajectory (say exactly how it recognises it), it is general (no task text, entities, document ids, titles or
answers), and it adds no standing advice to the prompt.
{when_block}Answer with one JSON object:
{{"name": "<short_snake_case>", "slot": "<one of {slots}>", "edit_type": "<one kind of edit above>",{when_field}
  "hypothesis": "<what the runs miss at these states and why the edit makes that progress more likely>",
  "mechanism": "<exactly what the component does: when it acts (how it recognises the moment), what it changes, what the model sees>"}}"""
ORACLE_WHEN = """
`when` is the moment the edit acts: ONE expression that is true or false at ONE executed tool call of a run, from
these step-level features (arithmetic, comparisons, and / or / not, min / max / abs):
{step_features}
How often each holds on the saved runs of the current harness:
{step_facts}
The pipeline evaluates `when` BEFORE any code is written, on such states of OTHER training tasks (not shown): it must
hold at the state or at the call right after it in most of them, and occur on enough saved runs. The component must
test exactly this expression on what it receives.
"""


def oracle_pairs(cases: list[dict], n: int = MCV_PAIRS, max_chars: int = 20000, srows=None) -> str:
    """Located states for the design prompt: the history up to the state (its last calls), what the pipeline found
    there (O.STATE: a rank, never a document), and how the run went on. Document ids and titles are masked (O.mask);
    a state whose text still shows one (O.text_leaks) is not shown."""
    refs, seen = ORACLE_GATE.get("refs") or {}, ORACLE_GATE.get("seen")
    out = []
    for c in cases:
        if len(out) >= n:
            break
        pre, post = split_at_call(V.load_events(c["src"]["trajectory_path"]), c["at"])
        txt = O.mask(f"### State {len(out) + 1}: after {sum(e.get('type') == 'step' for e in pre)} executed calls of a "
                     f"failed run\n" + _state_view(c, srows) +
                     f"History up to the state (its last calls):\n{render_events(pre, last=3)}\n"
                     + O.STATE[c["category"]].format(rank=c.get("rank") or "?") + "\n"
                     f"How the run went on from there (FAILED):\n{render_events(post, first=4, last=2)}", refs, seen)
        if not O.text_leaks(txt, refs, seen):
            out.append(txt)
    return _cut("\n\n".join(out), max_chars) if out else ""


def oracle_prompt(sg: dict, bench: str, tree: str, tools, edit_types: str, slots, pairs: str, facts: str = "") -> str:
    st, prof = sg["stats"], sg.get("profile") or {}
    wb = ORACLE_WHEN.format(step_features="\n".join(f"  {k}: {v}" for k, v in STEP_FEATURES.items()),
                            step_facts=facts) if facts else ""
    lines = "\n".join(f"- {v}: {O.CATEGORIES[bench][k]}" for k, v in
                      sorted((prof.get("categories") or {}).items(), key=lambda kv: -kv[1]))
    return ORACLE_DESIGN.format(reference=O.REFERENCE.get(bench, "its expected outcome"), runs=st["runs"],
                                calibration=O.calibration_text(sg.get("calibration")), labelled=prof.get("labelled", 0),
                                profile=lines, pairs=pairs, tree=tree, tools=", ".join(sorted(t for t in tools if t)),
                                edit_types=edit_types, slots=", ".join(slots), when_block=wb,
                                when_field=WHEN_FIELD if facts else "")


def oracle_source(bench: str, tasks: dict, rtr: list[dict], pool: list[dict] | None) -> tuple[dict | None, dict]:
    """I-17: the training references locate where the current harness's failed training runs went wrong (b4_oracle):
    (the localisation source of family "oracle", or None with fewer than MCV_MIN_CASES located states; its log).
    Only training ids are read (held-out and test ids are passed as forbidden, A-0025); the references and what the
    runs' results showed stay in ORACLE_GATE, out of every candidate, log and prompt."""
    if "refs" not in ORACLE_GATE:
        forbid = [t for k in ("val", "test") if k in tasks for t in tasks[k][1]]
        ORACLE_GATE["refs"] = O.refs(bench, list(tasks["train"][1]), forbid=forbid)
    refs = ORACLE_GATE["refs"]
    ORACLE_GATE["seen"] = O.observed(pool or rtr, V.load_events)  # what any design prompt may have shown
    labs = O.labels(bench, rtr, refs, V.load_events)
    cs = O.cases(rtr, labs, V.load_events, categories=O.CATS)
    if O.PLACEBO:  # A-0026 control: the same runs, the states at random steps
        cs = O.placebo(cs, V.load_events, seed=f"placebo:{len(rtr)}:{len(cs)}")
    shown, check = O.halves(cs)
    prof = O.profile(list(labs), labs, bench)
    log = {"references": len(refs), **prof, "cases": len(cs), "shown": len(shown), "check": len(check),
           **({"placebo": True} if O.PLACEBO else {}),
           "calibration": O.calibration(bench, rtr, refs, V.load_events),
           "proxy": O.proxy_strength(bench, rtr, refs, V.load_events)}
    if len(cs) < MCV_MIN_CASES:
        return None, log
    sg = O.oracle_sig(cs, bench, len(rtr))
    sg.update(profile=prof, calibration=log["calibration"])
    return sg, log


def oracle_precision(expr: str, recs: list[dict], srows) -> dict | None:
    """BrowseComp-Plus (A-0025): of the executed calls where a design's `when` holds, the share at which a reference
    document is in the results so far and not opened (O.state_precision), next to that share over all calls."""
    refs = ORACLE_GATE.get("refs")
    if not expr or not refs or not any("gold" in r or "evidence" in r for r in refs.values()):
        return None
    code = compile_when(expr)

    def holds(f):
        return eval(code, {"__builtins__": {}}, {**f, "min": min, "max": max, "abs": abs})  # noqa: S307 - whitelisted AST
    got = O.state_precision(holds, recs, refs, srows, V.load_events)
    got["base"] = O.state_precision(lambda f: True, recs, refs, srows, V.load_events)["precision"]
    return got


def stack_root(ws: Path, wins: list[tuple[dict, Path]], inc_root: Path) -> tuple[Path, list[str]]:
    """The winners of different signatures on one harness (B4 v17): each next winner's component placed on the
    stack so far (`compose`); one whose slot the stack already changed is left out. (root, ids stacked)."""
    root, ids = wins[0][1], [wins[0][0]["id"]]
    for cand, r in wins[1:]:
        row = {"slot": cand["slot"], "variant": cand["vname"], "_parent": inc_root, "id": cand["id"],
               "guard": bool(cand.get("guard"))}
        got = compose(r, row, root, ws / "roots" / f"stack_{'_'.join(ids + [cand['id']])}_on_"
                                                   f"{C.tree_hash(Path(inc_root))[:8]}")
        if got is not None:
            root, ids = got, ids + [cand["id"]]
    return root, ids


def done_round(ws: Path, sr: int, inc_root) -> tuple[dict, Path | None] | None:
    """B4_RESUME: signature round `sr` as a killed run already finished it on the same current harness, with the root
    it adopted (None: it adopted nothing). sigboost.json is written as each round ends, so a finished round is taken
    as it was decided, not decided again. Deciding it again would read the results file as it is now, holding the
    runs written later in that round (its confirmation rolls, inherited runs): the saved held-out pool would grow, and
    the measured preconditions (I-24), the footprint gate and FEC would answer other questions than they did. None:
    not finished, or an adopted root that cannot be found (the round is then run again)."""
    p = ws / "sigboost.json"
    if not B.RESUME or not p.exists():
        return None
    try:
        rounds = json.loads(p.read_text(encoding="utf-8")).get("rounds") or []
    except Exception:
        return None
    for x in rounds:
        if x.get("round") != sr or x.get("harness") != Path(inc_root).name:
            continue
        if not x.get("chosen"):
            return x, None
        root = x.get("chosen_root")
        ids = str(x["chosen"]).split("+")
        if not root and len(ids) > 1:  # logs before chosen_root: a stack's root is named by stack_root
            root = ws / "roots" / f"stack_{'_'.join(ids)}_on_{C.tree_hash(Path(inc_root))[:8]}"
        return (x, Path(root)) if root and Path(root).is_dir() else None
    return None


def adopt_first(options: list[tuple[tuple, bool]], confirm) -> tuple[tuple | None, dict | None, list]:
    """The first of `options` ((pick, judged footprint-exactly), best first) that its own rule adopts.
    `confirm(pick, fec)` gives None when no confirmation applies (adopted as it is) or a row with "pass". A stack
    that fails is followed by the single winner it was built on, decided as it would have been with no stack.
    (adopted pick or None, the confirmation row that decided, every confirmation tried)."""
    tried = []
    for pick, fec in options:
        cf = confirm(pick, fec)
        tried.append({"ids": list(pick[1]), **(cf or {"pass": True, "unconfirmed": True})})
        if cf is None or cf.get("pass"):
            return pick, cf, tried
    return None, (tried[-1] if tried else None), tried


def finish_share(out: Path, root: Path) -> float | None:
    """Share of `root`'s saved non-test runs (in `out`) that ended with an accepted finish; None when none saved."""
    ends = []
    if Path(out).exists():
        for line in Path(out).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if (r.get("root") != str(root) or r.get("error") or not r.get("trajectory_path")
                    or str(r.get("phase") or "").startswith("test")):  # never read test runs
                continue
            try:
                d = json.loads(Path(r["trajectory_path"]).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            ends.append((d.get("outcome") or {}).get("stopped") == "finish")
    return sum(ends) / len(ends) if ends else None


def giveup_root(inc_root: Path, dest: Path, root_loop: bool) -> Path | None:
    """The harness with its verifier wrapped by giveup_gate; with `root_loop`, the agent loop is the root's (for a
    loop that never lets a finish reach the verifier). None when the result fails the static gate."""
    if not (dest / "bundle.json").exists():
        C.new_candidate(dest, inc_root, {"method": "b4", "cand": "giveup_gate", "root_loop": root_loop})
        (dest / "variants" / "verifier").mkdir(parents=True, exist_ok=True)
        shutil.copy2(GIVEUP_SRC, dest / "variants" / "verifier" / GIVEUP_SRC.name)
        bundle = root_bundle_raw(inc_root)
        base = bundle.get("verifier") or {"name": "default", "config": {}}
        bundle["verifier"] = {"name": "giveup_gate", "config": {"base": base["name"],
                                                                "base_config": base.get("config") or {}}}
        if root_loop:
            bundle.pop("agent_loop", None)
        (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


def giveup_end_root(inc_root: Path, dest: Path, sig: dict, lits) -> Path | None:
    """The harness with its agent loop wrapped by end_giveup: an ending call (`sig`) that gives up is not run. None
    when the result fails the static gate."""
    if not (dest / "bundle.json").exists():
        C.new_candidate(dest, inc_root, {"method": "b4", "cand": "end_giveup"})
        (dest / "variants" / "agent_loop").mkdir(parents=True, exist_ok=True)
        shutil.copy2(END_GIVEUP_SRC, dest / "variants" / "agent_loop" / END_GIVEUP_SRC.name)
        bundle = root_bundle_raw(inc_root)
        base = bundle.get("agent_loop") or {"name": "default", "config": {}}
        bundle["agent_loop"] = {"name": "end_giveup", "config": {
            "base": base["name"], "base_config": base.get("config") or {},
            "signature": {"tool": sig["tool"], "token": sig["token"]}, "literals": list(lits)}}
        (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


def vs_control(bench, split, row: dict, cur: list[dict], inc_root: Path, client, ws: Path, out, cfg, feats,
               fin) -> dict:
    """The edit against the blind equal-steps rule on the SAME forks. Only for an edit that makes runs clearly longer
    (CONTROL_RATIO) on a benchmark with a final-answer tool. Paired per fork: the edit's branch vs the control's
    continuation of the same saved run (an untouched saved run is itself a run of the control)."""
    br = [x for x in V.distinct(row.get("_recs") or []) if x.get("trajectory_path") and x.get("k", 0) == 0]
    if not br or not fin:
        return {"needed": False, "why": "no final-answer tool" if not fin else "no branches"}
    mean = lambda xs: sum(xs) / max(1, len(xs))  # noqa: E731
    cs, ss = mean([feats(x["trajectory_path"])["steps"] for x in br]), mean([feats(x["fork_of"])["steps"] for x in br])
    if ss <= 0 or cs < CONTROL_RATIO * ss:
        return {"needed": False, "cand_steps": round(cs, 1), "src_steps": round(ss, 1)}
    n = max(1, round(cs))
    root = control_root(inc_root, n, ws / "roots" / f"control_{C.tree_hash(Path(inc_root))[:8]}_n{n}")
    srcs = [x for x in cur if x["trajectory_path"] in {b["fork_of"] for b in br}]
    crecs = D.run_diff(bench, split, srcs, root, inc_root, client, f"{B.TAG}_{bench}_{root.name}", out,
                       ref_cache(bench, inc_root), k=0, workers=cfg["workers"],
                       label={"method": "b4", "phase": "control", "cand": row["id"], "min_step": n})
    by = {x["fork_of"]: x for x in crecs if not x.get("error") and not x.get("unfaithful")}
    w = l = m = cw = cl = 0
    steps = []
    for x in br:
        c = by.get(x["fork_of"])
        if c is None:
            continue
        m += 1
        ok_c = bool(c["success"]) if c.get("branched") else bool(x["src_success"])
        steps.append(feats(c["trajectory_path"])["steps"] if c.get("branched") and c.get("trajectory_path")
                     else feats(x["fork_of"])["steps"])
        w += bool(x["success"]) and not ok_c
        l += ok_c and not bool(x["success"])
        cw += ok_c and not bool(x["src_success"])  # the rule itself against the saved run it continues
        cl += bool(x["src_success"]) and not ok_c
    return {"needed": True, "min_step": n, "W": w, "L": l, "n": m, "p": round(V.sign_p(w, l), 4),
            "cand_steps": round(cs, 1), "src_steps": round(ss, 1), "ctrl_steps": round(mean(steps), 1),
            "ctrl_W": cw, "ctrl_L": cl, "worse": l - w >= V.MARGIN}


def merge_ok(train: dict, val: dict) -> bool:
    """A merge for higher success. Held-out runs must not contradict the training runs, and the wins pooled over
    both must pass the sign test on their own: a net of two or three wins is within what two branches of the same
    harness differ by, whether or not the fork was terminal."""
    both = pooled(train, val)
    return val["W"] - val["L"] >= 0 and both["W"] - both["L"] >= V.MARGIN + 1 and both["p"] <= MERGE_ALPHA


def compose(root: Path, row: dict, inc_root: Path, dest: Path) -> Path | None:
    """The candidate at `root` (built on an older incumbent) placed on the current incumbent: its variant file and
    its slot selection, everything else from `inc_root`. Only when the incumbent still runs, in that slot, the
    variant the candidate was built on. None when it cannot be composed or does not pass the static gate."""
    slot, vname = row["slot"], row["variant"]
    if row.get("guard"):  # I-18: a guarded response wraps whatever agent loop the incumbent has
        return compose_guard(root, row, inc_root, dest)
    src = Path(root) / "variants" / slot / f"{vname}.py"
    if SLOT_NEST and slot == "agent_loop" and src.exists():  # I-64 (b): under the incumbent's guarded responses
        nested = compose_under_guards(src, row, inc_root, dest)
        if nested is not False:
            return nested
    if not src.exists() or root_bundle_raw(inc_root).get(slot) != root_bundle_raw(row["_parent"]).get(slot):
        return None
    if dest.exists():
        shutil.rmtree(dest)
    C.new_candidate(dest, inc_root, {"method": "b4", "cand": row["id"], "slot": slot, "variant": vname, "composed": True})
    apply_files(dest, {f"variants/{slot}/{vname}.py": src.read_text(encoding="utf-8")})
    bundle = root_bundle_raw(inc_root)
    bundle[slot] = {"name": vname, "config": {}}
    (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


def nest_as_guard(client, bench: str, row: dict, inc_root: Path, dest: Path) -> Path | None:
    """I-64 (a): a finalist that cannot be composed (its slot holds an adopted edit), rebuilt by the guard implementer
    (I-18) as a guarded response around the incumbent's loop. None when it has no measured precondition, adds a tool
    (a reaction cannot), or the build fails; one implementer call, no retry (a failure leaves the old behaviour)."""
    cand = {k: row.get(k) for k in ("id", "name", "edit_type", "failure_mode", "hypothesis", "mechanism", "when",
                                    "when_obs")}
    g = GD.spec(cand, {}, None, None, ())
    if g is None or not row.get("variant"):
        return None
    cand.update(guard=g, slot="agent_loop", vname=f"{row['variant']}_nest"[:60])
    try:
        ok, why = implement_guard(client, bench, cand, Path(inc_root), dest)
    except Exception as e:  # noqa: BLE001 - a failed rebuild keeps the old (standalone) path
        ok, why = False, f"{type(e).__name__}: {e}"
    if not ok:
        print(f"    [I-64] {row.get('id')}: guard rebuild failed: {str(why)[:160]}", flush=True)
        return None
    return dest


def _guard_chain(entry: dict | None) -> list[dict]:
    """An agent_loop bundle entry as its layers, outermost first: guarded responses (I-18) carry the loop they wrap in
    config["inner"] / config["inner_config"]; the last layer is a free-code loop."""
    out, cur = [], dict(entry or {"name": "default", "config": {}})
    while True:
        out.append(cur)
        cfg = cur.get("config") or {}
        if "inner" not in cfg:
            return out
        cur = {"name": cfg["inner"], "config": cfg.get("inner_config") or {}}


def compose_under_guards(src: Path, row: dict, inc_root: Path, dest: Path) -> Path | None | bool:
    """I-64 (b): the incumbent's agent loop is guarded responses around a free-code loop L. A free-code candidate
    built on L takes L's place; the guarded responses stay around it. False when this does not apply (no guarded
    response, or the innermost loop is not the one the candidate was built on); None when the result fails the gate."""
    chain = _guard_chain(root_bundle_raw(inc_root).get("agent_loop"))
    if len(chain) < 2:
        return False
    base = chain[-1]
    built_on = root_bundle_raw(row["_parent"]).get("agent_loop") or {"name": "default", "config": {}}
    if base.get("name") != built_on.get("name") or (base.get("config") or {}) != (built_on.get("config") or {}):
        return False
    vname = row["variant"]
    if dest.exists():
        shutil.rmtree(dest)
    C.new_candidate(dest, inc_root, {"method": "b4", "cand": row["id"], "slot": "agent_loop", "variant": vname,
                                     "composed": True, "nested_under_guards": len(chain) - 1})
    apply_files(dest, {f"variants/agent_loop/{vname}.py": src.read_text(encoding="utf-8")})
    entry = {"name": vname, "config": {}}
    for layer in reversed(chain[:-1]):  # rebuild the guards from the inside out
        cfg = dict(layer.get("config") or {})
        cfg["inner"], cfg["inner_config"] = entry["name"], entry.get("config") or {}
        entry = {"name": layer["name"], "config": cfg}
    bundle = root_bundle_raw(inc_root)
    bundle["agent_loop"] = entry
    (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


def compose_guard(root: Path, row: dict, inc_root: Path, dest: Path) -> Path | None:
    """I-18: a guarded response placed on `inc_root`: its variant, reaction and runtime, wrapped around the incumbent's
    agent loop (which may itself be a guarded response: they nest). None when it does not pass the static gate."""
    vname = row["variant"]
    files = (f"variants/agent_loop/{vname}.py", GD.reaction_rel(vname), f"variants/agent_loop/{GD.RUNTIME_NAME}")
    if any(not (Path(root) / f).exists() for f in files):
        return None
    if dest.exists():
        shutil.rmtree(dest)
    C.new_candidate(dest, inc_root, {"method": "b4", "cand": row["id"], "slot": "agent_loop", "variant": vname,
                                     "composed": True, "guard": True})
    apply_files(dest, {f: (Path(root) / f).read_text(encoding="utf-8") for f in files})
    bundle = root_bundle_raw(inc_root)
    inner = bundle.get("agent_loop") or {"name": "default", "config": {}}
    bundle["agent_loop"] = {"name": vname, "config": {"inner": inner["name"], "inner_config": inner.get("config") or {}}}
    (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


def lessons_root(inc_root: Path, text: str, dest: Path) -> Path | None:
    """The incumbent with `text` appended to its system prompt (the context manager's `extra_system`). None when
    the incumbent's context manager does not take that setting or the result fails the static gate."""
    bundle = root_bundle_raw(inc_root)
    cm = bundle.get("context_mgmt") or {"name": "default", "config": {}}
    src = Path(inc_root) / "variants" / "context_mgmt" / f"{cm['name']}.py"
    if not text or not src.exists() or "extra_system" not in src.read_text(encoding="utf-8"):
        return None
    C.new_candidate(dest, inc_root, {"method": "b4", "cand": "lessons"})
    cfg = dict(cm.get("config") or {})
    cfg["extra_system"] = "\n\n".join(x for x in (cfg.get("extra_system") or "", text) if x)
    bundle["context_mgmt"] = {"name": cm["name"], "config": cfg}
    (dest / "bundle.json").write_text(json.dumps(bundle, indent=1), encoding="utf-8")
    return dest if C.static_gate(dest)[0] else None


def public(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


def select(hyps: list[dict]) -> list[int]:
    """Order in which hypotheses get code. The saved runs rarely contain enough tasks with both outcomes to rank by
    them: the proposer's own order is kept, moved only by clear observational evidence (for: first, against: last)
    and then by where the precondition holds (clearly more in failed runs: first; more in successful runs: last)."""
    def cls(h):
        d = h["observational"]["agree"] - h["observational"]["disagree"]
        return 0 if d >= OBS_MARGIN else 2 if d <= -OBS_MARGIN else 1

    def tier(h):  # a situation of the failed runs first, one of the successful runs last
        d = when_disc(h.get("when_obs"))
        return 0 if d >= WHEN_DISC else 2 if d <= -WHEN_DISC else 1
    sim = lambda i: -(hyps[i].get("sim") or {}).get("score", 0)  # noqa: E731  (rehearsal first, when there is one)
    order = sorted(range(len(hyps)), key=lambda i: (sim(i), cls(hyps[i]), tier(hyps[i]), i))
    return diversify(order, hyps) if DIVERSE else order


def is_structural(h: dict) -> bool:
    return norm_kind(h.get("edit_type")) in STRUCTURAL


def diversify(order: list[int], hyps: list[dict], n: int = N_CAND) -> list[int]:
    """Reorder so that the first `n` (the ones that get code this round) are of different kinds of edit and hold at
    least one structural edit when there is one; evidence against a hypothesis still sends it last."""
    against = [i for i in order if hyps[i]["observational"]["agree"] - hyps[i]["observational"]["disagree"] <= -OBS_MARGIN]
    rest = [i for i in order if i not in against]
    head, kinds = [], set()
    for i in rest:  # first pass: one per kind of edit
        k = str(hyps[i].get("edit_type") or "").lower()
        if k not in kinds:
            head.append(i)
            kinds.add(k)
    if rest and not any(is_structural(hyps[i]) for i in head[:n]):
        s = next((i for i in rest if is_structural(hyps[i])), None)
        if s is not None:
            head = [x for x in head if x != s]
            head.insert(min(n - 1, len(head)), s)
    return head + [i for i in rest if i not in head] + against


def harness_state(recs: list[dict], fmap: dict, merged: list[dict]) -> str:
    fs = [fmap[x["trajectory_path"]] for x in recs]
    m = lambda k: sum(f[k] for f in fs) / max(1, len(fs))  # noqa: E731
    return (f"success rate on training tasks {C.score(recs):.1%}; per run: {m('tokens'):.0f} tokens, {m('steps'):.1f} "
            f"steps ({m('step_frac'):.0%} of the step budget), {m('obs_chars'):.0f} characters of tool results\n"
            "edits adopted so far: " + ("; ".join(f"{e['slot']}/{e['name']} ({e.get('basis')})" for e in merged) or "none"))


def _lid(text: str) -> str:  # a root per text: a resumed run never mixes the runs of two texts
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:6]


def _roll(bench, val_split, val_ids, root, client, out, cfg, k: int, cid: str, fresh: str = "") -> list[dict]:
    """Roll `k` of `root` on every held-out task (the run tags `held_out` uses: its saved runs are these)."""
    return B._evaluate(bench, val_split, list(val_ids), root, client, f"{B.TAG}_{bench}_{Path(root).name}_bake{k}{fresh}",
                       out, workers=cfg["workers"], label={"method": "b4", "phase": "bakeoff", "cand": cid})


def _pmap(fn, items: list, n: int) -> list:
    """`fn` over `items`, `n` at a time in threads (in turn when n <= 1)."""
    if n <= 1 or len(items) <= 1:
        return [fn(x) for x in items]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(n, len(items))) as ex:
        return list(ex.map(fn, items))


def resample_at(bench, split, recs: list[dict], srcs: list[dict], inc_root: Path, client, out, cfg, tag: str,
                label: dict) -> dict:
    """{saved run: record of the current harness resampled at the agent call where a live, non-terminal fork of
    `recs` diverged} (v18's forced fork). A fork that ended without a new request, or after the saved run's last
    response, needs none: the saved outcome is its certain control."""
    by_path = {x["trajectory_path"]: x for x in srcs}
    need = [{**by_path[x["fork_of"]], "fork_at": int(x["fork_call"])} for x in V.distinct(recs)
            if x.get("live") and not x.get("terminal") and x.get("fork_call") is not None and x["fork_of"] in by_path]
    if not need:
        return {}
    got = D.run_diff(bench, split, need, inc_root, inc_root, client, f"{B.TAG}_{bench}_{Path(inc_root).name}_{tag}",
                     out, ref_cache(bench, inc_root), k=0, workers=cfg["workers"], label=label)
    return {c["fork_of"]: c for c in got if c.get("live") and not c.get("error")}


def val_saved(out, inc_root, val_split, val_ids, extra=()) -> list[dict]:
    """The current harness's saved full runs on the held-out tasks (every roll it has; `extra`: H0's own, when it
    is H0), one record per trajectory, those whose trajectory exists."""
    seen, got = set(), []
    for x in list(NC.saved_runs(out, inc_root, val_split, val_ids)) + list(extra):
        p = x.get("trajectory_path")
        if p and p not in seen and not x.get("error") and Path(p).exists():
            seen.add(p)
            got.append(x)
    return got


def fec_judge(bench, val_split, srcs: list[dict], contenders: list[tuple[str, Path]], inc_root: Path, client, out,
              cfg, drys: dict | None = None) -> dict:
    """B4_FEC (I-14), on the current harness's saved held-out runs `srcs` (no full run). A design replayed faithfully
    on at least FEC_COV of them and touching at most FEC_SHARE of them (I-14b: or, with B4_FEC_BUDGET, whose forks cost
    at most that multiple of its race) is judged footprint-exactly: FEC_K forks where
    it diverges, against the current harness's own continuation there (the saved outcome and a resample at that
    call: b4_fec.estimate), an untouched run adding exactly zero. Judged designs are selected at family-wise level
    FEC_ALPHA (b4_fec.select); the others race, as before. `drys`: dry replays already made (fp_gate).
    Known bias: the saved runs are those the current harness was selected on, so they overstate it (winner's
    curse). In the balanced control (saved + resample) / 2 that lifts the control, so the estimated gain is biased
    down: conservative, and `base` (rs, ro) is optimistic for the same reason. I-14c: B4_FEC_KIND=resample judges
    against the resample alone (drawn with the forks: no winner's curse, and on AppWorld l1a the smaller SE, A-0030);
    B4_FEC_POOL averages the resamples that several designs drew at the same call of the same saved run.
    Returns {"rows": {cid: race-like row (`base`: the saved runs' score and solve rate, `need`: z * SE)},
             "sel": b4_fec.select(...), "log": {cid: footprint and estimates}, "runs": len(srcs)}."""
    saved = {x["trajectory_path"]: _saved_score(x["trajectory_path"], bool(x["success"])) for x in srcs}
    solved = {x["trajectory_path"]: float(bool(x["success"])) for x in srcs}
    rs = sum(saved.values()) / len(saved) if saved else 0.0
    ro = sum(solved.values()) / len(solved) if solved else 0.0
    found, log = {}, {}
    for cid, root in contenders:
        dry = (drys or {}).get(cid)
        if dry is None:
            dry = fp_replay(bench, val_split, srcs, Path(root), inc_root, client, cfg) if srcs else []
        found[cid] = {"map": F.footprint(dry), "dry": dry}
        log[cid] = {"map": found[cid]["map"]}
    blank = {"delta": 0.0, "se": 0.0}  # who is judged depends on the footprint only
    nv = len({x.get("task_id") for x in srcs}) or 1
    cap = FEC_BUDGET * RACE_ROLLS * nv if FEC_BUDGET > 0 else None  # I-14b: a design's race, in full runs
    for c in found:
        log[c]["cost"] = {"fec": F.fec_cost(found[c]["map"], FEC_K), "cap": cap}
    sel = F.select({c: {"map": v["map"], "est": blank} for c, v in found.items()}, FEC_ALPHA, FEC_COV, FEC_SHARE,
                   cap, FEC_K)
    drawn = {}  # judged design -> (its forks, its control resamples), drawn in the order as before
    for cid, root in contenders:
        if cid not in sel["judged"]:
            continue
        root, dry = Path(root), found[cid]["dry"]
        hit = {x["fork_of"] for x in dry if x.get("branched") and not x.get("unfaithful") and not x.get("error")}
        touched = [x for x in srcs if x["trajectory_path"] in hit]
        recs = []
        for k in range(FEC_K if touched else 0):
            recs += D.run_diff(bench, val_split, touched, root, inc_root, client, f"{B.TAG}_{bench}_{root.name}_fec",
                               out, ref_cache(bench, inc_root), k=k, workers=cfg["workers"],
                               label={"method": "b4", "phase": "fec", "cand": cid})
        drawn[cid] = (recs, resample_at(bench, val_split, recs, touched, inc_root, client, out, cfg, f"fecctl_{cid}",
                                        {"method": "b4", "phase": "fec_ctrl", "cand": cid}))
    pool = defaultdict(list)  # I-14c: (saved run, agent call) -> the current harness resampled there
    for recs, ctl in drawn.values() if FEC_POOL else ():
        for p, c in ctl.items():
            pool[(p, c.get("fork_call"))].append(c)

    def control(ctl: dict, f) -> dict:
        """Saved run -> the control outcome: its own resample, or (I-14c) the mean of all drawn at that call."""
        return {p: sum(map(f, same)) / len(same) for p, c in ctl.items()
                for same in [pool.get((p, c.get("fork_call"))) or [c]]}
    for cid, (recs, ctl) in drawn.items():
        dry = found[cid]["dry"]
        fs, fo = defaultdict(list), defaultdict(list)
        for r in recs:
            if not r.get("error") and not r.get("unfaithful"):
                fs[r["fork_of"]].append(_fork_score(r))
                fo[r["fork_of"]].append(float(bool(r.get("success"))))
        found[cid]["est"] = F.estimate(dry, fs, control(ctl, _fork_score), saved, kind=FEC_KIND)
        log[cid].update(est=found[cid]["est"], forks=len(recs), controls=len(ctl),
                        solve=F.estimate(dry, fo, control(ctl, lambda c: float(bool(c.get("success")))), solved,
                                         kind=FEC_KIND))
        if FEC_POOL:
            log[cid]["pooled"] = sum(len(pool.get((p, c.get("fork_call"))) or [c]) for p, c in ctl.items())
    if sel["judged"]:
        sel = F.select({c: {"map": found[c]["map"], "est": found[c]["est"]} for c in sel["judged"]},
                       FEC_ALPHA, FEC_COV, FEC_SHARE, cap, FEC_K)
    rows = {}
    for cid in sel["judged"]:
        est, sol = log[cid]["est"], log[cid]["solve"]
        rows[cid] = {"score": round(rs + est["delta"], 4), "solve": round(ro + sol["delta"], 4), "n": est["n"],
                     "rolls": None, "out_at": None, "base": (round(rs, 4), round(ro, 4)),
                     "need": round(sel["z"] * est["se"], 4), "fec": True}
    return {"rows": rows, "sel": sel, "log": log, "runs": len(srcs),
            "drawn": {cid: (found[cid]["dry"], drawn[cid][0], list(srcs)) for cid in drawn}}


def inherit_runs(srcs: list[dict], dry: list[dict], forks: list[dict]) -> list[dict]:
    """I-23: the saved held-out runs of the harness a design was adopted into, footprint-exactly. A saved run (of the
    old harness) the design's dry replay did not branch on is kept as it is; one it branched on is replaced by its
    first usable fork under the new harness. A run whose replay was unfaithful or errored, or that has no usable fork,
    is left out. Known bias: the forks are those the design was judged on (selected because they did well), so the
    new harness's saved runs overstate it. Later they serve as its reference (nullcal pool, `base`, confirmation):
    the bias makes later adoptions harder, not easier."""
    by = {x.get("fork_of"): x for x in dry}
    first = {}
    for r in sorted(forks, key=lambda r: int(r.get("k") or 0)):
        if r.get("branched") and not r.get("error") and not r.get("unfaithful") and r.get("trajectory_path"):
            first.setdefault(r.get("fork_of"), r)
    keep = ("task_id", "success", "trajectory_path", "tokens", "benchmark", "extra", "split", "model")
    got = []
    for x in srcs:
        p = x.get("trajectory_path")
        d = by.get(p)
        if d is None or d.get("unfaithful") or d.get("error") or x.get("error"):
            continue
        src = first.get(p) if d.get("branched") else x
        if src is None:
            continue
        got.append({**{k: src[k] for k in keep if k in src}, "inherited_from": p,
                    "via": "fork" if d.get("branched") else "untouched"})
    return got


def inherit(out: Path, bench: str, new_root: Path, runs: list[dict]) -> int:
    """Write I-23's inherited runs as saved held-out runs of `new_root` (its root and content hash, not forks)."""
    rh, n = C.tree_hash(Path(new_root)), 0
    for r in runs:
        C.append_jsonl(out, {**r, "run_tag": f"{B.TAG}_{bench}_{Path(new_root).name}_inherit", "root": str(new_root),
                             "root_hash": rh, "method": "b4", "phase": "inherit"})
        n += 1
    return n


def race(bench, val_split, val_ids, contenders: list[tuple[str, Path]], client, out, cfg, rolls: int,
         ref: tuple[str, Path] | None = None, keep: float | None = None) -> dict:
    """Successive halving on held-out runs (B4 v17). Every contender runs roll 1 on every held-out task; after each
    roll the better `keep` share (and any contender within one held-out run of the best) goes on to the next roll, up
    to `rolls` rolls. A contender that is left alone still runs every roll, for a comparison at full strength. `ref`
    (fresh runs of the current harness) runs every roll. Contenders of one roll run B4_PAR at a time (AppWorld: in
    turn, its episodes already spread over processes).
    Returns {"rows": {cid: {"score", "solve", "n", "rolls", "out_at": roll it was cut after or None}},
             "ref": {k: (score, solve, n) over the first k rolls}, "order": cids by final standing}."""
    keep = RACE_KEEP if keep is None else keep
    recs: dict[str, list] = {c: [] for c, _ in contenders}
    roots = dict(contenders)
    rrecs: list[dict] = []
    res = {"rows": {}, "ref": {}}
    alive = [c for c, _ in contenders]
    par = 1 if bench == "appworld" else PAR
    nv = max(1, len(val_ids))
    for k in range(rolls):
        jobs = [(c, roots[c], "") for c in alive] + ([(ref[0], ref[1], "_fresh")] if ref else [])
        got = _pmap(lambda j: _roll(bench, val_split, val_ids, j[1], client, out, cfg, k, j[0], j[2]), jobs, par)
        for (c, _, fresh), g in zip(jobs, got):
            if fresh:
                rrecs += g
            else:
                recs[c] += g
        if ref:
            # rounded as the rows are: a contender that ties the reference is compared as a tie
            res["ref"][k + 1] = (round(X.mean_score(rrecs), 4), round(X.solve_rate(rrecs), 4), len(rrecs))
        for c in alive:
            res["rows"][c] = {"score": round(X.mean_score(recs[c]), 4), "solve": round(X.solve_rate(recs[c]), 4),
                              "n": len(recs[c]), "rolls": k + 1, "out_at": None}
        if k + 1 < rolls and len(alive) > 1 and RACE:
            alive.sort(key=lambda c: -res["rows"][c]["score"])
            n_keep = max(1, math.ceil(len(alive) * keep))
            top = res["rows"][alive[0]]["score"]
            eps = 1.0 / (nv * (k + 1)) + 1e-9  # one held-out run, over the rolls so far
            nxt = [c for i, c in enumerate(alive) if i < n_keep or res["rows"][c]["score"] >= top - eps]
            for c in alive:
                if c not in nxt:
                    res["rows"][c]["out_at"] = k + 1
            alive = nxt
    res["order"] = sorted(res["rows"], key=lambda c: (-res["rows"][c]["rolls"], -res["rows"][c]["score"]))
    res["ref_runs"] = rrecs  # B4_NULLCAL: the null of a selection is bootstrapped from these runs
    res["runs"] = recs       # and, with B4_NULLCAL_PERM, from the contenders' runs too
    return res


def held_out(bench, val_split, val_ids, root, client, out, cfg, rolls: int, cid: str,
             fresh: str = "") -> tuple[float, float, int]:
    """`root` run in full on every held-out task, `rolls` times: (mean outcome, full-solve rate, runs). `fresh`
    names a new set of runs (other run tags), for a harness whose earlier runs were the reason it was selected."""
    recs = []
    for k in range(rolls):  # one code path with the bake-off's own rolls (B4_NULLCAL_PERM reads those)
        recs += _roll(bench, val_split, val_ids, root, client, out, cfg, k, cid, fresh)
    return X.mean_score(recs), X.solve_rate(recs), len(recs)


def held_out_runs(bench, val_split, val_ids, root, client, out, cfg, rolls: int, cid: str, fresh: str = "") -> list[dict]:
    """The runs `held_out` makes (same run tags)."""
    return [x for k in range(rolls) for x in _roll(bench, val_split, val_ids, root, client, out, cfg, k, cid, fresh)]


def refine(bench, tr_split, tr_ids, val_split, val_ids, win: Path, base_root: Path, key: str, text: str, bk: dict,
           train_recs, distill, client, ws: Path, out, cfg, fresh_ref: dict | None = None) -> tuple[Path | None, dict]:
    """B4 v11: one revision round for a lessons text that won the bake-off. The winning harness runs once on the
    training tasks; the writer then revises the text from all training runs (H0's and these, marked), and the revised
    text, placed on the same base, runs in full on the held-out tasks. It replaces the winner only if its held-out
    mean is higher (by more than BAKE_MIN) and, with the guard, it fully solves no fewer runs. Held-out runs are
    never shown to the writer. `distill(recs, current, marked)` returns the distillation dict.
    `win` is the winning harness (`text` on `base_root`). Returns (new root or None, log)."""
    tr = [x for x in B._evaluate(bench, tr_split, list(tr_ids), win, client, f"{B.TAG}_{bench}_{win.name}_train", out,
                                 workers=cfg["workers"], label={"method": "b4", "phase": "refine", "cand": key})
          if x.get("trajectory_path") and not x.get("error")]
    les = distill(train_recs + tr, text, frozenset(x["trajectory_path"] for x in tr))
    new = les.get("text") if "wf" in key else (les.get("text_rules") or les.get("text"))
    log = {"train_runs": len(tr), "train_solve": round(X.solve_rate(tr), 4) if tr else None,
           "lessons": len(les.get("lessons") or []), "workflows": len(les.get("workflows") or [])}
    if not new or new == text:
        log["skipped"] = "no revised text"
        return None, log
    root = lessons_root(base_root, new, ws / "roots" / f"bake_lessons{_lid(new)}_on_{C.tree_hash(Path(base_root))[:8]}")
    if root is None:
        log["skipped"] = "the revised text fails the static gate"
        return None, log
    if fresh_ref is not None:  # B4 I-40: against the winner's fresh runs, past the K=1 null (b4_bake_confirm)
        rolls = fresh_ref["rolls"]
        jobs = [(root, f"{key}:r2", "")]
        if fresh_ref["drift"]["drift"]:  # another batch drifted: the winner runs again beside the revision
            jobs.append((win, f"{key}:fresh2", "_fresh2"))
        got = _pmap(lambda j: held_out_runs(bench, val_split, val_ids, j[0], client, out, cfg, rolls, j[1], j[2]),
                    jobs, len(jobs))
        ref_runs = got[1] if len(got) > 1 else fresh_ref["_winner_runs"]
        v = BCF.revision_passes(got[0], ref_runs, rolls, X.BAKE_GUARD)
        log.update(score=v["score"], solve=v["solve"], n=v["n"], vs_fresh=v["ref"], need=v["need"],
                   rerun_winner=len(got) > 1)
        if v["pass"]:
            log["chosen"] = True
            return root, log
        return None, log
    sc, so, n = held_out(bench, val_split, val_ids, root, client, out, cfg, bk.get("rolls", 1), f"{key}:r2")
    log.update(score=round(sc, 4), solve=round(so, 4), n=n)
    ref = bk.get(key) or {}
    if X.BAKE_GUARD and so < ref.get("solve", 0):
        log["guard"] = "fewer full solves than the text it revises"
        return None, log
    if sc > ref.get("score", 0) + X.BAKE_MIN:
        log["chosen"] = True
        return root, log
    return None, log


def bakeoff(bench, val_split, val_ids, tested: list[dict], inc_root: Path, curv: list[dict], client, ws: Path, out,
            cfg, lessons: str | dict = "") -> tuple[Path, dict]:
    """Finalists = the incumbent + X.runners_up(tested). Each runner-up is placed on the incumbent (its variant in its
    slot, or the equal-steps rule around the incumbent's verifier); one whose slot holds an adopted edit competes as
    the harness it was built on. Each is run in full on every held-out task,
    BAKE_ROLLS times; the incumbent's held-out runs are the ones it already has. The best mean outcome is kept, the
    incumbent on ties (a switch needs more than BAKE_MIN), and, with BAKE_GUARD, never one that fully solves fewer
    held-out runs than the incumbent.
    `lessons` (B4 v10): {finalist id: system text} (a plain string means {"lessons": text}). The incumbent with each
    text in its system prompt is one more finalist. When a runner-up wins and a lessons finalist also beat the
    incumbent, the best such text placed on the winner gets one more full held-out run (the two changes act on
    different parts of the harness)."""
    texts = {"lessons": lessons} if isinstance(lessons, str) else dict(lessons or {})
    texts = {k: v for k, v in texts.items() if v}
    rolls = X.BAKE_ROLLS or max(1, round(len(curv) / max(1, len(val_ids))))
    inc_score, inc_solve = X.mean_score(curv), X.solve_rate(curv)
    res = {"incumbent": {"score": round(inc_score, 4), "solve": round(inc_solve, 4), "n": len(curv)}, "rolls": rolls,
           "chosen": "incumbent"}
    fins = X.runners_up(tested) + [{"kind": "lessons", "id": k, "net": None, "text": v} for k, v in texts.items()]
    # B4_NULLCAL: the margin the best of the finalists needs over the incumbent's saved runs (else B4_BAKE_MIN)
    pool = NC.saved_runs(out, inc_root, val_split, val_ids) if NC.NULLCAL and NC.POOL else ()
    need = NC.margin_needed(curv, len(fins), rolls, halving=False, fixed_ref=True, extra=pool)
    res["need"] = need
    best, best_root = inc_score + need, inc_root
    arms, roots, raw = [], {}, {}  # B4_NULLCAL_PERM: the finalists' runs, their roots and unrounded scores

    def run_one(root, cid):  # the runs `held_out` makes (same run tags), kept for the permutation null
        recs = [x for k in range(rolls) for x in _roll(bench, val_split, val_ids, root, client, out, cfg, k, cid)]
        arms.extend(recs)
        return X.mean_score(recs), X.solve_rate(recs), len(recs)
    lid = _lid
    for f in fins:
        if f["kind"] == "lessons":
            root = lessons_root(inc_root, f["text"], ws / "roots" /
                                f"bake_lessons{lid(f['text'])}_on_{C.tree_hash(Path(inc_root))[:8]}")
            if root is None:
                res[f["id"]] = {"skipped": "the incumbent's context manager takes no extra system text"}
                continue
        elif f["kind"] == "control":
            root = control_root(inc_root, f["min_step"], ws / "roots" / f"bake_{f['id']}_on_{C.tree_hash(Path(inc_root))[:8]}")
        else:
            row = f["row"]
            root = row["_root"] if Path(row["_parent"]) == Path(inc_root) else compose(
                row["_root"], row, inc_root, ws / "roots" / f"bake_{f['id']}_on_{C.tree_hash(Path(inc_root))[:8]}")
            if root is None and SLOT_NEST and GD.GUARD:  # I-64 (a): rebuilt as a guarded response on the incumbent
                root = nest_as_guard(client, bench, row, inc_root,
                                     ws / "roots" / f"bake_{f['id']}_nest_on_{C.tree_hash(Path(inc_root))[:8]}")
                if root is not None:
                    res.setdefault("nested", []).append(f["id"])
            if root is None:  # its slot holds an adopted edit: it competes as the harness it was built on instead
                root = row["_root"]
                res.setdefault("standalone", []).append(f["id"])
        sc, so, n = run_one(root, f["id"])
        res[f["id"]] = {"score": round(sc, 4), "solve": round(so, 4), "n": n, "net_on_forks": f["net"],
                        "kind": f["kind"]}
        roots[f["id"]], raw[f["id"]] = Path(root), sc
        if X.BAKE_GUARD and so < inc_solve:
            res[f["id"]]["guard"] = "fewer full solves than the incumbent"
        elif sc > best:
            best, best_root, res["chosen"] = sc, Path(root), f["id"]
    if NC.NULLCAL and NC.PERM and arms:  # the permutation null needs the finalists' runs: choose again with it
        need = NC.margin_needed(curv, len(fins), rolls, halving=False, fixed_ref=True, extra=pool, arms=arms)
        res["need_pre"], res["need"] = res["need"], need
        best, best_root, res["chosen"] = inc_score + need, inc_root, "incumbent"
        for f in fins:
            if f["id"] in raw and not res[f["id"]].get("guard") and raw[f["id"]] > best:
                best, best_root, res["chosen"] = raw[f["id"]], roots[f["id"]], f["id"]
    good = sorted((k for k in texts if (res.get(k) or {}).get("score", 0) > inc_score + need
                   and not res[k].get("guard")), key=lambda k: -res[k]["score"])
    if good and res["chosen"] not in ["incumbent", *texts]:
        k = good[0]
        root = lessons_root(best_root, texts[k], ws / "roots" / f"bake_lessons{lid(texts[k])}_on_{C.tree_hash(best_root)[:8]}")
        if root is not None:
            key = f"{k}+{res['chosen']}"
            sc, so, n = run_one(root, key)
            res[key] = {"score": round(sc, 4), "solve": round(so, 4), "n": n, "kind": "stack"}
            if X.BAKE_GUARD and so < inc_solve:
                res[key]["guard"] = "fewer full solves than the incumbent"
            elif sc > best:
                best, best_root, res["chosen"] = sc, Path(root), key
    return best_root, res


# ---------------------------------------------------------------- main loop
def start_root() -> Path:
    """The harness this run improves: H0, or (I-75, B4_START_ROOT) the winner of an earlier stage of the same pipeline,
    which itself started from H0. `shared` must then hold that harness's own runs."""
    return Path(os.environ.get("B4_START_ROOT") or C.H0_ROOT)


def run(bench: str, shared: dict, client, cfg: dict = C.SMOKE) -> dict:
    ws = C.RUNS / B.TAG / bench
    if ws.exists() and not B.RESUME:
        shutil.rmtree(ws)
    (ws / "roots").mkdir(parents=True, exist_ok=True)
    out = C.OUT / f"{B.TAG}_{bench}.jsonl"
    if out.exists() and not B.RESUME:
        out.unlink()
    client = B._Replay(client, ws / "llm_cache.jsonl")
    memo_search(bench)
    tasks = shared["tasks"]
    tr_split, val_split = tasks["train"][0], tasks["val"][0]
    rng = random.Random(B.SEED)
    def usable(recs):
        return [x for x in recs if x.get("trajectory_path") and Path(x["trajectory_path"]).exists() and not x.get("error")]
    # the finish tool comes from the saved runs themselves, and must agree with how they say they ended
    fin = B.resolve_finish(bench, usable(shared["h0_train"]) + usable(shared["h0_val"]))
    print(f"  [b4 {bench}] finish tool: {fin!r}; H0 runs ended by: "
          f"{B.finish_check(bench, usable(shared['h0_train']), fin)}", flush=True)
    cur, curv = usable(shared["h0_train"]), usable(shared["h0_val"])
    if not cur or not curv:
        raise SystemExit("B4 v7 forks the saved H0 runs: the H0 train/val records need their trajectory files")
    fcache: dict[str, dict] = {}

    def feats(path):
        if path not in fcache:
            fcache[path] = features(path, fin)
        return fcache[path]
    scache: dict[str, list] = {}

    def srows(path):
        if path not in scache:
            scache[path] = step_rows(path, fin)
        return scache[path]
    instructions, tools = [], set()
    for rec in cur + curv:
        for e in V.load_events(rec["trajectory_path"]):
            if e["type"] == "task":
                instructions.append(str(e.get("instruction") or ""))
            elif e["type"] == "step":
                tools.add(e.get("tool"))
    tools = {t for t in tools if t}
    TOOLS_SEEN.clear()
    TOOLS_SEEN.update(tools)
    linter = B.Linter(instructions, sorted({x["task_id"] for x in cur}) + list(tasks["val"][1]), tools)

    inc_root = start_root()
    ledger: list[dict] = []
    merged_ids: list[str] = []
    registry: dict = {}
    global CL
    if CLUSTER:
        CL = K.Clusters(ws, B.RESUME)
        _JUDGE.update(client=client, bench=bench)
        B.LLM_MODES = False  # the clusters replace the sampled hindsight labels
    log = {"version": "v7-components", "rounds": [],
           "params": {"n_hyp": N_HYP, "n_cand": N_CAND, "n_probe": N_PROBE, "n_screen": N_SCREEN, "k_val": K_VAL,
                      "k_test": K_TEST, "alpha": V.ALPHA, "margin": V.MARGIN, "cgraph": CGRAPH,
                      "impl_tries": IMPL_TRIES, "merge_alpha": MERGE_ALPHA, "multi_merge": MULTI_MERGE,
                      "early_stop": [EARLY_STOP, B.STALL_ROUNDS, B.MIN_ROUNDS], "when": WHEN, "when_min_share": WHEN_MIN_SHARE,
                      "when_disc": WHEN_DISC, "reach_min": REACH_MIN, "reach_tries": REACH_TRIES,
                      "learn": LEARN, "sentinel": SENTINEL, "n_sent": N_SENT, "sent_q0": SENT_Q0, "cluster": CLUSTER,
                      "control": CONTROL, "control_ratio": CONTROL_RATIO, "content_disc": CONTENT_DISC,
                      "decouple": DECOUPLE, "raw": RAW, "volatile": D.VOLATILE, "prefix": D.PREFIX,
                      "dense": X.DENSE, "critic": X.CRITIC, "critic_tries": X.CRITIC_TRIES, "target": X.TARGET,
                      "sim": X.SIM, "sim_panel": X.SIM_PANEL, "sim_runs": X.SIM_RUNS, "bakeoff": X.BAKEOFF,
                      "bake_n": X.BAKE_N, "bake_rolls": X.BAKE_ROLLS, "bake_min": X.BAKE_MIN,
                      "bake_guard": X.BAKE_GUARD, "lessons": LS.LESSONS, "lesson_refine": LS.REFINE, "end_review": END_REVIEW, "giveup_gate": [GIVEUP_GATE, GIVEUP_MIN_RUNS, END_GIVEUP], "metacog": [METACOG, METACOG_RESTARTS, CONF_MIN_FAIL], "sigboost": [SIGBOOST, SIG_ROUNDS, SIG_K, SIG_TRAIN_ROLLS, SIG_POOL, S.PROXY_RHO], "v17": [SIG_DESIGNS, SIG_SCREEN, RACE, RACE_KEEP, RACE_ROLLS, RACE_MAX, SIG_STACK], "v18_mcv": [MCV, MCV_RUNS, MCV_K, list(MCV_POINTS), MCV_MIN_CASES, MCV_SOLVED, MCV_EARLY, MCV_WHEN, MCV_WHEN_HIT, MCV_WHEN_TRIES], "v19_screen_ctrl": [SCREEN_CTRL, SCREEN_STRATA, SCREEN_Z], "v19c_fp_gate": [FP_GATE, FP_COVER, FP_PRUNE], "confine": [CONFINE, CONFINE_PREC, CONFINE_TRIES, CONFINE_DROP], "guard": GD.GUARD, "fec": [FEC, FEC_K, FEC_ALPHA, FEC_COV, FEC_SHARE, FEC_BUDGET, FEC_CONFIRM, FEC_KIND, FEC_POOL], "nullcal": [NC.NULLCAL, NC.Q, NC.POOL, NC.CONFIRM], **({"bake_confirm": [BCF.DRIFT_Z]} if BCF.ON else {}), "stack_fallback": STACK_FALLBACK, "inherit": INHERIT, "when_cost": WHEN_COST, **({"peer": [PR.MODE, PR.MIN] + ([PR.FLAG_MIN, PR.FLAG_SHARE, PR.CTRL_SHARE] if PR.MODE == "or" else [])} if PR.MODE else {}), "oracle": [O.ORACLE, O.LOOKAHEAD, list(O.CATS), O.PLACEBO], "prune": PRUNE, "refine_wf": [LS.REFINE_SOLVED, LS.REFINE_BATCHES, LS.REFINE_WORKFLOWS], "n_lessons": LS.N_LESSONS,
                      "lesson_pairs": LS.N_PAIRS, "lesson_fails": LS.N_FAILS}}
    stall, n_c = 0, 0
    tested: list[dict] = []  # every tested candidate of every round, private fields kept (the bake-off reads them)
    for r in range(1, cfg["rounds"] + 1):
        C.budget_check(f"b4[{bench}] round {r}")
        rd = {"round": r, "train": round(C.score(cur), 4), "val": round(C.score(curv), 4)}
        sigs = {x["trajectory_path"]: R.trajectory_signals(x["trajectory_path"], fin) for x in cur}
        fails = [x for x in cur if not x["success"]]
        reps = B.reports(client, cur, sigs, rng, bench)
        labelled = [{"task_id": x["task_id"], "label": str(h.get("failure_label") or h.get("why") or "")[:120],
                     "why": str(h.get("why") or "")[:200], "cause": h.get("cause"), "rule_modes": x["modes"]}
                    for x in reps if not x["success"] for h in [x.get("hindsight") or {}] if h.get("cause")]
        if CLUSTER:
            rd["clusters"] = CL.update(client, bench, fails, r, B._ask_json)
            modes = "Failure clusters (every failed run read and filed by an LLM):\n" + CL.view(fails)
            rd["cluster_counts"] = CL.cum_counts()
        else:
            registry = G.discover_modes(client, bench, labelled, registry, tools, B._ask_json)
            mode_info = G.mode_counts(registry, G.mode_tasks(registry, fails, sigs), set())
            modes = "Failure modes (from run reviews): " + json.dumps(mode_info, default=str)[:2500]
        dig = list(fails)
        rng.shuffle(dig)
        fmap = {x["trajectory_path"]: feats(x["trajectory_path"]) for x in cur}
        ctx = {"tree": C.tree_text(inc_root, None), "n_runs": len(cur), "succ": f"{C.score(cur):.1%}",
               "feat_table": feat_table(cur, fmap), "modes": modes,
               "facts": run_facts(cur, fmap) + ("\n  " + X.graded_view(cur, lambda x: _budget(fmap[x["trajectory_path"]]))
                                               if X.DENSE else ""),
               "reports": reports_view(reps), "tools": tools,
               "digests": [C.summarize_trajectory(x["trajectory_path"], max_events=24, max_chars=300, task_chars=400)
                           for x in dig[:5]]}
        if WHEN:
            ctx["step_facts"] = step_facts(cur, srows)
        if RAW:
            ctx["raw"] = raw_view(cur, B.SEED * 1000 + r)
        graph = GR.build(ledger)
        (ws / "graph.json").write_text(json.dumps({"round": r, **graph}, indent=1, default=str))
        ctx["graph"] = GR.view(graph) if CGRAPH else ""
        # stage 0: hypotheses against the saved runs (free); one re-ask when too few are usable
        hyps, why, d0 = [], "", {}
        for ask in range(2):
            d = propose(client, bench, ctx, ledger, r, ws, feedback=why)
            d0 = d0 or d
            if not ask:
                hyps = []
            bad = []
            for h in (d.get("candidates") or [])[:N_HYP + 2]:
                try:
                    c = validate_hyp(h, ledger)
                    if WHEN:
                        check_when(c, cur, srows)
                        if TS.TESTABLE:  # I-38: and the behaviour can move there
                            check_testable(c, cur, srows, fmap)
                    if OP.ON and CLUSTER:  # I-39: a cluster target that is the outcome itself, or separates nothing
                        check_outcome_proxy(c, cur, client, bench)
                    c["observational"] = observe(compile_metric(c["behaviour"]), c["direction"], cur, fmap)
                    hyps.append(c)
                except Exception as e:
                    bad.append({"name": str((h or {}).get("name"))[:40] if isinstance(h, dict) else "?",
                                "edit_type": str((h or {}).get("edit_type"))[:40] if isinstance(h, dict) else "",
                                "behaviour": str((h or {}).get("behaviour"))[:120] if isinstance(h, dict) else "",
                                "when": str((h or {}).get("when"))[:120] if isinstance(h, dict) else "",
                                "reason": str(e)[:400]})
            if bad:
                rd.setdefault("invalid", []).extend(bad)
            if not bad and len(hyps) >= N_CAND:
                break
            # one repair: a rejected candidate is sent back with its reason (its kind would otherwise be lost)
            why = ("\n".join(f"- {b['name']} ({b.get('edit_type') or 'kind ?'}): rejected ({b['reason']})" for b in bad)
                   or "- no usable candidates")
            if hyps:
                why += ("\nThe other candidates were accepted: answer with corrected versions of the rejected ones "
                        "only (same kind each; a different precondition or behaviour expression where that was the "
                        "reason), in the same JSON form.")
        d = d0 if hyps and not d.get("analysis") else d
        rd["analysis"] = str(d.get("analysis", ""))[:600]
        if X.SIM and hyps:  # each idea rehearsed on real failed runs by a panel, before any code is written
            X.rehearse(client, bench, hyps, cur, raw_excerpt, B.SEED * 1000 + r, B._ask_json)
            for h in hyps:
                print(f"  [b4 {bench}] round {r} rehearsal {h['slot']}/{h['name']}: {h['sim']['score']:+d} "
                      f"{h['sim']['votes']}", flush=True)
        quota = kind_quota(ledger, r)  # a repaired candidate keeps the place of its assigned kind
        hyps.sort(key=lambda h: quota.index(h["edit_type"]) if h["edit_type"] in quota else len(quota))
        ranked = select(hyps)
        rows, tried, per_slot, revised = [], set(), Counter(), False
        state = harness_state(cur, fmap, [e for e in ledger if e.get("status") == "merged"])
        queue, deferred = list(ranked), []
        while queue or deferred:
            i = queue.pop(0) if queue else deferred.pop(0)
            # a candidate whose code never ran on a real run cost no agent runs: the next hypothesis takes its place
            if sum(1 for x in rows if not x["id"].endswith("r")
                   and not x["verdict"].startswith(("DEAD CODE", "NOT BUILT", "UNTESTABLE"))) >= N_CAND:
                break
            # not all of a round in one slot while another slot has a candidate; otherwise the deferred one runs
            # (composite and harness tools, restarts and phases all live in agent_loop)
            if queue and per_slot[hyps[i]["slot"]] >= max(1, N_CAND - 1):
                deferred.append(i)
                continue
            tried.add(i)
            per_slot[hyps[i]["slot"]] += 1
            n_c += 1
            cand = {**hyps[i], "id": f"c{n_c}"}
            cand["vname"] = f"{cand['id']}_{cand['name']}"
            print(f"  [b4 {bench}] round {r} {cand['id']} {cand['slot']}/{cand['name']}: `{cand['behaviour']}` "
                  f"{cand['direction']} obs={cand['observational']} when=`{cand.get('when')}` "
                  f"{ {k: (cand.get('when_obs') or {}).get(k) for k in ('runs', 'n_runs', 'in_failed', 'in_success')} }",
                  flush=True)
            row = trial(client, bench, tr_split, cand, inc_root, cur, ws, out, linter, cfg, rng, fin, feats, r,
                        ctx["facts"],
                        history=GR.attempts(graph, cand["behaviour"], cand["direction"]) if CGRAPH else "")
            rows.append(row)
            if row.get("effects") and row["outcome"]["L"] - row["outcome"]["W"] < V.MARGIN and \
                    not (row.get("sentinel") or {}).get("bad"):  # not clearly harmful
                apply_review(row, review_vote(client, bench, row, state, can_revise=not revised), feats)
            print(f"  [b4 {bench}] round {r} {cand['id']}: cover={row.get('coverage')} shift={row.get('shift')} "
                  f"outcome={ {k: (row.get('outcome') or {}).get(k) for k in ('W', 'L', 'n', 'p')} } "
                  f"-> {row['verdict']}", flush=True)
            if row.get("review"):
                print(f"    [{cand['id']}] effects: {effects_view(row['effects'])}\n    [{cand['id']}] review: "
                      f"{row['review']} -> {row['status']}", flush=True)
            if row["status"] == "revise":  # one revision per round: the reviewer's change, measured from scratch
                revised = True
                c2 = {**cand, "id": cand["id"] + "r", "mechanism": (cand["mechanism"] + " REVISED: " + row["review"]["revision"])[:1500]}
                fb = (f"An earlier version of this edit was measured on {row['outcome']['n']} runs. Clear effects: "
                      f"{effects_view(row['effects'])}. Success: {row['outcome']['W']} wins / {row['outcome']['L']} losses. "
                      f"The reviewer asks for this change: {row['review']['revision']}\nThe earlier code:\n```python\n"
                      + GD.code_file(row["_root"], cand).read_text(encoding="utf-8")[:9000] + "\n```")
                row2 = trial(client, bench, tr_split, c2, inc_root, cur, ws, out, linter, cfg, rng, fin, feats, r,
                             ctx["facts"], fb=fb)
                rows.append(row2)
                if row2.get("effects") and row2["outcome"]["L"] - row2["outcome"]["W"] < V.MARGIN and \
                        not (row2.get("sentinel") or {}).get("bad"):
                    apply_review(row2, review_vote(client, bench, row2, state), feats)
                print(f"  [b4 {bench}] round {r} {c2['id']}: shift={row2.get('shift')} outcome={row2.get('outcome')} "
                      f"-> {row2['verdict']} | effects: {effects_view(row2.get('effects'))} | review: "
                      f"{row2.get('review')} -> {row2['status']}", flush=True)
        rd["hypotheses"] = [{**{k: hyps[i].get(k) for k in ("name", "slot", "behaviour", "direction", "observational",
                                                            "when", "when_obs", "sim")},
                             "chosen": i in tried} for i in ranked]
        # stage 4: confirmation on held-out tasks, strongest training evidence first. After a merge, an admitted
        # edit of another slot is placed on the new harness and confirmed against it (its training evidence was
        # measured on the harness before that merge; the held-out branches are measured on the new one).
        merged, results = False, []
        PR.annotate(rows)  # B4_PEER (I-36): each candidate against the others of this round on the same saved runs
        if PR.MODE == "or":  # I-41: atypical saved runs get a resample of the current harness as their reference
            rd["peer_ctrl"] = PR.reroute(rows, lambda forks: resample_at(
                bench, tr_split, forks, cur, inc_root, client, out, cfg, f"peerctl_r{r}",
                {"method": "b4", "phase": "peer_ctrl", "round": r}))
            if rd["peer_ctrl"]:
                print(f"  [b4 {bench}] round {r} source effects: {rd['peer_ctrl']}", flush=True)
        for row in sorted([x for x in rows if x["status"] == "admitted"],
                          key=lambda x: (PR.last(x), x.get("basis") != "success", -(x["outcome"]["W"] - x["outcome"]["L"]),
                                         x["outcome"]["p"], -x.get("gain", 0))):
            root, composed = row["_root"], False
            if PR.blocks(row):
                row.update(status="not_confirmed", decision=(
                    f"NOT SENT TO HELD-OUT CONFIRMATION: on the {row['peer']['n']} saved runs other candidates of this "
                    f"round forked too, it did no better than they did (mean {row['peer']['mean']:+.3f}): its training "
                    f"evidence is what any change shows on those runs"))
                continue
            if CONTROL and not merged:  # is the gain more than what the same extra steps buy blindly?
                row["vs_control"] = vs_control(bench, tr_split, row, cur, inc_root, client, ws, out, cfg, feats, fin)
                vc = row["vs_control"]
                print(f"  [b4 {bench}] round {r} {row['id']} vs blind equal-steps rule: {vc}", flush=True)
                if vc.get("worse"):
                    row.update(status="not_confirmed", decision=(
                        f"NOT ADOPTED: on the same forks, refusing every final answer before step {vc['min_step']} "
                        f"did better ({vc['L']} forks where only the rule succeeded / {vc['W']} where only the edit "
                        f"did): its gain is the extra steps, not the idea"))
                    continue
            if merged:
                root = compose(row["_root"], row, inc_root, ws / "roots" / f"{row['id']}_on_{merged_ids[-1]}") \
                    if MULTI_MERGE else None
                if root is None:
                    row.update(decision="NOT VALIDATED: another edit was adopted in this round and this one was not "
                                        "tested on top of it; its benefit on training runs stands and the idea is open")
                    continue
                composed = True
            vtag = f"{B.TAG}_{bench}_{root.name}_val"
            vdry = D.run_diff(bench, val_split, curv, root, inc_root, client, vtag, None, ref_cache(bench, inc_root),
                              dry=True, workers=cfg["workers"])
            vhit = [s for s, x in zip(curv, vdry) if x.get("branched")]
            vrecs = []
            for k in range(K_VAL):
                vrecs += D.run_diff(bench, val_split, vhit, root, inc_root, client, vtag, out,
                                    ref_cache(bench, inc_root), k=k, workers=cfg["workers"],
                                    label={"method": "b4", "phase": "val", "round": r, "cand": row["id"]})
            tv = otally(vrecs)
            both = pooled(row["outcome"], tv)
            row["val"] = {k: tv[k] for k in ("W", "L", "n", "p", "Wt", "Lt")}
            row["pooled"] = both
            # held-out runs must not contradict the training evidence. Adopted for success: the pooled evidence must
            # stay reliable. Adopted for another benefit: no net loss, and the claimed effect appears again.
            if row["basis"] == "success":
                confirmed = merge_ok(row["outcome"], tv)
            else:
                c = row["review"]["claim"]
                row["val_claim"] = behaviour_shift(compile_metric(c["behaviour"]), c["direction"], vrecs, feats)
                confirmed = tv["W"] - tv["L"] >= 0 and both["W"] - both["L"] >= 0 and row["val_claim"]["shifted"]
            if confirmed:
                lab = {"method": "b4", "phase": "inc_train", "round": r, "cand": row["id"]}
                ttouched, have = row["_touched"], {x["fork_of"]: x for x in row["_recs"] if x["k"] == 0}
                if composed:  # the training branches were run on the harness before this round's merge
                    tdry = D.run_diff(bench, tr_split, cur, root, inc_root, client, f"{B.TAG}_{bench}_{root.name}", None,
                                      ref_cache(bench, inc_root), dry=True, workers=cfg["workers"])
                    ttouched, have = [s for s, x in zip(cur, tdry) if x.get("branched")], {}
                cur = advance(bench, tr_split, cur, {s["trajectory_path"] for s in ttouched}, have, root, inc_root,
                              client, f"{B.TAG}_{bench}_{root.name}", out, cfg, lab)
                val_est = branch_mean(curv, vrecs)
                curv = advance(bench, val_split, curv, {s["trajectory_path"] for s in vhit},
                               {x["fork_of"]: x for x in vrecs if x["k"] == 0}, root, inc_root, client, vtag, out, cfg,
                               {**lab, "phase": "inc_val"})
                inc_root, merged = root, True
                merged_ids.append(row["id"])
                row.update(status="merged", decision=f"ADOPTED for {row['basis']} (held-out runs agree): "
                                                     f"{row['review']['reason']}",
                           verdict=row["verdict"].replace("SUPPORTED on training runs",
                                                          "SUPPORTED and MERGED (held-out runs agree)"))
                results.append(f"merged {row['id']} ({row['slot']}/{row['name']}): train={C.score(cur):.3f} "
                               f"val={C.score(curv):.3f} (val over all {K_VAL} branches per touched run: "
                               f"{val_est:.3f})")
                continue
            row.update(status="not_confirmed", decision=f"NOT ADOPTED: the {row['basis']} benefit measured on training "
                       f"runs was not confirmed on held-out runs ({tv['W']} wins / {tv['L']} losses of {tv['n']}"
                       + (f"; claim {row['val_claim']['as_predicted']} as predicted / {row['val_claim']['opposite']} "
                          f"against" if row.get("val_claim") else "") + ")")
            if row["basis"] == "success":
                row["verdict"] = ("NOT CONFIRMED: gain on training runs, not on held-out runs" if tv["W"] < tv["L"] else
                                  "NOT CONFIRMED: the gain pooled over training and held-out runs is too small to "
                                  "tell from noise")
        rd["result"] = "; ".join(results)
        if not merged:
            rd["result"] = "no merge" if any(x["status"] == "not_confirmed" for x in rows) else "no candidate admitted"
        tested += rows
        ledger += [public(x) for x in rows]
        rd["candidates"] = [public(x) for x in rows]
        stall = 0 if merged else stall + 1
        log["rounds"].append(rd)
        (ws / "ledger.json").write_text(json.dumps(ledger, indent=1, default=str))
        (ws / "log.json").write_text(json.dumps(log, indent=1, default=str))
        print(f"  [b4 {bench}] round {r}: {[(x['id'], x['slot'], x['verdict'].split(':')[0]) for x in rows]} -> "
              f"{rd['result']}", flush=True)
        if EARLY_STOP and stall >= B.STALL_ROUNDS and B.MIN_ROUNDS <= r < cfg["rounds"]:
            log["early_stop"] = {"round": r, "reason": f"{stall} rounds without a merge"}
            break
    lessons: dict = {}
    if X.BAKEOFF and LS.LESSONS:  # B4 v10: general lessons from the training runs (never the held-out ones)
        les = LS.distill(client, bench, usable(shared["h0_train"]), fin, tools, linter, instructions, raw_excerpt, ws,
                         seed=B.SEED)
        log["lessons"] = {k: v for k, v in les.items() if not k.startswith("text")}
        # two finalists when workflows were kept: the rules alone, and the rules with the workflows
        lessons = {"lessons": les.get("text_rules") or ""}
        if les.get("text") and les.get("text") != lessons["lessons"]:
            lessons["lessons+wf"] = les["text"]
        print(f"  [b4 {bench}] lessons: {len(les.get('lessons') or [])} kept, {len(les.get('dropped') or [])} dropped "
              f"({les.get('pairs')} pairs, {les.get('fails')} never-solved)", flush=True)
    if X.BAKEOFF:  # the incumbent against its strongest runners-up, each run in full on the held-out tasks
        pre = inc_root
        inc_root, bk = bakeoff(bench, val_split, tasks["val"][1], tested, inc_root, curv, client, ws, out, cfg,
                               lessons=lessons)
        cf = None
        if BCF.ON and Path(inc_root) != Path(pre):  # B4 I-40: the winner and the incumbent run again, side by side
            nv = max(1, len(tasks["val"][1]))
            crolls = max(bk.get("rolls", 1), -(-GIVEUP_MIN_RUNS // nv))  # the backfit's rolls: it reuses these runs
            win_id = str(bk.get("chosen"))
            cf = BCF.confirm(lambda: _pmap(lambda j: held_out_runs(bench, val_split, tasks["val"][1], j[0], client, out,
                                                                   cfg, crolls, j[1], "_fresh"),
                                           [(inc_root, f"{win_id}:fresh"), (pre, "incumbent:fresh")], 2),
                             curv, X.BAKE_GUARD)
            cf["rolls"] = crolls
            bk["confirm"] = BCF.public(cf)
            print(f"  [b4 {bench}] bake-off confirm: {bk['confirm']}", flush=True)
            if not cf["keep"]:
                inc_root, bk["chosen"] = pre, "incumbent"
        if LS.LESSONS and LS.REFINE and bk.get("chosen") in lessons:  # B4 v11: revise the winning text once
            k = bk["chosen"]
            r2, rlog = refine(bench, tr_split, tasks["train"][1], val_split, tasks["val"][1], inc_root, pre, k, lessons[k], bk,
                              usable(shared["h0_train"]),
                              lambda recs, cur_text, marked: LS.distill(
                                  client, bench, recs, fin, tools, linter, instructions, raw_excerpt, ws / "refine",
                                  seed=B.SEED, current=cur_text, marked=marked, n_solved=LS.REFINE_SOLVED,
                                  wf_batches_n=LS.REFINE_BATCHES, n_workflows=LS.REFINE_WORKFLOWS),
                              client, ws, out, cfg, fresh_ref=cf)
            bk[f"{k}:r2"] = rlog
            if r2 is not None:
                inc_root, bk["chosen"] = r2, f"{k}:r2"
            print(f"  [b4 {bench}] lessons revision: {rlog}", flush=True)
        if END_REVIEW and not fin:  # B4 v12: episodes end through the environment; hold the ending back once
            sig = end_signature(usable(shared["h0_train"]))
            elog: dict = {"signature": sig}
            eroot = end_root(inc_root, sig, ws / "roots" / f"end_review_on_{C.tree_hash(Path(inc_root))[:8]}") if sig else None
            if sig and eroot is None:
                elog["skipped"] = "fails the static gate"
            elif eroot is not None:
                # the harness it wraps won a selection on these tasks, so its runs there overstate it: it is run
                # again (fresh runs) and the two are compared on those
                rs, ro, rn = held_out(bench, val_split, tasks["val"][1], inc_root, client, out, cfg, bk.get("rolls", 1),
                                      f"{bk.get('chosen')}:fresh", fresh="_fresh")
                ref = {"score": rs, "solve": ro}
                sc, so, n = held_out(bench, val_split, tasks["val"][1], eroot, client, out, cfg, bk.get("rolls", 1),
                                     "end_review")
                elog.update(score=round(sc, 4), solve=round(so, 4), n=n, vs=bk.get("chosen"),
                            vs_fresh={"score": round(rs, 4), "solve": round(ro, 4), "n": rn})
                if X.BAKE_GUARD and so < ref.get("solve", 0):
                    elog["guard"] = "fewer full solves than the harness it wraps"
                elif sc > ref.get("score", 0) + X.BAKE_MIN:
                    elog["chosen"] = True
                    inc_root, bk["chosen"] = eroot, f"{bk.get('chosen')}+end_review"
            bk["end_review"] = elog
            print(f"  [b4 {bench}] end review: {elog}", flush=True)
        if GIVEUP_GATE and (fin or END_GIVEUP):  # B4 v13: refuse an ending whose own words say the task was not done
            h0tr = usable(shared["h0_train"])
            esig = None if fin else end_signature(h0tr)
            lits = fail_literals(h0tr, esig) if esig else []
            gsig = giveup_signal(h0tr, fin, sig=esig, lits=lits)
            glog: dict = {"signal": gsig} if fin else {"signal": gsig, "ending": esig, "literals": lits}
            groot = None
            if gsig["enabled"] and not fin:  # no finish tool: the rule sits in front of the ending call
                groot = giveup_end_root(inc_root, ws / "roots" / f"end_giveup_on_{C.tree_hash(Path(inc_root))[:8]}",
                                        esig, lits)
            elif gsig["enabled"]:
                share = finish_share(out, inc_root)
                root_loop = share is not None and share == 0.0
                glog.update(finish_share=share, root_loop=root_loop)
                groot = giveup_root(inc_root, ws / "roots" / f"giveup_on_{C.tree_hash(Path(inc_root))[:8]}"
                                    f"{'_rootloop' if root_loop else ''}", root_loop)
            if gsig["enabled"]:
                if groot is None:
                    glog["skipped"] = "fails the static gate"
                else:
                    nv = max(1, len(tasks["val"][1]))
                    rolls = max(bk.get("rolls", 1), -(-GIVEUP_MIN_RUNS // nv))
                    rs, ro, rn = held_out(bench, val_split, tasks["val"][1], inc_root, client, out, cfg, rolls,
                                          f"{bk.get('chosen')}:fresh", fresh="_fresh")
                    sc, so, n = held_out(bench, val_split, tasks["val"][1], groot, client, out, cfg, rolls,
                                         "giveup_gate")
                    glog.update(score=round(sc, 4), solve=round(so, 4), n=n, rolls=rolls, vs=bk.get("chosen"),
                                vs_fresh={"score": round(rs, 4), "solve": round(ro, 4), "n": rn})
                    if X.BAKE_GUARD and so < ro:
                        glog["guard"] = "fewer full solves than the harness it wraps"
                    elif sc > rs + X.BAKE_MIN:
                        glog["chosen"] = True
                        inc_root, bk["chosen"] = groot, f"{bk.get('chosen')}+giveup_gate"
            bk["giveup_gate"] = glog
            print(f"  [b4 {bench}] give-up gate: {glog}", flush=True)
        if METACOG:  # B4 v14: learned doubt signals at the commit, answered by diagnose -> restart -> best commit
            h0tr = usable(shared["h0_train"])
            msig = None if fin else end_signature(h0tr)
            mlits = fail_literals(h0tr, msig) if msig else []
            prof = doubt_profile(h0tr, fin, msig, mlits) if (fin or msig) else {"on": False, "runs": 0}
            mlog: dict = {"profile": prof}
            if prof["on"]:
                mroot = metacog_root(inc_root, ws / "roots" / f"metacog_on_{C.tree_hash(Path(inc_root))[:8]}",
                                     prof["doubt"], msig)
                if mroot is None:
                    mlog["skipped"] = "fails the static gate"
                else:
                    nv = max(1, len(tasks["val"][1]))
                    rolls = max(bk.get("rolls", 1), -(-GIVEUP_MIN_RUNS // nv))
                    # the final harness won a selection on these tasks: fresh runs of it are the reference
                    rs, ro, rn = held_out(bench, val_split, tasks["val"][1], inc_root, client, out, cfg, rolls,
                                          f"{bk.get('chosen')}:fresh", fresh="_fresh")
                    sc, so, n = held_out(bench, val_split, tasks["val"][1], mroot, client, out, cfg, rolls, "metacog")
                    mlog.update(score=round(sc, 4), solve=round(so, 4), n=n, rolls=rolls, vs=bk.get("chosen"),
                                vs_fresh={"score": round(rs, 4), "solve": round(ro, 4), "n": rn})
                    if X.BAKE_GUARD and so < ro:
                        mlog["guard"] = "fewer full solves than the harness it wraps"
                    elif sc > rs + X.BAKE_MIN:
                        mlog["chosen"] = True
                        inc_root, bk["chosen"] = mroot, f"{bk.get('chosen')}+metacog"
            bk["metacog"] = mlog
            print(f"  [b4 {bench}] metacognitive commit control: {mlog}", flush=True)
        if PRUNE:  # B4 v15: every piece of the final harness must earn its place on fresh held-out runs
            nv = max(1, len(tasks["val"][1]))
            prolls = max(bk.get("rolls", 1), -(-GIVEUP_MIN_RUNS // nv))
            pruned, plog = backfit(bench, val_split, tasks["val"][1], inc_root, client, ws, out, cfg, prolls,
                                   str(bk.get("chosen")))
            if Path(pruned) != Path(inc_root):
                inc_root, bk["chosen"] = pruned, f"{bk.get('chosen')}-" + "-".join(
                    x["dropped"] for x in plog["passes"] if x.get("dropped"))
            bk["backfit"] = plog
        if SIGBOOST:  # B4 v15: residual signature boosting (localise -> design -> test, on the current residuals)
            slog: dict = {"rounds": []}
            esig = None if fin else end_signature(usable(shared["h0_train"]))
            gcache: dict[str, list] = {}

            def grows(path):  # I-18: the rows a guarded response tests, an ending call's row as it is decided
                if path not in gcache:
                    gcache[path] = step_rows(path, fin, esig, decide=True)
                return gcache[path]
            rows_s = grows if GD.GUARD else srows  # one row function for the miner, the designer and the trigger
            nv = max(1, len(tasks["val"][1]))
            srolls = max(bk.get("rolls", 1), -(-GIVEUP_MIN_RUNS // nv))
            lineage = usable(shared["h0_train"]) if SIG_POOL else []  # training runs of the harnesses so far
            for sr in range(1, SIG_ROUNDS + 1):
                C.budget_check(f"b4[{bench}] signature round {sr}")
                rlog: dict = {"round": sr, "harness": Path(inc_root).name}
                rtr: list[dict] = []
                for k in range(SIG_TRAIN_ROLLS):  # the residuals: the current harness on the training tasks
                    rtr += B._evaluate(bench, tr_split, list(tasks["train"][1]), inc_root, client,
                                       f"{B.TAG}_{bench}_{Path(inc_root).name}_sigtrain{k}", out,
                                       workers=cfg["workers"],
                                       label={"method": "b4", "phase": "sig_train", "round": f"s{sr}"})
                rtr = usable(rtr)
                rlog["train"] = {"runs": len(rtr), "score": round(C.score(rtr), 4)}
                if SIG_POOL:
                    seen = {x["trajectory_path"] for x in rtr}
                    pool = [x for x in lineage if x["trajectory_path"] not in seen] + rtr
                    lineage = pool
                    mined = S.mine(sig_infos(pool, fin, esig, rows_s), STEP_FEATURES, bool(fin), k=SIG_K,
                                   current={x["trajectory_path"] for x in rtr if not x["success"]})
                else:
                    pool = None
                    mined = S.mine(sig_infos(rtr, fin, esig, rows_s), STEP_FEATURES, bool(fin), k=SIG_K)
                rlog["mined"] = {k: v for k, v in mined.items() if k != "kept"}
                rlog["signatures"] = [S.public(x) for x in mined["kept"]]
                print(f"  [b4 {bench}] signature round {sr}: {rlog['train']} {rlog['mined']}; kept "
                      f"{[(x['family'], x['score']) for x in mined['kept']]}", flush=True)
                old = done_round(ws, sr, inc_root)  # finished before a restart: taken as it was decided
                if old is not None:
                    rlog, root = {**old[0], "resumed": True}, old[1]
                    if root is not None:
                        inc_root, bk["chosen"] = root, f"{bk.get('chosen')}+{rlog['chosen']}"
                    slog["rounds"].append(rlog)
                    print(f"  [b4 {bench}] signature round {sr}: resumed as finished, chosen {rlog.get('chosen')}",
                          flush=True)
                    if root is None:
                        break
                    continue
                sigs = list(mined["kept"])
                if MCV:  # v18: decisive states measured by resampling, a localisation source next to the signatures
                    dec = mc_decisive(bench, tr_split, rtr, inc_root, client, out, cfg, f"s{sr}", known=pool)
                    rlog["mcv"] = dec["stats"]
                    print(f"  [b4 {bench}] signature round {sr} decisive states: {dec['stats']}", flush=True)
                    if len(dec["cases"]) >= MCV_MIN_CASES:
                        sigs.append(decisive_sig(dec))
                if O.ORACLE:  # I-17: states located with the training references, a source next to the others
                    osg, rlog["oracle"] = oracle_source(bench, tasks, rtr, pool)
                    print(f"  [b4 {bench}] signature round {sr} oracle: {rlog['oracle']}", flush=True)
                    if osg is not None:
                        sigs.append(osg)
                built, designs = [], {j: [] for j in range(len(sigs))}
                held = (val_saved(out, inc_root, val_split, tasks["val"][1],  # I-24: where FEC would judge
                                  curv if Path(inc_root) == start_root() else ()) if WHEN_COST and FEC else None)
                for d in range(max(1, SIG_DESIGNS)):  # one design per signature first: v16's saved calls replay
                    for j, sg in enumerate(sigs):
                        cid = f"{'l' if SIG_POOL else 's'}{sr}{chr(97 + j)}" + (str(d + 1) if d else "")
                        try:
                            cand = sig_design(client, bench, sg, cid, inc_root, rtr, ws, rows_s, pool=pool,
                                              prior=designs[j], held=held)
                            designs[j].append(cand)
                            if cand.get("oracle"):  # A-0025: what the precondition also fires on
                                cand["oracle_precision"] = oracle_precision(cand.get("when"), rtr, rows_s)
                            if CONFINE or GD.GUARD:  # I-14: where the trigger of the response first holds
                                cand["trigger"] = trigger_steps(cand, sg, rtr, rows_s)
                            if GD.GUARD and cand.get("trigger") is not None:  # I-18: the pipeline writes the "where"
                                g = GD.spec(cand, sg, fin, esig, END_FAMILIES)
                                if g is not None:
                                    cand["guard"], cand["slot"] = g, "agent_loop"
                            got = build(client, bench, tr_split, cand, inc_root, rtr, ws, linter, cfg)
                            built.append((cand, got, j))
                            rlog.setdefault("built", []).append(
                                {"id": cid, "slot": cand["slot"], "kind": cand["edit_type"], "name": cand["name"],
                                 "touched": got["map"]["touched"], "n": got["map"]["n"], "family": sg["family"],
                                 "guard": bool(cand.get("guard")),
                                 **({"when_cost": cand["when_cost"]} if cand.get("when_cost") else {}),
                                 **({"confine": {k: got["confine"][k] for k in (
                                     "target", "inside", "early", "outside", "precision", "recall")}}
                                    if got.get("confine") else {}),
                                 **({"oracle_precision": cand["oracle_precision"],
                                     "oracle_prompt": cand.get("oracle_prompt")} if cand.get("oracle") else {}),
                                 **({"prior_art": cand["prior_art"]} if cand.get("prior_art") else {})})
                        except (ValueError, Reject) as e:
                            rlog.setdefault("not_built", []).append(
                                {"id": cid, "why": str(e)[:300], **({"prior_art": {"arm": PA.arm(cid)}} if PA.ON else {})})
                if built and SIG_SCREEN > 0:  # v17: counterfactual screen on training forks, before held-out runs
                    scr = _pmap(lambda b: sig_screen(bench, tr_split, b[0], b[1], inc_root, rtr, sigs[b[2]],
                                                     client, out, cfg), built, 1 if bench == "appworld" else PAR)
                    rlog["screen"] = {b[0]["id"]: x for b, x in zip(built, scr)}
                    print(f"  [b4 {bench}] signature round {sr} screen: {rlog['screen']}", flush=True)
                    built = [b for b, x in sorted(zip(built, scr), key=lambda p: -p[1]["net"]) if x["pass"]]
                rolls = max(srolls, RACE_ROLLS) if RACE else srolls
                fe, judged, drys, vsaved = None, [], {}, []
                if built and (FP_GATE or FEC):  # what each design changes on the current harness's saved val runs
                    vsaved = val_saved(out, inc_root, val_split, tasks["val"][1],
                                       curv if Path(inc_root) == start_root() else ())
                if built and FP_GATE:  # v19c: a design that changes no saved held-out run is not raced
                    built, rlog["fp_gate"] = fp_gate(bench, val_split, tasks["val"][1], built, inc_root, client,
                                                     out, cfg, srcs=vsaved, drys=drys)
                    print(f"  [b4 {bench}] signature round {sr} footprint gate: {rlog['fp_gate']}", flush=True)
                if built and FEC:  # I-14: designs touching few saved held-out runs are judged footprint-exactly
                    fe = fec_judge(bench, val_split, vsaved, [(b[0]["id"], b[1]["root"]) for b in built], inc_root,
                                   client, out, cfg, drys=drys)
                    rlog["fec"] = {"runs": fe["runs"], "judged": fe["sel"]["judged"], "z": fe["sel"]["z"],
                                   "passed": fe["sel"]["passed"], "rows": fe["log"]}
                    print(f"  [b4 {bench}] signature round {sr} FEC: {json.dumps(rlog['fec'], default=str)[:1500]}",
                          flush=True)
                    judged = [b for b in built if b[0]["id"] in fe["rows"]]
                racing = [b for b in built if b not in judged][:RACE_MAX]  # the rest race, as before
                built = judged + racing
                if built:
                    # the current harness won a selection on these tasks: fresh runs of it are the reference
                    rr = race(bench, val_split, tasks["val"][1], [(b[0]["id"], b[1]["root"]) for b in racing], client,
                              out, cfg, rolls, ref=(f"{bk.get('chosen')}:fresh", inc_root)) if racing else \
                        {"rows": {}, "ref": {}, "ref_runs": [], "runs": {}}
                    rr["rows"].update(fe["rows"] if fe else {})
                    rs, ro, rn = rr["ref"].get(rolls) or (fe["rows"][judged[0][0]["id"]]["base"] + (fe["runs"],))
                    # B4_NULLCAL: the margin the best of the racing contenders needs (else B4_BAKE_MIN)
                    need = NC.margin_needed(rr.get("ref_runs") or [], len(racing), rolls, RACE_KEEP, RACE, extra=(
                        NC.saved_runs(out, inc_root, val_split, tasks["val"][1]) if NC.NULLCAL and NC.POOL else ()),
                        arms=[x for v in (rr.get("runs") or {}).values() for x in v]) if racing else None
                    rlog["vs_fresh"] = {"score": round(rs, 4), "solve": round(ro, 4), "n": rn, "rolls": rolls,
                                        "need": need}
                    wins = {}  # signature -> (gain over its reference, cand, root) of its best response that won
                    for cand, got, j in built:
                        row = {"id": cand["id"], **rr["rows"][cand["id"]]}
                        # the reference over as many rolls; a judged response: the saved runs it was judged on
                        rs_k, ro_k = row.get("base") or rr["ref"][row["rolls"]][:2]
                        gain = row["score"] - rs_k
                        if row["out_at"]:
                            row["raced_out"] = row["out_at"]
                        elif X.BAKE_GUARD and row["solve"] < ro_k:
                            row["guard"] = "fewer full solves than the current harness"
                        elif gain > row.get("need", need) and (j not in wins or gain > wins[j][0]):
                            wins[j] = (gain, cand, got["root"])  # a judged response: its own bound, z * SE
                        rlog.setdefault("val", []).append(row)
                    if wins:
                        top = sorted(wins.values(), key=lambda w: -w[0])
                        pick = (top[0][2], [top[0][1]["id"]], top[0][0])
                        fec_pick = bool(fe) and top[0][1]["id"] in fe["rows"]  # I-14b: judged on its footprint
                        options = [(pick, fec_pick)]  # tried in turn: a stack, then the single it was built on
                        sf = None  # the stack's FEC judgment, if it had one
                        if SIG_STACK and len(top) > 1:  # v17: winners of different signatures, stacked
                            sroot, ids = stack_root(ws, [(w[1], w[2]) for w in top], inc_root)
                            if len(ids) > 1:
                                key = "stack:" + "+".join(ids)
                                sf = fec_judge(bench, val_split, vsaved, [(key, sroot)], inc_root, client, out, cfg) \
                                    if fe and judged else None
                                if sf and key in sf["rows"]:  # judged as its parts were, on the same saved runs
                                    srow = sf["rows"][key]
                                    sgain, sbase = srow["score"] - srow["base"][0], srow["base"][1]
                                else:
                                    st = race(bench, val_split, tasks["val"][1], [(key, sroot)], client, out, cfg, rolls)
                                    srow = st["rows"][key]
                                    sgain, sbase = srow["score"] - rs, ro
                                rlog["stack"] = {"ids": ids, **srow}
                                if sgain > pick[2] and not (X.BAKE_GUARD and srow["solve"] < sbase):
                                    options = [((sroot, ids, sgain), bool(srow.get("fec")))] + (
                                        options if STACK_FALLBACK else [])

                        def _confirm(pk, fp):
                            if fp and not FEC_CONFIRM:
                                return {"pass": True, "skipped": "judged footprint-exactly at a family-wise bound"}
                            if NC.CONFIRM <= 0:
                                return None
                            wid = "+".join(pk[1])  # B4_NULLCAL_CONFIRM: only fresh rolls of winner and reference decide
                            cf = NC.confirm(lambda side, k: _roll(
                                bench, val_split, tasks["val"][1], pk[0] if side == "winner" else inc_root, client,
                                out, cfg, k, wid if side == "winner" else f"{bk.get('chosen')}:fresh",
                                f"_confirm_{wid}"), NC.CONFIRM, extra_ref=(
                                NC.saved_runs(out, inc_root, val_split, tasks["val"][1]) if NC.POOL else ()))
                            print(f"  [b4 {bench}] signature round {sr} confirmation of {wid}: {cf}", flush=True)
                            return cf

                        adopted, cf, tried = adopt_first(options, _confirm)
                        if cf is not None:
                            rlog["confirm"] = cf
                        if len(tried) > 1:
                            rlog["confirm_tried"] = tried
                        if adopted is not None:
                            rlog["chosen"] = "+".join(adopted[1])
                            key = adopted[1][0] if len(adopted[1]) == 1 else "stack:" + "+".join(adopted[1])
                            got = ((fe or {}).get("drawn") or {}).get(key) or ((sf or {}).get("drawn") or {}).get(key)
                            if INHERIT and got and NC.saved_runs(out, adopted[0], val_split, tasks["val"][1]) == []:
                                runs = inherit_runs(got[2], got[0], got[1])
                                rlog["inherit"] = {"runs": inherit(out, bench, adopted[0], runs),
                                                   "forks": sum(r["via"] == "fork" for r in runs), "of": len(got[2])}
                            inc_root, bk["chosen"] = adopted[0], f"{bk.get('chosen')}+{rlog['chosen']}"
                            rlog["chosen_root"] = str(adopted[0])
                slog["rounds"].append(rlog)
                (ws / "sigboost.json").write_text(json.dumps(slog, indent=1, default=str))  # every round, as it ends
                print(f"  [b4 {bench}] signature round {sr}: {json.dumps(rlog, default=str)[:1500]}", flush=True)
                if not rlog.get("chosen"):
                    break  # nothing adopted: the residuals stay the same
            bk["sigboost"] = slog
            if PRUNE and any(r.get("chosen") for r in slog["rounds"]):  # pieces made redundant by the new ones
                pruned, plog = backfit(bench, val_split, tasks["val"][1], inc_root, client, ws, out, cfg, srolls,
                                       str(bk.get("chosen")))
                if Path(pruned) != Path(inc_root):
                    inc_root, bk["chosen"] = pruned, f"{bk.get('chosen')}-" + "-".join(
                        x["dropped"] for x in plog["passes"] if x.get("dropped"))
                bk["backfit_final"] = plog
        log["bakeoff"] = bk
        if bk.get("chosen") not in (None, "incumbent"):
            merged_ids.append(f"{bk['chosen']}(bakeoff)")
        print(f"  [b4 {bench}] bake-off: {bk}", flush=True)
    # ---- freeze and test
    log["final"] = {"root": str(inc_root), "merged": merged_ids, "train": C.score(cur), "val": C.score(curv)}
    (ws / "final.json").write_text(json.dumps(log["final"], indent=1, default=str))
    if os.environ.get("B4_NO_TEST") == "1":  # I-75: a stage of a longer pipeline; the test set is not touched here
        (ws / "log.json").write_text(json.dumps(log, indent=1, default=str))
        return {"log": log, "test": []}
    C.budget_check(f"b4[{bench}] test")
    h0_test = usable(shared.get("h0_test") or [])
    base = C.score(h0_test) if h0_test else 0.0
    if merged_ids:
        ts = tasks["test"][0]
        if h0_test:  # branch estimate: forks of the saved H0 test runs (needs their trajectory files)
            tag = f"{B.TAG}_{bench}_testfork"
            tdry = D.run_diff(bench, ts, h0_test, inc_root, C.H0_ROOT, client, tag, None, ref_cache(bench, C.H0_ROOT),
                              dry=True, workers=cfg["workers"])
            hit = [s for s, x in zip(h0_test, tdry) if x.get("branched")]
            trecs = []
            for k in range(K_TEST):
                trecs += D.run_diff(bench, ts, hit, inc_root, C.H0_ROOT, client, tag, out, ref_cache(bench, C.H0_ROOT),
                                    k=k, workers=cfg["workers"], label={"method": "b4", "phase": "test_branch"})
            log["test_branch"] = {**D.estimate(h0_test, trecs), "k": K_TEST, "map": D.divergence_map(tdry)}
        else:  # the H0 test records have no trajectory files: no branch estimate, the full re-run still decides
            log["test_branch"] = {"skipped": "H0 test runs have no trajectory files"}
        test = B._evaluate(bench, ts, tasks["test"][1], inc_root, client, f"{B.TAG}_{bench}_test", out,
                           workers=cfg["workers"], label={"method": "b4", "phase": "test"})
    else:  # the final harness is H0: its test runs are the shared H0 test runs
        log["test_branch"] = {"base": round(base, 4), "est": round(base, 4), "gain": 0.0, "n": len(h0_test), "touched": 0}
        test = list(shared.get("h0_test") or [])
    print(f"  [b4 {bench}] test_branch: {log['test_branch']}", flush=True)
    log["test"] = {"success": C.score(test), "n": len(test), "rerun": bool(merged_ids)}
    h0_test_all = [x for x in (shared.get("h0_test") or []) if not x.get("error")]
    if CONTROL and TEST_CONTROL and merged_ids and h0_test_all and fin:  # the final harness against the blind rule at its own length
        tsteps = sum(x.get("steps") or 0 for x in test) / max(1, len(test))
        hsteps = sum(x.get("steps") or 0 for x in h0_test_all) / max(1, len(h0_test_all))
        log["test_control"] = {"b4_steps": round(tsteps, 1), "h0_steps": round(hsteps, 1)}
        if hsteps and tsteps >= CONTROL_RATIO * hsteps:
            n = max(1, round(tsteps))
            croot = control_root(Path(C.H0_ROOT), n, ws / "roots" / f"control_h0_test_n{n}")
            ctest = B._evaluate(bench, tasks["test"][0], tasks["test"][1], croot, client, f"{B.TAG}_{bench}_testctrl",
                                out, workers=cfg["workers"], label={"method": "b4", "phase": "test_control", "min_step": n})
            log["test_control"].update(min_step=n, success=C.score(ctest), n=len(ctest),
                                       steps=round(sum(x.get("steps") or 0 for x in ctest) / max(1, len(ctest)), 1))
        print(f"  [b4 {bench}] test vs blind equal-steps rule: {log['test_control']}", flush=True)
    recs = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()] if out.exists() else []
    spent = lambda x: max(0, (x.get("tokens") or 0) - (x.get("tokens_replayed") or 0))  # noqa: E731 - replayed: not paid
    log["cost"] = {"episodes": len(recs), "tokens": sum(spent(x) for x in recs),
                   "evolution_tokens": sum(spent(x) for x in recs if x.get("phase") not in ("test", "test_branch"))}
    (ws / "log.json").write_text(json.dumps(log, indent=1, default=str))
    return {"log": log, "test": test}
