"""Bounded public-data adapters. Separate instruments and providers; no gap filling."""
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode, quote
from urllib.error import HTTPError, URLError
import json, io, zipfile, time
import numpy as np
import pandas as pd
from .config import ASSETS, FRAMES, MAX_HTTP_REQUESTS, MAX_RESPONSE_BYTES, MAX_BARS

OHLCV=["open","high","low","close","volume"]
class Unavailable(RuntimeError): pass
class Budget:
    def __init__(self,max_requests=MAX_HTTP_REQUESTS,seconds=180):
        self.left=max_requests; self.deadline=time.monotonic()+seconds; self.cooldown=set()
    def read(self,url):
        from urllib.parse import urlsplit
        host=urlsplit(url).hostname
        if host in self.cooldown: raise Unavailable("provider cooldown")
        if self.left<=0 or time.monotonic()>=self.deadline: raise Unavailable("request budget")
        self.left-=1
        try:
            with urlopen(Request(url,headers={"User-Agent":"APEX-research/1.0","Accept":"*/*"}),timeout=max(1,min(10,self.deadline-time.monotonic()))) as r:
                body=r.read(MAX_RESPONSE_BYTES+1)
            if len(body)>MAX_RESPONSE_BYTES: raise Unavailable("response budget")
            return body
        except HTTPError as e:
            if e.code in (403,418,429): self.cooldown.add(host)
            raise Unavailable("HTTP "+str(e.code)) from e
        except (URLError,TimeoutError,OSError) as e:
            raise Unavailable(type(e).__name__) from e
    def json(self,url): return json.loads(self.read(url))

@dataclass
class Observation:
    asset:str
    instrument:str
    provider:str
    kind:str
    frame:str
    bars:pd.DataFrame
    observed_at:pd.Timestamp
    volume_type:str
    source:str
    errors:tuple=()
    @property
    def last(self): return self.bars.index[-1]
    @property
    def age(self): return (self.observed_at-self.last).total_seconds()
    @property
    def live_eligible(self):
        return self.kind=="crypto_spot" and self.provider=="binance" and self.age<=2*FRAMES[self.frame]
    def metadata(self):
        return {"asset":self.asset,"instrument":self.instrument,"provider":self.provider,
                "kind":self.kind,"frame":self.frame,"from":self.bars.index[0].isoformat(),
                "last_closed":self.last.isoformat(),"observed_at":self.observed_at.isoformat(),
                "age_seconds":round(self.age),"bars":len(self.bars),"volume_type":self.volume_type,
                "source":self.source,"fresh_native":self.live_eligible,"errors":list(self.errors)}

def now_utc(): return pd.Timestamp(datetime.now(timezone.utc))
def validate(frame,now,seconds,strict=False):
    if not isinstance(frame.index,pd.DatetimeIndex) or frame.index.tz is None:
        raise Unavailable("timezone required")
    frame=frame.copy();frame.index=frame.index.tz_convert("UTC")
    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise Unavailable("duplicate or unordered bars")
    frame=frame.loc[frame.index<=now,OHLCV].astype(float)
    if frame.empty: raise Unavailable("no closed candles")
    a=frame.to_numpy()
    if not np.isfinite(a).all() or (a[:,:4]<=0).any() or (a[:,4]<0).any():
        raise Unavailable("invalid/nonfinite candle")
    if ((frame.high<frame[["open","close","low"]].max(axis=1))|
        (frame.low>frame[["open","close","high"]].min(axis=1))).any():
        raise Unavailable("OHLC invariant")
    if strict:
        # Keep the latest continuous segment, never interpolate. Explicit count remains visible.
        jumps=np.flatnonzero(np.diff(frame.index.asi8)!=seconds*10**9)
        if len(jumps): frame=frame.iloc[jumps[-1]+1:]
    return frame.tail(MAX_BARS)

def parse_binance(rows,seconds,now):
    if not isinstance(rows,list) or not rows: raise Unavailable("empty Binance response")
    times=np.array([int(r[0]) for r in rows],dtype=np.int64)
    times=np.where(times>10**14,times//1000,times)
    idx=pd.to_datetime(times,unit="ms",utc=True)+pd.Timedelta(seconds=seconds)
    frame=pd.DataFrame([[float(r[i]) for i in range(1,6)] for r in rows],columns=OHLCV,index=idx)
    return validate(frame,now,seconds,True)

def binance(asset,frame,budget,now,pages=1):
    spec=ASSETS[asset]; seconds=FRAMES[frame]
    for base in ("https://api.binance.com","https://data-api.binance.vision"):
        try:
            groups=[];end=int(now.timestamp()*1000)
            for _ in range(pages):
                url=base+"/api/v3/klines?"+urlencode({"symbol":spec.native,"interval":frame,"limit":1000,"endTime":end})
                rows=budget.json(url)
                if not rows or not isinstance(rows,list): raise Unavailable("no klines")
                groups.insert(0,rows);end=int(rows[0][0])-1
                if len(rows)<1000:break
            bars=parse_binance([r for g in groups for r in g],seconds,now)
            return Observation(asset,spec.native,"binance","crypto_spot",frame,bars,now,"native_base_volume",base)
        except (Unavailable,ValueError,TypeError,KeyError,IndexError) as e: err=e
    raise Unavailable(str(err))

def coinbase(asset,frame,budget,now,pages=2):
    if frame not in ("5m","15m","1h","1d"): raise Unavailable("Coinbase unsupported interval")
    seconds=FRAMES[frame]; pair=asset+"-USD";groups=[]
    end=now.floor(pd.Timedelta(seconds=seconds))
    url="https://api.exchange.coinbase.com/products/"+pair+"/candles"
    for _ in range(pages):
        start=end-pd.Timedelta(seconds=seconds*299)
        rows=budget.json(url+"?"+urlencode({"granularity":seconds,"start":start.isoformat(),"end":end.isoformat()}))
        if not isinstance(rows,list) or not rows: raise Unavailable("empty Coinbase response")
        groups+=rows;end=start
    unique={int(r[0]):r for r in groups}
    rows=[unique[k] for k in sorted(unique)]
    idx=pd.to_datetime([r[0] for r in rows],unit="s",utc=True)+pd.Timedelta(seconds=seconds)
    bars=validate(pd.DataFrame([[r[3],r[2],r[1],r[4],r[5]] for r in rows],index=idx,columns=OHLCV),now,seconds,True)
    return Observation(asset,pair,"coinbase","crypto_usd_reference",frame,bars,now,"native_base_volume",url)

def yahoo(asset,frame,budget,now):
    spec=ASSETS[asset]; requested="1h" if frame=="4h" else frame
    if requested not in ("5m","15m","30m","1h","1d","1w"): raise Unavailable("unsupported interval")
    interval="1wk" if requested=="1w" else requested
    period={"5m":"60d","15m":"60d","30m":"60d","1h":"730d","1d":"max","1w":"max"}[requested]
    seconds=FRAMES[requested]; error=None
    for host in ("query1.finance.yahoo.com","query2.finance.yahoo.com"):
        try:
            url=f"https://{host}/v8/finance/chart/{quote(spec.reference,safe='')}?"+urlencode({"interval":interval,"range":period,"includePrePost":"true"})
            result=budget.json(url)["chart"]["result"][0]
            dates=result["timestamp"]; q=result["indicators"]["quote"][0]
            if result["meta"]["symbol"]!=spec.reference: raise Unavailable("symbol mismatch")
            # Daily/weekly close conservatively assigned the next UTC day/week.
            idx=pd.to_datetime(dates,unit="s",utc=True)+pd.Timedelta(seconds=seconds)
            df=pd.DataFrame({k:q[k] for k in OHLCV},index=idx).dropna()
            bars=validate(df,now,seconds,False)
            if frame=="4h": bars=resample(bars,"4h",4)
            return Observation(asset,spec.reference,"yahoo",spec.kind if asset not in ("BTC","ETH") else "crypto_usd_reference",frame,bars,now,"provider_reported_volume",url.split("?")[0])
        except (Unavailable,ValueError,TypeError,KeyError,IndexError) as e:error=e
    raise Unavailable(str(error))

def resample(bars,target,parts):
    rule=pd.Timedelta(seconds=FRAMES[target])
    res=bars.resample(rule,label="right",closed="right")
    out=res.agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"})
    return out.loc[res.close.count()==parts].dropna()

def fetch(asset,frame,budget,now=None,research=False):
    now=now if now is not None else now_utc();errors=[]
    providers=[binance,coinbase,yahoo] if asset in ("BTC","ETH") else [yahoo]
    for fn in providers:
        try:
            obs=fn(asset,frame,budget,now,pages=(4 if research and frame=="1d" else 2 if research else 1)) if fn is binance else fn(asset,frame,budget,now)
            obs.errors=tuple(errors);return obs
        except (Unavailable,ValueError,TypeError,KeyError,IndexError) as e: errors.append(f"{fn.__name__}: {e}")
    raise Unavailable("; ".join(errors))

def binance_archive(asset,frame,month,budget,now):
    """Immutable historical-segment loader; use in bounded backfill, never as live quote."""
    import hashlib
    pair=ASSETS[asset].native
    url=f"https://data.binance.vision/data/spot/monthly/klines/{pair}/{frame}/{pair}-{frame}-{month}.zip"
    raw=budget.read(url); checksum=budget.read(url+".CHECKSUM").decode().split()[0]
    if hashlib.sha256(raw).hexdigest()!=checksum: raise Unavailable("archive checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(z.infolist())!=1 or z.infolist()[0].file_size>64*1024*1024: raise Unavailable("archive size")
        df=pd.read_csv(z.open(z.infolist()[0]),header=None)
    if not str(df.iloc[0,0]).isdigit():df=df.iloc[1:]
    return parse_binance(df.values.tolist(),FRAMES[frame],now)
