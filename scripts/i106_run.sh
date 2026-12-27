#!/bin/bash
# I-106. usage: i106_run.sh search|choose|test BENCH
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root} RESULTS_SUFFIX=luna6low APPWORLD_EXPERIMENT="i106" AW_PROCS=${AW_PROCS:-8} APPWORLD_TRAIN_CHECKS=1
export B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0 LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-24}
case "$2" in appworld) PY=/root/aw-venv/bin/python; export EPISODE_WARM=1;; *) PY=/root/bcp-venv/bin/python;; esac
exec $PY -W ignore scripts/i106_run.py "$@"
