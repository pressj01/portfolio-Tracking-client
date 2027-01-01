"""Preferred shares get their own dividend safety model.

They used to be scored 0: the broker spelling (BAC-PRO) was sent to Yahoo,
which knows only BAC-PO and answered with nothing, and a missing dividend
history alone scored zero. Even found, a preferred was scored like a common
stock, against EPS per common share and debt to equity.
"""
import datetime as dt
import unittest
from unittest.mock import patch

import pandas as pd

import dividend_safety


def _quarterly(years):
    today = dt.date.today()
    dates = pd.date_range(end=pd.Timestamp(today), periods=years * 4, freq="QE")
    return pd.Series([1.0] * len(dates), index=dates)


class _FakeTicker:
    def __init__(self, info, dividends):
        self.info = info
        self.dividends = dividends


class PreferredSafetyTest(unittest.TestCase):
    def _score(self, ticker, universe, holding=None):
        requested = []

        def fake_ticker(symbol, *args, **kwargs):
            requested.append(symbol)
            info, dividends = universe.get(symbol, ({}, pd.Series(dtype=float)))
            return _FakeTicker(info, dividends)

        with patch.object(dividend_safety.market_data, "ticker", side_effect=fake_ticker), \
                patch.object(dividend_safety.yahoo_gateway, "fetch",
                             side_effect=lambda kind, symbol, producer, **kw: (producer(), {})), \
                patch.object(dividend_safety.yahoo_gateway, "call", side_effect=lambda fn, **kw: fn()):
            payload = dividend_safety._build_payload(ticker, holding or {"current_annual_yield": 6.5})
        return payload, requested

    def test_broker_spelling_is_looked_up_as_yahoo_spells_it_and_scored_on_the_issuer(self):
        universe = {
            "BAC-PO": ({"dividendRate": 1.1, "trailingEps": 3.5, "debtToEquity": 900}, _quarterly(5)),
            "BAC": ({"dividendRate": 1.04, "trailingEps": 3.5, "payoutRatio": 0.3}, _quarterly(20)),
        }
        payload, requested = self._score("BAC-PRO", universe)

        self.assertEqual(requested, ["BAC-PO", "BAC"])
        self.assertEqual(payload["ticker"], "BAC-PRO")
        self.assertEqual(payload["score_model"], "preferred")
        self.assertEqual(payload["issuer_ticker"], "BAC")
        self.assertEqual(payload["payout_ratio_pct"], 30.0)
        self.assertEqual(payload["earnings_coverage"], 3.37)
        self.assertIsNone(payload["debt_to_equity"])
        self.assertEqual(payload["safety_score"], 100)
        self.assertEqual(payload["risk_level"], "Low")
        self.assertFalse(payload["cut_risk_flag"])
        self.assertEqual(payload["risk_reasons"], [])

    def test_a_strained_issuer_common_dividend_lowers_the_preferred_score(self):
        universe = {
            "XYZ-PA": ({}, _quarterly(2)),
            "XYZ": ({"dividendRate": 2.0, "trailingEps": 1.8, "payoutRatio": 1.11}, _quarterly(3)),
        }
        payload, _ = self._score("XYZ-PRA", universe)

        self.assertEqual(payload["score_model"], "preferred")
        self.assertLess(payload["safety_score"], 45)
        self.assertEqual(payload["risk_level"], "High")
        self.assertTrue(payload["cut_risk_flag"])
        self.assertEqual(payload["risk_reasons"], [
            "XYZ common payout ratio above 90%",
            "XYZ common dividend is not covered by EPS",
            "Short payment history for this preferred",
        ])

    def test_an_issuer_without_a_common_dividend_is_scored_on_profits_and_the_preferred_record(self):
        universe = {
            "ABC-PB": ({}, _quarterly(8)),
            "ABC": ({"trailingEps": 4.0}, pd.Series(dtype=float)),
        }
        payload, _ = self._score("ABC-PB", universe)

        self.assertEqual(payload["safety_score"], round(65 * 0.55 + 100 * 0.45))
        self.assertIsNone(payload["payout_ratio_pct"])
        self.assertEqual(payload["risk_reasons"], ["ABC pays no common dividend"])

    def test_without_issuer_data_only_the_preferred_record_counts(self):
        payload, _ = self._score("QQQX-PC", {"QQQX-PC": ({}, _quarterly(6))})

        self.assertEqual(payload["safety_score"], 100)
        self.assertEqual(payload["risk_reasons"], ["No data for issuer QQQX"])

    def test_common_stocks_and_dashless_tickers_are_not_preferreds(self):
        universe = {
            "BAC": ({"dividendRate": 1.04, "trailingEps": 3.5, "payoutRatio": 0.3}, _quarterly(20)),
            "JEPQ": ({"dividendRate": 5.0, "trailingEps": 20.0, "payoutRatio": 0.25}, _quarterly(4)),
        }
        self.assertEqual(self._score("BAC", universe)[0]["score_model"], "stock")
        self.assertNotEqual(self._score("JEPQ", universe)[0]["score_model"], "preferred")


class BankCommonStockTest(unittest.TestCase):
    def test_jpmorgan_chase_shares_are_a_stock_not_an_option_income_fund(self):
        self.assertFalse(dividend_safety._is_option_income_fund(
            {"quoteType": "EQUITY", "longName": "JPMorgan Chase & Co."}, {"ticker": "JPM"}))
        self.assertTrue(dividend_safety._is_option_income_fund(
            {"quoteType": "ETF", "longName": "JPMorgan Nasdaq Equity Premium Income ETF"}, {"ticker": "XYZQ"}))


class PreferredSymbolTest(unittest.TestCase):
    def test_issuer_comes_from_the_yahoo_spelling(self):
        self.assertEqual(dividend_safety._preferred_issuer("JPM-PL"), "JPM")
        self.assertEqual(dividend_safety._preferred_issuer("BRK-B"), None)
        self.assertEqual(dividend_safety._preferred_issuer("JEPQ"), None)
        self.assertEqual(dividend_safety._preferred_issuer("PFF"), None)


if __name__ == "__main__":
    unittest.main()
