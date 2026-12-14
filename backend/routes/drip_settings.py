"""DRIP Settings & Projections

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── DRIP Settings & Projections ───────────────────────────────────────────────

@_route("/api/drip-settings", methods=["GET", "POST"])
def drip_settings():
    """GET: load saved reinvest % per ticker. POST: save/update reinvest % for multiple tickers."""
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)

    if request.method == "GET":
        rows = conn.execute(
            "SELECT ticker, reinvest_pct FROM drip_settings WHERE profile_id = ?",
            (profile_id,),
        ).fetchall()
        conn.close()
        return jsonify({r["ticker"]: r["reinvest_pct"] for r in rows})

    # POST — save settings
    data = request.get_json(force=True, silent=True) or {}
    settings = data.get("settings", {})  # {ticker: reinvest_pct}
    cur = conn.cursor()
    for ticker, pct in settings.items():
        ticker = str(ticker).strip().upper()
        if not ticker:
            continue
        try:
            pct = max(0.0, min(100.0, float(pct)))
        except (TypeError, ValueError):
            pct = 100.0
        cur.execute(
            "INSERT INTO drip_settings (ticker, reinvest_pct, profile_id) VALUES (?, ?, ?) "
            "ON CONFLICT(ticker, profile_id) DO UPDATE SET reinvest_pct = excluded.reinvest_pct",
            (ticker, pct, profile_id),
        )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@_route("/api/drip-contribution-settings", methods=["GET", "POST"])
def drip_contribution_settings():
    """GET/POST monthly contribution settings for DRIP projections."""
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)

    if request.method == "GET":
        row = conn.execute(
            "SELECT monthly_amount, targeted FROM drip_monthly_contribution WHERE profile_id = ?",
            (profile_id,),
        ).fetchone()
        targets = [
            r["ticker"]
            for r in conn.execute(
                "SELECT ticker FROM drip_contribution_targets WHERE profile_id = ?",
                (profile_id,),
            ).fetchall()
        ]
        conn.close()
        return jsonify(
            monthly_amount=row["monthly_amount"] if row else 0,
            targeted=bool(row["targeted"]) if row else False,
            targets=targets,
        )

    # POST
    data = request.get_json(force=True, silent=True) or {}
    monthly_amount = max(0.0, float(data.get("monthly_amount", 0)))
    targeted = 1 if data.get("targeted") else 0
    targets = data.get("targets", [])

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO drip_monthly_contribution (profile_id, monthly_amount, targeted) VALUES (?, ?, ?) "
        "ON CONFLICT(profile_id) DO UPDATE SET monthly_amount = excluded.monthly_amount, targeted = excluded.targeted",
        (profile_id, monthly_amount, targeted),
    )
    cur.execute("DELETE FROM drip_contribution_targets WHERE profile_id = ?", (profile_id,))
    for t in targets:
        t = str(t).strip().upper()
        if t:
            cur.execute(
                "INSERT OR IGNORE INTO drip_contribution_targets (profile_id, ticker) VALUES (?, ?)",
                (profile_id, t),
            )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@_route("/api/drip-redirects", methods=["GET", "POST"])
def drip_redirects():
    """GET/POST distribution redirect pairs for DRIP projections."""
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)

    if request.method == "GET":
        rows = conn.execute(
            "SELECT source_ticker, target_ticker FROM drip_redirects WHERE profile_id = ?",
            (profile_id,),
        ).fetchall()
        conn.close()
        return jsonify(redirects=[{"source": r["source_ticker"], "target": r["target_ticker"]} for r in rows])

    # POST
    data = request.get_json(force=True, silent=True) or {}
    redirects = data.get("redirects", [])

    cur = conn.cursor()
    cur.execute("DELETE FROM drip_redirects WHERE profile_id = ?", (profile_id,))
    for rd in redirects:
        src = str(rd.get("source", "")).strip().upper()
        tgt = str(rd.get("target", "")).strip().upper()
        if src and tgt and src != tgt:
            cur.execute(
                "INSERT OR IGNORE INTO drip_redirects (profile_id, source_ticker, target_ticker) VALUES (?, ?, ?)",
                (profile_id, src, tgt),
            )
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@_route("/api/analytics/drip-projection", methods=["POST"])
def drip_projection():
    """Project DRIP compounding for actual portfolio holdings."""
    import math

    def _clean(v):
        if v is None:
            return None
        try:
            if math.isnan(v) or math.isinf(v):
                return None
        except (TypeError, ValueError):
            pass
        return v

    _, profile_ids = _app.get_profile_filter()
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)

    data = request.get_json(force=True, silent=True) or {}
    years = max(1, min(30, int(data.get("years", 5))))
    drip_overrides = data.get("drip_settings", {})  # {ticker: reinvest_pct}
    drip_default = data.get("drip_default", None)  # fallback pct from "Set All"
    investment_overrides = data.get("investment_overrides", {})  # {ticker: dollar_amount}
    filter_categories = data.get("categories", [])   # list of category names
    filter_sub_ids = [int(s) for s in data.get("subcategories", []) if str(s).isdigit()]  # sub-category ids
    custom_tickers_data = data.get("custom_tickers", [])
    if not isinstance(custom_tickers_data, list):
        custom_tickers_data = []

    # Load holdings
    placeholders = ",".join("?" * len(profile_ids))
    rows = conn.execute(
        f"""SELECT ticker,
                   MAX(description) AS description,
                   MAX(classification_type) AS classification_type,
                   SUM(IFNULL(quantity, 0)) AS quantity,
                   CASE
                       WHEN SUM(CASE WHEN IFNULL(current_price, 0) > 0 THEN IFNULL(quantity, 0) ELSE 0 END) > 0
                       THEN SUM(CASE WHEN IFNULL(current_price, 0) > 0 THEN current_price * IFNULL(quantity, 0) ELSE 0 END)
                            / SUM(CASE WHEN IFNULL(current_price, 0) > 0 THEN IFNULL(quantity, 0) ELSE 0 END)
                       ELSE MAX(IFNULL(current_price, 0))
                   END AS current_price,
                   CASE
                       WHEN SUM(CASE WHEN IFNULL(div, 0) > 0 THEN IFNULL(quantity, 0) ELSE 0 END) > 0
                       THEN SUM(CASE WHEN IFNULL(div, 0) > 0 THEN div * IFNULL(quantity, 0) ELSE 0 END)
                            / SUM(CASE WHEN IFNULL(div, 0) > 0 THEN IFNULL(quantity, 0) ELSE 0 END)
                       ELSE MAX(IFNULL(div, 0))
                   END AS div,
                   MAX(div_frequency) AS div_frequency,
                   CASE
                       WHEN SUM(CASE WHEN IFNULL(current_annual_yield, 0) > 0 THEN IFNULL(purchase_value, 0) ELSE 0 END) > 0
                       THEN SUM(CASE WHEN IFNULL(current_annual_yield, 0) > 0 THEN current_annual_yield * IFNULL(purchase_value, 0) ELSE 0 END)
                            / SUM(CASE WHEN IFNULL(current_annual_yield, 0) > 0 THEN IFNULL(purchase_value, 0) ELSE 0 END)
                       ELSE MAX(IFNULL(current_annual_yield, 0))
                   END AS current_annual_yield,
                   SUM(IFNULL(estim_payment_per_year, 0)) AS estim_payment_per_year
           FROM all_account_info
           WHERE purchase_value IS NOT NULL AND purchase_value > 0
             AND IFNULL(quantity, 0) > 0
             AND profile_id IN ({placeholders})
           GROUP BY ticker
           ORDER BY ticker""",
        profile_ids,
    ).fetchall()
    holding_columns = [
        "ticker", "description", "classification_type", "quantity",
        "current_price", "div", "div_frequency", "current_annual_yield",
        "estim_payment_per_year",
    ]
    df = pd.DataFrame([dict(r) for r in rows], columns=holding_columns)
    one_time = _app._one_time_distribution_tickers(conn)
    if one_time and not df.empty:
        df.loc[df["ticker"].astype(str).str.upper().isin(one_time), "div"] = 0.0

    # Enrich with category names
    try:
        cat_map_rows = conn.execute(
            "SELECT tc.ticker, c.name AS category_name "
            "FROM ticker_categories tc "
            "JOIN categories c ON c.id = tc.category_id "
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

    # Categories list for filter UI
    cats = conn.execute(
        f"SELECT id, name FROM categories WHERE profile_id IN ({placeholders}) ORDER BY sort_order, name",
        profile_ids,
    ).fetchall()
    categories_list = [{"id": c["id"], "name": c["name"]} for c in cats]
    _app._attach_subcategories(conn, profile_ids, categories_list)
    sub_tickers = _app._subcategory_ticker_set(conn, profile_ids, filter_sub_ids)
    conn.close()

    # Apply category / sub-category filter
    if filter_categories or filter_sub_ids:
        df = df[df["category_name"].isin(filter_categories) | df["ticker"].isin(sub_tickers)]
    if df.empty and not custom_tickers_data:
        return jsonify(
            holdings=[],
            yearly_totals=[],
            ticker_yearly={},
            totals={},
            categories=categories_list,
        )

    # Coerce numerics
    for col in ["quantity", "current_price", "div", "current_annual_yield", "estim_payment_per_year"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    df["div_frequency"] = df["div_frequency"].fillna("").astype(str).str.strip()

    # New features: monthly contributions, targeted allocation, redirects
    monthly_contribution = max(0.0, float(data.get("monthly_contribution", 0)))
    contribution_targeted = bool(data.get("contribution_targeted", False))
    contribution_targets_list = [str(t).strip().upper() for t in data.get("contribution_targets", []) if str(t).strip()]
    redirects_list = data.get("redirects", [])
    redirect_map = {}  # source_ticker -> target_ticker
    for rd in redirects_list:
        src = str(rd.get("source", "")).strip().upper()
        tgt = str(rd.get("target", "")).strip().upper()
        if src and tgt and src != tgt:
            redirect_map[src] = tgt

    # Frequency multiplier (payments per year)
    freq_map = {
        "Monthly": 12, "M": 12, "Weekly": 52, "W": 52, "52": 52,
        "Bi-Weekly": 26, "BW": 26, "Quarterly": 4, "Q": 4,
        "Semi-Annual": 2, "SA": 2, "Annual": 1, "A": 1,
    }

    # Monthly payment schedule: which months each frequency pays in (1-indexed)
    # For weekly/bi-weekly, they pay every month with fractional payments
    month_pay_map = {
        12: list(range(1, 13)),          # Monthly: every month
        52: list(range(1, 13)),          # Weekly: every month (~4.33/month)
        26: list(range(1, 13)),          # Bi-Weekly: every month (~2.17/month)
        4:  [3, 6, 9, 12],              # Quarterly
        2:  [6, 12],                     # Semi-Annual
        1:  [12],                        # Annual
    }
    # Payments per month for each frequency
    payments_per_month = {
        12: 1, 52: 52 / 12, 26: 26 / 12, 4: 1, 2: 1, 1: 1,
    }

    # Build ticker info list
    tickers_info = []
    for _, row in df.iterrows():
        ticker = row["ticker"]
        shares = float(row["quantity"])
        price = float(row["current_price"]) if row["current_price"] > 0 else 0
        div_per_share = float(row["div"]) if row["div"] > 0 else 0
        freq_str = row["div_frequency"]
        freq = freq_map.get(freq_str, 0)
        annual_yield = float(row["current_annual_yield"]) if row["current_annual_yield"] else 0

        if div_per_share == 0 and shares > 0 and freq > 0:
            est_annual = float(row["estim_payment_per_year"])
            if est_annual > 0:
                div_per_share = est_annual / (shares * freq)

        # Apply investment override: recalculate shares from dollar amount
        if ticker in investment_overrides and price > 0:
            override_amt = max(0.0, float(investment_overrides[ticker]))
            shares = override_amt / price

        if ticker in drip_overrides:
            reinvest_pct = max(0.0, min(100.0, float(drip_overrides[ticker])))
        elif drip_default is not None:
            reinvest_pct = max(0.0, min(100.0, float(drip_default)))
        else:
            reinvest_pct = 0.0

        tickers_info.append({
            "ticker": ticker,
            "description": row.get("description", ""),
            "category": row.get("category_name", "Other"),
            "shares": shares,
            "price": price,
            "div_per_share": div_per_share,
            "freq_str": freq_str,
            "freq": freq,
            "annual_yield": annual_yield,
            "reinvest_pct": reinvest_pct,
        })

    # Add custom tickers (not in portfolio) for comparison
    existing_tickers = {t["ticker"] for t in tickers_info}
    for ct in custom_tickers_data:
        sym = str(ct.get("ticker", "")).strip().upper()
        if not sym or sym in existing_tickers:
            continue
        ct_price = float(ct.get("price", 0))
        ct_div = float(ct.get("div_per_share", 0))
        ct_freq_str = str(ct.get("freq_str", "Q"))
        ct_freq = freq_map.get(ct_freq_str, 0)
        if sym in investment_overrides and ct_price > 0:
            ct_shares = max(0.0, float(investment_overrides[sym])) / ct_price
        else:
            ct_shares = 0  # default to $0 invested for tickers not owned
        ct_reinvest = float(drip_overrides.get(sym, drip_default if drip_default is not None else 0))
        ct_annual_yield = (ct_div * ct_freq / ct_price) if ct_price > 0 and ct_freq > 0 else 0
        tickers_info.append({
            "ticker": sym,
            "description": ct.get("description", sym),
            "category": "Custom",
            "shares": ct_shares,
            "price": ct_price,
            "div_per_share": ct_div,
            "freq_str": ct_freq_str,
            "freq": ct_freq,
            "annual_yield": ct_annual_yield,
            "reinvest_pct": ct_reinvest,
        })
        existing_tickers.add(sym)

    # Build lookup maps
    ticker_list = [t["ticker"] for t in tickers_info]
    idx = {t["ticker"]: i for i, t in enumerate(tickers_info)}
    prices = {t["ticker"]: t["price"] for t in tickers_info}

    # Current state
    proj_shares = {t["ticker"]: t["shares"] for t in tickers_info}
    new_shares_drip = {t: 0.0 for t in ticker_list}
    new_shares_contrib = {t: 0.0 for t in ticker_list}
    new_shares_redirect_in = {t: 0.0 for t in ticker_list}

    # Year 0 = current state
    yearly_data = {yr: {} for yr in range(0, years + 1)}
    for t in tickers_info:
        tk = t["ticker"]
        annual_income = t["div_per_share"] * t["freq"] * t["shares"]
        yearly_data[0][tk] = {"shares": round(t["shares"], 4), "annual_income": round(annual_income, 2)}

    # Determine contribution-eligible tickers (min $0.50 price to avoid penny-stock distortion)
    # Exclude tickers with 0% reinvest unless explicitly targeted
    MIN_CONTRIB_PRICE = 0.50
    reinvest_by_ticker = {t["ticker"]: t["reinvest_pct"] for t in tickers_info}
    if contribution_targeted and contribution_targets_list:
        contrib_eligible = [t for t in contribution_targets_list if t in idx and prices.get(t, 0) >= MIN_CONTRIB_PRICE]
    else:
        contrib_eligible = [t for t in ticker_list if prices.get(t, 0) >= MIN_CONTRIB_PRICE and reinvest_by_ticker.get(t, 100) > 0]

    # Month-based simulation
    for yr in range(1, years + 1):
        for month in range(1, 13):
            # Step 1: Process dividend payments
            redirect_buys = {}  # target_ticker -> dollar amount to buy
            for ti in tickers_info:
                tk = ti["ticker"]
                freq = ti["freq"]
                if freq <= 0 or prices[tk] <= 0 or ti["div_per_share"] <= 0:
                    continue
                pay_months = month_pay_map.get(freq, [])
                if month not in pay_months:
                    continue
                ppm = payments_per_month.get(freq, 1)
                dividend = ti["div_per_share"] * proj_shares[tk] * ppm
                reinvest_amt = dividend * ti["reinvest_pct"] / 100.0

                if tk in redirect_map:
                    target = redirect_map[tk]
                    if target in idx and prices.get(target, 0) > 0:
                        redirect_buys[target] = redirect_buys.get(target, 0) + reinvest_amt
                    # Source ticker doesn't get new shares from its own dividends
                else:
                    new_sh = reinvest_amt / prices[tk]
                    proj_shares[tk] += new_sh
                    new_shares_drip[tk] += new_sh

            # Apply redirect buys
            for target, amt in redirect_buys.items():
                new_sh = amt / prices[target]
                proj_shares[target] += new_sh
                new_shares_redirect_in[target] += new_sh

            # Step 2: Monthly contribution
            if monthly_contribution > 0 and contrib_eligible:
                per_ticker = monthly_contribution / len(contrib_eligible)
                for t in contrib_eligible:
                    new_sh = per_ticker / prices[t]
                    proj_shares[t] += new_sh
                    new_shares_contrib[t] += new_sh

        # Record year-end state
        for ti in tickers_info:
            tk = ti["ticker"]
            yr_income = ti["div_per_share"] * ti["freq"] * proj_shares[tk]
            yearly_data[yr][tk] = {"shares": round(proj_shares[tk], 4), "annual_income": round(yr_income, 2)}

    # Build holdings output
    holdings_out = []
    for ti in tickers_info:
        tk = ti["ticker"]
        total_new = new_shares_drip[tk] + new_shares_contrib[tk] + new_shares_redirect_in[tk]
        proj_annual_income = ti["div_per_share"] * ti["freq"] * proj_shares[tk]
        annual_income_now = ti["div_per_share"] * ti["freq"] * ti["shares"]

        redirect_target = redirect_map.get(tk)

        holdings_out.append({
            "ticker": tk,
            "description": ti["description"],
            "category": ti["category"],
            "shares": round(ti["shares"], 4),
            "price": _clean(round(ti["price"], 2)),
            "div_per_share": _clean(round(ti["div_per_share"], 4)),
            "frequency": ti["freq_str"],
            "yield_pct": _clean(round(ti["annual_yield"] * 100, 2)),
            "reinvest_pct": round(ti["reinvest_pct"], 1),
            "projected_shares": round(proj_shares[tk], 4),
            "projected_annual_income": round(proj_annual_income, 2),
            "current_annual_income": round(annual_income_now, 2),
            "new_shares": round(total_new, 4),
            "new_shares_drip": round(new_shares_drip[tk], 4),
            "new_shares_contribution": round(new_shares_contrib[tk], 4),
            "new_shares_redirect_in": round(new_shares_redirect_in[tk], 4),
            "redirect_target": redirect_target,
        })

    # Build yearly totals for chart
    yearly_totals = []
    for yr in range(0, years + 1):
        total_income = sum(yearly_data[yr][tk]["annual_income"] for tk in ticker_list)
        total_shares_added = 0
        if yr > 0:
            for tk in ticker_list:
                total_shares_added += yearly_data[yr][tk]["shares"] - yearly_data[yr - 1][tk]["shares"]
        yearly_totals.append({
            "year": yr,
            "annual_income": round(total_income, 2),
            "new_shares_this_year": round(total_shares_added, 4),
        })

    # Per-ticker yearly series for stacked chart
    ticker_yearly = {}
    for tk in ticker_list:
        ticker_yearly[tk] = [{"year": yr, "annual_income": yearly_data[yr][tk]["annual_income"]} for yr in range(0, years + 1)]

    current_total = sum(h["current_annual_income"] for h in holdings_out)
    projected_total = sum(h["projected_annual_income"] for h in holdings_out)
    total_new = sum(h["new_shares"] for h in holdings_out)
    total_contrib_shares = sum(h["new_shares_contribution"] for h in holdings_out)

    totals = {
        "current_annual_income": round(current_total, 2),
        "projected_annual_income": round(projected_total, 2),
        "income_growth_pct": round((projected_total / current_total - 1) * 100, 2) if current_total > 0 else 0,
        "total_new_shares": round(total_new, 4),
        "total_contributions": round(monthly_contribution * 12 * years, 2),
        "contribution_new_shares": round(total_contrib_shares, 4),
        "years": years,
    }

    return jsonify(
        holdings=holdings_out,
        yearly_totals=yearly_totals,
        ticker_yearly=ticker_yearly,
        totals=totals,
        categories=categories_list,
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
