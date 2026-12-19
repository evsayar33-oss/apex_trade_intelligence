"""Same-clock return context and concentration, no unobserved quote interpolation."""
import pandas as pd
import numpy as np

def _aligned_hourly_returns(a,b):
    def one(obs):
        close=pd.Series(obs.bars.close,dtype=float).sort_index()
        close=close[~close.index.duplicated(keep="last")]
        ret=close.pct_change()
        contiguous=close.index.to_series().diff().dt.total_seconds().eq(3600)
        return ret.where(contiguous)
    return pd.concat([one(a).rename("x"),one(b).rename("y")],axis=1,join="inner").dropna()

def _lag_diagnostics(df,max_lag=3,min_pairs=30):
    rows=[]
    # Reindex to a complete hourly clock before shifting. A missing hour stays missing.
    clock=pd.date_range(df.index.min(),df.index.max(),freq="h",tz=df.index.tz)
    hourly=df.reindex(clock)
    for lag in range(-max_lag,max_lag+1):
        x=hourly.x.shift(lag);pair=pd.concat([x.rename("x"),hourly.y],axis=1).dropna()
        if len(pair)<min_pairs or pair.x.std()==0 or pair.y.std()==0:continue
        rows.append({"lag_hours":lag,"correlation":float(pair.x.corr(pair.y)),"observations":len(pair)})
    return rows

def cross_market(observations):
    """Aligned hourly return association; descriptive only, not causality."""
    if len(observations)<2:return {"status":"INSUFFICIENT_ASSETS","pairs":[]}
    pairs=[]
    for i,a in enumerate(observations):
        for b in observations[i+1:]:
            df=_aligned_hourly_returns(a,b).tail(120)
            if len(df)<30 or df.x.std()==0 or df.y.std()==0:continue
            co=float(df.x.corr(df.y))
            if not np.isfinite(co):continue
            rolling={}
            for window in (30,60,120):
                sample=df.tail(window)
                rolling[str(window)]={"correlation":float(sample.x.corr(sample.y)) if len(sample)>=30 and sample.x.std()>0 and sample.y.std()>0 else None,
                                      "observations":len(sample)}
            down=df[(df.x<0)&(df.y<0)]
            downside=float(down.x.corr(down.y)) if len(down)>=20 and down.x.std()>0 and down.y.std()>0 else None
            spearman=float(df.corr(method="spearman").iloc[0,1])
            lags=_lag_diagnostics(df)
            pairs.append({"a":a.asset,"b":b.asset,"correlation":co,"spearman":spearman,
                          "downside_correlation":downside,"rolling":rolling,"lag_diagnostics":lags,
                          "observations":len(df),"first_aligned":df.index[0].isoformat(),"last_aligned":df.index[-1].isoformat(),
                          "concentration_warning":abs(co)>=.75,
                          "basis":"ALIGNED_HOURLY_REFERENCE_RETURNS_NOT_CAUSALITY_OR_POSITION_EXPOSURE"})
    return {"status":"OBSERVED" if pairs else "INSUFFICIENT_ALIGNED_DATA","pairs":pairs}

def exposure(positions,equity,risk_pct,correlations):
    """User-provided positions only; sum loss-at-stop plus costs. No netting/gap guarantee."""
    if not np.isfinite(equity) or equity<=0 or not np.isfinite(risk_pct) or not 0<risk_pct<=100:
        raise ValueError("invalid equity or budget")
    by_asset={};directions={};gross=0.;notional=0.
    for p in positions:
        from .config import ASSETS
        a=p["asset"];side={"LONG":1,"SHORT":-1}.get(p["direction"])
        e,s,n,m,c=(float(p[k]) for k in ("entry","stop","units","multiplier","cost_bps"))
        if a not in ASSETS or side is None or not all(np.isfinite([e,s,n,m,c])) or min(e,s,n,m)<=0 or c<0 or side*(e-s)<=0:
            raise ValueError("invalid position or stop orientation")
        risk=n*m*(abs(e-s)+e*c/10000)
        gross+=risk;notional+=n*m*e;by_asset[a]=by_asset.get(a,0.)+risk
        directions.setdefault(a,set()).add(side)
    pairs=[]
    for p in correlations:
        a,b=p["a"],p["b"];co=p["correlation"]
        if a not in directions or b not in directions or p.get("observations",0)<30:continue
        if any(co*x*y>=.75 for x in directions[a] for y in directions[b]):
            pairs.append({"a":a,"b":b,"signed_concentration":True,"correlation":co})
    budget=equity*risk_pct/100
    return {"loss_at_stops_plus_cost":gross,"gross_notional":notional,"stop_risk_pct":gross/equity*100,
            "risk_budget":budget,"remaining_budget":budget-gross,"status":"OVER_BUDGET" if gross>budget else "WITHIN_USER_BUDGET",
            "risk_by_asset":by_asset,"concentration":pairs,"basis":"USER_INPUT_STOP_ESTIMATE_GAPS_CAN_EXCEED"}
