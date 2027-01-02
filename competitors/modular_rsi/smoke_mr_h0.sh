#!/usr/bin/env bash
# Run the H0-in-ModularRSI solver once on one train task (no evolution): checks the port runs end to end.
# Usage: competitors/modular_rsi/smoke_mr_h0.sh <task> [out_dir]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; W="$ROOT/results/tb2/mr_h0"
set -a; . "$ROOT/.env"; set +a
export OPENAI_API_KEY="$OPENROUTER_API_KEY" PATH="$W/.bin:$ROOT/third_party/ModularRSI/.venv/bin:$PATH"
OUT="${2:-$W/smoke}"
exec "$ROOT/third_party/ModularRSI/.venv/bin/python" - "$1" "$OUT" "$W" <<'PY'
import sys, json
from pathlib import Path
from harbor.agents.terminus_2_modular.self_evo.task_runner import run_harbor_task
task, out, w = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
r = run_harbor_task(task=task, staging_modules_dir=w / "h0_modules", model_name="openai/cx/gpt-6-luna-low",
                    api_base="http://127.0.0.1:20128/v1", api_key=None, output_dir=out, max_turns=200,
                    environment="docker", task_dir=w / "support/tasks" / task, temperature=0.0,
                    locked_module_type="tools", composer_scope="locked")
print(r)
PY
