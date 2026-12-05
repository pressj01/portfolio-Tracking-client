import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from market_calendar import is_nyse_trading_day, nyse_closure_reason, nyse_session_close_hour


class NyseMarketCalendarTest(unittest.TestCase):
    def test_memorial_day_2026_is_closed(self):
        self.assertFalse(is_nyse_trading_day("2026-05-25"))
        self.assertEqual(nyse_closure_reason("2026-05-25"), "Memorial Day")

    def test_regular_weekday_before_memorial_day_is_open(self):
        self.assertTrue(is_nyse_trading_day("2026-05-22"))
        self.assertIsNone(nyse_closure_reason("2026-05-22"))

    def test_observed_independence_day_2026_is_closed(self):
        self.assertFalse(is_nyse_trading_day("2026-07-03"))
        self.assertEqual(nyse_closure_reason("2026-07-03"), "Independence Day")

    def test_weekends_are_closed(self):
        self.assertFalse(is_nyse_trading_day("2026-05-23"))
        self.assertEqual(nyse_closure_reason("2026-05-23"), "weekend")


class NyseSessionCloseHourTest(unittest.TestCase):
    def test_known_early_closes_end_at_one(self):
        for day in ("2023-07-03", "2024-07-03", "2024-11-29", "2024-12-24",
                    "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27", "2026-12-24"):
            self.assertEqual(nyse_session_close_hour(day), 13, day)

    def test_regular_and_closed_days_end_at_four(self):
        # 2026-07-03 is the observed holiday, not an early close.
        for day in ("2026-12-04", "2026-11-25", "2026-07-02", "2026-07-03", "2026-12-23"):
            self.assertEqual(nyse_session_close_hour(day), 16, day)


if __name__ == "__main__":
    unittest.main()
