"""Trade Preview: a proposed purchase checked before it is placed.

Answers "How does my account change if I buy this?" against the portfolio as it is: which saved
My Rules the purchase would break or clear, and how sector exposure shifts.
Nothing here writes holdings or places trades.
"""

import math
import re

MAX_PURCHASES = 5
_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.^=-]{0,19}")


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def parse_purchases(body):
    """Validate the request body into [{ticker, amount, annual_income}]."""
    rows = body.get("purchases") if isinstance(body, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_PURCHASES:
        raise ValueError(f"Enter between one and {MAX_PURCHASES} purchases.")
    purchases, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Enter a ticker and amount for each purchase.")
        ticker = str(row.get("ticker") or "").strip().upper()
        if not _TICKER.fullmatch(ticker):
            raise ValueError("Enter a valid ticker for each purchase.")
        if ticker in seen:
            raise ValueError(f"{ticker} is listed more than once.")
        seen.add(ticker)
        amount, income = row.get("amount"), row.get("annual_income")
        if not _number(amount) or not 0 < amount <= 1e12:
            raise ValueError(f"Enter a positive amount for {ticker}.")
        if not _number(income) or income < 0:
            raise ValueError(f"Check the income estimate for {ticker}.")
        purchases.append({"ticker": ticker, "amount": float(amount), "annual_income": float(income)})
    return purchases


def apply_purchases(holdings, purchases):
    """Holdings rows with each purchase added as another lot.

    guardrails.evaluate sums rows by ticker, so a purchase of a held ticker
    adds to that position rather than replacing it.
    """
    after = [dict(h) for h in holdings]
    for p in purchases:
        after.append({
            "ticker": p["ticker"],
            "current_value": p["amount"],
            "approx_monthly_income": p["annual_income"] / 12,
        })
    return after


# Metrics the preview cannot recompute for a hypothetical portfolio.
NOT_PREVIEWED = {"nav"}


def compare_rules(before, after):
    """Pair each rule's current result with its result after the purchase.

    change is one of: "breaks" (clear now, triggered after), "clears"
    (triggered now, clear after), "still" (triggered both), "ok" (clear both),
    "paused", "not_previewed" or "unavailable".
    """
    after_by_id = {r["id"]: r for r in after}
    out = []
    for rule in before:
        later = after_by_id.get(rule["id"], rule)
        a, b = rule.get("status"), later.get("status")
        if rule["metric"] in NOT_PREVIEWED:
            change = "not_previewed"
        elif a == "paused":
            change = "paused"
        elif b == "triggered":
            change = "still" if a == "triggered" else "breaks"
        elif a == "triggered" and b == "clear":
            change = "clears"
        elif b == "clear":
            change = "ok"
        else:
            change = "unavailable"
        out.append({
            "id": rule["id"],
            "metric": rule["metric"],
            "ticker": rule.get("ticker") or "",
            "title": rule["title"],
            "route": rule["route"],
            "priority": rule["priority"],
            "change": change,
            "before": rule.get("detail") if a not in ("paused",) else None,
            "after": later.get("detail") if b not in ("paused",) else None,
        })
    order = {"breaks": 0, "still": 1, "clears": 2, "ok": 3, "unavailable": 4,
             "not_previewed": 5, "paused": 6}
    out.sort(key=lambda r: (order[r["change"]], r["priority"] != "warning", r["title"]))
    return out


def compare_sectors(before, after):
    """Bucket-by-bucket portfolio share before and after, largest move first."""
    def shares(report):
        return {r["name"]: (r["kind"], r["portfolio_pct"])
                for r in (report.get("sectors") or []) + (report.get("other") or [])}

    a, b = shares(before), shares(after)
    rows = []
    for name in set(a) | set(b):
        kind = (b.get(name) or a.get(name))[0]
        was = a.get(name, (kind, 0.0))[1]
        now = b.get(name, (kind, 0.0))[1]
        rows.append({"name": name, "kind": kind, "before_pct": round(was, 4),
                     "after_pct": round(now, 4), "change_pp": round(now - was, 4)})
    rows.sort(key=lambda r: (-abs(r["change_pp"]), -r["after_pct"], r["name"]))
    return rows
