import tempfile
import unittest
from pathlib import Path

import pandas as pd

from apex.cross_repo import (
    collect, normalize_rotation, normalize_usd_fiscal, normalize_superlab_usd,
)
from apex.asset_intelligence import asset_factors


class FakeBudget:
    def __init__(self, documents):
        self.documents = documents
        self.calls = []

    def json(self, url):
        self.calls.append(url)
        for key, document in self.documents.items():
            if key in url:
                return document
        raise RuntimeError("unexpected URL")


class CrossRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.now = pd.Timestamp("2026-12-19T12:00:00Z")
        self.rotation = {
            "schema_version": 5,
            "seen_at": self.now.isoformat(),
            "continuity": {"assets": {
                "SPY": {
                    "status": "ALTERNATIVE_OBSERVED",
                    "selected": {
                        "status": "OBSERVED", "stale": False,
                        "flow_asof": "2026-12-18", "provider": "ISSUER_HISTORY",
                        "horizons": {
                            "1H": {"net_usd_m": -1200.5, "strength": "Olağan çıkış",
                                   "magnitude_percentile": 85, "reference_count": 52,
                                   "flow_aum_pct": -1.2},
                            "1A": {"net_usd_m": 800, "strength": "Giriş",
                                   "magnitude_percentile": 60, "reference_count": 40},
                        },
                    },
                },
                "USO": {"status": "UNAVAILABLE"},
            }},
        }
        self.usd = {
            "schema": "GCR.usd-fiscal-stablecoin.v1",
            "observed_at": self.now.isoformat(),
            "features": {"net_liquidity_28d_pct": 1.12, "real_yield_10y": 2.86},
            "historical_vintage_verified": False,
            "research_only": True, "paper_approved": False,
            "sha256": "abc123",
        }
        self.superlab = {
            "schema_version": "USD_MACRO_V1_2026_11",
            "generated_utc": self.now.isoformat(),
            "status": "PARTIAL", "trade_authorization": False,
            "market": {
                "nominal_treasury": {"date": "2026-12-18", "nominal_2y_pct": 4.81,
                                     "nominal_2y_5d_change_bp": 7,
                                     "source": "https://example.com/treasury"},
                "real_treasury": {"date": "2026-12-18", "real_10y_pct": 2.84},
                "fx_ecb": {"date": "2026-12-18", "proxy_return_5d_pct": 0.88,
                           "label": "ECB_REFERENCES_4CCY_USD_PROXY_NOT_DXY"},
            },
            "recent_events": [],
            "expectation_coverage": {"confirmed_ex_ante_surprises": 0},
        }

    def test_rotation_proxy_flow_keeps_correct_horizon_label(self):
        result = normalize_rotation(self.rotation, self.now)
        flow = result["assets"]["SPX"]["horizons"]["1H"]
        self.assertEqual(flow["label"], "1 hafta")
        self.assertEqual(flow["net_usd_m"], -1200.5)
        self.assertEqual(flow["reference_count"], 52)
        self.assertNotIn("BRENT", result["assets"])

    def test_rotation_schema_mismatch_is_rejected(self):
        changed = dict(self.rotation)
        changed["schema_version"] = 6
        with self.assertRaises(ValueError):
            normalize_rotation(changed, self.now)

    def test_stale_sibling_documents_are_rejected(self):
        old = dict(self.rotation)
        old["seen_at"] = "2026-12-10T12:00:00Z"
        with self.assertRaises(ValueError):
            normalize_rotation(old, self.now)
        old_usd = dict(self.usd)
        old_usd["observed_at"] = "2026-12-10T12:00:00Z"
        with self.assertRaises(ValueError):
            normalize_usd_fiscal(old_usd, self.now)

    def test_superlab_snapshot_is_context_not_authorization(self):
        result = normalize_superlab_usd(self.superlab, self.now)
        self.assertFalse(result["trade_authorization"])
        self.assertEqual(result["market"]["fx_ecb"]["label"],
                         "ECB_REFERENCES_4CCY_USD_PROXY_NOT_DXY")

    def test_collect_uses_cache_and_does_not_repeat_network_calls(self):
        budget = FakeBudget({
            "rotation/latest.json": self.rotation,
            "usd_fiscal_stablecoin/latest.json": self.usd,
            "decisions/usd/latest.json": self.superlab,
        })
        with tempfile.TemporaryDirectory() as tmp:
            first = collect(Path(tmp), budget, self.now)
            second = collect(Path(tmp), budget, self.now + pd.Timedelta(minutes=20))
        self.assertEqual(len(budget.calls), 3)
        self.assertEqual(first["sources"]["global_capital_rotation"]["status"], "OBSERVED")
        self.assertEqual(second["sources"]["global_capital_rotation"]["status"], "CACHED")

    def test_failed_source_refresh_uses_one_hour_backoff(self):
        class FailingBudget:
            def __init__(self):
                self.calls = 0

            def json(self, url):
                self.calls += 1
                raise RuntimeError("temporary source outage")

        budget = FailingBudget()
        with tempfile.TemporaryDirectory() as tmp:
            first = collect(Path(tmp), budget, self.now)
            second = collect(Path(tmp), budget, self.now + pd.Timedelta(minutes=20))
        self.assertEqual(budget.calls, 3)
        self.assertEqual(first["sources"]["global_capital_rotation"]["status"], "UNAVAILABLE")
        self.assertEqual(second["sources"]["global_capital_rotation"]["status"], "UNAVAILABLE")

    def test_asset_factors_include_sourced_etf_and_macro_context(self):
        sources = {
            "global_capital_rotation": {
                "status": "OBSERVED", "data": normalize_rotation(self.rotation, self.now),
            },
            "global_capital_usd": {
                "status": "OBSERVED", "data": normalize_usd_fiscal(self.usd, self.now),
            },
            "quant_superlab_usd": {
                "status": "OBSERVED", "data": normalize_superlab_usd(self.superlab, self.now),
            },
        }
        rows = asset_factors({"sibling_sources": {"sources": sources}}, "SPX", self.now)
        names = [row["factor"] for row in rows]
        self.assertIn("ETF vekil akışı · 1 hafta · SPY", names)
        self.assertIn("ABD net likidite vekili · 28 gün", names)
        self.assertIn("ECB dört dövizli USD vekili · 5 gün", names)
        flow = next(row for row in rows if row["factor"].startswith("ETF vekil akışı"))
        self.assertIn("spot veya vadeli piyasanın tamamı değildir", flow["interpretation"])


if __name__ == "__main__":
    unittest.main()
