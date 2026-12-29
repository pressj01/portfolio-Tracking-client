"""Versioned schema migrations: run once, in order, atomically."""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import database  # noqa: E402
import schema_migrations as sm  # noqa: E402


def _cols(conn, table):
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


class _DbCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.conn = sqlite3.connect(self.tmp.name)

    def tearDown(self):
        self.conn.close()
        try:
            Path(self.tmp.name).unlink(missing_ok=True)
        except PermissionError:
            pass


class BaselineTests(_DbCase):
    def test_positioning_history_survives_restart(self):
        database.ensure_tables_exist(self.conn)
        self.conn.execute("INSERT INTO option_positioning_daily VALUES ('2026-12-11', '{}')")
        database.ensure_tables_exist(self.conn)
        self.assertEqual(self.conn.execute("SELECT * FROM option_positioning_daily").fetchall(),
                         [('2026-12-11', '{}')])

    def test_activity_review_is_opt_in_and_does_not_rewrite_history(self):
        from unittest.mock import patch
        with patch.object(sm, "MIGRATIONS", sm.MIGRATIONS[:16]):
            database.ensure_tables_exist(self.conn)
        self.conn.execute("INSERT INTO account_activity (activity_date,activity_type,dedupe_hash) VALUES ('2026-09-03','OTHER','row')")
        self.assertEqual(sm.run_migrations(self.conn), [m.version for m in sm.MIGRATIONS[16:]])
        self.assertEqual(self.conn.execute("SELECT reviewed_at,performance_treatment FROM account_activity").fetchone(), (None,'REVIEW'))
        self.assertEqual(self.conn.execute("SELECT futures_sweep_treatment FROM profiles LIMIT 1").fetchone(), ('REVIEW',))
        self.assertEqual(sm.run_migrations(self.conn), [])

    def test_theses_are_opt_in_for_existing_decisions(self):
        from unittest.mock import patch
        with patch.object(sm, "MIGRATIONS", sm.MIGRATIONS[:18]):
            database.ensure_tables_exist(self.conn)
        self.conn.execute("""INSERT INTO investment_decisions
            (scope_type, scope_id, kind, decided, review, original, chosen, cents, rationale, expectations, notes)
            VALUES ('profile', 1, 'Purchase', '2025-01-01', '2025-02-01', '', 'ABC', 100, 'test', 'test', '')""")
        self.assertIn(19, sm.run_migrations(self.conn))
        self.assertEqual(self.conn.execute("SELECT chosen,thesis_json FROM investment_decisions").fetchone(),
                         ("ABC", None))
        self.assertEqual(sm.run_migrations(self.conn), [])

    def test_deferrals_are_unique_per_portfolio(self):
        database.ensure_tables_exist(self.conn)
        add = "INSERT INTO action_deferrals VALUES (?, 'metadata', NULL)"
        for scope in ("profile:1", "aggregate:1"):
            self.conn.execute(add, (scope,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(add, ("profile:1",))

    def test_fresh_database_records_the_baseline(self):
        database.ensure_tables_exist(self.conn)
        rows = self.conn.execute("SELECT version, name FROM schema_migrations").fetchall()
        self.assertEqual(rows, [(m.version, m.name) for m in sm.MIGRATIONS])
        self.assertEqual(rows[0], (1, "baseline"))
        self.assertEqual(sm.current_version(self.conn), max(m.version for m in sm.MIGRATIONS))

    def test_running_again_applies_nothing(self):
        database.ensure_tables_exist(self.conn)
        database.ensure_tables_exist(self.conn)
        self.assertEqual(sm.run_migrations(self.conn), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0],
                         len(sm.MIGRATIONS))

    def test_shipped_migrations_are_well_formed(self):
        versions = [m.version for m in sm.MIGRATIONS]
        self.assertEqual(versions, sorted(versions))
        self.assertEqual(versions, list(range(1, len(versions) + 1)))


class ShippedMigrationTests(_DbCase):
    def test_first_income_forecast_survives_restart(self):
        database.ensure_tables_exist(self.conn)
        self.assertIn(7, sm.applied_versions(self.conn))
        self.conn.execute("""INSERT INTO income_forecasts (account_ids, month, captured_on, payments)
                             VALUES ('2,3', '2027-01', '2026-12-16', '[]')""")
        database.ensure_tables_exist(self.conn)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("""INSERT INTO income_forecasts (account_ids, month, captured_on, payments)
                                 VALUES ('2,3', '2027-01', '2026-12-20', '[]')""")
        self.assertEqual(self.conn.execute("SELECT captured_on FROM income_forecasts").fetchone()[0],
                         "2026-12-16")

    def test_saved_calendar_forecasts_gain_an_empty_trailing_slot(self):
        from unittest.mock import patch
        with patch.object(sm, "MIGRATIONS", sm.MIGRATIONS[:19]):
            database.ensure_tables_exist(self.conn)
        self.conn.execute("""INSERT INTO income_forecasts (account_ids, month, captured_on, payments)
                             VALUES ('2', '2027-01', '2026-12-16', '[]')""")
        self.assertIn(20, sm.run_migrations(self.conn))
        self.assertEqual(self.conn.execute(
            "SELECT captured_on, trailing, trailing_captured_on FROM income_forecasts"
        ).fetchone(), ("2026-12-16", None, None))
        self.assertEqual(sm.run_migrations(self.conn), [])

    def test_holding_refresh_status_survives_restart(self):
        database.ensure_tables_exist(self.conn)
        self.conn.execute("""INSERT INTO holding_refresh_status
                             VALUES (2, 'ABC', '2026-12-14T10:00:00', NULL, NULL, 0)""")
        database.ensure_tables_exist(self.conn)
        self.assertIn(6, sm.applied_versions(self.conn))
        self.assertEqual(self.conn.execute(
            "SELECT ticker, price, dividends_known FROM holding_refresh_status"
        ).fetchall(), [('ABC', None, 0)])

    def test_portfolio_guardrails_preserve_existing_rules(self):
        database.ensure_tables_exist(self.conn)
        self.conn.execute("""INSERT INTO portfolio_guardrails(scope_key,metric,threshold,priority)
                             VALUES ('profile:1','weight',8,'warning')""")
        database.ensure_tables_exist(self.conn)
        self.assertEqual(self.conn.execute(
            "SELECT threshold,enabled,notify,snooze_until FROM portfolio_guardrails").fetchall(),
            [(8, 1, 1, None)])
        self.assertIn(5, sm.applied_versions(self.conn))

    def test_valuation_snapshots_keep_one_row_per_stock_per_day(self):
        database.ensure_tables_exist(self.conn)
        self.assertIn(11, sm.applied_versions(self.conn))
        row = "INSERT OR REPLACE INTO valuation_snapshots (ticker, observed_on, target) VALUES ('ABC', '2026-12-21', ?)"
        self.conn.execute(row, (10.0,))
        self.conn.execute(row, (12.0,))
        database.ensure_tables_exist(self.conn)
        self.assertEqual(self.conn.execute("SELECT target, details FROM valuation_snapshots").fetchall(), [(12.0, "{}")])

    def test_distribution_health_log_table(self):
        database.ensure_tables_exist(self.conn)
        self.assertEqual(_cols(self.conn, "distribution_health_log"),
                         {"ticker", "observed_on", "status", "reasons"})

    def test_assistant_conversations_survive_restart(self):
        database.ensure_tables_exist(self.conn)
        self.assertEqual(_cols(self.conn, "assistant_conversations"),
                         {"id", "scope_key", "provider", "title", "created_at", "updated_at"})
        self.assertEqual(_cols(self.conn, "assistant_messages"),
                         {"id", "conversation_id", "role", "content", "model", "effort", "created_at", "sources"})
        self.conn.execute("""INSERT INTO assistant_conversations (scope_key, provider, title, created_at, updated_at)
                             VALUES ('profile:1', 'anthropic', 'Q?', 't', 't')""")
        self.conn.execute("""INSERT INTO assistant_messages (conversation_id, role, content, created_at)
                             VALUES (1, 'user', 'Q?', 't')""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("""INSERT INTO assistant_messages (conversation_id, role, content, created_at)
                                 VALUES (1, 'system', 'x', 't')""")
        self.conn.commit()
        database.ensure_tables_exist(self.conn)
        self.assertEqual(self.conn.execute("SELECT title FROM assistant_conversations").fetchall(), [("Q?",)])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM assistant_messages").fetchone()[0], 1)

    def test_regime_predictions_default_to_live(self):
        database.ensure_tables_exist(self.conn)
        self.conn.execute(
            """INSERT INTO regime_predictions (prediction_date, horizon, target_date,
               prob_q1, prob_q2, prob_q3, prob_q4) VALUES ('2026-01-02', '1_week', '2026-01-09', 1, 0, 0, 0)""")
        self.assertEqual(self.conn.execute("SELECT source FROM regime_predictions").fetchone()[0], "live")


class RunnerTests(_DbCase):
    def setUp(self):
        super().setUp()
        self.conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, a TEXT)")
        self.conn.execute("INSERT INTO t (a) VALUES ('x')")
        self.conn.commit()

    def test_pending_steps_run_in_version_order(self):
        order = []

        def add_column(c):
            c.execute("ALTER TABLE t ADD COLUMN b TEXT")
            order.append(2)

        steps = [
            sm.Migration(3, "third", lambda c: order.append(3)),
            sm.Migration(1, "first", lambda c: order.append(1)),
            sm.Migration(2, "second", add_column),
        ]
        self.assertEqual(sm.run_migrations(self.conn, steps), [1, 2, 3])
        self.assertEqual(order, [1, 2, 3])
        self.assertIn("b", _cols(self.conn, "t"))
        # Only new versions run later.
        steps.append(sm.Migration(4, "fourth", lambda c: order.append(4)))
        self.assertEqual(sm.run_migrations(self.conn, steps), [4])
        self.assertEqual(order, [1, 2, 3, 4])

    def test_failed_step_is_rolled_back_and_stops_the_run(self):
        def half_done(c):
            c.execute("ALTER TABLE t ADD COLUMN c TEXT")
            c.execute("UPDATE t SET a = 'changed'")
            raise RuntimeError("boom")

        ran_after = []
        steps = [
            sm.Migration(1, "ok", lambda c: c.execute("CREATE TABLE u (id INTEGER)")),
            sm.Migration(2, "bad", half_done),
            sm.Migration(3, "after", lambda c: ran_after.append(True)),
        ]
        with self.assertLogs("schema_migrations", level="ERROR"), self.assertRaises(RuntimeError):
            sm.run_migrations(self.conn, steps)
        # Step 1 is kept; step 2 is fully undone, DDL included; step 3 never ran.
        self.assertEqual(sm.applied_versions(self.conn), {1})
        self.assertIn("u", {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master")})
        self.assertNotIn("c", _cols(self.conn, "t"))
        self.assertEqual(self.conn.execute("SELECT a FROM t").fetchone()[0], "x")
        self.assertEqual(ran_after, [])
        self.assertFalse(self.conn.in_transaction)
        # A fixed step 2 then runs on the next start, followed by step 3.
        steps[1] = sm.Migration(2, "fixed", lambda c: c.execute("ALTER TABLE t ADD COLUMN c TEXT"))
        self.assertEqual(sm.run_migrations(self.conn, steps), [2, 3])

    def test_open_transaction_is_committed_first(self):
        self.conn.execute("INSERT INTO t (a) VALUES ('y')")
        self.assertTrue(self.conn.in_transaction)
        sm.run_migrations(self.conn, [sm.Migration(1, "noop", lambda c: None)])
        other = sqlite3.connect(self.tmp.name)
        try:
            self.assertEqual(other.execute("SELECT COUNT(*) FROM t").fetchone()[0], 2)
        finally:
            other.close()

    def test_duplicate_versions_are_rejected(self):
        with self.assertRaises(ValueError):
            sm.run_migrations(self.conn, [sm.Migration(1, "a", lambda c: None), sm.Migration(1, "b", lambda c: None)])


if __name__ == "__main__":
    unittest.main()
