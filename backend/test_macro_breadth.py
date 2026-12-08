import sqlite3

import numpy as np
import pandas as pd
import pytest

import macro_breadth as mb


def _prices(tickers, n=900, seed=0, drift=0.0005, end="2026-12-04"):
    idx = pd.bdate_range(end=end, periods=n)
    rng = np.random.default_rng(seed)
    return pd.DataFrame({t: 100 * np.exp(np.cumsum(rng.normal(drift, 0.012, n))) for t in tickers}, index=idx)


def test_parse_sp500_sectors():
    html = ('<table id="constituents"><tr><th>Symbol</th></tr>'
            '<tr><td><a>AAPL</a></td><td>Apple</td><td>Information Technology</td></tr>'
            '<tr><td>BRK.B</td><td>Berkshire</td><td>Financials</td></tr></table>')
    assert mb.parse_sp500_sectors(html) == {"AAPL": "Information Technology", "BRK-B": "Financials"}


def test_member_series_counts_all_rising_stocks_above_averages():
    idx = pd.bdate_range(end="2026-12-04", periods=300)
    px = pd.DataFrame({f"S{i}": np.linspace(50, 100 + i, 300) for i in range(120)}, index=idx)
    ser, _, _ = mb.member_series(px)
    assert ser["pct200"].iloc[-1] == 100 and ser["pct50"].iloc[-1] == 100
    assert ser["highs"].iloc[-1] == 120 and ser["lows"].iloc[-1] == 0


def test_ratio_gauge_reads_direction():
    idx = pd.bdate_range(end="2026-12-04", periods=300)
    up = pd.Series(np.linspace(1, 2, 300), index=idx)
    g = mb.ratio_gauge(up, "rsp_spy", "t", "n")
    assert g["above_50"] and g["positive"] and g["headline"].startswith("Broadening")
    d = mb.ratio_gauge(up, "def_cyc", "t", "n")
    assert d["headline"].startswith("Defensives") and not d["positive"]


def test_cot_section_net_percent_of_open_interest():
    rows = [dict(report_date_as_yyyy_mm_dd=f"{d.date()}T00:00:00.000", open_interest_all="2000000",
                 asset_mgr_positions_long=str(1_100_000 + i * 1000), asset_mgr_positions_short="200000",
                 lev_money_positions_long="200000", lev_money_positions_short="400000")
            for i, d in enumerate(pd.date_range(end="2026-12-01", periods=200, freq="W-TUE"))]
    c = mb.cot_section(rows)
    am = c["rows"][0]
    assert am["net_pct"] == pytest.approx((1_100_000 + 199_000 - 200_000) / 2_000_000 * 100, abs=0.05)
    assert am["pct_3y"] > 95 and am["stretched"]
    assert c["rows"][1]["net_pct"] == -10.0


def test_cot_frame_is_shifted_to_release_day():
    rows = [dict(report_date_as_yyyy_mm_dd="2026-12-01T00:00:00.000", open_interest_all="100",
                 asset_mgr_positions_long="60", asset_mgr_positions_short="10",
                 lev_money_positions_long="5", lev_money_positions_short="15")]
    f = mb.cot_frame(rows)["_frame"]
    assert f.index[0] == pd.Timestamp("2026-12-04") and f["am_pct"].iloc[0] == 50


def test_parse_put_call():
    payload = {"ratios": [{"name": "EQUITY PUT/CALL RATIO", "value": "0.64"},
                          {"name": "TOTAL PUT/CALL RATIO", "value": "0.91"},
                          {"name": "SPX + SPXW + SPXO PUT/CALL RATIO", "value": "1.20"}]}
    assert mb.parse_put_call(payload) == {"equity": 0.64, "total": 0.91, "index_pc": None, "spx": 1.20}


def test_put_call_section_fills_until_a_year():
    days = pd.bdate_range(end="2026-12-04", periods=30)
    rows = [(d.strftime("%Y-%m-%d"), 0.6, 0.9, 1.1, 1.2) for d in days]
    pc = mb.put_call_section(rows)
    assert pc["days"] == 30 and all(r["filling"] for r in pc["rows"])
    assert pc["rows"][0]["avg10"] == 0.6


def _etfs(n=900, end="2026-12-04"):
    px = _prices(mb.ETF_TICKERS, n=n, end=end)
    # Bitcoin trades every day: weekend rows must not break the stock averages.
    btc = pd.Series(30000.0, index=pd.date_range(end=end, periods=n * 7 // 5))
    return px.reindex(px.index.union(btc.index)).assign(**{"BTC-USD": btc})


def test_build_report_and_daily_rows():
    etf = _etfs()
    members = _prices([f"M{i}" for i in range(150)], seed=3)
    sectors = {f"M{i}": ["Energy", "Utilities", "Financials"][i % 3] for i in range(150)}
    r = mb.build_report(etf, members, sectors)
    assert r["headline"]["title"].startswith("Breadth: ")
    assert r["members"]["counted"] == 150 and len(r["members"]["table"]) == 4
    assert {b["sector"] for b in r["members"]["sector_bars"]} == {"Energy", "Utilities", "Financials"}
    assert r["global_"]["counts"]["total"] == 18 and len(r["sectors"]) == 11
    rows = mb.daily_rows(etf, members, sectors)
    last = rows.iloc[-1]
    for col in ("pct_above_200", "sector_etfs_above_50", "countries_above_200", "spx_from_52w_high_pct", "rsp_spy"):
        assert not pd.isna(last[col]), col


def test_log_upsert_keeps_final_rows(monkeypatch):
    conn = sqlite3.connect(":memory:")
    idx = pd.to_datetime(["2026-12-04"])
    mb.write_log_rows(conn, pd.DataFrame({"pct_above_200": [60.0]}, index=idx), "live", True)
    mb.write_log_rows(conn, pd.DataFrame({"pct_above_200": [10.0]}, index=idx), "live", False)
    assert conn.execute("SELECT pct_above_200, final FROM breadth_daily_log").fetchone() == (60.0, 1)
    mb.write_log_rows(conn, pd.DataFrame({"pct_above_200": [61.0]}, index=idx), "live", True)
    assert conn.execute("SELECT pct_above_200 FROM breadth_daily_log").fetchone() == (61.0,)
    mb.write_log_rows(conn, pd.DataFrame({"pct_above_200": [55.0]}, index=idx), "backfill", True)
    info = mb.log_info(conn)
    assert info["live_days"] == 1 and info["backfill_days"] == 1 and info["live_final"] == 1


def test_yahoo_symbol_maps_share_classes():
    assert mb.yahoo_symbol("BRKB", {"BRKB": "BRK-B"}) == "BRK-B"
    assert mb.yahoo_symbol("BF.B") == "BF-B"
    assert mb.yahoo_symbol("aapl") == "AAPL"


def test_holdings_table_range_trend_and_missing_prices():
    idx = pd.bdate_range(end="2026-12-04", periods=300)
    close = pd.DataFrame({"UP": np.linspace(50, 100, 300)}, index=idx)
    high, low = close + 1, close - 1
    high.iloc[-100, 0] = 130.0  # an intraday spike inside the last 252 sessions
    low.iloc[0, 0] = 10.0       # older than 52 weeks: ignored
    rows = mb.holdings_table(
        [{"yahoo": "UP", "name": "Up Co", "weight": 12.345}, {"yahoo": "GONE", "name": "Gone", "weight": 1}],
        high, low, close)
    up, gone = rows
    assert up["price"] == 100 and up["weight"] == 12.35
    assert up["high_52w"] == 130 and up["low_52w"] == pytest.approx(close["UP"].iloc[-252] - 1, abs=0.01)
    assert up["off_high"] == pytest.approx(-23.1, abs=0.1)
    assert 0 < up["range_pos"] < 1
    assert up["above_50"] is True and up["above_200"] is True and up["chg_1d"] > 0
    assert gone["ticker"] == "GONE" and gone["price"] is None and gone["high_52w"] is None


def test_parse_valuations_and_merge():
    payload = {"quoteResponse": {"result": [
        {"symbol": "AAPL", "marketCap": 5.07e12, "trailingPE": 38.91, "dividendYield": 0.31},
        {"symbol": "LOSS", "marketCap": 2e9, "trailingPE": -4.2, "trailingAnnualDividendYield": 0.0123},
    ]}}
    v = mb.parse_valuations(payload)
    assert v["AAPL"] == {"market_cap": 5.07e12, "pe": 38.9, "div_yield": 0.31}
    assert v["LOSS"]["pe"] is None and v["LOSS"]["div_yield"] == 1.23
    idx = pd.bdate_range(end="2026-12-04", periods=10)
    close = pd.DataFrame({"AAPL": np.linspace(1, 2, 10)}, index=idx)
    rows = mb.holdings_table([{"yahoo": "AAPL", "name": "Apple", "weight": 1}, {"yahoo": "X", "name": "X", "weight": 1}],
                             close, close, close, v)
    assert rows[0]["pe"] == 38.9 and rows[0]["market_cap"] == 5.07e12
    assert rows[1]["market_cap"] is None and rows[1]["div_yield"] is None
    assert mb.parse_valuations(None) == {}
