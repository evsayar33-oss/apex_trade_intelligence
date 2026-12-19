import unittest
from dataclasses import replace
from datetime import datetime,timezone
from apex.fund_risk import Trade,Fund,calculate
from apex.terminal_tables import event_rows,evidence_errors

T=Trade(100000,1,100,95,110,"long",1,0,0,1,1,0,0,0,50)
F=Fund(100000,100000,100000,5000,10000,"static",0,False,None,None,10000,0,None,5,0,10,0,4,0,10)
class FundTest(unittest.TestCase):
    def test_personal(self):
        r=calculate(T); self.assertEqual(r["units"],200);self.assertEqual(r["loss"],1000);self.assertEqual(r["win"],2000)
    def test_short_and_cost(self):
        r=calculate(replace(T,direction="short",stop=105,target=90,cost_bps=100,extra_cost_per_unit=1))
        self.assertEqual(r["units"],142);self.assertEqual(r["win"],1136)
    def test_static_and_daily_floor(self):
        r=calculate(replace(T,equity=95500,risk_pct=5),F)
        self.assertEqual(r["daily_floor"],95000);self.assertEqual(r["total_floor"],90000);self.assertEqual(r["units"],99)
        self.assertEqual(calculate(replace(T,equity=95000),F)["units"],0)
    def test_trailing_and_override(self):
        f=replace(F,drawdown="intraday",peak=108000,cap_at_initial=True)
        self.assertEqual(calculate(T,f)["total_floor"],98000)
        self.assertEqual(calculate(T,replace(f,peak=120000))["total_floor"],100000)
        self.assertEqual(calculate(T,replace(f,official_total_floor=99900))["units"],19)
        with self.assertRaises(ValueError):calculate(T,replace(f,peak=99000))
    def test_open_risk_lot_cap(self):
        r=calculate(replace(T,open_risk=100,buffer=100,step=5,min_units=5,max_units=32))
        self.assertEqual(r["units"],30)
        self.assertEqual(calculate(replace(T,open_risk=1000))["units"],0)
    def test_best_day_trade_and_period_rules(self):
        f=replace(F,best_day=6000,consistency_pct=50,max_daily_trades=2,today_trades=1,remaining_days=2)
        r=calculate(T,f)
        self.assertEqual(r["target_balance"],112000);self.assertEqual(r["min_wins"],6)
        self.assertEqual(r["lower_bound_trades"],10);self.assertEqual(r["period_capacity"],3)
        self.assertTrue(r["capacity_conflict"])
        self.assertEqual(calculate(T,replace(f,today_trades=2))["units"],0)
        self.assertEqual(calculate(T,replace(f,historical_breach=True))["units"],0)
    def test_daily_profit_cap_and_negative_expectancy(self):
        r=calculate(T,replace(F,max_daily_profit=1000,today_pnl=500))
        self.assertEqual(r["units"],50)
        self.assertIsNone(calculate(replace(T,win_pct=0),F)["mean_trades"])
    def test_loss_streak_and_qualifying_days(self):
        r=calculate(replace(T,equity=95500,risk_pct=5,planned_loss_streak=3),F)
        self.assertEqual(r["units"],33)
        r=calculate(T,replace(F,min_profitable_days=3,completed_profitable_days=1,min_profitable_day_amount=3000,max_daily_trades=1))
        self.assertEqual(r["profitable_days_left"],2)
        self.assertEqual(r["wins_per_profitable_day"],2)
        self.assertTrue(r["capacity_conflict"])
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):calculate(replace(T,stop=110))
        with self.assertRaises(ValueError):calculate(replace(T,equity=float("nan")))
    def test_calendar_dates(self):
        ref=datetime(2026,12,19,22,30,tzinfo=timezone.utc)
        rows=event_rows([{"release_at":"2026-12-19T23:00:00Z","event":"CPI","basis":"EXPECTED"}],
                        [{"published_at":"2026-12-19T21:00:00Z","title":"Test"}],"Europe/Nicosia",ref)
        self.assertEqual(rows[1]["Gün"],"2026-12-20")
        self.assertIn("teyit",rows[1]["Uyarı"])
    def test_evidence_errors(self):
        rows=evidence_errors({"intelligence":{"errors":{"macro":"403"},"chain":{"ETH":{"status":"UNAVAILABLE"}}}},
                             {"outcomes":[{"asset":"NQ","frame":"1d","status":"UNAVAILABLE","error":"missing"}]},
                             {"status":"UNAVAILABLE","error":"timeout"},{"modes":{"archive":{"status":"PARTIAL"}}},{"market":"timeout"})
        self.assertGreaterEqual(len(rows),5)
