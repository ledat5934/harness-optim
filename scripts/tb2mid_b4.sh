#!/usr/bin/env bash
# B4 (v7t: evaluation-power changes, all on by default) on the larger TB2 protocol. Resume-safe: run it again after
# an interruption. 5 ideas get code per round (the finish-time idea included); probe 12 / screen 32 branches.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
O=results/tb2mid; mkdir -p "$O/logs"
export PYTHONPATH="$ROOT" PYTHONUNBUFFERED=1
B4_PROTOCOL=tb2mid B4_COMP=1 B4_RESUME=1 B4_TAG="${B4_TAG:-b4tb2m}" B4_SEED=0 B4_ROUNDS="${B4_ROUNDS:-2}" B4_LEARN=1 \
  B4_SENTINEL=1 B4_CLUSTER=1 H0_VAL_ROLLS=2 B4_K_VAL=2 B4_N_CAND=5 B4_N_PROBE=12 B4_N_SCREEN=32 \
  python3 -W ignore scripts/run_b4_cmp.py terminal_bench2 >> "$O/logs/b4_terminal_bench2.log" 2>&1 \
  && echo B4_TB2MID_DONE >> "$O/logs/b4_terminal_bench2.log"
