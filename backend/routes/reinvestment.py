"""Reinvestment Impact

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




def _reinvest_valid_day(val, today):
    """Parse an ISO date and reject malformed or future years (e.g. '20226-04-10')."""
    import datetime
    if isinstance(val, datetime.datetime):
        d = val.date()
    elif isinstance(val, datetime.date):
        d = val
    else:
        s = str(val or "").strip()
        # Reject 5-digit years like '20226-04-10' before slicing [:10]
        parts = s.split("T")[0].split(" ")[0].split("-")
        if len(parts) != 3 or len(parts[0]) != 4:
            return None
        try:
            d = datetime.date(int(parts[0]), int(parts[1]), int(parts[2]))
        except ValueError:
            return None
    if d.year < 1900 or d > today:
        return None
    return d


def _reinvest_shares_entitled(pos, day, lookback_days=45):
    """Shares a recorded payment on ``day`` was paid on, for a ``drip_ledger.Position``.

    Normally the shares held at the start of ``day``. A position sold between
    the ex-date and the pay date holds nothing on the pay date (ex-dates are
    rarely recorded), yet the payment is for the shares sold: use the count
    held just before the most recent sale within ``lookback_days``.
    """
    import datetime
    held = pos.shares_before(day)
    if held > 1e-9:
        return held
    held = pos.shares_before(day + datetime.timedelta(days=1))
    if held > 1e-9:
        return held
    for trade in reversed(pos.trades):
        if trade["day"] >= day:
            continue
        if (day - trade["day"]).days > lookback_days:
            break
        if trade["signed"] < 0:
            before = pos.shares_before(trade["day"])
            if before > 1e-9:
                return before
    return pos.quantity


def _reinvest_market_from_hist(hist):
    """Wrap a cached yfinance history DataFrame as a ``drip_ledger.Market``."""
    from drip_ledger import Market
    if hist is None or getattr(hist, "empty", True) or "Close" not in hist.columns:
        return None
    frame = hist.copy()
    frame.index = _app._ensure_naive_datetime_index(frame).index
    frame = frame.sort_index()
    priced = frame.loc[frame["Close"].notna() & (frame["Close"] > 0)]
    if priced.empty:
        return None
    prices = [
        {"date": day.strftime("%Y-%m-%d"), "close": float(val)}
        for day, val in priced["Close"].items()
    ]
    payouts = None
    if "Dividends" in frame.columns:
        payouts = frame.loc[frame.index <= priced.index[-1], "Dividends"].fillna(0.0)
        if "Capital Gains" in frame.columns:
            payouts = payouts + frame.loc[frame.index <= priced.index[-1], "Capital Gains"].fillna(0.0)
    distributions = (
        [
            {"date": day.strftime("%Y-%m-%d"), "amount": float(val)}
            for day, val in payouts.items()
            if pd.notna(val) and float(val) > 0
        ]
        if payouts is not None else []
    )
    splits = []
    if "Stock Splits" in frame.columns:
        for day, val in frame["Stock Splits"].items():
            if pd.notna(val) and float(val) > 0 and abs(float(val) - 1.0) > 1e-9:
                splits.append({"date": day.strftime("%Y-%m-%d"), "ratio": float(val)})
    return Market({"prices": prices, "distributions": distributions, "splits": splits})


def _reinvestment_impact_model_response(builder_id, *, view, months_back, categories, filtered_tickers,
                                        single_ticker, cutoff_date, current_key, is_current_partial):
    """The Historical payload for a Portfolio Builder model (see ``reinvestment_model``)."""
    import datetime
    from reinvestment_model import model_reinvestment_history

    try:
        model = _app._load_distribution_model(builder_id)
    except LookupError as exc:
        return jsonify(error=str(exc)), 404
    tickers = None
    if filtered_tickers is not None:
        tickers = {str(t or "").strip().upper() for t in filtered_tickers}
    if single_ticker:
        tickers = {single_ticker} if tickers is None else tickers & {single_ticker}
    pre_cutoff_date = cutoff_date - datetime.timedelta(days=120 if view != "yearly" else 370)
    payload = model_reinvestment_history(
        model["positions"], model["markets"], model["lags"],
        view=view, cutoff_date=cutoff_date, pre_cutoff_date=pre_cutoff_date, today=model["today"],
        period_key=lambda day: _app._reinvest_period_key(pd.Timestamp(day), view),
        current_key=current_key, is_current_partial=is_current_partial,
        tickers=tickers, single_ticker=single_ticker,
    )
    priced = [p for p in model["positions"] if p["available"]]
    payload.update({
        "view": view,
        "months_back": months_back,
        "single_ticker": single_ticker,
        "categories": categories,
        "model": {
            "id": model["id"],
            "name": model["name"],
            "holdings": len(model["positions"]),
            "invested": round(sum(p["amount"] for p in priced), 2),
            "price_date": max((p["price_date"] for p in priced), default=None).isoformat() if priced else None,
            "unavailable": sorted(p["ticker"] for p in model["positions"] if not p["available"]),
            # Started trading after the window began, so they pay only part of it.
            "late_starters": [{"ticker": p["ticker"], "first_date": p["first_date"].isoformat()}
                              for p in sorted(priced, key=lambda p: p["first_date"])
                              if p["first_date"] > cutoff_date and (tickers is None or p["ticker"] in tickers)],
        },
    })
    return jsonify(payload)


@_route("/api/reinvestment-impact/data", methods=["GET"])
def reinvestment_impact_data():
    """Decompose how dividend reinvestment changes payouts over time.

    Replays each account's actual holding history (confirmed ``dividend_payments``
    paired with ``[DRIP]`` buy transactions and share lot changes via
    ``drip_ledger.Position``), falling back to Yahoo Finance price + dividend
    reconstruction only for pre-ledger shares or positions without payment
    records. Emits per-period payouts, DRIP share accumulation, counterfactual
    cash-only income, and payout-change attribution across DRIP shares,
    position buys/sells, and per-share distribution rates.
    """
    import datetime
    from collections import defaultdict
    from concurrent.futures import ThreadPoolExecutor
    from distribution_analysis import ESTIMATE_SOURCES
    from drip_ledger import (
        PAIR_DAYS_AFTER,
        PAIR_DAYS_BEFORE,
        Position,
        is_drip_notes,
        pair_payments,
    )

    view = request.args.get("view", "monthly")  # yearly | monthly | weekly
    if view not in ("yearly", "monthly", "weekly"):
        view = "monthly"
    try:
        months_back = int(request.args.get("months_back", 60 if view == "monthly" else 12))
    except (TypeError, ValueError):
        months_back = 60 if view == "monthly" else 12
    months_back = max(1, min(600, months_back))
    cat_param = request.args.get("category", "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))
    single_ticker = (request.args.get("ticker") or "").strip().upper() or None
    try:
        # A Portfolio Builder model (any account's) replaces the portfolio's own records.
        builder_id = _app._distribution_builder_id()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400

    _, pids = _app.get_profile_filter()
    profile_id = pids[0]
    conn = _app.get_connection()

    # Expand Owner roll-up (profile 1) to its member accounts so per-account
    # DRIP flags, transactions, and recorded payments are replayed accurately
    # instead of treating a partly reinvested Owner row as 100% DRIP.
    account_pids = _app._dividend_payment_profile_ids_for_read(conn, pids)
    scope_pids = list(dict.fromkeys([*(pids or []), *account_pids]))

    cats = conn.execute(
        "SELECT id, name FROM categories WHERE profile_id = ? ORDER BY sort_order, name",
        (profile_id,),
    ).fetchall()
    categories = [{"id": c["id"], "name": c["name"]} for c in cats]
    _app._attach_subcategories(conn, scope_pids, categories)

    filtered_tickers = _app._reinvest_resolve_category_tickers(
        conn, scope_pids, cat_ids, categories, sub_ids
    )

    # ── Window cutoff (aligned to clean period boundaries) ──────────────────
    today = datetime.date.today()
    if view == "yearly":
        years_back = max(1, months_back // 12)
        cutoff_date = datetime.date(today.year - years_back + 1, 1, 1)
    else:
        total_months = today.year * 12 + (today.month - 1) - months_back
        cutoff_date = datetime.date(total_months // 12, total_months % 12 + 1, 1)
        if view == "weekly":
            cutoff_date = cutoff_date - datetime.timedelta(days=cutoff_date.weekday())
    cutoff_key = _app._reinvest_period_key(pd.Timestamp(cutoff_date), view)
    current_key = _app._reinvest_period_key(pd.Timestamp(today), view)
    if view == "yearly":
        is_current_partial = not (today.month == 12 and today.day == 31)
    elif view == "monthly":
        is_current_partial = (today + datetime.timedelta(days=1)).day != 1
    else:
        is_current_partial = today.weekday() < 4

    if builder_id is not None:
        conn.close()
        return _reinvestment_impact_model_response(
            builder_id, view=view, months_back=months_back, categories=categories,
            filtered_tickers=filtered_tickers, single_ticker=single_ticker,
            cutoff_date=cutoff_date, current_key=current_key, is_current_partial=is_current_partial,
        )

    # ── Query per-account positions (open + closed/transferred with payouts) ─
    def _ticker_scope_clause():
        extra_clauses = []
        extra_params = []
        if filtered_tickers is not None:
            if filtered_tickers:
                tph = ",".join("?" * len(filtered_tickers))
                extra_clauses.append(f"UPPER(TRIM(ticker)) IN ({tph})")
                extra_params.extend(sorted(filtered_tickers))
            else:
                extra_clauses.append("1 = 0")
        if single_ticker:
            extra_clauses.append("UPPER(TRIM(ticker)) = ?")
            extra_params.append(single_ticker)
        return extra_clauses, extra_params

    def _fetch_positions(target_pids):
        ph = ",".join("?" * len(target_pids))
        extra_clauses, extra_params = _ticker_scope_clause()
        clauses = [f"profile_id IN ({ph})", *extra_clauses]
        q_params = [*target_pids, *extra_params]
        return [
            dict(r) for r in conn.execute(
                f"""SELECT profile_id,
                           UPPER(TRIM(ticker)) AS ticker,
                           MAX(description) AS description,
                           SUM(COALESCE(quantity, 0)) AS quantity,
                           SUM(COALESCE(base_quantity, quantity, 0)) AS base_qty,
                           MAX(COALESCE(current_price, 0)) AS current_price,
                           MAX(COALESCE(div, 0)) AS div,
                           SUM(CASE WHEN COALESCE(quantity, 0) > 1e-9
                                    THEN COALESCE(estim_payment_per_year, 0) ELSE 0 END) AS estim,
                           MAX(reinvest) AS reinvest,
                           MIN(purchase_date) AS purchase_date,
                           MAX(import_date) AS import_date
                    FROM all_account_info
                    WHERE {' AND '.join(clauses)}
                    GROUP BY profile_id, UPPER(TRIM(ticker))""",
                q_params,
            ).fetchall()
        ]

    pos_rows = _fetch_positions(account_pids)
    pos_pids = list(account_pids)
    if not pos_rows and list(account_pids) != list(pids):
        # Fallback for synthetic single-profile fixtures where only profile 1 has rows.
        # Only switch when profile 1 really has them: a scope whose tickers were all
        # sold (no open rows anywhere) must still read the member accounts' ledgers.
        own_rows = _fetch_positions(pids)
        if own_rows:
            pos_rows = own_rows
            pos_pids = list(pids)

    # Est. Annual Income is the Dashboard's: each fund's calendar income for the
    # view (routes/dividend_calendar.py, planning income), at the same rate per
    # share on every account row the category and ticker filters keep.
    from routes import dividend_calendar
    is_aggregate, _view_ids = _app.get_profile_filter()
    planning = dividend_calendar.planning_income_for_view(conn, is_aggregate, pids)
    if planning and pos_rows:
        marks = ",".join("?" * len(pos_pids))
        view_shares = {
            ticker: float(shares or 0)
            for ticker, shares in conn.execute(
                f"""SELECT UPPER(TRIM(ticker)), SUM(quantity) FROM all_account_info
                    WHERE profile_id IN ({marks}) AND COALESCE(quantity, 0) > 1e-9
                    GROUP BY UPPER(TRIM(ticker))""", pos_pids)
        }
        for row in pos_rows:
            ticker, shares = row["ticker"], float(row.get("quantity") or 0)
            if ticker in planning["by_ticker"] and shares > 1e-9 and view_shares.get(ticker):
                row["trailing_estim"] = row["estim"]
                row["estim"] = float(planning["by_ticker"][ticker]) * shares / view_shares[ticker]

    trades_by_key = defaultdict(list)
    payments_by_key = defaultdict(list)
    profiles_with_tx = set()
    profiles_with_payments = set()

    if pos_pids:
        pid_ph = ",".join("?" * len(pos_pids))
        est_ph = ",".join("?" * len(ESTIMATE_SOURCES))
        extra_clauses, extra_params = _ticker_scope_clause()
        extra_sql = (" AND " + " AND ".join(extra_clauses)) if extra_clauses else ""

        profiles_with_tx = {
            int(r[0]) for r in conn.execute(
                f"SELECT DISTINCT profile_id FROM transactions WHERE profile_id IN ({pid_ph})",
                pos_pids,
            ).fetchall()
        }
        profiles_with_payments = {
            int(r[0]) for r in conn.execute(
                f"""SELECT DISTINCT profile_id FROM dividend_payments
                    WHERE profile_id IN ({pid_ph})
                      AND amount > 0
                      AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({est_ph})""",
                [*pos_pids, *ESTIMATE_SOURCES],
            ).fetchall()
        }

        tx_rows = conn.execute(
            f"""SELECT id, sort_order, profile_id, UPPER(TRIM(ticker)) AS ticker,
                       transaction_date, UPPER(transaction_type) AS kind,
                       shares, price_per_share, notes
                FROM transactions
                WHERE profile_id IN ({pid_ph})
                  AND UPPER(COALESCE(transaction_type, '')) IN ('BUY', 'SELL')
                  {extra_sql}
                ORDER BY transaction_date, COALESCE(sort_order, id), id""",
            [*pos_pids, *extra_params],
        ).fetchall()
        for order, r in enumerate(tx_rows):
            d = _reinvest_valid_day(r["transaction_date"], today)
            sh = abs(float(r["shares"] or 0))
            if d is None or sh <= 0 or not r["ticker"]:
                continue
            is_buy = r["kind"] == "BUY"
            trades_by_key[(int(r["profile_id"]), r["ticker"])].append({
                "day": d,
                "order": order,
                "kind": r["kind"],
                "shares": sh,
                "signed": sh if is_buy else -sh,
                "price": float(r["price_per_share"] or 0) or None,
                "drip": is_buy and is_drip_notes(r["notes"]),
                "profile_id": int(r["profile_id"]),
            })

        pay_rows = conn.execute(
            f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker,
                       payment_date, ex_date, amount, source
                FROM dividend_payments
                WHERE profile_id IN ({pid_ph})
                  AND amount > 0
                  AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({est_ph})
                  {extra_sql}""",
            [*pos_pids, *ESTIMATE_SOURCES, *extra_params],
        ).fetchall()
        for r in pay_rows:
            d = _reinvest_valid_day(r["payment_date"], today)
            if d is None or not r["ticker"]:
                continue
            ex = _reinvest_valid_day(r["ex_date"], today)
            payments_by_key[(int(r["profile_id"]), r["ticker"])].append({
                "day": d,
                "ex": ex if (ex and ex <= d) else None,
                "amount": float(r["amount"] or 0),
                "source": str(r["source"] or "").strip().lower(),
                "profile_id": int(r["profile_id"]),
            })

    conn.close()

    # Whether the window reaches back past the first recorded payment in scope,
    # i.e. the window total is every payment on record (not a claim about the
    # Dashboard's Lifetime figure, which also counts holding-level totals).
    first_record_day = min((p["day"] for pays in payments_by_key.values() for p in pays), default=None)
    covers_all_records = first_record_day is not None and first_record_day >= cutoff_date

    # Include closed/sold/transferred positions that recorded payouts or DRIP buys
    # in the window even if quantity is now 0 or the row left all_account_info,
    # matching Dashboard Lifetime / YTD / Monthly income totals.
    pre_cutoff_global = cutoff_date - datetime.timedelta(days=120 if view != "yearly" else 370)
    pos_by_key = {(int(r["profile_id"]), r["ticker"]): r for r in pos_rows if r.get("ticker")}
    for key in sorted(set(payments_by_key) | set(trades_by_key)):
        if key in pos_by_key:
            continue
        has_pay = any(p["day"] >= pre_cutoff_global for p in payments_by_key.get(key, []))
        has_drip = any(t["drip"] and t["day"] >= pre_cutoff_global for t in trades_by_key.get(key, []))
        if has_pay or has_drip:
            pid_k, tkr_k = key
            pos_by_key[key] = {
                "profile_id": pid_k,
                "ticker": tkr_k,
                "description": "",
                "quantity": 0.0,
                "base_qty": 0.0,
                "current_price": 0.0,
                "div": 0.0,
                "estim": 0.0,
                "reinvest": "N",
                "purchase_date": None,
                "import_date": None,
            }

    pos_rows = [
        r for key, r in sorted(pos_by_key.items())
        if float(r.get("quantity") or 0) > 1e-9
        or any(p["day"] >= pre_cutoff_global for p in payments_by_key.get(key, []))
        or any(t["drip"] and t["day"] >= pre_cutoff_global for t in trades_by_key.get(key, []))
    ]
    held_tickers = sorted({r["ticker"] for r in pos_rows if r.get("ticker")})

    # ── Only fetch market history for positions needing Yahoo reconstruction/prices ─
    need_market_tickers = set()
    for r in pos_rows:
        pid = int(r["profile_id"])
        key = (pid, r["ticker"])
        pos_trades = trades_by_key.get(key, [])
        pos_pays = payments_by_key.get(key, [])
        qty = float(r["quantity"] or 0)
        reinvest_flag = (r.get("reinvest") or "").upper() == "Y"
        if pid not in profiles_with_payments and qty > 1e-9:
            # Positions-only account with no recorded dividend_payments: reconstruct via Yahoo
            if float(r.get("div") or 0) > 0 or float(r.get("estim") or 0) > 0 or not pos_trades:
                need_market_tickers.add(r["ticker"])
        elif pid not in profiles_with_tx and reinvest_flag and pos_pays:
            # Account has dividend_payments without transactions: needs market prices for DRIP shares
            need_market_tickers.add(r["ticker"])
        elif qty > 1e-9 and float(r.get("current_price") or 0) <= 0:
            need_market_tickers.add(r["ticker"])

    markets = {}
    if need_market_tickers:
        sorted_need = sorted(need_market_tickers)
        if len(sorted_need) == 1:
            markets[sorted_need[0]] = _reinvest_market_from_hist(_app._reinvest_history(sorted_need[0]))
        else:
            with ThreadPoolExecutor(max_workers=min(6, len(sorted_need))) as pool:
                for sym, hist in zip(sorted_need, pool.map(_app._reinvest_history, sorted_need)):
                    markets[sym] = _reinvest_market_from_hist(hist)

    # ── Group account positions by ticker and replay ─────────────────────────
    by_ticker_rows = defaultdict(list)
    for r in pos_rows:
        by_ticker_rows[r["ticker"]].append(r)

    MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    agg = {}
    per_ticker = []
    daily_events = []  # (day, total_amt, drip_inc_amt) for exact calendar run-rate
    actual_any = False
    recon_any = False

    def _bucket(key):
        rec = agg.get(key)
        if rec is None:
            rec = {
                "payout_actual": 0.0,
                "payout_recon": 0.0,
                "income_from_drip": 0.0,
                "reinvested_amt": 0.0,
                "cash_amt": 0.0,
                "drip_added": 0.0,
                "shares_eff": 0.0,
                "trades_eff": 0.0,
                "rate_eff": 0.0,
                "price_eff": 0.0,
            }
            agg[key] = rec
        return rec

    reinvested_payout_total = 0.0
    cash_payout_total = 0.0
    total_drip_shares_value = 0.0
    total_net_drip_shares = 0.0
    total_current_value = 0.0
    total_current_drip_value = 0.0
    total_est_annual = 0.0
    total_est_reinvested = 0.0
    drip_off = []

    for ticker in sorted(by_ticker_rows.keys()):
        t_rows = by_ticker_rows[ticker]
        market = markets.get(ticker)
        description = next((r["description"] for r in t_rows if r.get("description")), "") or ""
        current_price = max((float(r.get("current_price") or 0) for r in t_rows), default=0.0)
        if current_price <= 0 and market is not None:
            current_price = float(market.close_on_or_before(today) or 0.0)

        open_rows = [r for r in t_rows if float(r.get("quantity") or 0) > 1e-9]
        accounts_total = len(open_rows)
        accounts_reinvest_on = sum(1 for r in open_rows if (r.get("reinvest") or "").upper() == "Y")
        ticker_qty_total = sum(float(r.get("quantity") or 0) for r in open_rows)
        ticker_qty_drip_now = sum(
            float(r.get("quantity") or 0)
            for r in open_rows
            if (r.get("reinvest") or "").upper() == "Y"
        )
        ticker_est_total = sum(float(r.get("estim") or 0) for r in open_rows)
        ticker_est_drip = sum(
            float(r.get("estim") or 0)
            for r in open_rows
            if (r.get("reinvest") or "").upper() == "Y"
        )
        if ticker_est_total > 1e-9:
            current_reinvest_pct = round(100.0 * ticker_est_drip / ticker_est_total, 1)
        elif ticker_qty_total > 1e-9:
            current_reinvest_pct = round(100.0 * ticker_qty_drip_now / ticker_qty_total, 1)
        else:
            current_reinvest_pct = 0.0
        any_reinvest_now = ticker_qty_drip_now > 1e-9
        total_current_value += ticker_qty_total * current_price
        total_current_drip_value += ticker_qty_drip_now * current_price
        total_est_annual += ticker_est_total
        total_est_reinvested += ticker_est_drip

        # Per-period accumulator for this ticker across all accounts holding it.
        t_periods = {}
        # Include 1 prior period before cutoff_key if available for period-1 attribution
        pre_cutoff_date = cutoff_date - datetime.timedelta(days=120 if view != "yearly" else 370)
        ticker_net_drip_held = 0.0

        def _t_rec(k):
            tr = t_periods.get(k)
            if tr is None:
                tr = {
                    "payout_actual": 0.0,
                    "payout_recon": 0.0,
                    "income_from_drip": 0.0,
                    "reinvested_amt": 0.0,
                    "cash_amt": 0.0,
                    "drip_added": 0.0,
                    "pay_dates": defaultdict(lambda: [0.0, 0.0]),  # date -> [amt_sum, held_sum]
                }
                t_periods[k] = tr
            return tr

        for r in t_rows:
            pid = int(r["profile_id"])
            qty = float(r.get("quantity") or 0)
            pos_trades = trades_by_key.get((pid, ticker), [])
            pos_pays = payments_by_key.get((pid, ticker), [])
            if qty <= 1e-9 and not pos_pays and not any(t["drip"] for t in pos_trades):
                continue
            reinvest_flag = (r.get("reinvest") or "").upper() == "Y"
            pdate = _reinvest_valid_day(r.get("purchase_date"), today)
            idate = _reinvest_valid_day(r.get("import_date"), today)

            pos = Position(pid, ticker, qty, pos_trades, pos_pays, market)
            drip_buys = [t for t in pos.trades if t["drip"] and t["day"] <= today]
            paired = pair_payments(pos.payments, drip_buys)

            # Accounts without a transaction ledger rely on their reinvest flag
            if pid not in profiles_with_tx and reinvest_flag and market is not None:
                for ev in paired:
                    if ev["shares"] <= 0 and ev["amount"] > 0:
                        px = market.close_on_or_before(ev["day"])
                        if px and px > 0:
                            ev["reinvested"] = ev["amount"]
                            ev["shares"] = ev["amount"] / px
                            ev["price"] = px

            first_event_day = paired[0]["day"] if paired else None
            boundary_day = first_event_day if first_event_day is not None else (today + datetime.timedelta(days=1))
            target_end_shares = pos.quantity if first_event_day is None else pos.shares_before(first_event_day)

            # Determine earliest date this position was open for pre-record reconstruction
            if pos.trades and pos.shares_before(pos.trades[0]["day"]) <= 0.01:
                open_day = pos.trades[0]["day"]
            elif pdate is not None and (idate is None or pdate < idate or first_event_day is not None):
                open_day = pdate
            else:
                open_day = pre_cutoff_date

            drip_cum = 0.0

            # 1) Market reconstruction ONLY for positions-only accounts that have no
            # confirmed dividend_payments ledger (so accounts with payment history
            # match Dashboard Lifetime / YTD / Monthly income to the penny).
            opened_after_pre_cutoff = open_day > pre_cutoff_date
            recon_start = max(pre_cutoff_date, open_day)
            if (
                pid not in profiles_with_payments
                and qty > 1e-9
                and target_end_shares > 0.01
                and market is not None
                and market.distributions
                and recon_start < boundary_day
            ):
                seg_divs = []
                for d_day, d_amt in market.distributions:
                    after_open = (d_day > open_day) if opened_after_pre_cutoff else (d_day >= recon_start)
                    if after_open and recon_start <= d_day < boundary_day and d_day <= today and d_amt > 0:
                        px = market.close_on_or_before(d_day)
                        if px and px > 0:
                            seg_divs.append((d_day, float(d_amt), float(px)))
                if seg_divs:
                    trades_in_seg = [t for t in pos.trades if recon_start <= t["day"] < boundary_day]
                    if not trades_in_seg:
                        # Anchor to target_end_shares at boundary_day so current shares stay exact
                        in_window_divs = [(d, a, p) for (d, a, p) in seg_divs if d >= cutoff_date]
                        pre_window_divs = [(d, a, p) for (d, a, p) in seg_divs if d < cutoff_date]
                        growth_in_window = 1.0
                        if reinvest_flag:
                            for _, a, p in in_window_divs:
                                growth_in_window *= (1.0 + a / p)
                        shares_at_cutoff = target_end_shares / growth_in_window if growth_in_window > 0 else target_end_shares
                        # Emit 1 pre-cutoff period if available so first in-window period has attribution baseline
                        if pre_window_divs:
                            growth_pre = 1.0
                            if reinvest_flag:
                                for _, a, p in pre_window_divs:
                                    growth_pre *= (1.0 + a / p)
                            s_run = shares_at_cutoff / growth_pre if growth_pre > 0 else shares_at_cutoff
                            for d_day, d_amt, px in pre_window_divs:
                                pay_d = s_run * d_amt
                                new_sh = (pay_d / px) if reinvest_flag else 0.0
                                pk = _app._reinvest_period_key(pd.Timestamp(d_day), view)
                                tr = _t_rec(pk)
                                tr["payout_recon"] += pay_d
                                tr["pay_dates"][d_day][0] += pay_d
                                tr["pay_dates"][d_day][1] += s_run
                                s_run += new_sh
                        s_run = shares_at_cutoff
                        for d_day, d_amt, px in in_window_divs:
                            pay_d = s_run * d_amt
                            inc_drip_d = drip_cum * d_amt
                            new_sh = (pay_d / px) if reinvest_flag else 0.0
                            pk = _app._reinvest_period_key(pd.Timestamp(d_day), view)
                            tr = _t_rec(pk)
                            tr["payout_recon"] += pay_d
                            tr["income_from_drip"] += inc_drip_d
                            tr["reinvested_amt"] += pay_d if reinvest_flag else 0.0
                            tr["cash_amt"] += 0.0 if reinvest_flag else pay_d
                            tr["drip_added"] += new_sh
                            tr["pay_dates"][d_day][0] += pay_d
                            tr["pay_dates"][d_day][1] += s_run
                            if pk >= cutoff_key:
                                daily_events.append((d_day, pay_d, inc_drip_d))
                            s_run += new_sh
                            drip_cum += new_sh
                    else:
                        # Position has explicit non-DRIP trades but no recorded dividend_payments
                        for d_day, d_amt, px in seg_divs:
                            held_d = pos.shares_before(d_day)
                            if held_d <= 1e-9:
                                continue
                            pay_d = held_d * d_amt
                            pk = _app._reinvest_period_key(pd.Timestamp(d_day), view)
                            tr = _t_rec(pk)
                            tr["payout_recon"] += pay_d
                            if d_day >= cutoff_date:
                                inc_drip_d = min(drip_cum, held_d) * d_amt
                                new_sh = (pay_d / px) if reinvest_flag else 0.0
                                tr["income_from_drip"] += inc_drip_d
                                tr["reinvested_amt"] += pay_d if reinvest_flag else 0.0
                                tr["cash_amt"] += 0.0 if reinvest_flag else pay_d
                                tr["drip_added"] += new_sh
                                if pk >= cutoff_key:
                                    daily_events.append((d_day, pay_d, inc_drip_d))
                                drip_cum += new_sh
                            tr["pay_dates"][d_day][0] += pay_d
                            tr["pay_dates"][d_day][1] += held_d

            # 2) Chronological walk of actual recorded payments + trades
            if paired:
                timeline = []
                for ev in paired:
                    if ev["day"] < pre_cutoff_date or ev["day"] > today:
                        continue
                    entitle_day = ev.get("ex") or ev["day"]
                    timeline.append((entitle_day, 0, "entitle", ev))
                    timeline.append((ev["day"], 1, "pay", ev))
                for idx, trd in enumerate(pos.trades):
                    if cutoff_date <= trd["day"] <= today:
                        timeline.append((trd["day"], 2, "trade", idx))
                timeline.sort(key=lambda item: (item[0], item[1]))

                for day, _, kind, item in timeline:
                    if kind == "entitle":
                        held_ex = _reinvest_shares_entitled(pos, day)
                        item["_held_at_ex"] = held_ex
                        item["_drip_at_ex"] = min(drip_cum, held_ex) if day >= cutoff_date else 0.0
                        continue
                    if kind == "trade":
                        trd = pos.trades[item]
                        if trd["drip"]:
                            drip_cum += trd["shares"]
                        elif trd["signed"] < 0:
                            before, after = pos.shares_around(item)
                            ratio = min(1.0, after / before) if before > 0 else 0.0
                            drip_cum *= ratio
                        continue

                    ev = item
                    amt = float(ev["amount"] or 0)
                    if amt <= 0:
                        continue
                    held = ev.get("_held_at_ex") or pos.shares_before(ev["day"]) or pos.quantity
                    pk = _app._reinvest_period_key(pd.Timestamp(ev["day"]), view)
                    tr = _t_rec(pk)
                    tr["payout_actual"] += amt
                    if held > 1e-9:
                        tr["pay_dates"][ev["day"]][0] += amt
                        tr["pay_dates"][ev["day"]][1] += held

                    if pk >= cutoff_key:
                        r_amt = min(amt, float(ev.get("reinvested") or 0))
                        c_amt = max(0.0, amt - r_amt)
                        sh_added = float(ev.get("shares") or 0)
                        # If paired buy wasn't also in pos.trades (e.g. modeled on no-tx account), advance drip_cum
                        if pid not in profiles_with_tx and reinvest_flag and sh_added > 0:
                            drip_cum_for_pay = min(drip_cum, held)
                            drip_cum += sh_added
                        else:
                            drip_cum_for_pay = min(ev.get("_drip_at_ex", 0.0), held)
                        per_sh = (amt / held) if held > 1e-9 else 0.0
                        inc_drip = per_sh * drip_cum_for_pay
                        tr["income_from_drip"] += inc_drip
                        tr["reinvested_amt"] += r_amt
                        tr["cash_amt"] += c_amt
                        tr["drip_added"] += sh_added
                        daily_events.append((ev["day"], amt, inc_drip))

            ticker_net_drip_held += min(drip_cum, pos.quantity)

        # ── Aggregate this ticker's ordered periods & compute 4-way attribution ─
        if not t_periods:
            continue

        market_divs_by_period = defaultdict(list)
        if market is not None and market.distributions:
            for d_day, d_amt in market.distributions:
                if pre_cutoff_date <= d_day <= today and d_amt > 0:
                    market_divs_by_period[_app._reinvest_period_key(pd.Timestamp(d_day), view)].append(float(d_amt))

        t_labels = []
        t_payout = []
        t_drip = []
        t_dps = []
        t_pay_counts = []
        t_reinv_sum = 0.0
        t_cash_sum = 0.0
        t_extra_drip_sum = 0.0
        t_rate_impact = 0.0
        prev_state = None  # (s_nondrip, s_drip, dps)

        for key in sorted(t_periods.keys()):
            tr = t_periods[key]
            p_tot = tr["payout_actual"] + tr["payout_recon"]
            if p_tot <= 1e-9 and tr["drip_added"] <= 1e-9:
                continue

            # Effective per-share distribution paid in this period for this ticker
            pay_dates = tr["pay_dates"]
            dps_from_events = sum(
                (amt_d / held_d) for amt_d, held_d in pay_dates.values() if held_d > 1e-9
            )
            if single_ticker == ticker and market_divs_by_period.get(key) and tr["payout_actual"] <= 1e-9:
                dps_val = sum(market_divs_by_period[key])
                pay_cnt = len(market_divs_by_period[key])
            elif dps_from_events > 1e-9:
                dps_val = dps_from_events
                pay_cnt = len(pay_dates)
            elif market_divs_by_period.get(key):
                dps_val = sum(market_divs_by_period[key])
                pay_cnt = len(market_divs_by_period[key])
            else:
                # No per-share evidence for this period (no share count at the
                # payment, no market history). Carry the last known rate so the
                # change lands on shares; never divide the payout by a placeholder
                # share count, which turns a $50 payment into a $50/share "rate".
                dps_val = prev_state[2] if prev_state is not None else None
                pay_cnt = max(1, len(pay_dates))

            dps_known = dps_val is not None and dps_val > 1e-9
            inc_drip = min(p_tot, tr["income_from_drip"])
            if dps_known:
                s_eff = p_tot / dps_val
                s_drip = inc_drip / dps_val
                s_nondrip = max(0.0, s_eff - s_drip)

            if key < cutoff_key:
                prev_state = (s_nondrip, s_drip, dps_val) if dps_known else None
                continue

            bucket = _bucket(key)
            bucket["payout_actual"] += tr["payout_actual"]
            bucket["payout_recon"] += tr["payout_recon"]
            bucket["income_from_drip"] += inc_drip
            bucket["reinvested_amt"] += tr["reinvested_amt"]
            bucket["cash_amt"] += tr["cash_amt"]
            bucket["drip_added"] += tr["drip_added"]
            if tr["payout_actual"] > 1e-9:
                actual_any = True
            if tr["payout_recon"] > 1e-9:
                recon_any = True

            if prev_state is not None and dps_known:
                sn_prev, sd_prev, dps_prev = prev_state
                s_prev = sn_prev + sd_prev
                d_sd = s_drip - sd_prev
                d_sn = s_nondrip - sn_prev
                d_dps = dps_val - dps_prev
                sh_eff = d_sd * dps_prev
                tr_eff = d_sn * dps_prev
                rt_eff = d_dps * s_prev
                pr_eff = (d_sd + d_sn) * d_dps
                bucket["shares_eff"] += sh_eff
                bucket["trades_eff"] += tr_eff
                bucket["rate_eff"] += rt_eff
                bucket["price_eff"] += pr_eff
                t_rate_impact += rt_eff

            if dps_known:
                prev_state = (s_nondrip, s_drip, dps_val)
            t_labels.append(key)
            t_payout.append(round(p_tot, 2))
            t_drip.append(round(tr["drip_added"], 4))
            t_dps.append(round(dps_val, 6) if dps_known else None)
            t_pay_counts.append(int(pay_cnt))
            t_reinv_sum += tr["reinvested_amt"]
            t_cash_sum += tr["cash_amt"]
            t_extra_drip_sum += inc_drip

        if t_labels:
            ticker_total = round(sum(t_payout), 2)
            reinvested_payout_total += t_reinv_sum
            cash_payout_total += t_cash_sum
            t_drip_val = round(ticker_net_drip_held * current_price, 2)
            total_drip_shares_value += t_drip_val
            total_net_drip_shares += ticker_net_drip_held
            t_cov = t_reinv_sum + t_cash_sum
            t_reinv_pct = round(100.0 * t_reinv_sum / t_cov, 1) if t_cov > 1e-9 else (100.0 if any_reinvest_now else 0.0)
            is_open_holding = ticker_qty_total > 1e-9
            if is_open_holding and t_cash_sum > 0.01 and current_reinvest_pct < 99.9:
                drip_off.append({
                    "ticker": ticker,
                    "payout": round(t_cash_sum, 2),
                    "total_payout": ticker_total,
                    "current_reinvest_pct": current_reinvest_pct,
                })
            per_ticker.append({
                "ticker": ticker,
                "description": description[:40],
                "closed": not is_open_holding,
                "reinvest": any_reinvest_now,
                "accounts_total": accounts_total,
                "accounts_reinvest_on": accounts_reinvest_on,
                "current_reinvest_pct": current_reinvest_pct,
                "est_annual_income": round(ticker_est_total, 2),
                "reinvest_pct": t_reinv_pct,
                "labels": t_labels,
                "payout": t_payout,
                "drip_shares_added": t_drip,
                "dps": t_dps,
                "payment_counts": t_pay_counts,
                "total_payout": ticker_total,
                "reinvested_payout": round(t_reinv_sum, 2),
                "cash_payout": round(t_cash_sum, 2),
                "total_drip_shares": round(sum(t_drip), 4),
                "net_drip_shares_held": round(ticker_net_drip_held, 4),
                "drip_shares_value": t_drip_val,
                "extra_income_from_drip": round(t_extra_drip_sum, 2),
                "rate_impact": round(t_rate_impact, 2),
            })

    # ── Assemble aggregate series over the sorted union of period keys ────────
    labels = sorted(agg.keys())
    payout_actual = [round(agg[k]["payout_actual"], 2) for k in labels]
    payout_recon = [round(agg[k]["payout_recon"], 2) for k in labels]
    payout_hybrid = [
        round(agg[k]["payout_actual"] + agg[k]["payout_recon"], 2) for k in labels
    ]
    payout_source = [
        "mixed" if (agg[k]["payout_actual"] > 0.005 and agg[k]["payout_recon"] > 0.005)
        else ("actual" if agg[k]["payout_actual"] > 0.005 else "reconstructed")
        for k in labels
    ]
    partial_periods = [bool(is_current_partial and k == current_key) for k in labels]
    income_from_drip_series = [round(agg[k]["income_from_drip"], 2) for k in labels]
    payout_nodrip = [
        round(max(0.0, payout_hybrid[i] - income_from_drip_series[i]), 2)
        for i in range(len(labels))
    ]
    reinvested_series = [round(agg[k]["reinvested_amt"], 2) for k in labels]
    cash_series = [round(agg[k]["cash_amt"], 2) for k in labels]
    drip_added = [round(agg[k]["drip_added"], 4) for k in labels]

    drip_benefit_cumulative = []
    run_benefit = 0.0
    for v in income_from_drip_series:
        run_benefit += v
        drip_benefit_cumulative.append(round(run_benefit, 2))

    cumulative = []
    run = 0.0
    for v in drip_added:
        run += v
        cumulative.append(round(run, 4))

    decomp = {
        "shares": [round(agg[k]["shares_eff"], 2) for k in labels],
        "trades": [round(agg[k]["trades_eff"], 2) for k in labels],
        "rate": [round(agg[k]["rate_eff"], 2) for k in labels],
        "price": [round(agg[k]["price_eff"], 2) for k in labels],
    }

    # ── Summary & Dashboard-aligned forward / realized run-rates ──────────────
    total_payout = round(sum(payout_hybrid), 2)
    total_actual_payout = round(sum(payout_actual), 2)
    total_recon_payout = round(sum(payout_recon), 2)
    total_drip_shares = round(sum(drip_added), 4)
    sum_shares_eff = sum(decomp["shares"])
    sum_rate_eff = sum(decomp["rate"])
    sum_price_eff = sum(decomp["price"])
    gross_effect = abs(sum_shares_eff) + abs(sum_rate_eff) + abs(sum_price_eff)
    drip_pct_of_growth = round(100 * sum_shares_eff / gross_effect, 1) if gross_effect > 1e-9 else 0.0

    # Trailing 3 completed calendar months × 4 handles weekly (13×4=52),
    # monthly (3×4=12), and quarterly (1×4=4) payers simultaneously without
    # partial-month distortion on the 1st..30th of an unfinished month.
    cur_month_start = today.replace(day=1)
    last_full_month_end = cur_month_start - datetime.timedelta(days=1)

    def _shift_months(d, delta):
        ym = d.year * 12 + (d.month - 1) + delta
        return datetime.date(ym // 12, ym % 12 + 1, 1)

    m3_start = _shift_months(cur_month_start, -3)
    m12_start = _shift_months(cur_month_start, -12)
    earliest_ev_day = min((ev[0] for ev in daily_events), default=None)

    sum_3m = sum(amt for d, amt, _ in daily_events if m3_start <= d <= last_full_month_end)
    drip_3m = sum(drp for d, _, drp in daily_events if m3_start <= d <= last_full_month_end)
    sum_12m = sum(amt for d, amt, _ in daily_events if m12_start <= d <= last_full_month_end)
    drip_12m = sum(drp for d, _, drp in daily_events if m12_start <= d <= last_full_month_end)

    def _fmt_mo(d):
        return f"{MONTH_ABBR[d.month - 1]} '{str(d.year)[-2:]}"

    if earliest_ev_day is not None and earliest_ev_day <= m3_start and sum_3m > 0:
        realized_run_rate = round(sum_3m * 4.0, 2)
        current_drip_pace = round(drip_3m * 4.0, 2)
        realized_run_rate_basis = f"{_fmt_mo(m3_start)}–{_fmt_mo(last_full_month_end)} × 4"
    elif earliest_ev_day is not None and earliest_ev_day <= m12_start and sum_12m > 0:
        realized_run_rate = round(sum_12m, 2)
        current_drip_pace = round(drip_12m, 2)
        realized_run_rate_basis = f"{_fmt_mo(m12_start)}–{_fmt_mo(last_full_month_end)}"
    else:
        completed_idx = [i for i, p in enumerate(partial_periods) if not p]
        ref_idx = completed_idx[-1] if completed_idx else (len(payout_hybrid) - 1 if payout_hybrid else None)
        periods_per_year = {"weekly": 52, "monthly": 12, "yearly": 1}[view]
        if ref_idx is not None:
            realized_run_rate = round(payout_hybrid[ref_idx] * periods_per_year, 2)
            current_drip_pace = round(income_from_drip_series[ref_idx] * periods_per_year, 2)
            realized_run_rate_basis = f"{labels[ref_idx]} × {periods_per_year}"
        else:
            realized_run_rate = 0.0
            current_drip_pace = 0.0
            realized_run_rate_basis = "no completed periods"

    current_drip_share_pct = round(100.0 * current_drip_pace / realized_run_rate, 1) if realized_run_rate > 1e-9 else 0.0

    # Match Dashboard's forward Est. Annual Income when open holdings have forward estimates
    est_annual_income = round(total_est_annual, 2)
    est_monthly_income = round(total_est_annual / 12.0, 2)
    est_annual_reinvested = round(total_est_reinvested, 2)
    est_annual_cash = round(max(0.0, total_est_annual - total_est_reinvested), 2)
    if est_annual_income > 0:
        run_rate = est_annual_income
        run_rate_basis = "current holdings forward estimate (matches Dashboard)"
    else:
        run_rate = realized_run_rate
        run_rate_basis = realized_run_rate_basis

    # Extra income generated by reinvesting (exact distributions paid on DRIP shares)
    extra_income_from_drip = round(sum(income_from_drip_series), 2)
    total_nodrip = round(max(0.0, total_payout - extra_income_from_drip), 2)
    extra_income_pct = round(100.0 * extra_income_from_drip / total_nodrip, 1) if total_nodrip > 1e-9 else 0.0

    # Reinvestment coverage over the window + current setting coverage (matches Dashboard Est. % Reinvested)
    coverage_total = reinvested_payout_total + cash_payout_total
    pct_reinvested = round(100 * reinvested_payout_total / coverage_total, 1) if coverage_total > 1e-9 else 0.0
    if total_est_annual > 1e-9:
        current_reinvest_pct_scope = round(100.0 * total_est_reinvested / total_est_annual, 1)
    elif total_current_value > 1e-9:
        current_reinvest_pct_scope = round(100.0 * total_current_drip_value / total_current_value, 1)
    else:
        current_reinvest_pct_scope = 0.0
    drip_off.sort(key=lambda d: d["payout"], reverse=True)

    rate_sorted = sorted((t for t in per_ticker if abs(t.get("rate_impact", 0)) > 0.005),
                         key=lambda t: t["rate_impact"])
    rate_cuts = [{"ticker": t["ticker"], "rate_impact": t["rate_impact"]}
                 for t in rate_sorted[:3] if t["rate_impact"] < 0]
    rate_raises = [{"ticker": t["ticker"], "rate_impact": t["rate_impact"]}
                   for t in reversed(rate_sorted[-3:]) if t["rate_impact"] > 0]

    per_ticker.sort(key=lambda t: t["total_payout"], reverse=True)
    if not single_ticker:
        per_ticker = per_ticker[:15]

    return jsonify({
        "view": view,
        "months_back": months_back,
        "single_ticker": single_ticker,
        "categories": categories,
        "series": {
            "labels": labels,
            "payout": payout_hybrid,
            "payout_actual": payout_actual,
            "payout_reconstructed": payout_recon,
            "payout_source": payout_source,
            "partial_periods": partial_periods,
            "payout_nodrip": payout_nodrip,
            "income_from_drip": income_from_drip_series,
            "reinvested_amount": reinvested_series,
            "cash_amount": cash_series,
            "drip_benefit_cumulative": drip_benefit_cumulative,
            "drip_shares_added": drip_added,
            "drip_shares_cumulative": cumulative,
            "decomp": decomp,
        },
        "per_ticker": per_ticker,
        "rate_raises": rate_raises,
        "rate_cuts": rate_cuts,
        "summary": {
            "total_payout": total_payout,
            "total_actual_payout": total_actual_payout,
            "total_reconstructed_payout": total_recon_payout,
            "total_drip_shares": total_drip_shares,
            "net_drip_shares_held": round(total_net_drip_shares, 4),
            "drip_shares_value": round(total_drip_shares_value, 2),
            "drip_pct_of_growth": drip_pct_of_growth,
            "run_rate": run_rate,
            "run_rate_basis": run_rate_basis,
            "est_annual_income": est_annual_income,
            "est_monthly_income": est_monthly_income,
            "est_annual_reinvested": est_annual_reinvested,
            "est_annual_cash": est_annual_cash,
            "realized_run_rate": realized_run_rate,
            "realized_run_rate_basis": realized_run_rate_basis,
            "current_drip_pace": current_drip_pace,
            "current_drip_share_pct": current_drip_share_pct,
            "has_actual": actual_any,
            "has_reconstructed": recon_any,
            "has_partial_last": bool(partial_periods and partial_periods[-1]),
            "covers_all_records": covers_all_records,
            "extra_income_from_drip": extra_income_from_drip,
            "extra_income_pct": extra_income_pct,
            "total_nodrip": total_nodrip,
            "pct_reinvested": pct_reinvested,
            "current_reinvest_pct": current_reinvest_pct_scope,
            "reinvested_payout": round(reinvested_payout_total, 2),
            "cash_payout": round(cash_payout_total, 2),
            "drip_off": drip_off[:8],
        },
    })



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
