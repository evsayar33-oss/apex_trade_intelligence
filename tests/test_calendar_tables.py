import unittest
from datetime import datetime,timezone
from apex.terminal_tables import calendar_tables
from apex.calendar_extra import parse_bea
import pandas as pd

NOW=datetime(2026,12,19,10,tzinfo=timezone.utc)
def event(code,date,title="",assets=None):
    return {"event":code,"title":title,"release_at":date,"assets":assets or ["ALL"],"source":"https://www.bls.gov/"}
def news(title,publisher,date,assets):
    return {"title":title,"publisher":publisher,"published_at":date,"assets":assets,"source":"https://www.federalreserve.gov/"}
def active(rows):
    return [r for r in rows if r["Tür"]!="—"]

class CalendarRouting(unittest.TestCase):
    def test_calendar_window_and_routing(self):
        cpi=event("CPI","2026-12-19T13:30:00Z")
        oil=event("EIA_WPSR","2026-12-23T15:30:00Z",assets=["BRENT"])
        bea=event("BEA_RELEASE","2027-01-03T13:30:00Z","GDP")
        other=event("BEA_RELEASE","2027-01-03T13:30:00Z","Personal Income and Outlays")
        outside=event("FOMC","2027-01-04T00:00:00Z")
        days,tables,_=calendar_tables([cpi,cpi,oil,bea,other,outside],[],"UTC",NOW)
        self.assertEqual(len(days),16);self.assertEqual(days[-1],"2027-01-03")
        self.assertEqual(len(active(tables["USD"])),3)
        self.assertEqual(len(active(tables["BTC"])),3)
        self.assertEqual(len(active(tables["BRENT"])),4)
        self.assertTrue(all("USD bağlantısı" in r["Uyarı"] for r in active(tables["XAU"])))
        self.assertEqual(set(r["Gün"] for r in tables["XAU"]),set(days))
    def test_news_only_published_and_specific(self):
        items=[news("Federal Reserve issues FOMC statement","FED","2026-12-19T09:00:00Z",["SPX"]),
               news("Agencies announce dollar thresholds","FED","2026-12-19T09:00:00Z",["ALL"]),
               news("Bank enforcement","FED","2026-12-19T09:00:00Z",["SPX"]),
               news("Global diesel exports","EIA","2026-12-19T09:00:00Z",["ALL"]),
               news("Federal Reserve issues FOMC statement","FED","2026-12-20T09:00:00Z",["SPX"]),
               news("Federal Reserve issues FOMC statement","FED","2026-12-18T09:00:00Z",["SPX"])]
        _,tables,excluded=calendar_tables([],items,"UTC",NOW)
        self.assertEqual(len(active(tables["USD"])),1)
        self.assertEqual(len(active(tables["SPX"])),2)
        self.assertEqual(len(active(tables["BRENT"])),2)
        self.assertEqual(excluded,1)
    def test_timezone_boundary_and_same_day_released(self):
        _,tables,_=calendar_tables([event("CPI","2026-12-18T23:00:00Z")],[],"Europe/Nicosia",NOW)
        self.assertEqual(active(tables["USD"])[0]["Gün"],"2026-12-19")
        self.assertEqual(active(tables["USD"])[0]["Uyarı"],"Geçti")
        text="<tr><td>December 19 8:30 AM</td><td>News</td><td>Personal Income and Outlays</td></tr>"
        self.assertEqual(len(parse_bea(text,pd.Timestamp("2026-12-19T15:00:00Z"),2026)),1)
    def test_missing_data(self):
        days,tables,_=calendar_tables([],[],"UTC",NOW)
        self.assertEqual(len(tables),8)
        self.assertTrue(all(len(v)==16 and not active(v) for v in tables.values()))
