"""Presentation of dated evidence; never infer importance or provider health."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from .dashboard import timestamp, safe_url

def event_rows(events,news,zone,reference=None):
    ref=(reference or datetime.now(timezone.utc)).astimezone(ZoneInfo(zone))
    result=[]
    for kind,records,key in (("Takvim",events,"release_at"),("Haber",news,"published_at")):
        for x in records:
            dt=timestamp(x.get(key));local=dt.astimezone(ZoneInfo(zone)) if dt else None
            delta=(dt-ref.astimezone(timezone.utc)).total_seconds() if dt else None
            if kind=="Haber": alert="Yayımlandı" if delta is not None and delta<=0 else "Saat belirsiz"
            elif delta is None: alert="Saat belirsiz"
            elif abs(delta)<=3600: alert="⚠ ±1 saat"
            elif delta<0: alert="Geçti"
            elif local.date()==ref.date(): alert="Bugün"
            else: alert="Yaklaşan"
            if kind=="Takvim" and "EXPECTED" in str(x.get("basis","")): alert+=" · teyit gerekli"
            result.append({"Gün":local.strftime("%Y-%m-%d") if local else "Bilinmiyor",
                           "Saat":local.strftime("%H:%M") if local else "—","Tür":kind,"Uyarı":alert,
                           "Varlık":" · ".join(x.get("assets",[])) or "—",
                           "Olay / haber":x.get("title") or x.get("event") or "—","Kaynak":safe_url(x.get("source"))})
    return sorted(result,key=lambda r:(r["Gün"],r["Saat"],r["Tür"]))

def evidence_errors(data,research,archive,ops,read_errors):
    found=[]
    def add(source,message):
        if message: found.append({"Bileşen":source,"Kanıt":str(message)[:500]})
    for k,v in read_errors.items(): add(k,v)
    for k,v in (data.get("intelligence",{}).get("errors") or {}).items(): add("Makro / "+k,v)
    for a in data.get("assets",[]):
        name=a.get("asset","—")
        for e in a.get("data",{}).get("errors",[]): add(name+" / sağlayıcı",e)
        if a.get("decision",{}).get("status")=="DATA_UNAVAILABLE": add(name+" / piyasa",a.get("decision",{}).get("blockers"))
    for name,v in ops.get("modes",{}).items():
        if v.get("status") not in ("OBSERVED","SUCCESS"): add("Operasyon / "+name,v.get("status"))
        detail=v.get("detail",{})
        if isinstance(detail,dict):
            if detail.get("error"): add("Operasyon / "+name,detail["error"])
            if detail.get("missing"): add("Operasyon / "+name+" eksik kapsam",detail["missing"])
    for key,cell in research.get("cells",{}).items():
        for err in cell.get("data",{}).get("errors",[]): add("Araştırma kaynağı / "+key,err)
    for item in research.get("outcomes",[]):
        if item.get("status") not in ("MEASURED","OBSERVED","SUCCESS"): add("Araştırma / "+str(item.get("asset"))+" "+str(item.get("frame")),item.get("error") or item.get("status"))
    if archive.get("status") not in (None,"OBSERVED","SUCCESS","MEASURED"): add("Arşiv / "+str(archive.get("key","—")),archive.get("error") or archive.get("status"))
    for key in ("calendar","consensus","flow","chain","derivatives","official","etf_flows","positioning","order_books","sibling_sources"):
        val=data.get("intelligence",{}).get(key,{})
        if isinstance(val,dict):
            if val.get("status") in ("PARTIAL","UNAVAILABLE","UNVERIFIED"): add(key,val.get("status"))
            if val.get("errors"): add(key,val["errors"])
            for sub,item in val.items():
                if isinstance(item,dict):
                    if item.get("errors"): add(key+" / "+sub,item["errors"])
                    if item.get("status") in ("PARTIAL","UNAVAILABLE","UNVERIFIED","UNAVAILABLE_OR_INVALID","STALE_CACHE"): add(key+" / "+sub,item.get("reason") or item["status"])
    order_books = data.get("intelligence",{}).get("order_books",{})
    for asset, book in order_books.items():
        if not isinstance(book, dict):
            continue
        for venue, error in (book.get("errors") or {}).items():
            add(str(asset) + " spot order book / " + str(venue), error)
    sibling_sources = data.get("intelligence",{}).get("sibling_sources",{}).get("sources",{})
    for name,source in sibling_sources.items():
        if isinstance(source,dict) and source.get("status") in ("UNAVAILABLE","STALE_CACHE"):
            add("Harici repo / "+name,source.get("error") or source.get("status"))
    return list({(x["Bileşen"],x["Kanıt"]):x for x in found}.values())

# These are context routes, not measured sensitivities or directional signals.
USD_CHANNELS={
    "BTC":"USD / likidite ve risk iştahı",
    "ETH":"USD / likidite ve risk iştahı",
    "NQ":"USD / faiz ve iskonto oranı",
    "SPX":"USD / faiz ve büyüme beklentisi",
    "BRENT":"USD / dolar fiyatlaması ve talep (dolaylı)",
    "XAU":"USD / reel faiz ve dolar fiyatlaması",
    "XAG":"USD / reel faiz ve sanayi talebi",
}

def classify_event(record,kind):
    """Use structured tags and conservative topic routing; ALL alone is not USD evidence."""
    import re
    from .config import ASSETS
    tags=set(record.get("assets") or [])
    direct=tags.intersection(ASSETS)
    code=str(record.get("event","")).upper()
    title=str(record.get("title",""))
    publisher=str(record.get("publisher","")).upper()
    usd="USD" in tags
    if kind=="Takvim":
        usd=usd or code in {"CPI","NFP","PPI","JOLTS","US_RETAIL_SALES","PCE","GDP","FOMC","BEA_RELEASE"}
        if code=="EIA_WPSR": direct.add("BRENT")
    else:
        # Official US macro headlines, not arbitrary mentions of dollars or bank enforcement.
        macro=r"\b(fomc|federal open market committee|monetary policy|economic projections|discount rate meetings|federal funds rate|consumer price index|producer price index|employment situation|nonfarm payrolls?|gross domestic product|personal income and outlays|personal consumption expenditures|pce price index|major economic indicators)\b"
        if publisher in {"FED","BLS","BEA","TREASURY"} and re.search(macro,title,re.I):
            usd=True
        if publisher=="EIA" and re.search(r"\b(crude oil|petroleum|brent|diesel|refiner(?:y|ies)|oil imports?|oil exports?)\b",title,re.I):
            direct.add("BRENT")
    return usd,direct

def calendar_tables(events,news,zone,reference=None):
    """Compatibility entry point; the UI imports the versioned projection directly."""
    from .calendar_projection import calendar_tables as project
    return project(events,news,zone,reference)

def calendar_counts(days,tables):
    """Known scheduled events only; zero is not a low-risk classification."""
    return [[sum(r["Gün"]==day and r["Tür"]=="Takvim" for r in tables[key])
             for day in days] for key in tables]
