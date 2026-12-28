from datetime import date
import sqlite3

import pytest

import app as app_module
import database
from distribution_analysis import analyze_distribution_market, build_distribution_history


TODAY = date(2026, 8, 7)


@pytest.fixture
def connection(tmp_path, monkeypatch):
    path = tmp_path / "distribution.db"

    def connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        return conn

    conn = connect()
    database.ensure_tables_exist(conn)
    conn.execute("UPDATE profiles SET owner_active = 1 WHERE id = 1")
    conn.executemany("INSERT OR IGNORE INTO profiles (id, name, include_in_owner) VALUES (?, ?, ?)",
                     [(2, "Taxable", 1), (3, "Roth", 1), (4, "Other", 0)])
    conn.commit()
    monkeypatch.setattr(app_module, "get_connection", connect)
    monkeypatch.setattr(app_module.app, "_db_initialized", True, raising=False)
    yield conn
    conn.close()


def pay(conn, ticker, pid, day, amount, source="manual"):
    conn.execute("INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?, ?, ?, ?, ?)",
                 (ticker, pid, day, amount, source))


def test_monthly_cash_separates_estimates_includes_closed_and_reconciles_years(connection):
    pay(connection, "OLD", 2, "2025-12-05", 25)
    pay(connection, "QQQI", 2, "2026-01-05", 100)
    pay(connection, "QQQI", 3, "2026-01-05", 50)
    pay(connection, "CLOSED", 3, "2026-08-05", 20)
    pay(connection, "QQQI", 2, "2026-08-06", 70, "refresh_estimate")
    pay(connection, "QQQI", 3, "2026-08-07", 10, "projection")
    pay(connection, "QQQI", 2, "2026-08-08", 999)  # future, even if marked confirmed
    pay(connection, "QQQI", 4, "2026-01-05", 999)  # unrelated account
    connection.executemany("INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, realized_gain, notes) VALUES (?, ?, 'SELL', ?, 1, ?, ?)",
                           [("CLOSED", 2, "2026-07-01", -30, ""), ("CLOSED", 3, "2026-07-01", 10, ""),
                            ("QQQI", 2, "2026-07-02", 99, "[Transfer out]"), ("QQQI", 4, "2026-07-02", 500, "")])
    result = build_distribution_history(connection, [2, 3, 2], 2026, TODAY)
    rows = {r["ticker"]: r for r in result["rows"]}
    assert rows["QQQI"]["actual"] == [150, 0, 0, 0, 0, 0, 0, 0, None, None, None, None]
    assert rows["QQQI"]["estimated"][7] == 80
    assert rows["CLOSED"]["actual"][7] == 20
    assert result["previous_december"] == {"actual": 25, "estimated": None}
    assert result["past_30_days"] == {"actual": 20, "estimated": 80}
    assert result["yearly"] == [
        {"year": 2025, "actual": 25, "estimated": 0, "realized_gain": None},
        {"year": 2026, "actual": 170, "estimated": 80, "realized_gain": -20},
    ]
    assert result["years"] == [2026, 2025]
    # Each ticker's share of the aggregates lets the page exclude it client-side.
    assert result["by_ticker"]["OLD"] == {
        "previous_december": {"actual": 25, "estimated": 0},
        "yearly": {"2025": {"actual": 25, "estimated": 0, "realized_gain": None}},
    }
    assert result["by_ticker"]["CLOSED"]["past_30_days"] == {"actual": 20, "estimated": 0}
    assert result["by_ticker"]["CLOSED"]["yearly"]["2026"] == {"actual": 20, "estimated": 0, "realized_gain": -20}
    assert result["by_ticker"]["QQQI"]["past_30_days"] == {"actual": 0, "estimated": 80}
    assert result["by_ticker"]["QQQI"]["yearly"]["2026"] == {"actual": 150, "estimated": 80, "realized_gain": None}
    old = build_distribution_history(connection, [2, 3], 2025, TODAY)
    assert old["rows"][0]["actual"][-1] == 25
    assert old["previous_december"]["actual"] is None


def test_api_scopes_owner_single_and_aggregate_without_double_count(connection):
    pay(connection, "FUND", 1, "2024-01-10", 1000)  # Owner is a rollup when linked
    pay(connection, "FUND", 2, "2024-01-10", 25)
    pay(connection, "FUND", 3, "2024-01-10", 35)
    pay(connection, "FUND", 4, "2024-01-10", 500)
    connection.execute("INSERT INTO aggregates (id, name) VALUES (5, 'Combined')")
    connection.executemany("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (5, ?)", [(2,), (3,)])
    connection.commit()
    client = app_module.app.test_client()
    for scope, expected in [("profile_id=1", 60), ("profile_id=2", 25), ("aggregate_id=5", 60)]:
        response = client.get(f"/api/portfolio-distributions?{scope}&year=2024")
        assert response.status_code == 200
        assert response.get_json()["rows"][0]["actual"][0] == expected
    assert client.get("/api/portfolio-distributions?year=not-a-year").status_code == 400
    assert client.get("/api/portfolio-distributions?year=9999").status_code == 400


def test_estimate_only_ticker_remains_in_monthly_history_without_marking_paid(connection):
    # A held quarterly payer may have only estimates until a broker activity
    # file supplies the matching confirmed dividend cash.
    pay(connection, "CVS", 2, "2026-02-02", 13.30, "refresh_estimate")
    pay(connection, "CVS", 2, "2026-05-04", 13.30, "refresh_estimate")
    result = build_distribution_history(connection, [2], 2026, TODAY)
    assert len(result["rows"]) == 1
    row = result["rows"][0]
    assert row["ticker"] == "CVS"
    assert sum(v or 0 for v in row["actual"]) == 0
    assert row["estimated"][1] == row["estimated"][4] == 13.30
    assert result["yearly"][0]["actual"] == 0
    assert result["yearly"][0]["estimated"] == 26.60


def test_unsupported_wrong_account_duplicate_is_not_counted_but_real_accounts_are_preserved(connection):
    # A $42.56 GPTY payment was recorded in one account; an identical projection
    # was left in a different account that never held the ticker.
    pay(connection, "GPTY", 2, "2026-07-16", 42.56, "schwab_transactions")
    pay(connection, "GPTY", 3, "2026-07-16", 42.56, "refresh_estimate")
    # A separate account that really holds the same ticker could legitimately
    # receive an identical amount. Its estimate must not be suppressed.
    connection.execute("INSERT INTO all_account_info (ticker, profile_id, quantity) VALUES ('GPTY', 4, 20)")
    pay(connection, "GPTY", 4, "2026-07-16", 42.56, "refresh_estimate")
    # A formerly held position with a trade record also has ownership evidence.
    connection.execute("INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares) VALUES ('OLD', 3, 'BUY', '2026-01-01', 1)")
    pay(connection, "OLD", 2, "2026-07-17", 10, "schwab_transactions")
    pay(connection, "OLD", 3, "2026-07-17", 10, "refresh_estimate")
    # An estimate-only holding with no exact counterpart is still an estimate,
    # not automatically a duplicate, even if the historical holding is absent.
    pay(connection, "UNMATCHED", 3, "2026-07-18", 7, "refresh_estimate")
    result = build_distribution_history(connection, [2, 3, 4], 2026, TODAY)
    rows = {row["ticker"]: row for row in result["rows"]}
    assert rows["GPTY"]["actual"][6] == 42.56
    assert rows["GPTY"]["estimated"][6] == 42.56
    assert rows["OLD"]["estimated"][6] == 10
    assert rows["UNMATCHED"]["estimated"][6] == 7
    assert result["excluded_duplicate_estimates"] == {"count": 1, "amount": 42.56, "tickers": ["GPTY"]}
    assert result["past_30_days"] == {"actual": 52.56, "estimated": 59.56}
    assert result["yearly"][0]["estimated"] == 59.56
    # The report excludes the orphan without deleting any original records.
    assert connection.execute("SELECT COUNT(*) FROM dividend_payments WHERE ticker='GPTY'").fetchone()[0] == 3


def market_fixture():
    dates = ["2026-01-05", "2026-02-05", "2026-03-05", "2026-04-06", "2026-05-05", "2026-06-05"]
    closes = [10, 8, 10, 8, 10, 10]
    payouts = [1, 1, 1, 1.5, 1.5, 1.5]
    prices = [{"date": "2025-01-02", "close": 10}]
    for day, close in zip(dates, closes):
        previous = date.fromisoformat(day).replace(day=int(day[-2:]) - 1)
        prices.extend([{"date": previous.isoformat(), "close": close}, {"date": day, "close": 20}])
    return {"provider": "test", "prices": prices + [{"date": "2026-08-07", "close": 15}],
            "distributions": [{"date": d, "amount": a} for d, a in zip(dates, payouts)],
            "distributions_complete": True, "corporate_actions_resolved": True}


def test_market_analyzer_uses_previous_close_and_compares_payouts():
    result = analyze_distribution_market(market_fixture(), TODAY)
    assert result["frequency"] == "Monthly"
    assert result["low"] == pytest.approx(120)
    assert result["high"] == pytest.approx(225)
    assert result["latest"] == pytest.approx(180)
    assert result["average"] == pytest.approx((120 + 150 + 120 + 225 + 180 + 180) / 6)
    assert result["down_average"] == pytest.approx((150 + 225) / 2)
    assert result["up_average"] == pytest.approx((120 + 180) / 2)
    assert result["down_up"] == pytest.approx(37.5)
    assert result["price_change"] == pytest.approx(0)
    assert result["payout_trend"] == pytest.approx(50)
    assert result["ttm_per_share"] == pytest.approx(7.5)
    assert result["ttm_yield"] == pytest.approx(50)
    assert result["events"][0]["close"] == 10  # ex-date close was 20


def test_new_fund_missing_previous_close_and_missing_corporate_actions():
    market = market_fixture()
    market["prices"] = market["prices"][2:]  # no price before the first payout
    result = analyze_distribution_market(market, TODAY)
    assert result["ttm_yield"] is None
    assert result["events"][0]["annualized_yield"] is None
    assert result["priced_count"] == 5
    market["corporate_actions_resolved"] = False
    assert analyze_distribution_market(market, TODAY)["status"] == "unavailable"


def monthly_market(payouts):
    """A $10 fund paying on the given (date, amount) list, closing at $10 every day."""
    first = date.fromisoformat(payouts[0][0])
    days = [first.replace(day=1).replace(year=first.year - 1)]
    while days[-1] < TODAY:
        days.append(date.fromordinal(days[-1].toordinal() + 1))
    return {"provider": "test", "prices": [{"date": d.isoformat(), "close": 10} for d in days],
            "distributions": [{"date": d, "amount": a} for d, a in payouts],
            "distributions_complete": True, "corporate_actions_resolved": True}


REGULAR = [(f"2025-{m:02d}-10", 0.1) for m in range(1, 13)] + [(f"2026-{m:02d}-10", 0.1) for m in range(1, 8)]


def test_a_payout_listed_twice_counts_once():
    payouts = sorted(REGULAR + [("2025-06-11", 0.1)])
    result = analyze_distribution_market(monthly_market(payouts), TODAY)
    assert result["payout_count"] == len(REGULAR)
    assert result["high"] == pytest.approx(12)
    assert result["ttm_per_share"] == pytest.approx(1.2)


def test_a_special_is_not_annualized_but_stays_in_trailing_cash():
    payouts = [(d, 1.5 if d == "2025-12-10" else a) for d, a in REGULAR]
    result = analyze_distribution_market(monthly_market(payouts), TODAY)
    assert result["high"] == pytest.approx(12)
    assert result["average"] == pytest.approx(12)
    assert result["special_count"] == 1
    special = next(e for e in result["events"] if e["date"] == "2025-12-10")
    assert special["special"] and special["annualized_yield"] is None
    assert result["ttm_per_share"] == pytest.approx(0.1 * 11 + 1.5)
    assert result["last_close"] == 10


def test_a_special_as_the_latest_payout_leaves_latest_at_the_regular_rate():
    result = analyze_distribution_market(monthly_market(REGULAR + [("2026-07-28", 2.0)]), TODAY)
    assert result["latest"] == pytest.approx(12)
    assert result["latest_date"] == "2026-07-10"
    assert result["frequency"] == "Monthly"


def test_an_extra_payment_between_regular_ones_does_not_make_the_fund_look_weekly():
    payouts = sorted(REGULAR + [("2025-12-22", 0.15)])
    result = analyze_distribution_market(monthly_market(payouts), TODAY)
    assert result["high"] == pytest.approx(12)
    assert result["low"] == pytest.approx(12)
    assert [e["date"] for e in result["events"] if e["special"]] == ["2025-12-22"]


def test_two_specials_a_few_payouts_apart_are_both_specials():
    # BST-like: $0.25 monthly, with capital-gains specials three months apart.
    payouts = [(d, 2.5 if d in ("2025-09-10", "2025-12-10") else 0.25) for d, _ in REGULAR]
    result = analyze_distribution_market(monthly_market(payouts), TODAY)
    assert [e["date"] for e in result["events"] if e["special"]] == ["2025-09-10", "2025-12-10"]
    assert result["high"] == pytest.approx(30)
    # The second special is the latest payout, with neighbours on one side only.
    latest = [(d, a) for d, a in payouts if d <= "2025-12-10"]
    result = analyze_distribution_market(monthly_market(latest), TODAY)
    assert [e["date"] for e in result["events"] if e["special"]] == ["2025-09-10", "2025-12-10"]
    assert result["latest_date"] == "2025-11-10"


def test_a_fund_that_varies_its_payout_has_no_specials():
    amounts = [0.1, 0.25, 0.12, 0.3, 0.15, 0.22, 0.4, 0.18, 0.3, 0.2, 0.35, 0.15]
    payouts = [(f"2025-{m:02d}-10", a) for m, a in zip(range(1, 13), amounts)]
    result = analyze_distribution_market(monthly_market(payouts), TODAY)
    assert result["special_count"] == 0
    assert result["high"] == pytest.approx(48)


def test_analyzer_api_preserves_individual_market_errors(connection, monkeypatch):
    def loader(ticker, start, end):
        if ticker == "FAIL":
            raise RuntimeError("unavailable")
        return market_fixture()

    monkeypatch.setattr(app_module, "_nav_screen_market_history", loader)
    client = app_module.app.test_client()
    response = client.get("/api/portfolio-distributions/analyzer?tickers=QQQI,FAIL,QQQI&profile_id=2")
    assert response.status_code == 200
    rows = response.get_json()["rows"]
    assert [(r["ticker"], r["status"]) for r in rows] == [("QQQI", "ok"), ("FAIL", "unavailable")]
    assert client.get("/api/portfolio-distributions/analyzer").status_code == 400


def test_a_locked_frequency_sets_the_current_schedule():
    # Listings a week apart make a monthly fund's latest gaps look weekly.
    # A frequency picked by hand on the holdings screen wins, and the
    # schedule the market data shows is still reported so a stale lock shows.
    payouts = REGULAR[:-1] + [("2026-06-17", 0.1), ("2026-06-24", 0.1), ("2026-07-01", 0.1)]
    market = monthly_market(payouts)
    assert analyze_distribution_market(market, TODAY)["frequency"] == "Weekly"
    result = analyze_distribution_market(market, TODAY, "W", frequency_locked="M")
    assert (result["frequency"], result["payments_per_year"], result["frequency_locked"]) == ("Monthly", 12, True)
    assert result["detected_frequency"] == "Weekly"
    # Broker-recorded payouts are not market data: they do not change what the provider shows.
    recorded = {**market, "recorded_distributions": [{"date": d} for d in ("2026-06-17", "2026-06-24", "2026-07-01")]}
    assert analyze_distribution_market(recorded, TODAY, frequency_locked="M")["detected_frequency"] == "Monthly"
    # A new weekly fund with two listings a fortnight apart (the provider has
    # not published the week between) shows no market schedule to compare.
    new_fund = monthly_market([("2026-07-16", 0.05), ("2026-07-29", 0.055)])
    assert analyze_distribution_market(new_fund, TODAY, frequency_locked="W")["detected_frequency"] is None
    # An unrecognised locked value is ignored, and a hint never overrides spacing.
    assert analyze_distribution_market(market, TODAY, "M", frequency_locked="?")["frequency"] == "Weekly"
    assert analyze_distribution_market(market, TODAY, "M")["frequency_locked"] is False


def test_analyzer_api_uses_a_locked_holdings_frequency(connection, monkeypatch):
    monkeypatch.setattr(app_module, "_nav_screen_market_history", lambda ticker, start, end: market_fixture())
    conn = connection
    conn.executemany("INSERT INTO all_account_info (ticker, profile_id, quantity, div_frequency, div_frequency_locked)"
                     " VALUES (?, ?, ?, ?, ?)", [("QQQI", 2, 10, "Q", 1), ("QQQI", 3, 5, "W", 0)])
    conn.commit()
    client = app_module.app.test_client()
    [row] = client.get("/api/portfolio-distributions/analyzer?tickers=QQQI&profile_id=2").get_json()["rows"]
    assert (row["frequency"], row["payments_per_year"], row["frequency_locked"]) == ("Quarterly", 4, True)
    assert row["detected_frequency"] == "Monthly"
    conn.execute("UPDATE all_account_info SET div_frequency_locked = 0")
    conn.commit()
    [row] = client.get("/api/portfolio-distributions/analyzer?tickers=QQQI&profile_id=2").get_json()["rows"]
    assert (row["frequency"], row["frequency_locked"]) == ("Monthly", False)
