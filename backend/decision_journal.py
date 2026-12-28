"""Equal-capital comparisons using execution prices or historical closes."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import re

from drip_ledger import Market
from market_calendar import is_nyse_trading_day


def unpack(row):
    entry = dict(row)
    entry.update(json.loads(entry.pop("trade_details", "{}")))
    thesis = entry.pop("thesis_json", None)
    if thesis:
        entry["thesis"] = json.loads(thesis)
    return entry


def sources(conn, ids, today):
    """Account-specific executions and position estimates for editable drafts."""
    if not ids:
        return []
    marks = ",".join("?" for _ in ids)
    records = []
    for row in conn.execute(f"""
            SELECT t.id, t.profile_id, p.name AS account, UPPER(TRIM(t.ticker)) AS ticker,
                   t.transaction_date AS day, UPPER(t.transaction_type) AS action,
                   ABS(t.shares) AS shares, t.price_per_share AS price, t.notes,
                   ABS(COALESCE(t.fees,0)) AS fees
            FROM transactions t JOIN profiles p ON p.id=t.profile_id
            WHERE t.profile_id IN ({marks}) AND t.shares != 0 AND t.transaction_date <= ?
            AND UPPER(t.transaction_type) IN ('BUY','SELL','SHORT','SELL_SHORT','SELL SHORT','COVER','BUY_TO_COVER')
            ORDER BY t.transaction_date DESC,t.id DESC""", [*ids, today.isoformat()]):
        item = dict(row)
        notes = (item.pop("notes") or "").lower()
        if any(tag in notes for tag in ("[adjustment]", "[opening balance]", "[estimated opening lot]")):
            continue
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["day"] or ""):
            continue
        if not item["price"] or item["price"] <= 0:
            item["price"] = None
        if item["action"] in ("COVER", "BUY_TO_COVER"):
            item["action"] = "COVER"
        elif item["action"] not in ("BUY", "SELL"):
            item["action"] = "SHORT"
        records.append(item)
    for row in conn.execute(f"""
            SELECT h.profile_id, p.name AS account, UPPER(TRIM(h.ticker)) AS ticker,
                   h.purchase_date AS day, ABS(h.quantity) AS shares,
                   CASE WHEN h.quantity < 0 THEN 'SHORT' ELSE 'BUY' END AS action,
                   COALESCE(NULLIF(h.broker_price_paid,0), h.price_paid) AS price
            FROM all_account_info h JOIN profiles p ON p.id=h.profile_id
            WHERE h.profile_id IN ({marks}) AND h.quantity != 0 ORDER BY h.ticker""", ids):
        item = dict(row)
        if not item["price"] or item["price"] <= 0:
            item["price"] = None
        try:
            purchased = date.fromisoformat(item["day"] or "")
            item["day"] = purchased.isoformat() if purchased <= today else None
        except ValueError:
            item["day"] = None
        item["position"] = True
        records.append(item)
    return records


def to_cents(amount):
    return int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))


def group_draft(conn, data, allowed, today, existing):
    """Snapshot selected executions. Editing notes must not reprice a saved group."""
    keys = data.get("transaction_ids")
    old = unpack(existing) if existing else {}
    saved = old.get("fills", [])
    if keys is None and saved:
        fills = saved
    else:
        if not isinstance(keys, list) or not keys or any(type(k) is not int for k in keys):
            raise ValueError("Choose at least one transaction.")
        if len(set(keys)) != len(keys):
            raise ValueError("A transaction can only appear once in a decision.")
        wanted = set(keys)
        fills = [{k: item[k] for k in ("id", "profile_id", "ticker", "day", "action", "shares", "price", "fees")}
                 for item in sources(conn, allowed, today)
                 if item.get("id") in wanted and item["action"] in ("BUY", "SELL")]
        if len(fills) != len(keys):
            raise ValueError("Some transactions are no longer available in this account.")
        fills.sort(key=lambda r: (r["day"], r["id"]))
    first = fills[0]
    if first["profile_id"] not in allowed or any(
            r["profile_id"] != first["profile_id"] or r["ticker"] != first["ticker"] for r in fills):
        raise ValueError("Group buys and sells for one ticker in one account.")
    return dict(data, chosen=first["ticker"], decided=first["day"], fills=fills)


def validate(data, today, lookup=None):
    if not isinstance(data, dict):
        raise ValueError("Enter a decision.")
    kind = data.get("kind")
    if kind not in ("Purchase", "Sale", "Replacement", "Option", "Short sale", "Trade group"):
        raise ValueError("Choose a decision type.")

    def field(key):
        value = data.get(key, "")
        if not isinstance(value, str) or len(value) > 4000:
            raise ValueError("Use at most 4,000 characters per field.")
        return value.strip()

    def ticker(key):
        symbol = field(key).upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,19}", symbol):
            raise ValueError("Enter a valid ticker.")
        return symbol

    trade = None
    if kind == "Option" and data.get("trade_id"):
        trade = lookup(data["trade_id"]) if lookup else None
        if not trade:
            raise ValueError("Select an option trade in this portfolio.")
    original = ticker("original") if kind in ("Replacement", "Sale") else ""
    chosen = trade["underlying"] if trade else ("" if kind == "Sale" else ticker("chosen"))
    if original == chosen:
        raise ValueError("Choose two different tickers.")
    try:
        decided = date.fromisoformat(trade["opened_at"][:10] if trade else field("decided"))
        review = date.fromisoformat(field("review"))
    except ValueError:
        raise ValueError("Enter both dates.") from None
    if not date(1900, 1, 1) <= decided <= today or review < decided:
        raise ValueError("Use a past or current decision date and review on or after that date.")
    cents = data.get("cents")
    rationale, expectations = field("rationale"), field("expectations")
    if not rationale or not expectations:
        raise ValueError("Include your reasoning and expected outcome.")

    def number(key, minimum=0.000001):
        raw = data.get(key)
        try:
            value = Decimal(str(raw))
            if value.is_finite() and Decimal(str(minimum)) <= value <= 10**12:
                return value
        except InvalidOperation:
            pass
        raise ValueError(f"Enter a valid {key.replace('_', ' ')}.")

    def price(key):
        value = number(key) if data.get(key) not in (None, "") else None
        return float(value) if value else None

    details = {}
    buy = sell = None
    if kind == "Trade group":
        details = dict(fills=data["fills"])
        cents = sum(to_cents(Decimal(str(r["shares"])) * Decimal(str(r["price"])))
                    for r in data["fills"] if r["action"] == "BUY" and r["price"])
    elif trade:
        details = dict(trade_id=trade["id"], strategy=trade["strategy_type"])
        details["underlying_price"] = price("underlying_price")
        cents = round(trade["entry_net_amount"] * 100)
    elif kind == "Option":
        side, option_type = field("side"), field("option_type")
        if side not in ("Long", "Short") or option_type not in ("Call", "Put"):
            raise ValueError("Select the option type and direction.")
        contracts, multiplier = number("contracts", 1), number("multiplier", 1)
        units = contracts * multiplier
        if int(contracts) != contracts or int(multiplier) != multiplier or units > 10**9:
            raise ValueError("Use whole contracts and a whole multiplier.")
        expiration = date.fromisoformat(field("expiration"))
        if expiration < decided:
            raise ValueError("Expiration cannot precede the decision.")
        premium, fees = number("premium"), number("fees", 0)
        cents = to_cents((premium if side == "Short" else -premium) * units)
        details = dict(side=side, option_type=option_type, contracts=int(contracts), multiplier=int(multiplier),
                       underlying_price=float(number("underlying_price")),
                       premium=float(premium), strike=float(number("strike")), fees=float(fees),
                       expiration=expiration.isoformat())
        if field("closed") or data.get("exit_price") not in ("", None):
            if not field("closed") or data.get("exit_price") in ("", None):
                raise ValueError("Enter both a closing date and an exit premium.")
            closed = date.fromisoformat(field("closed"))
            if not decided <= closed <= min(expiration, today):
                raise ValueError("Check the closing date against the trade dates and today.")
            exit_price = number("exit_price", 0)
            pnl = (exit_price - premium) * units * (1 if side == "Long" else -1) - fees
            details.update(closed=closed.isoformat(), exit_price=float(exit_price), pnl=to_cents(pnl) / 100)
    elif kind == "Short sale":
        sell = float(number("sell_price"))
        shares = number("sell_shares")
        cents = to_cents(shares * number("sell_price"))
        if cents <= 0:
            raise ValueError("Enter at least one cent of short sale proceeds.")
        details = dict(sell_shares=float(shares))
        if field("covered") or data.get("cover_price") not in ("", None):
            if not field("covered"):
                raise ValueError("Enter the cover date and price together.")
            covered = date.fromisoformat(field("covered"))
            if not decided <= covered <= today:
                raise ValueError("Check the cover date.")
            details.update(covered=covered.isoformat(), cover_price=float(number("cover_price")))
    else:
        buy = price("buy_price") if chosen else None
        sell = price("sell_price") if original else None
        if data.get("mode") == "shares":
            details["mode"] = "shares"
            for side, symbol in (("buy", chosen), ("sell", original)):
                if not symbol:
                    continue
                shares = number(side + "_shares")
                total = to_cents(shares * number(side + "_price"))
                if not 0 < total <= 10**14:
                    raise ValueError("Check the share quantity and trade price.")
                details[side + "_shares"] = float(shares)
                details[side + "_cents"] = total
            cents = max(details.get("buy_cents", 0), details.get("sell_cents", 0))
        if type(cents) is not int or not 0 < cents <= 10**14:
            raise ValueError("Enter a positive dollar amount with up to two decimal places.")
    if abs(cents) > 10**14:
        raise ValueError("Check the premium and number of contracts.")

    return (kind, decided.isoformat(), review.isoformat(), original, chosen, cents,
            rationale, expectations, field("notes"), int(data.get("reviewed") == 1),
            buy, sell, json.dumps(details))


def option_results(entry, today, trade):
    events = trade["realized_events"] if trade else (
        [dict(date=entry["closed"], amount=entry["pnl"])] if entry.get("closed") else [])
    closed = trade.get("closed_at") if trade else entry.get("closed")
    def result(day):
        amounts = [e["amount"] for e in events if e["date"][:10] <= day.isoformat()]
        return round(sum(amounts), 2) if amounts else None

    rows = []
    for days in (30, 90, 180, 365):
        target = date.fromisoformat(entry["decided"]) + timedelta(days=days)
        status = "Upcoming" if target > today else (
            "Closed" if closed and closed[:10] <= target.isoformat() else "Open")
        rows.append(dict(days=days, due=target.isoformat(), status=status,
                         pnl=result(target) if target <= today else None))
    return dict(rows=rows, realized=result(today), closed=closed,
                fees=trade["total_fees"] if trade else entry["fees"],
                legs=[dict({k: leg[k] for k in ("position_side", "option_type", "contracts", "strike", "expiration")},
                           premiums=[e["price"] for e in leg["executions"] if e["action"] in ("BTO", "STO")])
                      for leg in trade["legs"]] if trade else [])


def session(day):
    while not is_nyse_trading_day(day.isoformat()):
        day -= timedelta(days=1)
    return day


def simulate(market, capital, start, end, reinvest, execution, quantity=None):
    if market is None:  # uninvested cash
        return dict(value=capital, distributions=0)
    prices = dict(zip(market.days, market.closes))
    if end not in prices or (execution is None and start not in prices):
        return None
    # The provider restates all closes and distributions in today's share units.
    # Only a broker fill is in the original units, so adjust it exactly once.
    shares = (quantity or capital / execution) * market.factor_after(start) if execution else capital / prices[start]
    income = 0
    for day, amount in market.distributions:
        if start < day <= end:
            paid = shares * amount
            income += paid
            if reinvest:
                if day not in prices:
                    return None
                shares += paid / prices[day]
    value = shares * prices[end] + (0 if reinvest else income)
    return dict(value=round(value, 2), distributions=round(income, 2))


def short_results(entry, today, history):
    start = date.fromisoformat(entry["decided"])
    cover = date.fromisoformat(entry["covered"]) if entry.get("covered") else None
    payload = history(entry["chosen"])
    market = Market(payload)
    prices = dict(zip(market.days, market.closes))
    shares = entry["sell_shares"] * market.factor_after(start)
    rows = []
    for days in (0, 30, 90, 180, 365):
        target = start + timedelta(days=days) if days else today
        row = dict(days=days, due=target.isoformat(), status="Upcoming")
        rows.append(row)
        if target > today:
            continue
        closed = cover and cover <= target
        end = cover if closed else session(target)
        if not days and not closed and market.days and market.days[-1] < end:
            end = market.days[-1]
        row.update(status="History unavailable", close=end.isoformat())
        if not payload or payload.get("distributions_complete") is False or not market.days or (
                market.days[0] > session(start) or market.days[-1] < session(end)):
            continue
        price = entry["cover_price"] / market.factor_after(end) if closed else prices.get(end)
        if price is None or end < start:
            continue
        owed = round(shares * sum(v for day, v in market.distributions if start < day <= end), 2)
        cost = round(shares * price, 2)
        row.update(status="Covered" if closed else "Open", cost=cost, owed=owed,
                   pnl=round(entry["cents"] / 100 - cost - owed, 2))
    return dict(rows=rows)


def group_results(entry, today, history):
    fills = entry["fills"]
    payload = history(entry["chosen"]) or {}
    market = Market(payload)
    prices = dict(zip(market.days, market.closes))
    start = date.fromisoformat(entry["decided"])
    rows = []
    for days in (0, 30, 90, 180, 365):
        target = start + timedelta(days=days) if days else today
        row = dict(days=days, due=target.isoformat(), status="Upcoming")
        rows.append(row)
        if target > today:
            continue
        trades = [r for r in fills if r["day"] <= target.isoformat()]
        if any(r["price"] is None for r in trades):
            row.update(status="Missing trade price")
            continue
        cash = income = shares = 0
        end = session(target)
        if not days and market.days:
            end = min(end, market.days[-1])
        # Ex-date entitlement is based on the previous close. Reinvested buys
        # already appear as executions and must not be simulated a second time.
        payouts = iter(market.distributions)
        payout = next(payouts, None)
        incomplete = False
        for trade in trades:
            day = date.fromisoformat(trade["day"])
            while payout and payout[0] <= day:
                income += shares * payout[1]
                payout = next(payouts, None)
            sign = 1 if trade["action"] == "BUY" else -1
            shares += sign * trade["shares"] * market.factor_after(day)
            cash -= sign * trade["shares"] * trade["price"] + trade["fees"]
            incomplete |= shares < -1e-6
        income += shares * sum(v for d, v in market.distributions if day < d <= end)
        closed = abs(shares) < 1e-6
        if incomplete:
            row.update(status="Check opening shares")
        elif (not market.days or market.days[0] > start or market.days[-1] < (day if closed else end)
              or end < day or payload.get("distributions_complete") is False or (not closed and end not in prices)):
            row.update(status="History unavailable")
        else:
            value = 0 if closed else shares * prices[end]
            row.update(status="Closed" if closed else "Open", close=end.isoformat(),
                       income=round(income, 2), value=round(value, 2), pnl=round(cash + income + value, 2))
    return dict(rows=rows)


def outcomes(entry, today, history, reinvest):
    entry = dict(entry)
    if entry.get("kind") == "Trade group":
        return group_results(entry, today, history)
    if entry.get("kind") == "Short sale":
        return short_results(entry, today, history)
    decided = date.fromisoformat(entry["decided"])
    start = session(decided)
    capital = entry["cents"] / 100
    markets = {"": None}
    rows = []
    for days in (30, 90, 180, 365):
        target = decided + timedelta(days=days)
        end = session(target)
        row = dict(days=days, due=target.isoformat(), close=end.isoformat(), status="Upcoming")
        rows.append(row)
        if target > today:
            continue
        for side in ("chosen", "original"):
            ticker = entry[side]
            if ticker not in markets:
                markets[ticker] = Market(history(ticker))
            prefix = "buy" if side == "chosen" else "sell"
            invested = entry.get(prefix + "_cents", entry["cents"]) / 100
            row[side] = simulate(markets[ticker], invested, start, end, reinvest,
                                 entry.get(prefix + "_price"), entry.get(prefix + "_shares"))
            if row[side] and invested < capital:
                row[side]["value"] = round(row[side]["value"] + capital - invested, 2)
        if row["chosen"] and row["original"]:
            row.update(status="Ready", difference=round(row["chosen"]["value"] - row["original"]["value"], 2))
        else:
            row["status"] = "Missing prices"
    return dict(start=start.isoformat(), rows=rows)
