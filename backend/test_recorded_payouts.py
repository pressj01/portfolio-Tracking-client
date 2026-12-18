"""Imported payments fill payouts market data has not published yet."""

import sqlite3
from datetime import date

import pytest

import database
from recorded_payouts import recorded_payouts, with_recorded_payouts


@pytest.fixture
def conn(tmp_path):
    db = sqlite3.connect(tmp_path / "payouts.db")
    database.ensure_tables_exist(db)
    db.executemany("INSERT INTO transactions (ticker, profile_id, transaction_date, transaction_type, shares, price_per_share)"
                   " VALUES (?,?,?,?,?,?)", [
                       ("NEWF", 2, "2026-11-03", "BUY", 100, 25), ("NEWF", 3, "2026-11-03", "BUY", 40, 25),
                       ("NEWF", 3, "2026-12-15", "BUY", 60, 25),  # on the ex-date: not entitled
                       ("NEWF", 4, "2026-11-03", "BUY", 1, 25),   # incomplete ledger in one account
                   ])
    db.executemany("INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?,?,?,?,?)", [
        ("NEWF", 2, "2026-12-16", 17.70, "schwab_transactions"),
        ("NEWF", 3, "2026-12-16", 7.08, "schwab_transactions"),
        ("NEWF", 4, "2026-12-16", 17.70, "schwab_transactions"),
        ("NEWF", 2, "2026-12-20", 99.0, "refresh_estimate"),
    ])
    db.execute("INSERT INTO dividend_schedule_history (ticker, profile_id, ex_div_date, pay_date, frequency, source)"
               " VALUES ('NEWF', 2, '12/15/26', '12/16/26', 'M', 'refresh')")
    yield db
    db.close()


def test_cash_per_share_held_before_ex_date_ignoring_estimates(conn):
    assert recorded_payouts(conn, "newf", [2, 3, 4], date(2026, 12, 18)) == [
        {"date": "2026-12-15", "amount": 0.177, "pay_date": "2026-12-16"}]
    assert recorded_payouts(conn, "NEWF", [9], date(2026, 12, 18)) == []


def test_merge_adds_only_unpublished_plausible_payouts_after_splits():
    market = {"prices": [{"date": f"2026-12-{d:02d}", "close": 24.0} for d in range(1, 18)],
              "distributions": [{"date": "2026-12-10", "amount": 0.052}], "splits": []}
    recorded = [{"date": "2026-12-11", "amount": 0.052}, {"date": "2026-12-15", "amount": 0.05},
                {"date": "2026-12-16", "amount": 9.0}, {"date": "2026-11-01", "amount": 0.05}]
    merged = with_recorded_payouts(market, recorded)
    assert [d["date"] for d in merged["distributions"]] == ["2026-12-10", "2026-12-15"]
    assert merged["recorded_distributions"] == [{"date": "2026-12-15", "amount": 0.05, "source": "recorded"}]
    assert len(market["distributions"]) == 1  # the cached provider payload is never changed
    split = {**market, "splits": [{"date": "2026-12-16", "ratio": 2.0}]}
    assert with_recorded_payouts(split, recorded) is split
