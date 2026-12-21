"""Bond trades are imported under their CUSIP instead of being dropped."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transaction_import import (  # noqa: E402
    is_cusip,
    parse_etrade_transactions_xlsx,
    parse_fidelity_transactions_xlsx,
    parse_generic_transactions,
    parse_schwab_transactions_csv,
    parse_shear_group_activity,
)

APPLE_BOND = "037833DX5"
T_BILL = "912797SA6"


def _parse(parser, name, lines):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return parser(str(path), path.name)


def _trades(result):
    return [t for t in result["transactions"] if t["type"] in {"BUY", "SELL"}]


class CusipTest(unittest.TestCase):
    def test_check_digit(self):
        self.assertTrue(is_cusip(APPLE_BOND))
        self.assertTrue(is_cusip(T_BILL))
        self.assertTrue(is_cusip("38141GXZ2"))
        self.assertFalse(is_cusip("037833DX4"))  # wrong check digit
        self.assertFalse(is_cusip("SCHD"))
        self.assertFalse(is_cusip("--"))


class BondCusipImportTest(unittest.TestCase):
    def test_etrade_reads_cusip_column_when_symbol_is_blank(self):
        result = _parse(parse_etrade_transactions_xlsx, "etrade.csv", [
            "All Transactions Activity Types",
            "",
            "Account Activity for IRA -1234 from Current Year",
            "",
            "Activity/Trade Date,Transaction Date,Settlement Date,Activity Type,Description,Symbol,"
            "Cusip,Quantity #,Price $,Amount $,Commission,Category,Note",
            f"06/01/26,06/01/26,,Bought,APPLE INC 2.45% 08/04/26,--,{APPLE_BOND},10,99.5,-9951.00,1.00,--,--",
            f"06/15/26,06/15/26,,Interest,APPLE INC 2.45% 08/04/26,--,{APPLE_BOND},,,122.50,0.0,--,--",
            f"08/04/26,08/04/26,,Redemption,APPLE INC 2.45% 08/04/26 MATURED,--,{APPLE_BOND},-10,,10000.00,0.0,--,--",
            "06/03/26,06/03/26,,Bought,SCHWAB US DIVIDEND EQUITY ETF,SCHD,--,2,25.00,-50.00,0.0,--,--",
        ])
        trades = _trades(result)
        self.assertEqual(
            [(t["type"], t["ticker"], t["shares"], t["price_per_share"]) for t in trades],
            [("BUY", APPLE_BOND, 10, 995.0), ("SELL", APPLE_BOND, 10, 1000.0), ("BUY", "SCHD", 2, 25.0)],
        )
        self.assertEqual(result["summary"]["filtered"], 0)
        self.assertEqual(result["account_activity"][0]["ticker"], APPLE_BOND)

    def test_schwab_symbol_column_cusip_uses_cash_amount_for_price(self):
        result = _parse(parse_schwab_transactions_csv, "schwab.csv", [
            "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
            f"06/02/2026,Buy,{T_BILL},US TREASURY BILL 26U,10000,98.75,,-$9875.00",
            f"09/02/2026,Full Redemption,{T_BILL},US TREASURY BILL 26U,-10000,,,$10000.00",
            f"09/02/2026,Full Redemption Adj,{T_BILL},US TREASURY BILL 26U,10000,,,",
        ])
        trades = _trades(result)
        self.assertEqual(
            [(t["type"], t["ticker"], t["shares"], t["price_per_share"]) for t in trades],
            [("BUY", T_BILL, 10000, 0.9875), ("SELL", T_BILL, 10000, 1.0)],
        )

    def test_fidelity_bond_buy_and_redemption(self):
        result = _parse(parse_fidelity_transactions_xlsx, "History.csv", [
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($)",
            f"06/02/2026,Brokerage,YOU BOUGHT APPLE INC,{APPLE_BOND},APPLE INC 2.45%,Cash,5000,99.5,0,0,-4975.00",
            f"08/04/2026,Brokerage,REDEMPTION PAYOUT APPLE INC,{APPLE_BOND},APPLE INC 2.45%,Cash,-5000,,0,0,5000.00",
        ])
        trades = _trades(result)
        self.assertEqual(
            [(t["type"], t["ticker"], t["price_per_share"]) for t in trades],
            [("BUY", APPLE_BOND, 0.995), ("SELL", APPLE_BOND, 1.0)],
        )

    def test_shear_group_bond_buy(self):
        result = _parse(parse_shear_group_activity, "shear.csv", [
            "Date,Activity,Symbol,Description,Quantity,Unit Price,Value",
            f"06/02/2026,buy,{T_BILL},US TREASURY BILL,10000,98.75,-$9875",
        ])
        self.assertEqual(
            [(t["type"], t["ticker"], t["price_per_share"]) for t in _trades(result)],
            [("BUY", T_BILL, 0.9875)],
        )

    def test_generic_template_accepts_cusip_ticker(self):
        result = _parse(parse_generic_transactions, "generic.csv", [
            "Date,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes",
            f"2026-06-02,Buy,{APPLE_BOND},10,995,0,,Apple bond",
        ])
        self.assertEqual([t["ticker"] for t in _trades(result)], [APPLE_BOND])


class BondPositionsTest(unittest.TestCase):
    def test_fidelity_bond_position_uses_per_unit_value(self):
        from transaction_import import parse_fidelity_positions_xlsx
        result = _parse(parse_fidelity_positions_xlsx, "Portfolio_Positions.csv", [
            "Account Number,Account Name,Symbol,Description,Quantity,Last Price,Last Price Change,"
            "Current Value,Today's Gain/Loss Dollar,Today's Gain/Loss Percent,Total Gain/Loss Dollar,"
            "Total Gain/Loss Percent,Percent Of Account,Cost Basis Total,Average Cost Basis,Type",
            f"X1,Brokerage,{APPLE_BOND},APPLE INC 2.45%,5000,99.80,,$4990.00,,,$15.00,,,$4975.00,$99.50,Cash",
            "X1,Brokerage,SCHD,SCHWAB US DIVIDEND,10,$25.00,,$250.00,,,$10.00,,,$240.00,$24.00,Cash",
        ])
        by_ticker = {p["ticker"]: p for p in result["positions"]}
        bond = by_ticker[APPLE_BOND]
        self.assertAlmostEqual(bond["current_price"], 0.998)
        self.assertAlmostEqual(bond["cost_per_share"], 0.995)
        self.assertEqual(by_ticker["SCHD"]["current_price"], 25.0)


    def test_etrade_bond_position_from_cusip_column(self):
        from transaction_import import parse_etrade_csv
        result = _parse(parse_etrade_csv, "PortfolioDownload.csv", [
            "Symbol,Cusip,Last Price $,Qty #,Price Paid $,Total Gain $,Value $,Total Cost",
            f"--,{APPLE_BOND},99.80,10,99.50,3.00,9980.00,9950.00",
            "SCHD,--,25.00,10,24.00,10.00,250.00,240.00",
        ])
        by_ticker = {p["ticker"]: p for p in result["positions"]}
        self.assertAlmostEqual(by_ticker[APPLE_BOND]["current_price"], 998.0)
        self.assertAlmostEqual(by_ticker[APPLE_BOND]["cost_per_share"], 995.0)
        self.assertEqual(by_ticker["SCHD"]["current_price"], 25.0)


class BondPricingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as app_module
        cls.app = app_module

    def test_yahoo_is_never_asked_for_a_cusip(self):
        frame = self.app._chunked_yf_download([APPLE_BOND, T_BILL], period="5d")
        self.assertTrue(frame.empty)

    def test_a_mapped_cusip_is_asked_for_by_its_yahoo_symbol(self):
        """A fund the broker exports by CUSIP, once mapped, is priced like any holding."""
        from unittest.mock import patch

        class Asked(Exception):
            pass

        with patch.object(self.app, "_symbol_map_load", return_value={APPLE_BOND: "TESTFUND"}), \
                patch.object(self.app, "_yahoo_symbols_for", side_effect=Asked) as ask:
            self.assertFalse(self.app._is_unmapped_cusip(APPLE_BOND))
            self.assertTrue(self.app._is_unmapped_cusip(T_BILL))
            self.assertFalse(self.app._is_unmapped_cusip("SCHD"))
            with self.assertRaises(Asked):
                self.app._chunked_yf_download([APPLE_BOND, T_BILL], period="5d")
        self.assertEqual(ask.call_args[0][0], [APPLE_BOND])

    def test_latest_trade_price(self):
        rows = [
            {"transaction_type": "BUY", "price_per_share": 0.99},
            {"transaction_type": "DIVIDEND", "price_per_share": None},
            {"transaction_type": "BUY", "price_per_share": 0.995},
        ]
        self.assertEqual(self.app._latest_trade_price(rows), 0.995)

    def test_broker_price_series_steps_from_trades_to_saved_price(self):
        import pandas as pd
        index = pd.date_range("2026-06-01", "2026-06-05")
        series = self.app._bond_broker_price_series(
            APPLE_BOND,
            index,
            [{"ticker": APPLE_BOND, "transaction_type": "BUY",
              "transaction_date": "2026-06-02", "price_per_share": 0.99}],
            [{"ticker": APPLE_BOND, "current_price": 0.998}],
        )
        self.assertEqual(list(series.round(3)), [0.99, 0.99, 0.99, 0.99, 0.998])



class AccountingAliasTableTest(unittest.TestCase):
    """Every rename or CUSIP entry joins one lot and is priced as its target."""

    def test_aliases_point_at_their_target_and_cusips_are_real(self):
        import market_symbols as ms

        for alias, target in ms._ACCOUNTING_SYMBOL_ALIASES.items():
            self.assertEqual(ms.accounting_symbol_for_ticker(alias), target)
            self.assertIn(alias, ms.accounting_aliases_for_ticker(target))
            self.assertNotIn(target, ms._ACCOUNTING_SYMBOL_ALIASES, "aliases must point at a final symbol")
            if any(ch.isdigit() for ch in alias) and len(alias) == 9:
                self.assertTrue(is_cusip(alias), f"{alias} is not a valid CUSIP")
                self.assertEqual(ms.yahoo_symbol_for_ticker(alias), target)


if __name__ == "__main__":
    unittest.main()
