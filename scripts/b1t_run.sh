#!/bin/bash
# B1 with the right to write the search tool and its index as well (the interface and the limits of I-89), from H0, on train and val only.
# usage: b1t_run.sh [SEED]; writes results/medium_luna6low/runs/b1t[s<SEED>]/browsecomp_plus. No test run.
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export RESULTS_SUFFIX=luna6low B1_TOOL=1 B1_SEED=${1:-0} LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-20} PYTHONPATH=$PWD PYTHONUNBUFFERED=1
exec /root/bcp-venv/bin/python -W ignore scripts/run_baselines.py --protocol medium --bench browsecomp_plus --method b1
