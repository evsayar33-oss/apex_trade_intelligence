import unittest

from apex.terminal_tables import evidence_errors


class TerminalDiagnosticTests(unittest.TestCase):
    def test_partial_book_venue_errors_remain_visible(self):
        data = {"intelligence": {
            "order_books": {
                "BTC": {
                    "status": "OBSERVED",
                    "venues_observed": 2,
                    "errors": {"bybit": "HTTP 403"},
                },
            },
        }}
        rows = evidence_errors(
            data,
            {"cells": {}, "outcomes": []},
            {"status": "OBSERVED"},
            {"modes": {}},
            {},
        )
        self.assertIn(
            ("BTC spot order book / bybit", "HTTP 403"),
            {(row["Bileşen"], row["Kanıt"]) for row in rows},
        )


if __name__ == "__main__":
    unittest.main()
