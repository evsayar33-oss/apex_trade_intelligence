"""Presentation-only helpers. No market decisions or acceptance gates."""
from datetime import datetime, timezone
from html import escape
from math import isfinite
from urllib.parse import urlparse
from .config import ASSETS, FRAMES

ASSET_NAMES = {"BTC":"Bitcoin","ETH":"Ethereum","NQ":"Nasdaq 100","SPX":"S&P 500","BRENT":"Brent petrol","XAU":"Altın","XAG":"Gümüş"}
LABELS = {
    "WAIT":"Bekle", "MANUAL_REVIEW":"Manuel inceleme", "DATA_UNAVAILABLE":"Veri yok",
    "UNAVAILABLE":"Veri yok", "PARTIAL":"Eksik kapsam", "OBSERVED":"Gözlendi",
    "VERIFIED":"Doğrulandı", "UNVERIFIED":"Doğrulanmadı", "MEASURED":"Ölçüldü",
    "WATCH":"İzlemede", "PENDING":"Beklemede", "PENDING_INDEPENDENT_EVIDENCE":"Bağımsız kanıt bekleniyor",
    "NO_LOCKED_CANDIDATE":"Dondurulmuş aday yok", "REFERENCE_SESSION_OR_CLOCK_UNVERIFIED":"Referans seansı / zaman damgası doğrulanmadı",
    "DELAYED_OR_NON_EXECUTABLE_REFERENCE":"Gecikmeli veya işleme uygun olmayan referans",
    "REGIME_RISK_OR_UNKNOWN":"Riskli veya bilinmeyen rejim", "EVENT_CALENDAR_UNVERIFIED":"Olay takvimi doğrulanmadı",
    "NO_INDEPENDENT_ACCEPTANCE":"Bağımsız onay yok", "NO_CURRENT_SETUP":"Güncel kurulum yok",
    "STALE":"Eski veri", "SPOT_SHORT_NOT_EXECUTABLE":"Spot kısa pozisyon uygulanamaz",
    "trend":"Trend", "calm":"Sakin", "range":"Yatay", "stress":"Stres", "unknown":"Bilinmiyor",
    "LONG":"Uzun", "SHORT":"Kısa", "shadow":"Gölge test", "paper":"Kağıt test",
    "WITHIN_USER_BUDGET":"Bütçe içinde", "OVER_BUDGET":"Bütçe aşıldı",
}
FRAMES_ORDER = tuple(FRAMES)

def label(value):
    return LABELS.get(str(value), str(value) if value is not None else "—")

def number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value) else None

def fmt(value, digits=2):
    n = number(value)
    return f"{n:,.{digits}f}" if n is not None else "—"

def fraction(value, digits=2, signed=False):
    n = number(value)
    return f"{n*100:{'+' if signed else ''}.{digits}f}%" if n is not None else "—"

def timestamp(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None

def age_minutes(value, now=None):
    dt = timestamp(value)
    if dt is None: return None
    age = ((now or datetime.now(timezone.utc))-dt).total_seconds()/60
    return age if age >= 0 else None

def stamp(value):
    dt = timestamp(value)
    return dt.strftime("%d.%m.%Y %H:%M UTC") if dt else "—"

def safe_url(value):
    try:
        u=urlparse(str(value))
        return str(value) if u.scheme=="https" and u.hostname and not u.username and not u.password else None
    except ValueError:
        return None

def status_for(row, fresh):
    if not fresh: return "Eski / eksik gözlem", "warn"
    decision=row.get("decision") or {}
    s=decision.get("status")
    if s=="MANUAL_REVIEW" and decision.get("signal_permission") is True:
        return "Manuel inceleme", "amber"
    if s=="WAIT": return "Bekle", "amber"
    return label(s) if s else "Veri bekleniyor", "muted"

def measured_pairs(cells):
    """Deduplicate by target asset/frame, not provider or proxy."""
    pairs={}
    for key, cell in cells.items():
        parts=key.split("|")
        if len(parts)!=4 or parts[0] not in ASSETS or parts[-1] not in FRAMES: continue
        a, frame=parts[0],parts[-1]
        pairs.setdefault((a,frame),[]).append((key,cell))
    return pairs

def coverage_matrix(cells):
    pairs=measured_pairs(cells)
    return [[2 if any((number(c.get("measured")) or 0)>0 for _,c in pairs.get((a,f),[]))
             else 1 if (a,f) in pairs else 0 for f in FRAMES_ORDER] for a in ASSETS]

def card_html(kicker, value, detail="", tone="neutral"):
    tone=tone if tone in {"neutral","positive","negative","amber","warn","muted"} else "neutral"
    return (f'<article class="apex-card"><div class="apex-kicker">{escape(str(kicker))}</div>'
            f'<div class="apex-value {tone}">{escape(str(value))}</div>'
            f'<div class="apex-detail">{escape(str(detail))}</div></article>')

def asset_card(a,row,fresh):
    ctx=row.get("context") or {}; d=row.get("data") or {}; status,tone=status_for(row,fresh)
    pct=number(ctx.get("return_5_bars"))
    color="muted" if not fresh or pct is None else "positive" if pct>=0 else "negative"
    instrument=d.get("instrument") or "—"
    identity=f"{instrument} · {d.get('provider') or 'Kaynak yok'}"
    return (f'<article class="apex-card asset"><div class="apex-asset-head"><strong>{escape(a)}</strong>'
            f'<span class="apex-pill {tone}">{escape(status)}</span></div>'
            f'<div class="apex-detail">{escape(ASSET_NAMES[a])}</div>'
            f'<div class="apex-value">{escape(fmt(ctx.get("reference_price")))}</div>'
            f'<div class="{color} apex-change">{escape(fraction(pct,signed=True))} <small>5 mum · {escape(str(d.get("frame") or "—"))}</small></div>'
            f'<div class="apex-detail">{escape(label(ctx.get("regime")))} · {escape(identity)}</div></article>')
