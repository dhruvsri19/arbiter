"""Compares the goals-only model with the shots blend on matches since 2024/25.

    python3 experiments/shots.py
"""
import sys,os; sys.path.insert(0,os.getcwd())
import numpy as np, data
from concurrent.futures import ProcessPoolExecutor
from footy.backtest import *
NEW=dict(shot_weight=.4,off_target_value=0.,half_life=270,prior_strength=2.,promoted_prior=-.3)
def job(a):
    m,s=a; return walk_forward(m,**s)
if __name__=='__main__':
    L={c:data.load_matches(c,data.SEASONS) for c in data.LEAGUES}
    with ProcessPoolExecutor(4) as p: R=list(p.map(job,[(m,s) for m in L.values() for s in({},NEW)]))
    allg=[];rng=np.random.default_rng(1)
    def ci(d,dates):
        u,i=np.unique(dates,return_inverse=True); S=np.bincount(i,d);n=np.bincount(i)
        k=rng.integers(0,len(u),(10000,len(u))); return np.percentile(S[k].sum(1)/n[k].sum(1),[2.5,97.5]).round(5)
    for j,c in enumerate(L):
        rows,old,_=R[2*j]; _,new,_=R[2*j+1]; bk=bookmaker_probabilities(rows); ok=~np.isnan(bk).any(1)
        rows,old,new,bk=rows[ok],old[ok],new[ok],bk[ok]
        for n,p in(('old',old),('new',new),('book',bk)): print(c,n,len(rows),{k:round(v,4) for k,v in metrics(p,rows.result).items()})
        idx=np.array([OUTCOMES.index(r) for r in rows.result]); a=np.arange(len(idx))
        g=np.log(new[a,idx])-np.log(old[a,idx]); Y=np.eye(3)[idx]; b=((old-Y)**2).sum(1)-((new-Y)**2).sum(1)
        dt=np.array([c+str(x) for x in rows.date]); allg.append((g,b,dt)); print('  log-loss gain',g.mean().round(5),ci(g,dt),'brier gain',b.mean().round(5),ci(b,dt))
        for s in sorted(set(rows.season)): print('   ',s,g[(rows.season==s).to_numpy()].mean().round(5))
    g,b,dt=(np.concatenate(z) for z in zip(*allg)); print('BOTH log-loss',g.mean().round(5),ci(g,dt),'brier',b.mean().round(5),ci(b,dt))
