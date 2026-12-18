"""Exploratory prospective references. Never change approval or overwrite a locked candidate."""
from .state import append_receipt
from .paper import paper_cycle
from .research import candidate_plan
from .forward import track
from .data import fetch,yahoo_long_reference,Unavailable,now_utc,okx
from .config import FRAMES,GATE
import pandas as pd

def shadow_cycle(root,state,observations,budget,now):
    locks=state.setdefault("shadow_locks",{})
    for key,cell in sorted(state["cells"].items()):
        champ=cell.get("champion")
        if not champ or key in locks or key in state["locks"]:continue
        d=champ.get("diagnostic_oos",{})
        if d.get("trades",0)<8 or d.get("net_return",0)<=0:continue
        a,i,p,f=key.split("|")
        obj={"spec":champ["spec"],"locked_at":now_utc().isoformat(),
             "last_seen_bar":cell["data"]["last_closed"],"instrument":i,"provider":p,"frame":f,
             "basis":"EXPLORATORY_WATCH_NOT_STATISTICAL_ACCEPTANCE"}
        locks[key]=obj;append_receipt(root,"shadow_locks",{"key":key,**obj})
    results={};cache={f"{o.asset}|{o.instrument}|{o.provider}|{o.frame}":o for o in observations}
    combined={**{k:("shadow",v) for k,v in locks.items()},**{k:("candidate",v) for k,v in state["locks"].items()}}
    keys=sorted(combined)
    if not keys:return results
    # Round-robin, six additional reads at most; prioritize existing market quote when identical.
    start=state.get("shadow_cursor",0);selected=(keys+keys)[start%len(keys):start%len(keys)+min(6,len(keys))]
    state["shadow_cursor"]=(start+len(selected))%len(keys)
    checks={}
    for key in selected:
        category,lock=combined[key];asset,instrument,provider,frame=key.split("|")
        try:
            obs=cache.get(key)
            if obs is None:
                if budget.left<5:results[key]={"status":"BUDGET_DEFERRED"};continue
                obs=yahoo_long_reference(asset,frame,budget,now) if provider=="yahoo_reference" else fetch(asset,frame,budget,now)
                obs.observed_at=max(now,now_utc())
            if (obs.instrument,obs.provider,obs.frame)!=(instrument,provider,frame):
                results[key]={"status":"INSTRUMENT_MISMATCH"};continue
            independent=None
            tracking_key="shadow|"+key if category=="shadow" else key
            plan=candidate_plan(obs,lock["spec"]) if obs.live_eligible and frame!="1w" else None
            if obs.live_eligible and frame!="1w" and (plan or tracking_key in state.get("observed_plans",{})):
                ck=(asset,frame)
                if ck not in checks and budget.left>=5 and len(checks)<3:
                    try:checks[ck]=okx(asset,frame,budget,now,pages=1)
                    except (Unavailable,ValueError,TypeError,KeyError,IndexError):checks[ck]=None
                independent=checks.get(ck)
            if category=="shadow":
                # Separate research namespace, never pass through the decision gate.
                sk="shadow|"+key
                # Avoid replaying bars prior to actual lock observation.
                if pd.Timestamp(lock["last_seen_bar"])<pd.Timestamp(lock["locked_at"]):
                    locked=pd.Timestamp(lock["locked_at"])
                    # A bar must have begun at/after the lock to enter replay.
                    limit=locked+pd.Timedelta(seconds=FRAMES[frame])
                    previous=obs.bars.index[obs.bars.index<limit]
                    if len(previous):lock["last_seen_bar"]=str(previous[-1])
                proxy={"locks":{sk:lock},"paper_summary":state.setdefault("shadow_replay",{})}
                replay=paper_cycle(root,proxy,obs,sk,None)
                if obs.live_eligible and frame!="1w":
                    first_seen=track(root,state,obs,sk,lock,plan,independent)
                else:first_seen={"status":"REFERENCE_SESSION_OR_CLOCK_UNVERIFIED"}
            else:
                replay=paper_cycle(root,state,obs,key,None)
                first_seen=track(root,state,obs,key,lock,plan,independent) if obs.live_eligible and frame!="1w" else {"status":"REFERENCE_SESSION_OR_CLOCK_UNVERIFIED"}
            book=state.get("observed_summary",{}).get(tracking_key,{})
            days=max(0.,(obs.observed_at-pd.Timestamp(lock["locked_at"])).total_seconds()/86400)
            evidence={"days_since_lock":days,"required_days":GATE["forward_min_days"],
                      "settled_first_seen":book.get("settled",0),"required_trades":GATE["forward_min_trades"],
                      "independently_corroborated":book.get("corroborated_settled",0),
                      "corroborated_net_return":book.get("corroborated_compound",1.)-1.,
                      "unsettled_or_missed":book.get("missing",0),
                      "status":"REVIEW_REQUIRED" if days>=GATE["forward_min_days"] and book.get("corroborated_settled",0)>=GATE["forward_min_trades"] and book.get("corroborated_compound",1.)>1 else "PENDING_INDEPENDENT_EVIDENCE"}
            results[key]={"category":category,"replay":replay,"first_seen":first_seen,"independent_evidence":evidence,"approval":False}
        except (Unavailable,ValueError,TypeError,KeyError,IndexError) as e:results[key]={"status":"UNAVAILABLE","error":str(e)}
    return results
