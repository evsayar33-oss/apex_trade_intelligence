"""Descriptive stress/price-pressure monitoring; never a trade signal or acceptance.
Ranks compare current features only to preceding observations of the same series.
"""
import os
import math
import pandas as pd
from .config import ASSETS
from .data import Budget, fetch, Unavailable, now_utc
from .state import read, atomic, append_receipt
from .outlook import VERSION as OUTLOOK_VERSION

DAILY_BUDGET_VERSION = "isolated-daily-budget-v1"

def percentile(series, minimum=100, maximum=252):
    s=pd.Series(series,dtype=float)
    if s.empty or not math.isfinite(s.iloc[-1]):return None
    prior=s.iloc[:-1].replace([float("inf"),-float("inf")],float("nan")).dropna().tail(maximum)
    if len(prior)<minimum:return None
    x=s.iloc[-1]
    return {"rank":round(100*(float((prior<x).sum())+.5*float((prior==x).sum()))/len(prior),1),
            "n":len(prior)}

def features(close, frame):
    c=pd.Series(close,dtype=float)
    r=c.pct_change(fill_method=None)
    # Hourly returns only use exact contiguous bar clocks. Daily references retain
    # their provider-labelled trading-session closes, not fabricated weekend bars.
    if frame=="1h":
        r=r.where(c.index.to_series().diff().dt.total_seconds().eq(3600))
    vol=r.rolling(20,min_periods=20).std()
    # Compounded five-bar return only when all five constituent returns exist.
    pressure=(1+r).rolling(5,min_periods=5).apply(lambda x:x.prod(),raw=True)-1
    v=percentile(vol);p=percentile(pressure)
    vr=vol/vol.rolling(100).median()
    if not len(vr) or not math.isfinite(vr.iloc[-1]):regime="unknown"
    elif vr.iloc[-1]>1.75:regime="stress"
    elif vr.iloc[-1]<.65:regime="calm"
    else:
        move=(1+r).rolling(20,min_periods=20).apply(lambda x:x.prod(),raw=True)-1
        regime="trend" if abs(move.iloc[-1])>vol.iloc[-1]*math.sqrt(20) else "range"
    return {"stress":v,"pressure":p,"regime":regime,
            "volatility_ratio":float(vr.iloc[-1]) if len(vr) and math.isfinite(vr.iloc[-1]) else None,
            "return_5":float(pressure.iloc[-1]) if len(pressure) and math.isfinite(pressure.iloc[-1]) else None}

def observed(obs):
    meta=obs.metadata()
    if obs.age<0 or obs.age>(2*3600 if obs.frame=="1h" else 48*3600):
        return {"status":"STALE","data":meta,"regime":"unknown","stress":None,"pressure":None}
    from .outlook import forecasts
    return {"status":"OBSERVED","data":meta,**features(obs.bars.close,obs.frame),
            "outlook":forecasts(obs.bars.close,obs.frame)}

def macro_ranks(values):
    z=pd.Series(values,dtype=float)
    return {"level_rank":percentile(z),"change_rank":percentile(z.diff(5)),
            "volatility_rank":percentile(z.pct_change(fill_method=None).rolling(20,min_periods=20).std())}

def stamp(value):
    try:
        x=pd.Timestamp(value)
        return x if not pd.isna(x) and x.tzinfo is not None else None
    except (ValueError,TypeError):return None

def cycle(root,observations,now=None,fetcher=fetch,budget=None):
    """One bounded daily pass per UTC day (retry failed sources once after six hours).
    Hourly ranks evaluated each actual market cycle; no historical rows backfilled.
    """
    now=now if now is not None else now_utc()
    book=read(root/"regime_monitor.json",{})
    trigger=os.getenv("GITHUB_EVENT_NAME","local");run_id=os.getenv("GITHUB_RUN_ID","")
    day=now.date().isoformat()
    daily=book.get("daily",{});attempts=book.get("daily_attempts",{})
    # Each asset gets an isolated, bounded daily-source budget. A sparse provider
    # retry for one symbol must not consume the requests needed by later assets.
    shared_budget=budget
    hourly={a:{"status":"UNAVAILABLE"} for a in ASSETS}
    for obs in observations:
        if obs.frame=="1h" and obs.asset in hourly:hourly[obs.asset]=observed(obs)
    for a in ASSETS:
        prev=attempts.get(a,{})
        last=stamp(prev.get("at"))
        count=prev.get("count",0) if prev.get("day")==day else 0
        prior_daily=daily.get(a,{})
        prior_outlook=(prior_daily.get("outlook") or {}).get("1d") or {}
        has_current_outlook_schema=(
            prior_outlook.get("version")==OUTLOOK_VERSION and
            isinstance(prior_outlook.get("status"),str)
        )
        # One-time repair: older successful daily records predate the outlook field.
        # Bypass the six-hour source throttle once, then mark the schema repair attempt.
        legacy_observed_without_outlook=(
            prev.get("status")=="OBSERVED" and
            prior_daily.get("status")=="OBSERVED" and
            not has_current_outlook_schema
        )
        budget_failure=(
            prev.get("status")=="UNAVAILABLE" and
            "request budget" in str(prev.get("reason","")).lower()
        )
        # One-time migration retry for failures recorded before daily budgets
        # were isolated per asset. It bypasses the old shared-budget cooldown.
        budget_policy_migration=(
            prev.get("day")==day and budget_failure and count<3 and
            prev.get("daily_budget_version")!=DAILY_BUDGET_VERSION
        )
        budget_deferred_daily_fetch=(
            budget_failure and count<3 and last is not None and
            now-last>=pd.Timedelta(hours=6)
        )
        repair_missing_outlook=(
            prev.get("day")==day and
            (
                (legacy_observed_without_outlook and prev.get("outlook_repair_version")!=OUTLOOK_VERSION)
                or budget_deferred_daily_fetch
                or budget_policy_migration
            )
        )
        should_wait=(
            prev.get("status")=="OBSERVED" and has_current_outlook_schema or
            count>=2 or last is None or now-last<pd.Timedelta(hours=6)
        )
        if count and should_wait and not repair_missing_outlook:continue
        row={"day":day,"at":now.isoformat(),"count":count+1,
             "daily_budget_version":DAILY_BUDGET_VERSION}
        request_budget=shared_budget if shared_budget is not None else Budget(max_requests=10,seconds=25)
        try:
            obs=fetcher(a,"1d",request_budget,now)
            if obs.asset!=a or obs.frame!="1d":raise ValueError("identity mismatch")
            result=observed(obs)
            # Old provider rows remain identifiable, never reported as a successful refresh.
            if obs.age<0 or obs.age>48*3600:raise Unavailable("daily close stale")
            result.update(trigger=trigger,run_id=run_id)
            daily[a]=result;row["status"]="OBSERVED"
            row["outlook_repair_version"]=OUTLOOK_VERSION
            if trigger=="schedule" and run_id:append_receipt(root,"regime_daily",{"asset":a,**result})
        except (Unavailable,ValueError,KeyError,TypeError,IndexError) as e:
            row.update(status="UNAVAILABLE",reason=str(e)[:250])
        if shared_budget is None:
            row["requests_left"]=request_budget.left
        attempts[a]=row
    at=now.isoformat()
    # Compact real-hour samples only, no claim of uninterrupted cron or daily candle backfill.
    history=book.get("history",[])
    hour=now.floor("h").isoformat()
    sample={"hour":hour,"observed_at":at,"trigger":trigger,"run_id":run_id,
            "assets":{a:{"status":v["status"],"regime":v.get("regime"),"last_closed":v.get("data",{}).get("last_closed"),
                         "instrument":v.get("data",{}).get("instrument"),"provider":v.get("data",{}).get("provider"),
                         "stress":v.get("stress"),"pressure":v.get("pressure"),"outlook":v.get("outlook")} for a,v in hourly.items()}}
    if trigger=="schedule" and run_id and not any(x["hour"]==hour for x in history):
        append_receipt(root,"regime_hour",sample)
        history=(history+[sample])[-48:]
    result={"version":"regime-v1","observed_at":at,"trigger":trigger,"run_id":run_id,
            "hourly":hourly,"daily":daily,"daily_attempts":attempts,"history":history,
            "basis":"DESCRIPTIVE_PERCENTILES_NOT_SENTIMENT_OR_TRADING_PERMISSION"}
    atomic(root/"regime_monitor.json",result)
    return result
