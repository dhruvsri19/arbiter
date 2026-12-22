"""Does the score model improve if it also learns from xG?

Data: StatsBomb Open Data, https://github.com/statsbomb/open-data
"""
import os,sys,json,glob
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1')
sys.path.insert(0,os.getcwd())
import numpy as np,pandas as pd
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import footy.model as sm
W=(0.,.2,.4,.6,.8,1.); LG=('E0','SP1','I1','F1','D1')
def load(c):
    fr=[]
    for s in('1314','1415','1516'):
        d=pd.read_csv(f'https://www.football-data.co.uk/mmz4281/{s}/{c}.csv',encoding='latin-1',on_bad_lines='skip').dropna(subset=['HomeTeam','FTHG'])
        d=d[['Date','HomeTeam','AwayTeam','FTHG','FTAG','FTR']].set_axis(['date','home','away','home_goals','away_goals','result'],axis=1); d['season']=s; d['date']=pd.to_datetime(d.date,dayfirst=True,format='mixed'); fr.append(d)
    d=pd.concat(fr).sort_values('date').reset_index(drop=True)
    sb=[m for f in glob.glob('api_cache/statsbomb/*.json') if (m:=json.load(open(f)))['league']==c]
    cur=d[d.season=='1516']; key=defaultdict(list); V=defaultdict(Counter)
    for r in cur.itertuples(): key[r.date.strftime('%Y-%m-%d'),r.home_goals,r.away_goals].append(r)
    for m in sb:
        for r in key[m['date'],m['hg'],m['ag']]: V[m['home']][r.home]+=1; V[m['away']][r.away]+=1
    nm={k:v.most_common(1)[0][0] for k,v in V.items()}; assert len(set(nm.values()))==len(nm),(c,nm)
    X={(nm[m['home']],nm[m['away']]):(m['H']['xg'],m['A']['xg'],m['hg'],m['ag']) for m in sb if m['home'] in nm and m['away'] in nm}
    g=[X.get((r.home,r.away)) if r.season=='1516' else None for r in d.itertuples()]
    ok=sum(x is not None and x[2]==r.home_goals and x[3]==r.away_goals for x,r in zip(g,d.itertuples()))
    d['hx']=[x[0] if x else np.nan for x in g]; d['ax']=[x[1] if x else np.nan for x in g]
    return d,(c,len(cur),len(sb),ok)
def fit(past,day,w):
    def shots(m,wt,_):
        G=m[['home_goals','away_goals']].to_numpy(float); X=m[['hx','ax']].to_numpy(float); k=np.isfinite(X).all(1)
        if not k.any(): return G[:,0],G[:,1]
        X=X*(wt[k]@G[k].sum(1))/(wt[k]@X[k].sum(1)); o=np.where(k[:,None],X,G); return o[:,0],o[:,1]
    sm.goals_from_shots=shots
    return sm.fit_model(past,day,'1516',shot_weight=w)
def job(a):
    d,w=a; P=[]; rows=[]
    for day,t in d[d.season=='1516'].groupby('date'):
        m=fit(d[d.date<day],day,w)
        for r in t.itertuples():
            p=sm.outcome_probabilities(sm.score_grid(m,r.home,r.away)); P.append(np.log(p['HDA'.index(r.result)])); rows.append(day)
    return np.array(P),np.array(rows)
if __name__=='__main__':
    D={}
    for c in LG:
        D[c],i=load(c); print('league, matches, statsbomb, matched',i)
    use=[c for c in LG if D[c].hx.notna().sum()>300]; print('using',use)
    K=[(c,w) for c in use for w in W]
    with ProcessPoolExecutor(8) as p: R=dict(zip(K,p.map(job,[(D[c],w) for c,w in K])))
    print('mean log loss by xG weight',W)
    for c in use: print(c,[round(-R[c,w][0].mean(),4) for w in W])
    print('all',[round(-np.concatenate([R[c,w][0] for c in use]).mean(),4) for w in W])
    rng=np.random.default_rng(1); G=[];Y=[]
    def ci(g,y):
        _,i=np.unique(y,return_inverse=True); a=np.bincount(i,g);n=np.bincount(i);k=rng.integers(0,len(n),(10000,len(n))); return np.percentile(a[k].sum(1)/n[k].sum(1),[2.5,97.5]).round(4)
    for c in use:
        w=max(W,key=lambda w:np.concatenate([R[o,w][0] for o in use if o!=c]).sum())
        g=R[c,w][0]-R[c,0.][0]; y=np.array([c+str(z) for z in R[c,w][1]]); G.append(g);Y.append(y)
        late=g[len(g)//2:].mean(); print(c,'weight',w,'gain',g.mean().round(4),ci(g,y),'second half of season',late.round(4))
    print('POOLED',len(np.concatenate(G)),np.concatenate(G).mean().round(4),ci(np.concatenate(G),np.concatenate(Y)))
