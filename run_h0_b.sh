#!/usr/bin/env bash
# Lượt chạy H0 của riêng B (cùng code H0, cùng model, cùng danh sách bài với A), để pipeline B4 có lượt train/val
# kèm trajectory để rẽ nhánh. Chạy từ thư mục gốc của repo. Resume được (--redo-errors chạy lại lượt lỗi hạ tầng).
#   bash ../collab/run_h0_b.sh <browsecomp_plus|appworld|terminal_bench2>
set -uo pipefail
bench=${1:?benchmark}
set -a; . ./.env; set +a
export PYTHONPATH=$PWD PYTHONUNBUFFERED=1 RESULTS_SUFFIX=${RESULTS_SUFFIX:-luna6lowB} AW_PROCS=${AW_PROCS:-5}
export JAVA_HOME=${JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")} APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root}
case "$bench" in
  browsecomp_plus) PY=/root/bcp-venv/bin/python; P=medium; K=3; V=1; W=10; export LLM_CONCURRENCY=${LLM_CONCURRENCY:-16} ;;
  appworld) PY=/root/aw-venv/bin/python; P=medium; K=3; V=3; W=5 ;;
  terminal_bench2) PY=python3; P=tb2mid; K=2; V=2; W=3 ;;
  *) echo "benchmark không hợp lệ" >&2; exit 2 ;;
esac
O=results/$([ $P = medium ] && echo medium || echo tb2mid)_$RESULTS_SUFFIX; mkdir -p "$O/logs"
for pass in 1 2; do  # lượt 2 chỉ chạy lại các lượt lỗi hạ tầng
  for r in $(seq 1 $K); do $PY -W ignore scripts/run_h0.py --protocol $P --bench $bench --workers $W --phase train --roll $r --redo-errors; done
  for r in $(seq 1 $V); do $PY -W ignore scripts/run_h0.py --protocol $P --bench $bench --workers $W --phase val --roll $r --redo-errors; done
  $PY -W ignore scripts/run_h0.py --protocol $P --bench $bench --workers $W --phase test --roll 1 --redo-errors
done >> "$O/logs/h0_$bench.log" 2>&1
echo "H0_${bench}_DONE" >> "$O/logs/h0_$bench.log"
