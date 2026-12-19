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
