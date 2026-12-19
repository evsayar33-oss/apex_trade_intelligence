"""Read-only presentation helpers. Priority describes a rule-based monitoring channel,
not empirical impact, direction, probability or a trade recommendation."""
from datetime import date
from html import escape
import re
from .config import ASSETS
from .dashboard import safe_url

# Fixed, qualitative monitoring rules. No fitting, rankings by returns or weights.
# Fed transmission: https://www.federalreserve.gov/newsevents/speech/jefferson20231009a.htm
# Oil inventory channel: https://www.eia.gov/finance/markets/crudeoil/balance.php
RULES = {
    "FOMC": ("Yüksek", ("USD","NQ","XAU","SPX"), "Faiz beklentisi ve finansal koşullar"),
    "CPI": ("Yüksek", ("USD","NQ","XAU","SPX"), "Enflasyon ve faiz beklentisi"),
    "NFP": ("Yüksek", ("USD","NQ","SPX","XAU"), "İstihdam, büyüme ve faiz beklentisi"),
    "PCE": ("Yüksek", ("USD","NQ","XAU","SPX"), "Enflasyon ve faiz beklentisi"),
    "PPI": ("Orta", ("USD","NQ","SPX","XAU"), "Üretici fiyatları ve enflasyon beklentisi"),
    "GDP": ("Orta", ("USD","SPX","NQ","BRENT"), "Büyüme beklentisi ve talep"),
    "EIA_WPSR": ("Yüksek", ("BRENT",), "Petrol arzı, stoklar ve talep"),
}
LEVELS = {"Belirsiz":0,"Dolaylı":1,"Orta":2,"Yüksek":3}
MONTHS = ("","Oca","Şub","Mar","Nis","May","Haz","Tem","Ağu","Eyl","Eki","Kas","Ara")
WEEKDAYS = ("Pzt","Sal","Çar","Per","Cum","Cmt","Paz")

def family(record, kind):
    code=str(record.get("event","")).upper()
    if kind=="Takvim" and code in RULES: return code
    title=str(record.get("title","")).lower()
    publisher=str(record.get("publisher","")).upper()
    if kind=="Takvim" and code=="BEA_RELEASE" or kind=="Haber" and publisher=="BEA":
        if re.search(r"personal income and outlays|personal consumption expenditures|pce price index",title): return "PCE"
        if re.search(r"gross domestic product|\bgdp\b",title): return "GDP"
    if kind=="Haber":
        # Explicit official topic, not any headline mentioning rates or oil.
        if publisher=="FED" and re.search(r"fomc statement|federal open market committee statement|monetary policy decision",title): return "FOMC"
        if publisher=="BLS":
            for pattern,code in [(r"consumer price index","CPI"),(r"producer price index","PPI"),(r"employment situation|nonfarm payrolls?","NFP")]:
                if re.search(pattern,title): return code
        if publisher=="EIA" and re.search(r"weekly petroleum status report|crude oil inventories",title): return "EIA_WPSR"
    return None

def impact_profile(record,kind,usd,direct):
    involved=set(direct)|({"USD",*ASSETS} if usd else set())
    rule=RULES.get(family(record,kind))
    if rule:
        level,primary,reason=rule
        strong=[a for a in primary if a in involved]
        related=[a for a in ("USD",*ASSETS) if a in involved and a not in strong]
        priorities={a:level for a in strong}
        priorities.update({a:"Dolaylı" for a in related})
    else:
        reason="Açık etki gücü kuralı yok; kaynak bağlantısı, ölçüm değildir"
        strong=[];related=[a for a in ("USD",*ASSETS) if a in involved]
        priorities={a:"Belirsiz" for a in related}
    return {"Etki öncelikleri":priorities,"Öncelikli kanallar":" · ".join(strong) or "—",
            "Diğer bağlantılar":" · ".join(related) or "—","Etki gerekçesi":reason}

def local_date(value,year=False):
    dt=date.fromisoformat(value)
    return f"{dt.day:02d} {MONTHS[dt.month]}"+(f" {dt.year}" if year else "")+f" · {WEEKDAYS[dt.weekday()]}"

def day_summary(days,rows,complete=False,include_news=False):
    out=[]
    for day in days:
        active=[r for r in rows if r["Gün"]==day and r["Tür"] in ("Takvim","Haber")]
        cal=[r for r in active if r["Tür"]=="Takvim"]
        levels=[r.get("Etki önceliği","Belirsiz") for r in (active if include_news else cal)]
        level=max(levels,key=lambda x:LEVELS.get(x,0)) if levels else None
        out.append({"day":day,"calendar":len(cal),"news":len(active)-len(cal),"level":level,
                    "label":level or ("Kayıt yok" if complete else "Kapsam eksik")})
    return out

def esc(value):
    return escape(str(value),quote=True)

def tone(level):
    return {"Yüksek":"high","Orta":"mid","Dolaylı":"indirect","Belirsiz":"unknown"}.get(level,"empty")

def density_html(items, selected=None):
    panels=[]
    for i,r in enumerate(items):
        day=r["day"];dt=date.fromisoformat(day)
        panels.append(f'<article class="apex-day {tone(r["level"])}{" selected-day" if day==selected else ""}">'
                      f'<div class="day-week">{esc(WEEKDAYS[dt.weekday()])}{" · Bugün" if i==0 else ""}</div>'
                      f'<div class="day-number">{dt.day:02d} <span>{esc(MONTHS[dt.month])} {dt.year}</span></div>'
                      f'<div class="day-level">{esc(r["label"])}</div>'
                      f'<div class="day-count">{r["calendar"]} takvim · {r["news"]} haber</div></article>')
    return '<div class="apex-days">'+"".join(panels)+'</div>'

def event_html(rows):
    """Accessible day groups, with escaped untrusted headlines and source links."""
    result=[];previous=None
    for r in rows:
        if r["Tür"] not in ("Takvim","Haber"):continue
        if r["Gün"]!=previous:
            previous=r["Gün"]
            result.append(f'<h3 class="event-date">{esc(local_date(previous,True))}</h3>')
        link=safe_url(r.get("Kaynak"))
        source=f'<a href="{esc(link)}" target="_blank" rel="noopener noreferrer">Kaynağı aç ↗</a>' if link else "Kaynak yok"
        priority=r.get("Etki önceliği","Belirsiz")
        badges=[]
        for a,l in r.get("Etki öncelikleri",{}).items():
            badges.append(f'<span class="asset-chip {tone(l)}" title="{esc(l)}">{esc(a)} · {esc(l)}</span>')
        result.append(f'<article class="apex-event {tone(priority)}">'
            f'<div class="event-time"><strong>{esc(r["Saat"])}</strong><span>{esc(r["Tür"])}</span></div>'
            '<div class="event-body">'
            f'<div class="event-title">{esc(r["Olay / haber"])}</div>'
            f'<div class="event-meta"><span class="impact-pill {tone(priority)}">{esc(priority)} öncelik</span>'
            f'<span>{esc(r["Uyarı"])}</span></div>'
            f'<div class="event-channel">{esc(r.get("Etki gerekçesi","—"))}</div>'
            f'<div class="asset-chips">{"".join(badges)}</div>'
            f'<div class="event-source">{source}</div></div></article>')
    return '<div class="apex-events">'+"".join(result)+'</div>' if result else ""

CSS = """
.block-container{max-width:1320px;padding-top:1.75rem}
[data-testid="stAppViewContainer"]{background:radial-gradient(ellipse at 82% 0%,#142c36 0%,#0b1421 43%)}
.apex-brand{display:flex;align-items:center;gap:14px;margin:0 0 12px}
.apex-brandmark{display:grid;place-items:center;width:45px;height:45px;color:#0c1920;background:#62e0c2;border-radius:13px;font-size:26px;font-weight:800;flex:none}
.apex-brand-name{font-size:clamp(1.35rem,3vw,2.1rem);font-weight:770;letter-spacing:-.05em;line-height:1.12;color:#f0f7ff}
.apex-brand-detail{color:#a7becd;font-size:.81rem;margin-top:4px}
.apex-card{background:linear-gradient(145deg,#17263a,#111d2d);border-color:#2a3d50;border-radius:15px;box-shadow:0 7px 22px #050b1328}
.apex-card.asset{border-top:2px solid #38576b}
.apex-value{font-variant-numeric:tabular-nums}
.apex-days{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:7px;margin:6px 0 12px}
.apex-day{min-width:0;padding:10px 8px;border:1px solid #334455;border-top:3px solid var(--tone,#68798c);border-radius:11px;background:#132133;overflow-wrap:anywhere}
.high{--tone:#ff969e}.mid{--tone:#f1c36d}.indirect{--tone:#77b7e9}.unknown{--tone:#b4bdcb}.empty{--tone:#6f8191}
.apex-day.selected-day{outline:2px solid #62e0c2;outline-offset:1px}
.day-week{font-size:.72rem;color:#bacbdb}
.day-number{font-size:1.34rem;line-height:1.15;font-weight:760;color:#f2f7fc;letter-spacing:-.03em;margin:4px 0}
.day-number span{display:block;font-size:.7rem;letter-spacing:0;font-weight:500;color:#b1c2d4}
.day-level{font-size:.76rem;font-weight:650;color:var(--tone);margin:7px 0 3px}
.day-count{font-size:.69rem;color:#b6c8d8}
.apex-events{display:grid;gap:8px;margin:4px 0 12px}
.event-date{font-size:1rem!important;color:#c1d5e5;margin:12px 0 0;padding:0!important;letter-spacing:0}
.apex-event{display:grid;grid-template-columns:72px minmax(0,1fr);gap:14px;border:1px solid #304457;border-left:3px solid var(--tone);background:linear-gradient(120deg,#17263a,#111e2f);padding:13px;border-radius:12px;min-width:0}
.event-time{display:flex;flex-direction:column;gap:4px;border-right:1px solid #304457}
.event-time strong{font-size:1.1rem;font-variant-numeric:tabular-nums;color:#eef6ff}
.event-time span,.event-channel,.event-source{color:#a9bdcf;font-size:.8rem}
.event-title{font-size:1.02rem;line-height:1.4;font-weight:650;color:#f1f7fc;overflow-wrap:anywhere}
.event-meta{display:flex;gap:7px;flex-wrap:wrap;align-items:center;color:#b5c5d4;font-size:.77rem;margin:6px 0}
.impact-pill,.asset-chip{color:var(--tone);border:1px solid var(--tone);border-radius:7px;padding:2px 6px;font-size:.73rem;font-weight:600;white-space:nowrap}
.asset-chips{display:flex;flex-wrap:wrap;gap:5px;margin:8px 0}
.event-source a{color:#81d9d4;text-decoration:underline}
.event-body{min-width:0}
[data-testid="stExpander"]{border:1px solid #2c4052;border-radius:12px}
[data-testid="stSelectbox"] [data-baseweb="select"]{border-radius:10px}
@media(max-width:950px){.apex-days{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(max-width:600px){.apex-brandmark{width:37px;height:37px;font-size:22px}.apex-brand-detail{font-size:.72rem}.apex-days{gap:5px}.apex-day{padding:7px 5px}.day-number{font-size:1.15rem}.day-number span{font-size:.65rem}.day-week,.day-level,.day-count{font-size:.66rem}.apex-event{grid-template-columns:58px minmax(0,1fr);gap:8px;padding:10px}.event-title{font-size:.93rem}.event-time strong{font-size:1rem}.asset-chip{font-size:.67rem;padding:2px 4px}}
@media(max-width:345px){.apex-days{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""

def asset_matrix_html(days,tables,complete=False,include_news=False):
    """Two eight-day blocks so a phone never needs a 16-column viewport."""
    blocks=[]
    for start in range(0,len(days),8):
        chunk=days[start:start+8]
        header="".join(f'<th scope="col" title="{esc(local_date(d,True))}">{date.fromisoformat(d).day:02d}<small>{MONTHS[date.fromisoformat(d).month]}</small></th>' for d in chunk)
        rows=[]
        for asset,records in tables.items():
            cells=[]
            for item in day_summary(chunk,records,complete,include_news):
                level=item["level"]
                symbol={"Yüksek":"Y","Orta":"O","Dolaylı":"D","Belirsiz":"?"}.get(level,"—" if complete else "?")
                msg=f'{asset} · {local_date(item["day"],True)} · {item["label"]} · {item["calendar"]} takvim · {item["news"]} haber'
                count=f'{item["calendar"]}T/{item["news"]}H' if include_news else str(item["calendar"])
                cells.append(f'<td class="{tone(level)}" title="{esc(msg)}" aria-label="{esc(msg)}"><span>{esc(symbol)}</span><small>{esc(count)}</small></td>')
            rows.append(f'<tr><th scope="row">{esc(asset)}</th>{"".join(cells)}</tr>')
        blocks.append(f'<section class="matrix-block"><h3 class="event-date">{esc(local_date(chunk[0],True))} – {esc(local_date(chunk[-1],True))}</h3><table class="apex-matrix"><thead><tr><th>Varlık</th>{header}</tr></thead><tbody>{"".join(rows)}</tbody></table></section>')
    return '<div class="matrix-blocks">'+"".join(blocks)+'</div>'

CSS += """
.matrix-blocks{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.matrix-block{min-width:0;background:#111e2f;border:1px solid #2a3d50;border-radius:12px;padding:8px}
.matrix-block .event-date{font-size:.82rem!important;margin:0 0 7px}
.apex-matrix{width:100%;table-layout:fixed;border-collapse:separate!important;border-spacing:3px!important;font-size:.75rem}
.apex-matrix th,.apex-matrix td{padding:4px 1px!important;text-align:center;border:0!important;line-height:1.2}
.apex-matrix th:first-child{width:47px;text-align:left;color:#c5d5e4}
.apex-matrix th small,.apex-matrix td small{display:block;font-size:.63rem;font-weight:400;color:#b9c9d7}
.apex-matrix td{color:var(--tone);background:#1b2b3d;border:1px solid #354759!important;border-top:2px solid var(--tone)!important;border-radius:5px;font-weight:750}
@media(max-width:950px){.matrix-blocks{grid-template-columns:1fr}}
@media(max-width:600px){.matrix-block{padding:4px}.apex-matrix{border-spacing:2px!important;font-size:.67rem}.apex-matrix th:first-child{width:38px}.apex-matrix th small,.apex-matrix td small{font-size:.58rem}}
"""
