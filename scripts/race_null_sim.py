"""How often does B4's race adopt a contender that is no better than the reference?

The race (`baselines/b4_comp.py: race` and the adoption rule of the SIGBOOST block) adopts a contender when its mean
held-out score over the rolls is above the fresh reference's (B4_BAKE_MIN, default 0) and, with the guard, it fully
solves no fewer runs. This script estimates, from saved held-out runs only (no new episodes, no task text):
  1. the false-adoption rate when every contender IS the reference harness (null), for K contenders;
  2. the q90 / q95 of the best surviving contender's margin under that null (a calibrated adoption threshold);
  3. the power of the current rule and of the q90 threshold for a contender that truly fixes n val tasks
     (n of the reference's least-solved val tasks always solved, everything else unchanged).
Per-task outcomes are bootstrapped from the saved runs of one well-sampled harness (all its held-out rolls).

    python3 scripts/race_null_sim.py <results dir> <bench> <harness root name> [rolls]
e.g. python3 scripts/race_null_sim.py results/medium_luna6low appworld bake_lessonseefcd9_on_a2164e8a
"""
from __future__ import annotations

import collections
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baselines import b4_v8 as X  # noqa: E402

HELD_OUT_TAGS = ("bake", "fresh")  # run tags of the held-out rolls (`_roll`, `held_out`)


def load(results: Path, bench: str, root_name: str) -> dict[str, list[tuple[float, bool]]]:
    """{task: [(score, solved) of each saved held-out run of `root_name`]}"""
    pt: dict[str, list[tuple[float, bool]]] = collections.defaultdict(list)
    for f in sorted(results.glob(f"*_{bench}.jsonl")):
        for line in f.open(encoding="utf-8"):
            r = json.loads(line)
            if r.get("error") or Path(str(r.get("root", ""))).name != root_name:
                continue
            if not str(r.get("run_tag", "")).split("_")[-1].startswith(HELD_OUT_TAGS):
                continue
            pt[r["task_id"]].append((X.score_rec(r) if X.DENSE else float(bool(r["success"])), bool(r["success"])))
    return dict(pt)


def _roll(pt, rng):
    return [rng.choice(v) for v in pt.values()]


def _mean(xs, i):
    return sum(x[i] for x in xs) / len(xs)


def race(pts: list[dict], ref_pt: dict, rng, rolls: int = 3, keep: float = 0.5):
    """One simulated race (same halving as b4_comp.race). Returns (best surviving contender, its score margin over
    the reference, its full-solve margin)."""
    nv = len(ref_pt)
    recs = {c: [] for c in range(len(pts))}
    ref: list = []
    alive = list(range(len(pts)))
    for k in range(rolls):
        for c in alive:
            recs[c] += _roll(pts[c], rng)
        ref += _roll(ref_pt, rng)
        if k + 1 < rolls and len(alive) > 1:
            sc = {c: round(_mean(recs[c], 0), 4) for c in alive}
            alive.sort(key=lambda c: -sc[c])
            n_keep = max(1, math.ceil(len(alive) * keep))
            top, eps = sc[alive[0]], 1.0 / (nv * (k + 1)) + 1e-9
            alive = [c for i, c in enumerate(alive) if i < n_keep or sc[c] >= top - eps]
    rs, ro = round(_mean(ref, 0), 4), round(_mean(ref, 1), 4)
    best = max(alive, key=lambda c: _mean(recs[c], 0))
    return best, round(_mean(recs[best], 0), 4) - rs, round(_mean(recs[best], 1), 4) - ro


def improved(pt: dict, n_fix: int) -> dict:
    worst = sorted(pt, key=lambda t: sum(s for s, _ in pt[t]))[:n_fix]
    return {t: ([(1.0, True)] if t in worst else v) for t, v in pt.items()}


def main(argv: list[str]) -> None:
    results, bench, root_name = Path(argv[1]), argv[2], argv[3]
    rolls = int(argv[4]) if len(argv) > 4 else 3
    pt = load(results, bench, root_name)
    if not pt:
        sys.exit(f"no held-out runs of {root_name} in {results}")
    n = [len(v) for v in pt.values()]
    p = [sum(s for _, s in v) / len(v) for v in pt.values()]
    flaky = sum(1 for x in p if 0 < x < 1)
    print(f"{bench} / {root_name}: {len(pt)} held-out tasks, {min(n)}-{max(n)} saved runs each, "
          f"solve {sum(p) / len(p):.3f}, tasks with mixed outcomes {flaky}; {rolls} rolls per race")
    rng, N = random.Random(0), 4000
    for K in (1, 2, 3, 6):
        sims = [race([pt] * K, pt, rng, rolls) for _ in range(N)]
        fp = sum(m > 0 and ms >= 0 for _, m, ms in sims) / N
        null = sorted(m for _, m, _ in sims)
        q90, q95 = null[int(0.9 * N)], null[int(0.95 * N)]
        print(f"  K={K} contenders equal to the reference: adopted {fp:.2f}; best margin q90 {q90:+.4f} q95 {q95:+.4f}")
        for n_fix in (1, 2, 3):
            pts = [improved(pt, n_fix)] + [pt] * (K - 1)
            got = [race(pts, pt, rng, rolls) for _ in range(N // 2)]
            cur = sum(b == 0 and m > 0 and ms >= 0 for b, m, ms in got) / len(got)
            cal = sum(b == 0 and m > q90 and ms >= 0 for b, m, ms in got) / len(got)
            print(f"    one contender fixes {n_fix} least-solved task(s): adopted by the current rule {cur:.2f}, "
                  f"with margin > null q90 {cal:.2f}")


if __name__ == "__main__":
    main(sys.argv)
