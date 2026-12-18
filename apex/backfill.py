"""Autonomous rotating independent historical cohorts with immutable evidence."""
from pathlib import Path
import argparse
import pandas as pd
from .history import segment
from .data import Budget,now_utc,Unavailable
from .state import read,atomic,append_receipt,capacity
from .research import run_batch
from .config import ASSETS

def execute(root):
    root.mkdir(exist_ok=True,parents=True);capacity(root)
    state=read(root/"archive_cursor.json",{"cursor":0,"missing":{}})
    # Distinct six-month windows across 2018 onward; recent windows first.
    now=now_utc();last=now.tz_localize(None).to_period("M")-1
    cells=[(a,f) for a in ASSETS for f in (("1h","15m") if a in ("BTC","ETH") else ("1h",))]
    i=state["cursor"];asset,frame=cells[i%len(cells)]
    if not state.get("brent_archive_v14"):
        asset,frame="BRENT","1h"
        state["brent_archive_v14"]=True
    elif not state.get("brent_archive_recovery_v15"):
        asset,frame="BRENT","1h"
        state["brent_archive_recovery_v15"]=True
    offset=(i//len(cells))%16;month=last-offset*6
    if asset=="BRENT" and state.get("brent_archive_recovery_v15") and not state.get("brent_previous_cohort_v15"):
        month=last-1;state["brent_previous_cohort_v15"]=True
    if not state.get("brent_endian_retry_v151") and any("Big-endian" in str(v) for v in state["missing"].values()):
        matches=sorted(k for k,v in state["missing"].items() if k.startswith("BRENT|1h|") and "Big-endian" in str(v))
        if matches:
            asset,frame,old=matches[-1].split("|");month=pd.Period(old,freq="M")
            state["brent_endian_retry_v151"]=True
    # Alternate ordinary rotation and a bounded retry for failed six-month cohorts.
    # A shorter cohort is explicitly distinct and never clears the original failure.
    retry_keys=sorted(k for k in state["missing"] if len(k.split("|"))==3)
    months=6
    if retry_keys and (i%2==0 or not state.get("short_recovery_v16")):
        state["short_recovery_v16"]=True
        slot=state.get("recovery_cursor",0);failed=retry_keys[slot%len(retry_keys)]
        asset,frame,old=failed.split("|");month=pd.Period(old,freq="M")
        # Cycle all three disjoint two-month slices of the original cohort.
        month-=2*((slot//len(retry_keys))%3)
        months=2;state["recovery_cursor"]=slot+1
    key=f"{asset}|{frame}|{month}"+("|2m" if months==2 else "")
    try:
        obs=segment(asset,frame,str(month),months,Budget(20,120),now)
        # Exact cohort scoring is diagnostic, not prospective acceptance.
        result=run_batch(obs,0,set(),0,limit=24)
        receipt=append_receipt(root,"archive_research",{"cell":key,"months":months,"data":obs.metadata(),"result":result,"research_only":True})
        row={"key":key,"months":months,"status":result["status"],"receipt":receipt,"bars":len(obs.bars)}
        if result["status"]=="MEASURED":state["missing"].pop(key,None)
        else:state["missing"][key]=result["status"]
    except (Unavailable,ValueError,TypeError,KeyError,IndexError,lzma_error()) as e:
        row={"key":key,"months":months,"status":"UNAVAILABLE","error":str(e)}
        state["missing"][key]=str(e)
    state["cursor"]+=1;atomic(root/"archive_cursor.json",state);atomic(root/"archive_latest.json",row)
    print(row)
def lzma_error():
    import lzma
    return lzma.LZMAError
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",required=True);a=p.parse_args();execute(Path(a.state))
