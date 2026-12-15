"""Income Summary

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


# ── Income Summary ────────────────────────────────────────────────────────────

@_route("/api/income-trend", methods=["GET"])
def income_trend():
    """Last 12 complete months of dividends against the 12 before, by month."""
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        return jsonify(_app._income_trend(conn, is_agg, pids))
    finally:
        conn.close()


@_route("/api/income-summary", methods=["GET"])
def income_summary():
    """Compute current month and YTD income from payout tables + estimates."""
    import datetime
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    today = datetime.date.today()
    placeholders = ",".join("?" * len(pids))

    # Use stored actuals from refresh, fall back to estimates for holdings without data
    holdings = conn.execute(
        f"""SELECT quantity, div, ex_div_date, div_frequency, purchase_date,
                   ytd_divs, current_month_income
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND quantity IS NOT NULL AND quantity > 0""",
        pids,
    ).fetchall()

    total_month = 0.0
    total_ytd = 0.0
    for row in holdings:
        h = dict(row)
        stored_month = h.get("current_month_income")
        stored_ytd = h.get("ytd_divs")
        # Use "is None" not falsy — 0 means refresh ran and found no dividends
        # yet this period, which is correct (not a reason to use the full estimate)
        total_month += _app._estimate_current_month_income(h) if stored_month is None else stored_month
        total_ytd += _app._estimate_ytd_income(h) if stored_ytd is None else stored_ytd
    estimated_month_to_date = total_month

    payment_pids = pids
    if not is_agg and len(pids) == 1 and pids[0] == 1:
        owner_source_ids = _app._get_owner_source_profile_ids(conn)
        if owner_source_ids:
            payment_pids = owner_source_ids
    payment_placeholders = ",".join("?" * len(payment_pids))

    # Estimated reinvest fraction (forward-looking run-rate split by each
    # account's reinvest flag — using payment_pids so Owner expands to its
    # member accounts rather than collapsing partly-reinvested tickers to 'Y').
    frac_row = conn.execute(
        f"""SELECT
               COALESCE(SUM(CASE WHEN reinvest = 'Y'
                                 THEN approx_monthly_income ELSE 0 END), 0) AS reinv,
               COALESCE(SUM(approx_monthly_income), 0) AS total
            FROM all_account_info
            WHERE profile_id IN ({payment_placeholders})
              AND quantity IS NOT NULL AND quantity > 0""",
        payment_pids,
    ).fetchone()
    est_total = float(frac_row["total"] or 0)
    reinvest_fraction = (float(frac_row["reinv"] or 0) / est_total) if est_total else 0.0
    month_start = today.replace(day=1).isoformat()
    today_iso = today.isoformat()

    payment_month = conn.execute(
        f"""SELECT COALESCE(SUM(amount), 0) as amount, COUNT(*) as rows
            FROM dividend_payments
            WHERE profile_id IN ({payment_placeholders})
              AND payment_date >= ? AND payment_date <= ?
              AND LOWER(COALESCE(source, '')) != 'refresh_estimate'""",
        payment_pids + [month_start, today_iso],
    ).fetchone()
    paid_month_to_date = None
    current_month_income_source = "holding_estimates"
    current_month_payment_rows = 0
    if payment_month and payment_month["rows"]:
        paid_month_to_date = float(payment_month["amount"] or 0)
        current_month_payment_rows = int(payment_month["rows"] or 0)
        current_month_income_source = "dividend_payments"
        total_month = paid_month_to_date

    ytd_result = _app._portfolio_ytd_dividend_income(conn, is_agg, pids, today)
    total_ytd = ytd_result["ytd_income"]
    ytd_income_source = ytd_result["source"]
    ytd_payment_rows = ytd_result["payment_rows"]

    payout_month = conn.execute(
        f"""SELECT COALESCE(SUM(amount), 0) as amount, COUNT(*) as rows
            FROM monthly_payouts
            WHERE profile_id IN ({placeholders})
              AND year = ? AND month = ?""",
        pids + [today.year, today.month],
    ).fetchone()
    if paid_month_to_date is None and payout_month and payout_month["rows"]:
        total_month = float(payout_month["amount"] or 0)
        current_month_income_source = "monthly_payouts"

    lifetime_income = _app._lifetime_dividend_income(conn, payment_pids, today_iso)
    # Some legacy profiles only have current-year payout summaries. Until
    # older history is imported, YTD is still a known lower bound for lifetime.
    lifetime_income = max(lifetime_income, round(total_ytd, 2))

    # Split the actual current-month income into reinvested vs not-reinvested.
    # When income comes from recorded dividend payments, pair each payment with
    # its actual [DRIP] buy transaction in that account (falling back to the
    # account's reinvest flag only when an account has no transaction ledger),
    # so changing DRIP settings mid-month never retroactively misclassifies
    # earlier payments.
    if current_month_income_source == "dividend_payments":
        split_res = _split_recorded_payments_reinvested(
            conn,
            payment_pids,
            today.replace(day=1),
            today,
            today,
            include_synthetic=False,
        )
        current_month_reinvested = round(min(max(0.0, total_month), split_res["reinvested"]), 2)
        current_month_not_reinvested = round(total_month - current_month_reinvested, 2)
    else:
        current_month_reinvested = round(total_month * reinvest_fraction, 2)
        current_month_not_reinvested = round(total_month - current_month_reinvested, 2)

    # Owner can contain trades recorded directly on profile 1 as well as trades
    # tracked in its source accounts. Include both scopes without double-counting.
    option_income_pids = sorted(set(pids + payment_pids))
    option_income_mtd = _app.realized_option_income(conn, option_income_pids, month_start, today_iso)
    option_income_ytd = _app.realized_option_income(
        conn,
        option_income_pids,
        today.replace(month=1, day=1).isoformat(),
        today_iso,
    )
    include_options = str(request.args.get("include_options") or "").strip().lower() in {"1", "true", "yes"}
    combined_month = round(total_month + option_income_mtd, 2)
    combined_ytd = round(total_ytd + option_income_ytd, 2)

    conn.close()
    return jsonify({
        "lifetime_income": lifetime_income,
        "ytd_income": total_ytd,
        "fund_ytd_income": total_ytd,
        "realized_option_pnl_ytd": option_income_ytd,
        "combined_ytd_income": combined_ytd,
        "selected_ytd_income": combined_ytd if include_options else total_ytd,
        "ytd_income_source": ytd_income_source,
        "ytd_payment_rows": ytd_payment_rows,
        "current_month_income": total_month,
        "fund_current_month_income": total_month,
        "realized_option_pnl_mtd": option_income_mtd,
        "combined_current_month_income": combined_month,
        "selected_current_month_income": combined_month if include_options else total_month,
        "include_options": include_options,
        "current_month_income_reinvested": current_month_reinvested,
        "current_month_income_not_reinvested": current_month_not_reinvested,
        "current_month_income_source": current_month_income_source,
        "current_month_payment_rows": current_month_payment_rows,
        "current_month_payment_start": month_start,
        "current_month_payment_through": today_iso,
        "estimated_month_to_date": estimated_month_to_date,
        "month_label": today.strftime("%B"),
    })


def _split_recorded_payments_reinvested(
    conn,
    payment_pids,
    window_start_date,
    window_end_date,
    today,
    allowed_tickers=None,
    include_synthetic=True,
):
    """Split recorded dividend payments into reinvested vs cash over a date window.

    Uses ``drip_ledger.pair_payments`` against actual ``[DRIP]`` buy rows in
    ``transactions`` whenever an account has a transaction ledger, falling back
    to each account's ``all_account_info.reinvest`` flag only for accounts with
    no imported transactions.
    """
    import datetime
    from collections import defaultdict
    from distribution_analysis import ESTIMATE_SOURCES
    from drip_ledger import PAIR_DAYS_AFTER, PAIR_DAYS_BEFORE, is_drip_notes, pair_payments

    if not payment_pids or (allowed_tickers is not None and not allowed_tickers):
        return {
            "reinvested": 0.0,
            "not_reinvested": 0.0,
            "total": 0.0,
            "payment_rows": 0,
            "months_with_data": 0,
        }

    pay_marks = ",".join("?" * len(payment_pids))
    est_marks = ",".join("?" * len(ESTIMATE_SOURCES))
    profiles_with_tx = {
        int(r[0]) for r in conn.execute(
            f"SELECT DISTINCT profile_id FROM transactions WHERE profile_id IN ({pay_marks})",
            payment_pids,
        ).fetchall()
    }
    reinvest_flags = {
        (int(r["profile_id"]), r["ticker"]): (r["reinvest"] or "").upper() == "Y"
        for r in conn.execute(
            f"SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, MAX(reinvest) AS reinvest "
            f"FROM all_account_info WHERE profile_id IN ({pay_marks}) GROUP BY 1, 2",
            payment_pids,
        ).fetchall()
    }

    pair_start = (window_start_date - datetime.timedelta(days=PAIR_DAYS_BEFORE + PAIR_DAYS_AFTER)).isoformat()
    window_end = window_end_date.isoformat()
    buy_end = min(today, window_end_date + datetime.timedelta(days=PAIR_DAYS_AFTER)).isoformat()

    ticker_clause = ""
    ticker_params = []
    if allowed_tickers is not None:
        sorted_tickers = sorted(allowed_tickers)
        ticker_clause = f" AND UPPER(TRIM(ticker)) IN ({','.join('?' * len(sorted_tickers))})"
        ticker_params = sorted_tickers

    pay_rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, payment_date, amount, source
            FROM dividend_payments
            WHERE profile_id IN ({pay_marks})
              AND payment_date >= ? AND payment_date <= ?
              AND amount > 0
              AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({est_marks})
              {ticker_clause}""",
        [*payment_pids, pair_start, window_end, *ESTIMATE_SOURCES, *ticker_params],
    ).fetchall()

    buy_rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, transaction_date, shares, price_per_share, notes
            FROM transactions
            WHERE profile_id IN ({pay_marks})
              AND UPPER(COALESCE(transaction_type, '')) = 'BUY'
              AND transaction_date >= ? AND transaction_date <= ?
              {ticker_clause}""",
        [*payment_pids, pair_start, buy_end, *ticker_params],
    ).fetchall()

    pays_by_key = defaultdict(list)
    for r in pay_rows:
        try:
            d = datetime.date.fromisoformat(str(r["payment_date"] or "")[:10])
        except ValueError:
            continue
        pays_by_key[(int(r["profile_id"]), r["ticker"])].append({
            "day": d,
            "amount": float(r["amount"] or 0),
            "source": str(r["source"] or "").strip().lower(),
            "profile_id": int(r["profile_id"]),
        })

    buys_by_key = defaultdict(list)
    for r in buy_rows:
        if not is_drip_notes(r["notes"]):
            continue
        try:
            d = datetime.date.fromisoformat(str(r["transaction_date"] or "")[:10])
        except ValueError:
            continue
        sh = abs(float(r["shares"] or 0))
        if sh <= 0:
            continue
        px = float(r["price_per_share"] or 0) or None
        buys_by_key[(int(r["profile_id"]), r["ticker"])].append({
            "day": d,
            "shares": sh,
            "price": px,
            "profile_id": int(r["profile_id"]),
        })

    reinv = 0.0
    not_reinv = 0.0
    payment_count = 0
    months_seen = set()

    for key in sorted(set(pays_by_key) | set(buys_by_key)):
        pid, _ = key
        if pid in profiles_with_tx or buys_by_key.get(key):
            events = pair_payments(pays_by_key.get(key, []), buys_by_key.get(key, []))
            for ev in events:
                if not include_synthetic and ev.get("synthetic"):
                    continue
                if not (window_start_date <= ev["day"] <= window_end_date):
                    continue
                amt = float(ev["amount"] or 0)
                if amt <= 0:
                    continue
                r_amt = min(amt, float(ev.get("reinvested") or 0))
                reinv += r_amt
                not_reinv += max(0.0, amt - r_amt)
                payment_count += 1
                months_seen.add(ev["day"].strftime("%Y-%m"))
        else:
            is_drip = reinvest_flags.get(key, False)
            for p in pays_by_key.get(key, []):
                if not (window_start_date <= p["day"] <= window_end_date):
                    continue
                amt = float(p["amount"] or 0)
                if amt <= 0:
                    continue
                if is_drip:
                    reinv += amt
                else:
                    not_reinv += amt
                payment_count += 1
                months_seen.add(p["day"].strftime("%Y-%m"))

    return {
        "reinvested": reinv,
        "not_reinvested": not_reinv,
        "total": reinv + not_reinv,
        "payment_rows": payment_count,
        "months_with_data": len(months_seen),
    }


@_route("/api/reinvestment-actual-pct", methods=["GET"])
def reinvestment_actual_pct():
    """Actual reinvested share of distributions over the trailing N *completed*
    calendar months (default 3), from confirmed dividend payments paired with
    actual ``[DRIP]`` buy records (falling back to each account's reinvest flag
    only when an account has no imported transaction ledger).

    The in-progress current month is excluded so the figure is stable and
    available from the first of a new month (no ramp-up). Supports optional
    ``ticker``, ``category``, and ``subcategory`` filters so scoped views on
    the Reinvestment Impact page can seed from the selected scope's real mix.
    """
    import datetime

    _, pids = _app.get_profile_filter()
    try:
        months = max(1, min(24, int(request.args.get("months", 3))))
    except (TypeError, ValueError):
        months = 3
    single_ticker = (request.args.get("ticker") or "").strip().upper() or None
    cat_param = (request.args.get("category") or "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))

    conn = _app.get_connection()
    today = datetime.date.today()

    # Window: first day of (months) ago .. last day of the previous month.
    current_month_start = today.replace(day=1)
    window_end_date = current_month_start - datetime.timedelta(days=1)
    y, m = current_month_start.year, current_month_start.month
    m -= months
    while m <= 0:
        m += 12
        y -= 1
    window_start_date = datetime.date(y, m, 1)
    window_start = window_start_date.isoformat()
    window_end = window_end_date.isoformat()

    payment_pids = _app._dividend_payment_profile_ids_for_read(conn, pids)
    scope_pids = list(dict.fromkeys([*(pids or []), *payment_pids]))

    allowed_tickers = None
    if single_ticker:
        allowed_tickers = {single_ticker}
    elif cat_ids or sub_ids:
        cats = conn.execute(
            "SELECT id, name FROM categories WHERE profile_id = ? ORDER BY sort_order, name",
            (pids[0],),
        ).fetchall()
        categories = [{"id": c["id"], "name": c["name"]} for c in cats]
        _app._attach_subcategories(conn, scope_pids, categories)
        # Allow matching either category IDs or category names from Projection tab
        matched_ids = {
            str(c["id"]) for c in categories
            if str(c["id"]) in cat_ids or c["name"] in cat_ids
        }
        allowed_tickers = _app._reinvest_resolve_category_tickers(
            conn, scope_pids, list(matched_ids), categories, sub_ids
        )

    split = _split_recorded_payments_reinvested(
        conn,
        payment_pids,
        window_start_date,
        window_end_date,
        today,
        allowed_tickers=allowed_tickers,
        include_synthetic=True,
    )
    conn.close()

    total = split["total"]
    pct = (split["reinvested"] / total * 100) if total > 0 else None

    return jsonify({
        "pct_reinvested": round(pct, 1) if pct is not None else None,
        "reinvested": round(split["reinvested"], 2),
        "not_reinvested": round(split["not_reinvested"], 2),
        "total": round(total, 2),
        "payment_rows": split["payment_rows"],
        "months_requested": months,
        "months_with_data": split["months_with_data"],
        "window_start": window_start,
        "window_end": window_end,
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
