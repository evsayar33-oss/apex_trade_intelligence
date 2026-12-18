"""First-seen frozen plan tracking. Never backfills a signal that was not actually observed."""
from .config import FRAMES,ASSETS
from .state import append_receipt
import pandas as pd
import numpy as np

def track(root,state,obs,key,lock,plan):
    ledger=state.setdefault("observed_plans",{})
    summary=state.setdefault("observed_summary",{})
    pending=ledger.get(key)
    seconds=FRAMES[obs.frame];delta=pd.Timedelta(seconds=seconds)
    if pending:
        expected=pd.Timestamp(pending["first_eligible_close"])
        b=obs.bars.loc[obs.bars.index>=expected]
        # Never settle missing or mismatched bars as wins/losses.
        if len(b) and b.index[0]>expected:
            result={**pending,"status":"UNPRICED_GAP","observed_at":obs.observed_at.isoformat()}
        elif len(b)<pending["max_hold_bars"]:
            return {"status":"PENDING","first_eligible_close":pending["first_eligible_close"],"bars":len(b)}
        else:
            b=b.iloc[:pending["max_hold_bars"]]
            if len(b)>1 and (np.diff(b.index.asi8)!=seconds*10**9).any():
                result={**pending,"status":"UNPRICED_GAP","observed_at":obs.observed_at.isoformat()}
            else:
                q=pending["plan"];s=q["side"];e=float(b.open.iloc[0]);stop=q["stop"];target=q["target"]
                # Only next eligible market bracket is implemented; other plans remain separate.
                if s*(e-stop)<=0 or (target is not None and s*(target-e)<=0) or s*(e-stop)>q["risk"]*1.25:
                    result={**pending,"status":"MISSED_ENTRY","observed_at":obs.observed_at.isoformat()}
                else:
                    x=float(b.close.iloc[-1]);reason="time";end=b.index[-1]
                    for i,(t,r) in enumerate(b.iterrows()):
                        if i and s*(r.open-stop)<=0:x=float(r.open);reason="gap_stop"
                        elif i and target is not None and s*(r.open-target)>=0:x=float(r.open);reason="gap_target"
                        elif r.low<=stop if s==1 else r.high>=stop:x=float(stop);reason="stop"
                        elif target is not None and (r.high>=target if s==1 else r.low<=target):x=float(target);reason="target"
                        else:continue
                        end=t;break
                    net=s*(x-e)/e-ASSETS[obs.asset].cost_bps/20000*(1+x/e)
                    result={**pending,"status":"SETTLED_REFERENCE","entry_reference":e,"exit_reference":x,"exit_at":str(end),
                            "reason":reason,"r":net*e/(s*(e-stop)),"net":net,"observed_at":obs.observed_at.isoformat()}
        receipt=append_receipt(root,"observed_forward",result)
        book=summary.setdefault(key,{"settled":0,"missing":0,"sum_r":0.})
        if result["status"]=="SETTLED_REFERENCE":book["settled"]+=1;book["sum_r"]+=result["r"]
        else:book["missing"]+=1
        del ledger[key]
        return {"receipt":receipt,"status":result["status"],**book}
    if not lock or not plan or not obs.live_eligible:return {"status":"NO_OBSERVED_PLAN"}
    p=lock["spec"]
    if p["entry"]!="market" or p["exit"]!="bracket":return {"status":"POLICY_NOT_IMPLEMENTED_IN_OBSERVED_TRACK"}
    if pd.Timestamp(lock["locked_at"])>=obs.observed_at:return {"status":"LOCKED_THIS_OBSERVATION"}
    # Next full bar whose open is at or after capture. Never use a bar that already started.
    eligible=obs.observed_at.ceil(delta)+delta
    pending={"key":key,"id":p["id"],"observed_at":obs.observed_at.isoformat(),"first_eligible_close":eligible.isoformat(),
             "max_hold_bars":p["max_hold"],"plan":plan,"basis":"FIRST_SEEN_FROZEN_REFERENCE_BRACKET_NOT_BROKER_FILL"}
    receipt=append_receipt(root,"observed_plan",pending);ledger[key]=pending
    return {"status":"OBSERVED_PLAN_LOCKED","receipt":receipt,"first_eligible_close":eligible.isoformat()}
