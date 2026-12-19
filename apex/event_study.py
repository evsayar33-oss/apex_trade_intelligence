"""Fixed prospective planned-release windows; descriptive only, never a trade gate.
Scheduled production observations only. No historical event backfill.
"""
import math
import os
import pandas as pd
from .config import ASSETS
from .state import read, atomic, append_receipt
from .strategies import digest

VERSION = "planned-release-v1"
HORIZONS = (1, 4)  # first/fourth hourly close strictly after scheduled release
MIN_EVENTS = 30
MAX_EVENTS = 60
HOUR = pd.Timedelta(hours=1)
GRACE = 3 * HOUR
LOCK_WINDOW = pd.Timedelta(minutes=45)
MAX_BASE_AGE = pd.Timedelta(minutes=90)
OFFICIAL = {"OFFICIAL_BLS_SCHEDULE", "OFFICIAL_BEA_SCHEDULE_YEAR_SCOPED",
            "OFFICIAL_EIA_STANDARD_WITH_PUBLISHED_EXCEPTIONS",
            "OFFICIAL_CENSUS_ADVANCE_RETAIL_SCHEDULE"}

def stamp(value):
    try:
        dt = pd.Timestamp(value)
        if pd.isna(dt) or dt.tzinfo is None: return None
        return dt.tz_convert("UTC")
    except (ValueError, TypeError, OverflowError): return None

def event_identity(event):
    at = stamp(event.get("release_at"))
    code = event.get("event")
    if at is None: return None
    if code == "BEA_RELEASE":
        title = str(event.get("title", "")).lower()
        code = "PCE" if "personal income and outlays" in title else "GDP" if ("gdp" in title or "gross domestic product" in title) else None
    if code not in {"CPI","NFP","PPI","JOLTS","US_RETAIL_SALES","PCE","GDP","EIA_WPSR","FOMC"}: return None
    assets = ["BRENT"] if code == "EIA_WPSR" else list(ASSETS)
    return {"id":digest([code,at.isoformat(),str(event.get("period",event.get("title",""))),str(event.get("source",""))]), "family":code, "release_at":at.isoformat(),
            "period":str(event.get("period",event.get("title",""))), "source":str(event.get("source","")),
            "basis":str(event.get("basis","")), "assets":assets}

def identity(obs):
    return [obs.asset,obs.instrument,obs.provider,obs.kind,obs.frame]

def valid_price(x):
    return math.isfinite(float(x)) and float(x)>0

def baseline(obs, event_at, observed_at):
    if obs is None or obs.frame!="1h": return None
    seen=stamp(obs.observed_at)
    if seen is None or not event_at-LOCK_WINDOW <= seen <= observed_at < event_at: return None
    close=stamp(obs.last)
    if close is None or not event_at-MAX_BASE_AGE <= close <= seen < event_at: return None
    price=float(obs.bars.close.iloc[-1])
    if not valid_price(price): return None
    first=close+((event_at-close)//HOUR+1)*HOUR
    return {"identity":identity(obs),"source":obs.source,"closed_at":close.isoformat(),
            "seen_at":seen.isoformat(),"price":price,
            "targets":{str(h):(first+(h-1)*HOUR).isoformat() for h in HORIZONS}}

def measured(obs, lock, target, observed_at):
    if obs is None or identity(obs)!=lock["identity"]: return None
    seen=stamp(obs.observed_at)
    if seen is None or not target<=seen<=observed_at<=target+GRACE: return None
    start=stamp(lock["closed_at"])
    # Exact expected bar grid. Do not bridge closed sessions, gaps or provider switches.
    idx=pd.date_range(start,target,freq="h")
    if not idx.isin(obs.bars.index).all(): return None
    prices=obs.bars.loc[idx,"close"]
    if not all(valid_price(p) for p in prices): return None
    # Revised baseline invalidates comparison; don't silently replace frozen value.
    if not math.isclose(float(prices.iloc[0]),lock["price"],rel_tol=1e-10): return None
    p=float(prices.iloc[-1])
    return {"status":"MEASURED","target_at":target.isoformat(),"seen_at":seen.isoformat(),
            "price":p,"return_pct":round((p/lock["price"]-1)*100,8),"source":obs.source}

def summary(book, at):
    cohorts=[]
    for group, rows in sorted(book["cohorts"].items()):
        # One observed release UTC day per family/exact source/horizon. No independence claim.
        samples=list({r[0]:r[1] for r in rows}.values())
        result={"group":group.split("|"),"n":len(samples),"status":"INSUFFICIENT_EVENTS"}
        if len(samples)>=MIN_EVENTS:
            s=pd.Series(samples)
            result.update(status="DESCRIPTIVE_ONLY",median_pct=round(float(s.median()),4),
                          p10_pct=round(float(s.quantile(.1)),4),p90_pct=round(float(s.quantile(.9)),4),
                          median_abs_pct=round(float(s.abs().median()),4))
        cohorts.append(result)
    return {"version":VERSION,"observed_at":at.isoformat(),"status":"COLLECTING" if not any(r["status"]=="DESCRIPTIVE_ONLY" for r in cohorts) else "DESCRIPTIVE_ONLY",
            "min_events":MIN_EVENTS,"rolling_max":MAX_EVENTS,"counts":book["counts"],
            "pending_events":len(book["pending"]),"cohorts":cohorts,
            "recent":book["recent"][-28:],"basis":"PLANNED_RELEASE_WINDOWS_NOT_CAUSAL_OR_FORWARD_STRATEGY_TEST"}

def cycle(root, calendar, observations, observed_at, trigger=None, run_id=None):
    trigger=trigger if trigger is not None else os.getenv("GITHUB_EVENT_NAME","")
    run_id=run_id if run_id is not None else os.getenv("GITHUB_RUN_ID","")
    at=stamp(observed_at)
    if at is None: raise ValueError("observation clock")
    if trigger!="schedule" or not run_id: return read(root/"event_study.json",{})
    book=read(root/"event_study_book.json",{"pending":{},"cohorts":{},"counts":{},"recent":[],"last_at":None})
    previous=stamp(book["last_at"])
    if previous is not None and at<=previous: return read(root/"event_study.json",{})
    events={e["id"]:e for row in calendar.get("events",[]) if (e:=event_identity(row))}
    obs_by={o.asset:o for o in observations}
    # Register only a still-future event using current schedule, not past archives.
    for eid,e in events.items():
        release=stamp(e["release_at"])
        if e["basis"] in OFFICIAL and e["source"] and at<release<=at+2*pd.Timedelta(days=1):
            book["pending"].setdefault(eid,{"event":e,"registered_at":at.isoformat(),"registered_run":run_id,"assets":{a:{"lock":None,"windows":{}} for a in e["assets"]},"overlaps":{}})
    for eid,row in list(book["pending"].items()):
        e=row["event"];release=stamp(e["release_at"])
        # Preserve other known events even if a later calendar fetch fails.
        for other in events.values():
            if other["id"]!=eid and release-2*HOUR<=stamp(other["release_at"])<=release+5*HOUR:
                row["overlaps"][other["id"]]=other
        for a,item in row["assets"].items():
            if at<release:
                if item["lock"] is None and eid in events and events[eid]["basis"] in OFFICIAL:
                    lock=baseline(obs_by.get(a),release,at)
                    if lock:
                        lock["run_id"]=run_id
                        lock["receipt"]=append_receipt(root,"event_study_lock",{"version":VERSION,"event":e,"asset":a,"lock":lock})
                        item["lock"]=lock
                continue
            lock=item["lock"]
            for h in HORIZONS:
                k=str(h)
                if k in item["windows"]: continue
                if not lock:
                    item["windows"][k]={"status":"NO_PRE_EVENT_OBSERVATION"};continue
                target=stamp(lock["targets"][k])
                if at<target: continue
                # A schedule still visible at observation is necessary, not proof actual release occurred.
                overlap=any(a in o["assets"] and stamp(lock["closed_at"])<=stamp(o["release_at"])<=target for o in row["overlaps"].values())
                if overlap: result={"status":"OVERLAPPING_SCHEDULED_EVENTS"}
                elif at>target+GRACE: result={"status":"MISSING_EXACT_WINDOW"}
                elif eid not in events or events[eid]["basis"] not in OFFICIAL: continue
                else:
                    result=measured(obs_by.get(a),lock,target,at)
                    if result is None: continue
                item["windows"][k]={**result,"run_id":run_id,"observed_at":at.isoformat()}
        if at<release or any(len(i["windows"])<len(HORIZONS) for i in row["assets"].values()): continue
        # A subsequently observed overlap also invalidates a previously measured window.
        for a,item in row["assets"].items():
            lock=item["lock"]
            if lock:
                for h,res in item["windows"].items():
                    if res["status"]=="MEASURED" and any(a in o["assets"] and stamp(lock["closed_at"])<=stamp(o["release_at"])<=stamp(lock["targets"][h]) for o in row["overlaps"].values()):
                        item["windows"][h]={**res,"status":"OVERLAPPING_SCHEDULED_EVENTS"}
        receipt=append_receipt(root,"event_study_settlement",{"version":VERSION,**row,"settled_at":at.isoformat(),"run_id":run_id})
        for a,item in row["assets"].items():
            for h,res in item["windows"].items():
                status=res["status"]
                book["counts"][status]=book["counts"].get(status,0)+1
                book["recent"].append({"event":e["family"],"release_at":e["release_at"],"asset":a,"window":h,"status":status,"receipt":receipt,
                                      **({"return_pct":res["return_pct"],"instrument":item["lock"]["identity"][1],"provider":item["lock"]["identity"][2],"kind":item["lock"]["identity"][3]} if status=="MEASURED" else {})})
                if status=="MEASURED":
                    group="|".join([e["family"],*item["lock"]["identity"],h])
                    rows=book["cohorts"].setdefault(group,[])
                    day=release.date().isoformat()
                    if not any(r[0]==day for r in rows): rows.append([day,res["return_pct"],receipt])
                    book["cohorts"][group]=rows[-MAX_EVENTS:]
        book["recent"]=book["recent"][-28:]
        del book["pending"][eid]
    book["last_at"]=at.isoformat()
    result=summary(book,at)
    atomic(root/"event_study_book.json",book,limit=2*1024*1024)
    atomic(root/"event_study.json",result)
    return result
