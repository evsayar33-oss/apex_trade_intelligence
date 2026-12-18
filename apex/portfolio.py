"""Same-clock return context and concentration, no unobserved quote interpolation."""
import pandas as pd
import numpy as np
def cross_market(observations):
    if len(observations)<2:return {"status":"INSUFFICIENT_ASSETS","pairs":[]}
    pairs=[]
    for i,a in enumerate(observations):
        for b in observations[i+1:]:
            x,y=a.bars.close.pct_change(),b.bars.close.pct_change()
            # Exact timestamp alignment; only equal interval gaps contribute.
            x=x.where(a.bars.index.to_series().diff().dt.total_seconds().eq(3600))
            y=y.where(b.bars.index.to_series().diff().dt.total_seconds().eq(3600))
            df=pd.concat([x.rename("x"),y.rename("y")],axis=1).dropna().tail(120)
            if len(df)<30 or df.x.std()==0 or df.y.std()==0:continue
            co=float(df.x.corr(df.y))
            if np.isfinite(co):
                pairs.append({"a":a.asset,"b":b.asset,"correlation":co,"observations":len(df),
                              "concentration_warning":abs(co)>=.75,"basis":"ALIGNED_REFERENCE_RETURNS_NOT_POSITION_EXPOSURE"})
    return {"status":"OBSERVED" if pairs else "INSUFFICIENT_ALIGNED_DATA","pairs":pairs}
