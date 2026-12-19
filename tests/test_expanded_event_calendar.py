import unittest

import pandas as pd

from apex.calendar_extra import parse_census_retail
from apex.events import BLS_SCHEDULES, parse_bls
from apex.terminal_tables import classify_event


class ExpandedEventCalendarTests(unittest.TestCase):
    def setUp(self):
        self.now = pd.Timestamp("2026-12-19T12:00:00Z")

    def test_jolts_schedule_parser_keeps_published_eastern_clock(self):
        title, _ = BLS_SCHEDULES["JOLTS"]
        html = (
            "Schedule of Releases for the Job Openings and Labor Turnover Survey"
            '<table><tr class="release-list-even-row">'
            "<td>November 2026</td><td>Jan. 05, 2027</td><td>10:00 AM</td>"
            "</tr></table>"
        )
        parsed = parse_bls(html, title)
        release = parsed["November 2026"]
        self.assertEqual(release, pd.Timestamp("2027-01-05T15:00:00Z"))

    def test_census_retail_uses_advance_report_clock_and_not_later_table(self):
        html = """
        <h2>Advance Monthly Retail Trade Report</h2>
        <table>
          <tr><th>Data Month</th><th>Release Date at 8:30 am</th></tr>
          <tr><td>December 2026</td><td>January 15, 2027</td></tr>
        </table>
        <h2>Monthly Retail Trade Report</h2>
        <table>
          <tr><th>Data Month</th><th>Release Date at 8:30 am for sales</th></tr>
          <tr><td>December 2026</td><td>February 17, 2027</td></tr>
        </table>
        """
        events = parse_census_retail(html, self.now)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event"], "US_RETAIL_SALES")
        self.assertEqual(events[0]["release_at"], "2027-01-15T13:30:00+00:00")
        self.assertEqual(events[0]["basis"], "OFFICIAL_CENSUS_ADVANCE_RETAIL_SCHEDULE")

    def test_new_macro_events_route_to_usd_and_assets(self):
        jolts_usd, jolts_assets = classify_event({"event": "JOLTS", "assets": ["ALL"]}, "Takvim")
        retail_usd, retail_assets = classify_event({"event": "US_RETAIL_SALES", "assets": ["USD", "ALL"]}, "Takvim")
        self.assertTrue(jolts_usd)
        self.assertTrue(retail_usd)
        self.assertFalse(jolts_assets)
        self.assertFalse(retail_assets)


if __name__ == "__main__":
    unittest.main()
