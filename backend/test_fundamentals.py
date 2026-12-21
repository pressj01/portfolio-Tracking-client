import sqlite3
from datetime import date

import pytest

import fundamentals as fd


def _rec(**over):
    rec = dict(
        symbol="XOM", name="Exxon", price=162.30, market_cap=662.1e9, beta=0.17, eps_ttm=9.71,
        low52=120.0, high52=180.0, source="Yahoo",
        annual=[
            dict(year=2022, revenue=399e9, net_income=55.7e9, eps=13.26, ebitda=100e9, fcf=62e9, dividends_paid=-14.9e9, debt=41e9, cash=29e9),
            dict(year=2025, revenue=324e9, net_income=28.8e9, eps=6.70, ebitda=70e9, fcf=24e9, dividends_paid=-17.4e9, debt=41e9, cash=20e9),
        ],
        estimates=[dict(year=2026, eps=12.42, revenue=423.7e9, analysts=15), dict(year=2025, eps=1, revenue=1, analysts=1)],
        dividends=[(f"{y}-{m:02d}-10", a) for y, a in ((2021, 0.87), (2022, 0.89), (2023, 0.92), (2024, 0.96), (2025, 1.0), (2026, 1.07))
                   for m in (2, 5, 8, 11)],
    )
    rec.update(over)
    return rec


def test_compute_metrics_core_ratios():
    m = fd.compute_metrics(_rec(), today=date(2026, 12, 7))
    assert m["pe"] == pytest.approx(162.30 / 9.71, abs=0.05)
    assert m["fwd_year"] == 2026 and m["fwd_pe"] == pytest.approx(162.30 / 12.42, abs=0.05)
    assert m["eps_growth_est"] == pytest.approx((12.42 / 9.71 - 1) * 100, abs=0.5)
    assert m["peg"] == pytest.approx(m["fwd_pe"] / m["eps_growth_est"], abs=0.01)
    assert m["net_margin"] == pytest.approx(28.8 / 324 * 100, abs=0.05)
    assert m["fcf_yield"] == pytest.approx(24 / 662.1 * 100, abs=0.05)
    assert m["net_debt_ebitda"] == pytest.approx(21 / 70, abs=0.05)
    assert m["payout"] == pytest.approx(17.4 / 28.8 * 100, abs=0.5)
    assert m["payout_fcf"] == pytest.approx(17.4 / 24 * 100, abs=0.5)
    assert m["rev_growth"] == pytest.approx(((324 / 399) ** (1 / 3) - 1) * 100, abs=0.05)
    assert m["range_pos"] == pytest.approx((162.3 - 120) / 60 * 100, abs=1)


def test_dividends_rate_yield_and_growth():
    m = fd.compute_metrics(_rec(), today=date(2026, 12, 7))
    assert m["div_frequency"] == 4 and m["div_rate"] == pytest.approx(4.28)
    assert m["div_yield"] == pytest.approx(4.28 / 162.30 * 100, abs=0.01)
    assert m["bars"]["dividends"]["years"] == [2021, 2022, 2023, 2024, 2025]   # complete years only
    assert m["div_growth"] == pytest.approx(((4.0 / 3.48) ** 0.25 - 1) * 100, abs=0.1)


def test_fund_and_missing_values_are_safe():
    m = fd.compute_metrics(dict(symbol="SPY", price=600, is_fund=True, annual=[], estimates=[], dividends=[]))
    assert m["is_fund"] and m["pe"] is None and m["div_rate"] is None and m["bars"]["years"] == []
    loss = fd.compute_metrics(_rec(eps_ttm=-2.0))
    assert loss["pe"] is None and loss["peg"] is None


def test_parse_tiingo_statements_annual_only():
    rows = [
        {"year": 2025, "quarter": 0, "statementData": {
            "incomeStatement": [{"dataCode": "revenue", "value": 324e9}, {"dataCode": "netinc", "value": 28.8e9},
                                {"dataCode": "epsDil", "value": 6.7}, {"dataCode": "ebitda", "value": 70e9}],
            "cashFlow": [{"dataCode": "freeCashFlow", "value": 24e9}, {"dataCode": "payDiv", "value": -17.4e9}],
            "balanceSheet": [{"dataCode": "debt", "value": 41e9}, {"dataCode": "cashAndEq", "value": 20e9}]}},
        {"year": 2025, "quarter": 3, "statementData": {"incomeStatement": [{"dataCode": "revenue", "value": 80e9}]}},
    ]
    out = fd.parse_tiingo_statements(rows)
    assert len(out) == 1 and out[0]["year"] == 2025 and out[0]["eps"] == 6.7 and out[0]["cash"] == 20e9


def test_load_record_caches_for_the_day_and_falls_back(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
    calls = []
    monkeypatch.setattr(fd, "from_yahoo", lambda s: calls.append(s) or _rec(symbol=s))

    def tiingo_fails(symbol):
        raise RuntimeError("hourly limit")
    monkeypatch.setattr(fd, "from_tiingo", tiingo_fails)
    day = date(2026, 12, 7)
    rec, note = fd.load_record(conn, "XOM", today=day, tiingo=True)
    assert rec["source"] == "Yahoo" and "Tiingo" in note
    rec2, note2 = fd.load_record(conn, "XOM", today=day, tiingo=True)
    assert calls == ["XOM"] and note2 is None and rec2["fetched_on"] == "2026-12-07"
    monkeypatch.setattr(fd, "from_tiingo", lambda s: {"annual": [dict(year=2025, revenue=1.0)], "market_cap": 5.0})
    rec3, _ = fd.load_record(conn, "XOM", today=date(2026, 12, 8), tiingo=True)
    assert rec3["source"] == "Tiingo + Yahoo" and rec3["market_cap"] == 5.0


def test_watchlist_defaults_and_cap():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
    assert fd.watchlist(conn) == fd.DEFAULT_WATCHLIST
    fd.save_watchlist(conn, [f"T{i}" for i in range(fd.WATCHLIST_MAX + 5)] + ["T1"])
    assert len(fd.watchlist(conn)) == fd.WATCHLIST_MAX


def _yahoo(monkeypatch, income):
    """from_yahoo() on made-up statements. ``income``: {row name: [2024, 2025]}."""
    from types import SimpleNamespace

    import pandas as pd
    import yfinance

    years = [pd.Timestamp("2024-12-31"), pd.Timestamp("2025-12-31")]
    frame = lambda rows: pd.DataFrame(list(rows.values()), index=list(rows), columns=years)
    monkeypatch.setattr(yfinance, "Ticker", lambda s: SimpleNamespace(
        info=dict(symbol=s, shortName="Test", quoteType="EQUITY", currentPrice=50.0),
        income_stmt=frame(income), balance_sheet=frame({"Ordinary Shares Number": [10.0, 20.0]}),
        cashflow=frame({"Free Cash Flow": [5.0, 6.0]}), earnings_estimate=None, revenue_estimate=None, dividends=None))
    return fd.from_yahoo("TEST")["annual"]


def test_yahoo_history_survives_missing_revenue_eps_and_ebitda_rows(monkeypatch):
    annual = _yahoo(monkeypatch, {
        "Operating Revenue": [100.0, 200.0], "Net Income": [20.0, 60.0], "EBIT": [30.0, 80.0],
        "Reconciled Depreciation": [4.0, 5.0], "Normalized EBITDA": [99.0, 99.0]})
    assert [(a["year"], a["revenue"], a["eps"], a["ebitda"], a["fcf"]) for a in annual] == [
        (2024, 100.0, 2.0, 34.0, 5.0), (2025, 200.0, 3.0, 85.0, 6.0)]


def test_yahoo_reported_rows_are_still_preferred(monkeypatch):
    annual = _yahoo(monkeypatch, {
        "Total Revenue": [110.0, 210.0], "Operating Revenue": [100.0, 200.0], "Net Income": [20.0, 60.0],
        "Diluted EPS": [1.9, 2.8], "EBITDA": [40.0, 90.0], "EBIT": [30.0, 80.0], "Reconciled Depreciation": [4.0, 5.0]})
    assert annual[-1]["revenue"] == 210.0 and annual[-1]["eps"] == 2.8 and annual[-1]["ebitda"] == 90.0


def test_yahoo_ebitda_stays_blank_for_banks(monkeypatch):
    annual = _yahoo(monkeypatch, {"Operating Revenue": [100.0, 200.0], "Net Income": [20.0, 60.0]})
    assert len(annual) == 2 and annual[-1]["ebitda"] is None
