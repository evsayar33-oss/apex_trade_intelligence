"""Finite, versioned search space; deterministic exploration, no outcome-based mutation of old IDs."""
import hashlib,json,random
from types import SimpleNamespace
import numpy as np
import pandas as pd
from .vendor import indicator_bank as ib
from .vendor import features as ict

EXTRA=("sma","ema","momentum","breakout","mean_revert","vwap","obv","compression","fvg","OB","BB","MB","RB","PB","VB","sweep","fib","efficiency","autocorrelation","volatility","range_reversal")
FAMILIES=tuple(ib.FAMILIES)+EXTRA
MIRROR={"above":"below","below":"above","cross_up":"cross_down","cross_down":"cross_up","rising":"falling","falling":"rising"}

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def rule_for(family,rng,frame,base):
    if family in ib.FAMILIES:return ib.choose(family,rng,default=base,frame=frame)
    return {"name":family,"n":20 if base else rng.choice([5,10,14,20,30,50,100,200]),"threshold":1.0 if base else rng.choice([.5,1.,1.5,2.])}

def catalogue(cell,cursor,count,frame,parents=()):
    """First pass covers every family; later batches include reversals, syntheses, regimes and exit styles."""
    for i in range(cursor,cursor+count):
        rng=random.Random(digest({"version":"catalogue-v1","cell":cell,"index":i}))
        family=FAMILIES[i%len(FAMILIES)];base=i<len(FAMILIES)
        p={"family":family,"rule":rule_for(family,rng,frame,base),
           "side":("both","long","short")[i//len(FAMILIES)%3],
           "reverse":False if base else rng.choice([True,False]),
           "confluence":"none" if base else rng.choice(["none","trend","higher","volatility","compression","dual"]),
           "regime":"any" if base else rng.choice(["any","trend","range","stress","calm"]),
           "stop_kind":"atr" if base else rng.choice(["atr","swing","percent"]),
           "stop":1.5 if base else rng.choice([.75,1,1.5,2,2.5,3]),
           "target":2. if base else rng.choice([1.,1.5,2.,3.,4.,6.,None]),
           "exit":"bracket" if base else rng.choice(["bracket","breakeven","trailing","time","no_progress","signal_exit","partial"]),
           "entry":"market" if base else rng.choice(["market","limit","breakout"]),
           "max_hold":12 if base else rng.choice([3,6,12,24,48]),
           "entry_offset":.25}
        if p["confluence"]=="dual":p["second"]=rule_for(rng.choice(FAMILIES),rng,frame,False)
        # A quarter of later exploration mutates development-only survivors, without
        # reading reused diagnostic holdouts. Remaining trials explore the full catalogue.
        if not base and parents and i%4==0:
            parent=parents[rng.randrange(len(parents))]
            p={k:v for k,v in parent.items() if k!="id"}
            k=rng.choice(["stop","target","exit","entry","max_hold","regime","side","reverse"])
            values={"stop":[.75,1,1.5,2,2.5,3],"target":[1.,1.5,2.,3.,4.,6.,None],
                    "exit":["bracket","breakeven","trailing","time","no_progress","signal_exit","partial"],
                    "entry":["market","limit","breakout"],"max_hold":[3,6,12,24,48],
                    "regime":["any","trend","range","stress","calm"],
                    "side":["both","long","short"],"reverse":[True,False]}
            p[k]=rng.choice([x for x in values[k] if x!=p.get(k)])
        p["id"]=digest(p)[:24]
        yield p

class Features:
    def __init__(self,bars,frame):
        self.b=bars;self.frame=frame;self.atr=ib.tr(bars).rolling(14).mean()
        self.trend=np.sign(bars.close-bars.close.rolling(50).mean())
        vol=bars.close.pct_change().rolling(20).std()
        self.vratio=vol/vol.rolling(100).median()
        self.regime=pd.Series(np.select([self.vratio>1.75,self.vratio<.65,
                    (bars.close.pct_change(20).abs()>vol*np.sqrt(20))],["stress","calm","trend"],default="range"),index=bars.index)
        self.regime=self.regime.where(self.vratio.notna(),"unknown")
        self.cache={};self.zones=None
    def higher(self):
        # Higher horizon on fixed closed bins; omit incomplete groups rather than backfilling.
        if self.frame=="1w":return self.trend
        rule={"5m":"1h","15m":"4h","30m":"4h","1h":"1D","4h":"1D","1d":"7D"}[self.frame]
        from .config import FRAMES
        parts=int(pd.Timedelta(rule).total_seconds()/FRAMES[self.frame])
        group=self.b.close.resample(rule,label="right",closed="right")
        last=group.last().where(group.count()==parts)
        avg=last.rolling(10,min_periods=5).mean()
        signed=np.sign(last-avg)
        # reindex with previous completed time only, no interpolation across unavailable group.
        return signed.reindex(self.b.index,method="ffill")
    def zone_signal(self,name):
        b=self.b;idx=b.index
        if self.zones is None:
            self.zones=ict.detect_all(*(b[k].to_numpy(dtype=float) for k in ("open","high","low","close")),self.atr.to_numpy(),
              SimpleNamespace(fvg_min_atr=.1,swing_k=2,rejection_wick=.5,vacuum_gap_atr=.25))
        zone=self.zones["FVG" if name=="fvg" else name]
        arr=np.zeros(len(b))
        # Confirmed origin only; future invalidation index deliberately unused.
        for j,d in zip(zone[0],zone[1]):arr[int(j)]=int(d)
        return pd.Series(arr,index=idx)
    def signed(self,rule):
        key=digest(rule)
        if key in self.cache:return self.cache[key]
        name=rule["name"];b=self.b;c=b.close;h=b.high;l=b.low;v=b.volume
        if name in ib.FAMILIES:
            up,valid=ib.signal(b,rule)
            down,valid2=ib.signal(b,{**rule,"op":MIRROR[rule["op"]]})
            x=pd.Series(np.where(up,1,np.where(down,-1,0)),index=b.index,dtype=float).where(valid&valid2)
        else:
            n=rule["n"];t=rule["threshold"]
            if name in ("fvg","OB","BB","MB","RB","PB","VB"):x=self.zone_signal(name)
            elif name=="sma":x=np.sign(c-c.rolling(n).mean())
            elif name=="ema":x=np.sign(c-c.ewm(span=n,min_periods=n,adjust=False).mean())
            elif name=="momentum":x=np.sign(c.pct_change(n))
            elif name=="breakout":x=pd.Series(np.select([c>h.shift().rolling(n).max(),c<l.shift().rolling(n).min()],[1,-1],default=0),index=b.index).where(h.shift().rolling(n).max().notna())
            elif name=="mean_revert":
                z=(c-c.rolling(n).mean())/c.rolling(n).std().replace(0,np.nan);x=pd.Series(np.select([z<-t,z>t],[1,-1],default=0),index=b.index).where(z.notna())
            elif name=="vwap":
                vw=((h+l+c)/3*v).rolling(n).sum()/v.rolling(n).sum().replace(0,np.nan);x=np.sign(c-vw)
            elif name=="obv":x=np.sign((np.sign(c.diff())*v).rolling(n).sum())
            elif name=="compression":
                std=c.pct_change().rolling(n).std();x=np.sign(c.diff(n)).where(std<std.rolling(n*2).median(),0).where(std.rolling(n*2).median().notna())
            elif name=="sweep":
                lo=l.shift().rolling(n).min();hi=h.shift().rolling(n).max()
                x=pd.Series(np.select([(l<lo)&(c>lo),(h>hi)&(c<hi)],[1,-1],default=0),index=b.index).where(lo.notna())
            elif name=="fib":
                lo=l.shift().rolling(n).min();hi=h.shift().rolling(n).max();pos=(c-lo)/(hi-lo).replace(0,np.nan)
                x=pd.Series(np.select([pos.between(.382,.5),pos.between(.5,.618,inclusive="right")],[1,-1],default=0),index=b.index).where(pos.notna())
            elif name=="efficiency":
                value=c.diff(n)/c.diff().abs().rolling(n).sum().replace(0,np.nan);x=np.sign(value).where(value.abs()>.2*t,0).where(value.notna())
            elif name=="autocorrelation":
                ret=c.pct_change();corr=ret.rolling(n).corr(ret.shift());x=np.sign(ret*corr).where(corr.abs()>.1*t,0).where(corr.notna())
            elif name=="volatility":x=np.sign(c.diff(n)).where(self.vratio>t,0).where(self.vratio.notna())
            elif name=="range_reversal":
                loc=(c-l)/(h-l).replace(0,np.nan);x=pd.Series(np.select([loc>.8,loc<.2],[1,-1],default=0),index=b.index).where(loc.notna())
            else:raise ValueError(name)
        self.cache[key]=x
        return x
    def signal(self,p):
        x=self.signed(p["rule"]).copy()
        if p["reverse"]:x=-x
        mode=p["confluence"]
        if mode=="trend":x=x.where(x==self.trend,0).where(self.trend.notna())
        elif mode=="higher":
            hi=self.higher();x=x.where(x==hi,0).where(hi.notna())
        elif mode=="volatility":x=x.where(self.vratio>1,0).where(self.vratio.notna())
        elif mode=="compression":x=x.where(self.vratio<1,0).where(self.vratio.notna())
        elif mode=="dual":
            y=self.signed(p["second"]);x=x.where(x==y,0).where(y.notna())
        if p["regime"]!="any":x=x.where(self.regime==p["regime"],0).where(self.regime!="unknown")
        if p["side"]=="long":x=x.where(x>=0,0).where(x.notna())
        if p["side"]=="short":x=x.where(x<=0,0).where(x.notna())
        return x
