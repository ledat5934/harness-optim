#!/bin/bash
# Early test of I-102. usage: i102_probe.sh ceiling|wall browsecomp_plus
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export RESULTS_SUFFIX=luna6low BCP_JVM_HEAP=${BCP_JVM_HEAP:-1g} LLM_TIMEOUT=600 LLM_CONCURRENCY=${LLM_CONCURRENCY:-6} PYTHONPATH=$PWD
exec /root/bcp-venv/bin/python -W ignore scripts/i102_probe.py "$@"
