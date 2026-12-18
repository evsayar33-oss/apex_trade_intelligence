"""Conservative decision-support guard; no broker or order permission."""
import numpy as np
from .strategies import Features
from .config import FRAMES

def market_context(obs):
    f=Features(obs.bars,obs.frame);c=obs.bars.close
    vol=f.vratio.iloc[-1];atr=f.atr.iloc[-1]
    return {"regime":str(f.regime.iloc[-1]),"volatility_ratio":float(vol) if np.isfinite(vol) else None,
            "atr":float(atr) if np.isfinite(atr) else None,"reference_price":float(c.iloc[-1]),
            "return_5_bars":float(c.iloc[-1]/c.iloc[-6]-1) if len(c)>5 else None}

def gate(obs,context,intel,paper,signal):
    blockers=[]
    if not obs.live_eligible:blockers.append("DELAYED_OR_NON_EXECUTABLE_REFERENCE")
    if context["regime"] in ("unknown","stress"):blockers.append("REGIME_RISK_OR_UNKNOWN")
    if intel.get("calendar",{}).get("status")!="VERIFIED":blockers.append("EVENT_CALENDAR_UNVERIFIED")
    import pandas as pd
    for event in intel.get("calendar",{}).get("events",[]):
        if obs.asset not in event.get("assets",[]) and "ALL" not in event.get("assets",[]):continue
        t=pd.Timestamp(event["release_at"])
        if abs((t-obs.observed_at).total_seconds())<=3600:blockers.append("SCHEDULED_EVENT_WINDOW:"+event["event"])
    if not paper.get("approval"):blockers.append("NO_INDEPENDENT_ACCEPTANCE")
    if not signal:blockers.append("NO_CURRENT_SETUP")
    if obs.age>2*FRAMES[obs.frame]:blockers.append("STALE")
    if signal and signal["direction"]=="SHORT" and obs.kind=="crypto_spot":blockers.append("SPOT_SHORT_NOT_EXECUTABLE")
    # No execution pathway, even if future review clears every analytical blocker.
    return {"status":"WAIT" if blockers else "MANUAL_REVIEW","blockers":blockers,
            "broker_order_permission":False,"signal_permission":not blockers}

def position_size(equity,risk_pct,entry,stop,multiplier,round_trip_cost_bps):
    vals=[equity,risk_pct,entry,stop,multiplier,round_trip_cost_bps]
    if not all(np.isfinite(vals)) or min(equity,risk_pct,entry,stop,multiplier)<=0 or risk_pct>100 or round_trip_cost_bps<0 or entry==stop:raise ValueError("invalid risk inputs")
    return equity*risk_pct/100/(multiplier*(abs(entry-stop)+entry*round_trip_cost_bps/10000))
