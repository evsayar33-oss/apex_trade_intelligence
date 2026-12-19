import unittest
import pandas as pd
from apex.asset_intelligence import asset_factors, correlation_diagnostics

class AssetIntelligenceTests(unittest.TestCase):
    def test_asset_macro_scope_and_freshness(self):
        now=pd.Timestamp("2026-12-19T12:00:00Z")
        intel={"macro":{"DFII10":{"value":1.8,"period":"2026-12-18","change_5_observations":.1,"source":"fred"},
                        "DCOILBRENTEU":{"value":70,"period":"2026-12-18","source":"fred"}}}
        gold=asset_factors(intel,"XAU",now)
        oil=asset_factors(intel,"BRENT",now)
        self.assertEqual([x["factor"] for x in gold],["ABD 10 yıllık reel faiz"])
        self.assertEqual([x["factor"] for x in oil],["Brent spot referansı"])
    def test_upcoming_asset_event_only(self):
        now=pd.Timestamp("2026-12-19T12:00:00Z")
        intel={"calendar":{"events":[
            {"event":"CPI","assets":["BTC"],"release_at":"2026-12-20T12:00:00Z","source":"calendar"},
            {"event":"FOMC","assets":["NQ"],"release_at":"2026-12-20T12:00:00Z"}]}}
        rows=asset_factors(intel,"BTC",now)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["status"],"Olay riski")
    def test_aligned_correlation_and_lags(self):
        ix=pd.date_range("2026-01-01",periods=200,freq="h",tz="UTC")
        a=pd.Series(range(100,300),index=ix,dtype=float)
        b=a*2
        result=correlation_diagnostics({"A":a,"B":b})
        self.assertEqual(len(result),1)
        self.assertAlmostEqual(result[0]["correlation"],1.)
        self.assertGreaterEqual(len(result[0]["lag_diagnostics"]),1)
    def test_insufficient_overlap_is_omitted(self):
        ix=pd.date_range("2026-01-01",periods=20,freq="h",tz="UTC")
        self.assertEqual(correlation_diagnostics({"A":pd.Series(range(1,21),index=ix),
            "B":pd.Series(range(1,21),index=ix)},min_pairs=60),[])
if __name__=="__main__":unittest.main()
