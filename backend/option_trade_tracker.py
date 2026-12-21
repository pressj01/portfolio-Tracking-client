"""Permanent option trade ledger, calculations, and Flask routes."""

from __future__ import annotations

import hashlib
import math
import os
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from datetime import date, datetime

from flask import jsonify, request

from config import get_connection
from option_trade_import import (
    SUPPORTED_FORMATS, _default_purpose, _separate_put_hedge, _strategy_for_legs,
    is_generated_strategy_label, parse_option_transactions, scanner_strategy_key,
)


OPEN_ACTIONS = {"BTO", "STO"}
CLOSE_ACTIONS = {"BTC", "STC", "EXPIRE", "ASSIGN", "EXERCISE"}
VALID_ACTIONS = OPEN_ACTIONS | CLOSE_ACTIONS
VALID_SIDES = {"LONG", "SHORT"}
VALID_TYPES = {"CALL", "PUT"}
VALID_PURPOSES = {"Income", "Directional", "Hedge", "Adjustment", "Other"}


def _number(value, default=None):
    if value in (None, ""):
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _iso_date(value, field_name, required=False):
    text = str(value or "").strip()
    if not text:
        if required:
            raise ValueError(f"{field_name} is required")
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError as exc:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format") from exc


def _cash_effect(execution):
    action = str(execution.get("action") or "").upper()
    price = float(execution.get("price") or 0)
    contracts = int(execution.get("contracts") or 0)
    multiplier = int(execution.get("multiplier") or 100)
    gross = price * contracts * multiplier
    if action in {"STO", "STC"}:
        gross = abs(gross)
    elif action in {"BTO", "BTC"}:
        gross = -abs(gross)
    else:
        gross = 0
    return gross - abs(float(execution.get("fees") or 0))


def _position_sides_for_action(action):
    if action in {"BTO", "STC"}:
        return ["LONG"]
    if action in {"STO", "BTC"}:
        return ["SHORT"]
    # Expiration, assignment, and exercise exports often omit whether the
    # contract was long or short. Match the actual open leg in either order.
    return ["LONG", "SHORT"]


def _serialize_execution(row, multiplier=100):
    result = dict(row)
    result["cash_effect"] = round(_cash_effect({**result, "multiplier": multiplier}), 2)
    return result


def _derived_max_risk(trade, legs):
    explicit = _number(trade.get("max_risk"))
    if explicit is not None and explicit >= 0:
        return round(explicit, 2), "entered"
    if not legs:
        return None, None

    entry_net = sum(execution["cash_effect"] for leg in legs for execution in leg["executions"] if execution["action"] in OPEN_ACTIONS)
    option_types = {leg["option_type"] for leg in legs}
    expirations = {leg["expiration"] for leg in legs}
    sides = {leg["position_side"] for leg in legs}
    equal_contracts = len({leg["contracts"] for leg in legs}) == 1

    if entry_net < 0 and all(leg["position_side"] == "LONG" for leg in legs):
        return round(abs(entry_net), 2), "net debit"
    if (
        len(legs) == 1
        and legs[0]["position_side"] == "SHORT"
        and legs[0]["option_type"] == "PUT"
    ):
        # A broker execution export usually supplies the contract but not its
        # capital requirement. The economic maximum loss of a short put assumes
        # assignment and the underlying falling to zero, less the opening credit.
        assignment_value = (
            float(legs[0]["strike"])
            * int(legs[0]["contracts"])
            * int(legs[0]["multiplier"])
        )
        return round(max(0, assignment_value - max(0, entry_net)), 2), "derived short put"
    if len(legs) == 2 and len(option_types) == 1 and len(expirations) == 1 and sides == {"LONG", "SHORT"} and equal_contracts:
        width = abs(float(legs[0]["strike"]) - float(legs[1]["strike"]))
        gross_width = width * int(legs[0]["contracts"]) * int(legs[0]["multiplier"])
        risk = gross_width - max(0, entry_net) if entry_net >= 0 else abs(entry_net)
        return round(max(0, risk), 2), "derived spread width"
    if len(legs) == 4 and _strategy_for_legs(legs) in {
        "Iron Condor", "Unbalanced Iron Condor", "Iron Butterfly",
    }:
        side_exposures = []
        for option_type in ("CALL", "PUT"):
            side_legs = [leg for leg in legs if leg["option_type"] == option_type]
            strikes = [float(leg["strike"]) for leg in side_legs]
            side_exposures.append(
                abs(strikes[0] - strikes[1])
                * int(side_legs[0]["contracts"])
                * int(side_legs[0]["multiplier"])
            )
        return round(max(0, max(side_exposures) - entry_net), 2), "derived condor width"
    # Any same-expiration option package has a piecewise-linear expiration
    # payoff. Its minimum occurs at the stock-price floor or at a strike,
    # unless uncovered short calls make the high-price tail unbounded.
    if (len(expirations) == 1
            and all(leg["option_type"] in {"PUT", "CALL"}
                    and leg["position_side"] in {"LONG", "SHORT"}
                    and int(leg["contracts"]) > 0
                    and int(leg["multiplier"]) > 0
                    and float(leg["strike"]) >= 0 for leg in legs)):
        high_price_call_slope = sum(
            (1 if leg["position_side"] == "LONG" else -1)
            * int(leg["contracts"]) * int(leg["multiplier"])
            for leg in legs if leg["option_type"] == "CALL"
        )
        if high_price_call_slope < 0:
            return None, None
        prices = {0.0, *(float(leg["strike"]) for leg in legs)}
        worst_pnl = min(
            entry_net + sum(
                (1 if leg["position_side"] == "LONG" else -1)
                * int(leg["contracts"]) * int(leg["multiplier"])
                * (max(0, price - float(leg["strike"]))
                   if leg["option_type"] == "CALL"
                   else max(0, float(leg["strike"]) - price))
                for leg in legs
            )
            for price in prices
        )
        return round(max(0, -worst_pnl), 2), "derived expiration payoff"
    return None, None


def _staged_condor_risk_years(trade, legs, combined_risk):
    """Capital time for a vertical spread that later became an iron condor."""
    if trade.get("strategy_type") not in {"Iron Condor", "Unbalanced Iron Condor"} or len(legs) != 4 or not combined_risk:
        return None
    stages = []
    for option_type in ("PUT", "CALL"):
        side_legs = [leg for leg in legs if leg["option_type"] == option_type]
        if len(side_legs) != 2:
            return None
        dates = {
            str(execution["executed_at"] or "")[:10]
            for leg in side_legs for execution in leg["executions"]
            if execution["action"] in OPEN_ACTIONS
        }
        if len(dates) != 1:
            return None
        side_risk, _ = _derived_max_risk({}, side_legs)
        if not side_risk:
            return None
        try:
            stages.append((date.fromisoformat(next(iter(dates))), side_risk))
        except ValueError:
            return None
    stages.sort()
    if stages[0][0] >= stages[1][0]:
        return None
    try:
        expiration = date.fromisoformat(str(legs[0]["expiration"])[:10])
    except ValueError:
        return None
    if expiration <= stages[1][0]:
        return None
    first_stage = stages[0][1] * (stages[1][0] - stages[0][0]).days
    entry_years = (first_stage + combined_risk * (expiration - stages[1][0]).days) / 365
    close_date = trade.get("closed_at")
    realized_years = None
    if close_date:
        try:
            close = date.fromisoformat(str(close_date)[:10])
        except ValueError:
            close = None
        if close and close > stages[1][0]:
            realized_years = (first_stage + combined_risk * (close - stages[1][0]).days) / 365
    return entry_years, realized_years


def _trade_payload(trade_row, leg_rows, execution_rows, today=None):
    trade = dict(trade_row)
    today = today or date.today()
    executions_by_leg = defaultdict(list)
    for execution in execution_rows:
        executions_by_leg[int(execution["leg_id"])].append(execution)

    legs = []
    for raw_leg in leg_rows:
        leg = dict(raw_leg)
        executions = [
            _serialize_execution(row, int(leg.get("multiplier") or 100))
            for row in executions_by_leg[int(leg["id"])]
        ]
        opened = sum(int(row["contracts"] or 0) for row in executions if row["action"] in OPEN_ACTIONS)
        closed = sum(int(row["contracts"] or 0) for row in executions if row["action"] in CLOSE_ACTIONS)
        leg["open_contracts"] = max(0, opened - closed)
        leg["executions"] = executions
        leg["net_cash_flow"] = round(sum(row["cash_effect"] for row in executions), 2)
        closing_dates = [
            str(row.get("executed_at") or "")[:10]
            for row in executions
            if row["action"] in CLOSE_ACTIONS and row.get("executed_at")
        ]
        leg["realized_at"] = max(closing_dates) if leg["open_contracts"] == 0 and closing_dates else None
        legs.append(leg)

    all_executions = [execution for leg in legs for execution in leg["executions"]]
    opening_executions = [row for row in all_executions if row["action"] in OPEN_ACTIONS]
    entry_net = round(sum(row["cash_effect"] for row in opening_executions), 2)
    total_cash = round(sum(row["cash_effect"] for row in all_executions), 2)
    total_fees = round(sum(abs(float(row.get("fees") or 0)) for row in all_executions), 2)
    is_closed = str(trade.get("status") or "").upper() == "CLOSED"
    summary_pnl = _number(trade.get("summary_realized_pnl"))
    if bool(trade.get("limited_history")) and summary_pnl is not None:
        realized = round(summary_pnl, 2)
    elif is_closed:
        realized = total_cash
    else:
        realized = round(sum(leg["net_cash_flow"] for leg in legs if leg["open_contracts"] == 0), 2)

    max_risk, risk_source = _derived_max_risk(trade, legs)
    opening_dte = None
    try:
        opened_date = date.fromisoformat(str(trade.get("opened_at") or "")[:10])
        expiration_dates = [
            date.fromisoformat(str(leg.get("expiration") or "")[:10])
            for leg in legs
            if leg.get("expiration")
        ]
        if expiration_dates:
            opening_dte = (min(expiration_dates) - opened_date).days
    except ValueError:
        opening_dte = None
    entry_risk_years = max_risk * opening_dte / 365 if max_risk and opening_dte and opening_dte > 0 else None
    stage_years = _staged_condor_risk_years(trade, legs, max_risk)
    if stage_years:
        entry_risk_years = stage_years[0]
    annualized_return_pct = (
        round(entry_net / entry_risk_years * 100, 2)
        if entry_net > 0 and entry_risk_years else None
    )
    days_held = None
    realized_annualized_return_pct = None
    realized_risk_years = None
    if is_closed:
        try:
            opened_date = date.fromisoformat(str(trade.get("opened_at") or "")[:10])
            closed_date = date.fromisoformat(str(trade.get("closed_at") or "")[:10])
            days_held = (closed_date - opened_date).days
        except ValueError:
            days_held = None
        if max_risk and days_held and days_held > 0:
            realized_risk_years = max_risk * days_held / 365
        if stage_years and stage_years[1]:
            realized_risk_years = stage_years[1]
        if realized_risk_years:
            realized_annualized_return_pct = round(
                realized / realized_risk_years * 100,
                2,
            )
    open_expirations = []
    for leg in legs:
        if leg["open_contracts"] <= 0:
            continue
        try:
            open_expirations.append(date.fromisoformat(str(leg["expiration"])[:10]))
        except ValueError:
            continue
    dte = (min(open_expirations) - today).days if open_expirations else None
    outcome = None
    if is_closed:
        outcome = "WIN" if realized > 0.005 else "LOSS" if realized < -0.005 else "BREAKEVEN"

    if bool(trade.get("limited_history")) and summary_pnl is not None:
        realized_events = [{
            "date": str(trade.get("closed_at") or trade.get("opened_at") or "")[:10],
            "amount": round(summary_pnl, 2),
            "source": "summary",
        }]
    else:
        realized_events = [
            {
                "date": leg["realized_at"],
                "amount": round(leg["net_cash_flow"], 2),
                "source": "leg",
                "leg_id": leg["id"],
            }
            for leg in legs
            if leg.get("realized_at")
        ]

    trade.update({
        "legs": legs,
        "entry_net_amount": entry_net,
        "entry_type": "CREDIT" if entry_net > 0.005 else "DEBIT" if entry_net < -0.005 else "EVEN",
        "net_cash_flow": total_cash,
        "realized_pnl": realized,
        "total_fees": total_fees,
        "max_risk": max_risk,
        "max_risk_source": risk_source,
        "return_on_risk_pct": round(realized / max_risk * 100, 2) if is_closed and max_risk else None,
        "annualized_return_pct": annualized_return_pct,
        "entry_risk_years": entry_risk_years,
        "realized_risk_years": realized_risk_years,
        "staged_entry": bool(stage_years),
        "scanner_strategy_key": (
            scanner_strategy_key(trade["strategy_type"], opening_dte)
            if _strategy_for_legs(legs) == trade["strategy_type"] else None
        ),
        "opening_dte": opening_dte,
        "realized_annualized_return_pct": realized_annualized_return_pct,
        "days_held": days_held,
        "dte": dte,
        "outcome": outcome,
        "open_contracts": sum(leg["open_contracts"] for leg in legs),
        "realized_events": realized_events,
    })
    return trade


def _attach_stock_positions(conn, trades):
    """Link stock-backed option trades to holdings in the same portfolio.

    The option ledger remains separate from the holdings ledger.  This is a
    read-only association used to show coverage and to build a complete covered
    call risk graph without duplicating or changing the holding.
    """
    stock_backed = [
        trade for trade in trades
        if str(trade.get("strategy_type") or "").strip().lower() == "covered call"
    ]
    if not stock_backed:
        return trades

    profile_ids = sorted({int(trade["profile_id"]) for trade in stock_backed})
    tickers = sorted({str(trade["underlying"]).upper() for trade in stock_backed})
    profile_placeholders = ",".join("?" for _ in profile_ids)
    ticker_placeholders = ",".join("?" for _ in tickers)
    rows = conn.execute(
        f"""SELECT profile_id, UPPER(ticker) AS ticker, quantity, price_paid,
                   broker_price_paid, current_price
              FROM all_account_info
             WHERE profile_id IN ({profile_placeholders})
               AND UPPER(ticker) IN ({ticker_placeholders})""",
        [*profile_ids, *tickers],
    ).fetchall()
    holdings = {(int(row["profile_id"]), row["ticker"]): dict(row) for row in rows}

    for trade in stock_backed:
        open_trade = str(trade.get("status") or "").upper() == "OPEN"
        required_shares = sum(
            int(leg.get("multiplier") or 100)
            * int((leg.get("open_contracts") if open_trade else leg.get("contracts")) or 0)
            for leg in trade.get("legs") or []
            if leg.get("position_side") == "SHORT" and leg.get("option_type") == "CALL"
        )
        holding = holdings.get((int(trade["profile_id"]), str(trade["underlying"]).upper())) or {}
        portfolio_shares = max(0.0, float(_number(holding.get("quantity"), 0) or 0))
        linked_shares = min(portfolio_shares, float(required_shares))
        broker_basis = _number(holding.get("broker_price_paid"))
        holding_basis = _number(holding.get("price_paid"))
        cost_basis = broker_basis if broker_basis is not None else holding_basis
        trade["stock_position"] = {
            "source": "portfolio_holdings",
            "shares": linked_shares,
            "portfolio_shares": portfolio_shares,
            "required_shares": required_shares,
            "shortfall_shares": max(0.0, float(required_shares) - portfolio_shares),
            "coverage_pct": round(min(100.0, portfolio_shares / required_shares * 100), 1) if required_shares else None,
            "covered": bool(required_shares and portfolio_shares >= required_shares),
            "cost_basis": cost_basis,
            "cost_basis_source": "broker" if broker_basis is not None else "holding" if holding_basis is not None else None,
            "current_price": _number(holding.get("current_price")),
        }
    return trades


def load_trades(conn, profile_ids, status=None, purpose=None, underlying=None, year=None):
    if not profile_ids:
        return []
    placeholders = ",".join("?" for _ in profile_ids)
    where = [f"profile_id IN ({placeholders})"]
    params = list(profile_ids)
    if status and str(status).upper() != "ALL":
        where.append("status = ?")
        params.append(str(status).upper())
    if purpose and str(purpose).upper() != "ALL":
        where.append("purpose = ?")
        params.append(str(purpose).title())
    if underlying:
        where.append("underlying LIKE ?")
        params.append(f"%{str(underlying).strip().upper()}%")
    if year and str(year).upper() != "ALL":
        # A trade belongs to the year it opened and the year it closed, so a
        # position opened in December and closed in February shows under both.
        # It deliberately does not span the years between: an open trade would
        # then run to today and every stale one would pile into this year.
        where.append("(substr(opened_at, 1, 4) = ? OR substr(closed_at, 1, 4) = ?)")
        params.extend([str(year), str(year)])
    trade_rows = conn.execute(
        f"SELECT * FROM option_trades WHERE {' AND '.join(where)} ORDER BY COALESCE(opened_at, created_at) DESC, id DESC",
        params,
    ).fetchall()
    if not trade_rows:
        return []
    trade_ids = [int(row["id"]) for row in trade_rows]
    trade_placeholders = ",".join("?" for _ in trade_ids)
    leg_rows = conn.execute(
        f"SELECT * FROM option_trade_legs WHERE trade_id IN ({trade_placeholders}) ORDER BY trade_id, sort_order, id",
        trade_ids,
    ).fetchall()
    execution_rows = conn.execute(
        f"SELECT * FROM option_executions WHERE trade_id IN ({trade_placeholders}) ORDER BY executed_at, id",
        trade_ids,
    ).fetchall()
    legs_by_trade = defaultdict(list)
    executions_by_trade = defaultdict(list)
    for row in leg_rows:
        legs_by_trade[int(row["trade_id"])].append(row)
    for row in execution_rows:
        executions_by_trade[int(row["trade_id"])].append(row)
    trades = [
        _trade_payload(row, legs_by_trade[int(row["id"])], executions_by_trade[int(row["id"])])
        for row in trade_rows
    ]
    trade_profile_ids = sorted({int(trade["profile_id"]) for trade in trades})
    profile_placeholders = ",".join("?" for _ in trade_profile_ids)
    profile_rows = conn.execute(
        f"SELECT id, name FROM profiles WHERE id IN ({profile_placeholders})",
        trade_profile_ids,
    ).fetchall()
    profile_names = {int(row["id"]): row["name"] for row in profile_rows}
    for trade in trades:
        trade["profile_name"] = profile_names.get(int(trade["profile_id"]), f"Account {trade['profile_id']}")
    return _attach_stock_positions(conn, trades)


def _trade_count(conn, profile_ids):
    """How many trades the account holds before any filter narrows the ledger."""
    if not profile_ids:
        return 0
    placeholders = ",".join("?" for _ in profile_ids)
    row = conn.execute(
        f"SELECT COUNT(*) AS total FROM option_trades WHERE profile_id IN ({placeholders})",
        list(profile_ids),
    ).fetchone()
    return int(row["total"] or 0)


def trade_years(conn, profile_ids, today=None):
    """Every year the account has activity in, newest first.

    Built from the whole account rather than from the rows the other filters
    leave behind, so choosing a status or purpose never makes a year silently
    vanish from the picker while it is still selected. The current year is
    always offered, so the list rolls forward on its own each January instead
    of waiting for that year's first trade to be recorded.
    """
    today = today or date.today()
    if not profile_ids:
        return [str(today.year)]
    placeholders = ",".join("?" for _ in profile_ids)
    rows = conn.execute(
        f"""SELECT DISTINCT substr(opened_at, 1, 4) AS year FROM option_trades
             WHERE profile_id IN ({placeholders}) AND opened_at IS NOT NULL
            UNION
            SELECT DISTINCT substr(closed_at, 1, 4) FROM option_trades
             WHERE profile_id IN ({placeholders}) AND closed_at IS NOT NULL""",
        [*profile_ids, *profile_ids],
    ).fetchall()
    years = {str(row["year"]) for row in rows if row["year"] and len(str(row["year"])) == 4}
    years.add(str(today.year))
    return sorted(years, reverse=True)


def _option_trade_read_scope(conn, is_aggregate, profile_ids):
    """Expand Owner reads to the same source accounts used by income totals."""
    resolved_ids = list(dict.fromkeys(int(profile_id) for profile_id in (profile_ids or [1])))
    scope_type = "aggregate" if is_aggregate else "profile"
    if not is_aggregate and resolved_ids == [1]:
        source_rows = conn.execute(
            "SELECT id FROM profiles WHERE id != 1 AND include_in_owner = 1 ORDER BY id"
        ).fetchall()
        source_ids = [int(row["id"]) for row in source_rows]
        if source_ids:
            resolved_ids = [1, *source_ids]
            scope_type = "owner"

    placeholders = ",".join("?" for _ in resolved_ids)
    name_rows = conn.execute(
        f"SELECT id, name FROM profiles WHERE id IN ({placeholders}) ORDER BY id",
        resolved_ids,
    ).fetchall()
    names = {int(row["id"]): row["name"] for row in name_rows}
    return resolved_ids, {
        "type": scope_type,
        "profile_ids": resolved_ids,
        "accounts": [
            {"id": profile_id, "name": names.get(profile_id, f"Account {profile_id}")}
            for profile_id in resolved_ids
        ],
    }


MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _metric_window(today, year):
    """The two realized-P/L windows the summary cards report.

    The wide window is whatever the year filter selects and the narrow one is
    that window's final month. Selecting a year reports it and its December;
    the current year is exactly year-to-date and month-to-date. All years means
    every date on record, so the card agrees with the ledger totals underneath
    it rather than quietly reporting only this year while the rest of the cards
    count every trade.
    """
    selected = None
    if year not in (None, "") and str(year).upper() != "ALL":
        try:
            selected = int(year)
        except (TypeError, ValueError):
            selected = None
    if selected is None:
        return {
            "period_scope": "all",
            "period_start": "0001-01-01",
            "period_end": "9999-12-31",
            "period_label": "all time",
            "month_start": today.replace(day=1).isoformat(),
            "month_end": today.isoformat(),
            "month_label": "MTD",
            "is_current_period": True,
        }
    if selected == today.year:
        return {
            "period_scope": "ytd",
            "period_start": today.replace(month=1, day=1).isoformat(),
            "period_end": today.isoformat(),
            "period_label": "YTD",
            "month_start": today.replace(day=1).isoformat(),
            "month_end": today.isoformat(),
            "month_label": "MTD",
            "is_current_period": True,
        }
    return {
        "period_scope": "year",
        "period_start": date(selected, 1, 1).isoformat(),
        "period_end": date(selected, 12, 31).isoformat(),
        "period_label": str(selected),
        "month_start": date(selected, 12, 1).isoformat(),
        "month_end": date(selected, 12, 31).isoformat(),
        "month_label": f"{MONTH_NAMES[11]} {selected}",
        "is_current_period": False,
    }


def trade_metrics(trades, today=None, year=None):
    today = today or date.today()
    window = _metric_window(today, year)
    month_start, month_end = window["month_start"], window["month_end"]
    year_start, year_end = window["period_start"], window["period_end"]
    closed = [trade for trade in trades if trade["status"] == "CLOSED"]
    wins = [trade for trade in closed if trade["realized_pnl"] > 0.005]
    losses = [trade for trade in closed if trade["realized_pnl"] < -0.005]
    gross_profit = sum(trade["realized_pnl"] for trade in wins)
    gross_loss = abs(sum(trade["realized_pnl"] for trade in losses))
    realized_events = [
        {
            **event,
            "trade_id": trade.get("id"),
            "profile_id": trade.get("profile_id"),
            "profile_name": trade.get("profile_name"),
            "underlying": trade.get("underlying"),
            "strategy_type": trade.get("strategy_type"),
            "purpose": trade.get("purpose"),
            "trade_status": trade.get("status"),
        }
        for trade in trades
        for event in trade.get("realized_events") or []
    ]

    def events_in_window(start, end, purpose=None):
        return sorted(
            [
                event
                for event in realized_events
                if start <= str(event.get("date") or "")[:10] <= end
                and (purpose is None or event.get("purpose") == purpose)
            ],
            key=lambda event: (str(event.get("date") or ""), int(event.get("trade_id") or 0), int(event.get("leg_id") or 0)),
        )

    def event_total(start, end, purpose=None):
        return sum(
            float(event.get("amount") or 0)
            for event in events_in_window(start, end, purpose)
        )

    return {
        **window,
        "open_trades": sum(trade["status"] == "OPEN" for trade in trades),
        "known_open_risk": round(sum(trade["max_risk"] or 0 for trade in trades if trade["status"] == "OPEN"), 2),
        "open_risk_coverage": sum(trade["max_risk"] is not None for trade in trades if trade["status"] == "OPEN"),
        "realized_mtd": round(event_total(month_start, month_end), 2),
        "realized_mtd_events": events_in_window(month_start, month_end),
        "realized_ytd": round(event_total(year_start, year_end), 2),
        "realized_ytd_events": events_in_window(year_start, year_end),
        "income_realized_ytd": round(event_total(year_start, year_end, "Income"), 2),
        "win_rate_pct": round(len(wins) / len(closed) * 100, 1) if closed else None,
        "average_winner": round(gross_profit / len(wins), 2) if wins else None,
        "average_loser": round(-gross_loss / len(losses), 2) if losses else None,
        "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else None,
        "closed_trades": len(closed),
    }


def realized_option_income(conn, profile_ids, start_date, end_date):
    """Net option P/L realized in the window, including completed legs of open trades."""
    try:
        trades = load_trades(conn, profile_ids, purpose="Income")
    except sqlite3.OperationalError as exc:
        # Some narrow endpoint tests construct only the legacy income tables.
        # Production startup always runs the full database migration.
        if "no such table" in str(exc).lower():
            return 0.0
        raise
    return round(sum(
        float(event.get("amount") or 0)
        for trade in trades
        for event in trade.get("realized_events") or []
        if start_date <= str(event.get("date") or "")[:10] <= end_date
    ), 2)


def open_option_liquidating_value(conn, profile_ids):
    """Mark still-open option legs to market for account-value reconciliation.

    A broker's net liquidating value carries open option positions; the holdings
    tables never do, because this ledger is deliberately separate from portfolio
    positions. An account running short spreads therefore reads high by the cost
    to close them. Returns ``None`` when nothing is open, so callers can drop the
    line rather than print a zero.
    """
    if not profile_ids:
        return None
    placeholders = ",".join("?" * len(profile_ids))
    try:
        legs = conn.execute(
            f"""SELECT l.id, l.option_type, l.position_side, l.expiration, l.strike,
                       l.multiplier, t.underlying, t.id AS trade_id
                FROM option_trade_legs l
                JOIN option_trades t ON t.id = l.trade_id
                WHERE t.profile_id IN ({placeholders})
                  AND t.status = 'OPEN' AND l.status = 'OPEN'""",
            list(profile_ids),
        ).fetchall()
    except sqlite3.OperationalError as exc:
        # Endpoint tests build only the tables their own route needs.
        if "no such table" in str(exc).lower():
            return None
        raise
    if not legs:
        return None

    from options_api import chain_with_backup

    chains = {}

    def chain_for(underlying, expiration):
        key = (underlying, expiration)
        if key not in chains:
            try:
                chains[key] = chain_with_backup(underlying, expiration)
            except Exception:
                chains[key] = None
        return chains[key]

    liquidating_value = 0.0
    open_contracts = 0
    open_trade_ids = set()
    priced_legs = 0
    unpriced = set()
    for leg in legs:
        contracts = _open_contracts_for_leg(conn, int(leg["id"]))
        if contracts <= 0:
            continue
        underlying = str(leg["underlying"] or "").strip().upper()
        expiration = str(leg["expiration"] or "")[:10]
        open_contracts += contracts
        open_trade_ids.add(int(leg["trade_id"]))
        chain = chain_for(underlying, expiration)
        rows = (chain or {}).get("puts" if str(leg["option_type"]).upper() == "PUT" else "calls") or []
        strike = _number(leg["strike"], 0.0) or 0.0
        mid = 0.0
        for row in rows:
            if math.isclose(float(row.get("strike") or 0.0), strike, rel_tol=0, abs_tol=1e-6):
                mid = float(row.get("mid") or 0.0)
                break
        if mid <= 0:
            # After hours yfinance zeroes bid/ask, and _fetch_chain's fallback to
            # lastPrice can still come back empty. Report the gap instead of
            # marking the leg at zero, which would read as a free short.
            unpriced.add(f"{underlying} {expiration} {strike:g}{str(leg['option_type'])[:1].upper()}")
            continue
        sign = -1.0 if str(leg["position_side"]).upper() == "SHORT" else 1.0
        multiplier = _number(leg["multiplier"], 100) or 100
        liquidating_value += sign * mid * float(multiplier) * contracts
        priced_legs += 1

    if not open_contracts:
        return None
    return {
        "open_trades": len(open_trade_ids),
        "open_contracts": open_contracts,
        "priced_legs": priced_legs,
        "unpriced_legs": sorted(unpriced),
        "liquidating_value": round(liquidating_value, 2) if priced_legs else None,
    }


def _validate_trade_payload(payload):
    underlying = str(payload.get("underlying") or "").strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-/]{0,10}", underlying):
        raise ValueError("Enter a valid underlying ticker")
    purpose = str(payload.get("purpose") or "Income").strip().title()
    if purpose not in VALID_PURPOSES:
        raise ValueError(f"purpose must be one of {', '.join(sorted(VALID_PURPOSES))}")
    opened_at = _iso_date(payload.get("opened_at"), "Open date", required=True)
    strategy_type = str(payload.get("strategy_type") or "Custom").strip() or "Custom"
    legs = payload.get("legs") or []
    if not isinstance(legs, list) or not legs:
        raise ValueError("At least one option leg is required")
    normalized_legs = []
    for index, raw in enumerate(legs):
        side = str(raw.get("position_side") or raw.get("side") or "").strip().upper()
        option_type = str(raw.get("option_type") or raw.get("opt_type") or "").strip().upper()
        if side not in VALID_SIDES:
            raise ValueError(f"Leg {index + 1} side must be LONG or SHORT")
        if option_type not in VALID_TYPES:
            raise ValueError(f"Leg {index + 1} type must be CALL or PUT")
        expiration = _iso_date(raw.get("expiration"), f"Leg {index + 1} expiration", required=True)
        strike = _number(raw.get("strike"))
        contracts = int(_number(raw.get("contracts"), 0) or 0)
        price = _number(raw.get("price", raw.get("entry_price")), 0)
        fees = _number(raw.get("fees"), 0)
        multiplier = int(_number(raw.get("multiplier"), 100) or 100)
        if strike is None or strike <= 0:
            raise ValueError(f"Leg {index + 1} strike must be greater than zero")
        if contracts <= 0:
            raise ValueError(f"Leg {index + 1} contracts must be greater than zero")
        if price is None or price < 0 or fees is None or fees < 0:
            raise ValueError(f"Leg {index + 1} price and fees cannot be negative")
        normalized_legs.append({
            "position_side": side,
            "option_type": option_type,
            "expiration": expiration,
            "strike": strike,
            "contracts": contracts,
            "price": price,
            "fees": fees,
            "multiplier": multiplier,
            "occ_symbol": str(raw.get("occ_symbol") or "").strip().upper() or None,
        })
    max_risk = _number(payload.get("max_risk"))
    if max_risk is not None and max_risk < 0:
        raise ValueError("Maximum risk cannot be negative")
    return {
        "underlying": underlying,
        "purpose": purpose,
        "opened_at": opened_at,
        "strategy_type": strategy_type,
        "max_risk": max_risk,
        "notes": str(payload.get("notes") or "").strip() or None,
        "linked_strategy_id": payload.get("linked_strategy_id"),
        "legs": normalized_legs,
    }


def create_trade(conn, profile_id, payload, source="manual", source_format=None, external_group_id=None):
    trade = _validate_trade_payload(payload)
    cursor = conn.execute(
        """INSERT INTO option_trades
              (profile_id, underlying, strategy_type, purpose, status, opened_at,
               source, source_format, external_group_id, linked_strategy_id,
               max_risk, notes)
           VALUES (?, ?, ?, ?, 'OPEN', ?, ?, ?, ?, ?, ?, ?)""",
        (
            profile_id, trade["underlying"], trade["strategy_type"], trade["purpose"],
            trade["opened_at"], source, source_format, external_group_id,
            trade["linked_strategy_id"], trade["max_risk"], trade["notes"],
        ),
    )
    trade_id = int(cursor.lastrowid)
    for index, leg in enumerate(trade["legs"]):
        leg_cursor = conn.execute(
            """INSERT INTO option_trade_legs
                  (trade_id, option_type, position_side, expiration, strike,
                   contracts, multiplier, occ_symbol, status, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)""",
            (
                trade_id, leg["option_type"], leg["position_side"], leg["expiration"],
                leg["strike"], leg["contracts"], leg["multiplier"], leg["occ_symbol"], index,
            ),
        )
        action = "BTO" if leg["position_side"] == "LONG" else "STO"
        conn.execute(
            """INSERT INTO option_executions
                  (trade_id, leg_id, action, executed_at, contracts, price, fees, source)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                trade_id, int(leg_cursor.lastrowid), action, trade["opened_at"],
                leg["contracts"], leg["price"], leg["fees"], source,
            ),
        )
    conn.commit()
    return trade_id


def _open_contracts_for_leg(conn, leg_id):
    row = conn.execute(
        """SELECT
               COALESCE(SUM(CASE WHEN action IN ('BTO','STO') THEN contracts ELSE 0 END), 0) AS opened,
               COALESCE(SUM(CASE WHEN action IN ('BTC','STC','EXPIRE','ASSIGN','EXERCISE') THEN contracts ELSE 0 END), 0) AS closed
           FROM option_executions WHERE leg_id = ?""",
        (leg_id,),
    ).fetchone()
    return max(0, int(row["opened"] or 0) - int(row["closed"] or 0))


def _refresh_trade_status(conn, trade_id):
    legs = conn.execute("SELECT id FROM option_trade_legs WHERE trade_id = ?", (trade_id,)).fetchall()
    remaining = 0
    for leg in legs:
        open_contracts = _open_contracts_for_leg(conn, int(leg["id"]))
        remaining += open_contracts
        conn.execute(
            "UPDATE option_trade_legs SET status = ? WHERE id = ?",
            ("OPEN" if open_contracts else "CLOSED", int(leg["id"])),
        )
    if legs and remaining == 0:
        closed_row = conn.execute(
            "SELECT MAX(executed_at) AS closed_at FROM option_executions WHERE trade_id = ? AND action IN ('BTC','STC','EXPIRE','ASSIGN','EXERCISE')",
            (trade_id,),
        ).fetchone()
        conn.execute(
            "UPDATE option_trades SET status = 'CLOSED', closed_at = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (closed_row["closed_at"], trade_id),
        )
    else:
        conn.execute(
            "UPDATE option_trades SET status = 'OPEN', closed_at = NULL, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (trade_id,),
        )


def close_trade(conn, profile_id, trade_id, payload):
    trade = conn.execute(
        "SELECT id, status FROM option_trades WHERE id = ? AND profile_id = ?",
        (trade_id, profile_id),
    ).fetchone()
    if not trade:
        raise LookupError("Option trade not found")
    if trade["status"] == "CLOSED":
        raise ValueError("This trade is already closed")
    closed_at = _iso_date(payload.get("closed_at"), "Close date", required=True)
    rows = payload.get("executions") or []
    if not rows:
        raise ValueError("Enter a close price or outcome for at least one leg")
    for raw in rows:
        leg_id = int(raw.get("leg_id") or 0)
        leg = conn.execute(
            "SELECT * FROM option_trade_legs WHERE id = ? AND trade_id = ?",
            (leg_id, trade_id),
        ).fetchone()
        if not leg:
            raise ValueError("A closing execution references an invalid leg")
        remaining = _open_contracts_for_leg(conn, leg_id)
        contracts = int(_number(raw.get("contracts"), remaining) or 0)
        if contracts <= 0 or contracts > remaining:
            raise ValueError(f"Closing contracts for leg {leg_id} must be between 1 and {remaining}")
        default_action = "STC" if leg["position_side"] == "LONG" else "BTC"
        action = str(raw.get("action") or default_action).strip().upper()
        if action not in CLOSE_ACTIONS:
            raise ValueError("Closing action must be BTC, STC, EXPIRE, ASSIGN, or EXERCISE")
        # Legs of one trade can expire on different days, and a leg that expired
        # in the past must be stamped with the day it actually expired -- not the
        # day the user got around to recording it. Realized P/L is attributed by
        # closing-execution date and days-held is measured from it, so a late
        # entry dated "today" books an old expiration into the current month.
        executed_at = _iso_date(raw.get("executed_at"), "Execution date") or closed_at
        if action == "EXPIRE" and str(leg["expiration"] or "")[:10] > executed_at:
            raise ValueError(f"Leg {leg_id} does not expire until {str(leg['expiration'])[:10]}")
        price = _number(raw.get("price"), 0)
        fees = _number(raw.get("fees"), 0)
        if price is None or price < 0 or fees is None or fees < 0:
            raise ValueError("Close price and fees cannot be negative")
        conn.execute(
            """INSERT INTO option_executions
                  (trade_id, leg_id, action, executed_at, contracts, price, fees, source, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'manual', ?)""",
            (trade_id, leg_id, action, executed_at, contracts, price, fees, str(raw.get("notes") or "").strip() or None),
        )
    _refresh_trade_status(conn, trade_id)
    conn.commit()


def expired_open_legs(conn, profile_ids, today=None):
    """Legs whose expiration has passed but that still carry open contracts.

    A broker's trade-activity export only contains fills. An option that simply
    expires produces no fill, so nothing ever arrives to close the leg and the
    trade sits OPEN forever. Assignment and exercise do produce records, so a
    leg that is past expiration with no later execution against it expired.
    """
    if not profile_ids:
        return []
    cutoff = (today or date.today()).isoformat()
    placeholders = ",".join("?" for _ in profile_ids)
    rows = conn.execute(
        f"""SELECT l.id AS leg_id, l.trade_id, l.option_type, l.position_side,
                   l.expiration, l.strike, l.multiplier,
                   t.underlying, t.strategy_type, t.purpose, t.profile_id,
                   t.opened_at, p.name AS profile_name
              FROM option_trade_legs l
              JOIN option_trades t ON t.id = l.trade_id
              LEFT JOIN profiles p ON p.id = t.profile_id
             WHERE t.profile_id IN ({placeholders})
               AND t.status = 'OPEN'
               AND substr(l.expiration, 1, 10) < ?
             ORDER BY l.expiration, t.underlying, l.strike""",
        [*profile_ids, cutoff],
    ).fetchall()

    stale = []
    for row in rows:
        open_contracts = _open_contracts_for_leg(conn, int(row["leg_id"]))
        if open_contracts <= 0:
            continue
        expiration = str(row["expiration"])[:10]
        try:
            days_past = (date.fromisoformat(cutoff) - date.fromisoformat(expiration)).days
        except ValueError:
            days_past = None
        stale.append({
            "leg_id": int(row["leg_id"]),
            "trade_id": int(row["trade_id"]),
            "profile_id": int(row["profile_id"]),
            "profile_name": row["profile_name"],
            "underlying": row["underlying"],
            "strategy_type": row["strategy_type"],
            "purpose": row["purpose"],
            "opened_at": row["opened_at"],
            "option_type": row["option_type"],
            "position_side": row["position_side"],
            "strike": float(row["strike"]),
            "expiration": expiration,
            "open_contracts": open_contracts,
            "days_past_expiration": days_past,
        })
    return stale


def settle_expired_legs(conn, profile_ids, trade_ids=None, today=None):
    """Record the expiration of every stale open leg, dated at its expiration.

    Writes EXPIRE at zero: the leg is gone and kept or lost whatever the opening
    premium was. A leg that actually finished in the money should be recorded
    through the close form instead, which takes a settlement price.
    """
    stale = expired_open_legs(conn, profile_ids, today=today)
    if trade_ids is not None:
        wanted = {int(value) for value in trade_ids}
        stale = [leg for leg in stale if leg["trade_id"] in wanted]
    if not stale:
        return {"trades_settled": 0, "legs_settled": 0, "contracts_settled": 0, "trade_ids": []}

    for leg in stale:
        conn.execute(
            """INSERT INTO option_executions
                  (trade_id, leg_id, action, executed_at, contracts, price, fees, source, notes)
               VALUES (?, ?, 'EXPIRE', ?, ?, 0, 0, 'auto_expire',
                       'Expired with no closing record in the broker import')""",
            (leg["trade_id"], leg["leg_id"], leg["expiration"], leg["open_contracts"]),
        )
    touched = sorted({leg["trade_id"] for leg in stale})
    for trade_id in touched:
        _refresh_trade_status(conn, trade_id)
    conn.commit()
    return {
        "trades_settled": len(touched),
        "legs_settled": len(stale),
        "contracts_settled": sum(leg["open_contracts"] for leg in stale),
        "trade_ids": touched,
    }


def _contract_key(row, side=None):
    return (
        str(row.get("underlying") or "").upper(),
        str(row.get("option_type") or "").upper(),
        str(row.get("expiration") or "")[:10],
        round(float(row.get("strike") or 0), 4),
        side or row.get("position_side"),
    )


def _execution_identity(row):
    """Return the source-independent economic identity of an execution."""
    return (
        str(row["executed_at"] or "")[:10],
        str(row["action"] or "").upper(),
        str(row["underlying"] or "").upper(),
        str(row["option_type"] or "").upper(),
        str(row["expiration"] or "")[:10],
        round(float(row["strike"] or 0), 4),
        int(row["contracts"] or 0),
        round(float(row["price"] or 0), 6),
        round(float(row["fees"] or 0), 2),
    )


def _existing_execution_counts(conn, profile_id):
    rows = conn.execute(
        """SELECT e.executed_at, e.action, t.underlying, l.option_type,
                  l.expiration, l.strike, e.contracts, e.price, e.fees,
                  e.dedupe_hash, e.source
             FROM option_executions e
             JOIN option_trade_legs l ON l.id = e.leg_id
             JOIN option_trades t ON t.id = e.trade_id
            WHERE t.profile_id = ?""",
        (profile_id,),
    ).fetchall()
    counts = Counter()
    split_rows = defaultdict(list)
    for row in rows:
        # A broker row can close contracts spread across several trades. Its
        # ledger executions share the prefix of their dedupe hashes and must
        # count as one source row when that file is imported again.
        dedupe_hash = row["dedupe_hash"] or ""
        if row["source"] == "broker_import" and ":" in dedupe_hash:
            split_rows[dedupe_hash.split(":", 1)[0]].append(row)
        else:
            counts[_execution_identity(row)] += 1
    for parts in split_rows.values():
        combined = dict(parts[0])
        combined["contracts"] = sum(int(part["contracts"]) for part in parts)
        combined["fees"] = round(sum(float(part["fees"] or 0) for part in parts), 2)
        counts[_execution_identity(combined)] += 1
    return counts


def _assert_owner_import_not_mirrored(conn, profile_id, parsed):
    """Keep a source-account export out of the Owner rollup account."""
    if int(profile_id) != 1 or not parsed.get("executions"):
        return
    sources = conn.execute(
        "SELECT id, name FROM profiles WHERE id != 1 AND include_in_owner = 1"
    ).fetchall()
    incoming = Counter(_execution_identity(row) for row in parsed["executions"])
    total = sum(incoming.values())
    for source in sources:
        existing = _existing_execution_counts(conn, int(source["id"]))
        matched = sum(min(count, existing[identity]) for identity, count in incoming.items())
        if matched >= 2 and matched * 2 >= total:
            raise ValueError(
                f"These option transactions already match {source['name']}. "
                f"Import this export into {source['name']}; Owner includes that portfolio automatically."
            )


def _assert_import_source_allowed(conn, profile_id, source_format):
    if source_format != "generic":
        return
    broker_import = conn.execute(
        """SELECT 1
             FROM option_trades
            WHERE profile_id = ?
              AND source = 'broker_import'
              AND COALESCE(source_format, '') NOT IN ('', 'generic')
            LIMIT 1""",
        (profile_id,),
    ).fetchone()
    if broker_import:
        raise ValueError(
            "Generic option transactions cannot be imported after broker "
            "transactions have been used in this portfolio. Select the "
            "original broker format instead."
        )


def _stored_import_hash(profile_id, parsed_hash, occurrence):
    """Scope the parser hash to a portfolio and preserve identical multi-fills."""
    value = f"option-execution-v2|{profile_id}|{parsed_hash}|{occurrence}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _find_matching_open_leg(conn, profile_id, execution, preferred_trade_id=None):
    candidates = _matching_open_legs(conn, profile_id, execution, preferred_trade_id)
    for candidate, _ in candidates:
        if preferred_trade_id is None or candidate["matched_trade_id"] == preferred_trade_id:
            return candidate
    return None


def _matching_open_legs(conn, profile_id, execution, preferred_trade_id=None):
    sides = _position_sides_for_action(execution["action"])
    side_placeholders = ",".join("?" for _ in sides)
    params = [profile_id, execution["underlying"], execution["option_type"], execution["expiration"], execution["strike"], *sides]
    candidates = conn.execute(
        """SELECT l.*, t.id AS matched_trade_id
             FROM option_trade_legs l
             JOIN option_trades t ON t.id = l.trade_id
            WHERE t.profile_id = ? AND t.status = 'OPEN'
              AND t.underlying = ? AND l.option_type = ? AND l.expiration = ?
              AND ABS(l.strike - ?) < 0.0001 AND l.position_side IN (""" + side_placeholders + ")" +
        " ORDER BY COALESCE(t.opened_at, t.created_at), t.id, l.id",
        params,
    ).fetchall()
    available = [(candidate, _open_contracts_for_leg(conn, int(candidate["id"]))) for candidate in candidates]
    available = [(candidate, quantity) for candidate, quantity in available if quantity > 0]
    if preferred_trade_id:
        available.sort(key=lambda item: item[0]["matched_trade_id"] != preferred_trade_id)
    return available


def _matching_auto_expired_legs(conn, profile_id, execution, preferred_trade_id=None):
    """Broker closes can replace a later synthetic zero-value expiration."""
    sides = _position_sides_for_action(execution["action"])
    placeholders = ",".join("?" for _ in sides)
    rows = conn.execute(
        """SELECT l.*, t.id AS matched_trade_id, e.id AS auto_execution_id,
                  e.contracts AS auto_contracts
             FROM option_executions e
             JOIN option_trade_legs l ON l.id = e.leg_id
             JOIN option_trades t ON t.id = l.trade_id
            WHERE t.profile_id = ? AND t.underlying = ?
              AND l.option_type = ? AND l.expiration = ?
              AND ABS(l.strike - ?) < 0.0001
              AND l.position_side IN (""" + placeholders + ")" +
        " AND e.action = 'EXPIRE' AND e.source = 'auto_expire'" +
        " AND e.executed_at >= ? AND t.opened_at <= ?" +
        " AND e.price = 0 AND e.fees = 0" +
        " ORDER BY t.opened_at, t.id, l.id, e.id",
        [profile_id, execution["underlying"], execution["option_type"],
         execution["expiration"], execution["strike"], *sides,
         execution["executed_at"], execution["executed_at"]],
    ).fetchall()
    if preferred_trade_id:
        rows = sorted(rows, key=lambda row: row["matched_trade_id"] != preferred_trade_id)
    return rows


def _misdated_manual_expiration(conn, profile_id, execution):
    """Find one already-closed manual expiration confirmed by this broker row."""
    if execution["action"] != "EXPIRE" or execution["executed_at"] != execution["expiration"]:
        return None
    rows = conn.execute(
        """SELECT e.id, e.trade_id
             FROM option_executions e
             JOIN option_trade_legs l ON l.id = e.leg_id
             JOIN option_trades t ON t.id = e.trade_id
            WHERE t.profile_id = ? AND t.underlying = ?
              AND l.option_type = ? AND l.expiration = ?
              AND ABS(l.strike - ?) < 0.0001
              AND e.action = 'EXPIRE' AND e.source IN ('manual', 'auto_expire')
              AND e.executed_at != ? AND e.contracts = ?
              AND e.price = 0 AND e.fees = 0""",
        (profile_id, execution["underlying"], execution["option_type"],
         execution["expiration"], execution["strike"], execution["executed_at"],
         execution["contracts"]),
    ).fetchall()
    return rows[0] if len(rows) == 1 else None


def _staged_condor_side(trade):
    """Identify one fully closed, broker-imported vertical spread."""
    if (
        trade["status"] != "CLOSED"
        or trade["source"] != "broker_import"
        or trade.get("strategy_locked")
        or not str(trade.get("external_group_id") or "").startswith("auto:")
        or trade["strategy_type"] not in {"Bull Put Spread", "Bear Call Spread"}
        or len(trade["legs"]) != 2
    ):
        return None
    legs = trade["legs"]
    if len({leg["expiration"] for leg in legs}) != 1 or len({leg["contracts"] for leg in legs}) != 1:
        return None
    by_side = {leg["position_side"]: leg for leg in legs}
    if set(by_side) != {"LONG", "SHORT"}:
        return None
    kind = "PUT" if trade["strategy_type"] == "Bull Put Spread" else "CALL"
    if any(leg["option_type"] != kind for leg in legs):
        return None
    long_strike = float(by_side["LONG"]["strike"])
    short_strike = float(by_side["SHORT"]["strike"])
    if (kind == "PUT" and long_strike >= short_strike) or (kind == "CALL" and short_strike >= long_strike):
        return None
    # A common expiration alone is weak evidence: independent spreads can
    # expire on the same day. Both sides must have actual closing fills on one
    # earlier date, with no partial closes on other dates.
    close_events = [
        execution
        for leg in legs for execution in leg["executions"]
        if execution["action"] in CLOSE_ACTIONS
    ]
    if (
        len(close_events) != 2
        or any(execution["action"] not in {"BTC", "STC"} for execution in close_events)
        or {execution["executed_at"] for execution in close_events} != {trade["closed_at"]}
        or trade["closed_at"] >= legs[0]["expiration"]
    ):
        return None
    return kind


def reconcile_staged_iron_condors(conn, profile_id):
    """Join uniquely paired put/call spreads opened in stages and closed together."""
    groups = defaultdict(lambda: {"PUT": [], "CALL": []})
    for trade in load_trades(conn, [profile_id], status="CLOSED"):
        kind = _staged_condor_side(trade)
        if kind:
            key = (trade["underlying"], trade["legs"][0]["expiration"],
                   trade["closed_at"], trade["source_format"])
            groups[key][kind].append(trade)

    merged = 0
    for group in groups.values():
        if len(group["PUT"]) != 1 or len(group["CALL"]) != 1:
            continue
        put, call = group["PUT"][0], group["CALL"][0]
        if (put["opened_at"] == call["opened_at"]
                or _strategy_for_legs([*put["legs"], *call["legs"]]) not in {
                    "Iron Condor", "Unbalanced Iron Condor",
                }):
            continue
        strategy = _strategy_for_legs([*put["legs"], *call["legs"]])
        first, added = sorted((put, call), key=lambda trade: (trade["opened_at"], trade["id"]))
        if added["opened_at"] >= first["closed_at"]:
            continue
        first_id, added_id = int(first["id"]), int(added["id"])
        offset = len(first["legs"])
        for index, leg in enumerate(added["legs"]):
            conn.execute(
                "UPDATE option_trade_legs SET trade_id = ?, sort_order = ? WHERE id = ?",
                (first_id, offset + index, leg["id"]),
            )
        conn.execute("UPDATE option_executions SET trade_id = ? WHERE trade_id = ?", (first_id, added_id))
        conn.execute("DELETE FROM option_trades WHERE id = ?", (added_id,))
        conn.execute(
            """UPDATE option_trades
                  SET strategy_type = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?""",
            (strategy, first_id),
        )
        _refresh_trade_status(conn, first_id)
        merged += 1
    return merged


def infer_imported_trade_strategies(conn, profile_id):
    """Re-derive broker-import labels that the classifier itself wrote.

    Earlier importer versions labelled by leg count ("Butterfly / Custom", or
    "Iron Condor" for a bear call and bull put on different expirations), so
    a stored generated label can simply be wrong. Any label the classifier
    could have produced is re-derived from the legs; a label the user chose
    (strategy_locked) or typed themselves is never touched. The purpose moves
    with it only while it is still the importer's default for the old label.
    """
    classified = 0
    for trade in load_trades(conn, [profile_id]):
        current = trade["strategy_type"]
        if (trade["source"] != "broker_import"
                or trade.get("strategy_locked")
                or not is_generated_strategy_label(current)):
            continue
        inferred = _strategy_for_legs(trade["legs"])
        if inferred == current:
            continue
        purpose = trade["purpose"]
        if purpose == _default_purpose(current):
            purpose = _default_purpose(inferred)
        conn.execute(
            """UPDATE option_trades
                  SET strategy_type = ?, purpose = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?""",
            (inferred, purpose, trade["id"]),
        )
        classified += 1
    return classified


def reconcile_imported_put_hedges(conn, profile_id):
    """Move a distinct open protective put out of a broker grouped butterfly."""
    split = 0
    for trade in load_trades(conn, [profile_id], status="OPEN"):
        # A trade whose strategy the user set is theirs to regroup, not ours.
        if (trade["source"] != "broker_import"
                or trade.get("strategy_locked")
                or not str(trade.get("external_group_id") or "").startswith("auto:")
                or len(trade["legs"]) != 4):
            continue
        hedge = _separate_put_hedge(trade["legs"])
        if hedge is None or hedge["open_contracts"] != hedge["contracts"]:
            continue
        if any(row["action"] in CLOSE_ACTIONS for row in hedge["executions"]):
            continue
        opening_dates = {
            row["executed_at"] for leg in trade["legs"] for row in leg["executions"]
            if row["action"] in OPEN_ACTIONS
        }
        if opening_dates != {trade["opened_at"]}:
            continue
        hedge_group = f"{trade['external_group_id']}:hedge:{hedge['strike']:.4f}P"
        cursor = conn.execute(
            """INSERT INTO option_trades
                  (profile_id, underlying, strategy_type, purpose, status,
                   opened_at, source, source_format, external_group_id, notes)
               VALUES (?, ?, 'Long Put', 'Hedge', 'OPEN', ?,
                       'broker_import', ?, ?, ?)""",
            (profile_id, trade["underlying"], trade["opened_at"],
             trade["source_format"], hedge_group, "Protective put imported from broker transactions"),
        )
        hedge_trade_id = int(cursor.lastrowid)
        conn.execute(
            "UPDATE option_trade_legs SET trade_id = ?, sort_order = 0 WHERE id = ?",
            (hedge_trade_id, hedge["id"]),
        )
        conn.execute(
            "UPDATE option_executions SET trade_id = ? WHERE leg_id = ?",
            (hedge_trade_id, hedge["id"]),
        )
        _refresh_trade_status(conn, int(trade["id"]))
        _refresh_trade_status(conn, hedge_trade_id)
        split += 1
    return split


def import_option_executions(conn, profile_id, parsed):
    source_format = parsed["source_format"]
    # Serialize the read/count/write sequence so two rapid import requests cannot
    # both decide that the same execution is new.
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    _assert_import_source_allowed(conn, profile_id, source_format)
    _assert_owner_import_not_mirrored(conn, profile_id, parsed)
    existing_counts = _existing_execution_counts(conn, profile_id)
    incoming_counts = Counter()
    hash_occurrences = Counter()
    group_trades = {}
    touched = set()
    inserted = duplicates = unmatched = corrected = auto_expiry_corrections = 0
    errors = []
    for execution in parsed["executions"]:
        identity = _execution_identity(execution)
        incoming_counts[identity] += 1
        parsed_hash = execution["dedupe_hash"]
        hash_occurrences[parsed_hash] += 1
        if incoming_counts[identity] <= existing_counts[identity]:
            duplicates += 1
            continue
        stored_hash = _stored_import_hash(
            profile_id,
            parsed_hash,
            hash_occurrences[parsed_hash],
        )
        group_key = execution["group_key"]
        trade_id = group_trades.get(group_key)

        if execution["action"] in OPEN_ACTIONS:
            if not trade_id:
                existing = conn.execute(
                    """SELECT id FROM option_trades
                       WHERE profile_id = ? AND source_format = ? AND external_group_id = ?
                       ORDER BY id DESC LIMIT 1""",
                    (profile_id, source_format, group_key),
                ).fetchone()
                if existing:
                    trade_id = int(existing["id"])
                else:
                    cursor = conn.execute(
                        """INSERT INTO option_trades
                              (profile_id, underlying, strategy_type, purpose, status,
                               opened_at, source, source_format, external_group_id, notes)
                           VALUES (?, ?, ?, ?, 'OPEN', ?, 'broker_import', ?, ?, ?)""",
                        (
                            profile_id, execution["underlying"], execution.get("strategy_type") or "Custom",
                            execution.get("purpose") or "Other", execution["executed_at"], source_format,
                            group_key, f"Imported from {parsed.get('source_label') or source_format}",
                        ),
                    )
                    trade_id = int(cursor.lastrowid)
                group_trades[group_key] = trade_id

            leg = _find_matching_open_leg(conn, profile_id, execution, preferred_trade_id=trade_id)
            if leg:
                leg_id = int(leg["id"])
                conn.execute(
                    "UPDATE option_trade_legs SET contracts = contracts + ? WHERE id = ?",
                    (execution["contracts"], leg_id),
                )
            else:
                cursor = conn.execute(
                    """INSERT INTO option_trade_legs
                          (trade_id, option_type, position_side, expiration, strike,
                           contracts, multiplier, occ_symbol, status, sort_order)
                       VALUES (?, ?, ?, ?, ?, ?, 100, ?, 'OPEN',
                               (SELECT COUNT(*) FROM option_trade_legs WHERE trade_id = ?))""",
                    (
                        trade_id, execution["option_type"], execution["position_side"],
                        execution["expiration"], execution["strike"], execution["contracts"],
                        execution.get("occ_symbol"), trade_id,
                    ),
                )
                leg_id = int(cursor.lastrowid)
        else:
            candidates = _matching_open_legs(conn, profile_id, execution, preferred_trade_id=trade_id)
            open_quantity = sum(quantity for _, quantity in candidates)
            auto_candidates = (
                _matching_auto_expired_legs(conn, profile_id, execution, preferred_trade_id=trade_id)
                if open_quantity < execution["contracts"] else []
            )
            if open_quantity + sum(int(row["auto_contracts"]) for row in auto_candidates) < execution["contracts"]:
                mistaken = _misdated_manual_expiration(conn, profile_id, execution)
                if mistaken:
                    conn.execute(
                        """UPDATE option_executions
                              SET executed_at = ?, source = 'broker_import',
                                  external_id = ?, dedupe_hash = ?, notes = ?
                            WHERE id = ?""",
                        (execution["executed_at"], execution.get("external_id"), stored_hash,
                         execution.get("notes"), mistaken["id"]),
                    )
                    touched.add(int(mistaken["trade_id"]))
                    corrected += 1
                    continue
                unmatched += 1
                errors.append({"row": execution["source_row"], "reason": "Not enough matching open option contracts were found"})
                continue
            allocations = []
            unallocated = execution["contracts"]
            for candidate, quantity in candidates:
                take = min(unallocated, quantity)
                allocations.append((int(candidate["matched_trade_id"]), int(candidate["id"]), take, None))
                unallocated -= take
                if not unallocated:
                    break
            for candidate in auto_candidates:
                if not unallocated:
                    break
                take = min(unallocated, int(candidate["auto_contracts"]))
                allocations.append((int(candidate["matched_trade_id"]), int(candidate["id"]),
                                    take, int(candidate["auto_execution_id"])))
                unallocated -= take
            if auto_candidates and any(auto_id is not None for _, _, _, auto_id in allocations):
                auto_expiry_corrections += 1

        if execution["action"] in OPEN_ACTIONS:
            allocations = [(trade_id, leg_id, execution["contracts"], None)]
        fee_cents = round(execution["fees"] * 100)
        allocated_fee_cents = 0
        for index, (matched_trade_id, matched_leg_id, quantity, auto_id) in enumerate(allocations):
            if auto_id is not None:
                remaining = conn.execute(
                    "SELECT contracts - ? AS remaining FROM option_executions WHERE id = ?",
                    (quantity, auto_id),
                ).fetchone()["remaining"]
                if remaining:
                    conn.execute("UPDATE option_executions SET contracts = ? WHERE id = ?", (remaining, auto_id))
                else:
                    conn.execute("DELETE FROM option_executions WHERE id = ?", (auto_id,))
            part_fee_cents = (
                fee_cents - allocated_fee_cents if index == len(allocations) - 1
                else fee_cents * quantity // execution["contracts"]
            )
            allocated_fee_cents += part_fee_cents
            conn.execute(
                """INSERT INTO option_executions
                      (trade_id, leg_id, action, executed_at, contracts, price, fees,
                       external_id, dedupe_hash, source, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'broker_import', ?)""",
                (
                    matched_trade_id, matched_leg_id, execution["action"], execution["executed_at"],
                    quantity, execution["price"], part_fee_cents / 100,
                    execution.get("external_id"),
                    stored_hash if len(allocations) == 1 else f"{stored_hash}:{matched_leg_id}",
                    execution.get("notes"),
                ),
            )
            touched.add(matched_trade_id)
        inserted += 1

    for trade_id in touched:
        _refresh_trade_status(conn, trade_id)
    trades_split = reconcile_imported_put_hedges(conn, profile_id)
    trades_grouped = reconcile_staged_iron_condors(conn, profile_id)
    trades_classified = infer_imported_trade_strategies(conn, profile_id)
    conn.commit()
    return {"inserted": inserted, "duplicates": duplicates, "unmatched": unmatched,
            "corrected": corrected, "auto_expiry_corrections": auto_expiry_corrections,
            "errors": errors, "trades_touched": len(touched), "trades_grouped": trades_grouped,
            "trades_split": trades_split,
            "trades_classified": trades_classified}


def annotate_import_preview(conn, profile_id, parsed):
    _assert_import_source_allowed(conn, profile_id, parsed["source_format"])
    _assert_owner_import_not_mirrored(conn, profile_id, parsed)
    existing_counts = _existing_execution_counts(conn, profile_id)
    incoming_counts = Counter()
    capacity = defaultdict(int)
    open_legs = conn.execute(
        """SELECT t.underlying, l.option_type, l.expiration, l.strike,
                  l.position_side, l.id
             FROM option_trade_legs l JOIN option_trades t ON t.id = l.trade_id
            WHERE t.profile_id = ? AND t.status = 'OPEN'""",
        (profile_id,),
    ).fetchall()
    for leg in open_legs:
        capacity[_contract_key(dict(leg))] += _open_contracts_for_leg(conn, int(leg["id"]))
    auto_legs = conn.execute(
        """SELECT t.underlying, l.option_type, l.expiration, l.strike,
                  l.position_side, t.opened_at, e.executed_at AS auto_executed_at,
                  e.contracts
             FROM option_executions e
             JOIN option_trade_legs l ON l.id = e.leg_id
             JOIN option_trades t ON t.id = l.trade_id
            WHERE t.profile_id = ? AND e.action = 'EXPIRE'
              AND e.source = 'auto_expire' AND e.price = 0 AND e.fees = 0
            ORDER BY t.opened_at, t.id, l.id, e.id""",
        (profile_id,),
    ).fetchall()
    auto_events = [{**dict(leg), "available": int(leg["contracts"])} for leg in auto_legs]
    duplicate_count = unmatched_count = correction_count = auto_correction_count = 0
    rows = []
    for raw in parsed["executions"]:
        row = dict(raw)
        identity = _execution_identity(row)
        incoming_counts[identity] += 1
        row["duplicate"] = incoming_counts[identity] <= existing_counts[identity]
        if row["duplicate"]:
            duplicate_count += 1
            row["match_status"] = "duplicate"
        elif row["action"] in CLOSE_ACTIONS:
            keys = [_contract_key(row, side) for side in _position_sides_for_action(row["action"])]
            open_total = sum(capacity[key] for key in keys)
            eligible_auto = [
                event for event in auto_events
                if _contract_key(event) in keys
                and event["opened_at"] <= row["executed_at"] <= event["auto_executed_at"]
            ]
            auto_total = sum(event["available"] for event in eligible_auto)
            match = open_total + auto_total >= row["contracts"]
            correction = not match and _misdated_manual_expiration(conn, profile_id, row) is not None
            uses_auto = match and open_total < row["contracts"]
            row["match_status"] = "auto-expiry" if uses_auto else "matched" if match else "date correction" if correction else "unmatched"
            if match:
                remaining = row["contracts"]
                for key in keys:
                    used = min(remaining, capacity[key])
                    capacity[key] -= used
                    remaining -= used
                    if not remaining:
                        break
                if remaining:
                    for event in eligible_auto:
                        used = min(remaining, event["available"])
                        event["available"] -= used
                        remaining -= used
                        if not remaining:
                            break
                if uses_auto:
                    auto_correction_count += 1
            elif correction:
                correction_count += 1
            else:
                unmatched_count += 1
        else:
            row["match_status"] = "opening"
            capacity[_contract_key(row)] += row["contracts"]
        rows.append(row)
    result = dict(parsed)
    result["executions"] = rows
    result["summary"] = {**parsed["summary"], "duplicates": duplicate_count,
                         "date_corrections": correction_count,
                         "auto_expiry_corrections": auto_correction_count,
                         "unmatched_closes": unmatched_count}
    return result


def register_routes(app, get_profile_filter, get_profile_id):
    @app.get("/api/option-trades")
    def api_option_trades():
        is_aggregate, profile_ids = get_profile_filter()
        conn = get_connection()
        try:
            profile_ids, scope = _option_trade_read_scope(conn, is_aggregate, profile_ids)
            year = request.args.get("year")
            trades = load_trades(
                conn,
                profile_ids,
                status=request.args.get("status"),
                purpose=request.args.get("purpose"),
                underlying=request.args.get("underlying"),
                year=year,
            )
            # The summary cards describe the rows the filters left behind, so
            # narrowing the ledger to one ticker, status, purpose, or year
            # restates open risk, realized P/L, win rate, and profit factor for
            # that slice instead of for the whole account.
            return jsonify({
                "trades": trades,
                "metrics": trade_metrics(trades, year=year),
                "count": len(trades),
                "total_trades": _trade_count(conn, profile_ids),
                "years": trade_years(conn, profile_ids),
                "scope": scope,
            })
        finally:
            conn.close()

    @app.post("/api/option-trades")
    def api_create_option_trade():
        if request.args.get("aggregate_id") not in (None, ""):
            return jsonify({"error": "Option trades can only be added to an individual portfolio."}), 400
        conn = get_connection()
        try:
            trade_id = create_trade(conn, get_profile_id(), request.get_json(silent=True) or {})
            trade = load_trades(conn, [get_profile_id()])
            created = next(item for item in trade if int(item["id"]) == trade_id)
            return jsonify(created), 201
        except ValueError as exc:
            conn.rollback()
            return jsonify({"error": str(exc)}), 400
        finally:
            conn.close()

    @app.put("/api/option-trades/<int:trade_id>")
    def api_update_option_trade(trade_id):
        if request.args.get("aggregate_id") not in (None, ""):
            return jsonify({"error": "Option trades can only be edited in an individual portfolio."}), 400
        payload = request.get_json(silent=True) or {}
        purpose = str(payload.get("purpose") or "").strip().title()
        if purpose and purpose not in VALID_PURPOSES:
            return jsonify({"error": "Invalid trade purpose"}), 400
        conn = get_connection()
        try:
            row = conn.execute("SELECT id, strategy_type FROM option_trades WHERE id = ? AND profile_id = ?", (trade_id, get_profile_id())).fetchone()
            if not row:
                return jsonify({"error": "Option trade not found"}), 404
            fields = []
            values = []
            # The edit form always sends the strategy. Only an actual change is
            # the user's choice, and that must survive later re-classification.
            new_strategy = str(payload.get("strategy_type") or "").strip()
            if "strategy_type" in payload and not new_strategy:
                return jsonify({"error": "Strategy is required"}), 400
            if new_strategy and new_strategy != row["strategy_type"]:
                fields.append("strategy_locked = 1")
            for key, column in (("strategy_type", "strategy_type"), ("notes", "notes")):
                if key in payload:
                    fields.append(f"{column} = ?")
                    values.append(str(payload.get(key) or "").strip() or None)
            if purpose:
                fields.append("purpose = ?")
                values.append(purpose)
            if "max_risk" in payload:
                risk = _number(payload.get("max_risk"))
                if risk is not None and risk < 0:
                    return jsonify({"error": "Maximum risk cannot be negative"}), 400
                fields.append("max_risk = ?")
                values.append(risk)
            if fields:
                values.append(trade_id)
                conn.execute(f"UPDATE option_trades SET {', '.join(fields)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?", values)
                conn.commit()
            updated = next(item for item in load_trades(conn, [get_profile_id()]) if int(item["id"]) == trade_id)
            return jsonify(updated)
        finally:
            conn.close()

    @app.get("/api/option-trades/expired")
    def api_expired_option_legs():
        is_aggregate, profile_ids = get_profile_filter()
        conn = get_connection()
        try:
            profile_ids, scope = _option_trade_read_scope(conn, is_aggregate, profile_ids)
            legs = expired_open_legs(conn, profile_ids)
            return jsonify({
                "legs": legs,
                "leg_count": len(legs),
                "trade_count": len({leg["trade_id"] for leg in legs}),
                "scope": scope,
            })
        finally:
            conn.close()

    @app.post("/api/option-trades/settle-expired")
    def api_settle_expired_option_legs():
        if request.args.get("aggregate_id") not in (None, ""):
            return jsonify({"error": "Option trades can only be edited in an individual portfolio."}), 400
        payload = request.get_json(silent=True) or {}
        raw_ids = payload.get("trade_ids")
        try:
            trade_ids = None if raw_ids is None else [int(value) for value in raw_ids]
        except (TypeError, ValueError):
            return jsonify({"error": "trade_ids must be a list of trade ids"}), 400
        is_aggregate, profile_ids = get_profile_filter()
        conn = get_connection()
        try:
            profile_ids, _ = _option_trade_read_scope(conn, is_aggregate, profile_ids)
            result = settle_expired_legs(conn, profile_ids, trade_ids=trade_ids)
            return jsonify(result)
        except ValueError as exc:
            conn.rollback()
            return jsonify({"error": str(exc)}), 400
        finally:
            conn.close()

    @app.post("/api/option-trades/<int:trade_id>/close")
    def api_close_option_trade(trade_id):
        if request.args.get("aggregate_id") not in (None, ""):
            return jsonify({"error": "Option trades can only be edited in an individual portfolio."}), 400
        conn = get_connection()
        try:
            close_trade(conn, get_profile_id(), trade_id, request.get_json(silent=True) or {})
            updated = next(item for item in load_trades(conn, [get_profile_id()]) if int(item["id"]) == trade_id)
            return jsonify(updated)
        except LookupError as exc:
            conn.rollback()
            return jsonify({"error": str(exc)}), 404
        except ValueError as exc:
            conn.rollback()
            return jsonify({"error": str(exc)}), 400
        finally:
            conn.close()

    @app.delete("/api/option-trades/<int:trade_id>")
    def api_delete_option_trade(trade_id):
        if request.args.get("aggregate_id") not in (None, ""):
            return jsonify({"error": "Option trades can only be deleted in an individual portfolio."}), 400
        conn = get_connection()
        try:
            cursor = conn.execute("DELETE FROM option_trades WHERE id = ? AND profile_id = ?", (trade_id, get_profile_id()))
            conn.commit()
            if not cursor.rowcount:
                return jsonify({"error": "Option trade not found"}), 404
            return jsonify({"deleted": True, "id": trade_id})
        finally:
            conn.close()

    def parse_upload():
        upload = request.files.get("file")
        if not upload or not upload.filename:
            raise ValueError("Choose a CSV or XLSX transaction file")
        source_format = str(request.form.get("format") or "generic").strip().lower()
        suffix = os.path.splitext(upload.filename)[1].lower()
        if suffix not in {".csv", ".xlsx", ".xlsm"}:
            raise ValueError("Options imports support CSV and XLSX files")
        handle = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        temp_path = handle.name
        handle.close()
        try:
            upload.save(temp_path)
            return parse_option_transactions(temp_path, upload.filename, source_format)
        finally:
            try:
                os.unlink(temp_path)
            except OSError:
                pass

    @app.post("/api/option-trades/import/preview")
    def api_option_trade_import_preview():
        if request.args.get("aggregate_id") not in (None, ""):
            return jsonify({"error": "Import into an individual portfolio, not an aggregate."}), 400
        try:
            parsed = parse_upload()
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        conn = get_connection()
        try:
            return jsonify(annotate_import_preview(conn, get_profile_id(), parsed))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        finally:
            conn.close()

    @app.post("/api/option-trades/import")
    def api_option_trade_import():
        if request.args.get("aggregate_id") not in (None, ""):
            return jsonify({"error": "Import into an individual portfolio, not an aggregate."}), 400
        try:
            parsed = parse_upload()
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        conn = get_connection()
        try:
            result = import_option_executions(conn, get_profile_id(), parsed)
            return jsonify({**result, "parsed": parsed["summary"], "source_format": parsed["source_format"]})
        except ValueError as exc:
            conn.rollback()
            return jsonify({"error": str(exc)}), 400
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @app.get("/api/option-trades/import/formats")
    def api_option_trade_import_formats():
        return jsonify([{"value": value, "label": label} for value, label in SUPPORTED_FORMATS.items()])
