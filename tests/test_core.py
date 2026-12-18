import unittest,tempfile
from pathlib import Path
import numpy as np,pandas as pd
from apex.data import validate,parse_binance,Unavailable,Observation,now_utc
from apex.strategies import Features,catalogue,FAMILIES,digest
from apex.sim import simulate,plan
from apex.research import run_batch
from apex.state import append_receipt,verified_receipts,atomic
from apex.risk import gate,position_size

def bars(n=1100):
    rng=np.random.default_rng(42);c=100*np.exp(np.cumsum(rng.normal(.0003,.012,n)));o=np.r_[c[0],c[:-1]]
    return pd.DataFrame({"open":o,"high":np.maximum(o,c)*1.005,"low":np.minimum(o,c)*.995,"close":c,"volume":np.arange(n)+100.},index=pd.date_range("2020-01-01",periods=n,freq="D",tz="UTC"))
class Tests(unittest.TestCase):
    def test_strict_gap(self):
        b=bars(20).drop(bars(20).index[5])
        self.assertEqual(len(validate(b,now_utc(),86400,True)),14)
    def test_invalid(self):
        b=bars(20);b.iloc[1,1]=1
        with self.assertRaises(Unavailable):validate(b,now_utc(),86400)
    def test_binance_open_time_close_and_microseconds(self):
        row=[1577836800000000,1,2,1,2,10]
        b=parse_binance([row],86400,pd.Timestamp("2020-01-02",tz="UTC"))
        self.assertEqual(b.index[0],pd.Timestamp("2020-01-02",tz="UTC"))
    def test_catalogue_and_prefix_invariance(self):
        b=bars(320);a=Features(b,"1d");prefix=Features(b.iloc[:260],"1d")
        rules=list(catalogue("X",0,len(FAMILIES),"1d"))
        self.assertEqual(len({p["family"] for p in rules}),len(FAMILIES))
        for p in rules:
            with self.subTest(family=p["family"]):
                pd.testing.assert_series_equal(a.signal(p).iloc[:260],prefix.signal(p),check_names=False)
        self.assertEqual(rules,list(catalogue("X",0,len(FAMILIES),"1d")))
    def test_sim_stop_first(self):
        b=pd.DataFrame({"open":[100.,100.,100.],"high":[101.,110.,101.],"low":[99.,90.,99.],"close":[100.,100.,100.],"volume":[1.,1.,1.]},index=pd.date_range("2020-01-01",periods=3,tz="UTC"))
        p={"entry":"market","stop_kind":"atr","stop":1.,"target":2.,"exit":"bracket","max_hold":12,"entry_offset":.25}
        r,t=simulate(b,pd.Series([1.,0.,0.],index=b.index),pd.Series(2.,index=b.index),p,10)
        self.assertEqual(t[0].reason,"stop");self.assertEqual(t[0].entry,100);self.assertEqual(t[0].initial_stop,98);self.assertLess(t[0].r,-1)
    def test_research(self):
        b=bars();o=Observation("BTC","BTCUSDT","binance","crypto_spot","1d",b,now_utc(),"native","test")
        result=run_batch(o,0,set(),0,limit=6)
        self.assertEqual(result["attempted"],6);self.assertEqual(result["cursor"],6)
        self.assertTrue(any(x["status"]=="MEASURED" for x in result["results"]))
        self.assertFalse((result.get("champion") or {}).get("proven",False))
    def test_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);x={"a":1};k=append_receipt(root,"r",x)
            self.assertEqual(k,append_receipt(root,"r",x));self.assertEqual(list(verified_receipts(root,"r")),[x])
            file=next(root.rglob("*.gz"));file.write_bytes(b"bad")
            with self.assertRaises(Exception):list(verified_receipts(root,"r"))
    def test_gate(self):
        b=bars();obs=Observation("NQ","NQ=F","yahoo","continuous_futures_proxy","1d",b,now_utc(),"reported","test")
        d=gate(obs,{"regime":"stress"},{},{},{"direction":"LONG"})
        self.assertFalse(d["signal_permission"]);self.assertFalse(d["broker_order_permission"]);self.assertGreater(len(d["blockers"]),2)
    def test_risk(self):
        self.assertEqual(position_size(10000,1,100,95,1,0),20)
        with self.assertRaises(ValueError):position_size(10000,1,100,100,1,0)
if __name__=="__main__":unittest.main()

class Added(unittest.TestCase):
    def test_sparse_traditional_not_measured(self):
        from apex.data import coverage
        b=bars(20).copy();b.index=pd.date_range("2000-01-01",periods=20,freq="180D",tz="UTC")
        o=Observation("NQ","NQ=F","yahoo","continuous_futures_proxy","1d",b,now_utc(),"proxy","test")
        self.assertLess(coverage(o),.2)
        self.assertEqual(run_batch(o,0,set(),0)["status"],"INSUFFICIENT_HISTORY")
    def test_noop_notification(self):
        from apex.notify import assess
        state={};now=now_utc()
        self.assertIsNone(assess(state,{"missing":["BTC","ETH"]},now))
        self.assertIsNotNone(assess(state,{"missing":["BTC","ETH"]},now))
        self.assertIsNone(assess(state,{"missing":["BTC","ETH"]},now))
        self.assertIsNone(assess(state,{"missing":[]},now))
    def test_official_calendar(self):
        from apex.events import parse_bls
        doc='Consumer Price Index<tr class="release-list-even-row"><td>November 2026</td><td>Dec 10, 2026</td><td>08:30 AM</td></tr>'
        self.assertEqual(str(parse_bls(doc,"Consumer Price Index")["November 2026"]),"2026-12-10 13:30:00+00:00")
    def test_fred_container_and_series_fallback(self):
        import gzip
        from apex.intelligence import _fred_csv,fred_context
        raw=b"observation_date,DGS2\n2026-12-10,4.0\n2026-12-11,4.2\n"
        self.assertEqual(list(_fred_csv(gzip.compress(raw)).columns),["observation_date","DGS2"])
        class Stub:
            def read(self,url):
                if "id=DGS2&" in url:return raw
                return b"not a CSV"
        result,errors=fred_context(Stub(),pd.Timestamp("2026-12-18",tz="UTC"))
        self.assertEqual(result["DGS2"]["value"],4.2)
        self.assertIn("batch",errors)
    def test_secret_redaction_and_vintage(self):
        from unittest.mock import patch
        from apex.official import official
        class Provider:
            def json(self,url):
                if "eia.gov" in url:raise RuntimeError(url)
                return dict(realtime_start="2026-12-17",realtime_end="2026-12-17",
                    observations=[dict(date="2026-11-01",value="11"),dict(date="2026-10-01",value="10")])
        with patch.dict("os.environ",{"FRED_API_KEY":"hidden123","EIA_API_KEY":"hidden123"}):
            result=official(Provider(),pd.Timestamp("2026-12-18",tz="UTC"))
            self.assertNotIn("hidden123",str(result))
            self.assertEqual(result["PAYEMS"]["change"],1)
            self.assertEqual(result["WCESTUS1"]["status"],"UNAVAILABLE_OR_INVALID")
    def test_restore_and_corruption(self):
        import json,hashlib,zipfile
        from apex.restore import restore
        from apex.strategies import digest
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);append_receipt(root,"market",{"ok":1})
            p=next(root.rglob("*.gz"));name=str(p.relative_to(root))
            m={name:hashlib.sha256(p.read_bytes()).hexdigest()};z=root/"test.zip"
            with zipfile.ZipFile(z,"w") as f:
                f.write(p,name);f.writestr("manifest.json",json.dumps(m))
            idx=[dict(file=z.name,sha256=hashlib.sha256(z.read_bytes()).hexdigest(),receipt_count=1,manifest_digest=digest(m))]
            restore(z,idx,root/"result")
            self.assertEqual((root/"result"/name).read_bytes(),p.read_bytes())
            z.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):restore(z,idx,root/"invalid")
    def test_partial_conservative_and_weighted_exit(self):
        from apex.sim import simulate
        b=pd.DataFrame({"open":[100.,100.,102.],"high":[101.,103.,105.],"low":[99.,99.5,101.],"close":[100.,102.,104.],"volume":[1.,1.,1.]},index=pd.date_range("2020-01-01",periods=3,tz="UTC"))
        p={"entry":"market","stop_kind":"atr","stop":1.,"target":2.,"exit":"partial","max_hold":12,"entry_offset":.25}
        _,t=simulate(b,pd.Series([1.,0.,0.],index=b.index),pd.Series(2.,index=b.index),p,0)
        self.assertEqual(t[0].reason,"partial_then_target")
        self.assertEqual(t[0].exit,103.)
        b.iloc[1,b.columns.get_loc("low")]=97.
        _,t=simulate(b,pd.Series([1.,0.,0.],index=b.index),pd.Series(2.,index=b.index),p,0)
        self.assertEqual(t[0].exit,98.)
    def test_frozen_plan_no_forced_early_exit(self):
        from apex.sim import simulate
        b=bars(20);start=5;e=float(b.open.iloc[start]);q={"side":1,"entry":e,"stop":e*.5,"target":e*1.5,"risk":e*.5}
        p={"entry":"market","exit":"trailing","max_hold":12}
        _,t=simulate(b,pd.Series(0.,index=b.index),pd.Series(2.,index=b.index),p,0,start,start+2,frozen=q,force_end=False)
        self.assertEqual(t,[])
        _,t=simulate(b,pd.Series(0.,index=b.index),pd.Series(2.,index=b.index),p,0,start,start+12,frozen=q,force_end=False)
        self.assertEqual(t[0].reason,"time")
    def test_calendar_eia_holiday_and_bea(self):
        from apex.calendar_extra import parse_eia,parse_bea
        now=pd.Timestamp("2027-01-15",tz="UTC")
        html="Standard release time<table><tr><td>January 15, 2027</td><td>January 21, 2027</td><td>Thursday</td><td>12:00 p.m.</td></tr></table>"
        rows=parse_eia(html,now)
        self.assertEqual(rows[0]["release_at"],"2027-01-21T17:00:00+00:00")
        self.assertNotIn("2027-01-20",rows[0]["release_at"])
        b=parse_bea("<tr><td>January 28 8:30 AM</td><td>News</td><td>Personal Income and Outlays</td></tr>",now,2027)
        self.assertEqual(b[0]["release_at"],"2027-01-28T13:30:00+00:00")
    def test_portfolio_stop_risk(self):
        from apex.portfolio import exposure
        p={"asset":"BTC","direction":"LONG","entry":100,"stop":95,"units":2,"multiplier":1,"cost_bps":0}
        self.assertEqual(exposure([p],1000,1,[])["remaining_budget"],0)
        self.assertEqual(exposure([p,p],1000,1,[])["status"],"OVER_BUDGET")
        with self.assertRaises(ValueError):exposure([{**p,"stop":105}],1000,1,[])
    def test_mvrv_archive(self):
        from apex.events import archived_mvrv
        class Mock:
            def read(self,url):return b"time,CapMVRVCur\n2026-12-16,1.2\n2026-12-18,9"
        r=archived_mvrv("BTC",Mock(),pd.Timestamp("2026-12-18 12:00",tz="UTC"))
        self.assertAlmostEqual(r["mvrv"],1.2)
    def test_initial_print_future_clock(self):
        from apex.macro_history import prints
        class Mock:
            def json(self,url):
                return {"output_type":4,"count":2,"observations":[{"date":"2026-09-01","realtime_start":"2026-10-10","value":"100"},{"date":"2026-10-01","realtime_start":"2026-11-10","value":"101"}]}
        event=prints(Mock(),pd.Timestamp("2026-12-18",tz="UTC"),"CPIAUCSL","secret")
        self.assertEqual(event[0][0],pd.Timestamp("2026-11-12",tz="UTC"))
        self.assertAlmostEqual(event[0][1],.01)
    def test_numpy_state_scalar_and_nonfinite(self):
        import numpy as np
        from apex.state import canonical
        self.assertEqual(canonical({"n":np.int64(2)}),b'{"n":2}')
        with self.assertRaises((ValueError,TypeError)):canonical({"n":np.float32(float("nan"))})
    def test_consensus_prior_and_no_actual(self):
        from apex.consensus import match
        t=pd.Timestamp("2027-01-13 13:30",tz="UTC")
        r={"country":"United States","eventName":"CPI","gmt":"08:30","previous":"0.2%","consensus":"0.3%","actual":""}
        self.assertEqual(match([r],.2,t),.3)
        self.assertIsNone(match([r,r],.2,t))
        self.assertIsNone(match([{**r,"actual":"0.4%"}],.2,t))
    def test_etf_complete_prior_day(self):
        from apex.etf_flow import parse_total
        html="Bitcoin ETF Flow (US$m)<tr><td>Date</td><td>IBIT</td><td>FBTC</td><td>Total</td></tr><tr><td>17 Dec 2026</td><td>2.0</td><td>(1.0)</td><td>1.0</td></tr><tr><td>18 Dec 2026</td><td>100</td><td>2</td><td>102</td></tr>"
        self.assertEqual(parse_total(html,"BTC",pd.Timestamp("2026-12-18 20:00",tz="UTC"))["net_usd_millions"],1.)
    def test_blockchain_dated_summary(self):
        from apex.events import blockchain_mvrv
        class Mock:
            def read(self,url):return b"Bitcoin Market Value to Realised Value. The MVRV ratio stood at 0.87 on Dec 16, 2026."
        self.assertEqual(blockchain_mvrv(Mock(),pd.Timestamp("2026-12-18",tz="UTC"))["mvrv"],.87)

    def test_etf_split_headers(self):
        from apex.etf_flow import parse_total
        html="Bitcoin ETF Flow (US$m)<tr><td></td><td>Blackrock</td><td>Fidelity</td><td>Total</td></tr><tr><td></td><td>IBIT</td><td>FBTC</td><td></td></tr><tr><td>17 Dec 2026</td><td>2.0</td><td>(1.0)</td><td>1.0</td></tr><tr><td>18 Dec 2026</td><td>-</td><td>-</td><td>0.0</td></tr>"
        self.assertEqual(parse_total(html,"BTC",pd.Timestamp("2026-12-18 20:00",tz="UTC"))["net_usd_millions"],1.)
    def test_derivative_fallback_venue_separation(self):
        from apex.intelligence import derivatives_context
        from apex.data import Unavailable
        from apex.factor_research import score_context
        now=pd.Timestamp("2026-12-18 20:00",tz="UTC")
        class Mock:
            def json(self,url):
                if "binance" in url:raise Unavailable("HTTP 451")
                asset="BTC" if "BTC" in url else "ETH"
                return {"code":"0","data":[{"instId":asset+"-USDT-SWAP","ts":str(int(now.timestamp()*1000)),"fundingRate":"0.0001","oiCcy":"40","fundingTime":str(int(now.timestamp()*1000)+3600000)}]}
        r=derivatives_context(Mock(),now)
        self.assertEqual(r["BTC"]["values"]["open_interest"]["venue"],"okx")
        f=score_context({"derivatives":r},"BTC")
        self.assertEqual(f["funding_okx"],.0001)
        self.assertNotIn("funding_binance",f)

    def test_duka_big_endian_volume(self):
        import lzma,struct
        from apex.history import dukascopy_month
        # Network-order exchange archive; volume must be native endian before pandas filtering.
        payload=b"".join(struct.pack(">iiiiif",i*3600,80000,80500,79000,81000,1.5) for i in range(10))
        class Mock:
            def read(self,url):return lzma.compress(payload)
        r=dukascopy_month("BRENT","2026-10",Mock(),pd.Timestamp("2026-12-18",tz="UTC"))
        self.assertEqual(len(r.bars),10)
        self.assertEqual(r.bars.volume.iloc[0],1.5)

    def test_weekly_diagnostic_is_not_acceptance(self):
        from apex.config import minimum_bars,MIN_BARS
        b=bars(460);b.index=pd.date_range("2017-01-02",periods=len(b),freq="7D",tz="UTC")
        obs=Observation("BTC","BTCUSDT","binance","crypto_spot","1w",b,b.index[-1],"native","mock")
        self.assertLess(minimum_bars("1w"),MIN_BARS)
        result=run_batch(obs,0,set(),0,limit=4)
        self.assertEqual(result["status"],"MEASURED")
        self.assertTrue(result["short_weekly_diagnostic_only"])
        if result["champion"]:self.assertNotEqual(result["champion"]["status"],"FORWARD_CANDIDATE")

    def test_yahoo_sparse_same_instrument_retry(self):
        from apex.data import yahoo
        now=pd.Timestamp("2026-12-18T21:00:00Z")
        class Mock:
            def __init__(self):self.urls=[]
            def json(self,url):
                self.urls.append(url)
                sample=bars(20 if "period1=" in url else 800)
                sample.index=pd.bdate_range("2020-01-01",periods=len(sample),tz="UTC")
                return {"chart":{"result":[{"timestamp":[int(t.timestamp()) for t in sample.index],
                 "meta":{"symbol":"NQ=F"},"indicators":{"quote":[sample.to_dict(orient="list")]}}]}}
        b=Mock();obs=yahoo("NQ","1d",b,now)
        self.assertEqual(obs.instrument,"NQ=F")
        self.assertEqual(len(obs.bars),800)
        self.assertIn("range=10y",obs.source)

    def test_independent_venue_requires_complete_overlap(self):
        from apex.corroboration import compare
        b=bars(20);t=b.index[-1]
        a=Observation("BTC","BTCUSDT","binance","crypto_spot","1d",b,t,"native","primary")
        o=Observation("BTC","BTC-USDT","okx","crypto_spot_reference","1d",b.copy(),t,"native","other")
        self.assertEqual(compare(a,o,b.index[-2],t)["status"],"CORROBORATED")
        o.bars=o.bars.iloc[:-1]
        self.assertEqual(compare(a,o,b.index[-2],t)["status"],"INCOMPLETE_OVERLAP")
        self.assertEqual(compare(a,a,t,t)["status"],"IDENTITY_MISMATCH")

    def test_schedule_catchup_due_and_partial_retry(self):
        from apex.operations import due,record
        from apex.state import atomic,read
        t=pd.Timestamp("2026-12-18T21:00:00Z")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            atomic(root/"research.json",{"outcomes":[{"status":"UNAVAILABLE"}]})
            row=record(root,"research",t)
            self.assertEqual(row["status"],"PARTIAL")
            book=read(root/"operations.json",{})
            self.assertFalse(due(book,"research",t+pd.Timedelta(minutes=59)))
            self.assertTrue(due(book,"research",t+pd.Timedelta(hours=1)))
            self.assertTrue(due(book,"market",t))
            atomic(root/"research.json",{"outcomes":[{"status":"MEASURED"}]})
            record(root,"research",t)
            book=read(root/"operations.json",{})
            self.assertFalse(due(book,"research",t+pd.Timedelta(hours=2)))
            self.assertTrue(due(book,"research",t+pd.Timedelta(hours=4)))
