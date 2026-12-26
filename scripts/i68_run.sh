#!/bin/bash
# I-68 step 0. usage: i68_run.sh STAGE BENCH   (STAGE: prep | S | A | H). Each benchmark has its own interpreter.
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root} RESULTS_SUFFIX=luna6low APPWORLD_EXPERIMENT="i68_$1"
export B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0 LLM_TIMEOUT=600
case $2 in appworld) PY=/root/aw-venv/bin/python;; *) PY=/root/bcp-venv/bin/python;; esac
exec $PY -W ignore scripts/i68_step0.py "$1" "$2"
