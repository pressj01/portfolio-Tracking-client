"""Income Growth Simulator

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


# ── Income Growth Simulator ───────────────────────────────────────────────────

@_route("/api/analytics/income-growth-sim", methods=["POST"])
def income_growth_sim():
    """Project how portfolio income changes over time with scenario growth rates."""
    import math
    from datetime import datetime, timedelta

    def _safe(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 2)
        except (TypeError, ValueError):
            return None

    data = request.get_json(force=True) or {}
    years = max(1, min(20, int(data.get("years", 5))))
    market_type = data.get("market_type", "neutral")
    monthly_contribution = max(0.0, float(data.get("monthly_contribution", 0)))
    reinvest_pct = max(0.0, min(100.0, float(data.get("reinvest_pct", 0))))
    reinvest_frac = reinvest_pct / 100.0  # fraction of each distribution that is reinvested
    use_monte_carlo = bool(data.get("monte_carlo", False))

    holdings_override = data.get("holdings_override")  # optional [{ticker, shares, price, div_per_share, freq_str, description}]

    scenario_key = market_type if market_type in {"bullish", "neutral", "bearish"} else "neutral"

    def _scenario_factors(month):
        """Return distribution and price factors for a realistic scenario path."""
        y = max(0.0, month / 12.0)
        if scenario_key == "bullish":
            # Expansion: price leads, income improves, but yield does not explode.
            return (1.04 ** y, 1.08 ** y)
        if scenario_key == "bearish":
            # Recession/bear: first year shock, then gradual recovery from the
            # lower base. Distributions fall harder than price in the shock.
            if month <= 12:
                phase = month / 12.0
                return (0.65 ** phase, 0.75 ** phase)
            recovery_years = (month - 12) / 12.0
            return (0.65 * (1.04 ** recovery_years), 0.75 * (1.08 ** recovery_years))
        # Neutral/base case: modest nominal growth in both income and price.
        return (1.01 ** y, 1.03 ** y)

    def _scenario_monthly_rates(month):
        """Expected month-over-month factor changes for Monte Carlo bias."""
        prev_div, prev_price = _scenario_factors(month)
        next_div, next_price = _scenario_factors(month + 1)
        div_rate = (next_div / prev_div - 1) if prev_div > 0 else 0.0
        price_rate = (next_price / prev_price - 1) if prev_price > 0 else 0.0
        return div_rate, price_rate

    def _adjusted_dps(h, div_factor, price_factor):
        """Apply the scenario distribution path to the holding's per-share payout.

        No yield ceiling is applied: option-income funds sustain high
        distribution rates, so we let the per-share distribution follow the
        scenario growth path directly rather than haircutting high yields.
        """
        return h["div_per_share"] * div_factor

    # Frequency maps (same as drip_projection)
    freq_map = {
        "Monthly": 12, "M": 12, "Weekly": 52, "W": 52, "52": 52,
        "Bi-Weekly": 26, "BW": 26, "Quarterly": 4, "Q": 4,
        "Semi-Annual": 2, "SA": 2, "Annual": 1, "A": 1,
    }
    month_pay_map = {
        12: list(range(1, 13)), 52: list(range(1, 13)), 26: list(range(1, 13)),
        4: [3, 6, 9, 12], 2: [6, 12], 1: [12],
    }
    payments_per_month = {12: 1, 52: 52/12, 26: 26/12, 4: 1, 2: 1, 1: 1}

    if holdings_override is not None:
        # Use caller-provided holdings instead of DB query (including empty filter)
        one_time_override = _app._one_time_distribution_tickers()
        holdings = []
        total_value = 0.0
        for ho in holdings_override:
            freq = freq_map.get((ho.get("freq_str") or "").strip(), 0)
            shares = float(ho.get("shares") or 0)
            price = float(ho.get("price") or 0)
            est = float(ho.get("estim_payment_per_year") or 0)
            dps = float(ho.get("div_per_share") or 0)
            if est > 0 and shares > 0 and freq > 0:
                dps = est / (shares * freq)
            if (ho.get("ticker") or "").upper() in one_time_override:
                dps = 0.0
            if shares <= 0 or price <= 0:
                continue
            total_value += price * shares
            is_reinvest = bool(ho.get("reinvest", False))
            drip_sh = float(ho.get("drip_shares") or 0)
            if drip_sh <= 0 and is_reinvest:
                drip_sh = shares
            holdings.append({
                "ticker": (ho.get("ticker") or "").upper(),
                "description": ho.get("description") or "",
                "shares": shares,
                "drip_shares": min(shares, drip_sh) if is_reinvest else 0.0,
                "price": price,
                "div_per_share": dps,
                "freq": freq,
                "freq_str": (ho.get("freq_str") or "").strip(),
                "reinvest": is_reinvest,
            })
        if not holdings:
            return jsonify(error="No valid holdings match the selected scope.")
    else:
        # Query holdings from DB (expand Owner to member accounts for exact DRIP split)
        _, pids = _app.get_profile_filter()
        conn = _app.get_connection()
        read_pids = _app._dividend_payment_profile_ids_for_read(conn, pids)

        def _query_sim_rows(target_pids):
            return conn.execute(
                """SELECT ticker, description, classification_type,
                          quantity, current_price, div, div_frequency,
                          current_annual_yield, estim_payment_per_year,
                          reinvest, drip_quantity
                   FROM all_account_info
                   WHERE IFNULL(quantity, 0) > 0
                     AND IFNULL(current_price, 0) > 0
                     AND profile_id IN ({})
                   ORDER BY ticker""".format(",".join("?" * len(target_pids))),
                target_pids,
            ).fetchall()

        rows = _query_sim_rows(read_pids)
        if not rows and list(read_pids) != list(pids):
            rows = _query_sim_rows(pids)
        one_time = _app._one_time_distribution_tickers(conn)
        conn.close()

        if not rows:
            return jsonify(error="No holdings found.")

        # Build holdings list (aggregate across profiles)
        holdings_map = {}
        for r in rows:
            t = r["ticker"]
            qty = float(r["quantity"] or 0)
            est = float(r["estim_payment_per_year"] or 0)
            reinv_y = (r["reinvest"] or "N").upper() == "Y"
            if t not in holdings_map:
                holdings_map[t] = {
                    "ticker": t,
                    "description": r["description"] or "",
                    "quantity": 0.0,
                    "current_price": float(r["current_price"] or 0),
                    "div_per_share": 0.0 if str(t).upper() in one_time else float(r["div"] or 0),
                    "freq_str": (r["div_frequency"] or "").strip(),
                    "estim_payment_per_year": 0.0,
                    "reinvest": False,
                    "drip_quantity": 0.0,
                }
            holdings_map[t]["quantity"] += qty
            holdings_map[t]["estim_payment_per_year"] += est
            if reinv_y:
                holdings_map[t]["reinvest"] = True
                holdings_map[t]["drip_quantity"] += qty

        holdings = []
        total_value = 0.0
        for h in holdings_map.values():
            freq = freq_map.get(h["freq_str"], 0)
            dps = h["div_per_share"]
            if h["estim_payment_per_year"] > 0 and h["quantity"] > 0 and freq > 0:
                dps = h["estim_payment_per_year"] / (h["quantity"] * freq)
            total_value += h["current_price"] * h["quantity"]
            has_drip = h["reinvest"] if reinvest_pct > 0 else False
            drip_sh = min(h["quantity"], h["drip_quantity"]) if has_drip else 0.0
            holdings.append({
                "ticker": h["ticker"],
                "description": h["description"],
                "shares": h["quantity"],
                "drip_shares": drip_sh,
                "price": h["current_price"],
                "div_per_share": dps,
                "freq": freq,
                "freq_str": h["freq_str"],
                "reinvest": has_drip,
            })

    if total_value <= 0:
        return jsonify(error="Portfolio has no value.")

    # Allocation weights for monthly contributions
    weights = {}
    eligible = [h for h in holdings if h["price"] >= 0.50 and h["freq"] > 0]
    if eligible:
        elig_value = sum(h["price"] * h["shares"] for h in eligible)
        for h in eligible:
            weights[h["ticker"]] = (h["price"] * h["shares"]) / elig_value if elig_value > 0 else 0

    total_months = years * 12
    final_div_factor, _ = _scenario_factors(total_months)
    now = datetime.now()
    start_year = now.year
    start_month = now.month

    def _month_label(m):
        """Return calendar month (1-12) and label string for simulation month m (1-based)."""
        total_m = start_month + m
        y = start_year + (total_m - 1) // 12
        cm = ((total_m - 1) % 12) + 1
        month_names = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
        return cm, f"{month_names[cm - 1]} {y}"

    # ── Deterministic simulation ──────────────────────────────────────────
    def _run_deterministic():
        monthly_series = []
        annual_series = []
        # Track per-holding state: total shares and DRIP-eligible shares separately
        sim_shares = {h["ticker"]: h["shares"] for h in holdings}
        sim_drip_shares = {h["ticker"]: h.get("drip_shares", h["shares"] if h.get("reinvest") else 0.0) for h in holdings}
        contrib_shares = {h["ticker"]: 0.0 for h in holdings}
        prev_income = None

        for m in range(1, total_months + 1):
            cal_month, label = _month_label(m)
            growth_factor, price_factor = _scenario_factors(m)

            # Monthly contribution: buy shares at drifted prices
            if monthly_contribution > 0 and weights:
                for tk, w in weights.items():
                    alloc = monthly_contribution * w
                    h_ref = next(h for h in holdings if h["ticker"] == tk)
                    adj_price = h_ref["price"] * price_factor
                    if adj_price > 0:
                        new_sh = alloc / adj_price
                        sim_shares[tk] += new_sh
                        contrib_shares[tk] += new_sh
                        if h_ref.get("reinvest"):
                            sim_drip_shares[tk] += new_sh

            # Calculate income for this month and DRIP reinvest
            month_income = 0.0
            month_income_existing = 0.0
            month_income_contrib = 0.0
            drip_buys = {}  # ticker -> dividend dollars to reinvest
            for h in holdings:
                tk = h["ticker"]
                freq = h["freq"]
                if freq <= 0 or h["div_per_share"] <= 0:
                    continue
                # Spread annual income evenly across 12 months for display
                adj_dps = _adjusted_dps(h, growth_factor, price_factor)
                annual_inc = adj_dps * sim_shares[tk] * freq
                monthly_inc = annual_inc / 12
                annual_inc_existing = adj_dps * h["shares"] * freq
                monthly_inc_existing = annual_inc_existing / 12
                month_income += monthly_inc
                month_income_existing += monthly_inc_existing
                month_income_contrib += (monthly_inc - monthly_inc_existing)
                # DRIP: only reinvest dividends from DRIP-eligible shares
                pay_months = month_pay_map.get(freq, [])
                if cal_month in pay_months and h.get("reinvest"):
                    ppm = payments_per_month.get(freq, 1)
                    drip_amt = adj_dps * sim_drip_shares[tk] * ppm * reinvest_frac
                    drip_buys[tk] = drip_amt

            # DRIP: reinvest dividends back into the same holdings
            if drip_buys:
                for tk, drip_amt in drip_buys.items():
                    h_ref = next(h for h in holdings if h["ticker"] == tk)
                    adj_price = h_ref["price"] * price_factor
                    if adj_price > 0:
                        new_sh = drip_amt / adj_price
                        sim_shares[tk] += new_sh
                        sim_drip_shares[tk] += new_sh
                        contrib_shares[tk] += new_sh

            monthly_series.append({
                "month": m,
                "label": label,
                "total_income": _safe(month_income),
                "income_from_existing": _safe(month_income_existing),
                "income_from_contributions": _safe(month_income_contrib),
                "total_shares": _safe(sum(sim_shares.values())),
                "p10": None, "p90": None,
            })

        # Compute trailing-12-month annualized income and changes
        for i, entry in enumerate(monthly_series):
            if i >= 11:
                t12 = sum(monthly_series[j]["total_income"] or 0 for j in range(i - 11, i + 1))
            else:
                # Not enough months yet — extrapolate from available
                partial = sum(monthly_series[j]["total_income"] or 0 for j in range(0, i + 1))
                t12 = partial / (i + 1) * 12
            entry["annualized_income"] = _safe(t12)

        prev_ann = None
        for idx, entry in enumerate(monthly_series):
            ann = entry["annualized_income"] or 0
            if idx < 12:
                # Trailing window not yet full — suppress noisy changes
                entry["change_dollar"] = None
                entry["change_pct"] = None
            elif prev_ann is not None:
                entry["change_dollar"] = _safe(ann - prev_ann)
                entry["change_pct"] = _safe((ann - prev_ann) / prev_ann * 100 if prev_ann > 0 else 0)
            else:
                entry["change_dollar"] = _safe(0)
                entry["change_pct"] = _safe(0)
            prev_ann = ann

        # Build annual series
        for yr in range(1, years + 1):
            start_idx = (yr - 1) * 12
            end_idx = yr * 12
            yr_months = monthly_series[start_idx:end_idx]
            yr_total = sum(m["total_income"] or 0 for m in yr_months)
            yr_existing = sum(m["income_from_existing"] or 0 for m in yr_months)
            yr_contrib = sum(m["income_from_contributions"] or 0 for m in yr_months)
            if yr == 1:
                prev_yr_total = sum(m["total_income"] or 0 for m in monthly_series[:12])
                # For year 1, compare against current annual income
                current_ann = sum(
                    h["div_per_share"] * h["freq"] * h["shares"]
                    for h in holdings if h["freq"] > 0
                )
                change_d = yr_total - current_ann
                change_p = (change_d / current_ann * 100) if current_ann > 0 else 0
            else:
                prev_start = (yr - 2) * 12
                prev_end = (yr - 1) * 12
                prev_yr_total = sum(m["total_income"] or 0 for m in monthly_series[prev_start:prev_end])
                change_d = yr_total - prev_yr_total
                change_p = (change_d / prev_yr_total * 100) if prev_yr_total > 0 else 0

            annual_series.append({
                "year": yr,
                "label": f"Year {yr}",
                "total_income": _safe(yr_total),
                "income_from_existing": _safe(yr_existing),
                "income_from_contributions": _safe(yr_contrib),
                "total_shares": (yr_months[-1].get("total_shares") if yr_months else None),
                "change_dollar": _safe(change_d),
                "change_pct": _safe(change_p),
                "p10": None, "p90": None,
            })

        return monthly_series, annual_series, sim_shares, contrib_shares

    # ── Monte Carlo simulation ────────────────────────────────────────────
    def _run_monte_carlo():
        import numpy as np
        N_PATHS = 300

        # Base div growth noise: sigma ~1.5% monthly for div changes
        div_sigma = 0.015
        # Price noise: sigma ~5% monthly
        price_sigma = 0.05

        # Run N_PATHS simulations
        # For each path, track monthly portfolio income
        np.random.seed(None)
        path_monthly_income = np.zeros((N_PATHS, total_months))
        path_monthly_existing = np.zeros((N_PATHS, total_months))
        path_monthly_contrib = np.zeros((N_PATHS, total_months))

        for p in range(N_PATHS):
            sim_shares_p = {h["ticker"]: h["shares"] for h in holdings}
            sim_drip_shares_p = {h["ticker"]: h.get("drip_shares", h["shares"] if h.get("reinvest") else 0.0) for h in holdings}
            cum_div_factor = {h["ticker"]: 1.0 for h in holdings}
            cum_price_factor = {h["ticker"]: 1.0 for h in holdings}

            for m in range(total_months):
                cal_month, _ = _month_label(m + 1)

                # Random walk for div and price factors
                for h in holdings:
                    tk = h["ticker"]
                    monthly_div_bias, monthly_price_bias = _scenario_monthly_rates(m)
                    div_noise = np.random.normal(monthly_div_bias, div_sigma)
                    price_noise = np.random.normal(monthly_price_bias, price_sigma)
                    cum_div_factor[tk] *= (1 + div_noise)
                    cum_div_factor[tk] = max(cum_div_factor[tk], 0.1)  # floor at 10% of original
                    cum_price_factor[tk] *= (1 + price_noise)
                    cum_price_factor[tk] = max(cum_price_factor[tk], 0.1)

                # Monthly contribution
                if monthly_contribution > 0 and weights:
                    for tk, w in weights.items():
                        alloc = monthly_contribution * w
                        h_ref = next(h for h in holdings if h["ticker"] == tk)
                        adj_price = h_ref["price"] * cum_price_factor[tk]
                        if adj_price > 0:
                            sim_shares_p[tk] += alloc / adj_price

                # Income for this month (spread evenly across 12 months)
                month_inc = 0.0
                month_existing = 0.0
                mc_drip_buys = {}
                for h in holdings:
                    tk = h["ticker"]
                    freq = h["freq"]
                    if freq <= 0 or h["div_per_share"] <= 0:
                        continue
                    adj_dps = _adjusted_dps(h, cum_div_factor[tk], cum_price_factor[tk])
                    annual_inc = adj_dps * sim_shares_p[tk] * freq
                    monthly_inc = annual_inc / 12
                    annual_inc_existing = adj_dps * h["shares"] * freq
                    monthly_inc_existing = annual_inc_existing / 12
                    month_inc += monthly_inc
                    month_existing += monthly_inc_existing
                    # DRIP: only reinvest dividends from DRIP-eligible shares
                    pay_months = month_pay_map.get(freq, [])
                    if cal_month in pay_months and h.get("reinvest"):
                        ppm = payments_per_month.get(freq, 1)
                        drip_amt = adj_dps * sim_drip_shares_p[tk] * ppm * reinvest_frac
                        mc_drip_buys[tk] = drip_amt

                # DRIP reinvest
                if mc_drip_buys:
                    for tk, drip_amt in mc_drip_buys.items():
                        h_ref = next(h for h in holdings if h["ticker"] == tk)
                        adj_price = h_ref["price"] * cum_price_factor[tk]
                        if adj_price > 0:
                            new_sh = drip_amt / adj_price
                            sim_shares_p[tk] += new_sh
                            sim_drip_shares_p[tk] += new_sh

                path_monthly_income[p, m] = month_inc
                path_monthly_existing[p, m] = month_existing
                path_monthly_contrib[p, m] = month_inc - month_existing

        # Calculate percentiles
        median_income = np.median(path_monthly_income, axis=0)
        p10_income = np.percentile(path_monthly_income, 10, axis=0)
        p90_income = np.percentile(path_monthly_income, 90, axis=0)
        median_existing = np.median(path_monthly_existing, axis=0)
        median_contrib = np.median(path_monthly_contrib, axis=0)

        # Build monthly series
        monthly_series = []
        prev_income = None
        for m in range(total_months):
            _, label = _month_label(m + 1)
            inc = float(median_income[m])
            change_dollar = (inc - prev_income) if prev_income is not None else 0.0
            change_pct = (change_dollar / prev_income * 100) if prev_income and prev_income > 0 else 0.0
            monthly_series.append({
                "month": m + 1,
                "label": label,
                "total_income": _safe(inc),
                "income_from_existing": _safe(float(median_existing[m])),
                "income_from_contributions": _safe(float(median_contrib[m])),
                "change_dollar": _safe(change_dollar),
                "change_pct": _safe(change_pct),
                "p10": _safe(float(p10_income[m])),
                "p90": _safe(float(p90_income[m])),
            })
            prev_income = inc

        # Build annual series
        annual_series = []
        current_ann = sum(h["div_per_share"] * h["freq"] * h["shares"] for h in holdings if h["freq"] > 0)
        for yr in range(1, years + 1):
            s, e = (yr - 1) * 12, yr * 12
            yr_income = float(np.sum(median_income[s:e]))
            yr_existing = float(np.sum(median_existing[s:e]))
            yr_contrib = float(np.sum(median_contrib[s:e]))
            yr_p10 = float(np.sum(p10_income[s:e]))
            yr_p90 = float(np.sum(p90_income[s:e]))
            if yr == 1:
                change_d = yr_income - current_ann
                change_p = (change_d / current_ann * 100) if current_ann > 0 else 0
            else:
                ps, pe = (yr - 2) * 12, (yr - 1) * 12
                prev_yr = float(np.sum(median_income[ps:pe]))
                change_d = yr_income - prev_yr
                change_p = (change_d / prev_yr * 100) if prev_yr > 0 else 0

            annual_series.append({
                "year": yr,
                "label": f"Year {yr}",
                "total_income": _safe(yr_income),
                "income_from_existing": _safe(yr_existing),
                "income_from_contributions": _safe(yr_contrib),
                "change_dollar": _safe(change_d),
                "change_pct": _safe(change_p),
                "p10": _safe(yr_p10),
                "p90": _safe(yr_p90),
            })

        # Use deterministic for holdings end-state (MC median is complex per-ticker)
        _, _, sim_shares_det, contrib_shares_det = _run_deterministic()
        return monthly_series, annual_series, sim_shares_det, contrib_shares_det

    # Run selected mode
    if use_monte_carlo:
        monthly_series, annual_series, final_shares, contrib_shares = _run_monte_carlo()
    else:
        monthly_series, annual_series, final_shares, contrib_shares = _run_deterministic()

    # Current income
    current_annual = sum(h["div_per_share"] * h["freq"] * h["shares"] for h in holdings if h["freq"] > 0)
    current_monthly = current_annual / 12

    # Projected income (from last year of annual series)
    projected_annual = annual_series[-1]["total_income"] if annual_series else current_annual

    # Holdings detail
    holdings_out = []
    for h in holdings:
        tk = h["ticker"]
        start_ann = h["div_per_share"] * h["freq"] * h["shares"]
        end_shares = final_shares.get(tk, h["shares"])
        _, final_price_factor = _scenario_factors(total_months)
        end_ann = _adjusted_dps(h, final_div_factor, final_price_factor) * h["freq"] * end_shares
        growth_pct = ((end_ann / start_ann - 1) * 100) if start_ann > 0 else 0
        holdings_out.append({
            "ticker": tk,
            "description": h["description"],
            "shares_start": _safe(h["shares"]),
            "shares_end": _safe(end_shares),
            "shares_added": _safe(contrib_shares.get(tk, 0)),
            "frequency": h["freq_str"],
            "current_annual_income": _safe(start_ann),
            "projected_annual_income": _safe(end_ann),
            "growth_pct": _safe(growth_pct),
            "drip": h.get("reinvest", False),
            "drip_shares": _safe(h.get("drip_shares", 0)),
        })

    return jsonify(
        current_monthly_income=_safe(current_monthly),
        current_annual_income=_safe(current_annual),
        monthly_contribution=monthly_contribution,
        total_contributed=_safe(monthly_contribution * total_months),
        monte_carlo=use_monte_carlo,
        monthly_series=monthly_series,
        annual_series=annual_series,
        holdings=holdings_out,
        years=years,
        market_type=scenario_key,
        projected_annual_income=_safe(projected_annual),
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
