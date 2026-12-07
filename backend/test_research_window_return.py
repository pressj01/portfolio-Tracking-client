import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import _research_multi_period_return_rows, _research_window_return


def _series(rows):
    dates, values = zip(*rows)
    return pd.Series(values, index=pd.to_datetime(list(dates)), dtype=float)


class ResearchWindowReturnTest(unittest.TestCase):
    def test_ytd_starts_from_the_prior_year_close(self):
        # COWS, adjusted: Dec 31 33.269 -> Jan 2 33.45 -> Dec 4 42.007.
        series = _series([
            ("2025-12-30", 33.1), ("2025-12-31", 33.269),
            ("2026-01-02", 33.45), ("2026-12-04", 42.007),
        ])
        self.assertEqual(_research_window_return(series, "2026-01-01"), 26.26)

    def test_weekend_start_uses_the_friday_close(self):
        series = _series([("2026-11-06", 100.0), ("2026-11-09", 102.0), ("2026-12-07", 110.0)])
        # Start Sat Nov 7: base is Friday's 100, not Monday's 102.
        self.assertEqual(_research_window_return(series, "2026-11-07"), 10.0)

    def test_trading_day_start_uses_that_days_close(self):
        series = _series([("2026-11-03", 90.0), ("2026-11-04", 100.0), ("2026-12-04", 105.0)])
        self.assertEqual(_research_window_return(series, "2026-11-04"), 5.0)

    def test_start_before_first_observation_begins_at_inception(self):
        series = _series([("2023-10-01", 20.0), ("2026-10-01", 40.0)])
        self.assertEqual(_research_window_return(series, "2020-01-01"), 100.0)

    def test_annualized_window_counts_from_the_base_close(self):
        series = _series([("2021-12-03", 100.0), ("2021-12-06", 101.0), ("2026-12-04", 200.0)])
        # Start Sat Dec 4, 2021: base Fri Dec 3, 1,827 days to double
        # (+14.86%/yr). Monday's 101 base would give about 14.6%.
        self.assertEqual(_research_window_return(series, "2021-12-04", annualize=True), 14.86)

    def test_multi_period_ytd_row_uses_the_prior_year_close(self):
        series = _series([
            ("2025-11-04", 30.0), ("2025-12-31", 33.269),
            ("2026-01-02", 33.45), ("2026-12-04", 42.007),
        ])
        rows = _research_multi_period_return_rows({"COWS": series}, common_window=False)
        ytd = next(row for row in rows if row["label"] == "YTD")
        self.assertEqual(ytd["returns"]["COWS"], 26.26)


if __name__ == "__main__":
    unittest.main()
