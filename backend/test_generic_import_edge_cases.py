"""Generic import edge cases: files as people actually make them.

Runs on the suite's throwaway database (conftest.py) with market data
stubbed out, so nothing here reaches Yahoo or the developer's portfolio.db.
"""
import datetime as dt
import io
import os
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

import openpyxl
import pandas as pd

import config
import import_data
from import_data import _parse_number, import_from_upload
from routes.imports import _read_generic_positions_csv
from transaction_import import parse_generic_transactions

PROFILE = 9301


class _NoInfo:
    info = {}


def _write(data, suffix):
    fh = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    fh.write(data)
    fh.close()
    return fh.name


def _xlsx_frame(rows):
    """What pd.read_excel hands the importer for a sheet with these rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return pd.read_excel(buf, engine="openpyxl")


class GenericPositionsEdgeCaseTest(unittest.TestCase):
    def setUp(self):
        self.paths = []
        patches = [
            mock.patch.object(import_data.market_data, "download", lambda *a, **k: pd.DataFrame()),
            mock.patch.object(import_data.market_data, "ticker", lambda s: _NoInfo()),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        conn = config.get_connection()
        conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (?, 'Edge Case Account')", (PROFILE,))
        conn.execute("DELETE FROM all_account_info WHERE profile_id = ?", (PROFILE,))
        conn.commit()
        conn.close()

    def tearDown(self):
        conn = config.get_connection()
        conn.execute("DELETE FROM all_account_info WHERE profile_id = ?", (PROFILE,))
        conn.execute("DELETE FROM ticker_categories WHERE profile_id = ?", (PROFILE,))
        conn.commit()
        conn.close()
        for path in self.paths:
            try:
                os.remove(path)
            except OSError:
                pass

    def _csv(self, text):
        path = _write(text.encode(), ".csv")
        self.paths.append(path)
        return _read_generic_positions_csv(path)

    def _holdings(self, cols="ticker, quantity, price_paid"):
        conn = config.get_connection()
        rows = [tuple(r) for r in conn.execute(
            f"SELECT {cols} FROM all_account_info WHERE profile_id = ? ORDER BY ticker", (PROFILE,))]
        conn.close()
        return rows

    def test_formatted_numbers_in_a_csv_are_read(self):
        # Excel writes formatted cells into a CSV as displayed text.
        df = self._csv('Ticker,Shares,Price Paid\nSCHD,"1,000",$27.50\nJEPI,50,"$1,055.25"\n')
        import_from_upload(df, PROFILE)
        self.assertEqual(self._holdings(), [("JEPI", 50.0, 1055.25), ("SCHD", 1000.0, 27.5)])

    def test_dates_typed_in_excel_are_stored_as_text(self):
        df = _xlsx_frame([
            ["Ticker", "Shares", "Ex-Div Date", "Pay Date"],
            ["SCHD", 10, dt.datetime(2026, 3, 20), dt.datetime(2026, 3, 25)],
        ])
        import_from_upload(df, PROFILE)
        self.assertEqual(self._holdings("ticker, ex_div_date, div_pay_date"),
                         [("SCHD", "03/20/26", "03/25/26")])

    def test_a_ticker_listed_twice_is_refused_with_its_name(self):
        df = self._csv("Ticker,Shares\nSCHD,10\nschd,5\nJEPI,3\n")
        with self.assertRaisesRegex(ValueError, r"SCHD is listed more than once.*Nothing was imported"):
            import_from_upload(df, PROFILE)
        self.assertEqual(self._holdings(), [])

    def test_a_failed_import_rolls_back_and_releases_the_database(self):
        df = self._csv("Ticker,Shares,Category\nSCHD,10,Growth\nJEPI,3,Income\n")
        with mock.patch.object(import_data, "_apply_category_assignments", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                import_from_upload(df, PROFILE)
        self.assertEqual(self._holdings(), [], "the rows written before the failure were kept")
        # Another connection can write straight away: no lock was left behind.
        conn = sqlite3.connect(config.DB_PATH, timeout=1)
        try:
            started = time.monotonic()
            conn.execute("BEGIN IMMEDIATE")
            conn.rollback()
            self.assertLess(time.monotonic() - started, 1)
        finally:
            conn.close()

    def test_an_amount_column_is_not_read_as_shares(self):
        df = self._csv("Ticker,Amount\nSCHD,2750.00\n")
        with self.assertRaisesRegex(ValueError, "Shares"):
            import_from_upload(df, PROFILE)

    def test_a_number_as_a_column_header_is_ignored(self):
        df = _xlsx_frame([["Ticker", "Shares", 2024], ["SCHD", 10, 1]])
        import_from_upload(df, PROFILE)
        self.assertEqual(self._holdings("ticker, quantity"), [("SCHD", 10.0)])

    def test_a_title_row_above_the_header_is_skipped(self):
        for name, df in (
            ("excel", _xlsx_frame([["My holdings"], ["Ticker", "Shares"], ["SCHD", 10]])),
            ("csv", self._csv("My holdings\nTicker,Shares\nSCHD,10\n")),
        ):
            with self.subTest(name):
                import_from_upload(df, PROFILE)
                self.assertEqual(self._holdings("ticker, quantity"), [("SCHD", 10.0)])
                self.tearDown()
                self.setUp()

    def test_preview_follows_the_same_rules(self):
        from import_data import preview_upload

        conn = config.get_connection()
        try:
            result = preview_upload(self._csv('My holdings\nTicker,Shares,Price Paid\nSCHD,"1,000",$27.50\n'),
                                    PROFILE, conn)
        finally:
            conn.close()
        self.assertEqual([(r["ticker"], r["shares"], r["price_paid"]) for r in result["rows"]],
                         [("SCHD", 1000.0, 27.5)])


class ParseNumberTest(unittest.TestCase):
    def test_numbers_as_people_type_them(self):
        cases = {
            "1,000": 1000.0, "$27.50": 27.5, "$1,055.25": 1055.25, "(12.50)": -12.5,
            "-3": -3.0, "5%": 0.05, " 42 ": 42.0, 7: 7.0, 2.5: 2.5,
            "": None, "-": None, "abc": None, None: None, float("nan"): None, True: None,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                got = _parse_number(raw)
                if expected is None:
                    self.assertIsNone(got)
                else:
                    self.assertAlmostEqual(got, expected)


class GenericTransactionDateTest(unittest.TestCase):
    def _parse(self, body):
        path = _write(("Date,Type,Ticker,Shares,Price Per Share,Amount\n" + body).encode(), ".csv")
        try:
            return parse_generic_transactions(path, "t.csv")
        finally:
            os.remove(path)

    def test_day_first_files_are_read_day_first(self):
        result = self._parse("13/10/2026,BUY,SCHD,10,27,\n03/11/2026,BUY,JEPI,2,55,\n")
        self.assertEqual([t["date"] for t in result["transactions"]], ["2026-10-13", "2026-11-03"])
        self.assertIn("day/month", result["date_note"])
        self.assertEqual(result["summary"]["filtered"], 0)

    def test_us_files_are_read_month_first_without_a_note(self):
        result = self._parse("1/15/2026,BUY,SCHD,10,27,\n03/04/2026,BUY,JEPI,2,55,\n")
        self.assertEqual([t["date"] for t in result["transactions"]], ["2026-01-15", "2026-03-04"])
        self.assertNotIn("date_note", result)

    def test_ambiguous_files_are_read_month_first_with_a_note(self):
        result = self._parse("03/10/2026,BUY,SCHD,10,27,\n")
        self.assertEqual(result["transactions"][0]["date"], "2026-03-10")
        self.assertIn("month/day", result["date_note"])

    def test_mixed_orders_are_refused(self):
        with self.assertRaisesRegex(ValueError, "mixes month/day dates"):
            self._parse("1/15/2026,BUY,SCHD,10,27,\n15/01/2026,BUY,JEPI,2,55,\n")

    def test_two_digit_years_and_iso_dates(self):
        result = self._parse("1/15/26,BUY,SCHD,10,27,\n2026-02-03,DIVIDEND,SCHD,,,8.25\n")
        self.assertEqual([t["date"] for t in result["transactions"]], ["2026-01-15", "2026-02-03"])

    def test_the_template_itself_has_no_date_note(self):
        path = os.path.join(os.path.dirname(__file__), "..", "templates", "generic_transactions_template.xlsx")
        self.assertNotIn("date_note", parse_generic_transactions(path, "generic_transactions_template.xlsx"))


if __name__ == "__main__":
    unittest.main()
