"""A price refresh uses SnapTrade only as a backup (docs/snaptrade-personal.md).

Which holdings may be priced at all (Owner's Schwab accounts, fresh USD data)
is tested in test_snaptrade_personal.py. Here: the refresh asks only about
holdings no provider priced, applies an answer to that holding's own row only,
never replaces a provider's price, and carries on when SnapTrade fails.
Made-up portfolios, tickers and prices.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import test_extended_hours_prices as harness
from routes import refresh as refresh_routes


class FakeSnapTrade:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.asked = answer or {}, error, []

    def backup_prices(self, holdings):
        holdings = list(holdings)
        self.asked.append(sorted(holdings))
        if self.error:
            raise self.error
        return {key: value for key, value in self.answer.items() if key in holdings}, None


class SnapTradeBackupRefreshTest(harness._Base):
    def setUp(self):
        super().setUp()
        conn = self._get_connection()
        try:
            conn.execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Alpha', 1)")
            for pid, ticker, price in ((3, "UTF", 24.0), (3, "SWXYZ", 9.0), (2, "SWXYZ", 9.0)):
                conn.execute(
                    """INSERT INTO all_account_info
                       (ticker, profile_id, description, quantity, price_paid, current_price,
                        purchase_value, current_value, purchase_date, base_quantity, import_date,
                        div, div_frequency, reinvest)
                       VALUES (?, ?, ?, 10, 8, ?, 80, ?, '2026-01-02', 10, '2026-01-02', 0, 'M', 'N')""",
                    (ticker, pid, ticker, price, price * 10),
                )
            conn.commit()
        finally:
            conn.close()

    def _refresh(self, profile_id, fake):
        dates = pd.to_datetime(["2026-10-12", "2026-10-13"])
        batch = pd.concat({
            "Close": pd.DataFrame({"UTF": [24.11, 24.008]}, index=dates),
            "Dividends": pd.DataFrame({"UTF": [0.0, 0.0]}, index=dates),
        }, axis=1)

        def download(tickers, *args, **kwargs):
            symbols = tickers.split() if isinstance(tickers, str) else list(tickers)
            return batch if "UTF" in symbols else pd.DataFrame()

        report = {"sessions": (harness.PRIOR, harness.LATEST), "repriced": [], "stale": {}}
        with patch.object(refresh_routes, "snaptrade_personal", fake), \
                patch.object(app_module, "_chunked_yf_download", side_effect=download), \
                patch.object(app_module, "_yf_ticker", side_effect=lambda s, *a, **k: type("T", (), {"info": {}})()), \
                patch.object(app_module, "_align_refresh_sessions", return_value=report), \
                patch.object(app_module.yahoo_gateway, "call", side_effect=RuntimeError("offline")), \
                patch.object(app_module.yahoo_gateway, "recall", return_value=None), \
                patch.object(app_module.yahoo_gateway, "remember"):
            res = self.client.post(f"/api/refresh?profile_id={profile_id}")
        self.assertEqual(res.status_code, 200, res.get_json())
        return res.get_json()

    def _row(self, pid, ticker):
        conn = self._get_connection()
        try:
            return dict(conn.execute(
                "SELECT current_price, current_value FROM all_account_info WHERE profile_id = ? AND ticker = ?",
                (pid, ticker)).fetchone())
        finally:
            conn.close()

    def test_fills_only_the_unpriced_owner_holding(self):
        fake = FakeSnapTrade({(3, "SWXYZ"): {"price": 12.5, "as_of": "2026-10-13"},
                              (3, "UTF"): {"price": 99.0, "as_of": "2026-10-13"}})
        data = self._refresh(3, fake)
        self.assertEqual(fake.asked, [[(3, "SWXYZ")]])            # UTF had a Yahoo price: never asked
        self.assertEqual(self._row(3, "SWXYZ"), {"current_price": 12.5, "current_value": 125.0})
        self.assertAlmostEqual(self._row(3, "UTF")["current_price"], 24.008)
        self.assertEqual(data["price_failures"], [])
        self.assertEqual(data["price_backup"], [
            {"profile_id": 3, "ticker": "SWXYZ", "source": "snaptrade", "as_of": "2026-10-13"}])
        self.assertIn("used Schwab's, through SnapTrade: SWXYZ", data["message"])
        conn = self._get_connection()
        try:
            status = conn.execute("SELECT price, price_date FROM holding_refresh_status "
                                  "WHERE profile_id = 3 AND ticker = 'SWXYZ'").fetchone()
        finally:
            conn.close()
        self.assertEqual(tuple(status), (12.5, "2026-10-13"))

    def test_another_portfolio_with_the_same_ticker_keeps_its_gap(self):
        fake = FakeSnapTrade({(3, "SWXYZ"): {"price": 12.5, "as_of": "2026-10-13"}})
        data = self._refresh(2, fake)
        self.assertEqual(self._row(2, "SWXYZ")["current_price"], 9.0)
        self.assertEqual(data["price_failures"], ["SWXYZ"])
        self.assertEqual(data["price_backup"], [])

    def test_a_snaptrade_failure_leaves_the_refresh_as_it_was(self):
        data = self._refresh(3, FakeSnapTrade(error=RuntimeError("boom")))
        self.assertEqual(self._row(3, "SWXYZ")["current_price"], 9.0)
        self.assertEqual(data["price_failures"], ["SWXYZ"])
        self.assertIn("SnapTrade backup prices could not be read.", data["message"])

    def test_without_the_module_nothing_is_asked(self):
        data = self._refresh(3, None)
        self.assertEqual(data["price_failures"], ["SWXYZ"])
        self.assertEqual(data["price_backup"], [])


if __name__ == "__main__":
    unittest.main()
