#!/bin/bash
# B1 with the right to write a search tool that calls the model (the interface and the limits of I-85), from H0, one model in every role, as many runs as the search of I-105, on train and val only.
# usage: b1k_run.sh [SEED]; writes results/medium_luna6low/runs/b1k[s<SEED>]/browsecomp_plus. No test run.
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export RESULTS_SUFFIX=luna6low B1_TOOL=2 B1_DESIGNER= B1_ROUNDS=${B1_ROUNDS:-75} BCP_JVM_HEAP=3g B1_SEED=${1:-0} LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-20} PYTHONPATH=$PWD PYTHONUNBUFFERED=1
export BCP_INDEX_KEEP_MB=${BCP_INDEX_KEEP_MB:-5000}  # finished indexes may take this much disk together
export JAVA_TOOL_OPTIONS="$JAVA_TOOL_OPTIONS -XX:MinHeapFreeRatio=10 -XX:MaxHeapFreeRatio=25 -XX:G1PeriodicGCInterval=60000"  # an idle JVM gives its memory back
exec /root/bcp-venv/bin/python -W ignore scripts/run_baselines.py --protocol medium --bench browsecomp_plus --method b1
