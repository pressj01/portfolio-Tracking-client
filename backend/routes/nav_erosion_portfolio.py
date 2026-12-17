"""NAV Erosion Portfolio Screener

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




# Reserved name for the auto-saved backtest mirroring the live portfolio.
NAV_EROSION_CURRENT_NAME = "My Current Portfolio"


def _nav_erosion_current_rows(conn):
    """Build NAV erosion screener rows from the currently selected portfolio.

    Returns (rows, scope, total_count) where rows is a list of
    {ticker, amount, reinvest_pct} dicts (capped at 80).
    """
    profile_ids, scope = _app._nav_erosion_portfolio_profile_scope(conn)
    placeholders = ",".join("?" * len(profile_ids))
    basis_expr = _app._basis_total_expr("")
    value_expr = (
        "COALESCE(NULLIF(current_value, 0), "
        "CASE WHEN COALESCE(quantity, 0) > 0 AND COALESCE(current_price, 0) > 0 "
        "THEN quantity * current_price END, "
        f"NULLIF({basis_expr}, 0), 0)"
    )
    rows = conn.execute(
        f"""SELECT ticker,
                   SUM({value_expr}) AS amount,
                   SUM(CASE WHEN UPPER(COALESCE(reinvest, '')) = 'Y'
                            THEN {value_expr} ELSE 0 END) AS reinvest_amount
              FROM all_account_info
             WHERE profile_id IN ({placeholders})
               AND COALESCE(quantity, 0) > 0
               AND ticker IS NOT NULL
               AND TRIM(ticker) != ''
          GROUP BY UPPER(TRIM(ticker))
            HAVING amount > 0
          ORDER BY amount DESC""",
        profile_ids,
    ).fetchall()

    total_count = len(rows)
    out = []
    for r in rows[:80]:
        amount = float(r["amount"] or 0)
        reinvest_amount = float(r["reinvest_amount"] or 0)
        ticker = str(r["ticker"] or "").strip().upper()
        out.append({
            "ticker": ticker,
            "amount": round(amount, 2),
            "reinvest_pct": round((reinvest_amount / amount * 100.0) if amount > 0 else 0.0, 1),
            # Blank: the run uses the Dashboard's reference for each fund,
            # including its Include (manual) benchmark.
            "benchmark": "",
        })
    return out, scope, total_count


@_route("/api/nav-erosion-portfolio/current")
def nav_erosion_portfolio_current():
    """Return NAV erosion screener rows for the currently selected portfolio."""
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    out, scope, total_count = _nav_erosion_current_rows(conn)
    conn.close()
    return jsonify(
        rows=out,
        source=scope,
        total_count=total_count,
        truncated=total_count > 80,
    )


@_route("/api/nav-erosion-portfolio/save-current", methods=["POST"])
def nav_erosion_portfolio_save_current():
    """Upsert the live portfolio into a single reserved saved backtest.

    Keeps one always-fresh "My Current Portfolio" entry in the Saved Backtests
    list so the user can run it on demand. Does NOT run the backtest. Reuses the
    reserved name so repeated saves refresh in place rather than duplicating.
    """
    import json as _json
    data = request.get_json(force=True, silent=True) or {}
    start = str(data.get("start", "") or "")
    end = str(data.get("end", "") or "")

    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    out, scope, total_count = _nav_erosion_current_rows(conn)

    if not out:
        conn.close()
        return jsonify(rows=[], saved=False, source=scope, total_count=total_count)

    cur = conn.cursor()
    rows_json = _json.dumps(out)
    cur.execute(
        "SELECT id FROM nav_erosion_saved_backtests WHERE name = ?",
        (NAV_EROSION_CURRENT_NAME,),
    )
    existing = cur.fetchone()
    if existing:
        saved_id = existing[0]
        cur.execute(
            "UPDATE nav_erosion_saved_backtests "
            "SET start_date=?, end_date=?, rows_json=?, created_at=CURRENT_TIMESTAMP "
            "WHERE id=?",
            (start, end, rows_json, saved_id),
        )
    else:
        cur.execute(
            "INSERT INTO nav_erosion_saved_backtests (name, start_date, end_date, rows_json) "
            "VALUES (?, ?, ?, ?)",
            (NAV_EROSION_CURRENT_NAME, start, end, rows_json),
        )
        saved_id = cur.lastrowid
    conn.commit()
    conn.close()

    return jsonify(
        rows=out,
        saved=True,
        id=saved_id,
        name=NAV_EROSION_CURRENT_NAME,
        start=start,
        end=end,
        source=scope,
        total_count=total_count,
        truncated=total_count > 80,
    )


@_route("/api/nav-erosion-portfolio/list", methods=["GET", "POST"])
def nav_erosion_portfolio_list():
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    cur = conn.cursor()

    if request.method == "GET":
        try:
            cur.execute(
                "SELECT ticker, amount, reinvest_pct, benchmark FROM nav_erosion_portfolio_list ORDER BY sort_order"
            )
            rows = [
                {"ticker": r[0], "amount": r[1], "reinvest_pct": r[2], "benchmark": r[3] or ""}
                for r in cur.fetchall()
            ]
        except Exception:
            cur.execute(
                "SELECT ticker, amount, reinvest_pct FROM nav_erosion_portfolio_list ORDER BY sort_order"
            )
            rows = [
                {"ticker": r[0], "amount": r[1], "reinvest_pct": r[2], "benchmark": ""}
                for r in cur.fetchall()
            ]
        conn.close()
        return jsonify(rows=rows)

    # POST — replace list
    data = request.get_json(force=True, silent=True) or {}
    rows = data.get("rows", [])

    if len(rows) > 80:
        conn.close()
        return jsonify(error="Maximum 80 ETFs allowed.")

    validated = []
    for i, r in enumerate(rows):
        ticker = str(r.get("ticker", "")).strip().upper()
        if not ticker:
            conn.close()
            return jsonify(error=f"Row {i+1}: ticker is required.")
        try:
            amount = float(r.get("amount", 0))
        except (TypeError, ValueError):
            conn.close()
            return jsonify(error=f"Row {i+1}: invalid amount.")
        if amount <= 0:
            conn.close()
            return jsonify(error=f"Row {i+1}: amount must be greater than 0.")
        try:
            reinvest_pct = float(r.get("reinvest_pct", 0))
        except (TypeError, ValueError):
            conn.close()
            return jsonify(error=f"Row {i+1}: invalid reinvest %.")
        if reinvest_pct < 0 or reinvest_pct > 100:
            conn.close()
            return jsonify(error=f"Row {i+1}: reinvest % must be 0–100.")
        benchmark = str(r.get("benchmark", "") or "").strip().upper()
        validated.append((ticker, amount, reinvest_pct, benchmark, i))

    cur.execute("DELETE FROM nav_erosion_portfolio_list")
    cols = {row[1] for row in cur.execute("PRAGMA table_info(nav_erosion_portfolio_list)").fetchall()}
    has_benchmark = "benchmark" in cols
    for ticker, amount, reinvest_pct, benchmark, sort_order in validated:
        if has_benchmark:
            cur.execute(
                "INSERT INTO nav_erosion_portfolio_list (ticker, amount, reinvest_pct, benchmark, sort_order) "
                "VALUES (?, ?, ?, ?, ?)",
                (ticker, amount, reinvest_pct, benchmark, sort_order),
            )
        else:
            cur.execute(
                "INSERT INTO nav_erosion_portfolio_list (ticker, amount, reinvest_pct, sort_order) "
                "VALUES (?, ?, ?, ?)",
                (ticker, amount, reinvest_pct, sort_order),
            )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@_route("/api/nav-erosion-portfolio/saved", methods=["GET", "POST"])
def nav_erosion_portfolio_saved():
    import json as _json
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    cur = conn.cursor()

    if request.method == "GET":
        cur.execute(
            "SELECT id, name, created_at, start_date, end_date "
            "FROM nav_erosion_saved_backtests ORDER BY created_at DESC"
        )
        saved = [
            {
                "id": r[0], "name": r[1],
                "created_at": r[2] or "",
                "start_date": r[3], "end_date": r[4],
            }
            for r in cur.fetchall()
        ]
        conn.close()
        return jsonify(saved=saved)

    # POST — save a new named backtest
    data = request.get_json(force=True, silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        conn.close()
        return jsonify(error="Name is required.")
    if len(name) > 200:
        conn.close()
        return jsonify(error="Name must be 200 characters or less.")
    rows_input = data.get("rows", [])
    start = str(data.get("start", ""))
    end = str(data.get("end", ""))
    rows_json = _json.dumps(rows_input)
    cur.execute(
        "INSERT INTO nav_erosion_saved_backtests (name, start_date, end_date, rows_json) "
        "VALUES (?, ?, ?, ?)",
        (name, start, end, rows_json),
    )
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify(ok=True, id=new_id)


@_route("/api/nav-erosion-portfolio/saved/<int:saved_id>", methods=["GET", "PUT", "DELETE"])
def nav_erosion_portfolio_saved_item(saved_id):
    import json as _json
    conn = _app.get_connection()
    cur = conn.cursor()

    if request.method == "DELETE":
        cur.execute("DELETE FROM nav_erosion_saved_backtests WHERE id = ?", (saved_id,))
        conn.commit()
        conn.close()
        return jsonify(ok=True)

    if request.method == "PUT":
        data = request.get_json(force=True, silent=True) or {}
        name = str(data.get("name", "")).strip()
        if not name:
            conn.close()
            return jsonify(error="Name is required.")
        if len(name) > 200:
            conn.close()
            return jsonify(error="Name must be 200 characters or less.")
        rows_input = data.get("rows", [])
        start = str(data.get("start", ""))
        end = str(data.get("end", ""))
        rows_json = _json.dumps(rows_input)
        cur.execute(
            "UPDATE nav_erosion_saved_backtests "
            "SET name=?, start_date=?, end_date=?, rows_json=?, created_at=CURRENT_TIMESTAMP "
            "WHERE id=?",
            (name, start, end, rows_json, saved_id),
        )
        conn.commit()
        conn.close()
        return jsonify(ok=True)

    # GET — load one saved backtest
    cur.execute(
        "SELECT name, start_date, end_date, rows_json "
        "FROM nav_erosion_saved_backtests WHERE id = ?",
        (saved_id,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify(error="Not found."), 404
    return jsonify(
        name=row[0], start=row[1], end=row[2],
        rows=_json.loads(row[3]),
    )


@_route("/api/nav-erosion-portfolio/data", methods=["POST"])
def nav_erosion_portfolio_data():
    """Each row: the Dashboard's NAV assessment of the fund plus a dollar back-test.

    The account verdict weighs the funds by the amounts entered here.
    """
    data = request.get_json(force=True, silent=True) or {}
    rows_input = data.get("rows", [])
    try:
        start, end = _app._nav_screen_dates(data.get)
    except ValueError as exc:
        return jsonify(error=str(exc))
    if not rows_input:
        return jsonify(error="No ETFs provided.")
    if len(rows_input) > 80:
        return jsonify(error="Maximum 80 ETFs allowed.")

    validated = []
    for i, r in enumerate(rows_input):
        ticker = str(r.get("ticker", "")).strip().upper()
        if not ticker:
            return jsonify(error=f"Row {i+1}: ticker is required.")
        try:
            amount = float(r.get("amount", 0))
        except (TypeError, ValueError):
            return jsonify(error=f"Row {i+1}: invalid amount.")
        if amount <= 0:
            return jsonify(error=f"Row {i+1}: amount must be greater than 0.")
        try:
            reinvest_pct = float(r.get("reinvest_pct", 0))
        except (TypeError, ValueError):
            return jsonify(error=f"Row {i+1}: invalid reinvest %.")
        if reinvest_pct < 0 or reinvest_pct > 100:
            return jsonify(error=f"Row {i+1}: reinvest % must be 0–100.")
        validated.append({"ticker": ticker, "amount": amount, "reinvest_pct": reinvest_pct,
                          "benchmark": str(r.get("benchmark", "") or "").strip().upper()})

    tickers = list(dict.fromkeys(r["ticker"] for r in validated))
    typed, amounts = {}, {}
    for r in validated:
        if r["benchmark"] and not typed.get(r["ticker"]):
            typed[r["ticker"]] = r["benchmark"]
        amounts[r["ticker"]] = amounts.get(r["ticker"], 0.0) + r["amount"]
    try:
        is_aggregate, profile_ids = _app.get_profile_filter()
        conn = _app.get_connection()
        try:
            info, saved, _cash = _app._nav_assessment_inputs(conn, is_aggregate, profile_ids, tickers)
        finally:
            conn.close()
        choices, used, notes = _app._nav_screen_reference_choices(typed, info, saved)
        for ticker in tickers:
            info[ticker] = {**info[ticker], "current_value": amounts[ticker]}
        payload = _app._run_nav_assessment(info, choices, 0, start_date=start.isoformat(), as_of=end)
    except ValueError as exc:
        return jsonify(error=str(exc))
    except Exception as exc:
        return jsonify(error=f"Failed to assess these funds: {exc}")
    by_ticker = {row["ticker"]: row for row in payload["results"]}

    def prices(symbol, a, b):
        return _app._nav_reference_history(symbol, a, b, "prices", start, end)

    results = []
    for r in validated:
        sym, row = r["ticker"], by_ticker[r["ticker"]]
        price = row.get("price_screen") or {}
        persistence = price.get("persistence") or {}
        base = {"ticker": sym, "amount": round(r["amount"], 2), "reinvest_pct": round(r["reinvest_pct"], 1),
                "benchmark": row["reference"].get("selected"),
                "benchmark_source": _app._nav_screen_reference_source(row, sym in used),
                "finding": row["finding"], "nav_lag": price.get("nav_lag") or {"status": "not_applicable"},
                "same_cash_gap_rate": (price.get("reference_result") or {}).get("capital_gap_rate"),
                "months_checked": persistence.get("supportive_intervals"),
                "erosion_months": persistence.get("qualifying_intervals"),
                "strategy": (price.get("strategy") or row["guidance"].get("screen_strategy") or {}).get("label"),
                "published_nav_change_rate": (row.get("metrics") or {}).get("capital_change_rate"),
                "nav_distribution_rate": (row.get("metrics") or {}).get("distribution_rate_on_start")}
        try:
            market = _app._nav_screen_market_history(sym, start, end)
            if not market:
                raise ValueError(f"No data found for {sym}.")
            _rows, summary = _app._nav_screen_backtest(market, row, start, end, r["amount"], r["reinvest_pct"], prices)
        except ValueError as exc:
            results.append({**base, "error": str(exc)})
            continue
        except Exception:
            results.append({**base, "error": "Market data is temporarily unavailable."})
            continue
        results.append({**base, **{key: summary[key] for key in (
            "start_price", "end_price", "benchmark_return_pct", "total_dist", "total_reinvested", "cash_taken",
            "final_value", "ending_wealth", "gain_loss_dollar", "gain_loss_pct", "total_return_dollar",
            "total_return_pct", "final_deficit", "final_deficit_pct", "has_price_deficit")},
            "price_delta_pct": summary["price_chg_pct"],
            "warning": _app._nav_screen_notes(row, summary, start, notes.get(sym)), "error": None})

    # Explicit picks that resolved are remembered as before (Buy/Sell Signals
    # read them); they never change the Dashboard's saved references.
    _app._merge_nav_benchmark_overrides({
        ticker: symbol for ticker, symbol in used.items()
        if ((by_ticker[ticker].get("price_screen") or {}).get("reference_result") or {}).get("status") == "available"})
    return jsonify(results=results, verdict=payload["verdict"], preliminary=payload["preliminary"],
                   as_of=payload["as_of"], requested_start=payload["requested_start"])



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
