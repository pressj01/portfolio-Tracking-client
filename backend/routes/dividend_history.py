"""Dividend History

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Dividend History ───────────────────────────────────────────────────────────

@_route("/api/dividend-history/data", methods=["GET"])
def dividend_history_data():
    """Return dividend income time-series in yearly, monthly, or weekly granularity."""
    import datetime
    from collections import defaultdict

    view = request.args.get("view", "monthly")  # yearly | monthly | weekly
    months_back = int(request.args.get("months_back", 60 if view == "monthly" else 12))
    cat_param = request.args.get("category", "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))

    is_agg, pids = _app.get_profile_filter()
    profile_id = pids[0]
    conn = _app.get_connection()
    # Payments are recorded on the account that received them, never on the
    # Owner roll-up itself. Reading profile 1 literally returns no payment
    # rows and falls through to stale monthly/weekly payout tables — the same
    # Owner expansion the dividend ledger already uses.
    payment_pids = _app._dividend_payment_profile_ids_for_read(conn, pids)

    # Categories for filter dropdown
    cats = conn.execute(
        "SELECT id, name FROM categories WHERE profile_id = ? ORDER BY sort_order, name",
        (profile_id,),
    ).fetchall()
    categories = [{"id": c["id"], "name": c["name"]} for c in cats]
    _app._attach_subcategories(conn, pids, categories)

    # Resolve category / sub-category filter to ticker set
    filtered_tickers = None
    if cat_ids or sub_ids:
        filtered_tickers = _app._subcategory_ticker_set(conn, pids, sub_ids)
        cat_names = [c["name"] for c in categories if str(c["id"]) in cat_ids]
        if cat_names:
            placeholders = ",".join("?" * len(pids))
            cat_rows = conn.execute(
                f"SELECT DISTINCT tc.ticker FROM ticker_categories tc "
                f"JOIN categories c ON c.id = tc.category_id "
                f"WHERE tc.profile_id IN ({placeholders}) AND c.name IN ({','.join('?' * len(cat_names))})",
                pids + cat_names,
            ).fetchall()
            filtered_tickers |= {r["ticker"] for r in cat_rows}
            # Also include tickers mapped via classification_type
            _CLASSIFICATION_NAMES_REV = {}
            for ct_val, ct_name in _app._CLASSIFICATION_NAMES.items():
                _CLASSIFICATION_NAMES_REV.setdefault(ct_name, []).append(ct_val)
            ct_vals = []
            for cn in cat_names:
                ct_vals.extend(_CLASSIFICATION_NAMES_REV.get(cn, []))
            if ct_vals:
                ct_ph = ",".join("?" * len(ct_vals))
                ct_rows = conn.execute(
                    f"SELECT DISTINCT ticker FROM all_account_info "
                    f"WHERE classification_type IN ({ct_ph}) AND profile_id IN ({placeholders})",
                    ct_vals + pids,
                ).fetchall()
                filtered_tickers |= {r["ticker"] for r in ct_rows}

    # Compute category ratio for proportional filtering on aggregate tables
    cat_ratio = 1.0
    if filtered_tickers is not None:
        total_annual = conn.execute(
            f"SELECT IFNULL(SUM(estim_payment_per_year), 0) as total FROM all_account_info "
            f"WHERE profile_id IN ({','.join('?' * len(pids))}) AND IFNULL(quantity, 0) > 0",
            pids,
        ).fetchone()["total"]
        if total_annual > 0:
            ticker_ph = ",".join("?" * len(filtered_tickers))
            cat_annual = conn.execute(
                f"SELECT IFNULL(SUM(estim_payment_per_year), 0) as total FROM all_account_info "
                f"WHERE profile_id IN ({','.join('?' * len(pids))}) AND IFNULL(quantity, 0) > 0 "
                f"AND ticker IN ({ticker_ph})",
                pids + list(filtered_tickers),
            ).fetchone()["total"]
            cat_ratio = cat_annual / total_annual
        else:
            cat_ratio = 0.0

    today = datetime.date.today()
    labels = []
    values = []
    partial_periods = []
    placeholders = ",".join("?" * len(pids))
    payment_placeholders = ",".join("?" * len(payment_pids))

    def _payment_query_parts(extra_clauses=(), extra_params=()):
        clauses = [f"profile_id IN ({payment_placeholders})"]
        params = list(payment_pids)
        if filtered_tickers is not None:
            if filtered_tickers:
                ticker_ph = ",".join("?" * len(filtered_tickers))
                clauses.append(f"ticker IN ({ticker_ph})")
                params.extend(sorted(filtered_tickers))
            else:
                clauses.append("1 = 0")
        clauses.extend(extra_clauses)
        params.extend(extra_params)
        return " AND ".join(clauses), params

    def _has_non_refresh_payments(rows):
        return any(
            "refresh_estimate" not in {
                s.strip().lower()
                for s in str(row["sources"] or "").split(",")
                if s.strip()
            }
            for row in rows
        )

    def _only_refresh_estimate_payments(rows):
        return bool(rows) and not _has_non_refresh_payments(rows)

    def _holding_rows_for_estimates():
        clauses = [f"profile_id IN ({placeholders})", "IFNULL(quantity, 0) > 0"]
        params = list(pids)
        if filtered_tickers is not None:
            if filtered_tickers:
                ticker_ph = ",".join("?" * len(filtered_tickers))
                clauses.append(f"ticker IN ({ticker_ph})")
                params.extend(sorted(filtered_tickers))
            else:
                clauses.append("1 = 0")
        return conn.execute(
            f"""SELECT ticker, quantity, div, div_frequency, ex_div_date,
                       ytd_divs, current_month_income
                FROM all_account_info
                WHERE {' AND '.join(clauses)}""",
            params,
        ).fetchall()

    def _estimated_monthly_series(start_year, start_month, end_year, end_month):
        one_time = _app._one_time_distribution_tickers()
        holdings = [
            dict(row) for row in _holding_rows_for_estimates()
            if str(row["ticker"] or "").upper() not in one_time
        ]
        series = {}
        year, month = start_year, start_month
        while (year * 100 + month) <= (end_year * 100 + end_month):
            series[f"{year:04d}-{month:02d}"] = round(
                sum(_app._estimate_month_income(h, month) for h in holdings),
                2,
            )
            month += 1
            if month > 12:
                month = 1
                year += 1
        return series

    def _estimated_ytd_total():
        total = 0.0
        for row in _holding_rows_for_estimates():
            h = dict(row)
            stored_ytd = h.get("ytd_divs")
            total += _app._estimate_ytd_income(h) if stored_ytd is None else float(stored_ytd or 0)
        return round(total, 2)

    # When Owner expands to linked accounts, recorded payments on those
    # accounts are authoritative. Owner's legacy monthly/weekly payout rows
    # are often incomplete estimates and must not hide that history.
    prefer_recorded_payments = payment_pids != list(pids)

    if view == "yearly":
        where_sql, pay_params = _payment_query_parts()
        payment_rows = conn.execute(
            f"SELECT substr(payment_date, 1, 4) as year, SUM(amount) as total, "
            f"GROUP_CONCAT(DISTINCT COALESCE(source, '')) as sources "
            f"FROM dividend_payments WHERE {where_sql} "
            f"GROUP BY substr(payment_date, 1, 4) ORDER BY year",
            pay_params,
        ).fetchall()
        payout_rows = conn.execute(
            f"SELECT year, SUM(amount) as total FROM monthly_payouts "
            f"WHERE profile_id IN ({placeholders}) GROUP BY year ORDER BY year",
            pids,
        ).fetchall()

        if (
            payment_rows
            and not payout_rows
            and _only_refresh_estimate_payments(payment_rows)
            and not prefer_recorded_payments
        ):
            series_by_year = {str(today.year): _estimated_ytd_total()}
        elif payment_rows and (
            prefer_recorded_payments
            or not payout_rows
            or _has_non_refresh_payments(payment_rows)
        ):
            series_by_year = {str(r["year"]): round(float(r["total"] or 0), 2) for r in payment_rows}
        else:
            series_by_year = {str(r["year"]): round(float(r["total"]) * cat_ratio, 2) for r in payout_rows}
            for r in payment_rows:
                series_by_year.setdefault(str(r["year"]), round(float(r["total"] or 0), 2))

        for year in sorted(series_by_year):
            is_partial = int(year) == today.year
            labels.append(f"{year} YTD" if is_partial else year)
            values.append(series_by_year[year])
            partial_periods.append(is_partial)

    elif view == "monthly":
        # Compute start date
        start_y = today.year
        start_m = today.month - months_back
        while start_m <= 0:
            start_m += 12
            start_y -= 1
        start_key = start_y * 100 + start_m
        end_key = today.year * 100 + today.month

        start_date = datetime.date(start_y, start_m, 1).isoformat()
        where_sql, pay_params = _payment_query_parts(
            ["payment_date >= ?", "payment_date <= ?"],
            [start_date, today.isoformat()],
        )
        payment_rows = conn.execute(
            f"SELECT substr(payment_date, 1, 7) as ym, SUM(amount) as total, "
            f"GROUP_CONCAT(DISTINCT COALESCE(source, '')) as sources "
            f"FROM dividend_payments WHERE {where_sql} "
            f"GROUP BY substr(payment_date, 1, 7) ORDER BY ym",
            pay_params,
        ).fetchall()
        payout_rows = conn.execute(
            f"SELECT year, month, amount FROM monthly_payouts "
            f"WHERE profile_id IN ({placeholders}) AND (year * 100 + month) >= ? AND (year * 100 + month) <= ? "
            f"ORDER BY year, month",
            pids + [start_key, end_key],
        ).fetchall()

        if (
            payment_rows
            and not payout_rows
            and _only_refresh_estimate_payments(payment_rows)
            and not prefer_recorded_payments
        ):
            series_by_month = _estimated_monthly_series(start_y, start_m, today.year, today.month)
            for r in payment_rows:
                series_by_month[r["ym"]] = round(float(r["total"] or 0), 2)
        elif payment_rows and (
            prefer_recorded_payments
            or not payout_rows
            or _has_non_refresh_payments(payment_rows)
        ):
            series_by_month = {r["ym"]: round(float(r["total"] or 0), 2) for r in payment_rows}
        else:
            series_by_month = {
                f"{int(r['year']):04d}-{int(r['month']):02d}": round(float(r["amount"]) * cat_ratio, 2)
                for r in payout_rows
            }
            for r in payment_rows:
                series_by_month.setdefault(r["ym"], round(float(r["total"] or 0), 2))

        for ym in sorted(series_by_month):
            year, month = [int(part) for part in ym.split("-")]
            dt = datetime.date(year, month, 1)
            is_partial = year == today.year and month == today.month
            label = dt.strftime("%b '%y")
            labels.append(f"{label} MTD" if is_partial else label)
            values.append(series_by_month[ym])
            partial_periods.append(is_partial)

    elif view == "weekly":
        # Bucket payment days into calendar weeks (Monday start). The old path
        # plotted each payment_date as its own point, so MIN/AVERAGE reflected
        # quiet single days instead of weekly income across the linked accounts.
        start_date = today - datetime.timedelta(days=months_back * 30)
        current_week = _app.week_start_for(today).isoformat()
        where_sql, pay_params = _payment_query_parts(
            ["payment_date >= ?", "payment_date <= ?"],
            [start_date.isoformat(), today.isoformat()],
        )
        payment_rows = conn.execute(
            f"SELECT payment_date, SUM(amount) as total, "
            f"GROUP_CONCAT(DISTINCT COALESCE(source, '')) as sources "
            f"FROM dividend_payments WHERE {where_sql} "
            f"GROUP BY payment_date ORDER BY payment_date",
            pay_params,
        ).fetchall()
        payout_rows = conn.execute(
            f"SELECT pay_date, amount FROM weekly_payouts "
            f"WHERE profile_id IN ({placeholders}) AND pay_date >= ? "
            f"ORDER BY pay_date",
            pids + [start_date.isoformat()],
        ).fetchall()

        if payment_rows and (
            prefer_recorded_payments
            or not payout_rows
            or _has_non_refresh_payments(payment_rows)
        ):
            series_by_date = {r["payment_date"]: float(r["total"] or 0) for r in payment_rows}
        else:
            series_by_date = {r["pay_date"]: float(r["amount"]) * cat_ratio for r in payout_rows}
            for r in payment_rows:
                series_by_date.setdefault(r["payment_date"], float(r["total"] or 0))

        series_by_week = defaultdict(float)
        for pay_date, amount in series_by_date.items():
            try:
                day = datetime.date.fromisoformat(str(pay_date)[:10])
            except ValueError:
                continue
            series_by_week[_app.week_start_for(day).isoformat()] += amount

        for week in sorted(series_by_week):
            week_start = datetime.date.fromisoformat(week)
            week_end = week_start + datetime.timedelta(days=6)
            # A week counts as complete only when all 7 calendar days sit inside
            # the selected lookback. The current WTD week and a lookback that
            # starts mid-week are both partial. The current week is partial on
            # every day: on a Sunday it ends today, but today's payments may
            # not all be in yet, so it is still labelled and treated as WTD.
            is_partial = week == current_week or week_start < start_date or week_end > today
            label = week_start.strftime("%b %d '%y")
            if week == current_week:
                labels.append(f"{label} WTD")
            elif is_partial:
                labels.append(f"{label} partial")
            else:
                labels.append(label)
            values.append(round(series_by_week[week], 2))
            partial_periods.append(is_partial)

    conn.close()

    # Summary stats. TOTAL includes every period in range (money actually
    # received). AVERAGE / MIN / MAX use completed periods only — never an
    # in-progress MTD/YTD/WTD amount or a lookback-truncated edge week.
    total = sum(values) if values else 0
    completed_values = [v for v, is_partial in zip(values, partial_periods) if not is_partial]
    avg = (sum(completed_values) / len(completed_values)) if completed_values else 0
    mn = min(completed_values) if completed_values else 0
    mx = max(completed_values) if completed_values else 0
    # Growth: compare the first and last completed periods so partial current
    # month/year/week data doesn't make the portfolio look like it collapsed.
    trend_pct = 0.0
    growth_values = completed_values
    trend_basis = "completed periods"
    if len(growth_values) < 2:
        growth_values = values
        trend_basis = "available periods"
    if len(growth_values) >= 2 and growth_values[0] > 0:
        trend_pct = round((growth_values[-1] - growth_values[0]) / growth_values[0] * 100, 1)

    # Cumulative
    cumulative = []
    running = 0
    for v in values:
        running += v
        cumulative.append(round(running, 2))

    return jsonify({
        "categories": categories,
        "view": view,
        "series": {
            "labels": labels,
            "values": values,
            "cumulative": cumulative,
            "partial_periods": partial_periods,
        },
        "summary": {
            "total": round(total, 2),
            "average": round(avg, 2),
            "min": round(mn, 2),
            "max": round(mx, 2),
            "trend_pct": trend_pct,
            "trend_basis": trend_basis,
            "stats_basis": "completed periods" if completed_values else "none",
            "completed_periods": len(completed_values),
        },
    })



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
