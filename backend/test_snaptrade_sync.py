"""Schwab sync through SnapTrade: review first, apply only what was chosen.

See snaptrade_sync.py. The sync changes holdings and cash, so these tests guard:

- nothing is written by the preview, or by a refused or failed apply;
- every number written comes from SnapTrade's fresh data, never the request;
- only Owner's Schwab portfolios are touched;
- a newer Schwab file import wins over SnapTrade;
- cost per share and transactions are left alone;
- the module stays out of customer builds.

Made-up keys, accounts and numbers throughout. The SnapTrade SDK is replaced by a
stand-in, so this runs without ``snaptrade-python-sdk``. Run with
``python -m unittest test_snaptrade_sync`` from backend/.
"""
import atexit
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

# Never let this suite reach the developer's real portfolio.db (see conftest.py).
if not os.environ.get("PORTFOLIO_DB_DIR"):
    _SUITE_DIR = tempfile.mkdtemp(prefix="portfolio-sync-tests-")
    open(os.path.join(_SUITE_DIR, "portfolio.db"), "wb").close()
    os.environ["PORTFOLIO_DB_DIR"] = _SUITE_DIR
    atexit.register(shutil.rmtree, _SUITE_DIR, ignore_errors=True)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_module  # noqa: E402
import config  # noqa: E402
import database  # noqa: E402
import snaptrade_personal as st  # noqa: E402
import snaptrade_sync as sync  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CLIENT_ID, CONSUMER_KEY = "client-1234", "consumerkeyABCDEFGHIJ0123456789"
NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(hours=1)).isoformat()
ALPHA, BETA, CHILD = 2, 3, 4


def _position(symbol, units, price=10.0, cost=9.0, kind="etf", currency="USD"):
    return {"symbol": symbol, "description": f"{symbol} fund", "kind": kind, "units": units, "price": price,
            "market_value": None, "cost_basis": cost, "currency": currency, "cash_equivalent": False}


def _account(profile_id=ALPHA, positions=None, cash=12.5, as_of=FRESH, cash_currency="USD", disabled=False,
             errors=None, name="Alpha"):
    return {
        "id": f"acct-{profile_id}", "profile_id": profile_id, "portfolio": name, "name": "Individual",
        "masked_number": "XXXX1111", "connection_disabled": disabled, "errors": errors or [],
        "positions": None if positions is None else {"positions": positions, "as_of": as_of},
        "balances": {"cash": [{"amount": cash, "currency": cash_currency}], "as_of": as_of},
    }


def _snapshot(*accounts):
    return {"retrieved_at": NOW.isoformat(), "accounts": list(accounts), "owner_portfolios": ["Alpha"],
            "skipped_not_owner": 0, "skipped_other_brokerages": 0, "broken_connections": []}


class _Db(unittest.TestCase):
    """A fresh database with Owner, two Owner Schwab portfolios and one outside Owner."""

    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        conn = self.connect()
        database.ensure_tables_exist(conn)
        conn.execute("DELETE FROM profiles")
        conn.executemany(
            "INSERT INTO profiles (id, name, broker_source, include_in_owner, display_order, cash_value) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(1, "Owner", None, 0, 1, 0), (ALPHA, "Alpha", "schwab", 1, 2, 10.0),
             (BETA, "Beta", "schwab", 1, 3, 0), (CHILD, "Child", "schwab", 0, 4, 0)])
        conn.executemany(
            "INSERT INTO broker_accounts (broker, account_ref, profile_id, label, first_seen, last_seen) "
            "VALUES ('schwab', ?, ?, ?, '2026-01-01 00:00:00', '2026-01-01 00:00:00')",
            [("111", ALPHA, "Alpha"), ("222", BETA, "Beta"), ("333", CHILD, "Child")])
        conn.commit()
        conn.close()
        self.hold(ALPHA, "ABC", 5, 20.0, 10.0)
        self.hold(ALPHA, "OLD", 3, 8.0, 9.0)
        conn = self.connect()
        conn.execute("INSERT INTO transactions (ticker, profile_id, transaction_type, transaction_date, shares, "
                     "price_per_share, fees, notes) VALUES ('ABC', ?, 'BUY', '2025-01-02', 5, 20, 0, '')", (ALPHA,))
        conn.commit()
        conn.close()

        patches = [
            mock.patch.object(config, "DB_PATH", self.db_path),
            mock.patch.object(app_module, "get_connection", self.connect),
            mock.patch.object(st, "get_connection", self.connect),
            mock.patch.object(app_module, "_create_import_backup", side_effect=lambda profile_id=None: "backup.db"),
        ]
        for patch in patches:
            patch.start()
        self.addCleanup(mock.patch.stopall)
        # Flask's ``testing`` is a config descriptor, which mock cannot restore.
        saved = (app_module.app.testing, getattr(app_module.app, "_db_initialized", False))
        app_module.app.testing, app_module.app._db_initialized = True, True

        def restore():
            app_module.app.testing, app_module.app._db_initialized = saved
        self.addCleanup(restore)
        self.client = app_module.app.test_client()

    def tearDown(self):
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def hold(self, pid, ticker, qty, cost, price):
        conn = self.connect()
        conn.execute(
            "INSERT INTO all_account_info (ticker, profile_id, quantity, base_quantity, price_paid, purchase_value, "
            "broker_price_paid, broker_purchase_value, original_price_paid, original_purchase_value, current_price, "
            "current_value, import_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '2026-01-01')",
            (ticker, pid, qty, qty, cost, qty * cost, cost, qty * cost, cost, qty * cost, price, qty * price))
        conn.commit()
        conn.close()

    def holding(self, ticker, pid=ALPHA):
        conn = self.connect()
        try:
            row = conn.execute("SELECT * FROM all_account_info WHERE ticker = ? AND profile_id = ?",
                               (ticker, pid)).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def profile(self, pid=ALPHA):
        conn = self.connect()
        try:
            return dict(conn.execute("SELECT * FROM profiles WHERE id = ?", (pid,)).fetchone())
        finally:
            conn.close()

    def dump(self):
        """Everything the sync could touch, to prove nothing changed."""
        conn = self.connect()
        try:
            return {table: [tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()]
                    for table in ("all_account_info", "profiles", "transactions")}
        finally:
            conn.close()

    def plan(self, *accounts):
        conn = self.connect()
        try:
            return sync.build_plan(conn, _snapshot(*accounts))
        finally:
            conn.close()

    def set_import(self, moment):
        conn = self.connect()
        conn.execute("UPDATE broker_accounts SET last_seen = ? WHERE profile_id = ?",
                     (moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), ALPHA))
        conn.commit()
        conn.close()


def _rows(plan, pid=ALPHA):
    account = next(a for a in plan["accounts"] if a["profile_id"] == pid)
    return {row["ticker"]: row for row in account["rows"]}, account


# ── Plan ────────────────────────────────────────────────────────────────────

class PlanTest(_Db):
    def test_changed_count_keeps_cost_per_share(self):
        rows, account = _rows(self.plan(_account(positions=[_position("ABC", 6), _position("OLD", 3)])))
        self.assertEqual(rows["ABC"]["status"], "changed")
        self.assertTrue(rows["ABC"]["applicable"])
        self.assertEqual(rows["ABC"]["difference"], 1)
        self.assertEqual(rows["ABC"]["cost_per_share"], 20.0)
        self.assertEqual(rows["ABC"]["new_total_cost"], 120.0)
        self.assertEqual(rows["OLD"]["status"], "match")
        self.assertEqual(account["account"], "...1111")

    def test_newer_import_wins(self):
        self.set_import(NOW)  # imported after SnapTrade's data (an hour old)
        rows, account = _rows(self.plan(_account(positions=[_position("ABC", 6), _position("OLD", 3)])))
        self.assertFalse(rows["ABC"]["applicable"])
        self.assertIn("newer", account["shares_note"])
        self.assertFalse(account["cash"]["applicable"])

    def test_older_import_lets_snaptrade_apply(self):
        self.set_import(NOW - timedelta(days=2))
        rows, _ = _rows(self.plan(_account(positions=[_position("ABC", 6), _position("OLD", 3)])))
        self.assertTrue(rows["ABC"]["applicable"])

    def test_cash_written_by_a_file_counts_as_an_import(self):
        conn = self.connect()
        conn.execute("UPDATE profiles SET cash_source = 'schwab', cash_updated_at = ? WHERE id = ?",
                     (datetime.now().isoformat(), ALPHA))
        conn.commit()
        conn.close()
        _, account = _rows(self.plan(_account(positions=[_position("ABC", 6)])))
        self.assertIn("newer", account["shares_note"])

    def test_manual_cash_is_not_an_import(self):
        conn = self.connect()
        conn.execute("UPDATE profiles SET cash_source = 'manual', cash_updated_at = ? WHERE id = ?",
                     (datetime.now().isoformat(), ALPHA))
        conn.commit()
        conn.close()
        _, account = _rows(self.plan(_account(positions=[_position("ABC", 6)])))
        self.assertIsNone(account["shares_note"])

    def test_missing_ticker_removable_but_not_when_schwab_returned_nothing(self):
        rows, _ = _rows(self.plan(_account(positions=[_position("ABC", 5)])))
        self.assertEqual(rows["OLD"]["status"], "missing")
        self.assertTrue(rows["OLD"]["applicable"])
        rows, _ = _rows(self.plan(_account(positions=[])))
        self.assertFalse(rows["OLD"]["applicable"])
        self.assertFalse(rows["ABC"]["applicable"])

    def test_options_bonds_and_odd_units_are_not_synced(self):
        self.hold(ALPHA, "912828XX0", 10, 98.0, 99.0)
        positions = [_position("ABC", 5), _position("OLD", 3), _position("912828XX0", 10000, kind="bond"),
                     _position("ABC 270115C00010000", 1, kind="option"), _position("NAN", float("nan")),
                     _position("SHORT", -4), _position("CADX", 3, currency="CAD")]
        rows, account = _rows(self.plan(_account(positions=positions)))
        self.assertEqual(rows["912828XX0"]["status"], "not_supported")
        self.assertFalse(rows["912828XX0"]["applicable"])
        for symbol in ("NAN", "SHORT", "CADX"):
            self.assertNotIn(symbol, rows)
        self.assertEqual(len(account["skipped"]), 5)

    def test_new_ticker_needs_a_believable_cost_per_share(self):
        positions = [_position("ABC", 5), _position("OLD", 3), _position("NEW", 4, price=10, cost=9.5),
                     _position("TOTL", 4, price=10, cost=400), _position("NOCO", 4, cost=None),
                     _position("BAD;SYM", 4)]
        rows, _ = _rows(self.plan(_account(positions=positions)))
        self.assertTrue(rows["NEW"]["applicable"])
        self.assertEqual(rows["NEW"]["schwab_cost_per_share"], 9.5)
        self.assertFalse(rows["TOTL"]["applicable"])
        self.assertFalse(rows["NOCO"]["applicable"])
        self.assertFalse(next(r for t, r in rows.items() if t.startswith("BAD"))["applicable"])

    def test_cash_difference_and_foreign_cash(self):
        _, account = _rows(self.plan(_account(positions=[_position("ABC", 5)], cash=12.5)))
        self.assertEqual(account["cash"]["difference"], 2.5)
        self.assertTrue(account["cash"]["applicable"])
        _, account = _rows(self.plan(_account(positions=[_position("ABC", 5)], cash_currency="CAD")))
        self.assertFalse(account["cash"]["applicable"])

    def test_broken_connection_or_unknown_freshness_blocks_everything(self):
        rows, account = _rows(self.plan(_account(positions=[_position("ABC", 6)], disabled=True)))
        self.assertFalse(rows["ABC"]["applicable"])
        self.assertFalse(account["cash"]["applicable"])
        rows, account = _rows(self.plan(_account(positions=[_position("ABC", 6)], as_of=None)))
        self.assertFalse(rows["ABC"]["applicable"])
        self.assertFalse(account["cash"]["applicable"])

    def test_two_accounts_for_one_portfolio_are_both_refused(self):
        plan = self.plan(_account(positions=[_position("ABC", 6)]), _account(positions=[_position("ABC", 7)]))
        self.assertTrue(all(a["blocked"] for a in plan["accounts"]))

    def test_plan_writes_nothing(self):
        before = self.dump()
        self.plan(_account(positions=[_position("ABC", 6), _position("NEW", 2)]))
        self.assertEqual(self.dump(), before)


# ── Selection ───────────────────────────────────────────────────────────────

class SelectionTest(unittest.TestCase):
    def ok(self, **entry):
        base = {"profile_id": ALPHA, "items": [{"ticker": "ABC", "action": "update"}]}
        return {"accounts": [{**base, **entry}]}

    def test_rejects_malformed_requests(self):
        bad = [None, [], {"accounts": "x"}, {"accounts": [{}]}, self.ok(profile_id="2"), self.ok(profile_id=True),
               self.ok(profile_id=1), self.ok(profile_id=-3),
               self.ok(items=[{"ticker": "A'; DROP TABLE x;--", "action": "update"}]),
               self.ok(items=[{"ticker": "ABC", "action": "delete_all"}]),
               self.ok(items=[{"ticker": "ABC", "action": "update"}, {"ticker": "abc", "action": "add"}]),
               self.ok(items=[{"ticker": f"T{i}", "action": "update"} for i in range(sync.MAX_TICKERS + 1)]),
               {"accounts": [self.ok()["accounts"][0]] * 2}, self.ok(items=[], cash=False),
               {"accounts": [{"profile_id": i, "cash": True} for i in range(2, sync.MAX_ACCOUNTS + 3)]}]
        for data in bad:
            with self.subTest(data=str(data)[:80]), self.assertRaises(sync.SyncError):
                sync.parse_selection(data)

    def test_cash_must_be_exactly_true(self):
        chosen = sync.parse_selection(self.ok(cash="yes"))
        self.assertFalse(chosen[0]["cash"])


# ── Routes ──────────────────────────────────────────────────────────────────

class RouteTest(_Db):
    def setUp(self):
        super().setUp()
        # ABC changed, OLD sold at Schwab (missing), NEW bought at Schwab.
        self.snapshot = _snapshot(_account(positions=[_position("ABC", 6), _position("NEW", 4, price=10, cost=9.5)]))
        self.backup_calls = []
        mock.patch.object(app_module, "_create_import_backup",
                          side_effect=lambda profile_id=None: self.backup_calls.append(profile_id) or "b.db").start()
        mock.patch.object(st, "snapshot", side_effect=lambda: json.loads(json.dumps(self.snapshot))).start()

    def preview(self):
        response = self.client.get("/api/snaptrade/sync")
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def apply(self, accounts, status=200):
        response = self.client.post("/api/snaptrade/sync/apply", json={"accounts": accounts})
        self.assertEqual(response.status_code, status, response.get_json())
        return response.get_json()

    @staticmethod
    def item(row, action):
        return {"ticker": row["ticker"], "action": action, "app_quantity": row["app_quantity"],
                "schwab_quantity": row["schwab_quantity"]}

    def test_preview_writes_nothing(self):
        before = self.dump()
        plan = self.preview()
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.backup_calls, [])
        self.assertEqual({r["ticker"]: r["status"] for r in plan["accounts"][0]["rows"]}["ABC"], "changed")

    def test_apply_sets_only_what_was_chosen(self):
        plan = self.preview()
        rows = {r["ticker"]: r for r in plan["accounts"][0]["rows"]}
        result = self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "update")], "cash": True,
                              "expected_cash": {"app": 10.0, "schwab": 12.5}}])
        self.assertEqual(len(result["applied"]), 2)
        abc = self.holding("ABC")
        self.assertEqual(abc["quantity"], 6)
        self.assertEqual(abc["base_quantity"], 6)
        self.assertEqual(abc["price_paid"], 20.0)        # cost per share kept
        self.assertEqual(abc["purchase_value"], 120.0)   # total follows the shares
        self.assertEqual(abc["current_value"], 60.0)
        self.assertIsNone(self.holding("NEW"))           # not chosen
        self.assertIsNotNone(self.holding("OLD"))
        profile = self.profile()
        self.assertEqual(profile["cash_value"], 12.5)
        self.assertEqual(profile["cash_source"], sync.SYNC_SOURCE)
        self.assertEqual(self.backup_calls, [None])
        conn = self.connect()
        txns = conn.execute("SELECT ticker, shares FROM transactions").fetchall()
        conn.close()
        self.assertEqual([tuple(t) for t in txns], [("ABC", 5)])  # history untouched

    def test_add_and_remove_when_ticked(self):
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        self.apply([{"profile_id": ALPHA, "items": [self.item(rows["NEW"], "add"), self.item(rows["OLD"], "remove")]}])
        new = self.holding("NEW")
        self.assertEqual((new["quantity"], new["price_paid"], new["purchase_value"]), (4, 9.5, 38.0))
        self.assertIsNone(self.holding("OLD"))

    def test_request_numbers_are_never_written(self):
        before = self.dump()
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        forged = dict(self.item(rows["ABC"], "update"), schwab_quantity=999)
        result = self.apply([{"profile_id": ALPHA, "items": [forged], "cash": True,
                              "expected_cash": {"app": 10.0, "schwab": 1e9}}])
        self.assertEqual(result["applied"], [])
        self.assertEqual(len(result["skipped"]), 2)
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.backup_calls, [])

    def test_wrong_action_for_a_row_is_skipped(self):
        before = self.dump()
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        result = self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "remove")]}])
        self.assertEqual(result["applied"], [])
        self.assertEqual(self.dump(), before)

    def test_portfolio_outside_the_snapshot_is_refused(self):
        before = self.dump()
        for pid in (BETA, CHILD, 99):
            body = self.apply([{"profile_id": pid, "items": [{"ticker": "ABC", "action": "update",
                                                              "app_quantity": 5, "schwab_quantity": 6}]}], 400)
            self.assertIn("not one of Owner's Schwab portfolios", body["error"])
        self.assertEqual(self.dump(), before)

    def test_changed_since_review_is_skipped(self):
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        self.snapshot["accounts"][0]["positions"]["positions"][0]["units"] = 7
        result = self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "update")]}])
        self.assertEqual(result["applied"], [])
        self.assertEqual(self.holding("ABC")["quantity"], 5)

    def test_newer_import_blocks_apply(self):
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        self.set_import(NOW)
        result = self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "update")]}])
        self.assertEqual(result["applied"], [])
        self.assertEqual(self.holding("ABC")["quantity"], 5)

    def test_a_failed_write_changes_nothing_and_hides_details(self):
        before = self.dump()
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        with mock.patch.object(app_module, "_delete_profile_ticker_records",
                               side_effect=sqlite3.OperationalError("secret internals")):
            body = self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "update"),
                                                              self.item(rows["OLD"], "remove")]}], 500)
        self.assertNotIn("secret", json.dumps(body))
        self.assertEqual(self.dump(), before)

    def test_totals_failing_after_commit_is_reported_not_hidden(self):
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        with mock.patch.object(app_module, "populate_holdings", side_effect=RuntimeError("boom")):
            result = self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "update")]}])
        self.assertEqual(self.holding("ABC")["quantity"], 6)
        self.assertIn("saved", result["warning"])
        self.assertNotIn("boom", json.dumps(result))

    def test_long_schwab_description_is_capped(self):
        self.snapshot["accounts"][0]["positions"]["positions"][1]["description"] = "x" * 5000
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        self.assertEqual(len(rows["NEW"]["description"]), sync.MAX_DESCRIPTION)
        self.apply([{"profile_id": ALPHA, "items": [self.item(rows["NEW"], "add")]}])
        self.assertEqual(len(self.holding("NEW")["description"]), sync.MAX_DESCRIPTION)

    def test_no_backup_means_no_write(self):
        before = self.dump()
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        with mock.patch.object(app_module, "_create_import_backup", return_value=None):
            self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "update")]}], 400)
        self.assertEqual(self.dump(), before)

    def test_one_apply_at_a_time(self):
        rows = {r["ticker"]: r for r in self.preview()["accounts"][0]["rows"]}
        self.assertTrue(sync._APPLY_LOCK.acquire(blocking=False))
        try:
            body = self.apply([{"profile_id": ALPHA, "items": [self.item(rows["ABC"], "update")]}], 400)
        finally:
            sync._APPLY_LOCK.release()
        self.assertIn("already", body["error"])
        self.assertEqual(self.holding("ABC")["quantity"], 5)

    def test_oversized_and_non_json_bodies_are_refused(self):
        response = self.client.post("/api/snaptrade/sync/apply", data="x" * (300 * 1024),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 413)
        response = self.client.post("/api/snaptrade/sync/apply", data="not json", content_type="text/plain")
        self.assertEqual(response.status_code, 400)

    def test_only_get_and_post_where_expected(self):
        self.assertEqual(self.client.post("/api/snaptrade/sync").status_code, 405)
        self.assertEqual(self.client.get("/api/snaptrade/sync/apply").status_code, 405)


class SnapshotToPlanTest(_Db):
    """End to end through snaptrade_personal: Owner's Schwab accounts only, and no key in the output."""

    def test_only_owner_schwab_accounts_and_no_key(self):
        st.save_key(CLIENT_ID, CONSUMER_KEY)
        st.set_enabled(True)

        def reply(payload):
            return SimpleNamespace(response=SimpleNamespace(data=json.dumps(payload).encode()))

        calls = []

        def method(name, payload_for):
            def call(timeout=None, **kwargs):
                calls.append((name, kwargs.get("account_id")))
                return reply(payload_for(kwargs.get("account_id")))
            return call

        accounts = [{"kind": "investment", "id": f"acct-{n}", "connection_id": "conn", "display_name": n,
                     "masked_account_number": f"XXXX{n}"} for n in ("1111", "3333", "9999")]
        positions = {"results": [{"instrument": {"symbol": "ABC", "kind": "etf"}, "units": "6", "price": "10",
                                  "cost_basis": "9", "currency": "USD"}],
                     "data_freshness": {"as_of": FRESH}}
        fake = SimpleNamespace(
            connections=SimpleNamespace(list_brokerage_authorizations=method(
                "connections", lambda _: [{"id": "conn", "brokerage": {"slug": "SCHWAB"}, "disabled": False}])),
            account_information=SimpleNamespace(
                list_all_user_accounts=method("accounts", lambda _: {"results": accounts}),
                get_account_balances_v2=method("balances", lambda _: {
                    "cash": [{"amount": "12.50", "currency": "USD"}], "data_freshness": {"as_of": FRESH}}),
                get_all_account_positions=method("positions", lambda _: positions)))
        with mock.patch.object(st, "_client", lambda: fake):
            response = self.client.get("/api/snaptrade/sync")
        body = response.get_json()
        self.assertEqual(response.status_code, 200, body)
        self.assertEqual([a["profile_id"] for a in body["accounts"]], [ALPHA])
        fetched = {acct for name, acct in calls if name in ("balances", "positions")}
        self.assertEqual(fetched, {"acct-1111"})  # Child (...3333) and unknown (...9999) never fetched
        text = json.dumps(body)
        self.assertNotIn(CONSUMER_KEY, text)
        self.assertNotIn(CLIENT_ID, text)
        self.assertNotIn("XXXX1111", text)  # only the last digits are shown


# ── Never distributed ───────────────────────────────────────────────────────

class NeverDistributedTest(unittest.TestCase):
    def read(self, path):
        return (ROOT / path).read_text(encoding="utf-8")

    def test_every_build_excludes_the_sync_module(self):
        workflow = [line for line in self.read(".github/workflows/build-installer.yml").splitlines()
                    if re.match(r"\s*(run:\s*)?pyinstaller\s", line)]
        self.assertEqual(len(workflow), 2)
        script = re.sub(r'["\',]', " ", self.read("scripts/build-backend.ps1"))
        for command in (*workflow, script):
            self.assertRegex(command, r"--exclude-module\s+snaptrade_sync(\s|$)")
            self.assertNotRegex(command, r"--hidden-import\s+snaptrade_sync(\s|$)")
        excludes = re.search(r"excludes=\[(.*?)\]", self.read("backend/backend.spec")).group(1)
        self.assertIn("'snaptrade_sync'", excludes)

    def test_refuses_to_load_in_a_packaged_app(self):
        code = ("import sys; sys.frozen = True\n"
                "try:\n    import snaptrade_sync\nexcept ImportError:\n    print('ok')\n")
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "backend", capture_output=True,
                              text=True, timeout=120, env={**os.environ})
        self.assertEqual(done.stdout.strip(), "ok", done.stderr[-2000:])

    def test_interface_is_dev_only(self):
        source = self.read("src/components/SnapTradeSyncCard.jsx")
        self.assertIn("/api/snaptrade/sync", source)
        settings = self.read("src/pages/Settings.jsx")
        self.assertIn("{SNAPTRADE_DATA && <SnapTradeSyncCard />}", settings)
        self.assertNotIn("SnapTradeSyncCard", settings.replace("{SNAPTRADE_DATA && <SnapTradeSyncCard />}", "")
                         .replace("import SnapTradeSyncCard from '../components/SnapTradeSyncCard'", ""))


if __name__ == "__main__":
    unittest.main()
