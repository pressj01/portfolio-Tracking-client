"""Yahoo pay dates are kept for 12 hours and fetched in parallel.

The dividend calendar used to ask Yahoo for every holding's next pay date one
after another on each rebuild, which made the first Dashboard load after a
restart (and every load after a price refresh) wait about 12 seconds.
"""
import datetime
import threading
import time
from unittest.mock import patch

import pytest

import app as app_module
import yahoo_gateway
from config import get_connection

TICKERS = ("ZZPAYA", "ZZPAYB", "ZZPAYC")


@pytest.fixture(autouse=True)
def _forget_test_pay_dates():
    def clear():
        yahoo_gateway.reset_persistence()
        conn = get_connection()
        try:
            conn.execute(
                "DELETE FROM market_data_cache WHERE kind = ? AND ticker LIKE 'ZZPAY%'",
                (app_module._YF_PAY_DATE_KIND,),
            )
            conn.commit()
        finally:
            conn.close()

    clear()
    yield
    clear()


class FakeTicker:
    def __init__(self, calendar):
        self.calendar = calendar


def test_answers_are_stored_and_reused_after_a_restart():
    pay = datetime.date.today() + datetime.timedelta(days=9)
    calendars = {"ZZPAYA": {"Dividend Date": pay}, "ZZPAYB": {}, "ZZPAYC": {"Dividend Date": pay.isoformat()}}
    asked = []

    def ticker(symbol):
        asked.append(symbol)
        return FakeTicker(calendars[symbol])

    with patch.object(app_module, "_yf_ticker", side_effect=ticker):
        assert app_module._yf_div_pay_dates(TICKERS) == {"ZZPAYA": pay, "ZZPAYC": pay}
    assert sorted(asked) == sorted(TICKERS)

    # A restart empties memory; the stored answers, "no date" included, remain.
    yahoo_gateway.reset_persistence()
    with patch.object(app_module, "_yf_ticker", side_effect=AssertionError("asked Yahoo again")):
        assert app_module._yf_div_pay_dates(TICKERS) == {"ZZPAYA": pay, "ZZPAYC": pay}


def test_stored_answers_expire_after_12_hours():
    pay = datetime.date.today() + datetime.timedelta(days=3)
    with patch.object(app_module, "_yf_ticker", return_value=FakeTicker({"Dividend Date": pay})):
        app_module._yf_div_pay_dates(["ZZPAYA"])
    yahoo_gateway.reset_persistence()
    stale = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
        seconds=app_module._YF_PAY_DATE_TTL_SEC + 60)
    conn = get_connection()
    try:
        conn.execute("UPDATE market_data_cache SET fetched_at = ? WHERE kind = ? AND ticker = 'ZZPAYA'",
                     (stale.isoformat(), app_module._YF_PAY_DATE_KIND))
        conn.commit()
    finally:
        conn.close()
    newer = pay + datetime.timedelta(days=30)
    with patch.object(app_module, "_yf_ticker", return_value=FakeTicker({"Dividend Date": newer})):
        assert app_module._yf_div_pay_dates(["ZZPAYA"]) == {"ZZPAYA": newer}


def test_a_failed_request_is_not_stored():
    def broken(symbol):
        raise ConnectionError("network down")

    with patch.object(app_module, "_yf_ticker", side_effect=broken):
        assert app_module._yf_div_pay_dates(["ZZPAYA"]) == {}
    pay = datetime.date.today() + datetime.timedelta(days=5)
    with patch.object(app_module, "_yf_ticker", return_value=FakeTicker({"Dividend Date": pay})):
        assert app_module._yf_div_pay_dates(["ZZPAYA"]) == {"ZZPAYA": pay}


def test_missing_dates_are_fetched_in_parallel():
    pay = datetime.date.today() + datetime.timedelta(days=7)
    running, peak, lock = [0], [0], threading.Lock()

    def slow_pay_date(symbol):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with lock:
            running[0] -= 1
        return pay

    with patch.object(app_module, "_yf_div_pay_date", side_effect=slow_pay_date):
        found = app_module._yf_div_pay_dates(TICKERS)
    assert found == {ticker: pay for ticker in TICKERS}
    assert peak[0] > 1
