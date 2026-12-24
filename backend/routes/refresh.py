"""Refresh Market Data

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import g as _flask_g
from flask import has_app_context
from flask import jsonify
from functools import wraps
import datetime
import json
import pandas as pd
import sqlite3

# Owner's own copy only; customer builds leave it out (docs/snaptrade-personal.md).
try:
    import snaptrade_personal
except ImportError:
    snaptrade_personal = None

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Refresh Market Data ─────────────────────────────────────────────────────────

# Below this share of the book's value priced on both sessions, the day change
# is withheld rather than shown as if it described the account.
DAILY_CHANGE_MIN_COVERAGE = 0.9


def _sessions_from_close_history(close_history, tickers):
    """(prior, latest) weekday sessions seen across the given tickers' bars."""
    days = set()
    for ticker in tickers:
        days.update(d for d in _app.closes_by_session(close_history.get(ticker)) if d.weekday() < 5)
    ordered = sorted(days)
    if len(ordered) < 2:
        return None
    return ordered[-2], ordered[-1]


def _portfolio_daily_price_change(
    holding_map,
    close_history,
    profile_ids,
    account_current_value=None,
    sessions=None,
):
    """Aggregate one session's price move using current share counts.

    Every holding is measured between the same two sessions, ``sessions`` =
    (prior, latest), or the last two seen in the bars when not given. A holding
    missing a close on either one is left out and named, not diffed across
    whichever two bars it happens to have: that is how a Friday-to-Monday move
    was once shown as "Sep 22 to Sep 23". When holdings left out carry more
    than a tenth of the book's value, ``amount`` is None and the gap is
    reported instead.

    When the full account value is known, use it for the percentage denominator
    so idle cash and temporarily uncovered holdings do not overstate the return.
    """
    included_profiles = set(profile_ids or [])
    held = []
    for (profile_id, ticker), holding in holding_map.items():
        if profile_id not in included_profiles:
            continue
        try:
            quantity = float(holding.get("qty") or 0)
        except (TypeError, ValueError):
            continue
        if quantity > 0:
            held.append((ticker, quantity, holding))
    if not held:
        return None
    if sessions is None:
        sessions = _sessions_from_close_history(close_history, {t for t, _, _ in held})
        if sessions is None:
            return None
    previous_date, as_of_date = sessions

    current_value = 0.0
    previous_value = 0.0
    covered_book = 0.0
    total_book = 0.0
    holdings_covered = 0
    closes_by_ticker = {}
    missing = {}
    for ticker, quantity, holding in held:
        if ticker not in closes_by_ticker:
            closes_by_ticker[ticker] = _app.closes_by_session(close_history.get(ticker))
        closes = closes_by_ticker[ticker]
        latest_price = closes.get(as_of_date)
        previous_price = closes.get(previous_date)
        if (latest_price is None or previous_price is None) and _app._is_money_market_holding(
            {"ticker": ticker, "description": holding.get("description")}
        ):
            # Yahoo keeps a single bar for a $1.00-NAV fund and its quote has no
            # previous close, so the prior session is never there. Its price
            # move is a known zero, not a gap: left out, a big sweep balance
            # withheld the whole account's day change.
            flat = latest_price or previous_price or (closes[max(closes)] if closes else None)
            if flat is None:
                try:
                    flat = float(holding.get("current_value") or 0) / quantity or None
                except (TypeError, ValueError):
                    flat = None
            if flat is not None:
                latest_price = previous_price = flat
        if latest_price is not None:
            book = quantity * latest_price
        elif closes:
            book = quantity * closes[max(closes)]
        else:
            try:
                book = float(holding.get("current_value") or 0)
            except (TypeError, ValueError):
                book = 0.0
        total_book += max(book, 0.0)
        if latest_price is None or previous_price is None:
            missing[ticker] = [
                day.isoformat()
                for day, price in ((previous_date, previous_price), (as_of_date, latest_price))
                if price is None
            ]
            continue
        holdings_covered += 1
        covered_book += book
        current_value += quantity * latest_price
        previous_value += quantity * previous_price

    missing_by_session = {}
    for days in missing.values():
        for day in days:
            missing_by_session[day] = missing_by_session.get(day, 0) + 1
    coverage = covered_book / total_book if total_book > 0 else 0.0
    result = {
        "amount": None,
        "percent": None,
        "current_value": round(current_value, 2),
        "previous_value": round(previous_value, 2),
        "account_current_value": None,
        "account_previous_value": None,
        "holdings_covered": holdings_covered,
        "holdings_total": len(held),
        "tickers_total": len(closes_by_ticker),
        "missing_tickers": sorted(missing),
        "missing_by_session": dict(sorted(missing_by_session.items())),
        "coverage_pct": round(coverage * 100, 1),
        "as_of_date": as_of_date.isoformat(),
        "previous_date": previous_date.isoformat(),
    }
    if holdings_covered == 0 or previous_value <= 0 or coverage < DAILY_CHANGE_MIN_COVERAGE:
        return result

    amount = current_value - previous_value
    account_previous_value = None
    percent_base = previous_value
    try:
        full_current_value = float(account_current_value)
        if full_current_value > 0:
            account_previous_value = full_current_value - amount
            if account_previous_value > 0:
                percent_base = account_previous_value
    except (TypeError, ValueError):
        full_current_value = None

    result.update({
        "amount": round(amount, 2),
        "percent": round((amount / percent_base) * 100, 4),
        "account_current_value": round(full_current_value, 2) if full_current_value else None,
        "account_previous_value": (
            round(account_previous_value, 2)
            if account_previous_value is not None
            else None
        ),
    })
    return result


# Dashboard loads each run a refresh; a quote this fresh answers the same hole.
_SESSION_QUOTE_TTL_SEC = 300


# Short, because an after-hours price keeps moving; a Dashboard reload inside it
# reuses the answer instead of asking Yahoo again.
_EXTENDED_QUOTE_TTL_SEC = 120


def _regular_prices_forced():
    """True when this request must price from the regular-session close.

    The end-of-day NAV capture sets it: an official close is the 4 PM print,
    never a later after-hours trade.
    """
    return has_app_context() and bool(getattr(_flask_g, "regular_prices_only", False))


def _extended_hours_active():
    return _app._extended_hours_setting() and not _regular_prices_forced()


def _apply_extended_hours_prices(price_map, close_history, rename_map, price_stale, latest):
    """Opt-in: reprice from pre/post-market trades. Never raises.

    Returns ``apply_extended_prices``' report, or an empty one when the quote
    layer fails, in which case the refresh keeps its regular-session prices.
    """
    from yfinance.data import YfData

    def _request(params):
        return _app.yahoo_gateway.call(
            lambda: YfData().get_raw_json(_app._YAHOO_QUOTE_URL, params=params)
        )

    symbols = {t: _app._yahoo_symbol(rename_map.get(t, t)) for t in price_map}
    try:
        return _app.apply_extended_prices(
            price_map,
            close_history,
            symbols,
            _request,
            latest=latest,
            skip=price_stale,
            recall=lambda s: _app.yahoo_gateway.recall(
                "extended_quote", s, max_age_sec=_EXTENDED_QUOTE_TTL_SEC
            ),
            remember=lambda s, quote: _app.yahoo_gateway.remember("extended_quote", s, quote),
        )
    except Exception:
        return {"applied": {}, "change_history": {}}


def _one_refresh_at_a_time(view):
    """Run a price refresh only while no other refresh or close capture is running."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        with _app._market_refresh_lock:
            return view(*args, **kwargs)
    return wrapper


@_route("/api/refresh", methods=["POST"])
@_one_refresh_at_a_time
def refresh_market_data():
    """Update current price, div/share, ex-div date, and frequency for all holdings from Yahoo Finance."""
    import yfinance as yf
    from datetime import datetime as _dt

    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)  # div_frequency_locked is read below
    refresh_info = _app._get_refresh_target_info(conn)
    scope = refresh_info["scope"]
    source_pids = refresh_info["source_profile_ids"]
    selected_profile_id = refresh_info["selected_profile_id"]

    # Refresh only the profiles relevant to the current holdings view:
    # - single profile: just that profile
    # - Owner: source accounts that feed Owner
    # - Aggregate: aggregate member profiles
    all_rows = conn.execute(
        "SELECT profile_id, ticker, description, quantity, price_paid, purchase_value, purchase_date, reinvest, base_quantity, import_date, broker_snapshot_date, ex_div_date, div_pay_date, div_frequency, div_frequency_locked, div, div_manual_until, div_dates_manual_until, dividend_paid, estim_payment_per_year, approx_monthly_income, current_value, ytd_divs, current_month_income FROM all_account_info WHERE profile_id IN ({})".format(
            ",".join("?" * len(source_pids))
        ) + " AND quantity > 0",
        source_pids,
    ).fetchall()

    profile_name_rows = conn.execute(
        "SELECT id, name FROM profiles WHERE id IN ({})".format(",".join("?" * len(source_pids))),
        source_pids,
    ).fetchall()
    refresh_profile_names = {r["id"]: r["name"] for r in profile_name_rows}

    if not all_rows:
        dividend_update_accounts = [
            {
                "profile_id": pid,
                "name": refresh_profile_names.get(pid) or f"Profile {pid}",
                "dividend_updates": 0,
                "accrued_dividends": 0.0,
                "days_since_last_refresh": None,
                "distributions_today": [],
                "history_payments_recorded": 0,
                "history_payments_inserted": 0,
                "history_payments_updated": 0,
                "history_payments_existing": 0,
            }
            for pid in source_pids
        ]
        conn.close()
        return jsonify({
            "updated": 0,
            "dividend_updates": 0,
            "dividend_update_accounts": dividend_update_accounts,
            "daily_change": None,
            "refresh_date": _dt.now().date().isoformat(),
            "message": "No holdings to refresh",
            "price_failures": [],
            "price_complete": True,
        })

    tickers = list({r["ticker"] for r in all_rows})
    # Build per-profile holding map
    holding_map = {}
    for r in all_rows:
        holding_map[(r["profile_id"], r["ticker"])] = {
            "qty": r["quantity"] or 0,
            "description": r["description"] or "",
            "price_paid": r["price_paid"] or 0,
            "purchase_value": r["purchase_value"] or 0,
            "purchase_date": r["purchase_date"] or "",
            "reinvest": (r["reinvest"] or "").upper(),
            "base_quantity": r["base_quantity"] or r["quantity"] or 0,
            "import_date": r["import_date"] or "",
            "broker_snapshot_date": r["broker_snapshot_date"] or None,
            "ex_div_date": r["ex_div_date"] or None,
            "div_pay_date": r["div_pay_date"] or None,
            "div_frequency": r["div_frequency"] or None,
            "div_frequency_locked": bool(r["div_frequency_locked"]),
            "div": r["div"] or 0,
            "div_manual_until": r["div_manual_until"],
            "div_dates_manual_until": r["div_dates_manual_until"],
            "dividend_paid": r["dividend_paid"] or 0,
            "estim_payment_per_year": r["estim_payment_per_year"] or 0,
            "approx_monthly_income": r["approx_monthly_income"] or 0,
            "current_value": r["current_value"] or 0,
            "ytd_divs": r["ytd_divs"] or 0,
            "current_month_income": r["current_month_income"] or 0,
        }
    description_map = {}
    existing_dividend_hint = {}
    for r in all_rows:
        if r["ticker"] not in description_map and r["description"]:
            description_map[r["ticker"]] = r["description"]
        if r["ticker"] not in existing_dividend_hint:
            existing_dividend_hint[r["ticker"]] = False
        if (
            (r["div"] or 0) > 0
            or (r["estim_payment_per_year"] or 0) > 0
            or (r["approx_monthly_income"] or 0) > 0
            or (r["ytd_divs"] or 0) > 0
            or (r["current_month_income"] or 0) > 0
            or bool(r["div_frequency"])
            or bool(r["ex_div_date"])
            or bool(r["div_pay_date"])
        ):
            existing_dividend_hint[r["ticker"]] = True

    # Batch download prices + dividends (one yfinance call for all tickers)
    ticker_str = " ".join(tickers)
    price_map = {}
    div_map = {}
    exdiv_map = {}
    freq_map = {}
    div_history = {}    # ticker -> pandas Series of positive dividends (index=dates)
    close_history = {}  # ticker -> pandas Series of close prices (index=dates)
    div_snapshot_map = {}
    raw = pd.DataFrame()
    checked_at = _dt.now().astimezone().isoformat(timespec="seconds")

    try:
        raw = _app._chunked_yf_download(ticker_str, period="1y", progress=False, auto_adjust=False, actions=True)
        if not raw.empty:
            def _col(name):
                if isinstance(raw.columns, pd.MultiIndex):
                    return raw[name] if name in raw.columns.get_level_values(0) else None
                return raw[name] if name in raw.columns else None

            # Prices
            close = _col("Close")
            if close is not None:
                if isinstance(close, pd.Series):
                    s = close.dropna()
                    if len(s):
                        price_map[tickers[0]] = float(s.iloc[-1])
                        close_history[tickers[0]] = s
                else:
                    for t in tickers:
                        if t in close.columns:
                            s = close[t].dropna()
                            if len(s):
                                price_map[t] = float(s.iloc[-1])
                                close_history[t] = s

            # Dividends
            divs = _col("Dividends")
            if divs is not None:
                if isinstance(divs, pd.Series):
                    d = divs[divs > 0].dropna()
                    if not d.empty:
                        t0 = tickers[0]
                        div_map[t0] = float(d.iloc[-1])
                        exdiv_map[t0] = d.index[-1].strftime("%m/%d/%y")
                        n = len(d)
                        freq_map[t0] = "W" if n >= 45 else "M" if n >= 10 else "Q" if n >= 3 else "SA" if n >= 2 else "A"
                        div_history[t0] = d
                else:
                    for t in tickers:
                        if t in divs.columns:
                            d = divs[t][divs[t] > 0].dropna()
                            if not d.empty:
                                div_map[t] = float(d.iloc[-1])
                                exdiv_map[t] = d.index[-1].strftime("%m/%d/%y")
                                n = len(d)
                                freq_map[t] = "W" if n >= 45 else "M" if n >= 10 else "Q" if n >= 3 else "SA" if n >= 2 else "A"
                                div_history[t] = d
    except Exception:
        pass

    # Detect renamed tickers: if a ticker got no price data from batch download,
    # check if yfinance maps it to a new symbol and pull data under that column.
    rename_map = {}  # old_ticker -> new_ticker
    # Applied with the refresh's other writes, after the last Yahoo call. Run
    # here, an UPDATE would open a write transaction that every Yahoo lookup
    # still to come keeps open, and for minutes every other write in the app
    # waits on it and fails with "Database is busy".
    description_updates = []
    for t in tickers:
        if t not in price_map:
            try:
                info = _app._yf_ticker(t).info or {}
                new_sym = (info.get("symbol") or "").upper()
                if new_sym and new_sym != t:
                    rename_map[t] = new_sym
                    # Try to pull data from the new symbol's column in the batch download
                    if not raw.empty and isinstance(raw.columns, pd.MultiIndex):
                        close = raw["Close"] if "Close" in raw.columns.get_level_values(0) else None
                        if close is not None and not isinstance(close, pd.Series) and new_sym in close.columns:
                            s = close[new_sym].dropna()
                            if len(s):
                                price_map[t] = float(s.iloc[-1])
                                close_history[t] = s
                        divs = raw["Dividends"] if "Dividends" in raw.columns.get_level_values(0) else None
                        if divs is not None and not isinstance(divs, pd.Series) and new_sym in divs.columns:
                            d = divs[new_sym][divs[new_sym] > 0].dropna()
                            if not d.empty:
                                div_map[t] = float(d.iloc[-1])
                                exdiv_map[t] = d.index[-1].strftime("%m/%d/%y")
                                n = len(d)
                                freq_map[t] = "W" if n >= 45 else "M" if n >= 10 else "Q" if n >= 3 else "SA" if n >= 2 else "A"
                                div_history[t] = d
                    # If still no data, try a separate download for the new symbol
                    if t not in price_map:
                        try:
                            r2 = _app._chunked_yf_download(new_sym, period="1y", progress=False, auto_adjust=False, actions=True)
                            if not r2.empty:
                                c2 = r2["Close"] if "Close" in r2.columns else (r2["Close"][new_sym] if isinstance(r2.columns, pd.MultiIndex) else None)
                                if c2 is not None:
                                    s2 = c2.squeeze().dropna()
                                    if len(s2):
                                        price_map[t] = float(s2.iloc[-1])
                                        close_history[t] = s2
                                d2 = r2["Dividends"] if "Dividends" in r2.columns else (r2["Dividends"][new_sym] if isinstance(r2.columns, pd.MultiIndex) else None)
                                if d2 is not None:
                                    d2s = d2.squeeze()
                                    d2s = d2s[d2s > 0].dropna()
                                    if not d2s.empty:
                                        div_map[t] = float(d2s.iloc[-1])
                                        exdiv_map[t] = d2s.index[-1].strftime("%m/%d/%y")
                                        n = len(d2s)
                                        freq_map[t] = "W" if n >= 45 else "M" if n >= 10 else "Q" if n >= 3 else "SA" if n >= 2 else "A"
                                        div_history[t] = d2s
                        except Exception:
                            pass
                    # Update description if it matches the ticker (i.e., never got enriched)
                    if new_sym:
                        try:
                            new_info = _app._yf_ticker(new_sym).info or {}
                            new_desc = new_info.get("longName") or new_info.get("shortName")
                            if new_desc:
                                for pid in source_pids:
                                    description_updates.append((new_desc[:200], t, pid, t))
                        except Exception:
                            pass
            except Exception:
                pass

    # Yahoo's daily bars can trail its quotes by a session or two, and the last
    # bar is read as the current price below. Fill the holes first.
    session_report = _app._align_refresh_sessions(close_history, rename_map) or {}
    for t in session_report.get("repriced", []):
        price_map[t] = float(close_history[t].iloc[-1])
    price_stale = session_report.get("stale") or {}

    price_failures = sorted(t for t in tickers if t not in price_map)

    # Backup only (docs/snaptrade-personal.md): Schwab's price, through
    # SnapTrade, for an Owner Schwab holding that no provider priced. It is
    # applied to that holding's row alone, so a portfolio outside Owner that
    # holds the same ticker keeps its gap. Never replaces a provider's price.
    backup_prices, backup_note = {}, None
    if price_failures and snaptrade_personal is not None:
        failed = set(price_failures)
        try:
            backup_prices, backup_note = snaptrade_personal.backup_prices(
                [key for key in holding_map if key[1] in failed])
        except Exception:
            backup_prices, backup_note = {}, "SnapTrade backup prices could not be read."
        if backup_prices:
            price_failures = sorted({t for key in holding_map
                                     if (t := key[1]) in failed and key not in backup_prices})

    # Opt-in (Settings): price from the last pre/post-market trade, as a broker's
    # "extended hours values" do. Runs after failures/stale are settled so it can
    # only refine a regular-session price, never stand in for a missing one.
    extended_enabled = _extended_hours_active()
    extended_report = {"applied": {}, "change_history": {}}
    if extended_enabled and session_report.get("sessions"):
        extended_report = _apply_extended_hours_prices(
            price_map, close_history, rename_map, price_stale, session_report["sessions"][1]
        )
    extended_applied = extended_report["applied"]
    # Dividend and DRIP maths keep the untouched closes; only the Day Change
    # card sees the latest session's bar replaced by the after-hours trade.
    day_change_history = {**close_history, **extended_report["change_history"]}

    lag_pattern_map = _app._build_dividend_lag_patterns(conn)

    actual_payment_history = {}
    last_payment_cash = {}
    try:
        history_rows = conn.execute(
            "SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, payment_date, amount "
            "FROM dividend_payments "
            "WHERE profile_id IN ({}) "
            "AND LOWER(COALESCE(source, '')) != 'refresh_estimate' "
            "AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%' "
            "ORDER BY profile_id, ticker, payment_date".format(
                ",".join("?" * len(source_pids))
            ),
            source_pids,
        ).fetchall()
        for history_row in history_rows:
            parsed = _app._parse_timestamp_value(history_row["payment_date"])
            if parsed is not None:
                key = (history_row["profile_id"], history_row["ticker"])
                actual_payment_history.setdefault(key, []).append(parsed.date().isoformat())
                try:
                    cash = float(history_row["amount"] or 0)
                except (TypeError, ValueError):
                    cash = 0.0
                if cash > 0:
                    last_payment_cash[key] = cash
    except Exception:
        actual_payment_history = {}
        last_payment_cash = {}

    # Load known weekly tickers across all profiles
    weekly_set = set()
    try:
        wrows = conn.execute("SELECT DISTINCT ticker FROM weekly_payout_tickers").fetchall()
        weekly_set = {r["ticker"] for r in wrows}
    except Exception:
        pass

    # Load current DB frequencies across all profiles (use highest rank per ticker)
    db_freq_map = {}
    try:
        frows = conn.execute("SELECT ticker, div_frequency FROM all_account_info").fetchall()
        freq_rank = {'W': 6, '52': 6, 'M': 5, 'Q': 4, 'SA': 3, 'A': 2, None: 0}
        for r in frows:
            t, f = r["ticker"], r["div_frequency"]
            if freq_rank.get(f, 0) > freq_rank.get(db_freq_map.get(t), 0):
                db_freq_map[t] = f
    except Exception:
        pass

    # Resolve effective frequency per ticker (once, shared across profiles).
    # Fresh provider/issuer history takes precedence over the database's
    # fallback frequency; otherwise a stale weekly marker can make a monthly
    # payout appear to yield more than four times its real annual rate.
    effective_freq = {}
    for t in tickers:
        if t in div_history and div_map.get(t) is not None:
            div_snapshot_map[t] = {
                "known": True,
                "has_dividend": True,
                "div": div_map.get(t) or 0.0,
                "ex_div_date": exdiv_map.get(t),
                "div_pay_date": _app._format_mdy_date(
                    _app._estimate_dividend_pay_from_pattern(
                        exdiv_map.get(t),
                        freq_map.get(t),
                        pattern=lag_pattern_map.get(t),
                        ticker=t,
                        description=description_map.get(t),
                    )
                ),
                "pay_date_confirmed": False,
                "freq": freq_map.get(t),
                "history": div_history.get(t, pd.Series(dtype=float)),
            }
        elif t in close_history:
            # Batch download returned valid market data for this ticker and
            # showed no positive dividends in the period. If this ticker already
            # had dividend data, preserve those fields unless a fallback source
            # positively returns replacement dividend data; Yahoo often returns
            # prices while omitting actions for income funds.
            if existing_dividend_hint.get(t):
                preferred_freq = 'W' if t in weekly_set else db_freq_map.get(t)
                lookup_symbol = rename_map.get(t, t)
                try:
                    fallback_snapshot = _app._fetch_refresh_dividend_snapshot(
                        _app._yf_ticker(lookup_symbol),
                        preferred_freq=preferred_freq,
                    )
                except Exception:
                    fallback_snapshot = None

                if fallback_snapshot and fallback_snapshot.get("has_dividend"):
                    div_snapshot_map[t] = fallback_snapshot
                else:
                    div_snapshot_map[t] = {
                        "known": False,
                        "has_dividend": False,
                        "div": 0.0,
                        "ex_div_date": None,
                        "div_pay_date": None,
                        "freq": None,
                        "history": pd.Series(dtype=float),
                    }
            else:
                div_snapshot_map[t] = {
                    "known": True,
                    "has_dividend": False,
                    "div": 0.0,
                    "ex_div_date": None,
                    "div_pay_date": None,
                    "freq": None,
                    "history": pd.Series(dtype=float),
                }
        else:
            preferred_freq = 'W' if t in weekly_set else db_freq_map.get(t)
            lookup_symbol = rename_map.get(t, t)
            try:
                div_snapshot_map[t] = _app._fetch_refresh_dividend_snapshot(
                    _app._yf_ticker(lookup_symbol),
                    preferred_freq=preferred_freq,
                )
            except Exception:
                div_snapshot_map[t] = {
                    "known": False,
                    "has_dividend": False,
                    "div": 0.0,
                    "ex_div_date": None,
                    "div_pay_date": None,
                    "freq": None,
                    "history": pd.Series(dtype=float),
                }

        div_snapshot_map[t] = _app._apply_official_snapshot_override(
            t,
            div_snapshot_map.get(t),
            description=description_map.get(t),
        )

        snapshot = div_snapshot_map[t]
        if snapshot.get("has_dividend") or snapshot.get("freq"):
            effective_freq[t] = _app._resolve_refresh_dividend_frequency(
                t,
                snapshot.get("freq"),
                weekly_set,
                fallback_frequency=db_freq_map.get(t),
                history=snapshot.get("history"),
                frequency_authoritative=bool(
                    snapshot.get("frequency_authoritative")
                ),
            )
        else:
            effective_freq[t] = None

    def _refresh_num_changed(old_value, new_value, tolerance=0.005):
        try:
            return abs(float(old_value or 0) - float(new_value or 0)) > tolerance
        except Exception:
            return (old_value or "") != (new_value or "")

    def _refresh_text_changed(old_value, new_value):
        return (old_value or "") != (new_value or "")

    def _refresh_parse_date(value):
        if not value:
            return None
        for fmt in ("%m/%d/%y", "%m/%d/%Y", "%Y-%m-%d"):
            try:
                return _dt.strptime(str(value).strip(), fmt).date()
            except Exception:
                pass
        return None

    def _refresh_frequency_multiplier(freq):
        return {'W': 52, '52': 52, 'M': 12, 'Q': 4, 'SA': 2, 'A': 1}.get(
            (freq or 'Q').upper(),
            4,
        )

    def _refresh_annual_income_from_rate(div, quantity, freq):
        try:
            div = float(div or 0)
            quantity = float(quantity or 0)
        except (TypeError, ValueError):
            return 0.0
        if div <= 0 or quantity <= 0:
            return 0.0
        return div * quantity * _refresh_frequency_multiplier(freq)

    def _refresh_income_matches_rate(income, div, quantity, freq):
        expected = _refresh_annual_income_from_rate(div, quantity, freq)
        if expected <= 0:
            return False
        return not _refresh_num_changed(income, expected, tolerance=max(1.0, expected * 0.03))

    def _refresh_income_contradicts_rate(income, div, quantity, freq, tolerance=0.25):
        """True when a stored income cannot describe the current distribution.

        The band is deliberately wide: our own estimate smooths a variable
        payout and legitimately lands a little off div x qty x frequency. Only
        a figure that misses by a quarter has stopped describing this fund.
        """
        expected = _refresh_annual_income_from_rate(div, quantity, freq)
        if expected <= 0:
            return False
        try:
            income = float(income or 0)
        except (TypeError, ValueError):
            return False
        if income <= 0:
            return False
        return abs(income - expected) > expected * tolerance

    def _refresh_expected_pay_date(
        ex_div_date,
        pay_date,
        freq,
        ticker=None,
        description=None,
        payment_history=None,
        pay_date_confirmed=False,
    ):
        parsed_pay = _refresh_parse_date(pay_date)
        if parsed_pay and pay_date_confirmed:
            return parsed_pay
        if parsed_pay is None:
            estimated = _app._estimate_dividend_pay_from_pattern(
                ex_div_date,
                freq,
                pattern=lag_pattern_map.get(ticker),
                ticker=ticker,
                description=description,
            )
            parsed_pay = estimated.date() if estimated is not None else None
        if parsed_pay is None or not payment_history:
            return parsed_pay

        ex_date = _refresh_parse_date(ex_div_date)
        holding = {
            "ticker": ticker,
            "description": description or ticker or "",
            "date": ex_date.isoformat() if ex_date else None,
            "pay_date": parsed_pay.isoformat(),
            "freq": freq,
            "quantity": 1,
            "amount": 1,
            "payment_income": 1,
            "payment_history": payment_history,
        }
        event = {
            **holding,
            "pay_estimated": True,
        }
        resolved = _app._apply_payment_history_to_calendar_events([holding], [event])
        if resolved:
            resolved_date = _refresh_parse_date(resolved[0].get("pay_date"))
            if resolved_date is not None:
                return resolved_date
        return parsed_pay

    def _refresh_distribution_events(ticker, snapshot, freq, description, payment_history, since):
        """Each distribution that went ex on or after ``since``, with its pay date.

        Yahoo's history carries ex-dates only. The latest distribution's pay
        date comes from the snapshot; earlier ones are estimated the same way
        the calendar does, from the fund's own ex-to-pay lag. A distribution the
        fund has declared but Yahoo's history does not list yet still counts.
        """
        events = []
        latest_ex = _refresh_parse_date(snapshot.get("ex_div_date"))
        latest_pay = _refresh_parse_date(snapshot.get("div_pay_date"))
        if latest_ex is not None and latest_pay is not None and latest_pay < latest_ex:
            latest_pay = None

        def pay_for(ex):
            declared = None
            if latest_pay is not None and latest_ex is not None and abs((ex - latest_ex).days) <= 3:
                declared = latest_pay.isoformat()
            return _refresh_expected_pay_date(
                ex.isoformat(), declared, freq,
                ticker=ticker, description=description, payment_history=payment_history,
                pay_date_confirmed=bool(declared and snapshot.get("pay_date_confirmed")),
            ) or ex

        seen = []
        history = snapshot.get("history")
        if history is not None and not history.empty:
            series = _app._ensure_naive_datetime_index(history)
            series = series[series.index >= pd.Timestamp(since)]
            for stamp, amount in series.items():
                try:
                    amount = float(amount or 0)
                except (TypeError, ValueError):
                    continue
                if amount <= 0:
                    continue
                ex = pd.Timestamp(stamp).date()
                events.append({"ex": ex, "pay": pay_for(ex), "per_share": amount})
                seen.append(ex)
        latest_div = snapshot.get("div") if snapshot.get("has_dividend") else None
        try:
            latest_div = float(latest_div or 0)
        except (TypeError, ValueError):
            latest_div = 0.0
        if (
            latest_ex is not None
            and latest_ex >= since
            and latest_div > 0
            and not any(abs((ex - latest_ex).days) <= 3 for ex in seen)
        ):
            events.append({"ex": latest_ex, "pay": pay_for(latest_ex), "per_share": latest_div})
        return events

    # Load last-refresh timestamps per profile so we can estimate accrued dividends
    last_refresh_times = {}
    for pid in source_pids:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (f"last_refresh_{pid}",)
        ).fetchone()
        if row and row[0]:
            try:
                last_refresh_times[pid] = _dt.fromisoformat(row[0])
            except Exception:
                pass

    updated = 0
    dividend_updates = 0
    dividend_updates_by_profile = {pid: 0 for pid in source_pids}
    accrued_divs_by_profile = {pid: 0.0 for pid in source_pids}
    days_since_refresh_by_profile = {}
    distributions_today_by_profile = {pid: [] for pid in source_pids}
    ineligible_refresh_payments_by_profile = {pid: [] for pid in source_pids}
    history_payments_recorded_by_profile = {pid: 0 for pid in source_pids}
    history_payments_inserted_by_profile = {pid: 0 for pid in source_pids}
    history_payments_updated_by_profile = {pid: 0 for pid in source_pids}
    history_payments_existing_by_profile = {pid: 0 for pid in source_pids}
    refresh_date = _dt.now().date()
    refresh_month_start = refresh_date.replace(day=1)
    updated_pids = set()
    refreshed_owner_source = False
    owner_source_ids = set(_app._get_owner_source_profile_ids(conn))
    positions_managed_ids = {
        r["id"]
        for r in conn.execute(
            "SELECT id FROM profiles WHERE positions_managed = 1 AND id IN ({})".format(
                ",".join("?" * len(source_pids))
            ),
            source_pids,
        ).fetchall()
    }
    # What each broker-synced account's cash figure covers, and the payments a
    # later transactions import has already reported, for the estimate of
    # distributions paid since the file (_distributions_since_broker_file).
    managed_cash_profiles = {}
    reported_payments = {}
    if positions_managed_ids:
        managed_list = sorted(positions_managed_ids)
        managed_placeholders = ",".join("?" * len(managed_list))
        if {"cash_source", "cash_updated_at"} <= _app._table_columns(conn, "profiles"):
            for row in conn.execute(
                f"SELECT id, cash_source, cash_updated_at FROM profiles WHERE id IN ({managed_placeholders})",
                managed_list,
            ).fetchall():
                managed_cash_profiles[row["id"]] = {
                    "cash_source": row["cash_source"],
                    "cash_updated_at": row["cash_updated_at"],
                }
        try:
            non_actual = ",".join("?" * len(_app._DISTRIBUTION_NON_ACTUAL_SOURCES))
            for row in conn.execute(
                f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, payment_date, amount
                      FROM dividend_payments
                     WHERE profile_id IN ({managed_placeholders})
                       AND payment_date >= ?
                       AND LOWER(COALESCE(source, '')) NOT IN ({non_actual})
                       AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'""",
                [*managed_list,
                 (refresh_date - datetime.timedelta(days=400)).isoformat(),
                 *_app._DISTRIBUTION_NON_ACTUAL_SOURCES],
            ).fetchall():
                reported_payments.setdefault((row["profile_id"], row["ticker"]), []).append(
                    {"pay": row["payment_date"], "amount": row["amount"]}
                )
        except sqlite3.OperationalError:
            reported_payments = {}
    for pid in source_pids:
        if pid in owner_source_ids:
            refreshed_owner_source = True
        for t in tickers:
            key = (pid, t)
            if key not in holding_map:
                continue

            snapshot = div_snapshot_map.get(t, {
                "known": False,
                "has_dividend": False,
                "div": 0.0,
                "ex_div_date": None,
                "div_pay_date": None,
                "freq": None,
                "history": pd.Series(dtype=float),
            })
            snapshot_known = bool(snapshot.get("known"))
            has_dividend = bool(snapshot.get("has_dividend"))
            new_price = price_map.get(t)
            if new_price is None and key in backup_prices:
                new_price = backup_prices[key]["price"]
            new_div = snapshot.get("div") if has_dividend else None
            try:
                if new_div is not None:
                    new_div = float(new_div) or None
            except (TypeError, ValueError):
                new_div = None
            # New funds often publish the next ex/pay dates before Yahoo (or
            # even the issuer amount table) has a distribution. Keep those
            # dates even when has_dividend is still false.
            new_exdiv = snapshot.get("ex_div_date")
            new_pay_date = snapshot.get("div_pay_date")
            new_freq = effective_freq.get(t)

            if not new_price and not snapshot_known and not new_exdiv and not new_div:
                continue

            h = holding_map[key]

            # Estimate dividends accrued since last refresh for this holding
            if pid in last_refresh_times:
                last_rt = last_refresh_times[pid]
                days_elapsed = max(0.0, (_dt.now() - last_rt).total_seconds() / 86400.0)
                _freq_days = {'W': 7.0, 'M': 30.44, 'Q': 91.25, 'SA': 182.5, 'A': 365.0}
                _h_div = float(h.get("div") or 0)
                _h_qty = float(h.get("qty") or 0)
                _h_freq = (h.get("div_frequency") or "Q").upper()
                _fd = _freq_days.get(_h_freq, 91.25)
                if _h_div > 0 and _h_qty > 0 and _fd > 0:
                    accrued_divs_by_profile[pid] = accrued_divs_by_profile.get(pid, 0.0) + (
                        _h_div * _h_qty * (days_elapsed / _fd)
                    )
                days_since_refresh_by_profile[pid] = days_elapsed

            qty = h["qty"]
            price_paid = h["price_paid"]
            purchase_value = h["purchase_value"]
            purchase_date = h["purchase_date"]
            base_qty = h["base_quantity"]
            is_drip = h["reinvest"] == "Y"
            import_date = h["import_date"]
            old_exdiv = h["ex_div_date"]
            old_pay_date = h["div_pay_date"]
            old_freq = h["div_frequency"]
            # A hand-picked cadence outranks the one inferred from history:
            # Yahoo's spacing for SEPI reads quarterly while the broker pays it
            # monthly, and re-deriving on every refresh silently undid the fix.
            if h["div_frequency_locked"]:
                new_freq = old_freq
            # Same idea for the amount, but time-boxed: a Div/Share typed on the
            # holdings screen describes the distribution being paid now, so it
            # outranks the snapshot until the fund declares the next one.
            div_override_until = h.get("div_manual_until")
            div_override_active = _app._manual_dividend_override_active(
                div_override_until,
                refresh_date,
            )
            # Same treatment for a hand-typed schedule, on its own clock: the
            # entered pay date. While that payment is still ahead of us the user
            # has looked the dates up and the snapshot has not caught up yet.
            dates_override_until = h.get("div_dates_manual_until")
            dates_override_active = _app._manual_dividend_override_active(
                dates_override_until,
                refresh_date,
            )
            dates_override_expired = (
                bool(dates_override_until) and not dates_override_active
            )
            # A manual amount for the previous IQQI payment can still be in
            # its grace period when the next weekly payout is declared.
            if div_override_active and not dates_override_active:
                div_override_active = not _app._iqqi_has_new_declaration(t, snapshot, old_exdiv)
            div_override_expired = bool(div_override_until) and not div_override_active
            if dates_override_active:
                # Pinned exactly the way the cadence lock above is: fold the
                # stored values into the "new" names rather than skipping the
                # write. The columns then get their own value written back —
                # a no-op — while everything downstream that reads new_exdiv
                # (schedule-history archiving, change detection, the projected
                # pay date) sees the schedule the user actually entered.
                new_exdiv = old_exdiv
                new_pay_date = old_pay_date
            if div_override_active:
                # Including a deliberate $0 ("this fund stopped paying"), which
                # falls through to the zeroing branch below and stays there.
                new_div = float(h.get("div") or 0) or None
            elif new_div:
                # A one-off special (say $2.01 against a regular $0.14) is the
                # next payment only until it has been paid.
                new_div = _app._distribution_amount_after_special(snapshot, new_div, refresh_date) or new_div
            if not new_div:
                actuals_holding = dict(h)
                actuals_holding["last_payment_cash"] = last_payment_cash.get((pid, t))
                new_div = _app._distribution_per_share_from_holding_actuals(actuals_holding)
                if new_div:
                    has_dividend = True
                    snapshot_known = True
                    if not new_freq:
                        new_freq = old_freq or snapshot.get("freq") or ("W" if t in weekly_set else None)
            existing_estim_annual = float(h.get("estim_payment_per_year") or 0)
            # Preserve the existing income estimate when:
            #  (a) this profile is positions-managed (broker-supplied income)
            #      AND that import is still recent (≤30 days old), OR
            #  (b) we don't have fresh positive dividend data from the source
            #      (yfinance sometimes serves prices but omits the dividend
            #       field — treating that as "no dividend" used to zero out
            #       good income data).
            # When broker data ages past 30 days, fall through to the recompute
            # path so estim_payment_per_year tracks current div × qty × freq.
            fresh_div = snapshot.get("div") if bool(snapshot.get("has_dividend")) else None
            parsed_import_date = _refresh_parse_date(import_date)
            broker_data_fresh = (
                parsed_import_date is not None
                and (refresh_date - parsed_import_date).days <= 30
            )
            existing_income_is_run_rate = _refresh_income_matches_rate(
                existing_estim_annual,
                h.get("div"),
                qty,
                old_freq,
            )
            # A figure that cannot be reconciled with the distribution the fund
            # is paying now is stale, whoever produced it. ULTI's $1,846/yr
            # outlived a weekly payout that fell from $0.35 to $0.095 because a
            # weekly broker import kept re-arming the preservation branch, and
            # the run-rate escape above only fires when the stored value is
            # already correct.
            existing_income_contradicts_rate = _refresh_income_contradicts_rate(
                existing_estim_annual,
                h.get("div"),
                qty,
                old_freq,
            )
            preserve_income_estimate = existing_estim_annual > 0 and (
                (pid in positions_managed_ids and broker_data_fresh)
                or not (fresh_div and float(fresh_div) > 0)
            ) and not (
                fresh_div
                and float(fresh_div) > 0
                and (existing_income_is_run_rate or existing_income_contradicts_rate)
            )
            if div_override_active:
                # Income has to track the corrected rate, not a broker estimate
                # that was built from the amount being corrected.
                preserve_income_estimate = False
            sets = []
            vals = []
            dividend_row_updated = False
            if div_override_expired:
                # The next distribution has been declared, so the market speaks
                # for this holding again.
                sets.extend(["div_manual_until = ?", "div_manual_set_at = ?"])
                vals.extend([None, None])
            if dates_override_expired:
                # The pay date the user typed has passed, so the projected
                # schedule is the better answer again.
                sets.extend([
                    "div_dates_manual_until = ?",
                    "div_dates_manual_set_at = ?",
                ])
                vals.extend([None, None])

            # Backfill purchase_value if missing
            if not purchase_value and price_paid and qty:
                purchase_value = qty * price_paid
                sets.append("purchase_value = ?")
                vals.append(round(purchase_value, 2))

            # ── DRIP simulation ──────────────────────────────────────────
            # For reinvest=Y holdings, simulate dividend reinvestment from
            # import_date forward using actual dividend history + close prices.
            # base_quantity already includes all DRIP through the import date
            # (whether imported from spreadsheet or entered via form), so we
            # only add shares for dividends received AFTER that date.
            drip_shares = 0.0
            drip_total_divs = 0.0
            ytd_divs = 0.0
            current_month_income = 0.0
            div_series = snapshot.get("history")
            # Only recognize distributions that have actually been PAID. A fund
            # can trade ex-dividend a few days before it pays; until the pay
            # date arrives no cash has been received, so a gone-ex-but-unpaid
            # distribution must not count toward income (ytd / current month) or
            # DRIP share growth. Drop that pending event here so the whole
            # simulation below excludes it; it re-enters once the pay date lands.
            if div_series is not None and not div_series.empty:
                _pending_ex = _refresh_parse_date(snapshot.get("ex_div_date"))
                _pending_pay = _refresh_parse_date(snapshot.get("div_pay_date"))
                if (
                    _pending_ex is not None
                    and _pending_pay is not None
                    and _pending_pay > refresh_date
                ):
                    # Normalize the index first: Yahoo history can be tz-aware,
                    # which would otherwise raise when compared to a naive stamp.
                    div_series = _app._ensure_naive_datetime_index(div_series)
                    div_series = div_series[div_series.index < pd.Timestamp(_pending_ex)]
            close_series = close_history.get(t)
            has_dividend_history = div_series is not None and not div_series.empty

            if (
                is_drip
                and has_dividend_history
                and close_series is not None
            ):
                drip_start = import_date or purchase_date or None
                drip_result = _app._simulate_drip_refresh(
                    div_series,
                    close_series,
                    base_qty,
                    start_date=drip_start,
                )
                drip_shares = drip_result["drip_shares"]
                drip_total_divs = drip_result["drip_total_divs"]
                ytd_divs = drip_result["ytd_divs"]
                current_month_income = drip_result["current_month_income"]
                if pid in positions_managed_ids:
                    # Broker-managed account: the position feed owns the share
                    # count, and reinvested shares/cash are rebuilt from the
                    # imported transaction history
                    # (_refresh_drip_tracking_from_transactions). Use the
                    # simulated income figures above, but never simulate the
                    # quantity or overwrite the DRIP-tracking columns here —
                    # that would double-count against the broker feed and wipe
                    # the lifetime reinvestment totals.
                    pass
                else:
                    qty = drip_result["quantity"]
                    if drip_result["event_count"] > 0:
                        sets.extend(["quantity = ?", "base_quantity = ?",
                                     "shares_bought_from_dividend = ?",
                                     "total_cash_reinvested = ?"])
                        vals.extend([round(qty, 6), base_qty,
                                     round(drip_shares, 6),
                                     round(drip_total_divs, 2)])
                        purchase_value = (base_qty * price_paid) + drip_total_divs
                        sets.append("purchase_value = ?")
                        vals.append(round(purchase_value, 2))
                    elif qty != base_qty:
                        # No new DRIP dividends since import — reset to base
                        qty = base_qty
                        sets.extend(["quantity = ?", "base_quantity = ?",
                                     "shares_bought_from_dividend = ?",
                                     "total_cash_reinvested = ?"])
                        vals.extend([base_qty, base_qty, 0, 0])
                        purchase_value = base_qty * price_paid
                        sets.append("purchase_value = ?")
                        vals.append(round(purchase_value, 2))
            elif not is_drip and qty != base_qty:
                # reinvest changed from Y to N — clear accumulated DRIP shares
                qty = base_qty
                sets.extend(["quantity = ?", "shares_bought_from_dividend = ?",
                             "total_cash_reinvested = ?"])
                vals.extend([round(base_qty, 6), 0, 0])
                purchase_value = base_qty * price_paid
                sets.append("purchase_value = ?")
                vals.append(round(purchase_value, 2))

            if new_price:
                current_value = new_price * qty
                gain = current_value - purchase_value if purchase_value else 0
                gain_pct = (gain / purchase_value) if purchase_value else 0
                sets.extend(["current_price = ?", "current_value = ?", "gain_or_loss = ?",
                             "gain_or_loss_percentage = ?", "percent_change = ?"])
                vals.extend([new_price, current_value, gain, gain_pct, gain_pct])

            # Distributions paid since the broker file. Only a broker-synced
            # account needs this: a manual portfolio's DRIP is simulated into
            # its quantity above, and its cash dividends count as income that
            # left, not value. Money-market funds are cash already.
            dist_value = 0.0
            dist_detail = None
            dist_write = True
            if pid in positions_managed_ids and not _app._is_money_market_holding(
                {"ticker": t, "description": h.get("description")}
            ):
                cash_as_of, shares_as_of = _app._distribution_baselines(
                    h, managed_cash_profiles.get(pid)
                )
                dist_as_of = shares_as_of if is_drip else cash_as_of
                if dist_as_of is not None and not snapshot.get("known"):
                    # No dividend data from the market this run: keep the last
                    # estimate rather than read an outage as "nothing was paid".
                    # (snapshot_known can be set from stored income above; that
                    # carries no distribution dates to count from.)
                    dist_write = False
                elif dist_as_of is not None:
                    dist_freq = new_freq or old_freq
                    dist_events = _refresh_distribution_events(
                        t,
                        snapshot,
                        dist_freq,
                        h.get("description"),
                        actual_payment_history.get((pid, t), []),
                        dist_as_of - datetime.timedelta(days=_app.DISTRIBUTIONS_SINCE_FILE_LOOKBACK_DAYS),
                    )
                    dist_result = _app._distributions_since_broker_file(
                        dist_events,
                        qty,
                        is_drip=is_drip,
                        as_of=dist_as_of,
                        today=refresh_date,
                        close_series=close_history.get(t),
                        current_price=new_price or (
                            (float(h.get("current_value") or 0) / qty) if qty else None
                        ),
                        purchase_date=purchase_date or None,
                        broker_payments=reported_payments.get((pid, str(t).strip().upper())),
                        match_days=_app._distribution_window_days(dist_freq),
                    )
                    dist_value = dist_result["value"]
                    if dist_result["events"]:
                        dist_detail = json.dumps({
                            "since": dist_as_of.isoformat(),
                            "events": dist_result["events"],
                        })
            if dist_write:
                sets.extend(["dist_since_file_value = ?", "dist_since_file_detail = ?"])
                vals.extend([round(dist_value, 2), dist_detail])

            if snapshot_known or new_div or new_exdiv or new_freq:
                if old_exdiv and old_pay_date and (
                    old_exdiv != new_exdiv or old_pay_date != new_pay_date or (old_freq or "") != (new_freq or "")
                ):
                    try:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO dividend_schedule_history
                            (ticker, profile_id, ex_div_date, pay_date, frequency, source)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (t, pid, old_exdiv, old_pay_date, old_freq, "refresh"),
                        )
                    except Exception:
                        pass

                if new_div:
                    cur_freq = (new_freq or 'Q').upper()
                    if div_override_active or h["div_frequency_locked"]:
                        # A hand-typed amount or cadence owns the forward
                        # run-rate.  In particular, a weekly payer can have
                        # sparse or stale monthly-looking provider history;
                        # using that history here would leave the row labelled
                        # weekly while annualizing it 12 times.  The latest
                        # distribution must instead be annualized at the
                        # holding's saved cadence — unless it is a one-off
                        # special, which describes one payment, not the rate.
                        rate_div = new_div if div_override_active else (
                            _app._distribution_rate_amount(snapshot, new_div) or new_div
                        )
                        annual_div = rate_div * _refresh_frequency_multiplier(cur_freq)
                    else:
                        annual_div = _app._annual_dividend_per_share_from_snapshot(
                            snapshot,
                            cur_freq,
                        )
                        if not annual_div:
                            annual_div = new_div * _refresh_frequency_multiplier(cur_freq)
                    if preserve_income_estimate:
                        estim_annual = float(h.get("estim_payment_per_year") or 0)
                        estim_monthly = float(h.get("approx_monthly_income") or 0) or (
                            estim_annual / 12 if estim_annual else 0
                        )
                        purchase_total = float(purchase_value or (qty * price_paid) or 0)
                        current_total = float((new_price or 0) * qty) if new_price else float(h.get("current_value") or 0)
                        yoc = (estim_annual / purchase_total) if purchase_total else 0
                        cur_yield = (estim_annual / current_total) if current_total else 0
                    else:
                        yoc = (annual_div / price_paid) if price_paid else 0
                        cur_yield = (annual_div / new_price) if new_price else 0
                        estim_annual = annual_div * qty
                        estim_monthly = estim_annual / 12 if estim_annual else 0
                    sets.extend(["div = ?", "annual_yield_on_cost = ?", "current_annual_yield = ?",
                                 "estim_payment_per_year = ?", "approx_monthly_income = ?"])
                    vals.extend([new_div, yoc, cur_yield, estim_annual, estim_monthly])
                    if (
                        _refresh_num_changed(h["div"], new_div, tolerance=0.000001)
                        or _refresh_num_changed(h["estim_payment_per_year"], estim_annual)
                        or _refresh_num_changed(h["approx_monthly_income"], estim_monthly)
                    ):
                        dividend_row_updated = True
                else:
                    if preserve_income_estimate:
                        estim_annual = float(h.get("estim_payment_per_year") or 0)
                        estim_monthly = float(h.get("approx_monthly_income") or 0) or (
                            estim_annual / 12 if estim_annual else 0
                        )
                        purchase_total = float(purchase_value or (qty * price_paid) or 0)
                        current_total = float((new_price or 0) * qty) if new_price else float(h.get("current_value") or 0)
                        yoc = (estim_annual / purchase_total) if purchase_total else 0
                        cur_yield = (estim_annual / current_total) if current_total else 0
                        sets.extend(["div = ?", "annual_yield_on_cost = ?", "current_annual_yield = ?",
                                     "estim_payment_per_year = ?", "approx_monthly_income = ?"])
                        vals.extend([0, yoc, cur_yield, estim_annual, estim_monthly])
                        if (
                            _refresh_num_changed(h["div"], 0, tolerance=0.000001)
                            or _refresh_num_changed(h["estim_payment_per_year"], estim_annual)
                            or _refresh_num_changed(h["approx_monthly_income"], estim_monthly)
                        ):
                            dividend_row_updated = True
                    else:
                        sets.extend(["div = ?", "annual_yield_on_cost = ?", "current_annual_yield = ?",
                                     "estim_payment_per_year = ?", "approx_monthly_income = ?"])
                        vals.extend([0, 0, 0, 0, 0])
                        if (
                            _refresh_num_changed(h["div"], 0, tolerance=0.000001)
                            or _refresh_num_changed(h["estim_payment_per_year"], 0)
                            or _refresh_num_changed(h["approx_monthly_income"], 0)
                        ):
                            dividend_row_updated = True

                sets.append("ex_div_date = ?")
                vals.append(new_exdiv)
                sets.append("div_pay_date = ?")
                vals.append(new_pay_date)

                sets.append("div_frequency = ?")
                vals.append(new_freq)
                if (
                    _refresh_text_changed(old_exdiv, new_exdiv)
                    or _refresh_text_changed(old_pay_date, new_pay_date)
                    or _refresh_text_changed(old_freq, new_freq)
                ):
                    dividend_row_updated = True

            # Actual YTD and current-month dividends from yfinance history,
            # filtered to only include dividends on or after purchase_date.
            # Uses DRIP-adjusted qty for accurate income calculation.
            if snapshot_known and has_dividend_history and not is_drip:
                div_series = _app._ensure_naive_datetime_index(div_series)
                jan1 = pd.Timestamp(_dt.now().year, 1, 1)
                today = pd.Timestamp(_dt.now().date())
                first_of_month = pd.Timestamp(today.year, today.month, 1)
                start = jan1
                if purchase_date:
                    try:
                        pdt = pd.Timestamp(purchase_date)
                        if pdt > start:
                            start = pdt
                    except Exception:
                        pass
                ytd = div_series[(div_series.index >= start) & (div_series.index <= today)]
                curmo_start = max(first_of_month, start)
                curmo = div_series[(div_series.index >= curmo_start) & (div_series.index <= today)]
                ytd_divs = round(float(ytd.sum()) * qty, 2) if not ytd.empty else 0
                current_month_income = round(float(curmo.sum()) * qty, 2) if not curmo.empty else 0

            if snapshot_known and (
                has_dividend_history
                or (not has_dividend and not existing_dividend_hint.get(t))
            ):
                next_ytd_divs = round(ytd_divs, 2)
                next_current_month_income = round(current_month_income, 2)
                if (
                    _refresh_num_changed(h["ytd_divs"], next_ytd_divs)
                    or _refresh_num_changed(h["current_month_income"], next_current_month_income)
                ):
                    dividend_row_updated = True
                sets.append("ytd_divs = ?")
                vals.append(next_ytd_divs)
                sets.append("current_month_income = ?")
                vals.append(next_current_month_income)

            effective_div = new_div if snapshot_known else h["div"]
            effective_exdiv = new_exdiv if snapshot_known else old_exdiv
            raw_dividend_paid = _app._current_dividend_paid(qty, effective_div)
            eligible_for_current_dividend = _app._holding_eligible_for_current_dividend(
                purchase_date,
                effective_exdiv,
            )
            expected_pay_date = _refresh_expected_pay_date(
                effective_exdiv,
                new_pay_date if snapshot_known else old_pay_date,
                new_freq if snapshot_known else old_freq,
                ticker=t,
                description=h.get("description"),
                payment_history=actual_payment_history.get((pid, t), []),
                pay_date_confirmed=bool(snapshot.get("pay_date_confirmed")),
            )
            # dividend_paid is cash actually received for the current
            # distribution, so it stays $0 until the pay date arrives — a fund
            # can trade ex-dividend several days before it pays. When neither a
            # pay nor ex date is known we can't gate, so fall back to the prior
            # ex-date eligibility rather than zeroing a holding of unknown timing.
            pay_date_reached = expected_pay_date is None or expected_pay_date <= refresh_date
            next_dividend_paid = (
                raw_dividend_paid
                if (eligible_for_current_dividend and pay_date_reached)
                else 0.0
            )
            if _refresh_num_changed(h["dividend_paid"], next_dividend_paid):
                dividend_row_updated = True
            sets.append("dividend_paid = ?")
            vals.append(next_dividend_paid)

            if (
                expected_pay_date is not None
                and refresh_month_start <= expected_pay_date <= refresh_date
                and raw_dividend_paid > 0
            ):
                if eligible_for_current_dividend:
                    distributions_today_by_profile.setdefault(pid, []).append({
                        "ticker": t,
                        "amount": round(float(next_dividend_paid), 2),
                        "div": round(float(effective_div or 0), 6),
                        "quantity": round(float(qty or 0), 6),
                        "frequency": (new_freq if snapshot_known else old_freq) or "",
                        "pay_date": expected_pay_date.isoformat(),
                    })
                else:
                    ineligible_refresh_payments_by_profile.setdefault(pid, []).append({
                        "ticker": t,
                        "pay_date": expected_pay_date.isoformat(),
                    })

            if sets:
                vals.extend([t, pid])
                conn.execute(
                    f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
                    vals,
                )
                updated += 1
                if dividend_row_updated:
                    dividend_updates += 1
                    dividend_updates_by_profile[pid] = dividend_updates_by_profile.get(pid, 0) + 1
                updated_pids.add(pid)
            h["qty"] = qty

    for pid, distributions in distributions_today_by_profile.items():
        for item in distributions:
            ticker = item["ticker"]
            pay_date = item["pay_date"]
            amount = float(item["amount"] or 0)
            if amount <= 0:
                continue
            notes = (
                f"Recorded by Refresh Prices & Divs; div/share {item['div']}; "
                f"quantity {item['quantity']}; frequency {item['frequency'] or 'unknown'}"
            )
            rounded_amount = round(amount, 2)
            # Match the whole distribution period rather than the exact pay date.
            # The projected date moves between refreshes as the fund declares it,
            # so date-keyed dedupe files each projection of one distribution as a
            # separate payment, and stacks those on top of the broker's real row.
            period_rows = _app._find_distribution_period_rows(
                conn, ticker, pid, pay_date, item["frequency"]
            )
            estimates = [r for r in period_rows if _app._is_refresh_estimate_row(r)]
            actual = next((r for r in period_rows if not _app._is_refresh_estimate_row(r)), None)
            if actual:
                # A real payment already covers this distribution. Never estimate
                # over recorded cash, and clear projections it supersedes.
                for stale in estimates:
                    conn.execute("DELETE FROM dividend_payments WHERE id = ?", (stale["id"],))
                history_payments_existing_by_profile[pid] = history_payments_existing_by_profile.get(pid, 0) + 1
                continue
            if estimates:
                # Keep one projection per distribution and move it onto the
                # current date; drop any extras left by earlier refreshes.
                keep = estimates[0]
                for stale in estimates[1:]:
                    conn.execute("DELETE FROM dividend_payments WHERE id = ?", (stale["id"],))
                existing_amount = round(float(keep["amount"] or 0), 2)
                if (
                    keep["payment_date"] != pay_date
                    or existing_amount != rounded_amount
                    or (keep["notes"] or "") != notes
                ):
                    conn.execute(
                        "UPDATE dividend_payments SET payment_date = ?, amount = ?, notes = ? WHERE id = ?",
                        (pay_date, rounded_amount, notes, keep["id"]),
                    )
                    history_payments_recorded_by_profile[pid] = history_payments_recorded_by_profile.get(pid, 0) + 1
                    history_payments_updated_by_profile[pid] = history_payments_updated_by_profile.get(pid, 0) + 1
                else:
                    history_payments_existing_by_profile[pid] = history_payments_existing_by_profile.get(pid, 0) + 1
                continue
            conn.execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (ticker, pid, pay_date, round(amount, 2), "refresh_estimate", notes),
            )
            history_payments_recorded_by_profile[pid] = history_payments_recorded_by_profile.get(pid, 0) + 1
            history_payments_inserted_by_profile[pid] = history_payments_inserted_by_profile.get(pid, 0) + 1

    for pid, payments in ineligible_refresh_payments_by_profile.items():
        for item in payments:
            conn.execute(
                "DELETE FROM dividend_payments "
                "WHERE ticker = ? AND profile_id = ? AND payment_date = ? AND source = ?",
                (item["ticker"], pid, item["pay_date"], _app.REFRESH_ESTIMATE_DIVIDEND_SOURCE),
            )

    # The accrual timestamp alone cannot distinguish a failed quote from a
    # successful one. Keep the actual result alongside the prices we commit.
    price_dates = {
        ticker: pd.Timestamp(series.index[-1]).date().isoformat()
        for ticker, series in close_history.items() if len(series)
    }
    conn.executemany("DELETE FROM holding_refresh_status WHERE profile_id = ?",
                     [(pid,) for pid in source_pids])
    conn.executemany(
        """INSERT INTO holding_refresh_status
           (profile_id, ticker, checked_at, price, price_date, dividends_known)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [(pid, t, checked_at,
          price_map.get(t) if t in price_map else (backup_prices.get((pid, t)) or {}).get("price"),
          price_dates.get(t) if t in price_map else (backup_prices.get((pid, t)) or {}).get("as_of"),
          bool(div_snapshot_map[t].get("known"))) for pid, t in holding_map],
    )

    # Dividend dates belong to the fund: carry the dates just fetched to the
    # accounts this refresh did not cover, so no account shows an older
    # schedule for the same fund.
    # Their derived tables are rebuilt below with the refreshed accounts'.
    updated_pids.update(_app._share_latest_dividend_dates(conn))

    # Save last-refresh timestamps for next refresh's accrual calculation
    now_iso = _dt.now().isoformat()
    for pid in source_pids:
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (f"last_refresh_{pid}", now_iso),
        )
    if description_updates:
        conn.executemany(
            "UPDATE all_account_info SET description = ? WHERE ticker = ? AND profile_id = ? "
            "AND (description = ? OR description IS NULL OR description = '')",
            description_updates,
        )

    # Year-to-date dividends come from the payment ledger wherever the account's
    # payments are recorded. The figure computed above from market data and
    # today's share count is wrong whenever shares changed during the year, and
    # for a reinvesting holding it only counts payments since the last import
    # (a reinvesting holding showed $0 for a year of recorded payments). It stays
    # for holdings with no recorded payments. Runs after this refresh's
    # estimates are written so a payment made since the last import counts.
    recorded_ytd = _app._recorded_ytd_dividends(conn, list(holding_map))
    if recorded_ytd:
        conn.executemany(
            "UPDATE all_account_info SET ytd_divs = ? "
            "WHERE UPPER(TRIM(ticker)) = ? AND profile_id = ?",
            [(ytd, ticker, pid) for (pid, ticker), ytd in recorded_ytd.items()],
        )

    conn.commit()

    # Update derived tables for all affected profiles
    for pid in updated_pids:
        _app.populate_holdings(pid)
        _app.populate_dividends(pid)

    placeholders = ",".join("?" * len(source_pids))
    account_value_row = conn.execute(
        f"""SELECT
                COALESCE((
                    SELECT SUM(current_value + COALESCE(dist_since_file_value, 0))
                    FROM all_account_info
                    WHERE profile_id IN ({placeholders}) AND quantity > 0
                ), 0)
                +
                COALESCE((
                    SELECT SUM(cash_value)
                    FROM profiles
                    WHERE id IN ({placeholders})
                ), 0)""",
        [*source_pids, *source_pids],
    ).fetchone()
    account_current_value = float(account_value_row[0] if account_value_row else 0)
    daily_change = _portfolio_daily_price_change(
        holding_map,
        day_change_history,
        source_pids,
        account_current_value=account_current_value,
        sessions=session_report.get("sessions"),
    )
    conn.close()
    _app._clear_dividend_event_caches()

    # Sync Owner only when the refresh touched an Owner source account,
    # or when the Owner page itself initiated the refresh.
    if scope == "owner" or refreshed_owner_source:
        _app._auto_reconcile_owner()

    refreshed_rows = sum(1 for key in holding_map if key[0] in source_pids)
    if scope == "owner":
        msg = f"Refreshed {refreshed_rows} holdings across {len(source_pids)} Owner source portfolios."
    elif scope == "aggregate":
        msg = f"Refreshed {refreshed_rows} holdings across {len(source_pids)} Aggregate member portfolios."
    else:
        msg = f"Refreshed {refreshed_rows} holdings in {_app._get_profile_name(selected_profile_id)}."
    if price_stale:
        latest_session = session_report["sessions"][1]
        stale_names = sorted(price_stale)
        shown = ", ".join(stale_names[:5])
        more = len(stale_names) - 5
        msg += (
            f" {len(stale_names)} holding{'' if len(stale_names) == 1 else 's'} kept an "
            f"earlier close because Yahoo has no {latest_session:%b} {latest_session.day} "
            f"price yet: {shown}{f', +{more} more' if more > 0 else ''}."
        )
    if extended_applied:
        msg += (
            f" {len(extended_applied)} holding{'' if len(extended_applied) == 1 else 's'} "
            "priced from extended-hours trades."
        )
    if backup_prices:
        backed = sorted({t for _pid, t in backup_prices})
        msg += (
            f" {len(backup_prices)} holding{'' if len(backup_prices) == 1 else 's'} had no market price "
            f"and used Schwab's, through SnapTrade: {', '.join(backed[:5])}"
            f"{f', +{len(backed) - 5} more' if len(backed) > 5 else ''}."
        )
    if backup_note:
        msg += f" SnapTrade backup: {backup_note}"
    dividend_update_accounts = [
        {
            "profile_id": pid,
            "name": refresh_profile_names.get(pid) or f"Profile {pid}",
            "dividend_updates": dividend_updates_by_profile.get(pid, 0),
            "accrued_dividends": round(accrued_divs_by_profile.get(pid, 0.0), 2),
            "days_since_last_refresh": round(days_since_refresh_by_profile.get(pid, 0.0), 1)
            if pid in days_since_refresh_by_profile
            else None,
            "distributions_today": sorted(
                distributions_today_by_profile.get(pid, []),
                key=lambda item: item["ticker"],
            ),
            "history_payments_recorded": history_payments_recorded_by_profile.get(pid, 0),
            "history_payments_inserted": history_payments_inserted_by_profile.get(pid, 0),
            "history_payments_updated": history_payments_updated_by_profile.get(pid, 0),
            "history_payments_existing": history_payments_existing_by_profile.get(pid, 0),
        }
        for pid in source_pids
    ]
    return jsonify({
        "updated": updated,
        "dividend_updates": dividend_updates,
        "dividend_update_accounts": dividend_update_accounts,
        "daily_change": daily_change,
        "refresh_date": refresh_date.isoformat(),
        "message": msg,
        "price_failures": price_failures,
        "price_stale": price_stale,
        "price_complete": not price_failures and not price_stale,
        "extended_hours_enabled": extended_enabled,
        "extended_hours_applied": sorted(extended_applied),
        "price_backup": [
            {"profile_id": pid, "ticker": t, "source": "snaptrade", "as_of": found["as_of"]}
            for (pid, t), found in sorted(backup_prices.items())
        ],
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
