"""I-75, stage 2: the main pipeline (baselines/b4_comp.py) continues from the winner of the literature stage
(scripts/i69_run.py search, itself started from H0). The start harness is first run afresh on the train and validation
tasks, because its search runs were used to choose it. The test set is never run here.
usage: i75_stage2.py BENCH STAGE1_FINAL_JSON TAG     env: H0_VAL_ROLLS and the B4_* settings of the main pipeline"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import common as C  # noqa: E402


def start_runs(bench: str, root: Path, out: Path, client, cfg: dict, val_rolls: int) -> dict:
    """Runs of `root` in the form of the shared H0 records: cfg["k"] rolls of each train task, `val_rolls` of each
    validation task. Resumable: a run already in `out` for this harness is kept, one that raised is run again."""
    tasks = C.protocol_tasks(bench, C.PROTOCOLS[cfg["name"]])
    h = C.tree_hash(root)
    got = {}
    for phase, rolls in (("train", cfg["k"]), ("val", val_rolls)):
        split, ids = tasks[phase]
        for k in range(1, rolls + 1):
            def have():
                rs = [json.loads(l) for l in open(out)] if out.exists() else []
                return {r["task_id"]: r for r in rs if r["phase"] == phase and r["roll"] == k and r["root_hash"] == h
                        and not r.get("error")}
            left = [t for t in ids if t not in have()]
            if left:
                C.evaluate(bench, split, left, root, client, f"i75_{h[:8]}_{phase}_k{k}", out, workers=cfg["workers"],
                           label={"phase": phase, "roll": k, "method": "start"})
            got.setdefault(phase, []).extend(have().values())
    return {"tasks": tasks, "h0_train": got["train"], "h0_val": got["val"], "h0_test": []}


def replays_itself(bench: str, split: str, runs: list[dict], root: Path, client, n: int = 16, need: float = 0.9) -> tuple[int, int]:
    """Forks compare a changed harness with the start harness's saved runs, so those runs must replay unchanged under
    the start harness itself. Counts the sampled runs that do (no model call) and stops when too few of them do."""
    from baselines import b4_comp as P
    srcs = [r for r in runs if not r.get("error")][:: max(1, len(runs) // n)][:n]
    recs = P.D.run_diff(bench, split, srcs, root, root, client, "i75_self", None, P.ref_cache(bench, root), dry=True)
    good = sum(not r.get("branched") for r in recs)
    if good < need * len(recs):
        raise SystemExit(f"only {good} of {len(recs)} saved runs of the start harness replay unchanged: forks from "
                         f"them would measure the replay, not the edit")
    return good, len(recs)


def main(bench: str, final: str, tag: str) -> None:
    root = Path(json.loads(Path(final).read_text())["root"])
    if C.tree_hash(root) == C.tree_hash(C.H0_ROOT):
        raise SystemExit("the first stage kept H0: stage 2 is the main pipeline run from H0")
    os.environ.update(B4_START_ROOT=str(root), B4_NO_TEST="1", B4_TAG=tag)
    import llm
    from baselines import b4_comp as P  # after the environment: it reads its settings on import
    cfg = {**C.PROTOCOLS[os.environ.get("B4_PROTOCOL", "medium")]}
    if os.environ.get("B4_ROUNDS"):
        cfg["rounds"] = int(os.environ["B4_ROUNDS"])
    if os.environ.get("B4_WORKERS"):
        cfg["workers"] = int(os.environ["B4_WORKERS"])
    C.use_protocol(cfg)
    ws = C.RUNS / tag / bench
    ws.mkdir(parents=True, exist_ok=True)
    client = llm.LLM()
    shared = start_runs(bench, root, C.OUT / f"{tag}_start_{bench}.jsonl", client, cfg, int(os.environ.get("H0_VAL_ROLLS", "1")))
    print(f"start harness {root.name}: train {C.score(shared['h0_train']):.3f} ({len(shared['h0_train'])} runs), "
          f"val {C.score(shared['h0_val']):.3f} ({len(shared['h0_val'])} runs)", flush=True)
    print("replay of its own runs unchanged: %d of %d" % replays_itself(bench, shared["tasks"]["train"][0],
                                                                        shared["h0_train"], root, client), flush=True)
    res = P.run(bench, shared, client, cfg=cfg)
    print(f"DONE stage2 {bench} merged={res['log']['final']['merged']} root={res['log']['final']['root']}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
