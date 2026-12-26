#!/bin/bash
# I-80 measurement check. usage: i80_rejudge.sh BENCH HOST...
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root} RESULTS_SUFFIX=luna6low LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-20}
exec /root/bcp-venv/bin/python -W ignore scripts/i80_rejudge.py "$@"
