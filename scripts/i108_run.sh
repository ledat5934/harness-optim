#!/bin/bash
# I-108. usage: i108_run.sh start|search|choose|test
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export RESULTS_SUFFIX=luna6low TB2_MIN_FREE_GB=0 TB2_LARGE_GB=${TB2_LARGE_GB:-6.5} I106_MEASURE=${I106_MEASURE:-14} I69_WORKERS=${I69_WORKERS:-16} TB2_SEATS=${TB2_SEATS:-20} TB2_SEATS_FILE=${TB2_SEATS_FILE:-results/i108/seats} TB2_FIRST=_try_ TB2_START_GB=${TB2_START_GB:-3.5}
export B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0 LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-64}
exec /root/bcp-venv/bin/python -W ignore scripts/i108_run.py "$@"
