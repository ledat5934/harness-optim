# usage: python3 scripts/i69_min_effect.py ; aggregates only: paired variance in the finished I-69 confirm, then the smallest effects the next tests can detect
import json,collections,math,statistics as st
d=collections.defaultdict(lambda: collections.defaultdict(list)); lab=collections.Counter()
for l in open('results/i69/browsecomp_plus/confirm.jsonl'):
    r=json.loads(l); m=r['method']; lab[m]+=1; d[m][r['task_id']].append(int(r['success']))
print(dict(lab))
def comp(a,b):
    t=sorted(set(d[a])&set(d[b])); x=[st.mean(d[a][i])-st.mean(d[b][i]) for i in t]
    v=st.variance(x)
    w=st.mean([sum(st.variance(d[m][i]) for m in (a,b))/2 for i in t if len(d[a][i])==2==len(d[b][i])]) # run noise in diff at 2 rolls
    return st.mean(x),v,w,max(0,v-w)
ms=list(d); out=[]
for i,a in enumerate(ms):
    for b in ms[i+1:]:
        m,v,w,bt=comp(a,b); out.append((a,b,m,v,w,bt)); print(a,b,'diff %.1f sd %.3f run-noise var %.3f between-task var %.3f'%(100*m,v**.5,w,bt))
z={.0125:2.2414,.025:1.96}
W=st.median(o[4] for o in out)*2; B=st.median(o[5] for o in out)
for name,n,k,a in (('early',100,2,.0125),('I-72 confirm',150,3,.0125),('I-73 confirm',100,2,.025),('150x5',150,5,.0125),('250x2',250,2,.0125),('250x3',250,3,.025),('100x6',100,6,.025)):
    se=math.sqrt((B+W/k)/n); print('%-13s se %.1fpp  needs observed >= %.1fpp; 80%% power at true %.1fpp'%(name,100*se,100*z[a]*se,100*(z[a]+.8416)*se))
