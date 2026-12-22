"""Portfolio Time Machine: holdings, income and risk as of a chosen date.

Share counts start from today's holdings and walk backward, undoing every
BUY and SELL after the chosen date. That keeps positions whose opening lots
were imported rather than traded. Later splits are reversed so a past date
shows the shares and price of that day. Prices are the close on that date,
or the prior session. Income forecasts use only payments and saved forecasts
that existed on that date. Nothing here writes.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from database import expand_owner_rollup_profile_ids
from distribution_analysis import CADENCES, ESTIMATE_SOURCES
from market_calendar import is_nyse_trading_day
from transaction_import import is_cusip

QTY_EPS = 1e-6


def parse_day(value):
    text = str(value or "").strip()
    if not text:
        return None
    for fmt, size in (("%Y-%m-%d", 10), ("%m/%d/%Y", 10), ("%m/%d/%y", 8)):
        try:
            return datetime.strptime(text[:size], fmt).date()
        except ValueError:
            continue
    return None


def session_on_or_before(day):
    while not is_nyse_trading_day(day.isoformat()):
        day -= timedelta(days=1)
    return day


def _marks(ids):
    return ",".join("?" for _ in ids)


def _ticker(value):
    return str(value or "").strip().upper()


def _qty(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _is_transfer(notes):
    return bool(notes) and "[transfer" in str(notes).lower()


def load_scope(conn, profile_ids):
    return expand_owner_rollup_profile_ids(conn, profile_ids)


def later_split_factor(ticker, day, splits):
    factor = 1.0
    stamp = day.isoformat() if hasattr(day, "isoformat") else str(day)[:10]
    for split_day, ratio in splits.get(ticker) or ():
        if str(split_day)[:10] <= stamp:
            continue
        try:
            ratio = float(ratio)
        except (TypeError, ValueError):
            continue
        if ratio > 0:
            factor *= ratio
    return factor


def _transactions(conn, ids):
    rows = conn.execute(
        f"""SELECT id, profile_id, UPPER(TRIM(ticker)) AS ticker, transaction_type,
                   transaction_date, shares, price_per_share, fees, sort_order, notes
              FROM transactions
             WHERE profile_id IN ({_marks(ids)})""",
        ids,
    ).fetchall()
    events = []
    for row in rows:
        day = parse_day(row["transaction_date"])
        kind = str(row["transaction_type"] or "").strip().upper()
        ticker = _ticker(row["ticker"])
        shares = _qty(row["shares"])
        if not day or not ticker or kind not in ("BUY", "SELL") or shares == 0:
            continue
        events.append({
            "id": row["id"],
            "profile_id": row["profile_id"],
            "ticker": ticker,
            "kind": kind,
            "day": day,
            "shares": shares,
            "price": _qty(row["price_per_share"]),
            "fees": _qty(row["fees"]),
            "notes": row["notes"],
            "sort_order": row["sort_order"] if row["sort_order"] is not None else row["id"],
            "scale": 1.0,
        })
    events.sort(key=lambda item: (item["day"], item["sort_order"], item["id"]))
    return events


def _lot_allocations(conn, sell_ids):
    alloc = defaultdict(list)
    if not sell_ids:
        return alloc
    rows = conn.execute(
        f"""SELECT sell_txn_id, buy_txn_id, shares FROM transaction_lot_allocations
             WHERE sell_txn_id IN ({_marks(sell_ids)}) ORDER BY id""",
        sell_ids,
    ).fetchall()
    for row in rows:
        alloc[row["sell_txn_id"]].append({
            "buy_txn_id": row["buy_txn_id"],
            "shares": _qty(row["shares"]),
        })
    return alloc


def _holding_basis(conn, ids):
    columns = {row[1] for row in conn.execute("PRAGMA table_info(all_account_info)").fetchall()}
    fields = [name for name in ("price_paid", "broker_price_paid", "original_price_paid") if name in columns]
    if not fields:
        return {}
    expr = fields[0] if len(fields) == 1 else "COALESCE(" + ", ".join(fields) + ")"
    rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, {expr} AS basis
              FROM all_account_info
             WHERE profile_id IN ({_marks(ids)})""",
        ids,
    ).fetchall()
    basis = {}
    for row in rows:
        value = _qty(row["basis"])
        if value > 0:
            basis[(row["profile_id"], _ticker(row["ticker"]))] = value
    return basis


def _current_holdings(conn, ids):
    rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, description, quantity,
                   current_price, purchase_value, original_purchase_value, div_frequency
              FROM all_account_info
             WHERE profile_id IN ({_marks(ids)})""",
        ids,
    ).fetchall()
    holdings = []
    for row in rows:
        ticker = _ticker(row["ticker"])
        if not ticker:
            continue
        holdings.append({
            "profile_id": row["profile_id"],
            "ticker": ticker,
            "name": row["description"] or ticker,
            "quantity": _qty(row["quantity"]),
            "current_price": _qty(row["current_price"]),
            "purchase_value": _qty(row["purchase_value"]),
            "original_purchase_value": _qty(row["original_purchase_value"]),
            "div_frequency": row["div_frequency"],
        })
    return holdings


def scale_events_to_today(events, holdings, splits):
    """Put as-traded lots into today's share units when that matches holdings."""
    current = defaultdict(float)
    for row in holdings:
        current[row["ticker"]] += row["quantity"]
    native = defaultdict(float)
    adjusted = defaultdict(float)
    had_split = defaultdict(bool)
    for event in events:
        signed = event["shares"] if event["kind"] == "BUY" else -event["shares"]
        native[event["ticker"]] += signed
        factor = later_split_factor(event["ticker"], event["day"], splits)
        adjusted[event["ticker"]] += signed * factor
        if abs(factor - 1.0) > 1e-12:
            had_split[event["ticker"]] = True
    scale_for = {}
    for ticker in set(native) | set(current):
        if not had_split[ticker]:
            scale_for[ticker] = False
            continue
        native_err = abs(current[ticker] - native[ticker])
        split_err = abs(current[ticker] - adjusted[ticker])
        scale_for[ticker] = split_err <= native_err + 1e-8
    scaled = []
    for event in events:
        item = dict(event)
        factor = later_split_factor(event["ticker"], event["day"], splits) if scale_for.get(event["ticker"]) else 1.0
        item["scale"] = factor
        item["shares"] = event["shares"] * factor
        if factor:
            item["price"] = event["price"] / factor
        scaled.append(item)
    return scaled


def positions_as_of(holdings, events, as_of):
    """Share counts on `as_of` in today's units, keyed by (profile_id, ticker)."""
    qty = defaultdict(float)
    names = {}
    for row in holdings:
        key = (row["profile_id"], row["ticker"])
        qty[key] += row["quantity"]
        names[key] = row["name"]
    later = [event for event in events if event["day"] > as_of]
    for event in reversed(later):
        key = (event["profile_id"], event["ticker"])
        if event["kind"] == "BUY":
            qty[key] -= event["shares"]
        else:
            qty[key] += event["shares"]
        names.setdefault(key, event["ticker"])
    positions = []
    notes = []
    traded_by = defaultdict(bool)
    for event in events:
        if event["day"] <= as_of:
            traded_by[(event["profile_id"], event["ticker"])] = True
    for key, shares in sorted(qty.items()):
        if abs(shares) <= QTY_EPS:
            continue
        profile_id, ticker = key
        flags = []
        if shares < -QTY_EPS:
            flags.append("negative")
            notes.append(f"{ticker} reconstructs to a negative share count on {as_of.isoformat()}.")
        if not traded_by[key]:
            flags.append("carried")
        positions.append({
            "profile_id": profile_id,
            "ticker": ticker,
            "name": names.get(key) or ticker,
            "shares": round(shares, 6),
            "flags": flags,
        })
    return positions, notes


def fifo_basis(events, profile_id, ticker, as_of, allocations, fallback_basis):
    lots = []
    unknown = False
    for event in events:
        if event["profile_id"] != profile_id or event["ticker"] != ticker or event["day"] > as_of:
            continue
        if event["kind"] == "BUY":
            price = event["price"]
            basis_unknown = False
            if _is_transfer(event["notes"]) and price <= 0:
                if fallback_basis:
                    price = fallback_basis
                else:
                    basis_unknown = True
                    unknown = True
            unit = price + (event["fees"] / event["shares"] if event["shares"] else 0)
            lots.append({"id": event["id"], "shares": event["shares"], "unit": unit, "unknown": basis_unknown})
            continue
        remaining = event["shares"]
        chosen = allocations.get(event["id"]) or []
        for alloc in chosen:
            want = alloc["shares"] * event["scale"]
            for lot in lots:
                if lot["id"] != alloc["buy_txn_id"] or want <= QTY_EPS:
                    continue
                take = min(want, lot["shares"], remaining)
                lot["shares"] -= take
                remaining -= take
                want -= take
                if lot["unknown"]:
                    unknown = True
                break
        while remaining > QTY_EPS and lots:
            take = min(lots[0]["shares"], remaining)
            lots[0]["shares"] -= take
            remaining -= take
            if lots[0]["unknown"]:
                unknown = True
            if lots[0]["shares"] <= QTY_EPS:
                lots.pop(0)
        lots = [lot for lot in lots if lot["shares"] > QTY_EPS]
    shares = sum(lot["shares"] for lot in lots)
    cost = sum(lot["shares"] * lot["unit"] for lot in lots)
    if any(lot["unknown"] for lot in lots):
        unknown = True
    return round(shares, 6), round(cost, 2), unknown


def _categories(conn, ids):
    rows = conn.execute(
        f"""SELECT tc.profile_id, UPPER(TRIM(tc.ticker)) AS ticker, c.name
              FROM ticker_categories tc
              JOIN categories c ON c.id = tc.category_id
             WHERE tc.profile_id IN ({_marks(ids)})""",
        ids,
    ).fetchall()
    return {(row["profile_id"], _ticker(row["ticker"])): row["name"] for row in rows}


def _payments(conn, ids, as_of):
    sources = ",".join("?" for _ in ESTIMATE_SOURCES)
    rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, payment_date, ex_date, amount, source
              FROM dividend_payments
             WHERE profile_id IN ({_marks(ids)})
               AND LOWER(COALESCE(source, '')) NOT IN ({sources})""",
        [*ids, *ESTIMATE_SOURCES],
    ).fetchall()
    payments = []
    for row in rows:
        day = parse_day(row["payment_date"])
        if not day or day > as_of:
            continue
        payments.append({
            "profile_id": row["profile_id"],
            "ticker": _ticker(row["ticker"]),
            "day": day,
            "ex_day": parse_day(row["ex_date"]) or day,
            "amount": _qty(row["amount"]),
        })
    payments.sort(key=lambda item: (item["day"], item["ticker"]))
    return payments


def _frequency_from_payments(days):
    if len(days) < 2:
        return None
    gaps = [(b - a).days for a, b in zip(days, days[1:]) if (b - a).days > 0]
    if not gaps:
        return None
    gap = sorted(gaps)[len(gaps) // 2]
    if gap <= 4:
        return "D"
    if gap <= 10:
        return "W"
    if gap <= 20:
        return "BW"
    if gap <= 45:
        return "M"
    if gap <= 120:
        return "Q"
    if gap <= 240:
        return "SA"
    return "A"


def income_forecast(positions, holdings, events, payments, as_of, frequencies, splits):
    """Annual income from the last payment known on `as_of`, never from later ones."""
    held = {(row["profile_id"], row["ticker"]): row["shares"] for row in positions}
    by_holding = defaultdict(list)
    for payment in payments:
        by_holding[(payment["profile_id"], payment["ticker"])].append(payment)
    rows = []
    annual = 0.0
    missing = []
    for key, shares in held.items():
        history = by_holding.get(key) or []
        if not history or shares <= QTY_EPS:
            if shares > QTY_EPS:
                missing.append(key[1])
            continue
        last = history[-1]
        entitle = last["ex_day"] if last["ex_day"] <= as_of else last["day"]
        then_positions, _ = positions_as_of(holdings, events, entitle)
        shares_then = next(
            (row["shares"] for row in then_positions if (row["profile_id"], row["ticker"]) == key),
            0.0,
        )
        if shares_then <= QTY_EPS:
            missing.append(key[1])
            continue
        per_share = last["amount"] / shares_then
        freq = _frequency_from_payments([item["day"] for item in history[-6:]])
        if not freq:
            freq = str(frequencies.get(key) or "").strip().upper() or None
        cadence = CADENCES.get(freq)
        if not cadence:
            missing.append(key[1])
            continue
        yearly = shares * per_share * cadence[1]
        annual += yearly
        factor = later_split_factor(key[1], as_of, splits)
        rows.append({
            "ticker": key[1],
            "profile_id": key[0],
            "shares": round(shares / factor, 6) if factor else shares,
            "last_payment": last["day"].isoformat(),
            "per_share": round(per_share * factor, 6),
            "frequency": cadence[0],
            "annual": round(yearly, 2),
        })
    rows.sort(key=lambda item: (-item["annual"], item["ticker"]))
    return {
        "annual": round(annual, 2),
        "monthly": round(annual / 12, 2),
        "method": "reconstructed",
        "holdings": rows,
        "missing": sorted(set(missing)),
    }


def saved_forecast(conn, scopes, as_of):
    month = as_of.isoformat()[:7]
    seen = set()
    for ids in scopes:
        scope = ",".join(map(str, sorted(set(ids))))
        if not scope or scope in seen:
            continue
        seen.add(scope)
        try:
            row = conn.execute(
                """SELECT month, captured_on, payments FROM income_forecasts
                    WHERE account_ids = ? AND captured_on <= ? AND month >= ?
                    ORDER BY month LIMIT 1""",
                (scope, as_of.isoformat(), month),
            ).fetchone()
        except Exception:
            return None
        if not row:
            continue
        payments = json.loads(row["payments"] or "[]")
        total = sum(item[2] for item in payments) / 100
        return {
            "month": row["month"],
            "captured_on": row["captured_on"],
            "monthly": round(total, 2),
            "method": "saved",
        }
    return None


def recorded_nav(conn, ids, as_of):
    by_account = {}
    for pid in ids:
        rows = conn.execute(
            """SELECT nav_date, total_value FROM portfolio_nav
                WHERE profile_id = ? AND nav_date <= ?""",
            (pid, as_of.isoformat()),
        ).fetchall()
        dated = {}
        for row in rows:
            day = str(row["nav_date"])[:10]
            dated[day] = _qty(row["total_value"])
        if not dated:
            return None
        by_account[pid] = dated
    common = None
    for dated in by_account.values():
        days = set(dated)
        common = days if common is None else common & days
    if not common:
        return None
    day = max(common)
    total = sum(by_account[pid][day] for pid in ids)
    return {"date": day, "value": round(total, 2), "accounts": len(ids)}


def cash_on(conn, ids, as_of, today):
    if as_of < today:
        return {"value": None, "note": "Cash is a current snapshot. Past cash is not reconstructed."}
    rows = conn.execute(
        f"SELECT COALESCE(SUM(cash_value), 0) FROM profiles WHERE id IN ({_marks(ids)})",
        ids,
    ).fetchone()
    return {"value": round(_qty(rows[0]), 2), "note": None}


def allocation(holdings):
    groups = defaultdict(float)
    total = sum(row["value"] or 0 for row in holdings)
    for row in holdings:
        groups[row["category"] or "Unassigned"] += row["value"] or 0
    rows = []
    for name, value in groups.items():
        rows.append({
            "category": name,
            "value": round(value, 2),
            "weight": round(value / total * 100, 2) if total else 0,
        })
    rows.sort(key=lambda item: (-item["value"], item["category"]))
    return rows


def risk(holdings):
    by_ticker = defaultdict(float)
    for row in holdings:
        if row["value"]:
            by_ticker[row["ticker"]] += row["value"]
    if not by_ticker:
        return {"largest": None, "largest_pct": None, "top_five_pct": None, "hhi": None}
    total = sum(by_ticker.values())
    ranked = sorted(by_ticker.items(), key=lambda item: (-item[1], item[0]))
    weights = [value / total for _, value in ranked]
    return {
        "largest": ranked[0][0],
        "largest_pct": round(weights[0] * 100, 2),
        "top_five_pct": round(sum(weights[:5]) * 100, 2),
        "hhi": round(sum(weight * weight for weight in weights) * 10000, 1),
    }


def default_split_loader(tickers):
    from split_check import yahoo_split_history

    splits = {}
    for ticker in tickers:
        if not ticker or is_cusip(ticker):
            continue
        payload = yahoo_split_history(ticker)
        if not payload:
            continue
        factors = []
        for item in payload.get("splits") or []:
            day = str((item or {}).get("date") or "")[:10]
            try:
                ratio = float((item or {}).get("ratio") or 0)
            except (TypeError, ValueError):
                continue
            if day and ratio > 0 and abs(ratio - 1.0) > 1e-9:
                factors.append((day, ratio))
        if factors:
            splits[ticker] = sorted(factors)
    return splits


def default_price_loader(tickers, day, download=None):
    """Close on `day` or the prior session, keyed by the caller's ticker."""
    priced = [ticker for ticker in tickers if ticker and not is_cusip(ticker)]
    if not priced or download is None:
        return {}
    start = (day - timedelta(days=14)).isoformat()
    end = (day + timedelta(days=1)).isoformat()
    frame = download(priced, start=start, end=end, progress=False, auto_adjust=False)
    closes = {}
    if frame is None or getattr(frame, "empty", True):
        return closes
    session = session_on_or_before(day).isoformat()
    for ticker in priced:
        try:
            series = frame["Close"][ticker] if len(priced) > 1 else frame["Close"]
            if hasattr(series, "columns"):
                series = series[series.columns[0]]
            series = series.dropna()
            series = series[series.index.strftime("%Y-%m-%d") <= session]
            if series.empty:
                continue
            stamp = series.index[-1]
            closes[ticker] = {
                "price": round(float(series.iloc[-1]), 4),
                "date": stamp.strftime("%Y-%m-%d") if hasattr(stamp, "strftime") else str(stamp)[:10],
            }
        except Exception:
            continue
    return closes


def snapshot(conn, profile_ids, as_of, today, price_loader=None, split_loader=None, download=None):
    ids = load_scope(conn, profile_ids)
    if not ids:
        raise ValueError("No accounts in this view.")
    if as_of > today:
        raise ValueError("Choose today or an earlier date.")
    session = session_on_or_before(as_of)
    holdings = _current_holdings(conn, ids)
    events = _transactions(conn, ids)
    tickers = sorted({row["ticker"] for row in holdings} | {event["ticker"] for event in events})
    splits = (split_loader or default_split_loader)(tickers)
    events = scale_events_to_today(events, holdings, splits)
    allocations = _lot_allocations(conn, [event["id"] for event in events if event["kind"] == "SELL"])
    fallback = _holding_basis(conn, ids)
    positions, notes = positions_as_of(holdings, events, as_of)
    categories = _categories(conn, ids)
    payments = _payments(conn, ids, as_of)
    frequencies = {(row["profile_id"], row["ticker"]): row["div_frequency"] for row in holdings}
    current = {(row["profile_id"], row["ticker"]): row for row in holdings}
    held = sorted({row["ticker"] for row in positions})
    if price_loader:
        prices = price_loader(held, session)
    elif as_of >= today:
        prices = {}
        for row in holdings:
            if row["current_price"] > 0:
                prices[row["ticker"]] = {"price": row["current_price"], "date": today.isoformat()}
    else:
        prices = default_price_loader(held, session, download)

    valued = []
    missing_prices = []
    reconstructed = []
    for row in positions:
        key = (row["profile_id"], row["ticker"])
        factor = later_split_factor(row["ticker"], as_of, splits)
        quote = prices.get(row["ticker"])
        price = quote["price"] if quote else None
        price_date = quote["date"] if quote else None
        price_source = "close" if quote else None
        live = current.get(key)
        if price is None and as_of >= today and live and live["current_price"] > 0:
            price = live["current_price"]
            price_date = today.isoformat()
            price_source = "current"
            row["flags"].append("current-price")
        if price is None:
            missing_prices.append(row["ticker"])
            row["flags"].append("no-price")
        lot_shares, cost, unknown_basis = fifo_basis(
            events, row["profile_id"], row["ticker"], as_of, allocations, fallback.get(key),
        )
        basis_flags = []
        if abs(lot_shares - row["shares"]) > 0.01 or unknown_basis:
            basis_flags.append("incomplete-lots")
            row["flags"].append("incomplete-lots")
        if "carried" in row["flags"]:
            reconstructed.append(row["ticker"])
        display_shares = round(row["shares"] / factor, 6) if factor else row["shares"]
        display_price = None if price is None else round(price * factor, 4)
        value = None if price is None else round(row["shares"] * price, 2)
        gain = None
        if value is not None and lot_shares > QTY_EPS and "incomplete-lots" not in basis_flags:
            gain = round(value - cost, 2)
        valued.append({
            **row,
            "shares": display_shares,
            "today_shares": row["shares"],
            "category": categories.get(key),
            "price": display_price,
            "price_date": price_date,
            "price_source": price_source,
            "value": value,
            "cost": cost if lot_shares > QTY_EPS and not unknown_basis else None,
            "lot_shares": lot_shares,
            "gain": gain,
            "basis_flags": basis_flags,
        })

    holdings_value = round(sum(row["value"] or 0 for row in valued), 2)
    cash = cash_on(conn, ids, as_of, today)
    total = None if cash["value"] is None else round(holdings_value + cash["value"], 2)
    for row in valued:
        row["weight"] = round((row["value"] or 0) / holdings_value * 100, 2) if holdings_value else 0
    valued.sort(key=lambda item: (-(item["value"] or 0), item["ticker"]))

    year_start = date(as_of.year, 1, 1)
    trailing_start = as_of - timedelta(days=365)
    received = {
        "ytd": round(sum(item["amount"] for item in payments if item["day"] >= year_start), 2),
        "trailing_12m": round(sum(item["amount"] for item in payments if item["day"] > trailing_start), 2),
        "through_date": round(sum(item["amount"] for item in payments), 2),
        "count": len(payments),
    }
    forecast = income_forecast(positions, holdings, events, payments, as_of, frequencies, splits)
    saved = saved_forecast(conn, [ids, list(profile_ids)], as_of)
    nav = recorded_nav(conn, ids, as_of)
    issues = list(notes)
    if missing_prices:
        issues.append("No close on or before this date for: " + ", ".join(sorted(set(missing_prices))) + ".")
    if reconstructed:
        issues.append(
            "Share counts carried back from today's holding, with no trade on or before this date: "
            + ", ".join(sorted(set(reconstructed))) + "."
        )
    incomplete = sorted({row["ticker"] for row in valued if "incomplete-lots" in row["flags"]})
    if incomplete:
        issues.append("Cost basis is incomplete for: " + ", ".join(incomplete) + ".")
    if forecast["missing"]:
        issues.append(
            "No payment on or before this date to forecast income for: "
            + ", ".join(forecast["missing"]) + "."
        )
    if cash["note"]:
        issues.append(cash["note"])
    if cash["value"] is None:
        issues.append("Total value is omitted because past cash is not reconstructed.")

    return {
        "as_of": as_of.isoformat(),
        "session": session.isoformat(),
        "accounts": ids,
        "holdings_value": holdings_value,
        "cash": cash["value"],
        "total_value": total,
        "recorded_nav": nav,
        "cost": round(sum(row["cost"] or 0 for row in valued), 2),
        "income": received,
        "forecast": forecast,
        "saved_forecast": saved,
        "allocation": allocation(valued),
        "risk": risk(valued),
        "holdings": valued,
        "issues": issues,
    }


def compare(left, right):
    left_map = {(row["profile_id"], row["ticker"]): row for row in left["holdings"]}
    right_map = {(row["profile_id"], row["ticker"]): row for row in right["holdings"]}
    added, removed, changed = [], [], []
    for key, row in right_map.items():
        prior = left_map.get(key)
        if not prior:
            added.append({"ticker": row["ticker"], "shares": row["shares"], "value": row["value"]})
            continue
        if abs((row["shares"] or 0) - (prior["shares"] or 0)) > 0.0001:
            changed.append({
                "ticker": row["ticker"],
                "shares_from": prior["shares"],
                "shares_to": row["shares"],
                "value_from": prior["value"],
                "value_to": row["value"],
            })
    for key, row in left_map.items():
        if key not in right_map:
            removed.append({"ticker": row["ticker"], "shares": row["shares"], "value": row["value"]})

    def delta(a, b):
        if a is None or b is None:
            return None
        return round(b - a, 2)

    value_delta = None
    if left["cash"] is not None and right["cash"] is not None:
        value_delta = delta(left["total_value"], right["total_value"])
    return {
        "from": left["as_of"],
        "to": right["as_of"],
        "value": value_delta,
        "holdings_value": delta(left["holdings_value"], right["holdings_value"]),
        "forecast_annual": delta(left["forecast"]["annual"], right["forecast"]["annual"]),
        "income_ytd": delta(left["income"]["ytd"], right["income"]["ytd"]),
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def register_routes(app, get_profile_filter, download=None):
    from flask import jsonify, request

    from config import get_connection

    @app.route("/api/time-machine", methods=["GET"])
    def time_machine_snapshot():
        today = date.today()
        as_of = parse_day(request.args.get("as_of")) or today
        compare_day = parse_day(request.args.get("compare"))
        if as_of > today or (compare_day and compare_day > today):
            return jsonify(error="Choose today or an earlier date."), 400
        _aggregate, profile_ids = get_profile_filter()
        conn = get_connection()
        try:
            current = snapshot(conn, profile_ids, as_of, today, download=download)
            payload = {"today": today.isoformat(), "snapshot": current}
            if compare_day:
                other = snapshot(conn, profile_ids, compare_day, today, download=download)
                earlier, later = (other, current) if compare_day <= as_of else (current, other)
                payload["compare"] = other
                payload["changes"] = compare(earlier, later)
            return jsonify(payload)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        finally:
            conn.close()
