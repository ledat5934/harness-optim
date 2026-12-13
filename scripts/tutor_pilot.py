"""I-34 TUTOR pilot: can one task-specific message at a chosen call flip a failed training run the incumbent never
solves? Hinted fork against a plain resample of the same state (baselines/b4_tutor.py).

Usage (from the repo root, with .env loaded):
  RESULTS_SUFFIX=luna6lowB B4_PROTOCOL=tb2mid B4_HOLDOUT=1 B4_TAG=tutorB1 B4_RESUME=1 \
      python3 scripts/tutor_pilot.py terminal_bench2 [N_TASKS] [PAR]
Training runs only: under B4_HOLDOUT=1 only the proposer side (as the pipeline sees it). The hints are written to
runs/<tag>/<bench>/tutor_hints.json (gitignored: they may hold task text); the fork records go to
results/<suffix>/<tag>_<bench>.jsonl and the counts to results/<suffix>/<tag>_<bench>_summary.json.
"""
import json
import os
import sys
import threading
from pathlib import Path

from baselines import common as C

bench = sys.argv[1]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 10
PAR = int(sys.argv[3]) if len(sys.argv) > 3 else 2
C.MEDIUM = C.PROTOCOLS[os.environ.get("B4_PROTOCOL", "medium")]
C.use_protocol(C.MEDIUM)
import importlib  # noqa: E402

from baselines import b4_repertoire as B  # noqa: E402
importlib.reload(B)
from baselines import b4_diff as D  # noqa: E402
from baselines import b4_holdout as HO  # noqa: E402
from baselines import b4_tutor as T  # noqa: E402
from scripts.run_baselines import load_shared  # noqa: E402
import llm as llm_mod  # noqa: E402


def main() -> None:
    shared = load_shared(bench, C.MEDIUM, allow_stale=True)
    hold = HO.apply(bench, shared) if HO.HOLDOUT else None
    tr_split = shared["tasks"]["train"][0]
    usable = [x for x in shared["h0_train"] if x.get("trajectory_path") and Path(x["trajectory_path"]).exists()
              and not x.get("error")]
    srcs = T.choose(usable, N)
    print(f"[tutor] holdout={bool(hold)} proposer-side H0 train runs={len(usable)} never-solved tasks tried={len(srcs)}",
          flush=True)
    ws = C.RUNS / B.TAG / bench
    ws.mkdir(parents=True, exist_ok=True)
    hf = ws / "tutor_hints.json"
    hints = json.loads(hf.read_text(encoding="utf-8")) if hf.exists() and B.RESUME else {}
    client = llm_mod.LLM()
    for s in srcs:
        key = s["trajectory_path"]
        if key not in hints:
            hints[key] = T.ask(client, s)
            hf.write_text(json.dumps(hints, indent=1), encoding="utf-8")
        h = hints[key]
        print(f"[tutor] {D.V._fid(key)}: score={T.X.score_rec(s):.2f} "
              + (f"call {h['call']}/{h['n_calls']}, message {len(h['message'])} chars" if h else "no usable reply"),
              flush=True)
    pairs = [(s, hints[s["trajectory_path"]]) for s in srcs if hints.get(s["trajectory_path"])]
    hs, cs = zip(*[T.forks(s, h) for s, h in pairs]) if pairs else ((), ())
    out = C.OUT / f"{B.TAG}_{bench}.jsonl"
    cache = C.RUNS / "diff_ref" / bench
    tag = f"{B.TAG}_{bench}"
    got = {}

    def side(name, lst):  # the hinted and the control forks run side by side, so time affects both alike
        got[name] = D.run_diff(bench, tr_split, list(lst), C.H0_ROOT, C.H0_ROOT, client, f"{tag}_{name}", out, cache,
                               k=0, workers=max(1, PAR // 2), label={"method": "b4", "phase": f"tutor_{name}"})
    if PAR <= 1:  # one container at a time: each pair's hinted fork, then its control
        for h, c in zip(hs, cs):
            for name, x in (("hint", h), ("ctrl", c)):
                got.setdefault(name, []).extend(D.run_diff(bench, tr_split, [x], C.H0_ROOT, C.H0_ROOT, client,
                                                           f"{tag}_{name}", out, cache, k=0, workers=1,
                                                           label={"method": "b4", "phase": f"tutor_{name}"}))
    else:
        th = [threading.Thread(target=side, args=(n, lst)) for n, lst in (("hint", hs), ("ctrl", cs))]
        [t.start() for t in th]
        [t.join() for t in th]
    vs = []
    for (s, h), a, b in zip(pairs, got.get("hint", []), got.get("ctrl", [])):
        v = {"src": D.V._fid(s["trajectory_path"]), "src_score": round(T.X.score_rec(s), 3), "call": h["call"],
             "n_calls": h["n_calls"], "hint_at": a.get("fork_call"), "ctrl_at": b.get("fork_call"), **T.verdict(a, b)}
        vs.append(v)
        print(f"[tutor] {v}", flush=True)
    res = {"tag": B.TAG, "bench": bench, "holdout": hold, "tried": len(srcs), "hinted": len(pairs),
           "summary": T.summary(vs), "pairs": vs}
    (C.OUT / f"{B.TAG}_{bench}_summary.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(f"[tutor] summary {res['summary']}", flush=True)
    print(f"{B.TAG}_DONE", flush=True)


if __name__ == "__main__":
    main()
