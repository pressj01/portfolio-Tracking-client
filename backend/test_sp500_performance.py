"""The Dashboard's S&P 500 card around the turn of the year.

On Jan 1 the market is closed and the new year has no bar yet. The route used
to answer 502 "No YTD data" until the first session, which broke the
Dashboard's card and the page smoke tests every New Year's Day.
"""

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as module
from routes import sp500


class _Ticker:
    def __init__(self, closes):
        self.closes = closes
        self.requests = []

    def history(self, start, end):
        self.requests.append((start, end))
        index = pd.DatetimeIndex(list(self.closes), tz="America/New_York")
        frame = pd.DataFrame({"Close": list(self.closes.values())}, index=index)
        return frame[(frame.index >= pd.Timestamp(start, tz="America/New_York"))
                     & (frame.index < pd.Timestamp(end, tz="America/New_York"))]


# Made-up index levels.
CLOSES = {
    "2025-12-30": 90.0,
    "2025-12-31": 100.0,
    "2026-06-15": 105.0,
    "2026-12-30": 118.0,
    "2026-12-31": 120.0,
}


class Sp500PerformanceTest(unittest.TestCase):
    def setUp(self):
        self.ticker = _Ticker(dict(CLOSES))
        for item in (
            patch.object(module, "_yf_ticker", return_value=self.ticker),
            patch.object(module.yahoo_gateway, "call", side_effect=lambda fetch, **kwargs: fetch()),
            patch.object(module.app, "_db_initialized", True, create=True),
        ):
            item.start()
            self.addCleanup(item.stop)
        self.client = module.app.test_client()

    def get_on(self, moment):
        with patch.object(sp500, "_now", return_value=moment):
            response = self.client.get("/api/sp500-performance")
        return response.status_code, response.get_json()

    def test_new_years_day_reports_the_year_that_just_ended(self):
        status, data = self.get_on(dt.datetime(2027, 1, 1, 10))

        self.assertEqual(status, 200, data)
        self.assertEqual(data["price"], 120.0)
        self.assertEqual(data["ytd_pct"], 20.0)
        self.assertEqual(data["day_pct"], round((120 - 118) / 118 * 100, 2))
        # The request reached back to the prior year's last close.
        self.assertLess(self.ticker.requests[0][0], dt.datetime(2025, 12, 31))

    def test_first_session_before_its_bar_is_zero_not_an_error(self):
        status, data = self.get_on(dt.datetime(2027, 1, 4, 8))

        self.assertEqual(status, 200, data)
        self.assertEqual(data["price"], 120.0)
        self.assertEqual(data["ytd_pct"], 0.0)

    def test_first_session_counts_from_the_prior_year_close(self):
        self.ticker.closes["2027-01-04"] = 126.0
        status, data = self.get_on(dt.datetime(2027, 1, 4, 17))

        self.assertEqual(status, 200, data)
        self.assertEqual(data["ytd_pct"], 5.0)
        self.assertEqual(data["day_pct"], 5.0)

    def test_year_end_measures_the_current_year(self):
        status, data = self.get_on(dt.datetime(2026, 12, 31, 17))

        self.assertEqual(status, 200, data)
        self.assertEqual(data["ytd_pct"], 20.0)

    def test_no_data_is_still_an_error(self):
        self.ticker.closes = {}
        status, data = self.get_on(dt.datetime(2027, 1, 1, 10))

        self.assertEqual(status, 502)
        self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
