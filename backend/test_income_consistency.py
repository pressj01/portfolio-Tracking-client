"""Every screen reports the same annual income for a steady portfolio.

Annual income is worked out in several places: the Dashboard (the Dividend
Calendar's next twelve months), Cash Flow, Holdings and Dividend Analysis
(each holding's stored estimate). They use different methods, so on a real
portfolio whose payouts change they can differ. On a portfolio that pays the
same amount on schedule they must not, in any account or aggregate view. A
screen that double counts a position, keeps a sold one or misses an account
fails here. Figures are made up.

src/utils/incomeConsistency.test.mjs checks the frontend totals from the same
rows.
"""
import datetime
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as app_module
import database

FREQUENCY = {"M": 12, "W": 52, "Q": 4}

# profile, ticker, shares, price, payout per share, frequency
POSITIONS = [
    (1, "MTHLY", 100, 10.0, 0.10, "M"),
    (1, "WEEKY", 200, 20.0, 0.05, "W"),
    (1, "QTRLY", 50, 40.0, 0.60, "Q"),
    (2, "MTHLY", 40, 10.0, 0.10, "M"),
    (2, "SOLDX", 0, 10.0, 0.20, "M"),
]
# Expected annual income per view.
EXPECTED = {
    "profile_id=1": 120.0 + 520.0 + 120.0,
    "profile_id=2": 48.0,
    "aggregate_id=10": 120.0 + 520.0 + 120.0 + 48.0,
}


class SteadyPortfolioIncomeConsistencyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = self._get_connection()
        database.ensure_tables_exist(conn)
        conn.execute("INSERT OR REPLACE INTO profiles (id, name) VALUES (1, 'Main')")
        conn.execute("INSERT OR REPLACE INTO profiles (id, name) VALUES (2, 'IRA')")
        conn.execute("INSERT INTO aggregates (id, name) VALUES (10, 'Both')")
        conn.executemany("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (10, ?)", [(1,), (2,)])
        today = datetime.date.today()

        def ago(days):
            return (today - datetime.timedelta(days=days)).strftime("%m/%d/%y")

        recent_ex = {"M": 10, "W": 3, "Q": 30}
        for pid, ticker, shares, price, payout, freq in POSITIONS:
            annual = payout * FREQUENCY[freq] * shares
            conn.execute(
                """INSERT INTO all_account_info
                   (ticker, profile_id, description, quantity, current_price, current_value,
                    price_paid, purchase_value, div, div_frequency, ex_div_date, div_pay_date,
                    estim_payment_per_year, approx_monthly_income, purchase_date, classification_type)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ETF')""",
                (ticker, pid, f"{ticker} Income Fund", shares, price, shares * price, price,
                 shares * price, payout, freq, ago(recent_ex[freq]), ago(recent_ex[freq] - 1),
                 annual, annual / 12, ago(800)),
            )
        conn.commit()
        conn.close()

        self._orig = (app_module.get_connection, app_module.app.testing,
                      getattr(app_module.app, "_db_initialized", False))
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        app_module._clear_dividend_event_caches()
        self.client = app_module.app.test_client()
        import diversification
        import income_concentration
        self.offline = [
            # Income Concentration reads config's connection, not app.py's.
            patch.object(income_concentration, "get_connection", self._get_connection),
            patch.object(diversification, "get_connection", self._get_connection),
            patch.object(app_module, "_yf_div_pay_dates", return_value={}),
            patch.object(app_module, "_fetch_official_distribution_snapshot", return_value=None),
        ]
        for p in self.offline:
            p.start()

    def tearDown(self):
        for p in self.offline:
            p.stop()
        app_module.get_connection, app_module.app.testing, app_module.app._db_initialized = self._orig
        app_module._clear_dividend_event_caches()
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _get(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return response.get_json()

    def _annual_incomes(self, scope):
        app_module._clear_dividend_event_caches()
        holdings = self._get(f"/api/holdings?{scope}")
        analysis = self._get(f"/api/dividend-analysis/data?{scope}")
        return {
            "Dashboard (calendar, next 12 months)":
                self._get(f"/api/div-calendar/forward-income?{scope}")["annual_income"],
            "Cash Flow": self._get(f"/api/cash-flow/summary?{scope}")["summary"]["portfolio_annual_income"],
            "Holdings": sum(float(r.get("estim_payment_per_year") or 0)
                            for r in holdings if float(r.get("quantity") or 0) > 0),
            "Dividend Analysis": analysis["totals"]["estim_payment_per_year"]
            if "totals" in analysis else analysis["estim_payment_per_year"],
        }

    def test_every_screen_reports_the_same_annual_income(self):
        for scope, expected in EXPECTED.items():
            with self.subTest(scope=scope):
                incomes = self._annual_incomes(scope)
                for screen, value in incomes.items():
                    self.assertAlmostEqual(float(value), expected, places=2, msg=f"{screen} ({scope}): {incomes}")

    def test_planning_screens_report_the_same_annual_income(self):
        for scope, expected in EXPECTED.items():
            with self.subTest(scope=scope):
                app_module._clear_dividend_event_caches()
                forward = self._get(f"/api/div-calendar/forward-income?{scope}")
                sandbox = self._get(f"/api/what-if?{scope}")
                concentration = self._get(f"/api/income-concentration?{scope}")
                incomes = {
                    "Dashboard (planning)": forward["planning_annual_income"],
                    "What-If": sum(float(p["estim_payment_per_year"] or 0) for p in sandbox["positions"]),
                    "Income Concentration": concentration["annual_income"],
                }
                for screen, value in incomes.items():
                    self.assertAlmostEqual(float(value), expected, places=2, msg=f"{screen} ({scope}): {incomes}")

    def test_planning_income_follows_the_calendar_and_holdings_keep_the_trailing_rate(self):
        # MTHLY's declared payout is now $0.10 a month ($120 a year on 100
        # shares) while its stored trailing-year estimate still says $150.
        conn = self._get_connection()
        conn.execute("UPDATE all_account_info SET estim_payment_per_year = 150, approx_monthly_income = 12.5 "
                     "WHERE ticker = 'MTHLY' AND profile_id = 1")
        conn.commit()
        conn.close()
        app_module._clear_dividend_event_caches()
        scope = "profile_id=1"
        forward = self._get(f"/api/div-calendar/forward-income?{scope}")
        self.assertEqual(forward["ticker_income"]["MTHLY"], 120.0)
        self.assertEqual(forward["planning_annual_income"], 760.0)
        self.assertEqual(forward["estimated_tickers"], [])
        cash_flow = self._get(f"/api/cash-flow/summary?{scope}")["summary"]
        self.assertAlmostEqual(cash_flow["portfolio_annual_income"], 760.0, places=2)
        sandbox = self._get(f"/api/what-if?{scope}")
        mthly = [p for p in sandbox["positions"] if p["ticker"] == "MTHLY"][0]
        self.assertAlmostEqual(mthly["estim_payment_per_year"], 120.0, places=2)
        self.assertEqual(mthly["trailing_estim_payment_per_year"], 150.0)
        concentration = self._get(f"/api/income-concentration?{scope}")
        row = [p for p in concentration["positions"] if p["ticker"] == "MTHLY"][0]
        self.assertEqual((row["income"], row["trailing_income"]), (120.0, 150.0))
        holdings = [h for h in self._get(f"/api/holdings?{scope}") if h["ticker"] == "MTHLY"]
        self.assertEqual(holdings[0]["estim_payment_per_year"], 150.0)

    def test_a_fund_the_calendar_does_not_project_keeps_its_stored_estimate(self):
        from routes import dividend_calendar
        result = {"ticker_income": {"MTHLY": 120.0}}
        holdings = [{"ticker": "MTHLY", "annual_income": 150.0}, {"ticker": "HANDX", "annual_income": 36.0},
                    {"ticker": "ZERO", "annual_income": 0}]
        planned = dividend_calendar._with_planning_income(result, holdings)
        self.assertEqual(planned["planning_ticker_income"], {"HANDX": 36.0, "MTHLY": 120.0})
        self.assertEqual(planned["planning_annual_income"], 156.0)
        self.assertEqual(planned["estimated_tickers"], ["HANDX"])

    def test_planning_income_is_split_across_accounts_by_shares(self):
        from routes import dividend_calendar
        rows = [{"ticker": "MTHLY", "quantity": 75, "estim_payment_per_year": 100},
                {"ticker": "MTHLY", "quantity": 25, "estim_payment_per_year": 50},
                {"ticker": "OTHER", "quantity": 5, "estim_payment_per_year": None}]
        dividend_calendar.apportion_planning_income(rows, {"by_ticker": {"MTHLY": 120.0}})
        self.assertEqual([r["estim_payment_per_year"] for r in rows], [90.0, 30.0, None])
        self.assertEqual([r["trailing_estim_payment_per_year"] for r in rows], [100, 50, None])

    def test_calendar_income_per_fund_matches_the_holdings(self):
        app_module._clear_dividend_event_caches()
        calendar = self._get("/api/div-calendar/forward-income?aggregate_id=10")["ticker_income"]
        self.assertEqual(calendar, {"MTHLY": 168.0, "WEEKY": 520.0, "QTRLY": 120.0})


class MonthEndPaymentStaysInItsMonthTest(unittest.TestCase):
    """The steady-portfolio test above first failed because of this, on a date
    when a quarterly fund's next February payment fell on a Sunday."""

    def test_weekend_month_end_rolls_back_not_into_the_next_month(self):
        from routes import dividend_calendar
        project = dividend_calendar._project_cyclical_payment_date
        D = datetime.date
        # Paid on 30 November; 28 February 2027 is a Sunday.
        self.assertEqual(project([D(2026, 11, 30)], None, "Q", 2027, 2), D(2027, 2, 26))
        # With a longer history the day-of-month pattern applies the same rule.
        history = [D(2026, 2, 27), D(2026, 5, 29), D(2026, 8, 31), D(2026, 11, 30)]
        self.assertEqual(project(history, None, "Q", 2027, 2), D(2027, 2, 26))
        # A weekend that isn't at month end still moves forward.
        self.assertEqual(project([D(2026, 11, 14)], None, "Q", 2027, 2), D(2027, 2, 15))
        self.assertEqual(dividend_calendar._business_date_in_month(D(2027, 10, 31)), D(2027, 10, 29))


if __name__ == "__main__":
    unittest.main()
