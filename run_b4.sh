#!/usr/bin/env bash
# Chạy pipeline B4 (bản trên nhánh hiện tại) trên một benchmark, chỉ phần pipeline tự làm: mọi bước viết tay tắt.
# Chạy từ thư mục gốc của repo harness-optim. Resume được: chạy lại cùng lệnh sau khi bị ngắt.
#   bash ../collab/run_b4.sh <browsecomp_plus|appworld|terminal_bench2> <TAG> [SEED]
# Kết quả: results/medium_${RESULTS_SUFFIX}/ (TB2: results/tb2mid_${RESULTS_SUFFIX}/), log ở .../logs/<TAG>_<bench>.log.
# Mỗi lần chạy một TAG riêng (vd A dùng b4v8/b4tb2v8, B dùng b4B<số>). Biến môi trường khác vẫn ghi đè được.
set -uo pipefail
bench=${1:?benchmark}; tag=${2:?TAG}; seed=${3:-0}
[ -f baselines/b4_comp.py ] || { echo "chạy từ thư mục gốc của repo" >&2; exit 2; }
set -a; . ./.env; set +a
export PYTHONPATH=$PWD PYTHONUNBUFFERED=1 RESULTS_SUFFIX=${RESULTS_SUFFIX:-luna6lowB}
export JAVA_HOME=${JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")} APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root}
# chỉ phần pipeline tự làm (quy tắc 1): v12-v14 và luật đối chứng viết tay đều tắt
PIPE="B4_METACOG=0 B4_END_REVIEW=0 B4_GIVEUP_GATE=0 B4_END_GIVEUP=0 B4_BAKE_CONTROLS=0 B4_TEST_CONTROL=0 B4_K_TEST=0
 B4_SIGBOOST=1 B4_COMP=1 B4_RESUME=1 B4_TAG=$tag B4_SEED=$seed B4_LEARN=1 B4_SENTINEL=1 B4_CLUSTER=1 B4_N_HYP=8 B4_N_CAND=5 B4_K_VAL=2"
case "$bench" in
  browsecomp_plus) PY=/root/bcp-venv/bin/python; L=results/medium_$RESULTS_SUFFIX/logs
    EXTRA="B4_PROTOCOL=medium B4_ROUNDS=3 H0_VAL_ROLLS=1 B4_WORKERS=${B4_WORKERS:-10} LLM_CONCURRENCY=${LLM_CONCURRENCY:-16}" ;;
  appworld) PY=/root/aw-venv/bin/python; L=results/medium_$RESULTS_SUFFIX/logs
    EXTRA="B4_PROTOCOL=medium B4_ROUNDS=3 H0_VAL_ROLLS=3 B4_WORKERS=${B4_WORKERS:-10} AW_PROCS=${AW_PROCS:-5} LLM_CONCURRENCY=${LLM_CONCURRENCY:-16}" ;;
  terminal_bench2) PY=python3; L=results/tb2mid_$RESULTS_SUFFIX/logs
    EXTRA="B4_PROTOCOL=tb2mid B4_ROUNDS=2 H0_VAL_ROLLS=2 B4_N_PROBE=12 B4_N_SCREEN=32 B4_PAR=${B4_PAR:-2}" ;;
  *) echo "benchmark không hợp lệ" >&2; exit 2 ;;
esac
mkdir -p "$L"
echo "== $tag seed=$seed $(git rev-parse --short HEAD) $(date -u)" >> "$L/${tag}_$bench.log"
env $PIPE $EXTRA $PY -W ignore scripts/run_b4_cmp.py "$bench" >> "$L/${tag}_$bench.log" 2>&1 && echo "${tag}_DONE" >> "$L/${tag}_$bench.log"
