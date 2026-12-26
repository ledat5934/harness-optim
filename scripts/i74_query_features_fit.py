# usage: i74_query_features_fit.py FEATURES.npz ; within-task correlations and held-out-task fit (train only)
import sys
import numpy as np
def rankdata(a):
    u,i,c=np.unique(a,return_inverse=True,return_counts=True); e=np.cumsum(c); return (e-(c-1)/2)[i]
z=np.load(sys.argv[1]);X,Y,T5,G=z['X'].astype(float),z['Y'],z['T5'],z['G']
F=['n_words(log)','from_question','from_seen_docs','own_words','digits','capitals','quotes','step_no(log)','overlap_past','mean_rarity','max_rarity']
g=[i for i in sorted(set(G)) if len(set(Y[G==i]))>1]; print('tasks with varied ranks',len(g),'queries',len(Y))
r=lambda a:(rankdata(a)-(len(a)+1)/2)/len(a)
XR=np.zeros_like(X);YR=np.zeros(len(Y))
for i in g:
    m=G==i; YR[m]=r(Y[m])
    for j in range(X.shape[1]): XR[m,j]=r(X[m,j])
for j,f in enumerate(F):
    c=np.array([np.corrcoef(XR[G==i,j],YR[G==i])[0,1] for i in g]); c=c[~np.isnan(c)]
    print('%-16s within-task rank corr mean %+.3f  t %+.1f  share of tasks > 0 %.2f'%(f,c.mean(),c.mean()/c.std(ddof=1)*len(c)**.5,(c>0).mean()))
def feats(A): return np.c_[A,A**2,*[A[:,[a]]*A[:,[b]] for a in range(A.shape[1]) for b in range(a)]]
for name,H in (('linear',XR),('quadratic',feats(XR))):
    au=[];top=[];base=[]
    for i in g:
        tr=np.isin(G,g)&(G!=i);te=G==i
        lam=10. if name=='linear' else 100.
        w=np.linalg.solve(H[tr].T@H[tr]+lam*np.eye(H.shape[1])/10,H[tr].T@YR[tr]);p=H[te]@w;y=Y[te]
        d=np.sign(y[:,None]-y[None]);q=np.sign(p[:,None]-p[None]);u=d>0
        au.append((q[u]>0).mean()+.5*(q[u]==0).mean()); k=max(1,te.sum()//10); o=np.argsort(-p)[:k]; top.append(T5[te][o].mean());base.append(T5[te].mean())
    au=np.array(au);dd=np.array(top)-np.array(base)
    print(name,'held-out-task pair AUC %.3f (se %.3f)'%(au.mean(),au.std(ddof=1)/len(au)**.5),'| top-5 hit rate: best predicted tenth %.3f vs all %.3f, diff t %.1f'%(np.mean(top),np.mean(base),dd.mean()/(dd.std(ddof=1)/len(dd)**.5)))
