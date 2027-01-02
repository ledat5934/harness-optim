# usage: i74_query_features.py EVIDENCE_LABELS.json OUT.npz ; only queries written before the run met any evidence document
# train only, aggregates only: which measurable properties of a query predict the rank of an evidence document, across tasks?
import json,sys,collections,random,pathlib,re,math
sys.path[:0]=['.','scripts']
import i69_run as I, numpy as np
from benchmarks.browsecomp_plus import adapter as A
EV={q:(set(a),set(g)) for q,(a,g) in json.load(open(sys.argv[1])).items()}
P=pathlib.Path;b='browsecomp_plus'; NQ=60; K=200
rows=I.rows_of(P('results/i72/browsecomp_plus/L/lab_runs.jsonl'))
for a in ('R','N','M','MR'): rows+=I.rows_of(P('results/i69')/b/a/'runs.jsonl')
qt={r['query_id']:r['query'] for r in A._subset() if r['query_id'] in EV}
rng=random.Random(0); W=lambda s:re.findall(r'\w+',str(s).lower())
by=collections.defaultdict(list)
for r in rows: by[r['task_id']].append(r)
s=A.searcher(); s._s
from functools import lru_cache
ND=None
def hits(q):
    with s._lock:
        try:return [h.docid for h in s._s.search(q,K)]
        except Exception:return None
@lru_cache(None)
def rare(w):  # BM25 score of the best hit of the one-word query: grows with the word's rarity in the index
    with s._lock:
        try:
            h=s._s.search(w,1); return float(h[0].score) if len(h) else 0.
        except Exception: return 0.
F=['n_words','share_from_question','share_from_seen_docs_not_question','share_own_words','n_digits','n_capital','has_quotes','step_no','overlap_with_past_queries','mean_rarity','max_rarity']
X=[];Y=[];G=[];T5=[]
for t in EV:
    qw=set(W(qt[t])); pool=[]
    for r in rng.sample(by[t],min(40,len(by[t]))):
        try:d=json.load(open(r['trajectory_path']))
        except Exception:continue
        seen=set();past=set();n=0;found=False
        for e in d['events']:
            if e['type']!='step':continue
            if found: break
            if e['tool']=='search':
                q=str((e.get('args') or {}).get('query') or '')[:400]; w=W(q)
                if w:
                    ws=set(w); c=len(ws)
                    pool.append((q,[math.log(len(w)),len(ws&qw)/c,len((ws&seen)-qw)/c,len(ws-seen-qw)/c,sum(x.isdigit() for x in w),
                      sum(x[:1].isupper() for x in q.split())/max(1,len(q.split())),float('"' in q),math.log1p(n),len(ws&past)/c if past else 0.,
                      None]))
                    past|=ws; n+=1
            found=any(x in str(e.get('observation') or '') for x in EV[t][0])
            seen|=set(W(json.dumps(e.get('observation') or e.get('result') or e.get('output') or ''))[:20000])
    u={q:f for q,f in pool}; qs=rng.sample(sorted(u),min(NQ,len(u)))
    for q in qs:
        z=[rare(x) for x in set(W(q))][:60]; u[q][-1]=float(np.mean(z)); u[q].append(float(np.max(z)))
        h=hits(q)
        if h is None: continue
        k=next((i+1 for i,x in enumerate(h) if x in EV[t][0]),K*2)
        X.append(u[q]);Y.append(-math.log(k));T5.append(k<=5);G.append(t)
    print(len(G),flush=True)
X=np.array(X);Y=np.array(Y);T5=np.array(T5);G=np.array(G); ts=sorted(set(G))
np.savez(sys.argv[2],X=X,Y=Y,T5=T5,G=np.array([ts.index(g) for g in G]))
print('queries',len(Y),'top5 share %.3f'%T5.mean())
