import os,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import numpy as np
from apex.data import Observation,Unavailable
from apex.config import ASSETS
from apex.regime_monitor import percentile,features,cycle
from apex.flow_context import macro_view,asset_view,flow_rows,correlation_rows
NOW=pd.Timestamp("2026-12-19T10:00:00Z")

class MonitorTests(unittest.TestCase):
    def test_past_only_and_missing(self):
        self.assertEqual(percentile(list(range(101)))["rank"],100)
        self.assertIsNone(percentile(range(100)))
        self.assertEqual(percentile([5]*101)["rank"],50)
        self.assertIsNone(percentile([*range(100),float("nan")]))
    def test_gap_not_filled(self):
        ix=pd.date_range(end=NOW,periods=400,freq="h")
        close=pd.Series(np.exp(np.cumsum(np.sin(np.arange(400))*.01)),index=ix)
        self.assertIsNotNone(features(close,"1h")["stress"])
        self.assertIsNone(features(close.drop(ix[-2]),"1h")["pressure"])
    def test_cycle_daily_budget_and_schedule_receipt(self):
        calls=[]
        def fetcher(a,frame,*args):
            calls.append(a)
            if a=="BRENT":raise Unavailable("test")
            ix=pd.date_range(end=NOW,periods=400,freq="D")
            bars=pd.DataFrame({"close":100+np.sin(np.arange(400))*2},index=ix)
            return Observation(a,a,"test","reference",frame,bars,NOW,"none","https://example.com")
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"GITHUB_EVENT_NAME":"schedule","GITHUB_RUN_ID":"1"}):
            root=Path(d);book=cycle(root,[],NOW,fetcher)
            self.assertEqual(len(calls),7);self.assertEqual(len(book["daily"]),6)
            cycle(root,[],NOW+pd.Timedelta(minutes=20),fetcher)
            self.assertEqual(len(calls),7)
            book=cycle(root,[],NOW+pd.Timedelta(hours=6),fetcher)
            self.assertEqual(calls.count("BRENT"),2);self.assertEqual(len(book["history"]),2)
    def test_daily_legacy_record_repairs_missing_outlook_once(self):
        calls=[]
        rng=np.random.default_rng(42)
        ix=pd.date_range(end=NOW,periods=400,freq="D")
        close=100*np.exp(np.cumsum(rng.normal(0,.01,len(ix))))
        bars=pd.DataFrame({"close":close},index=ix)
        def fetcher(a,frame,*args):
            calls.append((a,frame))
            return Observation(a,a,"test","reference",frame,bars,NOW,"none","https://example.com")

        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            legacy={
                "daily":{},
                "daily_attempts":{},
            }
            for asset in ASSETS:
                if asset!="XAG":
                    legacy["daily"][asset]={
                        "status":"OBSERVED",
                        "data":{"frame":"1d","last_closed":NOW.isoformat(),"observed_at":NOW.isoformat()},
                        "regime":"range",
                    }
                legacy["daily_attempts"][asset]={
                    "day":NOW.date().isoformat(),
                    "at":(NOW-pd.Timedelta(hours=7 if asset=="XAG" else 2)).isoformat(),
                    "count":1,
                    "status":"UNAVAILABLE" if asset=="XAG" else "OBSERVED",
                    **({"reason":"yahoo: request budget"} if asset=="XAG" else {}),
                }
            (root/"regime_monitor.json").write_text(__import__("json").dumps(legacy))
            repaired=cycle(root,[],NOW,fetcher)
            self.assertEqual(len(calls),len(ASSETS))
            for asset in ASSETS:
                outlook=repaired["daily"][asset]["outlook"]["1d"]
                self.assertEqual(outlook["status"],"RESEARCH_ESTIMATE")
                self.assertEqual(outlook["version"],"outlook-v1")
                self.assertEqual(repaired["daily_attempts"][asset]["outlook_repair_version"],"outlook-v1")
                self.assertEqual(repaired["daily_attempts"][asset]["requests_left"],10)
            cycle(root,[],NOW+pd.Timedelta(minutes=20),fetcher)
            self.assertEqual(len(calls),len(ASSETS))

    def test_budget_deferred_daily_source_gets_one_six_hour_retry(self):
        calls=[]
        ix=pd.date_range(end=NOW,periods=400,freq="D")
        close=100*np.exp(np.cumsum(np.random.default_rng(77).normal(0,.01,len(ix))))
        bars=pd.DataFrame({"close":close},index=ix)
        def fetcher(a,frame,budget,now):
            calls.append((a,frame,budget.left))
            return Observation(a,a,"test","reference",frame,bars,now,"none","https://example.com")

        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            daily={}
            attempts={}
            for asset in ASSETS:
                if asset!="XAG":
                    daily[asset]={
                        "status":"OBSERVED",
                        "data":{"frame":"1d","last_closed":NOW.isoformat(),"observed_at":NOW.isoformat()},
                        "outlook":{"1d":{"version":"outlook-v1","status":"RESEARCH_ESTIMATE"}},
                    }
                    attempts[asset]={
                        "day":NOW.date().isoformat(),
                        "at":(NOW-pd.Timedelta(hours=7)).isoformat(),
                        "count":2,"status":"OBSERVED",
                        "outlook_repair_version":"outlook-v1",
                    }
                else:
                    attempts[asset]={
                        "day":NOW.date().isoformat(),
                        "at":(NOW-pd.Timedelta(hours=7)).isoformat(),
                        "count":2,"status":"UNAVAILABLE",
                        "outlook_repair_version":"outlook-v1",
                        "reason":"yahoo: request budget",
                    }
            (root/"regime_monitor.json").write_text(__import__("json").dumps({
                "daily":daily,"daily_attempts":attempts,
            }))
            repaired=cycle(root,[],NOW,fetcher)
            self.assertEqual(calls,[( "XAG","1d",10 )])
            self.assertEqual(repaired["daily"]["XAG"]["outlook"]["1d"]["status"],"RESEARCH_ESTIMATE")
            self.assertEqual(repaired["daily_attempts"]["XAG"]["count"],3)
            cycle(root,[],NOW+pd.Timedelta(minutes=20),fetcher)
            self.assertEqual(len(calls),1)

    def test_pre_migration_xag_budget_failure_retries_once_under_isolated_budget(self):
        calls=[]
        ix=pd.date_range(end=NOW,periods=400,freq="D")
        close=100*np.exp(np.cumsum(np.random.default_rng(92).normal(0,.01,len(ix))))
        bars=pd.DataFrame({"close":close},index=ix)
        def fetcher(a,frame,budget,now):
            calls.append((a,frame,budget.left))
            return Observation(a,a,"test","reference",frame,bars,now,"none","https://example.com")

        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            daily={}
            attempts={}
            for asset in ASSETS:
                if asset!="XAG":
                    daily[asset]={
                        "status":"OBSERVED",
                        "data":{"frame":"1d","last_closed":NOW.isoformat(),"observed_at":NOW.isoformat()},
                        "outlook":{"1d":{"version":"outlook-v1","status":"RESEARCH_ESTIMATE"}},
                    }
                    attempts[asset]={
                        "day":NOW.date().isoformat(),
                        "at":(NOW-pd.Timedelta(hours=1)).isoformat(),
                        "count":2,"status":"OBSERVED",
                        "outlook_repair_version":"outlook-v1",
                        "daily_budget_version":"isolated-daily-budget-v1",
                    }
                else:
                    attempts[asset]={
                        "day":NOW.date().isoformat(),
                        "at":(NOW-pd.Timedelta(minutes=20)).isoformat(),
                        "count":2,"status":"UNAVAILABLE",
                        "outlook_repair_version":"outlook-v1",
                        "reason":"yahoo: request budget",
                    }
            (root/"regime_monitor.json").write_text(__import__("json").dumps({
                "daily":daily,"daily_attempts":attempts,
            }))
            repaired=cycle(root,[],NOW,fetcher)
            self.assertEqual(calls,[("XAG","1d",10)])
            self.assertEqual(repaired["daily"]["XAG"]["outlook"]["1d"]["status"],"RESEARCH_ESTIMATE")
            self.assertEqual(repaired["daily_attempts"]["XAG"]["count"],3)
            self.assertEqual(repaired["daily_attempts"]["XAG"]["daily_budget_version"],"isolated-daily-budget-v1")
            cycle(root,[],NOW+pd.Timedelta(minutes=20),fetcher)
            self.assertEqual(len(calls),1)

    def test_macro_missing_and_time(self):
        p={"value":20,"period":"2026-12-18","ranks":{"level_rank":{"rank":80,"n":100}}}
        self.assertIsNone(macro_view({"VIXCLS":p},NOW)["stress"])
        self.assertEqual(macro_view({"VIXCLS":p,"BAMLH0A0HYM2":p},NOW)["stress"],80)
        self.assertIsNone(macro_view({"VIXCLS":p,"BAMLH0A0HYM2":{**p,"period":"2025-01-01"}},NOW)["stress"])
    def test_stale_asset_and_weak_pair(self):
        rec={"status":"OBSERVED","data":{"frame":"1h","last_closed":"2026-12-19T09:00:00Z","observed_at":NOW.isoformat()},"stress":{"n":100,"rank":90}}
        self.assertEqual(asset_view(rec,"1h",NOW)["stress"],90)
        self.assertIsNone(asset_view(rec,"1h",NOW+pd.Timedelta(hours=3))["stress"])
        base={"a":"BTC","b":"ETH","observations":30,"correlation":-.8}
        self.assertEqual(correlation_rows([base])[0]["relation"],"Güçlü ters yön")
        self.assertEqual(correlation_rows([{**base,"observations":29}]),[])
    def test_unknown_flow_not_inferred(self):
        self.assertTrue(all(not r["available"] for r in flow_rows({},"BTC",NOW)))
