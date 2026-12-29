"""Growth & Income Freedom Simulator

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import math
import os
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Growth & Income Freedom Simulator ─────────────────────────────────────────

def _accumulation_compare_snapshot_payload(source_id, name, snapshot, source_type):
    """Convert a profile or aggregate snapshot into an editable strategy."""
    total_value = float(snapshot.get("value") or 0)
    if total_value <= 0:
        return None

    holdings = []
    for row in snapshot.get("holdings") or []:
        value = max(0.0, float(row.get("value") or 0))
        if value <= 0:
            continue
        annual_income = max(0.0, float(row.get("annual_income") or 0))
        current_yield_pct = round(annual_income / value * 100.0, 8)
        # The style-specific rule waits for the run, where the style is known.
        scenario_type = _app.refine_scenario_type(
            row.get("scenario_type") or "other", current_yield_pct
        )
        holdings.append({
            "ticker": row.get("ticker"),
            "description": row.get("description") or row.get("ticker"),
            "weight": round(value / total_value * 100.0, 6),
            "current_value": round(value, 2),
            "current_yield_pct": current_yield_pct,
            "scenario_type": scenario_type,
            "scenario_type_override": "",
            "classification_type": row.get("classification_type") or "",
            "etf_category": row.get("etf_category") or "",
            "etf_strategy": row.get("etf_strategy") or "",
            "fund_kind": row.get("fund_kind") or "",
            "income_bucket": row.get("income_bucket") or "",
            "option_strategy": "auto",
            "correlation_group": "auto",
            "scenario_label": _app.HOLDING_SCENARIO_PROFILES.get(
                scenario_type,
                _app.HOLDING_SCENARIO_PROFILES["other"],
            ).get("label", "Other / unclassified"),
        })
    holdings.sort(key=lambda item: (-item["weight"], item["ticker"]))
    return {
        "id": source_id,
        "name": name,
        "source_type": source_type,
        "current_value": round(total_value, 2),
        "annual_income": round(float(snapshot.get("annual_income") or 0), 2),
        "member_count": int(snapshot.get("profile_count") or 0),
        "holdings": holdings,
    }


@_route("/api/accumulation-compare/portfolio/<int:profile_id>", methods=["GET"])
def accumulation_compare_portfolio(profile_id):
    """Return one saved portfolio as an editable, weight-based strategy."""
    conn = _app.get_connection()
    try:
        profile = conn.execute(
            "SELECT id, name FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
        if not profile:
            return jsonify(error="Portfolio not found."), 404
        snapshot = _app._cash_flow_portfolio_snapshot(conn, [profile_id])
    finally:
        conn.close()

    payload = _accumulation_compare_snapshot_payload(
        profile["id"],
        profile["name"],
        snapshot,
        "profile",
    )
    if payload is None:
        return jsonify(error="This portfolio has no priced holdings."), 400
    return jsonify(**payload)


@_route("/api/accumulation-compare/aggregate/<int:aggregate_id>", methods=["GET"])
def accumulation_compare_aggregate(aggregate_id):
    """Return one aggregate account as an editable, weight-based strategy."""
    conn = _app.get_connection()
    try:
        aggregate = conn.execute(
            "SELECT id, name FROM aggregates WHERE id = ?",
            (aggregate_id,),
        ).fetchone()
        if not aggregate:
            return jsonify(error="Aggregate account not found."), 404
        member_ids = _app._get_aggregate_member_profile_ids(conn, aggregate_id)
        if not member_ids:
            return jsonify(error="This aggregate account has no member portfolios."), 400
        snapshot = _app._cash_flow_portfolio_snapshot(conn, member_ids)
    finally:
        conn.close()

    payload = _accumulation_compare_snapshot_payload(
        aggregate["id"],
        aggregate["name"],
        snapshot,
        "aggregate",
    )
    if payload is None:
        return jsonify(error="This aggregate account has no priced holdings."), 400
    return jsonify(**payload)


@_route("/api/accumulation-compare/run", methods=["POST"])
def accumulation_compare_run():
    """Compare two accumulation strategies and an optional blend."""
    import traceback as _tb

    payload = request.get_json(force=True, silent=True) or {}
    # Apply explicit per-holding overrides first, otherwise classify from the
    # richest metadata available and correct the classifier's fallbacks for
    # this simulator (very high payers, low-yield equity in a Growth strategy).
    for strategy in payload.get("strategies") or []:
        strategy_style = str(strategy.get("style") or "custom").strip().lower()
        for holding in strategy.get("holdings") or []:
            explicit_override = str(
                holding.get("scenario_type_override") or ""
            ).strip().lower()
            if (
                explicit_override in _app.HOLDING_SCENARIO_PROFILES
                and explicit_override != "other"
            ):
                holding["scenario_type"] = explicit_override
                continue
            scenario_type = str(holding.get("scenario_type") or "").strip()
            override_field_present = "scenario_type_override" in holding
            current_yield_pct = max(
                0.0, float(holding.get("current_yield_pct") or 0)
            )
            if (
                not override_field_present
                and scenario_type in _app.HOLDING_SCENARIO_PROFILES
                and scenario_type != "other"
            ):
                holding["scenario_type"] = _app.refine_scenario_type(
                    scenario_type, current_yield_pct, strategy_style
                )
                continue
            classified = _app._classify_cash_flow_holding({
                "ticker": holding.get("ticker"),
                "description": holding.get("description"),
                "classification_type": holding.get("classification_type"),
                "etf_category": holding.get("etf_category"),
                "etf_strategy": holding.get("etf_strategy"),
                "fund_kind": holding.get("fund_kind"),
                "income_bucket": holding.get("income_bucket"),
                "annual_income": current_yield_pct,
                "value": 100.0,
            })
            holding["scenario_type"] = _app.refine_scenario_type(
                classified, current_yield_pct, strategy_style
            )
    try:
        result = _app.run_accumulation_comparison(payload)
        return jsonify(**result)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except Exception as exc:
        return jsonify(
            error=f"Simulation failed: {str(exc)}",
            detail=_tb.format_exc(),
        ), 500


def _total_return_realized_rows(
    conn,
    scope,
    period_range,
    category_names,
    sub_tickers,
    cat_by_ticker,
):
    """Closed positions expressed in the Total Return column vocabulary.

    A sale is a recorded fact, so a realized row's return comes from its own
    buy/sell prices instead of the market index used for open holdings. Cost
    basis stands in for start value and proceeds for end value, which keeps the
    realized table sortable against the unrealized one. Rows are kept when the
    sale settled inside the selected window.
    """
    import math

    transaction_profile_ids = scope["transaction_profile_ids"]
    holding_profile_ids = scope["holding_profile_ids"]
    txn_placeholders = ",".join("?" * len(transaction_profile_ids))

    # Rows are chosen by sell date inside the window, so their dollars have to
    # obey the same window. Reporting the lifetime allocation here put
    # pre-period dividends inside a YTD figure and -- for a ticker still partly
    # held -- counted the period's dividends a second time on top of the
    # open-lot row, because that row carries the ticker's whole period total.
    dividend_allocation = _app._gains_losses_dividend_allocation(
        conn,
        set(holding_profile_ids) | set(transaction_profile_ids),
        window=(
            (period_range.get("start_date"), period_range.get("end_date"))
            if period_range else None
        ),
    )

    raw_sales = []
    for row in conn.execute(
        "SELECT ticker, buy_price, sell_price, shares_sold, sell_date, divs_received, notes "
        "FROM watchlist_sold ORDER BY sell_date DESC, id DESC"
    ).fetchall():
        row = dict(row)
        raw_sales.append({
            "ticker": row.get("ticker"),
            "buy_price": row.get("buy_price"),
            "sell_price": row.get("sell_price"),
            "shares_sold": row.get("shares_sold"),
            "sell_date": row.get("sell_date"),
            "divs_received": row.get("divs_received"),
        })

    for row in conn.execute(
        f"""SELECT t.id AS sell_txn_id, t.ticker, t.price_per_share AS sell_price,
                   t.shares AS shares_sold, t.transaction_date AS sell_date,
                   t.realized_gain, t.notes
           FROM transactions t
           WHERE t.transaction_type = 'SELL'
             AND t.profile_id IN ({txn_placeholders})
           ORDER BY t.transaction_date DESC, {_app._transaction_order_expression(conn, 't')} DESC, t.id DESC""",
        transaction_profile_ids,
    ).fetchall():
        row = dict(row)
        if _app._is_transfer_txn(row.get("notes")):
            continue
        sell_price = float(row.get("sell_price") or 0)
        shares = float(row.get("shares_sold") or 0)
        realized_gain = float(row.get("realized_gain") or 0)
        proceeds = sell_price * shares
        cost = proceeds - realized_gain
        raw_sales.append({
            "ticker": row.get("ticker"),
            "buy_price": cost / shares if shares else 0,
            "sell_price": sell_price,
            "shares_sold": shares,
            "sell_date": row.get("sell_date"),
            "divs_received": dividend_allocation["sell_dividends"].get(
                row["sell_txn_id"], 0.0
            ),
        })

    def _num(value):
        try:
            number = float(value or 0)
        except (TypeError, ValueError):
            return 0.0
        return 0.0 if (math.isnan(number) or math.isinf(number)) else number

    def _round(value):
        number = _num(value)
        return round(number, 2)

    window_start = period_range.get("start_date") if period_range else None
    window_end = period_range.get("end_date") if period_range else None
    filter_active = bool(category_names or sub_tickers)
    # A sale whose lots were drained by an unmatched transfer books its whole
    # proceeds as gain against ~zero cost. The dollars are still reportable, but
    # the ratio is not, so the percentage is withheld instead of printing
    # something like 271,802,500%.
    min_basis = 1.0

    rows = []
    totals = {
        "start_value": 0.0,
        "end_value": 0.0,
        "price_return_dollar": 0.0,
        "distribution_dollar": 0.0,
        "total_return_dollar": 0.0,
    }
    for sale in raw_sales:
        ticker = str(sale.get("ticker") or "").strip().upper()
        if not ticker:
            continue
        sell_date = str(sale.get("sell_date") or "")[:10]
        if window_start and sell_date and sell_date < window_start:
            continue
        if window_end and sell_date and sell_date > window_end:
            continue
        category_name = cat_by_ticker.get(ticker, "Other")
        if filter_active and category_name not in category_names and ticker not in sub_tickers:
            continue

        shares = _num(sale.get("shares_sold"))
        cost = _num(sale.get("buy_price")) * shares
        proceeds = _num(sale.get("sell_price")) * shares
        price_return = proceeds - cost
        distributions = _num(sale.get("divs_received"))
        total_return = price_return + distributions

        totals["start_value"] += cost
        totals["end_value"] += proceeds
        totals["price_return_dollar"] += price_return
        totals["distribution_dollar"] += distributions
        totals["total_return_dollar"] += total_return

        rows.append({
            "ticker": ticker,
            "category_name": category_name,
            "sell_date": sell_date,
            "shares_sold": _round(shares),
            "start_value": _round(cost),
            "end_value": _round(proceeds),
            "price_return_dollar": _round(price_return),
            "price_return_pct": _round(price_return / cost * 100) if cost >= min_basis else None,
            "distribution_dollar": _round(distributions),
            "total_return_dollar": _round(total_return),
            "total_return_pct": _round(total_return / cost * 100) if cost >= min_basis else None,
            "basis_missing": cost < min_basis,
        })

    rows.sort(key=lambda r: (r["sell_date"] or "", r["ticker"]), reverse=True)
    totals = {key: round(value, 2) for key, value in totals.items()}
    basis = totals["start_value"]
    totals["price_return_pct"] = (
        round(totals["price_return_dollar"] / basis * 100, 2) if basis >= min_basis else None
    )
    totals["total_return_pct"] = (
        round(totals["total_return_dollar"] / basis * 100, 2) if basis >= min_basis else None
    )
    totals["sale_count"] = len(rows)
    return rows, totals


@_route("/api/total-return/summary", methods=["GET"])
def total_return_summary():
    """DB-based summary: cards, scatter chart, table rows. No yfinance needed."""
    import math, json
    import plotly.graph_objects as go
    import plotly.utils

    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    is_agg, profile_ids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(profile_ids))
    basis_total = _app._basis_total_expr("")

    cats = conn.execute(
        f"SELECT id, name FROM categories WHERE profile_id IN ({placeholders}) ORDER BY sort_order, name",
        profile_ids,
    ).fetchall()
    categories = [{"id": c["id"], "name": c["name"]} for c in cats]
    _app._attach_subcategories(conn, profile_ids, categories)

    cat_param = request.args.get("category", "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))
    sub_tickers = _app._subcategory_ticker_set(conn, profile_ids, sub_ids)
    selected_cat_names = {c["name"] for c in categories if str(c["id"]) in cat_ids}

    # Closed positions are period-scoped by their sell date. An unusable custom
    # range is not fatal here: the charts endpoint already reports it, and the
    # category lists on this payload still have to render.
    try:
        realized_period = _app._resolve_total_return_period(
            request.args.get("period", "all"),
            start_date=request.args.get("start_date", "").strip(),
            end_date=request.args.get("end_date", "").strip(),
        )
    except ValueError:
        realized_period = None

    # Sold tickers are gone from all_account_info, so their category has to come
    # from the assignment table rather than the holdings join below.
    cat_by_ticker = {}
    try:
        for row in conn.execute(
            "SELECT tc.ticker, c.name AS category_name "
            "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
            f"WHERE tc.profile_id IN ({placeholders})",
            profile_ids,
        ).fetchall():
            ticker = str(row["ticker"] or "").strip().upper()
            if ticker and ticker not in cat_by_ticker:
                cat_by_ticker[ticker] = row["category_name"]
    except Exception:
        cat_by_ticker = {}

    realized_rows, realized_totals = _total_return_realized_rows(
        conn,
        _app._get_gains_losses_profile_scope(conn),
        realized_period,
        selected_cat_names,
        sub_tickers,
        cat_by_ticker,
    )

    rows = conn.execute(
        f"""SELECT ticker,
                  MAX(description) AS description,
                  MAX(classification_type) AS classification_type,
                  CASE WHEN SUM(COALESCE(quantity, 0)) > 0
                       THEN SUM(COALESCE({basis_total}, 0)) / SUM(COALESCE(quantity, 0))
                       ELSE 0 END AS price_paid,
                  CASE WHEN SUM(COALESCE(quantity, 0)) > 0
                       THEN SUM(COALESCE(current_value, 0)) / SUM(COALESCE(quantity, 0))
                       ELSE 0 END AS current_price,
                  SUM(COALESCE(quantity, 0)) AS quantity,
                  SUM(COALESCE({basis_total}, 0)) AS purchase_value,
                  SUM(COALESCE(current_value, 0)) AS current_value,
                  SUM(COALESCE(current_value, 0)) - SUM(COALESCE({basis_total}, 0)) AS gain_or_loss,
                  SUM(COALESCE(total_divs_received, 0)) AS total_divs_received,
                  SUM(COALESCE(ytd_divs, 0)) AS ytd_divs,
                  SUM(COALESCE(estim_payment_per_year, 0)) AS estim_payment_per_year,
                  CASE WHEN SUM(COALESCE({basis_total}, 0)) > 0
                       THEN SUM(COALESCE(estim_payment_per_year, 0)) / SUM(COALESCE({basis_total}, 0))
                       ELSE 0 END AS annual_yield_on_cost,
                  CASE WHEN SUM(COALESCE(current_value, 0)) > 0
                       THEN SUM(COALESCE(estim_payment_per_year, 0)) / SUM(COALESCE(current_value, 0))
                       ELSE 0 END AS current_annual_yield
           FROM all_account_info
           WHERE {basis_total} IS NOT NULL AND {basis_total} > 0
             AND COALESCE(quantity, 0) > 1e-9
             AND profile_id IN ({placeholders})
           GROUP BY ticker
           ORDER BY ticker""",
        profile_ids,
    ).fetchall()
    df = pd.DataFrame([dict(r) for r in rows])

    if df.empty:
        conn.close()
        return jsonify({
            "rows": [], "totals": {}, "scatter": None, "categories": categories,
            "realized": realized_rows, "realized_totals": realized_totals,
        })

    payment_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
    if _app._holdings_scope_is_combined(profile_ids, payment_profile_ids):
        # Same sum the holdings list shows: each account's own dividend total,
        # ledger floor already applied, rather than one floor on the combined row.
        account_figures = _app._holding_figures_summed_by_account(
            conn, payment_profile_ids, require_basis=True
        )
        df["total_divs_received"] = [
            account_figures.get(ticker, {}).get("total_divs_received", stored)
            for ticker, stored in zip(df["ticker"], df["total_divs_received"])
        ]
    else:
        # One account: the same rule the holdings list applies to its rows.
        floored = _app._apply_dividend_payment_total_floor(
            df[["ticker", "total_divs_received"]].to_dict("records"),
            _app._dividend_payment_totals_by_ticker(conn, payment_profile_ids),
            _app._dividend_payments_before_purchase_by_ticker(conn, payment_profile_ids),
        )
        df["total_divs_received"] = [row["total_divs_received"] for row in floored]

    # Enrich category names
    try:
        cat_map_rows = conn.execute(
            "SELECT tc.ticker, c.name AS category_name "
            "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
            f"WHERE tc.profile_id IN ({placeholders})",
            profile_ids,
        ).fetchall()
        cat_map = pd.DataFrame([dict(r) for r in cat_map_rows])
        if not cat_map.empty:
            cat_map = cat_map.drop_duplicates(subset="ticker", keep="first")
            df = df.merge(cat_map, on="ticker", how="left")
        else:
            df["category_name"] = None
    except Exception:
        df["category_name"] = None

    if "classification_type" in df.columns:
        mask = df["category_name"].isna() | (df["category_name"] == "")
        df.loc[mask, "category_name"] = df.loc[mask, "classification_type"].map(
            lambda c: _app._CLASSIFICATION_NAMES.get(str(c).strip(), str(c).strip()) if pd.notna(c) else "Other"
        )
    df["category_name"] = df["category_name"].fillna("Other")
    conn.close()

    # Apply category / sub-category filter
    if cat_ids or sub_ids:
        cat_names = [c["name"] for c in categories if str(c["id"]) in cat_ids]
        df = df[df["category_name"].isin(cat_names) | df["ticker"].isin(sub_tickers)]

    if df.empty:
        return jsonify({
            "rows": [], "totals": {}, "scatter": None, "categories": categories,
            "realized": realized_rows, "realized_totals": realized_totals,
        })

    def _safe(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else f
        except (TypeError, ValueError):
            return None

    # Compute return columns
    num_cols = ["price_paid", "current_price", "quantity", "purchase_value",
                "current_value", "gain_or_loss", "total_divs_received",
                "annual_yield_on_cost", "current_annual_yield"]
    for c in num_cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    df["total_divs_received"] = df["total_divs_received"].fillna(0)
    df["gain_or_loss"] = df["gain_or_loss"].fillna(0)
    df["total_return_dollar"] = df["gain_or_loss"] + df["total_divs_received"]
    df["total_return_pct"] = (df["total_return_dollar"] / df["purchase_value"].replace(0, float("nan"))) * 100
    df["price_return_pct"] = (df["gain_or_loss"] / df["purchase_value"].replace(0, float("nan"))) * 100

    # Totals
    total_cost = _safe(df["purchase_value"].sum())
    total_curr = _safe(df["current_value"].sum())
    total_gl = _safe(df["gain_or_loss"].sum())
    total_divs = _safe(df["total_divs_received"].sum())
    total_tr = (total_gl or 0) + (total_divs or 0)
    total_tr_pct = round(total_tr / total_cost * 100, 2) if total_cost else 0

    totals = {
        "total_invested": total_cost,
        "current_value": total_curr,
        "price_gl": total_gl,
        "total_divs": total_divs,
        "total_return_dollar": total_tr,
        "total_return_pct": total_tr_pct,
    }

    # Table rows
    table_rows = []
    for _, row in df.sort_values("total_return_pct", ascending=False).iterrows():
        table_rows.append({
            "ticker": row["ticker"],
            "category_name": row.get("category_name", ""),
            "quantity": _safe(row.get("quantity")),
            "price_paid": _safe(row.get("price_paid")),
            "current_price": _safe(row.get("current_price")),
            "purchase_value": _safe(row.get("purchase_value")),
            "current_value": _safe(row.get("current_value")),
            "gain_or_loss": _safe(row.get("gain_or_loss")),
            "price_return_pct": _safe(row.get("price_return_pct")),
            "total_divs_received": _safe(row.get("total_divs_received")),
            "total_return_dollar": _safe(row.get("total_return_dollar")),
            "total_return_pct": _safe(row.get("total_return_pct")),
            "annual_yield_on_cost": _safe(row.get("annual_yield_on_cost")),
            "current_annual_yield": _safe(row.get("current_annual_yield")),
        })

    # Scatter: Total Return % vs Yield on Cost
    scatter_json = None
    try:
        sdf = df.copy()
        sdf["yield_on_cost_pct"] = sdf["annual_yield_on_cost"].fillna(0) * 100
        sdf["category_name"] = sdf["category_name"].fillna("Other")
        max_pv = float(sdf["purchase_value"].max())
        sdf["bubble_size"] = ((sdf["purchase_value"] / max_pv * 35) + 8).clip(8, 43)

        fig_scatter = go.Figure()
        for ctype, grp in sdf.groupby("category_name"):
            fig_scatter.add_trace(go.Scatter(
                x=grp["yield_on_cost_pct"].tolist(),
                y=grp["total_return_pct"].tolist(),
                mode="markers+text", name=str(ctype),
                text=grp["ticker"].tolist(), textposition="top center",
                textfont=dict(size=9),
                marker=dict(size=grp["bubble_size"].tolist(), opacity=0.8),
                hovertemplate="<b>%{text}</b><br>Total Ret: %{y:.2f}%<br>Yield on Cost: %{x:.2f}%<extra>" + str(ctype) + "</extra>",
            ))
        fig_scatter.add_hline(y=0, line_dash="dash", line_color="gray", opacity=0.5)
        fig_scatter.update_layout(
            title="Total Return % vs Annual Yield on Cost (Since Purchase)",
            template="plotly_dark", height=520,
            xaxis_title="Annual Yield on Cost (%)",
            yaxis_title="Total Return % (Since Purchase)",
            legend_title="Category",
            paper_bgcolor="#1a1f2e", plot_bgcolor="rgba(255,255,255,0.03)",
        )
        scatter_json = json.dumps(fig_scatter, cls=plotly.utils.PlotlyJSONEncoder)
    except Exception:
        pass

    return jsonify(
        rows=table_rows, totals=totals, scatter=scatter_json, categories=categories,
        realized=realized_rows, realized_totals=realized_totals,
    )


@_route("/api/total-return/distributions/<ticker>", methods=["GET"])
def total_return_distributions(ticker):
    """Itemize the payments behind one Distributions figure.

    A total nobody can take apart is a total nobody can check, and this column
    has been wrong in two directions that a single number hides: payments from
    outside the range, and the same cash counted on both an open and a closed
    leg. Return every payment the range contains for this ticker, including the
    ones deliberately left out and why, so the screen can show its work.
    """
    ticker = _app._accounting_symbol_for_ticker(ticker)
    is_agg, profile_ids = _app.get_profile_filter()
    try:
        period_range = _app._resolve_total_return_period(
            request.args.get("period", "ytd"),
            start_date=request.args.get("start_date", "").strip(),
            end_date=request.args.get("end_date", "").strip(),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    start_date = period_range["start_date"]
    end_date = period_range["end_date"]
    # Estimates are projections the refresh job writes ahead of the real
    # payment. Total Return drops them on purpose; the export does not, which
    # is its own reason a hand-checked ledger total can disagree.
    non_actual = {"refresh_estimate", "projection", "estimate", "estimated"}
    # The open-positions row counts cash paid to the accounts that still hold
    # the ticker. In Owner or an aggregate, an account that has sold out of it
    # keeps its cash with its own closed position.
    view = request.args.get("view", "").strip().lower()
    open_view = view == "open"
    row_source = request.args.get("row_source", "").strip()
    try:
        row_total = float(request.args.get("row_total", ""))
        if not math.isfinite(row_total):
            row_total = None
    except (TypeError, ValueError):
        row_total = None

    conn = _app.get_connection()
    try:
        payment_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
        if not payment_profile_ids:
            return jsonify({
                "ticker": ticker, "payments": [], "counted_total": 0,
                "excluded_total": 0, "start_date": start_date, "end_date": end_date,
                "period_label": period_range["label"],
            })
        placeholders = ",".join("?" * len(payment_profile_ids))
        names = _app._load_profile_name_map(conn, payment_profile_ids)
        holding_profile_ids = {
            int(row["profile_id"])
            for row in conn.execute(
                f"""SELECT profile_id, ticker FROM all_account_info
                    WHERE profile_id IN ({placeholders})
                      AND COALESCE(quantity, 0) > 0""",
                payment_profile_ids,
            ).fetchall()
            if _app._accounting_symbol_for_ticker(row["ticker"]) == ticker
        } if open_view else set()
        payment_columns = {
            str(column[1])
            for column in conn.execute("PRAGMA table_info(dividend_payments)").fetchall()
        }
        notes_sql = "d.notes" if "notes" in payment_columns else "NULL AS notes"
        id_order_sql = ", d.id" if "id" in payment_columns else ""
        payment_metadata_sql = _app._distribution_payment_metadata_select(conn, "d")
        rows = conn.execute(
            f"""SELECT d.payment_date, d.amount, d.source, {notes_sql}, d.profile_id,
                       {payment_metadata_sql}
                FROM dividend_payments d
                WHERE d.profile_id IN ({placeholders})
                  AND UPPER(d.ticker) = ?
                ORDER BY d.payment_date{id_order_sql}""",
            [*payment_profile_ids, ticker],
        ).fetchall()
    finally:
        conn.close()

    detail = _total_return_charts(ticker, detail_open_only=open_view) if view != "realized" else None
    replays = detail["results"] if isinstance(detail, dict) else []
    resolved_dates = {}
    market_distributions = {}
    if replays:
        start_date = detail["period"]["start_date"]
        end_date = detail["period"]["end_date"]
    for replay in replays:
        resolved_dates.update(replay["resolved_payment_dates"])
        for event in replay["market_distribution_details"]:
            day = event["ex_date"]
            market_distributions[day] = market_distributions.get(day, 0.0) + event["amount"]

    payments = []
    counted_total = 0.0
    excluded_total = 0.0
    for raw in rows:
        row = dict(raw)
        day = str(row.get("payment_date") or "")[:10]
        position = (row.get("profile_id"), ticker)
        ex_date = (
            str(row.get("ex_date") or "")[:10]
            or resolved_dates.get((position, _app._portfolio_event_date(day)))
        )
        performance_day = ex_date or day
        source = str(row.get("source") or "").strip()
        try:
            amount = float(row.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if start_date and performance_day < start_date:
            reason = f"performance date before {start_date}"
        elif end_date and performance_day > end_date:
            reason = f"performance date after {end_date}"
        elif source.lower() in non_actual:
            reason = f"estimated payment ({source}), not a recorded one"
        elif open_view and int(row.get("profile_id") or 0) not in holding_profile_ids:
            account = names.get(int(row.get("profile_id") or 0)) or "an account"
            reason = f"paid to {account}, which no longer holds {ticker}"
        else:
            reason = None
        if reason is None:
            counted_total += amount
        else:
            excluded_total += amount
        payments.append({
            "payment_date": day,
            "ex_date": ex_date,
            "performance_date": performance_day,
            "amount": round(amount, 4),
            "source": source,
            "account": names.get(int(row.get("profile_id") or 0)),
            "notes": row.get("notes") or "",
            "counted": reason is None,
            "excluded_reason": reason,
        })

    recorded_counted_total = counted_total
    estimated_total = sum(market_distributions.values())
    counted_total += estimated_total
    for day, amount in sorted(market_distributions.items()):
        payments.append({
            "payment_date": None,
            "ex_date": day,
            "performance_date": day,
            "amount": round(amount, 4),
            "source": "Yahoo market history estimate",
            "account": None,
            "notes": "Distribution on shares held at the ex-date.",
            "counted": True,
            "estimated": True,
            "excluded_reason": None,
        })
    # Keep the aggregate estimate for older callers that send a row value.
    if not market_distributions and row_total is not None and "yahoo" in row_source.lower():
        estimate = row_total - recorded_counted_total
        if estimate > 0.00005:
            estimated_total = estimate
            counted_total += estimate
            payments.append({
                "payment_date": None,
                "ex_date": None,
                "performance_date": None,
                "amount": round(estimate, 4),
                "source": "Yahoo market history estimate",
                "account": None,
                "notes": (
                    "Aggregate fallback for the portion of this row not covered "
                    "by recorded broker payments."
                ),
                "counted": True,
                "estimated": True,
                "excluded_reason": None,
            })

    return jsonify({
        "ticker": ticker,
        "payments": payments,
        "counted_total": round(counted_total, 4),
        "recorded_counted_total": round(recorded_counted_total, 4),
        "estimated_total": round(estimated_total, 4),
        "excluded_total": round(excluded_total, 4),
        "row_total": round(row_total, 4) if row_total is not None else None,
        "row_source": row_source or None,
        "start_date": start_date,
        "end_date": end_date,
        "period_label": period_range["label"],
    })


@_route("/api/total-return/charts", methods=["GET"])
def total_return_charts():
    return _total_return_charts()


def _total_return_charts(distribution_ticker=None, detail_open_only=True):
    """Period-aware holding and portfolio performance for the dashboard."""
    import math, json, warnings, traceback
    import plotly.graph_objects as go
    import plotly.utils
    warnings.filterwarnings("ignore")

    period = request.args.get("period", "ytd" if distribution_ticker else "1y")
    custom_start = request.args.get("start_date", "").strip()
    custom_end = request.args.get("end_date", "").strip()
    compare = request.args.get("compare", "").strip()

    _, profile_ids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(profile_ids))
    cat_param = request.args.get("category", "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))
    conn = _app.get_connection()
    sub_tickers = _app._subcategory_ticker_set(conn, profile_ids, sub_ids)
    # Holdings and transactions must share one scope so their position keys
    # match; the category tables below stay on the caller's own scope.
    position_profile_ids = _app._tracker_position_profile_ids(conn, profile_ids)
    position_placeholders = ",".join("?" * len(position_profile_ids))

    rows = conn.execute(
        f"""SELECT ticker, profile_id, description, classification_type,
                   purchase_value, current_value, quantity, purchase_date, import_date
            FROM all_account_info
            WHERE COALESCE(quantity, 0) > 0
              AND profile_id IN ({position_placeholders})
            ORDER BY ticker""",
        position_profile_ids,
    ).fetchall()
    holding_records = [dict(row) for row in rows]
    df = pd.DataFrame(holding_records, columns=(
        "ticker", "profile_id", "description", "classification_type", "purchase_value",
        "current_value", "quantity", "purchase_date", "import_date",
    ))

    if df.empty and not distribution_ticker:
        conn.close()
        return jsonify({"error": "No portfolio data"}), 404

    df["purchase_value"] = pd.to_numeric(df["purchase_value"], errors="coerce").fillna(0)
    df = (
        df.groupby("ticker", as_index=False)
        .agg({
            "description": "first",
            "classification_type": "first",
            "purchase_value": "sum",
        })
    )

    # Enrich with category names and filter
    try:
        cat_map_rows = conn.execute(
            "SELECT tc.ticker, c.name AS category_name "
            "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
            f"WHERE tc.profile_id IN ({placeholders})",
            profile_ids,
        ).fetchall()
        cat_map = pd.DataFrame([dict(r) for r in cat_map_rows])
        if not cat_map.empty:
            # A ticker may belong to multiple categories; keep one row per ticker
            # so the merge doesn't duplicate holdings.
            cat_map = cat_map.drop_duplicates(subset="ticker", keep="first")
            df = df.merge(cat_map, on="ticker", how="left")
        else:
            df["category_name"] = None
    except Exception:
        df["category_name"] = None

    if "classification_type" in df.columns:
        mask = df["category_name"].isna() | (df["category_name"] == "")
        df.loc[mask, "category_name"] = df.loc[mask, "classification_type"].map(
            lambda c: _app._CLASSIFICATION_NAMES.get(str(c).strip(), str(c).strip()) if pd.notna(c) else "Other"
        )
    df["category_name"] = df["category_name"].fillna("Other")

    cats = conn.execute(
        f"""SELECT id, name FROM categories
            WHERE profile_id IN ({placeholders})
            ORDER BY sort_order, name""",
        profile_ids,
    ).fetchall()

    if cat_ids or sub_ids:
        cat_names = [c["name"] for c in cats if str(c["id"]) in cat_ids]
        df = df[df["category_name"].isin(cat_names) | df["ticker"].isin(sub_tickers)]

    if df.empty and not distribution_ticker:
        conn.close()
        return jsonify({"error": "No holdings in selected categories"}), 404

    allowed_tickers = set(df["ticker"].astype(str).str.upper())
    allowed_accounting_tickers = {
        _app._accounting_symbol_for_ticker(ticker) for ticker in allowed_tickers
    }
    filtered_holding_records = [
        row for row in holding_records
        if str(row.get("ticker") or "").strip().upper() in allowed_tickers
    ]
    transaction_rows = conn.execute(
        f"""SELECT ticker, profile_id, transaction_type, transaction_date,
                   shares, price_per_share, fees, notes
            FROM transactions
            WHERE profile_id IN ({position_placeholders})
              AND transaction_date IS NOT NULL
            ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
        position_profile_ids,
    ).fetchall()
    payment_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
    payment_placeholders = ",".join("?" * len(payment_profile_ids))
    payment_metadata_sql = _app._distribution_payment_metadata_select(conn)
    payment_rows = conn.execute(
        f"""SELECT ticker, profile_id, payment_date, amount, source,
                   {payment_metadata_sql}
            FROM dividend_payments
            WHERE profile_id IN ({payment_placeholders})
              AND payment_date IS NOT NULL""",
        payment_profile_ids,
    ).fetchall()
    conn.close()

    normalized_transaction_records = []
    for raw_row in transaction_rows:
        row = dict(raw_row)
        row["ticker"] = _app._accounting_symbol_for_ticker(row.get("ticker"))
        row["position_key"] = (row.get("profile_id"), row["ticker"])
        normalized_transaction_records.append(row)
    historical_transaction_records = [
        row for row in normalized_transaction_records
        if not (cat_ids or sub_ids) or row["ticker"] in allowed_accounting_tickers
    ]
    inception_date = _app._portfolio_inception_date(
        filtered_holding_records,
        historical_transaction_records,
    )
    try:
        period_range = _app._resolve_total_return_period(
            period,
            start_date=custom_start,
            end_date=custom_end,
            inception_date=inception_date,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    period_label = period_range["label"]

    db_signature = tuple(
        os.path.getmtime(path) if os.path.exists(path) else None
        for path in (_app.DB_PATH, f"{_app.DB_PATH}-wal")
    )
    cache_key = (
        tuple(profile_ids),
        period_range["key"],
        period_range["start_date"],
        period_range["end_date"],
        compare,
        tuple(cat_ids),
        tuple(sub_ids),
        db_signature,
    )
    cached_payload = None if distribution_ticker else _app._cache_get(
        _app._TOTAL_RETURN_DASHBOARD_CACHE,
        cache_key,
        _app._TOTAL_RETURN_DASHBOARD_TTL_SEC,
    )
    if cached_payload is not None:
        return jsonify(cached_payload)

    portfolio_transactions = []
    portfolio_holdings = []
    portfolio_symbols = []
    filter_is_active = bool(cat_ids or sub_ids)
    # Keyed by position, (account, ticker), like the replay itself. Whether
    # broker payments or Yahoo market history supplies a position's cash is
    # settled account by account. Deciding it once per ticker let one account's
    # payment history switch the fallback off for another account that had none
    # (Owner showed MO at $0.00 against $291.64 in the account holding it), and
    # put cash paid to an account that had since sold out on the row for shares
    # still open somewhere else.
    payment_policy = _app._distribution_payment_policy(
        payment_rows,
        period_range,
        allowed_tickers=(allowed_accounting_tickers if filter_is_active else None),
    )
    payment_covered_positions = payment_policy["covered_positions"]
    payment_fully_covered_positions = payment_policy["fully_covered_positions"]
    payment_coverage = payment_policy["coverage_by_position"]
    payment_events = payment_policy["replay_events"]
    payment_sources = set(payment_policy["sources"])

    for raw_row in historical_transaction_records:
        row = dict(raw_row)
        raw_ticker = str(row.get("ticker") or "").strip().upper()
        accounting_ticker = _app._accounting_symbol_for_ticker(raw_ticker)
        market_symbol = _app._yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
        row["ticker"] = accounting_ticker
        row["market_symbol"] = market_symbol
        row["position_key"] = (row.get("profile_id"), accounting_ticker)
        portfolio_transactions.append(row)
        if market_symbol:
            portfolio_symbols.append(market_symbol)

    for raw_row in filtered_holding_records:
        row = dict(raw_row)
        raw_ticker = str(row.get("ticker") or "").strip().upper()
        accounting_ticker = _app._accounting_symbol_for_ticker(raw_ticker)
        market_symbol = _app._yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
        row["ticker"] = accounting_ticker
        row["market_symbol"] = market_symbol
        row["position_key"] = (row.get("profile_id"), accounting_ticker)
        portfolio_holdings.append(row)
        if market_symbol:
            portfolio_symbols.append(market_symbol)

    open_portfolio_transactions = _app._transactions_for_current_positions(
        portfolio_transactions,
        portfolio_holdings,
    )

    try:
        tickers_list = df["ticker"].astype(str).str.upper().tolist()
        compare_tickers = [t.strip().upper() for t in compare.replace(",", " ").split() if t.strip()] if compare else []
        extra = list(dict.fromkeys(["SPY"] + compare_tickers))
        all_dl = list(dict.fromkeys(portfolio_symbols + [
            _app._yahoo_symbol_for_ticker(ticker) or ticker for ticker in tickers_list
        ] + extra))

        if distribution_ticker:
            detail_symbol = _app._yahoo_symbol_for_ticker(distribution_ticker) or distribution_ticker
            if detail_symbol not in all_dl:
                all_dl.append(detail_symbol)
        raw, distribution_match_history = _app._tracker_market_window(
            _app._total_return_market_download, all_dl, period_range, payment_events,
        )

        if raw.empty or "Close" not in (raw.columns.get_level_values(0) if isinstance(raw.columns, pd.MultiIndex) else raw.columns):
            return jsonify({"error": "No price data from Yahoo Finance"}), 500

        if isinstance(raw.columns, pd.MultiIndex):
            close = raw["Close"]
            adjusted_close = raw["Adj Close"] if "Adj Close" in raw.columns.get_level_values(0) else None
            dividends = raw["Dividends"].fillna(0) if "Dividends" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
            capital_gains = raw["Capital Gains"].fillna(0) if "Capital Gains" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
            stock_splits = raw["Stock Splits"].fillna(0) if "Stock Splits" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
        else:
            close = raw[["Close"]]
            close.columns = [all_dl[0]]
            adjusted_close = raw[["Adj Close"]] if "Adj Close" in raw.columns else None
            if adjusted_close is not None:
                adjusted_close.columns = [all_dl[0]]
            dividends = raw[["Dividends"]].fillna(0) if "Dividends" in raw.columns else pd.DataFrame(0, index=close.index, columns=[all_dl[0]])
            dividends.columns = [all_dl[0]]
            capital_gains = raw[["Capital Gains"]].fillna(0) if "Capital Gains" in raw.columns else pd.DataFrame(0, index=close.index, columns=[all_dl[0]])
            capital_gains.columns = [all_dl[0]]
            stock_splits = raw[["Stock Splits"]].fillna(0) if "Stock Splits" in raw.columns else pd.DataFrame(0, index=close.index, columns=[all_dl[0]])
            stock_splits.columns = [all_dl[0]]

        stock_splits = _app._stock_split_history_for_period(
            all_dl,
            stock_splits,
            period_range,
            inception_date,
        )

        historical_transactions_by_ticker = {}
        open_transactions_by_ticker = {}
        holdings_by_ticker = {}
        for row in portfolio_transactions:
            historical_transactions_by_ticker.setdefault(row.get("ticker"), []).append(row)
        for row in open_portfolio_transactions:
            open_transactions_by_ticker.setdefault(row.get("ticker"), []).append(row)
        for row in portfolio_holdings:
            holdings_by_ticker.setdefault(row.get("ticker"), []).append(row)

        # The open set is what the rows and the open-lots footer cover; the
        # historical set adds positions closed somewhere in the replayed ledger.
        open_positions_by_ticker = {}
        historical_positions_by_ticker = {}
        for row in portfolio_holdings:
            open_positions_by_ticker.setdefault(row.get("ticker"), set()).add(row["position_key"])
        for row in portfolio_transactions:
            historical_positions_by_ticker.setdefault(row.get("ticker"), set()).add(row["position_key"])
        for ticker, positions in open_positions_by_ticker.items():
            historical_positions_by_ticker.setdefault(ticker, set()).update(positions)

        ticker_result_cache = {}

        def ticker_result_for(ticker, open_only=True, positions=None):
            cache_key = (
                ticker, open_only,
                frozenset(positions) if positions is not None else None,
            )
            if cache_key in ticker_result_cache:
                return ticker_result_cache[cache_key]
            accounting_ticker = _app._accounting_symbol_for_ticker(ticker)
            market_symbol = _app._yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
            if market_symbol not in close.columns:
                ticker_result_cache[cache_key] = None
                return None
            transactions = (
                open_transactions_by_ticker
                if open_only
                else historical_transactions_by_ticker
            )
            ticker_transactions = transactions.get(accounting_ticker, [])
            ticker_holdings = holdings_by_ticker.get(accounting_ticker, [])
            if positions is not None:
                ticker_transactions = [
                    row for row in ticker_transactions if row["position_key"] in positions
                ]
                ticker_holdings = [
                    row for row in ticker_holdings if row["position_key"] in positions
                ]
            result = _app._build_transaction_aware_portfolio_series(
                close[[market_symbol]],
                adjusted_close[[market_symbol]] if adjusted_close is not None and market_symbol in adjusted_close.columns else None,
                dividends[[market_symbol]] if market_symbol in dividends.columns else None,
                capital_gains[[market_symbol]] if market_symbol in capital_gains.columns else None,
                ticker_transactions,
                ticker_holdings,
                stock_splits=(
                    stock_splits[[market_symbol]]
                    if market_symbol in stock_splits.columns
                    else None
                ),
                actual_distribution_events=payment_events,
                actual_distribution_covered_positions=payment_covered_positions,
                actual_distribution_coverage=payment_coverage,
                distribution_match_history=distribution_match_history,
                distribution_period=period_range,
                include_distribution_details=bool(distribution_ticker),
            )
            ticker_result_cache[cache_key] = result
            return result

        if distribution_ticker:
            opened = open_positions_by_ticker.get(distribution_ticker, set())
            closed = historical_positions_by_ticker.get(distribution_ticker, set()) - opened
            results = [ticker_result_for(distribution_ticker)] if opened else []
            if not detail_open_only and closed:
                results.append(ticker_result_for(distribution_ticker, open_only=False, positions=closed))
            return {
                "results": [result for result in results if result is not None],
                "period": period_range,
            }

        def position_distributions(ticker, positions, open_only):
            """Period distributions for some of one ticker's positions.

            Returns (dollars, used broker history, used the Yahoo fallback).
            The replay pairs recorded cash with ex-date actions and uses Yahoo
            for market distributions the broker has yet to report.
            """
            ticker_result = ticker_result_for(
                ticker,
                open_only=open_only,
                positions=positions if positions else None,
            )
            ticker_result = ticker_result or {}
            total = float(ticker_result.get("distribution_dollar") or 0)
            used_broker = bool(positions & payment_covered_positions)
            used_fallback = (
                not positions or bool(positions - payment_fully_covered_positions)
                or ticker_result.get("used_yahoo_in_broker_coverage", False)
            )
            return total, used_broker, used_fallback

        performance_rows = []
        for ticker in tickers_list:
            ticker_result = ticker_result_for(ticker)
            if ticker_result is None:
                continue
            metrics = _app._portfolio_period_metrics(ticker_result)
            if metrics is None:
                continue
            accounting_ticker = _app._accounting_symbol_for_ticker(ticker)
            open_positions = open_positions_by_ticker.get(accounting_ticker, set())
            if len(open_positions) > 1:
                # An account's own row starts on the first day that account
                # held the ticker in the range. One replay of the accounts
                # together starts on the earliest of those days and treats the
                # others' first purchases as money added later, so Start Value
                # came out below the accounts added up (CHPY: $18,311 against
                # $25,053 across four accounts). Start each account on its own.
                position_starts = []
                for position in open_positions:
                    position_result = ticker_result_for(ticker, positions={position})
                    position_metrics = (
                        _app._portfolio_period_metrics(position_result)
                        if position_result is not None
                        else None
                    )
                    if position_metrics and position_metrics.get("start_value") is not None:
                        position_starts.append(position_metrics["start_value"])
                if position_starts:
                    metrics["start_value"] = round(sum(position_starts), 4)
            distribution, broker_history, yahoo_fallback = position_distributions(
                accounting_ticker, open_positions, open_only=True,
            )
            if broker_history:
                metrics["distribution_dollar"] = round(distribution, 4)
                metrics["distribution_source"] = "Broker payment history" + (
                    " with Yahoo ex-date distributions"
                    if yahoo_fallback else ""
                )
            else:
                metrics["distribution_source"] = "Yahoo market history"
            # The by-ticker table also counts distributions earned in accounts
            # that no longer hold this ticker.
            closed_positions = (
                historical_positions_by_ticker.get(accounting_ticker, set())
                - open_positions
            )
            closed_distribution = position_distributions(
                accounting_ticker, closed_positions, open_only=False,
            )[0] if closed_positions else 0.0
            metrics["closed_account_distribution_dollar"] = round(closed_distribution, 4)
            metrics["total_return_dollar"] = round(
                float(metrics.get("price_return_dollar") or 0)
                + float(metrics.get("distribution_dollar") or 0),
                4,
            )
            source_row = df[df["ticker"].astype(str).str.upper() == ticker].iloc[0]
            metrics.update({
                "ticker": ticker,
                "description": source_row.get("description"),
                "category_name": source_row.get("category_name") or "Other",
            })
            performance_rows.append(metrics)

        ret_df = pd.DataFrame(performance_rows)
        if not ret_df.empty:
            ret_df["period_return"] = pd.to_numeric(ret_df["total_return_pct"], errors="coerce")
            ret_df = ret_df[ret_df["period_return"].notna()].sort_values("period_return", ascending=True)

        if ret_df.empty:
            return jsonify({"error": f"No return data for period: {period_label}"}), 404

        portfolio_result = _app._build_transaction_aware_portfolio_series(
            close,
            adjusted_close,
            dividends,
            capital_gains,
            portfolio_transactions,
            portfolio_holdings,
            stock_splits=stock_splits,
            actual_distribution_events=payment_events,
            actual_distribution_covered_positions=payment_covered_positions,
            actual_distribution_coverage=payment_coverage,
            distribution_match_history=distribution_match_history,
            distribution_period=period_range,
        )
        open_position_result = _app._build_transaction_aware_portfolio_series(
            close,
            adjusted_close,
            dividends,
            capital_gains,
            open_portfolio_transactions,
            portfolio_holdings,
            stock_splits=stock_splits,
            actual_distribution_events=payment_events,
            actual_distribution_covered_positions=payment_covered_positions,
            actual_distribution_coverage=payment_coverage,
            distribution_match_history=distribution_match_history,
            distribution_period=period_range,
        )
        portfolio_metrics = _app._portfolio_period_metrics(portfolio_result)
        open_position_metrics = _app._portfolio_period_metrics(open_position_result)

        def apply_distribution_metrics(
            metrics, positions_by_ticker, open_only, sum_ticker_replays=True,
        ):
            if metrics is None:
                return
            distribution_total = 0.0
            yahoo_fallback_tickers = 0
            for ticker, positions in positions_by_ticker.items():
                distribution, _, yahoo_fallback = position_distributions(
                    ticker, positions, open_only,
                )
                distribution_total += distribution
                if yahoo_fallback:
                    yahoo_fallback_tickers += 1
            if sum_ticker_replays:
                metrics["distribution_dollar"] = round(distribution_total, 4)
                metrics["total_return_dollar"] = round(
                    float(metrics.get("price_return_dollar") or 0)
                    + distribution_total,
                    4,
                )
            metrics["distribution_source"] = (
                "Broker payment history"
                + (f" with Yahoo fallback for {yahoo_fallback_tickers} ticker"
                   f"{'' if yahoo_fallback_tickers == 1 else 's'}"
                   if yahoo_fallback_tickers else "")
                if payment_covered_positions
                else "Yahoo market history"
            )

        # The all-positions card keeps the whole-portfolio replay's own dollars,
        # the figure Growth shows. Adding up one replay per ticker left out
        # recorded cash on a closed position that could no longer be priced,
        # which has no replay of its own: Owner's year-to-date card read
        # $357.74 below Growth, exactly what three delisted tickers had paid.
        # The open-lots footer still adds up the rows above it.
        apply_distribution_metrics(
            portfolio_metrics,
            historical_positions_by_ticker,
            open_only=False,
            sum_ticker_replays=False,
        )
        apply_distribution_metrics(
            open_position_metrics,
            open_positions_by_ticker,
            open_only=True,
        )
        if portfolio_metrics is not None:
            portfolio_metrics["payment_sources"] = sorted(payment_sources)
            # End Value here is the charted positions alone — this page leaves
            # cash out on purpose, because a cash balance is not a return.
            # End Value is priced from a Yahoo series fetched for this request.
            # When the range ends today that last point is the live price, not a
            # settled close, so stamp when it was read: it is the other half of
            # why this screen and Gains & Losses disagree intraday.
            portfolio_metrics["priced_at"] = (
                raw.attrs.get("market_snapshot_at")
                or datetime.datetime.now().isoformat(timespec="seconds")
            )
            # position_profile_ids, not profile_ids: Owner's own refresh marker
            # can be months old while the source accounts that actually hold the
            # shares refreshed minutes ago.
            portfolio_metrics["prices_saved_at"] = _app._saved_price_timestamp(position_profile_ids)
            portfolio_metrics["account_reconciliation"] = _app._account_value_reconciliation(
                _app._request_aggregate_id() is not None,
                profile_ids,
                position_profile_ids,
                end_value=portfolio_metrics.get("end_value"),
                cash_included=False,
                filtered=filter_is_active,
                ends_today=(
                    not period_range["end_date"]
                    or period_range["end_date"] >= datetime.date.today().isoformat()
                ),
            )

        spy_ret = None
        spy_actual_start = None
        spy_actual_end = None
        market_total = adjusted_close if adjusted_close is not None else close
        if "SPY" in market_total.columns:
            spy_series = pd.to_numeric(market_total["SPY"], errors="coerce").dropna()
            if len(spy_series) >= 2 and float(spy_series.iloc[0]) != 0:
                spy_ret = round((float(spy_series.iloc[-1]) / float(spy_series.iloc[0]) - 1) * 100, 8)
                spy_actual_start = pd.Timestamp(spy_series.index[0]).date().isoformat()
                spy_actual_end = pd.Timestamp(spy_series.index[-1]).date().isoformat()

        colors = ["#4dff91" if v >= 0 else "#ff6b6b" for v in ret_df["period_return"]]
        displayed_returns = ret_df["period_return"].round(2)
        fig_bar = go.Figure(go.Bar(
            x=displayed_returns, y=ret_df["ticker"], orientation="h",
            marker_color=colors,
            text=displayed_returns.apply(lambda v: f"{v:+.2f}%"),
            textposition="outside",
            customdata=ret_df[["actual_start_date", "actual_end_date"]].values.tolist(),
            # The hover reuses the signed bar label: a "%{x:+.2f}" hover format
            # prints the raw float in Plotly 3 (it rewrites it to "~+.2f",
            # which d3 rejects).
            hovertemplate="<b>%{y}</b><br>Total Return: %{text}<br>Held-period range: %{customdata[0]} to %{customdata[1]}<extra></extra>",
        ))
        if spy_ret is not None:
            fig_bar.add_vline(x=spy_ret, line_dash="dash", line_color="#FFD700",
                              annotation_text=f"SPY: {spy_ret:+.2f}%", annotation_position="top")
        fig_bar.update_layout(
            title=f"Holding Total Return % - {period_label} (transaction-aware)",
            template="plotly_dark", xaxis_title="Total Return (%)", yaxis_title="",
            height=max(500, len(ret_df) * 20),
            margin=dict(l=70, r=80, t=60, b=50),
            paper_bgcolor="#1a1f2e", plot_bgcolor="rgba(255,255,255,0.03)",
        )

        # Keep the historical figure in the response for API compatibility.
        norm = _app._normalize_prices_to_100(market_total)
        dates = [str(d)[:10] for d in norm.index]
        portfolio_series = None
        portfolio_valid_indexes = [
            index
            for index, value in enumerate(portfolio_result.get("price") or [])
            if value is not None
        ]
        if portfolio_valid_indexes:
            portfolio_first_index = portfolio_valid_indexes[0]
            portfolio_last_index = portfolio_valid_indexes[-1]
            portfolio_series = {
                "dates": dates[portfolio_first_index:portfolio_last_index + 1],
                "price": portfolio_result["price"][portfolio_first_index:portfolio_last_index + 1],
                "pricediv": portfolio_result["pricediv"][portfolio_first_index:portfolio_last_index + 1],
                "total": portfolio_result["total"][portfolio_first_index:portfolio_last_index + 1],
            }
        top5 = set(ret_df.nlargest(5, "period_return")["ticker"].tolist())
        bot5 = set(ret_df.nsmallest(5, "period_return")["ticker"].tolist())
        default_visible = top5 | bot5

        fig_hist = go.Figure()

        for etk in extra:
            if etk not in norm.columns:
                continue
            is_spy = etk == "SPY"
            fig_hist.add_trace(go.Scatter(
                x=dates, y=norm[etk].tolist(),
                name=f"{etk} (Benchmark)" if is_spy else etk,
                line=dict(color="#FFD700" if is_spy else None, width=3 if is_spy else 2, dash="dash" if is_spy else None),
                visible=True,
            ))

        for tkr in tickers_list:
            market_symbol = _app._yahoo_symbol_for_ticker(tkr) or tkr
            if tkr in extra or market_symbol not in norm.columns:
                continue
            vals = norm[market_symbol].tolist()
            desc_vals = df.loc[df["ticker"] == tkr, "description"].values
            hover_name = desc_vals[0][:35] if len(desc_vals) and pd.notna(desc_vals[0]) else tkr
            visible = True if tkr in default_visible else "legendonly"
            fig_hist.add_trace(go.Scatter(
                x=dates, y=vals, name=tkr, visible=visible,
                hovertemplate=f"<b>{tkr}</b> - {hover_name}<br>Normalized: %{{y:.2f}}<br>Date: %{{x}}<extra></extra>",
                line=dict(width=1.5),
            ))

        fig_hist.update_layout(
            title=f"Price Performance - {period_label} (normalized to 100, dividend-adjusted)",
            template="plotly_dark", xaxis_title="Date",
            yaxis_title="Normalized Price (100 = start)", height=550,
            legend=dict(orientation="v", x=1.01, y=1, font=dict(size=10)),
            hovermode="x unified",
            paper_bgcolor="#1a1f2e", plot_bgcolor="rgba(255,255,255,0.03)",
        )

        def _clean_val(v):
            if v is None:
                return None
            try:
                if math.isnan(v) or math.isinf(v):
                    return None
            except (TypeError, ValueError):
                pass
            return v

        payload = {
            "bar": json.loads(json.dumps(fig_bar, cls=plotly.utils.PlotlyJSONEncoder)),
            "history": json.loads(json.dumps(fig_hist, cls=plotly.utils.PlotlyJSONEncoder)),
            "spy_ret": _clean_val(spy_ret),
            "spy_actual_start_date": spy_actual_start,
            "spy_actual_end_date": spy_actual_end,
            "portfolio_metrics": portfolio_metrics,
            "open_position_metrics": open_position_metrics,
            "portfolio_series": portfolio_series,
            "performance_rows": performance_rows,
            "period_key": period_range["key"],
            "period_label": period_label,
            "requested_start_date": period_range["start_date"],
            "requested_end_date": period_range["end_date"],
            "actual_start_date": portfolio_metrics.get("actual_start_date") if portfolio_metrics else None,
            "actual_end_date": portfolio_metrics.get("actual_end_date") if portfolio_metrics else None,
        }
        _app._cache_set(_app._TOTAL_RETURN_DASHBOARD_CACHE, cache_key, payload)
        return jsonify(payload)

    except Exception as e:
        return jsonify({"error": str(e), "detail": traceback.format_exc(limit=3)}), 500


@_route("/api/total-return/compare", methods=["GET"])
def total_return_compare():
    """Comparison chart for selected tickers and an optional whole portfolio."""
    import math, warnings
    import yfinance as yf
    warnings.filterwarnings("ignore")

    tickers_param = request.args.get("tickers", "").strip()
    extra_param = request.args.get("extra", "").strip()
    period = request.args.get("period", "1y")
    custom_start = request.args.get("start_date", "").strip()
    custom_end = request.args.get("end_date", "").strip()
    include_portfolio = str(request.args.get("portfolio", "")).strip().lower() in {
        "1", "true", "yes", "on",
    }

    selected = [t.strip().upper() for t in tickers_param.replace(",", " ").split() if t.strip()]
    extras = [t.strip().upper() for t in extra_param.replace(",", " ").split() if t.strip()]
    all_tickers = list(dict.fromkeys(selected + extras))  # dedupe, preserve order
    selected_set = set(selected)
    selected_accounting_set = {
        _app._accounting_symbol_for_ticker(ticker) for ticker in selected_set
    }

    if not all_tickers and not include_portfolio:
        return jsonify({"error": "No tickers selected"}), 400

    portfolio_transactions = []
    portfolio_holdings = []
    portfolio_symbols = []
    profile_ids = []

    if include_portfolio or selected:
        _, profile_ids = _app.get_profile_filter()
        placeholders = ",".join("?" * len(profile_ids))
        conn = _app.get_connection()
        transaction_rows = conn.execute(
            f"""SELECT ticker, profile_id, transaction_type, transaction_date,
                       shares, price_per_share, fees, notes
                FROM transactions
                WHERE profile_id IN ({placeholders})
                  AND transaction_date IS NOT NULL
                ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
            profile_ids,
        ).fetchall()
        holding_rows = conn.execute(
            f"""SELECT ticker, profile_id, quantity, purchase_date, import_date
                FROM all_account_info
                WHERE profile_id IN ({placeholders})
                  AND COALESCE(quantity, 0) > 0""",
            profile_ids,
        ).fetchall()
        conn.close()

        for raw_row in transaction_rows:
            row = dict(raw_row)
            raw_ticker = str(row.get("ticker") or "").strip().upper()
            accounting_ticker = _app._accounting_symbol_for_ticker(raw_ticker)
            if not include_portfolio and accounting_ticker not in selected_accounting_set:
                continue
            market_symbol = _app._yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
            row["ticker"] = accounting_ticker
            row["market_symbol"] = market_symbol
            row["position_key"] = (row.get("profile_id"), accounting_ticker)
            portfolio_transactions.append(row)
            if market_symbol:
                portfolio_symbols.append(market_symbol)

        for raw_row in holding_rows:
            row = dict(raw_row)
            raw_ticker = str(row.get("ticker") or "").strip().upper()
            accounting_ticker = _app._accounting_symbol_for_ticker(raw_ticker)
            if not include_portfolio and accounting_ticker not in selected_accounting_set:
                continue
            market_symbol = _app._yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
            row["ticker"] = accounting_ticker
            row["market_symbol"] = market_symbol
            row["position_key"] = (row.get("profile_id"), accounting_ticker)
            portfolio_holdings.append(row)
            if market_symbol:
                portfolio_symbols.append(market_symbol)

    inception_date = _app._portfolio_inception_date(
        portfolio_holdings,
        portfolio_transactions,
    ) if (include_portfolio or selected) else None
    try:
        period_range = _app._resolve_total_return_period(
            period,
            start_date=custom_start,
            end_date=custom_end,
            inception_date=inception_date,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    yf_kwargs = period_range["yf_kwargs"]
    period_label = period_range["label"]

    db_signature = tuple(
        os.path.getmtime(path) if os.path.exists(path) else None
        for path in (_app.DB_PATH, f"{_app.DB_PATH}-wal")
    )
    cache_key = (
        tuple(profile_ids),
        period_range["key"],
        period_range["start_date"],
        period_range["end_date"],
        include_portfolio,
        tuple(all_tickers),
        db_signature,
    )
    cached_payload = _app._cache_get(
        _app._TOTAL_RETURN_COMPARISON_CACHE,
        cache_key,
        _app._TOTAL_RETURN_COMPARISON_TTL_SEC,
    )
    if cached_payload is not None:
        return jsonify(cached_payload)

    market_symbol_by_ticker = {
        ticker: (_app._yahoo_symbol_for_ticker(ticker) or ticker)
        for ticker in all_tickers
    }
    download_tickers = list(dict.fromkeys(
        list(market_symbol_by_ticker.values()) + portfolio_symbols
    ))
    if not download_tickers:
        return jsonify({"error": "No portfolio securities with market symbols were found"}), 404

    try:
        raw = _app._total_return_market_download(
            " ".join(download_tickers), **yf_kwargs,
            auto_adjust=False, actions=True, progress=False,
        )
        if raw.empty:
            return jsonify({"error": "No data from Yahoo Finance"}), 500

        if isinstance(raw.columns, pd.MultiIndex):
            close = raw["Close"]
            adj_close = raw["Adj Close"] if "Adj Close" in raw.columns.get_level_values(0) else None
            divs = raw["Dividends"].fillna(0) if "Dividends" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
            cap_gains = raw["Capital Gains"].fillna(0) if "Capital Gains" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
            stock_splits = raw["Stock Splits"].fillna(0) if "Stock Splits" in raw.columns.get_level_values(0) else pd.DataFrame(0, index=close.index, columns=close.columns)
        else:
            close = raw[["Close"]]
            close.columns = [download_tickers[0]]
            adj_close = raw[["Adj Close"]] if "Adj Close" in raw.columns else None
            if adj_close is not None:
                adj_close.columns = [download_tickers[0]]
            divs = raw[["Dividends"]].fillna(0) if "Dividends" in raw.columns else pd.DataFrame(0, index=close.index, columns=[download_tickers[0]])
            divs.columns = [download_tickers[0]]
            cap_gains = raw[["Capital Gains"]].fillna(0) if "Capital Gains" in raw.columns else pd.DataFrame(0, index=close.index, columns=[download_tickers[0]])
            cap_gains.columns = [download_tickers[0]]
            stock_splits = raw[["Stock Splits"]].fillna(0) if "Stock Splits" in raw.columns else pd.DataFrame(0, index=close.index, columns=[download_tickers[0]])
            stock_splits.columns = [download_tickers[0]]

        stock_splits = _app._stock_split_history_for_period(
            download_tickers,
            stock_splits,
            period_range,
            inception_date,
        )

        dates = [d.strftime("%Y-%m-%d") for d in close.index]

        def _clean(v):
            if v is None:
                return None
            try:
                f = float(v)
                return None if (math.isnan(f) or math.isinf(f)) else round(f, 2)
            except (TypeError, ValueError):
                return None

        price_series = {}
        pricediv_series = {}
        total_series = {}

        transactions_by_ticker = {}
        holdings_by_ticker = {}
        for row in portfolio_transactions:
            transactions_by_ticker.setdefault(row.get("ticker"), []).append(row)
        for row in portfolio_holdings:
            holdings_by_ticker.setdefault(row.get("ticker"), []).append(row)

        for t in all_tickers:
            market_symbol = market_symbol_by_ticker.get(t, t)
            accounting_ticker = _app._accounting_symbol_for_ticker(t)
            if market_symbol not in close.columns:
                continue
            if t in selected_set and (
                transactions_by_ticker.get(accounting_ticker)
                or holdings_by_ticker.get(accounting_ticker)
            ):
                owned_result = _app._build_transaction_aware_portfolio_series(
                    close[[market_symbol]],
                    adj_close[[market_symbol]] if adj_close is not None and market_symbol in adj_close.columns else None,
                    divs[[market_symbol]] if market_symbol in divs.columns else None,
                    cap_gains[[market_symbol]] if market_symbol in cap_gains.columns else None,
                    transactions_by_ticker.get(accounting_ticker, []),
                    holdings_by_ticker.get(accounting_ticker, []),
                    stock_splits=(
                        stock_splits[[market_symbol]]
                        if market_symbol in stock_splits.columns
                        else None
                    ),
                )
                if any(value is not None for value in owned_result["price"]):
                    price_series[t] = owned_result["price"]
                    pricediv_series[t] = owned_result["pricediv"]
                    total_series[t] = owned_result["total"]
                    continue
            # Keep each ticker aligned to the shared date index. This matters
            # especially for ALL/MAX, where a newer fund can have years of
            # leading nulls beside an older benchmark.
            c = pd.to_numeric(close[market_symbol], errors="coerce")
            valid_close = c.dropna()
            if len(valid_close) < 2:
                continue
            base = float(valid_close.iloc[0])
            if base == 0:
                continue
            # Price return: normalized to 100
            price_norm = (c / base * 100)
            price_series[t] = [_clean(v) for v in price_norm]
            d = divs[market_symbol].reindex(close.index).fillna(0) if market_symbol in divs.columns else pd.Series(0, index=close.index)
            cg = cap_gains[market_symbol].reindex(close.index).fillna(0) if market_symbol in cap_gains.columns else pd.Series(0, index=close.index)
            # The base close is the baseline already held going into the
            # window, so cash paid on (or before) it is not window income —
            # the same rule as the adjusted-close total line and the owned
            # replay. Counting it put HCOW's 7D Price + Divs at +1.83% when
            # the Nov 27 ex-date close was the anchor (price and total +1.01%).
            flows = (d + cg).where(close.index > valid_close.index[0], 0)
            pricediv_norm = ((c + flows.cumsum()) / base * 100)
            pricediv_series[t] = [_clean(v) for v in pricediv_norm]

            # Total return: prefer adjusted close because it captures reinvested
            # dividends plus mutual-fund capital-gain distributions (e.g. FKSAX).
            if adj_close is not None and market_symbol in adj_close.columns:
                ac = pd.to_numeric(adj_close[market_symbol].reindex(close.index), errors="coerce")
                valid_adjusted_close = ac.dropna()
                if len(valid_adjusted_close) >= 2 and float(valid_adjusted_close.iloc[0]) != 0:
                    total_norm = ac / float(valid_adjusted_close.iloc[0]) * 100
                else:
                    total_norm = price_norm
            else:
                total_norm = pricediv_norm
            total_series[t] = [_clean(v) for v in total_norm]

        portfolio_coverage = None
        if include_portfolio:
            portfolio_result = _app._build_transaction_aware_portfolio_series(
                close,
                adj_close,
                divs,
                cap_gains,
                portfolio_transactions,
                portfolio_holdings,
                stock_splits=stock_splits,
            )
            if any(value is not None for value in portfolio_result["price"]):
                price_series["PORTFOLIO"] = portfolio_result["price"]
                pricediv_series["PORTFOLIO"] = portfolio_result["pricediv"]
                total_series["PORTFOLIO"] = portfolio_result["total"]
                portfolio_coverage = {
                    "transaction_count": portfolio_result["transaction_count"],
                    "fallback_positions": portfolio_result["fallback_positions"],
                    "inferred_opening_positions": portfolio_result["inferred_opening_positions"],
                    "inferred_opening_detail": portfolio_result.get("inferred_opening_detail") or [],
                    "inferred_closing_positions": portfolio_result["inferred_closing_positions"],
                    "inferred_closing_detail": portfolio_result.get("inferred_closing_detail") or [],
                    "split_adjusted_transactions": portfolio_result["split_adjusted_transactions"],
                    "split_adjusted_positions": portfolio_result["split_adjusted_positions"],
                    "missing_market_symbols": portfolio_result["missing_market_symbols"],
                    "coverage_shortfall": portfolio_result.get("coverage_shortfall") or {},
                    "fallback_date_sources": portfolio_result["fallback_date_sources"],
                }

        response_tickers = [t for t in all_tickers if t in price_series]
        if "PORTFOLIO" in price_series:
            response_tickers.insert(0, "PORTFOLIO")
        if not response_tickers:
            return jsonify({"error": "No return data was available for the selected portfolio or tickers"}), 404

        # Yahoo returns a shared index beginning with the oldest quote among
        # every downloaded symbol. Trim dates before the first plotted value
        # so ALL/MAX reflects the selected comparison, not an unrelated
        # ticker's pre-ownership quote history.
        first_plotted_index = min(
            index
            for ticker in response_tickers
            for index, value in enumerate(price_series[ticker])
            if value is not None
        )
        if first_plotted_index:
            dates = dates[first_plotted_index:]
            for series_group in (price_series, pricediv_series, total_series):
                for ticker in list(series_group):
                    series_group[ticker] = series_group[ticker][first_plotted_index:]

        payload = {
            "dates": dates,
            "price": price_series,
            "pricediv": pricediv_series,
            "total": total_series,
            "tickers": response_tickers,
            "labels": {"PORTFOLIO": "Entire Portfolio"},
            "portfolio_coverage": portfolio_coverage,
            "portfolio_method": (
                "Daily time-weighted return from dated BUY/SELL quantities. "
                "Trades change portfolio weights without changing the return index."
                if "PORTFOLIO" in price_series else None
            ),
            "period_label": period_label,
            "period_key": period_range["key"],
            "requested_start_date": period_range["start_date"],
            "requested_end_date": period_range["end_date"],
            "actual_start_date": dates[0] if dates else None,
            "actual_end_date": dates[-1] if dates else None,
        }
        _app._cache_set(_app._TOTAL_RETURN_COMPARISON_CACHE, cache_key, payload)
        return jsonify(payload)

    except Exception as e:
        import traceback
        return jsonify({"error": str(e), "detail": traceback.format_exc(limit=3)}), 500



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
