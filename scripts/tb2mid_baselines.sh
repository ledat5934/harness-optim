#!/usr/bin/env bash
# B1, B2, B3 on the larger TB2 protocol (tb2mid), on the same shared H0 as B4 (results/tb2mid/h0_terminal_bench2.jsonl).
# Sequential (each uses docker task containers); done markers make it resume-safe per method. Run it detached.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
set -a; . ./.env; set +a
O=results/tb2mid; mkdir -p "$O/logs"
export PYTHONPATH="$ROOT" PYTHONUNBUFFERED=1
for m in ${METHODS:-b1 b2 b3}; do
  [ -f "$O/logs/${m}_terminal_bench2.done" ] && continue
  python3 -W ignore scripts/run_baselines.py --protocol tb2mid --bench terminal_bench2 --method "$m" \
    --workers "${WORKERS:-3}" >> "$O/logs/${m}_terminal_bench2.log" 2>&1 && touch "$O/logs/${m}_terminal_bench2.done"
done
echo TB2MID_BASELINES_DONE >> "$O/logs/baselines_terminal_bench2.log"
