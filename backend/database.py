import hashlib
import os
import sqlite3
import sys

from config import get_connection


def _seed_db_candidates():
    """Return likely locations for bundled provider seed data."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "seed", "etf_providers.db"),
        os.path.join(os.getcwd(), "seed", "etf_providers.db"),
        os.path.join(os.getcwd(), "_internal", "seed", "etf_providers.db"),
    ]
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        candidates.append(os.path.join(bundle_dir, "seed", "etf_providers.db"))
    return candidates


ETF_PROVIDER_SEED_KEY = "etf_provider_seed_sha256"


def expand_owner_rollup_profile_ids(conn, profile_ids):
    """Replace Owner in a read scope with its source accounts, without duplicates.

    Owner stores a rollup copy of the holdings in profiles marked
    ``include_in_owner``.  Legacy aggregate configurations can still contain
    both Owner and one or more of those source profiles, which would otherwise
    count the copied position and the source position separately.
    """
    ids = list(dict.fromkeys(int(profile_id) for profile_id in (profile_ids or [])))
    if 1 not in ids:
        return ids

    try:
        rows = conn.execute(
            "SELECT id FROM profiles "
            "WHERE id != 1 AND include_in_owner = 1 ORDER BY id"
        ).fetchall()
    except sqlite3.OperationalError:
        # Narrow tests and migration-time callers may use a partial schema that
        # cannot represent an Owner rollup. Keep their literal scope intact.
        return ids

    source_ids = [int(row[0]) for row in rows]
    if not source_ids:
        return ids

    expanded = []
    for profile_id in ids:
        candidates = source_ids if profile_id == 1 else [profile_id]
        for candidate in candidates:
            if candidate not in expanded:
                expanded.append(candidate)
    return expanded


def _file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _has_unique_columns(conn, table, columns):
    expected = list(columns)
    for row in conn.execute(f"PRAGMA index_list({table})").fetchall():
        if not row[2]:
            continue
        index_name = str(row[1]).replace('"', '""')
        actual = [
            info[2]
            for info in conn.execute(f'PRAGMA index_info("{index_name}")').fetchall()
        ]
        if actual == expected:
            return True
    return False


def _create_holdings_table(conn, *, if_not_exists=False):
    qualifier = "IF NOT EXISTS " if if_not_exists else ""
    conn.execute(f"""
        CREATE TABLE {qualifier}holdings (
            ticker              TEXT NOT NULL,
            profile_id          INTEGER NOT NULL DEFAULT 1,
            description         TEXT,
            classification_type TEXT,
            quantity            REAL,
            price_paid          REAL,
            current_price       REAL,
            purchase_value      REAL,
            original_price_paid REAL,
            original_purchase_value REAL,
            broker_price_paid   REAL,
            broker_purchase_value REAL,
            current_value       REAL,
            gain_or_loss        REAL,
            gain_or_loss_percentage REAL,
            percent_change      REAL,
            purchase_date       TEXT,
            UNIQUE (ticker, profile_id)
        )
    """)


def _create_dividends_table(conn, *, if_not_exists=False):
    qualifier = "IF NOT EXISTS " if if_not_exists else ""
    conn.execute(f"""
        CREATE TABLE {qualifier}dividends (
            ticker                 TEXT NOT NULL,
            profile_id             INTEGER NOT NULL DEFAULT 1,
            div_frequency          TEXT,
            reinvest               TEXT,
            ex_div_date            TEXT,
            div_per_share          REAL,
            dividend_paid          REAL,
            estim_payment_per_year REAL,
            approx_monthly_income  REAL,
            annual_yield_on_cost   REAL,
            current_annual_yield   REAL,
            ytd_divs               REAL,
            total_divs_received    REAL,
            paid_for_itself        REAL,
            UNIQUE (ticker, profile_id)
        )
    """)


def _migrate_profile_mirror(conn, table, expected_columns, create_table):
    """Preserve a legacy mirror while replacing its ticker-only key."""
    info = conn.execute(f"PRAGMA table_info({table})").fetchall()
    columns = {row[1] for row in info}
    if "profile_id" in columns and _has_unique_columns(
        conn, table, ("ticker", "profile_id")
    ):
        return False

    legacy = f"_{table}_legacy_profile_migration"
    if conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (legacy,),
    ).fetchone():
        raise RuntimeError(f"Cannot migrate {table}: temporary table {legacy} exists")

    conn.execute(f'ALTER TABLE "{table}" RENAME TO "{legacy}"')
    create_table(conn)
    legacy_columns = {row[1] for row in info}
    destination = [name for name in expected_columns if name in legacy_columns]
    expressions = list(destination)
    if "profile_id" in legacy_columns:
        position = destination.index("profile_id")
        expressions[position] = "COALESCE(profile_id, 1)"
    else:
        destination.insert(1, "profile_id")
        expressions.insert(1, "1")
    conn.execute(
        f'''INSERT OR REPLACE INTO "{table}" ({", ".join(destination)})
            SELECT {", ".join(expressions)} FROM "{legacy}"
             WHERE ticker IS NOT NULL'''
    )
    conn.execute(f'DROP TABLE "{legacy}"')
    return True


def _seed_etf_provider_data(conn):
    """Load or refresh bundled ETF provider reference data.

    Older builds used INSERT OR IGNORE and bailed out once any fund row existed,
    so a newer backend/seed/etf_providers.db never applied. Upsert by provider
    name and (provider, symbol) so seed updates land without wiping user-added
    providers or funds the seed does not mention.
    """
    seed_path = next((p for p in _seed_db_candidates() if os.path.exists(p)), None)
    if not seed_path:
        return

    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    fingerprint = _file_sha256(seed_path)
    applied = conn.execute(
        "SELECT value FROM settings WHERE key = ?",
        (ETF_PROVIDER_SEED_KEY,),
    ).fetchone()
    applied_fingerprint = applied[0] if applied else None
    has_funds = conn.execute("SELECT COUNT(*) FROM etf_provider_funds").fetchone()[0]
    if has_funds and applied_fingerprint == fingerprint:
        return

    conn.execute("ATTACH DATABASE ? AS etf_seed", (seed_path,))
    try:
        seed_funds = conn.execute("SELECT COUNT(*) FROM etf_seed.etf_provider_funds").fetchone()[0]
        if not seed_funds:
            return
        conn.execute("""
            INSERT INTO etf_providers (provider, total_assets, num_funds, avg_expense)
            SELECT provider, total_assets, num_funds, avg_expense
              FROM etf_seed.etf_providers
            WHERE provider IS NOT NULL AND TRIM(provider) != ''
            ON CONFLICT(provider) DO UPDATE SET
                total_assets = excluded.total_assets,
                num_funds = excluded.num_funds,
                avg_expense = excluded.avg_expense
        """)
        conn.execute("""
            INSERT INTO etf_provider_funds
                (provider_id, symbol, fund_name, assets, div_yield, exp_ratio,
                 change_1y, annual_div, ex_div_date, frequency, payout_ratio, div_growth)
            SELECT p.id, s.symbol, s.fund_name, s.assets, s.div_yield, s.exp_ratio,
                   s.change_1y, s.annual_div, s.ex_div_date, s.frequency, s.payout_ratio, s.div_growth
              FROM etf_seed.etf_provider_funds s
              JOIN etf_seed.etf_providers sp ON sp.id = s.provider_id
              JOIN etf_providers p ON p.provider = sp.provider
             WHERE s.symbol IS NOT NULL AND TRIM(s.symbol) != ''
            ON CONFLICT(provider_id, symbol) DO UPDATE SET
                fund_name = excluded.fund_name,
                assets = excluded.assets,
                div_yield = excluded.div_yield,
                exp_ratio = excluded.exp_ratio,
                change_1y = excluded.change_1y,
                annual_div = excluded.annual_div,
                ex_div_date = excluded.ex_div_date,
                frequency = excluded.frequency,
                payout_ratio = excluded.payout_ratio,
                div_growth = excluded.div_growth
        """)
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (ETF_PROVIDER_SEED_KEY, fingerprint),
        )
        conn.commit()
    finally:
        conn.execute("DETACH DATABASE etf_seed")


def ensure_tables_exist(conn=None):
    """Create all tables if they don't already exist."""
    close = False
    if conn is None:
        conn = get_connection()
        close = True

    cur = conn.cursor()

    # Profile 1 is retained as an internal compatibility slot because older
    # databases and a number of historical records use it as the Owner scope.
    # New databases no longer expose that slot automatically: a user creates
    # Owner explicitly from Manage Portfolios.  Capture whether this database
    # already had profile 1 before adding the lifecycle column so upgrades keep
    # their existing Owner instead of making it disappear.
    _profiles_table_existed = bool(cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'profiles'"
    ).fetchone())
    _legacy_owner_existed = bool(
        _profiles_table_existed
        and cur.execute("SELECT 1 FROM profiles WHERE id = 1").fetchone()
    )

    # ── profiles ───────────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            name             TEXT NOT NULL,
            broker_source    TEXT,
            include_in_owner INTEGER NOT NULL DEFAULT 0,
            positions_managed INTEGER NOT NULL DEFAULT 0,
            display_order    INTEGER NOT NULL DEFAULT 0,
            hidden_from_selector INTEGER NOT NULL DEFAULT 0,
            is_user_owned    INTEGER NOT NULL DEFAULT 1,
            cash_value       REAL NOT NULL DEFAULT 0,
            cash_source      TEXT,
            cash_updated_at  TEXT,
            owner_active     INTEGER NOT NULL DEFAULT 0,
            created_at       TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Migration: add include_in_owner column if missing (existing databases)
    cols = [r[1] for r in cur.execute("PRAGMA table_info(profiles)").fetchall()]
    if "include_in_owner" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN include_in_owner INTEGER NOT NULL DEFAULT 0")
        cur.execute("UPDATE profiles SET include_in_owner = 1 WHERE id = 1")
    if "positions_managed" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN positions_managed INTEGER NOT NULL DEFAULT 0")
    if "display_order" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN display_order INTEGER NOT NULL DEFAULT 0")
    if "hidden_from_selector" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN hidden_from_selector INTEGER NOT NULL DEFAULT 0")
    if "broker_source" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN broker_source TEXT")
    if "is_user_owned" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN is_user_owned INTEGER NOT NULL DEFAULT 1")
    if "cash_value" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN cash_value REAL NOT NULL DEFAULT 0")
    if "cash_source" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN cash_source TEXT")
    if "cash_updated_at" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN cash_updated_at TEXT")
    if "owner_active" not in cols:
        cur.execute("ALTER TABLE profiles ADD COLUMN owner_active INTEGER NOT NULL DEFAULT 0")
        if _legacy_owner_existed:
            cur.execute("UPDATE profiles SET owner_active = 1 WHERE id = 1")
    cur.execute("""
        INSERT OR IGNORE INTO profiles
            (id, name, include_in_owner, positions_managed, display_order,
             hidden_from_selector, owner_active)
        VALUES (1, 'Owner', 1, 0, 1, 1, 0)
    """)
    # Existing databases and direct imports may not have assigned an order yet.
    # Initialize only unset rows so a saved custom order is never disturbed.
    cur.execute("UPDATE profiles SET display_order = id WHERE display_order = 0")
    cur.execute("UPDATE profiles SET is_user_owned = 1 WHERE id = 1")

    # ── shared cash-flow plans ───────────────────────────────────────────────
    # A plan belongs to either one portfolio profile or one aggregate. Keeping
    # the plan separate from its line items lets other tools (Distribution
    # Compare, Safe Withdrawal, etc.) reuse the same saved spending schedule.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cash_flow_plans (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            scope_type  TEXT NOT NULL CHECK (scope_type IN ('profile', 'aggregate')),
            scope_id    INTEGER NOT NULL,
            is_default  INTEGER NOT NULL DEFAULT 0,
            version     INTEGER NOT NULL DEFAULT 1,
            created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (scope_type, scope_id, name)
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_cash_flow_plans_scope
        ON cash_flow_plans (scope_type, scope_id, is_default)
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cash_flow_items (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id             INTEGER NOT NULL,
            kind                TEXT NOT NULL CHECK (kind IN ('expense', 'income')),
            name                TEXT NOT NULL,
            category            TEXT,
            amount_cents        INTEGER NOT NULL DEFAULT 0,
            frequency           TEXT NOT NULL DEFAULT 'monthly',
            start_date          TEXT NOT NULL,
            end_date            TEXT,
            due_date            TEXT,
            pay_date            TEXT,
            essential           INTEGER NOT NULL DEFAULT 0,
            tax_rate_pct        REAL,
            medicare_deduction_cents INTEGER NOT NULL DEFAULT 0,
            annual_change_pct   REAL,
            notes               TEXT,
            active              INTEGER NOT NULL DEFAULT 1,
            created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            carry_group_id      INTEGER
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_cash_flow_items_plan
        ON cash_flow_items (plan_id, kind, active)
    """)
    item_cols = [
        r[1] for r in cur.execute("PRAGMA table_info(cash_flow_items)").fetchall()
    ]
    if "due_date" not in item_cols:
        cur.execute("ALTER TABLE cash_flow_items ADD COLUMN due_date TEXT")
    if "pay_date" not in item_cols:
        cur.execute("ALTER TABLE cash_flow_items ADD COLUMN pay_date TEXT")
    if "medicare_deduction_cents" not in item_cols:
        cur.execute(
            "ALTER TABLE cash_flow_items ADD COLUMN medicare_deduction_cents "
            "INTEGER NOT NULL DEFAULT 0"
        )
    # An entry carried to the person's other portfolios and its copies share this
    # id (the original entry's), so a later edit or delete can reach them.
    if "carry_group_id" not in item_cols:
        cur.execute("ALTER TABLE cash_flow_items ADD COLUMN carry_group_id INTEGER")
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_cash_flow_items_carry_group
        ON cash_flow_items (carry_group_id)
    """)
    cur.execute("""
        UPDATE cash_flow_items
           SET due_date = COALESCE(due_date, start_date)
         WHERE kind = 'expense'
    """)
    cur.execute("""
        UPDATE cash_flow_items
           SET pay_date = COALESCE(pay_date, date(due_date, '-2 days'))
         WHERE kind = 'expense'
    """)

    # Household bills belong to a person, not to a brokerage account, so a plan
    # may borrow another plan's line items instead of duplicating them.  The
    # link is explicit per plan: an aggregate of your own accounts can point at
    # your budget without a family member's aggregate silently inheriting it.
    # Runs after cash_flow_items exists — the backfill below reads it, so on a
    # brand-new database an earlier placement fails the whole initialization.
    plan_cols = [r[1] for r in cur.execute("PRAGMA table_info(cash_flow_plans)").fetchall()]
    if "source_plan_id" not in plan_cols:
        cur.execute("ALTER TABLE cash_flow_plans ADD COLUMN source_plan_id INTEGER")
        # Sub-accounts that roll up into Owner share Owner's household bills.
        # Runs once, on the column migration, so a later deliberate unlink is
        # never undone.  Empty plans only — a sub-account with its own entries
        # keeps them.
        cur.execute("""
            UPDATE cash_flow_plans
               SET source_plan_id = (
                   SELECT op.id FROM cash_flow_plans op
                    WHERE op.scope_type = 'profile' AND op.scope_id = 1
                      AND EXISTS (SELECT 1 FROM cash_flow_items oi
                                   WHERE oi.plan_id = op.id AND oi.active = 1)
                    ORDER BY op.is_default DESC, op.id ASC LIMIT 1)
             WHERE scope_type = 'profile'
               AND scope_id != 1
               AND scope_id IN (SELECT id FROM profiles WHERE include_in_owner = 1)
               AND NOT EXISTS (SELECT 1 FROM cash_flow_items i
                                WHERE i.plan_id = cash_flow_plans.id AND i.active = 1)
        """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS cash_flow_month_overrides (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id         INTEGER NOT NULL,
            month           TEXT NOT NULL,
            amount_cents    INTEGER,
            excluded        INTEGER NOT NULL DEFAULT 0,
            paid            INTEGER NOT NULL DEFAULT 0,
            notes           TEXT,
            created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (item_id, month)
        )
    """)
    # Migration: add paid column if missing (existing databases)
    cols = [r[1] for r in cur.execute("PRAGMA table_info(cash_flow_month_overrides)").fetchall()]
    if "paid" not in cols:
        cur.execute("ALTER TABLE cash_flow_month_overrides ADD COLUMN paid INTEGER NOT NULL DEFAULT 0")
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_cash_flow_overrides_item_month
        ON cash_flow_month_overrides (item_id, month)
    """)

    # A payment belongs to a bill occurrence, not to whichever month happens
    # to be selected in the UI. This preserves history and lets an early-month
    # bill be checked off in the prior month without being reset at month-end.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cash_flow_item_payments (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id         INTEGER NOT NULL,
            due_date        TEXT NOT NULL,
            paid_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (item_id, due_date)
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_cash_flow_payments_item_due
        ON cash_flow_item_payments (item_id, due_date)
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS cash_flow_settings (
            plan_id                 INTEGER PRIMARY KEY,
            horizon_years           INTEGER NOT NULL DEFAULT 20,
            expense_inflation_pct   REAL NOT NULL DEFAULT 3,
            portfolio_tax_pct       REAL NOT NULL DEFAULT 15,
            starting_cash_cents     INTEGER NOT NULL DEFAULT 0,
            surplus_mode            TEXT NOT NULL DEFAULT 'reinvest',
            updated_at              TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── all_account_info ───────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS all_account_info (
            ticker                     TEXT NOT NULL,
            profile_id                 INTEGER NOT NULL DEFAULT 1,
            description                TEXT,
            classification_type        TEXT,
            price_paid                 REAL,
            current_price              REAL,
            percent_change             REAL,
            quantity                   REAL,
            purchase_value             REAL,
            original_price_paid        REAL,
            original_purchase_value    REAL,
            broker_price_paid          REAL,
            broker_purchase_value      REAL,
            -- When a broker positions file last set this holding's share
            -- count: the file's date and the moment it was imported. A manual
            -- trade moves that count only if it falls after the file
            -- (app._broker_holding_baseline).
            broker_snapshot_date       TEXT,
            broker_snapshot_at         TEXT,
            -- The positions file's own row (JSON) for a holding whose share
            -- count the drop guard kept, until the sale that explains the drop
            -- is on record (app._settle_broker_file_positions).
            broker_file_position       TEXT,
            -- Distributions paid since the broker file that its shares and
            -- cash do not include yet: estimated value and the payments (JSON)
            -- behind it (app._distributions_since_broker_file).
            dist_since_file_value      REAL DEFAULT 0,
            dist_since_file_detail     TEXT,
            -- Per seeded share, how much more was originally paid than the
            -- price the ledger's seed lot carries (app._original_basis_from_lots).
            original_seed_premium      REAL,
            current_value              REAL,
            gain_or_loss               REAL,
            gain_or_loss_percentage    REAL,
            div_frequency              TEXT,
            -- Set when div_frequency is chosen by hand on the holdings screen,
            -- so the market refresh stops re-deriving it from payment spacing.
            div_frequency_locked       INTEGER DEFAULT 0,
            reinvest                   TEXT,
            ex_div_date                TEXT,
            div_pay_date               TEXT,
            div                        REAL,
            -- Set when div is typed by hand on the holdings screen. Unlike the
            -- cadence lock above this one expires: the date here is when the
            -- fund's next distribution makes the market value right again.
            div_manual_until           TEXT,
            div_manual_set_at          TEXT,
            -- Same treatment for hand-typed ex-div/pay dates, but anchored to
            -- the pay date the user entered: those dates describe one specific
            -- distribution, so once that pay date is in the past the derived
            -- schedule is the better answer again.
            div_dates_manual_until     TEXT,
            div_dates_manual_set_at    TEXT,
            dividend_paid              REAL,
            estim_payment_per_year     REAL,
            approx_monthly_income      REAL,
            withdraw_8pct_cost_annually REAL,
            withdraw_8pct_per_month    REAL,
            cash_not_reinvested        REAL,
            total_cash_reinvested      REAL,
            annual_yield_on_cost       REAL,
            current_annual_yield       REAL,
            percent_of_account         REAL,
            shares_bought_from_dividend REAL,
            shares_bought_in_year      REAL,
            shares_in_month            REAL,
            ytd_divs                   REAL,
            total_divs_received        REAL,
            paid_for_itself            REAL,
            hedged_anchor              REAL,
            anchor                     REAL,
            gold_silver                REAL,
            booster                    REAL,
            juicer                     REAL,
            bdc                        REAL,
            growth                     REAL,
            account_yield_on_cost      REAL,
            current_yield_of_account   REAL,
            dollars_per_hour           REAL,
            import_date                TEXT,
            purchase_date              TEXT,
            current_month_income       REAL,
            dividend_actuals_source    TEXT,
            nav_erosion_scope          TEXT NOT NULL DEFAULT 'auto',
            nav_benchmark_override     TEXT,
            UNIQUE (ticker, profile_id)
        )
    """)

    # ── migrations ────────────────────────────────────────────────────────────
    try:
        cur.execute("ALTER TABLE all_account_info ADD COLUMN div_pay_date TEXT")
    except Exception:
        pass  # column already exists

    try:
        cur.execute("ALTER TABLE all_account_info ADD COLUMN base_quantity REAL")
    except Exception:
        pass  # column already exists

    for _col in (
        ("original_price_paid", "REAL"),
        ("original_purchase_value", "REAL"),
        ("broker_price_paid", "REAL"),
        ("broker_purchase_value", "REAL"),
    ):
        try:
            cur.execute(f"ALTER TABLE all_account_info ADD COLUMN {_col[0]} {_col[1]}")
        except Exception:
            pass  # column already exists

    cur.execute("""
        UPDATE all_account_info
           SET original_price_paid = COALESCE(original_price_paid, price_paid),
               original_purchase_value = COALESCE(original_purchase_value, purchase_value),
               broker_price_paid = COALESCE(broker_price_paid, price_paid),
               broker_purchase_value = COALESCE(broker_purchase_value, purchase_value)
    """)

    # Initialize base_quantity from quantity where not yet set
    cur.execute("UPDATE all_account_info SET base_quantity = quantity WHERE base_quantity IS NULL")

    try:
        cur.execute("ALTER TABLE all_account_info ADD COLUMN realized_gains REAL DEFAULT 0")
    except Exception:
        pass  # column already exists

    try:
        cur.execute("ALTER TABLE all_account_info ADD COLUMN drip_quantity REAL")
    except Exception:
        pass  # column already exists

    # Where the DRIP (reinvest) flag came from and the date of that evidence:
    # 'broker_file' (a positions export's Reinvest column), 'records' (whether
    # the newest payment was reinvested) or 'manual'. The newest evidence wins.
    for _reinvest_column in ("reinvest_source", "reinvest_as_of"):
        try:
            cur.execute(f"ALTER TABLE all_account_info ADD COLUMN {_reinvest_column} TEXT")
        except Exception:
            pass  # column already exists

    try:
        cur.execute("ALTER TABLE all_account_info ADD COLUMN dividend_actuals_source TEXT")
    except Exception:
        pass  # column already exists

    try:
        cur.execute("ALTER TABLE all_account_info ADD COLUMN nav_erosion_scope TEXT NOT NULL DEFAULT 'auto'")
    except Exception:
        pass  # column already exists

    try:
        cur.execute("ALTER TABLE all_account_info ADD COLUMN nav_benchmark_override TEXT")
    except Exception:
        pass  # column already exists

    # Repair yield-on-cost rows stored as percent (e.g. 17.68) instead of ratio
    # (0.1768). Values > 1 are almost always legacy percent-form and get divided
    # by 100 to match the rest of the codebase.
    cur.execute("UPDATE all_account_info SET annual_yield_on_cost = annual_yield_on_cost / 100.0 WHERE annual_yield_on_cost > 1")
    cur.execute("UPDATE all_account_info SET current_annual_yield = current_annual_yield / 100.0 WHERE current_annual_yield > 1")

    # ── holdings ───────────────────────────────────────────────────────────────
    _create_holdings_table(conn, if_not_exists=True)
    _migrate_profile_mirror(
        conn,
        "holdings",
        (
            "ticker", "profile_id", "description", "classification_type",
            "quantity", "price_paid", "current_price", "purchase_value",
            "original_price_paid", "original_purchase_value",
            "broker_price_paid", "broker_purchase_value", "current_value",
            "gain_or_loss", "gain_or_loss_percentage", "percent_change",
            "purchase_date",
        ),
        _create_holdings_table,
    )
    _h_cols = {r[1] for r in cur.execute("PRAGMA table_info(holdings)").fetchall()}
    for _col in (
        ("original_price_paid", "REAL"),
        ("original_purchase_value", "REAL"),
        ("broker_price_paid", "REAL"),
        ("broker_purchase_value", "REAL"),
    ):
        if _col[0] not in _h_cols:
            try:
                cur.execute(f"ALTER TABLE holdings ADD COLUMN {_col[0]} {_col[1]}")
            except Exception:
                pass

    # ── dividends ──────────────────────────────────────────────────────────────
    _create_dividends_table(conn, if_not_exists=True)
    _migrate_profile_mirror(
        conn,
        "dividends",
        (
            "ticker", "profile_id", "div_frequency", "reinvest",
            "ex_div_date", "div_per_share", "dividend_paid",
            "estim_payment_per_year", "approx_monthly_income",
            "annual_yield_on_cost", "current_annual_yield", "ytd_divs",
            "total_divs_received", "paid_for_itself",
        ),
        _create_dividends_table,
    )

    # Same YoC percent→ratio repair for the dividends mirror table.
    cur.execute("UPDATE dividends SET annual_yield_on_cost = annual_yield_on_cost / 100.0 WHERE annual_yield_on_cost > 1")
    cur.execute("UPDATE dividends SET current_annual_yield = current_annual_yield / 100.0 WHERE current_annual_yield > 1")

    # Cache ticker-level dividend safety fundamentals/scores. These values come
    # from external market data and are refreshed by the API on a TTL.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dividend_safety_cache (
            ticker  TEXT PRIMARY KEY,
            as_of   TEXT NOT NULL,
            payload TEXT NOT NULL
        )
    """)

    # Last-successful Yahoo/XFUNDS payloads. In-memory caches are a cold start
    # after restart; a scrape miss must not silently fall back to Yahoo for
    # issuer-first names such as DRMY/FIZY.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS market_data_cache (
            cache_key   TEXT PRIMARY KEY,
            source      TEXT NOT NULL,
            ticker      TEXT NOT NULL,
            kind        TEXT NOT NULL,
            fetched_at  TEXT NOT NULL,
            payload     TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_market_data_cache_ticker
        ON market_data_cache (ticker, source, kind)
    """)

    # ── income_tracking ────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS income_tracking (
            id                     INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker                 TEXT,
            import_date            TEXT,
            dividend_paid          REAL,
            approx_monthly_income  REAL,
            estim_payment_per_year REAL,
            dollars_per_hour       REAL,
            ytd_divs               REAL,
            total_divs_received    REAL,
            profile_id             INTEGER NOT NULL DEFAULT 1
        )
    """)

    # ── drip_settings ─────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS drip_settings (
            ticker       TEXT NOT NULL,
            reinvest_pct REAL NOT NULL DEFAULT 100,
            profile_id   INTEGER NOT NULL DEFAULT 1,
            UNIQUE (ticker, profile_id)
        )
    """)

    # ── drip_monthly_contribution ─────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS drip_monthly_contribution (
            profile_id     INTEGER NOT NULL DEFAULT 1,
            monthly_amount REAL NOT NULL DEFAULT 0,
            targeted       INTEGER NOT NULL DEFAULT 0,
            UNIQUE (profile_id)
        )
    """)

    # ── drip_contribution_targets ─────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS drip_contribution_targets (
            profile_id INTEGER NOT NULL DEFAULT 1,
            ticker     TEXT NOT NULL,
            UNIQUE (ticker, profile_id)
        )
    """)

    # ── drip_redirects ────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS drip_redirects (
            profile_id    INTEGER NOT NULL DEFAULT 1,
            source_ticker TEXT NOT NULL,
            target_ticker TEXT NOT NULL,
            UNIQUE (source_ticker, profile_id)
        )
    """)

    # ── pillar_weights ─────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pillar_weights (
            ticker        TEXT NOT NULL PRIMARY KEY,
            hedged_anchor REAL,
            anchor        REAL,
            gold_silver   REAL,
            booster       REAL,
            juicer        REAL,
            bdc           REAL,
            growth        REAL
        )
    """)

    # ── weekly_payouts ─────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS weekly_payouts (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            pay_date      TEXT NOT NULL,
            week_of_month INTEGER,
            amount        REAL,
            profile_id    INTEGER NOT NULL DEFAULT 1,
            UNIQUE (pay_date, profile_id)
        )
    """)

    # ── monthly_payouts ────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS monthly_payouts (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            year       INTEGER NOT NULL,
            month      INTEGER NOT NULL,
            amount     REAL,
            profile_id INTEGER NOT NULL DEFAULT 1,
            UNIQUE (year, month, profile_id)
        )
    """)

    # ── weekly_payout_tickers ──────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS weekly_payout_tickers (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker         TEXT NOT NULL,
            shares         REAL,
            distribution   REAL,
            total_dividend REAL,
            profile_id     INTEGER NOT NULL DEFAULT 1,
            UNIQUE (ticker, profile_id)
        )
    """)

    # ── monthly_payout_tickers ─────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS monthly_payout_tickers (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker     TEXT NOT NULL,
            pay_month  INTEGER NOT NULL,
            profile_id INTEGER NOT NULL DEFAULT 1,
            UNIQUE (ticker, pay_month, profile_id)
        )
    """)

    # ── nav_erosion_portfolio_list ─────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS nav_erosion_portfolio_list (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker       TEXT NOT NULL,
            amount       REAL NOT NULL,
            reinvest_pct REAL NOT NULL DEFAULT 0,
            sort_order   INTEGER NOT NULL DEFAULT 0
        )
    """)
    try:
        cur.execute("SELECT benchmark FROM nav_erosion_portfolio_list LIMIT 1")
    except Exception:
        cur.execute("ALTER TABLE nav_erosion_portfolio_list ADD COLUMN benchmark TEXT")

    # ── nav_erosion_saved_backtests ────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS nav_erosion_saved_backtests (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            start_date TEXT,
            end_date   TEXT,
            rows_json  TEXT NOT NULL
        )
    """)

    # ── drip_score_sets ────────────────────────────────────────────────────────
    # Named ticker sets for the DRIP Score screen. Not profile-scoped, matching
    # nav_erosion_saved_backtests — this is ticker research, not portfolio state.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS drip_score_sets (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            name               TEXT NOT NULL UNIQUE,
            created_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at         TEXT,
            start_date         TEXT,
            end_date           TEXT,
            cash_rate          REAL NOT NULL DEFAULT 0.04,
            initial_investment REAL NOT NULL DEFAULT 50000,
            partial_data       TEXT NOT NULL DEFAULT 'include'
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS drip_score_set_tickers (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            set_id     INTEGER NOT NULL,
            ticker     TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0
        )
    """)
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_drip_set_tickers "
        "ON drip_score_set_tickers(set_id)"
    )

    # Last-run cache so reopening the screen doesn't refetch from Yahoo.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS drip_score_runs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            set_id      INTEGER NOT NULL,
            run_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            params_json TEXT NOT NULL,
            rows_json   TEXT NOT NULL
        )
    """)
    cur.execute(
        "CREATE INDEX IF NOT EXISTS idx_drip_runs_set ON drip_score_runs(set_id)"
    )

    # ── portfolio_income_sim_list ──────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS portfolio_income_sim_list (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker         TEXT NOT NULL,
            amount         REAL NOT NULL,
            reinvest_pct   REAL NOT NULL DEFAULT 0,
            yield_override REAL,
            sort_order     INTEGER NOT NULL DEFAULT 0
        )
    """)

    # ── portfolio_income_sim_saved ─────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS portfolio_income_sim_saved (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT NOT NULL,
            created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            mode            TEXT,
            start_date      TEXT,
            end_date        TEXT,
            market_type     TEXT,
            duration_months INTEGER,
            bullish_bias_pct REAL NOT NULL DEFAULT 1.0,
            bearish_bias_pct REAL NOT NULL DEFAULT 1.5,
            rows_json       TEXT NOT NULL,
            comparison_json TEXT
        )
    """)

    # Add comparison_json column if missing (migration for existing DBs)
    try:
        cur.execute("SELECT comparison_json FROM portfolio_income_sim_saved LIMIT 1")
    except Exception:
        cur.execute("ALTER TABLE portfolio_income_sim_saved ADD COLUMN comparison_json TEXT")
    try:
        cur.execute("SELECT bullish_bias_pct FROM portfolio_income_sim_saved LIMIT 1")
    except Exception:
        cur.execute(
            "ALTER TABLE portfolio_income_sim_saved "
            "ADD COLUMN bullish_bias_pct REAL NOT NULL DEFAULT 1.0"
        )
    try:
        cur.execute("SELECT bearish_bias_pct FROM portfolio_income_sim_saved LIMIT 1")
    except Exception:
        cur.execute(
            "ALTER TABLE portfolio_income_sim_saved "
            "ADD COLUMN bearish_bias_pct REAL NOT NULL DEFAULT 1.5"
        )

    # ── watchlist_watching ─────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS watchlist_watching (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker     TEXT NOT NULL UNIQUE,
            notes      TEXT,
            added_date TEXT NOT NULL DEFAULT (date('now')),
            sort_order INTEGER NOT NULL DEFAULT 0
        )
    """)
    try:
        cur.execute("SELECT div_yield_override FROM watchlist_watching LIMIT 1")
    except Exception:
        cur.execute("ALTER TABLE watchlist_watching ADD COLUMN div_yield_override REAL")
    try:
        cur.execute("SELECT nav_erosion_scope FROM watchlist_watching LIMIT 1")
    except Exception:
        cur.execute("ALTER TABLE watchlist_watching ADD COLUMN nav_erosion_scope TEXT NOT NULL DEFAULT 'auto'")
    try:
        cur.execute("SELECT nav_benchmark_override FROM watchlist_watching LIMIT 1")
    except Exception:
        cur.execute("ALTER TABLE watchlist_watching ADD COLUMN nav_benchmark_override TEXT")

    # ── scanner_tickers ──────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS scanner_tickers (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker     TEXT NOT NULL UNIQUE,
            added_date TEXT NOT NULL DEFAULT (date('now')),
            sort_order INTEGER NOT NULL DEFAULT 0
        )
    """)

    # ── watchlist_sold ─────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS watchlist_sold (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker        TEXT NOT NULL,
            buy_price     REAL,
            sell_price    REAL,
            shares_sold   REAL,
            sell_date     TEXT,
            divs_received REAL,
            notes         TEXT,
            added_date    TEXT NOT NULL DEFAULT (date('now')),
            sort_order    INTEGER NOT NULL DEFAULT 0
        )
    """)

    # ── swap_candidates ────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS swap_candidates (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id INTEGER NOT NULL DEFAULT 1,
            ticker     TEXT NOT NULL,
            added_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (profile_id, ticker)
        )
    """)

    # ── rebalance_candidate_preferences ───────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rebalance_candidate_preferences (
            profile_id INTEGER NOT NULL DEFAULT 1,
            category   TEXT NOT NULL,
            ticker     TEXT NOT NULL,
            rank       INTEGER NOT NULL DEFAULT 0,
            preferred  INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (profile_id, category, ticker)
        )
    """)

    # ── rebalance_saved_plans ─────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rebalance_saved_plans (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id            INTEGER NOT NULL DEFAULT 1,
            name                  TEXT NOT NULL,
            settings_json         TEXT NOT NULL,
            result_json           TEXT NOT NULL,
            trade_state_json      TEXT NOT NULL,
            effective_trades_json TEXT NOT NULL,
            summary_json          TEXT NOT NULL,
            created_at            TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at            TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_rebalance_saved_plans_profile_updated
        ON rebalance_saved_plans (profile_id, updated_at)
    """)

    # ── builder_portfolios ─────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS builder_portfolios (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id INTEGER NOT NULL DEFAULT 1,
            name       TEXT NOT NULL,
            notes      TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (profile_id, name)
        )
    """)
    # Migration: the income a model is being built toward, as a yield % or as
    # dollars a month (at most one is set; NULL = no target), and the largest
    # share of the portfolio balancing may put in one holding (NULL = no cap),
    # and the dollars the model starts out with (NULL = no starting balance).
    builder_cols = [r[1] for r in cur.execute("PRAGMA table_info(builder_portfolios)").fetchall()]
    for column in ("target_yield_pct", "target_monthly_income", "max_weight_pct", "starting_balance"):
        if column not in builder_cols:
            cur.execute(f"ALTER TABLE builder_portfolios ADD COLUMN {column} REAL")

    # ── builder_holdings ───────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS builder_holdings (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            portfolio_id  INTEGER NOT NULL,
            ticker        TEXT NOT NULL,
            dollar_amount REAL NOT NULL DEFAULT 0,
            added_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (portfolio_id, ticker),
            FOREIGN KEY (portfolio_id) REFERENCES builder_portfolios(id)
        )
    """)

    # ── simulator_portfolios ───────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS simulator_portfolios (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id INTEGER NOT NULL DEFAULT 1,
            name       TEXT NOT NULL,
            notes      TEXT,
            budget     REAL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (profile_id, name)
        )
    """)

    # ── simulator_holdings ─────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS simulator_holdings (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            portfolio_id  INTEGER NOT NULL,
            ticker        TEXT NOT NULL,
            dollar_amount REAL NOT NULL DEFAULT 0,
            added_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (portfolio_id, ticker),
            FOREIGN KEY (portfolio_id) REFERENCES simulator_portfolios(id)
        )
    """)

    # ── categories ─────────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            target_pct REAL,
            profile_id INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0,
            UNIQUE (name, profile_id)
        )
    """)

    # Migrate old schemas: rename target_allocation → target_pct if needed
    _cat_cols = {r[1] for r in cur.execute("PRAGMA table_info(categories)").fetchall()}
    if "target_allocation" in _cat_cols and "target_pct" not in _cat_cols:
        cur.execute("ALTER TABLE categories RENAME COLUMN target_allocation TO target_pct")
    elif "target_pct" not in _cat_cols and "target_allocation" not in _cat_cols:
        try:
            cur.execute("ALTER TABLE categories ADD COLUMN target_pct REAL")
        except Exception:
            pass
    if "sort_order" not in _cat_cols:
        try:
            cur.execute("ALTER TABLE categories ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass

    # ── ticker_categories ──────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ticker_categories (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker      TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            profile_id  INTEGER NOT NULL DEFAULT 1,
            subcategory_id INTEGER,
            UNIQUE (ticker, profile_id),
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    """)

    # A ticker belongs to exactly one top-level category per profile. Older
    # builds allowed multiple rows as long as category_id differed, which made
    # category/sub-category displays ambiguous after edits.
    _tc_cols_before = {r[1] for r in cur.execute("PRAGMA table_info(ticker_categories)").fetchall()}
    _has_id = "id" in _tc_cols_before
    _has_subcategory_id = "subcategory_id" in _tc_cols_before
    _has_ticker_profile_unique = False
    for idx in cur.execute("PRAGMA index_list(ticker_categories)").fetchall():
        if idx[2] == 1:  # unique index
            cols = [r[2] for r in cur.execute(f"PRAGMA index_info('{idx[1]}')").fetchall()]
            if cols == ["ticker", "profile_id"]:
                _has_ticker_profile_unique = True
                break
    if not _has_ticker_profile_unique or not _has_subcategory_id:
        cur.execute("""
            CREATE TABLE ticker_categories_new (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker      TEXT NOT NULL,
                category_id INTEGER NOT NULL,
                profile_id  INTEGER NOT NULL DEFAULT 1,
                subcategory_id INTEGER,
                UNIQUE (ticker, profile_id),
                FOREIGN KEY (category_id) REFERENCES categories(id)
            )
        """)
        if _has_id and _has_subcategory_id:
            cur.execute("""
                INSERT OR IGNORE INTO ticker_categories_new
                    (id, ticker, category_id, profile_id, subcategory_id)
                SELECT tc.id, tc.ticker, tc.category_id, tc.profile_id, tc.subcategory_id
                  FROM ticker_categories tc
                  JOIN (
                    SELECT ticker, profile_id, MAX(id) AS keep_id
                      FROM ticker_categories
                     GROUP BY ticker, profile_id
                  ) keep
                    ON keep.ticker = tc.ticker
                   AND keep.profile_id = tc.profile_id
                   AND keep.keep_id = tc.id
            """)
        elif _has_id:
            cur.execute("""
                INSERT OR IGNORE INTO ticker_categories_new
                    (id, ticker, category_id, profile_id)
                SELECT tc.id, tc.ticker, tc.category_id, tc.profile_id
                  FROM ticker_categories tc
                  JOIN (
                    SELECT ticker, profile_id, MAX(id) AS keep_id
                      FROM ticker_categories
                     GROUP BY ticker, profile_id
                  ) keep
                    ON keep.ticker = tc.ticker
                   AND keep.profile_id = tc.profile_id
                   AND keep.keep_id = tc.id
            """)
        elif _has_subcategory_id:
            cur.execute("""
                INSERT OR IGNORE INTO ticker_categories_new
                    (ticker, category_id, profile_id, subcategory_id)
                SELECT tc.ticker, tc.category_id, tc.profile_id, tc.subcategory_id
                  FROM ticker_categories tc
                  JOIN (
                    SELECT ticker, profile_id, MAX(rowid) AS keep_rowid
                      FROM ticker_categories
                     GROUP BY ticker, profile_id
                  ) keep
                    ON keep.ticker = tc.ticker
                   AND keep.profile_id = tc.profile_id
                   AND keep.keep_rowid = tc.rowid
            """)
        else:
            cur.execute("""
                INSERT OR IGNORE INTO ticker_categories_new
                    (ticker, category_id, profile_id)
                SELECT tc.ticker, tc.category_id, tc.profile_id
                  FROM ticker_categories tc
                  JOIN (
                    SELECT ticker, profile_id, MAX(rowid) AS keep_rowid
                      FROM ticker_categories
                     GROUP BY ticker, profile_id
                  ) keep
                    ON keep.ticker = tc.ticker
                   AND keep.profile_id = tc.profile_id
                   AND keep.keep_rowid = tc.rowid
            """)
        cur.execute("DROP TABLE ticker_categories")
        cur.execute("ALTER TABLE ticker_categories_new RENAME TO ticker_categories")

    # ── subcategories ───────────────────────────────────────────────────────────
    # Sub-categories inside a category, nested to any depth (e.g. Metals → Gold
    # → Miners). parent_id is the sub-category above (NULL = directly under the
    # category). Purely additive: tickers keep their top-level category_id so
    # every other feature still rolls them up to the category; subcategory_id
    # is grouping metadata.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS subcategories (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL,
            parent_id   INTEGER,
            name        TEXT NOT NULL,
            target_pct  REAL,
            profile_id  INTEGER NOT NULL DEFAULT 1,
            sort_order  INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    """)

    # Add target_pct to subcategories if missing (sub-category target = % of its parent)
    _subcat_cols = {r[1] for r in cur.execute("PRAGMA table_info(subcategories)").fetchall()}
    if "target_pct" not in _subcat_cols:
        try:
            cur.execute("ALTER TABLE subcategories ADD COLUMN target_pct REAL")
        except Exception:
            pass

    # Nesting: add parent_id. The old table also had UNIQUE (category_id, name,
    # profile_id), which would stop two branches each having, say, a "Tech"
    # sub-category, so it is rebuilt (ids kept, so ticker assignments survive)
    # and names are unique among siblings instead.
    _subcat_cols = {r[1] for r in cur.execute("PRAGMA table_info(subcategories)").fetchall()}
    _full_subcat_table = {"category_id", "name", "target_pct", "profile_id", "sort_order"} <= _subcat_cols
    if "parent_id" not in _subcat_cols and not _full_subcat_table:
        # A trimmed-down table (some test fixtures build one by hand): just add
        # the column rather than rebuilding from columns it doesn't have.
        try:
            cur.execute("ALTER TABLE subcategories ADD COLUMN parent_id INTEGER")
        except Exception:
            pass
    elif "parent_id" not in _subcat_cols:
        cur.execute("""
            CREATE TABLE subcategories_new (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER NOT NULL,
                parent_id   INTEGER,
                name        TEXT NOT NULL,
                target_pct  REAL,
                profile_id  INTEGER NOT NULL DEFAULT 1,
                sort_order  INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (category_id) REFERENCES categories(id)
            )
        """)
        cur.execute("""
            INSERT INTO subcategories_new
                (id, category_id, parent_id, name, target_pct, profile_id, sort_order)
            SELECT id, category_id, NULL, name, target_pct, profile_id, sort_order
            FROM subcategories
        """)
        cur.execute("DROP TABLE subcategories")
        cur.execute("ALTER TABLE subcategories_new RENAME TO subcategories")
    try:
        cur.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_subcategories_sibling_name
            ON subcategories (profile_id, category_id, COALESCE(parent_id, 0), name)
        """)
    except sqlite3.OperationalError:
        pass  # a trimmed-down fixture table without profile_id
    except sqlite3.IntegrityError:
        pass  # existing duplicate siblings: leave them rather than fail startup

    # Add subcategory_id to ticker_categories if missing
    _tc_cols = {r[1] for r in cur.execute("PRAGMA table_info(ticker_categories)").fetchall()}
    if "subcategory_id" not in _tc_cols:
        try:
            cur.execute("ALTER TABLE ticker_categories ADD COLUMN subcategory_id INTEGER")
        except Exception:
            pass

    # ── transactions ─────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker          TEXT NOT NULL,
            profile_id      INTEGER NOT NULL DEFAULT 1,
            transaction_type TEXT NOT NULL DEFAULT 'BUY',
            transaction_date TEXT,
            sort_order      INTEGER,
            shares          REAL NOT NULL,
            price_per_share REAL,
            fees            REAL DEFAULT 0,
            realized_gain   REAL,
            notes           TEXT,
            acquired_date   TEXT,
            dedupe_hash     TEXT,
            created_at      TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Account-level broker activity that is not an equity BUY/SELL or a
    # security distribution.  Broker exports often include deposits,
    # withdrawals, security transfers, interest, standalone fees, taxes, and
    # adjustments in the same file as trades.  Keeping those rows separately
    # preserves the cash-flow evidence needed for whole-account performance
    # without changing the existing transaction replay contract.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS account_activity (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id            INTEGER NOT NULL DEFAULT 1,
            activity_date         TEXT NOT NULL,
            activity_type         TEXT NOT NULL,
            direction             TEXT NOT NULL DEFAULT 'UNKNOWN',
            performance_treatment TEXT NOT NULL DEFAULT 'REVIEW',
            amount                REAL,
            base_amount           REAL,
            currency              TEXT,
            ticker                TEXT,
            quantity              REAL,
            price_per_share       REAL,
            fees                  REAL NOT NULL DEFAULT 0,
            raw_type              TEXT,
            description           TEXT,
            source_format         TEXT,
            dedupe_hash           TEXT NOT NULL,
            created_at            TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (profile_id, dedupe_hash)
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_account_activity_profile_date
        ON account_activity (profile_id, activity_date, id)
    """)
    # Date spans a broker activity file covered. An absent deposit is only
    # evidence of "no deposit" inside a span some imported file actually
    # reported on, so whole-account returns are measured only there.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS account_activity_coverage (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id    INTEGER NOT NULL DEFAULT 1,
            start_date    TEXT NOT NULL,
            end_date      TEXT NOT NULL,
            source_format TEXT,
            created_at    TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (profile_id, start_date, end_date, source_format)
        )
    """)
    # Months a user says an account's dividend history is missing or partial.
    # Forecast Accuracy leaves those months out of its scores.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS income_record_gaps (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id  INTEGER NOT NULL,
            start_month TEXT NOT NULL,
            end_month   TEXT NOT NULL,
            note        TEXT,
            created_at  TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Migration: add transaction_type and realized_gain if missing
    _txn_cols = {r[1] for r in cur.execute("PRAGMA table_info(transactions)").fetchall()}
    if "transaction_type" not in _txn_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN transaction_type TEXT NOT NULL DEFAULT 'BUY'")
    if "realized_gain" not in _txn_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN realized_gain REAL")
    if "sort_order" not in _txn_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN sort_order INTEGER")
        _txn_cols.add("sort_order")
        # Existing same-day rows have always been replayed by their database
        # id. Preserve that behavior as the initial explicit order so merely
        # upgrading cannot change anyone's cost basis.
        current_key = None
        next_order = 0
        for txn_id, ticker, profile_id, txn_date in cur.execute(
            "SELECT id, ticker, profile_id, transaction_date FROM transactions "
            "ORDER BY profile_id, ticker, COALESCE(transaction_date, ''), id"
        ).fetchall():
            key = (profile_id, ticker, txn_date or "")
            if key != current_key:
                current_key = key
                next_order = 1
            else:
                next_order += 1
            cur.execute(
                "UPDATE transactions SET sort_order = ? WHERE id = ?",
                (next_order, txn_id),
            )
    if "dedupe_hash" not in _txn_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN dedupe_hash TEXT")
        _txn_cols.add("dedupe_hash")
    # When shares arrive by transfer the transaction_date is the day they
    # landed at the receiving broker, not the day they were bought. The
    # holding period for capital-gains purposes carries over from the
    # delivering broker, so a transferred position sold months later is still
    # long-term. acquired_date holds that original date when it is known;
    # NULL means "same as transaction_date", which is the ordinary case.
    if "acquired_date" not in _txn_cols:
        cur.execute("ALTER TABLE transactions ADD COLUMN acquired_date TEXT")
    from transaction_identity import backfill_equity_dedupe_hashes
    backfill_equity_dedupe_hashes(conn)
    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_transactions_dedupe
        ON transactions (dedupe_hash)
        WHERE dedupe_hash IS NOT NULL
    """)
    # Index for fast rollup queries
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_transactions_ticker_profile
        ON transactions (ticker, profile_id)
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_transactions_replay_order
        ON transactions (ticker, profile_id, transaction_date, sort_order, id)
    """)

    # ── transaction_lot_allocations ───────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transaction_lot_allocations (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            sell_txn_id     INTEGER NOT NULL,
            buy_txn_id      INTEGER NOT NULL,
            shares          REAL NOT NULL,
            FOREIGN KEY (sell_txn_id) REFERENCES transactions(id) ON DELETE CASCADE,
            FOREIGN KEY (buy_txn_id) REFERENCES transactions(id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_lot_alloc_sell
        ON transaction_lot_allocations (sell_txn_id)
    """)

    # ── dividend_payments ───────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dividend_payments (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker          TEXT NOT NULL,
            profile_id      INTEGER NOT NULL DEFAULT 1,
            payment_date    TEXT NOT NULL,
            ex_date         TEXT,
            amount          REAL NOT NULL,
            source          TEXT DEFAULT 'manual',
            notes           TEXT,
            coverage_start_date TEXT,
            coverage_end_date   TEXT,
            created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (ticker, profile_id, payment_date)
        )
    """)
    _dividend_payment_cols = {
        row[1] for row in cur.execute("PRAGMA table_info(dividend_payments)").fetchall()
    }
    for column in ("ex_date", "coverage_start_date", "coverage_end_date"):
        if column not in _dividend_payment_cols:
            cur.execute(f"ALTER TABLE dividend_payments ADD COLUMN {column} TEXT")

    # Older payment rows did not say what part of the broker history had been
    # imported. Backfill the only coverage each row proves: its own event date.
    # New imports attach their actual statement/file span below, but inferring a
    # continuous span between legacy payments could hide Yahoo events in a gap
    # between two partial imports.
    cur.execute("""
        UPDATE dividend_payments
           SET coverage_start_date = COALESCE(coverage_start_date, payment_date),
               coverage_end_date = COALESCE(coverage_end_date, payment_date)
         WHERE (coverage_start_date IS NULL OR coverage_end_date IS NULL)
           AND LOWER(COALESCE(source, '')) NOT IN
               ('refresh_estimate', 'projection', 'estimate', 'estimated')
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_div_payments_ticker_profile
        ON dividend_payments (ticker, profile_id)
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS dividend_schedule_history (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker       TEXT NOT NULL,
            profile_id   INTEGER NOT NULL DEFAULT 1,
            ex_div_date  TEXT NOT NULL,
            pay_date     TEXT NOT NULL,
            frequency    TEXT,
            source       TEXT DEFAULT 'refresh',
            created_at   TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (ticker, profile_id, ex_div_date, pay_date)
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_div_schedule_history_ticker
        ON dividend_schedule_history (ticker, profile_id)
    """)

    # ── aggregates ──────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS aggregates (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            name                 TEXT NOT NULL,
            display_order        INTEGER NOT NULL DEFAULT 0,
            hidden_from_selector INTEGER NOT NULL DEFAULT 0
        )
    """)
    _aggregate_cols = {r[1] for r in cur.execute("PRAGMA table_info(aggregates)").fetchall()}
    if "display_order" not in _aggregate_cols:
        cur.execute("ALTER TABLE aggregates ADD COLUMN display_order INTEGER NOT NULL DEFAULT 0")
    if "hidden_from_selector" not in _aggregate_cols:
        cur.execute("ALTER TABLE aggregates ADD COLUMN hidden_from_selector INTEGER NOT NULL DEFAULT 0")
    cur.execute("UPDATE aggregates SET display_order = id WHERE display_order = 0")

    # ── aggregate_config ────────────────────────────────────────────────────
    # New shape: (aggregate_id, member_profile_id) — supports many aggregates.
    # Migrate from legacy shape that had member_profile_id UNIQUE and no aggregate_id.
    _ac_cols = {r[1] for r in cur.execute("PRAGMA table_info(aggregate_config)").fetchall()}
    if _ac_cols and "aggregate_id" not in _ac_cols:
        _name_row = cur.execute(
            "SELECT value FROM settings WHERE key = 'aggregate_name'"
        ).fetchone()
        _legacy_name = (_name_row[0] if _name_row else None) or "Combined Portfolios"
        cur.execute("INSERT OR IGNORE INTO aggregates (id, name) VALUES (1, ?)", (_legacy_name,))
        cur.execute("ALTER TABLE aggregate_config RENAME TO _aggregate_config_legacy")
        cur.execute("""
            CREATE TABLE aggregate_config (
                aggregate_id      INTEGER NOT NULL,
                member_profile_id INTEGER NOT NULL,
                UNIQUE (aggregate_id, member_profile_id),
                FOREIGN KEY (aggregate_id) REFERENCES aggregates(id) ON DELETE CASCADE,
                FOREIGN KEY (member_profile_id) REFERENCES profiles(id) ON DELETE CASCADE
            )
        """)
        cur.execute("""
            INSERT INTO aggregate_config (aggregate_id, member_profile_id)
            SELECT 1, member_profile_id FROM _aggregate_config_legacy
        """)
        cur.execute("DROP TABLE _aggregate_config_legacy")
        cur.execute("DELETE FROM settings WHERE key = 'aggregate_name'")
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS aggregate_config (
                aggregate_id      INTEGER NOT NULL,
                member_profile_id INTEGER NOT NULL,
                UNIQUE (aggregate_id, member_profile_id),
                FOREIGN KEY (aggregate_id) REFERENCES aggregates(id) ON DELETE CASCADE,
                FOREIGN KEY (member_profile_id) REFERENCES profiles(id) ON DELETE CASCADE
            )
        """)

    # ── macro_overrides ────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS macro_overrides (
            ticker          TEXT NOT NULL,
            profile_id      INTEGER NOT NULL DEFAULT 1,
            sensitivity_tags TEXT NOT NULL,
            updated_at       TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (ticker, profile_id),
            FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
        )
    """)

    # ── income_overrides ────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS income_overrides (
            ticker          TEXT NOT NULL,
            profile_id      INTEGER NOT NULL DEFAULT 1,
            bucket          TEXT NOT NULL,
            updated_at       TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (ticker, profile_id),
            FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
        )
    """)

    # ── income_benchmark_targets ─────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS income_benchmark_targets (
            bucket      TEXT NOT NULL,
            profile_id  INTEGER NOT NULL DEFAULT 1,
            target_pct  REAL NOT NULL,
            updated_at  TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (bucket, profile_id),
            FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
        )
    """)

    # ── regime_history (Markov chain quadrant tracking) ─────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS regime_history (
            date               TEXT NOT NULL PRIMARY KEY,
            quadrant           INTEGER NOT NULL,
            growth_score       REAL,
            inflation_score    REAL,
            growth_direction   TEXT,
            inflation_direction TEXT
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_regime_history_date
        ON regime_history(date)
    """)
    _rh_cols = {r[1] for r in cur.execute("PRAGMA table_info(regime_history)").fetchall()}
    for _c in ("prob_q1", "prob_q2", "prob_q3", "prob_q4"):
        if _c not in _rh_cols:
            cur.execute(f"ALTER TABLE regime_history ADD COLUMN {_c} REAL")

    # ── risk_consensus_votes (live Risk Consensus record) ────────────────────
    # One row per model per completed week, written as the tab is used, so an
    # out-of-sample record builds up from the day the rules were set.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS risk_consensus_votes (
            week        TEXT NOT NULL,
            model       TEXT NOT NULL,
            vote        TEXT,
            recorded_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (week, model)
        )
    """)

    # ── settings ──────────────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    # ── dividend_tax_overrides ───────────────────────────────────────────────
    # Per-ticker tax-treatment override for dividend payments. year=0 applies
    # to all years (acts as a permanent default for that ticker); a specific
    # year takes precedence over the year=0 row.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dividend_tax_overrides (
            ticker      TEXT NOT NULL,
            profile_id  INTEGER NOT NULL DEFAULT 1,
            year        INTEGER NOT NULL DEFAULT 0,
            treatment   TEXT NOT NULL,
            qualified_pct REAL,
            ordinary_pct  REAL,
            roc_pct       REAL,
            total_amount   REAL,
            updated_at  TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (ticker, profile_id, year)
        )
    """)
    _tax_cols = {r[1] for r in cur.execute("PRAGMA table_info(dividend_tax_overrides)").fetchall()}
    if "qualified_pct" not in _tax_cols:
        cur.execute("ALTER TABLE dividend_tax_overrides ADD COLUMN qualified_pct REAL")
    if "ordinary_pct" not in _tax_cols:
        cur.execute("ALTER TABLE dividend_tax_overrides ADD COLUMN ordinary_pct REAL")
    if "roc_pct" not in _tax_cols:
        cur.execute("ALTER TABLE dividend_tax_overrides ADD COLUMN roc_pct REAL")
    if "total_amount" not in _tax_cols:
        cur.execute("ALTER TABLE dividend_tax_overrides ADD COLUMN total_amount REAL")

    # ── tax_loss_plan ────────────────────────────────────────────────────────
    # Persists user-planned tax-loss harvests. Drives Action Center entries.
    # buy_txn_id NULL means "all open lots of this ticker".
    # status: planned | executed | dismissed
    cur.execute("""
        CREATE TABLE IF NOT EXISTS tax_loss_plan (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id    INTEGER NOT NULL,
            ticker        TEXT NOT NULL,
            buy_txn_id    INTEGER,
            shares        REAL NOT NULL,
            est_loss      REAL NOT NULL,
            est_tax_saved REAL,
            replacement   TEXT,
            status        TEXT NOT NULL DEFAULT 'planned',
            notes         TEXT,
            created_at    TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_tax_loss_plan_profile
        ON tax_loss_plan (profile_id, status)
    """)

    # ── action_center_completions ───────────────────────────────────────────
    # Stores user-completed Action Center work separately from the underlying
    # portfolio signal.  This lets a reviewed item stay out of the active list
    # without changing holdings, saved plans, or tax-loss records.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS action_center_completions (
            scope_key     TEXT NOT NULL,
            action_id     TEXT NOT NULL,
            completed_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (scope_key, action_id)
        )
    """)

    # ── regime_predictions (Brier score tracking) ─────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS regime_predictions (
            prediction_date TEXT NOT NULL,
            horizon         TEXT NOT NULL,
            target_date     TEXT NOT NULL,
            prob_q1         REAL NOT NULL,
            prob_q2         REAL NOT NULL,
            prob_q3         REAL NOT NULL,
            prob_q4         REAL NOT NULL,
            actual_quadrant INTEGER,
            PRIMARY KEY (prediction_date, horizon)
        )
    """)
    _rp_cols = {r[1] for r in cur.execute("PRAGMA table_info(regime_predictions)").fetchall()}
    # actual_prob_*: soft label at the target date (Brier). lo_*/hi_*: the
    # 95% credible band logged with the prediction (band calibration check).
    for _c in ("actual_prob_q1", "actual_prob_q2", "actual_prob_q3", "actual_prob_q4",
               "lo_q1", "lo_q2", "lo_q3", "lo_q4",
               "hi_q1", "hi_q2", "hi_q3", "hi_q4"):
        if _c not in _rp_cols:
            cur.execute(f"ALTER TABLE regime_predictions ADD COLUMN {_c} REAL")

    # ── general_scanner_cache ────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS general_scanner_cache (
            ticker          TEXT PRIMARY KEY,
            name            TEXT,
            sector          TEXT,
            industry        TEXT,
            country         TEXT,
            market_cap      REAL,
            price           REAL,
            pe_ratio        REAL,
            forward_pe      REAL,
            peg_ratio       REAL,
            ps_ratio        REAL,
            pb_ratio        REAL,
            dividend_yield  REAL,
            eps             REAL,
            revenue         REAL,
            profit_margin   REAL,
            roe             REAL,
            debt_to_equity  REAL,
            current_ratio   REAL,
            beta            REAL,
            week52_high     REAL,
            week52_low      REAL,
            avg_volume      REAL,
            sma_20          REAL,
            sma_50          REAL,
            sma_200         REAL,
            rsi_14          REAL,
            change_pct      REAL,
            volume          REAL,
            asset_type      TEXT,
            expense_ratio   REAL,
            aum             REAL,
            etf_category    TEXT,
            etf_strategy    TEXT,
            etf_cap_size    TEXT,
            updated_at      TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Migration: add columns if missing
    cache_cols = [r[1] for r in cur.execute("PRAGMA table_info(general_scanner_cache)").fetchall()]
    for col in ["etf_category", "etf_strategy", "etf_cap_size"]:
        if col not in cache_cols:
            cur.execute(f"ALTER TABLE general_scanner_cache ADD COLUMN {col} TEXT")
    for col in ["macd_line", "macd_signal", "macd_hist", "stoch_k", "stoch_d",
                "prev_sma_20", "prev_sma_50", "prev_sma_200",
                "three_year_return", "five_year_return", "ytd_return", "beta_3y"]:
        if col not in cache_cols:
            cur.execute(f"ALTER TABLE general_scanner_cache ADD COLUMN {col} REAL")
    for col in ["fund_family"]:
        if col not in cache_cols:
            cur.execute(f"ALTER TABLE general_scanner_cache ADD COLUMN {col} TEXT")

    # One-time fix: clear ETF columns that had timestamps (from earlier column-order bug)
    cur.execute("""
        UPDATE general_scanner_cache
        SET etf_category = NULL, etf_strategy = NULL, etf_cap_size = NULL
        WHERE etf_category LIKE '20__-%'
           OR etf_strategy LIKE '20__-%'
           OR etf_cap_size LIKE '20__-%'
    """)

    # ── general_scanner_universe ──────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS general_scanner_universe (
            ticker     TEXT PRIMARY KEY,
            asset_type TEXT DEFAULT 'Stock',
            added_date TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── fund_holdings ─────────────────────────────────────────────────────────
    # Look-through constituents for a fund (what the ETF/CEF/mutual fund owns).
    # Cached because resolving a 190-ticker portfolio live means one HTTP scrape
    # per fund. source='manual' rows are user-entered and are never overwritten
    # by a refresh.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS fund_holdings (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            fund_ticker  TEXT NOT NULL,
            symbol       TEXT,
            name         TEXT,
            weight_pct   REAL,
            source       TEXT NOT NULL DEFAULT 'auto',
            as_of        TEXT,
            fetched_at   TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_fund_holdings_ticker
        ON fund_holdings(fund_ticker)
    """)

    # ── fund_holdings_meta ────────────────────────────────────────────────────
    # Per-fund resolution bookkeeping: which source answered, how much of the
    # fund the stored rows actually cover, and whether it needs manual entry.
    # coverage_pct is what keeps the UI honest — top-25 lists cover as little as
    # 6% of a broad fund, so the remainder is reported as Undisclosed.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS fund_holdings_meta (
            fund_ticker    TEXT PRIMARY KEY,
            status         TEXT DEFAULT 'unresolved',
            source         TEXT,
            coverage_pct   REAL,
            holdings_count INTEGER DEFAULT 0,
            security_type  TEXT,
            is_manual      INTEGER DEFAULT 0,
            note           TEXT,
            as_of          TEXT,
            fetched_at     TEXT,
            updated_at     TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── fund_exposure_map ─────────────────────────────────────────────────────
    # Economic exposure for synthetic / option-income funds. Their filed
    # holdings are T-bills and option legs (KGLD files ~100% Treasuries), so a
    # literal look-through misreports the portfolio as cash. These rows say what
    # the fund is actually exposed to. exposure_pct values are percent of fund.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS fund_exposure_map (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            fund_ticker   TEXT NOT NULL,
            symbol        TEXT,
            name          TEXT,
            exposure_pct  REAL,
            asset_class   TEXT,
            source        TEXT NOT NULL DEFAULT 'seed',
            updated_at    TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_fund_exposure_ticker
        ON fund_exposure_map(fund_ticker)
    """)

    # ── security_sector_profile / security_sector_weights ─────────────────────
    # How one security splits across the 11 GICS sectors, cached because
    # resolving it means a Yahoo call per ticker and the sector screen needs
    # every position plus the constituents of any fund that publishes no sector
    # breakdown of its own.
    #
    # kind is what the security *is*, and it decides which bucket the value
    # lands in: 'sectors' has a split in security_sector_weights, 'asset' is
    # wholly non-equity (a bond fund, gold, cash) and carries asset_class
    # instead, 'none' means nothing could be determined. The distinction
    # matters because GICS sectors describe equities only — folding a bond ETF
    # into a sector denominator quietly overstates every sector weight.
    #
    # A 'sectors' split is not purely equity: a closed-end fund's CEF Connect
    # grid mixes sectors with fixed-income and cash sleeves (NAD is 99.6%
    # municipal), so rows here may name either. sector_exposure.py routes each
    # row by name, which is what keeps a muni CEF out of the equity denominator.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS security_sector_profile (
            ticker      TEXT PRIMARY KEY,
            kind        TEXT NOT NULL DEFAULT 'none',
            asset_class TEXT,
            covered_pct REAL,
            source      TEXT,
            quote_type  TEXT,
            category    TEXT,
            note        TEXT,
            updated_at  TEXT DEFAULT CURRENT_TIMESTAMP,
            industry    TEXT
        )
    """)
    _ssp_cols = {r[1] for r in cur.execute("PRAGMA table_info(security_sector_profile)").fetchall()}
    if "industry" not in _ssp_cols:
        # A single stock's industry (Semiconductors, Banks - Diversified), one
        # level below its sector. Only equities have one; funds leave it NULL.
        cur.execute("ALTER TABLE security_sector_profile ADD COLUMN industry TEXT")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS security_sector_weights (
            ticker     TEXT NOT NULL,
            sector     TEXT NOT NULL,
            weight_pct REAL,
            PRIMARY KEY (ticker, sector)
        )
    """)

    # ── fund_issuers ──────────────────────────────────────────────────────────
    # Where a fund family publishes its holdings. The URL pattern lives here,
    # not in code, so a new issuer is a row rather than a deploy. `parser` picks
    # the format handler in diversification.py ({ticker} / {ticker_lower} are
    # substituted into url_template).
    cur.execute("""
        CREATE TABLE IF NOT EXISTS fund_issuers (
            issuer_key   TEXT PRIMARY KEY,
            label        TEXT NOT NULL,
            url_template TEXT,
            parser       TEXT NOT NULL DEFAULT 'generic_csv',
            website      TEXT,
            enabled      INTEGER DEFAULT 1,
            note         TEXT,
            updated_at   TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── fund_issuer_map ───────────────────────────────────────────────────────
    # Which family a ticker belongs to. Editable, so mapping a newly launched
    # fund to its issuer never requires touching Python.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS fund_issuer_map (
            fund_ticker  TEXT PRIMARY KEY,
            issuer_key   TEXT NOT NULL,
            source       TEXT NOT NULL DEFAULT 'seed',
            url_override TEXT,
            updated_at   TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    _fim_cols = {r[1] for r in cur.execute("PRAGMA table_info(fund_issuer_map)").fetchall()}
    if "url_override" not in _fim_cols:
        # Some issuers key their holdings file on an internal product id rather
        # than the ticker (BlackRock), so one template cannot cover the family.
        cur.execute("ALTER TABLE fund_issuer_map ADD COLUMN url_override TEXT")

    _fi_cols = {r[1] for r in cur.execute("PRAGMA table_info(fund_issuers)").fetchall()}
    if "match_pattern" not in _fi_cols:
        # Keywords matched against a fund's family/name so a newly held fund
        # routes to its issuer automatically instead of needing a manual map.
        cur.execute("ALTER TABLE fund_issuers ADD COLUMN match_pattern TEXT")

    # ── option_strategies ─────────────────────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS option_strategies (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            name         TEXT NOT NULL,
            underlying   TEXT NOT NULL,
            model        TEXT DEFAULT 'black-scholes',
            rate         REAL DEFAULT 0.0375,
            notes        TEXT,
            origin       TEXT NOT NULL DEFAULT 'manual',
            scanner_kind TEXT,
            scanner_source TEXT,
            scanner_key  TEXT,
            expires_on   TEXT,
            created_date TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_date TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    option_strategy_cols = {
        row[1] for row in cur.execute("PRAGMA table_info(option_strategies)").fetchall()
    }
    for column, definition in [
        ("origin", "TEXT NOT NULL DEFAULT 'manual'"),
        ("scanner_kind", "TEXT"),
        ("scanner_source", "TEXT"),
        ("scanner_key", "TEXT"),
        ("expires_on", "TEXT"),
    ]:
        if column not in option_strategy_cols:
            cur.execute(f"ALTER TABLE option_strategies ADD COLUMN {column} {definition}")
    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_option_strategies_scanner_key
        ON option_strategies(scanner_key)
        WHERE scanner_key IS NOT NULL
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS option_strategy_legs (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            strategy_id  INTEGER NOT NULL,
            group_id     INTEGER DEFAULT 0,
            included     INTEGER DEFAULT 1,
            side         TEXT NOT NULL,
            qty          INTEGER NOT NULL,
            opt_type     TEXT NOT NULL,
            strike       REAL NOT NULL,
            expiration   TEXT NOT NULL,
            entry_price  REAL,
            iv_override  REAL,
            sort_order   INTEGER DEFAULT 0,
            FOREIGN KEY (strategy_id) REFERENCES option_strategies(id) ON DELETE CASCADE
        )
    """)

    # ── option trade ledger ──────────────────────────────────────────────────
    # Strategy Lab rows above are planning scenarios and scanner opportunities.
    # The ledger below is intentionally separate: it stores actual account
    # trades, their individual contracts, and every broker/manual execution.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS option_trades (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id           INTEGER NOT NULL DEFAULT 1,
            underlying           TEXT NOT NULL,
            strategy_type        TEXT NOT NULL DEFAULT 'Custom',
            purpose              TEXT NOT NULL DEFAULT 'Income',
            status               TEXT NOT NULL DEFAULT 'OPEN',
            opened_at            TEXT,
            closed_at            TEXT,
            source               TEXT NOT NULL DEFAULT 'manual',
            source_format        TEXT,
            external_group_id    TEXT,
            linked_strategy_id   INTEGER,
            max_risk             REAL,
            summary_realized_pnl REAL,
            limited_history      INTEGER NOT NULL DEFAULT 0,
            notes                TEXT,
            created_at           TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at           TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE,
            FOREIGN KEY (linked_strategy_id) REFERENCES option_strategies(id) ON DELETE SET NULL
        )
    """)
    option_trade_cols = {
        row[1] for row in cur.execute("PRAGMA table_info(option_trades)").fetchall()
    }
    # Set when the user picks a strategy label, so re-running the import's
    # structure classifier never overwrites a deliberate choice.
    if "strategy_locked" not in option_trade_cols:
        cur.execute(
            "ALTER TABLE option_trades ADD COLUMN strategy_locked INTEGER NOT NULL DEFAULT 0"
        )
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_option_trades_profile_status
        ON option_trades (profile_id, status, opened_at)
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_option_trades_external_group
        ON option_trades (profile_id, source_format, external_group_id)
        WHERE external_group_id IS NOT NULL
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS option_trade_legs (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_id       INTEGER NOT NULL,
            option_type    TEXT NOT NULL,
            position_side  TEXT NOT NULL,
            expiration     TEXT NOT NULL,
            strike         REAL NOT NULL,
            contracts      INTEGER NOT NULL,
            multiplier     INTEGER NOT NULL DEFAULT 100,
            occ_symbol     TEXT,
            status         TEXT NOT NULL DEFAULT 'OPEN',
            sort_order     INTEGER NOT NULL DEFAULT 0,
            created_at     TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (trade_id) REFERENCES option_trades(id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_option_trade_legs_trade
        ON option_trade_legs (trade_id, expiration, strike)
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS option_executions (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            trade_id      INTEGER NOT NULL,
            leg_id        INTEGER NOT NULL,
            action        TEXT NOT NULL,
            executed_at   TEXT NOT NULL,
            contracts     INTEGER NOT NULL,
            price         REAL NOT NULL DEFAULT 0,
            fees          REAL NOT NULL DEFAULT 0,
            external_id   TEXT,
            dedupe_hash   TEXT,
            source        TEXT NOT NULL DEFAULT 'manual',
            notes         TEXT,
            created_at    TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (trade_id) REFERENCES option_trades(id) ON DELETE CASCADE,
            FOREIGN KEY (leg_id) REFERENCES option_trade_legs(id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_option_executions_trade_date
        ON option_executions (trade_id, executed_at)
    """)
    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_option_executions_dedupe
        ON option_executions (dedupe_hash)
        WHERE dedupe_hash IS NOT NULL
    """)
    # Scanner trades are live opportunities rather than permanent learning
    # scenarios. Remove them on the first application request after every option
    # leg has expired; manual strategies are intentionally retained.
    cur.execute("""
        DELETE FROM option_strategy_legs
        WHERE strategy_id IN (
            SELECT id
            FROM option_strategies
            WHERE origin = 'scanner'
              AND expires_on IS NOT NULL
              AND expires_on < DATE('now', 'localtime')
        )
    """)
    cur.execute("""
        DELETE FROM option_strategies
        WHERE origin = 'scanner'
          AND expires_on IS NOT NULL
          AND expires_on < DATE('now', 'localtime')
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS etf_providers (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            provider     TEXT NOT NULL UNIQUE,
            total_assets REAL,
            num_funds    INTEGER,
            avg_expense  REAL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS etf_provider_funds (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            provider_id INTEGER NOT NULL,
            symbol      TEXT NOT NULL,
            fund_name   TEXT,
            assets      REAL,
            div_yield   REAL,
            exp_ratio   REAL,
            change_1y   REAL,
            annual_div  REAL,
            ex_div_date TEXT,
            frequency   TEXT,
            payout_ratio REAL,
            div_growth  REAL,
            FOREIGN KEY (provider_id) REFERENCES etf_providers(id) ON DELETE CASCADE,
            UNIQUE (provider_id, symbol)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS portfolio_nav (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            profile_id  INTEGER NOT NULL DEFAULT 1,
            nav_date    DATE NOT NULL,
            total_value REAL NOT NULL,
            source      TEXT,
            created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (profile_id, nav_date)
        )
    """)

    # source: 'snapshot' = authoritative recorded value, 'backfill' = replayed from
    # transactions. Lets the chart repair regenerate only backfilled rows. Legacy rows
    # stay NULL (source unknown) and are treated as protected unless explicitly repaired.
    _nav_cols = {r[1] for r in cur.execute("PRAGMA table_info(portfolio_nav)").fetchall()}
    if "source" not in _nav_cols:
        cur.execute("ALTER TABLE portfolio_nav ADD COLUMN source TEXT")

    # Ticker -> display name, kept outside every profile because a name is not
    # portfolio data. A fully sold position is deleted from all_account_info, so
    # this is the only place a closed holding's name can survive. A row whose
    # name is blank records a completed lookup that found nothing (the normal
    # answer for a delisted symbol) so it is not retried on every page load.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS security_names (
            ticker     TEXT PRIMARY KEY,
            name       TEXT,
            source     TEXT,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS etf_type_overrides (
            ticker    TEXT PRIMARY KEY,
            fund_kind TEXT NOT NULL CHECK(fund_kind IN ('option_income','etf','cef')),
            note      TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Broker symbol -> Yahoo symbol. Broker exports carry symbols Yahoo does not
    # use: Interactive Brokers writes TSX Venture listings bare (PGDC, SCOT, SKP)
    # where Yahoo wants a suffix (PGDC.V), and preferreds as CIM-PRB where Yahoo
    # wants CIM-PB. The broker symbol stays the identity everywhere -- it is what
    # reconciles against a statement -- so the translation lives here and is
    # applied only at the moment we call Yahoo.
    #
    # A blank yahoo_symbol records a completed probe that found nothing, the same
    # convention security_names uses, so a genuinely unlistable symbol is not
    # re-probed on every refresh.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS symbol_map (
            broker_symbol TEXT PRIMARY KEY,
            yahoo_symbol  TEXT,
            source        TEXT,
            note          TEXT,
            updated_at    DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)

    _seed_etf_provider_data(conn)

    from watchlist_lists import ensure_watchlist_schema
    ensure_watchlist_schema(conn)

    # Distributions marked one-time on the Holdings screen: never projected.
    from one_time_distributions import ensure_schema as ensure_one_time_distribution_schema
    ensure_one_time_distribution_schema(conn)

    conn.commit()

    # Versioned migrations (schema_migrations.py) run last, so each step can
    # read every table created above. New schema changes go there, not here.
    from schema_migrations import run_migrations
    run_migrations(conn)

    if close:
        conn.close()
