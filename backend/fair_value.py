"""Fair value: a 12-month target, a scenario intrinsic value and a buy-below price.

Pure functions, no network and no Flask. ``routes/stock_checklist.py`` fetches
the inputs from Yahoo and calls ``build``. The Stock Valuation screen shows the
result above its older sector-multiple checks, which stay as a cross-check and
as the fallback for companies these methods do not suit (REITs, most banks).

Two different questions, kept apart on purpose:

* 12-month target -- where analysts' earnings estimates point. Next-twelve-month
  EPS times a P/E that leans mostly on today's multiple and partly on the stock's
  own typical multiple, rolled forward a year at the cost of equity, less the
  dividends paid along the way.
* Intrinsic value -- a conservative check that does not trust the price. 60%
  bear/base/bull discounted cash flow, 40% the stock's own history of P/E.
  Cyclical companies are valued on mid-cycle earnings and cash flow, because a
  peak year makes every method look cheap.

The stock's "own typical P/E" is rebuilt from Yahoo's past quarterly estimates:
at each month end, price over the sum of the next four quarters' consensus as it
stood just before each report. It is an approximation (later quarters were
estimated nearer to their report than a true 12-month-ahead estimate would be),
fine for "what multiple does this stock usually get", not for a backtest.
"""
from __future__ import annotations

import math
import statistics
from datetime import date, timedelta

# How far the 12-month P/E leans on the stock's own history versus today.
OWN_HISTORY_PE_WEIGHT = 0.25
# Next-year growth above this is treated as partly unproven: the EPS used is
# the midpoint of this fiscal year and the next twelve months.
FAST_GROWTH = 0.40
# Fewer months than this and the stock has no usable P/E history.
MIN_PE_MONTHS = 36
# Cost of equity: CAPM on a beta pulled a third of the way to 1 (the usual
# "adjusted beta"), kept between 8% and 13%. Measured betas far from 1 rarely
# last, and a very low one would value a steady company at a 5% discount rate.
COE_FLOOR, COE_CAP, EQUITY_RISK_PREMIUM = 0.08, 0.13, 0.05
# Intrinsic value weights when both methods have data.
DCF_WEIGHT, OWN_HISTORY_WEIGHT = 0.60, 0.40
SCENARIO_WEIGHTS = {"bear": 0.25, "base": 0.50, "bull": 0.25}

STABLE, MODERATE, GROWTH_CYCLICAL, DEEP_CYCLICAL = (
    "Stable", "Moderately cyclical", "Growth with cyclical risk", "Deep cyclical")
# Discount from intrinsic value before a price counts as "buy below".
MARGIN_OF_SAFETY = {STABLE: 0.25, MODERATE: 0.30, GROWTH_CYCLICAL: 0.30, DEEP_CYCLICAL: 0.35}

# How cyclical each sector usually is (0 steady .. 1 very). One input of three.
SECTOR_CYCLICALITY = {
    "Energy": 1.0, "Basic Materials": 0.9, "Consumer Cyclical": 0.6, "Industrials": 0.5,
    "Financial Services": 0.5, "Technology": 0.4, "Real Estate": 0.4, "Communication Services": 0.3,
    "Healthcare": 0.2, "Consumer Defensive": 0.1, "Utilities": 0.1,
}
CYCLICAL_INDUSTRY_WORDS = ("semiconductor", "steel", "chemical", "auto", "airline", "homebuild",
                           "oil", "gas", "mining", "copper", "aluminum", "shipping", "memory")


def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _r(value, digits=2):
    value = _num(value)
    return None if value is None else round(value, digits)


def _percentile(values, q):
    values = sorted(values)
    if not values:
        return None
    k = (len(values) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


# ── Earnings ────────────────────────────────────────────────────────────────

def next_twelve_months(fy0, fy1, fiscal_year_end, today):
    """Blend this fiscal year's estimate with next year's by the share of the
    coming twelve months that falls in each."""
    fy0, fy1 = _num(fy0), _num(fy1)
    if fy1 is None:
        return fy0
    if fy0 is None or fiscal_year_end is None:
        return fy1
    left = min(max((fiscal_year_end - today).days, 0), 365) / 365
    return left * fy0 + (1 - left) * fy1


def ttm_series(quarters):
    """Trailing-twelve-month EPS from reported quarters [(report_date, eps)]."""
    quarters = sorted((d, _num(v)) for d, v in quarters if _num(v) is not None)
    return [(quarters[i][0], sum(v for _, v in quarters[i - 3:i + 1])) for i in range(3, len(quarters))]


def smoothed_ttm(quarters):
    """TTM EPS after replacing each quarter with the median of it and its
    neighbours, so a single one-off charge or gain does not read as a cycle."""
    quarters = sorted((d, _num(v)) for d, v in quarters if _num(v) is not None)
    if len(quarters) < 3:
        return ttm_series(quarters)
    values = [v for _, v in quarters]
    smooth = [values[0]] + [sorted(values[i - 1:i + 2])[1] for i in range(1, len(values) - 1)] + [values[-1]]
    return ttm_series(list(zip((d for d, _ in quarters), smooth)))


def forward_pe_history(month_ends, quarter_estimates, years=10, today=None):
    """Monthly price / (next four quarters' consensus EPS) over the last ``years``.

    month_ends: [(date, close)]; quarter_estimates: [(report_date, eps_estimate)].
    Months whose forward EPS is not positive are skipped.
    """
    today = today or date.today()
    start = today - timedelta(days=round(365.25 * years))
    estimates = sorted((d, _num(v)) for d, v in quarter_estimates if _num(v) is not None)
    out = []
    for day, close in sorted(month_ends):
        close = _num(close)
        if day < start or close is None or close <= 0:
            continue
        upcoming = [v for d, v in estimates if d > day][:4]
        if len(upcoming) == 4 and sum(upcoming) > 0:
            pe = close / sum(upcoming)
            if 0 < pe < 200:
                out.append(pe)
    return out


# ── Cyclicality ─────────────────────────────────────────────────────────────

def cyclicality(ttm, sector=None, industry=None, growth=None):
    """0 (steady) .. 100 (deep cyclical) from the stock's own earnings record
    and its sector, plus a label and the reasons behind it.

    ttm: [(date, ttm_eps)] oldest first, ideally ten years.
    """
    reasons = []
    values = [v for _, v in ttm][-40:]
    swing = falls = None
    if len(values) >= 12:
        if min(values) <= 0:
            swing = 1.0
            reasons.append("earnings fell to a loss in the last ten years")
        else:
            peak, worst = values[0], 0.0
            for v in values:
                peak = max(peak, v)
                worst = max(worst, 1 - v / peak)
            swing = min(1.0, worst / 0.6)
            if worst >= 0.3:
                reasons.append(f"earnings fell {worst:.0%} from a peak")
        yearly = [(values[i] - values[i - 4]) / abs(values[i - 4]) for i in range(4, len(values)) if values[i - 4]]
        falls = min(1.0, (sum(change < -0.2 for change in yearly) / len(yearly)) / 0.35) if yearly else None
        if falls and falls >= 0.4:
            reasons.append("earnings often drop 20% or more in a year")
    prior = SECTOR_CYCLICALITY.get(sector or "", 0.4)
    if industry and any(word in industry.lower() for word in CYCLICAL_INDUSTRY_WORDS):
        prior = max(prior, 0.8)
    if prior >= 0.8:
        reasons.append(f"{industry or sector} is a cyclical business")
    parts = [(swing, 0.45), (falls, 0.25), (prior, 0.30)]
    used = [(v, w) for v, w in parts if v is not None]
    score = round(100 * sum(v * w for v, w in used) / sum(w for _, w in used))
    fast = (_num(growth) or 0) >= 0.25
    if score >= 60 and not (fast and score < 80):
        label = DEEP_CYCLICAL
    elif score >= 30:
        label = GROWTH_CYCLICAL if (_num(growth) or 0) >= 0.15 else MODERATE
    else:
        label = STABLE
    if not reasons:
        reasons.append("earnings have been steady" if score < 30 else
                       f"earnings have been fairly steady, but {sector or 'its sector'} tends to move with the economy")
    return {"score": score, "label": label, "reasons": reasons, "history_years": round(len(values) / 4, 1)}


def mid_cycle_eps(ttm, estimates=(), years=5):
    """Average of yearly trailing EPS over the last ``years`` plus the next
    fiscal years' estimates: what a cyclical company earns across a cycle."""
    yearly = [v for _, v in ttm][::-1][::4][:years]
    values = [v for v in (*yearly, *(_num(e) for e in estimates)) if v is not None]
    return statistics.fmean(values) if len(values) >= 3 else None


def dcf_defaults(data, latest_fcf, average_fcf, today=None):
    """Starting assumptions for the DCF, shared by the editable DCF panel and
    the bear/base/bull scenarios.

    growth: the faster of analysts' revenue and EPS growth for next year, 2-25%,
      at most 5% for deep cyclicals (next year says little about the next ten).
    discount: the cost of equity.
    base_fcf, chosen so one unusual year does not set the value:
      deep cyclical -> the lower of the latest year and the average year;
      otherwise    -> the latest year, or the average when the latest is under
                      70% of it (a one-off), grown to next year by analysts'
                      EPS growth (next twelve months over the last twelve,
                      capped at 0.8-2x).
    Any part without data is None, and the caller keeps its own default.
    """
    today = today or date.today()
    est = data.get("estimates") or {}
    fy0, fy1 = _num(est.get("fy0")), _num(est.get("fy1"))
    eps_growth = (fy1 / fy0 - 1) if fy0 and fy0 > 0 and fy1 is not None else None
    ttm = smoothed_ttm(data.get("reported_quarters") or [])
    cycle = cyclicality(ttm, data.get("sector"), data.get("industry"), eps_growth)
    deep = cycle["label"] == DEEP_CYCLICAL
    rates = [r for r in (eps_growth,) if r is not None]
    rev0, rev1 = _num(est.get("rev0")), _num(est.get("rev1"))
    if rev0 and rev0 > 0 and rev1 is not None:
        rates.append(rev1 / rev0 - 1)
    growth = None
    if rates:
        growth = min(0.25, max(0.02, max(rates)))
        growth = round(min(growth, 0.05) if deep else growth, 4)

    latest, average = _num(latest_fcf), _num(average_fcf)
    base, basis = latest, "latest"
    if deep and latest and average:
        base, basis = min(latest, average), ("average" if average < latest else "latest")
    elif not deep:
        if latest and average and average > 0 and latest < 0.7 * average:
            base, basis = average, "average"
        ntm = next_twelve_months(fy0, fy1, est.get("fiscal_year_end"), today)
        last = ttm_series(data.get("reported_quarters") or [])
        last = last[-1][1] if last else None
        if base and base > 0 and ntm and last and last > 0:
            base, basis = base * min(2.0, max(0.8, ntm / last)), basis + "_grown"
    return {"growth": growth, "discount": cost_of_equity(data.get("beta"), data.get("risk_free")),
            "base_fcf": base, "fcf_basis": basis, "cycle": cycle}


# ── 12-month target ─────────────────────────────────────────────────────────

def cost_of_equity(beta, risk_free):
    beta = _num(beta)
    beta = 1.0 if beta is None or beta <= 0 else beta * 2 / 3 + 1 / 3
    rate = (_num(risk_free) or 0.045) + beta * EQUITY_RISK_PREMIUM
    return min(COE_CAP, max(COE_FLOOR, rate))


def twelve_month_target(*, price, fy0, fy1, ntm, ntm_low, ntm_high, pe_history, coe, dividend=0.0,
                        mid_cycle=None, cyclical=False):
    """Analyst-earnings target a year out, with a low-high range.

    Returns None when there is no positive forward EPS to work from.
    """
    price, ntm = _num(price), _num(ntm)
    if not price or ntm is None or ntm <= 0:
        return None
    notes = []
    eps = ntm
    growth = (_num(fy1) / _num(fy0) - 1) if _num(fy0) and _num(fy0) > 0 and _num(fy1) else None
    if growth is not None and growth > FAST_GROWTH and _num(fy0):
        eps = (_num(fy0) + ntm) / 2
        notes.append("fast_growth")
    if cyclical and _num(mid_cycle) and _num(mid_cycle) > 0:
        eps = (eps + _num(mid_cycle)) / 2
        notes.append("mid_cycle")
    scale = eps / ntm
    pe_today = price / ntm
    own = statistics.median(pe_history) if len(pe_history) >= MIN_PE_MONTHS else None
    pe = pe_today if own is None else (1 - OWN_HISTORY_PE_WEIGHT) * pe_today + OWN_HISTORY_PE_WEIGHT * own
    roll, dividend = 1 + coe, _num(dividend) or 0.0
    value_today = eps * pe
    pes = [p for p in (pe_today, own, pe) if p]
    low_eps = (_num(ntm_low) or ntm) * scale
    high_eps = (_num(ntm_high) or ntm) * scale
    return {
        "base": _r(value_today * roll - dividend), "low": _r(max(0.0, low_eps * min(pes) * roll - dividend)),
        "high": _r(high_eps * max(pes) * roll - dividend),
        "value_today": _r(value_today), "eps_used": _r(eps), "ntm_eps": _r(ntm), "growth": _r(growth, 4),
        "pe_used": _r(pe, 1), "pe_today": _r(pe_today, 1), "pe_own_median": _r(own, 1),
        "pe_history_months": len(pe_history), "cost_of_equity": _r(coe, 4), "dividend": _r(dividend),
        "notes": notes,
    }


# ── Intrinsic value ─────────────────────────────────────────────────────────

def scenario_dcf(dcf, *, base_fcf, growth, discount, terminal, years, net_cash, shares):
    """Bear / base / bull DCF. Bear grows at half the base rate and bull at
    one and a half times (capped at 40%); all fade to the terminal rate.

    ``dcf`` is valuation.discounted_cash_flow.
    """
    growth = _num(growth)
    if growth is None:
        return None
    rates = {"bear": max(terminal, growth * 0.5), "base": growth, "bull": min(0.40, max(growth * 1.5, growth + 0.02))}
    values = {}
    for name, rate in rates.items():
        out = dcf(base_fcf=base_fcf, growth=rate, discount=discount, terminal_growth=terminal, years=years,
                  net_cash=net_cash, shares=shares)
        values[name] = out["value"] if out else None
    if any(v is None or v <= 0 for v in values.values()):
        return None
    return {"values": values, "growth": {k: _r(v, 4) for k, v in rates.items()},
            "expected": _r(sum(values[k] * w for k, w in SCENARIO_WEIGHTS.items()))}


def own_history_value(eps, pe_history):
    """Earnings times the stock's own 25th / median / 75th percentile P/E."""
    eps = _num(eps)
    if eps is None or eps <= 0 or len(pe_history) < MIN_PE_MONTHS:
        return None
    return {k: _r(eps * _percentile(pe_history, q)) for k, q in (("low", 0.25), ("base", 0.5), ("high", 0.75))}


def intrinsic_value(scenarios, own, fallback):
    """Blend the methods that have data. ``fallback`` is the older sector-
    multiple blend ({value, low, high}), used only when neither method works."""
    methods = []
    if scenarios:
        v = scenarios["values"]
        methods.append({"id": "dcf", "weight": DCF_WEIGHT, "low": v["bear"], "base": scenarios["expected"], "high": v["bull"]})
    if own:
        methods.append({"id": "own_history", "weight": OWN_HISTORY_WEIGHT, **own})
    if not methods:
        if not fallback or not _num(fallback.get("value")):
            return None
        methods.append({"id": "sector_multiples", "weight": 1.0, "low": fallback.get("low"),
                        "base": fallback.get("value"), "high": fallback.get("high")})
    total = sum(m["weight"] for m in methods)
    for m in methods:
        m["weight"] = m["weight"] / total
    blend = {k: _r(sum(m["weight"] * (_num(m[k]) or _num(m["base"])) for m in methods)) for k in ("low", "base", "high")}
    return {**blend, "methods": [{**m, "weight": _r(m["weight"], 3)} for m in methods]}


def buy_below(intrinsic, label):
    margin = MARGIN_OF_SAFETY.get(label, 0.30)
    return {"price": _r(intrinsic * (1 - margin)), "margin": margin} if _num(intrinsic) else None


def stale_estimates(price_change_3m, estimate_change_3m):
    """A big price move that analysts have not followed suggests stale estimates."""
    p, e = _num(price_change_3m), _num(estimate_change_3m)
    if p is None or e is None or abs(p) < 0.25 or abs(e) > abs(p) / 4:
        return None
    return {"price_change": _r(p, 4), "estimate_change": _r(e, 4)}


# ── One-year price cone ─────────────────────────────────────────────────────
# Width: the stock's own volatility, half the last year and half its whole
# history, so a calm or wild recent year does not set it alone. Shape: a
# Student-t with 5 degrees of freedom scaled to the same variance, because
# real one-year moves have fatter tails than a normal curve. Centre: the cost
# of equity less the dividend yield -- the price return investors usually
# demand for that much risk. Neither the target nor intrinsic value moves the
# cone, so the cone can be used to judge them.

TAIL_DF = 5
CONE_LEVELS = (0.05, 0.25, 0.50, 0.75, 0.95)
TRADING_DAYS = 252


def _t():
    from scipy.stats import t
    return t(TAIL_DF, scale=math.sqrt((TAIL_DF - 2) / TAIL_DF))


def annual_volatility(log_returns):
    """Blend of the last year's and the full history's daily variance, annualised."""
    returns = [r for r in log_returns if _num(r) is not None]
    if len(returns) < 2 * TRADING_DAYS:
        return None
    recent, whole = returns[-TRADING_DAYS:], returns
    return math.sqrt((statistics.pvariance(recent) + statistics.pvariance(whole)) / 2 * TRADING_DAYS)


def price_cone(price, vol, expected_return, months=12):
    """Percentile prices at each month ahead, and the odds of ending above today."""
    price, vol, mu = _num(price), _num(vol), _num(expected_return)
    if not price or not vol or mu is None:
        return None
    dist = _t()
    drift = mu - vol * vol / 2      # log drift whose average price grows at mu
    points = [{"month": 0, **{f"p{round(q * 100)}": _r(price) for q in CONE_LEVELS}}]
    for m in range(1, months + 1):
        years = m / 12
        spread = vol * math.sqrt(years)
        points.append({"month": m, **{f"p{round(q * 100)}": _r(price * math.exp(drift * years + dist.ppf(q) * spread))
                                     for q in CONE_LEVELS}})
    above = 1 - dist.cdf(-drift / vol)
    return {"points": points, "volatility": _r(vol, 4), "expected_return": _r(mu, 4), "prob_above": _r(above, 3)}


def cone_record(closes, expected_return, start_after_days=2 * TRADING_DAYS, step=21):
    """How often this stock's price landed inside, below and above its 90% cone
    one year later, using only the prices known at each start. Starts are a
    month apart, so neighbouring years overlap and the counts are not independent.

    closes: daily closes, oldest first.
    """
    mu = _num(expected_return)
    closes = [_num(c) for c in closes]
    if mu is None or len(closes) < start_after_days + TRADING_DAYS + step or any(c is None or c <= 0 for c in closes):
        return None
    import numpy as np

    dist = _t()
    lo_q, hi_q = dist.ppf(0.05), dist.ppf(0.95)
    logs = np.diff(np.log(np.asarray(closes, dtype=float)))
    sq = np.concatenate(([0.0], np.cumsum(logs * logs)))
    sm = np.concatenate(([0.0], np.cumsum(logs)))

    def var(a, b):          # population variance of logs[a:b]
        n = b - a
        mean = (sm[b] - sm[a]) / n
        return (sq[b] - sq[a]) / n - mean * mean

    inside = below = above = 0
    for i in range(start_after_days, len(closes) - TRADING_DAYS, step):
        vol = math.sqrt((var(i - TRADING_DAYS, i) + var(0, i)) / 2 * TRADING_DAYS)
        move = math.log(closes[i + TRADING_DAYS] / closes[i]) - (mu - vol * vol / 2)
        if move < lo_q * vol:
            below += 1
        elif move > hi_q * vol:
            above += 1
        else:
            inside += 1
    total = inside + below + above
    return {"starts": total, "years": _r(len(closes) / TRADING_DAYS, 1), "inside": _r(inside / total, 3),
            "below": _r(below / total, 3), "above": _r(above / total, 3)} if total else None


# ── The other view ──────────────────────────────────────────────────────────
# When the price and the conservative intrinsic value disagree, the market may
# hold a different but reasonable opinion. This works out what the price
# assumes, and for steady, highly profitable companies the value at the lower
# return investors usually accept from them.

OTHER_VIEW_GAP = 0.15           # price this far from intrinsic value before it is shown
# The quality-company view's required return: the 10-year Treasury yield plus
# 1.5 points, never below 6%. Prices of the steadiest large companies have
# often implied returns around there, well under the model's 8% minimum.
QUALITY_PREMIUM, QUALITY_RETURN_FLOOR = 0.015, 0.06
# Return on invested capital is the main test of a high-quality business. A
# retailer can earn 4% on sales and 18% on its capital; return on equity is
# inflated by buybacks and debt (or meaningless with negative equity), so it
# stands in only when ROIC isn't reported.
ROIC_MIN, MARGIN_MIN, ROE_MIN, COVERAGE_MIN = 15.0, 20.0, 20.0, 8.0


def _solve(value_at, target, lo, hi, increasing):
    """Bisect a monotone value function for the input that gives ``target``.
    Returns (input, "ok") or the bound it ran into ("below" / "above")."""
    def f(x):
        v = value_at(x)
        # No value means equity came out at or below zero (debt above the
        # value of the business): count it as worth nothing.
        return (0.0 if v is None else v) - target
    flo, fhi = f(lo), f(hi)
    if increasing:
        if flo > 0:
            return lo, "below"
        if fhi < 0:
            return hi, "above"
    else:
        if flo < 0:
            return lo, "below"
        if fhi > 0:
            return hi, "above"
    for _ in range(60):
        mid = (lo + hi) / 2
        fm = f(mid)
        if (fm < 0) == increasing:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2, "ok"


def quality_case(quality, cycle_label):
    """Does the company look steady and profitable enough that investors could
    reasonably accept a lower return from it? Returns (eligible, reasons)."""
    quality = quality or {}
    if cycle_label not in (STABLE, MODERATE):
        return False, [f"{cycle_label.lower()} businesses do not get a lower required return"]
    roic, margin = _num(quality.get("roic")), _num(quality.get("operating_margin"))
    roe, cover = _num(quality.get("roe")), _num(quality.get("interest_coverage"))
    passed, failed, missing = [], [], []

    def check(ok, text):
        (passed if ok else failed).append(text)

    # Returns on capital: ROIC, or ROE when ROIC is not reported.
    if roic is not None:
        check(roic >= ROIC_MIN, f"return on invested capital {roic:.0f}%")
    elif roe is not None:
        check(roe >= ROE_MIN, f"return on equity {roe:.0f}%")
    else:
        missing.append("return on capital not reported")
    # Profitability: a high operating margin, or a high return on capital despite a thin one.
    if margin is not None and margin >= MARGIN_MIN:
        passed.append(f"operating margin {margin:.0f}%")
    elif roic is not None and roic >= ROIC_MIN:
        if margin is not None:
            passed.append(f"a {margin:.0f}% operating margin, offset by the high return on capital")
    elif margin is not None:
        failed.append(f"operating margin {margin:.0f}%")
    if cover is None:
        missing.append("interest covered not reported")
    else:
        # One decimal when it fails, so 7.6 doesn't read as a passing "8 times".
        check(cover >= COVERAGE_MIN, f"interest covered {cover:.0f} times" if cover >= COVERAGE_MIN
              else f"interest covered only {cover:.1f} times (8 needed)")
    # A missing figure does not count against the company, but two must pass.
    eligible = not failed and len(passed) >= 2
    return eligible, (passed + missing if eligible else failed or missing)


def other_view(*, price, intrinsic, scenarios, own, dcf_inputs, dcf, risk_free, cycle_label, quality,
               analyst_growth=None, wall_street=None):
    """The case for today's price, shown when it is 15% or more from intrinsic value."""
    price, base = _num(price), _num((intrinsic or {}).get("base"))
    if not price or not base or abs(price / base - 1) < OTHER_VIEW_GAP:
        return None
    d = dcf_inputs or {}
    common = dict(base_fcf=d.get("base_fcf"), terminal_growth=d.get("terminal"), years=d.get("years"),
                  net_cash=d.get("net_cash") or 0.0, shares=d.get("shares"))

    def dcf_value(growth, discount):
        out = dcf(growth=growth, discount=discount, **common)
        return out["value"] if out else None

    methods = {m["id"]: m["base"] for m in (intrinsic or {}).get("methods") or []}
    out = {"direction": "above" if price > base else "below", "gap": _r(price / base - 1, 4),
           "dcf_value": _r(methods.get("dcf")), "own_history_value": _r(methods.get("own_history")),
           "cyclical": cycle_label == DEEP_CYCLICAL,
           "discount": _r(d.get("discount"), 4), "growth": _r(d.get("growth"), 4),
           "analyst_growth": _r(analyst_growth, 4), "implied_growth": None, "implied_return": None}
    if scenarios and _num(d.get("discount")) and _num(d.get("growth")) is not None:
        g, how = _solve(lambda x: dcf_value(x, d["discount"]), price, -0.20, 0.80, increasing=True)
        out["implied_growth"] = {"value": _r(g, 4), "bound": how} if g is not None else None
        terminal = _num(d.get("terminal")) or 0.025
        r, how = _solve(lambda x: dcf_value(d["growth"], x), price, terminal + 0.005, 0.30, increasing=False)
        out["implied_return"] = {"value": _r(r, 4), "bound": how} if r is not None else None

    out["quality"] = None
    if out["direction"] == "above" and scenarios:
        eligible, reasons = quality_case(quality, cycle_label)
        rate = max(QUALITY_RETURN_FLOOR, (_num(risk_free) or 0.045) + QUALITY_PREMIUM)
        view = {"eligible": eligible, "reasons": reasons, "rate": _r(rate, 4)}
        if eligible:
            rates = scenarios["growth"]
            values = {k: dcf_value(rates[k], rate) for k in ("bear", "base", "bull")}
            if all(v and v > 0 for v in values.values()):
                expected = sum(values[k] * w for k, w in SCENARIO_WEIGHTS.items())
                parts = [(expected, DCF_WEIGHT)] + ([(own["base"], OWN_HISTORY_WEIGHT)] if own else [])
                view.update(value=_r(sum(v * w for v, w in parts) / sum(w for _, w in parts)),
                            dcf=_r(expected), gap=None)
                view["gap"] = _r(price / view["value"] - 1, 4)
        out["quality"] = view

    wall = _num((wall_street or {}).get("mean"))
    out["wall_street_gap"] = _r(wall / price - 1, 4) if wall else None
    return out


# ── Everything together ─────────────────────────────────────────────────────

def build(data, dcf, today=None):
    """``data``: the inputs gathered by the route (see its docstring).
    ``dcf``: valuation.discounted_cash_flow. Returns the payload for the screen."""
    today = today or date.today()
    price = _num(data.get("price"))
    sector, industry = data.get("sector"), data.get("industry")
    est = data.get("estimates") or {}
    fy0, fy1 = _num(est.get("fy0")), _num(est.get("fy1"))
    fye = est.get("fiscal_year_end")
    ntm = next_twelve_months(fy0, fy1, fye, today)
    ntm_low = next_twelve_months(est.get("fy0_low"), est.get("fy1_low"), fye, today)
    ntm_high = next_twelve_months(est.get("fy0_high"), est.get("fy1_high"), fye, today)
    ttm = smoothed_ttm(data.get("reported_quarters") or [])
    growth = (fy1 / fy0 - 1) if fy0 and fy0 > 0 and fy1 else None
    cycle = cyclicality(ttm, sector, industry, growth)
    deep = cycle["label"] == DEEP_CYCLICAL
    mid = mid_cycle_eps(ttm, (fy0, fy1)) if deep else None
    pe_hist = forward_pe_history(data.get("month_ends") or [], data.get("quarter_estimates") or [], today=today)
    coe = cost_of_equity(data.get("beta"), data.get("risk_free"))
    reit = sector == "Real Estate"
    financial = sector == "Financial Services"

    target = None
    if price and not reit:
        target = twelve_month_target(price=price, fy0=fy0, fy1=fy1, ntm=ntm, ntm_low=ntm_low, ntm_high=ntm_high,
                                     pe_history=pe_hist, coe=coe, dividend=data.get("dividend"),
                                     mid_cycle=mid, cyclical=deep)

    scenarios = None
    d = data.get("dcf") or {}
    if not (reit or financial):
        scenarios = scenario_dcf(dcf, base_fcf=d.get("base_fcf"), growth=d.get("growth"), discount=d.get("discount"),
                                 terminal=d.get("terminal"), years=d.get("years"), net_cash=d.get("net_cash") or 0.0,
                                 shares=d.get("shares"))
        if scenarios:
            scenarios.update(base_fcf=_r(d.get("base_fcf"), 0), fcf_basis=d.get("fcf_basis"),
                             discount=_r(d.get("discount"), 4), terminal=_r(d.get("terminal"), 4), years=d.get("years"))
    # Deep cyclicals: mid-cycle earnings in full (the conservative check should
    # not lean on a peak). Otherwise the earnings the target uses, which are
    # half-way for fast growth.
    eps_for_own = mid if deep and mid else (target["eps_used"] if target else ntm)
    own = None if reit else own_history_value(eps_for_own, pe_hist)
    intrinsic = intrinsic_value(scenarios, own, data.get("fallback"))
    floor = buy_below(intrinsic["base"], cycle["label"]) if intrinsic else None

    trend = data.get("estimate_trend") or {}
    stale = stale_estimates(data.get("price_change_3m"),
                            (_num(trend.get("current")) / _num(trend.get("ago_90d")) - 1)
                            if _num(trend.get("current")) and _num(trend.get("ago_90d")) else None)

    closes = data.get("daily_closes") or []
    dividend_yield = (_num(data.get("dividend")) or 0.0) / price if price else 0.0
    expected = coe - dividend_yield
    logs = [math.log(b / a) for a, b in zip(closes, closes[1:]) if a and b and a > 0 and b > 0]
    cone = price_cone(price, annual_volatility(logs), expected)
    if cone:
        cone["record"] = cone_record(closes, expected)

    def vs(value):
        return _r(value / price - 1, 4) if price and _num(value) else None

    other = None
    if intrinsic and not reit:
        other = other_view(price=price, intrinsic=intrinsic, scenarios=scenarios, own=own, dcf_inputs=d, dcf=dcf,
                           risk_free=data.get("risk_free"), cycle_label=cycle["label"], quality=data.get("quality"),
                           analyst_growth=growth, wall_street=data.get("wall_street"))
        if other:
            other["stale_estimates"] = bool(stale)

    reasons = []
    if reit:
        reasons.append("reit")
    if target is None and not reit:
        reasons.append("no_estimates" if ntm is None else "no_positive_eps")
    return {
        "price": _r(price), "target": target, "cone": cone, "other_view": other, "intrinsic": intrinsic, "scenarios": scenarios, "own_history": own,
        "buy_below": floor, "cyclicality": cycle, "mid_cycle_eps": _r(mid),
        "vs_price": {"target": vs(target and target["base"]), "intrinsic": vs(intrinsic and intrinsic["base"])},
        "under_buy_below": bool(floor and price and price <= floor["price"]),
        "estimates": {"fy0": _r(fy0), "fy1": _r(fy1), "fiscal_year_end": fye.isoformat() if fye else None,
                      "analysts": est.get("analysts"), "source": est.get("source")},
        "wall_street": data.get("wall_street"), "stale_estimates": stale,
        "price_change_3m": _r(data.get("price_change_3m"), 4), "not_available": reasons,
    }
