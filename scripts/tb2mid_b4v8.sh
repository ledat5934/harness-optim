#!/usr/bin/env bash
# B4 v8 on the larger TB2 protocol (same H0, seed and budget as b4tb2m, section 31): graded outcome, fidelity critic,
# target order, rehearsal panel (baselines/b4_v8.py, all on by default). 8 ideas are proposed and rehearsed per
# round, the 5 best rehearsed get code. Resume-safe: run it again after an interruption.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
O=results/tb2mid; mkdir -p "$O/logs"
export PYTHONPATH="$ROOT" PYTHONUNBUFFERED=1
L="$O/logs/b4v8_terminal_bench2.log"
B4_PROTOCOL=tb2mid B4_COMP=1 B4_RESUME=1 B4_TAG="${B4_TAG:-b4tb2v8}" B4_SEED=0 B4_ROUNDS="${B4_ROUNDS:-2}" B4_LEARN=1 \
  B4_SENTINEL=1 B4_CLUSTER=1 H0_VAL_ROLLS=2 B4_K_VAL=2 B4_N_HYP=8 B4_N_CAND=5 B4_N_PROBE=12 B4_N_SCREEN=32 \
  python3 -W ignore scripts/run_b4_cmp.py terminal_bench2 >> "$L" 2>&1 \
  && echo B4V8_TB2MID_DONE >> "$L"
