import os
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import pandas as pd

import market_data_provider as provider
import app as app_module


class FakeResponse:
    def __init__(self, status=200, payload=None, text="", headers=None):
        self.status_code = status
        self._payload = payload
        self.text = text
        self.headers = headers or {}

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def tiingo_prices(close=100.0):
    return [
        {
            "date": "2026-09-24T00:00:00.000Z",
            "open": close - 1,
            "high": close + 1,
            "low": close - 2,
            "close": close,
            "volume": 1000,
            "adjOpen": close - 1,
            "adjHigh": close + 1,
            "adjLow": close - 2,
            "adjClose": close,
            "adjVolume": 1000,
            "divCash": 0.25,
            "splitFactor": 1.0,
        }
    ]


class MarketDataProviderTests(unittest.TestCase):
    def setUp(self):
        provider.invalidate_config()
        provider.reset_runtime_status()

    def _enabled_config(self):
        return {
            "requested": True,
            "token": "valid-token",
            "key_configured": True,
            "key_valid": True,
            "enabled": True,
            "mode": provider.TIINGO_HYBRID_MODE,
        }

    def test_config_requires_checkbox_token_and_matching_validation_hash(self):
        handle, path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        try:
            conn = sqlite3.connect(path)
            conn.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
            conn.executemany(
                "INSERT INTO settings (key, value) VALUES (?, ?)",
                [
                    (provider.USE_TIINGO_KEY, "false"),
                    (provider.TIINGO_TOKEN_KEY, "abc123"),
                    (provider.TIINGO_VALIDATED_HASH_KEY, provider.token_hash("abc123")),
                ],
            )
            conn.commit()
            conn.close()

            def connect():
                opened = sqlite3.connect(path)
                opened.row_factory = sqlite3.Row
                return opened

            with patch.object(provider, "get_connection", side_effect=connect):
                disabled = provider.provider_config(force=True)
                self.assertFalse(disabled["enabled"])
                conn = connect()
                conn.execute(
                    "UPDATE settings SET value='true' WHERE key=?",
                    (provider.USE_TIINGO_KEY,),
                )
                conn.execute(
                    "UPDATE settings SET value='wrong-hash' WHERE key=?",
                    (provider.TIINGO_VALIDATED_HASH_KEY,),
                )
                conn.commit()
                conn.close()
                mismatch = provider.provider_config(force=True)
                self.assertFalse(mismatch["enabled"])
                conn = connect()
                conn.execute(
                    "UPDATE settings SET value=? WHERE key=?",
                    (provider.token_hash("abc123"), provider.TIINGO_VALIDATED_HASH_KEY),
                )
                conn.commit()
                conn.close()
                enabled = provider.provider_config(force=True)
                self.assertTrue(enabled["enabled"])
                self.assertNotIn("token", enabled)
        finally:
            os.unlink(path)

    def test_yahoo_is_primary_when_tiingo_is_not_enabled(self):
        yahoo = Mock(return_value=pd.DataFrame({"Close": [10.0]}))
        with patch.object(provider, "tiingo_enabled", return_value=False), \
             patch.object(provider.requests, "get") as request_get:
            frame = provider.download("ABC", yahoo_fetch=yahoo, period="5d")
        request_get.assert_not_called()
        yahoo.assert_called_once()
        self.assertEqual(frame.attrs["market_data_sources"], {"ABC": "yahoo"})

    def test_valid_opt_in_uses_tiingo_without_yahoo(self):
        # This is a routing test: keep the request on the fixture's date range
        # instead of letting a rolling 5d window expire as the calendar advances.
        yahoo = Mock(return_value=pd.DataFrame({"Close": [9.0]}))
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", return_value=FakeResponse(payload=tiingo_prices())):
            frame = provider.download(
                "ABC", yahoo_fetch=yahoo, period="5d", start="2026-09-19", end="2026-09-26",
                auto_adjust=False, actions=True
            )
        yahoo.assert_not_called()
        self.assertAlmostEqual(float(frame["Close"].iloc[-1]), 100.0)
        self.assertAlmostEqual(float(frame["Dividends"].iloc[-1]), 0.25)
        self.assertEqual(frame.attrs["market_data_sources"], {"ABC": "tiingo"})

    @staticmethod
    def _split_history():
        """A 3-for-1 split on day 2: raw quotes step down, adjClose is smooth."""
        def row(date, close, volume, div, split, adj):
            return {
                "date": f"{date}T00:00:00.000Z",
                "open": close - 1, "high": close + 1, "low": close - 2,
                "close": close, "volume": volume,
                "adjOpen": adj - 1, "adjHigh": adj + 1, "adjLow": adj - 2,
                "adjClose": adj, "adjVolume": volume,
                "divCash": div, "splitFactor": split,
            }
        return [
            row("2026-09-22", 300.0, 1000, 0.9, 1.0, 97.0),
            row("2026-09-23", 100.0, 3000, 0.0, 3.0, 100.0),
            row("2026-09-24", 101.0, 3000, 0.0, 1.0, 101.0),
        ]

    def test_unadjusted_tiingo_history_is_restated_across_a_split_like_yahoo(self):
        # Yahoo's unadjusted Close is already split-adjusted; Tiingo's raw close
        # is not. Left alone, a 3:1 split read as a -67% one-day crash in every
        # return chart that uses auto_adjust=False (SCHD/SCHG in the ETF comparer).
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", return_value=FakeResponse(payload=self._split_history())):
            frame = provider.download(
                "ABC", yahoo_fetch=Mock(), start="2026-09-15", end="2026-09-30",
                auto_adjust=False, actions=True,
            )
        self.assertEqual([round(v, 6) for v in frame["Close"]], [100.0, 100.0, 101.0])
        self.assertEqual([round(v, 6) for v in frame["Open"]], [round(299.0 / 3, 6), 99.0, 100.0])
        self.assertEqual([round(v, 6) for v in frame["High"]], [round(301.0 / 3, 6), 101.0, 102.0])
        self.assertEqual([round(v, 6) for v in frame["Low"]], [round(298.0 / 3, 6), 98.0, 99.0])
        # Volume is restated the other way: the same money traded in more shares.
        self.assertEqual(list(frame["Volume"]), [3000.0, 3000.0, 3000.0])
        # The per-share dividend is restated with the price, so a reinvested
        # dividend buys the same fraction of the fund before and after.
        self.assertAlmostEqual(float(frame["Dividends"].iloc[0]), 0.3)
        self.assertAlmostEqual(float(frame["Dividends"].iloc[0] / frame["Close"].iloc[0]), 0.9 / 300.0)
        # The action column still marks the split itself, and Adj Close is untouched.
        self.assertEqual(list(frame["Stock Splits"]), [0.0, 3.0, 0.0])
        self.assertEqual(list(frame["Adj Close"]), [97.0, 100.0, 101.0])

    def test_total_return_through_a_split_has_no_step(self):
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", return_value=FakeResponse(payload=self._split_history())):
            frame = provider.download(
                "ABC", yahoo_fetch=Mock(), start="2026-09-15", end="2026-09-30",
                auto_adjust=False, actions=True,
            )
        total = app_module._blend_price_drip(frame["Close"], frame["Dividends"], 1.0)
        # Day 1 -> day 2 is flat in price and the day-1 dividend is reinvested
        # at the restated price: 1.003 shares at 100 == 100.3, not a crash to ~33.
        self.assertAlmostEqual(float(total.iloc[1]), 100.3, places=6)

    def test_split_after_the_window_end_still_restates_rows_inside_it(self):
        history = self._split_history()
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", return_value=FakeResponse(payload=history)):
            frame = provider.download(
                "ABC", yahoo_fetch=Mock(), start="2026-09-15", end="2026-09-23",
                auto_adjust=False,
            )
        # Only day 1 is inside the window, but the later split still applies.
        self.assertEqual([round(v, 6) for v in frame["Close"]], [100.0])

    def test_reverse_split_scales_older_prices_up(self):
        history = [
            {"date": "2026-09-22T00:00:00.000Z", "open": 5.0, "high": 5.0, "low": 5.0,
             "close": 5.0, "volume": 10000, "adjClose": 5.0, "divCash": 0.05, "splitFactor": 1.0},
            {"date": "2026-09-23T00:00:00.000Z", "open": 50.0, "high": 50.0, "low": 50.0,
             "close": 50.0, "volume": 1000, "adjClose": 50.0, "divCash": 0.0, "splitFactor": 0.1},
        ]
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", return_value=FakeResponse(payload=history)):
            frame = provider.download(
                "ABC", yahoo_fetch=Mock(), start="2026-09-15", end="2026-09-30",
                auto_adjust=False, actions=True,
            )
        self.assertEqual([round(v, 6) for v in frame["Close"]], [50.0, 50.0])
        self.assertAlmostEqual(float(frame["Dividends"].iloc[0]), 0.5)
        self.assertAlmostEqual(float(frame["Volume"].iloc[0]), 1000.0)

    def test_auto_adjusted_history_keeps_adjusted_prices_and_split_adjusts_dividends(self):
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", return_value=FakeResponse(payload=self._split_history())):
            frame = provider.download(
                "ABC", yahoo_fetch=Mock(), start="2026-09-15", end="2026-09-30",
                auto_adjust=True, actions=True,
            )
        self.assertEqual(list(frame["Close"]), [97.0, 100.0, 101.0])
        self.assertAlmostEqual(float(frame["Dividends"].iloc[0]), 0.3)

    def test_refusal_falls_back_to_yahoo_and_records_reason(self):
        yahoo_frame = pd.DataFrame(
            {"Close": [88.0]}, index=pd.to_datetime(["2026-09-24"])
        )
        yahoo = Mock(return_value=yahoo_frame)
        refusal = FakeResponse(status=403, payload={"detail": "Plan does not include this data"})
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", return_value=refusal):
            frame = provider.download("ABC", yahoo_fetch=yahoo, period="5d")
        yahoo.assert_called_once()
        self.assertAlmostEqual(float(frame["Close"].iloc[-1]), 88.0)
        self.assertEqual(frame.attrs["market_data_sources"], {"ABC": "yahoo_fallback"})
        self.assertEqual(frame.attrs["market_data_fallback_reasons"], {"ABC": "not_entitled"})
        self.assertEqual(provider.runtime_status()["yahoo_fallbacks"], 1)

    def test_mixed_portfolio_keeps_each_ticker_on_one_provider(self):
        def request_get(url, **_kwargs):
            if "/GOOD/" in url:
                return FakeResponse(payload=tiingo_prices(101.0))
            return FakeResponse(status=404, payload={"detail": "Ticker not found"})

        yahoo_frame = pd.DataFrame(
            {"Close": [55.0]}, index=pd.to_datetime(["2026-09-24"])
        )
        yahoo = Mock(return_value=yahoo_frame)
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get", side_effect=request_get):
            frame = provider.download(
                ["GOOD", "MISS"], yahoo_fetch=yahoo, period="5d", start="2026-09-19", end="2026-09-26",
                auto_adjust=False
            )
        self.assertIsInstance(frame.columns, pd.MultiIndex)
        self.assertAlmostEqual(float(frame[("Close", "GOOD")].dropna().iloc[-1]), 101.0)
        self.assertAlmostEqual(float(frame[("Close", "MISS")].dropna().iloc[-1]), 55.0)
        self.assertEqual(
            frame.attrs["market_data_sources"],
            {"GOOD": "tiingo", "MISS": "yahoo_fallback"},
        )

    def test_option_override_never_contacts_tiingo(self):
        yahoo = Mock(return_value=pd.DataFrame({"Close": [10.0]}))
        with patch.object(provider, "_load_config", return_value=self._enabled_config()), \
             patch.object(provider.requests, "get") as request_get:
            provider.download(
                "ABC", yahoo_fetch=yahoo, provider_override=provider.YAHOO_MODE, period="5d"
            )
        request_get.assert_not_called()
        yahoo.assert_called_once()

    def test_validation_rejects_bad_key(self):
        response = FakeResponse(status=401, payload={"detail": "Invalid token"})
        with patch.object(provider.requests, "get", return_value=response):
            with self.assertRaises(provider.TiingoError) as raised:
                provider.validate_token("bad-token")
        self.assertEqual(raised.exception.reason, "invalid_key")


class TodayBarFromYahooTests(unittest.TestCase):
    """Tiingo daily history ends at yesterday during the session; Yahoo fills today."""

    def setUp(self):
        provider.invalidate_config()
        provider.reset_runtime_status()
        self.config = {"requested": True, "token": "valid-token", "key_configured": True,
                       "key_valid": True, "enabled": True, "mode": provider.TIINGO_HYBRID_MODE}

    @staticmethod
    def _et(text):
        from market_calendar import eastern_now
        import datetime as dt
        naive = dt.datetime.fromisoformat(text)
        offset = eastern_now(naive.replace(tzinfo=dt.timezone.utc)).utcoffset()
        return naive.replace(tzinfo=dt.timezone(offset))

    @staticmethod
    def _tiingo(dates, close=100.0):
        return [{"date": f"{d}T00:00:00.000Z", "open": close, "high": close, "low": close, "close": close,
                 "volume": 10, "adjOpen": close, "adjHigh": close, "adjLow": close, "adjClose": close,
                 "adjVolume": 10, "divCash": 0.0, "splitFactor": 1.0} for d in dates]

    def _download(self, now, yahoo, **kwargs):
        payload = self._tiingo(["2026-12-08", "2026-12-09"])
        with patch.object(provider, "_load_config", return_value=self.config),              patch.object(provider.requests, "get", return_value=FakeResponse(payload=payload)),              patch.object(provider, "_now_et", return_value=self._et(now)):
            return provider.download(["AAA", "BBB"], yahoo_fetch=yahoo, start="2026-12-01", **kwargs)

    def test_session_day_adds_todays_bar_from_one_yahoo_request(self):
        live = pd.DataFrame(
            {("Close", "AAA"): [100.0, 97.0], ("Close", "BBB"): [100.0, 102.0],
             ("Open", "AAA"): [100.0, 99.0], ("Open", "BBB"): [100.0, 100.5]},
            index=pd.DatetimeIndex(["2026-12-09", "2026-12-10"], name="Date"))
        yahoo = Mock(return_value=live)
        frame = self._download("2026-12-10T12:30:00", yahoo)
        yahoo.assert_called_once()
        symbols, fetch = yahoo.call_args[0]
        self.assertEqual(sorted(symbols), ["AAA", "BBB"])
        self.assertEqual((fetch["period"], fetch["interval"]), ("5d", "1d"))
        self.assertNotIn("start", fetch)
        self.assertEqual(frame.index[-1], pd.Timestamp("2026-12-10"))
        self.assertAlmostEqual(float(frame[("Close", "AAA")].iloc[-1]), 97.0)
        self.assertAlmostEqual(float(frame[("Close", "BBB")].iloc[-2]), 100.0)  # Tiingo's history is kept
        self.assertEqual(frame.attrs["market_data_sources"], {"AAA": "tiingo+yahoo_today", "BBB": "tiingo+yahoo_today"})

    def test_no_yahoo_before_the_open_on_weekends_or_when_today_was_not_asked_for(self):
        for now, extra in (("2026-12-10T09:00:00", {}),          # before 09:30 ET
                           ("2026-12-12T12:00:00", {}),          # Saturday
                           ("2026-12-10T12:30:00", {"end": "2026-12-10"})):  # end is exclusive
            yahoo = Mock()
            frame = self._download(now, yahoo, **extra)
            yahoo.assert_not_called()
            self.assertEqual(frame.index[-1], pd.Timestamp("2026-12-09"))

    def test_yahoo_without_todays_bar_leaves_tiingo_history_alone(self):
        stale = pd.DataFrame({("Close", "AAA"): [100.0], ("Close", "BBB"): [100.0]},
                             index=pd.DatetimeIndex(["2026-12-09"], name="Date"))
        frame = self._download("2026-12-10T12:30:00", Mock(return_value=stale))
        self.assertEqual(frame.index[-1], pd.Timestamp("2026-12-09"))
        self.assertEqual(frame.attrs["market_data_sources"], {"AAA": "tiingo", "BBB": "tiingo"})

    def test_no_yahoo_once_tiingo_has_today(self):
        yahoo = Mock()
        with patch.object(provider, "_load_config", return_value=self.config),              patch.object(provider.requests, "get", return_value=FakeResponse(payload=self._tiingo(["2026-12-09", "2026-12-10"]))),              patch.object(provider, "_now_et", return_value=self._et("2026-12-10T18:30:00")):
            provider.download(["AAA"], yahoo_fetch=yahoo, start="2026-12-01")
        yahoo.assert_not_called()


class MarketDataProviderSettingTests(unittest.TestCase):
    KEYS = (
        provider.USE_TIINGO_KEY,
        provider.TIINGO_TOKEN_KEY,
        provider.TIINGO_VALIDATED_HASH_KEY,
    )

    def setUp(self):
        self.client = app_module.app.test_client()
        conn = app_module.get_connection()
        try:
            self.original = {
                row["key"]: row["value"]
                for row in conn.execute(
                    f"SELECT key, value FROM settings WHERE key IN ({','.join('?' for _ in self.KEYS)})",
                    self.KEYS,
                )
            }
        finally:
            conn.close()
        self.addCleanup(self._restore)

    def _restore(self):
        conn = app_module.get_connection()
        try:
            for key in self.KEYS:
                if key in self.original:
                    conn.execute(
                        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                        (key, self.original[key]),
                    )
                else:
                    conn.execute("DELETE FROM settings WHERE key = ?", (key,))
            conn.commit()
        finally:
            conn.close()
        provider.invalidate_config()

    def test_saved_key_does_not_enable_tiingo_while_checkbox_is_off(self):
        with patch.object(provider, "validate_token", return_value=True):
            response = self.client.post(
                "/api/market-feed/provider",
                json={"use_tiingo": False, "tiingo_api_key": "valid-test-key"},
            )
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertTrue(payload["key_configured"])
        self.assertTrue(payload["key_valid"])
        self.assertFalse(payload["enabled"])
        self.assertEqual(payload["mode"], provider.YAHOO_MODE)
        self.assertNotIn("token", payload)

    def test_checkbox_with_valid_key_enables_hybrid_mode(self):
        with patch.object(provider, "validate_token", return_value=True) as validate:
            response = self.client.post(
                "/api/market-feed/provider",
                json={"use_tiingo": True, "tiingo_api_key": "valid-test-key"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["enabled"])
        validate.assert_called_once_with("valid-test-key")
        conn = app_module.get_connection()
        try:
            stored = {
                row["key"]: row["value"]
                for row in conn.execute(
                    f"SELECT key, value FROM settings WHERE key IN ({','.join('?' for _ in self.KEYS)})",
                    self.KEYS,
                )
            }
        finally:
            conn.close()
        self.assertEqual(stored[provider.USE_TIINGO_KEY], "true")
        self.assertEqual(
            stored[provider.TIINGO_VALIDATED_HASH_KEY],
            provider.token_hash("valid-test-key"),
        )

    def test_invalid_key_is_not_saved_or_enabled(self):
        error = provider.TiingoError("Invalid token", status=401, reason="invalid_key")
        with patch.object(provider, "validate_token", side_effect=error):
            response = self.client.post(
                "/api/market-feed/provider",
                json={"use_tiingo": True, "tiingo_api_key": "bad-test-key"},
            )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["reason"], "invalid_key")
        conn = app_module.get_connection()
        try:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (provider.TIINGO_TOKEN_KEY,),
            ).fetchone()
        finally:
            conn.close()
        current = row["value"] if row else None
        self.assertEqual(current, self.original.get(provider.TIINGO_TOKEN_KEY))

    def test_disabling_does_not_contact_tiingo(self):
        with patch.object(provider, "validate_token") as validate:
            response = self.client.post(
                "/api/market-feed/provider", json={"use_tiingo": False}
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()["enabled"])
        validate.assert_not_called()

    def test_key_test_requires_a_key_even_when_tiingo_is_off(self):
        conn = app_module.get_connection()
        try:
            conn.execute(
                "DELETE FROM settings WHERE key IN (?, ?)",
                (provider.TIINGO_TOKEN_KEY, provider.TIINGO_VALIDATED_HASH_KEY),
            )
            conn.commit()
        finally:
            conn.close()
        provider.invalidate_config()
        with patch.object(provider, "validate_token") as validate:
            response = self.client.post(
                "/api/market-feed/provider",
                json={"use_tiingo": False, "test_only": True},
            )
        self.assertEqual(response.status_code, 400)
        validate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
