from datetime import date

import ticker_tape as tt


def test_year_ago_close_takes_the_last_close_on_or_before_one_year_back():
    series = [
        (date(2025, 12, 10), 100.0),
        (date(2025, 12, 12), 101.0),
        (date(2025, 12, 15), 102.0),
        (date(2026, 12, 14), 150.0),
    ]
    # 2026-12-14 minus 365 days is 2025-12-14, a Sunday: Friday's close wins.
    assert tt.year_ago_close(series, today=date(2026, 12, 14)) == 101.0


def test_year_ago_close_falls_back_to_the_first_close_for_short_history():
    series = [(date(2026, 6, 1), None), (date(2026, 6, 2), 40.0), (date(2026, 12, 14), 50.0)]
    assert tt.year_ago_close(series, today=date(2026, 12, 14)) == 40.0
    assert tt.year_ago_close([], today=date(2026, 12, 14)) is None


def test_default_tape_leads_with_the_indexes():
    assert tt.DEFAULT_TICKERS[:3] == ["^GSPC", "QQQ", "^RUT"]
    assert "GC=F" in tt.DEFAULT_TICKERS


def test_clean_tickers_uppercases_dedupes_and_drops_junk():
    assert tt.clean_tickers(" qqq, ^gspc,GC=F,QQQ,, brk.b ,btc-usd") == ["QQQ", "^GSPC", "GC=F", "BRK.B", "BTC-USD"]
    assert tt.clean_tickers("AAPL;DROP TABLE,<b>,TSLA") == ["TSLA"]
    assert tt.clean_tickers("") == []
    assert len(tt.clean_tickers(",".join(f"T{i}" for i in range(80)))) == tt.MAX_TICKERS


def test_build_tape_keys_by_requested_ticker_and_computes_both_changes():
    symbol_for = {"^GSPC": "^GSPC", "BRK.B": "BRK-B", "ZC=F": "ZC=F"}
    quotes = {
        "^GSPC": {"price": 6834.5, "previous_close": 6800.0},
        "BRK-B": {"price": 500.0, "previous_close": 0},
        "ZC=F": {"price": 538.0, "previous_close": 530.0},
    }
    year_ago = {"^GSPC": 6000.0, "ZC=F": 522.5}
    tape = tt.build_tape(symbol_for, quotes, year_ago)

    assert tape["quotes"]["^GSPC"] == dict(symbol="^GSPC", price=6834.5, change_pct=0.51, change_1y_pct=13.91)
    assert tape["quotes"]["BRK.B"]["symbol"] == "BRK-B"
    assert tape["quotes"]["BRK.B"]["change_pct"] is None
    assert tape["quotes"]["BRK.B"]["change_1y_pct"] is None
    # Raw quote units: the Dashboard turns cents a bushel into dollars.
    assert tape["quotes"]["ZC=F"]["price"] == 538.0
    assert tape["quotes"]["ZC=F"]["change_1y_pct"] == 2.97
    assert tape["missing"] == []


def test_build_tape_lists_tickers_without_a_price():
    tape = tt.build_tape({"NOPE": "NOPE", "QQQ": "QQQ"}, {"QQQ": {"price": 600.0}}, {}, stale=True)
    assert list(tape["quotes"]) == ["QQQ"]
    assert tape["missing"] == ["NOPE"]
    assert tape["stale"] is True
