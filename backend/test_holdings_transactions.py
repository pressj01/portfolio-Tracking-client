import sqlite3
import sys
import tempfile
import unittest
import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module
from app import (
    _account_match_info,
    _apply_holding_display_quantities,
    _broker_import_target_error,
    _repair_drip_tracking_for_profiles,
    _refresh_drip_tracking_from_transactions,
    _refresh_transaction_realized_gains,
    _rollup_transactions,
    _validate_sell_quantity_available,
    _yahoo_symbol_for_ticker,
)


class PortfolioIrrMathTest(unittest.TestCase):
    def test_xirr_annualizes_irregular_cash_flows(self):
        result = app_module._xirr([
            ("2025-01-01", -1000),
            ("2025-07-02", 50),
            ("2026-01-01", 1050),
        ])

        self.assertIsNotNone(result)
        self.assertAlmostEqual(result, 0.1025, delta=0.001)

    def test_xirr_requires_both_investment_and_proceeds(self):
        self.assertIsNone(app_module._xirr([
            ("2025-01-01", -1000),
            ("2026-01-01", -100),
        ]))


class BrokerImportRoutingTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE profiles (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                broker_source TEXT,
                include_in_owner INTEGER DEFAULT 0
            );
            INSERT INTO profiles (id, name, broker_source, include_in_owner)
            VALUES
                (41, 'Trust', 'fidelity', 0),
                (42, 'Trading Account', 'etrade', 0),
                (43, 'Legacy Fidelity', '', 0);
            """
        )

    def tearDown(self):
        self.conn.close()

    def test_fidelity_source_authorizes_neutral_portfolio_name(self):
        for fmt in ("fidelity", "fidelity_transactions"):
            with self.subTest(fmt=fmt):
                with app_module.app.test_request_context("/api/import/transactions/preview"):
                    self.assertIsNone(
                        _broker_import_target_error(41, fmt, self.conn)
                    )

                match = _account_match_info(
                    "IRA",
                    "Trust",
                    fmt,
                    "fidelity",
                )
                self.assertTrue(match["matched"])
                self.assertEqual(match["reason"], "broker_source_match")

    def test_selected_broker_source_blocks_wrong_broker_import(self):
        with app_module.app.test_request_context("/api/import/transactions/preview"):
            error = _broker_import_target_error(41, "etrade", self.conn)

        self.assertIn("marked as Fidelity", error)
        self.assertIn("E*TRADE import", error)

    def test_unset_broker_source_keeps_legacy_name_fallback(self):
        match = _account_match_info(
            "IRA",
            "Legacy Fidelity",
            "fidelity",
            "",
        )
        self.assertTrue(match["matched"])
        self.assertEqual(match["reason"], "broker_profile_match")

    def test_snowball_layering_is_not_blocked_by_broker_source(self):
        with app_module.app.test_request_context("/api/import/transactions/preview"):
            self.assertIsNone(
                _broker_import_target_error(41, "snowball", self.conn)
            )

    def test_interactive_brokers_source_authorizes_ib_import(self):
        self.conn.execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner) VALUES (44, 'IBKR Test', 'interactive_brokers', 0)"
        )
        for fmt in ("interactive_brokers", "interactive_brokers_transactions"):
            with self.subTest(fmt=fmt):
                with app_module.app.test_request_context("/api/import/transactions/preview"):
                    self.assertIsNone(
                        _broker_import_target_error(44, fmt, self.conn)
                    )
                match = _account_match_info(
                    "U4921319",
                    "IBKR Test",
                    fmt,
                    "interactive_brokers",
                )
                self.assertTrue(match["matched"])
                self.assertEqual(match["reason"], "broker_source_match")


class HoldingsTransactionTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE all_account_info (
                ticker TEXT,
                profile_id INTEGER,
                quantity REAL,
                price_paid REAL,
                purchase_value REAL,
                original_price_paid REAL,
                original_purchase_value REAL,
                broker_price_paid REAL,
                broker_purchase_value REAL,
                purchase_date TEXT,
                base_quantity REAL,
                import_date TEXT,
                realized_gains REAL,
                current_price REAL,
                current_value REAL,
                gain_or_loss REAL,
                gain_or_loss_percentage REAL,
                percent_change REAL,
                div REAL,
                div_frequency TEXT,
                reinvest TEXT,
                ex_div_date TEXT,
                div_pay_date TEXT,
                estim_payment_per_year REAL,
                approx_monthly_income REAL,
                annual_yield_on_cost REAL,
                current_annual_yield REAL,
                current_month_income REAL,
                dividend_paid REAL,
                ytd_divs REAL,
                total_divs_received REAL,
                shares_bought_from_dividend REAL,
                total_cash_reinvested REAL
            );
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT,
                profile_id INTEGER,
                transaction_type TEXT,
                transaction_date TEXT,
                sort_order INTEGER,
                shares REAL,
                price_per_share REAL,
                fees REAL,
                notes TEXT,
                realized_gain REAL
            );
            CREATE TABLE transaction_lot_allocations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sell_txn_id INTEGER,
                buy_txn_id INTEGER,
                shares REAL
            );
            CREATE TABLE dividend_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT,
                profile_id INTEGER,
                payment_date TEXT,
                amount REAL,
                source TEXT,
                notes TEXT
            );
            """
        )
        self._orig_populate_holdings = app_module.populate_holdings
        self._orig_populate_dividends = app_module.populate_dividends
        app_module.populate_holdings = lambda profile_id: None
        app_module.populate_dividends = lambda profile_id: None

    def tearDown(self):
        app_module.populate_holdings = self._orig_populate_holdings
        app_module.populate_dividends = self._orig_populate_dividends
        self.conn.close()

    def _seed_holding(self, ticker, profile_id, quantity):
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, "
            "reinvest, shares_bought_from_dividend, total_cash_reinvested) VALUES (?, ?, ?, 'N', 0, 0)",
            (ticker, profile_id, quantity),
        )

    def test_drip_tracking_rebuilt_from_drip_buys(self):
        self._seed_holding("ABC", 1, 100)
        # A regular buy plus two reinvestment buys (tagged [DRIP] by the parsers).
        self.conn.executemany(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) VALUES (?,?,?,?,?,?,?,?)",
            [
                ("ABC", 1, "BUY", "2026-01-10", 90, 10, 0, ""),
                ("ABC", 1, "BUY", "2026-02-10", 6, 10, 0, "[DRIP] Reinvest Shares"),
                ("ABC", 1, "BUY", "2026-03-10", 4, 10, 0, "[DRIP] Reinvest Shares"),
            ],
        )
        _refresh_drip_tracking_from_transactions("ABC", 1, self.conn)
        row = self.conn.execute(
            "SELECT shares_bought_from_dividend, total_cash_reinvested FROM all_account_info WHERE ticker='ABC' AND profile_id=1"
        ).fetchone()
        self.assertAlmostEqual(row["shares_bought_from_dividend"], 10.0, places=6)
        self.assertAlmostEqual(row["total_cash_reinvested"], 100.0, places=2)

    def test_drip_tracking_noop_without_drip_buys(self):
        # Holding carries spreadsheet-sourced DRIP values and only plain buys —
        # the helper must leave the existing values untouched.
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, "
            "shares_bought_from_dividend, total_cash_reinvested) VALUES ('ABC', 1, 100, 3.5, 70)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-10', 100, 10, 0, '')"
        )
        _refresh_drip_tracking_from_transactions("ABC", 1, self.conn)
        row = self.conn.execute(
            "SELECT shares_bought_from_dividend, total_cash_reinvested FROM all_account_info WHERE ticker='ABC' AND profile_id=1"
        ).fetchone()
        self.assertAlmostEqual(row["shares_bought_from_dividend"], 3.5, places=6)
        self.assertAlmostEqual(row["total_cash_reinvested"], 70.0, places=2)

    def test_drip_tracking_accepts_reinvest_buy_notes_without_bracket_tag(self):
        self._seed_holding("ABC", 1, 100)
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 1, 'BUY', '2026-02-10', 2, 15, 0, 'Dividend Reinvestment')"
        )

        _refresh_drip_tracking_from_transactions("ABC", 1, self.conn)

        row = self.conn.execute(
            "SELECT shares_bought_from_dividend, total_cash_reinvested FROM all_account_info WHERE ticker='ABC' AND profile_id=1"
        ).fetchone()
        self.assertAlmostEqual(row["shares_bought_from_dividend"], 2.0, places=6)
        self.assertAlmostEqual(row["total_cash_reinvested"], 30.0, places=2)

    def test_drip_tracking_repair_backfills_existing_zero_holdings(self):
        self._seed_holding("ABC", 1, 100)
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 1, 'BUY', '2026-02-10', 2, 15, 0, 'Dividend Reinvestment')"
        )

        repaired = _repair_drip_tracking_for_profiles(self.conn, [1])

        row = self.conn.execute(
            "SELECT shares_bought_from_dividend, total_cash_reinvested FROM all_account_info WHERE ticker='ABC' AND profile_id=1"
        ).fetchone()
        self.assertEqual(repaired, 1)
        self.assertAlmostEqual(row["shares_bought_from_dividend"], 2.0, places=6)
        self.assertAlmostEqual(row["total_cash_reinvested"], 30.0, places=2)

    def test_drip_tracking_repair_estimates_from_dividends_when_broker_lacks_drip_buys(self):
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, current_price, reinvest, "
            "shares_bought_from_dividend, total_cash_reinvested) VALUES ('ABC', 1, 100, 20, 'Y', 0, 0)"
        )
        self.conn.execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('ABC', 1, '2026-05-15', 40, 'etrade', 'Dividend')"
        )

        repaired = _repair_drip_tracking_for_profiles(self.conn, [1])

        row = self.conn.execute(
            "SELECT shares_bought_from_dividend, total_cash_reinvested FROM all_account_info WHERE ticker='ABC' AND profile_id=1"
        ).fetchone()
        self.assertEqual(repaired, 1)
        self.assertAlmostEqual(row["shares_bought_from_dividend"], 2.0, places=6)
        self.assertAlmostEqual(row["total_cash_reinvested"], 40.0, places=2)

    def test_holding_display_quantities_include_base_shares(self):
        rows = [{"quantity": 21.88, "shares_bought_from_dividend": 0.9145}]

        _apply_holding_display_quantities(rows)

        self.assertAlmostEqual(rows[0]["base_quantity"], 20.9655, places=6)

    def test_drip_tracking_capped_at_current_quantity(self):
        # Position trimmed below the lifetime reinvested total → cap shares and
        # scale the cash figure proportionally.
        self._seed_holding("ABC", 1, 5)
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 1, 'BUY', '2026-02-10', 10, 10, 0, '[DRIP] Reinvest Shares')"
        )
        _refresh_drip_tracking_from_transactions("ABC", 1, self.conn)
        row = self.conn.execute(
            "SELECT shares_bought_from_dividend, total_cash_reinvested FROM all_account_info WHERE ticker='ABC' AND profile_id=1"
        ).fetchone()
        self.assertAlmostEqual(row["shares_bought_from_dividend"], 5.0, places=6)
        self.assertAlmostEqual(row["total_cash_reinvested"], 50.0, places=2)

    def test_sell_rejects_more_shares_than_available_on_sell_date(self):
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-10', 10, 20, 0)"
        )

        with self.assertRaisesRegex(ValueError, "only 0.000000 shares are available"):
            _validate_sell_quantity_available(
                self.conn,
                "ABC",
                1,
                1,
                transaction_date="2026-01-09",
            )

        with self.assertRaisesRegex(ValueError, "only 10.000000 shares are available"):
            _validate_sell_quantity_available(
                self.conn,
                "ABC",
                1,
                11,
                transaction_date="2026-01-11",
            )

    def test_sell_rejects_when_it_breaks_later_existing_sell(self):
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-10', 10, 20, 0)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'SELL', '2026-01-20', 5, 21, 0)"
        )

        with self.assertRaisesRegex(ValueError, "only 4.000000 shares are available"):
            _validate_sell_quantity_available(
                self.conn,
                "ABC",
                1,
                6,
                transaction_date="2026-01-15",
            )

    def test_rollup_recreates_missing_holding_when_open_shares_return(self):
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-10', 10, 20, 1)"
        )

        _rollup_transactions("ABC", 1, self.conn)

        row = self.conn.execute(
            "SELECT quantity, price_paid, purchase_value, purchase_date FROM all_account_info "
            "WHERE ticker = 'ABC' AND profile_id = 1"
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["quantity"], 10)
        self.assertEqual(row["price_paid"], 20.1)
        self.assertEqual(row["purchase_value"], 201)
        self.assertEqual(row["purchase_date"], "2026-01-10")

    def _seed_profiles_table(self, profile_id, positions_managed):
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS profiles (id INTEGER PRIMARY KEY, name TEXT, positions_managed INTEGER)"
        )
        self.conn.execute(
            "INSERT INTO profiles (id, name, positions_managed) VALUES (?, 'Test', ?)",
            (profile_id, 1 if positions_managed else 0),
        )

    def test_rollup_keeps_broker_basis_split_from_original(self):
        # Broker-managed profile: the position import owns broker_*, so a
        # rollup leaves it alone, while original_* follows what the open lots
        # cost.  The Original / Broker-adjusted toggle keeps two distinct values.
        self._seed_profiles_table(1, positions_managed=True)
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value) "
            "VALUES ('ABC', 1, 10, 20, 200, 20, 200, 15, 150)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-10', 10, 20, 0)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-02-10', 10, 30, 0)"
        )

        _rollup_transactions("ABC", 1, self.conn)

        row = self.conn.execute(
            "SELECT price_paid, original_price_paid, original_purchase_value, "
            "broker_price_paid, broker_purchase_value "
            "FROM all_account_info WHERE ticker = 'ABC' AND profile_id = 1"
        ).fetchone()
        self.assertEqual(row["price_paid"], 25)  # ledger average moves
        self.assertEqual(row["original_price_paid"], 25)  # and so does what was paid
        self.assertEqual(row["original_purchase_value"], 500)
        self.assertEqual(row["broker_price_paid"], 15)  # broker feed still owns this
        self.assertEqual(row["broker_purchase_value"], 150)

    def test_rollup_added_buy_moves_original_basis_with_the_position(self):
        # The reported case: a hand-entered SLV holding, then one more buy
        # through the Transactions dialog.  The ledger read 599.78 shares at
        # $74.04 / $44,406.91 while the holdings table kept $75.34 / $42,324.51.
        self._seed_profiles_table(1, positions_managed=False)
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value, "
            "purchase_date) "
            "VALUES ('SLV', 1, 561.78, 75.34, 42324.51, 75.34, 42324.51, 75.34, 42324.51, '2026-01-05')"
        )
        app_module._seed_transaction_if_needed("SLV", 1, self.conn)
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('SLV', 1, 'BUY', '2026-10-01', 38, 54.80, 0)"
        )

        _rollup_transactions("SLV", 1, self.conn)

        row = self.conn.execute(
            "SELECT quantity, original_price_paid, original_purchase_value "
            "FROM all_account_info WHERE ticker = 'SLV' AND profile_id = 1"
        ).fetchone()
        self.assertAlmostEqual(row["quantity"], 599.78, places=6)
        self.assertAlmostEqual(row["original_purchase_value"], 44406.91, places=2)
        self.assertAlmostEqual(row["original_price_paid"], 74.0387, places=4)

    def test_rollup_carries_seed_lot_premium_on_broker_fed_profile(self):
        # Paid $20, broker-adjusted to $15, and the seed lot is priced off the
        # broker's figure.  That $5 a share is the one part of the split the
        # ledger cannot reproduce, so it rides along with the seeded shares.
        self._seed_profiles_table(1, positions_managed=True)
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value, "
            "purchase_date) "
            "VALUES ('ABC', 1, 10, 15, 150, 20, 200, 15, 150, '2026-01-10')"
        )
        app_module._seed_transaction_if_needed("ABC", 1, self.conn)
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-02-10', 10, 30, 0)"
        )

        _rollup_transactions("ABC", 1, self.conn)

        def basis():
            return self.conn.execute(
                "SELECT price_paid, original_price_paid, original_purchase_value, "
                "broker_price_paid, broker_purchase_value "
                "FROM all_account_info WHERE ticker = 'ABC' AND profile_id = 1"
            ).fetchone()

        row = basis()
        self.assertEqual(row["price_paid"], 22.5)  # 10 @ 15 + 10 @ 30
        self.assertEqual(row["original_purchase_value"], 500)  # 10 @ 20 + 10 @ 30
        self.assertEqual(row["original_price_paid"], 25)
        self.assertEqual(row["broker_price_paid"], 15)
        self.assertEqual(row["broker_purchase_value"], 150)

        # Selling half the seeded shares takes half the premium with it, and a
        # second rollup must reuse the stored premium rather than re-measure it
        # against an original that has already moved.
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'SELL', '2026-03-10', 5, 40, 0)"
        )
        _rollup_transactions("ABC", 1, self.conn)

        row = basis()
        self.assertEqual(row["original_purchase_value"], 400)  # 5 @ 20 + 10 @ 30
        self.assertEqual(row["broker_price_paid"], 15)

    def test_rollup_drops_seed_lot_premium_when_the_seed_is_repriced(self):
        self._seed_profiles_table(1, positions_managed=True)
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value, "
            "purchase_date) "
            "VALUES ('ABC', 1, 10, 15, 150, 20, 200, 15, 150, '2026-01-10')"
        )
        app_module._seed_transaction_if_needed("ABC", 1, self.conn)
        _rollup_transactions("ABC", 1, self.conn)
        self.conn.execute("UPDATE transactions SET price_per_share = 18 WHERE ticker = 'ABC'")

        _rollup_transactions("ABC", 1, self.conn, reset_seed_premium=True)

        row = self.conn.execute(
            "SELECT original_price_paid, original_purchase_value FROM all_account_info "
            "WHERE ticker = 'ABC' AND profile_id = 1"
        ).fetchone()
        self.assertEqual(row["original_price_paid"], 18)
        self.assertEqual(row["original_purchase_value"], 180)

    def test_stale_basis_repair_rebuilds_totals_each_writer_froze(self):
        self._seed_profiles_table(1, positions_managed=False)
        self._seed_profiles_table(2, positions_managed=True)
        self.conn.executemany(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, base_quantity, price_paid, "
            "purchase_value, original_price_paid, original_purchase_value, broker_price_paid, "
            "broker_purchase_value) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                # Frozen by the rollup: 38 shares bought since, total never moved.
                ("SLV", 1, 599.78, 599.78, 74.0387, 44406.91, 75.34, 42324.51, 74.0387, 44406.91),
                # Spreadsheet re-imported at 30 shares; both bases still say 10.
                ("SHEET", 1, 30, 30, 25, 750, 20, 200, 20, 200),
                # DRIP simulation: one reinvested share on top of a cost that
                # still, deliberately, covers the ten that were bought.
                ("DRIP", 1, 11, 10, 20, 220, 20, 200, 20, 200),
                ("OK", 1, 10, 10, 20, 200, 20, 200, 20, 200),
                # Broker-fed, 20 shares when recorded and 15 now.
                ("SOLD", 2, 15, 15, 21, 315, 20, 400, 21, 315),
                # Broker-fed and grown; the ledger knows only 10 of the 30.
                ("GREW", 2, 30, 30, 22, 660, 20, 200, 22, 660),
                # The broker's own total carries commissions its price does
                # not. Never frozen, so there is nothing to repair.
                ("FEES", 2, 140, 140, 10.1, 1441.6, 10.1, 1441.6, 10.1, 1441.6),
            ],
        )
        self.conn.executemany(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES (?, ?, 'BUY', ?, ?, ?, 0, ?)",
            [
                ("SLV", 1, "2026-01-05", 561.78, 75.34, "Initial seed from existing holding"),
                ("SLV", 1, "2026-10-01", 38, 54.80, None),
                ("GREW", 2, "2026-01-05", 10, 20, None),
            ],
        )

        def basis():
            return {
                r["ticker"]: (
                    r["original_price_paid"], r["original_purchase_value"],
                    r["broker_price_paid"], r["broker_purchase_value"],
                )
                for r in self.conn.execute("SELECT * FROM all_account_info")
            }

        with patch.object(app_module, "_auto_reconcile_owner") as reconcile_owner:
            self.assertEqual(app_module._repair_stale_basis_totals(self.conn), 4)
            reconcile_owner.assert_called_once()

        rows = basis()
        self.assertAlmostEqual(rows["SLV"][0], 74.0387, places=4)
        self.assertAlmostEqual(rows["SLV"][1], 44406.91, places=2)
        self.assertEqual(rows["SHEET"], (25, 750, 25, 750))
        self.assertEqual(rows["DRIP"], (20, 200, 20, 200))
        self.assertEqual(rows["OK"], (20, 200, 20, 200))
        self.assertEqual(rows["SOLD"], (20, 300, 21, 315))
        self.assertEqual(rows["GREW"], (22, 660, 22, 660))
        self.assertEqual(rows["FEES"], (10.1, 1441.6, 10.1, 1441.6))

        # One-time: a row that goes stale afterwards is its writer's to fix.
        self.conn.execute(
            "UPDATE all_account_info SET original_purchase_value = 1 WHERE ticker = 'SLV'"
        )
        with patch.object(app_module, "_auto_reconcile_owner"):
            self.assertEqual(app_module._repair_stale_basis_totals(self.conn), 0)
        self.assertEqual(basis()["SLV"][1], 1)

    def test_specific_lot_repair_replaces_self_consistent_fifo_basis(self):
        # This is the NVDA failure in miniature. FIFO leaves the expensive lot
        # open ($500), so the bad total still equals quantity x average price
        # and the older stale-total repair cannot detect it. The saved lot
        # allocation says the expensive lot was sold, leaving $50 instead.
        self._seed_profiles_table(1, positions_managed=True)
        self.conn.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value) "
            "VALUES ('NVDA', 1, 5, 10, 50, 100, 500, 10, 50)"
        )
        self.conn.executemany(
            "INSERT INTO transactions "
            "(id, ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES (?, 'NVDA', 1, ?, ?, 5, ?, 0)",
            [
                (1, "BUY", "2024-01-01", 10),
                (2, "BUY", "2024-02-01", 100),
                (3, "SELL", "2024-03-01", 120),
            ],
        )
        self.conn.execute(
            "INSERT INTO transaction_lot_allocations (sell_txn_id, buy_txn_id, shares) "
            "VALUES (3, 2, 5)"
        )

        with patch.object(app_module, "_auto_reconcile_owner"):
            repaired = app_module._repair_specific_lot_basis(self.conn)

        self.assertEqual(repaired, 1)
        row = self.conn.execute(
            "SELECT quantity, price_paid, purchase_value, original_price_paid, "
            "original_purchase_value, broker_price_paid, broker_purchase_value, realized_gains "
            "FROM all_account_info WHERE ticker = 'NVDA'"
        ).fetchone()
        self.assertEqual(row["quantity"], 5)
        self.assertEqual(row["price_paid"], 10)
        self.assertEqual(row["purchase_value"], 50)
        self.assertEqual(row["broker_price_paid"], 10)
        self.assertEqual(row["broker_purchase_value"], 50)
        self.assertEqual(row["original_price_paid"], 10)
        self.assertEqual(row["original_purchase_value"], 50)
        self.assertEqual(row["realized_gains"], 100)

        # The migration is deliberately idempotent.
        with patch.object(app_module, "_auto_reconcile_owner"):
            self.assertEqual(app_module._repair_specific_lot_basis(self.conn), 0)

    def test_generic_positions_use_the_shared_snapshot_finalizer(self):
        self._seed_profiles_table(1, positions_managed=False)
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value) "
            "VALUES ('NVDA', 1, 5, 10, 50)"
        )

        result = app_module._finalize_positions_snapshot(1, self.conn, {"NVDA"})

        managed = self.conn.execute(
            "SELECT positions_managed FROM profiles WHERE id = 1"
        ).fetchone()[0]
        row = self.conn.execute(
            "SELECT original_price_paid, original_purchase_value, "
            "broker_price_paid, broker_purchase_value FROM all_account_info WHERE ticker = 'NVDA'"
        ).fetchone()
        self.assertEqual(managed, 1)
        self.assertEqual(tuple(row), (10, 50, 10, 50))
        self.assertEqual(result["no_transactions"], 1)

    def test_carried_original_basis_follows_the_share_count(self):
        carried = app_module._carried_original_basis
        # First sight, or a position reopened from nothing: take the feed's.
        self.assertEqual(carried(None, None, 10, 150, 10, 15, 150), (15, 150))
        self.assertEqual(carried(20, 200, 0, 0, 10, 15, 150), (15, 150))
        # Same shares, broker adjusted its own basis: the split is preserved.
        self.assertEqual(carried(20, 200, 10, 200, 10, 15, 150), (20, 200))
        # Half sold: half the original cost leaves with them.
        self.assertEqual(carried(20, 200, 10, 150, 5, 15, 75), (20, 100))
        # Ten more bought for $300: the original grows by what the feed's did.
        self.assertEqual(carried(20, 200, 10, 150, 20, 22.5, 450), (25, 500))
        # No prior feed total to difference against: price the new shares.
        self.assertEqual(carried(20, 200, 10, None, 20, 30, 600), (25, 500))

    def test_rollup_tracks_broker_basis_when_profile_has_no_broker_feed(self):
        # No position feed: the ledger is the only authority, so both the
        # original and the broker basis follow it.
        self._seed_profiles_table(1, positions_managed=False)
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value) "
            "VALUES ('ABC', 1, 10, 20, 200, 20, 200, 20, 200)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-10', 10, 20, 0)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-02-10', 10, 30, 0)"
        )

        _rollup_transactions("ABC", 1, self.conn)

        row = self.conn.execute(
            "SELECT original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value "
            "FROM all_account_info WHERE ticker = 'ABC' AND profile_id = 1"
        ).fetchone()
        self.assertEqual(row["original_price_paid"], 25)
        self.assertEqual(row["original_purchase_value"], 500)
        self.assertEqual(row["broker_price_paid"], 25)
        self.assertEqual(row["broker_purchase_value"], 500)

    def test_rollup_still_seeds_original_basis_when_absent(self):
        # A brand-new holding has no original basis yet; the rollup must fill it.
        self._seed_profiles_table(1, positions_managed=True)
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-10', 10, 20, 0)"
        )

        _rollup_transactions("ABC", 1, self.conn)

        row = self.conn.execute(
            "SELECT original_price_paid, original_purchase_value FROM all_account_info "
            "WHERE ticker = 'ABC' AND profile_id = 1"
        ).fetchone()
        self.assertEqual(row["original_price_paid"], 20)
        self.assertEqual(row["original_purchase_value"], 200)

    def test_preserved_position_realized_gain_refresh_does_not_change_holding(self):
        self.conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, current_value, gain_or_loss) "
            "VALUES ('ABC', 1, 8, 10, 80, 96, 16)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-01', 10, 10, 0)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'SELL', '2026-01-10', 2, 15, 1)"
        )

        _refresh_transaction_realized_gains("ABC", 1, self.conn)

        sell_gain = self.conn.execute(
            "SELECT realized_gain FROM transactions WHERE ticker = 'ABC' AND transaction_type = 'SELL'"
        ).fetchone()["realized_gain"]
        holding = self.conn.execute(
            "SELECT quantity, purchase_value, current_value, gain_or_loss FROM all_account_info WHERE ticker = 'ABC'"
        ).fetchone()
        self.assertEqual(sell_gain, 9)
        self.assertEqual(holding["quantity"], 8)
        self.assertEqual(holding["purchase_value"], 80)
        self.assertEqual(holding["current_value"], 96)
        self.assertEqual(holding["gain_or_loss"], 16)

    def test_original_basis_refresh_updates_only_when_transaction_shares_match(self):
        app_module._ensure_basis_columns(self.conn)
        self.conn.execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, original_price_paid, "
            "original_purchase_value, broker_price_paid, broker_purchase_value, current_value) "
            "VALUES ('ABC', 1, 8, 20, 160, 20, 160, 20, 160, 200)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-01', 10, 10, 0)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'SELL', '2026-01-10', 2, 15, 0)"
        )

        result = app_module._refresh_original_basis_from_transactions("ABC", 1, self.conn)

        self.assertEqual(result["status"], "updated")
        row = self.conn.execute(
            "SELECT quantity, price_paid, purchase_value, original_price_paid, "
            "original_purchase_value, broker_price_paid, broker_purchase_value, realized_gains "
            "FROM all_account_info WHERE ticker = 'ABC'"
        ).fetchone()
        self.assertEqual(row["quantity"], 8)
        self.assertEqual(row["price_paid"], 20)
        self.assertEqual(row["purchase_value"], 160)
        self.assertEqual(row["broker_price_paid"], 20)
        self.assertEqual(row["broker_purchase_value"], 160)
        self.assertEqual(row["original_price_paid"], 10)
        self.assertEqual(row["original_purchase_value"], 80)
        self.assertEqual(row["realized_gains"], 10)

    def test_original_basis_refresh_infers_small_reinvested_share_gap(self):
        app_module._ensure_basis_columns(self.conn)
        self.conn.execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, original_price_paid, "
            "original_purchase_value, broker_price_paid, broker_purchase_value, current_price, "
            "reinvest, total_divs_received) "
            "VALUES ('TDAX', 1, 88.3206, 25.21, 2226.56, 25.3159, "
            "1721.48, 25.21, 2226.56, 25, 'Y', 7.91)"
        )
        self.conn.executemany(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('TDAX', 1, 'BUY', ?, ?, ?, 0, '')",
            [
                ("2026-06-22", 30, 25.83),
                ("2026-06-23", 38, 24.91),
                ("2026-06-29", 20, 24.862),
            ],
        )
        self.conn.execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) "
            "VALUES ('TDAX', 1, '2026-06-25', 7.91, 'schwab_transactions')"
        )

        result = app_module._refresh_original_basis_from_transactions("TDAX", 1, self.conn)

        expected_cost = (30 * 25.83) + (38 * 24.91) + (20 * 24.862) + (0.3206 * 25)
        self.assertEqual(result["status"], "updated")
        self.assertAlmostEqual(result["inferred_reinvestment_shares"], 0.3206, places=6)
        row = self.conn.execute(
            "SELECT quantity, original_price_paid, original_purchase_value, "
            "broker_price_paid, broker_purchase_value "
            "FROM all_account_info WHERE ticker = 'TDAX'"
        ).fetchone()
        self.assertAlmostEqual(row["quantity"], 88.3206, places=6)
        self.assertAlmostEqual(row["original_purchase_value"], expected_cost, places=2)
        self.assertAlmostEqual(row["original_price_paid"], expected_cost / 88.3206, places=4)
        self.assertEqual(row["broker_price_paid"], 25.21)
        self.assertEqual(row["broker_purchase_value"], 2226.56)

    def test_original_basis_refresh_skips_when_transaction_shares_do_not_match(self):
        app_module._ensure_basis_columns(self.conn)
        self.conn.execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, original_price_paid, "
            "original_purchase_value, broker_price_paid, broker_purchase_value) "
            "VALUES ('ABC', 1, 8, 20, 160, 20, 160, 20, 160)"
        )
        self.conn.execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-01', 10, 10, 0)"
        )

        result = app_module._refresh_original_basis_from_transactions("ABC", 1, self.conn)

        self.assertEqual(result["status"], "share_mismatch")
        row = self.conn.execute(
            "SELECT original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value "
            "FROM all_account_info WHERE ticker = 'ABC'"
        ).fetchone()
        self.assertEqual(row["original_price_paid"], 20)
        self.assertEqual(row["original_purchase_value"], 160)
        self.assertEqual(row["broker_price_paid"], 20)
        self.assertEqual(row["broker_purchase_value"], 160)

    def test_positions_import_guard_preserves_unexplained_large_quantity_drop(self):
        app_module._ensure_basis_columns(self.conn)
        self.conn.execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, current_price, current_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value, import_date) "
            "VALUES ('TDAQ', 1, 157.7269, 25.3, 3990.49, 27.52, 4340.64, "
            "25.9034, 4085.67, 25.3, 3990.49, '2026-06-25')"
        )
        self.conn.execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('TDAQ', 1, 'BUY', '2025-09-04', 40, 24.96, 0, '')"
        )
        existing = self.conn.execute(
            "SELECT quantity, price_paid, purchase_value, current_value, import_date, "
            "broker_price_paid, broker_purchase_value FROM all_account_info WHERE ticker = 'TDAQ'"
        ).fetchone()

        corrected = app_module._large_unsold_position_drop_guard(
            self.conn,
            1,
            "TDAQ",
            {
                "ticker": "TDAQ",
                "quantity": 10.2801,
                "cost_per_share": 25.3,
                "purchase_value": 260.09,
                "current_price": 27.81,
                "current_value": 285.89,
                "gain_or_loss": 25.8,
            },
            existing,
        )

        self.assertIsNotNone(corrected)
        self.assertAlmostEqual(corrected["quantity"], 157.7269, places=6)
        self.assertAlmostEqual(corrected["purchase_value"], 3990.49, places=2)
        self.assertAlmostEqual(corrected["current_value"], round(157.7269 * 27.81, 2), places=2)
        self.assertEqual(corrected["_quantity_preserved"]["imported_quantity"], 10.2801)

    def test_positions_import_guard_allows_drop_with_matching_sell(self):
        app_module._ensure_basis_columns(self.conn)
        self.conn.execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, current_value, "
            "broker_price_paid, broker_purchase_value, import_date) "
            "VALUES ('DIVO', 1, 61.6212, 40.5, 2495.66, 2809.00, 40.5, 2495.66, '2026-06-25')"
        )
        self.conn.execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('DIVO', 1, 'SELL', '2026-06-29', 20, 45.5712, 0, '')"
        )
        existing = self.conn.execute(
            "SELECT quantity, price_paid, purchase_value, current_value, import_date, "
            "broker_price_paid, broker_purchase_value FROM all_account_info WHERE ticker = 'DIVO'"
        ).fetchone()

        corrected = app_module._large_unsold_position_drop_guard(
            self.conn,
            1,
            "DIVO",
            {"ticker": "DIVO", "quantity": 41.6212, "current_price": 45.57},
            existing,
        )

        self.assertIsNone(corrected)

    def test_positions_import_guard_takes_broker_count_for_money_market_fund(self):
        app_module._ensure_basis_columns(self.conn)
        self.conn.execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, current_value, "
            "broker_price_paid, broker_purchase_value, import_date) "
            "VALUES ('FZDXX', 1, 118182.13, 1, 118182.13, 118182.13, 1, 118182.13, '2026-10-01')"
        )
        # Sweep buys only: the redemptions that spent the cash are not SELL rows.
        self.conn.execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('FZDXX', 1, 'BUY', '2026-09-10', 1450, 1.0, 0, '')"
        )
        existing = self.conn.execute(
            "SELECT quantity, price_paid, purchase_value, current_value, import_date, "
            "broker_price_paid, broker_purchase_value FROM all_account_info WHERE ticker = 'FZDXX'"
        ).fetchone()

        corrected = app_module._large_unsold_position_drop_guard(
            self.conn,
            1,
            "FZDXX",
            {
                "ticker": "FZDXX",
                "description": "Fidelity Hereford Street Trust",
                "quantity": 49270.93,
                "current_price": 0.0,
                "current_value": 49270.93,
            },
            existing,
        )

        self.assertIsNone(corrected)

    def test_yahoo_symbol_normalizes_common_broker_spellings(self):
        self.assertEqual(_yahoo_symbol_for_ticker("BRKB"), "BRK-B")
        self.assertEqual(_yahoo_symbol_for_ticker("CODIPRB"), "CODI-PB")
        self.assertEqual(_yahoo_symbol_for_ticker("CODI-PRB"), "CODI-PB")
        self.assertEqual(_yahoo_symbol_for_ticker("CODI-PB"), "CODI-PB")
        self.assertEqual(_yahoo_symbol_for_ticker("CODIPRD"), "CODI-PD")
        self.assertEqual(_yahoo_symbol_for_ticker("MSFT"), "MSFT")


class HoldingsTransactionApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.executescript(
            """
            CREATE TABLE all_account_info (
                ticker TEXT,
                profile_id INTEGER,
                description TEXT,
                quantity REAL,
                price_paid REAL,
                purchase_value REAL,
                original_price_paid REAL,
                original_purchase_value REAL,
                broker_price_paid REAL,
                broker_purchase_value REAL,
                purchase_date TEXT,
                base_quantity REAL,
                import_date TEXT,
                realized_gains REAL,
                current_price REAL,
                current_value REAL,
                gain_or_loss REAL,
                gain_or_loss_percentage REAL,
                percent_change REAL,
                div REAL,
                div_frequency TEXT,
                ex_div_date TEXT,
                div_pay_date TEXT,
                estim_payment_per_year REAL,
                approx_monthly_income REAL,
                annual_yield_on_cost REAL,
                current_annual_yield REAL,
                current_month_income REAL,
                dividend_paid REAL,
                total_divs_received REAL,
                ytd_divs REAL,
                paid_for_itself REAL,
                dividend_actuals_source TEXT,
                classification_type TEXT,
                reinvest TEXT,
                shares_bought_from_dividend REAL,
                total_cash_reinvested REAL
            );
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT,
                profile_id INTEGER,
                transaction_type TEXT,
                transaction_date TEXT,
                sort_order INTEGER,
                shares REAL,
                price_per_share REAL,
                fees REAL,
                notes TEXT,
                realized_gain REAL,
                created_at TEXT
            );
            CREATE TABLE transaction_lot_allocations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sell_txn_id INTEGER,
                buy_txn_id INTEGER,
                shares REAL
            );
            CREATE TABLE dividend_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT,
                profile_id INTEGER,
                payment_date TEXT,
                ex_date TEXT,
                amount REAL,
                source TEXT,
                notes TEXT,
                coverage_start_date TEXT,
                coverage_end_date TEXT,
                created_at TEXT,
                UNIQUE (ticker, profile_id, payment_date)
            );
            CREATE TABLE profiles (
                id INTEGER PRIMARY KEY,
                name TEXT,
                broker_source TEXT,
                include_in_owner INTEGER DEFAULT 0,
                positions_managed INTEGER DEFAULT 0
            );
            CREATE TABLE aggregates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL
            );
            CREATE TABLE aggregate_config (
                aggregate_id INTEGER NOT NULL,
                member_profile_id INTEGER NOT NULL,
                UNIQUE (aggregate_id, member_profile_id)
            );
            CREATE TABLE categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                target_pct REAL,
                profile_id INTEGER,
                sort_order INTEGER
            );
            CREATE TABLE ticker_categories (
                ticker TEXT,
                category_id INTEGER,
                subcategory_id INTEGER,
                profile_id INTEGER
            );
            CREATE TABLE subcategories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER,
                name TEXT,
                target_pct REAL,
                profile_id INTEGER,
                sort_order INTEGER
            );
            CREATE TABLE dividends (
                ticker TEXT,
                profile_id INTEGER,
                total_divs_received REAL
            );
            CREATE TABLE watchlist_sold (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT,
                buy_price REAL,
                sell_price REAL,
                shares_sold REAL,
                sell_date TEXT,
                divs_received REAL,
                notes TEXT
            );
            CREATE TABLE settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE monthly_payouts (
                profile_id INTEGER,
                year INTEGER,
                month INTEGER,
                amount REAL
            );
            """
        )
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_populate_holdings = app_module.populate_holdings
        self._orig_populate_dividends = app_module.populate_dividends
        self._orig_db_initialized = getattr(app_module.app, "_db_initialized", False)
        app_module.get_connection = self._get_connection
        app_module.populate_holdings = lambda profile_id: None
        app_module.populate_dividends = lambda profile_id: None
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        app_module.get_connection = self._orig_get_connection
        app_module.populate_holdings = self._orig_populate_holdings
        app_module.populate_dividends = self._orig_populate_dividends
        app_module.app._db_initialized = self._orig_db_initialized
        Path(self.db_path).unlink(missing_ok=True)

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _execute(self, sql, params=()):
        conn = self._get_connection()
        try:
            conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    def _scalar(self, sql, params=()):
        conn = self._get_connection()
        try:
            row = conn.execute(sql, params).fetchone()
            return row[0] if row else None
        finally:
            conn.close()

    def _rows(self, sql, params=()):
        conn = self._get_connection()
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def test_income_summary_lifetime_includes_dividends_from_closed_positions(self):
        today = datetime.date.today()
        # Jan 1 of this year: still year-to-date on every day of the year.
        # Jan 15 was in the future on Jan 1-14, when the route rightly
        # left it out of YTD.
        current_year_date = today.replace(month=1, day=1).isoformat()
        prior_year_date = today.replace(year=today.year - 1, month=12, day=15).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (28, 'Interactive Brokers', 0)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, quantity, total_divs_received, ytd_divs)
               VALUES ('OPEN', 28, 10, 100, 90)"""
        )
        conn = self._get_connection()
        try:
            conn.executemany(
                """INSERT INTO dividend_payments
                   (ticker, profile_id, payment_date, amount, source)
                   VALUES (?, 28, ?, ?, 'interactive_brokers')""",
                [
                    ("OPEN", prior_year_date, 10),
                    ("OPEN", current_year_date, 80),
                    ("CLOSED", current_year_date, 20),
                    ("ESTIMATE", current_year_date, 999),
                ],
            )
            conn.execute(
                "UPDATE dividend_payments SET source = 'refresh_estimate' "
                "WHERE ticker = 'ESTIMATE' AND profile_id = 28"
            )
            conn.commit()
        finally:
            conn.close()

        res = self.client.get("/api/income-summary?profile_id=28")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["ytd_income"], 100.0)
        # OPEN keeps its longer snapshot history ($100), while the closed
        # position contributes its ledger-only $20.
        self.assertEqual(data["lifetime_income"], 120.0)

    def test_dividend_analysis_ytd_matches_dashboard_cash(self):
        today = datetime.date.today()
        # Jan 1 of this year: still year-to-date on every day of the year.
        # Jan 15 was in the future on Jan 1-14, when the route rightly
        # left it out of YTD.
        current_year_date = today.replace(month=1, day=1).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 0)"
        )
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (7, 'Pressj05', 1)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, description, quantity, purchase_value,
                current_value, ytd_divs, total_divs_received)
               VALUES ('OPEN', 1, 'Open fund', 10, 1000, 1200, 1, 1)"""
        )
        conn = self._get_connection()
        try:
            conn.executemany(
                """INSERT INTO dividend_payments
                   (ticker, profile_id, payment_date, amount, source)
                   VALUES (?, 7, ?, ?, 'schwab')""",
                [
                    ("OPEN", current_year_date, 80),
                    ("CLOSED", current_year_date, 20),
                    ("ESTIMATE", current_year_date, 999),
                ],
            )
            conn.execute(
                "UPDATE dividend_payments SET source = 'refresh_estimate' "
                "WHERE ticker = 'ESTIMATE' AND profile_id = 7"
            )
            conn.execute(
                """CREATE TABLE monthly_payout_tickers (
                       ticker TEXT,
                       profile_id INTEGER,
                       pay_month INTEGER
                   )"""
            )
            conn.commit()
        finally:
            conn.close()

        income = self.client.get("/api/income-summary?profile_id=1").get_json()
        with patch.object(app_module, "_chunked_yf_download", return_value=type("Raw", (), {"empty": True})()), \
             patch("dividend_safety.get_dividend_safety_for_holdings", return_value={}):
            analysis = self.client.get("/api/dividend-analysis/data?profile_id=1")

        self.assertEqual(analysis.status_code, 200, analysis.get_data(as_text=True)[:500])
        payload = analysis.get_json()
        self.assertEqual(income["ytd_income"], 100.0)
        self.assertEqual(payload["totals"]["ytd_divs"], income["ytd_income"])
        self.assertEqual(payload["totals"]["total_divs_received"], income["lifetime_income"])
        open_row = next(row for row in payload["rows"] if row["ticker"] == "OPEN")
        self.assertEqual(open_row["ytd_divs"], 80.0)

    def _seed_missing_opening_lot(self):
        conn = self._get_connection()
        try:
            conn.executemany(
                "INSERT INTO profiles (id, name, include_in_owner, positions_managed) "
                "VALUES (?, ?, ?, ?)",
                [(1, "Owner", 0, 0), (7, "Pressj05", 1, 1)],
            )
            # Owner carries the visible rollup row; the actual position and
            # transaction ledger belong to Pressj05.
            conn.executemany(
                """INSERT INTO all_account_info
                   (ticker, profile_id, quantity, price_paid, purchase_value,
                    purchase_date, current_price, current_value, reinvest,
                    shares_bought_from_dividend, total_cash_reinvested)
                   VALUES ('JNJ', ?, 10, 100, 1000, '2026-01-02', 120, 1200,
                           'N', 0, 0)""",
                [(1,), (7,)],
            )
            conn.execute(
                """INSERT INTO transactions
                   (ticker, profile_id, transaction_type, transaction_date,
                    shares, price_per_share, fees, notes)
                   VALUES ('JNJ', 7, 'BUY', '2026-01-05', 1, 110, 0, '')"""
            )
            conn.commit()
        finally:
            conn.close()

    def test_owner_previews_source_account_opening_lot_but_cannot_write_it(self):
        self._seed_missing_opening_lot()
        with patch.object(app_module, "_close_on_or_before", return_value=100):
            preview = self.client.get(
                "/api/holdings/JNJ/opening-lot?profile_id=1"
            )

        self.assertEqual(preview.status_code, 200, preview.get_data(as_text=True))
        payload = preview.get_json()
        self.assertTrue(payload["needed"])
        self.assertEqual(payload["profile_id"], 7)
        self.assertEqual(payload["account"], "Pressj05")
        self.assertFalse(payload["editable_here"])
        self.assertTrue(payload["requires_account_selection"])
        self.assertIn("must be in the Pressj05 account", payload["repair_message"])

        rejected = self.client.post(
            "/api/holdings/JNJ/opening-lot?profile_id=1"
        )
        self.assertEqual(rejected.status_code, 409)
        self.assertIn("must be in the Pressj05 account", rejected.get_json()["error"])
        self.assertEqual(
            self._scalar("SELECT COUNT(*) FROM transactions WHERE profile_id = 7"),
            1,
        )

    def test_selected_source_account_can_record_opening_lot(self):
        self._seed_missing_opening_lot()
        with patch.object(app_module, "_close_on_or_before", return_value=100):
            response = self.client.post(
                "/api/holdings/JNJ/opening-lot?profile_id=7"
            )

        self.assertEqual(response.status_code, 201, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertEqual(payload["profile_id"], 7)
        self.assertEqual(payload["account"], "Pressj05")
        self.assertTrue(payload["editable_here"])
        self.assertFalse(payload["requires_account_selection"])
        self.assertAlmostEqual(payload["shares"], 9.0, places=6)
        self.assertAlmostEqual(payload["holding_before"]["average_cost"], 100.0)
        self.assertAlmostEqual(payload["holding_after"]["average_cost"], 101.0)
        self.assertAlmostEqual(payload["holding_before"]["quantity"], 10.0)
        self.assertAlmostEqual(payload["holding_after"]["quantity"], 10.0)
        self.assertEqual(
            self._scalar("SELECT COUNT(*) FROM transactions WHERE profile_id = 7"),
            2,
        )
        self.assertAlmostEqual(
            self._scalar(
                "SELECT quantity FROM all_account_info "
                "WHERE ticker = 'JNJ' AND profile_id = 7"
            ),
            10.0,
            places=6,
        )

    def test_portfolio_value_includes_transaction_based_irr(self):
        today = datetime.date.today()
        purchase_date = (today - datetime.timedelta(days=365)).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 0)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, quantity, purchase_value, current_value,
                purchase_date, total_divs_received)
               VALUES ('ABC', 1, 10, 1000, 1100, ?, 0)""",
            (purchase_date,),
        )
        self._execute(
            """INSERT INTO transactions
               (ticker, profile_id, transaction_type, transaction_date,
                shares, price_per_share, fees, notes)
               VALUES ('ABC', 1, 'BUY', ?, 10, 100, 0, '')""",
            (purchase_date,),
        )
        # Forward estimates are not realized cash flows and must not affect IRR.
        self._execute(
            """INSERT INTO dividend_payments
               (ticker, profile_id, payment_date, amount, source)
               VALUES ('ABC', 1, ?, 999, 'refresh_estimate')""",
            ((today - datetime.timedelta(days=180)).isoformat(),),
        )

        response = self.client.get("/api/portfolio-value?profile_id=1")

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertAlmostEqual(payload["irr"], 0.10, places=5)
        self.assertAlmostEqual(payload["irr_pct"], 10.0, places=3)
        self.assertEqual(payload["irr_details"]["transaction_count"], 1)
        self.assertEqual(payload["irr_details"]["dividend_payment_count"], 0)
        self.assertTrue(payload["irr_details"]["coverage_complete"])
        self.assertEqual(payload["irr_details"]["unreconciled_current_value_pct"], 0)
        self.assertFalse(payload["irr_details"]["is_estimate"])

    def test_owner_portfolio_irr_uses_owner_source_account_history(self):
        today = datetime.date.today()
        purchase_date = (today - datetime.timedelta(days=365)).isoformat()
        conn = self._get_connection()
        try:
            conn.executemany(
                "INSERT INTO profiles (id, name, include_in_owner) VALUES (?, ?, ?)",
                [(1, "Owner", 0), (5, "Owner Source", 1)],
            )
            conn.executemany(
                """INSERT INTO all_account_info
                   (ticker, profile_id, quantity, purchase_value, current_value,
                    purchase_date, total_divs_received)
                   VALUES ('ABC', ?, 10, 1000, 1100, ?, 0)""",
                [(1, purchase_date), (5, purchase_date)],
            )
            conn.execute(
                """INSERT INTO transactions
                   (ticker, profile_id, transaction_type, transaction_date,
                    shares, price_per_share, fees, notes)
                   VALUES ('ABC', 5, 'BUY', ?, 10, 100, 0, '')""",
                (purchase_date,),
            )
            conn.commit()
        finally:
            conn.close()

        response = self.client.get("/api/portfolio-value?profile_id=1")

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertAlmostEqual(payload["irr"], 0.10, places=5)
        self.assertEqual(payload["irr_details"]["source_profile_ids"], [5])
        self.assertTrue(payload["irr_details"]["coverage_complete"])

    def test_portfolio_value_refuses_irr_when_trades_are_missing(self):
        today = datetime.date.today()
        purchase_date = (today - datetime.timedelta(days=365)).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'Broker Snapshot', 0)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, quantity, purchase_value, current_value,
                purchase_date, total_divs_received)
               VALUES ('XYZ', 2, 20, 1000, 1100, ?, 0)""",
            (purchase_date,),
        )

        response = self.client.get("/api/portfolio-value?profile_id=2")

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertIsNone(payload["irr"])
        self.assertFalse(payload["irr_details"]["coverage_complete"])
        self.assertEqual(payload["irr_details"]["missing_transaction_tickers"], ["XYZ"])
        self.assertEqual(payload["irr_details"]["unreconciled_current_value_pct"], 100)
        self.assertIn("Import complete transaction history", payload["irr_details"]["reason"])

    def test_portfolio_value_refuses_irr_when_dated_dividends_are_missing(self):
        today = datetime.date.today()
        purchase_date = (today - datetime.timedelta(days=365)).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (5, 'Missing Dividends', 0)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, quantity, purchase_value, current_value,
                purchase_date, total_divs_received)
               VALUES ('INCM', 5, 10, 1000, 1100, ?, 50)""",
            (purchase_date,),
        )
        self._execute(
            """INSERT INTO transactions
               (ticker, profile_id, transaction_type, transaction_date,
                shares, price_per_share, fees, notes)
               VALUES ('INCM', 5, 'BUY', ?, 10, 100, 0, '')""",
            (purchase_date,),
        )

        response = self.client.get("/api/portfolio-value?profile_id=5")

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertIsNone(payload["irr"])
        self.assertFalse(payload["irr_details"]["dividend_history_complete"])
        self.assertEqual(payload["irr_details"]["missing_dividend_amount"], 50)
        self.assertEqual(payload["irr_details"]["missing_dividend_tickers"][0]["ticker"], "INCM")
        self.assertIn("Dated dividend payment history is incomplete", payload["irr_details"]["reason"])

    def test_portfolio_value_can_exclude_incomplete_tickers_from_irr(self):
        today = datetime.date.today()
        purchase_date = (today - datetime.timedelta(days=365)).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (30, 'Mixed IRR', 0)"
        )
        conn = self._get_connection()
        try:
            conn.executemany(
                """INSERT INTO all_account_info
                   (ticker, profile_id, quantity, purchase_value, current_value,
                    purchase_date, total_divs_received)
                   VALUES (?, 30, 10, 1000, ?, ?, ?)""",
                [
                    ("GOOD", 1100, purchase_date, 0),
                    ("BAD", 900, purchase_date, 50),
                ],
            )
            conn.execute(
                """INSERT INTO transactions
                   (ticker, profile_id, transaction_type, transaction_date,
                    shares, price_per_share, fees, notes)
                   VALUES ('GOOD', 30, 'BUY', ?, 10, 100, 0, '')""",
                (purchase_date,),
            )
            conn.commit()
        finally:
            conn.close()

        unavailable = self.client.get("/api/portfolio-value?profile_id=30").get_json()
        filtered_response = self.client.get(
            "/api/portfolio-value?profile_id=30&irr_exclude=bad"
        )

        self.assertIsNone(unavailable["irr"])
        self.assertEqual(
            unavailable["irr_details"]["missing_transaction_tickers"],
            ["BAD"],
        )
        self.assertEqual(
            filtered_response.status_code,
            200,
            filtered_response.get_data(as_text=True),
        )
        filtered = filtered_response.get_json()
        self.assertAlmostEqual(filtered["irr"], 0.10, places=5)
        self.assertTrue(filtered["irr_details"]["coverage_complete"])
        self.assertEqual(filtered["irr_details"]["excluded_tickers"], ["BAD"])
        self.assertEqual(filtered["irr_details"]["excluded_current_value"], 900)
        self.assertEqual(filtered["irr_details"]["excluded_current_value_pct"], 45)
        self.assertEqual(filtered["irr_details"]["included_current_value"], 1100)

    def test_portfolio_irr_does_not_treat_zero_value_transfer_as_investment_history(self):
        today = datetime.date.today()
        purchase_date = (today - datetime.timedelta(days=365)).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Transferred Account', 0)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, quantity, purchase_value, current_value,
                purchase_date, total_divs_received)
               VALUES ('MOVE', 3, 10, 1000, 1100, ?, 0)""",
            (purchase_date,),
        )
        self._execute(
            """INSERT INTO transactions
               (ticker, profile_id, transaction_type, transaction_date,
                shares, price_per_share, fees, notes)
               VALUES ('MOVE', 3, 'BUY', ?, 10, 0, 0, '[Transfer in]')""",
            (purchase_date,),
        )

        response = self.client.get("/api/portfolio-value?profile_id=3")

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertIsNone(payload["irr"])
        self.assertEqual(payload["irr_details"]["transaction_count"], 0)
        self.assertEqual(payload["irr_details"]["unpaired_transfer_tickers"], ["MOVE"])
        self.assertFalse(payload["irr_details"]["coverage_complete"])

    def test_portfolio_irr_excludes_holdings_without_cash_flow_dates(self):
        today = datetime.date.today()
        purchase_date = (today - datetime.timedelta(days=365)).isoformat()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (4, 'Mixed History', 0)"
        )
        conn = self._get_connection()
        try:
            conn.executemany(
                """INSERT INTO all_account_info
                   (ticker, profile_id, quantity, purchase_value, current_value,
                    purchase_date, import_date, total_divs_received)
                   VALUES (?, 4, ?, ?, ?, ?, ?, 0)""",
                [
                    ("DATED", 10, 1000, 1100, purchase_date, None),
                    ("UNDATED", 100, 9000, 10000, None, None),
                ],
            )
            conn.execute(
                """INSERT INTO transactions
                   (ticker, profile_id, transaction_type, transaction_date,
                    shares, price_per_share, fees, notes)
                   VALUES ('DATED', 4, 'BUY', ?, 10, 100, 0, '')""",
                (purchase_date,),
            )
            conn.commit()
        finally:
            conn.close()

        response = self.client.get("/api/portfolio-value?profile_id=4")

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertIsNone(payload["irr"])
        self.assertEqual(payload["irr_details"]["missing_transaction_tickers"], ["UNDATED"])
        self.assertFalse(payload["irr_details"]["coverage_complete"])

    def test_snowball_transactions_layer_on_broker_and_generic_positions(self):
        sources = ["schwab", "etrade", "fidelity", "shear_group", "generic", "other"]
        conn = self._get_connection()
        try:
            for idx, source in enumerate(sources, start=20):
                conn.execute(
                    "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
                    "VALUES (?, ?, ?, 0, 0)",
                    (idx, f"{source} portfolio", source),
                )
                conn.execute(
                    "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value) "
                    "VALUES ('ABC', ?, 10, 20, 200)",
                    (idx,),
                )
            conn.commit()

            for idx, source in enumerate(sources, start=20):
                self.assertTrue(
                    app_module._should_preserve_positions_for_transaction_import(idx, "snowball", conn),
                    source,
                )
        finally:
            conn.close()

    def test_specific_lot_edit_refreshes_basis_for_positions_import(self):
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (80, 'Jim Fidelity', 'fidelity', 0, 1)"
        )
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value) "
            "VALUES ('NVDA', 80, 5, 10, 50, 100, 500, 10, 50)"
        )
        conn = self._get_connection()
        try:
            buy_cheap = conn.execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
                "VALUES ('NVDA', 80, 'BUY', '2024-01-01', 5, 10, 0)"
            ).lastrowid
            buy_expensive = conn.execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
                "VALUES ('NVDA', 80, 'BUY', '2024-02-01', 5, 100, 0)"
            ).lastrowid
            sell_id = conn.execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
                "VALUES ('NVDA', 80, 'SELL', '2024-03-01', 5, 120, 0)"
            ).lastrowid
            conn.commit()
        finally:
            conn.close()

        response = self.client.put(
            f"/api/holdings/NVDA/transactions/{sell_id}?profile_id=80",
            json={
                "transaction_type": "SELL",
                "transaction_date": "2024-03-01",
                "shares": 5,
                "price_per_share": 120,
                "fees": 0,
                "lot_allocations": [
                    {"buy_txn_id": buy_expensive, "shares": 5},
                ],
            },
        )

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        row = self._rows(
            "SELECT quantity, original_price_paid, original_purchase_value, "
            "broker_price_paid, broker_purchase_value, realized_gains "
            "FROM all_account_info WHERE ticker = 'NVDA' AND profile_id = 80"
        )[0]
        self.assertEqual(row["quantity"], 5)
        self.assertEqual(row["original_price_paid"], 10)
        self.assertEqual(row["original_purchase_value"], 50)
        self.assertEqual(row["broker_price_paid"], 10)
        self.assertEqual(row["broker_purchase_value"], 50)
        self.assertEqual(row["realized_gains"], 100)
        self.assertEqual(
            self._scalar(
                "SELECT buy_txn_id FROM transaction_lot_allocations WHERE sell_txn_id = ?",
                (sell_id,),
            ),
            buy_expensive,
        )
        self.assertNotEqual(buy_cheap, buy_expensive)

    def test_snowball_holdings_adds_only_missing_portfolio_categories(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (50, 'Snowball Migration', 'other', 0, 0)"
        )
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (51, 'Other Portfolio', 'other', 0, 0)"
        )
        self._execute(
            "INSERT INTO categories (id, name, target_pct, profile_id, sort_order) "
            "VALUES (501, 'BDC', 25, 50, 0)"
        )
        self._execute(
            "INSERT INTO categories (id, name, target_pct, profile_id, sort_order) "
            "VALUES (502, 'Legacy Income', 75, 50, 1)"
        )
        self._execute(
            "INSERT INTO categories (id, name, target_pct, profile_id, sort_order) "
            "VALUES (503, 'CORE EQUITY', 100, 51, 0)"
        )
        self._execute(
            "INSERT INTO ticker_categories (ticker, category_id, profile_id) "
            "VALUES ('ARCC', 502, 50)"
        )
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, current_price, current_value) "
            "VALUES ('ARCC', 50, 'Ares Capital', 10, 20, 200, 22, 220)"
        )
        content = "\n".join([
            "Holding,Holdings' name,Shares,Cost basis,Current value,Share price,Sector,Category",
            "ARCC,Ares Capital,10,200,220,22,Financial Services,BDC",
            "ADX,Adams Diversified Equity Fund,5,100,110,22,Funds,CORE EQUITY",
        ])

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            response = self.client.post(
                "/api/import/transactions?profile_id=50",
                data={
                    "format": "snowball_holdings",
                    "file": (io.BytesIO(content.encode()), "Snowball_Export_Holdings.csv"),
                },
                content_type="multipart/form-data",
            )
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertEqual(payload["categories_created"], 1)
        self.assertEqual(payload["category_assignments_added"], 1)
        self.assertEqual(payload["category_assignments_preserved"], 1)

        conn = self._get_connection()
        try:
            categories = conn.execute(
                "SELECT id, name FROM categories WHERE profile_id = 50 ORDER BY id"
            ).fetchall()
            assignments = conn.execute(
                """SELECT tc.ticker, c.name
                   FROM ticker_categories tc
                   JOIN categories c ON c.id = tc.category_id
                   WHERE tc.profile_id = 50
                   ORDER BY tc.ticker"""
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual([row["name"] for row in categories], ["BDC", "Legacy Income", "CORE EQUITY"])
        self.assertEqual(
            [(row["ticker"], row["name"]) for row in assignments],
            [("ADX", "CORE EQUITY"), ("ARCC", "Legacy Income")],
        )

    def test_snowball_holdings_slash_label_assigns_parent_and_subcategory(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (54, 'Snowball Slash', 'other', 0, 0)"
        )
        content = "\n".join([
            "Holding,Holdings' name,Shares,Cost basis,Current value,Share price,Sector,Category",
            "WMT,Walmart,5,100,110,22,Consumer,GROWTH / Growth-Stocks",
            "ICSH,BlackRock Ultra Short,10,500,505,50.5,Bonds,CASH",
        ])

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            response = self.client.post(
                "/api/import/transactions?profile_id=54",
                data={
                    "format": "snowball_holdings",
                    "file": (io.BytesIO(content.encode()), "Snowball_Export_Holdings.csv"),
                },
                content_type="multipart/form-data",
            )
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))

        conn = self._get_connection()
        try:
            categories = conn.execute(
                "SELECT name FROM categories WHERE profile_id = 54 ORDER BY sort_order, id"
            ).fetchall()
            subcategories = conn.execute(
                """SELECT c.name AS category, s.name AS subcategory
                   FROM subcategories s
                   JOIN categories c ON c.id = s.category_id
                   WHERE c.profile_id = 54
                   ORDER BY c.sort_order, s.id"""
            ).fetchall()
            assignments = conn.execute(
                """SELECT tc.ticker, c.name AS category, tc.subcategory_id, s.name AS subcategory
                   FROM ticker_categories tc
                   JOIN categories c ON c.id = tc.category_id
                   LEFT JOIN subcategories s ON s.id = tc.subcategory_id
                   WHERE tc.profile_id = 54
                   ORDER BY tc.ticker"""
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual([row["name"] for row in categories], ["GROWTH", "CASH"])
        self.assertEqual(
            [(row["category"], row["subcategory"]) for row in subcategories],
            [("GROWTH", "Growth-Stocks")],
        )
        self.assertEqual(assignments[0]["ticker"], "ICSH")
        self.assertEqual(assignments[0]["category"], "CASH")
        self.assertIsNone(assignments[0]["subcategory_id"])
        self.assertEqual(assignments[1]["ticker"], "WMT")
        self.assertEqual(assignments[1]["category"], "GROWTH")
        self.assertEqual(assignments[1]["subcategory"], "Growth-Stocks")
        self.assertIsNotNone(assignments[1]["subcategory_id"])

    def test_snowball_categories_import_only_creates_new_categories(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (52, 'Snowball Categories', 'other', 0, 0)"
        )
        content = "\n".join([
            "Holding,Category",
            "ARCC,GROWTH / Growth-Stocks",
            "ADX,GROWTH / Growth-Funds",
            "ICSH,CASH",
        ])

        responses = []
        for _ in range(2):
            response = self.client.post(
                "/api/import/transactions?profile_id=52",
                data={
                    "format": "snowball_categories",
                    "file": (io.BytesIO(content.encode()), "Snowball_Export_Holdings.csv"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
            responses.append(response.get_json())

        self.assertEqual(responses[0]["categories_created"], 2)
        self.assertEqual(responses[0]["categories_skipped"], 0)
        self.assertEqual(responses[0]["subcategories_created"], 2)
        self.assertEqual(responses[0]["subcategories_skipped"], 0)
        self.assertEqual(responses[1]["categories_created"], 0)
        self.assertEqual(responses[1]["categories_skipped"], 2)
        self.assertEqual(responses[1]["subcategories_created"], 0)
        self.assertEqual(responses[1]["subcategories_skipped"], 2)

        conn = self._get_connection()
        try:
            categories = conn.execute(
                "SELECT name FROM categories WHERE profile_id = 52 ORDER BY sort_order, id"
            ).fetchall()
            subcategories = conn.execute(
                """SELECT c.name AS category, s.name AS subcategory
                   FROM subcategories s
                   JOIN categories c ON c.id = s.category_id
                   WHERE c.profile_id = 52
                   ORDER BY c.sort_order, s.id"""
            ).fetchall()
            assignments = conn.execute(
                """SELECT tc.ticker, c.name AS category, s.name AS subcategory
                   FROM ticker_categories tc
                   JOIN categories c ON c.id = tc.category_id
                   LEFT JOIN subcategories s ON s.id = tc.subcategory_id
                   WHERE tc.profile_id = 52
                   ORDER BY tc.ticker"""
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(
            [row["name"] for row in categories],
            ["GROWTH", "CASH"],
        )
        self.assertEqual(
            [(row["category"], row["subcategory"]) for row in subcategories],
            [("GROWTH", "Growth-Stocks"), ("GROWTH", "Growth-Funds")],
        )
        self.assertEqual(
            [(row["ticker"], row["category"], row["subcategory"]) for row in assignments],
            [
                ("ADX", "GROWTH", "Growth-Funds"),
                ("ARCC", "GROWTH", "Growth-Stocks"),
                ("ICSH", "CASH", None),
            ],
        )
        self.assertEqual(responses[0]["assignments_added"], 3)
        self.assertEqual(responses[1]["assignments_added"], 0)

    def test_snowball_categories_import_adds_missing_subcategories_to_existing_parent(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (53, 'Snowball Nested', 'fidelity', 0, 0)"
        )
        self._execute(
            "INSERT INTO categories (id, name, target_pct, profile_id, sort_order) "
            "VALUES (531, 'GROWTH', 0, 53, 0)"
        )
        self._execute(
            "INSERT INTO categories (id, name, target_pct, profile_id, sort_order) "
            "VALUES (532, 'Growth-Stocks', 0, 53, 1)"
        )
        self._execute(
            "INSERT INTO subcategories (category_id, name, profile_id, sort_order) "
            "VALUES (531, 'Growth-Stocks', 53, 0)"
        )
        content = "\n".join([
            "Holding,Category",
            "WMT,GROWTH / Growth-Stocks",
            "SMH,GROWTH / Growth-Indexes",
            "KSLV,INCOME / Income-CC Silver",
            "ICSH,CASH",
        ])

        response = self.client.post(
            "/api/import/transactions?profile_id=53",
            data={
                "format": "snowball_categories",
                "file": (io.BytesIO(content.encode()), "Snowball_Export_Holdings.csv"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        payload = response.get_json()
        self.assertEqual(payload["categories_created"], 2)
        self.assertEqual(payload["categories_skipped"], 1)
        self.assertEqual(payload["subcategories_created"], 2)
        self.assertEqual(payload["subcategories_skipped"], 1)

        conn = self._get_connection()
        try:
            categories = conn.execute(
                "SELECT name FROM categories WHERE profile_id = 53 ORDER BY sort_order, id"
            ).fetchall()
            subcategories = conn.execute(
                """SELECT c.name AS category, s.name AS subcategory
                   FROM subcategories s
                   JOIN categories c ON c.id = s.category_id
                   WHERE c.profile_id = 53
                   ORDER BY c.sort_order, s.id"""
            ).fetchall()
        finally:
            conn.close()

        self.assertEqual(
            [row["name"] for row in categories],
            ["GROWTH", "Growth-Stocks", "INCOME", "CASH"],
        )
        self.assertEqual(
            [(row["category"], row["subcategory"]) for row in subcategories],
            [
                ("GROWTH", "Growth-Stocks"),
                ("GROWTH", "Growth-Indexes"),
                ("INCOME", "Income-CC Silver"),
            ],
        )

    def test_generic_transactions_import_builds_positions_and_deduplicates_reimports(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (40, 'Manual Transactions', 'other', 0, 0)"
        )
        content = (
            "Date,Ex Date,Coverage Start,Coverage End,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes\n"
            "2026-01-15,,2026-01-01,2026-03-31,BUY,ABC,10,20.00,0,,Initial purchase\n"
            "2026-02-01,,2026-01-01,2026-03-31,BUY,ABC,5,22.00,0,,Second lot\n"
            "2026-03-01,,2026-01-01,2026-03-31,SELL,ABC,3,25.00,0,,Partial sale\n"
            "2026-03-15,2026-03-10,2026-01-01,2026-03-31,DIVIDEND,ABC,,,,6.00,Cash dividend\n"
        )

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            preview = self.client.post(
                "/api/import/transactions/preview?profile_id=40",
                data={
                    "format": "generic_transactions",
                    "file": (io.BytesIO(content.encode()), "generic-transactions.csv"),
                },
                content_type="multipart/form-data",
            )

            def post():
                return self.client.post(
                    "/api/import/transactions?profile_id=40",
                    data={
                        "format": "generic_transactions",
                        "file": (io.BytesIO(content.encode()), "generic-transactions.csv"),
                    },
                    content_type="multipart/form-data",
                )

            first = post()
            second = post()
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot

        self.assertEqual(preview.status_code, 200, preview.get_data(as_text=True))
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        preview_data = preview.get_json()
        first_data = first.get_json()
        second_data = second.get_json()
        self.assertEqual(preview_data["summary"]["buys"], 2)
        self.assertEqual(preview_data["summary"]["sells"], 1)
        self.assertEqual(preview_data["summary"]["dividends"], 1)
        self.assertEqual(first_data["inserted_buys"], 2)
        self.assertEqual(first_data["inserted_sells"], 1)
        self.assertEqual(first_data["dividends_applied"], 1)
        self.assertEqual(second_data["duplicates_skipped"], 4)

        conn = self._get_connection()
        try:
            holding = conn.execute(
                "SELECT quantity, price_paid, purchase_value, realized_gains, "
                "total_divs_received, dividend_actuals_source "
                "FROM all_account_info WHERE ticker = 'ABC' AND profile_id = 40"
            ).fetchone()
            txn_count = conn.execute(
                "SELECT COUNT(*) FROM transactions WHERE ticker = 'ABC' AND profile_id = 40"
            ).fetchone()[0]
            dividend_count = conn.execute(
                "SELECT COUNT(*) FROM dividend_payments WHERE ticker = 'ABC' AND profile_id = 40"
            ).fetchone()[0]
            dividend_metadata = conn.execute(
                "SELECT ex_date, coverage_start_date, coverage_end_date "
                "FROM dividend_payments WHERE ticker = 'ABC' AND profile_id = 40"
            ).fetchone()
        finally:
            conn.close()

        self.assertAlmostEqual(holding["quantity"], 12.0, places=4)
        self.assertAlmostEqual(holding["price_paid"], 250.0 / 12.0, places=4)
        self.assertAlmostEqual(holding["purchase_value"], 250.0, places=2)
        self.assertAlmostEqual(holding["realized_gains"], 15.0, places=2)
        self.assertAlmostEqual(holding["total_divs_received"], 6.0, places=2)
        self.assertEqual(holding["dividend_actuals_source"], "generic_transactions")
        self.assertEqual(txn_count, 3)
        self.assertEqual(dividend_count, 1)
        self.assertEqual(
            tuple(dividend_metadata),
            ("2026-03-10", "2026-01-01", "2026-03-31"),
        )

    def test_clear_lets_a_corrected_transaction_file_replace_the_bad_ledger(self):
        """Covers every broker: they all share this one insert/dedupe path.

        The importer skips rows already on file instead of updating them, so
        re-importing a corrected export over a surviving ledger cannot fix
        anything — edits stack beside the originals and deletions never take.
        Clear has to empty the ledger for "fix the export, re-import it" to
        mean what it says.
        """
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner) "
            "VALUES (44, 'Corrections', 'other', 0)"
        )
        header = "Date,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes\n"
        bad = header + (
            "2026-01-15,BUY,ABC,10,20.00,0,,Wrong price\n"
            "2026-02-01,BUY,ABC,5,22.00,0,,Good row\n"
            "2026-02-10,BUY,ABC,7,23.00,0,,Row that should not exist\n"
        )
        # Price fixed on row 1; the bogus third row deleted.
        corrected = header + (
            "2026-01-15,BUY,ABC,10,30.00,0,,Corrected price\n"
            "2026-02-01,BUY,ABC,5,22.00,0,,Good row\n"
        )

        def post(content):
            return self.client.post(
                "/api/import/transactions?profile_id=44",
                data={
                    "format": "generic_transactions",
                    "file": (io.BytesIO(content.encode()), "txns.csv"),
                },
                content_type="multipart/form-data",
            )

        def ledger():
            conn = self._get_connection()
            try:
                return [
                    (r["transaction_date"], round(r["price_per_share"], 2))
                    for r in conn.execute(
                        "SELECT transaction_date, price_per_share FROM transactions "
                        "WHERE profile_id = 44 ORDER BY transaction_date, price_per_share"
                    )
                ]
            finally:
                conn.close()

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        orig_backup = app_module._create_import_backup
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        app_module._create_import_backup = lambda pid: None
        try:
            self.assertEqual(post(bad).status_code, 200)
            self.assertEqual(len(ledger()), 3)

            # Re-importing the corrected file over the old ledger does not fix it.
            self.assertEqual(post(corrected).status_code, 200)
            self.assertEqual(
                ledger(),
                [("2026-01-15", 20.0), ("2026-01-15", 30.0),
                 ("2026-02-01", 22.0), ("2026-02-10", 23.0)],
                "the correction stacks beside the bad row and the deleted row survives",
            )

            cleared = self.client.post(
                "/api/profiles/44/clear", json={"confirm_name": "Corrections"}
            )
            self.assertEqual(cleared.status_code, 200, cleared.get_data(as_text=True))
            self.assertEqual(ledger(), [], "Clear must empty the ledger")

            self.assertEqual(post(corrected).status_code, 200)
            self.assertEqual(
                ledger(),
                [("2026-01-15", 30.0), ("2026-02-01", 22.0)],
                "after Clear the ledger is exactly what the corrected file says",
            )
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot
            app_module._create_import_backup = orig_backup

    def test_layered_import_dedupes_price_rounding_but_not_a_real_price_change(self):
        """Both sides of _TXN_PRICE_MATCH_TOLERANCE, on the layered path.

        Layering onto broker-managed positions used to ignore price entirely,
        which stopped the rounding-difference double-count but also swallowed
        genuine price differences. The window has to be wide enough for feed
        rounding and narrow enough that a real price still reads as new.
        """
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner) "
            "VALUES (45, 'Layered', 'other', 0)"
        )
        # An existing position is what puts this profile on the layered path.
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value) "
            "VALUES ('ABC', 45, 10, 20, 200)"
        )
        header = "Date,Type,Ticker,Shares,Price Per Share,Fees,Dividend Amount,Notes\n"

        def post(price):
            return self.client.post(
                "/api/import/transactions?profile_id=45",
                data={
                    "format": "generic_transactions",
                    "file": (
                        io.BytesIO((header + f"2026-01-15,BUY,ABC,10,{price},0,,Fill\n").encode()),
                        "txns.csv",
                    ),
                },
                content_type="multipart/form-data",
            )

        def row_count():
            return self._scalar("SELECT COUNT(*) FROM transactions WHERE profile_id = 45")

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            self.assertEqual(post("20.5425").status_code, 200)
            self.assertEqual(row_count(), 1)

            # Same fill, second feed rounds to two decimals — still one fill.
            self.assertEqual(post("20.54").status_code, 200)
            self.assertEqual(row_count(), 1, "a rounding difference is the same fill")

            # A real price difference is not a rounding artifact.
            self.assertEqual(post("30.00").status_code, 200)
            self.assertEqual(row_count(), 2, "a real price difference is a new row")
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot

    _FIDELITY_ALL_ACCOUNTS_HISTORY = (
        "Run Date,Account,Account Number,Action,Symbol,Description,Type,Quantity,Price ($),"
        "Commission ($),Fees ($),Amount ($)\n"
        "01/05/2026,ROTH IRA,222222222,YOU BOUGHT,KSLV,KURV SILVER,Cash,100,20.00,0,0,-2000.00\n"
        "03/02/2026,ROTH IRA,222222222,YOU SOLD,KSLV,KURV SILVER,Cash,-100,30.00,0,0,3000.00\n"
        "01/06/2026,Individual - TOD,X11111111,YOU BOUGHT,KSLV,KURV SILVER,Cash,50,21.00,0,0,-1050.00\n"
    )

    def _import_fidelity_history(self, profile_id, content=None):
        import io

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        orig_backup = app_module._create_import_backup
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        app_module._create_import_backup = lambda profile_id: None
        try:
            return self.client.post(
                f"/api/import/transactions?profile_id={profile_id}",
                data={
                    "format": "fidelity_transactions",
                    "file": (
                        io.BytesIO((content or self._FIDELITY_ALL_ACCOUNTS_HISTORY).encode()),
                        "Accounts_History.csv",
                    ),
                },
                content_type="multipart/form-data",
            )
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot
            app_module._create_import_backup = orig_backup

    def _fidelity_ledger(self, profile_id):
        return [
            (row["transaction_type"], row["shares"], row["price_per_share"])
            for row in self._rows(
                "SELECT transaction_type, shares, price_per_share FROM transactions "
                "WHERE profile_id = ? AND ticker = 'KSLV' ORDER BY transaction_date, id",
                (profile_id,),
            )
        ]

    def test_fidelity_all_accounts_history_loads_only_the_selected_portfolios_account(self):
        # One file, two accounts. Each portfolio must end up with its own
        # account's trades: the Roth's sale is not the Individual account's.
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (47, 'Roth IRA', 'fidelity', 0, 0)"
        )
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (48, 'Individual', 'fidelity', 0, 0)"
        )

        individual = self._import_fidelity_history(48)
        roth = self._import_fidelity_history(47)

        self.assertEqual(individual.status_code, 200, individual.get_data(as_text=True))
        self.assertEqual(roth.status_code, 200, roth.get_data(as_text=True))
        self.assertEqual(self._fidelity_ledger(48), [("BUY", 50.0, 21.0)])
        self.assertEqual(
            self._fidelity_ledger(47), [("BUY", 100.0, 20.0), ("SELL", 100.0, 30.0)]
        )
        self.assertIsNone(
            self._scalar(
                "SELECT SUM(realized_gain) FROM transactions WHERE profile_id = 48"
            ),
            "the other account's sale must not become this portfolio's realized gain",
        )

    def test_fidelity_all_accounts_history_is_refused_when_no_single_account_fits(self):
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (49, 'Brokerage', 'fidelity', 0, 0)"
        )

        response = self._import_fidelity_history(49)

        self.assertEqual(response.status_code, 400, response.get_data(as_text=True))
        error = response.get_json()["error"]
        self.assertIn("contains 2 accounts", error)
        self.assertIn("ROTH IRA ...2222", error)
        self.assertIn("Individual - TOD ...1111", error)
        self.assertEqual(self._fidelity_ledger(49), [])

    def test_fidelity_all_accounts_history_follows_the_saved_account_routing(self):
        # The routing confirmed by an All Accounts positions import decides,
        # whatever the portfolio happens to be called.
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (49, 'Brokerage', 'fidelity', 0, 0)"
        )
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (48, 'Individual', 'fidelity', 0, 0)"
        )
        self._execute(
            "INSERT INTO settings (key, value) VALUES ('fidelity_account_profile_map', ?)",
            ('{"num:222222222": 49, "num:X11111111": 48}',),
        )

        response = self._import_fidelity_history(49)

        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(
            self._fidelity_ledger(49), [("BUY", 100.0, 20.0), ("SELL", 100.0, 30.0)]
        )

    def test_layered_snowball_then_fidelity_dedupes_drips_with_feed_price_differences(self):
        """The same DRIP can carry a different effective price in each feed.

        Snowball and Fidelity agree on the event date and fractional shares, but
        the displayed price/cash amount can differ by more than normal rounding.
        An overlapping Fidelity export must not add a second reinvestment row.
        """
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (46, 'Fidelity', 'fidelity', 0, 0)"
        )
        snowball = (
            "Event,Symbol,Date,Quantity,Price,Note\n"
            "DIVIDEND,AVDV,2026-03-12,9.37,,Quarterly dividend\n"
            "BUY,AVDV,2026-03-12,0.092,101.85,DIVIDEND_REINVESTMENT\n"
            "DIVIDEND,AVDV,2026-06-11,107.53,,Quarterly dividend\n"
            "BUY,AVDV,2026-06-11,1.041,103.29,DIVIDEND_REINVESTMENT\n"
        )
        fidelity = (
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),"
            "Commission ($),Fees ($),Amount ($)\n"
            "03/12/2026,Fidelity,REINVESTMENT,AVDV,AVANTIS INTL SMALL CAP VALUE ETF,"
            "Cash,0.092,102.40,0,0,-9.42\n"
            "06/11/2026,Fidelity,REINVESTMENT,AVDV,AVANTIS INTL SMALL CAP VALUE ETF,"
            "Cash,1.041,103.34,0,0,-107.58\n"
        )

        def post(fmt, filename, content):
            return self.client.post(
                "/api/import/transactions?profile_id=46",
                data={"format": fmt, "file": (io.BytesIO(content.encode()), filename)},
                content_type="multipart/form-data",
            )

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        orig_backup = app_module._create_import_backup
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        app_module._create_import_backup = lambda profile_id: None
        try:
            first = post("snowball", "snowball.csv", snowball)
            second = post("fidelity_transactions", "History.csv", fidelity)
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot
            app_module._create_import_backup = orig_backup

        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(second.get_json()["duplicates_skipped"], 2)

        rows = self._rows(
            "SELECT transaction_date, shares, price_per_share, notes "
            "FROM transactions WHERE profile_id = 46 AND ticker = 'AVDV' "
            "ORDER BY transaction_date, id"
        )
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            [(row["transaction_date"], row["shares"]) for row in rows],
            [("2026-03-12", 0.092), ("2026-06-11", 1.041)],
        )

    _NVDA_FIDELITY_HISTORY = (
        "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),"
        "Commission ($),Fees ($),Amount ($)\n"
        "10/02/2025,Trust,DIVIDEND RECEIVED,NVDA,NVIDIA CORPORATION COM,Cash,,,0,0,1.80\n"
        "10/02/2025,Trust,REINVESTMENT,NVDA,NVIDIA CORPORATION COM,Cash,0.010,186.53,0,0,-1.80\n"
        "10/30/2025,Trust,YOU BOUGHT,NVDA,NVIDIA CORPORATION COM,Cash,5,204.02,0,0,-1020.10\n"
        "12/26/2025,Trust,DIVIDEND RECEIVED,NVDA,NVIDIA CORPORATION COM,Cash,,,0,0,1.90\n"
        "12/26/2025,Trust,REINVESTMENT,NVDA,NVIDIA CORPORATION COM,Cash,0.010,187.80,0,0,-1.90\n"
        "04/01/2026,Trust,DIVIDEND RECEIVED,NVDA,NVIDIA CORPORATION COM,Cash,,,0,0,1.95\n"
        "04/01/2026,Trust,REINVESTMENT,NVDA,NVIDIA CORPORATION COM,Cash,0.011,171.13,0,0,-1.95\n"
        "06/26/2026,Trust,DIVIDEND RECEIVED,NVDA,NVIDIA CORPORATION COM,Cash,,,0,0,48.76\n"
        "06/26/2026,Trust,REINVESTMENT,NVDA,NVIDIA CORPORATION COM,Cash,0.249,195.76,0,0,-48.76\n"
        "10/01/2026,Trust,DIVIDEND RECEIVED,NVDA,NVIDIA CORPORATION COM,Cash,,,0,0,48.82\n"
        "10/01/2026,Trust,REINVESTMENT,NVDA,NVIDIA CORPORATION COM,Cash,0.212,230.66,0,0,-48.82\n"
    )
    # The same events as Snowball exports them: price is the cash divided by
    # the rounded shares, and the last reinvestment carries the trade date.
    _NVDA_SNOWBALL_EXPORT = (
        "Event,Date,Symbol,Price,Quantity,Currency,FeeTax,Exchange,FeeCurrency,DoNotAdjustCash,Note\n"
        "DIVIDEND,10/2/2025 0:00,NVDA,0,1.8,USD,0,NASDAQ,,FALSE,DIVIDEND RECEIVED\n"
        "BUY,10/2/2025 0:00,NVDA,180,0.01,USD,0,NASDAQ,,FALSE,DIVIDEND_REINVESTMENT\n"
        "BUY,10/30/2025 0:00,NVDA,204.02,5,USD,0,NASDAQ,,FALSE,YOU BOUGHT NVIDIA CORPORATION COM\n"
        "BUY,12/26/2025 0:00,NVDA,190,0.01,USD,0,NASDAQ,,FALSE,DIVIDEND_REINVESTMENT\n"
        "DIVIDEND,12/26/2025 0:00,NVDA,0,1.9,USD,0,NASDAQ,,FALSE,DIVIDEND RECEIVED\n"
        "DIVIDEND,4/1/2026 0:00,NVDA,0,1.95,USD,0,NASDAQ,,FALSE,DIVIDEND RECEIVED\n"
        "BUY,4/1/2026 0:00,NVDA,177.2727273,0.011,USD,0,NASDAQ,,FALSE,DIVIDEND_REINVESTMENT\n"
        "BUY,6/26/2026 0:00,NVDA,195.8232932,0.249,USD,0,NASDAQ,USD,FALSE,REINVESTMENT NVIDIA CORPORATION COM (NVDA) (Cash)\n"
        "DIVIDEND,6/26/2026 0:00,NVDA,0,48.76,USD,0,NASDAQ,,FALSE,DIVIDEND RECEIVED\n"
        "BUY,9/30/2026 0:00,NVDA,230.28,0.212,USD,0,NASDAQ,USD,FALSE,REINVESTMENT NVIDIA CORPORATION COM (NVDA) (Cash)\n"
        "DIVIDEND,9/30/2026 0:00,NVDA,0,48.82,USD,0,NASDAQ,,FALSE,DIVIDEND RECEIVED\n"
    )

    def _post_layered_import(self, profile_id, fmt, filename, content):
        import io

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        orig_backup = app_module._create_import_backup
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        app_module._create_import_backup = lambda profile_id: None
        try:
            return self.client.post(
                f"/api/import/transactions?profile_id={profile_id}",
                data={"format": fmt, "file": (io.BytesIO(content.encode()), filename)},
                content_type="multipart/form-data",
            )
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot
            app_module._create_import_backup = orig_backup

    def _drip_ledger(self, profile_id, ticker):
        return [
            (row["transaction_date"], row["shares"], row["price_per_share"])
            for row in self._rows(
                "SELECT transaction_date, shares, price_per_share FROM transactions "
                "WHERE profile_id = ? AND ticker = ? AND transaction_type = 'BUY' "
                "ORDER BY transaction_date, id",
                (profile_id, ticker),
            )
        ]

    _NVDA_FIDELITY_BUYS = [
        ("2025-10-02", 0.01, 186.53),
        ("2025-10-30", 5.0, 204.02),
        ("2025-12-26", 0.01, 187.8),
        ("2026-04-01", 0.011, 171.13),
        ("2026-06-26", 0.249, 195.76),
        ("2026-10-01", 0.212, 230.66),
    ]

    def test_layered_fidelity_then_snowball_dedupes_small_and_date_shifted_drips(self):
        """Overlapping Snowball history must not add a second reinvestment lot.

        Reported on NVDA: 0.010 shares is anything from 0.0095 to 0.0105, so
        Fidelity's execution price ($186.53) and Snowball's cash-over-shares
        price ($180.00) sit 3.5% apart for one and the same reinvestment, and
        Snowball dates the newest one by trade date (09-30) where Fidelity
        uses the run date (10-01).
        """
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (56, 'Trust', 'fidelity', 0, 0)"
        )

        first = self._post_layered_import(
            56, "fidelity_transactions", "History.csv", self._NVDA_FIDELITY_HISTORY
        )
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(self._drip_ledger(56, "NVDA"), self._NVDA_FIDELITY_BUYS)

        second = self._post_layered_import(
            56, "snowball", "NVDA_Snowball_Export.csv", self._NVDA_SNOWBALL_EXPORT
        )
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(second.get_json()["inserted_buys"], 0)
        self.assertEqual(self._drip_ledger(56, "NVDA"), self._NVDA_FIDELITY_BUYS)
        self.assertEqual(
            self._scalar("SELECT COUNT(*) FROM dividend_payments WHERE profile_id = 56"), 5
        )

        # Importing the overlap again changes nothing either.
        third = self._post_layered_import(
            56, "snowball", "NVDA_Snowball_Export.csv", self._NVDA_SNOWBALL_EXPORT
        )
        self.assertEqual(third.status_code, 200, third.get_data(as_text=True))
        self.assertEqual(self._drip_ledger(56, "NVDA"), self._NVDA_FIDELITY_BUYS)

    def test_layered_snowball_then_fidelity_dedupes_small_and_date_shifted_drips(self):
        """The same overlap, imported in the other order."""
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (57, 'Trust', 'fidelity', 0, 0)"
        )

        first = self._post_layered_import(
            57, "snowball", "NVDA_Snowball_Export.csv", self._NVDA_SNOWBALL_EXPORT
        )
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        snowball_buys = self._drip_ledger(57, "NVDA")
        self.assertEqual(len(snowball_buys), 6)

        second = self._post_layered_import(
            57, "fidelity_transactions", "History.csv", self._NVDA_FIDELITY_HISTORY
        )
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(second.get_json()["inserted_buys"], 0)
        self.assertEqual(self._drip_ledger(57, "NVDA"), snowball_buys)

    def test_layered_drip_dedupe_keeps_reinvestments_that_are_really_separate(self):
        """The wider match must not swallow a reinvestment of its own.

        Three ways a second row is a different event: the price gap is more
        than share rounding can explain, the stored neighbour belongs to a row
        the file reports on that very date, or the dates are simply a week
        apart.
        """
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (58, 'Trust', 'fidelity', 0, 0)"
        )
        fidelity = (
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),"
            "Commission ($),Fees ($),Amount ($)\n"
            "01/05/2026,Trust,YOU BOUGHT,WKLY,WEEKLY PAYER,Cash,100,50.00,0,0,-5000.00\n"
            "03/12/2026,Trust,REINVESTMENT,WKLY,WEEKLY PAYER,Cash,1.041,103.34,0,0,-107.58\n"
            "06/11/2026,Trust,REINVESTMENT,WKLY,WEEKLY PAYER,Cash,0.212,50.00,0,0,-10.60\n"
            "09/04/2026,Trust,REINVESTMENT,WKLY,WEEKLY PAYER,Cash,0.010,50.00,0,0,-0.50\n"
        )
        snowball = (
            "Event,Symbol,Date,Quantity,Price,Note\n"
            # 1.041 shares pins the price to 0.05%; $110 is another fill.
            "BUY,WKLY,2026-03-12,1.041,110.00,DIVIDEND_REINVESTMENT\n"
            # The file has 06-11 itself, so 06-10 is a second reinvestment.
            "BUY,WKLY,2026-06-10,0.212,50.00,DIVIDEND_REINVESTMENT\n"
            "BUY,WKLY,2026-06-11,0.212,50.00,DIVIDEND_REINVESTMENT\n"
            # A week later is the next payout, however alike it looks.
            "BUY,WKLY,2026-09-11,0.010,50.00,DIVIDEND_REINVESTMENT\n"
        )

        first = self._post_layered_import(58, "fidelity_transactions", "History.csv", fidelity)
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        second = self._post_layered_import(58, "snowball", "snowball.csv", snowball)
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))

        self.assertEqual(second.get_json()["inserted_buys"], 3)
        self.assertEqual(
            self._drip_ledger(58, "WKLY"),
            [
                ("2026-01-05", 100.0, 50.0),
                ("2026-03-12", 1.041, 103.34),
                ("2026-03-12", 1.041, 110.0),
                ("2026-06-10", 0.212, 50.0),
                ("2026-06-11", 0.212, 50.0),
                ("2026-09-04", 0.01, 50.0),
                ("2026-09-11", 0.01, 50.0),
            ],
        )

    # One sale that closed a position in two fills: the whole shares and the
    # fractional remainder. Fidelity prints the execution price; Snowball
    # divides the cash, already rounded to the cent, by the shares.
    _NVDA_FIDELITY_SELLS = (
        "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),"
        "Commission ($),Fees ($),Amount ($)\n"
        "08/29/2024,Trust,YOU BOUGHT,NVDA,NVIDIA CORPORATION COM,Cash,50.059,121.22,0,0,-6068.15\n"
        "04/08/2025,Trust,YOU SOLD,NVDA,NVIDIA CORPORATION COM,Cash,-0.059,103.19,0,0,6.09\n"
        "04/08/2025,Trust,YOU SOLD,NVDA,NVIDIA CORPORATION COM,Cash,-45,103.19,0,0.13,4643.23\n"
    )
    _NVDA_SNOWBALL_SELLS = (
        "Event,Date,Symbol,Price,Quantity,Currency,FeeTax,Exchange,FeeCurrency,DoNotAdjustCash,Note\n"
        "BUY,8/29/2024 0:00,NVDA,121.2212,50.059,USD,0,NASDAQ,,FALSE,Buy_NVIDIA CORP\n"
        "SELL,4/8/2025 0:00,NVDA,103.1828889,45,USD,0,NASDAQ,,FALSE,YOU SOLD NVIDIA CORPORATION COM\n"
        "SELL,4/8/2025 0:00,NVDA,103.220339,0.059,USD,0,NASDAQ,,FALSE,YOU SOLD NVIDIA CORPORATION COM\n"
    )

    def _sell_ledger(self, profile_id, ticker):
        return [
            (row["transaction_date"], row["shares"], round(row["price_per_share"], 2))
            for row in self._rows(
                "SELECT transaction_date, shares, price_per_share FROM transactions "
                "WHERE profile_id = ? AND ticker = ? AND transaction_type = 'SELL' "
                "ORDER BY transaction_date, shares, id",
                (profile_id, ticker),
            )
        ]

    def test_layered_fidelity_then_snowball_dedupes_a_fractional_sell(self):
        """A cent of cash is a large price gap on a fraction of a share.

        Reported on NVDA: 0.059 shares sold for $6.09 is $103.19 in Fidelity
        and $103.22 in Snowball (6.09 / 0.059). The 45-share fill of the same
        sale was already recognised, because dividing by 45 shrinks the same
        rounding to under a cent; the fractional fill was added a second time.
        """
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (59, 'Trust', 'fidelity', 0, 0)"
        )
        fidelity_sells = [("2025-04-08", 0.059, 103.19), ("2025-04-08", 45.0, 103.19)]

        first = self._post_layered_import(
            59, "fidelity_transactions", "History.csv", self._NVDA_FIDELITY_SELLS
        )
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(self._sell_ledger(59, "NVDA"), fidelity_sells)

        second = self._post_layered_import(
            59, "snowball", "NVDA_Snowball_Export.csv", self._NVDA_SNOWBALL_SELLS
        )
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(second.get_json()["inserted_sells"], 0)
        self.assertEqual(second.get_json()["inserted_buys"], 0)
        self.assertEqual(self._sell_ledger(59, "NVDA"), fidelity_sells)

    def test_layered_snowball_then_fidelity_dedupes_a_fractional_sell(self):
        """The same overlap, imported in the other order."""
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (60, 'Trust', 'fidelity', 0, 0)"
        )
        snowball_sells = [("2025-04-08", 0.059, 103.22), ("2025-04-08", 45.0, 103.18)]

        first = self._post_layered_import(
            60, "snowball", "NVDA_Snowball_Export.csv", self._NVDA_SNOWBALL_SELLS
        )
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(self._sell_ledger(60, "NVDA"), snowball_sells)

        second = self._post_layered_import(
            60, "fidelity_transactions", "History.csv", self._NVDA_FIDELITY_SELLS
        )
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(second.get_json()["inserted_sells"], 0)
        self.assertEqual(self._sell_ledger(60, "NVDA"), snowball_sells)

    def test_fractional_fill_dedupe_keeps_fills_that_are_really_separate(self):
        """Cent rounding explains a few cents of price, not a different fill.

        Two ways a second fractional row is its own trade: its price is
        further off than a cent of cash can account for, or the file itself
        lists it beside the fill it resembles.
        """
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (61, 'Trust', 'fidelity', 0, 0)"
        )
        fidelity = (
            "Run Date,Account,Action,Symbol,Description,Type,Quantity,Price ($),"
            "Commission ($),Fees ($),Amount ($)\n"
            "08/29/2024,Trust,YOU BOUGHT,NVDA,NVIDIA CORPORATION COM,Cash,50,121.22,0,0,-6061.00\n"
            "04/08/2025,Trust,YOU SOLD,NVDA,NVIDIA CORPORATION COM,Cash,-0.059,103.19,0,0,6.09\n"
            "04/09/2025,Trust,YOU SOLD,NVDA,NVIDIA CORPORATION COM,Cash,-0.059,103.19,0,0,6.09\n"
            "04/09/2025,Trust,YOU SOLD,NVDA,NVIDIA CORPORATION COM,Cash,-0.059,103.22,0,0,6.09\n"
        )
        snowball = (
            "Event,Symbol,Date,Quantity,Price,Note\n"
            # $1.31 a share on 0.059 shares is 8 cents of cash: another fill.
            "SELL,NVDA,2025-04-08,0.059,104.50,YOU SOLD NVIDIA CORPORATION COM\n"
        )

        first = self._post_layered_import(61, "fidelity_transactions", "History.csv", fidelity)
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        # Both 04-09 fills are in one file, so both are real.
        self.assertEqual(first.get_json()["inserted_sells"], 3)

        second = self._post_layered_import(61, "snowball", "snowball.csv", snowball)
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(second.get_json()["inserted_sells"], 1)

        # Re-importing the broker file adds nothing.
        third = self._post_layered_import(61, "fidelity_transactions", "History.csv", fidelity)
        self.assertEqual(third.status_code, 200, third.get_data(as_text=True))
        self.assertEqual(third.get_json()["inserted_sells"], 0)
        self.assertEqual(
            self._sell_ledger(61, "NVDA"),
            [
                ("2025-04-08", 0.059, 103.19),
                ("2025-04-08", 0.059, 104.5),
                ("2025-04-09", 0.059, 103.19),
                ("2025-04-09", 0.059, 103.22),
            ],
        )

    def test_generic_transactions_template_download_contains_expected_sheets_and_headers(self):
        import io
        import openpyxl

        response = self.client.get("/api/template/generic-transactions-download")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "generic_transactions_template.xlsx",
            response.headers.get("Content-Disposition", ""),
        )
        try:
            wb = openpyxl.load_workbook(io.BytesIO(response.data), read_only=True, data_only=True)
            try:
                self.assertEqual(wb.sheetnames, ["Transactions", "Instructions"])
                headers = [cell.value for cell in next(wb["Transactions"].iter_rows(max_row=1))]
            finally:
                wb.close()
        finally:
            response.close()
        self.assertEqual(
            headers,
            [
                "Date", "Ex Date", "Coverage Start", "Coverage End", "Type",
                "Ticker", "Shares", "Price Per Share", "Fees", "Amount", "Split Ratio",
                "Notes",
            ],
        )

    def test_layered_broker_then_snowball_then_broker_does_not_double_count(self):
        """Positions → Snowball txns → broker txns must not double-count the same
        real-world buys and dividends when the two feeds disagree on small details
        (price rounding, dividend pay vs. settlement date)."""
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (30, 'My Schwab', 'schwab', 0, 0)"
        )

        orig_income = app_module.populate_income_tracking
        orig_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            def post(fmt, filename, content):
                return self.client.post(
                    "/api/import/transactions?profile_id=30",
                    data={"format": fmt, "file": (io.BytesIO(content.encode()), filename)},
                    content_type="multipart/form-data",
                )

            # 1. Broker positions: 10 shares ABC, $200 cost basis.
            self.assertEqual(post(
                "schwab", "positions.csv",
                '"Positions for account"\n\n'
                "Symbol,Description,Qty (Quantity),Price,Cost Basis,Mkt Val (Market Value)\n"
                "ABC,ABC Corp,10,$25.00,$200.00,$250.00\n",
            ).status_code, 200)

            # 2. Snowball transactions: the buy at $20.00 and a $5 dividend on 03-10.
            self.assertEqual(post(
                "snowball", "snowball.csv",
                "Event,Symbol,Date,Quantity,Price,Note\n"
                "BUY,ABC,2025-01-15,10,20.00,initial buy\n"
                "DIVIDEND,ABC,2025-03-10,5,,quarterly div\n",
            ).status_code, 200)

            # 3. Broker transactions: SAME buy at a half-cent-different price and the
            #    SAME dividend stamped two days later (pay vs. settlement date).
            self.assertEqual(post(
                "schwab_transactions", "txns.csv",
                "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount\n"
                "01/15/2025,Buy,ABC,ABC Corp,10,$20.005,$0.00,-$200.05\n"
                "03/12/2025,Cash Dividend,ABC,ABC Corp,,,,$5.00\n",
            ).status_code, 200)
        finally:
            app_module.populate_income_tracking = orig_income
            app_module._snapshot_nav_after_profile_update = orig_snapshot

        conn = self._get_connection()
        try:
            buy_shares = conn.execute(
                "SELECT COALESCE(SUM(shares), 0) FROM transactions "
                "WHERE profile_id = 30 AND transaction_type = 'BUY'"
            ).fetchone()[0]
            div_total = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM dividend_payments WHERE profile_id = 30"
            ).fetchone()[0]
            holding = conn.execute(
                "SELECT quantity, total_divs_received FROM all_account_info "
                "WHERE ticker = 'ABC' AND profile_id = 30"
            ).fetchone()
        finally:
            conn.close()

        # Both feeds describe the same single buy and single dividend, so the
        # ledger and totals must reflect 10 shares bought and $5 received — not 20/$10.
        self.assertAlmostEqual(buy_shares, 10.0, places=4)
        self.assertAlmostEqual(div_total, 5.0, places=2)
        self.assertAlmostEqual(holding["quantity"], 10.0, places=4)
        self.assertAlmostEqual(holding["total_divs_received"], 5.0, places=2)

    def test_interactive_brokers_positions_use_statement_date_as_tracking_anchor(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (31, 'Interactive Brokers', 'interactive_brokers', 0, 0)"
        )
        content = (
            "Statement,Header,Field Name,Field Value\n"
            "Statement,Data,BrokerName,Interactive Brokers LLC\n"
            "Statement,Data,Title,Activity Statement\n"
            'Statement,Data,Period,"July 1, 2026 - July 31, 2026"\n'
            "Account Information,Header,Field Name,Field Value\n"
            "Account Information,Data,Account,U0000000\n"
            "Open Positions,Header,DataDiscriminator,Asset Category,Currency,Symbol,Quantity,Mult,Cost Price,Cost Basis,Close Price,Value,Unrealized P/L,Code\n"
            "Open Positions,Data,Summary,Stocks,USD,BST,125,1,30.0164,3752.05,49.67,6208.75,2456.70,\n"
        )

        original_holdings = app_module.populate_holdings
        original_dividends = app_module.populate_dividends
        original_income = app_module.populate_income_tracking
        original_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_holdings = lambda profile_id: None
        app_module.populate_dividends = lambda profile_id: None
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            response = self.client.post(
                "/api/import/transactions?profile_id=31",
                data={
                    "format": "interactive_brokers",
                    "nav_date": "2026-07-31",
                    "file": (io.BytesIO(content.encode()), "positions.csv"),
                },
                content_type="multipart/form-data",
            )
        finally:
            app_module.populate_holdings = original_holdings
            app_module.populate_dividends = original_dividends
            app_module.populate_income_tracking = original_income
            app_module._snapshot_nav_after_profile_update = original_snapshot

        self.assertEqual(response.status_code, 200)
        conn = self._get_connection()
        try:
            holding = conn.execute(
                "SELECT import_date FROM all_account_info "
                "WHERE profile_id = 31 AND ticker = 'BST'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(holding["import_date"], "2026-07-31")

    def test_interactive_brokers_keeps_same_amount_dividends_on_nearby_dates(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (32, 'Interactive Brokers', 'interactive_brokers', 0, 1)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, quantity, price_paid, purchase_value, current_value)
               VALUES ('WEEK', 32, 10, 20, 200, 210)"""
        )
        content = (
            "Statement,Header,Field Name,Field Value\n"
            "Statement,Data,Title,Transaction History\n"
            "Transaction History,Header,Date,Account,Description,Transaction Type,Symbol,Quantity,Price,Price Currency,Gross Amount,Commission,Net Amount\n"
            "Transaction History,Data,2026-08-03,U0000000,WEEK Cash Dividend,Dividend,WEEK,-,-,USD,10.00,-,10.00\n"
            "Transaction History,Data,2026-08-06,U0000000,WEEK Cash Dividend,Dividend,WEEK,-,-,USD,10.00,-,10.00\n"
        )

        original_income = app_module.populate_income_tracking
        original_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            def post():
                return self.client.post(
                    "/api/import/transactions?profile_id=32",
                    data={
                        "format": "interactive_brokers_transactions",
                        "file": (io.BytesIO(content.encode()), "ib-transactions.csv"),
                    },
                    content_type="multipart/form-data",
                )

            first = post()
            second = post()
        finally:
            app_module.populate_income_tracking = original_income
            app_module._snapshot_nav_after_profile_update = original_snapshot

        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(first.get_json()["dividends_applied"], 2)
        self.assertEqual(second.get_json()["duplicates_skipped"], 2)
        conn = self._get_connection()
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS rows, SUM(amount) AS amount "
                "FROM dividend_payments WHERE profile_id = 32 AND ticker = 'WEEK'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row["rows"], 2)
        self.assertEqual(row["amount"], 20.0)

    def test_interactive_brokers_rolls_month_end_positions_through_later_trades(self):
        import io

        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (33, 'Interactive Brokers', 'interactive_brokers', 0, 1)"
        )
        self._execute(
            """INSERT INTO all_account_info
               (ticker, profile_id, quantity, base_quantity, price_paid,
                purchase_value, original_price_paid, original_purchase_value,
                broker_price_paid, broker_purchase_value, import_date,
                current_price, current_value)
               VALUES ('SNAP', 33, 100, 100, 10, 1000, 10, 1000,
                       10, 1000, '2026-07-31', 15, 1500)"""
        )
        content = (
            "Statement,Header,Field Name,Field Value\n"
            "Statement,Data,Title,Transaction History\n"
            "Transaction History,Header,Date,Account,Description,Transaction Type,Symbol,Quantity,Price,Price Currency,Gross Amount,Commission,Net Amount\n"
            "Transaction History,Data,2026-07-15,U0000000,Older buy,Buy,SNAP,20,9,USD,-180,0,-180\n"
            "Transaction History,Data,2026-08-03,U0000000,Later buy,Buy,SNAP,10,12,USD,-120,0,-120\n"
            "Transaction History,Data,2026-08-06,U0000000,Later sale,Sell,SNAP,-5,13,USD,65,0,65\n"
            "Transaction History,Data,2026-08-05,U0000000,New position,Buy,NEW,4,20,USD,-80,0,-80\n"
        )

        original_income = app_module.populate_income_tracking
        original_snapshot = app_module._snapshot_nav_after_profile_update
        app_module.populate_income_tracking = lambda profile_id: None
        app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
        try:
            def post():
                return self.client.post(
                    "/api/import/transactions?profile_id=33",
                    data={
                        "format": "interactive_brokers_transactions",
                        "file": (io.BytesIO(content.encode()), "ib-transactions.csv"),
                    },
                    content_type="multipart/form-data",
                )

            first = post()
            second = post()
        finally:
            app_module.populate_income_tracking = original_income
            app_module._snapshot_nav_after_profile_update = original_snapshot

        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertEqual(second.status_code, 200, second.get_data(as_text=True))
        self.assertEqual(first.get_json()["snapshot_roll_forward"], {
            "positions_updated": 1,
            "positions_created": 1,
            "trades_applied": 3,
        })
        self.assertEqual(second.get_json()["snapshot_roll_forward"]["trades_applied"], 0)
        conn = self._get_connection()
        try:
            snap = conn.execute(
                "SELECT quantity, base_quantity, purchase_value, import_date "
                "FROM all_account_info WHERE profile_id = 33 AND ticker = 'SNAP'"
            ).fetchone()
            new = conn.execute(
                "SELECT quantity, purchase_value, purchase_date, import_date "
                "FROM all_account_info WHERE profile_id = 33 AND ticker = 'NEW'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(snap["quantity"], 105.0)
        self.assertEqual(snap["base_quantity"], 105.0)
        self.assertAlmostEqual(snap["purchase_value"], 1069.09, places=2)
        self.assertEqual(snap["import_date"], "2026-08-06")
        self.assertEqual(new["quantity"], 4.0)
        self.assertEqual(new["purchase_value"], 80.0)
        self.assertEqual(new["purchase_date"], "2026-08-05")
        self.assertEqual(new["import_date"], "2026-08-05")

    def test_shear_group_positions_filter_to_selected_account(self):
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner) "
            "VALUES (23, 'Shear_Jpresser', 'shear_group', 0)"
        )
        parsed = {
            "positions": [],
            "format_type": "positions",
            "source_format": "shear_group",
            "summary": {"holdings": 2, "cash": 15, "account_count": 2, "account_value": 315},
            "_cash_by_account": {
                "PRESSER JAMES, 45514950": 10,
                "PRESSER CYNTHIA, 27287326": 5,
            },
            "_raw_positions": [
                {
                    "ticker": "AAA",
                    "description": "AAA Inc",
                    "quantity": 2,
                    "cost_per_share": 40,
                    "current_price": 50,
                    "purchase_value": 80,
                    "current_value": 100,
                    "gain_or_loss": 20,
                    "_account_label": "PRESSER JAMES, 45514950",
                    "_account_name": "PRESSER JAMES",
                    "_account_number": "45514950",
                },
                {
                    "ticker": "BBB",
                    "description": "BBB Inc",
                    "quantity": 4,
                    "cost_per_share": 45,
                    "current_price": 50,
                    "purchase_value": 180,
                    "current_value": 200,
                    "gain_or_loss": 20,
                    "_account_label": "PRESSER CYNTHIA, 27287326",
                    "_account_name": "PRESSER CYNTHIA",
                    "_account_number": "27287326",
                },
            ],
        }

        filtered = app_module._filter_shear_group_result_for_profile(parsed, 23)

        self.assertEqual([pos["ticker"] for pos in filtered["positions"]], ["AAA"])
        self.assertEqual(filtered["summary"]["cash"], 10)
        self.assertEqual(filtered["summary"]["account_count"], 1)
        self.assertEqual(filtered["summary"]["account_value"], 110)
        self.assertEqual(
            filtered["account_match"]["matched_accounts"],
            ["PRESSER JAMES, 45514950"],
        )
        self.assertNotIn("_account_name", filtered["positions"][0])

    def test_position_managed_nav_history_trims_partial_transaction_backfill(self):
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (23, 'Shear_Jpresser', 'shear_group', 0, 1)"
        )
        rows = [
            {"nav_date": "2026-05-21", "total_value": 78282.99},
            {"nav_date": "2026-05-22", "total_value": 78457.52},
            {"nav_date": "2026-05-26", "total_value": 493397.52},
        ]
        conn = self._get_connection()
        try:
            trimmed = app_module._trim_incompatible_position_nav_history(rows, 23, conn)
        finally:
            conn.close()

        self.assertEqual(trimmed, rows[-1:])

    def test_position_managed_nav_history_keeps_stable_daily_snapshots(self):
        self._execute(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, positions_managed) "
            "VALUES (6, 'Pressj04', 'schwab', 1, 1)"
        )
        rows = [
            {"nav_date": "2026-05-19", "total_value": 185483.93},
            {"nav_date": "2026-05-20", "total_value": 186784.15},
            {"nav_date": "2026-05-21", "total_value": 188092.28},
            {"nav_date": "2026-05-26", "total_value": 190297.55},
        ]
        conn = self._get_connection()
        try:
            trimmed = app_module._trim_incompatible_position_nav_history(rows, 6, conn)
        finally:
            conn.close()

        self.assertEqual(trimmed, rows)

    def test_owner_transaction_list_includes_owner_member_accounts_with_source_notes(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'Schwab IRA', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Outside Account', 0)")
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-01', 1, 10, 0, 'owner note')"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 2, 'BUY', '2026-01-02', 2, 11, 0, 'member note')"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 3, 'BUY', '2026-01-03', 3, 12, 0, 'excluded note')"
        )

        res = self.client.get("/api/holdings/ABC/transactions?profile_id=1")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual([row["profile_id"] for row in data], [1, 2])
        self.assertEqual(data[0]["notes"], "Account: Owner; owner note")
        self.assertEqual(data[0]["raw_notes"], "owner note")
        self.assertEqual(data[1]["notes"], "Account: Schwab IRA; member note")
        self.assertEqual(data[1]["source_account_name"], "Schwab IRA")

    def test_ticker_transaction_list_can_include_dividend_events(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Fidelity Test', 0)")
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid) "
            "VALUES ('ABC', 20, 1, 10)"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 20, 'BUY', '2026-01-01', 2, 10, 0, 'buy')"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('ABC', 20, '2026-01-15', 3.25, 'portfolio_export', 'cash dividend')"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 20, 'SELL', '2026-02-01', 1, 12, 0, 'sell')"
        )

        default_data = self.client.get(
            "/api/holdings/ABC/transactions?profile_id=20"
        ).get_json()
        history_data = self.client.get(
            "/api/holdings/ABC/transactions?profile_id=20&include_dividends=true"
        ).get_json()

        self.assertEqual(
            [row["transaction_type"] for row in default_data],
            ["BUY", "SELL"],
        )
        self.assertEqual(
            [row["transaction_type"] for row in history_data],
            ["BUY", "DIVIDEND", "SELL"],
        )
        dividend = history_data[1]
        self.assertEqual(dividend["dividend_amount"], 3.25)
        self.assertTrue(str(dividend["id"]).startswith("dividend-"))
        self.assertIsNone(dividend["position_after"])

    def test_full_transaction_history_includes_closed_tickers_and_actual_dividends(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Fidelity Test', 0)")
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid) "
            "VALUES ('OPEN', 20, 1, 10)"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('OPEN', 20, 'BUY', '2026-01-01', 1, 10, 0, 'open buy')"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('CLOSED', 20, 'BUY', '2025-01-01', 2, 8, 0, 'closed buy')"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('CLOSED', 20, 'SELL', '2025-02-01', 2, 9, 0, 'closed sell')"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('CLOSED', 20, '2025-01-15', 1.5, 'portfolio_export', 'closed dividend')"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('OPEN', 20, '2026-02-15', 99, 'refresh_estimate', 'projection only')"
        )

        res = self.client.get("/api/transactions/history?profile_id=20")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["summary"]["transactions"], 4)
        self.assertEqual(data["summary"]["buys"], 2)
        self.assertEqual(data["summary"]["sells"], 1)
        self.assertEqual(data["summary"]["dividends"], 1)
        self.assertEqual(data["summary"]["closed_position_events"], 3)
        self.assertEqual(data["summary"]["tickers"], 2)
        closed_rows = [row for row in data["events"] if row["ticker"] == "CLOSED"]
        self.assertEqual(len(closed_rows), 3)
        self.assertTrue(all(row["closed_position"] for row in closed_rows))
        self.assertTrue(all(row["source_account_name"] == "Fidelity Test" for row in data["events"]))
        self.assertFalse(any(row.get("source") == "refresh_estimate" for row in data["events"]))

    def test_owner_target_reference_shows_included_subaccount_targets(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'Schwab IRA', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Fidelity Taxable', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (4, 'Excluded Account', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (5, 'Zero Target Account', 1)")
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, current_value) "
            "VALUES ('AAA', 2, 1, 100)"
        )
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, current_value) "
            "VALUES ('BBB', 3, 1, 300)"
        )
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, current_value) "
            "VALUES ('ZZZ', 4, 1, 900)"
        )
        self._execute(
            "INSERT INTO categories (name, target_pct, profile_id, sort_order) "
            "VALUES ('Anchors', 40, 2, 1)"
        )
        self._execute(
            "INSERT INTO categories (name, target_pct, profile_id, sort_order) "
            "VALUES ('Boosters', 60, 2, 2)"
        )
        self._execute(
            "INSERT INTO categories (name, target_pct, profile_id, sort_order) "
            "VALUES ('Anchors', 20, 3, 1)"
        )
        self._execute(
            "INSERT INTO categories (name, target_pct, profile_id, sort_order) "
            "VALUES ('Growth', 80, 3, 2)"
        )
        self._execute(
            "INSERT INTO categories (name, target_pct, profile_id, sort_order) "
            "VALUES ('Anchors', 99, 4, 1)"
        )
        self._execute(
            "INSERT INTO categories (name, target_pct, profile_id, sort_order) "
            "VALUES ('Anchors', 0, 5, 1)"
        )

        res = self.client.get("/api/categories/owner-target-reference?profile_id=1")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["is_owner"])
        self.assertEqual([profile["id"] for profile in data["profiles"]], [2, 3, 5])
        zero_target_profile = next(profile for profile in data["profiles"] if profile["id"] == 5)
        self.assertFalse(zero_target_profile["has_targets"])
        rows = {row["category"]: row for row in data["rows"]}
        self.assertEqual(rows["Anchors"]["targets"], {"2": 40.0, "3": 20.0, "5": 0.0})
        self.assertAlmostEqual(rows["Anchors"]["weighted_guide_pct"], 25.0, places=6)
        self.assertAlmostEqual(rows["Boosters"]["weighted_guide_pct"], 15.0, places=6)
        self.assertEqual(rows["Boosters"]["missing_profile_ids"], [3, 5])
        self.assertAlmostEqual(rows["Growth"]["weighted_guide_pct"], 60.0, places=6)
        self.assertAlmostEqual(data["weighted_total_pct"], 100.0, places=6)

    def test_holdings_uses_dividend_payment_history_as_total_dividend_floor(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Etrade Trading', 0)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, "
            "current_price, current_value, gain_or_loss, total_divs_received, ytd_divs, "
            "estim_payment_per_year, approx_monthly_income, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
            "VALUES ('ABC', 20, 'ABC High Income', 10, 10, 100, 9, 90, -10, 0, 0, 24, 2, 'N', 0, 0)"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('ABC', 20, '2026-01-15', 12, 'import', '')"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('ABC', 20, '2026-06-01', 8, 'import', '')"
        )

        res = self.client.get("/api/holdings?profile_id=20")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(len(data), 1)
        row = data[0]
        self.assertEqual(row["total_divs_received"], 20.0)
        self.assertAlmostEqual(row["paid_for_itself"], 0.2, places=6)

    def test_holdings_total_return_ignores_stale_transfer_out_loss(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Penny Stocks', 0)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date, "
            "current_price, current_value, gain_or_loss, realized_gains, total_divs_received, "
            "estim_payment_per_year, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
            "VALUES ('PENNY', 20, 'Penny Stock', 10000, 0.01, 100, '2024-01-01', "
            "0.0001, 1, -99, -25, 0, 0, 'N', 0, 0)"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
            "VALUES ('PENNY', 20, 'BUY', '2024-01-01', 10000, 0.01, 0, '', NULL)"
        )
        # Legacy transaction imports could leave a fake realized loss on a
        # transfer-out even though no sale occurred.
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
            "VALUES ('PENNY', 20, 'SELL', '2024-02-01', 2500, 0, 0, "
            "'[Transfer out] TRANSFER OF SECURITY', -25)"
        )

        res = self.client.get("/api/holdings?profile_id=20")

        self.assertEqual(res.status_code, 200)
        row = res.get_json()[0]
        price_return = row["gain_or_loss"] / row["purchase_value"]
        total_return = (
            row["gain_or_loss"]
            + row["total_return_divs_component"]
            + row["total_return_realized_component"]
        ) / row["total_return_basis"]
        self.assertEqual(row["total_return_realized_component"], 0.0)
        self.assertAlmostEqual(total_return, price_return, places=8)

    def test_holdings_realized_all_time_keeps_sales_from_before_a_rebuy(self):
        # Sold out of REBUY in 2025 at a loss, bought it back in June 2026. The
        # lot-scoped component belongs to the current position only; the
        # all-time figure is Snowball's, which counts every sale of the ticker.
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Rebuy Acct', 0)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date, "
            "current_price, current_value, gain_or_loss, total_divs_received, "
            "estim_payment_per_year, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
            "VALUES ('REBUY', 20, 'Rebuy Fund', 10, 9, 90, '2026-06-29', 10, 100, 10, 0, 0, 'N', 0, 0)"
        )
        txns = [
            ("BUY", "2025-01-01", 100, 10, "", None),
            ("SELL", "2025-09-01", 100, 8, "", -200.0),
            ("BUY", "2026-06-29", 10, 9, "", None),
            ("SELL", "2026-07-15", 2, 11, "", 4.0),
            # Neither of these is a realized result: a transfer is not a sale,
            # and a NULL gain means the cost could not be established.
            ("SELL", "2026-07-16", 1, 0, "[Transfer out] TRANSFER", -99.0),
            ("SELL", "2026-07-17", 1, 11, "", None),
        ]
        for txn_type, date, shares, price, notes, gain in txns:
            self._execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
                "VALUES ('REBUY', 20, ?, ?, ?, ?, 0, ?, ?)",
                (txn_type, date, shares, price, notes, gain),
            )

        res = self.client.get("/api/holdings?profile_id=20")

        self.assertEqual(res.status_code, 200)
        row = res.get_json()[0]
        self.assertEqual(row["total_return_realized_component"], 4.0)
        self.assertEqual(row["realized_all_time"], -196.0)

    def test_realized_all_time_counts_a_sale_in_an_account_that_sold_out(self):
        # Asked for several accounts at once, the all-time query adds every
        # one's sales, including an account that has sold out of the ticker.
        # The lot-scoped query joins on the live holding row, so it cannot see
        # those sales. (The holdings list adds accounts one at a time instead.)
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Still Holds', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (21, 'Sold Out', 0)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date) "
            "VALUES ('SPLIT', 20, 'Split Fund', 5, 10, 50, '2026-01-01')"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
            "VALUES ('SPLIT', 21, 'SELL', '2026-03-01', 5, 12, 0, '', 50.0)"
        )
        conn = self._get_connection()
        try:
            lot_scoped = app_module._realized_gains_by_ticker(conn, [20, 21])
            all_time = app_module._realized_gains_by_ticker(conn, [20, 21], all_time=True)
        finally:
            conn.close()

        self.assertEqual(lot_scoped.get("SPLIT", 0.0), 0.0)
        self.assertEqual(all_time["SPLIT"], 50.0)

    def _seed_owner_with_a_member_that_sold_out(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Still Holds', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (21, 'Sold Out', 1)")
        for profile_id in (1, 20):
            self._execute(
                "INSERT INTO all_account_info "
                "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date) "
                "VALUES ('SPLIT', ?, 'Split Fund', 5, 10, 50, '2026-01-01')",
                (profile_id,),
            )
        for profile_id, gain in ((20, 7.0), (21, 50.0)):
            self._execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
                "VALUES ('SPLIT', ?, 'SELL', '2026-03-01', 5, 12, 0, '', ?)",
                (profile_id, gain),
            )

    def test_owner_all_time_realized_names_the_account_behind_each_part(self):
        # Owner's figure is the account that holds the ticker, so the two pages
        # agree. A sale made in an account that has since sold out is left out
        # of it, since that account's own page no longer lists the ticker; the
        # split is what keeps that sale visible from Owner.
        self._seed_owner_with_a_member_that_sold_out()

        owner = self.client.get("/api/holdings?profile_id=1")
        member = self.client.get("/api/holdings?profile_id=20")

        self.assertEqual(owner.status_code, 200, owner.get_data(as_text=True))
        row = owner.get_json()[0]
        self.assertEqual(row["realized_all_time"], 7.0)
        self.assertEqual(
            row["realized_all_time_accounts"],
            [
                {"profile_id": 20, "account": "Still Holds", "realized": 7.0, "holds": True},
                {"profile_id": 21, "account": "Sold Out", "realized": 50.0, "holds": False},
            ],
        )
        self.assertEqual(
            sum(part["realized"] for part in row["realized_all_time_accounts"] if part["holds"]),
            row["realized_all_time"],
        )
        # A single account has nothing to split.
        member_row = member.get_json()[0]
        self.assertEqual(member_row["realized_all_time"], 7.0)
        self.assertNotIn("realized_all_time_accounts", member_row)

    def test_owner_quantity_accounts_names_each_portfolio_behind_the_total(self):
        # Owner stores a rolled-up quantity. The dashboard needs the member
        # split so a hover can show where those shares sit — without making
        # the user open each portfolio.
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'IRA', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (21, 'Taxable', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (22, 'Outside', 0)")
        for profile_id, qty in ((1, 15.0), (20, 10.0), (21, 5.0), (22, 99.0)):
            self._execute(
                "INSERT INTO all_account_info "
                "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date) "
                "VALUES ('QQQI', ?, 'Nasdaq Income', ?, 10, ?, '2026-01-01')",
                (profile_id, qty, qty * 10),
            )

        owner = self.client.get("/api/holdings?profile_id=1")
        member = self.client.get("/api/holdings?profile_id=20")

        self.assertEqual(owner.status_code, 200, owner.get_data(as_text=True))
        row = owner.get_json()[0]
        self.assertEqual(row["quantity"], 15.0)
        self.assertEqual(
            row["quantity_accounts"],
            [
                {"profile_id": 20, "account": "IRA", "quantity": 10.0},
                {"profile_id": 21, "account": "Taxable", "quantity": 5.0},
            ],
        )
        self.assertEqual(
            sum(part["quantity"] for part in row["quantity_accounts"]),
            row["quantity"],
        )
        # A single account has nothing to split.
        member_row = member.get_json()[0]
        self.assertEqual(member_row["quantity"], 10.0)
        self.assertNotIn("quantity_accounts", member_row)

    def test_hand_edits_to_a_member_refresh_the_owner_rollup(self):
        # Owner stores a copy of its members' positions. A trade typed in by
        # hand or a cleared member used to leave that copy as it was, listing
        # shares no account held any more.
        self._seed_owner_with_a_member_that_sold_out()
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (30, 'Outside', 0)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date) "
            "VALUES ('SPLIT', 30, 'Split Fund', 5, 10, 50, '2026-01-01')"
        )
        trade = {
            "transaction_type": "BUY",
            "transaction_date": "2026-04-01",
            "shares": 1,
            "price_per_share": 12,
        }
        orig_backup = app_module._create_import_backup
        app_module._create_import_backup = lambda pid: None
        try:
            with patch.object(app_module, "_auto_reconcile_owner") as reconcile:
                outside = self.client.post(
                    "/api/holdings/SPLIT/transactions?profile_id=30", json=trade
                )
                self.assertEqual(outside.status_code, 201, outside.get_data(as_text=True))
                reconcile.assert_not_called()

                added = self.client.post(
                    "/api/holdings/SPLIT/transactions?profile_id=20", json=trade
                )
                self.assertEqual(added.status_code, 201, added.get_data(as_text=True))
                self.assertEqual(reconcile.call_count, 1)

                cleared = self.client.post(
                    "/api/profiles/20/clear", json={"confirm_name": "Still Holds"}
                )
                self.assertEqual(cleared.status_code, 200, cleared.get_data(as_text=True))
                self.assertEqual(reconcile.call_count, 2)
        finally:
            app_module._create_import_backup = orig_backup

    # The money columns of a combined holdings row. Each has to equal what the
    # accounts in the view show for the ticker, added up.
    _ACCOUNT_SUMMED_FIELDS = (
        "purchase_value", "gain_or_loss", "total_divs_received", "ytd_divs",
        "current_month_income", "total_return_basis",
        "total_return_divs_component", "total_return_realized_component",
        "realized_all_time",
    )

    def _holding_row(self, query, ticker):
        res = self.client.get(f"/api/holdings?{query}")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        return {row["ticker"]: row for row in res.get_json()}[ticker]

    def _assert_row_is_the_sum_of_its_accounts(self, combined_query, account_ids, ticker):
        combined = self._holding_row(combined_query, ticker)
        accounts = [self._holding_row(f"profile_id={pid}", ticker) for pid in account_ids]
        for field in self._ACCOUNT_SUMMED_FIELDS:
            self.assertAlmostEqual(
                combined[field] or 0,
                sum(row[field] or 0 for row in accounts),
                places=2,
                msg=field,
            )
        return combined, accounts

    def _seed_owner_ticker_held_in_one_account(
        self, stored_total=100.0, payments=(("2026-04-15", 40.0),),
    ):
        # The account's stored dividend total ($100) is ahead of its payment
        # ledger ($40 since the purchase date), as a positions file that
        # reports lifetime dividends leaves it. Owner's stored copy carries the
        # position but no dividend total. A second member has LONE sales in its
        # history and no position in it.
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Holds It', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (21, 'Does Not Hold It', 1)")
        for profile_id, gain in ((20, 12.0), (21, 500.0)):
            self._execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
                "VALUES ('LONE', ?, 'SELL', '2026-02-01', 5, 12, 0, '', ?)",
                (profile_id, gain),
            )
        for profile_id, total_divs in ((1, None), (20, stored_total)):
            self._execute(
                "INSERT INTO all_account_info "
                "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date, "
                "current_price, current_value, gain_or_loss, total_divs_received, "
                "estim_payment_per_year, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
                "VALUES ('LONE', ?, 'Lone Fund', 10, 10, 100, '2026-03-01', 12, 120, 20, ?, 0, 'N', 0, 0)",
                (profile_id, total_divs),
            )
        for payment_date, amount in payments:
            self._execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                "VALUES ('LONE', 20, ?, ?, 'import', '')",
                (payment_date, amount),
            )

    def test_owner_row_matches_the_only_account_holding_the_ticker(self):
        # Owner took dividends from its own stored row and the ledger, and
        # showed $40 where the one account holding LONE showed its stored $100,
        # so Total profit differed for a ticker a single account owned.
        self._seed_owner_ticker_held_in_one_account()

        owner, (account,) = self._assert_row_is_the_sum_of_its_accounts("profile_id=1", [20], "LONE")

        self.assertEqual(account["total_divs_received"], 100.0)
        self.assertEqual(owner["total_divs_received"], 100.0)
        self.assertEqual(owner["gain_or_loss"] + owner["total_return_divs_component"], 120.0)
        self.assertEqual(owner["paid_for_itself"], account["paid_for_itself"])
        # The other member's $500 of LONE sales used to land on Owner's row,
        # $512 against the $12 the account holding LONE shows.
        self.assertEqual(account["realized_all_time"], 12.0)
        self.assertEqual(owner["realized_all_time"], 12.0)
        self.assertEqual(
            [(part["account"], part["realized"], part["holds"]) for part in owner["realized_all_time_accounts"]],
            [("Holds It", 12.0, True), ("Does Not Hold It", 500.0, False)],
        )

    def test_dividends_from_before_the_purchase_date_stay_out_of_total_profit(self):
        # A transaction import stores every payment the account ever recorded
        # for the ticker: $30 on a lot sold before this one was bought and $40
        # since. Realized P&L and invested cost both start at the purchase
        # date, so Total profit counted $70 of dividends on a position that
        # had been paid $40.
        self._seed_owner_ticker_held_in_one_account(
            stored_total=70.0,
            payments=(("2026-01-15", 30.0), ("2026-04-15", 40.0)),
        )
        # Bought back in March with nothing paid since: its dividends are zero.
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date, "
            "current_price, current_value, gain_or_loss, total_divs_received, "
            "estim_payment_per_year, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
            "VALUES ('BACK', 20, 'Bought Back', 10, 10, 100, '2026-03-01', 10, 100, 0, 25, 0, 'N', 0, 0)"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('BACK', 20, '2026-01-15', 25, 'import', '')"
        )

        account = self._holding_row("profile_id=20", "LONE")
        bought_back = self._holding_row("profile_id=20", "BACK")
        summary = self.client.get("/api/total-return/summary?profile_id=20").get_json()
        owner, _ = self._assert_row_is_the_sum_of_its_accounts("profile_id=1", [20], "LONE")

        self.assertEqual(account["total_divs_received"], 40.0)
        self.assertEqual(account["total_return_divs_component"], 40.0)
        self.assertEqual(account["paid_for_itself"], 0.4)
        self.assertEqual(bought_back["total_divs_received"], 0.0)
        self.assertEqual(bought_back["total_return_divs_component"], 0.0)
        self.assertEqual(owner["total_divs_received"], 40.0)
        self.assertEqual(
            {row["ticker"]: row["total_divs_received"] for row in summary["rows"]},
            {"BACK": 0.0, "LONE": 40.0},
        )

    def test_owner_total_return_summary_matches_the_account_dividends(self):
        self._seed_owner_ticker_held_in_one_account()

        owner = self.client.get("/api/total-return/summary?profile_id=1")
        account = self.client.get("/api/total-return/summary?profile_id=20")

        self.assertEqual(owner.status_code, 200, owner.get_data(as_text=True))
        self.assertEqual(account.get_json()["rows"][0]["total_divs_received"], 100.0)
        self.assertEqual(owner.get_json()["rows"][0]["total_divs_received"], 100.0)
        self.assertEqual(
            owner.get_json()["rows"][0]["total_return_dollar"],
            account.get_json()["rows"][0]["total_return_dollar"],
        )

    def test_aggregate_row_is_the_sum_of_its_accounts(self):
        # Three ways an aggregate used to drift from the accounts it adds up:
        # one "larger of stored total and ledger" taken on the combined
        # dividends instead of per account; cost basis rebuilt as quantity x
        # average price instead of the stored totals; and, once the Owner
        # spreadsheet import had been used, Owner's own stored dividend total
        # borrowed by an aggregate Owner is not part of.
        conn = self._get_connection()
        try:
            for column, column_type in (
                ("withdraw_8pct_cost_annually", "REAL"), ("withdraw_8pct_per_month", "REAL"),
                ("cash_not_reinvested", "REAL"), ("shares_bought_in_year", "REAL"),
                ("shares_in_month", "REAL"), ("nav_erosion_scope", "TEXT"),
                ("nav_benchmark_override", "TEXT"),
            ):
                conn.execute(f"ALTER TABLE all_account_info ADD COLUMN {column} {column_type}")
            conn.commit()
        finally:
            conn.close()
        self._execute("INSERT INTO settings (key, value) VALUES ('owner_import_used', 'true')")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'Ledger Ahead', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Stored Ahead', 0)")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 2)")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 3)")
        holdings = [
            # profile, quantity, price paid, stored cost, current value, stored dividends
            (1, 99, 10, 990, 990, 999.0),
            # Stored cost of $105 is not 10 shares x $10.
            (2, 10, 10, 105, 130, 50.0),
            (3, 20, 10, 200, 260, 90.0),
        ]
        for profile_id, quantity, price, cost, value, total_divs in holdings:
            self._execute(
                "INSERT INTO all_account_info "
                "(ticker, profile_id, description, quantity, price_paid, purchase_value, purchase_date, "
                "current_price, current_value, gain_or_loss, total_divs_received, "
                "estim_payment_per_year, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
                "VALUES ('PAIR', ?, 'Pair Fund', ?, ?, ?, '2026-01-01', 13, ?, ?, ?, 0, 'N', 0, 0)",
                (profile_id, quantity, price, cost, value, value - cost, total_divs),
            )
        for profile_id, amount in ((2, 80.0), (3, 10.0)):
            self._execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                "VALUES ('PAIR', ?, '2026-02-15', ?, 'import', '')",
                (profile_id, amount),
            )
        # Account 2 trimmed a larger position, so the cash it put in ($400) is
        # its total-return basis rather than the $105 still held.
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
            "VALUES ('PAIR', 2, 'BUY', '2026-01-02', 40, 10, 0, '', NULL)"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
            "VALUES ('PAIR', 2, 'SELL', '2026-03-02', 30, 11, 0, '', 30.0)"
        )

        combined, _ = self._assert_row_is_the_sum_of_its_accounts("aggregate_id=1", [2, 3], "PAIR")

        self.assertEqual(combined["quantity"], 30)
        self.assertEqual(
            combined["quantity_accounts"],
            [
                {"profile_id": 2, "account": "Ledger Ahead", "quantity": 10.0},
                {"profile_id": 3, "account": "Stored Ahead", "quantity": 20.0},
            ],
        )
        self.assertEqual(combined["purchase_value"], 305.0)
        self.assertEqual(combined["gain_or_loss"], 85.0)
        # $80 (ledger ahead) + $90 (stored ahead), not the larger of $140 and $90.
        self.assertEqual(combined["total_divs_received"], 170.0)
        # $400 + $200, not the larger of $305 and $400.
        self.assertEqual(combined["total_return_basis"], 600.0)
        self.assertEqual(combined["total_return_realized_component"], 30.0)
        self.assertAlmostEqual(combined["paid_for_itself"], 170.0 / 600.0, places=6)

    def test_aggregate_does_not_double_count_owner_source_accounts(self):
        conn = self._get_connection()
        try:
            conn.execute("ALTER TABLE profiles ADD COLUMN owner_active INTEGER DEFAULT 0")
            for column, column_type in (
                ("withdraw_8pct_cost_annually", "REAL"), ("withdraw_8pct_per_month", "REAL"),
                ("cash_not_reinvested", "REAL"), ("shares_bought_in_year", "REAL"),
                ("shares_in_month", "REAL"), ("nav_erosion_scope", "TEXT"),
                ("nav_benchmark_override", "TEXT"),
            ):
                conn.execute(f"ALTER TABLE all_account_info ADD COLUMN {column} {column_type}")
            conn.commit()
        finally:
            conn.close()
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner, owner_active) "
            "VALUES (1, 'Owner', 0, 1)"
        )
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'IRA', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Taxable', 1)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (4, 'Outside', 0)")
        self._execute("INSERT INTO aggregates (id, name) VALUES (1, 'Legacy Combined')")
        for profile_id in (1, 2, 3, 4):
            self._execute(
                "INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, ?)",
                (profile_id,),
            )

        # Owner is the stored rollup copy of profiles 2 and 3. A literal read of
        # all four configured members would report 37 shares instead of 22.
        for profile_id, quantity in ((1, 15), (2, 10), (3, 5), (4, 7)):
            self._execute(
                "INSERT INTO all_account_info "
                "(ticker, profile_id, description, quantity, price_paid, purchase_value, "
                "current_price, current_value, gain_or_loss, total_divs_received, "
                "estim_payment_per_year, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
                "VALUES ('ONCE', ?, 'Count Once Fund', ?, 10, ?, 10, ?, 0, 0, 0, 'N', 0, 0)",
                (profile_id, quantity, quantity * 10, quantity * 10),
            )

        combined = self._holding_row("aggregate_id=1", "ONCE")

        self.assertEqual(combined["quantity"], 22)
        self.assertEqual(combined["current_value"], 220)

    def test_total_return_summary_uses_dividend_payment_history_as_total_dividend_floor(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Etrade Trading', 0)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, "
            "current_price, current_value, gain_or_loss, total_divs_received, ytd_divs, "
            "estim_payment_per_year, approx_monthly_income, reinvest, shares_bought_from_dividend, total_cash_reinvested) "
            "VALUES ('ABC', 20, 'ABC High Income', 10, 10, 100, 9, 90, -10, 0, 0, 24, 2, 'N', 0, 0)"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('ABC', 20, '2026-01-15', 12, 'import', '')"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('ABC', 20, '2026-06-01', 8, 'import', '')"
        )

        res = self.client.get("/api/total-return/summary?profile_id=20")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertAlmostEqual(data["totals"]["total_divs"], 20.0, places=2)
        self.assertAlmostEqual(data["totals"]["total_return_pct"], 10.0, places=2)
        self.assertAlmostEqual(data["rows"][0]["price_return_pct"], -10.0, places=2)
        self.assertAlmostEqual(data["rows"][0]["total_return_pct"], 10.0, places=2)

    def test_aggregate_transaction_list_adds_source_account_to_notes(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'Schwab IRA', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Fidelity Taxable', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (4, 'Outside Account', 0)")
        self._execute("INSERT INTO aggregates (id, name) VALUES (1, 'Combined')")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 2)")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 3)")
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 2, 'BUY', '2026-01-01', 1, 10, 0, '')"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 3, 'BUY', '2026-01-02', 2, 11, 0, 'drip buy')"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('ABC', 4, 'BUY', '2026-01-03', 3, 12, 0, 'excluded note')"
        )

        res = self.client.get("/api/holdings/ABC/transactions?aggregate_id=1")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual([row["profile_id"] for row in data], [2, 3])
        self.assertEqual(data[0]["notes"], "Account: Schwab IRA")
        self.assertEqual(data[0]["raw_notes"], "")
        self.assertEqual(data[1]["notes"], "Account: Fidelity Taxable; drip buy")
        self.assertEqual(data[1]["source_account_name"], "Fidelity Taxable")

    def test_accrual_summary_includes_expected_payment_details(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (1, 'Owner', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'Schwab IRA', 1)")
        self._execute(
            "INSERT INTO settings (key, value) VALUES ('last_refresh_2', '2026-05-19T08:00:00')"
        )
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, div, div_frequency, ex_div_date) "
            "VALUES ('CSHI', 2, 10, 0.25, 'M', '05/13/26')"
        )

        res = self.client.get("/api/holdings/accrual-summary?profile_id=1")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        account = data["accounts"][0]
        self.assertEqual(account["confirmed_payments"], 1)
        self.assertEqual(account["payment_details"][0]["ticker"], "CSHI")
        self.assertEqual(account["payment_details"][0]["expected_pay_date"], "2026-05-20")
        self.assertEqual(account["payment_details"][0]["amount"], 2.5)

    def test_gains_losses_summary_combines_aggregate_member_broker_positions_and_transactions(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'Broker One', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Broker Two', 0)")
        self._execute("INSERT INTO aggregates (id, name) VALUES (1, 'Combined')")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 2)")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 3)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, current_price, current_value, gain_or_loss, total_divs_received) "
            "VALUES ('ABC', 2, 'ABC Fund', 10, 10, 100, 12, 120, 20, 5)"
        )
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, current_price, current_value, gain_or_loss, total_divs_received) "
            "VALUES ('ABC', 3, 'ABC Fund', 5, 14, 70, 18, 90, 20, 7)"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, realized_gain) "
            "VALUES ('ABC', 3, 'SELL', '2026-01-10', 2, 20, 0, 12)"
        )

        res = self.client.get("/api/gains-losses/summary?aggregate_id=1")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(len(data["unrealized"]), 1)
        row = data["unrealized"][0]
        self.assertEqual(row["ticker"], "ABC")
        self.assertEqual(row["quantity"], 15)
        self.assertEqual(row["purchase_value"], 170)
        self.assertEqual(row["current_value"], 210)
        self.assertEqual(row["price_gl"], 40)
        self.assertEqual(row["divs_received"], 12)
        self.assertEqual(data["totals"]["unrealized_total_gl"], 52)
        self.assertEqual(data["realized"][0]["price_gl"], 12)

    def test_gains_losses_uses_import_payment_ledger_for_fully_closed_position(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Fidelity Trust', 0)")
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, realized_gain) "
            "VALUES ('OXLC', 20, 'BUY', '2024-12-01', 100, 50, 0, NULL)"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('OXLC', 20, '2025-04-02', 356.40, 'fidelity_transactions', 'Dividend Received')"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('OXLC', 20, '2025-05-01', 882.49, 'fidelity_transactions', 'Dividend Received')"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, realized_gain) "
            "VALUES ('OXLC', 20, 'SELL', '2026-02-01', 100, 40, 0, -1000)"
        )

        # Deliberately do not create a current holding or dividends-mirror row.
        # Closed positions retain their imported cash history only in this ledger.
        res = self.client.get("/api/gains-losses/summary?profile_id=20")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(len(data["realized"]), 1)
        self.assertEqual(data["realized"][0]["ticker"], "OXLC")
        self.assertAlmostEqual(data["realized"][0]["divs_received"], 1238.89, places=2)
        self.assertAlmostEqual(data["combined"][0]["realized_divs"], 1238.89, places=2)
        self.assertAlmostEqual(data["totals"]["realized_divs"], 1238.89, places=2)

    def test_gains_losses_allocates_ticker_dividends_once_across_multiple_sell_rows(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Imported Account', 0)")
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, realized_gain) "
            "VALUES ('SRV', 20, 'BUY', '2025-01-01', 798, 46.64, 0, NULL)"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('SRV', 20, '2025-12-15', 13114.76, 'generic_transactions', 'Imported dividend')"
        )
        for shares, price, realized_gain in (
            (1, 41.04, -5.60),
            (26, 40.95, -147.94),
            (771, 40.95, -4387.99),
        ):
            self._execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, realized_gain) "
                "VALUES ('SRV', 20, 'SELL', '2026-02-03', ?, ?, 0, ?)",
                (shares, price, realized_gain),
            )

        res = self.client.get("/api/gains-losses/summary?profile_id=20")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        srv_rows = [row for row in data["realized"] if row["ticker"] == "SRV"]
        self.assertEqual(len(srv_rows), 3)
        self.assertAlmostEqual(sum(row["divs_received"] for row in srv_rows), 13114.76, places=2)
        self.assertTrue(all(row["divs_received"] < 13114.76 for row in srv_rows))
        per_share_dividend = 13114.76 / 798
        for row in srv_rows:
            self.assertAlmostEqual(
                row["divs_received"],
                row["shares_sold"] * per_share_dividend,
                places=2,
            )
        combined = next(row for row in data["combined"] if row["ticker"] == "SRV")
        self.assertAlmostEqual(combined["realized_divs"], 13114.76, places=2)

    def test_gains_losses_splits_dividends_between_sold_and_still_open_shares(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Any Broker', 0)")
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, description, quantity, price_paid, purchase_value, current_price, current_value, gain_or_loss, total_divs_received) "
            "VALUES ('PART', 20, 'Partial Position', 40, 10, 400, 12, 480, 80, 100)"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, realized_gain) "
            "VALUES ('PART', 20, 'BUY', '2025-01-01', 100, 10, 0, NULL)"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('PART', 20, '2025-06-01', 100, 'schwab_transactions', 'Cash Dividend')"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, realized_gain) "
            "VALUES ('PART', 20, 'SELL', '2026-01-01', 60, 11, 0, 60)"
        )

        res = self.client.get("/api/gains-losses/summary?profile_id=20")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertAlmostEqual(data["unrealized"][0]["divs_received"], 40, places=2)
        self.assertAlmostEqual(data["realized"][0]["divs_received"], 60, places=2)
        combined = next(row for row in data["combined"] if row["ticker"] == "PART")
        self.assertAlmostEqual(combined["unrealized_divs"], 40, places=2)
        self.assertAlmostEqual(combined["realized_divs"], 60, places=2)
        self.assertAlmostEqual(combined["net_divs"], 100, places=2)

    def test_gains_losses_does_not_treat_transfer_out_as_realized_sale(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Transfer Account', 0)")
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
            "VALUES ('MOVE', 20, 'BUY', '2025-01-01', 10, 10, 0, '', NULL)"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('MOVE', 20, '2025-06-01', 5, 'etrade_transactions', 'Cash Dividend')"
        )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes, realized_gain) "
            "VALUES ('MOVE', 20, 'SELL', '2026-01-01', 10, 0, 0, '[Transfer out] ACAT', NULL)"
        )

        res = self.client.get("/api/gains-losses/summary?profile_id=20")

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["realized"], [])
        self.assertFalse(any(row["ticker"] == "MOVE" for row in data["combined"]))

    def test_single_sheet_portfolio_export_imports_into_selected_profile(self):
        import pandas as pd

        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Snowball_Studwell', 0)"
        )
        workbook = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        workbook.close()
        workbook_path = Path(workbook.name)
        try:
            with pd.ExcelWriter(workbook_path, engine="openpyxl") as writer:
                pd.DataFrame([{
                    "Ticker": "ABC",
                    "Shares": 3,
                    "Price Paid": 10,
                    "Current Price": 12,
                    "Purchase Value": 30,
                    "Current Value": 36,
                }]).to_excel(writer, sheet_name="Trust", index=False)
                pd.DataFrame([{
                    "Transaction ID": 1,
                    "Profile": "Trust",
                    "Ticker": "ABC",
                    "Type": "BUY",
                    "Date": "2026-01-02",
                    "Shares": 3,
                    "Price/Share": 10,
                    "Fees": 0,
                    "Realized Gain": None,
                    "Notes": "exported transaction",
                    "Created At": "2026-01-02",
                }, {
                    "Transaction ID": "DIV-1",
                    "Profile": "Trust",
                    "Ticker": "ABC",
                    "Type": "DIVIDEND",
                    "Date": "2026-02-15",
                    "Shares": None,
                    "Price/Share": None,
                    "Fees": None,
                    "Realized Gain": None,
                    "Dividend Amount": 4.25,
                    "Notes": "exported dividend",
                    "Created At": "2026-02-15",
                }]).to_excel(writer, sheet_name="Transactions", index=False)

            parsed = app_module._parse_portfolio_export_workbook(str(workbook_path), workbook_path.name)
            self.assertEqual(parsed["summary"]["dividends"], 1)

            imported_profiles = []
            orig_import_from_upload = app_module.import_from_upload
            orig_populate_income_tracking = app_module.populate_income_tracking
            orig_snapshot_nav = app_module._snapshot_nav_after_profile_update
            orig_auto_reconcile_owner = app_module._auto_reconcile_owner
            try:
                def fake_import_from_upload(df, profile_id):
                    imported_profiles.append(profile_id)
                    return len(df), f"Imported {len(df)} holdings for profile {profile_id}."

                app_module.import_from_upload = fake_import_from_upload
                app_module.populate_income_tracking = lambda profile_id: None
                app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
                app_module._auto_reconcile_owner = lambda: None

                with app_module.app.app_context():
                    res = app_module._import_portfolio_export_workbook(parsed, str(workbook_path), 20)
                    data = res.get_json()
            finally:
                app_module.import_from_upload = orig_import_from_upload
                app_module.populate_income_tracking = orig_populate_income_tracking
                app_module._snapshot_nav_after_profile_update = orig_snapshot_nav
                app_module._auto_reconcile_owner = orig_auto_reconcile_owner

            self.assertEqual(imported_profiles, [20])
            self.assertEqual(data["details"][0]["profile_id"], 20)
            self.assertEqual(data["details"][0]["profile_name"], "Snowball_Studwell")
            self.assertEqual(data["details"][0]["source_sheet"], "Trust")
            self.assertEqual(
                self._scalar("SELECT profile_id FROM transactions WHERE ticker = 'ABC'"),
                20,
            )
            self.assertEqual(
                self._scalar("SELECT COUNT(*) FROM dividend_payments WHERE ticker = 'ABC' AND profile_id = 20"),
                1,
            )
            self.assertEqual(
                self._scalar("SELECT amount FROM dividend_payments WHERE ticker = 'ABC' AND profile_id = 20"),
                4.25,
            )
            self.assertEqual(self._scalar("SELECT COUNT(*) FROM profiles WHERE name = 'Trust'"), 0)
        finally:
            workbook_path.unlink(missing_ok=True)

    def _write_combined_export_workbook(self, path):
        """One app-export workbook: a portfolio sheet plus a Transactions sheet."""
        import pandas as pd

        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            pd.DataFrame([{
                "Ticker": "ABC",
                "Shares": 3,
                "Price Paid": 10,
                "Current Price": 12,
                "Purchase Value": 30,
                "Current Value": 36,
            }]).to_excel(writer, sheet_name="Trust", index=False)
            pd.DataFrame([{
                "Transaction ID": 1,
                "Profile": "Trust",
                "Ticker": "ABC",
                "Type": "BUY",
                "Date": "2026-01-02",
                "Shares": 3,
                "Price/Share": 10,
                "Fees": 0,
                "Realized Gain": None,
                "Notes": "exported transaction",
                "Created At": "2026-01-02",
            }, {
                "Transaction ID": "DIV-1",
                "Profile": "Trust",
                "Ticker": "ABC",
                "Type": "DIVIDEND",
                "Date": "2026-02-15",
                "Shares": None,
                "Price/Share": None,
                "Fees": None,
                "Realized Gain": None,
                "Dividend Amount": 4.25,
                "Notes": "exported dividend",
                "Created At": "2026-02-15",
            }]).to_excel(writer, sheet_name="Transactions", index=False)

    def _run_scoped_portfolio_export(self, workbook_path, scope):
        parsed = app_module._parse_portfolio_export_workbook(
            str(workbook_path), workbook_path.name,
        )
        imported_profiles = []
        orig_import_from_upload = app_module.import_from_upload
        orig_populate_income_tracking = app_module.populate_income_tracking
        orig_snapshot_nav = app_module._snapshot_nav_after_profile_update
        orig_auto_reconcile_owner = app_module._auto_reconcile_owner
        try:
            def fake_import_from_upload(df, profile_id):
                imported_profiles.append(profile_id)
                return len(df), f"Imported {len(df)} holdings for profile {profile_id}."

            app_module.import_from_upload = fake_import_from_upload
            app_module.populate_income_tracking = lambda profile_id: None
            app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
            app_module._auto_reconcile_owner = lambda: None

            with app_module.app.app_context():
                res = app_module._import_portfolio_export_workbook(
                    parsed, str(workbook_path), 20, scope=scope,
                )
                return imported_profiles, res.get_json()
        finally:
            app_module.import_from_upload = orig_import_from_upload
            app_module.populate_income_tracking = orig_populate_income_tracking
            app_module._snapshot_nav_after_profile_update = orig_snapshot_nav
            app_module._auto_reconcile_owner = orig_auto_reconcile_owner

    def test_portfolio_export_positions_only_skips_the_transactions_sheet(self):
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Snowball_Studwell', 0)"
        )
        workbook = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        workbook.close()
        workbook_path = Path(workbook.name)
        try:
            self._write_combined_export_workbook(workbook_path)
            imported_profiles, data = self._run_scoped_portfolio_export(workbook_path, "positions")

            self.assertEqual(imported_profiles, [20])
            self.assertEqual(data["details"][0]["source_sheet"], "Trust")
            # The ledger half of the workbook must stay out of the database.
            self.assertEqual(self._scalar("SELECT COUNT(*) FROM transactions"), 0)
            self.assertEqual(self._scalar("SELECT COUNT(*) FROM dividend_payments"), 0)
            self.assertEqual(data["inserted_buys"], 0)
            self.assertEqual(data["dividends_applied"], 0)
            self.assertIn("Transactions sheet was skipped", data["message"])
        finally:
            workbook_path.unlink(missing_ok=True)

    def test_portfolio_export_transactions_only_leaves_holdings_alone(self):
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Snowball_Studwell', 0)"
        )
        workbook = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        workbook.close()
        workbook_path = Path(workbook.name)
        try:
            self._write_combined_export_workbook(workbook_path)
            imported_profiles, data = self._run_scoped_portfolio_export(workbook_path, "transactions")

            # No holdings sheet is read, but the rows still route to the
            # selected profile and the ledger is rebuilt for it.
            self.assertEqual(imported_profiles, [])
            self.assertEqual(data["details"], [])
            self.assertEqual(data["inserted_buys"], 1)
            self.assertEqual(data["dividends_applied"], 1)
            self.assertEqual(
                self._scalar("SELECT profile_id FROM transactions WHERE ticker = 'ABC'"), 20,
            )
            self.assertEqual(
                self._scalar(
                    "SELECT COUNT(*) FROM dividend_payments WHERE ticker = 'ABC' AND profile_id = 20"
                ),
                1,
            )
            self.assertIn("holdings were left untouched", data["message"])
        finally:
            workbook_path.unlink(missing_ok=True)

    def test_portfolio_export_defaults_to_importing_both_halves(self):
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Snowball_Studwell', 0)"
        )
        workbook = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        workbook.close()
        workbook_path = Path(workbook.name)
        try:
            self._write_combined_export_workbook(workbook_path)
            # An unrecognized scope must not quietly import nothing.
            imported_profiles, data = self._run_scoped_portfolio_export(workbook_path, "bogus")

            self.assertEqual(imported_profiles, [20])
            self.assertEqual(data["inserted_buys"], 1)
            self.assertEqual(data["dividends_applied"], 1)
        finally:
            workbook_path.unlink(missing_ok=True)

    def test_snowball_parser_accepts_minute_precision_dates(self):
        csv_file = tempfile.NamedTemporaryFile(suffix=".csv", mode="w", newline="", delete=False)
        csv_path = Path(csv_file.name)
        try:
            csv_file.write("Event,Date,Symbol,Price,Quantity,Currency,FeeTax,Exchange,FeeCurrency,DoNotAdjustCash,Note\n")
            csv_file.write("BUY,3/23/2021 0:00,VMBS,53.3887,2247,USD,0,NASDAQ,,FALSE,Buy\n")
            csv_file.write("DIVIDEND,4/9/2021 0:00,VMBS,0,95.72,USD,0,NASDAQ,,FALSE,DIVPLUG\n")
            csv_file.close()

            parsed = app_module.TXN_PARSERS["snowball"](str(csv_path), csv_path.name)

            self.assertEqual(parsed["summary"]["buys"], 1)
            self.assertEqual(parsed["summary"]["dividends"], 1)
            self.assertEqual(parsed["transactions"][0]["date"], "2021-03-23")
            self.assertEqual(parsed["transactions"][1]["date"], "2021-04-09")
        finally:
            csv_file.close()
            csv_path.unlink(missing_ok=True)

    def test_combined_export_includes_closed_ticker_transactions_and_dividends(self):
        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Trust', 0)"
        )
        self._execute(
            "INSERT INTO all_account_info "
            "(ticker, profile_id, quantity, price_paid, purchase_value, current_value) "
            "VALUES ('ABC', 20, 5, 10, 50, 60)"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('XYZ', 20, 'BUY', '2021-03-23', 10, 11, 0, 'closed position buy')"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees, notes) "
            "VALUES ('XYZ', 20, 'SELL', '2022-03-23', 10, 12, 0, 'closed position sell')"
        )
        self._execute(
            "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
            "VALUES ('XYZ', 20, '2021-04-09', 3.21, 'snowball', 'closed position dividend')"
        )

        conn = self._get_connection()
        try:
            rows = app_module._read_transaction_export_rows(conn, False, [20])
        finally:
            conn.close()

        xyz_rows = [r for r in rows if r["Ticker"] == "XYZ"]
        self.assertEqual([r["Type"] for r in xyz_rows], ["BUY", "DIVIDEND", "SELL"])
        self.assertEqual(xyz_rows[0]["Date"], "2021-03-23")
        self.assertEqual(xyz_rows[1]["Dividend Amount"], 3.21)

    def test_portfolio_export_backfills_original_basis_from_transactions(self):
        import pandas as pd

        self._execute(
            "INSERT INTO profiles (id, name, include_in_owner) VALUES (20, 'Snowball_Studwell', 0)"
        )
        workbook = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
        workbook.close()
        workbook_path = Path(workbook.name)
        try:
            with pd.ExcelWriter(workbook_path, engine="openpyxl") as writer:
                pd.DataFrame([{
                    "Ticker": "ABC",
                    "Shares": 8,
                    "Price Paid": 20,
                    "Current Price": 25,
                    "Purchase Value": 160,
                    "Current Value": 200,
                }]).to_excel(writer, sheet_name="Trust", index=False)
                pd.DataFrame([
                    {
                        "Transaction ID": 1,
                        "Profile": "Trust",
                        "Ticker": "ABC",
                        "Type": "BUY",
                        "Date": "2026-01-01",
                        "Shares": 10,
                        "Price/Share": 10,
                        "Fees": 0,
                        "Realized Gain": None,
                        "Notes": "",
                        "Created At": "2026-01-01",
                    },
                    {
                        "Transaction ID": 2,
                        "Profile": "Trust",
                        "Ticker": "ABC",
                        "Type": "SELL",
                        "Date": "2026-01-10",
                        "Shares": 2,
                        "Price/Share": 15,
                        "Fees": 0,
                        "Realized Gain": None,
                        "Notes": "",
                        "Created At": "2026-01-10",
                    },
                ]).to_excel(writer, sheet_name="Transactions", index=False)

            parsed = app_module._parse_portfolio_export_workbook(str(workbook_path), workbook_path.name)

            orig_import_from_upload = app_module.import_from_upload
            orig_populate_holdings = app_module.populate_holdings
            orig_populate_dividends = app_module.populate_dividends
            orig_populate_income_tracking = app_module.populate_income_tracking
            orig_snapshot_nav = app_module._snapshot_nav_after_profile_update
            orig_auto_reconcile_owner = app_module._auto_reconcile_owner
            try:
                def fake_import_from_upload(df, profile_id):
                    conn = self._get_connection()
                    try:
                        app_module._ensure_basis_columns(conn)
                        conn.execute(
                            "INSERT INTO all_account_info "
                            "(ticker, profile_id, quantity, price_paid, purchase_value, "
                            "original_price_paid, original_purchase_value, broker_price_paid, "
                            "broker_purchase_value, current_value) "
                            "VALUES ('ABC', ?, 8, 20, 160, 20, 160, 20, 160, 200)",
                            (profile_id,),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    return len(df), f"Imported {len(df)} holdings for profile {profile_id}."

                app_module.import_from_upload = fake_import_from_upload
                app_module.populate_holdings = lambda profile_id: None
                app_module.populate_dividends = lambda profile_id: None
                app_module.populate_income_tracking = lambda profile_id: None
                app_module._snapshot_nav_after_profile_update = lambda profile_id, nav_date=None: None
                app_module._auto_reconcile_owner = lambda: None

                with app_module.app.app_context():
                    res = app_module._import_portfolio_export_workbook(parsed, str(workbook_path), 20)
                    data = res.get_json()
            finally:
                app_module.import_from_upload = orig_import_from_upload
                app_module.populate_holdings = orig_populate_holdings
                app_module.populate_dividends = orig_populate_dividends
                app_module.populate_income_tracking = orig_populate_income_tracking
                app_module._snapshot_nav_after_profile_update = orig_snapshot_nav
                app_module._auto_reconcile_owner = orig_auto_reconcile_owner

            self.assertEqual(data["original_basis_updated"], 1)
            conn = self._get_connection()
            try:
                row = conn.execute(
                    "SELECT price_paid, purchase_value, original_price_paid, original_purchase_value, "
                    "broker_price_paid, broker_purchase_value, realized_gains "
                    "FROM all_account_info WHERE ticker = 'ABC' AND profile_id = 20"
                ).fetchone()
            finally:
                conn.close()
            self.assertEqual(row["price_paid"], 20)
            self.assertEqual(row["purchase_value"], 160)
            self.assertEqual(row["broker_price_paid"], 20)
            self.assertEqual(row["broker_purchase_value"], 160)
            self.assertEqual(row["original_price_paid"], 10)
            self.assertEqual(row["original_purchase_value"], 80)
            self.assertEqual(row["realized_gains"], 10)
        finally:
            workbook_path.unlink(missing_ok=True)

    def test_post_sell_without_holding_is_rejected_without_creating_rows(self):
        res = self.client.post(
            "/api/holdings/ABC/transactions?profile_id=1",
            json={
                "transaction_type": "SELL",
                "transaction_date": "2026-01-10",
                "shares": 1,
                "price_per_share": 20,
            },
        )

        self.assertEqual(res.status_code, 400)
        self.assertIn("no holding exists", res.get_json()["error"])
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM all_account_info"), 0)
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM transactions"), 0)

    def test_post_buy_on_existing_holding_moves_the_cost_basis_the_table_shows(self):
        # The reported flow, through the endpoints the Transactions dialog uses.
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, "
            "original_price_paid, original_purchase_value, broker_price_paid, broker_purchase_value, "
            "purchase_date) "
            "VALUES ('SLV', 1, 561.78, 75.34, 42324.51, 75.34, 42324.51, 75.34, 42324.51, '2026-01-05')"
        )

        res = self.client.post(
            "/api/holdings/SLV/transactions?profile_id=1",
            json={
                "transaction_type": "BUY",
                "transaction_date": "2026-10-01",
                "shares": 38,
                "price_per_share": 54.80,
            },
        )

        self.assertEqual(res.status_code, 201)
        row = self._rows(
            "SELECT quantity, original_price_paid, original_purchase_value "
            "FROM all_account_info WHERE ticker = 'SLV'"
        )[0]
        self.assertAlmostEqual(row["quantity"], 599.78, places=6)
        self.assertAlmostEqual(row["original_price_paid"], 74.0387, places=4)
        self.assertAlmostEqual(row["original_purchase_value"], 44406.91, places=2)

        # Correcting the seed lot's price is a restatement of what was paid.
        seed_id = self._scalar(
            "SELECT id FROM transactions WHERE ticker = 'SLV' AND notes LIKE 'Initial seed%'"
        )
        res = self.client.put(
            f"/api/holdings/SLV/transactions/{seed_id}?profile_id=1",
            json={"transaction_date": "2026-01-05", "price_per_share": 70},
        )

        self.assertEqual(res.status_code, 200)
        self.assertAlmostEqual(
            self._scalar("SELECT original_purchase_value FROM all_account_info WHERE ticker = 'SLV'"),
            561.78 * 70 + 38 * 54.80,
            places=2,
        )

    def test_post_oversell_existing_holding_is_rejected_without_seed_side_effect(self):
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_date) "
            "VALUES ('ABC', 1, 5, 10, '2026-01-01')"
        )

        res = self.client.post(
            "/api/holdings/ABC/transactions?profile_id=1",
            json={
                "transaction_type": "SELL",
                "transaction_date": "2026-01-10",
                "shares": 6,
                "price_per_share": 20,
            },
        )

        self.assertEqual(res.status_code, 400)
        self.assertIn("only 5.000000 shares are available", res.get_json()["error"])
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM transactions"), 0)

    def test_put_oversell_is_rejected_and_keeps_existing_sell_unchanged(self):
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_date) "
            "VALUES ('ABC', 1, 5, 10, '2026-01-01')"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-01', 10, 10, 0)"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'SELL', '2026-01-10', 5, 20, 0)"
        )
        sell_id = self._scalar(
            "SELECT id FROM transactions WHERE ticker = 'ABC' AND transaction_type = 'SELL'"
        )

        res = self.client.put(
            f"/api/holdings/ABC/transactions/{sell_id}?profile_id=1",
            json={"transaction_type": "SELL", "shares": 11},
        )

        self.assertEqual(res.status_code, 400)
        self.assertIn("only 10.000000 shares are available", res.get_json()["error"])
        self.assertEqual(
            self._scalar("SELECT shares FROM transactions WHERE id = ?", (sell_id,)),
            5,
        )

    def test_reorder_same_day_transactions_recalculates_fifo_cost_basis(self):
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, purchase_date) "
            "VALUES ('ABC', 1, 10, 30, 300, '2026-01-10')"
        )
        for txn_type, shares, price, sort_order in (
            ("BUY", 10, 10, 1),
            ("BUY", 10, 30, 2),
            ("SELL", 10, 20, 3),
        ):
            self._execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, sort_order, shares, price_per_share, fees) "
                "VALUES ('ABC', 1, ?, '2026-01-10', ?, ?, ?, 0)",
                (txn_type, sort_order, shares, price),
            )
        conn = self._get_connection()
        try:
            _rollup_transactions("ABC", 1, conn)
            conn.commit()
        finally:
            conn.close()
        rows = self._rows("SELECT id FROM transactions ORDER BY sort_order, id")
        buy_10_id, buy_30_id, sell_id = [row[0] for row in rows]

        res = self.client.put(
            "/api/holdings/ABC/transactions/order?profile_id=1",
            json={"transaction_ids": [buy_30_id, buy_10_id, sell_id]},
        )

        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertAlmostEqual(
            self._scalar("SELECT realized_gain FROM transactions WHERE id = ?", (sell_id,)),
            -100.0,
            places=2,
        )
        self.assertAlmostEqual(
            self._scalar(
                "SELECT purchase_value FROM all_account_info WHERE ticker = 'ABC' AND profile_id = 1"
            ),
            100.0,
            places=2,
        )
        ordered_ids = [
            row[0] for row in self._rows(
                "SELECT id FROM transactions ORDER BY sort_order, id"
            )
        ]
        self.assertEqual(ordered_ids, [buy_30_id, buy_10_id, sell_id])

    def test_reorder_aggregate_transaction_uses_account_from_selected_rows(self):
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (2, 'IRA', 0)")
        self._execute("INSERT INTO profiles (id, name, include_in_owner) VALUES (3, 'Roth IRA', 0)")
        self._execute("INSERT INTO aggregates (id, name) VALUES (1, 'Combined')")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 2)")
        self._execute("INSERT INTO aggregate_config (aggregate_id, member_profile_id) VALUES (1, 3)")
        # The other account deliberately has the larger position. The old
        # aggregate write resolver selected it and rejected the ids from IRA.
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, purchase_date) "
            "VALUES ('ABC', 2, 20, 15, 300, '2026-01-10')"
        )
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, purchase_date) "
            "VALUES ('ABC', 3, 100, 30, 3000, '2026-01-10')"
        )
        for sort_order, price in ((1, 10), (2, 20)):
            self._execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, sort_order, shares, price_per_share, fees) "
                "VALUES ('ABC', 2, 'BUY', '2026-01-10', ?, 10, ?, 0)",
                (sort_order, price),
            )
        self._execute(
            "INSERT INTO transactions "
            "(ticker, profile_id, transaction_type, transaction_date, sort_order, shares, price_per_share, fees) "
            "VALUES ('ABC', 3, 'BUY', '2026-01-10', 1, 100, 30, 0)"
        )
        ira_ids = [
            row[0] for row in self._rows(
                "SELECT id FROM transactions WHERE profile_id = 2 ORDER BY sort_order, id"
            )
        ]

        res = self.client.put(
            "/api/holdings/ABC/transactions/order?aggregate_id=1",
            json={"transaction_ids": list(reversed(ira_ids))},
        )

        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        saved_ids = [
            row[0] for row in self._rows(
                "SELECT id FROM transactions WHERE profile_id = 2 ORDER BY sort_order, id"
            )
        ]
        self.assertEqual(saved_ids, list(reversed(ira_ids)))

    def test_reorder_rejects_sale_before_same_day_purchase(self):
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, purchase_date) "
            "VALUES ('ABC', 1, 5, 12, 60, '2026-01-10')"
        )
        for txn_type, shares, price, sort_order in (
            ("BUY", 10, 10, 1),
            ("SELL", 10, 20, 2),
            ("BUY", 5, 12, 3),
        ):
            self._execute(
                "INSERT INTO transactions "
                "(ticker, profile_id, transaction_type, transaction_date, sort_order, shares, price_per_share, fees) "
                "VALUES ('ABC', 1, ?, '2026-01-10', ?, ?, ?, 0)",
                (txn_type, sort_order, shares, price),
            )
        ids = [
            row[0] for row in self._rows(
                "SELECT id FROM transactions ORDER BY sort_order, id"
            )
        ]

        res = self.client.put(
            "/api/holdings/ABC/transactions/order?profile_id=1",
            json={"transaction_ids": [ids[1], ids[0], ids[2]]},
        )

        self.assertEqual(res.status_code, 409)
        self.assertIn("before enough shares have been bought", res.get_json()["error"])
        saved_ids = [
            row[0] for row in self._rows(
                "SELECT id FROM transactions ORDER BY sort_order, id"
            )
        ]
        self.assertEqual(saved_ids, ids)

    def _seed_editable_dividends(self):
        for pid, name in ((1, 'Owner'), (2, 'IRA'), (3, 'Roth')):
            self._execute(
                "INSERT INTO profiles (id, name, include_in_owner) VALUES (?, ?, ?)",
                (pid, name, int(pid != 1)),
            )
            self._execute(
                "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_value, purchase_date) "
                "VALUES ('ABC', ?, 10, 20, 200, '2020-01-01')", (pid,),
            )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, shares, price_per_share) "
            "VALUES ('ABC', 2, 'BUY', 10, 20)"
        )

    def test_dividend_crud_rebuilds_cash_totals_without_changing_shares(self):
        self._seed_editable_dividends()
        today = datetime.date.today().isoformat()
        res = self.client.post('/api/holdings/ABC/dividend-payments?profile_id=2',
                               json={'payment_date': today, 'amount': 12.5, 'notes': 'Cash payment'})
        self.assertEqual(res.status_code, 201, res.get_json())
        payment_id = res.get_json()['id']
        event = self.client.get('/api/holdings/ABC/transactions?profile_id=2&include_dividends=true').get_json()[-1]
        self.assertEqual(event['dividend_payment_id'], payment_id)
        self.assertEqual(event['dividend_amount'], 12.5)
        res = self.client.put(f'/api/holdings/ABC/dividend-payments/{payment_id}?profile_id=2',
                              json={'payment_date': today, 'amount': 25, 'notes': 'Corrected'})
        self.assertEqual(res.status_code, 200, res.get_json())
        for pid in (1, 2):
            row = self._rows('SELECT total_divs_received, ytd_divs, current_month_income FROM all_account_info WHERE profile_id = ?', (pid,))[0]
            self.assertEqual(tuple(row), (25, 25, 25))
        self.assertEqual(self._scalar('SELECT quantity FROM all_account_info WHERE profile_id = 2'), 10)
        self.assertEqual(self._scalar('SELECT purchase_value FROM all_account_info WHERE profile_id = 2'), 200)
        self.assertEqual(self._scalar('SELECT COUNT(*) FROM transactions'), 1)
        res = self.client.delete(f'/api/holdings/ABC/dividend-payments/{payment_id}?profile_id=2')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self._scalar('SELECT COUNT(*) FROM dividend_payments'), 0)
        self.assertEqual(self._scalar('SELECT total_divs_received FROM all_account_info WHERE profile_id = 2'), 0)
        self.assertEqual(self._scalar('SELECT total_divs_received FROM all_account_info WHERE profile_id = 1'), 0)
        self.assertEqual(self._scalar('SELECT COUNT(*) FROM transactions'), 1)

    def test_dividend_edit_uses_ex_date_without_widening_import_coverage(self):
        self._seed_editable_dividends()
        self._execute(
            "INSERT INTO dividend_payments "
            "(ticker, profile_id, payment_date, ex_date, amount, source, "
            "coverage_start_date, coverage_end_date) "
            "VALUES ('ABC', 2, '2026-02-10', '2026-02-02', 10, 'schwab', "
            "'2026-01-01', '2026-03-31')"
        )
        payment_id = self._scalar("SELECT id FROM dividend_payments")

        res = self.client.put(
            f'/api/holdings/ABC/dividend-payments/{payment_id}?profile_id=2',
            json={
                'payment_date': '2026-04-10',
                'ex_date': '2026-04-01',
                'amount': 12,
                'notes': 'Corrected broker payment',
            },
        )

        self.assertEqual(res.status_code, 200, res.get_json())
        row = self._rows(
            "SELECT payment_date, ex_date, coverage_start_date, coverage_end_date "
            "FROM dividend_payments WHERE id = ?",
            (payment_id,),
        )[0]
        self.assertEqual(
            tuple(row),
            ('2026-04-10', '2026-04-01', '2026-01-01', '2026-03-31'),
        )

    def test_dividend_mutation_rejects_wrong_account_and_ticker(self):
        self._seed_editable_dividends()
        payment_id = self.client.post('/api/holdings/ABC/dividend-payments?profile_id=2',
                                     json={'payment_date': '2025-01-10', 'amount': 10}).get_json()['id']
        for path in (f'/api/holdings/ABC/dividend-payments/{payment_id}?profile_id=3',
                     f'/api/holdings/XYZ/dividend-payments/{payment_id}?profile_id=2'):
            self.assertEqual(self.client.delete(path).status_code, 404)
            self.assertEqual(self.client.put(path, json={'payment_date': '2025-02-10', 'amount': 50}).status_code, 404)
        self.assertEqual(self._scalar('SELECT amount FROM dividend_payments'), 10)

    def test_dividend_duplicate_dates_roll_back_without_overwriting(self):
        self._seed_editable_dividends()
        url = '/api/holdings/ABC/dividend-payments?profile_id=2'
        self.client.post(url, json={'payment_date': '2025-01-10', 'amount': 10})
        self.assertEqual(self.client.post(url, json={'payment_date': '2025-01-10', 'amount': 99}).status_code, 409)
        second = self.client.post(url, json={'payment_date': '2025-02-10', 'amount': 20}).get_json()['id']
        res = self.client.put(f'/api/holdings/ABC/dividend-payments/{second}?profile_id=2',
                              json={'payment_date': '2025-01-10', 'amount': 99})
        self.assertEqual(res.status_code, 409)
        self.assertEqual([row[0] for row in self._rows('SELECT amount FROM dividend_payments ORDER BY id')], [10, 20])

    def test_dividend_validation_and_aggregate_account_selection(self):
        self._seed_editable_dividends()
        for payload in ({'payment_date': '2025-02-30', 'amount': 10},
                        {'payment_date': '', 'amount': 10},
                        {'payment_date': '2025-01-10', 'amount': -1},
                        {'payment_date': '2025-01-10', 'amount': 'nan'},
                        {'payment_date': '2025-01-10', 'amount': 'inf'}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post('/api/holdings/ABC/dividend-payments?profile_id=2', json=payload).status_code, 400)
        res = self.client.post('/api/holdings/ABC/dividend-payments?aggregate_id=1',
                               json={'payment_date': '2025-01-10', 'amount': 10})
        self.assertEqual(res.status_code, 400)
        accounts = self.client.get('/api/holdings/ABC/transaction-accounts?profile_id=1').get_json()
        self.assertEqual({row['id'] for row in accounts}, {2, 3})
        self.assertEqual(self._scalar('SELECT COUNT(*) FROM dividend_payments'), 0)

    def test_dividend_totals_exclude_old_lots_future_payments_and_estimates(self):
        self._seed_editable_dividends()
        self._execute("UPDATE all_account_info SET purchase_date = '2025-01-01' WHERE profile_id = 2")
        for date, amount, source in (('2024-01-10', 100, 'schwab'), ('2099-01-01', 200, 'schwab'),
                                     ('2025-02-10', 300, 'refresh_estimate')):
            self._execute('INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source) VALUES (?, ?, ?, ?, ?)',
                          ('ABC', 2, date, amount, source))
        self.client.post('/api/holdings/ABC/dividend-payments?profile_id=2',
                         json={'payment_date': '2025-01-10', 'amount': 10})
        self.assertEqual(self._scalar('SELECT total_divs_received FROM all_account_info WHERE profile_id = 2'), 10)
        estimate_id = self._scalar("SELECT id FROM dividend_payments WHERE source = 'refresh_estimate'")
        self.assertEqual(self.client.delete(f'/api/holdings/ABC/dividend-payments/{estimate_id}?profile_id=2').status_code, 404)

    def test_delete_full_sale_restores_holding_from_remaining_buy_lot(self):
        self._execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, price_paid, purchase_date) "
            "VALUES ('ABC', 1, 10, 10, '2026-01-01')"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'BUY', '2026-01-01', 10, 10, 0)"
        )
        self._execute(
            "INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, price_per_share, fees) "
            "VALUES ('ABC', 1, 'SELL', '2026-01-10', 10, 20, 0)"
        )
        conn = self._get_connection()
        try:
            _rollup_transactions("ABC", 1, conn)
        finally:
            conn.close()
        self.assertEqual(self._scalar("SELECT COUNT(*) FROM all_account_info WHERE ticker = 'ABC'"), 0)
        sell_id = self._scalar(
            "SELECT id FROM transactions WHERE ticker = 'ABC' AND transaction_type = 'SELL'"
        )

        res = self.client.delete(f"/api/holdings/ABC/transactions/{sell_id}?profile_id=1")

        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            self._scalar("SELECT quantity FROM all_account_info WHERE ticker = 'ABC' AND profile_id = 1"),
            10,
        )


if __name__ == "__main__":
    unittest.main()
