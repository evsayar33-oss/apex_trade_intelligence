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

def _sibling_source(intel, name, now):
    sources = (intel.get("sibling_sources") or {}).get("sources") or {}
    record = sources.get(name) or {}
    data = record.get("data")
    if not isinstance(data, dict) or not _fresh(data.get("observed_at"), now, 3):
        return None
    return record, data


def _sibling_factors(intel, asset, now):
    """Add publisher-sourced cross-repo context without turning it into a signal."""
    rows = []
    rotation = _sibling_source(intel, "global_capital_rotation", now)
    if rotation:
        record, data = rotation
        item = (data.get("assets") or {}).get(asset) or {}
        for horizon, flow in (item.get("horizons") or {}).items():
            amount = _num(flow.get("net_usd_m"))
            if amount is None:
                continue
            percentile = _num(flow.get("magnitude_percentile"))
            count = int(flow.get("reference_count") or 0)
            aum = _num(flow.get("flow_aum_pct"))
            details = []
            if percentile is not None:
                details.append(f"geçmiş dağılım yüzdeliği {percentile:.1f}")
            if count:
                details.append(f"n={count}")
            if aum is not None:
                details.append(f"AUM %{aum:+.2f}")
            cache_note = " · önbellek" if record.get("status") == "CACHED" else (
                " · yenileme hatası, son kayıt" if record.get("status") == "STALE_CACHE" else "")
            rows.append({
                "factor": f"ETF vekil akışı · {flow.get('label', horizon)} · {item.get('proxy')}",
                "observation": f"{amount:+,.1f} milyon USD",
                "change": " · ".join(details) if details else "güç ölçümü yok",
                "period": str(flow.get("flow_asof") or data.get("observed_at")),
                "source": data.get("source"),
                "status": "GCR araştırma" + cache_note,
                "interpretation": (
                    "ETF pay/NAV kaynaklı akış tahmini; spot veya vadeli piyasanın tamamı değildir. "
                    "Sermaye akışı gözlemidir, dayanak varlığın fiyat yönü veya emir defteri likiditesi değildir."
                ),
            })

    usd = _sibling_source(intel, "global_capital_usd", now)
    if usd:
        record, data = usd
        features = data.get("features") or {}
        for key, title, suffix, meaning in (
            ("net_liquidity_28d_pct", "ABD net likidite vekili · 28 gün", "%", "Rezerv, Hazine hesabı ve ters repo bileşenlerinden türetilen makro vekil; borsa emir defteri derinliği değildir."),
            ("flow_7d_pct", "ABD bono / fon akışı vekili · 7 gün", "%", "Fon/bono akış bağlamı; aynı yatırımcının bu varlığı aldığı veya sattığı anlamına gelmez."),
            ("flow_30d_pct", "ABD bono / fon akışı vekili · 30 gün", "%", "Makro fon akışı bağlamı; varlığa özel pozisyon akışı değildir."),
            ("real_yield_10y", "ABD 10 yıllık reel getiri", "%", "Reel faiz fırsat maliyeti bağlamı; tek başına fiyat yönü vermez."),
            ("real_yield_change_7d", "ABD reel getiri değişimi · 7 gün", " yüzde puan", "Güncel vintage faiz değişimi; tarihsel yayın anı revizyonları doğrulanmış değildir."),
        ):
            value = _num(features.get(key))
            if value is None:
                continue
            rows.append({
                "factor": title, "observation": f"{value:+.3f}{suffix}",
                "change": "kaynak özeti", "period": str(data.get("observed_at")),
                "source": data.get("source"), "status": "GCR makro · araştırma",
                "interpretation": meaning + " Fiyat tahminine doğrudan katsayı eklenmez.",
            })

    superlab = _sibling_source(intel, "quant_superlab_usd", now)
    if superlab:
        record, data = superlab
        market = data.get("market") or {}
        for key, field, title, meaning, unit in (
            ("nominal_treasury", "nominal_2y_pct", "ABD nominal 2 yıllık tahvil getirisi", "Kısa vadeli iskonto ve politika beklentisi bağlamı; piyasa konsensüsü değildir.", "%"),
            ("real_treasury", "real_10y_pct", "ABD reel 10 yıllık tahvil getirisi", "Reel faiz fırsat maliyeti bağlamı; yön sinyali değildir.", "%"),
            ("fx_ecb", "proxy_return_5d_pct", "ECB dört dövizli USD vekili · 5 gün", "DXY değildir. EUR, JPY, GBP ve CHF ağırlıklı çapraz kur vekilidir.", "%"),
        ):
            block = market.get(key) or {}
            value = _num(block.get(field))
            if value is None:
                continue
            rows.append({
                "factor": title, "observation": f"{value:+.3f}{unit}",
                "change": str(block.get("date") or data.get("observed_at")),
                "period": str(block.get("date") or data.get("observed_at")),
                "source": block.get("source") or data.get("source"),
                "status": "Superlab · makro bağlam",
                "interpretation": meaning + " Doğrulanmış fiyat beklentisi veya emir akışı değildir.",
            })
    derivatives = (intel.get("derivatives") or {}).get(asset) or {}
    for key, title, unit, meaning in (
        ("funding", "Perpetual fonlama oranı", "per_funding_interval",
         "Borsanın yayımladığı mevcut fonlama oranı kotasyonudur; ödeme zamanı ve aralığı borsaya bağlıdır. Tek başına yön sinyali değildir."),
        ("open_interest", "Perpetual açık pozisyon", "base_asset",
         "Açık kontrat miktarıdır. Long/short yönünü veya net spot talebi göstermez."),
    ):
        point = (derivatives.get("values") or {}).get(key) or {}
        if point.get("unit") != unit or not _fresh(point.get("timestamp"), now, 15 / 60):
            continue
        value = _num(point.get("value"))
        if value is None:
            continue
        venue = str(point.get("venue") or "unknown").upper()
        observation = f"{value * 100:+.4f}% / fonlama aralığı" if key == "funding" else f"{value:,.4f} {asset}"
        rows.append({
            "factor": f"{title} · {venue}",
            "observation": observation,
            "change": "anlık türev piyasa gözlemi",
            "period": str(point.get("timestamp")),
            "source": point.get("source"),
            "status": "Perpetual · türev",
            "interpretation": meaning + " Spot emir defteri derinliğinden ayrı değerlendirilir.",
        })

    books = (intel.get("order_books") or {}).get(asset) or {}
    for book in books.get("snapshots") or []:
        if not _fresh(book.get("timestamp"), now, 5 / 1440):
            continue
        venue = str(book.get("venue") or "unknown").upper()
        spread = _num(book.get("spread_bps"))
        if spread is not None:
            rows.append({
                "factor": f"Spot bid-ask spread · {venue}",
                "observation": f"{spread:.2f} baz puan",
                "change": "anlık alış-satış farkı",
                "period": str(book.get("timestamp")),
                "source": book.get("source"),
                "status": "Emir defteri · spot",
                "interpretation": "Tek zaman damgalı borsa gözlemi; kalıcı spread veya gerçekleşebilir işlem maliyeti değildir.",
            })
        for band in (10, 25):
            bid_depth = _num(book.get(f"bid_depth_quote_{band}bps"))
            ask_depth = _num(book.get(f"ask_depth_quote_{band}bps"))
            if bid_depth is not None and ask_depth is not None:
                rows.append({
                    "factor": f"Spot emir defteri derinliği · {venue} · ±{band} bp",
                    "observation": f"Bid {bid_depth:,.0f} / Ask {ask_depth:,.0f} USDT",
                    "change": f"orta fiyattan {band} baz puan içinde",
                    "period": str(book.get("timestamp")),
                    "source": book.get("source"),
                    "status": "Gözlenen derinlik",
                    "interpretation": "Görünen spot miktarının USDT karşılığıdır. Gizli likiditeyi, iptalleri veya gerçekleşebilir fill miktarını göstermez.",
                })
            imbalance = _num(book.get(f"imbalance_{band}bps"))
            if imbalance is not None:
                rows.append({
                    "factor": f"Spot derinlik dengesizliği · {venue} · ±{band} bp",
                    "observation": f"{imbalance * 100:+.1f}%",
                    "change": "bid derinliği eksi ask derinliği / toplam",
                    "period": str(book.get("timestamp")),
                    "source": book.get("source"),
                    "status": "Gözlenen derinlik",
                    "interpretation": "Pozitif değer bid tarafında daha fazla görünen derinliktir. Gelecek fiyat yönü veya agresif işlem akışı değildir.",
                })
        for notional in (10_000, 50_000):
            for side, label in (("buy", "alış"), ("sell", "satış")):
                impact = _num(book.get(f"{side}_impact_quote_{notional}_bps"))
                if impact is None:
                    continue
                rows.append({
                    "factor": f"Teorik spot fiyat etkisi · {venue} · {notional:,} USDT {label}",
                    "observation": f"{impact:.2f} baz puan",
                    "change": "tek snapshot üzerinde görünen seviyeler süpürülerek hesaplandı",
                    "period": str(book.get("timestamp")),
                    "source": book.get("source"),
                    "status": "Teorik piyasa etkisi",
                    "interpretation": "Komisyon öncesi, emir gönderilmeden hesaplanan anlık defter tahminidir. Emir iptali, gizli likidite, gecikme ve gerçek fill sonucu dahil değildir.",
                })
    return rows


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
    rows.extend(_sibling_factors(intel, asset, now))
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
