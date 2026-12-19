import unittest

import pandas as pd

from apex.liquidity import measure_book, collect_order_books
from apex.asset_intelligence import asset_factors
from apex.data import Unavailable


class FakeBudget:
    def __init__(self, now):
        self.now = now
        self.calls = []

    def json(self, url):
        self.calls.append(url)
        stamp = str(int(self.now.timestamp() * 1000))
        if "okx.com" in url:
            return {"code": "0", "data": [{
                "ts": stamp,
                "asks": [["100.1", "10", "0", "1"], ["100.2", "15", "0", "2"]],
                "bids": [["99.9", "10", "0", "1"], ["99.8", "15", "0", "2"]],
            }]}
        if "bybit.com" in url:
            symbol = "ETHUSDT" if "ETHUSDT" in url else "BTCUSDT"
            return {"retCode": 0, "result": {
                "s": symbol, "ts": int(self.now.timestamp() * 1000),
                "a": [["100.1", "10"], ["100.2", "15"]],
                "b": [["99.9", "10"], ["99.8", "15"]],
            }}
        if "gateio.ws" in url:
            return {
                "current": int(self.now.timestamp() * 1000),
                "update": int(self.now.timestamp() * 1000),
                "asks": [["100.1", "10"], ["100.2", "15"]],
                "bids": [["99.9", "10"], ["99.8", "15"]],
            }
        raise RuntimeError("unexpected URL")


class LiquidityTests(unittest.TestCase):
    def setUp(self):
        self.now = pd.Timestamp("2026-12-19T12:00:00Z")
        self.asks = [["100.1", "10"], ["100.2", "15"]]
        self.bids = [["99.9", "10"], ["99.8", "15"]]

    def test_quote_sized_impact_requires_visible_depth(self):
        deep_asks = [["100.1", "100"], ["100.2", "100"]]
        deep_bids = [["99.9", "100"], ["99.8", "100"]]
        result = measure_book(
            "BTC", "okx", "BTC-USDT", deep_asks, deep_bids,
            int(self.now.timestamp() * 1000), self.now, "https://example.com/book",
        )
        self.assertAlmostEqual(result["buy_impact_quote_10000_bps"], 10.0)
        self.assertAlmostEqual(result["sell_impact_quote_10000_bps"], 10.0)
        self.assertIsNone(result["buy_impact_quote_50000_bps"])
        self.assertIsNone(result["sell_impact_quote_50000_bps"])

    def test_spread_depth_and_imbalance_are_quote_notional(self):
        result = measure_book(
            "BTC", "okx", "BTC-USDT", self.asks, self.bids,
            int(self.now.timestamp() * 1000), self.now, "https://example.com/book",
        )
        self.assertAlmostEqual(result["spread_bps"], 20.0)
        self.assertAlmostEqual(result["bid_depth_quote_10bps"], 999.0)
        self.assertAlmostEqual(result["ask_depth_quote_10bps"], 1001.0)
        self.assertAlmostEqual(result["imbalance_10bps"], -0.001)

    def test_stale_and_crossed_books_fail_closed(self):
        stale = int((self.now - pd.Timedelta(minutes=5)).timestamp() * 1000)
        with self.assertRaises(Unavailable):
            measure_book("BTC", "okx", "BTC-USDT", self.asks, self.bids,
                         stale, self.now, "https://example.com/book")
        with self.assertRaises(Unavailable):
            measure_book("BTC", "okx", "BTC-USDT",
                         [["99.8", "10"]], [["99.9", "10"]],
                         int(self.now.timestamp() * 1000), self.now, "https://example.com/book")

    def test_two_venue_spot_snapshots_are_kept_separate(self):
        budget = FakeBudget(self.now)
        out = collect_order_books(budget, self.now)
        self.assertEqual(out["BTC"]["status"], "OBSERVED")
        self.assertEqual(out["BTC"]["venues_observed"], 2)
        self.assertEqual({x["venue"] for x in out["BTC"]["snapshots"]}, {"okx", "bybit"})
        self.assertEqual(len(budget.calls), 6)
        self.assertEqual(out["BTC"]["status"], "OBSERVED")
        self.assertEqual(out["BTC"]["venues_observed"], 3)
        self.assertEqual({x["venue"] for x in out["BTC"]["snapshots"]}, {"okx", "bybit", "gate"})
        self.assertEqual(out["ETH"]["status"], "OBSERVED")
        self.assertEqual(out["ETH"]["venues_observed"], 3)

    def test_asset_factors_keep_derivatives_separate_from_spot_liquidity(self):
        stamp = self.now.isoformat()
        intel = {"derivatives": {"BTC": {"values": {
            "funding": {"value": 0.0001, "unit": "per_funding_interval",
                        "timestamp": stamp, "venue": "binance",
                        "source": "https://example.com/funding"},
            "open_interest": {"value": 123.0, "unit": "base_asset",
                              "timestamp": stamp, "venue": "okx",
                              "source": "https://example.com/oi"},
        }}}}
        rows = asset_factors(intel, "BTC", self.now)
        funding = next(row for row in rows if row["factor"].startswith("Perpetual fonlama"))
        oi = next(row for row in rows if row["factor"].startswith("Perpetual açık"))
        self.assertIn("0.0100%", funding["observation"])
        self.assertEqual(funding["status"], "Perpetual · türev")
        self.assertIn("123.0000 BTC", oi["observation"])
        self.assertIn("long/short yönünü", oi["interpretation"].casefold())

    def test_asset_factors_expose_fresh_book_evidence_only(self):
        book = measure_book(
            "BTC", "okx", "BTC-USDT", self.asks, self.bids,
            int(self.now.timestamp() * 1000), self.now, "https://example.com/book",
        )
        intel = {"order_books": {"BTC": {"snapshots": [book]}}}
        rows = asset_factors(intel, "BTC", self.now)
        names = [row["factor"] for row in rows]
        self.assertIn("Spot bid-ask spread · OKX", names)
        self.assertIn("Spot emir defteri derinliği · OKX · ±10 bp", names)


if __name__ == "__main__":
    unittest.main()
