"""Fixed, interpretable price-only research baseline, not a trading signal.

At each historical origin, the scale and trend use only data available there.
Outcomes are non-overlapping for the requested horizon. No parameter search.
Current-vintage reference data and historical validation are not live forward evidence.
"""
import math
import numpy as np
import pandas as pd

VERSION = "outlook-v1"
MIN_SAMPLE = 100

def wilson_lower(wins, n):
    if not n:
        return 0.
    p = wins/n
    z = 1.96
    return (p+z*z/(2*n)-z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n)

def estimate(close, horizon=1, hourly=False):
    """Median absolute close-to-close move and empirical 80th percentile.
    Scale by as-of EWMA RMS; direction separately requires chronological holdout.
    """
    c = pd.Series(close, dtype=float).tail(4000)
    if len(c)<MIN_SAMPLE+30 or not c.index.is_unique or not c.index.is_monotonic_increasing:
        return {"status":"INSUFFICIENT_HISTORY", "version":VERSION}
    c = c.where(np.isfinite(c)&(c>0))
    r = np.log(c).diff()
    if hourly:
        r = r.where(c.index.to_series().diff().dt.total_seconds().eq(3600))
    # Restart variance after gaps; 20 actual returns required in the latest segment.
    group = r.isna().cumsum()
    scale = r.pow(2).groupby(group).transform(lambda x:x.ewm(span=20, min_periods=20, adjust=False).mean()).pow(.5)
    trend = r.rolling(5,min_periods=5).sum()/(scale*math.sqrt(5))
    # Exact next h returns, not a synthetic h-hour candle; no weekend interpolation.
    future = r.rolling(horizon,min_periods=horizon).sum().shift(-horizon)
    if not np.isfinite(scale.iloc[-1]) or scale.iloc[-1]<=0 or not np.isfinite(c.iloc[-1]):
        return {"status":"INSUFFICIENT_CONTIGUOUS_HISTORY", "version":VERSION}
    hist=pd.DataFrame({"move":future,"scale":scale,"trend":trend}).iloc[:-horizon]
    hist=hist.replace([np.inf,-np.inf],np.nan).dropna()
    hist=hist[hist.scale>0]
    # Sample actual row positions, not filtered row count.
    if horizon>1:
        hist=hist.loc[c.index[(np.arange(len(c)) % horizon)==0].intersection(hist.index)]
    hist=hist.tail(1000)
    if len(hist)<MIN_SAMPLE:
        return {"status":"INSUFFICIENT_OUTCOMES","version":VERSION,"n":len(hist)}
    # Separate historical validation of magnitude vs a fixed unconditional median.
    split=len(hist)*2//3
    fit,hold=hist.iloc[:split],hist.iloc[split:]
    fit_ratio=fit.move.abs()/fit.scale
    actual=hold.move.abs()
    predicted=hold.scale*float(fit_ratio.median())
    mae=float((actual-predicted).abs().mean())
    baseline_mae=float((actual-float(fit.move.abs().median())).abs().mean())
    coverage=float((actual<=hold.scale*float(fit_ratio.quantile(.8))).mean())
    ratios=hist.move.abs()/hist.scale
    med=float(ratios.median()*scale.iloc[-1]); upper=float(ratios.quantile(.8)*scale.iloc[-1])
    normal=float(hist.move.abs().median())
    if not all(math.isfinite(x) and 0<=x<1 for x in (med,upper,normal)) or normal<=0:
        return {"status":"INVALID_SCALE","version":VERSION}
    relative=med/normal
    level="very_low" if relative<.5 else "low" if relative<.8 else "normal" if relative<1.25 else "high" if relative<2 else "very_high"
    # Direction is an independently tested momentum-state association, not the volatility sign.
    t=float(trend.iloc[-1]); direction="unknown"; n_train=n_test=hits=0
    if math.isfinite(t):
        if abs(t)<.5:
            direction="neutral"  # current trend is weak, not a prediction of zero return
        else:
            split=len(hist)*2//3
            def same(df):
                return df[df.trend>=.5] if t>0 else df[df.trend<=-.5]
            train,test=same(hist.iloc[:split]),same(hist.iloc[split:])
            n_train,n_test=len(train),len(test)
            if n_train>=60 and n_test>=30:
                vote=1 if (train.move>0).sum()>(train.move<0).sum() else -1
                wins=int((train.move*vote>0).sum());hits=int((test.move*vote>0).sum())
                if wilson_lower(wins,n_train)>.5 and wilson_lower(hits,n_test)>.5:
                    direction="up" if vote>0 else "down"
    direction_test_hit_rate = hits/n_test if direction in ("up","down") and n_test else None
    direction_test_wilson_lower = wilson_lower(hits,n_test) if direction in ("up","down") and n_test else None
    price=float(c.iloc[-1])
    return {"version":VERSION,"status":"RESEARCH_ESTIMATE","horizon":horizon,"n":len(hist),
            "direction":direction,"direction_test_hit_rate":direction_test_hit_rate,
            "direction_test_wilson_lower":direction_test_wilson_lower,
            "trend":round(t,4) if math.isfinite(t) else None,
            "move_level":level,"relative":round(relative,3),"median_pct":round(100*math.expm1(med),4),
            "upper_pct":round(100*math.expm1(upper),4),
            "lower_price":round(price*math.exp(-upper),6),"upper_price":round(price*math.exp(upper),6),
            "anchor_price":price,"anchor":str(c.index[-1]),"train_n":n_train,"test_n":n_test,"test_hits":hits,
            "magnitude_test_n":len(hold),"magnitude_mae":mae,"baseline_mae":baseline_mae,
            "historical_80_coverage":coverage,
            "basis":"PRICE_ONLY_FIXED_BASELINE_HISTORICAL_NOT_FORWARD"}

def forecasts(close,frame):
    return {"1h":estimate(close,1,True),"4h":estimate(close,4,True)} if frame=="1h" else {"1d":estimate(close)}

def event_context(intel,asset,now,hours):
    """Only listed upcoming events; incomplete coverage is never 'no risk'."""
    cal=intel.get("calendar") or {}; result=[];seen=set()
    for e in cal.get("events",[]):
        try:
            release=pd.Timestamp(e.get("release_at"))
            if release.tzinfo is None or not now<release<=now+pd.Timedelta(hours=hours):continue
            from .terminal_tables import classify_event,USD_CHANNELS
            usd,direct=classify_event(e,"Takvim")
            if asset=="USD":
                if not usd:continue
            elif asset not in direct and not (usd and asset in USD_CHANNELS):continue
            key=(e.get("event"),release.isoformat())
            if key in seen:continue
            seen.add(key)
            result.append({"event":key[0],"release_at":key[1],"basis":e.get("basis"),"source":e.get("source")})
        except (ValueError,TypeError):continue
    return sorted(result,key=lambda x:x["release_at"])

def consensus_context(intel,now):
    rows=[]
    for e in (intel.get("consensus") or {}).get("upcoming",[]):
        try:
            observed=pd.Timestamp(e.get("observed_at")); release=pd.Timestamp(e.get("release_at"))
            v=float(e["expected"]);prior=float(e["previous"])
            if observed.tzinfo is None or release.tzinfo is None or not observed<=now<release or not math.isfinite(v) or not math.isfinite(prior):continue
            rows.append({"period":e.get("period"),"expected":v,"previous":prior,"release_at":release.isoformat(),"source":e.get("source")})
        except (ValueError,TypeError,KeyError):continue
    return rows
