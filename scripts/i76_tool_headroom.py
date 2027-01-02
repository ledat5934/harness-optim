"""I-76 kill test. usage: i76_tool_headroom.py EVIDENCE_LABELS.json RUNS_PER_TASK SHARD NSHARDS OUT.json
Train only, aggregates only, no model calls. Replays queries that stored runs wrote (up to and including the first one that
met an evidence document) through generic retrieval variants, to see how much room a better search tool leaves over BM25 top 5."""
import collections, json, math, pathlib, random, re, sys
sys.path[:0] = ['.', 'scripts']
import i69_run as I
from benchmarks.browsecomp_plus import adapter as A
EV = {q: (set(a), set(g)) for q, (a, g) in json.load(open(sys.argv[1])).items()}
NR, SH, NS = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
POOL, WIN, STEP = 100, 150, 75
P = pathlib.Path; b = 'browsecomp_plus'
rows = I.rows_of(P('results/i72/browsecomp_plus/L/lab_runs.jsonl'))
for a in ('R', 'N', 'M', 'MR'): rows += I.rows_of(P('results/i69') / b / a / 'runs.jsonl')
by = collections.defaultdict(list)
for r in rows:
    if r['task_id'] in EV: by[r['task_id']].append(r)
sub = {r['query_id']: r for r in A._subset() if r['query_id'] in EV}
STOP = set('a an and are as at be but by for if in into is it no not of on or such that the their then there these they this to was will with'.split())
def stem(w):
    for s in ('ingly', 'edly', 'ing', 'ies', 'ed', 'es', 's'):
        if w.endswith(s) and len(w) - len(s) >= 3: return w[:-len(s)] + ('y' if s == 'ies' else '')
    return w
def toks(s): return [sys.intern(stem(w)) for w in re.findall(r'\w+', s.lower()) if w not in STOP]
s = A.searcher()
docs = {}
def doc(d, raw):
    if d not in docs:
        if len(docs) > 2000: docs.clear()
        c = json.loads(raw)['contents']; docs[d] = (toks(c[:200000]), c)
    return docs[d]
# document frequencies from a fixed random sample of the corpus reached through common words
rng = random.Random(0); df = collections.Counter(); n = 0
for w in ('history', 'music', 'city', 'research', 'team', 'film', 'company', 'health', 'book', 'river', 'law', 'award'):
    for d, _, raw in s.search(w, 150): df.update(set(doc(d, raw)[0])); n += 1
docs.clear()
idf = lambda w: math.log(1 + (n - df[w] + .5) / (df[w] + .5))
def passage(q, t):  # best window's BM25-like score, and where the window starts
    pos = [i for i, w in enumerate(t) if w in q]
    best, at = 0., 0
    for st in sorted({max(0, (i // STEP - k) * STEP) for i in pos for k in (0, 1)}):
        c = collections.Counter(w for w in t[st:st + WIN] if w in q)
        v = sum(idf(w) * f * 1.9 / (f + .9) for w, f in c.items())
        if v > best: best, at = v, st
    return best, at
def variants(q, seen):
    h = s.search(q, POOL)
    if not h: return None
    qs = set(toks(q)); ids = [d for d, _, _ in h]; ps = {d: passage(qs, doc(d, raw)[0]) for d, _, raw in h}
    pr = sorted(ids, key=lambda d: -ps[d][0]); rk = {d: i for i, d in enumerate(ids)}; pk = {d: i for i, d in enumerate(pr)}
    mix = sorted(ids, key=lambda d: -(1 / (20 + rk[d]) + 1 / (20 + pk[d])))
    new = lambda l: [d for d in l if d not in seen]
    return {'bm25_5': ids[:5], 'bm25_10': ids[:10], 'bm25_20': ids[:20], 'bm25_50': ids[:50], 'bm25_100': ids, 'passage_5': pr[:5], 'mix_5': mix[:5], 'new_5': new(ids)[:5],
            'new_mix_5': new(mix)[:5], 'new_mix_20': new(mix)[:20]}, ps
out = []; where = []
for j, t in enumerate(sorted(EV)):
    if j % NS != SH: continue
    r0 = random.Random(j)
    for r in r0.sample(by[t], min(NR, len(by[t]))):
        try: d = json.load(open(r['trajectory_path']))
        except Exception: continue
        seen = set(); hit = collections.Counter(); nq = 0; per = collections.Counter()
        for e in d['events']:
            if e['type'] != 'step': continue
            obs = str(e.get('observation') or '')
            if e['tool'] == 'search':
                q = str((e.get('args') or {}).get('query') or '')[:400]
                v = variants(q, seen) if q.strip() else None
                if v:
                    nq += 1
                    for k, l in v[0].items():
                        x = any(i in EV[t][0] for i in l); per[k] += x; hit[k] |= x
                    for i in v[0]['bm25_5']:
                        if i in EV[t][0]: where.append(v[1][i][1])
            ids = set(re.findall(r'"docid": "([^"]+)"', obs)); seen |= ids
            if ids & EV[t][0]: break
        if nq: out.append(dict(t=j, nq=nq, per=dict(per), hit={k: int(v) for k, v in hit.items()}, found=bool(seen & EV[t][0]), ok=bool(r['success'])))
    print(j, len(out), flush=True)
# where the short gold answer sits inside the gold documents (only counts are kept)
apos = []
for j, t in enumerate(sorted(EV)):
    if j % NS != SH: continue
    a = str(sub[t].get('answer') or '').strip().lower()
    for g in EV[t][1]:
        raw = s.doc_raw(g)
        if raw and a: apos.append(json.loads(raw)['contents'].lower().find(a))
json.dump(dict(rows=out, where=where, apos=apos), open(sys.argv[5], 'w'))
