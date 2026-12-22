"""Compares our rough pressing estimate with location-based pressing.

Data: StatsBomb Open Data, https://github.com/statsbomb/open-data
"""
import json,glob
import numpy as np,pandas as pd
from collections import Counter
M=[json.load(open(f)) for f in glob.glob('api_cache/statsbomb/*.json')]
print(Counter(m['league'] for m in M)); R=[]
for m in M:
    for t,u,v in((m['home'],m['H'],m['A']),(m['away'],m['A'],m['H'])):
        R.append(dict(team=m['league']+t,date=m['date'],league=m['league'],proxy=v['passes']/max(1,u['tackles']+u['ints']+u['fouls']),true=v['passes_own60']/max(1,u['high']),press_high=-u['pressures_high']/max(1,v['passes_own60']),xg=u['xg'],opp=v['passes']))
d=pd.DataFrame(R).sort_values('date'); print(d[['proxy','true','press_high','xg']].describe().loc[['mean','std']].round(2))
print('single match corr',d[['proxy','true','press_high']].corr().round(2).to_string())
s=d.groupby(['league','team'])[['proxy','true','press_high']].mean(); z=s.groupby('league').transform(lambda x:(x-x.mean())/x.std())
print('season, within league',len(z)); print(z.corr().round(2).to_string())
l=d.groupby('team').head(10).groupby(['league','team'])[['proxy','true']].mean(); l=l.groupby('league').transform(lambda x:(x-x.mean())/x.std(ddof=0))
print('10-match corr',l.corr().iloc[0,1].round(2)); hi=l.proxy<=-.8
print('flagged as pressing',hi.sum(),'of which truly press more than average',(l.true[hi]<0).mean().round(2),'clearly',(l.true[hi]<=-.8).mean().round(2))
