import sqlite3
from unittest.mock import patch

import numpy as np
import pandas as pd

from consolidation import compare_returns, return_inputs


def test_simulator_uses_distinct_price_and_total_return_series(tmp_path):
    import app as module

    def connect():
        conn = sqlite3.connect(tmp_path / "simulator.db")
        conn.row_factory = sqlite3.Row
        return conn

    conn = connect()
    conn.executescript("""
        CREATE TABLE all_account_info (
            profile_id INTEGER, ticker TEXT, description TEXT, quantity REAL,
            current_value REAL, current_price REAL, approx_monthly_income REAL,
            current_annual_yield REAL
        );
        INSERT INTO all_account_info VALUES
            (1, 'A', 'Fund A', 10, 1000, 110, 10, 12),
            (1, 'B', 'Fund B', 10, 1000, 105, 10, 12);
    """)
    conn.close()
    dates = pd.date_range("2026-01-05", periods=4, freq="B")
    data = pd.DataFrame({
        ("Close", "A"): [100, 90, 100, 110],
        ("Close", "B"): [np.nan, 100, np.nan, 105],
        ("Adj Close", "A"): [90, 90, 100, 110],
        ("Adj Close", "B"): [np.nan, 95, np.nan, 105],
        ("Dividends", "A"): [0, 10, 0, 0],
        ("Dividends", "B"): [0, 0, 0, 5],
    }, index=dates)

    with (
        patch.object(module, "get_connection", connect),
        patch.object(module, "get_profile_filter", return_value=(False, [1])),
        patch.object(module.app, "_db_initialized", True, create=True),
        patch.object(module, "_chunked_yf_download", return_value=data) as download,
    ):
        response = module.app.test_client().post(
            "/api/consolidation/simulate", json={"sell_ticker": "A", "buy_ticker": "B"}
        )

    assert response.status_code == 200
    assert download.call_args.kwargs["auto_adjust"] is False
    history = response.json["history"]
    assert history["dates"] == ["2026-01-06", "2026-01-08"]
    assert history["sell_price_return"] == [0, 22.2222]
    assert history["sell_total_return"] == [0, 22.2222]
    assert history["buy_price_return"] == [0, 5]
    assert history["buy_total_return"] == [0, 10.5263]
    assert response.json["performance_comparison"]["buy_ticker"]["total_return"] == 10.5263


def test_distribution_fallback_keeps_payments_on_unshared_trading_dates():
    dates = pd.date_range("2026-01-05", periods=3, freq="B")
    data = pd.DataFrame({
        ("Close", "A"): [100, 90, 90],
        ("Close", "B"): [100, np.nan, 100],
        ("Dividends", "A"): [99, 10, 0],
        ("Dividends", "B"): [np.nan, np.nan, np.nan],
    }, index=dates)

    metrics, history = compare_returns(return_inputs(data, ["A", "B"]), "A", "B")

    assert history["sell_price_return"] == [0, -10]
    assert history["sell_total_return"] == [0, 0]
    assert history["buy_total_return"] == [None, None]
    assert metrics["buy_ticker"]["total_return"] is None
