"""Initial economic prints joined to later BTC/ETH daily returns, diagnostic only."""
import os,math
from urllib.parse import urlencode
import numpy as np
import pandas as pd
from .data import fetch,Unavailable
from .state import append_receipt,atomic,read

SERIES=("CPIAUCSL","PAYEMS","PCEPI")
def prints(budget,now,series,key):
    url="https://api.stlouisfed.org/fred/series/observations"
    params=dict(series_id=series,api_key=key,file_type="json",output_type=4,
                realtime_start="2016-01-01",realtime_end=str((now-pd.Timedelta(days=1)).date()),
                observation_start="2016-01-01",sort_order="asc",limit=1000)
    x=budget.json(url+"?"+urlencode(params))
    if int(x.get("output_type",0))!=4:raise ValueError("initial release type absent")
    if int(x.get("count",len(x["observations"])))>len(x["observations"]):raise ValueError("truncated initial release data")
    records={}
    for r in x["observations"]:
        if r["value"]==".":continue
        period=pd.Timestamp(r["date"])
        release=pd.Timestamp(r["realtime_start"])
        value=float(r["value"])
        if not math.isfinite(value) or value<=0 or not 1<= (release-period).days<=100 or release.date()>=now.date():continue
        if period in records:raise ValueError("duplicate period")
        records[period]=(release,value)
    result=[]
    for a,b in zip(sorted(records),sorted(records)[1:]):
        if (b.year-a.year)*12+b.month-a.month!=1:continue
        r1,v1=records[a];r2,v2=records[b]
        if r2<=r1:continue
        # Treat release date as known only once the entire US local calendar day ended.
        eligible=(r2+pd.Timedelta(days=1)).tz_localize("America/New_York").tz_convert("UTC").ceil("1d")
        result.append((eligible,(v2/v1-1) if series!="PAYEMS" else v2-v1))
    return result

def measure(events,obs):
    x=obs.bars.close
    reports=[]
    for horizon in (1,3,7):
        samples=[]
        for t,value in events:
            end=t+pd.Timedelta(days=horizon)
            if t not in x.index or end not in x.index:continue
            if len(x.loc[t:end])!=horizon+1:continue
            samples.append((t,value,float(x[end]/x[t]-1)))
        if len(samples)<36:continue
        split=len(samples)*2//3;train=samples[:split];test=samples[split:]
        # Freeze threshold and direction using only older cohort.
        threshold=float(np.median([v for _,v,_ in train]))
        estimates={}
        for name,rows in (("train",train),("diagnostic",test)):
            up=[r for _,v,r in rows if v>=threshold];down=[r for _,v,r in rows if v<threshold]
            estimates[name]={"n":len(rows),"above_n":len(up),"below_n":len(down),
                             "above_mean":float(np.mean(up)) if up else None,"below_mean":float(np.mean(down)) if down else None,
                             "unconditional_mean":float(np.mean([r for _,_,r in rows]))}
        reports.append({"horizon_days":horizon,"threshold_train":threshold,"split":test[0][0].isoformat(),"groups":estimates})
    return reports

def cycle(root,budget,now):
    day=str(now.date());old=read(root/"macro_history.json",{})
    if old.get("day")==day:return old
    key=os.getenv("FRED_API_KEY");out={"day":day,"basis":"ALFRED_INITIAL_PRINT_CHANGE_NOT_CONSENSUS_OR_CAUSAL_EFFECT","analysis":{}}
    if not key:out["status"]="KEY_MISSING"
    else:
        events={}
        for series in SERIES:
            try:events[series]=prints(budget,now,series,key)
            except Exception:out["analysis"][series]={"status":"UNAVAILABLE_OR_INVALID"}
        for asset in ("BTC","ETH"):
            try:
                obs=fetch(asset,"1d",budget,now,research=True)
                if obs.provider!="binance" or obs.kind!="crypto_spot":raise Unavailable("native daily unavailable")
                for series,ev in events.items():
                    result=measure(ev,obs)
                    out["analysis"][f"{asset}|{series}"]={"events":len(ev),"status":"DIAGNOSTIC" if result else "INSUFFICIENT_EVENTS","results":result}
            except (Unavailable,ValueError,TypeError,KeyError,IndexError):out["analysis"][asset]={"status":"DATA_UNAVAILABLE"}
        out["status"]="MEASURED" if any(v.get("status")=="DIAGNOSTIC" for v in out["analysis"].values()) else "NO_MEASURED_COHORT"
    append_receipt(root,"macro_history",out);atomic(root/"macro_history.json",out)
    return out
