"""usage: i76_conversion.py ; train only, aggregates only, no model calls. What a run gains when the text it reads first holds evidence:
success given evidence/answer shown under H0's reading limit, within tasks that have both kinds of runs, for H0 and the main pipeline's harnesses."""
import collections, json, statistics as st, sys
from pathlib import Path
sys.path[:0] = ['.', 'scripts']
import i76_run as R
from baselines import b4_tool as T
from baselines.b4_milestone import norm
from benchmarks.common import truncate
D = json.loads(Path('results/i76/data.json').read_text()); ids = set(D['evidence'])
for name, rows in zip(('H0', 'main pipeline'), R.stored('browsecomp_plus', ids)):
    by, tot = collections.defaultdict(list), collections.Counter()
    for r in rows:
        ev = ans = 0
        for e in json.loads(Path(r['trajectory_path']).read_text())['events']:
            if e['type'] != 'step': continue
            t = truncate(str(e.get('observation') or ''), T.READ)
            ev |= any(f'"docid": "{d}"' in t for d in D['evidence'][r['task_id']])
            ref = norm(D['answers'][r['task_id']]); ans |= bool(ref) and ref in norm(t) and e['tool'] in ('search', 'get_document')
        k = 'answer' if ans else 'evidence only' if ev else 'neither'
        by[r['task_id']].append((k, bool(r['success']))); tot[k, bool(r['success'])] += 1
    n = sum(tot.values())
    print(name, 'runs', n, {k: '%.0f%% of runs, solved %.0f%%' % (100 * (tot[k, True] + tot[k, False]) / n, 100 * tot[k, True] / max(1, tot[k, True] + tot[k, False]))
                            for k in ('answer', 'evidence only', 'neither')})
    d = []
    for v in by.values():
        a, b = [s for k, s in v if k == 'answer'], [s for k, s in v if k != 'answer']
        if a and b: d.append(st.mean(a) - st.mean(b))
    if len(d) > 2: print('  same task, answer shown or not: success %+.0f points (%d tasks, s.e. %.0f)' % (100 * st.mean(d), len(d), 100 * st.stdev(d) / len(d) ** .5))
