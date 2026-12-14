"""First-release (ALFRED) economic data for the regime backtest.

The headline FRED map is scored from today's revised data. The backtest can
instead rebuild the economic map from each month's first-published values,
which is what was actually known at the time. Both paths must score the data
identically (same transforms, Z basis and composites).
"""

import sqlite3
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as app_module  # noqa: E402
import database  # noqa: E402
from routes import regime as regime_routes  # noqa: E402
from test_regime_uncertainty import _synthetic_prices  # noqa: E402


def _fred_frame(series_id, seed=0, bump=0.0):
    """Made-up FRED observations at each series' natural frequency."""
    rng = np.random.default_rng(zlib.crc32(series_id.encode()) + seed)
    if series_id == "ICSA":
        idx = pd.date_range("2005-01-07", "2022-12-30", freq="W-FRI")
    elif series_id in ("T10YIE", "DCOILBRENTEU", "BAMLH0A0HYM2", "T10Y2Y"):
        idx = pd.bdate_range("2005-01-03", "2022-12-30")
    elif series_id == "GASREGW":
        idx = pd.date_range("2005-01-03", "2022-12-26", freq="W-MON")
    else:
        idx = pd.date_range("2005-01-01", "2022-12-01", freq="MS")
    t = np.arange(len(idx))
    values = 100 * np.exp(np.cumsum(0.002 + 0.01 * np.sin(t / 9.0) + rng.normal(0, 0.004, len(idx))))
    return pd.DataFrame({"value": values * (1 + bump)}, index=pd.DatetimeIndex(idx, name="date"))


def _fetch_revised(series_id, api_key, start="2000-01-01"):
    return _fred_frame(series_id)


def _fetch_first(series_id, api_key, start="2000-01-01"):
    # First releases differ a little from the revised values.
    return _fred_frame(series_id, seed=1)


def _prices_for(tickers, **kwargs):
    """Signal tickers from the shared fixture plus made-up asset walks."""
    base = _synthetic_prices(years=12)["Close"]
    rng = np.random.default_rng(5)
    out = {}
    for t in tickers:
        if t in base.columns:
            out[t] = base[t]
        else:
            out[t] = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, len(base))))
    close = pd.DataFrame(out, index=base.index)
    close.columns = pd.MultiIndex.from_product([["Close"], close.columns])
    return close


class FirstReleaseFetchTests(unittest.TestCase):
    def test_asks_alfred_for_initial_releases_and_parses_them(self):
        resp = MagicMock()
        resp.json.return_value = {"observations": [
            {"realtime_start": "2010-02-12", "realtime_end": "2010-03-11", "date": "2010-01-01", "value": "101.5"},
            {"realtime_start": "2010-03-12", "realtime_end": "2010-04-09", "date": "2010-02-01", "value": "."},
            {"realtime_start": "2010-04-10", "realtime_end": "2010-05-14", "date": "2010-03-01", "value": "102.0"},
        ]}
        with patch("requests.get", return_value=resp) as get:
            df = app_module._fetch_fred_series_first_release("AAAA", "key")
        params = get.call_args.kwargs["params"]
        self.assertEqual(params["output_type"], 4)
        self.assertEqual(params["realtime_start"], "1776-07-04")
        self.assertEqual(list(df.index.strftime("%Y-%m-%d")), ["2010-01-01", "2010-03-01"])
        self.assertEqual(list(df["value"]), [101.5, 102.0])


class _EndpointBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        conn = self._conn()
        database.ensure_tables_exist(conn)
        conn.commit()
        conn.close()
        self._orig_get_connection = app_module.get_connection
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        app_module.get_connection = self._conn
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self._reset()
        self.client = app_module.app.test_client()
        self.patches = [
            patch.object(app_module, "_chunked_yf_download", side_effect=_prices_for),
            patch.object(app_module, "_fetch_fred_series", side_effect=_fetch_revised),
            # Lives in routes/regime.py now; the backtest calls it there.
            patch.object(regime_routes, "_fetch_fred_series_first_release", side_effect=_fetch_first),
            # The one-time Band check replay has its own tests (test_regime_replay).
            patch.object(regime_routes, "_start_regime_replay", return_value=False),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self._reset()
        app_module.get_connection = self._orig_get_connection
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        try:
            Path(self.tmp.name).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _conn(self):
        conn = sqlite3.connect(self.tmp.name)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _reset():
        app_module._quadrant_cache.update(data=None, timestamp=0, fred_key_hash=None)
        app_module._regime_backtest_prices.update(data=None, timestamp=0)
        app_module._fred_first_release_cache.update(data=None, timestamp=0, fred_key_hash=None)


class HeadlineParityTests(_EndpointBase):
    def test_headline_history_matches_the_shared_scorer(self):
        with patch.object(app_module.fred_provider, "active_key", return_value="test-key"):
            resp = self.client.post("/api/macro/quadrant", json={})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True)[:400])
        data = resp.get_json()
        self.assertEqual(data["classification_source"], "FRED")
        dfs = {name: _fetch_revised(cfg["id"], "k") for name, cfg in app_module.FRED_SERIES_CONFIG.items()}
        self.assertEqual(data["fred_history"], app_module._fred_history_from_dfs(dfs))


class FirstReleaseBacktestTests(_EndpointBase):
    def _backtest(self, key="test-key", **body):
        with patch.object(app_module.fred_provider, "active_key", return_value=key):
            return self.client.post("/api/macro/quadrant/backtest", json=body)

    def test_default_uses_revised_data(self):
        resp = self._backtest()
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True)[:400])
        data = resp.get_json()
        self.assertEqual(data["econ_vintage"], "revised")
        self.assertIsNone(data["econ_vintage_info"])

    def test_first_release_rebuilds_the_economic_map(self):
        revised = self._backtest().get_json()
        first = self._backtest(econ_vintage="first_release")
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True)[:400])
        first = first.get_json()
        self.assertEqual(first["econ_vintage"], "first_release")
        self.assertTrue(first["econ_available"])
        self.assertEqual(first["econ_vintage_info"]["missing"], [])
        self.assertIn("Industrial Production", first["econ_vintage_info"]["series"])
        # Only growth and inflation series are fetched as first releases.
        self.assertNotIn("Brent Crude", first["econ_vintage_info"]["series"])
        # The market side doesn't depend on FRED, so it is unchanged.
        self.assertEqual(first["stats"]["market"], revised["stats"]["market"])
        self.assertNotEqual(first["by_quadrant"]["econ"], revised["by_quadrant"]["econ"])

    def test_first_release_needs_a_key(self):
        resp = self._backtest(key=None, econ_vintage="first_release")
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
