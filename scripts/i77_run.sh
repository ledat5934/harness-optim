#!/bin/bash
# I-77. usage: i77_run.sh lab|choose|confirm|analyse|control BENCH
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root} RESULTS_SUFFIX=luna6low APPWORLD_EXPERIMENT="i77"
export B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0 LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-20}
case "${@: -1}" in appworld) PY=/root/aw-venv/bin/python;; *) PY=/root/bcp-venv/bin/python;; esac
exec $PY -W ignore scripts/i77_run.py "$@"
