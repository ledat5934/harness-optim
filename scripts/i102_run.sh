#!/bin/bash
# I-102. usage: i102_run.sh split|lab|choose|confirm|analyse BENCH
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root} RESULTS_SUFFIX=luna6low APPWORLD_EXPERIMENT="i102"
export B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0 LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-20}
case "$2" in appworld) PY=/root/aw-venv/bin/python;; *) PY=/root/bcp-venv/bin/python;; esac
export BCP_JVM_HEAP=${BCP_JVM_HEAP:-3g}
export BCP_INDEX_KEEP_MB=${BCP_INDEX_KEEP_MB:-5000}  # finished indexes may take this much disk together
export JAVA_TOOL_OPTIONS="$JAVA_TOOL_OPTIONS -XX:MinHeapFreeRatio=10 -XX:MaxHeapFreeRatio=25 -XX:G1PeriodicGCInterval=60000"  # an idle JVM gives its memory back
exec $PY -W ignore scripts/i102_run.py "$@"
