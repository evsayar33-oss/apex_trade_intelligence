"""Frozen first-seen single-plan reference replay, independent of historical candidate scores."""
from .config import FRAMES,ASSETS
from .state import append_receipt
from .sim import simulate
from .strategies import Features
import pandas as pd
import numpy as np

def track(root,state,obs,key,lock,plan,independent=None):
    from .corroboration import compare
    ledger=state.setdefault("observed_plans",{})
    summary=state.setdefault("observed_summary",{})
    signals=state.setdefault("last_observed_signal",{})
    pending=ledger.get(key)
    seconds=FRAMES[obs.frame];delta=pd.Timedelta(seconds=seconds)
    if pending:
        expected=pd.Timestamp(pending["first_eligible_close"])
        b=obs.bars.loc[obs.bars.index>=expected].iloc[:pending["max_hold_bars"]]
        result=None
        if len(b):
            if b.index[0]>expected:
                result={"status":"UNPRICED_GAP"}
            else:
                jumps=np.flatnonzero(np.diff(b.index.asi8)!=seconds*10**9)
                usable=b.iloc[:jumps[0]+1] if len(jumps) else b
                # Preserve old frozen bracket semantics only for records created with no spec.
                spec=pending.get("spec") or (lock or {}).get("spec")
                if not spec or spec["id"]!=pending["id"]:
                    result={"status":"POLICY_IDENTITY_MISSING"}
                else:
                    q=pending["plan"];first=usable.iloc[0];s=q["side"];dec=q["entry"]
                    e=None
                    if spec["entry"]=="market":e=first.open
                    elif spec["entry"]=="limit" and (first.low<=dec if s==1 else first.high>=dec):e=min(first.open,dec) if s==1 else max(first.open,dec)
                    elif spec["entry"]=="breakout" and (first.high>=dec if s==1 else first.low<=dec):e=max(first.open,dec) if s==1 else min(first.open,dec)
                    if e is None or s*(e-q["stop"])<=0 or (q["target"] is not None and s*(q["target"]-e)<=0) or s*(e-q["stop"])>q["risk"]*1.25:
                        result={"status":"MISSED_ENTRY"}
                    else:
                        f=Features(obs.bars,obs.frame);start=obs.bars.index.get_loc(usable.index[0]);end=start+len(usable)
                        _,trades=simulate(obs.bars,f.signal(spec),f.atr,spec,ASSETS[obs.asset].cost_bps*2,start,end,frozen=q,force_end=False)
                        if trades:
                            trade=trades[0]
                            result={"status":"SETTLED_REFERENCE","entry_reference":trade.entry,"exit_reference":trade.exit,
                                    "exit_at":trade.exit_at,"reason":trade.reason,"r":trade.r,"net":trade.net}
                        elif len(jumps):result={"status":"UNPRICED_GAP"}
        if result is None:return {"status":"PENDING","first_eligible_close":pending["first_eligible_close"],"bars":len(b)}
        if result["status"]=="SETTLED_REFERENCE":
            result["settlement_corroboration"]=compare(obs,independent,expected,pd.Timestamp(result["exit_at"]))
        result={**pending,**result,"observed_at":obs.observed_at.isoformat()}
        receipt=append_receipt(root,"observed_forward",result)
        book=summary.setdefault(key,{"settled":0,"missing":0,"sum_r":0.})
        if result["status"]=="SETTLED_REFERENCE":
            book["settled"]+=1;book["sum_r"]+=result["r"]
            # Separate the subset verified on both observation and settlement.
            if result.get("entry_corroboration",{}).get("status")=="CORROBORATED" and result.get("settlement_corroboration",{}).get("status")=="CORROBORATED":
                book["corroborated_settled"]=book.get("corroborated_settled",0)+1
                book["corroborated_sum_r"]=book.get("corroborated_sum_r",0.)+result["r"]
                book["corroborated_compound"]=book.get("corroborated_compound",1.)*(1+result["net"])
        else:book["missing"]+=1
        del ledger[key]
        return {"receipt":receipt,"status":result["status"],**book}
    if not lock or not plan or obs.age<0 or obs.age>2*seconds:return {"status":"NO_OBSERVED_PLAN"}
    spec=lock["spec"]
    if pd.Timestamp(lock["locked_at"])>=obs.last:return {"status":"AWAIT_POST_LOCK_BAR"}
    if signals.get(key)==str(obs.last):return {"status":"ALREADY_OBSERVED"}
    # Next full bar after actual observation. Native crypto uses continuous UTC; reference sessions may gap.
    eligible=obs.observed_at.ceil(delta)+delta
    pending={"key":key,"id":spec["id"],"observed_at":obs.observed_at.isoformat(),"first_eligible_close":eligible.isoformat(),
             "max_hold_bars":spec["max_hold"],"plan":plan,"spec":spec,"basis":"FIRST_SEEN_FROZEN_REFERENCE_NOT_BROKER_FILL",
             "entry_corroboration":compare(obs,independent,obs.last,obs.last)}
    receipt=append_receipt(root,"observed_plan",pending);ledger[key]=pending;signals[key]=str(obs.last)
    return {"status":"OBSERVED_PLAN_LOCKED","receipt":receipt,"first_eligible_close":eligible.isoformat()}
