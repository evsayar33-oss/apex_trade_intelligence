"""Read-only, cached evidence adapters for sibling research repositories.

Every imported value keeps its publisher date and research-only scope. These
feeds are context, not an asset-price direction model or executable liquidity.
"""
from pathlib import Path
import math

import pandas as pd

from .state import read, atomic

ROTATION_URL = "https://raw.githubusercontent.com/evsayar33-oss/global_capital_radar/main/history/rotation/latest.json"
USD_FISCAL_URL = "https://raw.githubusercontent.com/evsayar33-oss/global_capital_radar/main/history/usd_fiscal_stablecoin/latest.json"
SUPERLAB_USD_URL = "https://raw.githubusercontent.com/evsayar33-oss/quant_superlab/main/decisions/usd/latest.json"

CACHE_TTL_HOURS = 6
MAX_SOURCE_AGE_HOURS = 72
PROXY_MAP = {
    "BTC": "IBIT", "ETH": "ETHA", "NQ": "QQQ", "SPX": "SPY",
    "BRENT": "USO", "XAU": "GLD", "XAG": "SLV",
}
HORIZON_LABELS = {"1H": "1 hafta", "1A": "1 ay", "3A": "3 ay", "1Y": "1 yıl"}


def _stamp(value):
    try:
        stamp = pd.Timestamp(value)
        if stamp.tzinfo is None:
            return None
        return stamp.tz_convert("UTC")
    except (TypeError, ValueError):
        return None


def _fresh(value, now, hours=MAX_SOURCE_AGE_HOURS):
    stamp = _stamp(value)
    if stamp is None:
        return False
    age = (now - stamp).total_seconds() / 3600
    return 0 <= age <= hours


def _num(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def normalize_rotation(document, now):
    """Keep only fresh, selected proxy observations and their measured horizons."""
    if document.get("schema_version") != 5:
        raise ValueError("Global Capital Radar rotation schema mismatch")
    observed = document.get("seen_at")
    if not _fresh(observed, now):
        raise ValueError("Global Capital Radar rotation is stale or has no timezone")
    book = (document.get("continuity") or {}).get("assets") or document.get("assets") or {}
    assets = {}
    for asset, proxy in PROXY_MAP.items():
        node = book.get(proxy) or {}
        selected = node.get("selected") or node
        if selected.get("stale") is True:
            continue
        if selected.get("status") not in ("OBSERVED", "ALTERNATIVE_OBSERVED"):
            continue
        flow_date = selected.get("flow_asof")
        if not _fresh(str(flow_date) + "T00:00:00Z", now, 24 * 5):
            continue
        horizons = {}
        for key, label in HORIZON_LABELS.items():
            raw = (selected.get("horizons") or {}).get(key) or {}
            amount = _num(raw.get("net_usd_m"))
            if amount is None:
                continue
            horizons[key] = {
                "label": label,
                "net_usd_m": amount,
                "strength": raw.get("strength"),
                "magnitude_percentile": _num(raw.get("magnitude_percentile")),
                "reference_count": int(raw.get("reference_count") or 0),
                "flow_aum_pct": _num(raw.get("flow_aum_pct")),
                "directional_pressure_pct": _num(raw.get("directional_pressure_pct")),
                "provider": raw.get("provider") or selected.get("provider"),
                "flow_asof": flow_date,
                "basis": raw.get("basis") or selected.get("action") or "PUBLISHER_DERIVED_ETF_FLOW",
            }
        if horizons:
            assets[asset] = {"proxy": proxy, "status": selected.get("status"),
                             "provider": selected.get("provider"),
                             "flow_asof": flow_date, "horizons": horizons}
    return {
        "status": "OBSERVED" if assets else "PARTIAL",
        "observed_at": observed,
        "schema_version": document.get("schema_version"),
        "assets": assets,
        "research_only": True,
        "direction_authorized": False,
        "source": ROTATION_URL,
        "basis": "ETF_PROXY_FLOWS_NOT_TOTAL_SPOT_OR_FUTURES_MARKET_FLOW",
    }


def normalize_usd_fiscal(document, now):
    observed = document.get("observed_at")
    if document.get("schema") != "GCR.usd-fiscal-stablecoin.v1" or not _fresh(observed, now):
        raise ValueError("Global Capital Radar USD fiscal snapshot is stale or schema mismatch")
    feature_keys = (
        "flow_7d_pct", "flow_30d_pct", "flow_90d_pct", "net_liquidity_28d_pct",
        "real_yield_10y", "real_yield_change_7d", "term_spread_change_7d",
        "public_debt_growth_30d_pct", "public_debt_real_growth_yoy_approx_pct",
        "usd_domestic_purchasing_power_yoy_pct",
    )
    features = {key: _num((document.get("features") or {}).get(key))
                for key in feature_keys}
    features = {key: value for key, value in features.items() if value is not None}
    return {
        "status": "OBSERVED" if features else "PARTIAL",
        "observed_at": observed,
        "schema": document.get("schema"),
        "features": features,
        "missing": document.get("missing") or [],
        "historical_vintage_verified": bool(document.get("historical_vintage_verified")),
        "research_only": bool(document.get("research_only", True)),
        "paper_approved": bool(document.get("paper_approved", False)),
        "direction_authorized": False,
        "sha256": document.get("sha256"),
        "source_errors": document.get("source_errors") or {},
        "source": USD_FISCAL_URL,
        "basis": "CURRENT_VINTAGE_MACRO_LIQUIDITY_PROXY_NOT_EXCHANGE_ORDER_BOOK_DEPTH",
    }


def normalize_superlab_usd(document, now):
    observed = document.get("generated_utc")
    if not str(document.get("schema_version") or "").startswith("USD_MACRO_") or not _fresh(observed, now):
        raise ValueError("Quant Superlab USD snapshot is stale or schema mismatch")
    market = document.get("market") or {}
    selected = {}
    for key in ("nominal_treasury", "real_treasury", "fx_ecb", "nyfed_sofr"):
        block = market.get(key)
        if not isinstance(block, dict):
            continue
        selected[key] = {
            field: block.get(field) for field in (
                "date", "nominal_2y_pct", "nominal_2y_5d_change_bp",
                "nominal_10y_pct", "nominal_10y_5d_change_bp",
                "real_10y_pct", "real_10y_5d_change_bp",
                "proxy_return_5d_pct", "proxy_return_20d_pct",
                "sofr_pct", "label", "source",
            ) if block.get(field) is not None
        }
    return {
        "status": document.get("status") or "PARTIAL",
        "observed_at": observed,
        "schema_version": document.get("schema_version"),
        "market": selected,
        "expectation_coverage": document.get("expectation_coverage") or {},
        "trade_authorization": bool(document.get("trade_authorization", False)),
        "approved_alpha": bool(document.get("approved_alpha", False)),
        "recent_events": [
            {key: item.get(key) for key in (
                "category", "headline", "published_utc", "first_seen_utc",
                "timestamp_quality", "url",
            ) if item.get(key) is not None}
            for item in (document.get("recent_events") or [])[:8]
            if isinstance(item, dict)
        ],
        "limitations": (document.get("limitations") or [])[:8],
        "source": SUPERLAB_USD_URL,
        "basis": "MACRO_CONTEXT_NOT_INTRADAY_MARKET_CONSENSUS_OR_VALIDATED_ALPHA",
    }


def _fetch_cached(cache, key, url, normalizer, budget, now):
    previous = cache.get(key) or {}
    cached_data = previous.get("data")
    attempted = _stamp(previous.get("last_attempt_at"))
    if attempted is not None:
        retry_age = (now - attempted).total_seconds() / 3600
        if 0 <= retry_age < 1:
            if isinstance(cached_data, dict) and _fresh(cached_data.get("observed_at"), now):
                return {"status": "STALE_CACHE", "fetched_at": previous.get("fetched_at"),
                        "source": url, "data": cached_data,
                        "error": previous.get("last_error", "source refresh deferred")}
            return {"status": "UNAVAILABLE", "fetched_at": None, "source": url,
                    "data": None, "error": previous.get("last_error", "source retry cooldown")}
    fetched = _stamp(previous.get("fetched_at"))
    if fetched is not None and 0 <= (now - fetched).total_seconds():
        age_hours = (now - fetched).total_seconds() / 3600
        if age_hours <= CACHE_TTL_HOURS and isinstance(cached_data, dict):
            if _fresh(cached_data.get("observed_at"), now):
                return {"status": "CACHED", "fetched_at": previous["fetched_at"],
                        "source": url, "data": cached_data}
    try:
        document = budget.json(url)
        data = normalizer(document, now)
        record = {"fetched_at": now.isoformat(), "data": data}
        cache[key] = record
        return {"status": data.get("status", "OBSERVED"),
                "fetched_at": record["fetched_at"], "source": url, "data": data}
    except (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError) as error:
        failed = dict(previous)
        failed["last_attempt_at"] = now.isoformat()
        failed["last_error"] = str(error)
        cache[key] = failed
        if isinstance(cached_data, dict) and _fresh(cached_data.get("observed_at"), now):
            return {"status": "STALE_CACHE", "fetched_at": previous.get("fetched_at"),
                    "source": url, "data": cached_data, "error": str(error)}
        return {"status": "UNAVAILABLE", "fetched_at": None, "source": url,
                "data": None, "error": str(error)}


def collect(root, budget, now):
    """Load three whitelisted sibling feeds with a durable six-hour cache."""
    root = Path(root)
    path = root / "sibling_sources_cache.json"
    try:
        cache = read(path, {"schema": 1, "sources": {}})
    except (OSError, ValueError, TypeError):
        cache = {"schema": 1, "sources": {}}
    cache.setdefault("sources", {})
    sources = cache["sources"]
    result = {
        "observed_at": now.isoformat(),
        "research_only": True,
        "direction_authorized": False,
        "sources": {
            "global_capital_rotation": _fetch_cached(
                sources, "global_capital_rotation", ROTATION_URL, normalize_rotation, budget, now),
            "global_capital_usd": _fetch_cached(
                sources, "global_capital_usd", USD_FISCAL_URL, normalize_usd_fiscal, budget, now),
            "quant_superlab_usd": _fetch_cached(
                sources, "quant_superlab_usd", SUPERLAB_USD_URL, normalize_superlab_usd, budget, now),
        },
    }
    atomic(path, cache, limit=256 * 1024)
    return result
