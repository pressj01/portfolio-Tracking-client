"""Dividend Analysis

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
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Dividend Analysis ──────────────────────────────────────────────────────────

_DIVIDEND_ANALYSIS_SUMMED = (
    "ytd_divs", "total_divs_received", "dividend_paid", "estim_payment_per_year",
    "approx_monthly_income", "purchase_value", "current_value", "gain_or_loss", "quantity",
)


def _combine_dividend_analysis_rows(rows):
    """One Dividend Analysis row per ticker across an aggregate's accounts.

    Money and shares are summed. A sum stays empty when no account has a
    value for it, as a single account's row would be (a holding that has
    never paid has no dividends received, not $0). Yield on cost and
    paid-for-itself are recomputed from the summed income and cost, so they
    weight each account by what was paid rather than averaging percentages.
    Everything else (description, schedule, DRIP flag, per-share dividend,
    price, current yield) comes from the account holding the most of the
    ticker.
    """
    def num(value):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    def add(total, value):
        value = num(value)
        if value is None:
            return total
        return value if total is None else total + value

    combined = {}
    for row in sorted(rows, key=lambda r: num(r.get("current_value")) or 0.0, reverse=True):
        ticker = row.get("ticker")
        merged = combined.get(ticker)
        if merged is None:
            combined[ticker] = merged = dict(row)
            for key in _DIVIDEND_ANALYSIS_SUMMED:
                merged[key] = num(row.get(key))
            continue
        for key in _DIVIDEND_ANALYSIS_SUMMED:
            merged[key] = add(merged[key], row.get(key))
        for key, value in row.items():
            if key not in _DIVIDEND_ANALYSIS_SUMMED and merged.get(key) in (None, "") and value not in (None, ""):
                merged[key] = value

    for merged in combined.values():
        cost = merged["purchase_value"] or 0.0
        merged["annual_yield_on_cost"] = (merged["estim_payment_per_year"] or 0.0) / cost if cost > 0 else 0
        merged["paid_for_itself"] = (merged["total_divs_received"] or 0.0) / cost if cost > 0 else 0

    return sorted(combined.values(),
                  key=lambda r: (-(r["total_divs_received"] or 0.0), str(r.get("ticker") or "")))


def _combined_subcategory_ticker_set(subs_by_category, assignments, sub_ids):
    """Tickers filed under the given combined sub-categories or ones nested in them.

    The aggregate counterpart of _subcategory_ticker_set: the ids are the
    combined ids from _combined_category_view, so the tree and the
    assignments come from that view rather than from one account's rows.
    """
    children = {}
    for subs in subs_by_category.values():
        for sub in subs:
            children.setdefault(sub.get("parent_id"), []).append(sub["id"])
    wanted, stack = set(), [int(s) for s in sub_ids]
    while stack:
        sub_id = stack.pop()
        if sub_id in wanted:
            continue
        wanted.add(sub_id)
        stack.extend(children.get(sub_id, []))
    return {
        a["ticker"] for a in assignments
        if a.get("subcategory_id") is not None and int(a["subcategory_id"]) in wanted
    }


# Months between payments, for the frequencies whose pay months matter to a
# monthly projection (monthly and weekly payers pay every month anyway).
_PAY_MONTH_SPACING = {
    "Q": 3, "QUARTERLY": 3,
    "SA": 6, "S": 6, "SEMI-ANN": 6, "SEMIANNUAL": 6, "SEMI-ANNUAL": 6,
    "A": 12, "ANNUAL": 12,
}
_ESTIMATED_PAYMENT_SOURCES = ("refresh_estimate", "projection", "estimate", "estimated")


def _infer_pay_months_from_payments(conn, profile_ids, df, ticker_pay_months, today):
    """Fill in pay months for holdings with no imported schedule.

    The DivMonths import is the only other source of pay months, and without
    it every quarterly, semi-annual and annual payer is spread evenly over
    the year, so the projection is flat. A holding's most recent recorded
    payment in the last 400 days fixes one pay month; the others follow at
    its frequency's spacing (every 3 months for quarterly). Estimates are not
    payments, and an imported schedule always wins.
    """
    if df is None or df.empty or not profile_ids:
        return
    wanted = {}
    for ticker, freq in zip(df["ticker"], df["div_frequency"]):
        step = _PAY_MONTH_SPACING.get(str(freq or "").strip().upper())
        if step and not ticker_pay_months.get(ticker):
            wanted[str(ticker).strip().upper()] = (ticker, step)
    if not wanted:
        return
    since = (today - datetime.timedelta(days=400)).isoformat()
    pid_ph = ",".join("?" * len(profile_ids))
    tick_ph = ",".join("?" * len(wanted))
    est_ph = ",".join("?" * len(_ESTIMATED_PAYMENT_SOURCES))
    rows = conn.execute(
        f"""SELECT UPPER(TRIM(ticker)) AS ticker, MAX(payment_date) AS last_paid
              FROM dividend_payments
             WHERE profile_id IN ({pid_ph})
               AND UPPER(TRIM(ticker)) IN ({tick_ph})
               AND payment_date >= ? AND payment_date <= ?
               AND IFNULL(amount, 0) > 0
               AND LOWER(COALESCE(source, '')) NOT IN ({est_ph})
             GROUP BY UPPER(TRIM(ticker))""",
        list(profile_ids) + list(wanted) + [since, today.isoformat()] + list(_ESTIMATED_PAYMENT_SOURCES),
    ).fetchall()
    for row in rows:
        try:
            anchor = int(str(row["last_paid"])[5:7])
        except (TypeError, ValueError):
            continue
        if not 1 <= anchor <= 12:
            continue
        ticker, step = wanted[row["ticker"]]
        ticker_pay_months[ticker] = sorted({(anchor - 1 + k * step) % 12 + 1 for k in range(12 // step)})


@_route("/api/dividend-analysis/data", methods=["GET"])
def dividend_analysis_data():
    """Per-ticker dividend summary with charts, totals, grade, and category filter."""
    import math
    import json
    import datetime
    import warnings
    import numpy as np
    import yfinance as yf
    import plotly.graph_objects as go
    import plotly.utils
    from grading import (
        grade_portfolio, letter_grade, portfolio_returns_frame,
        _sharpe, _sortino, _is_stale_or_dead,
    )
    warnings.filterwarnings("ignore")

    def _clean(v):
        if v is None:
            return None
        try:
            if math.isnan(v) or math.isinf(v):
                return None
        except (TypeError, ValueError):
            pass
        return v

    profile_id = _app.get_profile_id()
    # A single account reads itself; an aggregate reads its member accounts.
    is_agg, profile_ids = _app.get_profile_filter()
    pid_ph = ",".join("?" * len(profile_ids))
    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    basis_total = _app._basis_total_expr("")

    # Categories (with sub-categories) for the filter dropdown. An aggregate
    # has none of its own: its members' categories are combined by name, as on
    # the Categories page, and each ticker takes the category of the account
    # holding the most of it.
    agg_assignments = None
    if is_agg:
        agg_cats, _agg_holdings, agg_assignments, subs_by_cat = _app._combined_category_view(conn, profile_ids)
        cats = [{"id": c["id"], "name": c["name"]} for c in agg_cats]
    else:
        cats = conn.execute(
            "SELECT id, name FROM categories WHERE profile_id = ? ORDER BY sort_order, name",
            (profile_id,),
        ).fetchall()
        subs_by_cat = _app._subcategories_by_category(conn, [profile_id])
    categories = [
        {"id": c["id"], "name": c["name"], "subcategories": subs_by_cat.get(c["id"], [])}
        for c in cats
    ]

    # Category / sub-category filter params
    cat_param = request.args.get("category", "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_param = request.args.get("subcategory", "").strip()
    sub_ids = [int(s) for s in sub_param.split(",") if s.strip().isdigit()] if sub_param else []

    # Load holdings. Every cost-basis-derived figure is recomputed from the
    # basis selected in the header (original vs broker adjusted) rather than
    # read from the stored columns, so yield on cost, gain/loss and
    # paid-for-itself all move together when the selector changes.
    rows = conn.execute(
        f"""SELECT ticker, description, classification_type,
                  ytd_divs, total_divs_received,
                  CASE WHEN {basis_total} > 0
                       THEN IFNULL(total_divs_received, 0) / {basis_total}
                       ELSE 0 END as paid_for_itself,
                  dividend_paid, estim_payment_per_year, approx_monthly_income,
                  CASE WHEN {basis_total} > 0
                       THEN IFNULL(estim_payment_per_year, 0) / {basis_total}
                       ELSE 0 END as annual_yield_on_cost,
                  current_annual_yield,
                  {basis_total} as purchase_value,
                  current_value,
                  IFNULL(current_value, 0) - {basis_total} as gain_or_loss,
                  div_frequency, ex_div_date, div_pay_date, reinvest, div, current_price,
                  quantity
           FROM all_account_info
           WHERE {basis_total} IS NOT NULL AND {basis_total} > 0
             AND IFNULL(quantity, 0) > 0
             AND profile_id IN ({pid_ph})
           ORDER BY IFNULL(total_divs_received, 0) DESC, ticker""",
        list(profile_ids),
    ).fetchall()
    rows = [dict(r) for r in rows]
    if is_agg:
        rows = _combine_dividend_analysis_rows(rows)
    df = pd.DataFrame(rows)

    if df.empty:
        conn.close()
        return jsonify({"rows": [], "totals": {}, "charts": {}, "grade": {}, "categories": categories})

    # Enrich with category names
    try:
        if is_agg:
            cat_name_by_id = {c["id"]: c["name"] for c in categories}
            sub_name_by_id = {
                s["id"]: s["name"] for subs in subs_by_cat.values() for s in subs
            }
            cat_map_rows = [
                {
                    "ticker": a["ticker"],
                    "category_name": cat_name_by_id.get(a["category_id"]),
                    "subcategory_id": a["subcategory_id"],
                    "subcategory_name": sub_name_by_id.get(a["subcategory_id"]),
                }
                for a in agg_assignments
            ]
        else:
            cat_map_rows = conn.execute(
                "SELECT tc.ticker, c.name AS category_name, "
                "       tc.subcategory_id, s.name AS subcategory_name "
                "FROM ticker_categories tc "
                "JOIN categories c ON c.id = tc.category_id "
                "LEFT JOIN subcategories s ON s.id = tc.subcategory_id "
                "WHERE tc.profile_id = ?", (profile_id,)
            ).fetchall()
        cat_map = pd.DataFrame([dict(r) for r in cat_map_rows])
        if not cat_map.empty:
            # A ticker may be assigned to multiple categories; keep one row per
            # ticker so the merge doesn't duplicate holdings (which would also
            # produce duplicate React keys in the table).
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
    if "subcategory_id" not in df.columns:
        df["subcategory_id"] = None
    if "subcategory_name" not in df.columns:
        df["subcategory_name"] = None

    # Apply category / sub-category filter
    if cat_ids or sub_ids:
        keep = set()
        if cat_ids:
            cat_names = [c["name"] for c in categories if str(c["id"]) in cat_ids]
            if cat_names:
                keep |= set(df[df["category_name"].isin(cat_names)]["ticker"])
        if sub_ids:
            # Includes holdings in sub-categories nested under the chosen ones.
            if is_agg:
                keep |= _combined_subcategory_ticker_set(subs_by_cat, agg_assignments, sub_ids)
            else:
                keep |= _app._subcategory_ticker_set(conn, [profile_id], sub_ids)
        df = df[df["ticker"].isin(keep)]

    if df.empty:
        conn.close()
        return jsonify({"rows": [], "totals": {}, "charts": {}, "grade": {}, "categories": categories})

    try:
        calendar_holdings = _app._dividend_calendar_holdings_for_view(conn, is_agg, profile_ids)
        calendar_events = _app._build_cal_events(calendar_holdings, is_agg, profile_ids)
        calendar_by_ticker = {event["ticker"]: event for event in calendar_events}
        df["div_pay_date_estimated"] = False
        df["div_pay_date_source"] = None
        for index, row in df.iterrows():
            event = calendar_by_ticker.get(str(row["ticker"]).upper())
            if not event:
                continue
            df.at[index, "div_pay_date"] = event.get("pay_date")
            df.at[index, "div_pay_date_estimated"] = bool(event.get("pay_estimated", True))
            df.at[index, "div_pay_date_source"] = event.get("pay_source")
    except Exception:
        pass

    # Coerce numerics
    num_cols = ["ytd_divs", "total_divs_received", "estim_payment_per_year",
                "approx_monthly_income", "purchase_value", "dividend_paid",
                "current_value", "gain_or_loss", "annual_yield_on_cost",
                "current_annual_yield", "paid_for_itself", "div", "current_price", "quantity"]
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["description"] = df["description"].fillna("").astype(str)
    df["div_frequency"] = df["div_frequency"].fillna("").astype(str).str.strip()

    # ── Totals ──
    totals = {
        "ytd_divs": _clean(float(df["ytd_divs"].fillna(0).sum())),
        "total_divs_received": _clean(float(df["total_divs_received"].fillna(0).sum())),
        "dividend_paid": _clean(float(df["dividend_paid"].fillna(0).sum())),
        "estim_payment_per_year": _clean(float(df["estim_payment_per_year"].fillna(0).sum())),
        "approx_monthly_income": _clean(float(df["approx_monthly_income"].fillna(0).sum())),
    }

    # Actual monthly income from monthly_payouts
    today_d = datetime.date.today()
    month_label = today_d.strftime("%b %Y")
    totals["current_month_label"] = month_label
    # Same year-to-date cash as the Dashboard YTD Dividends card. The stored
    # holding column can lag the payment ledger, especially on Owner, whose
    # cash is recorded on the linked accounts.
    income_pids = profile_ids
    ytd_result = _app._portfolio_ytd_dividend_income(conn, is_agg, income_pids, today_d)
    if ytd_result["by_ticker"] is not None:
        recorded_ytd = ytd_result["by_ticker"]
        df["ytd_divs"] = [
            round(recorded_ytd.get(str(ticker).strip().upper(), 0.0), 2)
            for ticker in df["ticker"]
        ]
    if cat_ids or sub_ids:
        totals["ytd_divs"] = _clean(float(pd.to_numeric(df["ytd_divs"], errors="coerce").fillna(0).sum()))
    else:
        totals["ytd_divs"] = ytd_result["ytd_income"]
        # Lifetime cash uses the same accounts as the Dashboard Lifetime Income card.
        payment_ids = _app._income_payment_profile_ids(conn, is_agg, income_pids)
        lifetime = _app._lifetime_dividend_income(conn, payment_ids, today_d.isoformat())
        totals["total_divs_received"] = max(lifetime, float(totals["ytd_divs"] or 0))
    try:
        actual_row = conn.execute(
            "SELECT COUNT(*) AS n, SUM(amount) AS amount FROM monthly_payouts "
            f"WHERE year = ? AND month = ? AND profile_id IN ({pid_ph})",
            [today_d.year, today_d.month] + list(profile_ids),
        ).fetchone()
        totals["actual_monthly_income"] = (
            _clean(float(actual_row["amount"] or 0)) if actual_row and actual_row["n"] else 0
        )
    except Exception:
        totals["actual_monthly_income"] = 0

    # ── Build table rows ──
    refresh_safety = request.args.get("refresh_safety") in {"1", "true", "yes"}
    try:
        safety_by_ticker = _app.get_dividend_safety_for_holdings(
            conn,
            profile_id,
            df.to_dict("records"),
            refresh=refresh_safety,
        )
    except Exception:
        safety_by_ticker = {}

    table_rows = []
    for _, row in df.iterrows():
        safety = safety_by_ticker.get(str(row["ticker"]).upper(), {})
        table_rows.append({
            "ticker": row["ticker"],
            "description": row["description"],
            "category_name": row["category_name"],
            "subcategory_id": _clean(row.get("subcategory_id")),
            "subcategory_name": row.get("subcategory_name") or None,
            "div_frequency": row.get("div_frequency") or None,
            "ex_div_date": row.get("ex_div_date"),
            "div_pay_date": row.get("div_pay_date"),
            "div_pay_date_estimated": bool(row.get("div_pay_date_estimated", False)),
            "div_pay_date_source": row.get("div_pay_date_source") or None,
            "quantity": _clean(row.get("quantity")),
            "div_per_share": _clean(row.get("div")),
            "ytd_divs": _clean(row.get("ytd_divs")),
            "total_divs_received": _clean(row.get("total_divs_received")),
            "paid_for_itself": _clean(row.get("paid_for_itself")),
            "dividend_paid": _clean(row.get("dividend_paid")),
            "estim_payment_per_year": _clean(row.get("estim_payment_per_year")),
            "approx_monthly_income": _clean(row.get("approx_monthly_income")),
            "annual_yield_on_cost": _clean(row.get("annual_yield_on_cost")),
            "current_annual_yield": _clean(row.get("current_annual_yield")),
            "gain_or_loss": _clean(row.get("gain_or_loss")),
            "current_value": _clean(row.get("current_value")),
            "purchase_value": _clean(row.get("purchase_value")),
            "safety_score": _clean(safety.get("safety_score")),
            "safety_risk_level": safety.get("risk_level") or "Unknown",
            "cut_risk_flag": bool(safety.get("cut_risk_flag")),
            "risk_reasons": safety.get("risk_reasons") or [],
            "payout_ratio_pct": _clean(safety.get("payout_ratio_pct")),
            "earnings_coverage": _clean(safety.get("earnings_coverage")),
            "dividend_streak_years": _clean(safety.get("dividend_streak_years")),
            "debt_to_equity": _clean(safety.get("debt_to_equity")),
            "safety_score_model": safety.get("score_model") or "unknown",
        })
    _app._attach_known_fund_assets(conn, table_rows)
    safety_summary = _app.summarize_dividend_safety(table_rows)
    totals["dividend_safety"] = safety_summary

    # ── Charts ──
    charts = {}
    dark_layout = dict(template="plotly_dark", paper_bgcolor="#1a1f2e", plot_bgcolor="rgba(255,255,255,0.03)")

    # Chart 1: Est. Annual Income by Ticker (top 20)
    c1 = df[df["estim_payment_per_year"].fillna(0) > 0].nlargest(20, "estim_payment_per_year")
    if not c1.empty:
        fig1 = go.Figure(go.Bar(
            x=c1["ticker"].tolist(), y=c1["estim_payment_per_year"].tolist(),
            marker_color="#a855f7",
            text=[f"${v:,.0f}" for v in c1["estim_payment_per_year"].tolist()],
            textposition="outside", customdata=c1["description"].tolist(),
            hovertemplate="<b>%{x}</b><br>%{customdata}<br>Est. Annual: <b>$%{y:,.2f}</b><extra></extra>",
        ))
        fig1.update_layout(title="Est. Annual Income by Ticker (Top 20)", xaxis_tickangle=-45,
            yaxis=dict(title="Est. Annual Income ($)", range=[0, c1["estim_payment_per_year"].max() * 1.2]),
            margin=dict(t=50, b=100, l=60, r=20), **dark_layout)
        charts["annual_income"] = json.dumps(fig1, cls=plotly.utils.PlotlyJSONEncoder)

    # Chart 4: Total Divs Received by Ticker
    c4 = df[df["total_divs_received"].fillna(0) > 0].sort_values("total_divs_received", ascending=False)
    if not c4.empty:
        fig4 = go.Figure(go.Bar(
            x=c4["ticker"].tolist(), y=c4["total_divs_received"].tolist(),
            marker_color="#38bdf8",
            text=[f"${v:,.0f}" for v in c4["total_divs_received"].tolist()],
            textposition="outside", customdata=c4["description"].tolist(),
            hovertemplate="<b>%{x}</b><br>%{customdata}<br>Total Divs: <b>$%{y:,.2f}</b><extra></extra>",
        ))
        fig4.update_layout(title="Total Dividends Received by Ticker", xaxis_tickangle=-45,
            yaxis=dict(title="Total Divs Received ($)", range=[0, c4["total_divs_received"].max() * 1.2]),
            margin=dict(t=50, b=100, l=60, r=20), **dark_layout)
        charts["total_divs_ticker"] = json.dumps(fig4, cls=plotly.utils.PlotlyJSONEncoder)

    # Chart 5: Paid For Itself
    paid_df = df.copy()
    paid_df["paid_for_itself"] = pd.to_numeric(paid_df["paid_for_itself"], errors="coerce")
    paid_df = paid_df[paid_df["paid_for_itself"] > 0].copy()
    paid_df["paid_pct"] = (paid_df["paid_for_itself"] * 100).round(1)
    paid_df = paid_df.sort_values("paid_pct", ascending=False)
    if not paid_df.empty:
        fig5 = go.Figure()
        for ctype in paid_df["category_name"].unique().tolist():
            g = paid_df[paid_df["category_name"] == ctype]
            fig5.add_trace(go.Bar(
                x=g["ticker"].tolist(), y=g["paid_pct"].tolist(), name=ctype,
                text=[f"{v:.1f}%" for v in g["paid_pct"].tolist()],
                textposition="auto", customdata=g["description"].tolist(),
                hovertemplate="<b>%{x}</b><br>%{customdata}<br>Cost Recovered: <b>%{y:.1f}%</b><extra></extra>",
            ))
        fig5.add_hline(y=100, line_dash="dash", line_color="gold",
                       annotation_text="100% - Fully Paid For Itself", annotation_font_color="gold")
        _pfi_max = paid_df["paid_pct"].max()
        fig5.update_layout(title="Paid For Itself - % of Cost Recovered via Dividends",
            xaxis_tickangle=-45,
            yaxis=dict(title="% of Cost Recovered", range=[0, max(_pfi_max * 1.15, 110)]),
            legend_title="Category", margin=dict(t=60, b=100, l=60, r=20), **dark_layout)
        charts["paid_for_itself"] = json.dumps(fig5, cls=plotly.utils.PlotlyJSONEncoder)

    # Chart 6: Total Dividends by Category (pie)
    type_grp = df.groupby("category_name")["total_divs_received"].sum().reset_index()
    type_grp = type_grp[type_grp["total_divs_received"] > 0]
    if not type_grp.empty:
        fig6 = go.Figure(go.Pie(
            labels=type_grp["category_name"].tolist(),
            values=type_grp["total_divs_received"].tolist(),
            hovertemplate="<b>%{label}</b><br>Total Dividends: $%{value:,.2f}<br>Share: %{percent}<extra></extra>",
            textinfo="label+percent",
        ))
        fig6.update_layout(title="Total Dividends Received by Category", **dark_layout)
        charts["by_type"] = json.dumps(fig6, cls=plotly.utils.PlotlyJSONEncoder)

    # Chart 2: Projected Monthly Income - next 12 months
    def _add_m(d, n):
        mo = d.month - 1 + n
        return datetime.date(d.year + mo // 12, mo % 12 + 1, min(d.day, 28))

    def _safe_float(v):
        try:
            f = float(v)
            return f if not (math.isnan(f) or math.isinf(f)) else 0.0
        except (TypeError, ValueError):
            return 0.0

    month_start = today_d.replace(day=1)
    future_months = [_add_m(month_start, i) for i in range(12)]
    proj_key = {m: 0.0 for m in future_months}

    # Load actual pay-month assignments from monthly_payout_tickers
    mpt_rows = conn.execute(
        "SELECT DISTINCT ticker, pay_month FROM monthly_payout_tickers "
        f"WHERE profile_id IN ({pid_ph}) ORDER BY ticker, pay_month",
        list(profile_ids),
    ).fetchall()
    from collections import defaultdict
    ticker_pay_months = defaultdict(list)
    for r in mpt_rows:
        ticker_pay_months[r["ticker"]].append(r["pay_month"])
    _infer_pay_months_from_payments(conn, profile_ids, df, ticker_pay_months, today_d)

    for _, row in df.iterrows():
        annual = _safe_float(row.get("estim_payment_per_year"))
        if annual <= 0:
            continue
        freq = str(row.get("div_frequency") or "").strip()
        if freq in ("--", ""):
            continue
        ticker = row["ticker"]
        drip = str(row.get("reinvest") or "").strip().upper() == "Y"
        div_per_share = _safe_float(row.get("div"))
        price = _safe_float(row.get("current_price"))
        g = (div_per_share / price) if (drip and price > 0 and div_per_share > 0) else 0

        pay_months = ticker_pay_months.get(ticker, [])

        if freq in ("M", "52", "W"):
            # Monthly/weekly payers distribute to every month
            for i, m in enumerate(future_months):
                growth = (1 + g) ** (i // (1 if freq == "M" else 4))
                proj_key[m] += (annual / 12) * growth
        elif pay_months:
            # Use imported pay-month schedule for Q/SA/A payers
            n_pays = len(pay_months)
            per_pay = annual / n_pays
            pay_n = 0
            for m in future_months:
                if m.month in pay_months:
                    proj_key[m] += per_pay * ((1 + g) ** pay_n)
                    pay_n += 1
        else:
            # Fallback: spread evenly
            for m in future_months:
                proj_key[m] += annual / 12

    # Floor current month projected to actual if actual is higher
    try:
        if totals["actual_monthly_income"] and proj_key.get(month_start, 0) < totals["actual_monthly_income"]:
            proj_key[month_start] = totals["actual_monthly_income"]
    except Exception:
        pass

    proj_labels = [m.strftime("%b") for m in future_months]
    proj_vals = [round(v, 2) if not math.isnan(v) else 0.0 for v in (proj_key[m] for m in future_months)]
    total_12m = sum(proj_vals)
    fig2 = go.Figure(go.Bar(
        x=proj_labels, y=proj_vals, marker_color="#22d3ee",
        text=[f"${v:,.0f}" for v in proj_vals], textposition="outside",
        hovertemplate="<b>%{x}</b><br>Projected: <b>$%{y:,.2f}</b><extra></extra>",
    ))
    _proj_max = max(proj_vals) if proj_vals else 1
    fig2.update_layout(
        title=f"Projected Monthly Income - Next 12 Months  |  Est. Annual: ${total_12m:,.0f}  |  Monthly Avg: ${total_12m/12:,.0f}",
        xaxis=dict(type="category", categoryorder="array", categoryarray=proj_labels),
        yaxis=dict(title="Projected Income ($)", range=[0, _proj_max * 1.2]),
        margin=dict(t=60, b=60, l=60, r=20), **dark_layout)
    charts["projected_monthly"] = json.dumps(fig2, cls=plotly.utils.PlotlyJSONEncoder)

    # Dividend Pipeline: split the forward projection by certainty/status.
    # - Received: recorded cash payments (or aggregate monthly payout fallback).
    # - Earned, Not Paid: ex-date has passed, pay date is in the window, no recorded payment.
    # - Declared: ex/pay dates are known but ex-date is still upcoming.
    # - Estimated: remaining projected income without a current declaration.
    def _month_key(d):
        return f"{d.year:04d}-{d.month:02d}"

    def _month_end(d):
        nxt = _add_m(d.replace(day=1), 1)
        return nxt - datetime.timedelta(days=1)

    def _payments_per_year(freq):
        f = str(freq or "").strip().upper()
        if f in ("D", "DAILY"):
            return 252
        if f in ("W", "52", "WEEKLY"):
            return 52
        if f in ("M", "MONTHLY"):
            return 12
        if f in ("Q", "QUARTERLY"):
            return 4
        if f in ("SA", "S", "SEMI-ANN", "SEMIANNUAL", "SEMI-ANNUAL"):
            return 2
        if f in ("A", "ANNUAL"):
            return 1
        return 12

    pipeline_months = future_months
    pipeline_keys = [_month_key(m) for m in pipeline_months]
    pipeline_labels = [m.strftime("%b") for m in pipeline_months]
    pipeline_totals = {
        k: {"received": 0.0, "earned_not_paid": 0.0, "declared": 0.0, "estimated": 0.0}
        for k in pipeline_keys
    }
    pipeline_details = {k: [] for k in pipeline_keys}
    pipeline_start = pipeline_months[0]
    pipeline_end = _month_end(pipeline_months[-1])
    non_actual_sources = {"refresh_estimate", "projection", "estimate", "estimated"}
    actual_payment_keys = set()

    try:
        pay_rows = conn.execute(
            "SELECT ticker, payment_date, amount, source, notes FROM dividend_payments "
            f"WHERE profile_id IN ({pid_ph}) AND payment_date >= ? AND payment_date <= ? "
            "ORDER BY payment_date, ticker",
            list(profile_ids) + [pipeline_start.isoformat(), pipeline_end.isoformat()],
        ).fetchall()
        for r in pay_rows:
            pay_dt = _app._date_from_value(r["payment_date"])
            if not pay_dt:
                continue
            key = _month_key(pay_dt)
            if key not in pipeline_totals:
                continue
            amount = _safe_float(r["amount"])
            source = str(r["source"] or "").strip()
            bucket = "estimated" if source.lower() in non_actual_sources else "received"
            pipeline_totals[key][bucket] += amount
            if bucket == "received":
                actual_payment_keys.add((str(r["ticker"]).upper(), pay_dt.isoformat()))
            pipeline_details[key].append({
                "ticker": str(r["ticker"]).upper(),
                "status": "Received" if bucket == "received" else "Unconfirmed Estimate",
                "ex_date": None,
                "pay_date": pay_dt.isoformat(),
                "amount": round(amount, 2),
                "source": source or "dividend_payments",
            })

        # Fallback for profiles that track received cash only in monthly_payouts.
        if not any(v["received"] > 0 for v in pipeline_totals.values()):
            mp_future = conn.execute(
                "SELECT year, month, SUM(amount) AS amount FROM monthly_payouts "
                "WHERE (year * 100 + month) >= ? AND (year * 100 + month) <= ? "
                f"AND profile_id IN ({pid_ph}) GROUP BY year, month",
                [
                    pipeline_start.year * 100 + pipeline_start.month,
                    today_d.year * 100 + today_d.month,
                ] + list(profile_ids),
            ).fetchall()
            for r in mp_future:
                key = f"{int(r['year']):04d}-{int(r['month']):02d}"
                if key not in pipeline_totals:
                    continue
                amount = _safe_float(r["amount"])
                pipeline_totals[key]["received"] += amount
                pipeline_details[key].append({
                    "ticker": "Portfolio",
                    "status": "Received",
                    "ex_date": None,
                    "pay_date": key,
                    "amount": round(amount, 2),
                    "source": "monthly_payouts",
                })

        for _, row in df.iterrows():
            ticker = str(row["ticker"]).upper()
            pay_dt = _app._date_from_value(row.get("div_pay_date"))
            ex_dt = _app._date_from_value(row.get("ex_div_date"))
            if not pay_dt or pay_dt < pipeline_start or pay_dt > pipeline_end:
                continue
            if (ticker, pay_dt.isoformat()) in actual_payment_keys:
                continue

            div_per_share = _safe_float(row.get("div"))
            quantity = _safe_float(row.get("quantity"))
            annual = _safe_float(row.get("estim_payment_per_year"))
            amount = div_per_share * quantity if div_per_share > 0 and quantity > 0 else 0.0
            if amount <= 0 and annual > 0:
                amount = annual / _payments_per_year(row.get("div_frequency"))
            if amount <= 0:
                continue

            key = _month_key(pay_dt)
            if key not in pipeline_totals:
                continue
            if ex_dt and ex_dt <= today_d:
                bucket = "earned_not_paid"
                status = "Ex-Date Passed"
            else:
                bucket = "declared"
                status = "Announced, Ex-Date Upcoming"
            pipeline_totals[key][bucket] += amount
            pipeline_details[key].append({
                "ticker": ticker,
                "status": status,
                "ex_date": ex_dt.isoformat() if ex_dt else None,
                "pay_date": pay_dt.isoformat(),
                "amount": round(amount, 2),
                "source": "holding schedule",
            })

        for m in pipeline_months:
            key = _month_key(m)
            known = (
                pipeline_totals[key]["received"]
                + pipeline_totals[key]["earned_not_paid"]
                + pipeline_totals[key]["declared"]
                + pipeline_totals[key]["estimated"]
            )
            projected = float(proj_key.get(m, 0.0) or 0.0)
            remainder = max(projected - known, 0.0)
            pipeline_totals[key]["estimated"] += remainder
            if remainder > 0:
                pipeline_details[key].append({
                    "ticker": "Projected remainder",
                    "status": "Unconfirmed Estimate",
                    "ex_date": None,
                    "pay_date": key,
                    "amount": round(remainder, 2),
                    "source": "monthly projection",
                })

        for key in pipeline_details:
            pipeline_details[key].sort(key=lambda d: (d.get("pay_date") or "", d.get("ticker") or ""))
    except Exception:
        pass

    dividend_pipeline = {
        "months": pipeline_keys,
        "labels": pipeline_labels,
        "totals": {
            k: {name: round(val, 2) for name, val in buckets.items()}
            for k, buckets in pipeline_totals.items()
        },
        "details": pipeline_details,
        "as_of": today_d.isoformat(),
    }

    # Chart 3: Monthly Dividends Received (past 12 months)
    # Uses actual monthly_payouts where available, fills gaps with estimates
    # from monthly_payout_tickers schedule + approx_monthly_income.
    try:
        da_window = [_add_m(month_start, i) for i in range(-11, 1)]
        win_start_key = da_window[0].year * 100 + da_window[0].month
        win_end_key = da_window[-1].year * 100 + da_window[-1].month
        mp_rows = conn.execute(
            "SELECT year, month, SUM(amount) AS amount FROM monthly_payouts "
            "WHERE (year * 100 + month) >= ? AND (year * 100 + month) <= ? "
            f"AND profile_id IN ({pid_ph}) GROUP BY year, month ORDER BY year, month",
            [win_start_key, win_end_key] + list(profile_ids),
        ).fetchall()
        actuals = {(int(r["year"]), int(r["month"])): float(r["amount"]) for r in mp_rows}

        # Build estimated monthly income from pay-month schedule for gap-filling
        est_by_month = defaultdict(float)  # keyed by month number (1-12)
        for _, row in df.iterrows():
            annual = _safe_float(row.get("estim_payment_per_year"))
            if annual <= 0:
                continue
            freq = str(row.get("div_frequency") or "").strip()
            ticker = row["ticker"]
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

        rx_labels = [m.strftime("%b '%y") for m in da_window]
        rx_vals = []
        rx_is_actual = []
        for m in da_window:
            actual = actuals.get((m.year, m.month))
            if actual is not None and actual > 0:
                rx_vals.append(actual)
                rx_is_actual.append(True)
            else:
                # Use estimate for past months, 0 for future
                if m <= month_start:
                    rx_vals.append(round(est_by_month.get(m.month, 0), 2))
                    rx_is_actual.append(False)
                else:
                    rx_vals.append(0.0)
                    rx_is_actual.append(False)

        total_rx = sum(rx_vals)
        # Purple for actual, lighter/dashed for estimated
        bar_colors = ["#a855f7" if is_act else "#6b4d8a" for is_act in rx_is_actual]
        fig3 = go.Figure(go.Bar(
            x=rx_labels, y=rx_vals, marker_color=bar_colors,
            text=[f"${v:,.0f}" if v else "" for v in rx_vals], textposition="outside",
            hovertemplate="<b>%{x}</b><br>Amount: <b>$%{y:,.2f}</b><extra></extra>",
        ))
        _rx_max = max((v for v in rx_vals if v), default=1000)
        win_start, win_end = da_window[0], da_window[-1]
        fig3.update_layout(
            title=f"Monthly Dividends Received  |  {win_start.strftime('%b %Y')} - {win_end.strftime('%b %Y')}  |  Total: ${total_rx:,.0f}",
            xaxis=dict(type="category", categoryorder="array", categoryarray=rx_labels),
            yaxis=dict(title="Amount ($)", range=[0, _rx_max * 1.2]),
            margin=dict(t=60, b=60, l=60, r=20), **dark_layout)
        charts["monthly_received"] = json.dumps(fig3, cls=plotly.utils.PlotlyJSONEncoder)
    except Exception:
        pass

    # ── Portfolio Grade ──
    grade_info = {}
    tickers = df["ticker"].tolist()
    values_map = {row["ticker"]: float(row["current_value"] or 0) for _, row in df.iterrows()}
    try:
        all_dl = list(set(tickers + ["SPY"]))
        raw = _app._chunked_yf_download(" ".join(all_dl), period="1y", auto_adjust=True, progress=False)
        if not raw.empty:
            if isinstance(raw.columns, pd.MultiIndex):
                close = raw["Close"].dropna(how="all")
            else:
                close = raw[["Close"]].dropna(how="all")
                close.columns = [all_dl[0]]
            bench_close = close["SPY"] if "SPY" in close.columns else None
            bench_ret = bench_close.pct_change().dropna() if bench_close is not None else None
            available = [t for t in tickers if t in close.columns and len(close[t].dropna()) >= 30]
            # Drop delisted / flat-lined / penny-stock series from the dashboard grade
            live = [
                t for t in available
                if not _is_stale_or_dead(close[t].dropna(), close[t].pct_change().dropna())
            ]
            if not live:
                live = available  # fallback: avoid empty grade
            if len(live) >= 2:
                returns_df = portfolio_returns_frame(close[live])
                weights_arr = np.array([values_map.get(t, 0.0) for t in live])
                pm = grade_portfolio(
                    returns_df, weights_arr, bench_ret,
                    grading_settings=_app._request_grading_settings(),
                )
                g = pm.get("grade", {})
                grade_info = {
                    "overall": g.get("overall", "N/A"),
                    "score": _clean(g.get("score")),
                    "sharpe": _clean(pm.get("sharpe")),
                    "sortino": _clean(pm.get("sortino")),
                }
    except Exception:
        pass

    conn.close()

    return jsonify(
        rows=table_rows,
        totals=totals,
        charts=charts,
        dividend_pipeline=dividend_pipeline,
        grade=grade_info,
        categories=categories,
    )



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
