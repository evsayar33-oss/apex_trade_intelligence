"""Prospective factor/price association. Capture only facts observed before target; no backfill."""
from itertools import combinations
from collections import defaultdict
import math
import numpy as np
import pandas as pd
from .state import verified_receipts,append_receipt

def score_context(intel,asset):
    macro=intel.get("macro",{});out={}
    for s in ("DGS2","DFII10","DTWEXBGS","VIXCLS","BAMLH0A0HYM2","NFCI","DCOILBRENTEU","UST_2Y","UST_10Y"):
        v=macro.get(s,{}).get("change_5_observations")
        if isinstance(v,(float,int)) and math.isfinite(v):out[s]=v
    for k,r in intel.get("positioning",{}).items():
        if k==asset and isinstance(r.get("spec_net_oi_fraction"),(int,float)):out["cot_net_oi"]=r["spec_net_oi_fraction"]
    for key,point in intel.get("derivatives",{}).get(asset,{}).get("values",{}).items():
        value=point.get("value");venue=point.get("venue")
        if venue in ("binance","okx") and isinstance(value,(float,int)) and math.isfinite(value):
            out[key+"_"+venue]=value
    flow=intel.get("flow",{}).get("assets",{}).get(asset,{}).get("quote_imbalance")
    if isinstance(flow,(float,int)) and math.isfinite(flow):out["flow"]=flow
    etf=intel.get("etf_flows",{}).get(asset,{})
    if etf.get("status")=="OBSERVED":out["etf_net_usd_millions"]=etf["net_usd_millions"]
    mvrv=intel.get("chain",{}).get(asset,{}).get("mvrv")
    if isinstance(mvrv,(float,int)) and math.isfinite(mvrv):
        basis=intel.get("chain",{}).get(asset,{}).get("basis","")
        out["mvrv_blockchain_summary" if basis.startswith("BLOCKCHAIN_COM") else "mvrv"]=mvrv
    for key,row in intel.get("official",{}).items():
        if row.get("status")=="OBSERVED" and (key!="WCESTUS1" or asset=="BRENT"):
            out[key]=row.get("change",row.get("value"))
    return out

def asof_walk_forward(targets, feature_set):
    """Retrospective diagnostic with outcome availability purge, not a live forecast."""
    rows=[(clock,known,[f[k] for k in feature_set],r) for clock,known,f,r in targets if all(k in f for k in feature_set)]
    if len(rows)<60:return None
    loss=[];base=[];train_counts=[]
    for i in range(len(rows)//2,len(rows)):
        clock,_,features,y_true=rows[i]
        # Prior row index alone is insufficient: its future outcome may not yet be observed.
        train=[(x,y) for _,known,x,y in rows[:i] if known<clock]
        if len(train)<30:continue
        X=np.array([x for x,_ in train]);y=np.array([y for _,y in train])
        if not np.isfinite(X).all() or not np.isfinite(y).all() or not np.isfinite(features).all():continue
        if np.any(np.ptp(X,axis=0)==0):continue
        mu=X.mean(0);sd=X.std(0);sd=np.where(sd>0,sd,1)
        Z=(X-mu)/sd;xx=(np.array(features)-mu)/sd
        coef=np.linalg.solve(Z.T@Z+.1*np.eye(len(feature_set)),Z.T@(y-y.mean()))
        pred=float(y.mean()+xx@coef)
        loss.append(abs(y_true-pred));base.append(abs(y_true-y.mean()));train_counts.append(len(train))
    if len(loss)<30:return None
    return {"features":feature_set,"mae":float(np.mean(loss)),"baseline_mae":float(np.mean(base)),
            "test_pairs":len(loss),"min_train_pairs":min(train_counts),
            "basis":"OUTCOME_AVAILABILITY_PURGED_EXPLORATORY_NOT_VALIDATED"}

def evaluate(root):
    # Market receipts carry first-seen factors in the same immutable observation.
    records=defaultdict(list)
    for row in verified_receipts(root,"market"):
        for asset in row["assets"]:
            if "data" not in asset:continue
            d=asset["data"];p=asset.get("context",{}).get("reference_price")
            if not isinstance(p,(float,int)) or not math.isfinite(p) or p<=0:continue
            key=f"{asset['asset']}|{d['instrument']}|{d['provider']}"
            records[key].append((pd.Timestamp(d["observed_at"]),pd.Timestamp(d["last_closed"]),float(p),asset.get("factors",{})))
    output={}
    for key,rows in records.items():
        # One observation per closed reference bar, using actual earliest capture.
        rows=sorted(rows,key=lambda x:x[0]);seen=set();ordered=[]
        for x in rows:
            if x[1] not in seen:seen.add(x[1]);ordered.append(x)
        rows=sorted(ordered,key=lambda x:x[1])[-500:]
        targets=[]
        for x,y,z in zip(rows,rows[1:],rows[2:]):
            if y[1]-x[1]!=pd.Timedelta(hours=1) or z[1]-y[1]!=pd.Timedelta(hours=1) or x[0]>y[1]:continue
            if any(row[0]<row[1] for row in (x,y,z)):continue
            targets.append((x[0],max(y[0],z[0]),x[3],math.log(z[2]/y[2])))
        if len(targets)<60:
            output[key]={"status":"INSUFFICIENT_PROSPECTIVE_PAIRS","pairs":len(targets)}
            continue
        common=sorted(set.union(*(set(f) for _,_,f,_ in targets))) if targets else []
        report=[];attempted=0
        for width in (1,2,3):
            for feature_set in combinations(common,width):
                attempted+=1
                result=asof_walk_forward(targets,feature_set)
                if result is not None: report.append(result)
                if attempted>=64:break
            if attempted>=64:break
        output[key]={"status":"DESCRIPTIVE_WALK_FORWARD_ONLY" if report else "NO_ELIGIBLE_FACTORS","pairs":len(targets),"trials":attempted,"measured":len(report),"multiple_comparisons_unadjusted":True,"selection_permitted":False,"results":report}
    return output
