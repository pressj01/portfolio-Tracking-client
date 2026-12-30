"""Wells Fargo Portfolio Positions and Account Activity imports.

Wells Fargo exports both as Excel 97-2003 workbooks. The downloadable
templates keep the same layout as CSV, so these tests read them through the
same parsers, then import through the API the way Broker Import does.
"""

import datetime
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
import config
import database
from create_template import (
    create_wells_fargo_activity_template,
    create_wells_fargo_positions_template,
)
from transaction_import import (
    PARSERS,
    parse_etrade_csv,
    parse_wells_fargo_activity,
    parse_wells_fargo_positions,
)

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
TODAY = datetime.date.today()


def _write(tmp, name, lines):
    path = Path(tmp) / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class WellsFargoParserTest(unittest.TestCase):
    def test_positions_template_reads_every_section(self):
        path = Path(create_wells_fargo_positions_template())
        result = parse_wells_fargo_positions(str(path), path.name)

        by_ticker = {p["ticker"]: p for p in result["positions"]}
        self.assertEqual(set(by_ticker), {"PSA-PRH", "SCHD", "JEPI", "UTG"})
        self.assertEqual(result["source_format"], "wells_fargo")
        self.assertEqual(result["account_number"], "1234")
        self.assertEqual(result["as_of"], "2026-04-10")
        self.assertEqual(result["summary"]["cash"], 1350.25)
        self.assertEqual(result["summary"]["account_value"], 15190.25)
        pref = by_ticker["PSA-PRH"]
        self.assertEqual(pref["quantity"], 100)
        self.assertEqual(pref["purchase_value"], 1800.0)
        self.assertEqual(pref["cost_per_share"], 18.0)
        self.assertEqual(pref["current_value"], 1520.0)
        self.assertEqual(pref["gain_or_loss"], -280.0)
        self.assertEqual(pref["description"], "PUBLIC STORAGE 5.60% PFD H")
        self.assertEqual(by_ticker["UTG"]["asset_type"], "Closed End")

    def test_activity_template_reads_trades_dividends_and_cash(self):
        path = Path(create_wells_fargo_activity_template())
        result = parse_wells_fargo_activity(str(path), path.name)

        self.assertEqual(result["source_format"], "wells_fargo_transactions")
        self.assertEqual(result["account_number"], "1234")
        summary = result["summary"]
        self.assertEqual((summary["buys"], summary["sells"], summary["dividends"]), (2, 1, 1))
        self.assertEqual(summary["drip_detected"], 1)
        txns = result["transactions"]
        self.assertEqual([t["date"] for t in txns], sorted(t["date"] for t in txns))
        dividend, drip = txns[0], txns[1]
        self.assertEqual((dividend["type"], dividend["ticker"], dividend["dividend_amount"]), ("DIVIDEND", "UTG", 7.6))
        self.assertEqual((drip["type"], drip["ticker"], drip["shares"]), ("BUY", "UTG", 0.691))
        self.assertTrue(drip["notes"].startswith("[DRIP]"))
        sell = next(t for t in txns if t["type"] == "SELL")
        self.assertEqual((sell["ticker"], sell["shares"], sell["price_per_share"], sell["fees"]), ("JEPI", 10.0, 57.25, 0.02))
        kinds = {(r["activity_type"], r["performance_treatment"]) for r in result["account_activity"]}
        self.assertEqual(kinds, {("INTEREST", "INCOME"), ("TRANSFER_IN", "EXTERNAL_FLOW")})

    def test_shares_bought_today_are_costed_at_todays_price(self):
        # Wells Fargo leaves today's 10 shares out of Total Cost and gain/loss.
        header = "Description,Symbol,Last Price ($),Market Value,Cost Basis,Shares,Original Cost,Total Cost1,Unrealized Gain/Loss ($)1"
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "WFA_Portfolio_Positions.csv", [
                "Account Number: *9876",
                "ETFs",
                header,
                "SAMPLE DIVIDEND ETF,AAAA,150.00,4500.00,140.00,30,2700.00,2800.00,200.00",
                "Total ETFs,,,4500.00,,,2700.00,2800.00,200.00",
            ])
            result = parse_wells_fargo_positions(str(path), path.name)

        etf = result["positions"][0]
        # 20 shares at Total Cost (wash-sale adjusted, not Original Cost) + 10 at $150.
        self.assertEqual(etf["purchase_value"], 4300.0)
        self.assertEqual(etf["gain_or_loss"], 200.0)
        self.assertEqual(result["summary"]["intraday_cost_estimated"], ["AAAA"])

    def test_options_are_skipped_and_preferreds_renamed(self):
        header = "Description,Symbol,Last Price ($),Market Value,Shares,Total Cost1"
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "positions.csv", [
                "Stocks", header, "Preferred Stock",
                "SAMPLE CORP 6.00% PFD,BBBB.PRA,20.00,2000.00,100,2500.00",
                "Total Stocks,,,2000.00,,2500.00",
                "Options", header,
                "CALL CCCC 06/18/26 30,CCCC 260618C30,1.00,100.00,1,50.00",
                "Total Options,,,100.00,,50.00",
            ])
            result = parse_wells_fargo_positions(str(path), path.name)

        self.assertEqual([p["ticker"] for p in result["positions"]], ["BBBB-PRA"])
        self.assertEqual(result["summary"]["options"], 1)

    def test_description_starting_with_total_is_a_holding_not_a_section_total(self):
        header = "Description,Symbol,Last Price ($),Market Value,Shares,Total Cost1"
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "positions.csv", [
                "Stocks", header,
                "SAMPLE ONE INC,AAAA,10.00,1000.00,100,900.00",
                "TOTALSAMPLE SE ADR,BBBB,20.00,2000.00,100,1800.00",
                "TOTAL SAMPLE RETURN FUND,CCCC,30.00,3000.00,100,2700.00",
                "SAMPLE TWO CORP,DDDD,40.00,4000.00,100,3600.00",
                "Total Stocks,,,10000.00,,9000.00",
                "ETFs", header,
                "SAMPLE ETF,EEEE,50.00,5000.00,100,4500.00",
                "Total ETFs,,,5000.00,,4500.00",
            ])
            result = parse_wells_fargo_positions(str(path), path.name)

        self.assertEqual(
            [p["ticker"] for p in result["positions"]],
            ["AAAA", "BBBB", "CCCC", "DDDD", "EEEE"],
        )
        self.assertEqual(result["summary"]["filtered"], 0)

    def test_wrong_file_for_the_step_names_the_right_format(self):
        positions = create_wells_fargo_positions_template()
        activity = create_wells_fargo_activity_template()
        with self.assertRaisesRegex(ValueError, r"Wells Fargo \(Activity\)"):
            parse_wells_fargo_positions(activity, "activity.csv")
        with self.assertRaisesRegex(ValueError, r"Wells Fargo \(Positions\)"):
            parse_wells_fargo_activity(positions, "positions.csv")

    def test_formats_are_registered(self):
        self.assertIs(PARSERS["wells_fargo"], parse_wells_fargo_positions)
        self.assertIs(PARSERS["wells_fargo_transactions"], parse_wells_fargo_activity)
        self.assertEqual(app_module._normalise_dividend_payment_source("wells_fargo_transactions"), "wells_fargo")

    def test_etrade_template_description_reaches_the_position(self):
        path = TEMPLATES / "etrade_positions_template.csv"
        result = parse_etrade_csv(str(path), path.name)
        self.assertEqual(result["positions"][0]["description"], "JPMorgan Equity Premium Income ETF")


class BrokerImportDescriptionApiTest(unittest.TestCase):
    """Positions and activity imported through /api/import/transactions."""

    WF_PROFILE = 4
    ETRADE_PROFILE = 5

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
            "VALUES (1, 'Owner', NULL, 0, 1)"
        )
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
            "VALUES (?, 'WellsTrade', 'wells_fargo', 1, 2)",
            (self.WF_PROFILE,),
        )
        conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order) "
            "VALUES (?, 'E*TRADE IRA', 'etrade', 1, 3)",
            (self.ETRADE_PROFILE,),
        )
        conn.commit()
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_backup = app_module._create_import_backup
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        self._orig_db_path = config.DB_PATH
        config.DB_PATH = self.db_path
        app_module.get_connection = self._get_connection
        app_module._create_import_backup = lambda profile_id=None: None
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        app_module.get_connection = self._orig_get_connection
        app_module._create_import_backup = self._orig_backup
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        config.DB_PATH = self._orig_db_path
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _post(self, path, fmt, profile_id):
        response = self.client.post(
            f"/api/import/transactions?profile_id={profile_id}",
            data={
                "file": (io.BytesIO(Path(path).read_bytes()), Path(path).name),
                "format": fmt,
                "nav_date": TODAY.isoformat(),
            },
            content_type="multipart/form-data",
        )
        payload = response.get_json()
        self.assertEqual(response.status_code, 200, payload)
        return payload

    def _holdings(self, profile_id):
        conn = self._get_connection()
        try:
            return {
                row["ticker"]: dict(row)
                for row in conn.execute(
                    "SELECT * FROM all_account_info WHERE profile_id = ?", (profile_id,)
                )
            }
        finally:
            conn.close()

    def test_wells_fargo_positions_then_activity(self):
        self._post(create_wells_fargo_positions_template(), "wells_fargo", self.WF_PROFILE)
        holdings = self._holdings(self.WF_PROFILE)
        self.assertEqual(set(holdings), {"PSA-PRH", "SCHD", "JEPI", "UTG"})
        self.assertEqual(holdings["SCHD"]["quantity"], 200)
        self.assertEqual(holdings["SCHD"]["description"], "SCHWAB STRATEGIC TR US DIV ETF")

        self._post(create_wells_fargo_activity_template(), "wells_fargo_transactions", self.WF_PROFILE)
        conn = self._get_connection()
        try:
            types = {
                (row["ticker"], row["transaction_type"])
                for row in conn.execute(
                    "SELECT ticker, transaction_type FROM transactions WHERE profile_id = ?",
                    (self.WF_PROFILE,),
                )
            }
            dividends = conn.execute(
                "SELECT ticker, amount FROM dividend_payments WHERE profile_id = ?",
                (self.WF_PROFILE,),
            ).fetchall()
        finally:
            conn.close()
        self.assertIn(("SCHD", "BUY"), types)
        self.assertIn(("JEPI", "SELL"), types)
        self.assertIn(("UTG", 7.6), {(row["ticker"], row["amount"]) for row in dividends})
        # The positions file set the share counts; the activity file only adds history.
        self.assertEqual(self._holdings(self.WF_PROFILE)["SCHD"]["quantity"], 200)

    def test_etrade_template_description_shows_in_holdings(self):
        self._post(TEMPLATES / "etrade_positions_template.csv", "etrade", self.ETRADE_PROFILE)
        holding = self._holdings(self.ETRADE_PROFILE)["JEPI"]
        self.assertEqual(holding["description"], "JPMorgan Equity Premium Income ETF")

    def test_etrade_description_fills_a_holding_imported_without_one(self):
        lines = (TEMPLATES / "etrade_positions_template.csv").read_text(encoding="utf-8").splitlines()
        header_idx = next(i for i, line in enumerate(lines) if line.startswith("Symbol,"))
        without = []
        for idx, line in enumerate(lines):
            cells = line.split(",")
            if idx >= header_idx and len(cells) > 1:
                del cells[1]
            without.append(",".join(cells))
        with tempfile.TemporaryDirectory() as tmp:
            bare = _write(tmp, "PortfolioDownload.csv", without)
            self._post(bare, "etrade", self.ETRADE_PROFILE)
        self.assertEqual(self._holdings(self.ETRADE_PROFILE)["JEPI"]["description"] or "", "")

        self._post(TEMPLATES / "etrade_positions_template.csv", "etrade", self.ETRADE_PROFILE)
        holding = self._holdings(self.ETRADE_PROFILE)["JEPI"]
        self.assertEqual(holding["description"], "JPMorgan Equity Premium Income ETF")


if __name__ == "__main__":
    unittest.main()
