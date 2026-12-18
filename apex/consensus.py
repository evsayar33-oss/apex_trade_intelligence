"""Prospective CPI expectation lock, matched against the official embargo and previous print.
Adapted from temel_islem/macro_expectations.py and official_releases.py.
"""
from decimal import Decimal
from html import unescape
import re
import pandas as pd
from .data import now_utc,Unavailable
from .state import append_receipt
from .strategies import digest

BLS="https://www.bls.gov/news.release/cpi.nr0.htm"
NASDAQ="https://api.nasdaq.com/api/calendar/economicevents?date="

def cpi_release(raw):
    body=" ".join(unescape(re.sub(r"<[^>]*>"," ",raw.decode("utf-8-sig"))).split())
    embargo=re.search(r"embargoed until (\d{1,2}:\d\d [ap]\.m\.) \(ET\) \w+, (\w+ \d+, \d{4})",body,re.I)
    period=re.search(r"CONSUMER PRICE INDEX\s*[-–—]\s*([A-Z]+ \d{4})\b",body,re.I)
    monthly=re.search(r"Consumer Price Index for All Urban Consumers \(CPI-U\) (increased|decreased) ([\d.]+) percent on a seasonally adjusted basis in (\w+)",body,re.I)
    if not (embargo and period and monthly):raise ValueError("unrecognized official CPI")
    month=pd.Timestamp(period[1].title())
    if monthly[3].casefold()!=month.strftime("%B").casefold():raise ValueError("CPI period mismatch")
    release=pd.Timestamp(embargo[2]+" "+embargo[1].replace(".","")).tz_localize("America/New_York").tz_convert("UTC")
    if release.tz_localize(None).to_period("M")<=month.to_period("M"):raise ValueError("invalid release period")
    return {"period":str(month.to_period("M")),"release_at":release.isoformat(),"actual":float(monthly[2])*(-1 if monthly[1].lower()=="decreased" else 1),"source":BLS}

def value(text):
    x=unescape(text or "").strip().replace(",","")
    return Decimal(x[:-1]) if re.fullmatch(r"[+-]?\d+(?:\.\d+)?%",x) else None

def match(rows,prior,release):
    items=[]
    for r in rows:
        if r.get("country")!="United States" or r.get("eventName","").strip()!="CPI":continue
        if r.get("gmt")!=release.tz_convert("America/New_York").strftime("%H:%M"):continue
        if value(r.get("previous"))!=Decimal(str(prior)):continue
        items.append(r)
    if len(items)!=1:return None
    r=items[0];v=value(r.get("consensus"))
    return None if v is None or unescape(r.get("actual") or "").strip() else float(v)

def cycle(root,state,budget,now,calendar):
    result={"status":"UNVERIFIED","basis":"CPI_MONTHLY_ONLY_OFFICIAL_PERIOD_AND_PRIOR_MATCH","upcoming":[]}
    locks=state.setdefault("consensus_locks",{});settled=state.setdefault("consensus_settled",{})
    try:
        actual=cpi_release(budget.read(BLS))
        if pd.Timestamp(actual["release_at"])>now_utc():raise ValueError("future CPI")
    except (Unavailable,ValueError,TypeError,KeyError,UnicodeError) as e:
        result["reason"]="OFFICIAL_CPI_UNAVAILABLE";return result
    for identity,lock in list(locks.items()):
        if identity in settled:continue
        if (lock["period"],lock["release_at"])!=(actual["period"],actual["release_at"]):continue
        if pd.Timestamp(lock["observed_at"])>=pd.Timestamp(actual["release_at"]):continue
        res={**lock,"actual":actual["actual"],"actual_source":BLS,"difference":round(actual["actual"]-lock["expected"],6),"resolved_at":now_utc().isoformat()}
        settled[identity]=append_receipt(root,"consensus_surprise",res);result["last_surprise"]=res
    for event in calendar.get("events",[]):
        if event["event"]!="CPI" or event.get("basis")!="OFFICIAL_BLS_SCHEDULE":continue
        release=pd.Timestamp(event["release_at"]);period=str(pd.Timestamp(event["period"]).to_period("M"))
        if not now<release<=now+pd.Timedelta(days=7):continue
        if pd.Period(period)-pd.Period(actual["period"])!=pd.offsets.MonthEnd(1):continue
        url=NASDAQ+str(release.tz_convert("America/New_York").date())
        try:
            rows=budget.json(url)["data"]["rows"]
            expectation=match(rows,actual["actual"],release);seen=now_utc()
            if expectation is None or seen>=release:raise ValueError("identity or time")
            identity=digest([period,event["release_at"]])
            lock={"period":period,"release_at":event["release_at"],"expected":expectation,"previous":actual["actual"],"source":url,"schedule_source":event["source"],"observed_at":seen.isoformat(),"basis":"CPI_MONTHLY_PROVIDER_CONSENSUS_MATCHED_TO_PRIOR"}
            if identity not in locks or locks[identity]["expected"]!=expectation:
                append_receipt(root,"consensus_lock",lock);locks[identity]=lock
            result["upcoming"].append(locks[identity]);result["status"]="PARTIAL_OBSERVED"
        except (Unavailable,ValueError,TypeError,KeyError):result["upcoming"].append({"period":period,"status":"NO_VERIFIED_PROVIDER_VALUE","release_at":event["release_at"]})
    # Limit current projection, immutable receipts remain archived.
    result["locked_count"]=len(locks);result["settled_count"]=len(settled)
    return result
