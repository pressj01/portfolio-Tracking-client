"""Distribution health for option-income funds and closed-end funds.

One question per fund: is the distribution being earned, or paid out of the
fund's capital? Everything here is measured from data the app already has:

* Per-share price and distribution history (the same market history the
  Distribution Analyzer uses), for every fund.
* CEF Connect's daily row for closed-end funds: distribution rate on NAV,
  NAV total returns, UNII, managed-distribution flag, discount.

Coverage compares a fund's total return with its distribution yield over the
same window. Total return at least equal to the payout means the payout was
covered by what the fund earned (income plus gains); a shortfall means part of
it came out of capital, which shows up as a falling NAV. That shortfall is the
"paid from capital (est.)" figure.

For CEFs the issuer's own split is loaded too: CEF Connect lists, per payment,
the sources the fund reported in its Section 19(a) notice (net investment
income, long- and short-term gains, return of capital). ``reported_sources``
sums them over the last 12 months of paid distributions. These are the fund's
estimates when it paid; the final tax character (Form 1099-DIV) can differ.

For CEFs the NAV-based CEF Connect figures are used (the market price of a
CEF can sit far from its NAV); multi-year CEF Connect returns are annualized,
as the CEF grader also assumes. For ETFs (option-income funds), price is a
close stand-in for NAV, so the price history is used, distributions
reinvested at the prior close.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import mean, pstdev

# Status thresholds (coverage = total return / distribution yield).
COVERED_AT = 1.0       # earned the whole payout
UNCOVERED_BELOW = 0.5  # earned less than half of it
TTM_CUT_WATCH = -5.0   # trailing-12-month payout per share down 5%+
TTM_CUT_SEVERE = -20.0
VARIABLE_CV = 0.15     # payouts this uneven are "variable", not fixed-and-cut
SAME_AMOUNT = 0.005    # consecutive payouts within 0.5% count as the same amount
FIXED_REPEAT_SHARE = 0.5  # a fixed payer repeats its amount at least half the time
CUT_STEP = -2.0        # a fixed payer's step down of more than 2% counts as a cut
# A fund younger than a year is judged since its first close, but only once it
# has about a quarter of prices: over a few weeks, one payout against one
# price wobble says nothing about whether the payout is earned.
MIN_SHORT_WINDOW_DAYS = 90


def _num(value):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out and abs(out) != float("inf") else None


def _day(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Payout history
# --------------------------------------------------------------------------
def payout_change(events, last_day, history_start=None):
    """Trailing-12-month payout per share vs the 12 months before, in %.

    Needs two full years of history: judged from the start of the price
    history when given (a fund can have existed for two years without a
    payout landing on the very first day), else from the first payout.
    """
    if not events or last_day is None:
        return None
    first = _day(history_start) if history_start else min(_day(e["date"]) for e in events)
    if first is None or first > last_day - timedelta(days=730):
        return None
    cut1 = last_day - timedelta(days=365)
    cut2 = last_day - timedelta(days=730)
    recent = sum(e["amount"] for e in events if cut1 < _day(e["date"]) <= last_day)
    prior = sum(e["amount"] for e in events if cut2 < _day(e["date"]) <= cut1)
    if prior <= 0:
        return None
    return (recent / prior - 1) * 100


def cut_summary(events, last_day, months=24):
    """Cuts among regular payouts in the last ``months``.

    Funds whose regular payouts vary a lot from one payment to the next
    (weekly option-income ETFs, for example) are reported as ``variable``:
    for them a lower payment is the normal case, not a cut.
    """
    regular = [e for e in events or [] if not e.get("special")]
    if last_day is None or len(regular) < 3:
        return {"variable": None, "cuts": None, "last_cut": None, "largest_cut_pct": None}
    window_start = last_day - timedelta(days=round(months * 30.44))
    recent = [e for e in regular if _day(e["date"]) and _day(e["date"]) > window_start]
    amounts = [e["amount"] for e in recent[-12:]] or [e["amount"] for e in regular[-12:]]
    avg = mean(amounts)
    cv = pstdev(amounts) / avg if avg > 0 and len(amounts) > 1 else 0.0
    # A fixed-rate payer repeats the same amount; a fund whose payment moves
    # a little every time (JEPI-style) is variable even with a small spread.
    pairs = list(zip(amounts, amounts[1:]))
    repeats = sum(1 for a, b in pairs if a > 0 and abs(b / a - 1) <= SAME_AMOUNT) / len(pairs) if pairs else 0.0
    if cv > VARIABLE_CV or repeats < FIXED_REPEAT_SHARE:
        return {"variable": True, "cuts": None, "last_cut": None, "largest_cut_pct": None,
                "variation_pct": round(cv * 100, 1)}
    cuts = []
    for prev, cur in zip(regular, regular[1:]):
        d = _day(cur["date"])
        if d is None or d <= window_start or prev["amount"] <= 0:
            continue
        step = (cur["amount"] / prev["amount"] - 1) * 100
        if step < CUT_STEP:
            cuts.append((d, step))
    return {
        "variable": False,
        "cuts": len(cuts),
        "last_cut": cuts[-1][0].isoformat() if cuts else None,
        "largest_cut_pct": round(min(s for _, s in cuts), 1) if cuts else None,
        "variation_pct": round(cv * 100, 1),
    }


# --------------------------------------------------------------------------
# Total return vs distributions on market prices
# --------------------------------------------------------------------------
def price_window_returns(prices, events, last_day, years):
    """Total return, price change and distribution yield, in %.

    prices: {date: close}. events: payout events with date, amount and the
    pre-ex-date close. Distributions are reinvested at that close. Full-year
    windows are annualized. ``years=None`` measures the actual returns and
    payouts from the first close when there is less than a year of trading.
    """
    if not prices or last_day is None:
        return None
    days = sorted(d for d in prices if d <= last_day)
    if len(days) < 2:
        return None
    end = days[-1]
    if years is None:
        d0 = days[0]
        if (end - d0).days >= 365:
            return None
    else:
        start_target = last_day - timedelta(days=round(365.25 * years))
        before = [d for d in days if d <= start_target]
        if not before or (start_target - before[-1]).days > 10:
            return None  # not enough history for this window
        d0 = before[-1]
    p0, p1 = prices[d0], prices[end]
    if not p0 or not p1:
        return None
    units = 1.0
    paid = 0.0
    for e in events or []:
        d = _day(e["date"])
        if d is None or not (d0 < d <= end):
            continue
        paid += e["amount"]
        close = e.get("close") or p0
        units *= 1 + e["amount"] / close
    total = units * p1 / p0
    span_days = (end - d0).days
    if years is None and paid <= 0:
        return None
    span = span_days / 365.25 if years is not None else 1
    return {
        "years": years,
        "start": d0.isoformat(), "end": end.isoformat(), "days": span_days,
        "total_return": (total ** (1 / span) - 1) * 100,
        "price_change": ((p1 / p0) ** (1 / span) - 1) * 100,
        "distribution_yield": paid / span / p0 * 100,
    }


# --------------------------------------------------------------------------
# One fund
# --------------------------------------------------------------------------
def _coverage(total_return, dist_yield):
    if total_return is None or dist_yield is None or dist_yield <= 0:
        return None, None
    return total_return / dist_yield, max(0.0, dist_yield - total_return)


def _window(label, source, total_return, dist_yield, price_change=None):
    cov, shortfall = _coverage(total_return, dist_yield)
    return {
        "label": label, "source": source,
        "total_return": _round(total_return), "distribution_yield": _round(dist_yield),
        "price_change": _round(price_change),
        "coverage": _round(cov, 2), "paid_from_capital": _round(shortfall),
    }


def _round(value, digits=1):
    return round(value, digits) if value is not None else None


def _source_day(value):
    """CEF Connect's M/D/YYYY display date."""
    try:
        m, d, y = (int(x) for x in str(value).strip().split("/"))
        return date(y, m, d)
    except (TypeError, ValueError):
        return None


SOURCE_KEYS = (("income", "Income"), ("lt_gain", "CapitalLT"), ("st_gain", "CapitalST"),
               ("roc", "CapitalReturn"))


def reported_sources(rows, today, days=365):
    """Issuer-reported sources of the payouts paid in the last ``days``.

    rows: CEF Connect distribution history (TotDiv, Income, CapitalLT,
    CapitalST, CapitalReturn, PayDateDisplay, ExDivDateDisplay, Special).
    Payments not yet paid are left out; a payment listed twice counts once.
    Whatever a payment's parts don't account for is "unspecified".

    Returns None without a paid payment in the window, else per-share sums
    and each source's share of the total, in percent.
    """
    start = today - timedelta(days=days)
    seen = set()
    sums = {k: 0.0 for k, _ in SOURCE_KEYS}
    sums["unspecified"] = 0.0
    total = 0.0
    paid = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        pay = _source_day(r.get("PayDateDisplay"))
        amount = _num(r.get("TotDiv"))
        if pay is None or amount is None or amount <= 0 or not (start < pay <= today):
            continue
        key = (r.get("ExDivDateDisplay"), pay, round(amount, 6))
        if key in seen:
            continue
        seen.add(key)
        parts = {k: max(_num(r.get(field)) or 0.0, 0.0) for k, field in SOURCE_KEYS}
        for k, v in parts.items():
            sums[k] += v
        sums["unspecified"] += max(amount - sum(parts.values()), 0.0)
        total += amount
        paid.append(pay)
    if not paid:
        return None
    shares = {k: round(v / total * 100, 1) for k, v in sums.items()}
    return {
        "payments": len(paid),
        "first_paid": min(paid).isoformat(),
        "last_paid": max(paid).isoformat(),
        "total_per_share": round(total, 6),
        "per_share": {k: round(v, 6) for k, v in sums.items()},
        "pct": shares,
        "roc_pct": shares["roc"],
    }


def assess_fund(kind, analysis, market_prices=None, cef_row=None, sources=None):
    """Health of one fund's distribution.

    kind:          "cef" or "option_income"
    analysis:      distribution_analysis.analyze_distribution_market output
    market_prices: {date: close} from the same market history
    cef_row:       CEF Connect normalized row (CEFs)
    sources:       reported_sources output (CEFs), shown as reported; it
                   doesn't change the status
    """
    out = {"kind": kind, "status": "unknown", "reasons": [], "reported_sources": sources}
    if not analysis or analysis.get("status") != "ok":
        out["reasons"].append((analysis or {}).get("message") or "No distribution history available.")
        return out
    events = analysis.get("events") or []
    last_day = _day(analysis.get("price_date"))
    out.update({
        "frequency": analysis.get("frequency"),
        "ttm_yield": _round(_num(analysis.get("ttm_yield"))),
        "latest_yield": _round(_num(analysis.get("latest"))),
        "latest_amount": _num(analysis.get("latest_amount")),
        "latest_date": analysis.get("latest_date"),
        "payout_trend": _round(_num(analysis.get("payout_trend"))),
        "ttm_change": _round(payout_change(events, last_day, analysis.get("history_start"))),
        "cuts": cut_summary(events, last_day),
    })

    windows = []
    cef = cef_row or {}
    if kind == "cef" and _num(cef.get("distribution_rate_nav")) is not None:
        rate = _num(cef.get("distribution_rate_nav"))
        r1 = _num(cef.get("return_on_nav_1y"))
        r_long, long_label = _num(cef.get("return_on_nav_5y")), "5Y"
        if r_long is None:
            r_long, long_label = _num(cef.get("return_on_nav_3y")), "3Y"
        if r1 is not None:
            windows.append(_window("1Y", "nav", r1, rate))
        if r_long is not None:
            windows.append(_window(long_label, "nav", r_long, rate))
        out["cef"] = {
            "premium_discount": _round(_num(cef.get("premium_discount")), 2),
            "z_score_1y": _round(_num(cef.get("z_score_1y")), 2),
            "unii_per_share": _num(cef.get("unii_per_share")),
            "managed_distribution": bool(cef.get("is_managed_distribution")),
            "distribution_rate_nav": _round(rate, 2),
            "distribution_rate_price": _round(_num(cef.get("distribution_rate_price")), 2),
            "leverage_ratio": _round(_num(cef.get("leverage_ratio"))),
        }
    else:
        for years, label in ((1, "1Y"), (3, "3Y")):
            r = price_window_returns(market_prices, events, last_day, years)
            if r:
                windows.append(_window(label, "price", r["total_return"], r["distribution_yield"],
                                       r["price_change"]))
    too_short = None
    if not any(w["coverage"] is not None for w in windows):
        r = price_window_returns(market_prices, events, last_day, None)
        if r and r["days"] < MIN_SHORT_WINDOW_DAYS:
            too_short = r["days"]
        elif r:
            windows.append({
                **_window("Since first close", "price", r["total_return"], r["distribution_yield"], r["price_change"]),
                "start": r["start"], "end": r["end"], "days": r["days"],
            })
    out["windows"] = windows

    # Status: the longest window decides coverage; the payout record and,
    # for CEFs, UNII add reasons and can raise the level.
    reasons = []
    level = 0  # 0 covered, 1 watch, 2 uncovered
    primary = next((w for w in reversed(windows) if w["coverage"] is not None), None)
    if primary:
        cov = primary["coverage"]
        period = primary["label"]
        if "days" in primary:
            days = primary["days"]
            period += f" ({days} {'day' if days == 1 else 'days'})"
        share = f"{max(cov, 0):.0%}"
        if cov < UNCOVERED_BELOW:
            level = 2
        elif cov < COVERED_AT:
            level = 1
        result = f"{share} of the payout" if level else f"the payout ({share})"
        reasons.append(f"{period} total return covered {result}")
    year = next((w for w in windows if w["label"] == "1Y"), None)
    if year and year is not primary and year["coverage"] is not None and year["coverage"] < COVERED_AT and level < 2:
        reasons.append(f"Last year's total return covered {max(year['coverage'], 0) * 100:.0f}%")
        level = max(level, 1)
    ttm = out["ttm_change"]
    if ttm is not None and ttm <= TTM_CUT_SEVERE:
        level = 2
        reasons.append(f"Payout per share down {abs(ttm):.0f}% on the year before")
    elif ttm is not None and ttm <= TTM_CUT_WATCH:
        level = max(level, 1)
        reasons.append(f"Payout per share down {abs(ttm):.0f}% on the year before")
    cuts = out["cuts"]
    if cuts.get("variable") is False and cuts.get("cuts"):
        level = max(level, 1)
        reasons.append(f"{cuts['cuts']} cut{'s' if cuts['cuts'] > 1 else ''} in 24 months")
    unii = (out.get("cef") or {}).get("unii_per_share")
    if unii is not None and unii < 0:
        level = max(level, 1)
        reasons.append("Negative UNII: paying out more net income than it has earned")
    if primary is None and ttm is None:
        if too_short is not None:
            reasons.insert(0, f"Only {too_short} days of prices; coverage needs at least {MIN_SHORT_WINDOW_DAYS}")
        out["reasons"] = reasons or ["Not enough history to judge coverage."]
        return out
    out["status"] = ("covered", "watch", "uncovered")[level]
    out["reasons"] = reasons
    return out


def summarize(funds):
    """Counts by status and the yearly income from each group."""
    out = {"covered": 0, "watch": 0, "uncovered": 0, "unknown": 0,
           "income": {"covered": 0.0, "watch": 0.0, "uncovered": 0.0, "unknown": 0.0}}
    for f in funds:
        s = f.get("status", "unknown")
        out[s] = out.get(s, 0) + 1
        out["income"][s] = round(out["income"].get(s, 0.0) + (_num(f.get("annual_income")) or 0.0), 2)
    return out


# ── status log ──────────────────────────────────────────────────────────────
# One row per fund per day (distribution_health_log, schema migration 2), so
# the Action Center can say when a fund got worse, e.g. "Watch to Uncovered".
# "unknown" is a failed or too-short reading, not a status, so it isn't logged.

STATUS_RANK = {"covered": 0, "watch": 1, "uncovered": 2}
STATUS_LABEL = {"covered": "Covered", "watch": "Watch", "uncovered": "Uncovered"}


def record_statuses(conn, funds, observed_on):
    """Upsert each fund's status for the day; a later reading that day wins."""
    import json

    for f in funds:
        status = f.get("status")
        ticker = str(f.get("ticker") or "").strip().upper()
        if not ticker or status not in STATUS_RANK:
            continue
        conn.execute(
            "INSERT INTO distribution_health_log (ticker, observed_on, status, reasons) VALUES (?,?,?,?) "
            "ON CONFLICT(ticker, observed_on) DO UPDATE SET status=excluded.status, reasons=excluded.reasons",
            (ticker, observed_on, status, json.dumps(f.get("reasons") or [])),
        )


def worsened(conn, tickers, since):
    """Funds whose latest status change, on or after ``since``, was for the worse.

    One entry per ticker (newest change only), worst first: a fund that slipped
    and then recovered inside the window isn't listed.
    """
    import json

    wanted = sorted({str(t or "").strip().upper() for t in tickers} - {""})
    if not wanted:
        return []
    marks = ",".join("?" * len(wanted))
    rows = conn.execute(
        f"SELECT ticker, observed_on, status, reasons FROM distribution_health_log "
        f"WHERE ticker IN ({marks}) ORDER BY ticker, observed_on", wanted).fetchall()
    by_ticker = {}
    for ticker, observed_on, status, reasons in rows:
        by_ticker.setdefault(ticker, []).append((observed_on, status, reasons))
    out = []
    for ticker, readings in by_ticker.items():
        on, now, reasons = readings[-1]
        prev = None
        for day, status, _ in reversed(readings):
            if status != now:
                prev = status
                break
            on = day  # first day of the current run
        if prev is None or on < since or STATUS_RANK[now] <= STATUS_RANK[prev]:
            continue
        try:
            reasons = json.loads(reasons or "[]")
        except ValueError:
            reasons = []
        out.append({"ticker": ticker, "from": prev, "to": now, "on": on, "reasons": reasons})
    out.sort(key=lambda c: c["ticker"])
    out.sort(key=lambda c: c["on"], reverse=True)
    out.sort(key=lambda c: -STATUS_RANK[c["to"]])  # Uncovered first, then newest
    return out
