# Illustration, not a candidate rule: each of the month's 20 coins gets 1/20 of the account in 5 equal parts.
# Buy one part when flat, one more each time price is 10% below the last buy, sell all at 5% above the average. No stop.
from datetime import date, timedelta
from pathlib import Path
from auraquant import tickets as t
p=t.load(Path.home()/'.local/share/auraquant/archive/files',date(2020,10,1),date(2026,1,1)); d=[(date(2021,1,1)+timedelta(n),[],[]) for n in range(1826)]; D=timedelta(1); C=.0015
def go(parts,stop=None):
    cash,held,curve,res,dead=1.0,{},[],[],0; coins=[];v=1.0;stuck=[]
    for day,_,_ in d:
        if day.day==1 or not coins: coins=t.members(p,day)
        for s in coins:
            if s not in held and day in p[s] and len(held)<20:
                b=p[s][day]; m=v/20/parts; held[s]=dict(u=m/b.open,cost=m,last=b.open,n=1,m=m,day=day); cash-=m*(1+C)
        val=0
        for s in list(held):
            h=held[s]; b=p[s].get(day)
            if b is None: del held[s]; continue
            while h['n']<parts and b.low<=h['last']*.9:
                x=min(b.open,h['last']*.9); h['u']+=h['m']/x; h['cost']+=h['m']; h['last']=x; h['n']+=1; cash-=h['m']*(1+C)
            goal=h['cost']/h['u']*1.05; out=None
            cash-=h['u']*b.close*b.funding
            if b.high>=goal and day>h['day']: out=max(goal,b.open)
            elif day+D not in p[s] and day!=d[-1][0]: out=b.close*.95; dead+=1
            if out: cash+=h['u']*out*(1-C); res.append(h['u']*out*(1-C)-h['cost']*(1+C)); del held[s]
            else: val+=h['u']*b.close
        v=cash+val; curve.append((day,v))
        if v<=0: print('ruined',day); break
    s=t.summary(curve); lost=[h['u']*p[k][d[-1][0]].close/h['cost']-1 for k,h in held.items() if d[-1][0] in p[k]]
    print(f'parts {parts}: closed {len(res)}, winners {sum(r>0 for r in res)/len(res):.1%}, total {s["total"]:+.0%}, max dd {s["max_drawdown"]:.0%}',{y:f'{x:+.0%}' for y,x in s['years'].items()},f'open at the end {len(lost)}, average {sum(lost)/max(1,len(lost)):+.0%}, delisted {dead}')
go(5); go(1)
b=p['BTCUSDT']; print('BTC hold %+.0f%%'%(100*(b[d[-1][0]].close/b[d[0][0]].open-1)))
