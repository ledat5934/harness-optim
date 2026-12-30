#!/bin/bash
# usage: pipeline_run.sh optimise|test browsecomp_plus|appworld|terminal_bench2      (PIPE_MAIN: another script with the same arguments)
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export RESULTS_SUFFIX=luna6low LLM_TIMEOUT=600 LLM_AUTH_WAIT_MAX_N=${LLM_AUTH_WAIT_MAX_N:-400} B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_METACOG=0 B4_GUARD=0
PY=/root/bcp-venv/bin/python
case "$2" in
  appworld)
    PY=/root/aw-venv/bin/python
    export JAVA_HOME=${JAVA_HOME:-} APPWORLD_ROOT=/root/appworld_root APPWORLD_EXPERIMENT=${APPWORLD_EXPERIMENT:-v30} APPWORLD_TRAIN_CHECKS=1 EPISODE_WARM=1 EPISODE_SEATS_FILE=${EPISODE_SEATS_FILE:-$PWD/results/v30/seats_appworld} AW_PROCS=${AW_PROCS:-8}
    export LLM_CONCURRENCY=${LLM_CONCURRENCY:-40} I69_WORKERS=${I69_WORKERS:-8} PIPE_MEASURE=${PIPE_MEASURE:-4};;
  browsecomp_plus)
    export BCP_JVM_HEAP=${BCP_JVM_HEAP:-3g} BCP_INDEX_KEEP_MB=${BCP_INDEX_KEEP_MB:-4000}
    export JAVA_TOOL_OPTIONS="$JAVA_TOOL_OPTIONS -XX:MinHeapFreeRatio=10 -XX:MaxHeapFreeRatio=25 -XX:G1PeriodicGCInterval=60000"
    export MALLOC_ARENA_MAX=2 MALLOC_MMAP_THRESHOLD_=131072   # freed memory goes back to the machine: with a heap for each of its 60 threads this process kept 3 GB
    export SEEK_SEATS=${SEEK_SEATS:-8} SEEK_MIN_MB=${SEEK_MIN_MB:-3000}
    export LLM_CONCURRENCY=${LLM_CONCURRENCY:-64} I69_WORKERS=${I69_WORKERS:-12} PIPE_MEASURE=${PIPE_MEASURE:-2};;
  terminal_bench2)
    export TB2_TRAIN_CHECKS=1 TB2_MIN_FREE_GB=0 TB2_LARGE_GB=6.5 TB2_START_GB=3.5 TB2_SEATS=${TB2_SEATS:-20} TB2_SEATS_FILE=${TB2_SEATS_FILE:-$PWD/results/v30/seats} TB2_FIRST=_try_
    export LLM_CONCURRENCY=${LLM_CONCURRENCY:-40} I69_WORKERS=${I69_WORKERS:-16} PIPE_MEASURE=${PIPE_MEASURE:-14};;
esac
[ "$1" = test ] && unset APPWORLD_TRAIN_CHECKS TB2_TRAIN_CHECKS
mkdir -p "${PIPE_WS:-results/v30}/$2"
exec $PY -W ignore "${PIPE_MAIN:-scripts/pipeline_run.py}" "$@"
