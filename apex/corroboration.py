"""Independent, same quote-currency venue checks; not proof of executable fills."""
import math
import pandas as pd

def compare(primary, independent, start, end):
    basis="CROSS_VENUE_CLOSED_BAR_DIAGNOSTIC_NOT_FILL_PROOF"
    if independent is None:return {"status":"UNAVAILABLE","basis":basis}
    if (primary.asset!=independent.asset or primary.frame!=independent.frame or
        primary.provider==independent.provider or primary.instrument!=primary.asset+"USDT" or
        independent.instrument!=primary.asset+"-USDT"):
        return {"status":"IDENTITY_MISMATCH","basis":basis}
    left=primary.bars.loc[start:end,["open","high","low","close"]]
    right=independent.bars.reindex(left.index)[["open","high","low","close"]]
    if left.empty or right.isna().any().any():
        return {"status":"INCOMPLETE_OVERLAP","basis":basis,"expected":len(left),"matched":int(right.notna().all(axis=1).sum())}
    deviation=float((left/right-1).abs().max().max())
    if not math.isfinite(deviation):return {"status":"INVALID","basis":basis}
    return {"status":"CORROBORATED" if deviation<=.01 else "VENUE_DIVERGENCE",
            "basis":basis,"provider":independent.provider,"instrument":independent.instrument,
            "source":independent.source,"bars":len(left),"start":str(left.index[0]),"end":str(left.index[-1]),
            "max_ohlc_relative_difference":deviation,"diagnostic_tolerance":.01}
