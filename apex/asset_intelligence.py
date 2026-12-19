"""Asset-specific expectation evidence. Missing inputs remain missing; no causal claims."""
from datetime import timezone
import math
import pandas as pd

ASSET_MACRO = {
    "BTC": ("DTWEXBGS", "VIXCLS", "NFCI", "DGS2", "BAMLH0A0HYM2"),
    "ETH": ("DTWEXBGS", "VIXCLS", "NFCI", "DGS2", "BAMLH0A0HYM2"),
    "NQ": ("DGS2", "DFII10", "VIXCLS", "NFCI", "BAMLH0A0HYM2"),
    "SPX": ("DGS2", "DFII10", "VIXCLS", "NFCI", "BAMLH0A0HYM2"),
    "BRENT": ("DCOILBRENTEU", "DTWEXBGS", "VIXCLS"),
    "XAU": ("DFII10", "DTWEXBGS", "VIXCLS"),
    "XAG": ("DFII10", "DTWEXBGS", "VIXCLS", "DCOILBRENTEU"),
}
MACRO_NAMES = {
    "DTWEXBGS":"Geniş dolar endeksi", "VIXCLS":"VIX", "NFCI":"Finansal koşullar",
    "DGS2":"ABD 2 yıllık faiz", "DFII10":"ABD 10 yıllık reel faiz",
    "BAMLH0A0HYM2":"Yüksek getirili tahvil farkı",
    "DCOILBRENTEU":"Brent spot referansı",
}

def _num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):
        return None

def _fresh(value, now, days):
    try:
        t=pd.Timestamp(value)
        if t.tzinfo is None: t=t.tz_localize("UTC")
        age=(now-t).total_seconds()/86400
        return 0 <= age <= days
    except (TypeError,ValueError):
        return False

def asset_factors(intel, asset, now, record=None):
    """Return sourced evidence rows, not a directional score."""
    rows=[]
    macro=intel.get("macro") or {}
    for key in ASSET_MACRO.get(asset, ()):
        item=macro.get(key) or {}
        value=_num(item.get("value"))
        period=item.get("period")
        if value is None or not _fresh(period,now,30):
            continue
        delta=_num(item.get("change_5_observations"))
        rows.append({"factor":MACRO_NAMES[key],"observation":f"{value:.4g}",
                     "change":("+" if delta>0 else "")+f"{delta:.4g}" if delta is not None else "ölçülmedi",
                     "period":str(period),"source":item.get("source"),"status":"Gözlem",
                     "interpretation":"Varlıkla ilişkili makro kanal; tek başına yön sinyali değildir."})
    calendar=(intel.get("calendar") or {}).get("events",[])
    for event in calendar:
        try:
            release=pd.Timestamp(event.get("release_at"))
            if release.tzinfo is None or not now < release <= now+pd.Timedelta(days=7): continue
            tags=set(event.get("assets") or [])
            if asset not in tags and "ALL" not in tags: continue
            rows.append({"factor":"Yaklaşan olay","observation":str(event.get("event","Olay")),
                         "change":"yaklaşıyor","period":release.isoformat(),"source":event.get("source"),
                         "status":"Olay riski","interpretation":"Açıklama oynaklığı artırabilir; yön ve büyüklük doğrulanmadı."})
        except (TypeError,ValueError): continue
    news=intel.get("news") or []
    if isinstance(news,dict): news=news.get("items",[])
    aliases={"BTC":("bitcoin","crypto"),"ETH":("ethereum","crypto"),"NQ":("nasdaq","technology"),
             "SPX":("s&p","equity","stock"),"BRENT":("oil","crude","petroleum"),
             "XAU":("gold",),"XAG":("silver",)}
    for item in news if isinstance(news,list) else []:
        title=str(item.get("title") or item.get("headline") or "")
        if title and any(tag in title.lower() for tag in aliases.get(asset,())):
            rows.append({"factor":"Varlıkla ilişkili haber","observation":title[:180],
                         "change":"haber akışı","period":str(item.get("published_at") or item.get("published") or "zaman yok"),
                         "source":item.get("url") or item.get("source"),"status":"Haber",
                         "interpretation":"Başlık eşleşmesi; haberin doğruluğu ve fiyat etkisi ayrıca incelenmelidir."})
    if record:
        flow=record.get("flow") or {}
        for key in ("pressure","stress"):
            obj=record.get(key) or flow.get(key) or {}
            val=_num(obj.get("rank")) if isinstance(obj,dict) else None
            n=_num(obj.get("n")) if isinstance(obj,dict) else None
            if val is not None and n is not None and n>=30:
                rows.append({"factor":"Akış baskısı" if key=="pressure" else "Oynaklık / stres",
                             "observation":f"{val:.0f}/100","change":f"n={int(n)}",
                             "period":str(obj.get("period") or "son ölçüm"),"source":obj.get("source"),
                             "status":"Gözlem","interpretation":"Gerçekleşen ölçüm; gelecek yön tahmini değildir."})
    return rows

def correlation_diagnostics(series, min_pairs=60, max_lag=3):
    """Pairwise complete, time-aligned log returns and lag diagnostics."""
    clean={}
    for name, close in series.items():
        s=pd.Series(close,dtype=float).dropna()
        s=s[(s>0)&s.index.notna()].sort_index()
        if s.index.has_duplicates: s=s[~s.index.duplicated(keep="last")]
        clean[name]=s
    returns={k:pd.Series(v.pct_change(),index=v.index).replace([float("inf"),-float("inf")],float("nan")) for k,v in clean.items()}
    result=[]
    keys=list(returns)
    for i,a in enumerate(keys):
        for b in keys[i+1:]:
            joined=pd.concat([returns[a].rename("a"),returns[b].rename("b")],axis=1,join="inner").dropna()
            if len(joined)<min_pairs: continue
            corr=float(joined.a.corr(joined.b))
            if not math.isfinite(corr): continue
            lags=[]
            for lag in range(-max_lag,max_lag+1):
                x=joined.a if lag==0 else joined.a.shift(lag)
                z=joined.b
                pair=pd.concat([x,z],axis=1).dropna()
                if len(pair)>=min_pairs:
                    lags.append({"lag":lag,"correlation":float(pair.iloc[:,0].corr(pair.iloc[:,1])),"n":len(pair)})
            result.append({"a":a,"b":b,"correlation":corr,"observations":len(joined),
                           "last":str(joined.index[-1]),"lag_diagnostics":lags,
                           "meaning":"Eşzamanlı getiri ilişkisi; nedensellik veya sabit ilişki göstermez."})
    return result
