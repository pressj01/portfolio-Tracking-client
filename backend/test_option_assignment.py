"""Options Assignment Calendar: commitments, coverage, ex-dates and the preview."""

import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parent))

import option_assignment as oa
import option_trade_tracker as tracker
from database import ensure_tables_exist

TODAY = date(2026, 12, 22)


def memory_database():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    ensure_tables_exist(conn)
    conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (1, 'Owner')")
    conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (2, 'Brokerage')")
    conn.commit()
    return conn


def leg(side, kind, strike, expiration="2027-01-15", contracts=1, price=1.0):
    return {"position_side": side, "option_type": kind, "expiration": expiration,
            "strike": strike, "contracts": contracts, "price": price, "fees": 0}


class _CalendarCase(unittest.TestCase):
    def setUp(self):
        self.conn = memory_database()

    def tearDown(self):
        self.conn.close()

    def trade(self, underlying, strategy, legs, profile_id=2):
        tracker.create_trade(self.conn, profile_id, {
            "underlying": underlying, "strategy_type": strategy, "purpose": "Income",
            "opened_at": "2026-12-01", "legs": legs,
        })

    def calendar(self, prices, holdings=None, cash=None, dividends=None, assigned=None):
        trades = tracker.load_trades(self.conn, [2], status="OPEN")
        return oa.build_calendar(
            trades, holdings=holdings or {}, cash=cash or {2: {"cash": 0}},
            prices=prices, dividends=dividends or {}, today=TODAY, assigned=assigned,
        )


class CalendarTest(_CalendarCase):
    def test_cash_secured_put_needs_the_strike_and_buys_the_shares(self):
        self.trade("AAAA", "Cash-Secured Put", [leg("SHORT", "PUT", 60, contracts=2)])
        result = self.calendar(
            {"AAAA": 55.0},
            cash={2: {"cash": 10000, "money_market": 5000}},
            dividends={"AAAA": {"income_per_share": 2.0}},
        )
        account = result["accounts"][0]
        self.assertEqual(account["available_cash"], 15000)
        self.assertEqual(account["put_commitment"], 12000)
        self.assertEqual(account["put_shortfall"], 0)
        put = account["expirations"][0]["legs"][0]
        self.assertEqual((put["moneyness"], put["assigned"]), ("ITM", True))
        preview = account["preview"]
        self.assertEqual(preview["cash_after"], 3000)
        bought = preview["changes"][0]
        self.assertEqual((bought["ticker"], bought["shares_after"], bought["value_after"]), ("AAAA", 200, 11000))
        # Income at the rate another account records for AAAA.
        self.assertEqual((preview["income_before"], preview["income_after"]), (0, 400))

    def test_a_put_out_of_the_money_is_not_assumed_assigned_unless_chosen(self):
        self.trade("AAAA", "Cash-Secured Put", [leg("SHORT", "PUT", 60)])
        put_id = tracker.load_trades(self.conn, [2])[0]["legs"][0]["id"]
        result = self.calendar({"AAAA": 65.0}, cash={2: {"cash": 10000}})
        self.assertEqual(result["accounts"][0]["preview"]["cash_after"], 10000)
        chosen = self.calendar({"AAAA": 65.0}, cash={2: {"cash": 10000}}, assigned={put_id: True})
        self.assertEqual(chosen["accounts"][0]["preview"]["cash_after"], 4000)

    def test_a_put_spread_commits_only_its_width_and_nets_to_no_shares(self):
        self.trade("DDDD", "Bull Put Spread", [leg("LONG", "PUT", 540), leg("SHORT", "PUT", 545)])
        account = self.calendar({"DDDD": 500.0}, cash={2: {"cash": 1000}})["accounts"][0]
        self.assertEqual(account["put_commitment"], 500)
        short = next(l for l in account["expirations"][0]["legs"] if l["side"] == "SHORT")
        self.assertEqual(short["protected_by"][0]["strike"], 540)
        self.assertEqual(short["gross_put_commitment"], 54500)
        preview = account["preview"]
        self.assertEqual(preview["cash_after"], 500)
        self.assertEqual(preview["changes"], [])

    def test_puts_through_each_expiration_add_up_against_cash(self):
        self.trade("AAAA", "Cash-Secured Put", [leg("SHORT", "PUT", 60, "2027-01-15")])
        self.trade("BBBB", "Cash-Secured Put", [leg("SHORT", "PUT", 140, "2027-02-20")])
        account = self.calendar({"AAAA": 62.0, "BBBB": 150.0}, cash={2: {"cash": 10000}})["accounts"][0]
        first, second = account["expirations"]
        self.assertEqual((first["cumulative_put_commitment"], first["shortfall"]), (6000, 0))
        self.assertEqual((second["cumulative_put_commitment"], second["shortfall"]), (20000, 10000))
        self.assertEqual(account["warnings"][0]["kind"], "put_cash")

    def test_covered_calls_need_the_shares_and_flag_an_ex_date(self):
        self.trade("CCCC", "Covered Call", [leg("SHORT", "CALL", 400, contracts=2)])
        result = self.calendar(
            {"CCCC": 440.0},
            holdings={(2, "CCCC"): {"shares": 150, "price": 440.0, "value": 66000, "income_per_share": 3.64}},
            cash={2: {"cash": 0}},
            # The last ex-date is past; the next is projected a quarter on.
            dividends={"CCCC": {"ex_date": "11/20/26", "frequency": "Q", "amount": 0.50}},
        )
        account = result["accounts"][0]
        self.assertEqual(account["calls"], [{"ticker": "CCCC", "pledged": 200, "held": 150, "free": 0.0, "shortfall": 50}])
        call = account["expirations"][0]["legs"][0]
        self.assertIsNone(call["ex_dividend"])  # Feb 19 is after the Jan 15 expiration
        self.assertEqual(result["totals"]["uncovered_call_accounts"], 1)

        self.trade("CCCC", "Covered Call", [leg("SHORT", "CALL", 400, "2027-03-19")])
        account = self.calendar(
            {"CCCC": 440.0},
            holdings={(2, "CCCC"): {"shares": 300, "price": 440.0, "value": 132000, "income_per_share": 3.64}},
            dividends={"CCCC": {"ex_date": "11/20/26", "frequency": "Q", "amount": 0.50}},
        )["accounts"][0]
        march = account["expirations"][1]["legs"][0]
        self.assertEqual(march["ex_dividend"], {"date": "2027-02-20", "projected": True, "amount": 0.50, "early_risk": True})
        # Both calls assigned: 300 shares sold at 400.
        sold = account["preview"]["changes"][0]
        self.assertEqual((sold["shares_after"], account["preview"]["cash_after"]), (0, 120000))

    def test_index_options_settle_in_cash(self):
        self.trade("NDX", "Bull Put Spread", [leg("LONG", "PUT", 20000), leg("SHORT", "PUT", 20050)])
        account = self.calendar({"NDX": 19900.0}, cash={2: {"cash": 8000}})["accounts"][0]
        self.assertEqual(account["put_commitment"], 5000)
        legs = account["expirations"][0]["legs"]
        self.assertTrue(all(l["settlement"] == "cash" and l["share_effect"] == 0 for l in legs))
        self.assertEqual(account["preview"]["cash_after"], 3000)
        self.assertEqual(oa.quote_symbol("XSP"), ("^SPX", 0.1))

    def test_expired_legs_are_listed_apart_and_left_out_of_the_totals(self):
        self.trade("NDX", "Bull Put Spread", [
            leg("LONG", "PUT", 20000, "2026-11-20"), leg("SHORT", "PUT", 20050, "2026-11-20"),
        ])
        account = self.calendar({"NDX": 19000.0})["accounts"][0]
        self.assertEqual((account["open_leg_count"], len(account["expired"])), (0, 2))
        self.assertEqual(account["put_commitment"], 0)

    def test_separate_positions_expiring_together_are_flagged(self):
        self.trade("DDDD", "Iron Condor", [
            leg("LONG", "PUT", 540), leg("SHORT", "PUT", 545),
            leg("SHORT", "CALL", 660), leg("LONG", "CALL", 665),
        ])
        account = self.calendar({"DDDD": 600.0}, cash={2: {"cash": 1000}})["accounts"][0]
        self.assertEqual(account["expirations"][0]["overlapping_positions"], 1)
        self.assertFalse([w for w in account["warnings"] if w["kind"] == "same_day"])
        self.trade("AAAA", "Cash-Secured Put", [leg("SHORT", "PUT", 60)])
        account = self.calendar({"DDDD": 600.0, "AAAA": 62.0}, cash={2: {"cash": 10000}})["accounts"][0]
        self.assertEqual(account["expirations"][0]["overlapping_positions"], 2)
        self.assertTrue([w for w in account["warnings"] if w["kind"] == "same_day"])


class ActionItemsTest(_CalendarCase):
    def test_each_warning_becomes_an_action_center_item(self):
        self.trade("AAAA", "Cash-Secured Put", [leg("SHORT", "PUT", 60, contracts=3)])
        self.trade("CCCC", "Covered Call", [leg("SHORT", "CALL", 400, "2027-03-19", contracts=2)])
        calendar = self.calendar(
            {"AAAA": 62.0, "CCCC": 440.0},
            holdings={(2, "CCCC"): {"shares": 150, "price": 440.0, "value": 66000}},
            cash={2: {"cash": 10000}},
            dividends={"CCCC": {"ex_date": "11/20/26", "frequency": "Q", "amount": 0.50}},
        )
        items = {item[0]: item for item in oa.action_items(calendar)}
        self.assertEqual(set(items), {"option-put-cash-shortfall", "option-uncovered-calls", "option-early-assignment"})
        self.assertIn("Brokerage needs $18,000 with $10,000 available, short from 2027-01-15", items["option-put-cash-shortfall"][2])
        self.assertEqual(items["option-put-cash-shortfall"][3], 8000)
        self.assertIn("CCCC in Brokerage (200 pledged, 150 held)", items["option-uncovered-calls"][2])
        self.assertIn("CCCC 400 call before the 2027-02-20 ex-date", items["option-early-assignment"][2])

    def test_nothing_to_flag(self):
        self.assertEqual(oa.action_items(None), [])
        self.trade("AAAA", "Cash-Secured Put", [leg("SHORT", "PUT", 60)])
        self.assertEqual(oa.action_items(self.calendar({"AAAA": 62.0}, cash={2: {"cash": 10000}})), [])

    def test_the_action_center_reads_saved_prices_without_quotes(self):
        self.trade("AAAA", "Cash-Secured Put", [leg("SHORT", "PUT", 60)])
        with patch("options_api._fetch_quote", side_effect=AssertionError("no quotes on the Action Center")):
            calendar = oa.calendar_for_view(self.conn, False, [2])
        self.assertIsNone(calendar["prices"]["AAAA"]["price"])
        self.assertEqual(calendar["accounts"][0]["put_commitment"], 6000)
        self.assertIsNone(oa.calendar_for_view(memory_database(), False, [2]))


class NextExDividendTest(unittest.TestCase):
    def test_projection(self):
        self.assertEqual(oa.next_ex_dividend("12/30/26", "M", TODAY), (date(2026, 12, 30), False))
        self.assertEqual(oa.next_ex_dividend("10/31/26", "M", TODAY), (date(2026, 12, 31), True))
        self.assertEqual(oa.next_ex_dividend("2026-01-30", "M", TODAY), (date(2026, 12, 30), True))
        self.assertEqual(oa.next_ex_dividend("12/01/26", None, TODAY), (None, False))
        self.assertEqual(oa.next_ex_dividend("", "Q", TODAY), (None, False))


class RouteTest(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        ensure_tables_exist(conn)
        conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (2, 'Brokerage')")
        conn.execute("UPDATE profiles SET cash_value = 7000 WHERE id = 2")
        conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, current_price, current_value, "
            "description, estim_payment_per_year) VALUES ('AAAA', 2, 100, 62, 6200, 'EXAMPLE CO', 204)"
        )
        conn.commit()
        tracker.create_trade(conn, 2, {
            "underlying": "AAAA", "strategy_type": "Cash-Secured Put", "opened_at": "2026-12-01",
            "legs": [leg("SHORT", "PUT", 60, "2099-01-16")],
        })
        conn.close()

        def connect():
            c = sqlite3.connect(self.path)
            c.row_factory = sqlite3.Row
            return c

        app = Flask(__name__)
        with patch("config.get_connection", connect):
            oa.register_routes(app, get_profile_filter=lambda: (False, [2]))
        self.client = app.test_client()

    def tearDown(self):
        Path(self.path).unlink(missing_ok=True)

    def test_get_uses_the_held_price_and_post_tries_an_assumed_one(self):
        with patch("options_api._fetch_quote", side_effect=AssertionError("no quote needed")):
            body = self.client.get("/api/option-trades/assignment-calendar").get_json()
            self.assertEqual(body["prices"]["AAAA"], {"price": 62.0, "cash_settled": False, "market": 62.0, "assumed": False})
            account = body["accounts"][0]
            self.assertEqual((account["available_cash"], account["put_commitment"]), (7000, 6000))
            self.assertEqual(account["preview"]["assigned_legs"], [])

            body = self.client.post("/api/option-trades/assignment-calendar", json={"prices": {"AAAA": 50}}).get_json()
        preview = body["accounts"][0]["preview"]
        self.assertTrue(body["prices"]["AAAA"]["assumed"])
        self.assertEqual(preview["cash_after"], 1000)
        self.assertEqual(preview["changes"][0]["shares_after"], 200)
        self.assertEqual((preview["income_before"], preview["income_after"]), (204, 408))

    def test_the_latest_ex_date_any_account_records_is_used(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (3, 'IRA')")
            for pid, ex_date in ((2, "09/12/26"), (3, "12/12/26")):
                conn.execute("UPDATE all_account_info SET ex_div_date = ?, div_frequency = 'Q' WHERE profile_id = ?", (ex_date, pid))
            conn.execute(
                "INSERT INTO all_account_info (ticker, profile_id, quantity, current_price, ex_div_date, div_frequency) "
                "VALUES ('AAAA', 3, 10, 62, '12/12/26', 'Q')"
            )
            conn.commit()
            _, _, dividends = oa._scope_data(conn, [2, 3])
        finally:
            conn.close()
        self.assertEqual(dividends["AAAA"]["ex_date"], "12/12/26")

    def test_nothing_is_written(self):
        with patch("options_api._fetch_quote", side_effect=AssertionError):
            self.client.post("/api/option-trades/assignment-calendar", json={"prices": {"AAAA": 50}})
        conn = sqlite3.connect(self.path)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM option_executions").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT status FROM option_trades").fetchone()[0], "OPEN")
            self.assertEqual(conn.execute("SELECT cash_value FROM profiles WHERE id = 2").fetchone()[0], 7000)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
