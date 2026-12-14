"""Portfolio Income Simulator

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import hashlib
import math
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Portfolio Income Simulator ─────────────────────────────────────────────────

@_route("/api/pis/portfolio-tickers")
def pis_portfolio_tickers():
    """Return all live portfolio tickers for the picker modal."""
    _, profile_ids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(profile_ids))
    rows = conn.execute(
        f"""SELECT ticker,
                   MAX(description) AS description,
                   MAX(classification_type) AS classification_type,
                   SUM(IFNULL(purchase_value, 0)) AS purchase_value,
                   MAX(CASE WHEN UPPER(IFNULL(reinvest, '')) = 'Y' THEN 1 ELSE 0 END) AS reinvest,
                   CASE
                       WHEN SUM(CASE WHEN IFNULL(current_annual_yield, 0) > 0 THEN IFNULL(purchase_value, 0) ELSE 0 END) > 0
                       THEN SUM(CASE WHEN IFNULL(current_annual_yield, 0) > 0 THEN current_annual_yield * IFNULL(purchase_value, 0) ELSE 0 END)
                            / SUM(CASE WHEN IFNULL(current_annual_yield, 0) > 0 THEN IFNULL(purchase_value, 0) ELSE 0 END)
                       ELSE MAX(IFNULL(current_annual_yield, 0))
                   END AS current_annual_yield
           FROM all_account_info
           WHERE current_price IS NOT NULL
             AND profile_id IN ({placeholders})
           GROUP BY ticker
           ORDER BY ticker""",
        profile_ids,
    ).fetchall()
    conn.close()

    def _yield_percent(value):
        raw = float(value or 0)
        return raw * 100 if 0 < raw <= 1 else raw

    tickers = [
        {
            "ticker": r[0],
            "description": r[1] or "",
            "type": r[2] or "",
            "amount": round(float(r[3] or 0), 2),
            "drip": bool(r[4]),
            "current_yield": round(_yield_percent(r[5]), 2),
        }
        for r in rows
    ]
    return jsonify(tickers=tickers)


@_route("/api/pis/list", methods=["GET", "POST"])
def pis_list():
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    cur = conn.cursor()

    if request.method == "GET":
        cur.execute(
            "SELECT ticker, amount, reinvest_pct, yield_override "
            "FROM portfolio_income_sim_list ORDER BY sort_order"
        )
        rows = [
            {"ticker": r[0], "amount": r[1], "reinvest_pct": r[2], "yield_override": r[3]}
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
            continue  # skip empty rows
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
        yield_override = r.get("yield_override")
        if yield_override is not None and yield_override != "":
            try:
                yield_override = float(yield_override)
                if yield_override <= 0:
                    yield_override = None
            except (TypeError, ValueError):
                yield_override = None
        else:
            yield_override = None
        validated.append((ticker, amount, reinvest_pct, yield_override, len(validated)))

    cur.execute("DELETE FROM portfolio_income_sim_list")
    for ticker, amount, reinvest_pct, yield_override, sort_order in validated:
        cur.execute(
            "INSERT INTO portfolio_income_sim_list (ticker, amount, reinvest_pct, yield_override, sort_order) "
            "VALUES (?, ?, ?, ?, ?)",
            (ticker, amount, reinvest_pct, yield_override, sort_order),
        )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


def _pis_bias_pct(value, default):
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(parsed) or parsed < 0 or parsed > 25:
        return default
    return parsed


@_route("/api/pis/saved", methods=["GET", "POST"])
def pis_saved():
    import json as _json
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    cur = conn.cursor()

    if request.method == "GET":
        cur.execute(
            "SELECT id, name, created_at, mode, start_date, end_date, market_type, duration_months, "
            "       bullish_bias_pct, bearish_bias_pct "
            "FROM portfolio_income_sim_saved ORDER BY created_at DESC"
        )
        saved = [
            {
                "id": r[0], "name": r[1], "created_at": r[2] or "",
                "mode": r[3], "start_date": r[4], "end_date": r[5],
                "market_type": r[6], "duration_months": r[7],
                "bullish_bias_pct": r[8], "bearish_bias_pct": r[9],
            }
            for r in cur.fetchall()
        ]
        conn.close()
        return jsonify(saved=saved)

    # POST — save new
    data = request.get_json(force=True, silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        conn.close()
        return jsonify(error="Name is required.")
    if len(name) > 200:
        conn.close()
        return jsonify(error="Name must be 200 characters or less.")
    rows_input = data.get("rows", [])
    mode = str(data.get("mode", "historical"))
    start = str(data.get("start", ""))
    end = str(data.get("end", ""))
    market_type = str(data.get("market_type", ""))
    bullish_bias_pct = _pis_bias_pct(data.get("bullish_bias_pct"), 1.0)
    bearish_bias_pct = _pis_bias_pct(data.get("bearish_bias_pct"), 1.5)
    duration_months = data.get("duration_months")
    if duration_months is not None:
        try:
            duration_months = int(duration_months)
        except (TypeError, ValueError):
            duration_months = None
    rows_json = _json.dumps(rows_input)
    comparison_input = data.get("comparison_tickers", [])
    comparison_json = _json.dumps(comparison_input) if comparison_input else None
    cur.execute(
        "INSERT INTO portfolio_income_sim_saved "
        "(name, mode, start_date, end_date, market_type, duration_months, "
        " bullish_bias_pct, bearish_bias_pct, rows_json, comparison_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            name, mode, start, end, market_type, duration_months,
            bullish_bias_pct, bearish_bias_pct, rows_json, comparison_json,
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    conn.close()
    return jsonify(ok=True, id=new_id)


@_route("/api/pis/saved/<int:saved_id>", methods=["GET", "PUT", "DELETE"])
def pis_saved_item(saved_id):
    import json as _json
    conn = _app.get_connection()
    cur = conn.cursor()

    if request.method == "DELETE":
        cur.execute("DELETE FROM portfolio_income_sim_saved WHERE id = ?", (saved_id,))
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
        mode = str(data.get("mode", "historical"))
        start = str(data.get("start", ""))
        end = str(data.get("end", ""))
        market_type = str(data.get("market_type", ""))
        bullish_bias_pct = _pis_bias_pct(data.get("bullish_bias_pct"), 1.0)
        bearish_bias_pct = _pis_bias_pct(data.get("bearish_bias_pct"), 1.5)
        duration_months = data.get("duration_months")
        if duration_months is not None:
            try:
                duration_months = int(duration_months)
            except (TypeError, ValueError):
                duration_months = None
        rows_json = _json.dumps(rows_input)
        comparison_input = data.get("comparison_tickers", [])
        comparison_json = _json.dumps(comparison_input) if comparison_input else None
        cur.execute(
            "UPDATE portfolio_income_sim_saved "
            "SET name=?, mode=?, start_date=?, end_date=?, market_type=?, "
            "    duration_months=?, bullish_bias_pct=?, bearish_bias_pct=?, "
            "    rows_json=?, comparison_json=?, created_at=CURRENT_TIMESTAMP "
            "WHERE id=?",
            (
                name, mode, start, end, market_type, duration_months,
                bullish_bias_pct, bearish_bias_pct, rows_json, comparison_json, saved_id,
            ),
        )
        conn.commit()
        conn.close()
        return jsonify(ok=True)

    # GET
    cur.execute(
        "SELECT name, mode, start_date, end_date, market_type, duration_months, "
        "       bullish_bias_pct, bearish_bias_pct, rows_json, comparison_json "
        "FROM portfolio_income_sim_saved WHERE id = ?",
        (saved_id,),
    )
    row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify(error="Not found."), 404
    comparison = _json.loads(row[9]) if row[9] else []
    return jsonify(
        name=row[0], mode=row[1], start=row[2], end=row[3],
        market_type=row[4], duration_months=row[5],
        bullish_bias_pct=row[6], bearish_bias_pct=row[7],
        rows=_json.loads(row[8]),
        comparison_tickers=comparison,
    )


@_route("/api/pis/run", methods=["POST"])
def pis_run():
    import traceback as _tb
    try:
        return _pis_run_inner()
    except Exception as _e:
        return jsonify(error=f"Server error: {str(_e)}", detail=_tb.format_exc())


def _pis_run_inner():
    import yfinance as yf
    import numpy as np
    import warnings
    warnings.filterwarnings("ignore")

    data = request.get_json(force=True, silent=True) or {}
    mode = data.get("mode", "historical")
    rows_input = data.get("rows", [])
    # comparison_tickers: accept either strings or {ticker, reinvest_pct, amount} objects
    raw_comp = data.get("comparison_tickers", [])
    comparison_tickers = []
    for ct in raw_comp:
        if isinstance(ct, dict):
            t = str(ct.get("ticker", "")).strip().upper()
            rp = float(ct.get("reinvest_pct", 0))
            amt = float(ct.get("amount", 10000))
            yo = ct.get("yield_override", None)
            if yo is not None:
                try:
                    yo = float(yo)
                except (ValueError, TypeError):
                    yo = None
            if t:
                comparison_tickers.append({"ticker": t, "reinvest_pct": max(0.0, min(100.0, rp)), "amount": max(1.0, amt), "yield_override": yo})
        elif isinstance(ct, str) and ct.strip():
            comparison_tickers.append({"ticker": ct.strip().upper(), "reinvest_pct": 0.0, "amount": 10000.0, "yield_override": None})

    if not rows_input and not comparison_tickers:
        return jsonify(error="No ETFs provided.")
    if len(rows_input) > 80:
        return jsonify(error="Maximum 80 ETFs allowed.")

    # Validate portfolio rows
    validated = []
    for i, r in enumerate(rows_input):
        ticker = str(r.get("ticker", "")).strip().upper()
        if not ticker:
            continue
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
        yield_override = r.get("yield_override")
        if yield_override is not None and yield_override != "":
            try:
                yield_override = float(yield_override)
                if yield_override <= 0:
                    yield_override = None
            except (TypeError, ValueError):
                yield_override = None
        else:
            yield_override = None
        validated.append({
            "ticker": ticker, "amount": amount,
            "reinvest_pct": reinvest_pct, "yield_override": yield_override,
            "is_comparison": False,
        })

    # Add comparison tickers (normalized $10,000, per-ticker reinvest %)
    reinvest_compare = data.get("reinvest_compare", False)
    reinvest_compare_pct = float(data.get("reinvest_compare_pct", 50))

    for ct in comparison_tickers:
        validated.append({
            "ticker": ct["ticker"], "amount": ct["amount"],
            "reinvest_pct": ct["reinvest_pct"], "yield_override": ct["yield_override"],
            "is_comparison": True,
        })

    if not validated:
        return jsonify(error="No valid ETFs to process.")

    nav_benchmark_by_ticker = {
        r["ticker"]: _app._nav_benchmark_for_ticker(r["ticker"])
        for r in validated
        if _app._should_test_nav_erosion(r["ticker"])
    }
    nav_benchmark_symbols = list(dict.fromkeys(
        part
        for benchmark in nav_benchmark_by_ticker.values()
        for part in _app._nav_benchmark_parts(benchmark)
    ))
    analysis_rows = list(validated)
    if mode == "historical":
        analysis_rows.extend({
            "ticker": ticker,
            "amount": 1.0,
            "reinvest_pct": 0.0,
            "yield_override": 0.0,
            "is_comparison": False,
            "is_nav_benchmark": True,
        } for ticker in nav_benchmark_symbols)
    unique_tickers = list(dict.fromkeys(r["ticker"] for r in analysis_rows))

    def _apply_pis_nav_erosion_rule(
        raw_results,
        scenario_benchmark_delta_pct=None,
    ):
        benchmark_rows = {
            row.get("ticker"): row
            for row in raw_results
            if row.get("is_nav_benchmark") and not row.get("error")
        }

        def _benchmark_delta_for_period(benchmark_row, fund_row):
            if mode != "historical":
                return benchmark_row.get("price_delta_pct")
            benchmark_prices = dict(zip(
                benchmark_row.get("date_labels") or [],
                benchmark_row.get("monthly_prices") or [],
            ))
            fund_dates = fund_row.get("date_labels") or []
            if not fund_dates:
                return None
            start_price = benchmark_prices.get(fund_dates[0])
            end_price = benchmark_prices.get(fund_dates[-1])
            if start_price is None or end_price is None or not start_price:
                return None
            return (float(end_price) - float(start_price)) / float(start_price) * 100.0

        visible_results = []
        for row in raw_results:
            if row.get("is_nav_benchmark"):
                continue
            benchmark = nav_benchmark_by_ticker.get(row.get("ticker"))
            row["nav_benchmark"] = benchmark
            row["benchmark_price_delta_pct"] = None
            row["benchmark_delta_basis"] = None
            row["nav_erosion_tested"] = False
            row["has_erosion"] = False

            if benchmark and not row.get("error"):
                if scenario_benchmark_delta_pct is not None:
                    benchmark_delta_pct = float(scenario_benchmark_delta_pct)
                    benchmark_available = True
                    row["benchmark_delta_basis"] = "scenario"
                else:
                    benchmark_parts = _app._nav_benchmark_parts(benchmark)
                    component_deltas = []
                    for part in benchmark_parts:
                        benchmark_row = benchmark_rows.get(part)
                        if (
                            benchmark_row
                            and benchmark_row.get("price_delta_pct") is not None
                        ):
                            component_delta = _benchmark_delta_for_period(
                                benchmark_row,
                                row,
                            )
                            if component_delta is not None:
                                component_deltas.append(float(component_delta))
                    benchmark_available = (
                        len(component_deltas) == len(benchmark_parts)
                    )
                    benchmark_delta_pct = (
                        sum(component_deltas)
                        if benchmark_available
                        else None
                    )
                    row["benchmark_delta_basis"] = "historical"

                adjusted_delta = row.get("distribution_adjusted_return_pct")
                if benchmark_available and adjusted_delta is not None:
                    fund_delta_pct = float(adjusted_delta)
                    erosion = _app._nav_erosion_numerator(
                        fund_delta_pct / 100.0,
                        benchmark_delta_pct / 100.0,
                    )
                    row["benchmark_price_delta_pct"] = round(benchmark_delta_pct, 2)
                    row["nav_erosion_fund_return_pct"] = round(fund_delta_pct, 2)
                    row["nav_erosion_tested"] = True
                    row["has_erosion"] = bool(erosion and erosion > 0)
                    if row["has_erosion"]:
                        row["nav_erosion_note"] = (
                            f"{row['ticker']}'s distribution-adjusted return was "
                            f"{fund_delta_pct:+.2f}% while {benchmark} was flat or rising."
                        )
                    elif benchmark_delta_pct < 0:
                        row["nav_erosion_note"] = (
                            f"Not erosion: underlying {benchmark} also declined."
                        )
                    else:
                        row["nav_erosion_note"] = (
                            "Not erosion: distribution-adjusted return was "
                            f"{fund_delta_pct:+.2f}%."
                        )
                elif benchmark_available:
                    row["nav_erosion_note"] = (
                        "NAV erosion not tested: distribution-adjusted return "
                        f"was unavailable for {row['ticker']}."
                    )
                else:
                    row["nav_erosion_note"] = (
                        f"NAV erosion not tested: {benchmark} data was unavailable."
                    )
            elif not benchmark:
                row["nav_erosion_note"] = (
                    "NAV erosion is not applicable to this ticker."
                )
            visible_results.append(row)
        return visible_results

    # ── HISTORICAL MODE ──────────────────────────────────────────────────────
    if mode == "historical":
        start_date = data.get("start", "")
        end_date = data.get("end", "")
        if not start_date or not end_date:
            return jsonify(error="Please select both start and end dates.")

        try:
            from datetime import datetime as _dt
            raw = _app._chunked_yf_download(
                unique_tickers,
                start=start_date, end=end_date,
                interval="1d", auto_adjust=False, actions=True,
                group_by="ticker", progress=False,
            )
        except Exception as e:
            return jsonify(error=f"Failed to fetch data: {str(e)}")

        requested_start = _dt.strptime(start_date, "%Y-%m-%d").date()

        def get_ticker_df(sym):
            try:
                if isinstance(raw.columns, pd.MultiIndex):
                    top_keys = raw.columns.get_level_values(0).unique()
                    if sym in top_keys:
                        sub = raw[sym]
                        close = sub["Close"] if "Close" in sub.columns else None
                        divs = sub["Dividends"] if "Dividends" in sub.columns else pd.Series(0.0, index=raw.index)
                    elif "Close" in top_keys:
                        close = raw["Close"][sym] if sym in raw["Close"].columns else raw["Close"].iloc[:, 0]
                        divs_df = raw["Dividends"] if "Dividends" in top_keys else None
                        if divs_df is not None:
                            divs = divs_df[sym] if sym in divs_df.columns else pd.Series(0.0, index=raw.index)
                        else:
                            divs = pd.Series(0.0, index=raw.index)
                    else:
                        return None, None
                else:
                    close = raw["Close"] if "Close" in raw.columns else None
                    divs = raw["Dividends"] if "Dividends" in raw.columns else pd.Series(0.0, index=raw.index)
            except Exception:
                return None, None
            if close is None:
                return None, None
            return close, divs

        def _run_hist_sim(df, amount, reinvest_pct):
            initial_price = float(df["price"].iloc[0])
            current_shares = amount / initial_price
            total_return_shares = 1.0
            cumul_dist = 0.0
            cumul_reinvested = 0.0
            m_prices, m_vals, m_divs = [], [], []
            for _, row in df.iterrows():
                price = float(row["price"])
                div_per_share = float(row["div"])
                total_dist_m = div_per_share * current_shares
                reinvest_amt = total_dist_m * reinvest_pct / 100.0
                shares_bought = (reinvest_amt / price) if price > 0 else 0.0
                current_shares += shares_bought
                if price > 0:
                    total_return_shares += (
                        div_per_share * total_return_shares / price
                    )
                cumul_dist += total_dist_m
                cumul_reinvested += reinvest_amt
                m_prices.append(round(price, 4))
                m_vals.append(round(current_shares * price, 2))
                m_divs.append(round(total_dist_m, 2))
            final_price = float(df["price"].iloc[-1])
            portfolio_val = current_shares * final_price
            breakeven_final = (amount / final_price) if final_price > 0 else 0.0
            final_deficit = breakeven_final - current_shares
            price_delta_pct = (final_price - initial_price) / initial_price * 100 if initial_price else 0.0
            gain_loss_dollar = portfolio_val - amount
            gain_loss_pct = gain_loss_dollar / amount * 100 if amount else 0.0
            effective_yield_pct = cumul_dist / amount * 100 if amount else 0.0
            distribution_adjusted_return_pct = (
                (total_return_shares * final_price / initial_price) - 1.0
            ) * 100
            return {
                "initial_price": initial_price, "final_price": final_price,
                "price_delta_pct": price_delta_pct, "cumul_dist": cumul_dist,
                "cumul_reinvested": cumul_reinvested, "portfolio_val": portfolio_val,
                "gain_loss_dollar": gain_loss_dollar, "gain_loss_pct": gain_loss_pct,
                "effective_yield_pct": effective_yield_pct, "has_erosion": final_deficit > 0,
                "distribution_adjusted_return_pct": distribution_adjusted_return_pct,
                "final_deficit": final_deficit,
                "m_prices": m_prices, "m_vals": m_vals, "m_divs": m_divs,
            }

        results = []
        for r in analysis_rows:
            sym = r["ticker"]
            amount = r["amount"]
            reinvest_pct = r["reinvest_pct"]

            close, divs = get_ticker_df(sym)

            if close is None or close.dropna().empty:
                results.append({"ticker": sym, "amount": amount, "reinvest_pct": reinvest_pct,
                                "is_comparison": r["is_comparison"],
                                "is_nav_benchmark": r.get("is_nav_benchmark", False),
                                "error": f"No data found for {sym}.",
                                "monthly_prices": [], "monthly_portfolio_vals": [], "monthly_dividends": []})
                continue

            monthly_close = close.resample("ME").last()
            monthly_divs = divs.resample("ME").sum()
            df = pd.DataFrame({"price": monthly_close, "div": monthly_divs}).dropna(subset=["price"])
            df["div"] = df["div"].fillna(0.0)

            if df.empty:
                results.append({"ticker": sym, "amount": amount, "reinvest_pct": reinvest_pct,
                                "is_comparison": r["is_comparison"],
                                "is_nav_benchmark": r.get("is_nav_benchmark", False),
                                "error": f"No usable monthly data for {sym}.",
                                "monthly_prices": [], "monthly_portfolio_vals": [], "monthly_dividends": []})
                continue

            actual_start = df.index[0].date()
            warning = None
            if (actual_start - requested_start).days > 30:
                warning = (
                    f"{sym} only has data going back to {actual_start.strftime('%B %d, %Y')}. "
                    f"Results start from that date."
                )

            initial_price = float(df["price"].iloc[0])
            if initial_price == 0:
                results.append({"ticker": sym, "amount": amount, "reinvest_pct": reinvest_pct,
                                "is_comparison": r["is_comparison"],
                                "is_nav_benchmark": r.get("is_nav_benchmark", False),
                                "error": f"Initial price for {sym} is zero.",
                                "monthly_prices": [], "monthly_portfolio_vals": [], "monthly_dividends": []})
                continue

            date_labels = [dt.strftime("%Y-%m") for dt in df.index]

            # Determine which reinvest runs to perform
            # Comparison tickers use their own per-ticker reinvest_pct (single run)
            if (
                reinvest_compare
                and not r["is_comparison"]
                and not r.get("is_nav_benchmark", False)
            ):
                runs = [
                    (0.0, "baseline"),
                    (reinvest_compare_pct, "reinvested"),
                ]
            else:
                runs = [(reinvest_pct, None)]

            for run_pct, compare_group in runs:
                s = _run_hist_sim(df, amount, run_pct)
                rec = {
                    "ticker": sym,
                    "is_comparison": r["is_comparison"],
                    "is_nav_benchmark": r.get("is_nav_benchmark", False),
                    "amount": round(amount, 2),
                    "reinvest_pct": round(run_pct, 1),
                    "start_price": round(s["initial_price"], 4),
                    "end_price": round(s["final_price"], 4),
                    "price_delta_pct": round(s["price_delta_pct"], 2),
                    "total_dist": round(s["cumul_dist"], 2),
                    "total_reinvested": round(s["cumul_reinvested"], 2),
                    "final_value": round(s["portfolio_val"], 2),
                    "gain_loss_dollar": round(s["gain_loss_dollar"], 2),
                    "gain_loss_pct": round(s["gain_loss_pct"], 2),
                    "effective_yield_pct": round(s["effective_yield_pct"], 2),
                    "distribution_adjusted_return_pct": round(
                        s["distribution_adjusted_return_pct"],
                        2,
                    ),
                    "ttm_yield_pct": None,
                    "has_erosion": s["has_erosion"],
                    "final_deficit": round(s["final_deficit"], 4),
                    "monthly_prices": s["m_prices"],
                    "monthly_portfolio_vals": s["m_vals"],
                    "monthly_dividends": s["m_divs"],
                    "date_labels": date_labels,
                    "warning": warning,
                    "error": None,
                }
                if compare_group is not None:
                    rec["compare_group"] = compare_group
                results.append(rec)

        return jsonify(results=_apply_pis_nav_erosion_rule(results))

    # ── SIMULATION MODE ──────────────────────────────────────────────────────
    if mode == "simulate":
        market_type = data.get("market_type", "neutral")
        duration_months = int(data.get("duration_months", 36))
        if duration_months < 1 or duration_months > 600:
            return jsonify(error="Duration must be between 1 and 600 months.")

        if market_type not in {"bullish", "neutral", "bearish"}:
            return jsonify(error="Market type must be bullish, neutral, or bearish.")
        default_bias_pct = {"bullish": 1.0, "bearish": 1.5, "neutral": 0.0}[market_type]
        raw_bias_pct = data.get("market_bias_pct", default_bias_pct)
        try:
            market_bias_pct = float(raw_bias_pct)
        except (TypeError, ValueError):
            return jsonify(error="Scenario rise/fall must be a number.")
        if not math.isfinite(market_bias_pct) or market_bias_pct < 0 or market_bias_pct > 25:
            return jsonify(error="Scenario rise/fall must be between 0% and 25% per month.")

        vol_mult_map = {"bullish": 0.9, "bearish": 1.2, "neutral": 1.0}
        bias = (
            market_bias_pct / 100.0
            if market_type == "bullish"
            else -market_bias_pct / 100.0
            if market_type == "bearish"
            else 0.0
        )
        compounded_bias_pct = math.expm1(bias * duration_months) * 100
        vol_mult = vol_mult_map.get(market_type, 1.0)

        results = []
        for r in analysis_rows:
            sym = r["ticker"]
            amount = r["amount"]
            reinvest_pct = r["reinvest_pct"]
            yo = r["yield_override"]

            try:
                hist = _app._yf_ticker(sym).history(period="1y", auto_adjust=False, actions=True)
            except Exception as e:
                results.append({"ticker": sym, "amount": amount, "reinvest_pct": reinvest_pct,
                                "is_comparison": r["is_comparison"],
                                "is_nav_benchmark": r.get("is_nav_benchmark", False),
                                "error": f"Failed to fetch data for {sym}: {str(e)}",
                                "monthly_prices": [], "monthly_portfolio_vals": [], "monthly_dividends": []})
                continue

            if hist is None or hist.empty:
                results.append({"ticker": sym, "amount": amount, "reinvest_pct": reinvest_pct,
                                "is_comparison": r["is_comparison"],
                                "is_nav_benchmark": r.get("is_nav_benchmark", False),
                                "error": f"No data found for {sym}.",
                                "monthly_prices": [], "monthly_portfolio_vals": [], "monthly_dividends": []})
                continue

            close = hist["Close"]
            divs = hist["Dividends"] if "Dividends" in hist.columns else pd.Series(0.0, index=hist.index)

            if close.dropna().empty:
                results.append({"ticker": sym, "amount": amount, "reinvest_pct": reinvest_pct,
                                "is_comparison": r["is_comparison"],
                                "is_nav_benchmark": r.get("is_nav_benchmark", False),
                                "error": f"No data found for {sym}.",
                                "monthly_prices": [], "monthly_portfolio_vals": [], "monthly_dividends": []})
                continue

            current_price = float(close.dropna().iloc[-1])
            if current_price <= 0:
                results.append({"ticker": sym, "amount": amount, "reinvest_pct": reinvest_pct,
                                "is_comparison": r["is_comparison"],
                                "is_nav_benchmark": r.get("is_nav_benchmark", False),
                                "error": f"Could not determine current price for {sym}.",
                                "monthly_prices": [], "monthly_portfolio_vals": [], "monthly_dividends": []})
                continue

            # Distribution rate used by the forward-income projection. A raw
            # trailing-year sum understates new weekly/monthly funds because
            # they do not yet have twelve months of payments. Reuse the
            # calculator's cadence-aware estimator: completed histories use
            # TTM, while shorter histories annualize the established recent
            # payment run.
            if yo is not None:
                distribution_yield = yo / 100.0
                ttm_yield = None
                distribution_frequency = None
                distribution_rate_basis = "manual_override"
            else:
                distribution_frequency = _app._div_calc_infer_frequency(divs)
                annual_dividend, ttm_dividend, distribution_rate_basis = (
                    _app._div_calc_annual_dividend(divs, distribution_frequency)
                )
                distribution_yield = (
                    annual_dividend / current_price if current_price > 0 else 0.0
                )
                ttm_yield = (
                    ttm_dividend / current_price if current_price > 0 else 0.0
                )

            basis_labels = {
                "manual_override": "Manual override",
                "trailing_12_month": "Trailing 12 months",
                "annualized_recent_distributions": "Recent payments annualized",
                "annualized_average_distribution": "Available history annualized",
                "latest_distribution_rate": "Latest payment annualized",
                "none": "No distributions found",
            }
            distribution_rate_basis_label = basis_labels.get(
                distribution_rate_basis,
                "Estimated annual rate",
            )

            # Historical monthly return statistics
            monthly_returns = close.dropna().resample("ME").last().pct_change().dropna()
            if len(monthly_returns) >= 2:
                hist_sigma = float(monthly_returns.std())
                hist_mu = float(monthly_returns.mean())
            else:
                hist_sigma = 0.05
                hist_mu = 0.0

            # Historical skewness (captures covered-call truncated upside, etc.)
            if len(monthly_returns) >= 12:
                hist_skew = float(monthly_returns.skew())
                hist_kurt = float(monthly_returns.kurtosis())  # excess kurtosis
            else:
                hist_skew = 0.0
                hist_kurt = 0.0

            # Use ticker's own historical drift + market bias overlay
            mu = hist_mu + bias
            sigma = hist_sigma * vol_mult
            SIGMA_CAP = 0.25
            sigma_capped = sigma > SIGMA_CAP
            sigma = min(sigma, SIGMA_CAP)

            # Monte-Carlo GBM — 300 paths with skew-adjusted returns
            N_PATHS = 300
            drift = mu - 0.5 * sigma ** 2
            seed_material = f"pis-forward|{sym}|{duration_months}".encode("utf-8")
            seed = int.from_bytes(hashlib.sha256(seed_material).digest()[:8], "big") % (2 ** 32)
            rng = np.random.default_rng(seed)
            Z = rng.normal(0.0, 1.0, (N_PATHS, duration_months))
            # Cornish-Fisher expansion: adjust for skewness and excess kurtosis
            # This transforms normal draws to approximate the historical return shape
            skew_c = max(-2.0, min(2.0, hist_skew))   # clamp to avoid extreme distortion
            kurt_c = max(-2.0, min(7.0, hist_kurt))
            Z_adj = (Z
                     + (skew_c / 6.0) * (Z ** 2 - 1)
                     + (kurt_c / 24.0) * (Z ** 3 - 3 * Z)
                     - (skew_c ** 2 / 36.0) * (2 * Z ** 3 - 5 * Z))
            log_rets = drift + sigma * Z_adj
            cum_log = np.cumsum(
                np.hstack([np.zeros((N_PATHS, 1)), log_rets]), axis=1
            )
            price_floor = max(current_price * 0.0001, 1e-10)
            price_matrix = np.maximum(current_price * np.exp(cum_log), price_floor)
            prices = [float(v) for v in np.median(price_matrix, axis=0)]

            # Helper: simulate month-by-month for a given reinvest_pct
            def _run_fwd_sim(prices_arr, amount_v, reinvest_pct_v, ttm_yield_v, cur_price):
                initial_shares = amount_v / cur_price
                cs = initial_shares
                total_return_shares = 1.0
                cd = 0.0; cr = 0.0
                mp, mv, md = [], [], []
                for price in prices_arr[1:]:
                    pct_chg = (price - cur_price) / cur_price * 100
                    if pct_chg >= 10:
                        factor = min(1.0 + (pct_chg - 10) * 0.02, 1.30)
                    elif pct_chg >= -10:
                        factor = 1.0
                    elif pct_chg >= -20:
                        factor = 0.85
                    elif pct_chg >= -30:
                        factor = 0.70
                    else:
                        factor = max(0.40, 1.0 + pct_chg * 0.02)
                    # Keep forward distributions tied to the simulated price.
                    # Using the starting price here made high-yield funds explode
                    # when the simulated price fell, because the same dollar
                    # distribution bought more and more shares at lower prices.
                    dist_ps = (ttm_yield_v / 12) * price * factor
                    total_d = dist_ps * cs
                    ra = total_d * (reinvest_pct_v / 100)
                    sb = ra / price if price > 0 else 0.0
                    cs += sb; cd += total_d; cr += ra
                    if price > 0:
                        total_return_shares += (
                            dist_ps * total_return_shares / price
                        )
                    mp.append(round(price, 4))
                    mv.append(round(cs * price, 2))
                    md.append(round(total_d, 2))
                fp = prices_arr[-1]
                fv = cs * fp
                be = amount_v / fp if fp else 0.0
                fd = be - cs
                distribution_adjusted_return_pct = (
                    (total_return_shares * fp / cur_price) - 1.0
                ) * 100
                return {
                    "final_price": fp, "final_value": fv, "final_deficit": fd,
                    "cumul_dist": cd, "cumul_reinvested": cr,
                    "gain_loss_dollar": fv - amount_v,
                    "gain_loss_pct": (fv - amount_v) / amount_v * 100 if amount_v else 0.0,
                    "eff_yield_pct": cd / amount_v * 100 if amount_v else 0.0,
                    "distribution_adjusted_return_pct": distribution_adjusted_return_pct,
                    "has_erosion": bool(fd > 0),
                    "mp": mp, "mv": mv, "md": md,
                }

            date_labels = [f"Month {i+1}" for i in range(duration_months)]
            price_delta_pct = (prices[-1] - current_price) / current_price * 100 if current_price else 0.0
            sim_warning = (
                f"{sym} has extreme historical volatility; monthly sigma was capped "
                f"at 25% (raw: {hist_sigma * vol_mult * 100:.0f}%) to prevent "
                f"unrealistic simulation outcomes."
            ) if sigma_capped else None

            # Pass per-ticker historical stats for transparency
            sim_stats = {
                "hist_mean_monthly": round(hist_mu * 100, 2),
                "hist_sigma_monthly": round(hist_sigma * 100, 2),
                "hist_skewness": round(hist_skew, 2) if len(monthly_returns) >= 12 else None,
            }

            # Determine which reinvest runs to perform
            # Comparison tickers use their own per-ticker reinvest_pct (single run)
            if (
                reinvest_compare
                and not r["is_comparison"]
                and not r.get("is_nav_benchmark", False)
            ):
                runs = [
                    (0.0, "baseline"),
                    (reinvest_compare_pct, "reinvested"),
                ]
            else:
                runs = [(reinvest_pct, None)]

            for run_pct, compare_group in runs:
                s = _run_fwd_sim(
                    prices,
                    amount,
                    run_pct,
                    distribution_yield,
                    current_price,
                )
                rec = {
                    "ticker": sym,
                    "is_comparison": r["is_comparison"],
                    "is_nav_benchmark": r.get("is_nav_benchmark", False),
                    "amount": round(amount, 2),
                    "reinvest_pct": round(run_pct, 1),
                    "start_price": round(current_price, 4),
                    "end_price": round(s["final_price"], 4),
                    "price_delta_pct": round(price_delta_pct, 2),
                    "total_dist": round(s["cumul_dist"], 2),
                    "total_reinvested": round(s["cumul_reinvested"], 2),
                    "final_value": round(s["final_value"], 2),
                    "gain_loss_dollar": round(s["gain_loss_dollar"], 2),
                    "gain_loss_pct": round(s["gain_loss_pct"], 2),
                    "effective_yield_pct": round(s["eff_yield_pct"], 2),
                    "distribution_adjusted_return_pct": round(
                        s["distribution_adjusted_return_pct"],
                        2,
                    ),
                    "ttm_yield_pct": (
                        round(ttm_yield * 100, 2)
                        if ttm_yield is not None
                        else None
                    ),
                    "distribution_rate_pct": round(distribution_yield * 100, 2),
                    "distribution_rate_basis": distribution_rate_basis,
                    "distribution_rate_basis_label": distribution_rate_basis_label,
                    "distribution_frequency": distribution_frequency,
                    "has_erosion": s["has_erosion"],
                    "final_deficit": round(s["final_deficit"], 4),
                    "monthly_prices": s["mp"],
                    "monthly_portfolio_vals": s["mv"],
                    "monthly_dividends": s["md"],
                    "date_labels": date_labels,
                    "warning": sim_warning,
                    "sim_stats": sim_stats,
                    "market_type": market_type,
                    "market_bias_monthly_pct": round(bias * 100, 2),
                    "market_bias_compounded_pct": round(compounded_bias_pct, 2),
                    "error": None,
                }
                if compare_group is not None:
                    rec["compare_group"] = compare_group
                results.append(rec)

        return jsonify(results=_apply_pis_nav_erosion_rule(
            results,
            scenario_benchmark_delta_pct=compounded_bias_pct,
        ))

    return jsonify(error=f"Unknown mode: {mode}")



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
