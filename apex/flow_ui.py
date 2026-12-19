"""Escaped presentation of measured data and uncertainty."""
from html import escape
from .dashboard import fmt,label,safe_url
from .flow_context import rank_label
def esc(x):return escape(str(x),quote=True)
def score(v):return "—" if v is None else fmt(v,0)
def cell(v,stress=False):
    tone="#9eafbf" if v is None else "#ff969e" if v>=80 or (not stress and v<=20) else "#a5dfd0"
    return f'<span style="color:{tone};font-weight:700">{esc(score(v))}</span>'
def regime_matrix(hourly,daily):
    rows=[]
    for a,h in hourly.items():
        d=daily[a]
        rows.append(f'<tr><th scope="row">{esc(a)}</th><td>{esc(label(h["regime"]))}<br>{cell(h["stress"],True)} / {cell(h["pressure"])}</td><td>{esc(label(d["regime"]))}<br>{cell(d["stress"],True)} / {cell(d["pressure"])}</td></tr>')
    return '<table class="apex-matrix" style="font-size:.85rem"><thead><tr><th>Varlık</th><th>1h<br>Stres / baskı</th><th>1d<br>Stres / baskı</th></tr></thead><tbody>'+"".join(rows)+'</tbody></table>'
def interpretation_cards(rows):
    out=[]
    for r in rows:
        link=safe_url(r.get("source"))
        source=f' · <a href="{esc(link)}" target="_blank" rel="noopener noreferrer">Kaynak ↗</a>' if link else ""
        tone="mid" if r.get("available") else "unknown"
        movement=r.get("movement","Gözlendi" if r.get("available") else "Eski / eksik")
        out.append(f'<article class="apex-event {tone}" style="grid-template-columns:minmax(0,1fr)"><div class="event-body">'
            f'<div class="event-title">{esc(r["name"])} · {esc(r["value"])}</div>'
            f'<div class="event-meta"><span class="impact-pill {tone}">{esc(movement)}</span><span>{esc(r.get("period","—"))}</span></div>'
            f'<div class="event-channel">{esc(r["comment"])}</div><div class="event-source">{source}</div></div></article>')
    return '<div class="apex-events">'+"".join(out)+'</div>'

from datetime import date
from .terminal_visuals import local_date, MONTHS, tone, LEVELS

def _combined_day_summary(days,rows,complete=False,include_news=False):
    out=[]
    for day in days:
        active=[r for r in rows if r["Gün"]==day and r["Tür"] in ("Takvim","Haber")]
        cal=[r for r in active if r["Tür"]=="Takvim"]
        levels=[r.get("Etki önceliği","Belirsiz") for r in (active if include_news else cal)]
        level=max(levels,key=lambda x:LEVELS.get(x,0)) if levels else None
        out.append({"day":day,"calendar":len(cal),"news":len(active)-len(cal),"level":level,
                    "label":level or ("Kayıt yok" if complete else "Kapsam eksik")})
    return out

def asset_calendar_matrix(days,tables,complete=False,include_news=False):
    """Two eight-day blocks so a phone never needs a 16-column viewport."""
    blocks=[]
    for start in range(0,len(days),8):
        chunk=days[start:start+8]
        header="".join(f'<th scope="col" title="{esc(local_date(d,True))}">{date.fromisoformat(d).day:02d}<small>{MONTHS[date.fromisoformat(d).month]}</small></th>' for d in chunk)
        rows=[]
        for asset,records in tables.items():
            cells=[]
            for item in _combined_day_summary(chunk,records,complete,include_news):
                level=item["level"]
                symbol={"Yüksek":"Y","Orta":"O","Dolaylı":"D","Belirsiz":"?"}.get(level,"—" if complete else "?")
                msg=f'{asset} · {local_date(item["day"],True)} · {item["label"]} · {item["calendar"]} takvim · {item["news"]} haber'
                count=f'{item["calendar"]}T/{item["news"]}H' if include_news else str(item["calendar"])
                cells.append(f'<td class="{tone(level)}" title="{esc(msg)}" aria-label="{esc(msg)}"><span>{esc(symbol)}</span><small>{esc(count)}</small></td>')
            rows.append(f'<tr><th scope="row">{esc(asset)}</th>{"".join(cells)}</tr>')
        blocks.append(f'<section class="matrix-block"><h3 class="event-date">{esc(local_date(chunk[0],True))} – {esc(local_date(chunk[-1],True))}</h3><table class="apex-matrix"><thead><tr><th>Varlık</th>{header}</tr></thead><tbody>{"".join(rows)}</tbody></table></section>')
    return '<div class="matrix-blocks">'+"".join(blocks)+'</div>'

