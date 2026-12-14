"""Portfolio Analytics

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


# ── Portfolio Analytics ─────────────────────────────────────────────────────────

def _portfolio_sharpe(weights, returns_df, risk_free_annual=0.05):
    import numpy as np
    port_ret = returns_df.dot(weights)
    daily_rf = risk_free_annual / 252
    excess = float(port_ret.mean()) - daily_rf
    std = float(port_ret.std())
    if std == 0:
        return 0.0
    return excess / std * np.sqrt(252)


def _portfolio_max_dd(weights, returns_df):
    port_ret = returns_df.dot(weights)
    cum = (1 + port_ret).cumprod()
    running_max = cum.cummax()
    dd = (cum - running_max) / running_max
    return float(dd.min())


def _portfolio_sortino(w, returns_df):
    """Annualized Sortino ratio for a portfolio with given weights."""
    import numpy as np
    r_p = returns_df.values @ w
    rf_daily = 0.05 / 252
    excess = r_p - rf_daily
    neg = r_p[r_p < 0]
    down_std = float(neg.std()) if len(neg) > 1 else 1e-6
    return (float(excess.mean()) / max(down_std, 1e-6)) * np.sqrt(252)


def _optimize_sharpe(returns_df, current_weights=None, weight_caps=None, turnover_penalty=0.15):
    """Maximize returns using 60% Sharpe + 40% Sortino blend.
    Respects current weights (partial sells), NAV caps, and turnover penalty.
    """
    import numpy as np
    from scipy.optimize import minimize
    n = returns_df.shape[1]
    if current_weights is None:
        current_weights = np.ones(n) / n
    cw = np.array(current_weights)
    if weight_caps is None:
        weight_caps = [0.40] * n
    bounds = []
    for i in range(n):
        cap = weight_caps[i]
        if cap <= 0:
            bounds.append((0.0, 0.0))
        else:
            floor = cw[i] * 0.25 if cw[i] > 0.005 else 0.0
            bounds.append((floor, min(cap, 0.40)))
    n_current = int(np.sum(cw > 0.005))
    def neg_objective(w):
        sharpe = _portfolio_sharpe(w, returns_df)
        sortino = _portfolio_sortino(w, returns_df)
        norm_sharpe = min(max(sharpe, 0), 4) / 4.0
        norm_sortino = min(max(sortino, 0), 6) / 6.0
        score = 0.6 * norm_sharpe + 0.4 * norm_sortino
        turnover = float(np.sum(np.abs(w - cw)))
        n_active = float(np.sum(w > 0.005))
        diversification_loss = max(0, n_current - n_active) * 0.01
        return -(score - turnover_penalty * turnover - diversification_loss)
    constraints = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    init = _clamp_and_normalize(cw, bounds)
    best = None
    starts = [init]
    rng = np.random.default_rng(42)
    for _ in range(4):
        d = rng.dirichlet(np.ones(n))
        starts.append(_clamp_and_normalize(d, bounds))
    for w0 in starts:
        try:
            res = minimize(neg_objective, w0, method="SLSQP", bounds=bounds,
                           constraints=constraints, options={"maxiter": 1000})
            if res.success and (best is None or res.fun < best.fun):
                best = res
        except Exception:
            pass
    if best is None:
        return init
    return _clamp_and_normalize(best.x, bounds)


def _compute_nav_erosion(close_df, tickers, trading_days=252, eligible=None):
    """Compute structural NAV erosion proxy for eligible high-risk income products.

    Non-candidates get 0 so ordinary stocks, broad/dividend ETFs, BDCs, and
    normal preferred funds do not get penalized as NAV erosion. ``eligible``
    replaces that name-based gate with an explicit set — Analytics passes the
    funds the shared NAV assessment flags, so NAV lag is never penalized.
    """
    import numpy as np
    erosion = {}
    for t in tickers:
        if (t not in eligible) if eligible is not None else not _app._is_nav_erosion_candidate(t):
            erosion[t] = 0.0
            continue
        if t not in close_df.columns:
            erosion[t] = 0.0
            continue
        s = close_df[t].dropna()
        if len(s) < 2:
            erosion[t] = 0.0
            continue
        total_ret = float(s.iloc[-1] / s.iloc[0]) - 1.0
        n_days = len(s)
        ann_ret = (1 + total_ret) ** (trading_days / max(n_days, 1)) - 1.0
        erosion[t] = min(ann_ret, 0.0)
    return erosion


def _adjust_yields_for_nav(yields, nav_returns, tickers):
    """Produce effective yields: yield + nav_return (clamped so minimum is 0).
    A fund yielding 40% but losing 30% NAV has effective yield of 10%.
    A fund yielding 5% with 10% NAV growth keeps its 5% yield (we don't boost beyond raw yield)."""
    import numpy as np
    adjusted = []
    for i, t in enumerate(tickers):
        raw_yield = yields[i]
        nav_ret = nav_returns.get(t, 0.0)
        if nav_ret < 0:
            # Penalize: effective yield = raw yield + nav return (which is negative)
            eff = max(raw_yield + nav_ret, 0.0)
        else:
            # Don't boost yield for price appreciation — that's captured by Sharpe/returns
            eff = raw_yield
        adjusted.append(eff)
    return adjusted


def _nav_weight_caps(nav_returns, tickers, severe=-0.30, moderate=-0.15):
    """Return per-ticker upper weight bounds based on NAV erosion severity.
    Severe erosion (>30% annualized loss): cap at 5%
    Moderate erosion (>15%): cap at 15%
    Otherwise: up to 100%"""
    caps = []
    for t in tickers:
        nav = nav_returns.get(t, 0.0)
        if nav <= severe:
            caps.append(0.05)
        elif nav <= moderate:
            caps.append(0.15)
        else:
            caps.append(1.0)
    return caps


def _clamp_and_normalize(w, bounds):
    """Enforce bounds and renormalize weights."""
    import numpy as np
    w = np.array(w, dtype=float)
    for i, (lo, hi) in enumerate(bounds):
        w[i] = max(lo, min(hi, w[i]))
    s = w.sum()
    if s > 0:
        w = w / s
        # Re-clamp after normalization (may shift slightly)
        for i, (lo, hi) in enumerate(bounds):
            w[i] = max(lo, min(hi, w[i]))
    return w


def _portfolio_income_score(w, returns_df_values, mu, rf_daily=0.05/252):
    """Composite quality score from Sortino, Omega, Calmar, Ulcer Index.
    All inputs are numpy arrays for speed. Returns 0-1 score (higher = better).
    """
    import numpy as np
    r_p = returns_df_values @ w
    n_days = len(r_p)
    if n_days < 30:
        return 0.0
    # Sortino
    excess_daily = r_p - rf_daily
    neg = r_p[r_p < 0]
    down_std = float(neg.std()) if len(neg) > 1 else 1e-6
    sortino = (float(excess_daily.mean()) / max(down_std, 1e-6)) * np.sqrt(252)
    norm_sortino = max(0, min(sortino, 4)) / 4.0
    # Omega
    gains = float(excess_daily[excess_daily > 0].sum())
    losses = abs(float(excess_daily[excess_daily <= 0].sum()))
    omega = gains / max(losses, 1e-8)
    norm_omega = max(0, min(omega, 3) - 0.5) / 2.5
    # Calmar
    cum = np.cumprod(1 + r_p)
    ann_ret = float(cum[-1] ** (252 / n_days) - 1)
    running_max = np.maximum.accumulate(cum)
    dd = (cum - running_max) / np.where(running_max > 0, running_max, 1)
    mdd = abs(float(dd.min()))
    calmar = ann_ret / max(mdd, 1e-6) if ann_ret > 0 else 0
    norm_calmar = max(0, min(calmar, 5)) / 5.0
    # Ulcer Index (lower = better)
    pct_dd = ((cum - running_max) / np.where(running_max > 0, running_max, 1)) * 100
    ulcer = float(np.sqrt((pct_dd ** 2).mean()))
    norm_ulcer = 1.0 - max(0, min(ulcer, 30)) / 30.0
    # Weighted composite: Ulcer 30%, Calmar 25%, Omega 25%, Sortino 20%
    return 0.30 * norm_ulcer + 0.25 * norm_calmar + 0.25 * norm_omega + 0.20 * norm_sortino


def _optimize_income(returns_df, yields, current_weights=None, weight_caps=None, turnover_penalty=0.2, nav_penalties=None):
    """Maximize income: blend yield and income-quality score (Sortino/Omega/Calmar/Ulcer).
    Uses 5 optimizer starts and a 20% per-holding cap to force diversification.
    nav_penalties: per-ticker penalty for NAV erosion.
    """
    import numpy as np
    from scipy.optimize import minimize
    n = returns_df.shape[1]
    mu = returns_df.mean().values * 252
    yields_arr = np.array(yields)
    target_yield = 0.15  # normalize against 15% target, not max ticker yield
    if current_weights is None:
        current_weights = np.ones(n) / n
    cw = np.array(current_weights)
    nav_pen = np.array(nav_penalties) if nav_penalties is not None else np.zeros(n)
    # Build bounds: partial sells (floor at 25% of current), zero-cap respected, 20% per-holding cap
    if weight_caps is None:
        weight_caps = [0.20] * n
    bounds = []
    for i in range(n):
        cap = weight_caps[i]
        if cap <= 0:
            bounds.append((0.0, 0.0))
        else:
            floor = cw[i] * 0.25 if cw[i] > 0.005 else 0.0
            bounds.append((floor, min(cap, 0.20)))
    n_current = int(np.sum(cw > 0.005))
    # Precompute returns matrix for income score
    ret_vals = returns_df.values
    ret_mu = mu  # already computed above
    # Income-focused blend: 70% yield, 30% income quality (Sortino/Omega/Calmar/Ulcer)
    import math
    blend = 0.7
    def neg_objective(w):
        port_yield = float(yields_arr @ w)
        # Log-scale: always rewards more yield but with diminishing returns
        # At 15%→0.69, 30%→1.10, 50%→1.50 — prevents extreme yields from dominating
        norm_yield = math.log(1.0 + port_yield / target_yield) if port_yield > 0 else 0.0
        quality = _portfolio_income_score(w, ret_vals, ret_mu)
        nav_cost = float(w.dot(nav_pen))
        turnover = float(np.sum(np.abs(w - cw)))
        n_active = float(np.sum(w > 0.005))
        diversification_loss = max(0, n_current - n_active) * 0.03
        hhi = float((w ** 2).sum())
        concentration_penalty = hhi * 0.15
        return -(blend * norm_yield + (1.0 - blend) * quality - turnover_penalty * turnover - diversification_loss - nav_cost - concentration_penalty)
    constraints = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    init = _clamp_and_normalize(cw, bounds)
    best = None
    starts = [init]
    rng = np.random.default_rng(42)
    for _ in range(4):
        d = rng.dirichlet(np.ones(n))
        starts.append(_clamp_and_normalize(d, bounds))
    for w0 in starts:
        try:
            res = minimize(neg_objective, w0, method="SLSQP", bounds=bounds,
                           constraints=constraints, options={"maxiter": 500, "ftol": 1e-8})
            if res.success and (best is None or res.fun < best.fun):
                best = res
        except Exception:
            pass
    if best is None:
        return init
    return _clamp_and_normalize(best.x, bounds)


def _optimize_balanced(returns_df, yields, balance=0.5, current_weights=None, min_sharpe=0.8, max_dd=-0.20, weight_caps=None, turnover_penalty=0.3, nav_penalties=None):
    """Balanced optimization: slider controls yield vs safety blend.
    balance=1.0 → pure yield focus.
    balance=0.0 → pure safety focus (income quality: Sortino/Omega/Calmar/Ulcer).
    balance=0.5 → equal blend (default).
    Enforces quality floor penalty scaled by (1-balance), heavier turnover penalty.
    nav_penalties: per-ticker penalty for NAV erosion (higher = worse, 0 = no erosion).
    """
    import numpy as np
    from scipy.optimize import minimize
    n = returns_df.shape[1]
    yields_arr = np.array(yields)
    target_yield = 0.15  # normalize against 15% target, not max ticker yield
    if current_weights is None:
        current_weights = np.ones(n) / n
    cw = np.array(current_weights)
    mu = returns_df.mean().values * 252
    ret_vals = returns_df.values
    nav_pen = np.array(nav_penalties) if nav_penalties is not None else np.zeros(n)
    import math
    # Dynamic per-holding cap: 10% at safety end (balance=0), 20% at income end (balance=1)
    max_per_holding = 0.10 + 0.10 * balance
    if weight_caps is None:
        weight_caps = [max_per_holding] * n
    bounds = []
    for i in range(n):
        cap = weight_caps[i]
        if cap <= 0:
            bounds.append((0.0, 0.0))
        else:
            floor = cw[i] * 0.25 if cw[i] > 0.005 else 0.0
            bounds.append((floor, min(cap, max_per_holding)))
    n_current = int(np.sum(cw > 0.005))
    def neg_objective(w):
        port_yield = float(w.dot(yields_arr))
        # Log-scale: always rewards more yield but with diminishing returns
        norm_yield = math.log(1.0 + port_yield / target_yield) if port_yield > 0 else 0.0
        quality = _portfolio_income_score(w, ret_vals, mu)
        # NAV erosion penalty: scaled by balance (softer when income-focused)
        nav_scale = 1.0 - 0.5 * balance
        nav_cost = float(w.dot(nav_pen)) * nav_scale
        # Slider blend: balance toward yield, (1-balance) toward income quality
        blended = balance * norm_yield + (1.0 - balance) * quality
        # Safety penalty: quality floor enforced, scaled by safety focus
        safety_penalty = max(0, 0.4 - quality) * 2.0 * (1.0 - balance)
        turnover = float(np.sum(np.abs(w - cw)))
        n_active = float(np.sum(w > 0.005))
        diversification_loss = max(0, n_current - n_active) * 0.03
        hhi = float((w ** 2).sum())
        concentration_penalty = hhi * 0.15
        return -(blended - turnover_penalty * turnover - safety_penalty - diversification_loss - nav_cost - concentration_penalty)
    constraints = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    init = _clamp_and_normalize(cw, bounds)
    best = None
    starts = [init]
    rng = np.random.default_rng(42)
    for _ in range(3):
        d = rng.dirichlet(np.ones(n))
        starts.append(_clamp_and_normalize(d, bounds))
    for w0 in starts:
        try:
            res = minimize(neg_objective, w0, method="SLSQP", bounds=bounds,
                           constraints=constraints, options={"maxiter": 500, "ftol": 1e-8})
            if res.success and (best is None or res.fun < best.fun):
                best = res
        except Exception:
            pass
    if best is None:
        return init
    return _clamp_and_normalize(best.x, bounds)


def _before_after_comparison(returns_df, opt_weights, bench_ret,
                              port_metrics_before, curr_income, opt_income,
                              current_weights=None, nav_flagged=None,
                              available_tickers=None,
                              grade_returns_df=None, grade_tickers=None,
                              min_obs=None, grading_settings=None, reuse_unchanged=True):
    """Compute before/after grade, income, NAV-flagged share, and key metrics.
    Uses already-computed port_metrics and income values from the optimization branch
    so numbers match exactly what's shown in the optimization summary.
    If weights are essentially unchanged, reuses before metrics to avoid grading noise
    (unless reuse_unchanged is False: a grade target can be crossed by a small move).

    When grade_returns_df / grade_tickers are supplied, the "after" grade is computed
    on the SAME shared window and ticker universe as the "before" grade (port_metrics),
    so the score delta reflects the weight change alone rather than a different
    measurement window. Optimization still runs on the full ticker set."""
    import numpy as np
    from grading import MIN_RATIO_OBSERVATIONS, grade_portfolio
    grade_min_obs = MIN_RATIO_OBSERVATIONS if min_obs is None else min_obs
    pm = port_metrics_before or {}
    grade_before = pm.get("grade", {})

    # Share of the mix in funds the shared NAV assessment flags (the Dashboard
    # verdict's "holdings behind this reading"); lower is better.
    def _flagged_share(weights_arr):
        if nav_flagged is None or available_tickers is None:
            return None
        weights = np.array(weights_arr, dtype=float)
        total = float(weights.sum())
        if total <= 0:
            return None
        flagged = sum(float(weights[i]) for i, t in enumerate(available_tickers)
                      if i < len(weights) and t in nav_flagged)
        return round(flagged / total, 8)

    curr_flagged = _flagged_share(current_weights) if current_weights is not None else None
    opt_flagged = _flagged_share(opt_weights)

    before = {
        "grade": grade_before.get("overall", "—") if isinstance(grade_before, dict) else str(grade_before),
        "score": grade_before.get("score", 0) if isinstance(grade_before, dict) else 0,
        "breakdown": grade_before.get("breakdown", []) if isinstance(grade_before, dict) else [],
        "sharpe": pm.get("sharpe"),
        "sortino": pm.get("sortino"),
        "omega": pm.get("omega"),
        "calmar": pm.get("calmar"),
        "ulcer_index": pm.get("ulcer_index"),
        "max_drawdown": pm.get("max_drawdown"),
        "annual_income": round(curr_income, 2),
        "monthly_income": round(curr_income / 12, 2),
        "nav_flagged_share": curr_flagged,
    }
    # If weights barely changed (all within 0.5%), reuse before metrics — no real change
    if current_weights is not None and reuse_unchanged:
        max_change = float(np.max(np.abs(np.array(opt_weights) - np.array(current_weights)))) * 100
        if max_change < 0.5:
            return {"before": before, "after": dict(before)}
    # Grade "after" on the same shared window / ticker universe as "before" when
    # available, restricting & renormalizing the optimal weights to that universe.
    if grade_returns_df is not None and grade_tickers and available_tickers is not None:
        idx = {t: i for i, t in enumerate(available_tickers)}
        sub_w = np.array([opt_weights[idx[t]] for t in grade_tickers if t in idx], dtype=float)
        s = sub_w.sum()
        sub_w = sub_w / s if s > 0 else np.ones(len(grade_tickers)) / max(len(grade_tickers), 1)
        pm_after = grade_portfolio(
            grade_returns_df[grade_tickers], sub_w, bench_ret, min_obs=grade_min_obs,
            grading_settings=grading_settings,
        )
    else:
        pm_after = grade_portfolio(
            returns_df, opt_weights, bench_ret, min_obs=grade_min_obs,
            grading_settings=grading_settings,
        )
    return {
        "before": before,
        "after": {
            "grade": pm_after.get("grade", {}).get("overall", "—"),
            "score": pm_after.get("grade", {}).get("score", 0),
            "breakdown": pm_after.get("grade", {}).get("breakdown", []),
            "sharpe": pm_after.get("sharpe"),
            "sortino": pm_after.get("sortino"),
            "omega": pm_after.get("omega"),
            "calmar": pm_after.get("calmar"),
            "ulcer_index": pm_after.get("ulcer_index"),
            "max_drawdown": pm_after.get("max_drawdown"),
            "annual_income": round(opt_income, 2),
            "monthly_income": round(opt_income / 12, 2),
            "nav_flagged_share": opt_flagged,
        },
    }


def _enrich_weights_with_actions(weights_out, close_df, total_val, nav_returns=None, threshold=0.5):
    """Add action / dollar_change / shares_change / current_price / nav_change_pct to each weight dict.

    ``action`` is a direction code (BUY = model weight above current, SELL = below,
    HOLD = within ``threshold``), not a trade instruction. The client renders it as an
    illustrative Increase / Decrease / No change scenario, and ``shares_change`` is only
    the share equivalent of the dollar gap at the last close.
    """
    total_buy = 0.0
    total_sell = 0.0
    for w in weights_out:
        ticker = w["ticker"]
        change_pct = w["optimal_pct"] - w["current_pct"]
        dollar_change = round((change_pct / 100) * total_val, 2)
        price = 0.0
        if ticker in close_df.columns:
            s = close_df[ticker].dropna()
            if len(s) > 0:
                price = round(float(s.iloc[-1]), 2)
        shares = int(dollar_change / price) if price > 0 else 0
        if nav_returns:
            w["nav_change_pct"] = round(nav_returns.get(ticker, 0.0) * 100, 1)
        if abs(change_pct) < threshold:
            action = "HOLD"
        elif change_pct > 0:
            action = "BUY"
        else:
            action = "SELL"
        w["action"] = action
        w["dollar_change"] = dollar_change
        w["shares_change"] = shares
        w["current_price"] = price
        if action == "BUY":
            total_buy += dollar_change
        elif action == "SELL":
            total_sell += abs(dollar_change)
    summary = {
        "total_buy": round(total_buy, 2),
        "total_sell": round(total_sell, 2),
        "num_buys": sum(1 for w in weights_out if w["action"] == "BUY"),
        "num_sells": sum(1 for w in weights_out if w["action"] == "SELL"),
        "num_holds": sum(1 for w in weights_out if w["action"] == "HOLD"),
    }
    return weights_out, summary


def _build_efficient_frontier(returns_df, n_points=30):
    import numpy as np
    from scipy.optimize import minimize
    n = returns_df.shape[1]
    mean_ret = returns_df.mean().values * 252
    cov = returns_df.cov().values * 252
    ret_range = np.linspace(mean_ret.min(), mean_ret.max(), n_points)
    frontier = []
    for target in ret_range:
        def portfolio_vol(w):
            return np.sqrt(w @ cov @ w)
        constraints = [
            {"type": "eq", "fun": lambda w: w.sum() - 1},
            {"type": "eq", "fun": lambda w, t=target: w @ mean_ret - t},
        ]
        bounds = [(0, 1)] * n
        init = np.ones(n) / n
        result = minimize(portfolio_vol, init, method="SLSQP", bounds=bounds,
                          constraints=constraints, options={"maxiter": 500})
        if result.success:
            vol = float(np.sqrt(result.x @ cov @ result.x))
            ret = float(result.x @ mean_ret)
            frontier.append({"vol": round(vol * 100, 2), "ret": round(ret * 100, 2)})
    return frontier


GROWTH_ETFS = ["QQQ", "VOO", "VGT", "VUG", "SCHG", "IWF", "MGK", "QQQM", "XLK", "SMH"]


def _get_income_etfs():
    """Return built-in income candidates plus income-oriented holdings from the portfolio."""
    result = []
    seen = set()

    def _add(ticker):
        t = str(ticker or "").strip().upper()
        if t and t not in seen:
            seen.add(t)
            result.append(t)

    for t in _app.INCOME_ETFS:
        _add(t)

    # YieldMax family: include all known single-stock ETFs plus the broader
    # multi-ticker income funds that are not part of the single-stock set.
    for t in sorted(_app._get_single_stock_etfs()):
        _add(t)
    for t in ["YMAX", "YMAG", "ULTY", "LFGY", "SLTY", "BIGY", "FIVY"]:
        _add(t)

    income_keywords = [
        "income", "dividend", "yield", "covered call", "option income",
        "enhanced income", "premium income", "equity premium", "monthly",
        "preferred", "bdc", "reaves utility income",
    ]
    income_types = {"BDC", "REIT", "CEF"}

    try:
        conn = _app.get_connection()
        rows = conn.execute("""
            SELECT DISTINCT ticker, description, classification_type
            FROM all_account_info
            WHERE COALESCE(quantity, 0) > 0
        """).fetchall()
        conn.close()
        for row in rows:
            ticker = row["ticker"]
            desc = (row["description"] or "").lower()
            ctype = (row["classification_type"] or "").strip().upper()
            if ctype in income_types or any(k in desc for k in income_keywords):
                _add(ticker)
    except Exception:
        pass

    return result


@_route("/api/analytics/data", methods=["POST"])
def analytics_data():
    """Compute risk metrics, portfolio grade, charts and optional optimization."""
    import warnings, math
    import numpy as np
    import yfinance as yf
    from grading import (ticker_score, grade_portfolio, letter_grade,
                         min_observations_for_window, portfolio_returns_frame,
                         _sharpe, _sortino, _calmar, _omega,
                         _ulcer_index, _max_drawdown, _capture_ratios, _safe)
    warnings.filterwarnings("ignore")

    data = request.get_json(force=True, silent=True) or {}
    grading_settings = _app._request_grading_settings(data)
    tickers = [str(t).strip().upper() for t in data.get("tickers", []) if str(t).strip()]
    benchmark = str(data.get("benchmark", "SPY")).strip().upper()
    period = str(data.get("period", "1y") or "1y").strip().lower()
    mode = data.get("mode", "metrics")
    min_sharpe = float(data.get("min_sharpe", 0.8))
    max_dd = float(data.get("max_dd", -0.20))
    balance = float(data.get("balance", 0.5))

    if not tickers:
        return jsonify(error="No tickers provided."), 400

    valid_periods = {"1mo", "3mo", "6mo", "ytd", "1y", "2y", "5y", "max"}
    if period not in valid_periods:
        period = "1y"
    try:
        # Same calendar-month / YTD / 1Y boundaries as Dashboard, Growth, and
        # Total Return. yfinance's period="1mo" is a different window and the
        # hardcoded 30-day ratio floor then blanks every 1M card.
        period_range = _app._resolve_total_return_period(period)
    except ValueError:
        period_range = _app._resolve_total_return_period("1y")
        period = "1y"

    # Grade on the same equity calendar as Dashboard. NAV-benchmark symbols
    # (BTC-USD, ETH-USD, …) trade on weekends; those extra dates survive
    # dropna(how="all") and then pct_change().fillna(0) wipes Monday's equity
    # return, so a 3M Analytics grade can print F while Dashboard 3M prints C.
    all_dl = list(dict.fromkeys([*tickers, benchmark]))
    try:
        raw = _app._chunked_yf_download(
            " ".join(all_dl),
            **period_range["yf_kwargs"],
            auto_adjust=True,
            progress=False,
            threads=False,
        )
        if raw.empty:
            return jsonify(error="No price data returned."), 500
    except Exception as e:
        return jsonify(error=f"yfinance error: {str(e)}"), 500

    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].dropna(how="all") if "Close" in raw.columns.get_level_values(0) else pd.DataFrame()
    else:
        close = raw[["Close"]].dropna(how="all") if "Close" in raw.columns else pd.DataFrame()
        if not close.empty:
            close.columns = [all_dl[0]]
    grade_cols = [c for c in all_dl if c in getattr(close, "columns", [])]
    if grade_cols:
        close = close[grade_cols].dropna(how="all")

    # DB weights and yields — same holding gate as Dashboard.
    _is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        placeholders = ",".join("?" * len(pids))
        db_rows = conn.execute(
            "SELECT ticker, current_price, quantity, description, classification_type, "
            "       current_value, estim_payment_per_year, nav_erosion_scope, nav_benchmark_override "
            "FROM all_account_info "
            "WHERE current_value IS NOT NULL AND current_value > 0 AND quantity > 0 "
            f"AND profile_id IN ({placeholders})",
            pids,
        ).fetchall()
    except Exception:
        db_rows = []
    conn.close()

    db_df = pd.DataFrame([dict(r) for r in db_rows]) if db_rows else pd.DataFrame(columns=["ticker", "current_value", "estim_payment_per_year"])
    total_val = float(db_df["current_value"].sum()) if not db_df.empty else 1
    # A ticker can appear in several accounts/lots. Aggregate those rows before
    # calculating analytics weights; assigning directly here used to keep only
    # the final row for a ticker, which understated its weight and income.
    value_map = {}
    income_map = {}
    quantity_map = {}
    for _, r in db_df.iterrows():
        t = r["ticker"]
        cv = float(r["current_value"]) if pd.notna(r.get("current_value")) else 0
        ep = float(r["estim_payment_per_year"]) if pd.notna(r.get("estim_payment_per_year")) else 0
        qty = float(r["quantity"]) if pd.notna(r.get("quantity")) else 0
        value_map[t] = value_map.get(t, 0) + cv
        income_map[t] = income_map.get(t, 0) + ep
        quantity_map[t] = quantity_map.get(t, 0) + qty

    weight_map = {
        t: value / total_val if total_val > 0 else 0
        for t, value in value_map.items()
    }
    yield_map = {
        t: income_map.get(t, 0) / value if value > 0 else 0
        for t, value in value_map.items()
    }

    # NAV erosion and NAV lag come from the Dashboard's assessment (same
    # references, dates and per-fund finding as both NAV Erosion screens).
    # nav_flagged stays None if it can't run, and the optimizers then fall
    # back to their older price-only erosion gate.
    nav_summary = None
    nav_flagged = None
    try:
        nav_payload, nav_whole_portfolio = _app._analytics_nav_assessment(_is_agg, pids, tickers, period)
        nav_summary = _app._analytics_nav_summary(nav_payload, nav_whole_portfolio)
        nav_flagged = _app._nav_flagged_tickers(nav_payload)
    except Exception as exc:
        nav_summary = {"error": f"NAV assessment unavailable: {exc}"}

    bench_close = close[benchmark] if benchmark in close.columns else None
    bench_ret = bench_close.pct_change().dropna() if bench_close is not None else None

    def safe(v):
        if v is None:
            return None
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return None
        return v

    # Same window-scaled floor as Dashboard. A 1-month window is ~21 trading
    # days, so the default 30-observation ratio guard would skip every ticker
    # and return a blank analytics page.
    window_observations = max(len(close.index) - 1, 0)
    min_obs = min_observations_for_window(window_observations)
    window_too_short = min_obs is None
    effective_min_obs = min_obs if min_obs is not None else 10 ** 9

    # Per-ticker metrics
    metrics = []
    available_tickers = []
    for t in tickers:
        if t not in close.columns:
            continue
        tc = close[t].dropna()
        # Needs min_obs returns (n closes give n-1), or ticker_score scores 0.
        if len(tc) <= effective_min_obs:
            continue
        available_tickers.append(t)
        tr = tc.pct_change().dropna()
        score, sharpe_v, sortino_v, calmar_v, omega_v, mdd_v, dc_v, ulcer_v = ticker_score(
            tc, tr, bench_ret, min_obs=effective_min_obs,
            grading_settings=grading_settings,
        )
        uc_v, _ = (
            _capture_ratios(tr, bench_ret, min_obs=effective_min_obs)
            if bench_ret is not None else (None, None)
        )
        annual_ret = round(float(tr.mean() * 252) * 100, 2)
        annual_total_ret = round(annual_ret + yield_map.get(t, 0) * 100, 2)
        annual_vol = round(float(tr.std() * np.sqrt(252)) * 100, 2)
        metrics.append({
            "ticker": t,
            "weight": round(weight_map.get(t, 0) * 100, 2),
            "sharpe": safe(sharpe_v),
            "sortino": safe(sortino_v),
            "calmar": safe(calmar_v),
            "omega": safe(omega_v),
            "ulcer_index": safe(ulcer_v),
            "up_capture": safe(uc_v),
            "down_capture": safe(dc_v),
            "max_drawdown": round(mdd_v * 100, 2) if mdd_v is not None else None,
            "annual_ret": annual_ret,
            "annual_total_ret": annual_total_ret,
            "annual_vol": annual_vol,
            "score": round(score, 1),
            "grade": letter_grade(score, grading_settings),
            "annual_income": round(income_map.get(t, 0), 2),
        })

    # Portfolio-level metrics and grade
    port_metrics = {}
    result_corr = None
    result_dd = None
    grade_tickers = []
    graded_returns = pd.DataFrame()
    if len(available_tickers) >= 1:
        # Match Dashboard: adjusted prices, current-value weights, and zero
        # return on dates before a newer holding has its first quote. Pairwise
        # correlation below still uses the raw (unfilled) returns so a young
        # ticker is not treated as uncorrelated cash.
        ret_full = close[available_tickers].pct_change()
        grade_tickers = list(available_tickers)
        grade_excluded = []
        returns_df = portfolio_returns_frame(close[available_tickers])
        graded_returns = returns_df
        # Raw current-value dollars, same as Dashboard; grade_portfolio renormalizes.
        weights_arr = np.array([value_map.get(t, 0.0) for t in grade_tickers])

        pm = grade_portfolio(returns_df, weights_arr, bench_ret, min_obs=effective_min_obs,
                             grading_settings=grading_settings)
        port_metrics = {
            "sharpe": pm.get("sharpe"),
            "sortino": pm.get("sortino"),
            "calmar": pm.get("calmar"),
            "omega": pm.get("omega"),
            "ulcer_index": pm.get("ulcer_index"),
            "max_drawdown": pm.get("max_drawdown"),
            "up_capture": pm.get("up_capture"),
            "down_capture": pm.get("down_capture"),
            "capture_ratio": pm.get("capture_ratio"),
            "top_weight": pm.get("top_weight"),
            "effective_n": pm.get("effective_n"),
            "diversification_ratio": pm.get("diversification_ratio"),
            "n_holdings": len(available_tickers),
            "n_holdings_graded": len(grade_tickers),
            "grade_excluded": grade_excluded,
            "grade_window_days": int(len(returns_df)),
            "grade": pm.get("grade"),
            "total_value": round(total_val, 2),
            "est_annual_income": round(sum(income_map.values()), 2),
        }

        # Correlation matrix — pairwise complete observations, so each pair
        # uses its real overlap instead of fabricated zeros. Floor tracks the
        # selected window (1M cannot satisfy a 30-day pairwise minimum).
        corr_min_periods = min_obs if min_obs is not None else 2
        corr = ret_full.corr(min_periods=corr_min_periods)
        def _corr_cell(a, b):
            try:
                v = float(corr.loc[a, b])
                return round(v, 3) if v == v else None  # v != v → NaN
            except Exception:
                return None
        result_corr = {
            "labels": available_tickers,
            "matrix": [[_corr_cell(a, b) for b in available_tickers]
                       for a in available_tickers],
        }

        # Portfolio drawdown series. weights_arr is dollars and only
        # grade_portfolio normalizes it, so take fractions here too: the raw
        # dot product multiplied each daily return by the portfolio's value.
        # With nothing held the weights stay zero, as they do in the grade.
        weights_total = float(weights_arr.sum())
        weight_fractions = weights_arr / weights_total if weights_total > 0 else weights_arr
        port_daily = returns_df.dot(weight_fractions)
        # The returns start on the window's second date, so seat the curve at
        # 1.0 on its first: the chart spans the whole window, and a loss on
        # day one registers as a drawdown.
        port_cum = pd.concat([
            pd.Series([1.0], index=close.index[:1]),
            (1 + port_daily).cumprod(),
        ])
        roll_max = port_cum.cummax()
        drawdown_s = (port_cum / roll_max - 1)
        step = max(1, len(drawdown_s) // 200)
        dd_sampled = drawdown_s.iloc[::step]
        result_dd = {
            "dates": [d.strftime("%Y-%m-%d") for d in dd_sampled.index],
            "values": [round(float(v) * 100, 2) for v in dd_sampled.values],
        }

        # Portfolio risk/return point (for the Risk vs Return scatter)
        port_metrics["annual_ret"] = round(float(port_daily.mean() * 252) * 100, 2)
        port_metrics["annual_vol"] = round(float(port_daily.std() * np.sqrt(252)) * 100, 2)

    result = {"metrics": metrics, "portfolio_metrics": port_metrics,
              "nav_assessment": nav_summary,
              "window_too_short": window_too_short,
              "min_observations": min_obs,
              "window_observations": window_observations}

    # Benchmark risk/return point (for the Risk vs Return scatter)
    if bench_ret is not None and len(bench_ret) >= effective_min_obs:
        result["benchmark_point"] = {
            "ticker": benchmark,
            "annual_vol": round(float(bench_ret.std() * np.sqrt(252)) * 100, 2),
            "annual_ret": round(float(bench_ret.mean() * 252) * 100, 2),
        }

    # Data window — makes the analysis reproducible/interpretable. Scores are a
    # deterministic function of the price series in this window; they shift only
    # when the trailing window slides (new day) or the live intraday bar updates.
    try:
        used_index = close[available_tickers].dropna(how="all").index if available_tickers else close.index
        if len(used_index) > 0:
            result["data_window"] = {
                "period": period,
                "period_key": period_range.get("key"),
                "period_label": period_range.get("label"),
                "benchmark": benchmark,
                "start": used_index.min().strftime("%Y-%m-%d"),
                "end": used_index.max().strftime("%Y-%m-%d"),
                "requested_start": period_range.get("start_date"),
                "requested_end": period_range.get("end_date"),
                "trading_days": int(len(used_index)),
            }
    except Exception:
        pass

    if result_corr:
        result["correlation"] = result_corr
        result["drawdown_series"] = result_dd

    # Sector breakdown (parallel yf.Ticker.info fetch)
    try:
        from concurrent.futures import ThreadPoolExecutor
        def _fetch_sector(t):
            try:
                info = _app._yf_ticker(t).info
                return t, info.get("sector", info.get("category", "Other")), info.get("quoteType", "Unknown")
            except Exception:
                return t, "Unknown", "Unknown"
        with ThreadPoolExecutor(max_workers=8) as pool:
            sector_info = dict()
            type_info = dict()
            for t, sector, qtype in pool.map(lambda t: _fetch_sector(t), available_tickers):
                val = weight_map.get(t, 0) * 100 if weight_map else 100 / max(len(available_tickers), 1)
                sector_info[sector or "Unknown"] = sector_info.get(sector or "Unknown", 0) + val
                type_info[qtype or "Unknown"] = type_info.get(qtype or "Unknown", 0) + val
        result["sector_breakdown"] = {
            "by_sector": [{"label": k, "value": round(v, 2)} for k, v in sorted(sector_info.items(), key=lambda x: -x[1])],
            "by_type": [{"label": k, "value": round(v, 2)} for k, v in sorted(type_info.items(), key=lambda x: -x[1])],
        }
    except Exception:
        pass

    # Risk contribution breakdown
    if result_corr and weight_map and len(available_tickers) >= 2:
        try:
            w_arr = np.array([weight_map.get(t, 0) for t in available_tickers])
            w_sum = w_arr.sum()
            if w_sum > 0:
                w_arr = w_arr / w_sum
                cov_mat = returns_df.cov().values * 252
                port_vol = float(np.sqrt(w_arr @ cov_mat @ w_arr))
                if port_vol > 0:
                    mctr = cov_mat @ w_arr / port_vol
                    risk_contrib = w_arr * mctr
                    rc_sum = risk_contrib.sum()
                    if rc_sum > 0:
                        pct_contrib = risk_contrib / rc_sum * 100
                        result["risk_contribution"] = [{"ticker": t, "pct": round(float(p), 2)} for t, p in zip(available_tickers, pct_contrib)]
        except Exception:
            pass

    # Detect portfolio type and suggest complementary ETFs
    if weight_map:
        weighted_yield = sum(yield_map.get(t, 0) * weight_map.get(t, 0) for t in weight_map)
        tickers_upper = [t.upper() for t in tickers]
        if weighted_yield > 0.05:
            result["portfolio_type"] = "income"
            result["suggested_growth"] = [t for t in GROWTH_ETFS if t not in tickers_upper]
        elif weighted_yield < 0.02:
            result["portfolio_type"] = "growth"
            result["suggested_income"] = [t for t in _get_income_etfs() if t not in tickers_upper]
        else:
            result["portfolio_type"] = "mixed"

    # Optimization modes
    if mode in ("optimize_returns", "optimize_income", "optimize_balanced", "target_grade") and (len(available_tickers) >= 2 or mode == "target_grade"):
        returns_df = close[available_tickers].pct_change().dropna()
        current_weights = np.array([weight_map.get(t, 0) for t in available_tickers])
        cw_sum = current_weights.sum()
        has_portfolio = cw_sum > 0  # True when user loaded real portfolio data
        if has_portfolio:
            current_weights = current_weights / cw_sum
        else:
            current_weights = np.ones(len(available_tickers)) / max(len(available_tickers), 1)

        # Erosion penalties apply only to funds the shared NAV assessment flags
        # (never NAV lag); the size of each still comes from its price decline.
        nav_returns = _compute_nav_erosion(close, available_tickers, eligible=nav_flagged)
        single_stock_etfs = _app._get_single_stock_etfs()

        if mode == "optimize_returns":
            ret_weight_caps = _nav_weight_caps(nav_returns, available_tickers)
            # Force sell single-stock ETFs — too risky for growth optimization
            for i, t in enumerate(available_tickers):
                if t in single_stock_etfs:
                    ret_weight_caps[i] = 0.0
            opt_w = _optimize_sharpe(returns_df, current_weights=current_weights, weight_caps=ret_weight_caps)
            frontier = _build_efficient_frontier(returns_df)
            opt_sharpe_val = _portfolio_sharpe(opt_w, returns_df)
            opt_sortino_val = _portfolio_sortino(opt_w, returns_df)
            curr_sharpe_val = _portfolio_sharpe(current_weights, returns_df)
            curr_sortino_val = _portfolio_sortino(current_weights, returns_df)
            mean_ret = float(returns_df.mean().values @ opt_w) * 252
            cov = returns_df.cov().values * 252
            opt_vol = float(np.sqrt(opt_w @ cov @ opt_w))
            curr_ret = float(returns_df.mean().values @ current_weights) * 252
            curr_vol = float(np.sqrt(current_weights @ cov @ current_weights))
            weights_out = [{"ticker": t, "current_pct": round(current_weights[i] * 100, 2),
                            "optimal_pct": round(opt_w[i] * 100, 2)} for i, t in enumerate(available_tickers)]
            weights_out, rebal_summary = _enrich_weights_with_actions(weights_out, close, total_val)
            opt_dict = {
                "weights": weights_out, "frontier": frontier,
                "optimal_point": {"vol": round(opt_vol * 100, 2), "ret": round(mean_ret * 100, 2)},
                "current_point": {"vol": round(curr_vol * 100, 2), "ret": round(curr_ret * 100, 2)},
                "summary": {"sharpe": round(opt_sharpe_val, 2), "sortino": round(opt_sortino_val, 2),
                             "curr_sharpe": round(curr_sharpe_val, 2), "curr_sortino": round(curr_sortino_val, 2),
                             "expected_return": round(mean_ret * 100, 2),
                             "expected_vol": round(opt_vol * 100, 2)},
                "rebalance_summary": rebal_summary,
            }
            if has_portfolio:
                yields_list_ret = [yield_map.get(t, 0) for t in available_tickers]
                ret_curr_income = float(current_weights.dot(np.array(yields_list_ret))) * total_val
                ret_opt_income = float(opt_w.dot(np.array(yields_list_ret))) * total_val
                opt_dict["comparison"] = _before_after_comparison(returns_df, opt_w, bench_ret,
                                                                   port_metrics, ret_curr_income, ret_opt_income,
                                                                   current_weights=current_weights,
                                                                   nav_flagged=nav_flagged,
                                                                   available_tickers=available_tickers,
                                                                   grade_returns_df=graded_returns,
                                                                   grade_tickers=grade_tickers,
                                                                   grading_settings=grading_settings,
                                                                   min_obs=effective_min_obs)
            result["optimization"] = opt_dict

        elif mode == "optimize_income":
            yields_list = [yield_map.get(t, 0) for t in available_tickers]
            adj_yields = _adjust_yields_for_nav(yields_list, nav_returns, available_tickers)
            weight_caps = _nav_weight_caps(nav_returns, available_tickers)
            # Per-ticker NAV erosion penalty: abs(erosion) scaled, 0 for non-eroding
            nav_pen = [max(0, -nav_returns.get(t, 0.0)) * 1.5 for t in available_tickers]
            # Zero-yield tickers get capped to 0 in income modes — no reason to buy them
            for i, t in enumerate(available_tickers):
                if yields_list[i] <= 0:
                    weight_caps[i] = 0.0
            opt_w = _optimize_income(returns_df, adj_yields, current_weights=current_weights, weight_caps=weight_caps, nav_penalties=nav_pen)
            opt_yield = float(opt_w.dot(np.array(yields_list)))
            curr_yield = float(current_weights.dot(np.array(yields_list)))
            # Use port_metrics for current (matches Impact Analysis "before"), grade_portfolio for optimized
            opt_gp = grade_portfolio(returns_df, opt_w, bench_ret, min_obs=effective_min_obs,
                                     grading_settings=grading_settings)
            opt_income = opt_yield * total_val
            curr_income = curr_yield * total_val
            weights_out = [{"ticker": t, "current_pct": round(current_weights[i] * 100, 2),
                            "optimal_pct": round(opt_w[i] * 100, 2), "yield_pct": round(yields_list[i] * 100, 2)}
                           for i, t in enumerate(available_tickers)]
            weights_out, rebal_summary = _enrich_weights_with_actions(weights_out, close, total_val)
            scatter_data = []
            for i, t in enumerate(available_tickers):
                tc = close[t].dropna()
                tr = tc.pct_change().dropna()
                vol = float(tr.std() * np.sqrt(252)) if len(tr) > 1 else 0
                scatter_data.append({"ticker": t, "yield_pct": round(yields_list[i] * 100, 2),
                                     "vol_pct": round(vol * 100, 2), "is_optimal": float(opt_w[i]) > 0.01})
            opt_dict = {
                "weights": weights_out, "scatter": scatter_data,
                "summary": {"opt_sortino": round(safe(opt_gp.get("sortino")) or 0, 2),
                             "curr_sortino": round(safe(port_metrics.get("sortino")) or 0, 2),
                             "opt_omega": round(safe(opt_gp.get("omega")) or 0, 2),
                             "curr_omega": round(safe(port_metrics.get("omega")) or 0, 2),
                             "opt_calmar": round(safe(opt_gp.get("calmar")) or 0, 2),
                             "curr_calmar": round(safe(port_metrics.get("calmar")) or 0, 2),
                             "opt_ulcer": round(safe(opt_gp.get("ulcer_index")) or 0, 2),
                             "curr_ulcer": round(safe(port_metrics.get("ulcer_index")) or 0, 2),
                             "max_dd": round((safe(opt_gp.get("max_drawdown")) or 0) * 100, 2),
                             "opt_yield": round(opt_yield * 100, 2), "curr_yield": round(curr_yield * 100, 2),
                             "opt_income": round(opt_income, 2), "curr_income": round(curr_income, 2)},
                "rebalance_summary": rebal_summary,
            }
            if has_portfolio:
                opt_dict["comparison"] = _before_after_comparison(returns_df, opt_w, bench_ret,
                                                                   port_metrics, curr_income, opt_income,
                                                                   current_weights=current_weights,
                                                                   nav_flagged=nav_flagged,
                                                                   available_tickers=available_tickers,
                                                                   grade_returns_df=graded_returns,
                                                                   grade_tickers=grade_tickers,
                                                                   grading_settings=grading_settings,
                                                                   min_obs=effective_min_obs)
            result["optimization"] = opt_dict

        elif mode == "optimize_balanced":
            yields_list = [yield_map.get(t, 0) for t in available_tickers]
            adj_yields = _adjust_yields_for_nav(yields_list, nav_returns, available_tickers)
            weight_caps = _nav_weight_caps(nav_returns, available_tickers)
            # Zero-yield tickers get capped to 0 in income-oriented modes
            for i, t in enumerate(available_tickers):
                if yields_list[i] <= 0:
                    weight_caps[i] = 0.0
            # Single-stock ETFs: tiered handling based on balance slider and yield
            # <55%: scale toward sell (cap from 0 at balance=0 to current weight at 55%)
            # 55-70%: can buy but reduced priority (cap at half of max_per_holding)
            # >=70%: full priority ONLY if high yield (>=10%), otherwise still reduced
            high_yield_threshold = 0.10
            max_per_holding = 0.10 + 0.10 * balance  # match the cap used inside _optimize_balanced
            if balance < 0.55:
                for i, t in enumerate(available_tickers):
                    if t in single_stock_etfs:
                        ss_cap = current_weights[i] * (balance / 0.55)
                        weight_caps[i] = min(weight_caps[i], ss_cap)
            elif balance < 0.70:
                half_cap = max_per_holding * 0.5
                for i, t in enumerate(available_tickers):
                    if t in single_stock_etfs:
                        weight_caps[i] = min(weight_caps[i], half_cap)
            else:
                # >=70%: only high-yield single-stock ETFs get full priority
                half_cap = max_per_holding * 0.5
                for i, t in enumerate(available_tickers):
                    if t in single_stock_etfs and yield_map.get(t, 0) < high_yield_threshold:
                        weight_caps[i] = min(weight_caps[i], half_cap)
            nav_pen = [max(0, -nav_returns.get(t, 0.0)) * 1.5 for t in available_tickers]
            opt_w = _optimize_balanced(returns_df, adj_yields, balance=balance, current_weights=current_weights, min_sharpe=min_sharpe, max_dd=max_dd, weight_caps=weight_caps, nav_penalties=nav_pen)
            opt_yield = float(opt_w.dot(np.array(yields_list)))
            curr_yield = float(current_weights.dot(np.array(yields_list)))
            # Use port_metrics for current (matches Impact Analysis "before"), grade_portfolio for optimized
            opt_gp = grade_portfolio(returns_df, opt_w, bench_ret, min_obs=effective_min_obs,
                                     grading_settings=grading_settings)
            opt_income = opt_yield * total_val
            curr_income = curr_yield * total_val
            weights_out = [{"ticker": t, "current_pct": round(current_weights[i] * 100, 2),
                            "optimal_pct": round(opt_w[i] * 100, 2), "yield_pct": round(yields_list[i] * 100, 2)}
                           for i, t in enumerate(available_tickers)]
            scatter_data = []
            for i, t in enumerate(available_tickers):
                tc = close[t].dropna()
                tr = tc.pct_change().dropna()
                vol = float(tr.std() * np.sqrt(252)) if len(tr) > 1 else 0
                sharpe_t = safe(_sharpe(tc, min_obs=effective_min_obs))
                scatter_data.append({"ticker": t, "yield_pct": round(yields_list[i] * 100, 2),
                                     "vol_pct": round(vol * 100, 2), "sharpe": sharpe_t if sharpe_t else 0,
                                     "is_optimal": float(opt_w[i]) > 0.01})
            weights_out, rebal_summary = _enrich_weights_with_actions(weights_out, close, total_val)
            opt_dict = {
                "weights": weights_out, "scatter": scatter_data,
                "summary": {"opt_yield": round(opt_yield * 100, 2), "curr_yield": round(curr_yield * 100, 2),
                             "opt_income": round(opt_income, 2), "curr_income": round(curr_income, 2),
                             "opt_sortino": round(safe(opt_gp.get("sortino")) or 0, 2),
                             "curr_sortino": round(safe(port_metrics.get("sortino")) or 0, 2),
                             "opt_omega": round(safe(opt_gp.get("omega")) or 0, 2),
                             "curr_omega": round(safe(port_metrics.get("omega")) or 0, 2),
                             "opt_calmar": round(safe(opt_gp.get("calmar")) or 0, 2),
                             "curr_calmar": round(safe(port_metrics.get("calmar")) or 0, 2),
                             "opt_ulcer": round(safe(opt_gp.get("ulcer_index")) or 0, 2),
                             "curr_ulcer": round(safe(port_metrics.get("ulcer_index")) or 0, 2),
                             "max_dd": round((safe(opt_gp.get("max_drawdown")) or 0) * 100, 2),
                             "balance": round(balance * 100)},
                "rebalance_summary": rebal_summary,
            }
            if has_portfolio:
                opt_dict["comparison"] = _before_after_comparison(returns_df, opt_w, bench_ret,
                                                                   port_metrics, curr_income, opt_income,
                                                                   current_weights=current_weights,
                                                                   nav_flagged=nav_flagged,
                                                                   available_tickers=available_tickers,
                                                                   grade_returns_df=graded_returns,
                                                                   grade_tickers=grade_tickers,
                                                                   grading_settings=grading_settings,
                                                                   min_obs=effective_min_obs)
            result["optimization"] = opt_dict

        elif mode == "target_grade":
            # What it would take to reach a grade by re-weighting only the
            # holdings already held, on the same window, tickers and dollar
            # weights as the grade shown above. Holdings may shrink to zero;
            # single-stock ETFs and NAV-flagged funds may not grow. Up to five
            # different plans are offered; the first is also the top-level answer.
            from grading import GRADE_TARGET_CUTOFF_KEYS, normalize_grading_settings, search_grade_options
            cuts = normalize_grading_settings(grading_settings)["letterCutoffs"]
            target_letter = str(data.get("target_grade") or "B").strip().upper()
            if target_letter not in GRADE_TARGET_CUTOFF_KEYS:
                target_letter = "B"
            target_score = float(cuts[GRADE_TARGET_CUTOFF_KEYS[target_letter]])
            max_weight = 0.25
            grade_values = np.array([value_map.get(t, 0.0) for t in grade_tickers], dtype=float)
            start_grade = port_metrics.get("grade") or {}
            target = {
                "letter": target_letter, "cutoff": target_score,
                "start_grade": start_grade.get("overall"), "start_score": start_grade.get("score"),
                "max_weight_pct": round(max_weight * 100),
                # Listed but not held, or held without enough history to grade.
                "not_held": [t for t in tickers if value_map.get(t, 0) <= 0],
                "ungraded": [t for t in tickers if value_map.get(t, 0) > 0 and t not in grade_tickers],
            }
            if grade_values.sum() <= 0:
                status = "insufficient_history" if target["ungraded"] else "no_holdings"
                result["optimization"] = {"target": {**target, "status": status}}
            else:
                blocked = {}
                # ticker_score rejects penny, collapsed and stale price series.
                # Their near-zero variance can still flatter a portfolio's ratios,
                # so the target search must not allocate more money to them.
                ungradeable = {m["ticker"] for m in metrics
                               if m.get("sharpe") is None and m.get("ulcer_index") is None}
                for t in grade_tickers:
                    if value_map.get(t, 0) <= 0:
                        continue
                    if t in ungradeable:
                        blocked[t] = "unreliable or distressed price history"
                    elif t in single_stock_etfs:
                        blocked[t] = "single-stock ETF"
                    elif nav_flagged and t in nav_flagged:
                        blocked[t] = "flagged for NAV erosion"
                graded_value = float(grade_values.sum())
                current = grade_values / graded_value
                yields = np.array([yield_map.get(t, 0) for t in grade_tickers], dtype=float)
                curr_income = float(current @ yields) * graded_value
                found_options = search_grade_options(
                    graded_returns[grade_tickers], grade_values, bench_ret, target_score,
                    can_increase=[t not in blocked for t in grade_tickers], yields=yields,
                    max_weight=max_weight, min_obs=effective_min_obs, grading_settings=grading_settings,
                )

                def grade_plan(found):
                    model = found["weights"]
                    weights_out = [{"ticker": t, "current_pct": float(current[i] * 100),
                                    "optimal_pct": float(model[i] * 100)}
                                   for i, t in enumerate(grade_tickers) if value_map.get(t, 0) > 0]
                    # Preserve every searched move, including tiny positions and capped
                    # transfers. Dollar amounts use the actual weights, not rounded percents.
                    weights_out, rebal_summary = _enrich_weights_with_actions(weights_out, close, graded_value, threshold=1e-8)
                    for w in weights_out:
                        t = w["ticker"]
                        # Annual income each move adds or gives up at the holding's current
                        # payout yield; the rows add up to the after-minus-before income.
                        w["yield_pct"] = round(yield_map.get(t, 0) * 100, 2)
                        w["income_change"] = round(w["dollar_change"] * yield_map.get(t, 0), 2)
                        # Shares at the holding's own price (the dollars come from its value),
                        # so trimming a position to zero sells exactly the shares held.
                        qty = quantity_map.get(t, 0)
                        if qty > 0:
                            w["current_price"] = round(value_map[t] / qty, 2)
                            w["shares_change"] = round(
                                (w["optimal_pct"] - w["current_pct"]) / 100 * graded_value * qty / value_map[t], 4)
                    opt_income = float(model @ yields) * graded_value
                    moved = float(np.abs(model - current).sum()) / 2
                    status = ("already" if found["start_score"] >= target_score
                              else "reached" if found["reached"] else "unreachable")
                    return {
                        # How this plan differs from the first: see search_grade_options.
                        "kind": found["kind"], "rule_ticker": found["ticker"],
                        "weights": weights_out,
                        "rebalance_summary": rebal_summary,
                        "comparison": _before_after_comparison(
                            graded_returns, model, bench_ret, port_metrics, curr_income, opt_income,
                            current_weights=current, nav_flagged=nav_flagged, available_tickers=grade_tickers,
                            grade_returns_df=graded_returns, grade_tickers=grade_tickers,
                            grading_settings=grading_settings, min_obs=effective_min_obs, reuse_unchanged=False,
                        ),
                        "target": {
                            **target, "status": status, "stopped": found["stopped"],
                            "score": found["score"], "grade": found["grade"],
                            "moved_pct": round(moved * 100, 1), "moved_value": round(moved * graded_value, 2),
                            "blocked": [{"ticker": t, "reason": reason} for t, reason in blocked.items()],
                        },
                    }

                plans = [grade_plan(found) for found in found_options]
                result["optimization"] = {**plans[0], "options": plans}

    return jsonify(result)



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
