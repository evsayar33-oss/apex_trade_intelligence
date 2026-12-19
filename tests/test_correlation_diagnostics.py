import unittest
import numpy as np
import pandas as pd
from apex.data import Observation
from apex.portfolio import cross_market

class CorrelationDiagnosticsTests(unittest.TestCase):
    def observation(self,asset,close,index):
        bars=pd.DataFrame({"close":close},index=index)
        return Observation(asset,asset,"test","crypto_spot","1h",bars,index[-1],"native","test")
    def test_rolling_downside_and_lag_fields(self):
        ix=pd.date_range("2026-01-01",periods=180,freq="h",tz="UTC")
        rng=np.random.default_rng(7)
        r=rng.normal(0,.01,len(ix))
        a=100*np.exp(np.cumsum(r))
        b=200*np.exp(np.cumsum(r*.8+rng.normal(0,.002,len(ix))))
        out=cross_market([self.observation("BTC",a,ix),self.observation("ETH",b,ix)])
        self.assertEqual(out["status"],"OBSERVED")
        pair=out["pairs"][0]
        self.assertIn("rolling",pair)
        self.assertIn("30",pair["rolling"])
        self.assertIn("downside_correlation",pair)
        self.assertTrue(pair["lag_diagnostics"])
        self.assertEqual(pair["observations"],120)
    def test_non_hourly_gaps_are_not_filled(self):
        ix=pd.date_range("2026-01-01",periods=100,freq="h",tz="UTC").delete([20,21,22])
        vals=np.arange(len(ix),dtype=float)+100
        out=cross_market([self.observation("BTC",vals,ix),self.observation("ETH",vals*2,ix)])
        self.assertEqual(out["status"],"OBSERVED")
        self.assertLess(out["pairs"][0]["observations"],120)
    def test_insufficient_pairwise_overlap(self):
        ix=pd.date_range("2026-01-01",periods=25,freq="h",tz="UTC")
        vals=np.arange(25,dtype=float)+100
        out=cross_market([self.observation("BTC",vals,ix),self.observation("ETH",vals,ix)])
        self.assertEqual(out["status"],"INSUFFICIENT_ALIGNED_DATA")
if __name__=="__main__":unittest.main()
