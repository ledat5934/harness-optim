"""usage: i76_replay_set.py EVIDENCE_LABELS.json RUNS_PER_TASK OUT.json (train only; OUT holds task contents: keep it in results/, never print)
Stored queries per run, up to the first evidence document the run met, and a check that the original tool reproduces what the runs saw."""
import collections, json, pathlib, random, re, sys, time
sys.path[:0] = ['.', 'scripts']
import i69_run as I
from baselines import b4_tool as T
from benchmarks.browsecomp_plus import adapter as A
EV = {q: a for q, (a, g) in json.load(open(sys.argv[1])).items()}
P = pathlib.Path; rows = I.rows_of(P('results/i72/browsecomp_plus/L/lab_runs.jsonl'))
for a in ('R', 'N', 'M', 'MR'): rows += I.rows_of(P('results/i69/browsecomp_plus') / a / 'runs.jsonl')
by = collections.defaultdict(list)
for r in rows:
    if r['task_id'] in EV: by[r['task_id']].append(r)
runs = []
for j, t in enumerate(sorted(EV)):
    for r in random.Random(j).sample(by[t], min(int(sys.argv[2]), len(by[t]))):
        try: d = json.load(open(r['trajectory_path']))
        except Exception: continue
        qs, met = [], False
        for e in d['events']:
            if e['type'] != 'step': continue
            q = str((e.get('args') or {}).get('query') or '')
            if e['tool'] == 'search' and q.strip(): qs.append(q)
            if set(re.findall(r'"docid": "([^"]+)"', str(e.get('observation') or ''))) & set(EV[t]):
                met = e['tool'] == 'search'; break
        if qs: runs.append(dict(task=t, queries=qs, met=met))
ts = sorted(EV); random.Random(76).shuffle(ts)
c = T.bcp_corpus(); ln = {d: len(c.text(d) or '') for v in EV.values() for d in v}
P(sys.argv[3]).parent.mkdir(parents=True, exist_ok=True)
json.dump(dict(runs=runs, fit=ts[:35], select=ts[35:], evidence=EV, answers=A.references(sorted(EV)), length=ln), open(sys.argv[3], 'w'))
t0 = time.time(); shown = T.replay(T.BASE, [r['queries'] for r in runs]); dt = time.time() - t0
s = T.score(runs, shown, {t: set(v) for t, v in EV.items()}, A.references(sorted(EV)), ln.get)
same = sum(any(h['docid'] in EV[r['task']] for o in out for h in o.get('hits', [])) == r['met'] for r, out in zip(runs, shown))
print('runs', len(runs), 'queries', sum(len(r['queries']) for r in runs), 'replay agrees with the stored run %d/%d' % (same, len(runs)), 'seconds %.0f' % dt)
print({k: round(v, 3) for k, v in s.items() if k != 'by_task'})
for part in ('fit', 'select'):
    print(part, 'met %.3f' % (sum(s['by_task'].get(t, 0) for t in (ts[:35] if part == 'fit' else ts[35:])) / (35 if part == 'fit' else 15)))
