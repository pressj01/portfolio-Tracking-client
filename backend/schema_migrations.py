"""Versioned schema migrations for the SQLite database.

``database.ensure_tables_exist`` stays the baseline: it creates every table a
fresh install needs and carries the historical create-if-missing upgrades.
Changes from here on go in MIGRATIONS below, as numbered steps that run once,
in order, and are recorded in the ``schema_migrations`` table.

Adding a migration
------------------
1. Write a function that takes a sqlite3 connection and changes the schema or
   data. Don't commit inside it; the runner wraps each step in a savepoint, so
   a step that fails is rolled back completely (DDL included) and isn't
   recorded.
2. Append ``Migration(<next number>, "<short name>", <function>)`` to
   MIGRATIONS. Never renumber, reorder or edit a migration that has shipped:
   databases that already ran it won't run it again. Fix forward with a new
   one.
3. Add a test that runs it on a database built by ``ensure_tables_exist``
   (see test_schema_migrations.py).

Migrations run at the end of ``ensure_tables_exist``, after every table it
creates, so a step can read any of them. If a step fails, later steps are not
attempted and the error is raised; the database keeps every step before it.
"""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass
from typing import Callable

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: Callable


def _baseline(conn):
    """Version 1: the schema as ensure_tables_exist builds it. Nothing to do;
    recording it marks where versioned migrations start."""


def _distribution_health_log(conn):
    """Version 2: each income fund's Distribution Health status per day, so the
    Action Center can flag a fund whose status got worse
    (distribution_health.record_statuses / worsened)."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS distribution_health_log (
            ticker      TEXT NOT NULL,
            observed_on TEXT NOT NULL,
            status      TEXT NOT NULL,
            reasons     TEXT,
            PRIMARY KEY (ticker, observed_on)
        )
    """)


def _regime_prediction_source(conn):
    """Version 3: mark each regime prediction as 'live' (logged the week it was
    made) or 'replay' (rebuilt later from past weeks for the Band check,
    regime_replay). Brier scores read live rows only."""
    conn.execute("ALTER TABLE regime_predictions ADD COLUMN source TEXT NOT NULL DEFAULT 'live'")


def _option_positioning(conn):
    conn.execute("""
        CREATE TABLE option_positioning_daily (
            observed_on TEXT PRIMARY KEY,
            report TEXT NOT NULL
        )
    """)


def _portfolio_guardrails(conn):
    conn.execute("""
        CREATE TABLE portfolio_guardrails (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_key TEXT NOT NULL,
            metric TEXT NOT NULL,
            ticker TEXT NOT NULL DEFAULT '',
            threshold REAL NOT NULL,
            priority TEXT NOT NULL,
            notify INTEGER NOT NULL DEFAULT 1,
            enabled INTEGER NOT NULL DEFAULT 1,
            snooze_until TEXT,
            UNIQUE(scope_key, metric, ticker, threshold)
        )
    """)


def _holding_refresh_status(conn):
    """Latest provider result for each position, including unsuccessful lookups."""
    conn.execute("""
        CREATE TABLE holding_refresh_status (
            profile_id INTEGER NOT NULL,
            ticker TEXT NOT NULL,
            checked_at TEXT NOT NULL,
            price REAL,
            price_date TEXT,
            dividends_known INTEGER NOT NULL,
            PRIMARY KEY (profile_id, ticker)
        )
    """)


def _income_forecasts(conn):
    """Keep the first calendar seen for each month and set of accounts."""
    conn.execute("""
        CREATE TABLE income_forecasts (
            account_ids TEXT NOT NULL,
            month TEXT NOT NULL,
            captured_on TEXT NOT NULL,
            payments TEXT NOT NULL,
            PRIMARY KEY (account_ids, month)
        )
    """)


def _investment_decisions(conn):
    conn.execute("""
        CREATE TABLE investment_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_type TEXT NOT NULL, scope_id INTEGER NOT NULL,
            kind TEXT NOT NULL, decided TEXT NOT NULL, review TEXT NOT NULL,
            original TEXT NOT NULL, chosen TEXT NOT NULL, cents INTEGER NOT NULL,
            rationale TEXT NOT NULL, expectations TEXT NOT NULL,
            notes TEXT NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("CREATE INDEX decision_scope ON investment_decisions(scope_type, scope_id, decided)")


def _decision_trade_prices(conn):
    conn.execute("ALTER TABLE investment_decisions ADD COLUMN buy_price REAL")
    conn.execute("ALTER TABLE investment_decisions ADD COLUMN sell_price REAL")


def _journal_trade_details(conn):
    conn.execute("ALTER TABLE investment_decisions ADD COLUMN trade_details TEXT NOT NULL DEFAULT '{}'")


def _valuation_snapshots(conn):
    """Version 11: the Stock Valuation screen's fair value, one row per stock per
    day, so its 12-month targets and price cones can be scored a year later."""
    conn.execute("""
        CREATE TABLE valuation_snapshots (
            ticker TEXT NOT NULL, observed_on TEXT NOT NULL, price REAL,
            target REAL, target_low REAL, target_high REAL,
            intrinsic REAL, intrinsic_low REAL, intrinsic_high REAL, buy_below REAL,
            cone_p5 REAL, cone_p50 REAL, cone_p95 REAL,
            eps_fy0 REAL, eps_fy1 REAL, estimates_source TEXT, cyclicality INTEGER,
            details TEXT NOT NULL DEFAULT '{}',
            PRIMARY KEY (ticker, observed_on)
        )
    """)


def _broker_accounts(conn):
    """Version 12: which broker account each portfolio imports from, kept as
    the account number's last digits only (broker_accounts.py)."""
    conn.execute("""
        CREATE TABLE broker_accounts (
            broker TEXT NOT NULL, account_ref TEXT NOT NULL,
            profile_id INTEGER NOT NULL, label TEXT,
            first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
            PRIMARY KEY (broker, account_ref)
        )
    """)


MIGRATIONS = [
    Migration(1, "baseline", _baseline),
    Migration(2, "distribution_health_log", _distribution_health_log),
    Migration(3, "regime_prediction_source", _regime_prediction_source),
    Migration(4, "option_positioning_daily", _option_positioning),
    Migration(5, "portfolio_guardrails", _portfolio_guardrails),
    Migration(6, "holding_refresh_status", _holding_refresh_status),
    Migration(7, "income_forecasts", _income_forecasts),
    Migration(8, "investment_decisions", _investment_decisions),
    Migration(9, "decision_trade_prices", _decision_trade_prices),
    Migration(10, "journal_trade_details", _journal_trade_details),
    Migration(11, "valuation_snapshots", _valuation_snapshots),
    Migration(12, "broker_accounts", _broker_accounts),
]


def ensure_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version    INTEGER PRIMARY KEY,
            name       TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
    """)


def applied_versions(conn):
    ensure_table(conn)
    return {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}


def pending(conn, migrations=None):
    done = applied_versions(conn)
    return [m for m in sorted(migrations or MIGRATIONS, key=lambda m: m.version) if m.version not in done]


def _check(migrations):
    versions = [m.version for m in migrations]
    if len(set(versions)) != len(versions):
        raise ValueError("Duplicate migration version")
    if any(v < 1 for v in versions):
        raise ValueError("Migration versions start at 1")


def run_migrations(conn, migrations=None):
    """Apply pending migrations in order. Returns the versions applied."""
    migrations = list(migrations or MIGRATIONS)
    _check(migrations)
    if conn.in_transaction:
        conn.commit()
    applied = []
    for m in pending(conn, migrations):
        conn.execute(f"SAVEPOINT migration_{m.version}")
        try:
            m.apply(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (m.version, m.name, datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")),
            )
        except Exception:
            conn.execute(f"ROLLBACK TO SAVEPOINT migration_{m.version}")
            conn.execute(f"RELEASE SAVEPOINT migration_{m.version}")
            if conn.in_transaction:
                conn.commit()
            log.exception("Schema migration %s (%s) failed; later migrations were not run", m.version, m.name)
            raise
        conn.execute(f"RELEASE SAVEPOINT migration_{m.version}")
        if conn.in_transaction:
            conn.commit()
        applied.append(m.version)
        log.info("Applied schema migration %s (%s)", m.version, m.name)
    return applied


def current_version(conn):
    done = applied_versions(conn)
    return max(done) if done else 0
