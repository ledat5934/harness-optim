#!/usr/bin/env bash
# Meta-Harness search loop from H0 on the 20 TB2 train tasks (luna solver + luna proposer).
# Usage: competitors/meta_harness/run_mh_h0.sh [iterations] [extra meta_harness.py flags...]
# Build the working copy first: python competitors/meta_harness/patch_mh.py results/tb2/mh_h0
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
W="$ROOT/results/tb2/mh_h0"
ITERS="${1:-5}"; shift || true
set -a; . "$ROOT/.env"; set +a
export HO_ROOT="$ROOT" HARBOR_ENVIRONMENT=docker MH_MODEL=openai/cx/gpt-6-luna-low
export MH_SMOKE_TASK="${MH_SMOKE_TASK:-openssl-selfsigned-cert}"   # a fast train task
export MH_PROPOSER_HOME="${MH_PROPOSER_HOME:-$W/.proposer_home}"
export HARBOR_TIMEOUT_SECONDS="${HARBOR_TIMEOUT_SECONDS:-14400}"
mkdir -p "$MH_PROPOSER_HOME"
cd "$W"
exec uv run python meta_harness.py --run-name h0run --iterations "$ITERS" --trials 1 --concurrent 4 "$@"
