#!/usr/bin/env bash
# H0 runs of the larger TB2 protocol (tb2mid). The tb2small records are copied in first (same harness, same tasks),
# so only the added tasks run here: train x 2 rolls, test x 1. A second pass redoes infra errors only.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
W="${1:-3}"; O=results/tb2mid; mkdir -p "$O/logs"
export PYTHONPATH="$ROOT" PYTHONUNBUFFERED=1
[ -f "$O/h0_terminal_bench2.jsonl" ] || cp results/tb2small/h0_terminal_bench2.jsonl "$O/h0_terminal_bench2.jsonl"
for pass in 1 2; do
  for ph in "train 1" "train 2" "test 1"; do set -- $ph
    python3 -W ignore scripts/run_h0.py --protocol tb2mid --bench terminal_bench2 --workers "$W" --phase "$1" \
      --roll "$2" --redo-errors >> "$O/logs/h0_terminal_bench2.log" 2>&1
  done
done
echo H0_TB2MID_DONE >> "$O/logs/h0_terminal_bench2.log"
