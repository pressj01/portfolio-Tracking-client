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
        {"date": "2026-12-15", "amount": 0.177, "pay_date": "2026-12-16", "ex_date_inferred": False}]
    assert recorded_payouts(conn, "NEWF", [9], date(2026, 12, 18)) == []


def test_guessed_ex_date_is_flagged(conn):
    conn.execute("DELETE FROM dividend_schedule_history")
    [payout] = recorded_payouts(conn, "NEWF", [2, 3, 4], date(2026, 12, 18))
    assert payout["date"] == "2026-12-15" and payout["ex_date_inferred"] is True


def test_guessed_ex_date_does_not_duplicate_a_published_monthly_payout():
    # Monthly payer whose ex-date is about ten days before payment. The broker
    # records only the pay date, so the guessed ex-date (the weekday before
    # payment) is a week after the published one: the same payment, not a
    # second one. A payment the provider has not listed yet is still added.
    days = [date(2026, 9, 1).toordinal() + i for i in range(122)]
    market = {"prices": [{"date": date.fromordinal(d).isoformat(), "close": 13.0} for d in days],
              "distributions": [{"date": d, "amount": 0.17} for d in ("2026-08-21", "2026-09-21", "2026-10-22", "2026-11-23")],
              "splits": []}
    recorded = [{"date": "2026-10-30", "amount": 0.17, "pay_date": "2026-11-02", "ex_date_inferred": True},
                {"date": "2026-11-30", "amount": 0.17, "pay_date": "2026-12-01", "ex_date_inferred": True},
                {"date": "2026-12-30", "amount": 0.17, "pay_date": "2026-12-31", "ex_date_inferred": True}]
    merged = with_recorded_payouts(market, recorded)
    assert merged["recorded_distributions"] == [{"date": "2026-12-30", "amount": 0.17, "source": "recorded"}]
    # Cash/share far above recent published payouts means the ledger's share
    # count is wrong (one account showed $6 a share for a $1 dividend).
    wrong = [{"date": "2026-12-30", "amount": 0.6, "pay_date": "2026-12-31", "ex_date_inferred": True}]
    assert with_recorded_payouts(market, wrong) is market
    # A known ex-date keeps the narrow match: a week apart is a different payout.
    known = [{**recorded[0], "ex_date_inferred": False}]
    assert [d["date"] for d in with_recorded_payouts(market, known)["recorded_distributions"]] == ["2026-10-30"]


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
