"""Build a working copy of the Meta-Harness TB2 search loop that starts from H0.

Usage: python competitors/meta_harness/patch_mh.py <work_dir>

Copies third_party/meta-harness/reference_examples/terminal_bench_2 to <work_dir> and changes only what the
comparison needs. Every change is a configuration or infrastructure change; the search algorithm (proposer
skill workflow, validate -> smoke -> eval -> frontier) is untouched:
- seed: agents/ holds only agents/h0_seed.py (H0 ported to a Terminus2 subclass); the paper's KIRA/Terminus2
  baselines are removed so the proposer copies H0 as the parent;
- search set: the 20 TB2 train tasks of benchmarks/terminal_bench2/splits.json (paper: the full 89 tasks),
  1 trial per task (paper: 2), concurrency 4 (paper: 50);
- model: the solver and the proposer (Claude Code CLI, its subagents included) both use the gateway model,
  as B4 does (paper: Opus 4.6 for both);
- environment: harbor docker with the sandbox CA mounted (paper: runloop/modal);
- prompt texts that name the paper's model, baseline file or dataset size are updated to match.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "third_party/meta-harness/reference_examples/terminal_bench_2"
HERE = Path(__file__).resolve().parent


def sub(text: str, old: str, new: str, count: int = 1) -> str:
    n = text.count(old)
    if n != count:
        raise SystemExit(f"patch anchor found {n}x (want {count}): {old[:80]!r}")
    return text.replace(old, new)


def main(work: Path) -> None:
    if work.exists():
        raise SystemExit(f"{work} exists; remove it first")
    shutil.copytree(SRC, work, symlinks=True,
                    ignore=shutil.ignore_patterns(".venv", "jobs", "logs", "__pycache__", "baseline_*.py"))
    (work / ".venv").symlink_to(SRC / ".venv")
    shutil.copy(HERE / "h0_seed.py", work / "agents" / "h0_seed.py")

    # proposer CLI runs with a clean environment (only the whitelisted variables), so nothing of the calling
    # session (its own Claude Code settings or credentials) leaks into it
    real = shutil.which("claude")
    if not real:
        raise SystemExit("claude CLI not found")
    (work / ".bin").mkdir()
    keep = ["PATH", "HOME", "LANG", "TERM", "IS_SANDBOX", "ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY",
            "ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL",
            "CLAUDE_CODE_SUBAGENT_MODEL", "DISABLE_TELEMETRY", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
            "NO_PROXY", "no_proxy", "HTTPS_PROXY", "https_proxy", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE",
            "REQUESTS_CA_BUNDLE", "UV_NATIVE_TLS", "HO_ROOT"]
    args = " ".join(f'"{k}=${{{k}:-}}"' for k in keep)
    (work / ".bin/claude").write_text(f'#!/usr/bin/env bash\nexec env -i {args} "{real}" "$@"\n')
    (work / ".bin/claude").chmod(0o755)
    mh = (work / "meta_harness.py").read_text()
    mh = sub(mh, '''BASELINES = [
    ("kira-baseline", "agents.baseline_kira:AgentHarness"),
    ("terminus2-baseline", "agents.baseline_terminus2:AgentHarness"),
]''', '''BASELINES = [
    ("h0-seed", "agents.h0_seed:AgentHarness"),
]''')
    mh = sub(mh, 'EVAL_TASK_SET = "full"', 'EVAL_TASK_SET = "train"')
    mh = sub(mh, "N_EVAL_TASKS = 89  # full official TB2 dataset used in the paper runs",
             'N_EVAL_TASKS = int(os.environ.get("MH_N_EVAL_TASKS", "20"))  # TB2 train split')
    mh = sub(mh, 'SMOKE_TEST_TASK = "extract-elf"  # simple task, reliably fast',
             'SMOKE_TEST_TASK = os.environ.get("MH_SMOKE_TASK", "")  # a fast train task')
    mh = sub(mh, 'MODEL = "anthropic/claude-opus-4-6"',
             'MODEL = os.environ.get("MH_MODEL", "openai/cx/gpt-6-luna-low")')
    # proposer: the Claude Code CLI on the gateway model (its subagents too), instead of the subscription Opus
    mh = sub(mh, '''    # Strip API key so claude CLI uses subscription auth, not API (avoids rate limits)
    saved_key = os.environ.pop("ANTHROPIC_API_KEY", None)
''', '''    saved_key = os.environ.get("ANTHROPIC_API_KEY")
    saved_env = {k: os.environ.get(k) for k in _PROPOSER_ENV}
    os.environ.update(_PROPOSER_ENV)
''')
    mh = sub(mh, '''    # Restore API key for harbor eval runs
    if saved_key:
        os.environ["ANTHROPIC_API_KEY"] = saved_key
''', '''    for k, v in saved_env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    if saved_key:
        os.environ["ANTHROPIC_API_KEY"] = saved_key
''')
    mh = sub(mh, "def propose_claude(task_prompt, iteration, timeout=2400):", '''_PM = os.environ.get("MH_PROPOSER_MODEL", "cx/gpt-6-luna-low")
_PROPOSER_ENV = {
    "ANTHROPIC_BASE_URL": os.environ.get("MH_PROPOSER_BASE_URL", "http://127.0.0.1:20128"),
    "ANTHROPIC_API_KEY": os.environ.get("OPENROUTER_API_KEY", ""),
    "ANTHROPIC_DEFAULT_OPUS_MODEL": _PM, "ANTHROPIC_DEFAULT_SONNET_MODEL": _PM,
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": _PM, "CLAUDE_CODE_SUBAGENT_MODEL": _PM,
    "IS_SANDBOX": "1", "DISABLE_TELEMETRY": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
    "HOME": os.environ.get("MH_PROPOSER_HOME", os.environ.get("HOME", "")),
    "PATH": str(EVOLVE_DIR / ".bin") + os.pathsep + os.environ.get("PATH", ""),
}


def propose_claude(task_prompt, iteration, timeout=2400):''')
    mh = sub(mh, '''        f"Run iteration {iteration} of the scaffold evolution loop (KIRA track). "
        f"Model: {MODEL} (Opus). "
        f"Start from agents/baseline_kira.py as the parent.\\n\\n"
        f"## Eval split: {N_EVAL_TASKS} official TB2 tasks x {n_trials} trials\\n\\n"
        f"This reference example uses the full TB2 dataset from the paper runs. "''',
             '''        f"Run iteration {iteration} of the scaffold evolution loop (H0 track). "
        f"Model: {MODEL}. "
        f"Start from agents/h0_seed.py as the parent (or from a better candidate in agents/).\\n\\n"
        f"## Eval split: {N_EVAL_TASKS} TB2 training tasks x {n_trials} trials\\n\\n"
        f"The search set is a subset of TB2; the final agent is graded on held-out TB2 tasks. "''')
    mh = sub(mh, '''        f"- Write pending_eval.json to: `{PENDING_EVAL}`"''',
             '''        f"- Write pending_eval.json to: `{PENDING_EVAL}`\\n\\n"
        f"Read only files inside `{EVOLVE_DIR}` and the installed harbor package: the held-out TB2 tasks "
        f"must stay unseen, so do not open any other task directory or dataset cache."''')
    mh = sub(mh, '''                "baseline_kira.py",
                "baseline_terminus2.py",''', '''                "h0_seed.py",''')
    mh = sub(mh, "Evolution (KIRA track)", "Evolution (H0 track)")
    mh = sub(mh, '        # Propose\n        if PENDING_EVAL.exists():\n            PENDING_EVAL.unlink()\n\n        propose_start = time.time()\n        task_prompt = render_task_prompt(iteration, args.trials)\n        print(f"  {_ts()} {_cyan(\'proposing\')} new candidates...", flush=True)\n        ok = propose_claude(task_prompt, iteration, timeout=args.propose_timeout)\n        propose_time = time.time() - propose_start\n',
             '        # Propose (resume after a machine restart: an unfinished iteration\'s proposal is evaluated, not redone)\n        propose_start = time.time()\n        if (PENDING_EVAL.exists() and os.environ.get("MH_RESUME_PENDING")\n                and json.loads(PENDING_EVAL.read_text()).get("iteration") == iteration):\n            print(f"  {_ts()} {_cyan(\'resuming\')} pending candidates of iteration {iteration}", flush=True)\n            ok = True\n        else:\n            if PENDING_EVAL.exists():\n                PENDING_EVAL.unlink()\n            task_prompt = render_task_prompt(iteration, args.trials)\n            print(f"  {_ts()} {_cyan(\'proposing\')} new candidates...", flush=True)\n            ok = propose_claude(task_prompt, iteration, timeout=args.propose_timeout)\n        propose_time = time.time() - propose_start\n')
    (work / "meta_harness.py").write_text(mh)

    # eval script: docker + sandbox CA, train-split filter, gateway model
    ev = (work / "scripts/run_eval.sh").read_text()
    ev = sub(ev, '''case "$HARBOR_ENVIRONMENT" in
    runloop|modal) ;;
    *) echo "Unknown HARBOR_ENVIRONMENT '$HARBOR_ENVIRONMENT'. Use: runloop | modal" >&2; exit 1 ;;
esac''', '''case "$HARBOR_ENVIRONMENT" in
    runloop|modal|docker) ;;
    *) echo "Unknown HARBOR_ENVIRONMENT '$HARBOR_ENVIRONMENT'. Use: runloop | modal | docker" >&2; exit 1 ;;
esac
HO_ROOT="${HO_ROOT:?set HO_ROOT to the harness-optim checkout}"
set -a; source "$HO_ROOT/.env"; set +a
export OPENAI_API_KEY="$OPENROUTER_API_KEY" OPENAI_API_BASE="$OPENROUTER_BASE_URL" OPENAI_BASE_URL="$OPENROUTER_BASE_URL"
source "$HO_ROOT/scripts/tb2_infra.sh"''')
    ev = sub(ev, '''    full)
        ;;  # no task flags: harbor runs the full dataset''', '''    full)
        ;;  # no task flags: harbor runs the full dataset
    train|val|test)
        while read -r t; do TASK_FLAGS+=(-i "$t"); done < <(python3 -c "import json,sys; print('\\\\n'.join(json.load(open(sys.argv[1]))[sys.argv[2]]))" "$HO_ROOT/benchmarks/terminal_bench2/splits.json" "$TASK_SET") ;;''')
    ev = sub(ev, '''    --ak temperature=0.7
)''', '''    --ak temperature=0.7
    "${TB2_INFRA_ARGS[@]}"
)''')
    (work / "scripts/run_eval.sh").write_text(ev)

    # proposer skill: same workflow, with the seed file, model and search set of this run
    sk_path = work / ".claude/skills/meta-harness-terminal-bench-2/SKILL.md"
    sk = sk_path.read_text()
    sk = sub(sk, "It is located in `agents/baseline_kira.py`.", "The seed is located in `agents/h0_seed.py`.")
    sk = sub(sk, "the agent must subclass `harbor.agents.terminus_2.terminus_2.Terminus2` in the same way as "
                 "`baseline_kira.py` does", "the agent must subclass `harbor.agents.terminus_2.terminus_2.Terminus2` "
                 "in the same way as `h0_seed.py` does")
    sk = sub(sk, "**Model: Claude Opus 4.6.** Evaluation uses the full official 89-task TB2 dataset.",
             "**Model: the gateway model named in the task prompt.** Search evaluation uses 20 TB2 training tasks; "
             "the final agent is graded on held-out TB2 tasks.")
    sk = sub(sk, "- `agents/baseline_kira.py` - the full baseline implementation. Read to understand overridable "
                 "methods.", "- `agents/h0_seed.py` - the seed implementation (a plain ReAct loop over native "
                 "bash/finish tools that overrides `run`). Read it and harbor's Terminus2 to understand what can be "
                 "overridden.")
    sk = sub(sk, "on the full 89-task Terminal-Bench-2 dataset", "on Terminal-Bench-2 (held-out tasks)")
    sk = sub(sk, sk[sk.index("Key methods:"):sk.index("## CANDIDATE DESIGN")], """Key methods of the seed:

- `run` - the whole episode: builds the first message, loops LLM call -> parse -> execute -> observe.
- `_h0_llm` - makes the litellm API call (model, temperature, max_tokens, retries).
- `_h0_parse` - converts the model reply (native tool calls, text fallback) into actions.
- `_h0_exec` - runs one bash command in the container (`environment.exec`, persistent cwd, timeout).
- `_h0_context` - builds the messages sent each step (system prompt + pinned task + sliding window).
- module constants: `SYSTEM_PROMPT`, `GUIDANCE`, `TOOLS`, step budget, truncation limits.

""")
    notes = sk[sk.index("- `AgentHarness` calls `litellm.acompletion` directly"):]
    sk = sub(sk, notes, """- `AgentHarness` (the seed) calls `litellm.acompletion` directly and does not use harbor's `Chat` class or tmux.
- The `TOOLS` constant defines the native tool schema; extend it and handle the new tool in `run`.
- Harbor's Terminus2 methods (tmux session, `_run_agent_loop`, summarization) are available if a candidate wants them.
""")
    sk_path.write_text(sk)
    print(json.dumps({"work": str(work), "agents": sorted(p.name for p in (work / "agents").iterdir())}))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
