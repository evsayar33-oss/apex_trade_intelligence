import tempfile
import unittest
from pathlib import Path
import pandas as pd
from apex.event_study import cycle, summary, event_identity
from apex.data import Observation
from apex.state import read, verified_receipts

AT=pd.Timestamp("2027-01-12 13:30Z")
EVENT={"event":"CPI","period":"December 2026","release_at":AT.isoformat(),"source":"https://www.bls.gov/schedule/news_release/cpi.htm","basis":"OFFICIAL_BLS_SCHEDULE"}
def obs(at,provider="binance",gap=False):
    idx=pd.date_range(AT.floor("h")-pd.Timedelta(hours=2),at.floor("h"),freq="h")
    if gap: idx=idx.delete(-2)
    bars=pd.DataFrame({"close":[100+int((t-AT.floor("h"))/pd.Timedelta(hours=1)) for t in idx]},index=idx)
    return Observation("BTC","BTCUSDT",provider,"crypto_spot","1h",bars,at,"native","https://source.example")
class StudyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()
    def run_at(self,mins,events=None,provider="binance",gap=False,trigger="schedule"):
        at=AT+pd.Timedelta(minutes=mins)
        return cycle(self.root,{"events":events if events is not None else [EVENT]},[obs(at,provider,gap)],at,trigger,str(mins))
    def test_only_future_schedule(self):
        self.assertEqual(self.run_at(-15,trigger="push"),{})
        self.assertEqual(self.run_at(40)["pending_events"],0)
        self.assertEqual(list(verified_receipts(self.root,"event_study_lock")),[])
    def test_prospective_exact_windows_no_acceptance(self):
        self.run_at(-15);self.run_at(40);out=self.run_at(220)
        self.assertEqual(out["counts"],{"MEASURED":2,"NO_PRE_EVENT_OBSERVATION":12})
        self.assertEqual(out["status"],"COLLECTING")
        self.assertEqual(out["cohorts"][0]["n"],1)
        self.assertNotIn("median_pct",out["cohorts"][0])
        self.assertEqual(len(list(verified_receipts(self.root,"event_study_settlement"))),1)
        self.assertEqual(self.run_at(230)["counts"],out["counts"])
    def test_source_switch_gap_and_deadline(self):
        self.run_at(-15);self.run_at(40,provider="other");self.run_at(220,gap=True)
        out=self.run_at(450)
        self.assertEqual(out["counts"]["MISSING_EXACT_WINDOW"],2)
        self.assertNotIn("MEASURED",out["counts"])
    def test_overlap(self):
        other={**EVENT,"event":"PPI"}
        self.run_at(-15,[EVENT,other]);self.run_at(40,[EVENT,other]);out=self.run_at(220,[EVENT,other])
        self.assertEqual(out["counts"]["OVERLAPPING_SCHEDULED_EVENTS"],4)
        self.assertFalse(out["cohorts"])
    def test_jolts_and_census_release_are_official_event_study_inputs(self):
        jolts = event_identity({
            "event": "JOLTS", "period": "November 2026",
            "release_at": (AT + pd.Timedelta(days=1)).isoformat(),
            "source": "https://www.bls.gov/schedule/news_release/jolts.htm",
            "basis": "OFFICIAL_BLS_SCHEDULE",
        })
        retail = event_identity({
            "event": "US_RETAIL_SALES", "period": "December 2026",
            "release_at": (AT + pd.Timedelta(days=2)).isoformat(),
            "source": "https://www.census.gov/retail/release_schedule.html",
            "basis": "OFFICIAL_CENSUS_ADVANCE_RETAIL_SCHEDULE",
        })
        self.assertEqual(jolts["family"], "JOLTS")
        self.assertIn("BTC", jolts["assets"])
        self.assertEqual(retail["family"], "US_RETAIL_SALES")
        self.assertIn("SPX", retail["assets"])

    def test_tentative_clock_no_lock(self):
        event={**EVENT,"event":"FOMC","basis":"PINNED_DATE_EXPECTED_CLOCK_VERIFY_OFFICIAL"}
        self.assertEqual(self.run_at(-15,[event])["pending_events"],0)
    def test_sample_threshold(self):
        group="CPI|BTC|BTCUSDT|binance|crypto_spot|1h|1"
        book={"cohorts":{group:[[str(i),i,"x"] for i in range(29)]},"counts":{},"pending":{},"recent":[]}
        self.assertNotIn("median_pct",summary(book,AT)["cohorts"][0])
        book["cohorts"][group].append(["29",29,"x"])
        self.assertEqual(summary(book,AT)["cohorts"][0]["median_pct"],14.5)

class FactorClockTests(unittest.TestCase):
    def test_purge_unavailable_outcomes(self):
        from apex.factor_research import asof_walk_forward
        targets=[(AT+pd.Timedelta(hours=i),AT+pd.Timedelta(hours=i+4),{"f":float(i)},i/1000) for i in range(90)]
        result=asof_walk_forward(targets,("f",))
        self.assertEqual(result["min_train_pairs"],41) # i=45, known strictly before clock
        self.assertEqual(result["test_pairs"],45)
        all_late=[(clock,AT+pd.Timedelta(days=100),f,r) for clock,_,f,r in targets]
        self.assertIsNone(asof_walk_forward(all_late,("f",)))
