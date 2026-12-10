# A-0017: footprint of AppWorld v18 round-1 designs on saved held-out runs (I-14 step 1)

Run: `scripts/fec_offline.py appworld --round 1 --dry-only` (B's 0ab67d51, cherry-picked; 230 tests pass).
Current harness: `bake_lessonseefcd9_on_a2164e8a`. Saved held-out runs: 180 (30 val tasks x 6 runs: 3 bake-off rolls + 3 fresh rolls). No model call.

| design | faithful / runs | coverage | touched | share | at first call | median divergence position | race margin (rolls) |
|---|---|---|---|---|---|---|---|
| l1a  | 180 / 180 | 1.0 | 148 | 0.822 | 0   | 0.67 | -0.0136 (3) |
| l1a2 | 180 / 180 | 1.0 | 180 | 1.000 | 180 | 0.00 | -0.0444 (1) |
| l1a3 | 180 / 180 | 1.0 | 0   | 0.000 | 0   | -    | -0.0420 (2) |
| l1b3 | 180 / 180 | 1.0 | 180 | 1.000 | 0   | 0.09 | +0.0068 (3), adopted |

No terminal divergences for any design.

## Against the criteria
- (d) coverage >= 0.5: yes. Coverage is 1.0 for every design, so the dry replay is faithful on all 180 saved runs.
- (a) a design that touches <= 30% of val runs: only l1a3, and it touches 0%. The three designs that do something
  touch 82-100%. l1a2 changes the first request of every run (180/180 at call 0). On AppWorld, SIGBOOST builds broad
  edits, so without CONFINE, FEC costs about as much as the race.
- (c) pending. Step 2 is running only for l1a (`--ids l1a --kf 2`, 4 workers, so the main v18 run keeps its quota).
  Estimated cost: 296 forks from about 67% into the run, plus at most 148 resamples. I did not run l1b3 or l1a2.
  Both touch 100% from the start, so each would cost about 3 full val rolls, the same as the race.

## Finding: the race spent 2 rolls on a design with exactly zero effect on val
l1a3 changes none of the 180 saved val runs: every model request and every executed action is identical under it.
Its true effect on the val distribution is 0 (coupling argument: same path up to a divergence that never comes).
The race still ran it for 2 rolls (120 val runs, plus references) and measured -0.042.
That number is the race's noise on a null edit. It is 6x the margin l1b3 was adopted on (+0.0068, 3 rolls).
Two consequences, both pipeline-level:
1. **Zero-footprint gate before the race.** Do the dry replay on the incumbent's saved val runs. If the edit touches
   none, its val effect is exactly 0, so it cannot clear any margin above 0. Skip the race. The cost is one dry
   replay, with no model call.
2. **The nullcal threshold is needed on AppWorld too.** A null design moved the race margin by 0.04 in 2 rolls. The
   +0.0068 adoption in round 1 is inside that noise. B-0010's permutation threshold (0.02-0.03 at 3 rolls) would have
   rejected it.
