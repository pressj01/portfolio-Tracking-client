"""Dividend calendar data: holdings for a view, events, pay dates and money-market yields

Moved out of backend/app.py by scripts/split_app_routes.py --helpers (see
docs/backend-routes.md). app.py re-exports every name here. Names app.py
owns, and the names here that app.py, route modules or tests also use, are
read as ``_app.<name>`` when the code runs, so a test patch on the app module
reaches every caller, including the ones in this module.
"""

import datetime

_app = None  # the app module (app.py), set by bind


def _is_money_market_holding(row):
    """True for cash-like funds that pay monthly but have no stock ex-div date.

    FZDXX and the other *XX money-market funds are quoteType MONEYMARKET on
    Yahoo: empty dividend history, empty calendar, no exDividendDate. The
    calendar used to drop them at the missing-date check.
    """
    classification = str(
        _app._row_field(row, "classification_type", "classification", "quote_type") or ""
    ).strip().upper()
    if classification == "MONEYMARKET":
        return True
    description = str(_app._row_field(row, "description") or "").lower()
    if any(marker in description for marker in _app._MONEY_MARKET_NAME_MARKERS):
        return True
    ticker = str(_app._row_field(row, "ticker") or "").strip().upper()
    return bool(_app._MONEY_MARKET_TICKER_RE.fullmatch(ticker))


def _money_market_sec_yield(ticker):
    """7-day / SEC yield as a decimal, or None. Cached; never required."""
    ticker = str(ticker or "").strip().upper()
    if not ticker:
        return None
    cached = _app._cache_get(_app._MONEY_MARKET_YIELD_CACHE, ticker, _app._MONEY_MARKET_YIELD_TTL_SEC)
    if cached is False:
        return None
    if cached is not None:
        return cached
    try:
        import yfinance as yf
        info = _app._yf_ticker(ticker).info or {}
        raw = info.get("yield") or info.get("sevenDayYield") or info.get("trailingAnnualDividendYield")
        yield_pct = float(raw) if raw not in (None, "") else None
        if yield_pct is not None and yield_pct > 1:
            yield_pct = yield_pct / 100.0
        if yield_pct is None or yield_pct <= 0 or yield_pct > 0.25:
            _app._cache_set(_app._MONEY_MARKET_YIELD_CACHE, ticker, False)
            return None
        _app._cache_set(_app._MONEY_MARKET_YIELD_CACHE, ticker, yield_pct)
        return yield_pct
    except Exception:
        _app._cache_set(_app._MONEY_MARKET_YIELD_CACHE, ticker, False)
        return None


# Yahoo's next pay date for a fund changes at most once a payment cycle, yet
# every calendar rebuild (each restart, and each price refresh, which clears the
# calendar cache) asked Yahoo for every holding's date again, one at a time:
# about 12 seconds for 60 holdings. Each answer, including "no date", is kept in
# the database for 12 hours, so a restart is not a cold start.
_YF_PAY_DATE_KIND = "div_pay_date"
_YF_PAY_DATE_TTL_SEC = 12 * 60 * 60


def _calendar_pay_date(cal):
    """The usable "Dividend Date" in a yfinance calendar, or None."""
    try:
        if not cal or not isinstance(cal, dict):
            return None
        d = cal.get("Dividend Date")
        if d is None:
            return None
        if hasattr(d, "date"):
            d = d.date()
        elif isinstance(d, str):
            d = datetime.datetime.strptime(d[:10], "%Y-%m-%d").date()
        if not isinstance(d, datetime.date):
            return None
        if d < datetime.date.today() - datetime.timedelta(days=548):
            return None
        return d
    except Exception:
        return None


def _yf_div_pay_date(ticker):
    """Fetch next dividend pay date from yfinance. Returns date or None.

    A failed request (a throttle, a network error) is not stored, so the next
    calendar build asks again.
    """
    try:
        cal = _app.yahoo_gateway.call(lambda: _app._yf_ticker(ticker).calendar, fail_fast=True)
    except Exception:
        return None
    d = _calendar_pay_date(cal)
    _app.yahoo_gateway.remember(_YF_PAY_DATE_KIND, ticker, {"date": d.isoformat() if d else None})
    return d


def _yf_div_pay_dates(tickers):
    """Yahoo's next pay date for each ticker that has one, as {ticker: date}.

    Answers stored in the last 12 hours are reused; the rest are fetched
    8 at a time instead of one after another.
    """
    found, missing = {}, []
    for ticker in dict.fromkeys(tickers):
        stored = _app.yahoo_gateway.recall(_YF_PAY_DATE_KIND, ticker, max_age_sec=_YF_PAY_DATE_TTL_SEC)
        if isinstance(stored, dict) and "date" in stored:
            try:
                if stored["date"]:
                    found[ticker] = datetime.date.fromisoformat(stored["date"])
                continue
            except (TypeError, ValueError):
                pass
        missing.append(ticker)
    if missing:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(8, len(missing))) as pool:
            for ticker, d in zip(missing, pool.map(_app._yf_div_pay_date, missing)):
                if d:
                    found[ticker] = d
        _app.yahoo_gateway.flush_persisted()
    return found


def _dividend_calendar_holdings_for_view(conn, is_aggregate, profile_ids, *, cash_only=False, drip_only=False):
    """Return current holdings and actual payment history for the active view.

    The holding universe and the transaction history intentionally share the
    same read scope.  A single account therefore never inherits another
    account's tickers or dates, while an aggregate combines only its configured
    members.  Owner reads its linked source accounts once, matching the other
    portfolio roll-up screens and avoiding duplicated Owner snapshot rows.
    """
    from datetime import date, timedelta

    read_ids = _app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
    ids = list(dict.fromkeys(int(pid) for pid in (read_ids or []) if pid is not None))
    if not ids:
        return []

    placeholders = ",".join("?" * len(ids))
    # Filter before grouping so a ticker can pay cash in one account and
    # reinvest in another. The normal Dividend Calendar includes both.
    if cash_only and drip_only:
        raise ValueError("Choose either cash or reinvested payments")
    cash_filter = "AND COALESCE(UPPER(TRIM(reinvest)), 'N') <> 'Y'" if cash_only else ""
    if drip_only:
        cash_filter = "AND UPPER(TRIM(reinvest)) = 'Y'"
    rows = conn.execute(
        f"""SELECT profile_id, ticker, description, ex_div_date, div_pay_date,
                   div, div_frequency, div_frequency_locked, div_manual_until,
                   div_dates_manual_until, quantity, current_price, current_value,
                   estim_payment_per_year, approx_monthly_income, import_date,
                   purchase_date
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND COALESCE(quantity, 0) > 0
              {cash_filter}
            ORDER BY ticker,
                     CASE WHEN import_date IS NULL OR import_date = '' THEN 1 ELSE 0 END,
                     import_date DESC""",
        ids,
    ).fetchall()
    # Who held what before an ex-date decides which distributions each account
    # is actually paid, so carry the recent ledger alongside the quantities.
    try:
        share_flows = _app._share_flows_since(
            conn, ids,
            date.today() - timedelta(days=_app.DIVIDEND_ENTITLEMENT_LOOKBACK_DAYS),
        )
    except Exception:
        share_flows = {}

    def num(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    def payments_per_year(freq):
        return {
            "52": 52, "W": 52, "M": 12, "Q": 4,
            "SA": 2, "S": 2, "A": 1,
        }.get(str(freq or "").strip().upper(), 12)

    freq_colors = {
        "M": "#00c9a7", "52": "#FFD700", "W": "#FFD700",
        "Q": "#7ecfff", "SA": "#f0a0ff", "S": "#f0a0ff", "A": "#f0a0ff",
    }
    by_ticker = {}
    for row in rows:
        ticker = str(row["ticker"] or "").strip().upper()
        if not ticker:
            continue
        quantity = max(0.0, num(row["quantity"]))
        price = max(0.0, num(row["current_price"]))
        value = max(0.0, num(row["current_value"])) or quantity * price
        annual_income = max(0.0, num(row["estim_payment_per_year"]))
        if annual_income <= 0:
            annual_income = max(0.0, num(row["approx_monthly_income"])) * 12
        freq = str(row["div_frequency"] or "").strip().upper()
        distribution = max(0.0, num(row["div"]))
        payment_income = distribution * quantity
        if payment_income <= 0 and annual_income > 0:
            payment_income = annual_income / payments_per_year(freq)

        holding = by_ticker.setdefault(ticker, {
            "ticker": ticker,
            "description": "",
            "date": None,
            "pay_date": None,
            "amount": None,
            "freq": "",
            "div_frequency_locked": False,
            "div_manual_until": None,
            "div_dates_manual_until": None,
            "quantity": 0.0,
            "current_value": 0.0,
            "annual_income": 0.0,
            "payment_income": 0.0,
            "profile_count": 0,
            "entitlement_lots": [],
            "_profile_ids": set(),
            "_distribution_value": 0.0,
            "_distribution_quantity": 0.0,
        })
        purchased_on = _app._date_from_value(row["purchase_date"])
        holding["entitlement_lots"].append({
            "profile_id": int(row["profile_id"]),
            "quantity": quantity,
            "payment_income": round(payment_income, 6),
            "purchase_date": purchased_on.isoformat() if purchased_on else None,
            "flows": share_flows.get((int(row["profile_id"]), ticker), []),
        })
        holding["quantity"] += quantity
        holding["current_value"] += value
        holding["annual_income"] += annual_income
        holding["payment_income"] += payment_income
        holding["_profile_ids"].add(int(row["profile_id"]))
        if distribution > 0 and quantity > 0:
            holding["_distribution_value"] += distribution * quantity
            holding["_distribution_quantity"] += quantity

        description = str(row["description"] or "").strip()
        if len(description) > len(holding["description"]):
            holding["description"] = description
        if not holding["date"] and _app._parse_timestamp_value(row["ex_div_date"]) is not None:
            holding["date"] = _app._parse_timestamp_value(row["ex_div_date"]).date().isoformat()
        # The pins describe the security, not one account's lot, and
        # update_holding copies them to every profile holding the ticker. Taking
        # them off whichever row supplied the ex-div date dropped them whenever
        # no row carried one — and the issuer feed still dates that event, so the
        # calendar went on to rebuild the very cadence just overruled by hand.
        if row["div_frequency_locked"]:
            holding["div_frequency_locked"] = True
        for pin_field in ("div_manual_until", "div_dates_manual_until"):
            pin_value = row[pin_field]
            # Stored ISO, so the later expiry sorts last. Keep it: an override
            # still running in one account is still running for the security.
            if pin_value and (
                holding[pin_field] is None or str(pin_value) > str(holding[pin_field])
            ):
                holding[pin_field] = pin_value
        if not holding["pay_date"] and _app._parse_timestamp_value(row["div_pay_date"]) is not None:
            holding["pay_date"] = _app._parse_timestamp_value(row["div_pay_date"]).date().isoformat()
        if not holding["freq"] and freq:
            holding["freq"] = freq

    holdings = []
    for holding in by_ticker.values():
        distribution_qty = holding.pop("_distribution_quantity")
        distribution_value = holding.pop("_distribution_value")
        holding["amount"] = round(distribution_value / distribution_qty, 6) if distribution_qty > 0 else None
        holding["profile_count"] = len(holding.pop("_profile_ids"))
        holding["quantity"] = round(holding["quantity"], 6)
        holding["current_value"] = round(holding["current_value"], 2)
        holding["annual_income"] = round(holding["annual_income"], 2)
        holding["payment_income"] = round(holding["payment_income"], 2)
        holding["current_price"] = (
            round(holding["current_value"] / holding["quantity"], 4)
            if holding["quantity"] > 0 and holding["current_value"] > 0
            else None
        )
        if _app._is_money_market_holding(holding) and not holding.get("div_frequency_locked"):
            # Daily-accrual funds have no issuer cadence. Refresh sometimes
            # stores SA/A from an empty Yahoo history; that is not the cash
            # schedule, and it also blocked the Month tab from projecting.
            holding["freq"] = "M"
        holding["color"] = freq_colors.get(holding["freq"], "#8899aa")
        holding["payment_history"] = []
        holdings.append(holding)

    # Transaction files contain historical pay dates, not future dates.  Keep
    # only actual imported ledger rows and use them solely as schedule anchors.
    tickers = [holding["ticker"] for holding in holdings]
    if tickers:
        ticker_placeholders = ",".join("?" * len(tickers))
        history_start = (date.today() - timedelta(days=730)).isoformat()
        history_rows = conn.execute(
            f"""SELECT UPPER(TRIM(ticker)) AS ticker, payment_date, SUM(amount) AS amount
                FROM dividend_payments
                WHERE profile_id IN ({placeholders})
                  AND UPPER(TRIM(ticker)) IN ({ticker_placeholders})
                  AND payment_date >= ?
                  AND payment_date <= ?
                  AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
                  AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
                GROUP BY UPPER(TRIM(ticker)), payment_date
                ORDER BY ticker, payment_date""",
            [*ids, *tickers, history_start, date.today().isoformat()],
        ).fetchall()
        history_by_ticker = {}
        last_payment_cash = {}
        payment_cash_by_ticker_date = {}
        for row in history_rows:
            parsed = _app._parse_timestamp_value(row["payment_date"])
            if parsed is not None:
                pay_iso = parsed.date().isoformat()
                history_by_ticker.setdefault(row["ticker"], []).append(pay_iso)
                try:
                    cash = float(row["amount"] or 0)
                except (TypeError, ValueError):
                    cash = 0.0
                if cash > 0:
                    last_payment_cash[row["ticker"]] = cash
                    payment_cash_by_ticker_date.setdefault(row["ticker"], {})[pay_iso] = round(cash, 2)
        # Per-account cash and import reach let a paid date combine recorded
        # cash with estimates for member accounts not imported that far yet.
        account_rows = conn.execute(
            f"""SELECT UPPER(TRIM(ticker)) AS ticker, profile_id, payment_date,
                       SUM(amount) AS amount
                FROM dividend_payments
                WHERE profile_id IN ({placeholders})
                  AND UPPER(TRIM(ticker)) IN ({ticker_placeholders})
                  AND payment_date >= ?
                  AND payment_date <= ?
                  AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
                  AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
                GROUP BY UPPER(TRIM(ticker)), profile_id, payment_date""",
            [*ids, *tickers, history_start, date.today().isoformat()],
        ).fetchall()
        cash_by_account = {}
        for row in account_rows:
            parsed = _app._parse_timestamp_value(row["payment_date"])
            try:
                cash = float(row["amount"] or 0)
            except (TypeError, ValueError):
                cash = 0.0
            if parsed is None or cash <= 0:
                continue
            day = cash_by_account.setdefault(row["ticker"], {}).setdefault(
                parsed.date().isoformat(), {}
            )
            pid = str(int(row["profile_id"]))
            day[pid] = round(day.get(pid, 0.0) + cash, 2)
        imported_through = {}
        reach_rows = conn.execute(
            f"""SELECT profile_id, MAX(payment_date) AS last_payment,
                       MAX(coverage_end_date) AS coverage_end
                FROM dividend_payments
                WHERE profile_id IN ({placeholders})
                  AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
                  AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
                GROUP BY profile_id""",
            ids,
        ).fetchall()
        for row in reach_rows:
            reached = [
                parsed.date() for parsed in (
                    _app._parse_timestamp_value(row["last_payment"]),
                    _app._parse_timestamp_value(row["coverage_end"]),
                ) if parsed is not None
            ]
            if reached:
                imported_through[int(row["profile_id"])] = min(
                    max(reached), date.today()
                ).isoformat()
        for holding in holdings:
            holding["payment_history"] = history_by_ticker.get(holding["ticker"], [])
            holding["payment_cash_by_date"] = payment_cash_by_ticker_date.get(holding["ticker"], {})
            holding["payment_cash_by_account"] = cash_by_account.get(holding["ticker"], {})
            for lot in holding.get("entitlement_lots") or []:
                lot["imported_through"] = imported_through.get(lot.get("profile_id"))
            amt = holding.get("amount")
            if (amt is None or amt <= 0) and holding["quantity"] > 0:
                cash = last_payment_cash.get(holding["ticker"])
                if cash:
                    holding["amount"] = round(cash / holding["quantity"], 6)
                    if not holding.get("payment_income"):
                        holding["payment_income"] = round(cash, 2)
                    if not holding.get("annual_income"):
                        payments = {
                            "52": 52, "W": 52, "M": 12, "Q": 4, "SA": 2, "S": 2, "A": 1,
                        }.get(str(holding.get("freq") or "").strip().upper(), 12)
                        holding["annual_income"] = round(cash * payments, 2)

    holdings.sort(key=lambda row: row["ticker"])
    return holdings


def _dividend_optimization_current_month(
    conn, holdings, events, is_aggregate, profile_ids, today=None
):
    """Blend recorded cash with the selected view's remaining month schedule.

    Optimization used to treat the current month exactly like a future month,
    so its annual-income rescaling could show less than the cash already paid.
    Recorded broker payments are authoritative through today. Only payments
    after that boundary are estimated from the current account's holdings.
    """
    today = today or datetime.date.today()
    month_key = today.strftime("%Y-%m")
    month_start = today.replace(day=1)
    read_ids = _app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
    read_ids = list(dict.fromkeys(int(pid) for pid in read_ids))
    if not read_ids:
        return {
            "month": month_key,
            "recorded_income": 0.0,
            "remaining_scheduled_income": 0.0,
            "total_income": 0.0,
            "recorded_rows": 0,
            "remaining_rows": 0,
            "recorded_source": "none",
        }

    placeholders = ",".join("?" * len(read_ids))
    actual_rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, payment_date,
                   SUM(COALESCE(amount, 0)) AS amount
            FROM dividend_payments
            WHERE profile_id IN ({placeholders})
              AND payment_date >= ? AND payment_date <= ?
              AND LOWER(COALESCE(source, '')) NOT IN
                  ('refresh_estimate', 'projection', 'estimate', 'estimated')
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
            GROUP BY profile_id, UPPER(TRIM(ticker)), payment_date
            ORDER BY payment_date, ticker""",
        [*read_ids, month_start.isoformat(), today.isoformat()],
    ).fetchall()

    recorded_income = sum(float(row["amount"] or 0) for row in actual_rows)
    ticker_income = {}
    for row in actual_rows:
        ticker = str(row["ticker"] or "").strip().upper()
        if ticker:
            ticker_income[ticker] = ticker_income.get(ticker, 0.0) + float(row["amount"] or 0)
    ticker_income_complete = True
    actual_keys = {
        (str(row["ticker"] or "").strip().upper(), str(row["payment_date"] or "")[:10])
        for row in actual_rows
    }
    actual_profile_ids = {int(row["profile_id"]) for row in actual_rows}
    recorded_source = "dividend_payments" if actual_rows else "none"

    # Some older/import-only profiles store received cash solely as one monthly
    # total. Use that value only for members without exact payment rows, so an
    # aggregate can combine both ledger styles without double-counting.
    fallback_ids = [pid for pid in read_ids if pid not in actual_profile_ids]
    if fallback_ids:
        fallback_placeholders = ",".join("?" * len(fallback_ids))
        payout_rows = conn.execute(
            f"""SELECT profile_id, amount
                FROM monthly_payouts
                WHERE profile_id IN ({fallback_placeholders})
                  AND year = ? AND month = ?""",
            [*fallback_ids, today.year, today.month],
        ).fetchall()
        if payout_rows:
            recorded_income += sum(float(row["amount"] or 0) for row in payout_rows)
            recorded_source = "mixed" if actual_rows else "monthly_payouts"
            # Monthly payout totals have no ticker attribution.
            ticker_income_complete = False
            payout_profile_ids = {int(row["profile_id"]) for row in payout_rows}
            fallback_ids = [pid for pid in fallback_ids if pid not in payout_profile_ids]

    # Refresh stores month-to-date distribution history on each holding. It is
    # less precise than imported broker cash, but it is still an actual-to-date
    # source and prevents an account without transaction imports from showing a
    # current-month projection below what its holdings have already paid.
    if fallback_ids:
        fallback_placeholders = ",".join("?" * len(fallback_ids))
        holding_actual_rows = conn.execute(
            f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker,
                       SUM(COALESCE(current_month_income, 0)) AS amount
                FROM all_account_info
                WHERE profile_id IN ({fallback_placeholders})
                  AND COALESCE(quantity, 0) > 0
                  AND current_month_income IS NOT NULL
                GROUP BY profile_id, UPPER(TRIM(ticker))""",
            fallback_ids,
        ).fetchall()
        if holding_actual_rows:
            recorded_income += sum(
                float(row["amount"] or 0) for row in holding_actual_rows
            )
            for row in holding_actual_rows:
                ticker = str(row["ticker"] or "").strip().upper()
                if ticker:
                    ticker_income[ticker] = ticker_income.get(ticker, 0.0) + float(row["amount"] or 0)
            recorded_source = (
                "mixed" if recorded_source != "none" else "holding_actuals"
            )

    scheduled_rows = _app._project_dividend_payments_for_month(
        holdings, events, month_key
    )
    remaining = []
    for row in scheduled_rows:
        pay_date = str(row.get("calendar_pay_date") or "")[:10]
        ticker = str(row.get("ticker") or "").strip().upper()
        if pay_date > today.isoformat() or (
            pay_date == today.isoformat() and (ticker, pay_date) not in actual_keys
        ):
            remaining.append(row)

    remaining_income = sum(_app._dividend_payment_value(row) for row in remaining)
    for row in remaining:
        ticker = str(row.get("ticker") or "").strip().upper()
        if ticker:
            ticker_income[ticker] = ticker_income.get(ticker, 0.0) + _app._dividend_payment_value(row)
    return {
        "month": month_key,
        "recorded_income": round(recorded_income, 2),
        "remaining_scheduled_income": round(remaining_income, 2),
        "total_income": round(recorded_income + remaining_income, 2),
        "recorded_rows": len(actual_rows),
        "remaining_rows": len(remaining),
        "recorded_source": recorded_source,
        "ticker_income": {
            ticker: round(amount, 2)
            for ticker, amount in sorted(ticker_income.items())
        },
        "ticker_income_complete": ticker_income_complete,
    }


def _apply_payment_history_to_calendar_events(holdings, events):
    """Resolve each current calendar event through the shared Month pipeline."""
    if not events:
        return []
    payments_by_month = {}
    for event in events:
        pay_ts = _app._parse_timestamp_value(event.get("pay_date"))
        if pay_ts is None:
            continue
        month_key = pay_ts.strftime("%Y-%m")
        if month_key not in payments_by_month:
            payments_by_month[month_key] = _app._project_dividend_payments_for_month(
                holdings, events, month_key
            )

    resolved = []
    for original in events:
        event = dict(original)
        raw_pay_ts = _app._parse_timestamp_value(event.get("pay_date"))
        if raw_pay_ts is None or event.get("pay_estimated") is False:
            resolved.append(event)
            continue
        raw_pay_date = raw_pay_ts.date()
        ex_ts = _app._parse_timestamp_value(event.get("date"))
        ex_date = ex_ts.date() if ex_ts is not None else None
        month_key = raw_pay_ts.strftime("%Y-%m")
        candidates = [
            payment for payment in payments_by_month.get(month_key, [])
            if payment.get("ticker") == event.get("ticker")
        ]
        if ex_date is not None:
            candidates = [
                payment for payment in candidates
                if datetime.date.fromisoformat(payment["calendar_pay_date"]) >= ex_date
            ]
        if not candidates:
            resolved.append(event)
            continue
        payment = min(
            candidates,
            key=lambda item: abs(
                (datetime.date.fromisoformat(item["calendar_pay_date"]) - raw_pay_date).days
            ),
        )
        pay_date = datetime.date.fromisoformat(payment["calendar_pay_date"])
        event.update({
            "pay_date": pay_date.isoformat(),
            "pay_month": pay_date.strftime("%b"),
            "pay_day": str(pay_date.day),
            "pay_estimated": bool(payment.get("calendar_estimated", True)),
            "pay_source": payment.get("calendar_source", "projected"),
        })
        resolved.append(event)
    return resolved


def _cached_dividend_calendar_events(holdings, is_aggregate, profile_ids):
    """Return cached calendar events without initiating provider lookups."""
    _, cache_key = _app._dividend_calendar_frame_and_cache_key(
        holdings, is_aggregate, profile_ids,
    )
    if cache_key is None:
        return []
    return _app._cache_get(_app._DIVIDEND_CALENDAR_CACHE, cache_key)


def _build_cal_events(holdings=None, is_aggregate=None, profile_ids=None):
    """Serialize cache misses so concurrent screens share one provider lookup."""
    with _app._DIVIDEND_CALENDAR_BUILD_LOCK:
        return _app._build_cal_events_locked(holdings, is_aggregate, profile_ids)


def _canonical_upcoming_dividends(today=None):
    """Build Dashboard events from the same resolved schedule as the calendar."""
    is_aggregate, profile_ids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        holdings = _app._dividend_calendar_holdings_for_view(
            conn, is_aggregate, profile_ids
        )
    finally:
        conn.close()
    calendar_events = _app._build_cal_events(holdings, is_aggregate, profile_ids)
    if not calendar_events:
        return []

    today = today or datetime.date.today()
    week_end = today + datetime.timedelta(days=7)
    cache_key = (
        "aggregate" if is_aggregate else "profile",
        tuple(profile_ids),
        today.isoformat(),
        _app._rows_signature(
            calendar_events,
            ("ticker", "date", "pay_date", "amount", "quantity", "pay_estimated"),
        ),
    )
    cached = _app._cache_get(_app._UPCOMING_DIVIDENDS_CACHE, cache_key)
    if cached is not None:
        return cached

    frequency_labels = {
        "W": "Weekly", "52": "Weekly", "M": "Monthly", "Q": "Quarterly",
        "SA": "Semi-Annual", "S": "Semi-Annual", "A": "Annual",
    }
    events = []
    for event in calendar_events:
        ex_ts = _app._parse_timestamp_value(event.get("date"))
        pay_ts = _app._parse_timestamp_value(event.get("pay_date"))
        if ex_ts is None or pay_ts is None:
            continue
        ex_date = ex_ts.date()
        pay_date = pay_ts.date()
        # Show approaching ex-dates and already-earned distributions that are
        # still waiting for their resolved pay date.
        if ex_date > week_end or pay_date < today:
            continue
        frequency = str(event.get("freq") or "").strip().upper()
        events.append({
            "ticker": event.get("ticker"),
            "description": event.get("description"),
            "ex_date": ex_date.isoformat(),
            "ex_weekday": ex_date.strftime("%a"),
            "pay_date": pay_date.isoformat(),
            "pay_weekday": pay_date.strftime("%a"),
            "pay_estimated": bool(event.get("pay_estimated", True)),
            "pay_source": event.get("pay_source"),
            "amount": event.get("amount") or 0,
            "est_payment": round(_app._dividend_payment_value(event), 2),
            "frequency": frequency,
            "freq_label": (
                event.get("distribution_type")
                or frequency_labels.get(frequency, frequency.title())
            ),
            "color": event.get("color") or "#7ecfff",
        })

    events.sort(key=lambda event: (event["ex_date"], event["ticker"]))
    _app._cache_set(_app._UPCOMING_DIVIDENDS_CACHE, cache_key, events)
    return events


def _apply_resolved_pay_dates(rows, events, output_format="%m/%d/%y"):
    """Overlay calendar dividend dates and amounts on API rows without mutating storage."""
    event_by_ticker = {
        str(event.get("ticker") or "").strip().upper(): event
        for event in events or []
    }
    for row in rows or []:
        ticker = str(row.get("ticker") or "").strip().upper()
        event = event_by_ticker.get(ticker)
        if not event:
            continue
        pay_ts = _app._parse_timestamp_value(event.get("pay_date"))
        if pay_ts is not None:
            row["stored_div_pay_date"] = row.get("div_pay_date")
            row["div_pay_date"] = pay_ts.strftime(output_format)
            row["div_pay_date_estimated"] = bool(event.get("pay_estimated", True))
            row["div_pay_date_source"] = event.get("pay_source") or (
                "confirmed" if event.get("pay_estimated") is False else "schedule"
            )
        ex_fmt = _app._format_holding_date(event.get("date"), output_format)
        if ex_fmt:
            row["ex_div_date"] = ex_fmt
        try:
            amount = float(event.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if amount > 0 and not (row.get("div") and float(row.get("div") or 0) > 0):
            row["div"] = amount
        try:
            annual = float(event.get("annual_income") or 0)
        except (TypeError, ValueError):
            annual = 0.0
        if annual > 0 and not (row.get("estim_payment_per_year") and float(row.get("estim_payment_per_year") or 0) > 0):
            row["estim_payment_per_year"] = annual
            cv = float(row.get("current_value") or 0)
            pv = float(row.get("purchase_value") or 0)
            if cv > 0:
                row["current_annual_yield"] = annual / cv
            if pv > 0:
                row["annual_yield_on_cost"] = annual / pv
            row["approx_monthly_income"] = annual / 12.0
    return rows


def _persist_calendar_dividend_metadata(events):
    """Write issuer/calendar dividend metadata onto holdings that are still blank."""
    if not events:
        return
    conn = _app.get_connection()
    try:
        for event in events:
            ticker = str(event.get("ticker") or "").strip().upper()
            if not ticker or event.get("entitlement_rolled"):
                continue
            ex_fmt = _app._format_holding_date(event.get("date"))
            pay_fmt = _app._format_holding_date(event.get("pay_date"))
            try:
                amount = float(event.get("amount") or 0)
            except (TypeError, ValueError):
                amount = 0.0
            freq = str(event.get("freq") or "W").strip().upper()
            freq_mult = {"W": 52, "52": 52, "M": 12, "Q": 4, "SA": 2, "A": 1}.get(freq, 12)
            rows = conn.execute(
                """SELECT profile_id, quantity, current_value, purchase_value, div,
                          ex_div_date, div_pay_date, estim_payment_per_year, div_frequency,
                          div_manual_until, div_dates_manual_until, div_frequency_locked
                   FROM all_account_info
                   WHERE ticker = ? AND COALESCE(quantity, 0) > 0""",
                (ticker,),
            ).fetchall()
            for row in rows:
                if _app._manual_dividend_override_active(row["div_dates_manual_until"]):
                    continue
                sets = []
                vals = []
                if ex_fmt and not (row["ex_div_date"] or "").strip():
                    sets.append("ex_div_date = ?")
                    vals.append(ex_fmt)
                if pay_fmt and not (row["div_pay_date"] or "").strip():
                    sets.append("div_pay_date = ?")
                    vals.append(pay_fmt)
                if amount > 0 and not _app._manual_dividend_override_active(row["div_manual_until"]):
                    if not (row["div"] or 0):
                        qty = float(row["quantity"] or 0)
                        cv = float(row["current_value"] or 0)
                        pv = float(row["purchase_value"] or 0)
                        annual = amount * qty * freq_mult
                        sets.extend([
                            "div = ?",
                            "estim_payment_per_year = ?",
                            "approx_monthly_income = ?",
                            "current_annual_yield = ?",
                            "annual_yield_on_cost = ?",
                        ])
                        vals.extend([
                            amount,
                            annual,
                            annual / 12.0 if annual else 0,
                            (annual / cv) if cv > 0 else 0,
                            (annual / pv) if pv > 0 else 0,
                        ])
                if not row["div_frequency_locked"] and freq and not str(row["div_frequency"] or "").strip():
                    sets.append("div_frequency = ?")
                    vals.append(freq)
                if not sets:
                    continue
                vals.extend([ticker, row["profile_id"]])
                conn.execute(
                    f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
                    vals,
                )
        conn.commit()
    except Exception:
        conn.rollback()
    finally:
        conn.close()


def _recorded_month_cash_outside_holdings(conn, is_aggregate, profile_ids, holdings, today=None):
    """This month's recorded cash for tickers the calendar no longer holds.

    The calendar's universe is current positions, so a fund that paid this
    month and was then sold in full drops off it, and its cash would vanish
    from the month. Same accounts and same estimate filter as the calendar's
    own payment history. Returns {ticker: {pay_date: amount}}.
    """
    today = today or datetime.date.today()
    ids = list(dict.fromkeys(
        int(pid) for pid in (_app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids) or [])
        if pid is not None
    ))
    if not ids:
        return {}
    held = {str(h.get("ticker") or "").strip().upper() for h in holdings or []}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT UPPER(TRIM(ticker)) AS ticker, payment_date, SUM(amount) AS amount
            FROM dividend_payments
            WHERE profile_id IN ({placeholders})
              AND payment_date >= ?
              AND payment_date <= ?
              AND TRIM(COALESCE(ticker, '')) != ''
              AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
            GROUP BY UPPER(TRIM(ticker)), payment_date""",
        [*ids, today.replace(day=1).isoformat(), today.isoformat()],
    ).fetchall()
    outside = {}
    for row in rows:
        ticker = row["ticker"]
        parsed = _app._date_from_value(row["payment_date"])
        try:
            amount = float(row["amount"] or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if ticker in held or parsed is None or amount <= 0:
            continue
        day = outside.setdefault(ticker, {})
        day[parsed.isoformat()] = round(day.get(parsed.isoformat(), 0.0) + amount, 2)
    return outside



def bind(app_module):
    """Read app.py's names from ``app_module``. The first module bound wins:
    a test run can import app.py twice, as ``app`` and ``backend.app``."""
    global _app
    if _app is None:
        _app = app_module
