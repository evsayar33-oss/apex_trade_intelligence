import unittest
from datetime import datetime,timezone,timedelta
from apex.dashboard import age_minutes,asset_card,coverage_matrix,safe_url,status_for,number

class DashboardPresentationTest(unittest.TestCase):
    def test_exact_coverage(self):
        matrix=coverage_matrix({"BTC|BTCUSDT|a|5m":{"measured":3},"BTC|BTCUSDT|b|5m":{"measured":2},
                                "BTC|BTCUSDT|a|15m":{"measured":0},"fake|x|a|5m":{"measured":1}})
        self.assertEqual(sum(v==2 for row in matrix for v in row),1)
        self.assertEqual(sum(v==1 for row in matrix for v in row),1)
        self.assertEqual(len(matrix),7)
        self.assertTrue(all(len(r)==7 for r in matrix))
    def test_unknown_stale_and_future(self):
        now=datetime.now(timezone.utc)
        self.assertIsNone(age_minutes("invalid",now))
        self.assertIsNone(age_minutes((now+timedelta(minutes=1)).isoformat(),now))
        self.assertEqual(age_minutes((now-timedelta(minutes=46)).isoformat(),now),46)
        row={"decision":{"status":"MANUAL_REVIEW","signal_permission":True}}
        self.assertEqual(status_for(row,False)[0],"Eski / eksik gözlem")
        self.assertEqual(status_for(row,True)[0],"Manuel inceleme")
    def test_escaped_payload(self):
        html=asset_card("BTC",{"data":{"instrument":"<script>x</script>"}},False)
        self.assertNotIn("<script>",html)
        self.assertIn("&lt;script&gt;",html)
        self.assertIsNone(safe_url("javascript:alert(1)"))
        self.assertIsNone(number(float("nan")))
