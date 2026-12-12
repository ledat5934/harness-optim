#!/usr/bin/env bash
# ModularRSI evolution from H0 on the TB2 train split, all five module types as one SERIAL lineage:
# each module run starts from the latest generation of the previous one, so the last generation holds every
# promoted variant (the merged library, evaluated with ModularRSI's llm_dynamic composer).
# Each module run sees 5 train tasks (a different slice of the 20 per module, seed-0 shuffle), 3 rolls each.
# Usage: competitors/modular_rsi/run_mr_h0.sh [module ...]   (default: tools agent_loop context_mgmt observation verification)
# Build first: python competitors/modular_rsi/build_mr_h0.py results/tb2/mr_h0
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
W="$ROOT/results/tb2/mr_h0"
MR="$ROOT/third_party/ModularRSI"
MODULES=("$@"); [[ ${#MODULES[@]} -gt 0 ]] || MODULES=(tools agent_loop context_mgmt observation verification)
set -a; . "$ROOT/.env"; set +a
export HARBOR_EVO_API_KEY="$OPENROUTER_API_KEY" OPENAI_API_KEY="$OPENROUTER_API_KEY"
export PATH="$W/.bin:$MR/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
export HARBOR_MODEL_INFO='{"max_input_tokens":176000,"max_output_tokens":16000,"input_cost_per_token":0.0,"output_cost_per_token":0.0}'
export MR_SANITY_TASKS="${MR_SANITY_TASKS:-fix-git,openssl-selfsigned-cert}"   # two fast train tasks
MODEL="${MODEL:-openai/cx/gpt-6-luna-low}"
API_BASE="${API_BASE:-http://127.0.0.1:20128/v1}"

# Per-module support sets: 5 train tasks each, from a fixed seed-0 shuffle of the train split.
"$MR/.venv/bin/python" - "$ROOT" "$W" "${MODULES[@]}" <<'PY'
import json, random, sys
from pathlib import Path
root, w, mods = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
order = ["tools", "agent_loop", "context_mgmt", "observation", "verification"]
train = json.loads((root / "benchmarks/terminal_bench2/splits.json").read_text())["train"]
random.Random(0).shuffle(train)
for m in mods:
    i = order.index(m)
    chunk = train[(5 * i) % 20:(5 * i) % 20 + 5]
    d = w / "support_sets" / m
    d.mkdir(parents=True, exist_ok=True)
    if not (d / "tasks").exists():
        (d / "tasks").symlink_to(w / "support" / "tasks")
    (d / "manifest.json").write_text(json.dumps({"tasks": [{"name": t, "split": "train"} for t in chunk]}, indent=1))
    print(m, chunk)
PY

latest_gen() { ls -d "$1"/gen_* 2>/dev/null | sort -t_ -k2 -n | tail -1; }
PREV=""
i=0
for m in tools agent_loop context_mgmt observation verification; do
  i=$((i + 1)); RUN="$W/runs/${i}_${m}"
  if [[ " ${MODULES[*]} " != *" $m "* ]]; then
    [[ -d "$RUN" ]] && PREV="$RUN"; continue
  fi
  if [[ -n "$PREV" ]]; then export MR_PARENT_MODULES="$(latest_gen "$PREV")/modules"; else unset MR_PARENT_MODULES; fi
  echo "[$(date -u +%H:%M:%S)] module=$m parent=${MR_PARENT_MODULES:-$W/h0_modules} run=$RUN"
  "$MR/.venv/bin/python" "$ROOT/competitors/modular_rsi/run_mr_h0.py" "$W" \
    --archive-root "$RUN" --support-dataset-dir "$W/support_sets/$m" --support-split train \
    --locked-module "$m" --model "$MODEL" --api-base "$API_BASE" --environment docker --profile train \
    --reflect-every 5 --task-concurrency 2 --epochs 1 --task-seed 0 --attempts 3 --max-lanes 2 \
    --agent-timeout-multiplier 2
  echo "[$(date -u +%H:%M:%S)] done module=$m latest=$(latest_gen "$RUN")"
  PREV="$RUN"
done
