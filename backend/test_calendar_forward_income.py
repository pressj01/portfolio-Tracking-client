"""The Month calendar's forward income and its handling of one-off specials.

The Dashboard's Est. Monthly Income is the calendar's next twelve months / 12,
so a special the calendar repeats every cycle inflates it by the special each
month. Figures are made up.
"""

import datetime
import sqlite3
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as app_module


def _monthly_holding(**overrides):
    # Regular $0.20 a month on 100 shares ($240 a year); Div/Share is a
    # declared $3.00 special that went ex on 25 November.
    holding = {
        "ticker": "SPCL",
        "description": "Special Payer Fund",
        "date": "2026-11-25",
        "pay_date": "2026-12-02",
        "amount": 3.0,
        "freq": "M",
        "quantity": 100.0,
        "current_price": 10.0,
        "current_value": 1000.0,
        "annual_income": 240.0,
        "payment_income": 300.0,
        "payment_history": [
            "2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30", "2026-10-30",
        ],
    }
    holding.update(overrides)
    return holding


def _event_for(holding):
    event = dict(holding)
    event.update({"pay_estimated": True, "amount_estimated": True})
    return event


def _payments(holding, months):
    rows = []
    for month in months:
        rows.extend(
            row for row in app_module._project_dividend_payments_for_month(
                [holding], [_event_for(holding)], month
            )
            if row["ticker"] == holding["ticker"]
        )
    return [(row["calendar_pay_date"], row["payment_income"]) for row in rows]


class CalendarSpecialDistributionTest(unittest.TestCase):
    def test_unpaid_special_is_projected_once(self):
        payments = _payments(_monthly_holding(), ["2026-11", "2026-12", "2027-01", "2027-02"])

        self.assertEqual(len(payments), 4)
        amounts = sorted(amount for _date, amount in payments)
        self.assertEqual(amounts, [20.0, 20.0, 20.0, 300.0])
        # The first payment after the ex-date is the special's.
        self.assertEqual(payments[0], ("2026-11-30", 300.0))

    def test_paid_special_is_not_projected_again(self):
        holding = _monthly_holding(
            payment_history=_monthly_holding()["payment_history"] + ["2026-11-30"],
            payment_cash_by_date={"2026-11-30": 300.0},
        )

        payments = _payments(holding, ["2026-11", "2026-12", "2027-01"])

        self.assertEqual(payments, [
            ("2026-11-30", 300.0),  # recorded cash
            ("2026-12-31", 20.0),
            ("2027-01-29", 20.0),
        ])

    def test_lower_declared_payment_still_drives_the_projection(self):
        # A cut is the newest evidence of the rate: the calendar keeps it rather
        # than falling back to the trailing-year estimate.
        holding = _monthly_holding(amount=0.1, payment_income=10.0)

        payments = _payments(holding, ["2026-12", "2027-01"])

        self.assertEqual([amount for _date, amount in payments], [10.0, 10.0])

    def test_issuer_declared_rows_keep_their_own_amounts(self):
        holding = _monthly_holding()
        special = app_module._calendar_declared_special(holding)
        self.assertIsNotNone(special)
        self.assertEqual(special["regular"], 20.0)
        self.assertFalse(special["paid"])

        ordinary = _monthly_holding(amount=0.25, payment_income=25.0)
        self.assertIsNone(app_module._calendar_declared_special(ordinary))


class ForwardCalendarIncomeTest(unittest.TestCase):
    TODAY = datetime.date(2026, 11, 30)

    @staticmethod
    def _weekly():
        return {
            "ticker": "WKLY",
            "description": "Weekly Income Fund",
            "date": "2026-11-26",
            "pay_date": "2026-11-27",
            "amount": 0.1,
            "freq": "W",
            "quantity": 100.0,
            "current_price": 10.0,
            "current_value": 1000.0,
            "annual_income": 520.0,
            "payment_income": 10.0,
            "payment_history": [],
        }

    @staticmethod
    def _quarterly():
        return {
            "ticker": "QTRL",
            "description": "Quarterly Fund",
            "date": "2026-10-30",
            "pay_date": "2026-11-24",
            "amount": 0.5,
            "freq": "Q",
            "quantity": 100.0,
            "current_price": 40.0,
            "current_value": 4000.0,
            "annual_income": 200.0,
            "payment_income": 50.0,
            "payment_history": [],
        }

    def test_next_twelve_months_by_ticker(self):
        holdings = [self._weekly(), self._quarterly()]
        events = [_event_for(holding) for holding in holdings]

        result = app_module._forward_calendar_income(holdings, events, today=self.TODAY)

        self.assertEqual(result["start_date"], "2026-12-01")
        self.assertEqual(result["end_date"], "2027-11-30")
        weekly = result["ticker_income"]["WKLY"]
        self.assertIn(round(weekly / 10), (52, 53))
        # Quarterly: Feb, May, Aug and Nov 2027; this November's is past.
        self.assertEqual(result["ticker_income"]["QTRL"], 200.0)
        self.assertEqual(result["annual_income"], round(weekly + 200.0, 2))
        self.assertEqual(result["monthly_income"], round((weekly + 200.0) / 12, 2))

    def test_special_counts_once_in_the_year(self):
        holding = _monthly_holding(
            date="2026-12-24", pay_date="2026-12-31",
            payment_history=_monthly_holding()["payment_history"] + ["2026-11-30"],
        )

        result = app_module._forward_calendar_income(
            [holding], [_event_for(holding)], today=self.TODAY,
        )

        # Eleven regular months at $20 plus the December special.
        self.assertEqual(result["ticker_income"]["SPCL"], 11 * 20.0 + 300.0)

    def test_current_month_is_the_whole_calendar_month(self):
        # 1 December: nothing imported yet, so December is every scheduled
        # payment, including one dated today that no import has reached.
        today = datetime.date(2026, 12, 1)
        weekly = dict(self._weekly(), date="2026-11-30", pay_date="2026-12-01")
        holdings = [weekly, self._quarterly()]
        events = [_event_for(holding) for holding in holdings]

        result = app_module._forward_calendar_income(holdings, events, today=today)

        month = result["current_month"]
        self.assertEqual(month["month"], "2026-12")
        self.assertEqual(month["start_date"], "2026-12-01")
        self.assertEqual(month["end_date"], "2026-12-31")
        # Weekly pays on the 1st, 8th, 15th, 22nd and 29th; the quarterly fund
        # paid in November and next pays in February.
        self.assertEqual(month["ticker_income"], {"WKLY": 50.0})
        self.assertEqual(month["income"], 50.0)
        self.assertEqual(month["recorded_income"], 0.0)
        self.assertEqual(month["scheduled_income"], 50.0)
        self.assertEqual(month["payment_count"], 5)
        # The next-twelve-months window still starts tomorrow.
        self.assertEqual(result["start_date"], "2026-12-02")

    def test_current_month_counts_recorded_cash_once(self):
        today = datetime.date(2026, 12, 10)
        weekly = dict(
            self._weekly(),
            date="2026-11-30",
            pay_date="2026-12-01",
            payment_history=["2026-11-24", "2026-12-01", "2026-12-08"],
            # The 8 December payment came in above the estimate.
            payment_cash_by_date={"2026-12-01": 10.0, "2026-12-08": 12.5},
        )
        events = [_event_for(weekly)]

        result = app_module._forward_calendar_income([weekly], events, today=today)

        month = result["current_month"]
        self.assertEqual(month["recorded_income"], 22.5)
        self.assertEqual(month["ticker_recorded_income"], {"WKLY": 22.5})
        # 1st and 8th recorded, then the 15th, 22nd and 29th at $10.
        self.assertEqual(month["income"], 52.5)
        self.assertEqual(month["scheduled_income"], 30.0)

    def test_sold_position_keeps_its_cash_in_the_month_only(self):
        # GONE paid $40 on 3 December and was then sold in full: it is off
        # the calendar, but the cash was received this month.
        today = datetime.date(2026, 12, 10)
        holdings = [self._quarterly()]
        events = [_event_for(holding) for holding in holdings]

        result = app_module._forward_calendar_income(
            holdings, events, today=today,
            recorded_outside={
                "GONE": {"2026-12-03": 40.0, "2026-11-28": 25.0},
                # A ticker the calendar still shows is not counted twice.
                "QTRL": {"2026-12-05": 99.0},
            },
        )

        month = result["current_month"]
        self.assertEqual(month["ticker_income"], {"GONE": 40.0})
        self.assertEqual(month["ticker_recorded_income"], {"GONE": 40.0})
        self.assertEqual(month["income"], 40.0)
        self.assertEqual(month["recorded_income"], 40.0)
        self.assertEqual(month["scheduled_income"], 0.0)
        self.assertNotIn("GONE", result["ticker_income"])

    def test_late_december_cycle_still_counts_a_full_year(self):
        # On 28 December a month-end payer's current cycle can be dated today
        # and the same cycle next year a few days after the anniversary. The
        # day window then kept three quarterly payments, or eleven or thirteen
        # monthly ones.
        today = datetime.date(2026, 12, 28)
        quarterly = {
            "ticker": "QEND",
            "description": "Quarter-end Fund",
            "date": "2026-12-15",
            "pay_date": "2026-12-28",
            "amount": 0.5,
            "freq": "Q",
            "quantity": 100.0,
            "current_price": 40.0,
            "current_value": 4000.0,
            "annual_income": 200.0,
            "payment_income": 50.0,
            "payment_history": [
                "2024-12-30", "2025-03-31", "2025-06-30", "2025-09-30",
                "2025-12-30", "2026-03-31", "2026-06-30", "2026-09-30",
            ],
        }
        monthly_paid = {
            "ticker": "MEND",
            "description": "Month-end Fund",
            "date": "2026-12-10",
            "pay_date": "2026-12-22",
            "amount": 0.2,
            "freq": "M",
            "quantity": 100.0,
            "current_price": 10.0,
            "current_value": 1000.0,
            "annual_income": 240.0,
            "payment_income": 20.0,
            "payment_history": [
                "2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30",
                "2026-10-30", "2026-11-30", "2026-12-22",
            ],
        }
        monthly_ahead = dict(
            monthly_paid,
            ticker="MLTE",
            date="2026-12-18",
            pay_date="2026-12-30",
            payment_history=[
                "2026-06-27", "2026-07-29", "2026-08-27", "2026-09-29",
                "2026-10-28", "2026-11-27",
            ],
        )
        holdings = [quarterly, monthly_paid, monthly_ahead]
        events = []
        for holding in holdings:
            event = _event_for(holding)
            event["pay_estimated"] = False
            events.append(event)

        result = app_module._forward_calendar_income(holdings, events, today=today)

        self.assertEqual(result["ticker_income"]["QEND"], 200.0)
        self.assertEqual(result["ticker_income"]["MEND"], 240.0)
        self.assertEqual(result["ticker_income"]["MLTE"], 240.0)

    def test_endpoint_returns_the_view_total(self):
        holdings = [self._quarterly()]
        events = [_event_for(holding) for holding in holdings]
        # The view function itself: the per-request database setup is not
        # what is under test, and the connection here is a stand-in.
        with patch.object(app_module, "get_profile_filter", return_value=(False, [1])), \
             patch.object(app_module, "get_connection"), \
             patch.object(app_module, "_dividend_calendar_holdings_for_view", return_value=holdings), \
             patch.object(app_module, "_recorded_month_cash_outside_holdings",
                          return_value={"GONE": {datetime.date.today().isoformat(): 12.5}}), \
             patch.object(app_module, "_build_cal_events", return_value=events), \
             app_module.app.test_request_context("/api/div-calendar/forward-income"):
            response = app_module.div_calendar_forward_income()

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertIn("QTRL", payload["ticker_income"])
        self.assertAlmostEqual(payload["monthly_income"], payload["annual_income"] / 12, places=2)
        self.assertEqual(payload["current_month"]["ticker_recorded_income"]["GONE"], 12.5)


class AmplifyCalendarCadenceTest(unittest.TestCase):
    @staticmethod
    def _pack(next_ex, interval):
        dates = [next_ex - datetime.timedelta(days=interval * i) for i in range(3)]
        rows = []
        for index, ex_date in enumerate(dates):
            fields = {
                "exDate": {"stringValue": ex_date.isoformat()},
                "payableDate": {"stringValue": (ex_date + datetime.timedelta(days=1)).isoformat()},
                "amount": {"stringValue": "-"} if index == 0 else {"doubleValue": 0.5541},
                "type": {"stringValue": "income"},
            }
            rows.append({"mapValue": {"fields": fields}})
        return Mock(json=Mock(return_value={
            "fields": {
                "schema": {"integerValue": "1"},
                "rows": {"arrayValue": {"values": rows}},
            },
        }))

    def test_silj_projects_one_annual_payment_with_an_old_weekly_holding(self):
        self._check_silj_projection("W", 0.50, 2600.0)

    def test_silj_annual_holding_uses_issuer_amount_and_pay_date(self):
        self._check_silj_projection("A", 0.554, 55.40)

    def _check_silj_projection(self, frequency, amount, annual_income):
        today = datetime.date.today()
        ex_date = today + datetime.timedelta(days=14)
        pay_date = ex_date + datetime.timedelta(days=1)
        holding = _monthly_holding(
            ticker="SILJ",
            description="Junior Silver Miners ETF",
            date=(today - datetime.timedelta(days=6)).isoformat(),
            pay_date=(today - datetime.timedelta(days=5)).isoformat(),
            amount=amount,
            freq=frequency,
            annual_income=annual_income,
            payment_income=amount * 100,
            payment_history=[
                (today - datetime.timedelta(days=offset)).isoformat()
                for offset in (15, 8, 1)
            ],
        )
        with (
            patch("requests.get", return_value=self._pack(ex_date, 365)) as fetch,
            patch.object(app_module, "get_connection"),
            patch.object(app_module, "_build_dividend_lag_patterns", return_value={}),
            patch.object(app_module, "_load_persisted_market_payload", return_value=None),
            patch.object(app_module, "_persist_market_payload"),
            patch.object(app_module, "_DIVIDEND_CALENDAR_CACHE", {}),
            patch.object(app_module, "_OFFICIAL_DISTRIBUTION_CACHE", {}),
        ):
            events = app_module._build_cal_events([holding], False, [2])
            projection = app_module._forward_calendar_income([holding], events, today=today)

        self.assertIn("/SILJ/distributions_pack/full", fetch.call_args.args[0])
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(event["freq"], "A")
        self.assertEqual(event["freq_label"], "annual")
        self.assertEqual(event["pay_date"], pay_date.isoformat())
        self.assertFalse(event["pay_estimated"])
        self.assertTrue(event["amount_estimated"])
        self.assertEqual(event["annual_income"], 55.41)
        self.assertEqual(projection["payment_count"], 1)
        self.assertEqual(projection["ticker_income"], {"SILJ": 55.41})

    def test_sljy_pack_still_resolves_to_monthly(self):
        with patch("requests.get", return_value=self._pack(datetime.date.today(), 30)):
            snapshot = app_module._fetch_amplify_distribution_snapshot("SLJY")

        self.assertEqual(snapshot["freq"], "M")


class RecordedMonthCashOutsideHoldingsTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            "CREATE TABLE dividend_payments (profile_id INTEGER, ticker TEXT, "
            "payment_date TEXT, amount REAL, source TEXT)"
        )
        self.conn.executemany(
            "INSERT INTO dividend_payments VALUES (?, ?, ?, ?, ?)",
            [
                (2, "gone", "2026-12-03", 30.0, "broker_transactions"),
                (3, "GONE", "2026-12-03", 10.0, "broker_transactions"),
                (2, "HELD", "2026-12-04", 50.0, "broker_transactions"),
                (2, "GONE", "2026-11-28", 25.0, "broker_transactions"),   # last month
                (2, "GONE", "2026-12-12", 5.0, "broker_transactions"),    # after today
                (2, "EST", "2026-12-05", 8.0, "refresh_estimate"),
                (9, "OTHER", "2026-12-05", 7.0, "broker_transactions"),   # another account
            ],
        )

    def tearDown(self):
        self.conn.close()

    def test_only_unheld_tickers_paid_this_month_in_the_view(self):
        with patch.object(app_module, "_cash_profile_ids_for_read", return_value=[2, 3]):
            outside = app_module._recorded_month_cash_outside_holdings(
                self.conn, False, [1], [{"ticker": "held"}],
                today=datetime.date(2026, 12, 10),
            )

        self.assertEqual(outside, {"GONE": {"2026-12-03": 40.0}})


if __name__ == "__main__":
    unittest.main()
