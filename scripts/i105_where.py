"""I-105, before any design: do the trials of a laboratory add up? From stored trials of I-103 only (no run, counts only). Never shown to an agent.
  python scripts/i105_where.py BENCH"""
import collections
import difflib
import itertools
import json
import statistics as st
import sys
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "results/i103" / sys.argv[1]
rows = [json.loads(x) for x in open(D / "trials.jsonl")]
T, base = collections.defaultdict(dict), {}
for r in rows:
    T[r["s"], r["i"]][r["key"]], base[r["key"]] = bool(r["ok"]), bool(r["before"])
n = max(map(len, T.values()))
T = {k: v for k, v in T.items() if len(v) >= n - 2}
fix = {k: {p for p, ok in v.items() if ok and not base[p]} for k, v in T.items()}
brk = {k: {p for p, ok in v.items() if not ok and base[p]} for k, v in T.items()}
wrong = sum(not b for b in base.values())
print(f"{len(T)} trials, {n} stored runs, {wrong} of them wrong; fixed by a trial: mean {st.mean(map(len, fix.values())):.1f}, best {max(map(len, fix.values()))}, by at least one trial "
      f"{len(set().union(*fix.values()))}; broken by a trial: mean {st.mean(map(len, brk.values())):.1f}")
print("how many trials fix each fixed run:", sorted(collections.Counter(p for x in fix.values() for p in x).values(), reverse=True))
for s in sorted({k[0] for k in T}):
    ks, best, out = sorted(k for k in T if k[0] == s), None, []
    for k in ks:
        if best:
            out.append(f"+{len(fix[k] - fix[best])}/-{len(fix[best] - fix[k])}")
        if best is None or len(fix[k]) - len(brk[k]) > len(fix[best]) - len(brk[best]):
            best = k
    code = [t["code"].splitlines() for t in json.loads((D / f"session{s}.json").read_text())["done"]]
    kept = [f"{difflib.SequenceMatcher(None, a, b).ratio():.2f}" for a, b in zip(code, code[1:])]
    print(f"session {s}: fixed {[len(fix[k]) for k in ks]}, broken {[len(brk[k]) for k in ks]}, by any trial {len(set().union(*(fix[k] for k in ks)))}; next to the best so far, newly fixed/lost "
          f"{' '.join(out)}; lines shared with the program before {' '.join(kept)}")
top = sorted(T, key=lambda k: len(brk[k]) - len(fix[k]))[:5]
print("five best trials: fixed", [len(fix[k]) for k in top], "pairs together", [len(fix[a] | fix[b]) for a, b in itertools.combinations(top, 2)])
