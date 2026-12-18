"""Next-bar simulation with pessimistic intrabar ordering, immutable initial risk."""
from dataclasses import dataclass
import numpy as np
import pandas as pd

@dataclass
class Trade:
    side:int
    signal_at:str
    entry_at:str
    exit_at:str
    entry:float
    initial_stop:float
    target:float|None
    exit:float
    r:float
    net:float
    reason:str

def plan(bars,atr,i,side,p):
    c=float(bars.close.iloc[i]);a=float(atr.iloc[i])
    if not np.isfinite(a) or a<=0:return None
    entry=c
    if p["entry"]=="limit":entry=c-side*p["entry_offset"]*a
    if p["entry"]=="breakout":entry=float(bars.high.iloc[i] if side==1 else bars.low.iloc[i])
    if p["stop_kind"]=="swing":
        part=bars.iloc[max(0,i-9):i+1];stop=float(part.low.min()-p.get("swing_buffer",.25)*a if side==1 else part.high.max()+p.get("swing_buffer",.25)*a)
    else:
        dist=a*p["stop"] if p["stop_kind"]=="atr" else entry*p["stop"]/100
        stop=entry-side*dist
    risk=side*(entry-stop)
    if risk<=0 or stop<=0 or entry<=0:return None
    target=entry+side*risk*p["target"] if p["target"] is not None else None
    if target is not None and target<=0:return None
    return {"entry":entry,"stop":stop,"target":target,"atr":a,"side":side,"risk":risk}

def simulate(bars,signal,atr,p,cost_bps,start=0,end=None,*,frozen=None,force_end=True):
    """One position per candidate. Signal at close, earliest fill next bar. No optimistic stop/TP ordering."""
    end=len(bars) if end is None else end
    op,hi,lo,cl=[bars[k].to_numpy() for k in ("open","high","low","close")]
    times=bars.index;sig=signal.to_numpy()
    returns=np.zeros(end-start);trades=[];pos=None;pending=(frozen,max(0,start-1)) if frozen else None;last_equity=1.;equity=1.
    fee=cost_bps/20000
    for j in range(start,end):
        closed_this_bar=False;entered=False
        if pending is not None:
            q,si=pending;pending=None;s=q["side"];dec=q["entry"];stop=q["stop"];target=q["target"]
            e=None
            if p["entry"]=="market":e=op[j]
            elif p["entry"]=="limit" and (lo[j]<=dec if s==1 else hi[j]>=dec):e=min(op[j],dec) if s==1 else max(op[j],dec)
            elif p["entry"]=="breakout" and (hi[j]>=dec if s==1 else lo[j]<=dec):e=max(op[j],dec) if s==1 else min(op[j],dec)
            if e is not None and s*(e-stop)>0 and (target is None or s*(target-e)>0):
                # If price gaps beyond the predefined entry risk, reject instead of widening stop.
                r=s*(e-stop)
                if r<=q["risk"]*1.25:
                    pos={"s":s,"e":float(e),"stop":stop,"initial":stop,"target":target,"risk":r,"i":j,"si":si,"peak":float(e),"q":q,"base":equity,"partial":None}
                    entered=True
        if pos:
            s=pos["s"];e=pos["e"];stop=pos["stop"];target=pos["target"];x=None;reason=None
            # Open-gap checking applies only to positions already open.
            if not entered and s*(op[j]-stop)<=0:x=op[j];reason="gap_stop"
            elif not entered and target is not None and s*(op[j]-target)>=0:x=op[j];reason="gap_target"
            elif not entered and p["exit"]=="signal_exit" and sig[j-1]==-s:x=op[j];reason="opposite_prior_signal"
            elif not entered and p["exit"]=="no_progress" and j-pos["i"]>=3 and s*(cl[j-1]-e)<=0:x=op[j];reason="no_progress_prior_close"
            elif (lo[j]<=stop if s==1 else hi[j]>=stop):x=stop;reason="stop"
            elif target is not None and (hi[j]>=target if s==1 else lo[j]<=target):
                # A limit or breakout could touch target before entry; do not assume target first.
                if not entered or p["entry"]=="market":x=target;reason="target"
            # Partial first target: 50% at 1R, rest at target/time/stop.
            # Ambiguous entry-bar target for limit/breakout is intentionally ignored.
            if p["exit"]=="partial" and pos["partial"] is None and (not entered or p["entry"]=="market"):
                first=e+s*pos["risk"]
                valid_target=target is None or s*(target-first)>0
                touched=hi[j]>=first if s==1 else lo[j]<=first
                if valid_target and touched and (x is None or reason in ("target","gap_target")):
                    pos["partial"]=float(first)
            age=j-pos["i"]+1
            if x is None and (age>=p["max_hold"] or (force_end and j==end-1)):x=cl[j];reason="time"
            if x is not None:
                effective=float(x) if pos["partial"] is None else .5*float(x)+.5*pos["partial"]
                gross=s*(effective-e)/e;net=gross-fee*(1+effective/e)
                equity=max(0.,pos["base"]*(1+net))
                trades.append(Trade(s,str(times[pos["si"]]),str(times[pos["i"]]),str(times[j]),e,pos["initial"],target,effective,float(net*e/pos["risk"]),float(net),("partial_then_"+reason) if pos["partial"] is not None else reason))
                pos=None;closed_this_bar=True
            else:
                effective_mark=cl[j] if pos["partial"] is None else .5*cl[j]+.5*pos["partial"]
                mark=s*(effective_mark-e)/e-fee*(1+effective_mark/e)
                equity=max(0.,pos["base"]*(1+mark))
                # Change protective stop only after close, effective next bar.
                if not entered or p["entry"]=="market":
                    pos["peak"]=max(pos["peak"],hi[j]) if s==1 else min(pos["peak"],lo[j])
                if (p["exit"]=="breakeven" or (p["exit"]=="partial" and pos["partial"] is not None)) and s*(pos["peak"]-e)>=pos["risk"]:
                    pos["stop"]=max(stop,e) if s==1 else min(stop,e)
                if p["exit"]=="trailing" and s*(pos["peak"]-e)>=pos["risk"] and np.isfinite(atr.iloc[j]):
                    trail=pos["peak"]-s*2*float(atr.iloc[j])
                    if s*(cl[j]-trail)>0:pos["stop"]=max(stop,trail) if s==1 else min(stop,trail)
        returns[j-start]=equity/last_equity-1 if last_equity>0 else 0
        last_equity=equity
        if equity<=0:break
        if frozen is None and not pos and not closed_this_bar and j<end-1 and np.isfinite(sig[j]) and sig[j]!=0:
            q=plan(bars,atr,j,int(sig[j]),p)
            if q:pending=(q,j)
    return pd.Series(returns,index=times[start:end]),trades

def summarize(r,trades):
    a=r.to_numpy();rr=np.array([t.r for t in trades]);wealth=np.cumprod(1+a)
    draw=wealth/np.maximum.accumulate(np.r_[1.,wealth])[1:]-1 if len(wealth) else np.array([0.])
    wins=rr[rr>0];loss=rr[rr<0]
    return {"trades":len(rr),"mean_r":float(rr.mean()) if len(rr) else None,
            "win_rate":float((rr>0).mean()) if len(rr) else None,
            "profit_factor":float(wins.sum()/-loss.sum()) if len(loss) else None,
            "net_return":float(wealth[-1]-1) if len(wealth) else 0.,
            "max_drawdown":float(draw.min()),"sharpe_per_bar":float(a.mean()/a.std(ddof=1)) if len(a)>1 and a.std(ddof=1)>0 else None}
