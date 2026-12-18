"""Prospective factor/price association. Capture only facts observed before target; no backfill."""
from itertools import combinations
from collections import defaultdict
import math
import numpy as np
import pandas as pd
from .state import verified_receipts,append_receipt
from .vendor.drivers import validated_association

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

def evaluate(root):
    # Market receipts carry first-seen factors in the same immutable observation.
    records=defaultdict(list)
    for row in verified_receipts(root,"market"):
        for asset in row["assets"]:
            if "data" not in asset:continue
            d=asset["data"];p=asset.get("context",{}).get("reference_price")
            if p is None:continue
            key=f"{asset['asset']}|{d['instrument']}|{d['provider']}"
            records[key].append((pd.Timestamp(d["observed_at"]),pd.Timestamp(d["last_closed"]),float(p),asset.get("factors",{})))
    output={}
    for key,rows in records.items():
        # One observation per closed reference bar, using actual earliest capture.
        rows=sorted(rows,key=lambda x:x[0]);seen=set();ordered=[]
        for x in rows:
            if x[1] not in seen:seen.add(x[1]);ordered.append(x)
        rows=ordered[-500:]
        targets=[]
        for x,y,z in zip(rows,rows[1:],rows[2:]):
            if y[1]-x[1]!=pd.Timedelta(hours=1) or z[1]-y[1]!=pd.Timedelta(hours=1) or x[0]>y[1]:continue
            targets.append((x[3],math.log(z[2]/y[2])))
        if len(targets)<60:
            output[key]={"status":"INSUFFICIENT_PROSPECTIVE_PAIRS","pairs":len(targets)}
            continue
        common=sorted(set.union(*(set(f) for f,_ in targets))) if targets else []
        report=[]
        for width in (1,2,3):
            for feature_set in combinations(common,width):
                data=np.array([[f[k] for k in feature_set]+[r] for f,r in targets if all(k in f for k in feature_set)])
                if len(data)<60 or np.any(np.ptp(data[:len(data)//2,:-1],axis=0)==0):continue
                n=len(data);start=n//2;loss=[];base=[]
                # Expanding training, strictly before predicted outcome. Ridge prevents singular fit.
                for i in range(start,n):
                    X=data[:i,:-1];y=data[:i,-1];mu=X.mean(0);sd=X.std(0);sd=np.where(sd>0,sd,1)
                    Z=(X-mu)/sd;xx=(data[i,:-1]-mu)/sd
                    coef=np.linalg.solve(Z.T@Z+.1*np.eye(width),Z.T@(y-y.mean()))
                    pred=float(y.mean()+xx@coef)
                    loss.append(abs(data[i,-1]-pred));base.append(abs(data[i,-1]-y.mean()))
                report.append({"features":feature_set,"mae":float(np.mean(loss)),"baseline_mae":float(np.mean(base)),"test_pairs":len(loss)})
                if len(report)>=64:break
            if len(report)>=64:break
        output[key]={"status":"DESCRIPTIVE_WALK_FORWARD_ONLY" if report else "NO_ELIGIBLE_FACTORS","pairs":len(targets),"trials":len(report),"results":report}
    return output
