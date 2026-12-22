"""Earnings Calendar

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Earnings Calendar ──────────────────────────────────────────────────────────

_EARNINGS_TICKER_CACHE = {}
_EARNINGS_TICKER_TTL_SEC = 6 * 60 * 60


def _coerce_earnings_timestamp(value):
    """Convert assorted yfinance/Nasdaq date values to a date object, or None."""
    from datetime import datetime, date
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if hasattr(value, "to_pydatetime"):
        try:
            return value.to_pydatetime().date()
        except Exception:
            pass
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, (int, float)):
        try:
            return datetime.utcfromtimestamp(float(value)).date()
        except Exception:
            return None
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        try:
            return pd.to_datetime(s, errors="coerce").date()
        except Exception:
            return None
    return None


def _yf_earnings_info(ticker):
    """Pull next earnings date + last quarter's actual/estimate via yfinance.

    Returns dict or None. Result fields:
      next_date (date or None), eps_estimate, last_date, last_eps_estimate,
      last_eps_actual, last_surprise_pct.
    """
    import yfinance as yf
    from datetime import date

    sym = (ticker or "").strip().upper()
    if not sym:
        return None

    cached = _app._cache_get(_EARNINGS_TICKER_CACHE, sym, ttl=_EARNINGS_TICKER_TTL_SEC)
    if cached is not None:
        return cached if cached else None

    out = {
        "next_date": None,
        "eps_estimate": None,
        "last_date": None,
        "last_eps_estimate": None,
        "last_eps_actual": None,
        "last_surprise_pct": None,
    }
    found = False

    try:
        tk = _app._yf_ticker(sym)
    except Exception:
        _app._cache_set(_EARNINGS_TICKER_CACHE, sym, {})
        return None

    today_d = date.today()

    # Preferred source: earnings_dates DataFrame (history + upcoming).
    try:
        ed = tk.earnings_dates
    except Exception:
        ed = None

    if ed is not None and hasattr(ed, "empty") and not ed.empty:
        try:
            df = ed.copy()
            # Index is timezone-aware Timestamp; pull date components.
            df["_d"] = [
                (idx.date() if hasattr(idx, "date") else _coerce_earnings_timestamp(idx))
                for idx in df.index
            ]
            df = df[df["_d"].notna()]

            def _col(name):
                # Find a column whose name contains `name`, case-insensitive.
                for c in df.columns:
                    if name.lower() in str(c).lower():
                        return c
                return None

            est_col = _col("EPS Estimate")
            act_col = _col("Reported EPS")
            sur_col = _col("Surprise")

            upcoming = df[df["_d"] >= today_d].sort_values("_d")
            if not upcoming.empty:
                row = upcoming.iloc[0]
                out["next_date"] = row["_d"]
                if est_col is not None:
                    val = row.get(est_col)
                    try:
                        if pd.notna(val):
                            out["eps_estimate"] = float(val)
                    except Exception:
                        pass
                found = True

            past = df[df["_d"] < today_d].sort_values("_d")
            if not past.empty:
                row = past.iloc[-1]
                out["last_date"] = row["_d"]
                if est_col is not None:
                    try:
                        v = row.get(est_col)
                        if pd.notna(v):
                            out["last_eps_estimate"] = float(v)
                    except Exception:
                        pass
                if act_col is not None:
                    try:
                        v = row.get(act_col)
                        if pd.notna(v):
                            out["last_eps_actual"] = float(v)
                    except Exception:
                        pass
                if sur_col is not None:
                    try:
                        v = row.get(sur_col)
                        if pd.notna(v):
                            out["last_surprise_pct"] = float(v)
                    except Exception:
                        pass
                # Derive surprise % if missing but actual + estimate present.
                if (
                    out["last_surprise_pct"] is None
                    and out["last_eps_actual"] is not None
                    and out["last_eps_estimate"] is not None
                    and out["last_eps_estimate"] != 0
                ):
                    out["last_surprise_pct"] = (
                        (out["last_eps_actual"] - out["last_eps_estimate"])
                        / abs(out["last_eps_estimate"])
                        * 100.0
                    )
                found = True
        except Exception:
            pass

    # Fallback: calendar dict has "Earnings Date" (list of one or two dates).
    if out["next_date"] is None:
        try:
            cal = tk.calendar
        except Exception:
            cal = None
        if cal is not None:
            ed_val = None
            try:
                if isinstance(cal, dict):
                    ed_val = cal.get("Earnings Date")
                elif hasattr(cal, "loc") and "Earnings Date" in getattr(cal, "index", []):
                    ed_val = cal.loc["Earnings Date"]
                    if hasattr(ed_val, "iloc"):
                        ed_val = ed_val.iloc[0]
            except Exception:
                ed_val = None
            if isinstance(ed_val, (list, tuple)) and ed_val:
                cand = _coerce_earnings_timestamp(ed_val[0])
            else:
                cand = _coerce_earnings_timestamp(ed_val)
            if cand and cand >= today_d:
                out["next_date"] = cand
                found = True

    _app._cache_set(_EARNINGS_TICKER_CACHE, sym, out if found else {})
    return out if found else None


_EARNINGS_FIELDS = (
    "next_date",
    "eps_estimate",
    "last_date",
    "last_eps_estimate",
    "last_eps_actual",
    "last_surprise_pct",
)


def _empty_earnings_info():
    return {f: None for f in _EARNINGS_FIELDS}


def _merge_earnings_info(primary, fallback):
    """Fill any None fields in `primary` from `fallback` (in place to a new dict)."""
    if not fallback:
        return primary
    if not primary:
        return dict(fallback)
    out = dict(primary)
    for k in _EARNINGS_FIELDS:
        if out.get(k) is None and fallback.get(k) is not None:
            out[k] = fallback[k]
    return out


def _earnings_info_complete(info):
    """True when info has both upcoming and last-quarter data fully populated."""
    if not info:
        return False
    return all(info.get(f) is not None for f in _EARNINGS_FIELDS)


def _nasdaq_surprise_info(ticker):
    """Past quarterly results from Nasdaq's earnings-surprise endpoint."""
    import urllib.request
    import urllib.error
    import json
    from datetime import date

    sym = (ticker or "").strip().upper()
    if not sym:
        return None
    cache_key = f"NASDAQ_SURPRISE::{sym}"
    cached = _app._cache_get(_EARNINGS_TICKER_CACHE, cache_key, ttl=_EARNINGS_TICKER_TTL_SEC)
    if cached is not None:
        return cached if cached else None

    out = _empty_earnings_info()
    url = f"https://api.nasdaq.com/api/company/{sym}/earnings-surprise"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Portfolio Tracking)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        _app._cache_set(_EARNINGS_TICKER_CACHE, cache_key, {})
        return None

    found = False
    try:
        rows = ((payload or {}).get("data") or {}).get("earningsSurpriseTable", {}).get("rows") or []
        today_d = date.today()
        parsed = []
        for r in rows:
            d = _coerce_earnings_timestamp(r.get("dateReported") or r.get("fiscalQtrEnd"))
            if d:
                parsed.append((d, r))
        parsed.sort(key=lambda t: t[0])
        for d, r in reversed(parsed):
            if d < today_d:
                out["last_date"] = d
                out["last_eps_estimate"] = _app._safe_float(r.get("consensusForecast"))
                out["last_eps_actual"] = _app._safe_float(r.get("eps"))
                out["last_surprise_pct"] = _app._safe_float(r.get("percentageSurprise"))
                found = True
                break
    except Exception:
        pass

    _app._cache_set(_EARNINGS_TICKER_CACHE, cache_key, out if found else {})
    return out if found else None


def _nasdaq_eps_info(ticker):
    """Upcoming EPS consensus from Nasdaq's quote/{sym}/eps endpoint.

    Response shape: {data: {earningsPerShare: [{type, period, consensus, earnings}]}}
    where type is 'PreviousQuarter' or 'UpcomingQuarter'. We pick the first
    upcoming row's consensus as the next-quarter estimate.
    """
    import urllib.request
    import urllib.error
    import json

    sym = (ticker or "").strip().upper()
    if not sym:
        return None
    cache_key = f"NASDAQ_EPS::{sym}"
    cached = _app._cache_get(_EARNINGS_TICKER_CACHE, cache_key, ttl=_EARNINGS_TICKER_TTL_SEC)
    if cached is not None:
        return cached if cached else None

    out = _empty_earnings_info()
    found = False

    for asset_class in ("stocks", "etf"):
        url = f"https://api.nasdaq.com/api/quote/{sym}/eps?assetclass={asset_class}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Portfolio Tracking)",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception:
            continue
        try:
            data = (payload or {}).get("data") or {}
            if not data:
                continue
            eps_rows = data.get("earningsPerShare") or []
            for r in eps_rows:
                rtype = str(r.get("type") or "").lower()
                if "upcoming" in rtype:
                    est = _app._safe_float(r.get("consensus"))
                    if est is not None:
                        out["eps_estimate"] = est
                        found = True
                        break
            # Past rows can also fill in last-quarter estimate/actual when missing.
            past = [r for r in eps_rows if "previous" in str(r.get("type") or "").lower()]
            if past:
                last = past[-1]
                est = _app._safe_float(last.get("consensus"))
                act = _app._safe_float(last.get("earnings"))
                if est is not None:
                    out["last_eps_estimate"] = est
                    found = True
                if act is not None:
                    out["last_eps_actual"] = act
                    found = True
                if est not in (None, 0) and act is not None and out.get("last_surprise_pct") is None:
                    out["last_surprise_pct"] = (act - est) / abs(est) * 100.0
            if found:
                break
        except Exception:
            continue

    _app._cache_set(_EARNINGS_TICKER_CACHE, cache_key, out if found else {})
    return out if found else None


def _nasdaq_info_next_date(ticker):
    """Pull the next earnings announcement date from quote/{sym}/info keyStats.

    The 'info' endpoint embeds messages like "Earnings Date : Apr 30, 2026" in
    a keyStats / events block. We regex-scrape that out as a focused fallback.
    """
    import urllib.request
    import urllib.error
    import json
    import re

    sym = (ticker or "").strip().upper()
    if not sym:
        return None
    cache_key = f"NASDAQ_INFO::{sym}"
    cached = _app._cache_get(_EARNINGS_TICKER_CACHE, cache_key, ttl=_EARNINGS_TICKER_TTL_SEC)
    if cached is not None:
        return cached if cached else None

    out = _empty_earnings_info()
    found = False
    for asset_class in ("stocks", "etf"):
        url = f"https://api.nasdaq.com/api/quote/{sym}/info?assetclass={asset_class}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Portfolio Tracking)",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except Exception:
            continue
        m = re.search(r"Earnings\s+Date\s*:\s*([A-Za-z]{3,9}\s+\d{1,2},\s+\d{4})", body)
        if m:
            d = _coerce_earnings_timestamp(m.group(1))
            if d:
                out["next_date"] = d
                found = True
                break
        # Some payloads stash the date as a structured field — try JSON parse too.
        try:
            payload = json.loads(body)
        except Exception:
            payload = None
        if payload:
            try:
                key_stats = (((payload.get("data") or {}).get("keyStats") or {}))
                ed = (
                    (key_stats.get("EarningsDate") or {}).get("value")
                    if isinstance(key_stats.get("EarningsDate"), dict)
                    else None
                )
                if ed:
                    d = _coerce_earnings_timestamp(ed)
                    if d:
                        out["next_date"] = d
                        found = True
                        break
            except Exception:
                pass

    _app._cache_set(_EARNINGS_TICKER_CACHE, cache_key, out if found else {})
    return out if found else None


# NOTE: Zacks's per-symbol earnings pages and helper PHPs are gated by Imperva
# bot detection — server-side scrapes return a JS challenge page or 403, not
# the earnings table. Their public quote-feed JSON (quote-feed.zacks.com) does
# not include earnings dates either. Until Zacks ships a usable public feed
# we cover the same fields via Nasdaq's quote/eps and quote/info endpoints.


def _build_earnings_events():
    """Build earnings-calendar events for the active portfolio (or aggregate)."""
    from datetime import datetime, date

    is_aggregate, profile_ids = _app.get_profile_filter()
    if not profile_ids:
        return []
    placeholders = ",".join("?" * len(profile_ids))
    conn = _app.get_connection()
    try:
        df = pd.read_sql(
            f"""
            SELECT ticker, MAX(description) AS description
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND COALESCE(quantity, 0) > 0
              AND ticker IS NOT NULL
              AND ticker NOT IN ('', '--')
            GROUP BY ticker
            ORDER BY ticker
            """,
            conn,
            params=profile_ids,
        )
    except Exception:
        conn.close()
        return []
    conn.close()

    today_d = date.today()
    cache_columns = ("ticker", "description")
    cache_rows = df.to_dict("records")
    cache_scope = ("agg", tuple(sorted(profile_ids))) if is_aggregate else ("single", profile_ids[0])
    cache_key = (
        cache_scope,
        today_d.isoformat(),
        _app._rows_signature(cache_rows, cache_columns),
    )
    cached = _app._cache_get(_app._EARNINGS_CALENDAR_CACHE, cache_key, ttl=_app._EARNINGS_EVENT_TTL_SEC)
    if cached is not None:
        return cached

    def _fetch_ticker_event(row):
        ticker = str(row["ticker"] or "").strip().upper()
        if not ticker:
            return None
        description = str(row["description"]) if pd.notna(row["description"]) else ""

        info = _yf_earnings_info(ticker) or _empty_earnings_info()

        # Layer Nasdaq sources for fields yfinance left blank.
        if info.get("next_date") is None:
            info = _merge_earnings_info(info, _nasdaq_info_next_date(ticker))
        if not _earnings_info_complete(info):
            info = _merge_earnings_info(info, _nasdaq_eps_info(ticker))
        if not _earnings_info_complete(info):
            info = _merge_earnings_info(info, _nasdaq_surprise_info(ticker))

        next_d = info.get("next_date")
        last_d = info.get("last_date")
        if not next_d and not last_d:
            return None

        color = "#8899aa"
        if next_d:
            days = (next_d - today_d).days
            if days <= 7:
                color = "#00e89a"
            elif days <= 30:
                color = "#00c9a7"
            else:
                color = "#7ecfff"

        primary = next_d or last_d
        is_upcoming = bool(next_d and next_d >= today_d)
        days_until = (next_d - today_d).days if next_d else None

        return {
            "ticker": ticker,
            "description": description,
            "date": primary.isoformat(),
            "day": str(primary.day),
            "month": primary.strftime("%b"),
            "weekday": primary.strftime("%a"),
            "year": primary.year,
            "is_upcoming": is_upcoming,
            "days_until": days_until,
            "eps_estimate": info.get("eps_estimate"),
            "last_date": last_d.isoformat() if last_d else None,
            "last_date_label": last_d.strftime("%b %d, %Y") if last_d else None,
            "last_eps_actual": info.get("last_eps_actual"),
            "last_eps_estimate": info.get("last_eps_estimate"),
            "last_surprise_pct": (
                round(info["last_surprise_pct"], 2)
                if info.get("last_surprise_pct") is not None
                else None
            ),
            "color": color,
        }

    from concurrent.futures import ThreadPoolExecutor, as_completed
    rows = [row for _, row in df.iterrows()]
    events = []
    if not rows:
        # An empty portfolio has nothing to look up, and a pool of 0 workers raises.
        return events
    with ThreadPoolExecutor(max_workers=min(5, len(rows))) as pool:
        futures = {pool.submit(_fetch_ticker_event, row): row for row in rows}
        for future in as_completed(futures):
            try:
                result = future.result()
                if result:
                    events.append(result)
            except Exception:
                pass

    # Every calendar grid progresses from earlier to later dates, left to right.
    events.sort(key=lambda ev: (ev["date"], ev["ticker"]))
    _app._cache_set(_app._EARNINGS_CALENDAR_CACHE, cache_key, events)
    return events


@_route("/api/earnings-calendar")
def earnings_calendar():
    """Return earnings calendar events for the active portfolio."""
    from datetime import date
    try:
        events = _build_earnings_events()
        return jsonify(events=events, today=date.today().isoformat())
    except Exception as e:
        return jsonify(error=str(e)), 500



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
