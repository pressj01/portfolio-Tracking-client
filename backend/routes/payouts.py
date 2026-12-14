"""Payouts

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Payouts ────────────────────────────────────────────────────────────────────

@_route("/api/payouts/weekly", methods=["GET"])
def list_weekly_payouts():
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    rows = conn.execute(
        "SELECT * FROM weekly_payouts WHERE profile_id = ? ORDER BY pay_date DESC",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify(_app.rows_to_dicts(rows))


@_route("/api/payouts/monthly", methods=["GET"])
def list_monthly_payouts():
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    rows = conn.execute(
        "SELECT * FROM monthly_payouts WHERE profile_id = ? ORDER BY year DESC, month DESC",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify(_app.rows_to_dicts(rows))


@_route("/api/payouts/monthly/recalculate", methods=["POST"])
def recalculate_monthly_payouts():
    """Recalculate monthly_payouts from current holdings data for the trailing 12 months."""
    import datetime
    from collections import defaultdict
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    cur = conn.cursor()
    today_d = datetime.date.today()
    month_start = today_d.replace(day=1)

    def _add_m(d, n):
        m = d.month - 1 + n
        y = d.year + m // 12
        m = m % 12 + 1
        return d.replace(year=y, month=m)

    window = [_add_m(month_start, i) for i in range(-11, 1)]

    # Load holdings
    rows = conn.execute(
        "SELECT ticker, div_frequency, estim_payment_per_year, quantity "
        "FROM all_account_info WHERE profile_id = ? AND quantity > 0",
        (profile_id,),
    ).fetchall()

    # Load pay-month schedule
    mpt_rows = conn.execute(
        "SELECT ticker, pay_month FROM monthly_payout_tickers WHERE profile_id = ?",
        (profile_id,),
    ).fetchall()
    ticker_pay_months = defaultdict(list)
    for r in mpt_rows:
        ticker_pay_months[r["ticker"]].append(int(r["pay_month"]))

    # Build estimate by calendar month (1-12)
    est_by_month = defaultdict(float)
    for r in rows:
        annual = float(r["estim_payment_per_year"] or 0)
        if annual <= 0:
            continue
        freq = str(r["div_frequency"] or "").strip()
        ticker = r["ticker"]
        pay_months = ticker_pay_months.get(ticker, [])
        if freq in ("M", "52", "W"):
            for mo in range(1, 13):
                est_by_month[mo] += annual / 12
        elif pay_months:
            n_pays = len(pay_months)
            per_pay = annual / n_pays
            for mo in pay_months:
                est_by_month[mo] += per_pay
        else:
            for mo in range(1, 13):
                est_by_month[mo] += annual / 12

    # Upsert each month in the window
    updated = 0
    for m in window:
        amount = round(est_by_month.get(m.month, 0), 2)
        if amount <= 0:
            continue
        existing = cur.execute(
            "SELECT 1 FROM monthly_payouts WHERE year = ? AND month = ? AND profile_id = ?",
            (m.year, m.month, profile_id),
        ).fetchone()
        if existing is None:
            cur.execute(
                "INSERT INTO monthly_payouts (year, month, amount, profile_id) VALUES (?, ?, ?, ?)",
                (m.year, m.month, amount, profile_id),
            )
        else:
            cur.execute(
                "UPDATE monthly_payouts SET amount = ? WHERE year = ? AND month = ? AND profile_id = ?",
                (amount, m.year, m.month, profile_id),
            )
        updated += 1

    conn.commit()
    conn.close()
    return jsonify({"updated": updated, "message": f"Recalculated {updated} months of payouts from current holdings."})


@_route("/api/payouts/weekly-tickers", methods=["GET"])
def list_weekly_tickers():
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    rows = conn.execute(
        "SELECT * FROM weekly_payout_tickers WHERE profile_id = ? ORDER BY ticker",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify(_app.rows_to_dicts(rows))


@_route("/api/payouts/monthly-tickers", methods=["GET"])
def list_monthly_tickers():
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    rows = conn.execute(
        "SELECT * FROM monthly_payout_tickers WHERE profile_id = ? ORDER BY ticker, pay_month",
        (profile_id,),
    ).fetchall()
    conn.close()
    return jsonify(_app.rows_to_dicts(rows))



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
