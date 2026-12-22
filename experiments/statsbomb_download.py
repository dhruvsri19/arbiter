"""Saves shot and pressing counts for five 2015/16 leagues. Run this first.

Data: StatsBomb Open Data, https://github.com/statsbomb/open-data
"""
import json,gzip,time,urllib.request,sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
B='https://raw.githubusercontent.com/statsbomb/open-data/master/data'; O=Path('api_cache/statsbomb')
L={'E0':2,'SP1':11,'I1':12,'F1':7,'D1':9}
def get(u):
    for k in range(4):
        try:
            r=urllib.request.Request(u,headers={'Accept-Encoding':'gzip'})
            with urllib.request.urlopen(r,timeout=40) as f:
                b=f.read(); return json.loads(gzip.decompress(b) if f.headers.get('Content-Encoding')=='gzip' else b)
        except Exception as e:
            if k==3: raise
            time.sleep(2*(k+1))
def one(a):
    c,m=a; f=O/f"{m['match_id']}.json"
    if f.exists(): return 0
    ev=get(f"{B}/events/{m['match_id']}.json"); T={}
    h,w=m['home_team']['home_team_name'],m['away_team']['away_team_name']
    ids={m['home_team']['home_team_id']:h,m['away_team']['away_team_id']:w}
    for t in(h,w): T[t]=dict(xg=0,pen_xg=0,shots=0,passes=0,passes_own60=0,tackles=0,ints=0,fouls=0,high=0,pressures=0,pressures_high=0)
    for e in ev:
        if e['period']>2: continue
        s=T[ids[e['team']['id']]]; k=e['type']['name']; x=(e.get('location') or [0])[0]
        if k=='Shot':
            s['shots']+=1; s['xg']+=e['shot']['statsbomb_xg']
        elif k=='Pass':
            s['passes']+=1; s['passes_own60']+=x<72
        elif k=='Pressure':
            s['pressures']+=1; s['pressures_high']+=x>48
        else:
            d='tackles' if k=='Duel' and e['duel']['type']['name']=='Tackle' else {'Interception':'ints','Foul Committed':'fouls'}.get(k)
            if d: s[d]+=1; s['high']+=x>48
    f.write_text(json.dumps(dict(league=c,date=m['match_date'],home=h,away=w,hg=m['home_score'],ag=m['away_score'],H=T[h],A=T[w]))); return 1
if __name__=='__main__':
    O.mkdir(parents=True,exist_ok=True)
    J=[(c,m) for c,i in L.items() for m in get(f"{B}/matches/{i}/27.json")]
    print(len(J),flush=True); t=time.time()
    J=J[:int(sys.argv[1])] if len(sys.argv)>1 else J
    with ProcessPoolExecutor(8) as p: n=sum(p.map(one,J,chunksize=4))
    print(n,'fetched',round(time.time()-t),'s')
