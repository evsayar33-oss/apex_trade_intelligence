"""Research batches and independent challenger lock. Never promotes on a reused historical test."""
import numpy as np
import pandas as pd
from .strategies import Features,catalogue,digest
from .sim import simulate,summarize,plan
from .vendor import metrics
from .config import MIN_BARS,MIN_TRADES,GATE,minimum_bars
from .data import coverage

def block_lower(r,seed=4):
    a=r.to_numpy()
    if len(a)<60:return None
    rng=np.random.default_rng(seed);n=len(a);block=max(5,int(np.sqrt(n)));values=[]
    for _ in range(120):
        starts=rng.integers(0,n,size=(n+block-1)//block)
        sample=a[(starts[:,None]+np.arange(block))%n].ravel()[:n]
        values.append(float(sample.mean()))
    return float(np.quantile(values,.05))

def timing_diagnostics(trades,frame):
    from collections import defaultdict,Counter
    from .config import FRAMES
    group=defaultdict(list);holds=[]
    for t in trades:
        entered=pd.Timestamp(t.entry_at);exited=pd.Timestamp(t.exit_at)
        # Bar timestamp is the close; bin entry to the opening clock, not close.
        clock=entered-pd.Timedelta(seconds=FRAMES[frame])
        label=str(clock.day_name()) if frame in ("1d","1w") else f"{clock.hour//4*4:02d}:00 UTC"
        group[label].append(t.r)
        holds.append(max(1,round((exited-entered).total_seconds()/FRAMES[frame])+1))
    by_time=[{"entry_bucket":k,"trades":len(v),"mean_r":float(np.mean(v)),
              "positive_r_fraction":float(np.mean(np.array(v)>0)),"status":"LOW_SAMPLE" if len(v)<10 else "DESCRIPTIVE"}
             for k,v in sorted(group.items())]
    return {"by_entry_time":by_time,"holding_bars_median":float(np.median(holds)) if holds else None,
            "holding_bars_p90":float(np.quantile(holds,.9)) if holds else None,
            "exit_reasons":dict(Counter(t.reason for t in trades)),"basis":"REUSED_HISTORICAL_DIAGNOSTIC_NOT_RECOMMENDATION"}

def run_batch(obs,cursor,seen,trial_total,limit=48,parents=()):
    b=obs.bars;n=len(b)
    key=f"{obs.asset}|{obs.instrument}|{obs.provider}|{obs.frame}"
    if n<minimum_bars(obs.frame) or coverage(obs)<.65:return {"status":"INSUFFICIENT_HISTORY","bars":n,"cursor":cursor,"results":[]}
    f=Features(b,obs.frame)
    first=int(n*.55);second=int(n*.8)
    # Reserve interval between segments (max 48 bars). No overlapping trade paths.
    short_weekly=obs.frame=='1w' and n<MIN_BARS
    cuts=(max(80 if short_weekly else 200,int(first*.35)),first-48,first,second-48,second,n)
    if cuts[1]<=cuts[0] or cuts[3]<=cuts[2]:
        return {"status":"INSUFFICIENT_SLICES","bars":n,"cursor":cursor,"results":[]}
    from .config import ASSETS
    cost=ASSETS[obs.asset].cost_bps
    results=[];panel={};ranking=[];specs=[];errors=[]
    for p in catalogue(key,cursor,limit,obs.frame,parents):
        cursor+=1
        if p["id"] in seen:continue
        seen.add(p["id"])
        specs.append(p)
        try:
            s=f.signal(p)
            if int(s.notna().sum())<minimum_bars(obs.frame)//2:
                results.append({"id":p["id"],"spec":p,"status":"INSUFFICIENT_FEATURE"});continue
            r,t=simulate(b,s,f.atr,p,cost*2,cuts[0],cuts[1])
            rv,tv=simulate(b,s,f.atr,p,cost*2,cuts[2],cuts[3])
            a,validation=summarize(r,t),summarize(rv,tv)
            # Every tested rule, even negative, enters aligned trial accounting.
            panel[p["id"]]=r
            split=[q for q in np.array_split(r.to_numpy(),3)]
            positive=sum(float(q.sum())>0 for q in split)
            report={"id":p["id"],"spec":p,"status":"MEASURED","train":a,"validation":validation,
                    "positive_train_blocks":positive,"cost_bps":cost*2}
            results.append(report)
            if a["trades"]>=MIN_TRADES and validation["trades"]>=8 and positive>=2 and a["net_return"]>0 and validation["net_return"]>0:
                score=min(a["sharpe_per_bar"] or -1,validation["sharpe_per_bar"] or -1)
                ranking.append((score,p,report))
        except (ValueError,TypeError,KeyError,FloatingPointError,IndexError) as e:
            errors.append({"id":p["id"],"error":type(e).__name__})
            results.append({"id":p["id"],"spec":p,"status":"ERROR","error":type(e).__name__})
    # CSCV valid only on fully aligned current-batch candidates; never fill missing rows.
    matrix=pd.DataFrame(panel)
    pbo=None
    if len(matrix.columns)>1 and not matrix.isna().any().any():
        pbo=metrics.pbo(matrix,S=6)
    champion=None
    if ranking:
        _,p,rep=max(ranking,key=lambda x:(x[0],x[1]["id"]))
        s=f.signal(p)
        held,ht=simulate(b,s,f.atr,p,cost*2,cuts[4],cuts[5])
        base,bt=simulate(b,s,f.atr,p,cost,cuts[4],cuts[5])
        old_r=panel[p["id"]]
        dsr=metrics.dsr(old_r,max(1,trial_total+len(specs)))
        summary=summarize(held,ht)
        lower=block_lower(held)
        # Compare notional buy-and-hold & cash; not a claim of market-adjusted alpha.
        benchmark=float(b.close.iloc[-1]/b.close.iloc[cuts[4]]-1)
        # Neighboring stop/target robustness evaluated only on development.
        neighbour=[]
        for scale in (.8,1.2):
            q={**p,"stop":p["stop"]*scale,"swing_buffer":.25*scale}
            nr,nt=simulate(b,s,f.atr,q,cost*2,cuts[0],cuts[1]);neighbour.append(summarize(nr,nt)["net_return"])
        eligible=bool(not short_weekly and summary["trades"]>=8 and summary["net_return"]>0 and
                      dsr>=GATE["dsr"] and pbo is not None and pbo<=GATE["pbo"] and lower is not None and
                      lower>0 and all(x>0 for x in neighbour))
        champion={"id":p["id"],"spec":p,"development":rep,"diagnostic_oos":summary,
                  "normal_cost_oos":summarize(base,bt),"timing_diagnostics":timing_diagnostics(ht,obs.frame),"buy_hold_reference":benchmark,
                  "dsr":float(dsr),"pbo_batch":pbo,"oos_block_mean_5pct":lower,"neighbor_development":neighbour,
                  "status":"FORWARD_CANDIDATE" if eligible else "WATCH",
                  "historical_oos_is_reusable_diagnostic":True,"short_weekly_diagnostic_only":short_weekly,"proven":False}
    return {"status":"MEASURED" if results else "NO_NEW_CANDIDATES","cursor":cursor,"results":results,
            "attempted":len(specs),"pbo_batch":pbo,"pbo_trials":len(panel),"champion":champion,
            "catalogue_digest":digest(specs),"history":{"start":str(b.index[0]),"end":str(b.index[-1]),"bars":n},
            "errors":errors,"short_weekly_diagnostic_only":short_weekly,"development_seeds":[x[1] for x in sorted(ranking,key=lambda x:(x[0],x[1]["id"]),reverse=True)[:5]]}

def candidate_plan(obs,spec):
    f=Features(obs.bars,obs.frame);s=f.signal(spec);i=len(obs.bars)-1
    if not np.isfinite(s.iloc[i]) or s.iloc[i]==0:return None
    p=plan(obs.bars,f.atr,i,int(s.iloc[i]),spec)
    if not p:return None
    return {**p,"direction":"LONG" if p["side"]==1 else "SHORT",
            "signal_at":str(obs.last),"status":"RESEARCH_ONLY","initial_stop_immutable":True,
            "exit_policy":spec["exit"],"max_hold_bars":spec["max_hold"]}
