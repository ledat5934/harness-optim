"""Build a ModularRSI working dir whose gen_0 is this repo's H0, on the TB2 train split.

python competitors/modular_rsi/build_mr_h0.py <work_dir>

Creates
  <work_dir>/h0_modules/   ModularRSI's modules package with the five `baseline.py` replaced by the H0 port
                           (modules_h0/), and ModularRSI's other solver variants of its own baseline removed
                           (tools/tmux_xml.py, context_mgmt/passthrough.py) so gen_0 is H0 only.
                           tools/editor_file_tools.py stays (it is the editor's tool surface).
  <work_dir>/support/tasks/<name> -> the cached TB2 task dir, for the train tasks of splits.json only.
  <work_dir>/.bin/harbor   shim that appends the sandbox CA mounts (scripts/tb2_infra.sh) to `harbor run`.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MR = ROOT / "third_party" / "ModularRSI"
MR_MODULES = MR / "src/harbor/agents/terminus_2_modular/modules"
H0_MODULES = Path(__file__).resolve().parent / "modules_h0"
TYPES = ("agent_loop", "observation", "context_mgmt", "tools", "verification")
DROP = ("tools/tmux_xml.py", "context_mgmt/passthrough.py")


def main(work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    mods = work / "h0_modules"
    if mods.exists():
        shutil.rmtree(mods)
    shutil.copytree(MR_MODULES, mods, ignore=shutil.ignore_patterns("__pycache__"))
    for t in TYPES:
        shutil.copy2(H0_MODULES / t / "baseline.py", mods / t / "baseline.py")
    for rel in DROP:
        (mods / rel).unlink(missing_ok=True)

    splits = json.loads((ROOT / "benchmarks/terminal_bench2/splits.json").read_text())
    cache = {os.path.basename(p): p for p in glob.glob(os.path.expanduser("~/.cache/harbor/tasks/*/*"))
             if os.path.isdir(p)}
    tasks = work / "support" / "tasks"
    if tasks.exists():
        shutil.rmtree(tasks)
    tasks.mkdir(parents=True)
    missing = [t for t in splits["train"] if t not in cache]
    if missing:
        sys.exit(f"train tasks not in the harbor cache (run them once first): {missing}")
    for t in splits["train"]:
        (tasks / t).symlink_to(cache[t])

    shim = work / ".bin" / "harbor"
    shim.parent.mkdir(exist_ok=True)
    shim.write_text(f"""#!/usr/bin/env bash
# Append the sandbox CA mounts to every `harbor run` (infra only, same for every arm).
. "{ROOT}/scripts/tb2_infra.sh"
if [[ "${{1:-}}" == "run" ]]; then exec "{MR}/.venv/bin/harbor" "$@" "${{TB2_INFRA_ARGS[@]}}"; fi
exec "{MR}/.venv/bin/harbor" "$@"
""")
    shim.chmod(0o755)
    print(f"built {work}: modules={mods}, {len(splits['train'])} support tasks")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
