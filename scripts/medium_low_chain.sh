#!/usr/bin/env bash
# One benchmark, MEDIUM protocol at reasoning `low`, everything in one results dir so all arms share one H0 and one
# environment: H0 (train x3, val x VR, test x1), then B1, B2, B3 (in parallel), then B4 (v8 pipeline).
# Resume-safe: H0 phases only redo missing/infra-error tasks; each method writes a done marker.
#   RESULTS_SUFFIX=luna6low bash scripts/medium_low_chain.sh <appworld|browsecomp_plus>
# Run it detached (setsid nohup) — B1..B3 have no resume, so they must not be killed by a session time cap.
set -uo pipefail
B=$1
case $B in appworld) V=/root/aw-venv; VR=${H0_VAL_ROLLS:-3};; browsecomp_plus) V=/root/bcp-venv; VR=${H0_VAL_ROLLS:-1};;
  *) echo "bench?"; exit 2;; esac
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"
set -a; . ./.env; set +a
export RESULTS_SUFFIX=${RESULTS_SUFFIX:-luna6low} APPWORLD_ROOT=${APPWORLD_ROOT:-/root/appworld_root}
export JAVA_HOME=${JAVA_HOME:-$(dirname "$(dirname "$(readlink -f "$(which java)")")")} PYTHONPATH=$R PYTHONUNBUFFERED=1
L=$R/results/medium_$RESULTS_SUFFIX/logs; mkdir -p "$L"
PY="$V/bin/python -W ignore"
H="scripts/run_h0.py --protocol medium --bench $B --workers ${WORKERS:-4}"
if [ ! -f "$L/h0_$B.done" ]; then
  for pass in 1 2; do  # pass 2 only redoes infra errors
    jobs=("--phase train --roll 1" "--phase train --roll 2" "--phase train --roll 3" "--phase test --roll 1")
    for ro in $(seq 1 "$VR"); do jobs+=("--phase val --roll $ro"); done
    pids=()
    for j in "${jobs[@]}"; do $PY $H $j --redo-errors >> "$L/h0_$B.log" 2>&1 & pids+=($!); done
    for p in "${pids[@]}"; do wait "$p"; done
  done
  touch "$L/h0_$B.done"; echo "== $(date +%T) H0 done $B"
fi
pids=()
for m in b1 b2 b3; do
  [ -f "$L/${m}_$B.done" ] && continue
  ( $PY scripts/run_baselines.py --protocol medium --bench "$B" --method $m >> "$L/${m}_$B.log" 2>&1 \
    && touch "$L/${m}_$B.done" ) & pids+=($!)
done
for p in "${pids[@]}"; do wait "$p"; done
echo "== $(date +%T) B1-B3 done $B"
if [ ! -f "$L/b4v8_$B.done" ]; then
  B4_PROTOCOL=medium B4_COMP=1 B4_RESUME=1 B4_TAG="${B4_TAG:-b4v8}" B4_SEED=0 B4_ROUNDS="${B4_ROUNDS:-3}" B4_LEARN=1 \
    B4_SENTINEL=1 B4_CLUSTER=1 H0_VAL_ROLLS="$VR" B4_K_VAL=2 B4_N_HYP=8 B4_N_CAND=5 \
    $PY scripts/run_b4_cmp.py "$B" >> "$L/b4v8_$B.log" 2>&1 && touch "$L/b4v8_$B.done"
fi
echo "== $(date +%T) CHAIN_DONE $B"
