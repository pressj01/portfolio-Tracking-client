"""Holdings CRUD

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import re
import sqlite3

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Holdings CRUD ──────────────────────────────────────────────────────────────

@_route("/api/holdings", methods=["GET"])
def list_holdings():
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    placeholders = ",".join("?" * len(pids))
    basis_total = _app._basis_total_expr("a")
    category_ids = [
        int(value)
        for value in request.args.get("category", "").split(",")
        if value.strip().isdigit()
    ]
    subcategory_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))
    requested_tickers = {
        _app._accounting_symbol_for_ticker(value)
        for value in request.args.get("tickers", "").split(",")
        if value.strip()
    }
    selected_tickers = None
    if category_ids or subcategory_ids:
        conditions = []
        category_params = list(pids)
        if category_ids:
            conditions.append(
                f"category_id IN ({','.join('?' * len(category_ids))})"
            )
            category_params.extend(category_ids)
        if subcategory_ids:
            # A sub-category also brings in everything nested under it.
            subcategory_ids = _app._expand_subcategory_ids(conn, pids, subcategory_ids)
            conditions.append(
                f"subcategory_id IN ({','.join('?' * len(subcategory_ids))})"
            )
            category_params.extend(subcategory_ids)
        selected_tickers = {
            _app._accounting_symbol_for_ticker(row["ticker"])
            for row in conn.execute(
                f"""SELECT DISTINCT ticker
                    FROM ticker_categories
                    WHERE profile_id IN ({placeholders})
                      AND ({' OR '.join(conditions)})""",
                category_params,
            ).fetchall()
        }
    if requested_tickers:
        selected_tickers = (
            requested_tickers
            if selected_tickers is None
            else selected_tickers & requested_tickers
        )
    if _app._repair_drip_tracking_for_profiles(conn, pids):
        conn.commit()
    # Bring the DRIP boxes up to the newest payment evidence before reading them.
    reinvest_evidence = _app._refresh_reinvest_flags(conn, pids)
    conn.commit()

    if is_agg and len(pids) > 1:
        # Each account's stored total is authoritative for that account (see
        # _basis_total_expr), so the combined total is their sum. Rebuilding it
        # as quantity x average price put AITX $27.80 under the two accounts
        # that hold it.
        original_total = _app._basis_total_expr("a", "original")
        broker_total = _app._basis_total_expr("a", "broker_adjusted")

        # Aggregate: combine duplicate tickers across portfolios. The payout
        # history columns (ytd, total divs, current month) are placeholders
        # here; _apply_account_summed_holding_figures replaces them below.
        rows = conn.execute(
            f"""SELECT
                   a.ticker,
                   MAX(a.description) as description,
                   MAX(a.classification_type) as classification_type,
                   SUM(a.quantity) as quantity,
                   CASE WHEN SUM(a.quantity) > 0 THEN SUM({basis_total}) / SUM(a.quantity) ELSE 0 END as price_paid,
                   MAX(a.current_price) as current_price,
                   SUM({basis_total}) as purchase_value,
                   CASE WHEN SUM(a.quantity) > 0 THEN SUM(a.quantity * COALESCE(a.original_price_paid, a.price_paid)) / SUM(a.quantity) ELSE 0 END as original_price_paid,
                   SUM({original_total}) as original_purchase_value,
                   CASE WHEN SUM(a.quantity) > 0 THEN SUM(a.quantity * COALESCE(a.broker_price_paid, a.price_paid)) / SUM(a.quantity) ELSE 0 END as broker_price_paid,
                   SUM({broker_total}) as broker_purchase_value,
                   SUM(a.current_value) as current_value,
                   SUM(a.current_value) - SUM({basis_total}) as gain_or_loss,
                   CASE WHEN SUM({basis_total}) > 0 THEN (SUM(a.current_value) - SUM({basis_total})) / SUM({basis_total}) ELSE 0 END as gain_or_loss_percentage,
                   CASE WHEN SUM({basis_total}) > 0 THEN (SUM(a.current_value) - SUM({basis_total})) / SUM({basis_total}) ELSE 0 END as percent_change,
                   MAX(a.div_frequency) as div_frequency,
                   -- Pinned if any account's row is: update_holding sets the
                   -- lock on every row for the ticker, so MAX means "somebody
                   -- corrected this" rather than an alphabetical accident.
                   MAX(a.div_frequency_locked) as div_frequency_locked,
                   MAX(a.reinvest) as reinvest,
                   MAX(a.ex_div_date) as ex_div_date,
                   MAX(a.div_pay_date) as div_pay_date,
                   CASE WHEN SUM(a.quantity) > 0 THEN SUM(a.dividend_paid) / SUM(a.quantity) ELSE MAX(a.div) END as div,
                   SUM(a.dividend_paid) as dividend_paid,
                   SUM(a.estim_payment_per_year) as estim_payment_per_year,
                   SUM(a.approx_monthly_income) as approx_monthly_income,
                   SUM(CASE WHEN a.reinvest = 'Y' THEN a.approx_monthly_income ELSE 0 END) as monthly_income_reinvested,
                   SUM(CASE WHEN a.reinvest != 'Y' OR a.reinvest IS NULL THEN a.approx_monthly_income ELSE 0 END) as monthly_income_not_reinvested,
                   SUM(a.withdraw_8pct_cost_annually) as withdraw_8pct_cost_annually,
                   SUM(a.withdraw_8pct_per_month) as withdraw_8pct_per_month,
                   SUM(a.cash_not_reinvested) as cash_not_reinvested,
                   SUM(a.total_cash_reinvested) as total_cash_reinvested,
                   CASE WHEN SUM({basis_total}) > 0 THEN SUM(a.estim_payment_per_year) / SUM({basis_total}) ELSE 0 END as annual_yield_on_cost,
                   CASE WHEN SUM(a.current_value) > 0 THEN SUM(a.estim_payment_per_year) / SUM(a.current_value) ELSE 0 END as current_annual_yield,
                   NULL as percent_of_account,
                   SUM(a.shares_bought_from_dividend) as shares_bought_from_dividend,
                   SUM(a.shares_bought_in_year) as shares_bought_in_year,
                   SUM(a.shares_in_month) as shares_in_month,
                   SUM(a.ytd_divs) as ytd_divs,
                   SUM(a.total_divs_received) as total_divs_received,
                   CASE WHEN SUM({basis_total}) > 0 THEN SUM(a.total_divs_received) / SUM({basis_total}) ELSE 0 END as paid_for_itself,
                   MAX(a.import_date) as import_date,
                   MIN(a.purchase_date) as purchase_date,
                   SUM(a.current_month_income) as current_month_income,
                   CASE
                       WHEN SUM(CASE WHEN a.nav_erosion_scope = 'test' THEN 1 ELSE 0 END) > 0 THEN 'test'
                       WHEN SUM(CASE WHEN a.nav_erosion_scope = 'skip' THEN 1 ELSE 0 END) = COUNT(*) THEN 'skip'
                       ELSE 'auto'
                   END as nav_erosion_scope,
                   MAX(a.nav_benchmark_override) as nav_benchmark_override,
                   GROUP_CONCAT(DISTINCT COALESCE(a.dividend_actuals_source, 'none')) as dividend_actuals_sources,
                   (SELECT c2.name FROM ticker_categories tc2
                    JOIN categories c2 ON tc2.category_id = c2.id
                    WHERE tc2.ticker = a.ticker AND tc2.profile_id = (
                        SELECT a2.profile_id FROM all_account_info a2
                        WHERE a2.ticker = a.ticker AND a2.profile_id IN ({placeholders})
                        ORDER BY a2.quantity DESC LIMIT 1
                    ) LIMIT 1) as category,
                   (SELECT tc3.subcategory_id FROM ticker_categories tc3
                    WHERE tc3.ticker = a.ticker AND tc3.profile_id = (
                        SELECT a3.profile_id FROM all_account_info a3
                        WHERE a3.ticker = a.ticker AND a3.profile_id IN ({placeholders})
                        ORDER BY a3.quantity DESC LIMIT 1
                    ) LIMIT 1) as subcategory_id,
                   (SELECT s4.name FROM ticker_categories tc4
                    JOIN subcategories s4 ON tc4.subcategory_id = s4.id
                    WHERE tc4.ticker = a.ticker AND tc4.profile_id = (
                        SELECT a4.profile_id FROM all_account_info a4
                        WHERE a4.ticker = a.ticker AND a4.profile_id IN ({placeholders})
                        ORDER BY a4.quantity DESC LIMIT 1
                    ) LIMIT 1) as subcategory
               FROM all_account_info a
               WHERE a.profile_id IN ({placeholders})
               GROUP BY a.ticker
               HAVING SUM(COALESCE(a.quantity, 0)) > 1e-9
               ORDER BY a.ticker""",
            pids + pids + pids + pids,
        ).fetchall()
    else:
        pid = pids[0]
        rows = conn.execute(
            """SELECT a.*,
                      (SELECT c.name FROM ticker_categories tc
                       JOIN categories c ON tc.category_id = c.id
                       WHERE tc.ticker = a.ticker AND tc.profile_id = a.profile_id
                       LIMIT 1) AS category,
                      (SELECT tc.subcategory_id FROM ticker_categories tc
                       WHERE tc.ticker = a.ticker AND tc.profile_id = a.profile_id
                       LIMIT 1) AS subcategory_id,
                      (SELECT s.name FROM ticker_categories tc
                       JOIN subcategories s ON tc.subcategory_id = s.id
                       WHERE tc.ticker = a.ticker AND tc.profile_id = a.profile_id
                       LIMIT 1) AS subcategory
               FROM all_account_info a
               WHERE a.profile_id = ?
                 AND COALESCE(a.quantity, 0) > 1e-9
               ORDER BY a.ticker""",
            (pid,),
        ).fetchall()

    # Recalculate percent_of_account
    results = _app.rows_to_dicts(rows)
    # Sub-categories nest to any depth. Give each holding its chain of
    # sub-categories (top first), so a client-side filter on a parent
    # sub-category also matches holdings in the ones nested inside it.
    _app._attach_subcategory_paths(conn, pids, results)
    if selected_tickers is not None:
        results = [
            row for row in results
            if _app._accounting_symbol_for_ticker(row.get("ticker")) in selected_tickers
        ]
    if is_agg and len(pids) > 1:
        # Replace the aggregate query's MAX() picks for security-level text
        # columns, which order alphabetically and so can report a quarterly
        # cadence for a fund every account records as monthly.
        security_metadata = _app._security_level_metadata_by_ticker(conn, pids)
        for r in results:
            for field, value in security_metadata.get(r.get("ticker"), {}).items():
                r[field] = value
    payment_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, pids)
    _app._apply_dividend_payment_total_floor(
        results,
        _app._dividend_payment_totals_by_ticker(conn, payment_profile_ids),
        _app._dividend_payments_before_purchase_by_ticker(conn, payment_profile_ids),
    )
    _app._apply_basis_mode_to_holdings(
        results,
        _app._cumulative_invested_cost_by_ticker(conn, payment_profile_ids),
        _app._realized_gains_by_ticker(conn, payment_profile_ids),
        _app._realized_gains_by_ticker(conn, payment_profile_ids, all_time=True),
        _app._realized_all_time_accounts_by_ticker(conn, payment_profile_ids),
    )
    _app._apply_quantity_accounts(
        results,
        _app._quantity_accounts_by_ticker(conn, payment_profile_ids),
    )
    _app._apply_holding_display_quantities(results)

    # Single-profile reads return all_account_info.* verbatim, so a stale
    # stored current_annual_yield / annual_yield_on_cost (e.g. left at 0 while
    # estim_payment_per_year is populated) would surface here. The aggregate
    # path already recomputes these in SQL; mirror that for the single path so
    # derived yields are always consistent with estim_payment_per_year.
    if not (is_agg and len(pids) > 1):
        for r in results:
            estim = r.get("estim_payment_per_year") or 0
            cv = r.get("current_value") or 0
            pv = r.get("purchase_value") or 0
            r["current_annual_yield"] = (estim / cv) if cv > 0 else 0
            r["annual_yield_on_cost"] = (estim / pv) if pv > 0 else 0

    total_value = sum(r.get("current_value") or 0 for r in results)
    if total_value > 0:
        for r in results:
            r["percent_of_account"] = (r.get("current_value") or 0) / total_value

    # Use stored actuals from refresh if available, otherwise estimate.
    # IMPORTANT: use "is None" not falsy check — 0 is a valid actual value
    # (e.g. no dividends received yet this month) and should NOT trigger
    # the full-month estimate fallback.
    for r in results:
        raw_sources = r.pop("dividend_actuals_sources", None)
        if raw_sources is not None:
            source_set = {s for s in str(raw_sources).split(",") if s and s != "none"}
            r["dividend_actuals_source"] = (
                next(iter(source_set)) if len(source_set) == 1
                else "mixed" if len(source_set) > 1
                else "none"
            )
        if r.get("current_month_income") is None:
            r["current_month_income"] = _app._estimate_current_month_income(r)
        if r.get("ytd_divs") is None:
            r["ytd_divs"] = _app._estimate_ytd_income(r)
    if _app._holdings_scope_is_combined(pids, payment_profile_ids):
        _app._apply_account_summed_holding_figures(
            results,
            _app._holding_figures_summed_by_account(conn, payment_profile_ids),
        )
    else:
        _app._apply_recorded_dividend_income(conn, results, payment_profile_ids)
    # For single-profile queries, compute reinvested/not-reinvested splits.
    # Owner (profile_id=1) uses sub-account DRIP ratios since the Owner
    # flag may be stale.  Sub-accounts use their own flag directly.
    if not is_agg or len(pids) <= 1:
        pid = pids[0]
        if pid == 1:
            # Owner: derive split from sub-accounts flagged as part of Owner
            member_rows = conn.execute(
                "SELECT id FROM profiles WHERE include_in_owner = 1 AND id != 1"
            ).fetchall()
            member_ids = [r["id"] if isinstance(r, dict) else r[0]
                          for r in member_rows]

            if member_ids:
                mph = ",".join("?" * len(member_ids))
                drip_rows = conn.execute(
                    f"""SELECT ticker,
                           SUM(CASE WHEN reinvest = 'Y' THEN approx_monthly_income ELSE 0 END) as ri,
                           SUM(approx_monthly_income) as ti
                        FROM all_account_info
                        WHERE profile_id IN ({mph})
                        GROUP BY ticker""",
                    member_ids,
                ).fetchall()
                drip_map = {}
                for dr in drip_rows:
                    t = dr["ticker"] if isinstance(dr, dict) else dr[0]
                    ri = (dr["ri"] if isinstance(dr, dict) else dr[1]) or 0
                    ti = (dr["ti"] if isinstance(dr, dict) else dr[2]) or 0
                    drip_map[t] = ri / ti if ti > 0 else 0

                for r in results:
                    if r.get("monthly_income_reinvested") is None:
                        mi = r.get("approx_monthly_income") or 0
                        pct = drip_map.get(r["ticker"], 0)
                        r["monthly_income_reinvested"] = round(mi * pct, 2)
                        r["monthly_income_not_reinvested"] = round(mi * (1 - pct), 2)
            else:
                for r in results:
                    if r.get("monthly_income_reinvested") is None:
                        mi = r.get("approx_monthly_income") or 0
                        if r.get("reinvest") == "Y":
                            r["monthly_income_reinvested"] = mi
                            r["monthly_income_not_reinvested"] = 0
                        else:
                            r["monthly_income_reinvested"] = 0
                            r["monthly_income_not_reinvested"] = mi
        else:
            # Sub-account: use its own DRIP flag directly
            for r in results:
                if r.get("monthly_income_reinvested") is None:
                    mi = r.get("approx_monthly_income") or 0
                    if r.get("reinvest") == "Y":
                        r["monthly_income_reinvested"] = mi
                        r["monthly_income_not_reinvested"] = 0
                    else:
                        r["monthly_income_reinvested"] = 0
                        r["monthly_income_not_reinvested"] = mi

    _app._attach_reinvest_details(conn, results, pids, reinvest_evidence)

    # Reuse an already-resolved calendar date when one is available, but never
    # make the latency-sensitive holdings request populate that cache. Calendar
    # and background paths own the external issuer/Yahoo lookups.
    try:
        calendar_holdings = _app._dividend_calendar_holdings_for_view(conn, is_agg, pids)
        calendar_events = _app._cached_dividend_calendar_events(calendar_holdings, is_agg, pids)
        if calendar_events is not None:
            _app._apply_resolved_pay_dates(results, calendar_events)
    except Exception:
        # Holdings must remain available even when an external calendar source
        # is temporarily unavailable; the stored date is the safe fallback.
        pass

    from one_time_distributions import flagged as _one_time_flagged
    one_time = _one_time_flagged(conn)
    for r in results:
        flag = one_time.get(str(r.get("ticker") or "").upper())
        r["one_time_distribution"] = flag is not None
        r["one_time_ex_date"] = flag["ex_date"] if flag else None

    conn.close()
    return jsonify(results)


@_route("/api/holdings/<ticker>/one-time-distribution", methods=["PUT"])
def update_holding_one_time_distribution(ticker):
    """Mark a fund's distribution one-time (never projected forward), or clear it.

    The flag is the fund's, so it applies to every account holding the ticker.
    Marking zeroes forward income at once (one_time_distributions keeps it at 0
    through every later refresh); clearing recomputes it from Div/Share and the
    frequency, as the refresh would.
    """
    from one_time_distributions import set_flag

    data = request.get_json() or {}
    ticker = ticker.upper()
    one_time = bool(data.get("one_time"))
    conn = _app.get_connection()
    rows = conn.execute(
        "SELECT profile_id, div, ex_div_date FROM all_account_info WHERE UPPER(ticker) = ?",
        (ticker,),
    ).fetchall()
    if not rows:
        conn.close()
        return jsonify({"error": f"{ticker} not found"}), 404

    # Remember which payment was flagged, so the calendar still shows a
    # distribution the fund declares after it.
    ex_date = None
    amount = None
    for row in rows:
        parsed = _app._parse_timestamp_value(row["ex_div_date"])
        if parsed is not None and (ex_date is None or parsed.date().isoformat() > ex_date):
            ex_date = parsed.date().isoformat()
            amount = float(row["div"] or 0) or None
    set_flag(conn, ticker, one_time, ex_date=ex_date, amount=amount)
    profile_ids = sorted({int(row["profile_id"]) for row in rows})
    if not one_time:
        for pid in profile_ids:
            _app._recompute_position_income_fields(conn, pid, ticker)
    conn.commit()
    _app._clear_dividend_event_caches()
    for pid in profile_ids:
        _app.populate_holdings(pid)
        _app.populate_dividends(pid)
    conn.close()
    return jsonify({
        "ticker": ticker,
        "one_time_distribution": one_time,
        "one_time_ex_date": ex_date if one_time else None,
        "profile_ids": profile_ids,
    })


@_route("/api/holdings/ttm-income", methods=["GET"])
def holdings_ttm_income():
    """Trailing-12-month income per held ticker, for the Portfolio overview."""
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        return jsonify(_app._ttm_dividend_income_by_held_ticker(conn, is_agg, pids))
    finally:
        conn.close()


@_route("/api/holdings", methods=["POST"])
def add_holding():
    """Add a single holding manually."""
    profile_id = _app.get_profile_id()
    data = _app._prepare_manual_holding_payload(request.get_json() or {})
    ticker = (data.get("ticker") or "").strip().upper()
    if not ticker:
        return jsonify({"error": "Ticker is required"}), 400

    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    # Check for duplicate
    existing = conn.execute(
        "SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": f"{ticker} already exists for this profile"}), 409

    cols = ["ticker", "profile_id"]
    vals = [ticker, profile_id]
    allowed_fields = [
        "description", "classification_type", "price_paid", "current_price",
        "quantity", "purchase_value", "original_price_paid", "original_purchase_value",
        "broker_price_paid", "broker_purchase_value", "current_value", "gain_or_loss",
        "gain_or_loss_percentage", "percent_change", "div_frequency", "reinvest",
        "ex_div_date", "div_pay_date", "div", "dividend_paid", "estim_payment_per_year",
        "approx_monthly_income", "annual_yield_on_cost", "current_annual_yield",
        "purchase_date", "ytd_divs", "total_divs_received", "paid_for_itself",
        "cash_not_reinvested", "total_cash_reinvested", "shares_bought_from_dividend",
        "nav_erosion_scope", "nav_benchmark_override",
    ]
    for field in allowed_fields:
        if field in data and data[field] is not None:
            cols.append(field)
            vals.append(data[field])

    # Set base_quantity and import_date for DRIP tracking
    from datetime import date as _date
    qty_val = data.get("quantity")
    if qty_val is not None:
        cols.append("base_quantity")
        vals.append(qty_val)
    cols.append("import_date")
    vals.append(_date.today().isoformat())

    placeholders = ", ".join(["?"] * len(cols))
    conn.execute(
        f"INSERT INTO all_account_info ({', '.join(cols)}) VALUES ({placeholders})",
        vals,
    )
    _app._apply_holding_category_payload(conn, profile_id, ticker, data)

    _app._recompute_position_income_fields(conn, profile_id, ticker)
    conn.commit()

    # Update derived tables
    _app.populate_holdings(profile_id)
    _app.populate_dividends(profile_id)
    conn.close()
    return jsonify({"ticker": ticker, "message": f"{ticker} added"}), 201


@_route("/api/holdings/<ticker>", methods=["PUT"])
def update_holding(ticker):
    """Update a holding's fields."""
    is_agg, pids = _app.get_profile_filter()
    data = request.get_json() or {}
    old_ticker = ticker.upper()
    requested_ticker = str(data.pop("ticker", old_ticker) or "").strip().upper()
    if not requested_ticker:
        return jsonify({"error": "Ticker is required"}), 400
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,19}", requested_ticker):
        return jsonify({
            "error": "Ticker must start with a letter or number and contain only letters, numbers, periods, or hyphens."
        }), 400

    if is_agg:
        profile_id = _app._resolve_aggregate_profile(old_ticker, pids)
    else:
        profile_id = pids[0]

    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    existing = conn.execute(
        # The dividend columns trail the basis ones because the recompute below
        # reads estim_payment_per_year positionally.
        "SELECT quantity, price_paid, current_price, purchase_value, current_value, "
        "       total_divs_received, estim_payment_per_year, broker_price_paid, "
        "       broker_purchase_value, original_price_paid, original_purchase_value, "
        "       div, div_frequency, ex_div_date, div_pay_date "
        "FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (old_ticker, profile_id),
    ).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": f"{old_ticker} not found"}), 404
    clear_div_override = bool(data.pop("div_manual_clear", False))
    # Released separately from the amount: the two pins answer different
    # questions and the modal offers each its own "use market data now".
    clear_dates_override = bool(data.pop("div_dates_manual_clear", False))
    data = _app._prepare_manual_holding_payload(data, existing)

    allowed_fields = [
        "description", "classification_type", "price_paid", "current_price",
        "quantity", "purchase_value", "original_price_paid", "original_purchase_value",
        "broker_price_paid", "broker_purchase_value", "current_value", "gain_or_loss",
        "gain_or_loss_percentage", "percent_change", "div_frequency", "reinvest",
        "ex_div_date", "div_pay_date", "div", "dividend_paid", "estim_payment_per_year",
        "approx_monthly_income", "annual_yield_on_cost", "current_annual_yield",
        "purchase_date", "ytd_divs", "total_divs_received", "paid_for_itself",
        "cash_not_reinvested", "total_cash_reinvested", "shares_bought_from_dividend",
        "nav_erosion_scope", "nav_benchmark_override",
    ]
    updates = []
    vals = []
    for field in allowed_fields:
        if field in data:
            updates.append(f"{field} = ?")
            vals.append(data[field])

    # A frequency picked on the holdings screen is a deliberate correction of
    # what the refresh infers, so pin it. Clearing the field is how that pin is
    # released — the only one of the three with no expiry, so without this a
    # correction could never be taken back. Blank means "work it out", and both
    # the refresh and the calendar go back to inferring the cadence.
    if "div_frequency" in data:
        updates.append("div_frequency_locked = ?")
        vals.append(1 if str(data["div_frequency"] or "").strip() else 0)

    # Same for a hand-typed Div/Share, except this pin expires. Without it the
    # refresh puts Yahoo's amount straight back — and the dashboard runs one on
    # load, so the edit never survived long enough to be seen anywhere.
    div_override = {}
    if clear_div_override:
        div_override = {"div_manual_until": None, "div_manual_set_at": None}
    elif "div" in data and _app._manual_dividend_value_changed(existing["div"], data["div"]):
        today = datetime.date.today()
        div_override = {
            "div_manual_until": _app._manual_dividend_override_expiry(
                data.get("ex_div_date", existing["ex_div_date"]),
                data.get("div_frequency", existing["div_frequency"]),
                today=today,
            ),
            "div_manual_set_at": today.isoformat(),
        }
    for field, value in div_override.items():
        updates.append(f"{field} = ?")
        vals.append(value)

    # And the same for a hand-typed schedule. Looking up the real ex-div/pay
    # dates is the most common correction users make here, and every one of them
    # was being thrown away: the refresh rewrites both columns unconditionally,
    # and the dividend calendar re-derives them from the issuer feed on top of
    # that. Anchored on the entered pay date per the rule above.
    dates_override = {}
    if clear_dates_override:
        dates_override = {
            "div_dates_manual_until": None,
            "div_dates_manual_set_at": None,
        }
    elif ("ex_div_date" in data and _app._manual_dividend_date_changed(
        existing["ex_div_date"], data["ex_div_date"]
    )) or ("div_pay_date" in data and _app._manual_dividend_date_changed(
        existing["div_pay_date"], data["div_pay_date"]
    )):
        today = datetime.date.today()
        dates_override = {
            "div_dates_manual_until": _app._manual_dividend_dates_override_expiry(
                data.get("div_pay_date", existing["div_pay_date"]),
                data.get("ex_div_date", existing["ex_div_date"]),
                data.get("div_frequency", existing["div_frequency"]),
                today=today,
            ),
            "div_dates_manual_set_at": today.isoformat(),
        }
    for field, value in dates_override.items():
        updates.append(f"{field} = ?")
        vals.append(value)

    # A DRIP box ticked by hand is evidence dated today. It holds until a newer
    # payment shows what the broker actually did (drip_ledger.apply_reinvest_evidence).
    # Owner's box speaks for its accounts: the Holdings checkbox sends
    # reinvest_all_accounts, and every member holding the ticker follows.
    reinvest_members = []
    if "reinvest" in data:
        new_flag = "Y" if str(data["reinvest"] or "").strip().upper() == "Y" else "N"
        data["reinvest"] = new_flag
        current = conn.execute(
            "SELECT reinvest FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (old_ticker, profile_id),
        ).fetchone()
        current_flag = "Y" if str((current[0] if current else "") or "").strip().upper() == "Y" else "N"
        if new_flag != current_flag or data.get("reinvest_all_accounts"):
            updates.extend(["reinvest_source = ?", "reinvest_as_of = ?"])
            vals.extend(["manual", datetime.date.today().isoformat()])
        if profile_id == 1 and data.get("reinvest_all_accounts") and _app._owner_profile_is_active(conn):
            reinvest_members = [
                row[0] for row in conn.execute(
                    """SELECT a.profile_id FROM all_account_info a JOIN profiles p ON p.id = a.profile_id
                       WHERE a.ticker = ? AND p.id != 1 AND p.include_in_owner = 1""",
                    (old_ticker,),
                ).fetchall()
            ]

    # When quantity is manually changed, reset base_quantity and import_date
    # so DRIP simulation restarts from this point (the user's new share count
    # already accounts for any DRIP up to now)
    if "quantity" in data:
        from datetime import date as _date
        updates.append("base_quantity = ?")
        vals.append(data["quantity"])
        updates.append("import_date = ?")
        vals.append(_date.today().isoformat())

    renaming = requested_ticker != old_ticker
    if not updates and not renaming:
        conn.close()
        return jsonify({"error": "No fields to update"}), 400

    rename_result = {"profile_ids": [], "records_changed": 0}
    if renaming:
        try:
            rename_result = _app._rename_holding_ticker_records(
                conn, old_ticker, requested_ticker
            )
        except _app._TickerRenameConflict as exc:
            conn.rollback()
            conn.close()
            return jsonify({"error": str(exc)}), 409
        except sqlite3.IntegrityError:
            conn.rollback()
            conn.close()
            return jsonify({
                "error": (
                    f"Cannot rename {old_ticker} to {requested_ticker} because the new ticker "
                    "already has conflicting portfolio data."
                )
            }), 409

    ticker = requested_ticker

    if updates:
        vals.extend([ticker, profile_id])
        conn.execute(
            f"UPDATE all_account_info SET {', '.join(updates)} WHERE ticker = ? AND profile_id = ?",
            vals,
        )
    _app._apply_holding_category_payload(conn, profile_id, ticker, data)

    previous_quantity = existing["quantity"] if isinstance(existing, dict) else existing[0]
    previous_annual_income = existing["estim_payment_per_year"] if isinstance(existing, dict) else existing[6]
    _app._recompute_position_income_fields(
        conn,
        profile_id,
        ticker,
        previous_quantity=previous_quantity,
        previous_annual_income=previous_annual_income,
    )
    # A fund pays the same amount per share into every account that holds it, so
    # a corrected Div/Share — and the pin keeping it — belongs to all of them.
    # Only when it actually changed: an unchanged resubmit must not overwrite
    # what other accounts recorded.
    div_shared = dict(div_override)
    if div_override and not clear_div_override:
        div_shared["div"] = data["div"]
    # A fund declares one schedule for every account holding it, so the date pin
    # travels with the ex-div/pay dates that _SECURITY_LEVEL_HOLDING_FIELDS
    # already copies. Without it the edited account holds the typed dates while
    # every other one keeps letting the refresh rewrite them.
    div_shared.update(dates_override)
    propagated_pids = _app._propagate_security_level_fields(
        conn, ticker, data, profile_id, extra_shared=div_shared
    )
    if reinvest_members:
        member_marks = ",".join("?" * len(reinvest_members))
        conn.execute(
            f"""UPDATE all_account_info SET reinvest = ?, reinvest_source = 'manual', reinvest_as_of = ?
                WHERE ticker = ? AND profile_id IN ({member_marks})""",
            [data["reinvest"], datetime.date.today().isoformat(), ticker, *reinvest_members],
        )
        _app._sync_owner_drip_flags(conn, [ticker])
    conn.commit()

    refresh_profile_ids = list(dict.fromkeys(
        [profile_id] + rename_result["profile_ids"] + propagated_pids + reinvest_members
    ))
    for pid in refresh_profile_ids:
        _app.populate_holdings(pid)
        _app.populate_dividends(pid)
    conn.close()
    message = (
        f"{old_ticker} renamed to {ticker} and updated across "
        f"{len(rename_result['profile_ids'])} portfolio"
        f"{'' if len(rename_result['profile_ids']) == 1 else 's'}"
        if renaming else f"{ticker} updated"
    )
    return jsonify({
        "ticker": ticker,
        "old_ticker": old_ticker if renaming else None,
        "renamed_profiles": rename_result["profile_ids"],
        "records_changed": rename_result["records_changed"],
        "message": message,
    })


@_route("/api/holdings/<ticker>/nav-erosion-scope", methods=["PUT"])
def update_holding_nav_erosion_scope(ticker):
    """Override whether a holding should be tested for NAV erosion and compared to a benchmark."""
    is_agg, pids = _app.get_profile_filter()
    data = request.get_json() or {}
    ticker = ticker.upper()
    scope = str(data.get("nav_erosion_scope") or "auto").strip().lower()
    if scope not in {"auto", "test", "skip"}:
        return jsonify({"error": "nav_erosion_scope must be auto, test, or skip"}), 400
    benchmark = str(data.get("nav_benchmark_override") or "").strip().upper()
    benchmark = benchmark or None

    # An aggregate shows one setting per ticker, merged across its members
    # with "test" winning. Writing only the largest member left the others
    # on their old value, so switching off Include (manual) never stuck.
    write_ids = list(pids) if is_agg else [pids[0]]
    marks = ",".join("?" * len(write_ids))

    conn = _app.get_connection()
    existing = conn.execute(
        f"SELECT 1 FROM all_account_info WHERE UPPER(ticker) = ? AND profile_id IN ({marks})",
        [ticker] + write_ids,
    ).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": f"{ticker} not found"}), 404

    conn.execute(
        f"UPDATE all_account_info SET nav_erosion_scope = ?, nav_benchmark_override = ? "
        f"WHERE UPPER(ticker) = ? AND profile_id IN ({marks})",
        [scope, benchmark, ticker] + write_ids,
    )
    conn.commit()
    conn.close()
    _app._PORTFOLIO_COVERAGE_CACHE.clear()
    _app._NAV_ASSESSMENT_CACHE.clear()
    return jsonify({
        "ticker": ticker,
        "nav_erosion_scope": scope,
        "nav_benchmark_override": benchmark,
        "message": f"{ticker} NAV erosion testing set to {scope}",
    })


@_route("/api/holdings/<ticker>", methods=["DELETE"])
def delete_holding(ticker):
    """Delete a holding."""
    is_agg, pids = _app.get_profile_filter()
    if is_agg:
        profile_id = _app._resolve_aggregate_profile(ticker, pids)
    else:
        profile_id = pids[0]
    ticker = ticker.upper()
    conn = _app.get_connection()
    _app._delete_profile_ticker_records(conn, profile_id, ticker, include_transactions=True)
    conn.commit()
    conn.close()
    return jsonify({"ticker": ticker, "message": f"{ticker} deleted"})



def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py).

    The first app module registered is the one helpers are read from. A test
    run can import app.py twice under two names (``app`` and ``backend.app``);
    both get the routes, and the first one's helpers and patches apply.
    """
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
