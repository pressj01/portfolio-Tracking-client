"""Breadth: participation

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import pandas as pd
import re
import threading
import time

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


_breadth_lock = threading.Lock()
_breadth_backfill_state = {"running": False}


def _breadth_cot_rows():
    import requests as _req
    import macro_breadth as mb

    cache = _app._breadth_cot_cache
    if cache["rows"] is not None and time.time() - cache["timestamp"] < 12 * 3600:
        return cache["rows"]
    try:
        resp = _req.get(mb.COT_URL, params={
            "$where": f"cftc_contract_market_code='{mb.COT_ES_CODE}'",
            "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 2000,
            "$select": "report_date_as_yyyy_mm_dd,open_interest_all,asset_mgr_positions_long,"
                       "asset_mgr_positions_short,lev_money_positions_long,lev_money_positions_short",
        }, timeout=30)
        resp.raise_for_status()
        rows = resp.json()
        cache.update(rows=rows, timestamp=time.time())
        return rows
    except Exception:
        _app.app.logger.warning("Breadth could not load CFTC positioning", exc_info=True)
        return cache["rows"] or []


def _fetch_cboe_put_call(day):
    import requests as _req
    import macro_breadth as mb

    resp = _req.get(mb.CBOE_DAILY_URL.format(day=day.isoformat()),
                    headers={"User-Agent": "Mozilla/5.0 (desktop portfolio app)"}, timeout=20)
    if resp.status_code != 200:
        return None
    values = mb.parse_put_call(resp.json())
    return values if any(v is not None for v in values.values()) else None


def _breadth_put_call_backfill(max_days=400):
    """Fill missing CBOE put/call days (last ~year) in the background."""
    import macro_breadth as mb

    state = _breadth_backfill_state
    if state["running"]:
        return
    state["running"] = True

    def run():
        try:
            conn = _app.get_connection()
            try:
                missing = mb.missing_put_call_days(conn, _app._breadth_finished_sessions())[-max_days:]
            finally:
                conn.close()
            for day in reversed(missing):  # newest first so the tab fills where it matters
                try:
                    values = _fetch_cboe_put_call(day)
                except Exception:
                    values = None
                if values:
                    conn = _app.get_connection()
                    try:
                        mb.save_put_call(conn, day, values)
                        conn.commit()
                    finally:
                        conn.close()
                time.sleep(0.25)
        except Exception:
            _app.app.logger.warning("Breadth put/call backfill stopped", exc_info=True)
        finally:
            state["running"] = False

    threading.Thread(target=run, daemon=True, name="breadth-put-call-backfill").start()


def _breadth_inputs(force=False):
    import macro_breadth as mb

    start = (datetime.date.today() - datetime.timedelta(days=5 * 366)).isoformat()
    raw = _app._chunked_yf_download(mb.ETF_TICKERS, start=start, auto_adjust=True, progress=False)
    etf = raw["Close"].dropna(how="all").sort_index() if isinstance(raw, pd.DataFrame) and "Close" in raw else pd.DataFrame()
    if etf.empty:
        raise ValueError("Sector and index prices are unavailable right now")
    members, sectors = None, {}
    try:
        members = _app._sp500_member_closes(force=force)
        if members is not None and len(members) and members.index[-1] < etf.index[-1]:
            members = _app._sp500_member_closes(force=True)
        sectors = _app._sp500_member_sectors()
    except Exception:
        _app.app.logger.warning("Breadth could not load S&P 500 member prices", exc_info=True)
    hy = None
    fred_key = _app.fred_provider.active_key()
    if fred_key:
        try:
            hy = _app._fetch_fred_series(mb.HY_SPREAD_FRED, fred_key, start=start)["value"]
        except Exception:
            hy = None
    return etf, members, sectors, hy, _breadth_cot_rows()


def _breadth_log(etf, members, sectors, hy, cot_rows, final):
    """Upsert the latest day as a live row; build the backfill once."""
    import macro_breadth as mb

    conn = _app.get_connection()
    try:
        pc = mb.put_call_rows(conn)
        cot = mb.cot_frame(cot_rows)
        daily = mb.daily_rows(etf, members, sectors, hy)
        daily = mb.merge_daily_extras(daily, cot, pc)
        mb.write_log_rows(conn, daily.iloc[-1:], "live", final)
        if not mb.log_info(conn)["backfill_days"]:
            back = daily.dropna(subset=["pct_above_200"]) if "pct_above_200" in daily else daily
            mb.write_log_rows(conn, back.iloc[:-1], "backfill", True)
        conn.commit()
        return mb.log_info(conn), pc
    finally:
        conn.close()


@_route("/api/macro/breadth", methods=["POST"])
def macro_breadth_report():
    import macro_breadth as mb
    from market_calendar import eastern_now, is_nyse_trading_day, market_has_closed

    body = request.get_json(silent=True) or {}
    force = body.get("force") is True
    with _breadth_lock:
        cache = _app._breadth_cache
        if not force and cache["data"] and time.monotonic() < cache["expires"]:
            return jsonify(cache["data"])
        try:
            etf, members, sectors, hy, cot_rows = _breadth_inputs(force)
            now_et = eastern_now()
            last_day = etf["SPY"].dropna().index[-1].date()
            final = last_day < now_et.date() or (is_nyse_trading_day(last_day) and market_has_closed(now_et))
            info, pc = None, None
            try:
                info, pc = _breadth_log(etf, members, sectors, hy, cot_rows, final)
            except Exception:
                _app.app.logger.warning("Breadth could not write its daily log", exc_info=True)
            _breadth_put_call_backfill()
            if pc is None:
                conn = _app.get_connection()
                try:
                    pc = mb.put_call_rows(conn)
                finally:
                    conn.close()
            report = mb.build_report(etf, members, sectors, cot_rows, pc, hy, info)
            report["fred_key_required"] = hy is None and not _app.fred_provider.active_key()
            report["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
            cache.update(data=report, expires=time.monotonic() + 600)
            return jsonify(report)
        except ValueError as e:
            return jsonify({"error": str(e)}), 422
        except Exception as e:
            _app.app.logger.exception("Breadth tab failed")
            return jsonify({"error": str(e)}), 502


_breadth_holdings_cache = {}
_breadth_holdings_lock = threading.Lock()
_BREADTH_FUND_PAT = re.compile(r"^[A-Z]{1,6}$")


@_route("/api/macro/breadth/holdings/<fund>", methods=["GET"])
def macro_breadth_holdings(fund):
    """Top holdings of a sector or index fund for the Breadth tab drill-down.

    Holdings come from the look-through cache (issuer files first, see
    diversification.resolve_fund); prices are one unadjusted daily download
    of those names, so the 52-week range matches a quote page. Cached ten
    minutes per fund.
    """
    import macro_breadth as mb
    import diversification as dv

    fund = (fund or "").strip().upper()
    if not _BREADTH_FUND_PAT.match(fund):
        return jsonify({"error": "Unknown fund ticker"}), 400
    try:
        limit = max(5, min(30, int(request.args.get("limit", 20))))
    except (TypeError, ValueError):
        limit = 20
    key = (fund, limit)
    with _breadth_holdings_lock:
        hit = _breadth_holdings_cache.get(key)
        if hit and time.monotonic() < hit["expires"]:
            return jsonify(hit["data"])

    conn = _app.get_connection()
    try:
        dv._ensure_bootstrapped(conn)
        try:
            dv.resolve_fund(fund, conn)
        except Exception:
            _app.app.logger.warning("Breadth holdings: could not refresh %s", fund, exc_info=True)
        meta = conn.execute(
            "SELECT source, coverage_pct, as_of, COALESCE(fetched_at, updated_at) "
            "FROM fund_holdings_meta WHERE fund_ticker=?", (fund,)).fetchone()
        raw = conn.execute(
            "SELECT symbol, name, weight_pct FROM fund_holdings WHERE fund_ticker=?", (fund,)).fetchall()
    finally:
        conn.close()

    # Same-company rows (share classes listed twice, cash, swaps) are merged
    # or dropped the way the overlap screen does it.
    merged = {}
    for sym, name, weight in raw:
        sym = dv._norm_symbol(sym or "")
        name = name or sym
        if not sym or not weight or weight <= 0:
            continue
        if dv._CASH_PAT.search(name) or dv._BILL_SYM_PAT.match(sym):
            continue
        if dv._DERIV_PAT.search(name) or dv._DERIV_SYM_PAT.search(sym):
            continue
        item = merged.setdefault(sym, {"symbol": sym, "name": name, "weight": 0.0})
        item["weight"] += weight
    top = sorted(merged.values(), key=lambda r: -r["weight"])[:limit]
    if not top:
        return jsonify({"error": f"No holdings are available for {fund} right now."}), 404

    known = {}
    try:
        known = {dv._norm_symbol(s): s for s in _app._sp500_member_symbols()}
    except Exception:
        pass
    for h in top:
        h["yahoo"] = mb.yahoo_symbol(h["symbol"], known)

    start = (datetime.date.today() - datetime.timedelta(days=400)).isoformat()
    symbols = [h["yahoo"] for h in top]
    try:
        bars = _app._chunked_yf_download(symbols, start=start, auto_adjust=False, progress=False)
    except Exception:
        _app.app.logger.warning("Breadth holdings: price download failed for %s", fund, exc_info=True)
        bars = None

    def field(name):
        if not isinstance(bars, pd.DataFrame) or bars.empty or name not in bars:
            return pd.DataFrame()
        f = bars[name]
        return f.to_frame(symbols[0]) if isinstance(f, pd.Series) else f

    # Market cap, P/E and dividend yield: one batched quote request for all of them.
    valuations = {}
    try:
        from yfinance.data import YfData
        from refresh_sessions import QUOTE_URL
        valuations = mb.parse_valuations(YfData().get_raw_json(
            QUOTE_URL, params={"symbols": ",".join(symbols), "fields": mb.VALUATION_FIELDS}))
    except Exception:
        _app.app.logger.warning("Breadth holdings: valuation quotes failed for %s", fund, exc_info=True)

    close = field("Close")
    rows = mb.holdings_table(top, field("High"), field("Low"), close, valuations)
    data = {
        "fund": fund,
        "holdings": rows,
        "as_of": close.dropna(how="all").index[-1].strftime("%Y-%m-%d") if len(close.dropna(how="all")) else None,
        "source": meta[0] if meta else None,
        "coverage_pct": meta[1] if meta else None,
        "holdings_as_of": (meta[2] or (meta[3] or "")[:10]) if meta else None,
        "top_weight": round(sum(h["weight"] for h in top), 2),
    }
    with _breadth_holdings_lock:
        _breadth_holdings_cache[key] = {"data": data, "expires": time.monotonic() + 600}
    return jsonify(data)


_final_attempt = {}


@_route("/api/macro/breadth/collect", methods=["POST"])
def macro_breadth_collect():
    """Daily collector for the backtest logs, polled by the app every 10 minutes.

    Cheap no-op unless there is something to record: once the latest session
    has closed and its final breadth row is missing, it rebuilds and logs it
    (plus that day's CBOE put/call). While the market is open it saves the VIX
    tab's SPX skew reading once per day.
    """
    import macro_breadth as mb
    import macro_vix as mv

    done = {"breadth": False, "put_call": False, "vix_skew": False}
    sessions = _app._breadth_finished_sessions(days=10)
    latest = sessions[-1] if sessions else None
    conn = _app.get_connection()
    try:
        mb.ensure_tables(conn)
        have_final = latest and conn.execute(
            "SELECT 1 FROM breadth_daily_log WHERE observed_on=? AND source='live' AND final=1",
            (latest.isoformat(),)).fetchone()
        have_pc = latest and conn.execute(
            "SELECT 1 FROM cboe_put_call_daily WHERE observed_on=?", (latest.isoformat(),)).fetchone()
    finally:
        conn.close()

    if latest and not have_pc:
        try:
            values = _fetch_cboe_put_call(latest)
            if values:
                conn = _app.get_connection()
                try:
                    mb.save_put_call(conn, latest, values)
                    conn.commit()
                finally:
                    conn.close()
                done["put_call"] = True
        except Exception:
            _app.app.logger.warning("Breadth collector could not fetch put/call", exc_info=True)

    retry_due = _final_attempt.get("session") != latest or time.monotonic() >= _final_attempt.get("retry_at", 0)
    if (latest and not have_final and retry_due and not _app.yahoo_gateway.is_cooling_down()
            and _breadth_lock.acquire(blocking=False)):
        try:
            _final_attempt.update(session=latest, retry_at=time.monotonic() + 3600)
            etf, members, sectors, hy, cot_rows = _breadth_inputs(force=True)
            if etf["SPY"].dropna().index[-1].date() >= latest:
                etf, members_t = etf.loc[:pd.Timestamp(latest)], members
                if members_t is not None:
                    members_t = members_t.loc[:pd.Timestamp(latest)]
                _breadth_log(etf, members_t, sectors, hy, cot_rows, True)
                _app._breadth_cache["expires"] = 0
                done["breadth"] = True
        except Exception:
            _app.app.logger.warning("Breadth collector failed", exc_info=True)
        finally:
            _breadth_lock.release()

    if _app._spx_market_open():
        try:
            conn = _app.get_connection()
            try:
                from option_skew_history import _ensure_table
                _ensure_table(conn)
                have_skew = conn.execute(
                    "SELECT 1 FROM option_skew_history WHERE ticker=? AND source=? AND observed_on=?",
                    (mv.SKEW_TICKER, mv.SKEW_SOURCE, datetime.date.today().isoformat())).fetchone()
            finally:
                conn.close()
            if not have_skew:
                raw = _app._chunked_yf_download([mv.SPX], period="5d", auto_adjust=False, progress=False)
                spot = raw["Close"].dropna()
                spot = spot[mv.SPX] if isinstance(spot, pd.DataFrame) and mv.SPX in spot else spot.squeeze()
                skew = _app._load_spx_skew(float(spot.iloc[-1]), True) if len(spot) else None
                if skew:
                    mv.skew_log(skew["skew"], record=True, expiration=skew["expiration"], dte=skew["dte"])
                    done["vix_skew"] = True
        except Exception:
            _app.app.logger.warning("VIX skew collector failed", exc_info=True)
    done["verdicts"] = _app._macro_verdict_sweep()
    try:
        done["distribution_health"] = _app._distribution_health_sweep()
    except Exception:
        _app.app.logger.warning("Could not start the Distribution Health sweep", exc_info=True)
    return jsonify({"collected": done, "session": latest.isoformat() if latest else None})


@_route("/api/macro/breadth/log", methods=["GET"])
def macro_breadth_log_csv():
    """The breadth backtest log as CSV (live and backfill rows)."""
    import csv
    import io
    import macro_breadth as mb

    conn = _app.get_connection()
    try:
        mb.ensure_tables(conn)
        cur = conn.execute("SELECT * FROM breadth_daily_log ORDER BY observed_on, source")
        header = [c[0] for c in cur.description]
        rows = cur.fetchall()
    finally:
        conn.close()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return _app.app.response_class(buf.getvalue(), mimetype="text/csv",
                              headers={"Content-Disposition": "attachment; filename=breadth_daily_log.csv"})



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
