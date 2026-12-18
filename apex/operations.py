"""Durable per-mode observation receipts and cron catch-up policy."""
import argparse,os
from pathlib import Path
import pandas as pd
from .data import now_utc
from .state import read,atomic,append_receipt

INTERVALS={"market":20*60,"research":4*3600,"archive":12*3600}
RETRY={"market":15*60,"research":3600,"archive":4*3600}
def status(root,mode):
    if mode=="market":
        doc=read(root/"latest.json",{});h=doc.get("health",{})
        return ("OBSERVED" if h.get("available")==h.get("expected")==7 else "PARTIAL",h)
    if mode=="research":
        doc=read(root/"research.json",{});rows=doc.get("outcomes",[])
        done=sum(x.get("status")=="MEASURED" for x in rows)
        return ("OBSERVED" if rows and done==len(rows) else "PARTIAL",{"measured_groups":done,"attempted_groups":len(rows)})
    doc=read(root/"archive_latest.json",{})
    return ("OBSERVED" if doc.get("status")=="MEASURED" else "PARTIAL",doc)

def record(root,mode,now=None):
    now=now if now is not None else now_utc()
    st,detail=status(root,mode)
    row={"mode":mode,"observed_at":now.isoformat(),"status":st,"detail":detail,
         "trigger":os.getenv("GITHUB_EVENT_NAME","local"),"run_id":os.getenv("GITHUB_RUN_ID",""),
         "schedule":os.getenv("SCHEDULE","")}
    row["receipt"]=append_receipt(root,"operation_health",row)
    book=read(root/"operations.json",{"modes":{}})
    book["modes"][mode]=row;atomic(root/"operations.json",book)
    return row

def due(book,mode,now):
    row=book.get("modes",{}).get(mode)
    if not row:return True
    try:
        age=(now-pd.Timestamp(row["observed_at"])).total_seconds()
    except (ValueError,TypeError,KeyError):return True
    return age<0 or age>=(INTERVALS[mode] if row.get("status")=="OBSERVED" else RETRY[mode])

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--state",required=True);p.add_argument("--mode",choices=INTERVALS,required=True)
    p.add_argument("--action",choices=("record","due"),required=True);a=p.parse_args()
    root=Path(a.state)
    if a.action=="record":print(record(root,a.mode))
    else:print("yes" if due(read(root/"operations.json",{}),a.mode,now_utc()) else "no")
