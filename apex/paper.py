"""Forward price replay for frozen candidates. No claim of historical vintage or actual paper fills."""
from .config import FRAMES,GATE,ASSETS
from .strategies import Features
from .sim import simulate
from .state import append_receipt
import pandas as pd

def paper_cycle(root,state,obs,key,champion):
    if champion and champion["status"]=="FORWARD_CANDIDATE" and key not in state["locks"]:
        state["locks"][key]={"spec":champion["spec"],"locked_at":obs.observed_at.isoformat(),
                             "last_seen_bar":obs.last.isoformat(),"instrument":obs.instrument,
                             "provider":obs.provider,"frame":obs.frame}
        append_receipt(root,"locks",{"key":key,**state["locks"][key]})
    lock=state["locks"].get(key)
    if not lock:return {"status":"NO_LOCKED_CANDIDATE"}
    if obs.instrument!=lock["instrument"] or obs.provider!=lock["provider"]:return {"status":"INSTRUMENT_MISMATCH"}
    # Only use nonoverlapping fixed observation blocks; no updated parameter selection.
    b=obs.bars;last=pd.Timestamp(lock["last_seen_bar"])
    ix=b.index.searchsorted(last,side="right");p=lock["spec"]
    # Full bar must begin after lock (including for historically delayed observations).
    earliest=pd.Timestamp(lock["locked_at"])+pd.Timedelta(seconds=FRAMES[obs.frame])
    ix=int(max(ix,b.index.searchsorted(earliest,side="left")))
    chunk=max(96,2*p["max_hold"]+2)
    if ix==0 and b.index[0]>last:
        return {"status":"GAP_OR_EXPIRED","last_seen_bar":str(last)}
    if len(b)-ix<chunk:return {"status":"PENDING","locked_at":lock["locked_at"],"new_bars":len(b)-ix,"needed":chunk}
    # First bar itself after lock; signal evaluated at that close, not retrospective entry.
    end=ix+chunk;f=Features(b,obs.frame);sig=f.signal(p)
    r,t=simulate(b,sig,f.atr,p,ASSETS[obs.asset].cost_bps,ix,end)
    from .sim import summarize
    summary=summarize(r,t)
    body={"key":key,"id":p["id"],"locked_at":lock["locked_at"],"start":str(b.index[ix]),"end":str(b.index[end-1]),
          "metrics":summary,"trades":[vars(x) for x in t],"research_only":True}
    receipt=append_receipt(root,"paper",body)
    book=state["paper_summary"].setdefault(key,{"blocks":0,"trades":0,"sum_r":0.,"compound":1.})
    book["blocks"]+=1;book["trades"]+=len(t);book["sum_r"]+=sum(x.r for x in t);book["compound"]*=1+summary["net_return"]
    lock["last_seen_bar"]=b.index[end-1].isoformat()
    days=(obs.observed_at-pd.Timestamp(lock["locked_at"])).total_seconds()/86400
    return {"status":"REVIEW_REQUIRED" if days>=GATE["forward_min_days"] and book["trades"]>=GATE["forward_min_trades"] else "FORWARD_PRICE_REPLAY",
            "receipt":receipt,"days":days,**book,"approval":False,"basis":"LOCKED_FORWARD_PRICE_REPLAY_NOT_OBSERVED_FILLS"}
