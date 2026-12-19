"""Run ModularRSI's own evolution (self_evo.phase0, unchanged algorithm) with gen_0 = H0.

python competitors/modular_rsi/run_mr_h0.py <work_dir> <phase0 args...>

Two inputs differ from `scripts/evolve.sh`, both set from outside the algorithm:
- the parent modules of gen_0 are MR_PARENT_MODULES (default <work_dir>/h0_modules, built by build_mr_h0.py)
  instead of the installed package modules; a serial lineage passes the previous module run's latest gen here;
- the runtime sanity gate (does the edited module still run without crashing) uses train tasks instead of
  ModularRSI's default list, which contains tasks from our held-out val split. MR_SANITY_TASKS (comma list)
  overrides; default = the first 4 train tasks of splits.json in their listed order.
"""
from __future__ import annotations

import functools
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    argv = sys.argv[2:]
    from harbor.agents.terminus_2_modular.self_evo import online_evo, phase0

    splits = json.loads((ROOT / "benchmarks/terminal_bench2/splits.json").read_text())
    sanity = [t for t in os.environ.get("MR_SANITY_TASKS", "").split(",") if t] or splits["train"][:4]
    assert not set(sanity) - set(splits["train"]), "sanity tasks must be train tasks"
    online_evo.DEFAULT_SANITY_TASKS[:] = sanity
    phase0.run_online_evo = functools.partial(online_evo.run_online_evo,
                                              parent_modules_for_gen0=Path(os.environ.get("MR_PARENT_MODULES") or work / "h0_modules"))
    return phase0.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
