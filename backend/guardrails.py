"""Saved Action Center rules. Only enabled rules request additional market data."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import math
import re

from distribution_analysis import analyze_distribution_market


# label, unit, comparison, suggested starting value, review page
METRICS = {
    "weight": ("Holding weight", "%", "above", 8, "/holdings"),
    "income_share": ("Share of monthly income", "%", "above", 12, "/dividends"),
    "monthly": ("Portfolio monthly income", "USD", "below", 8000, "/distributions?tab=portfolio"),
    "cut": ("Latest distribution cut", "%", "above", 10, "/distributions?tab=changes"),
    "assets": ("ETF assets", "USD", "below", 50000000, "/etf-provider-update"),
    "discount": ("CEF discount to NAV", "%", "above", 10, "/closed-cef-info"),
    "nav": ("Portfolio NAV erosion (1 year)", "level", "at least", 1, "/"),
}
PORTFOLIO = {"monthly", "nav"}
LEVELS = ["None", "Weak", "Strong"]


def options():
    return [dict(metric=k, label=v[0], unit=v[1], comparison=v[2], suggested=v[3],
                 portfolio=k in PORTFOLIO, route=v[4]) for k, v in METRICS.items()]


def save(conn, scope, rule_id, method, body, today):
    if rule_id is not None:
        found = conn.execute("SELECT id FROM portfolio_guardrails WHERE scope_key=? AND id=?",
                             (scope, rule_id)).fetchone()
        if not found:
            raise LookupError("Rule not found in this portfolio.")
    if method == "DELETE":
        conn.execute("DELETE FROM portfolio_guardrails WHERE id=? AND scope_key=?", (rule_id, scope))
        return
    if not isinstance(body, dict):
        raise ValueError("Enter a valid rule.")
    if method == "PATCH":
        if set(body) == {"enabled"} and isinstance(body["enabled"], bool):
            conn.execute("UPDATE portfolio_guardrails SET enabled=?, snooze_until=NULL WHERE id=? AND scope_key=?",
                         (body["enabled"], rule_id, scope))
        elif set(body) == {"days"} and type(body["days"]) is int and body["days"] in (0, 1, 7, 30):
            days = body["days"]
            until = (today + timedelta(days=days)).isoformat() if days else None
            conn.execute("UPDATE portfolio_guardrails SET snooze_until=? WHERE id=? AND scope_key=?",
                         (until, rule_id, scope))
        else:
            raise ValueError("Choose a valid pause or snooze option.")
        return
    metric = body.get("metric")
    if not isinstance(metric, str) or metric not in METRICS:
        raise ValueError("Select a rule type.")
    threshold = body.get("threshold")
    unit = METRICS[metric][1]
    if type(threshold) not in (float, int) or not 0 < threshold <= 1e15:
        raise ValueError("Enter a positive threshold.")
    if unit == "%" and threshold >= 100:
        raise ValueError("Choose a percentage below 100.")
    if unit == "level" and threshold not in (1, 2):
        raise ValueError("Select Weak or Strong.")
    priority, notify = body.get("priority"), body.get("notify")
    if priority not in ("warning", "info") or not isinstance(notify, bool):
        raise ValueError("Select a priority and notification preference.")
    if not isinstance(body.get("ticker", ""), str):
        raise ValueError("Choose a ticker or all eligible holdings.")
    ticker = body.get("ticker", "").strip().upper()
    if ticker and (metric in PORTFOLIO or not re.fullmatch(r"[A-Z0-9.^=-]{1,32}", ticker)):
        raise ValueError("Choose a valid ticker or leave it blank for all holdings.")
    fields = (metric, ticker, threshold, priority, notify, scope)
    if rule_id is None:
        conn.execute("""INSERT INTO portfolio_guardrails(metric,ticker,threshold,priority,notify,scope_key)
                        VALUES (?,?,?,?,?,?)""", fields)
    else:
        conn.execute("""UPDATE portfolio_guardrails SET metric=?,ticker=?,threshold=?,priority=?,notify=?
                        WHERE scope_key=? AND id=?""", (*fields, rule_id))


def latest_cut(market, today):
    result = analyze_distribution_market(market, today)
    regular = [p for p in result.get("events", []) if not p["special"]]
    if len(regular) < 2 or (today - date.fromisoformat(regular[-1]["date"])).days > 400:
        return None
    before, after = [p["amount"] * p["payments_per_year"] for p in regular[-2:]]
    return round(max(0, (1 - after / before) * 100), 8)


def _display(metric, value):
    unit = METRICS[metric][1]
    if unit == "level":
        return LEVELS[int(value)]
    return f"${value:,.2f}" if unit == "USD" else f"{value:,.2f}%"


def evaluate(conn, scope, holdings, assets, discounts, today, load_market, load_nav, logger,
             include_snoozed=False):
    """Check the scope's saved rules against holdings.

    include_snoozed checks snoozed rules as if active (Trade Preview asks
    whether a purchase would break a rule, snoozed or not). Paused rules stay
    paused: the user turned them off.
    """
    rules = [dict(r) for r in conn.execute(
        "SELECT * FROM portfolio_guardrails WHERE scope_key=? ORDER BY id DESC", (scope,))]
    if not rules:
        return []
    values = defaultdict(float)
    income = defaultdict(float)
    for h in holdings:
        symbol = str(h.get("ticker") or "").strip().upper()
        if not symbol:
            continue
        values[symbol] += float(h["current_value"] or 0)
        income[symbol] += float(h["approx_monthly_income"] or 0)
    symbols = set(values)
    total = sum(values.values())
    monthly = sum(income.values())
    readings = {
        "weight": {t: v / total * 100 for t, v in values.items()} if total > 0 else {},
        "income_share": {t: v / monthly * 100 for t, v in income.items()} if monthly > 0 else {},
        "monthly": {"": monthly} if symbols else {},
        "assets": assets, "discount": discounts, "nav": {}, "cut": {},
    }
    active = []
    for rule in rules:
        rule["enabled"] = bool(rule["enabled"])
        rule["notify"] = bool(rule["notify"])
        if not rule["enabled"]:
            rule["status"] = "paused"
        elif not include_snoozed and (rule["snooze_until"] or "") > today.isoformat():
            rule["status"] = "snoozed"
        else:
            rule["snooze_until"] = None
            active.append(rule)
    if symbols and any(r["metric"] == "nav" for r in active):
        try:
            level = load_nav()
            if level in ("none", "weak", "strong"):
                readings["nav"][""] = ("none", "weak", "strong").index(level)
        except Exception:
            logger.warning("Guardrail NAV assessment unavailable", exc_info=True)

    def cut(ticker):
        try:
            return ticker, latest_cut(load_market(ticker), today)
        except Exception:
            logger.warning("Guardrail payout history unavailable for %s", ticker, exc_info=True)
            return ticker, None

    targets = set()
    for r in active:
        if r["metric"] == "cut":
            targets.update({r["ticker"]} & symbols if r["ticker"] else symbols)
    if targets:
        with ThreadPoolExecutor(max_workers=6) as pool:
            readings["cut"] = dict(pool.map(cut, sorted(targets)))

    for rule in rules:
        key, limit, ticker = rule["metric"], rule["threshold"], rule["ticker"]
        label, _, comparison, _, route = METRICS[key]
        rule["title"] = f"{ticker + ' · ' if ticker else ''}{label} {comparison} {_display(key, limit)}"
        rule["route"] = route
        if "status" in rule:
            continue
        candidates = {""} if key in PORTFOLIO else ({ticker} if ticker else symbols)
        results = []
        for symbol in sorted(candidates):
            value = readings[key].get(symbol)
            if value is None or not math.isfinite(value):
                continue
            value = round(value, 8)
            hit = value >= limit if key == "nav" else value < limit if comparison == "below" else value > limit
            results.append(dict(ticker=symbol, value=value, hit=hit,
                                text=(symbol + " " if symbol else "") + _display(key, value)))
        results.sort(key=lambda r: r["value"], reverse=comparison != "below")
        hits = [r["text"] for r in results if r["hit"]]
        rule["status"] = "triggered" if hits else "clear" if results else "unavailable"
        rule["checked"] = len(results)
        if key in ("weight", "income_share"):
            rule["hit_tickers"] = [r["ticker"] for r in results if r["hit"]]
        rule["matches"] = hits
        rule["detail"] = (", ".join(hits[:4]) + (f" and {len(hits)-4} more" if len(hits) > 4 else "")
                          if hits else results[0]["text"] if results else "No matching data available.")
    return rules
