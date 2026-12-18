"""Bounded deep-history adapters. Persistent raw data is local only, not public Git."""
from pathlib import Path
import lzma,struct,hashlib
import pandas as pd
import numpy as np
from .data import Observation,binance_archive,validate,Unavailable,OHLCV
from .config import ASSETS,FRAMES,MAX_BARS

def dukascopy_month(asset,month,budget,now):
    spec=ASSETS[asset]
    if not spec.duka:raise Unavailable("Dukascopy instrument not verified")
    start=pd.Timestamp(month+"-01",tz="UTC")
    url=f"https://datafeed.dukascopy.com/datafeed/{spec.duka}/{start.year}/{start.month-1:02d}/BID_candles_hour_1.bi5"
    raw=budget.read(url)
    decoder=lzma.LZMADecompressor()
    data=decoder.decompress(raw,max_length=8*1024*1024)
    if not decoder.eof or not data or len(data)%24:raise Unavailable("invalid compressed candles")
    rec=np.frombuffer(data,dtype=np.dtype(">i4,>i4,>i4,>i4,>i4,>f4"))
    idx=start+pd.to_timedelta(rec["f0"].astype(np.int64),unit="s")+pd.Timedelta(hours=1)
    if idx.min()<=start or idx.max()>start+pd.offsets.MonthBegin():raise Unavailable("archive timestamp range")
    frame=pd.DataFrame({"open":rec["f1"]/1000.,"high":rec["f4"]/1000.,"low":rec["f3"]/1000.,"close":rec["f2"]/1000.,"volume":rec["f5"].astype(np.float64)},index=idx)
    b=validate(frame,now,3600)
    # This is a dealer bid CFD quote, not CME trade tape or underlying future.
    return Observation(asset,spec.duka,"dukascopy","dealer_bid_cfd_reference","1h",b,now,"dealer_volume_proxy",url)

def segment(asset,frame,end_month,months,budget,now):
    """Acquire one fixed contiguous monthly cohort, never splice different instruments."""
    frames=[];template=None
    for m in pd.period_range(end=end_month,periods=months,freq="M"):
        if asset in ("BTC","ETH"):
            b=binance_archive(asset,frame,str(m),budget,now)
            if len(b)==0:raise Unavailable("missing archive month")
            template=Observation(asset,ASSETS[asset].native,"binance_archive","crypto_spot_archive",frame,b,now,"native","https://data.binance.vision/")
        else:
            if frame!="1h":raise Unavailable("only hourly Dukascopy archive implemented")
            template=dukascopy_month(asset,str(m),budget,now)
        frames.append(template.bars)
    combined=pd.concat(frames)
    if asset in ("BTC","ETH"):
        expected=pd.Timedelta(seconds=FRAMES[frame])
        if len(combined)>1 and (combined.index.to_series().diff().iloc[1:]!=expected).any():
            raise Unavailable("archive cohort has missing crypto bars")
    template.bars=validate(combined,now,FRAMES[frame],asset in ("BTC","ETH"))
    return template
