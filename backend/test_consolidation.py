import sqlite3
from unittest.mock import patch

import numpy as np
import pandas as pd

from consolidation import (
    best_return_ticker, cluster_name, compare_returns, flag_partial_periods,
    period_total_return, return_inputs, unique_names,
)


def _members(*rows):
    return [{"ticker": t, "description": d, "current_value": v} for t, d, v in rows]


def test_cluster_name_uses_shared_underlying_not_issuer_or_strategy_words():
    members = _members(
        ("AAAA", "Issuerco Gold Income ETF", 100),
        ("BBBB", "Otherco Gold High Income ETF", 300),
        ("CCCC", "Thirdco Gold Enhanced Income ETF", 200),
        ("DDDD", "Issuerco Silver Income ETF", 50),
        ("EEEE", "Otherco Junior Silver Miners Covered Call ETF", 80),
        ("FFFF", "Thirdco Enhanced Income Fund", 90),
    )
    assert cluster_name(members) == "Gold · Silver"


def test_cluster_name_drops_single_fund_themes_and_broad_crypto():
    members = _members(
        ("AAAA", "Issuerco Bitcoin High Income ETF", 100),
        ("BBBB", "Otherco 1X Bitcn and 1X Gold", 50),
        ("CCCC", "Issuerco Ethereum Crypto Income ETF", 40),
        ("DDDD", "Otherco Ether Option Income", 30),
        ("EEEE", "Thirdco Solana Monthly Income", 20),
    )
    assert cluster_name(members) == "Bitcoin · Ethereum"


def test_cluster_name_names_chip_funds_apart_from_broad_tech():
    members = _members(
        ("AAAA", "Issuerco Semiconductor Portfolio Option Income ETF", 300),
        ("BBBB", "Otherco Memory Income ETF", 200),
        ("CCCC", "Thirdco Dynamic Income ETF", 100),
    )
    assert cluster_name(members) == "Semiconductors · Memory"
    blue_chip = _members(("AAAA", "Issuerco Blue Chip Growth ETF", 100))
    assert "Semiconductors" not in cluster_name(blue_chip)
    software = _members(("AAAA", "Issuerco Technology Select ETF", 100))
    assert cluster_name(software) == "Technology"


def test_cluster_name_ranks_single_fund_themes_by_value():
    members = _members(
        ("AAAA", "Issuerco Russel 2000 High Income ETF", 100),
        ("BBBB", "Overlayco Shares Foreign Equity ETF", 300),
    )
    assert cluster_name(members) == "International · Small Cap"


def test_cluster_name_falls_back_to_style_then_largest_tickers():
    styled = _members(("AAAA", "Issuerco Premium Option Income", 10),
                      ("BBBB", "Otherco Covered Call Strategy", 20))
    assert cluster_name(styled) == "Covered Call"
    bare = _members(("AAAA", "", 10), ("BBBB", "Mystery Fund", 30), ("CCCC", None, 20))
    assert cluster_name(bare) == "BBBB · CCCC · AAAA"


def test_unique_names_numbers_repeats():
    assert unique_names(["Gold", "Bitcoin", "Gold", "Gold"]) == ["Gold", "Bitcoin", "Gold (2)", "Gold (3)"]


def test_partial_history_returns_are_not_ranked():
    dates = pd.date_range("2025-12-01", periods=300, freq="D")
    full = period_total_return(pd.Series(np.linspace(100, 110, 300), index=dates))
    young = period_total_return(pd.Series(np.linspace(100, 150, 100), index=dates[-100:]))
    assert full == {"total_return": 10.0, "return_start": "2025-12-01", "return_days": 299}
    assert young["return_days"] == 99

    members = [
        {"ticker": "AAAA", **full},
        {"ticker": "BBBB", **young},
        {"ticker": "CCCC", "total_return": None, "return_start": None, "return_days": None},
    ]
    flag_partial_periods(members)
    assert [m["return_partial"] for m in members] == [False, True, None]
    # Only one full-period return: nothing to rank, even though BBBB gained more.
    assert best_return_ticker(members) is None

    members.append({"ticker": "DDDD", "total_return": 4.0, "return_days": 290})
    flag_partial_periods(members)
    assert best_return_ticker(members) == "AAAA"


def test_clusters_sorted_by_value_with_returns_shares_and_nearest_cluster(tmp_path):
    import app as module

    def connect():
        conn = sqlite3.connect(tmp_path / "clusters.db")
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
            (1, 'AAAA', 'Alphaco Gold Income ETF', 10, 1000, 100, 10, 0),
            (1, 'BBBB', 'Betaco Gold Enhanced Income ETF', 10, 3000, 300, 30, 0),
            (1, 'CCCC', 'Gammaco Nasdaq 100 Premium Income', 10, 5000, 500, 50, 0),
            (1, 'DDDD', 'Deltaco Nasdaq Covered Call', 10, 2000, 200, 20, 0),
            (1, 'EEEE', 'Epsilonco Treasury Bill ETF', 10, 500, 50, 2, 0),
            (1, 'FFFF', 'No price history', 10, 100, 10, 1, 0);
    """)
    conn.close()

    rng = np.random.RandomState(7)
    n = 80
    dates = pd.date_range("2026-01-05", periods=n, freq="B")
    gold, tech = rng.normal(0, 0.01, n), rng.normal(0, 0.01, n)

    def path(returns):
        return 100 * np.cumprod(1 + returns)

    deltaco = path(tech + rng.normal(0, 0.001, n))
    deltaco[:30] = np.nan  # launched later: a partial-period return
    data = pd.DataFrame({
        ("Close", "AAAA"): path(gold + rng.normal(0, 0.001, n)),
        ("Close", "BBBB"): path(gold + rng.normal(0, 0.001, n) + 0.003),
        ("Close", "CCCC"): path(tech + rng.normal(0, 0.001, n)),
        ("Close", "DDDD"): deltaco,
        ("Close", "EEEE"): path(0.5 * tech + rng.normal(0, 0.01, n)),
        ("Close", "FFFF"): [np.nan] * n,
    }, index=dates)

    with (
        patch.object(module, "get_connection", connect),
        patch.object(module, "get_profile_filter", return_value=(False, [1])),
        patch.object(module.app, "_db_initialized", True, create=True),
        patch.object(module, "_chunked_yf_download", return_value=data) as download,
    ):
        response = module.app.test_client().post("/api/consolidation/clusters", json={"threshold": 0.8})

    assert response.status_code == 200
    assert download.call_args.kwargs["auto_adjust"] is True
    body = response.json
    assert body["holdings_value"] == 11600

    tech_cluster, gold_cluster = body["clusters"]
    assert [tech_cluster["cluster_id"], gold_cluster["cluster_id"]] == [1, 2]
    assert tech_cluster["underlying"] == "Nasdaq-100"
    assert gold_cluster["underlying"] == "Gold"
    assert [m["ticker"] for m in tech_cluster["tickers"]] == ["CCCC", "DDDD"]
    assert [m["ticker"] for m in gold_cluster["tickers"]] == ["BBBB", "AAAA"]
    assert tech_cluster["blended_yield"] == 12.0
    assert tech_cluster["share_of_holdings"] == round(7000 / 11600 * 100, 4)

    # DDDD's shorter history keeps it out of the ranking, leaving one fund.
    assert [m["return_partial"] for m in tech_cluster["tickers"]] == [False, True]
    assert tech_cluster["best_return_ticker"] is None
    assert gold_cluster["best_return_ticker"] == "BBBB"
    assert gold_cluster["tickers"][0]["total_return"] > gold_cluster["tickers"][1]["total_return"]

    assert [m["ticker"] for m in body["unclustered"]] == ["EEEE", "FFFF"]
    near, unpriced = body["unclustered"]
    assert near["nearest_cluster_id"] == 1
    assert near["nearest_cluster"] == "Nasdaq-100"
    assert near["total_return"] is not None
    assert unpriced["total_return"] is None
    assert "nearest_cluster_id" not in unpriced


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
