"""Fresh crypto spot order-book observations from public OKX and Bybit APIs.

Only spot books are measured. No contract multiplier is inferred, and depth is
quote-notional visible within a fixed distance from the observed mid-price.
"""
import math
from urllib.parse import urlencode

import pandas as pd

from .config import ASSETS
from .data import Unavailable


MAX_BOOK_AGE_SECONDS = 90
DEPTH_BANDS_BPS = (10, 25)


def _levels(raw, reverse=False):
    if not isinstance(raw, list) or not raw:
        raise Unavailable("empty order book side")
    result = []
    for row in raw:
        if not isinstance(row, (list, tuple)) or len(row) < 2:
            continue
        try:
            price, quantity = float(row[0]), float(row[1])
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(price) and math.isfinite(quantity)) or price <= 0 or quantity < 0:
            continue
        result.append((price, quantity))
    if not result:
        raise Unavailable("invalid order book levels")
    return sorted(result, key=lambda x: x[0], reverse=reverse)


def _sweep_vwap(levels, base_quantity):
    remaining = float(base_quantity)
    gross_quote = 0.0
    filled = 0.0
    for price, quantity in levels:
        take = min(remaining, quantity)
        if take <= 0:
            continue
        gross_quote += take * price
        filled += take
        remaining -= take
        if remaining <= max(1e-12, base_quantity * 1e-10):
            return gross_quote / filled
    return None


def measure_book(asset, venue, instrument, asks, bids, exchange_timestamp, now, source):
    """Validate a timestamped spot snapshot and calculate spread/depth diagnostics."""
    try:
        stamp = pd.to_datetime(int(exchange_timestamp), unit="ms", utc=True)
    except (TypeError, ValueError, OverflowError) as error:
        raise Unavailable("invalid exchange order book timestamp") from error
    age = (now - stamp).total_seconds()
    if not -10 <= age <= MAX_BOOK_AGE_SECONDS:
        raise Unavailable("stale or future-dated order book")
    ask_levels = _levels(asks)
    bid_levels = _levels(bids, reverse=True)
    best_ask, best_bid = ask_levels[0][0], bid_levels[0][0]
    if best_ask <= best_bid:
        raise Unavailable("crossed or locked order book")
    mid = (best_ask + best_bid) / 2
    result = {
        "asset": asset,
        "venue": venue,
        "market_type": "spot",
        "instrument": instrument,
        "timestamp": stamp.isoformat(),
        "retrieved_at": now.isoformat(),
        "age_seconds": round(age, 3),
        "best_bid": best_bid,
        "best_ask": best_ask,
        "mid": mid,
        "spread_bps": (best_ask - best_bid) / mid * 10000,
        "levels_bid": len(bid_levels),
        "levels_ask": len(ask_levels),
        "quote_currency": "USDT",
        "source": source,
        "basis": "PUBLIC_SPOT_ORDER_BOOK_SNAPSHOT_NOT_EXECUTABLE_FILL",
    }
    for notional in (10_000, 50_000):
        target_base = notional / mid
        buy_vwap = _sweep_vwap(ask_levels, target_base)
        sell_vwap = _sweep_vwap(bid_levels, target_base)
        result[f"buy_impact_quote_{notional}_bps"] = (
            (buy_vwap / mid - 1) * 10000 if buy_vwap is not None else None
        )
        result[f"sell_impact_quote_{notional}_bps"] = (
            (1 - sell_vwap / mid) * 10000 if sell_vwap is not None else None
        )
    for band in DEPTH_BANDS_BPS:
        bid_limit = mid * (1 - band / 10000)
        ask_limit = mid * (1 + band / 10000)
        bid_depth = sum(price * quantity for price, quantity in bid_levels if price >= bid_limit)
        ask_depth = sum(price * quantity for price, quantity in ask_levels if price <= ask_limit)
        total = bid_depth + ask_depth
        result[f"bid_depth_quote_{band}bps"] = bid_depth
        result[f"ask_depth_quote_{band}bps"] = ask_depth
        result[f"imbalance_{band}bps"] = (bid_depth - ask_depth) / total if total > 0 else None
    return result


def _okx(asset, budget, now):
    instrument = asset + "-USDT"
    url = "https://www.okx.com/api/v5/market/books?" + urlencode({"instId": instrument, "sz": 50})
    response = budget.json(url)
    if response.get("code") != "0" or len(response.get("data") or []) != 1:
        raise Unavailable("OKX order book response identity/schema")
    book = response["data"][0]
    return measure_book(asset, "okx", instrument, book.get("asks"), book.get("bids"),
                        book.get("ts"), now, url)


def _bybit(asset, budget, now):
    instrument = ASSETS[asset].native
    url = "https://api.bybit.com/v5/market/orderbook?" + urlencode({
        "category": "spot", "symbol": instrument, "limit": 50})
    response = budget.json(url)
    if response.get("retCode") != 0:
        raise Unavailable("Bybit order book response status")
    book = response.get("result") or {}
    if book.get("s") != instrument:
        raise Unavailable("Bybit order book instrument mismatch")
    return measure_book(asset, "bybit", instrument, book.get("a"), book.get("b"),
                        book.get("ts"), now, url)


def _gate(asset, budget, now):
    instrument = asset + "_USDT"
    url = "https://api.gateio.ws/api/v4/spot/order_book?" + urlencode({
        "currency_pair": instrument, "limit": 50,
    })
    book = budget.json(url)
    if not isinstance(book, dict) or book.get("current") is None or book.get("update") is None:
        raise Unavailable("Gate.io order book response schema")
    return measure_book(asset, "gate", instrument, book.get("asks"), book.get("bids"),
                        book.get("update"), now, url)


def collect_order_books(budget, now):
    """Collect up to three independent spot venue snapshots without aggregation."""
    output = {}
    for asset in ("BTC", "ETH"):
        books, errors = [], {}
        for venue, adapter in (("okx", _okx), ("bybit", _bybit), ("gate", _gate)):
            try:
                books.append(adapter(asset, budget, now))
            except (Unavailable, ValueError, TypeError, KeyError, IndexError, RuntimeError) as error:
                errors[venue] = str(error)
        output[asset] = {
            "status": "OBSERVED" if len(books) >= 2 else "PARTIAL" if books else "UNAVAILABLE",
            "observed_at": now.isoformat(),
            "venues_observed": len(books),
            "snapshots": books,
            "errors": errors,
        }
    return output
