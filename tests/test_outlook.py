import unittest
import numpy as np
import pandas as pd
from apex.outlook import estimate,forecasts,event_context,consensus_context
from apex.outlook_ui import matrix,active,unavailable_reason

NOW=pd.Timestamp("2026-12-19T10:00:00Z")
def prices():
    ix=pd.date_range(end=NOW,periods=1200,freq="h")
    rng=np.random.default_rng(42)
    return pd.Series(100*np.exp(np.cumsum(rng.normal(.0001,.004,len(ix)))),index=ix)
class OutlookTests(unittest.TestCase):
    def test_independent_horizons_and_holdout(self):
        f=forecasts(prices(),"1h")
        for frame,h in (("1h",1),("4h",4)):
            row=f[frame]
            self.assertEqual(row["status"],"RESEARCH_ESTIMATE")
            self.assertEqual(row["horizon"],h)
            self.assertGreater(row["upper_pct"],row["median_pct"])
            self.assertGreater(row["magnitude_test_n"],0)
            if row["direction"] in ("up","down"):
                self.assertIsNotNone(row["direction_test_wilson_lower"])
                self.assertGreaterEqual(row["direction_test_wilson_lower"], .5)
            self.assertTrue(row["lower_price"]<row["anchor_price"]<row["upper_price"])
        self.assertLess(f["4h"]["n"],f["1h"]["n"])
    def test_no_fill_gap_and_short_history(self):
        c=prices()
        self.assertNotEqual(estimate(c.tail(50),1,True)["status"],"RESEARCH_ESTIMATE")
        self.assertNotEqual(estimate(c.drop(c.index[-2]),1,True)["status"],"RESEARCH_ESTIMATE")
    def test_future_prefix_invariance_and_colors(self):
        c=prices()
        f=estimate(c.iloc[:-10],1,True)
        changed=c.copy();changed.iloc[-10:]*=2
        self.assertEqual(f,estimate(changed.iloc[:-10],1,True))
        html=matrix({
            "BTC":{"version":"outlook-v1","status":"RESEARCH_ESTIMATE","direction":"up","move_level":"very_high","median_pct":2,"upper_pct":4,"relative":1.8,"test_hits":65,"test_n":90,"direction_test_wilson_lower":.62},
            "ETH":{"version":"outlook-v1","status":"RESEARCH_ESTIMATE","direction":"down","move_level":"high","median_pct":1,"upper_pct":2,"relative":1.2},
            "NQ":{"version":"outlook-v1","status":"RESEARCH_ESTIMATE","direction":"neutral","move_level":"normal","median_pct":.5,"upper_pct":1,"relative":1.0},
            "XAU":{"version":"outlook-v1","status":"RESEARCH_ESTIMATE","direction":"unknown","move_level":"low","median_pct":.2,"upper_pct":.6,"relative":.7},
        },"1h")
        self.assertIn("#5ce1b3",html);self.assertIn("#ff8493",html);self.assertIn("#f6cb73",html);self.assertIn("Belirsiz",html)
        self.assertIn("Çok güçlü",html)
        self.assertIn("Wilson %95 alt sınır",html)
        self.assertIn("P80 4.00%",html)
        self.assertIn("1.80× normal",html)
    def test_expired_not_neutral(self):
        r={"status":"OBSERVED","data":{"frame":"1h","last_closed":NOW.isoformat(),"observed_at":NOW.isoformat()},"outlook":forecasts(prices(),"1h")}
        self.assertTrue(active(r,"1h",NOW))
        self.assertFalse(active(r,"1h",NOW+pd.Timedelta(minutes=61)))
    def test_missing_forecast_is_not_mislabeled_as_unknown_direction(self):
        record={"status":"OBSERVED","data":{"frame":"1d","last_closed":NOW.isoformat(),"observed_at":NOW.isoformat()}}
        reason=unavailable_reason(record,"1d",NOW)
        self.assertIn("tahmin kaydı eski veya eksik",reason.lower())
        html=matrix({"BTC":{}}, "1d", {"BTC":reason})
        self.assertIn("Tahmin yok",html)
        self.assertIn("Veri bekleniyor",html)
        self.assertNotIn(">Belirsiz<",html)
        self.assertIn("tahmin kaydı eski veya eksik",html.lower())

    def test_current_daily_forecast_is_active_for_one_day_selection(self):
        c=pd.Series(
            100*np.exp(np.cumsum(np.random.default_rng(12).normal(0,.01,500))),
            index=pd.date_range(end=NOW,periods=500,freq="D"),
        )
        f=estimate(c)
        record={"status":"OBSERVED","data":{"frame":"1d","last_closed":NOW.isoformat(),"observed_at":NOW.isoformat()},
                "outlook":{"1d":f}}
        self.assertEqual(f["status"],"RESEARCH_ESTIMATE")
        self.assertTrue(active(record,"1d",NOW))
        html=matrix({"BTC":f},"1d")
        self.assertIn("Medyan",html)
        self.assertIn("P80",html)

    def test_calendar_and_consensus_clock(self):
        intel={"calendar":{"events":[{"event":"CPI","assets":["ALL"],"release_at":(NOW+pd.Timedelta(minutes=30)).isoformat()},{"event":"CPI","assets":["ALL"],"release_at":(NOW-pd.Timedelta(hours=1)).isoformat()}]}}
        self.assertEqual(len(event_context(intel,"BTC",NOW,1)),1)
        self.assertEqual(consensus_context({"consensus":{"upcoming":[{"expected":.2}]}},NOW),[])
