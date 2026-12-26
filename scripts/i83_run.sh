#!/bin/bash
# I-83. usage: i83_run.sh base|keep|testbase|lab|choose|confirm|analyse|test BENCH
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root} RESULTS_SUFFIX=luna6low APPWORLD_EXPERIMENT="i83" AW_PROCS=${AW_PROCS:-6} APPWORLD_TRAIN_CHECKS=1
export B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0 LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-20}
case "${@: -1}" in appworld) PY=/root/aw-venv/bin/python; export EPISODE_WARM=1 I83_SEATS=${I83_SEATS:-12};; *) PY=/root/bcp-venv/bin/python;; esac
exec $PY -W ignore scripts/i83_run.py "$@"
