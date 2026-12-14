"""Analytics: Income Calendar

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


# ── Analytics: Income Calendar ─────────────────────────────────────────────────

@_route("/api/analytics/income-calendar", methods=["POST"])
def analytics_income_calendar():
    data = request.get_json() or {}
    req_tickers = [t.upper() for t in data.get("tickers", [])]
    if not req_tickers:
        return jsonify({"months": [], "tickers": [], "monthly_totals": []})

    _, cal_pids = _app.get_profile_filter()
    cal_ph = ",".join("?" * len(cal_pids))
    conn = _app.get_connection()
    months_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    ticker_data = []
    for t in req_tickers:
        # Get pay months from monthly_payout_tickers
        row = conn.execute("SELECT pay_month FROM monthly_payout_tickers WHERE ticker = ?", (t,)).fetchone()
        div_row = conn.execute(
            f"""SELECT SUM(COALESCE(estim_payment_per_year, 0)) AS estim_payment_per_year,
                       MAX(div_frequency) AS div_frequency
                 FROM all_account_info
                 WHERE ticker = ? AND profile_id IN ({cal_ph})
                   AND COALESCE(quantity, 0) > 1e-9
                HAVING COUNT(*) > 0""",
            [t] + cal_pids
        ).fetchone()
        if not div_row:
            continue
        annual = float(div_row["estim_payment_per_year"] or 0)
        freq = (div_row["div_frequency"] or "").strip().upper()

        amounts = [0.0] * 12
        if freq == "W":
            # Weekly: spread evenly
            weekly = annual / 52
            amounts = [round(weekly * 4.33, 2)] * 12
        elif freq == "M":
            monthly = annual / 12
            amounts = [round(monthly, 2)] * 12
        elif row and row["pay_month"]:
            # Quarterly/Semi-annual/Annual — use pay_month data
            pay_months = [int(m.strip()) for m in str(row["pay_month"]).split(",") if m.strip().isdigit()]
            if pay_months:
                per_payment = annual / len(pay_months)
                for m in pay_months:
                    if 1 <= m <= 12:
                        amounts[m - 1] = round(per_payment, 2)
        else:
            # Default: spread quarterly starting month 3
            if freq == "Q":
                for m in [2, 5, 8, 11]:
                    amounts[m] = round(annual / 4, 2)
            elif freq in ("SA", "S"):
                for m in [5, 11]:
                    amounts[m] = round(annual / 2, 2)
            elif freq == "A":
                amounts[11] = round(annual, 2)
            else:
                monthly = annual / 12
                amounts = [round(monthly, 2)] * 12

        ticker_data.append({"ticker": t, "amounts": amounts})

    conn.close()

    monthly_totals = [0.0] * 12
    for td in ticker_data:
        for i in range(12):
            monthly_totals[i] += td["amounts"][i]
    monthly_totals = [round(v, 2) for v in monthly_totals]

    return jsonify({"months": months_labels, "tickers": ticker_data, "monthly_totals": monthly_totals})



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
