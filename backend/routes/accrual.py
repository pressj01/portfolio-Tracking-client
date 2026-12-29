"""Accrual summary

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import bisect
import datetime
import json
import math
import re
import sqlite3
import time
import guardrails

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Accrual summary (dividends earned since last refresh) ─────────────────────

@_route("/api/holdings/accrual-summary", methods=["GET"])
def get_accrual_summary():
    """Return estimated dividends accrued since last refresh, per source account."""
    from datetime import datetime as _dt2, date as _date
    conn = _app.get_connection()
    refresh_info = _app._get_refresh_target_info(conn)
    source_pids = refresh_info["source_profile_ids"]

    profile_name_rows = conn.execute(
        "SELECT id, name FROM profiles WHERE id IN ({})".format(",".join("?" * len(source_pids))),
        source_pids,
    ).fetchall()
    profile_names = {r["id"]: r["name"] for r in profile_name_rows}

    freq_days_map = {"W": 7.0, "M": 30.44, "Q": 91.25, "SA": 182.5, "A": 365.0}
    today = _date.today()

    def _parse_date(s):
        if not s:
            return None
        for fmt in ("%m/%d/%y", "%m/%d/%Y", "%Y-%m-%d"):
            try:
                return _dt2.strptime(s.strip(), fmt).date()
            except Exception:
                pass
        return None

    accounts = []
    for pid in source_pids:
        try:
            calendar_holdings = _app._dividend_calendar_holdings_for_view(conn, False, [pid])
            calendar_by_ticker = {
                holding["ticker"]: holding for holding in calendar_holdings
            }
        except Exception:
            calendar_by_ticker = {}
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (f"last_refresh_{pid}",)
        ).fetchone()
        last_refresh_dt = None
        if row and row[0]:
            try:
                last_refresh_dt = _dt2.fromisoformat(row[0])
            except Exception:
                pass

        days_elapsed = None
        accrued = 0.0
        confirmed_payments = 0
        payment_details = []
        if last_refresh_dt:
            days_elapsed = max(0.0, (_dt2.now() - last_refresh_dt).total_seconds() / 86400.0)
            last_refresh_date = last_refresh_dt.date()
            holdings = conn.execute(
                "SELECT ticker, div, quantity, div_frequency, ex_div_date FROM all_account_info "
                "WHERE profile_id = ? AND quantity > 0",
                (pid,),
            ).fetchall()
            for h in holdings:
                div = float(h["div"] or 0)
                qty = float(h["quantity"] or 0)
                if div <= 0 or qty <= 0:
                    continue
                freq = (h["div_frequency"] or "Q").upper()
                fd = freq_days_map.get(freq, 91.25)
                # Use the canonical issuer/history-aware schedule for exact
                # distributions and retain cadence accrual only as a fallback.
                ex_date = _parse_date(h["ex_div_date"] or "")
                confirmed = False
                calendar_holding = calendar_by_ticker.get(h["ticker"])
                resolved_event = None
                if ex_date:
                    fallback_pay = _app._estimate_dividend_pay_from_pattern(
                        ex_date,
                        freq=freq,
                        ticker=h["ticker"],
                        description=(calendar_holding or {}).get("description"),
                    )
                    if fallback_pay is not None:
                        event = {
                            "ticker": h["ticker"],
                            "date": ex_date.isoformat(),
                            "pay_date": fallback_pay.date().isoformat(),
                            "pay_estimated": True,
                        }
                        resolved_event = _app._apply_payment_history_to_calendar_events(
                            [calendar_holding] if calendar_holding else [],
                            [event],
                        )[0]
                resolved_pay = _parse_date(
                    resolved_event.get("pay_date") if resolved_event else None
                )
                resolved_ex = _parse_date(
                    resolved_event.get("date") if resolved_event else None
                ) or ex_date
                if resolved_pay:
                    expected_pay = resolved_pay
                    if last_refresh_date <= expected_pay <= today:
                        amount = div * qty
                        accrued += amount
                        confirmed_payments += 1
                        payment_details.append({
                            "ticker": h["ticker"],
                            "expected_pay_date": expected_pay.isoformat(),
                            "ex_div_date": resolved_ex.isoformat() if resolved_ex else None,
                            "amount": round(amount, 2),
                            "div_per_share": round(div, 6),
                            "shares": round(qty, 6),
                        })
                        confirmed = True
                if not confirmed and fd > 0:
                    accrued += div * qty * (days_elapsed / fd)

        accounts.append({
            "profile_id": pid,
            "name": profile_names.get(pid) or f"Profile {pid}",
            "accrued_dividends": round(accrued, 2),
            "confirmed_payments": confirmed_payments,
            "payment_details": sorted(
                payment_details,
                key=lambda p: (p["expected_pay_date"], p["ticker"]),
            ),
            "days_since_last_refresh": round(days_elapsed, 1) if days_elapsed is not None else None,
            "last_refresh": last_refresh_dt.isoformat() if last_refresh_dt else None,
        })

    conn.close()
    return jsonify({"accounts": accounts})


# Action Center

def _action_iso_date(value):
    if not value:
        return None
    if isinstance(value, datetime.date):
        return value.isoformat()
    raw = str(value).strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def _action_days_from_today(value, today):
    iso = _action_iso_date(value)
    if not iso:
        return None, None
    try:
        dt = datetime.date.fromisoformat(iso)
    except ValueError:
        return None, None
    return iso, (dt - today).days


def _action_money(value):
    return f"${float(value or 0):,.2f}"


def _action_center_payment_estimate(holding):
    """Cash a single upcoming distribution should deposit for this holding."""
    def num(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    per_payment = num(holding.get("div")) * num(holding.get("quantity"))
    if per_payment > 0:
        return per_payment
    annual = num(holding.get("estim_payment_per_year")) or num(holding.get("approx_monthly_income")) * 12
    if annual <= 0:
        return 0.0
    per_year = {"52": 52, "W": 52, "M": 12, "Q": 4, "SA": 2, "S": 2, "A": 1}.get(
        str(holding.get("div_frequency") or "").strip().upper(), 12
    )
    return annual / per_year


def _action_pct(value, digits=1):
    return f"{float(value or 0):.{digits}f}%"


def _action_item(items, kind, priority, title, detail, route, **extra):
    priority_rank = {"critical": 0, "warning": 1, "info": 2, "success": 3}
    items.append({
        "id": extra.pop("id", f"{kind}-{len(items) + 1}"),
        "can_complete": bool(extra.pop("can_complete", False)),
        "kind": kind,
        "priority": priority,
        "priority_rank": priority_rank.get(priority, 9),
        "title": title,
        "detail": detail,
        "route": route,
        **extra,
    })


# A forecast differs materially from receipts when the month's payments miss
# it by at least this much in dollars and as a share of the larger amount.
FORECAST_GAP_MIN = 10.0
FORECAST_GAP_SHARE = 0.10


def _forecast_gap_rows(report):
    """The latest complete Forecast Accuracy month, and its tickers whose
    receipts differ materially from the saved forecast. A ticker bought or sold
    after the forecast was saved is left out: the forecast no longer applied."""
    month = next((m for m in report.get("months", []) if m.get("status") == "complete"), None)
    if not month:
        return None, []
    rows = []
    for row in month.get("rows", []):
        if row.get("trades"):
            continue
        expected = sum(cents for _, cents in row.get("expected", [])) / 100
        received = sum(cents for _, cents in row.get("received", [])) / 100
        diff = received - expected
        if abs(diff) >= max(FORECAST_GAP_MIN, FORECAST_GAP_SHARE * max(expected, received)):
            rows.append({"ticker": row["ticker"], "expected": expected, "received": received, "diff": diff})
    rows.sort(key=lambda r: (-abs(r["diff"]), r["ticker"]))
    return month, rows


def _action_center_profile_info(conn):
    is_agg, pids = _app.get_profile_filter()
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"SELECT id, name FROM profiles WHERE id IN ({placeholders})",
        pids,
    ).fetchall()
    names = {r["id"]: r["name"] for r in rows}
    profile_name = "Aggregate" if is_agg else names.get(pids[0], "Portfolio")
    return is_agg, pids, names, profile_name


def _action_center_scope_key(is_agg, pids):
    """Return the profile or aggregate scope that owns an action completion."""
    aggregate_id = _app._request_aggregate_id()
    if is_agg and aggregate_id is not None:
        return f"aggregate:{aggregate_id}"
    return f"profile:{int(pids[0]) if pids else 1}"


def _action_center_refresh_profile_ids(conn, is_agg, pids):
    """Return the accounts whose refresh timestamps should drive stale-data alerts."""
    if is_agg:
        return pids
    profile_id = int(pids[0]) if pids else 1
    if profile_id == 1:
        source_ids = _app._get_owner_source_profile_ids(conn)
        return source_ids or [1]
    return [profile_id]


def _action_center_option_followups(conn, is_agg, pids, today):
    """Open option trades that are past expiration or inside a 21-day roll window."""
    expired = []
    upcoming = []
    try:
        option_pids, _ = _app._option_trade_read_scope(conn, is_agg, pids)
        expired = _app.expired_open_legs(conn, option_pids, today=today)
        if not option_pids:
            return expired, upcoming
        placeholders = ",".join("?" * len(option_pids))
        horizon = (today + datetime.timedelta(days=21)).isoformat()
        today_iso = today.isoformat()
        rows = conn.execute(
            f"""SELECT t.id, t.underlying, t.strategy_type, t.profile_id,
                       MIN(substr(l.expiration, 1, 10)) AS expiration
                  FROM option_trades t
                  JOIN option_trade_legs l ON l.trade_id = t.id
                 WHERE t.profile_id IN ({placeholders})
                   AND t.status = 'OPEN'
                   AND l.status = 'OPEN'
                 GROUP BY t.id
                 ORDER BY expiration, t.underlying""",
            option_pids,
        ).fetchall()
        sql_expired = []
        for row in rows:
            expiration = str(row["expiration"] or "")[:10]
            if not expiration:
                continue
            payload = dict(row)
            if expiration < today_iso:
                sql_expired.append(payload)
            elif expiration <= horizon:
                upcoming.append(payload)
        if not expired:
            expired = sql_expired
    except sqlite3.OperationalError:
        return expired, None
    return expired, upcoming


_ESTIMATE_COVERAGE_WINDOW_DAYS = 35
_ESTIMATE_COVERAGE_SETTLE_DAYS = 3


def _broker_import_covers_pay_date(actual_dates, pay_iso):
    """True when an account's imported payments span ``pay_iso``.

    ``actual_dates`` is the sorted ISO dates of the account's real (imported)
    payments. Real payments both shortly before the pay date and a few days
    after it mean the imported history runs across that date, so a projection
    still standing there was never paid rather than still on its way.
    """
    if not actual_dates:
        return False
    pay = datetime.date.fromisoformat(pay_iso)
    window = datetime.timedelta(days=_ESTIMATE_COVERAGE_WINDOW_DAYS)
    before_lo = (pay - window).isoformat()
    after_lo = (pay + datetime.timedelta(days=_ESTIMATE_COVERAGE_SETTLE_DAYS)).isoformat()
    after_hi = (pay + window).isoformat()
    i = bisect.bisect_left(actual_dates, before_lo)
    has_before = i < len(actual_dates) and actual_dates[i] <= pay_iso
    j = bisect.bisect_left(actual_dates, after_lo)
    has_after = j < len(actual_dates) and actual_dates[j] <= after_hi
    return has_before and has_after


def _action_center_unconfirmed_estimates(conn, pids, today):
    """Refresh-estimate dividend rows whose pay date has already passed.

    A projection whose date the account's broker imports already cover is
    left out: the imports would have replaced it with the real payment, so
    the broker never paid it (the position was sold before it went ex, or
    the holding row was stale when Refresh projected it). Those are not
    deposits waiting to be confirmed.
    """
    if not pids:
        return []
    placeholders = ",".join("?" * len(pids))
    non_actual = ",".join("?" * len(_app._DISTRIBUTION_NON_ACTUAL_SOURCES))
    try:
        rows = conn.execute(
            f"""SELECT ticker, profile_id, payment_date, amount
                  FROM dividend_payments
                 WHERE profile_id IN ({placeholders})
                   AND LOWER(COALESCE(source, '')) = 'refresh_estimate'""",
            pids,
        ).fetchall()
        actual_rows = conn.execute(
            f"""SELECT DISTINCT profile_id, payment_date
                  FROM dividend_payments
                 WHERE profile_id IN ({placeholders})
                   AND LOWER(COALESCE(source, '')) NOT IN ({non_actual})""",
            [*pids, *_app._DISTRIBUTION_NON_ACTUAL_SOURCES],
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    actual_dates_by_pid = {}
    for row in actual_rows:
        iso = _action_iso_date(row["payment_date"])
        if iso:
            actual_dates_by_pid.setdefault(row["profile_id"], []).append(iso)
    for dates in actual_dates_by_pid.values():
        dates.sort()
    today_iso = today.isoformat()
    past = []
    for row in rows:
        iso = _action_iso_date(row["payment_date"])
        if iso and iso < today_iso:
            if _broker_import_covers_pay_date(actual_dates_by_pid.get(row["profile_id"]), iso):
                continue
            past.append({
                "ticker": row["ticker"],
                "profile_id": row["profile_id"],
                "payment_date": iso,
                "amount": float(row["amount"] or 0),
            })
    past.sort(key=lambda item: (item["payment_date"], item["ticker"]))
    return past


def _action_center_etf_closure_rows(conn, holdings, assets_out=None):
    """Flag held ETFs whose size and age carry closure risk.

    Same rating as the dashboard: catalog assets, a live NEOS figure when we
    have one, and a saved Yahoo quote for ETFs the catalog does not list.
    Funds under a year old are not flagged.
    """
    tickers = sorted({str(h.get("ticker") or "").strip().upper() for h in holdings if h.get("ticker")})
    if not tickers:
        return []
    facts = _app._etf_provider_fund_facts(conn, tickers)
    try:
        facts = _app._overlay_neos_fund_facts(facts, tickers)
    except Exception:
        pass
    risks = _app._ticker_closure_risk_from_local_sources(tickers, facts)
    flagged = []
    for ticker, risk in risks.items():
        if not isinstance(risk, dict):
            continue
        try:
            aum = float(risk.get("aum"))
        except (TypeError, ValueError):
            aum = None
        if aum is not None and math.isfinite(aum) and aum > 0 and assets_out is not None:
            assets_out[ticker] = aum
        if risk.get("tier") not in {"high", "elevated", "watch"}:
            continue
        flagged.append({
            "ticker": ticker,
            "aum": aum,
            "tier": risk.get("tier"),
        })
    rank = {"high": 3, "elevated": 2, "watch": 1}
    flagged.sort(key=lambda item: (-rank.get(item["tier"], 0), item["aum"] or 0, item["ticker"]))
    return flagged


def _action_center_cef_discount_rows(holdings, discounts_out=None):
    """CEF Connect discounts/premiums for tickers currently held."""
    held = {str(h.get("ticker") or "").strip().upper() for h in holdings if h.get("ticker")}
    if not held:
        return []
    try:
        cef_map = _app._cef_row_map()
    except Exception:
        return []
    flagged = []
    for ticker in held:
        row = cef_map.get(ticker) or {}
        discount = row.get("premium_discount")
        try:
            discount = float(discount)
        except (TypeError, ValueError):
            continue
        if discounts_out is not None and math.isfinite(discount):
            discounts_out[ticker] = -discount
        if discount <= -10 or discount >= 8:
            flagged.append({
                "ticker": ticker,
                "premium_discount": discount,
                "nav": row.get("nav"),
            })
    flagged.sort(key=lambda item: abs(item["premium_discount"]), reverse=True)
    return flagged


def _action_center_nav_erosion_rows(holdings, profile_ids):
    """Legacy price/payout screen results requiring published-NAV verification."""
    held = {str(h.get("ticker") or "").strip().upper() for h in holdings if h.get("ticker")}
    scoped_profile_ids = {int(pid) for pid in profile_ids if pid is not None}
    if not held or not scoped_profile_ids:
        return []
    now = time.time()
    ttl = vars(_app).get("_PORTFOLIO_SUMMARY_TTL_SEC", 15 * 60)
    latest_by_profile = {}
    for cache_key, entry in _app._PORTFOLIO_COVERAGE_CACHE.items():
        if not entry:
            continue
        try:
            cache_profile_id = int(cache_key[0])
        except (TypeError, ValueError, IndexError):
            continue
        if cache_profile_id not in scoped_profile_ids:
            continue
        ts, payload = entry
        if now - ts > ttl:
            continue
        previous = latest_by_profile.get(cache_profile_id)
        if previous is None or ts >= previous[0]:
            latest_by_profile[cache_profile_id] = (ts, payload)
    high_by_ticker = {}
    for _ts, payload in latest_by_profile.values():
        for row in payload.get("results") or []:
            ticker = str(row.get("ticker") or "").strip().upper()
            if ticker not in held:
                continue
            if str(row.get("nav_erosion_severity") or "").strip().lower() != "high":
                continue
            high_by_ticker[ticker] = {
                "ticker": ticker,
                "coverage_ratio": row.get("coverage_ratio"),
                "price_change_pct": row.get("price_change_pct"),
            }
    high = list(high_by_ticker.values())
    high.sort(key=lambda item: item["ticker"])
    return high


def _visit_signals(conn, holdings, events, drift_rows, rolls, rules):
    """Small, portfolio-scoped readings before the Action Center display limit."""
    symbols = sorted({h["ticker"].strip().upper() for h in holdings if h["ticker"]})
    health = {}
    if symbols:
        marks = ",".join("?" * len(symbols))
        try:
            for ticker, status, day in conn.execute(
                f"SELECT ticker, status, MAX(observed_on) FROM distribution_health_log "
                f"WHERE ticker IN ({marks}) GROUP BY ticker", symbols
            ):
                health[ticker] = dict(ticker=ticker, status=status, day=day)
        except sqlite3.OperationalError:
            health = None

    payouts = None if events is None else {
        f"{e['ticker']}:{e['date']}": dict(ticker=e["ticker"], day=e["date"], amount=e["amount"])
        for e in events if e.get("ticker") in symbols and e.get("date")
        and e.get("amount_estimated") is False and e.get("amount") is not None
    }
    limits = {
        f"category:{category}": dict(category=category, direction="over" if drift > 0 else "under",
                                    target=target, actual=round(actual, 2))
        for _, drift, category, actual, target, _ in drift_rows
    }
    for rule in rules:
        if rule["metric"] in ("weight", "income_share"):
            for ticker in rule.get("hit_tickers", []):
                limits[f"rule:{rule['id']}:{ticker}"] = dict(
                    ticker=ticker, metric=rule["metric"], target=rule["threshold"])
    options = None if rolls is None else {
        str(r["id"]): dict(ticker=r["underlying"], day=r["expiration"]) for r in rolls
    }
    return dict(payouts=payouts, health=health, limits=limits, options=options)


@_route("/api/action-center", methods=["GET"])
def action_center():
    """Return prioritized portfolio follow-up items assembled from existing data."""
    today = datetime.date.today()
    limit = None if request.args.get("inbox") == "1" else max(1, min(50, int(request.args.get("limit", 50))))
    conn = _app.get_connection()
    try:
        is_agg, pids, profile_names, profile_name = _action_center_profile_info(conn)
        placeholders = ",".join("?" * len(pids))
        items = []

        holding_rows = conn.execute(
            f"""SELECT a.ticker, a.profile_id, a.description, a.quantity,
                       a.current_value, a.purchase_value, a.gain_or_loss_percentage,
                       a.approx_monthly_income, a.estim_payment_per_year,
                       a.current_annual_yield, a.div, a.div_frequency,
                       a.ex_div_date, a.div_pay_date, a.purchase_date,
                       a.dividend_actuals_source, a.import_date, a.nav_erosion_scope,
                       a.nav_benchmark_override, a.reinvest
                FROM all_account_info a
                WHERE a.profile_id IN ({placeholders})
                  AND COALESCE(a.quantity, 0) > 1e-9
                ORDER BY COALESCE(a.current_value, 0) DESC""",
            pids,
        ).fetchall()
        holdings = _app.rows_to_dicts(holding_rows)
        # Alerts and dollar impacts use the income the Dashboard shows.
        from routes import dividend_calendar
        planning = dividend_calendar.planning_income_for_view(conn, is_agg, pids)
        dividend_calendar.apportion_planning_income(holdings, planning)
        for h in holdings:
            if "trailing_estim_payment_per_year" in h and h.get("estim_payment_per_year") is not None:
                h["approx_monthly_income"] = float(h["estim_payment_per_year"]) / 12
        calendar_events = None
        try:
            calendar_holdings = _app._dividend_calendar_holdings_for_view(conn, is_agg, pids)
            calendar_events = _app._build_cal_events(calendar_holdings, is_agg, pids)
            _app._apply_resolved_pay_dates(holdings, calendar_events, "%Y-%m-%d")
        except Exception:
            pass
        total_value = sum(float(h.get("current_value") or 0) for h in holdings)
        total_monthly_income = sum(float(h.get("approx_monthly_income") or 0) for h in holdings)

        def affected(rows, annual=False):
            symbols = sorted({str(r["ticker"]).upper() for r in rows if r.get("ticker")})
            key = "estim_payment_per_year" if annual else "current_value"
            value = sum(float(h.get(key) or 0) for h in holdings
                        if str(h["ticker"]).upper() in symbols)
            return dict(tickers=symbols, impact=round(value, 2),
                        impact_label="Annual income" if annual else "Position value")

        refresh_pids = _action_center_refresh_profile_ids(conn, is_agg, pids)
        action_read_pids = list(dict.fromkeys([*pids, *refresh_pids]))
        missing_names = [pid for pid in refresh_pids if pid not in profile_names]
        if missing_names:
            name_placeholders = ",".join("?" * len(missing_names))
            name_rows = conn.execute(
                f"SELECT id, name FROM profiles WHERE id IN ({name_placeholders})",
                missing_names,
            ).fetchall()
            profile_names.update({r["id"]: r["name"] for r in name_rows})

        refresh_items = []
        for pid in refresh_pids:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (f"last_refresh_{pid}",),
            ).fetchone()
            last_refresh = row["value"] if row else None
            days = None
            if last_refresh:
                try:
                    days = (datetime.datetime.now() - datetime.datetime.fromisoformat(last_refresh)).days
                except ValueError:
                    days = None
            if days is None or days >= 3:
                refresh_items.append({
                    "profile_id": pid,
                    "name": profile_names.get(pid, f"Profile {pid}"),
                    "days": days,
                })
        if refresh_items:
            oldest = max((r["days"] for r in refresh_items if r["days"] is not None), default=None)
            label = "No refresh recorded" if oldest is None else f"Oldest refresh is {oldest} day{'s' if oldest != 1 else ''} old"
            _action_item(
                items,
                "data",
                "warning" if oldest is None or oldest >= 7 else "info",
                "Refresh market data",
                f"{len(refresh_items)} account{'s' if len(refresh_items) != 1 else ''} may be stale. {label}.",
                "/holdings",
                cta="Refresh Prices & Divs",
                action="refresh",
                metric=oldest,
                id="refresh-market-data",
            )

        stale_accounts = _app._stale_broker_import_accounts(conn, refresh_pids, today=today)
        if stale_accounts:
            names = ", ".join(
                f"{acct['name']} ({acct['days_since_import']} days)"
                for acct in stale_accounts[:4]
            )
            extra = len(stale_accounts) - 4
            if extra > 0:
                names += f", +{extra} more"
            title = (
                f"Re-import {stale_accounts[0]['name']} positions"
                if len(stale_accounts) == 1
                else f"Re-import {len(stale_accounts)} stale broker accounts"
            )
            _action_item(
                items,
                "data",
                "warning",
                title,
                "Broker-managed DRIP accounts have not been imported in over a month, "
                "so tracked share counts are drifting below the broker. A positions "
                f"snapshot import is required (transactions-only will not fix quantities): {names}.",
                "/import",
                cta="Open Import",
                metric=max(acct["days_since_import"] for acct in stale_accounts),
                id="stale-broker-import",
            )

        expired_legs, upcoming_rolls = _action_center_option_followups(conn, is_agg, pids, today)
        if expired_legs:
            tickers = []
            seen = set()
            for leg in expired_legs:
                name = str(leg.get("underlying") or "").upper()
                if name and name not in seen:
                    seen.add(name)
                    tickers.append(name)
            shown = ", ".join(tickers[:6])
            if len(tickers) > 6:
                shown += f", +{len(tickers) - 6} more"
            _action_item(
                items,
                "options",
                "warning",
                "Settle expired option trades",
                f"{len(expired_legs)} open option leg"
                f"{'' if len(expired_legs) == 1 else 's'} are past expiration "
                f"with no close recorded ({shown}). Record EXPIRE or a close so rolls and P/L stay honest.",
                "/option-trades",
                cta="Open Option Trades",
                metric=len(expired_legs),
                id="option-expired-open",
            )
        if upcoming_rolls:
            shown = ", ".join(
                f"{row['underlying']} {row['expiration']}"
                for row in upcoming_rolls[:5]
            )
            extra = len(upcoming_rolls) - 5
            if extra > 0:
                shown += f", +{extra} more"
            _action_item(
                items,
                "options",
                "info" if not expired_legs else "warning",
                "Option expirations and rolls due",
                f"{len(upcoming_rolls)} open trade"
                f"{'' if len(upcoming_rolls) == 1 else 's'} expire within 21 days: {shown}.",
                "/option-trades",
                cta="Open Option Trades",
                metric=len(upcoming_rolls),
                id="option-rolls-due",
            )

        # What open options would do if assigned: cash short puts could take,
        # shares short calls pledge, and calls in the money over an ex-date.
        # Saved holding prices only; the Action Center does not wait on quotes.
        try:
            import option_assignment as _oa
            calendar = _oa.calendar_for_view(conn, is_agg, pids, quote=False)
            for item_id, title, detail, metric in _oa.action_items(calendar):
                _action_item(
                    items,
                    "options",
                    "warning",
                    title,
                    detail,
                    "/option-assignment-calendar",
                    cta="Open Assignment Calendar",
                    metric=metric,
                    id=item_id,
                    **(dict(impact=metric, impact_label="Cash shortfall") if item_id == "option-put-cash-shortfall" else {}),
                )
        except Exception:
            _app.app.logger.warning("Action Center could not read the assignment calendar", exc_info=True)

        past_estimates = _action_center_unconfirmed_estimates(conn, action_read_pids, today)
        if past_estimates:
            total_amt = sum(item["amount"] for item in past_estimates)
            shown = ", ".join(
                f"{item['ticker']} {item['payment_date']}"
                for item in past_estimates[:5]
            )
            extra = len(past_estimates) - 5
            if extra > 0:
                shown += f", +{extra} more"
            _action_item(
                items,
                "dividend",
                "warning",
                "Confirm estimated dividend deposits",
                f"{len(past_estimates)} refresh estimate"
                f"{'' if len(past_estimates) == 1 else 's'} are past the pay date "
                f"({_action_money(total_amt)}) and still not replaced by a broker actual: {shown}.",
                "/dividend-ledger",
                cta="Open Dividend Ledger",
                metric=len(past_estimates),
                id="estimated-dividends-unconfirmed",
                impact=total_amt, impact_label="Unconfirmed payments", tickers=sorted({r["ticker"] for r in past_estimates}),
            )

        # Distribution forecasts that missed what was actually received in the
        # latest complete month of Forecast Accuracy.
        try:
            import income_forecasts
            forecast_ids = _app._cash_profile_ids_for_read(conn, is_agg, pids)
            report = income_forecasts.report(conn, forecast_ids, today, _app._distribution_coverage_contains_window)
            gap_month, gap_rows = _forecast_gap_rows(report)
            if gap_rows:
                combined = round(sum(abs(r["diff"]) for r in gap_rows), 2)
                top = gap_rows[0]
                label = datetime.date.fromisoformat(gap_month["month"] + "-01").strftime("%B %Y")
                count = len(gap_rows)
                _action_item(
                    items,
                    "income",
                    "info",
                    f"{count} distribution forecast{'s' if count != 1 else ''} "
                    f"differ{'' if count != 1 else 's'} materially from receipts",
                    f"{label}: combined monthly difference of ${combined:,.2f}. Largest: {top['ticker']} "
                    f"received ${top['received']:,.2f} against a ${top['expected']:,.2f} forecast.",
                    "/income-health?tab=forecast-accuracy",
                    cta="Open Forecast Accuracy",
                    metric=count,
                    impact=combined,
                    impact_label="Monthly difference",
                    tickers=[r["ticker"] for r in gap_rows],
                    id=f"forecast-receipts-{gap_month['month']}",
                    can_complete=True,
                )
        except Exception:
            _app.app.logger.warning("Action Center could not compare forecasts with receipts", exc_info=True)

        assets, discounts = {}, {}
        closure_rows = _action_center_etf_closure_rows(conn, holdings, assets)
        if closure_rows:
            serious = [row for row in closure_rows if row["tier"] in {"high", "elevated"}]
            watch = [row for row in closure_rows if row["tier"] == "watch"]
            shown = ", ".join(
                f"{row['ticker']} ({row['tier']})"
                for row in (serious or closure_rows)[:6]
            )
            extra_n = len(serious or closure_rows) - 6
            if extra_n > 0:
                shown += f", +{extra_n} more"
            detail = (
                f"{len(closure_rows)} held ETF"
                f"{'' if len(closure_rows) == 1 else 's'} are small enough to carry closure risk"
            )
            if serious:
                detail += f", including {len(serious)} high/elevated: {shown}."
            else:
                detail += f" (watch): {shown}."
            if watch and serious:
                detail += f" Watch: {', '.join(row['ticker'] for row in watch[:6])}."
            _action_item(
                items,
                "risk",
                "warning" if serious else "info",
                "ETF closure risk",
                detail + " Confirm on the issuer site. Informational only.",
                "/",
                cta="Open Dashboard",
                metric=len(serious) or len(closure_rows),
                id="etf-closure-risk",
                **affected(closure_rows),
            )

        cef_rows = _action_center_cef_discount_rows(holdings, discounts)
        if cef_rows:
            shown = ", ".join(
                f"{row['ticker']} {_action_pct(row['premium_discount'])}"
                for row in cef_rows[:5]
            )
            extra = len(cef_rows) - 5
            if extra > 0:
                shown += f", +{extra} more"
            _action_item(
                items,
                "nav",
                "warning" if any(row["premium_discount"] >= 8 for row in cef_rows) else "info",
                "Review CEF discounts",
                f"{len(cef_rows)} closed-end fund"
                f"{'' if len(cef_rows) == 1 else 's'} trade at a wide discount or premium: {shown}.",
                "/nav-erosion",
                cta="Open NAV Erosion",
                metric=max(abs(row["premium_discount"]) for row in cef_rows),
                id="cef-discount-review",
                **affected(cef_rows),
            )

        nav_rows = _action_center_nav_erosion_rows(holdings, action_read_pids)
        if nav_rows:
            shown = ", ".join(row["ticker"] for row in nav_rows[:6])
            extra = len(nav_rows) - 6
            if extra > 0:
                shown += f", +{extra} more"
            _action_item(
                items,
                "nav",
                "info",
                "Verify legacy price/payout signals",
                f"{len(nav_rows)} holding"
                f"{'' if len(nav_rows) == 1 else 's'} flagged by the older price/payout screen: {shown}. "
                "These are not verified NAV-erosion warnings. Review published NAV and reference evidence on the dashboard.",
                "/",
                cta="Review NAV assessment",
                metric=len(nav_rows),
                id="nav-erosion-high",
                **affected(nav_rows, annual=True),
            )

        # Income funds whose Distribution Health status got worse in the last
        # two weeks (logged by the report and the daily sweep).
        try:
            import distribution_health as _dh
            since = (today - datetime.timedelta(days=14)).isoformat()
            held_tickers = {str(h.get("ticker") or "").upper() for h in holdings}
            for ch in _dh.worsened(conn, held_tickers, since)[:6]:
                day = datetime.date.fromisoformat(ch["on"])
                why = f" {ch['reasons'][0]}." if ch["reasons"] else ""
                _action_item(
                    items,
                    "income",
                    "warning" if ch["to"] == "uncovered" else "info",
                    f"{ch['ticker']} moved from {_dh.STATUS_LABEL[ch['from']]} to {_dh.STATUS_LABEL[ch['to']]}",
                    f"Distribution Health on {day:%b} {day.day}:{why} "
                    "Check whether the payout is being earned or paid from capital.",
                    "/income-health?tab=health",
                    cta="Open Distribution Health",
                    ticker=ch["ticker"],
                    **affected([ch], annual=True),
                    metric=_dh.STATUS_RANK[ch["to"]],
                    id=f"distribution-health-{re.sub(r'[^a-z0-9]+', '-', ch['ticker'].lower()).strip('-')}-{ch['on']}",
                    can_complete=True,
                )
        except Exception:
            _app.app.logger.warning("Action Center could not read Distribution Health changes", exc_info=True)

        # Sales costed against nothing report their whole proceeds as profit.
        # Databases built before the cost-basis fix carry those gains until the
        # replay is run, and nothing else in the app volunteers that.
        try:
            basis_read_pids, _ = _app._get_transaction_read_scope(conn, is_agg, pids)
            full_proceeds = _app._count_full_proceeds_sells(conn, basis_read_pids)
        except Exception:
            full_proceeds = {"count": 0, "proceeds": 0.0, "tickers": []}
        if full_proceeds["count"]:
            shown = ", ".join(full_proceeds["tickers"][:4])
            if len(full_proceeds["tickers"]) > 4:
                shown += f" +{len(full_proceeds['tickers']) - 4} more"
            _action_item(
                items,
                "data",
                "warning",
                "Recalculate realized gains",
                f"{full_proceeds['count']} sale"
                f"{'s' if full_proceeds['count'] != 1 else ''} report their entire "
                f"proceeds as profit ({shown}), which is what a sale costed against "
                "a missing basis looks like. Recalculating rebuilds the gain from "
                "your transactions. If the basis really was zero, mark this done.",
                "/import",
                cta="Open Import & Repair",
                metric=full_proceeds["count"],
                can_complete=True,
                id="recalculate-realized-gains",
                impact=abs(full_proceeds["proceeds"]), impact_label="Sale proceeds",
            )

        upcoming = []
        for h in holdings:
            iso, days = _action_days_from_today(h.get("div_pay_date"), today)
            if iso and days is not None and 0 <= days <= 14:
                upcoming.append({
                    "profile_id": h["profile_id"],
                    "ticker": h["ticker"],
                    "date": iso,
                    "days": days,
                    "payment": _action_center_payment_estimate(h),
                })
        upcoming.sort(key=lambda r: (r["date"], r["ticker"]))
        for ev in upcoming[:5]:
            when = "today" if ev["days"] == 0 else f"in {ev['days']} day{'s' if ev['days'] != 1 else ''}"
            _action_item(
                items,
                "dividend",
                "info",
                f"{ev['ticker']} payment {when}",
                # The card announces one payment, so it has to quote that
                # payment. A monthly figure against a weekly payer reads as the
                # deposit about to land and is 4.3x too big.
                f"Estimated pay date {ev['date']}. Estimated payment: {_action_money(ev['payment'])}.",
                "/div-calendar",
                ticker=ev["ticker"],
                date=ev["date"],
                metric=ev["days"],
                impact=ev["payment"], impact_label="Estimated payment",
                id=f"dividend-payment-{ev['profile_id']}-{ev['ticker']}-{ev['date']}",
            )

        missing_meta = [
            h for h in holdings
            if (
                float(h.get("div") or 0) > 0
                or float(h.get("estim_payment_per_year") or 0) > 0
                or float(h.get("current_annual_yield") or 0) > 0
                or float(h.get("approx_monthly_income") or 0) > 0
            ) and (
                not h.get("div_frequency")
                or not _action_iso_date(h.get("div_pay_date"))
            )
        ]
        if missing_meta:
            examples = ", ".join(h["ticker"] for h in missing_meta[:6])
            _action_item(
                items,
                "data",
                "warning",
                "Complete dividend metadata",
                f"{len(missing_meta)} holding{'s' if len(missing_meta) != 1 else ''} need frequency, pay date, or dividend amount review: {examples}.",
                "/holdings",
                cta="Review holdings",
                metric=len(missing_meta),
                id="complete-dividend-metadata",
                **affected(missing_meta),
                can_complete=True,
            )

        if total_monthly_income > 0 and holdings:
            top_income = sorted(
                holdings,
                key=lambda h: float(h.get("approx_monthly_income") or 0),
                reverse=True,
            )[0]
            top_income_value = float(top_income.get("approx_monthly_income") or 0)
            top_income_pct = top_income_value / total_monthly_income * 100
            if top_income_pct >= 25:
                _action_item(
                    items,
                    "income",
                    "warning" if top_income_pct >= 35 else "info",
                    f"{top_income['ticker']} drives {_action_pct(top_income_pct)} of monthly income",
                    f"{_action_money(top_income_value)} of {_action_money(total_monthly_income)} estimated monthly income comes from one holding.",
                    "/dividends",
                    ticker=top_income["ticker"],
                    metric=top_income_pct,
                    impact=top_income_value * 12, impact_label="Annual income",
                    id=f"income-concentration-{top_income['profile_id']}-{top_income['ticker']}",
                    can_complete=True,
                )

        drift_rows = []
        if total_value > 0:
            cat_rows = conn.execute(
                f"""SELECT COALESCE(c.name, 'Unallocated') AS category,
                           MAX(COALESCE(c.target_pct, 0)) AS target_pct,
                           SUM(COALESCE(a.current_value, 0)) AS current_value,
                           COUNT(DISTINCT a.ticker) AS holding_count
                    FROM all_account_info a
                    LEFT JOIN ticker_categories tc
                      ON tc.ticker = a.ticker AND tc.profile_id = a.profile_id
                    LEFT JOIN categories c ON c.id = tc.category_id
                    WHERE a.profile_id IN ({placeholders})
                      AND COALESCE(a.quantity, 0) > 1e-9
                    GROUP BY COALESCE(c.name, 'Unallocated')""",
                pids,
            ).fetchall()
            unallocated_value = 0.0
            for r in cat_rows:
                category = r["category"]
                value = float(r["current_value"] or 0)
                actual = value / total_value * 100
                target = float(r["target_pct"] or 0)
                if category == "Unallocated":
                    unallocated_value += value
                if target > 0:
                    drift = actual - target
                    if abs(drift) >= 5:
                        drift_rows.append((abs(drift), drift, category, actual, target, value))
            if unallocated_value > 0:
                _action_item(
                    items,
                    "allocation",
                    "warning",
                    "Assign unallocated holdings",
                    f"{_action_money(unallocated_value)} is not assigned to a category, which weakens drift and rebalance guidance.",
                    "/categories",
                    cta="Assign categories",
                    metric=unallocated_value,
                    id="assign-unallocated-holdings",
                    impact=unallocated_value, impact_label="Unallocated value",
                )
            for _, drift, category, actual, target, value in sorted(drift_rows, reverse=True)[:4]:
                direction = "over" if drift > 0 else "under"
                _action_item(
                    items,
                    "allocation",
                    "warning" if abs(drift) >= 10 else "info",
                    f"{category} is {_action_pct(abs(drift))} {direction} target",
                    f"Actual {_action_pct(actual)} vs target {_action_pct(target)} on {_action_money(value)}.",
                    "/rebalance-wizard",
                    cta="Open Rebalance Wizard",
                    metric=abs(drift),
                    impact=round(abs(drift) * total_value / 100, 2), impact_label="Gap to target",
                    id=f"allocation-drift-{re.sub(r'[^a-z0-9]+', '-', category.lower()).strip('-')}",
                    can_complete=True,
                )

        near_long_term = []
        for h in holdings:
            iso = _action_iso_date(h.get("purchase_date"))
            if not iso:
                continue
            held_days = (today - datetime.date.fromisoformat(iso)).days
            days_left = 366 - held_days
            if 0 <= days_left <= 45:
                near_long_term.append((days_left, h, iso))
        near_long_term.sort(key=lambda pair: pair[0])
        for days_left, h, purchase_iso in near_long_term[:3]:
            _action_item(
                items,
                "tax",
                "info",
                f"{h['ticker']} approaches long-term status",
                f"Purchase date {h.get('purchase_date')} is about {days_left} day{'s' if days_left != 1 else ''} from the one-year mark.",
                "/tax-report",
                ticker=h["ticker"],
                metric=days_left,
                impact=h.get("current_value"), impact_label="Position value",
                id=f"long-term-status-{h['profile_id']}-{h['ticker']}-{purchase_iso}",
            )

        year_start = today.replace(month=1, day=1).isoformat()
        sell_row = conn.execute(
            f"""SELECT COUNT(*) AS sell_count, COALESCE(SUM(realized_gain), 0) AS realized_gain
                FROM transactions
                WHERE profile_id IN ({placeholders})
                  AND UPPER(COALESCE(transaction_type, '')) = 'SELL'
                  AND transaction_date >= ?""",
            pids + [year_start],
        ).fetchone()
        if sell_row and int(sell_row["sell_count"] or 0) > 0:
            realized = float(sell_row["realized_gain"] or 0)
            sell_count = int(sell_row["sell_count"] or 0)
            _action_item(
                items,
                "tax",
                "info",
                "Review realized gains for this tax year",
                f"{sell_count} sell transaction{'s' if sell_count != 1 else ''} recorded YTD. Estimated realized gain/loss: {_action_money(realized)}.",
                "/tax-report",
                cta="Open Tax Report",
                metric=abs(realized),
                impact=abs(realized), impact_label="Absolute realized result",
                id=f"review-realized-gains-{today.year}",
                can_complete=True,
            )

        plan_rows = conn.execute(
            f"""SELECT id, name, summary_json, updated_at
                FROM rebalance_saved_plans
                WHERE profile_id IN ({placeholders})
                ORDER BY updated_at DESC
                LIMIT 5""",
            pids,
        ).fetchall()
        for row in plan_rows:
            try:
                summary = json.loads(row["summary_json"] or "{}")
            except json.JSONDecodeError:
                summary = {}
            execution = summary.get("execution") or {}
            trade_count = int(summary.get("trade_count") or 0)
            filled = int(execution.get("filled") or 0)
            placed = int(execution.get("placed") or 0)
            reviewed = int(execution.get("reviewed") or 0)
            pending_work = max(0, trade_count - filled)
            if pending_work > 0:
                _action_item(
                    items,
                    "rebalance",
                    "warning" if placed or reviewed else "info",
                    f"Finish rebalance plan: {row['name']}",
                    f"{pending_work} of {trade_count} trade{'s' if trade_count != 1 else ''} not filled. {reviewed} reviewed, {placed} placed.",
                    "/rebalance-wizard",
                    cta="Load plan",
                    metric=pending_work,
                    plan_id=row["id"],
                    updated_at=row["updated_at"],
                    id=f"rebalance-plan-{row['id']}",
                    can_complete=True,
                )

        # Tax-loss harvest plans (status='planned')
        try:
            plan_rows = conn.execute(
                f"""SELECT id, ticker, shares, est_loss, est_tax_saved
                    FROM tax_loss_plan
                    WHERE profile_id IN ({placeholders})
                      AND status = 'planned'
                    ORDER BY est_loss ASC""",
                pids,
            ).fetchall()
        except sqlite3.OperationalError:
            plan_rows = []
        for pr in plan_rows[:5]:
            pr = dict(pr)
            tax_saved = float(pr.get("est_tax_saved") or 0)
            loss = float(pr.get("est_loss") or 0)
            _action_item(
                items,
                "tax",
                "warning",
                f"Harvest {pr['ticker']} for tax loss",
                f"Plan to realize ${abs(loss):,.2f} loss (~${tax_saved:,.2f} tax saved).",
                "/tax-loss",
                cta="Open Tax-Loss Harvest",
                metric=tax_saved,
                ticker=pr["ticker"], impact=tax_saved, impact_label="Estimated tax savings",
                plan_id=pr["id"],
                id=f"tax-loss-plan-{pr['id']}",
                can_complete=True,
            )

        # Macro dashboard verdicts that changed in the last week (macro_verdicts.py).
        try:
            import macro_verdicts as _mvd
            since = (today - datetime.timedelta(days=7)).isoformat()
            for ch in _mvd.changes(conn, since)[:8]:
                day = datetime.date.fromisoformat(ch["on"])
                when = f"{day:%b} {day.day}"
                _action_item(
                    items,
                    "macro",
                    "warning" if ch.get("tone") == "neg" else "info",
                    f"{ch['label']} turned {ch['to']}",
                    f"Macro dashboard: {ch['label']} read {ch['to']} for the {when} session, after {ch['from']}. "
                    "Describes conditions only.",
                    f"/macro-dashboard?tab={ch['tab']}",
                    cta=f"Open {ch['label']}",
                    metric=0,
                    id=f"macro-{ch['tab']}-{ch['on']}",
                    can_complete=True,
                )
        except Exception:
            _app.app.logger.warning("Action Center could not read macro verdict changes", exc_info=True)

        from routes import payment_ledger, portfolio_summary

        def load_nav():
            info, choices, cash = _app._nav_assessment_inputs(conn, is_agg, pids)
            result = portfolio_summary._cached_nav_assessment(
                pids, is_agg, "1Y", None, info, _app._nav_saved_reference_choices(choices), cash)
            return result["verdict"]["strength"]

        scope_key = _action_center_scope_key(is_agg, pids)
        rules = guardrails.evaluate(conn, scope_key, holdings, assets, discounts, today,
                                    payment_ledger._distribution_full_market_history, load_nav, _app.app.logger)
        for rule in rules:
            if rule["status"] == "triggered" and rule["notify"]:
                _action_item(items, "guardrail", rule["priority"], rule["title"], rule["detail"],
                             rule["route"], id=f"guardrail-{rule['id']}", rule_id=rule["id"], cta="Review")

        for report in payment_ledger._thesis_reports(conn, today):
            status = report["status"]
            if status not in ("Broken", "Review", "High concern", "Needs review", "Watch", "Warning"):
                continue
            priority = "info" if status in ("Watch", "Review", "Warning") else "warning"
            detail = " · ".join(f"{c['label']} (actual {c['reading']}, {c['status']})"
                                for c in report["checks"]
                                if c["status"] not in ("Met", "Unavailable"))
            heading = {"Broken": "broken", "Review": "needs review"}.get(status, "· " + status)
            _action_item(items, "thesis", priority, f"{report['ticker']} investment thesis {heading}",
                         detail, f"/decision-journal?entry={report['id']}", id=f"thesis-{report['id']}",
                         ticker=report["ticker"], cta="Review thesis")

        if not items and holdings:
            _action_item(
                items,
                "portfolio",
                "success",
                "No urgent follow-ups",
                "Current data did not surface stale refreshes, import drift, option rolls, NAV issues, allocation holes, or unfinished rebalance work.",
                "/",
                metric=0,
                id="all-clear",
            )

        items.sort(key=lambda item: (item["priority_rank"], -abs(item.get("impact") or 0),
                                     -float(item.get("metric") or 0), item["title"]))
        for item in items:
            item.pop("priority_rank", None)

        deferred = {r["action_id"]: r["resume_on"] for r in conn.execute(
            """SELECT action_id, resume_on FROM action_deferrals
               WHERE scope_key=? AND (resume_on IS NULL OR resume_on>?)""",
            (scope_key, today.isoformat()))}
        completed_rows = conn.execute(
            """SELECT action_id, completed_at
               FROM action_center_completions
               WHERE scope_key = ?""",
            (scope_key,),
        ).fetchall()
        completed_at = {row["action_id"]: row["completed_at"] for row in completed_rows}
        completed_items = [
            {**item, "completed": True, "completed_at": completed_at[item["id"]]}
            for item in items
            if item["can_complete"] and item["id"] in completed_at
        ]
        items = [
            item for item in items
            if not (item["can_complete"] and item["id"] in completed_at)
        ]
        deferred_items = [dict(item, resume_on=deferred[item["id"]]) for item in items
                          if item["id"] in deferred]
        items = [item for item in items if item["id"] not in deferred]
        counts = {}
        for item in items:
            counts[item["priority"]] = counts.get(item["priority"], 0) + 1
        summary = {
            "profile": profile_name,
            "is_aggregate": is_agg,
            "holding_count": len(holdings),
            "total_value": round(total_value, 2),
            "monthly_income": round(total_monthly_income, 2),
            "item_count": len(items),
            "completed_count": len(completed_items),
            "counts": counts,
            "as_of": today.isoformat(),
        }
        return jsonify({
            **({"visit": _visit_signals(conn, holdings, calendar_events, drift_rows, upcoming_rolls, rules)}
               if request.args.get("visit") == "1" else {}),
            "summary": summary,
            "rules": rules,
            "rule_options": guardrails.options(),
            "rule_tickers": sorted({h["ticker"].strip().upper() for h in holdings if h["ticker"]}),
            "items": items[:limit],
            "completed_items": completed_items[:limit],
            "deferred_items": deferred_items[:limit],
        })
    finally:
        conn.close()


@_route("/api/action-center/defer", methods=["POST"])
def action_center_defer():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:_^-]{0,199}", str(data.get("id") or "")):
        return jsonify(error="A valid action ID is required."), 400
    choice = data.get("when")
    if choice not in ("7", "14", "30", "later", "restore"):
        return jsonify(error="Choose a valid reminder interval."), 400
    scope = _action_center_scope_key(*_app.get_profile_filter())
    conn = _app.get_connection()
    try:
        if choice == "restore":
            conn.execute("DELETE FROM action_deferrals WHERE scope_key=? AND action_id=?",
                         (scope, data["id"]))
        else:
            resume = None if choice == "later" else (datetime.date.today() + datetime.timedelta(days=int(choice))).isoformat()
            conn.execute("""INSERT INTO action_deferrals(scope_key,action_id,resume_on) VALUES (?,?,?)
                            ON CONFLICT(scope_key,action_id) DO UPDATE SET resume_on=excluded.resume_on""",
                         (scope, data["id"], resume))
        conn.commit()
        return jsonify(ok=True)
    finally:
        conn.close()


@_route("/api/action-center/rules", methods=["POST"])
@_route("/api/action-center/rules/<int:rule_id>", methods=["PUT", "PATCH", "DELETE"])
def action_center_rule(rule_id=None):
    scope = _action_center_scope_key(*_app.get_profile_filter())
    conn = _app.get_connection()
    try:
        guardrails.save(conn, scope, rule_id, request.method, request.get_json(silent=True), datetime.date.today())
        conn.commit()
        return jsonify(ok=True)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except LookupError as exc:
        return jsonify(error=str(exc)), 404
    except sqlite3.IntegrityError:
        return jsonify(error="This portfolio already has a rule with that condition."), 409
    finally:
        conn.close()


@_route("/api/action-center/completions", methods=["POST"])
def action_center_completion_create():
    """Record that the user has completed a reviewable Action Center item."""
    data = request.get_json(force=True, silent=True) or {}
    action_id = str(data.get("action_id") or "").strip()
    if not re.fullmatch(r"[a-z0-9][a-z0-9:-]{0,119}", action_id):
        return jsonify({"error": "A valid action ID is required."}), 400

    is_agg, pids = _app.get_profile_filter()
    scope_key = _action_center_scope_key(is_agg, pids)
    conn = _app.get_connection()
    try:
        conn.execute(
            """INSERT INTO action_center_completions (scope_key, action_id)
               VALUES (?, ?)
               ON CONFLICT(scope_key, action_id)
               DO UPDATE SET completed_at = CURRENT_TIMESTAMP""",
            (scope_key, action_id),
        )
        conn.commit()
        return jsonify({"ok": True, "action_id": action_id})
    finally:
        conn.close()


@_route("/api/action-center/completions/<action_id>", methods=["DELETE"])
def action_center_completion_delete(action_id):
    """Restore a completed Action Center item to the active list."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9:-]{0,119}", action_id):
        return jsonify({"error": "A valid action ID is required."}), 400

    is_agg, pids = _app.get_profile_filter()
    scope_key = _action_center_scope_key(is_agg, pids)
    conn = _app.get_connection()
    try:
        conn.execute(
            """DELETE FROM action_center_completions
               WHERE scope_key = ? AND action_id = ?""",
            (scope_key, action_id),
        )
        conn.commit()
        return jsonify({"ok": True, "action_id": action_id})
    finally:
        conn.close()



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
