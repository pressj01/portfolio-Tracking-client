import market_snapshot as ms


def quote(price, prev, state="REGULAR", low=None, high=None):
    return {"price": price, "previous_close": prev, "open": prev, "day_low": low or min(price, prev),
            "day_high": high or max(price, prev), "time": "2026-12-10 12:41", "market_state": state}


def test_every_symbol_has_a_row_and_missing_ones_are_named():
    snap = ms.build_snapshot({"^GSPC": quote(6800.0, 7000.0)}, {})
    rows = [row for g in snap["groups"] for row in g["items"]]
    assert [r["symbol"] for r in rows] == ms.SYMBOLS
    assert "^GSPC" not in snap["missing"] and "XLK" in snap["missing"]
    sp = rows[0]
    assert sp["change"] == -200.0 and sp["change_pct"] == -2.86
    assert snap["market_state"] == "REGULAR" and snap["market_open"] is True
    assert snap["as_of"] == "2026-12-10 12:41"


def test_yield_change_is_in_basis_points():
    snap = ms.build_snapshot({"^TNX": quote(4.917, 4.937)}, {})
    tnx = next(r for g in snap["groups"] for r in g["items"] if r["symbol"] == "^TNX")
    assert tnx["kind"] == "yield" and tnx["change_bp"] == -2.0
    other = next(r for g in snap["groups"] for r in g["items"] if r["symbol"] == "^VIX")
    assert other["change_bp"] is None


def test_index_futures_group_follows_the_indexes():
    snap = ms.build_snapshot({"ES=F": quote(6850.0, 6800.0, state="PRE")}, {})
    keys = [g["key"] for g in snap["groups"]]
    assert keys.index("index_futures") == keys.index("indexes") + 1
    futures = next(g for g in snap["groups"] if g["key"] == "index_futures")["items"]
    assert [r["symbol"] for r in futures] == ["ES=F", "NQ=F", "RTY=F"]
    assert futures[0]["kind"] == "future" and futures[0]["change_pct"] == 0.74
    assert "NQ=F" in snap["missing"] and "ES=F" not in snap["missing"]


def test_global_yields_credit_and_energy_groups():
    snap = ms.build_snapshot({"^IRX": quote(4.335, 4.33), "NG=F": quote(3.3, 3.0)}, {})
    by_key = {g["key"]: [r["symbol"] for r in g["items"]] for g in snap["groups"]}
    keys = list(by_key)
    assert keys.index("global") == keys.index("index_futures") + 1
    assert by_key["global"] == ["^N225", "^HSI", "^STOXX50E", "^GDAXI", "^FTSE"]
    assert by_key["volatility_rates"] == ["^VIX", "^IRX", "^FVX", "^TNX", "^TYX", "DX-Y.NYB"]
    assert by_key["bonds_credit"] == ["TLT", "LQD", "HYG"]
    assert {"BZ=F", "NG=F"} <= set(by_key["commodities"])
    assert by_key["commodities"][-2:] == ["BTC-USD", "ETH-USD"]
    irx = next(r for g in snap["groups"] for r in g["items"] if r["symbol"] == "^IRX")
    assert irx["kind"] == "yield" and irx["change_bp"] == 0.5
    ng = next(r for g in snap["groups"] for r in g["items"] if r["symbol"] == "NG=F")
    assert ng["change_pct"] == 10.0
    assert len(ms.SYMBOLS) == len(set(ms.SYMBOLS))


def test_sector_summary_counts_and_ranks():
    quotes = {"XLK": quote(97.0, 100.0), "XLE": quote(101.0, 100.0), "XLU": quote(100.0, 100.0)}
    snap = ms.build_snapshot(quotes, {})
    s = snap["summary"]
    assert (s["sectors_up"], s["sectors_down"], s["sectors_total"]) == (1, 1, 3)
    assert s["best"]["symbol"] == "XLE" and s["worst"]["symbol"] == "XLK"
    assert [r["symbol"] for r in snap["sector_ranking"]] == ["XLE", "XLU", "XLK"]
    assert snap["market_open"] is False  # no S&P 500 quote: session unknown


def test_spark_points_thin_to_the_limit_and_keep_the_last_price():
    series = [(f"{9 + i // 12:02d}:{(i % 12) * 5:02d}", 100 + i) for i in range(300)]
    pts = ms.spark_points(series, limit=50)
    assert len(pts) == 50 and pts[-1] == [series[-1][0], 399.0] and pts[0] == ["09:00", 100.0]
    assert ms.spark_points([("09:30", None), ("09:35", float("nan")), ("09:40", 5)]) == [["09:40", 5.0]]
