"""Bounded research and market snapshots; atomically published by a single writer."""
import argparse,os,json,traceback
from pathlib import Path
from .config import ASSETS,RESEARCH_FRAMES,MAX_CELLS,MAX_TRIALS_PER_CELL,MAX_STATE_BYTES
from .data import Budget,fetch,now_utc,Unavailable
from .research import run_batch,candidate_plan
from .intelligence import collect
from .risk import market_context,gate
from .notify import assess,send
from .paper import paper_cycle
from .forward import track
from .portfolio import cross_market
from .shadow import shadow_cycle
from .factor_research import score_context,evaluate
from .state import read,atomic,append_receipt,verified_receipts,initial,capacity,size
from . import VERSION

def execute(root,mode,cells,limit,now=None):
    now=now if now is not None else now_utc();root.mkdir(parents=True,exist_ok=True)
    capacity(root);state=read(root/"engine.json",initial())
    # Full content integrity check on each research cycle; single writer protected in CI.
    seen={k:set(v) for k,v in read(root/"cold"/"ids.json",{}).items()}
    if mode=="research":
        for row in verified_receipts(root,"research"):
            seen.setdefault(row["cell"],set()).update(x["id"] for x in row["result"]["results"])
    budget=Budget(seconds=250 if mode=="research" else 140)
    if mode=="market":
        intel=collect(budget,now)
        from .cross_repo import collect as collect_sibling_sources
        intel["sibling_sources"]=collect_sibling_sources(root,budget,now)
        from .consensus import cycle as consensus_cycle
        intel["consensus"]=consensus_cycle(root,state,budget,now,intel["calendar"])
        append_receipt(root,"context",intel)
        atomic(root/"intelligence.json",intel)
        overview=[];observations=[]
        for asset in ASSETS:
            try:
                obs=fetch(asset,"1h",budget,now)
                observations.append(obs);ctx=market_context(obs);key=f"{asset}|{obs.instrument}|{obs.provider}|1h"
                cell=state["cells"].get(key,{});champ=cell.get("champion")
                plan=candidate_plan(obs,champ["spec"]) if champ else None
                # Single forward writer for all locked timeframes lives in shadow_cycle.
                paper=cell.get("paper",{"status":"NO_LOCKED_CANDIDATE"})
                observed={"status":"SEE_FORWARD_MONITOR"}
                decision=gate(obs,ctx,intel,paper,plan)
                row={"asset":asset,"data":obs.metadata(),"context":ctx,"plan":plan,"paper":paper,"decision":decision,"observed_forward":observed,"factors":score_context(intel,asset)}
            except (Unavailable,ValueError,KeyError,TypeError,IndexError) as e:
                row={"asset":asset,"decision":{"status":"DATA_UNAVAILABLE","blockers":[str(e)],"broker_order_permission":False}}
            overview.append(row)
        from .event_study import cycle as event_cycle
        event_cycle(root,intel["calendar"],observations,now_utc())
        forward_monitor=shadow_cycle(root,state,observations,budget,now)
        health={"available":sum("data" in r for r in overview),"expected":len(ASSETS),"missing":[r["asset"] for r in overview if "data" not in r],"requests_left":budget.left,"state_bytes":size(root)}
        alert=assess(state,health,now)
        if alert and send(alert["message"]):state["alert_health"]["sent_for"]=alert["fingerprint"]
        status={"version":VERSION,"observed_at":now.isoformat(),"mode":"RESEARCH_ONLY","health":health,"assets":overview,"intelligence":intel,"cross_market":cross_market(observations),"forward_monitor":forward_monitor,
                "research":{"cells":state["cells"],"paper_summary":state["paper_summary"]}}
        append_receipt(root,"market",{"observed_at":now.isoformat(),"assets":[{k:v for k,v in x.items() if k!="chart"} for x in overview],"health":health})
        atomic(root/"latest.json",status)
        from .regime_monitor import cycle as regime_cycle
        regime_cycle(root,observations,now_utc())
    else:
        all_cells=[(a,f) for f in RESEARCH_FRAMES for a in ASSETS]
        outcomes=[]
        if not state.get("daily_recheck_v13"):
            all_cells_before=state["cursor"]
            state["daily_recheck_v13"]=True
            all_cells=[("NQ","1d"),("SPX","1d"),("BRENT","1d"),("XAU","1d"),("XAG","1d")]
            state["cursor"]=0
            cells=len(all_cells)
        # Immediate targeted recheck once; retain sequential rotation cursor.
        if not state.get("daily_same_instrument_v16") and "all_cells_before" not in locals():
            all_cells_before=state["cursor"];state["daily_same_instrument_v16"]=True
            all_cells=[("NQ","1d"),("BTC","1w"),("ETH","1w")]
            state["cursor"]=0;cells=len(all_cells)
        for _ in range(cells):
            asset,frame=all_cells[state["cursor"]%len(all_cells)];state["cursor"]+=1
            try:
                obs=fetch(asset,frame,budget,now,research=True)
                key=f"{asset}|{obs.instrument}|{obs.provider}|{frame}"
                cell=state["cells"].get(key,{"cursor":0,"trials":0,"measured":0})
                result=run_batch(obs,cell["cursor"],seen.get(key,set()),cell["trials"],limit,cell.get("development_seeds",[]))
                receipt=append_receipt(root,"research",{"cell":key,"at":now.isoformat(),"data":obs.metadata(),"result":result})
                cell["cursor"]=result["cursor"];cell["trials"]+=result.get("attempted",0);cell["measured"]+=sum(x["status"]=="MEASURED" for x in result["results"])
                if result.get("development_seeds"):cell["development_seeds"]=result["development_seeds"]
                cell["last_receipt"]=receipt;cell["status"]=result["status"];cell["data"]=obs.metadata()
                # Preserve earlier challenger/lock, do not overwrite with failed or different data.
                if result.get("champion") and key not in state["locks"]:cell["champion"]=result["champion"]
                paper=paper_cycle(root,state,obs,key,cell.get("champion"))
                cell["paper"]=paper
                state["cells"][key]=cell
                outcomes.append({"asset":asset,"frame":frame,"status":result["status"],"measured":cell["measured"],"receipt":receipt})
            except (Unavailable,ValueError,TypeError,KeyError,IndexError) as e:
                outcomes.append({"asset":asset,"frame":frame,"status":"UNAVAILABLE","error":str(e)})
        if "all_cells_before" in locals():state["cursor"]=all_cells_before
        from .macro_history import cycle as macro_cycle
        macro_history=macro_cycle(root,Budget(max_requests=24,seconds=75),now)
        measured_pairs={(k.split("|")[0],k.split("|")[-1]) for k,v in state["cells"].items() if v.get("measured",0)>0}
        coverage_status={"target":len(ASSETS)*len(RESEARCH_FRAMES),"measured_pairs":len(measured_pairs),
                         "pending":[f"{a}|{f}" for f in RESEARCH_FRAMES for a in ASSETS if (a,f) not in measured_pairs],
                         "basis":"MEASURED_DIAGNOSTIC_NOT_SOURCE_SUFFICIENCY_OR_ACCEPTANCE"}
        atomic(root/"research.json",{"coverage_status":coverage_status,"version":VERSION,"observed_at":now.isoformat(),"outcomes":outcomes,"cells":state["cells"],
              "paper_summary":state["paper_summary"],"factor_research":evaluate(root),"macro_history":macro_history,"requests_left":budget.left})
        # Store missing-data outcomes too; they never count as completed trials.
        append_receipt(root,"research_health",{"observed_at":now.isoformat(),"outcomes":outcomes})
    capacity(root)
    atomic(root/"engine.json",state,limit=2*1024*1024)
    return status["health"] if mode=="market" else outcomes

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--state",default="state");parser.add_argument("--mode",choices=["research","market"],default="market")
    parser.add_argument("--cells",type=int,default=3);parser.add_argument("--trials",type=int,default=48)
    args=parser.parse_args()
    if not 1<=args.cells<=MAX_CELLS or not 1<=args.trials<=MAX_TRIALS_PER_CELL:parser.error("capacity limit")
    print(json.dumps(execute(Path(args.state),args.mode,args.cells,args.trials),ensure_ascii=False,indent=2))
if __name__=="__main__":main()
