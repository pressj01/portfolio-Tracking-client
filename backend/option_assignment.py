"""Options Assignment Calendar: what open options would do if assigned.

Groups every open option leg by account and expiration and answers, per
account:

- how much cash the short puts could take if assigned, against the cash and
  money-market funds the account holds, expiration by expiration and in total;
- how many shares the short calls pledge, against the shares held;
- which short calls sit over an ex-dividend date (early assignment risk);
- what the account would look like after the assignments the user assumes:
  cash, shares, allocation and estimated yearly income.

Nothing here writes. The assumed prices and which legs are assigned are
hypothetical and never touch the trade ledger.

Settlement at expiration follows the usual rule: a leg in the money at the
assumed price settles (a short leg is assigned, a long leg is exercised), one
out of the money expires. Index options (SPX, SPXW, XSP, NDX, RUT, ...) settle
in cash for the intrinsic value instead of delivering shares.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

# Cash-settled index options: the quote symbol and the factor from the quote
# to the option's underlying value (XSP is a tenth of the S&P 500 index).
CASH_SETTLED_INDEXES = {
    "SPX": ("^SPX", 1.0), "SPXW": ("^SPX", 1.0), "SPXPM": ("^SPX", 1.0),
    "XSP": ("^SPX", 0.1),
    "NDX": ("^NDX", 1.0), "NDXP": ("^NDX", 1.0), "XND": ("^NDX", 0.01),
    "RUT": ("^RUT", 1.0), "RUTW": ("^RUT", 1.0), "MRUT": ("^RUT", 0.1),
    "VIX": ("^VIX", 1.0), "VIXW": ("^VIX", 1.0),
    "DJX": ("^DJI", 0.01),
}

# How far apart payments fall, to project the next ex-date from the last one.
_FREQUENCY_STEP = {
    "W": ("days", 7), "BW": ("days", 14),
    "M": ("months", 1), "Q": ("months", 3), "S": ("months", 6), "SA": ("months", 6),
    "A": ("months", 12), "Y": ("months", 12),
}

# Within this share of the strike, a leg is called at the money.
_AT_THE_MONEY = 0.005


def is_cash_settled(underlying):
    return str(underlying or "").strip().upper() in CASH_SETTLED_INDEXES


def quote_symbol(underlying):
    """(symbol to quote, factor from that quote to the underlying's value)."""
    ticker = str(underlying or "").strip().upper()
    return CASH_SETTLED_INDEXES.get(ticker, (ticker, 1.0))


def _parse_date(value):
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text[:10] if fmt == "%Y-%m-%d" else text, fmt).date()
        except ValueError:
            continue
    return None


def _add_months(day, months):
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    last = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
    return date(year, month, min(day.day, last))


def next_ex_dividend(last_ex_date, frequency, today):
    """The next ex-date on or after today: the recorded one, or projected
    forward from it by the payment frequency. Returns (date, projected)."""
    last = _parse_date(last_ex_date)
    if last is None:
        return None, False
    if last >= today:
        return last, False
    unit, step = _FREQUENCY_STEP.get(str(frequency or "").strip().upper(), (None, None))
    if not unit:
        return None, False
    nxt, count = last, 0
    while nxt < today and count < 120:
        count += 1
        nxt = last + timedelta(days=step * count) if unit == "days" else _add_months(last, step * count)
    return (nxt, True) if nxt >= today else (None, False)


def _moneyness(option_type, strike, price):
    """('ITM' | 'ATM' | 'OTM' | None, distance of the price from the strike in %)."""
    if price is None or not strike:
        return None, None
    distance = (price - strike) / strike * 100
    if abs(price - strike) <= strike * _AT_THE_MONEY:
        return "ATM", round(distance, 2)
    in_money = price < strike if option_type == "PUT" else price > strike
    return ("ITM" if in_money else "OTM"), round(distance, 2)


def _settles(leg, price):
    """Whether a leg settles at expiration at this price (strictly in the money)."""
    if price is None:
        return False
    if leg["option_type"] == "PUT":
        return price < leg["strike"]
    return price > leg["strike"]


def _pair_verticals(legs, option_type):
    """Contracts of short legs offset by long legs of the same type, account,
    underlying and expiration (a vertical spread). A long put protects a short
    put at a higher strike; a long call covers a short call at a higher strike.

    Returns {short leg_id: [(long leg, contracts), ...]}.
    """
    shorts = sorted(
        (leg for leg in legs if leg["option_type"] == option_type and leg["side"] == "SHORT"),
        key=lambda leg: -leg["strike"] if option_type == "PUT" else leg["strike"],
    )
    longs = [
        {"leg": leg, "left": leg["contracts"]}
        for leg in legs if leg["option_type"] == option_type and leg["side"] == "LONG"
    ]
    # Pair each short with the closest protecting long first.
    longs.sort(key=lambda item: -item["leg"]["strike"] if option_type == "PUT" else item["leg"]["strike"])
    pairs = defaultdict(list)
    for short in shorts:
        need = short["contracts"]
        for item in longs:
            if need <= 0:
                break
            protects = (
                item["leg"]["strike"] < short["strike"] if option_type == "PUT"
                else item["leg"]["strike"] > short["strike"]
            )
            if not protects or item["left"] <= 0:
                continue
            used = min(need, item["left"])
            item["left"] -= used
            need -= used
            pairs[short["leg_id"]].append((item["leg"], used))
    return pairs


def _leg_rows(trades, today):
    """Flatten open trades to the legs that still carry contracts."""
    legs = []
    for trade in trades:
        for leg in trade.get("legs") or []:
            contracts = int(leg.get("open_contracts") or 0)
            expiration = _parse_date(leg.get("expiration"))
            if contracts <= 0 or expiration is None:
                continue
            legs.append({
                "leg_id": int(leg["id"]),
                "trade_id": int(trade["id"]),
                "profile_id": int(trade["profile_id"]),
                "profile_name": trade.get("profile_name"),
                "underlying": str(trade["underlying"]).strip().upper(),
                "strategy_type": trade.get("strategy_type"),
                "purpose": trade.get("purpose"),
                "option_type": str(leg["option_type"]).upper(),
                "side": str(leg["position_side"]).upper(),
                "strike": float(leg["strike"]),
                "contracts": contracts,
                "multiplier": int(leg.get("multiplier") or 100),
                "expiration": expiration.isoformat(),
                "expired": expiration < today,
                "days": (expiration - today).days,
            })
    legs.sort(key=lambda leg: (leg["expiration"], leg["underlying"], leg["option_type"], leg["strike"]))
    return legs


def build_calendar(trades, *, holdings, cash, prices, dividends, today=None, assigned=None):
    """The Assignment Calendar for these open trades.

    trades     load_trades(...) rows (legs carry open_contracts).
    holdings   {(profile_id, TICKER): {"shares", "price", "value", "income"}};
               every holding of each account, for allocation and income.
    cash       {profile_id: {"cash", "money_market", "as_of"}}.
    prices     {TICKER: assumed underlying price or None}.
    dividends  {TICKER: {"ex_date", "frequency", "amount", "income_per_share"}}.
    assigned   {leg_id: bool}: the user's choice of which legs settle; the
               default is every leg in the money at the assumed price.
    """
    today = today or date.today()
    assigned = {int(k): bool(v) for k, v in (assigned or {}).items()}
    legs = _leg_rows(trades, today)

    by_account = defaultdict(list)
    for leg in legs:
        by_account[leg["profile_id"]].append(leg)

    accounts = []
    for profile_id, account_legs in sorted(by_account.items()):
        accounts.append(_account(
            profile_id, account_legs, holdings, cash.get(profile_id) or {},
            prices, dividends, today, assigned,
        ))

    open_accounts = [a for a in accounts if a["open_leg_count"]]
    return {
        "as_of": today.isoformat(),
        "accounts": accounts,
        "prices": {
            ticker: {"price": prices.get(ticker), "cash_settled": is_cash_settled(ticker)}
            for ticker in sorted({leg["underlying"] for leg in legs})
        },
        "totals": {
            "open_legs": sum(a["open_leg_count"] for a in accounts),
            "expired_legs": sum(len(a["expired"]) for a in accounts),
            "put_commitment": round(sum(a["put_commitment"] for a in open_accounts), 2),
            "available_cash": round(sum(a["available_cash"] for a in open_accounts), 2),
            "shortfall_accounts": sum(1 for a in open_accounts if a["put_shortfall"] > 0),
            "uncovered_call_accounts": sum(1 for a in open_accounts if any(c["shortfall"] > 0 for c in a["calls"])),
        },
    }


def _account(profile_id, legs, holdings, cash_row, prices, dividends, today, assigned):
    cash_value = float(cash_row.get("cash") or 0)
    money_market = float(cash_row.get("money_market") or 0)
    available = cash_value + money_market
    live = [leg for leg in legs if not leg["expired"]]
    expired = [leg for leg in legs if leg["expired"]]

    # Spreads: what part of each short leg a long leg offsets.
    groups = defaultdict(list)
    for leg in live:
        groups[(leg["underlying"], leg["expiration"])].append(leg)
    put_pairs, call_pairs = {}, {}
    for group in groups.values():
        put_pairs.update(_pair_verticals(group, "PUT"))
        call_pairs.update(_pair_verticals(group, "CALL"))

    for leg in live:
        _describe_leg(leg, prices, dividends, today, put_pairs, call_pairs, assigned)
    for leg in expired:
        leg["price"] = prices.get(leg["underlying"])
        leg["moneyness"], leg["distance_pct"] = _moneyness(leg["option_type"], leg["strike"], leg["price"])

    expirations = []
    running = 0.0
    for expiration in sorted({leg["expiration"] for leg in live}):
        day_legs = [leg for leg in live if leg["expiration"] == expiration]
        commitment = round(sum(leg["put_commitment"] for leg in day_legs), 2)
        running += commitment
        pledged = sum(leg["shares_pledged"] for leg in day_legs)
        expirations.append({
            "date": expiration,
            "days": day_legs[0]["days"],
            "legs": day_legs,
            "put_commitment": commitment,
            "cumulative_put_commitment": round(running, 2),
            "shortfall": round(max(0.0, running - available), 2),
            "shares_pledged": pledged,
            "settling_cash": round(sum(leg["cash_effect"] for leg in day_legs if leg["assigned"]), 2),
            "underlyings": sorted({leg["underlying"] for leg in day_legs}),
            "ex_dividend_risk": [leg["leg_id"] for leg in day_legs if (leg.get("ex_dividend") or {}).get("early_risk")],
        })

    calls = _call_coverage(profile_id, live, holdings)
    warnings = []
    total_commitment = round(running, 2)
    if total_commitment > available + 0.005:
        first = next((e for e in expirations if e["shortfall"] > 0), None)
        warnings.append({
            "kind": "put_cash",
            "text": f"If every short put were assigned, it would take ${total_commitment:,.2f} in cash; "
                    f"this account has ${available:,.2f}. The first shortfall comes on {first['date']}.",
        })
    for call in calls:
        if call["shortfall"] > 0:
            warnings.append({
                "kind": "call_shares",
                "text": f"{call['ticker']}: short calls pledge {call['pledged']:,.0f} shares; "
                        f"the account holds {call['held']:,.4g}.",
            })
    for e in expirations:
        # Separate positions with short legs settling the same day; the legs
        # of one spread or condor are a single obligation.
        positions = {l["trade_id"] for l in e["legs"] if l["side"] == "SHORT"}
        e["overlapping_positions"] = len(positions)
        if len(positions) > 1:
            warnings.append({
                "kind": "same_day",
                "text": f"{e['date']}: {len(positions)} positions with short options expire together "
                        f"({', '.join(e['underlyings'])}).",
            })
    for leg in live:
        if (leg.get("ex_dividend") or {}).get("early_risk"):
            ex = leg["ex_dividend"]
            warnings.append({
                "kind": "ex_dividend",
                "text": f"{leg['underlying']} {leg['strike']:g} call is in the money over the "
                        f"{ex['date']} ex-date: it may be assigned the trading day before.",
            })

    return {
        "profile_id": profile_id,
        "name": legs[0]["profile_name"] or f"Account {profile_id}",
        "cash": round(cash_value, 2),
        "money_market": round(money_market, 2),
        "available_cash": round(available, 2),
        "cash_as_of": cash_row.get("as_of"),
        "open_leg_count": len(live),
        "expirations": expirations,
        "expired": expired,
        "put_commitment": total_commitment,
        "put_shortfall": round(max(0.0, total_commitment - available), 2),
        "calls": calls,
        "warnings": warnings,
        "preview": _preview(profile_id, live, holdings, available, prices, dividends),
    }


def _describe_leg(leg, prices, dividends, today, put_pairs, call_pairs, assigned):
    ticker = leg["underlying"]
    price = prices.get(ticker)
    units = leg["contracts"] * leg["multiplier"]
    cash_settled = is_cash_settled(ticker)
    leg["price"] = price
    leg["settlement"] = "cash" if cash_settled else "shares"
    leg["moneyness"], leg["distance_pct"] = _moneyness(leg["option_type"], leg["strike"], price)
    default = _settles(leg, price)
    leg["assumed_by_default"] = default
    leg["assigned"] = assigned.get(leg["leg_id"], default)

    pairs = (put_pairs if leg["option_type"] == "PUT" else call_pairs).get(leg["leg_id"], [])
    leg["protected_by"] = [
        {"leg_id": other["leg_id"], "strike": other["strike"], "contracts": used}
        for other, used in pairs
    ]
    protected = sum(used for _, used in pairs)

    # Cash a short put could take if assigned: the full strike for every
    # contract, less what a long put below it gives back.
    commitment = 0.0
    if leg["side"] == "SHORT" and leg["option_type"] == "PUT":
        if cash_settled:
            # Owes only the intrinsic value; without a long put that is at
            # most the strike (the index going to zero).
            commitment = sum((leg["strike"] - other["strike"]) * used * leg["multiplier"] for other, used in pairs)
            commitment += (leg["contracts"] - protected) * leg["strike"] * leg["multiplier"]
        else:
            commitment = leg["strike"] * units
            commitment -= sum(other["strike"] * used * leg["multiplier"] for other, used in pairs)
    leg["put_commitment"] = round(commitment, 2)
    leg["gross_put_commitment"] = round(leg["strike"] * units, 2) if leg["side"] == "SHORT" and leg["option_type"] == "PUT" else 0.0

    # Shares the short calls must deliver if assigned, less those a long call
    # above them would buy back.
    leg["shares_pledged"] = (
        (leg["contracts"] - protected) * leg["multiplier"]
        if leg["side"] == "SHORT" and leg["option_type"] == "CALL" and not cash_settled else 0
    )

    # What settling would do: shares in or out at the strike, or cash for the
    # intrinsic value. Short puts and long calls buy; short calls and long
    # puts sell.
    buys = (leg["option_type"] == "PUT") == (leg["side"] == "SHORT")
    if cash_settled:
        intrinsic = 0.0
        if price is not None:
            intrinsic = max(0.0, (leg["strike"] - price) if leg["option_type"] == "PUT" else (price - leg["strike"]))
        sign = -1 if leg["side"] == "SHORT" else 1
        leg["cash_effect"] = round(sign * intrinsic * units, 2)
        leg["share_effect"] = 0
    else:
        leg["cash_effect"] = round((-1 if buys else 1) * leg["strike"] * units, 2)
        leg["share_effect"] = units if buys else -units

    leg["ex_dividend"] = None
    if not cash_settled:
        info = dividends.get(ticker) or {}
        ex_day, projected = next_ex_dividend(info.get("ex_date"), info.get("frequency"), today)
        if ex_day and ex_day <= date.fromisoformat(leg["expiration"]):
            early = (
                leg["side"] == "SHORT" and leg["option_type"] == "CALL"
                and leg["moneyness"] in ("ITM", "ATM")
            )
            leg["ex_dividend"] = {
                "date": ex_day.isoformat(),
                "projected": projected,
                "amount": info.get("amount"),
                "early_risk": early,
            }


def _call_coverage(profile_id, legs, holdings):
    pledged = defaultdict(int)
    for leg in legs:
        if leg["shares_pledged"]:
            pledged[leg["underlying"]] += leg["shares_pledged"]
    rows = []
    for ticker, shares in sorted(pledged.items()):
        held = float((holdings.get((profile_id, ticker)) or {}).get("shares") or 0)
        rows.append({
            "ticker": ticker,
            "pledged": shares,
            "held": round(held, 4),
            "free": round(max(0.0, held - shares), 4),
            "shortfall": round(max(0.0, shares - held), 4),
        })
    return rows


def _preview(profile_id, legs, holdings, available, prices, dividends):
    """The account after the assumed assignments: cash, shares, allocation,
    and estimated yearly income. Every holding of the account is listed so the
    allocation adds up; only the tickers an assignment touches change."""
    settling = [leg for leg in legs if leg["assigned"]]
    cash_after = available + sum(leg["cash_effect"] for leg in settling)
    share_change = defaultdict(float)
    for leg in settling:
        if leg["share_effect"]:
            share_change[leg["underlying"]] += leg["share_effect"]

    rows = {}
    for (pid, ticker), holding in holdings.items():
        if pid != profile_id:
            continue
        rows[ticker] = {
            "ticker": ticker,
            "shares_before": float(holding.get("shares") or 0),
            "price": holding.get("price"),
            "value_before": float(holding.get("value") or 0),
            "income_per_share": holding.get("income_per_share"),
        }
    for ticker in share_change:
        if ticker not in rows:
            # Not held here: income at the rate another account records.
            rows[ticker] = {
                "ticker": ticker, "shares_before": 0.0, "price": None,
                "value_before": 0.0,
                "income_per_share": (dividends.get(ticker) or {}).get("income_per_share"),
            }

    income_unknown = []
    for ticker, row in rows.items():
        change = share_change.get(ticker, 0.0)
        assumed = prices.get(ticker)
        price = assumed if change and assumed is not None else row["price"]
        row["shares_after"] = round(row["shares_before"] + change, 4)
        row["share_change"] = round(change, 4)
        if change:
            row["value_after"] = round(row["shares_after"] * (price or 0), 2)
            # The rest of the holding is revalued at the assumed price too,
            # so before and after compare like with like.
            row["value_before"] = round(row["shares_before"] * (price or 0), 2) if price else row["value_before"]
        else:
            row["value_after"] = round(row["value_before"], 2)
        per_share = row["income_per_share"]
        if per_share is None:
            row["income_before"] = 0.0 if not row["shares_before"] else None
            row["income_after"] = None if row["shares_after"] else 0.0
            if change and row["shares_after"]:
                income_unknown.append(ticker)
        else:
            row["income_before"] = round(row["shares_before"] * per_share, 2)
            row["income_after"] = round(row["shares_after"] * per_share, 2)

    total_before = sum(r["value_before"] for r in rows.values()) + available
    total_after = sum(r["value_after"] for r in rows.values()) + cash_after
    for row in rows.values():
        row["weight_before"] = round(row["value_before"] / total_before * 100, 2) if total_before > 0 else None
        row["weight_after"] = round(row["value_after"] / total_after * 100, 2) if total_after > 0 else None

    changed = sorted((r for r in rows.values() if r["share_change"]), key=lambda r: r["ticker"])
    income_before = sum(r["income_before"] or 0 for r in rows.values())
    income_after = sum(r["income_after"] or 0 for r in rows.values())
    return {
        "assigned_legs": [leg["leg_id"] for leg in settling],
        "cash_before": round(available, 2),
        "cash_after": round(cash_after, 2),
        "cash_weight_before": round(available / total_before * 100, 2) if total_before > 0 else None,
        "cash_weight_after": round(cash_after / total_after * 100, 2) if total_after > 0 else None,
        "value_before": round(total_before, 2),
        "value_after": round(total_after, 2),
        "income_before": round(income_before, 2),
        "income_after": round(income_after, 2),
        "income_unknown": sorted(income_unknown),
        "changes": changed,
        "short_stock": [r["ticker"] for r in changed if r["shares_after"] < -1e-9],
    }


# ── Route ────────────────────────────────────────────────────────────────────

def _scope_data(conn, profile_ids):
    """Holdings, cash and dividend facts for the accounts in view."""
    import app as _app

    placeholders = ",".join("?" for _ in profile_ids)
    rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, description, classification_type,
                   quantity, current_price, current_value, div, div_frequency, ex_div_date,
                   estim_payment_per_year
              FROM all_account_info
             WHERE profile_id IN ({placeholders}) AND ticker IS NOT NULL""",
        profile_ids,
    ).fetchall()
    holdings, money_market, dividends = {}, defaultdict(float), {}
    for row in rows:
        row = dict(row)
        shares = float(row.get("quantity") or 0)
        if shares <= 0:
            continue
        pid, ticker = int(row["profile_id"]), row["ticker"]
        value = float(row.get("current_value") or 0) or shares * float(row.get("current_price") or 0)
        if _app._is_money_market_holding(row):
            money_market[pid] += value
            continue
        yearly = row.get("estim_payment_per_year")
        per_share = float(yearly) / shares if yearly not in (None, "") else None
        holdings[(pid, ticker)] = {
            "shares": shares,
            "price": float(row["current_price"]) if row.get("current_price") not in (None, "") else None,
            "value": value,
            "income_per_share": per_share,
        }
        # Accounts refresh at different times, so the same fund can carry an
        # older ex-date in one of them: keep the latest.
        known = dividends.get(ticker)
        latest = _parse_date(row.get("ex_div_date"))
        if known is None or (latest and latest > (_parse_date(known.get("ex_date")) or date.min)):
            dividends[ticker] = {
                "ex_date": row.get("ex_div_date"),
                "frequency": row.get("div_frequency"),
                "amount": float(row["div"]) if row.get("div") not in (None, "") else None,
                "income_per_share": per_share,
                "price": holdings[(pid, ticker)]["price"],
            }
    cash_rows = conn.execute(
        f"SELECT id, cash_value, cash_updated_at FROM profiles WHERE id IN ({placeholders})",
        profile_ids,
    ).fetchall()
    cash = {
        int(row["id"]): {
            "cash": float(row["cash_value"] or 0),
            "money_market": round(money_market.get(int(row["id"]), 0.0), 2),
            "as_of": row["cash_updated_at"],
        }
        for row in cash_rows
    }
    return holdings, cash, dividends


def _market_prices(tickers, dividends, quote=True):
    """Each underlying's price: a held position's saved price, else a quote
    (unless quote is False, as on the Action Center, which must not wait on
    the network)."""
    prices = {}
    for ticker in tickers:
        held = (dividends.get(ticker) or {}).get("price")
        if held and not is_cash_settled(ticker):
            prices[ticker] = round(float(held), 4)
            continue
        if not quote:
            prices[ticker] = None
            continue
        symbol, factor = quote_symbol(ticker)
        try:
            from options_api import _fetch_quote
            quote = _fetch_quote(symbol)
            last = quote.get("last") or quote.get("prev_close")
            prices[ticker] = round(float(last) * factor, 4) if last else None
        except Exception:
            prices[ticker] = None
    return prices


def calendar_for_view(conn, is_aggregate, profile_ids, quote=False):
    """The calendar at market prices for a portfolio view, for callers other
    than the page (the Action Center). Without quotes, an underlying no
    account holds has no price: its commitments still count, its moneyness
    and early-assignment risk are unknown."""
    from option_trade_tracker import _option_trade_read_scope, load_trades

    profile_ids, _ = _option_trade_read_scope(conn, is_aggregate, profile_ids)
    trades = load_trades(conn, profile_ids, status="OPEN")
    if not trades:
        return None
    holdings, cash, dividends = _scope_data(conn, profile_ids)
    underlyings = sorted({str(t["underlying"]).strip().upper() for t in trades})
    prices = _market_prices(underlyings, dividends, quote=quote)
    return build_calendar(trades, holdings=holdings, cash=cash, prices=prices, dividends=dividends)


def action_items(calendar):
    """Action Center warnings from a calendar: [(id, title, detail, metric)].

    Short puts that could need more cash than an account has, short calls
    pledging more shares than held, and in-the-money short calls over an
    ex-date (often assigned the trading day before it).
    """
    if not calendar:
        return []
    accounts = [a for a in calendar["accounts"] if a["open_leg_count"]]
    items = []

    short = [a for a in accounts if a["put_shortfall"] > 0]
    if short:
        parts = []
        for a in short[:4]:
            first = next((e["date"] for e in a["expirations"] if e["shortfall"] > 0), None)
            parts.append(
                f"{a['name']} needs ${a['put_commitment']:,.0f} with ${a['available_cash']:,.0f} available"
                + (f", short from {first}" if first else "")
            )
        items.append((
            "option-put-cash-shortfall",
            "Short puts could need more cash than you have",
            "If every short put were assigned: " + "; ".join(parts)
            + ". Add cash, or plan to close or roll before expiration.",
            round(sum(a["put_shortfall"] for a in short), 2),
        ))

    uncovered = [(a, c) for a in accounts for c in a["calls"] if c["shortfall"] > 0]
    if uncovered:
        shown = ", ".join(
            f"{c['ticker']} in {a['name']} ({c['pledged']:,.0f} pledged, {c['held']:,.4g} held)"
            for a, c in uncovered[:4]
        )
        items.append((
            "option-uncovered-calls",
            "Calls pledge more shares than you hold",
            f"Assignment would leave you short stock: {shown}.",
            len(uncovered),
        ))

    early = [
        (a, leg)
        for a in accounts for e in a["expirations"] for leg in e["legs"]
        if (leg.get("ex_dividend") or {}).get("early_risk")
    ]
    if early:
        shown = ", ".join(
            f"{leg['underlying']} {leg['strike']:g} call before the {leg['ex_dividend']['date']} ex-date"
            for _, leg in early[:4]
        )
        items.append((
            "option-early-assignment",
            "In-the-money calls may be assigned early",
            f"These short calls are in the money ahead of an ex-dividend date, so they are often "
            f"assigned the trading day before it and the dividend goes to the buyer: {shown}.",
            len(early),
        ))
    return items


def register_routes(app, get_profile_filter):
    from flask import jsonify, request

    from config import get_connection
    from option_trade_tracker import _option_trade_read_scope, load_trades

    def respond(body):
        is_aggregate, profile_ids = get_profile_filter()
        conn = get_connection()
        try:
            profile_ids, scope = _option_trade_read_scope(conn, is_aggregate, profile_ids)
            trades = load_trades(conn, profile_ids, status="OPEN")
            holdings, cash, dividends = _scope_data(conn, profile_ids)
        finally:
            conn.close()
        underlyings = sorted({str(t["underlying"]).strip().upper() for t in trades})
        market = _market_prices(underlyings, dividends)
        overrides = {}
        for ticker, value in (body.get("prices") or {}).items():
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if number > 0:
                overrides[str(ticker).strip().upper()] = number
        prices = {**market, **overrides}
        try:
            assigned = {int(k): bool(v) for k, v in (body.get("assigned") or {}).items()}
        except (TypeError, ValueError):
            return jsonify({"error": "assigned must map leg ids to true or false"}), 400
        result = build_calendar(
            trades, holdings=holdings, cash=cash, prices=prices,
            dividends=dividends, assigned=assigned,
        )
        for ticker, row in result["prices"].items():
            row["market"] = market.get(ticker)
            row["assumed"] = ticker in overrides
        result["scope"] = scope
        return jsonify(result)

    @app.get("/api/option-trades/assignment-calendar")
    def api_option_assignment_calendar():
        return respond({})

    # A what-if: assumed prices and assignments. Read-only like the GET.
    @app.post("/api/option-trades/assignment-calendar")
    def api_option_assignment_preview():
        return respond(request.get_json(silent=True) or {})
