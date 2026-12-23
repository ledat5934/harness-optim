# usage: i76_tool_headroom_sum.py OUT*.json ; aggregates only; task is the unit
import json, sys, statistics as st, collections, math
D = [json.load(open(f)) for f in sys.argv[1:]]; R = [r for d in D for r in d['rows']]
W = [x for d in D for x in d['where']]; A = [x for d in D for x in d['apos']]
by = collections.defaultdict(list)
for r in R: by[r['t']].append(r)
print('runs', len(R), 'tasks', len(by), 'queries', sum(r['nq'] for r in R), 'runs that met evidence %.3f' % st.mean(r['found'] for r in R))
K = sorted({k for r in R for k in r['hit']}, key=['bm25_5', 'bm25_10', 'bm25_20', 'bm25_50', 'bm25_100', 'passage_5', 'mix_5', 'new_5', 'new_mix_5', 'new_mix_20'].index)
def task(k, f): return {t: st.mean(f(r, k) for r in v) for t, v in by.items()}
q = lambda r, k: r['per'].get(k, 0) / r['nq']; h = lambda r, k: r['hit'].get(k, 0)
nf = [r for r in R if not r['found']]
B = {f: task('bm25_5', f) for f in (q, h)}
print('%-11s %8s %8s %22s %22s' % ('variant', 'query', 'run', 'run: diff to bm25_5', 'runs w/o evidence hit'))
for k in K:
    x = {f: task(k, f) for f in (q, h)}; df = [x[h][t] - B[h][t] for t in by]
    print('%-11s %8.3f %8.3f %+10.3f (se %.3f) %22.3f' % (k, st.mean(x[q].values()), st.mean(x[h].values()), st.mean(df), st.stdev(df) / len(df) ** .5, st.mean(h(r, k) for r in nf)))
c = lambda v, a: sum(x > a for x in v) / max(1, len(v))
print('best passage of a hit evidence doc starts after word 300: %.2f, after word 1800: %.2f (n %d)' % (c(W, 300 * .6), c(W, 1800 * .6), len(W)))
F = [x for x in A if x >= 0]
print('gold docs', len(A), 'answer string found', len(F), '; after char 2000: %.2f; after char 12000: %.2f' % (c(F, 2000), c(F, 12000)))
