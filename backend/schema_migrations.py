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


def _renamed_ticker_duplicates(conn):
    """Version 13: drop trades and payments recorded twice across a rename.

    After a fund changed its ticker, a broker export reported the earlier
    history again under the new ticker, and the importer, matching on the exact ticker, stored
    each trade and payment a second time. A row under a fund's old ticker
    with a twin under its current ticker (same account, date and amounts) is
    that copy; the current ticker's row is kept. Imports now match across a
    fund's tickers (app._fund_spellings), so this does not recur.

    Pairs one to one: two identical fills under the old ticker and one under
    the new lose only one. A payment pair where one row is the refresh's
    estimate and the other came from the broker keeps the broker's, whichever
    ticker it is under: the estimate is the copy.
    """
    from market_symbols import _ACCOUNTING_SYMBOL_ALIASES

    for old, new in _ACCOUNTING_SYMBOL_ALIASES.items():
        if old == new:
            continue
        twins = conn.execute(
            """SELECT o.id, n.id,
                      LOWER(COALESCE(o.source, '')) = 'refresh_estimate',
                      LOWER(COALESCE(n.source, '')) = 'refresh_estimate'
                 FROM dividend_payments o
                 JOIN dividend_payments n
                   ON n.profile_id = o.profile_id AND n.payment_date = o.payment_date
                  AND UPPER(TRIM(n.ticker)) = ? AND ABS(n.amount - o.amount) < 0.015
                WHERE UPPER(TRIM(o.ticker)) = ?
                ORDER BY o.id, n.id""",
            (new, old),
        ).fetchall()
        _delete_paired(
            conn, "dividend_payments",
            [(o_id, n_id, n_id if n_estimate and not o_estimate else o_id)
             for o_id, n_id, o_estimate, n_estimate in twins],
        )
        twins = conn.execute(
            """SELECT o.id, n.id FROM transactions o
                 JOIN transactions n
                   ON n.profile_id = o.profile_id
                  AND SUBSTR(n.transaction_date, 1, 10) = SUBSTR(o.transaction_date, 1, 10)
                  AND UPPER(COALESCE(n.transaction_type, 'BUY')) = UPPER(COALESCE(o.transaction_type, 'BUY'))
                  AND UPPER(TRIM(n.ticker)) = ?
                  AND ABS(COALESCE(n.shares, 0) - COALESCE(o.shares, 0)) < 0.0001
                  AND ABS(COALESCE(n.price_per_share, 0) - COALESCE(o.price_per_share, 0)) < 0.01
                WHERE UPPER(TRIM(o.ticker)) = ?
                ORDER BY o.id, n.id""",
            (new, old),
        ).fetchall()
        _delete_paired(conn, "transactions", [(o_id, n_id, o_id) for o_id, n_id in twins])


def _delete_paired(conn, table, twins):
    """For each (old id, new id, id to delete) whose rows are both still
    unpaired, delete the chosen row."""
    used_old, used_new = set(), set()
    for old_id, new_id, doomed in twins:
        if old_id in used_old or new_id in used_new:
            continue
        used_old.add(old_id)
        used_new.add(new_id)
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (doomed,))


def _broker_cusip_symbols(conn):
    """Version 14: tickers the user chose for funds a broker exported by CUSIP
    (Health of Data). Loaded at startup into market_symbols, beside the
    built-in list, so imports store the ticker."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS broker_cusip_symbols (
            cusip       TEXT PRIMARY KEY,
            ticker      TEXT NOT NULL,
            description TEXT,
            created_at  TEXT NOT NULL
        )
    """)


def _assistant_conversations(conn):
    """Version 15: Ask Your Portfolio conversations, saved per profile or
    aggregate (scope_key 'profile:N' / 'aggregate:N', as the Action Center
    uses) so past ones can be reopened, continued and deleted
    (assistant_history). Only the questions and answers are kept: never an
    API key."""
    conn.execute("""
        CREATE TABLE assistant_conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_key TEXT NOT NULL,
            provider TEXT NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX assistant_conversation_scope ON assistant_conversations(scope_key, updated_at)")
    conn.execute("""
        CREATE TABLE assistant_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL REFERENCES assistant_conversations(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            model TEXT,
            effort TEXT,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX assistant_message_conversation ON assistant_messages(conversation_id, id)")


def _assistant_message_sources(conn):
    """Version 16: the web pages an Ask Your Portfolio answer cited when the
    user turned on Search the web, as a JSON list of {url, title}; NULL for
    answers given without a search."""
    conn.execute("ALTER TABLE assistant_messages ADD COLUMN sources TEXT")


def _activity_review(conn):
    """Keep explicit decisions on re-import. Futures coverage varies by account."""
    conn.execute("ALTER TABLE account_activity ADD COLUMN reviewed_at TEXT")
    conn.execute("""ALTER TABLE profiles ADD COLUMN futures_sweep_treatment TEXT
                    NOT NULL DEFAULT 'REVIEW'
                    CHECK(futures_sweep_treatment IN ('REVIEW','EXTERNAL_FLOW','NEUTRAL'))""")


def _action_deferrals(conn):
    conn.execute("""CREATE TABLE action_deferrals (
        scope_key TEXT NOT NULL,
        action_id TEXT NOT NULL,
        resume_on TEXT,
        PRIMARY KEY(scope_key, action_id)
    )""")


def _investment_theses(conn):
    conn.execute("ALTER TABLE investment_decisions ADD COLUMN thesis_json TEXT")


def _income_forecast_trailing(conn):
    """Version 20: freeze the trailing-year monthly rate beside each calendar
    snapshot, so Forecast Accuracy can keep scoring both income methods."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(income_forecasts)")}
    if "trailing" not in cols:
        conn.execute("ALTER TABLE income_forecasts ADD COLUMN trailing TEXT")
    if "trailing_captured_on" not in cols:
        conn.execute("ALTER TABLE income_forecasts ADD COLUMN trailing_captured_on TEXT")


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
    Migration(13, "renamed_ticker_duplicates", _renamed_ticker_duplicates),
    Migration(14, "broker_cusip_symbols", _broker_cusip_symbols),
    Migration(15, "assistant_conversations", _assistant_conversations),
    Migration(16, "assistant_message_sources", _assistant_message_sources),
    Migration(17, "activity_review", _activity_review),
    Migration(18, "action_deferrals", _action_deferrals),
    Migration(19, "investment_theses", _investment_theses),
    Migration(20, "income_forecast_trailing", _income_forecast_trailing),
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
