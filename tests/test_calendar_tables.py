import unittest
from datetime import datetime,timezone
from apex.calendar_projection import calendar_tables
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

class VisualPriorityTests(unittest.TestCase):
    def test_priority_and_secondary_routes(self):
        from apex.terminal_visuals import day_summary
        cpi=event("CPI","2026-12-19T13:30:00Z")
        oil=event("EIA_WPSR","2026-12-23T15:30:00Z",assets=["BRENT"])
        days,tables,_=calendar_tables([cpi,oil],[],"UTC",NOW)
        row=active(tables["USD"])[0]
        self.assertEqual(row["Etki önceliği"],"Yüksek")
        self.assertIn("XAU",row["Öncelikli kanallar"])
        self.assertEqual(active(tables["BTC"])[0]["Etki önceliği"],"Dolaylı")
        self.assertEqual(active(tables["BRENT"])[1]["Etki önceliği"],"Yüksek")
        self.assertEqual(day_summary(days,tables["USD"])[1]["label"],"Kapsam eksik")
        self.assertEqual(day_summary(days,tables["USD"],True)[1]["label"],"Kayıt yok")
    def test_unknown_news_not_high_and_escaped(self):
        from apex.terminal_visuals import event_html
        item=news("<script>alert(1)</script> Bank enforcement","FED","2026-12-19T09:00:00Z",["SPX"])
        _,tables,_=calendar_tables([], [item],"UTC",NOW)
        row=active(tables["SPX"])[0]
        self.assertEqual(row["Etki önceliği"],"Belirsiz")
        html=event_html([row])
        self.assertNotIn("<script>",html)
        self.assertIn("&lt;script&gt;",html)
    def test_16_dates_and_no_news_in_scheduled_priority(self):
        from apex.terminal_visuals import density_html,day_summary,asset_matrix_html
        item=news("Federal Reserve issues FOMC statement","FED","2026-12-19T09:00:00Z",["ALL"])
        days,tables,_=calendar_tables([], [item],"UTC",NOW)
        summary=day_summary(days,tables["USD"])
        self.assertEqual(summary[0]["news"],1)
        self.assertIsNone(summary[0]["level"])
        html=density_html(summary)
        self.assertEqual(html.count('class="apex-day '),16)
        self.assertIn("Oca 2027",html)
        matrix=asset_matrix_html(days,tables)
        self.assertEqual(matrix.count('<table class="apex-matrix">'),2)
        self.assertEqual(matrix.count('<td class='),128)

    def test_production_bea_and_eia_event_shapes(self):
        bea=event("BEA_RELEASE","2026-12-23T13:30:00Z","GDP (Third Estimate), Industries, Corporate Profits, State GDP, and State Personal Income, 3rd Quarter 2026")
        pce=event("BEA_RELEASE","2026-12-23T13:30:00Z","Personal Income and Outlays, November 2026")
        oil=event("EIA_WPSR","2026-12-23T15:30:00Z",assets=["BRENT"])
        _,tables,_=calendar_tables([bea,pce,oil],[],"UTC",NOW)
        self.assertEqual({r["Etki önceliği"] for r in active(tables["USD"])},{"Orta","Yüksek"})
        brent=active(tables["BRENT"])
        self.assertEqual(brent[-1]["Etki önceliği"],"Yüksek")
        self.assertIn("XAU",active(tables["USD"])[1]["Etki öncelikleri"])
