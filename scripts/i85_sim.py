"""I-85: which trial rule finds the better module? A module shifts the solve rate of all questions (spread between trials, drift over a session) and of
single questions; one roll = one run on each of 35 questions. No data of ours enters."""
import numpy as np
rng=np.random.default_rng(0); N=6000
def world(T,sd,drift):
    # base rate of each of the 35 questions, a module's shift on the logit scale, plus module x question interaction
    q=rng.normal(-1.6,2.0,(N,1,35)); m=rng.normal(0,sd,(N,T,1))+drift*np.arange(T)[None,:,None]
    p=1/(1+np.exp(-(q+m+rng.normal(0,.8,(N,T,35)))))
    g=np.linspace(-6,6,241); s=np.sqrt(4+.64); w=np.exp(-g**2/2/s**2); w/=w.sum()
    tq=(w[None,None,:]/(1+np.exp(-(g[None,None,:]-1.6+m)))).sum(-1)
    return p,tq
def run(T,rule,sd,drift,margin=.1,base=.23):
    p,tq=world(T,sd,drift); a=(rng.random(p.shape)<p).mean(-1); b=(rng.random(p.shape)<p).mean(-1); two=(a+b)/2
    cost=np.zeros(N); el=np.zeros((N,T),bool)
    if rule=='all2': el[:]=True; cost[:]=2*T
    elif rule=='race':
        best=np.full(N,base)
        for t in range(T):
            go=a[:,t]>=best-margin; el[:,t]=go; cost+=1+go; best=np.where(go,np.maximum(best,two[:,t]),best)
    elif rule=='late':   # one roll each, second roll for the best k at the end
        k=int(margin); ix=np.argsort(-a,1)[:,:k]; np.put_along_axis(el,ix,True,1); cost[:]=T+k
    sc=np.where(el,two,-1); ix=np.argsort(-sc,1)[:,:2]; top=np.take_along_axis(tq,ix,1)
    ok=np.take_along_axis(el,ix,1); top=np.where(ok,top,0)
    return top[:,0].mean(), top.max(1).mean(), tq.max(1).mean(), cost.mean()
for sd,drift in ((.3,0),(.6,0),(.3,.08),(.6,.08)):
    print(f"spread {sd}, drift {drift}")
    for T,rule,m in ((6,'all2',0),(8,'all2',0),(10,'race',.05),(10,'race',.10),(10,'race',.15),(12,'race',.05),(12,'race',.10),(10,'late',4),(12,'late',3),(14,'late',4)):
        r=run(T,rule,sd,drift,m); print(f"  {T:2d} {rule} {m}: first {r[0]:.3f}, better of two {r[1]:.3f}, best possible {r[2]:.3f}, cost {r[3]:.1f} rolls")
