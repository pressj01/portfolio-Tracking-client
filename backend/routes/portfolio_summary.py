"""Portfolio Summary Data

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import datetime
import json
import pandas as pd
import re
import sqlite3
import threading
import time
import urllib.request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Portfolio Summary Data (grades) ────────────────────────────────────────────

def _ticker_info_from_holding_rows(rows):
    """Deduplicate DB holding rows into the NAV coverage input shape."""
    ticker_info = {}
    for r in rows:
        tk = str(r["ticker"] if "ticker" in r.keys() else r[0]).strip().upper()
        if not tk:
            continue
        cur_price = float(r["current_price"] or 0) if "current_price" in r.keys() else 0.0
        qty = float(r["quantity"] or 0) if "quantity" in r.keys() else 0.0
        annual_income = float(r["estim_payment_per_year"] or 0) if "estim_payment_per_year" in r.keys() else 0.0
        current_value = float(r["current_value"] or 0) if "current_value" in r.keys() else cur_price * qty
        if tk not in ticker_info:
            ticker_info[tk] = {
                "current_price": cur_price,
                "quantity": qty,
                "description": r["description"] if "description" in r.keys() else "",
                "classification_type": r["classification_type"] if "classification_type" in r.keys() else "",
                "annual_income": annual_income,
                "current_value": current_value,
                "nav_erosion_scope": r["nav_erosion_scope"] if "nav_erosion_scope" in r.keys() else "auto",
                "nav_benchmark_override": r["nav_benchmark_override"] if "nav_benchmark_override" in r.keys() else None,
            }
        else:
            ticker_info[tk]["quantity"] += qty
            ticker_info[tk]["annual_income"] += annual_income
            ticker_info[tk]["current_value"] += current_value
            if cur_price > 0:
                ticker_info[tk]["current_price"] = cur_price
            if ticker_info[tk].get("nav_erosion_scope") != "test":
                scope = r["nav_erosion_scope"] if "nav_erosion_scope" in r.keys() else "auto"
                if scope == "test" or (scope == "skip" and ticker_info[tk].get("nav_erosion_scope") == "auto"):
                    ticker_info[tk]["nav_erosion_scope"] = scope
            bench_override = r["nav_benchmark_override"] if "nav_benchmark_override" in r.keys() else None
            if bench_override and not ticker_info[tk].get("nav_benchmark_override"):
                ticker_info[tk]["nav_benchmark_override"] = bench_override
    return ticker_info


def _nav_aggregate_severity(aggregate_coverage, results=None, **bands):
    """Classify portfolio NAV erosion from the dollar-weighted aggregate ratio."""
    del results
    return _app._nav_erosion_from_adjusted_ratio(aggregate_coverage, **bands)


@_route("/api/portfolio-coverage", methods=["GET"])
def portfolio_coverage():
    """Compute benchmark-adjusted NAV erosion ratio for each ticker and aggregate."""
    import warnings
    warnings.filterwarnings("ignore")

    pid = _app.get_profile_id()
    conn = _app.get_connection()
    rows = conn.execute(
        "SELECT ticker, current_price, quantity, description, classification_type, "
        "       estim_payment_per_year, current_value, nav_erosion_scope, nav_benchmark_override "
        "FROM all_account_info "
        "WHERE profile_id = ? AND quantity > 0",
        (pid,),
    ).fetchall()
    conn.close()

    ticker_info = _ticker_info_from_holding_rows(rows)
    coverage_cache_key = (
        pid,
        "destructive-nav-v16-overall-verdict",
        tuple(sorted((
            t,
            ticker_info[t].get("nav_erosion_scope", "auto"),
            ticker_info[t].get("nav_benchmark_override") or "",
        ) for t in ticker_info)),
    )
    return jsonify(_app._build_nav_coverage_payload(ticker_info, coverage_cache_key))
_NAV_ASSESSMENT_SOURCE_CACHE = {}
_NAV_ASSESSMENT_PRICE_CACHE = {}
_NAV_ASSESSMENT_PRICE_LOCKS = {}
_NAV_ASSESSMENT_PRICE_LOCK = threading.Lock()


def _nav_reference_settings_key(is_aggregate, profile_ids):
    return "nav_reference_choices_v1:" + ("a:" if is_aggregate else "p:") + ",".join(map(str, sorted(profile_ids)))


def _nav_security_profiles(conn, tickers):
    """Stored type/category data for holdings outside the reviewed registry.

    The NAV screen infers a fund's type, strategy and reference from these.
    Each source is optional: a fresh install may not have scanned yet.
    """
    tickers = sorted({str(t).strip().upper() for t in tickers if t})
    profiles = {t: {} for t in tickers}
    if not tickers:
        return profiles
    marks = ",".join("?" * len(tickers))
    sources = [
        (f"SELECT UPPER(ticker) AS t, quote_type, category, asset_class, source AS profile_source "
         f"FROM security_sector_profile WHERE UPPER(ticker) IN ({marks})", ("quote_type", "category", "asset_class", "profile_source")),
        (f"SELECT UPPER(fund_ticker) AS t, security_type FROM fund_holdings_meta WHERE UPPER(fund_ticker) IN ({marks})", ("security_type",)),
        (f"SELECT UPPER(ticker) AS t, name, asset_type, etf_category, etf_strategy FROM general_scanner_cache "
         f"WHERE UPPER(ticker) IN ({marks})", ("asset_type", "etf_category", "etf_strategy")),
        (f"SELECT UPPER(ticker) AS t, fund_kind FROM etf_type_overrides WHERE UPPER(ticker) IN ({marks})", ("fund_kind",)),
        (f"SELECT UPPER(ticker) AS t, name FROM security_names WHERE UPPER(ticker) IN ({marks})", ()),
    ]
    for sql, fields in sources:
        try:
            rows = conn.execute(sql, tickers).fetchall()
        except sqlite3.OperationalError:
            continue
        for row in rows:
            entry = profiles.get(row["t"])
            if entry is None:
                continue
            for field in fields:
                if row[field] not in (None, "") and not entry.get(field):
                    entry[field] = row[field]
            if "name" in row.keys() and row["name"]:
                entry.setdefault("names", []).append(str(row["name"]).strip())
    # Written calls/puts in the disclosed holdings answer "does it sell
    # options?" without asking. Only option-looking rows are read.
    try:
        option_rows = {}
        for row in conn.execute(
            f"SELECT UPPER(fund_ticker) AS t, symbol, name, weight_pct FROM fund_holdings "
            f"WHERE UPPER(fund_ticker) IN ({marks}) AND (UPPER(name) LIKE '%CALL%' OR UPPER(name) LIKE '%PUT%' "
            f"OR UPPER(symbol) GLOB '*[0-9][0-9][0-9][0-9][0-9][0-9][CP][0-9]*' "
            f"OR name GLOB '*[0-9][0-9]/[0-9][0-9]/[0-9][0-9]*')",
            tickers,
        ):
            option_rows.setdefault(row["t"], []).append((row["symbol"], row["name"], row["weight_pct"]))
        as_of = {row["t"]: row["as_of"] for row in conn.execute(
            f"SELECT UPPER(fund_ticker) AS t, as_of FROM fund_holdings_meta WHERE UPPER(fund_ticker) IN ({marks})", tickers)}
    except sqlite3.OperationalError:
        option_rows, as_of = {}, {}
    for ticker, rows in option_rows.items():
        summary = _app.summarize_option_holdings(rows)
        if summary:
            profiles[ticker]["option_holdings"] = summary
            if as_of.get(ticker):
                profiles[ticker]["holdings_as_of"] = str(as_of[ticker])[:10]
    return {t: entry for t, entry in profiles.items() if entry}


_NAV_STRATEGY_ANSWERS_KEY = "nav_strategy_answers_v1"


def _nav_strategy_answers(conn):
    """The user's "does this fund sell options?" answers, one per fund.

    A fund's strategy is the same in every account, so these are not scoped
    to the selected profile the way reference choices are.
    """
    saved = conn.execute("SELECT value FROM settings WHERE key = ?", (_NAV_STRATEGY_ANSWERS_KEY,)).fetchone()
    try:
        return json.loads(saved[0]) if saved else {}
    except (TypeError, ValueError):
        return {}


_NEOS_FUND_PAGE_CACHE = {}
_NEOS_FUND_PAGE_LOCK = threading.Lock()


def _fetch_neos_fund_page(ticker):
    """The neosfunds.com fund page, cached for three hours (NAV updates daily)."""
    import requests

    ticker = (ticker or "").strip().upper()
    with _NEOS_FUND_PAGE_LOCK:
        cached = _NEOS_FUND_PAGE_CACHE.get(ticker)
        if cached and time.time() - cached[0] < 3 * 3600:
            return cached[1]
    try:
        resp = requests.get(f"https://neosfunds.com/{ticker.lower()}/", timeout=15,
                            headers={"User-Agent": "PortfolioTrackingClient/1.0"})
        resp.raise_for_status()
        page = resp.text or ""
    except Exception:
        # An outage is not cached; the next assessment retries.
        return None
    with _NEOS_FUND_PAGE_LOCK:
        if len(_NEOS_FUND_PAGE_CACHE) > 64:
            _NEOS_FUND_PAGE_CACHE.clear()
        _NEOS_FUND_PAGE_CACHE[ticker] = (time.time(), page)
    return page


def _neos_nav_assessment_source(ticker, start, as_of):
    page = _fetch_neos_fund_page(ticker)
    parsed = _app.neos_nav_source.parse_fund_page(page) if page else None
    if parsed is None:
        return None
    # The same closes the price screen uses: they give the trading-day
    # calendar and the NAV cross-check, and are already cached.
    try:
        market = _app._nav_screen_market_history(ticker, start, as_of)
    except ValueError:
        market = None
    prices = {datetime.date.fromisoformat(row["date"]): row["close"] for row in (market or {}).get("prices", [])}
    splits = [(datetime.date.fromisoformat(row["date"]), row["ratio"]) for row in (market or {}).get("splits", [])]
    return _app.neos_nav_source.build_source(
        parsed, start, as_of, prices=prices or None, splits=splits,
        url=f"https://neosfunds.com/{ticker.lower()}/",
        fetched_at=datetime.datetime.now(datetime.timezone.utc).isoformat())


def _nav_assessment_period_range(conn, profile_ids, period, start_date=None, end_date=None):
    """Dates for a shared performance period, resolved the Dashboard's way.

    All Market starts at the portfolio's first trade (shared performance's
    inception policy), not at the oldest quote any fund has.
    """
    period_range = _app._resolve_total_return_period(period, start_date=start_date, end_date=end_date)
    if period_range["key"] != "all":
        return period_range
    placeholders = ",".join("?" * len(profile_ids))
    # Include transactions for positions that have since been closed.
    inception_holdings = [dict(row) for row in conn.execute(
        f"SELECT * FROM all_account_info WHERE profile_id IN ({placeholders})", profile_ids)]
    try:
        inception_transactions = [dict(row) for row in conn.execute(
            f"SELECT * FROM transactions WHERE profile_id IN ({placeholders})", profile_ids)]
    except sqlite3.OperationalError:
        inception_transactions = []
    inception = _app._portfolio_inception_date(inception_holdings, inception_transactions)
    if not inception:
        raise ValueError("The shared All Market start is unavailable; choose another date range.")
    return _app._resolve_total_return_period("all", inception_date=inception)


def _cached_nav_assessment(profile_ids, is_aggregate, window, period_range, info, choices, cash):
    """The shared NAV assessment for these funds and dates, reused for 5 minutes.

    The Dashboard and Portfolio Analytics both come through here, so the same
    holdings over the same range share one result.
    """
    # Include quantities, values and settings; cache cannot leak across accounts
    # or survive a changed position/reference. New endpoint ignores legacy caches.
    assessment_end = datetime.date.fromisoformat(period_range["end_date"]) if period_range else datetime.date.today()
    assessment_start = period_range["start_date"] if period_range else None
    cache_key = (_app.NAV_ASSESSMENT_VERSION, tuple(profile_ids), is_aggregate, window, assessment_start, assessment_end,
                 json.dumps(info, sort_keys=True), json.dumps(choices, sort_keys=True), cash)
    cached = _app._NAV_ASSESSMENT_CACHE.get(cache_key)
    if cached and time.time() - cached[0] < 300:
        return cached[1]
    result = _app._run_nav_assessment(info, choices, cash, window=window,
                                 start_date=assessment_start, as_of=assessment_end)
    if period_range:
        result["period_label"] = "All Market" if window == "ALL" else period_range["label"]
        result["shared_range"] = True
    # Retry incomplete sources on refresh instead of pinning a feed outage.
    if not any(row["capital_status"] == "unconfirmed" for row in result["results"]):
        if len(_app._NAV_ASSESSMENT_CACHE) > 24:
            _app._NAV_ASSESSMENT_CACHE.clear()
        _app._NAV_ASSESSMENT_CACHE[cache_key] = (time.time(), result)
    return result


@_route("/api/nav-assessment", methods=["GET"])
def nav_assessment_data():
    is_aggregate, profile_ids = _app.get_profile_filter()
    window = request.args.get("window", "1Y").upper()
    if window not in _app.NAV_ASSESSMENT_WINDOWS:
        return jsonify({"error": "Unsupported NAV assessment window"}), 400
    if window == "CUSTOM" and "period" not in request.args:
        return jsonify({"error": "Custom assessment requires period=custom and both dates"}), 400
    period_range = None
    conn = _app.get_connection()
    try:
        if "period" in request.args:
            try:
                period_range = _nav_assessment_period_range(
                    conn, profile_ids, request.args.get("period"),
                    start_date=request.args.get("start_date"), end_date=request.args.get("end_date"))
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
            window = period_range["key"].upper()
        info, choices, cash = _app._nav_assessment_inputs(conn, is_aggregate, profile_ids)
    finally:
        conn.close()
    return jsonify(_cached_nav_assessment(profile_ids, is_aggregate, window, period_range, info,
                                          _app._nav_saved_reference_choices(choices), cash))


@_route("/api/nav-assessment/reference/<ticker>", methods=["PUT"])
def save_nav_assessment_reference(ticker):
    ticker = ticker.strip().upper()
    try:
        choice = _app.validate_nav_reference_choice(request.get_json() or {})
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    is_aggregate, profile_ids = _app.get_profile_filter()
    key = _nav_reference_settings_key(is_aggregate, profile_ids)
    conn = _app.get_connection()
    try:
        if not conn.execute(f"SELECT 1 FROM all_account_info WHERE UPPER(ticker) = ? AND quantity > 0 AND profile_id IN ({','.join('?' * len(profile_ids))})", [ticker] + list(profile_ids)).fetchone():
            return jsonify({"error": "Holding is not in the selected account"}), 404
        saved = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        settings = json.loads(saved[0]) if saved else {}
        old = settings.get(ticker) or {}
        history = old.get("history", [])
        if old.get("choice"):
            history = (history + [{"choice": old["choice"], "saved_at": old.get("saved_at")}])[-50:]
        settings[ticker] = {"choice": choice, "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "history": history}
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(settings)))
        conn.commit()
    finally:
        conn.close()
    _app._NAV_ASSESSMENT_CACHE.clear()
    return jsonify({"ticker": ticker, "choice": choice})


@_route("/api/nav-assessment/strategy/<ticker>", methods=["PUT"])
def save_nav_strategy_answer(ticker):
    """Record whether a fund sells calls, puts, both or no options.

    An empty answer ("Not sure") removes it, so automatic detection applies again.
    """
    ticker = ticker.strip().upper()
    try:
        answer = _app.validate_nav_strategy_answer(request.get_json() or {})
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    is_aggregate, profile_ids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        if not conn.execute(
            f"SELECT 1 FROM all_account_info WHERE UPPER(ticker) = ? AND quantity > 0 "
            f"AND profile_id IN ({','.join('?' * len(profile_ids))})", [ticker] + list(profile_ids)
        ).fetchone():
            return jsonify({"error": "Holding is not in the selected account"}), 404
        answers = _nav_strategy_answers(conn)
        if answer:
            answers[ticker] = {"answer": answer,
                               "saved_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
        else:
            answers.pop(ticker, None)
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                     (_NAV_STRATEGY_ANSWERS_KEY, json.dumps(answers)))
        conn.commit()
    finally:
        conn.close()
    _app._NAV_ASSESSMENT_CACHE.clear()
    return jsonify({"ticker": ticker, "answer": answer})


def _all_held_tickers(conn):
    """Every ticker held in any profile. Symbol mapping is not profile-scoped:
    a broker symbol means the same security whichever account holds it."""
    rows = conn.execute(
        """SELECT DISTINCT UPPER(ticker) AS ticker
           FROM all_account_info
           WHERE COALESCE(quantity, 0) > 0 AND ticker IS NOT NULL AND ticker != ''
           ORDER BY 1"""
    ).fetchall()
    # A bond's CUSIP is not a symbol to map: it is priced from broker files.
    # One already mapped (a fund exported by CUSIP) is listed like any holding.
    return [r["ticker"] for r in rows if not _app._is_unmapped_cusip(r["ticker"])]


def _unpriceable_held_tickers(conn):
    """Held tickers Yahoo returns no prices for, in one batch call.

    Cheaper and far kinder to the rate limiter than probing each symbol: one
    download tells us which symbols need a candidate search at all.
    """
    tickers = _all_held_tickers(conn)
    if not tickers:
        return []
    try:
        raw = _app._chunked_yf_download(
            " ".join(tickers), period="5d", auto_adjust=True, progress=False, threads=False
        )
    except Exception:
        return []
    if raw is None or raw.empty:
        return []
    if isinstance(raw.columns, pd.MultiIndex):
        if "Close" not in raw.columns.get_level_values(0):
            return []
        close = raw["Close"]
    else:
        close = raw[["Close"]] if "Close" in raw.columns else pd.DataFrame()
        if not close.empty and len(tickers) == 1:
            close.columns = [tickers[0]]
    missing = []
    for ticker in tickers:
        if ticker not in close.columns:
            missing.append(ticker)
            continue
        try:
            if int(close[ticker].notna().sum()) == 0:
                missing.append(ticker)
        except Exception:
            missing.append(ticker)
    return missing


@_route("/api/symbol-map", methods=["GET"])
def symbol_map_list():
    """Current broker->Yahoo mappings, plus which held symbols still need one."""
    conn = _app.get_connection()
    try:
        try:
            rows = conn.execute(
                """SELECT broker_symbol, yahoo_symbol, source, note, updated_at
                   FROM symbol_map ORDER BY broker_symbol"""
            ).fetchall()
        except Exception:
            rows = []
        held = set(_all_held_tickers(conn))
    finally:
        conn.close()

    mappings = []
    for row in rows:
        broker = str(row["broker_symbol"] or "").upper()
        yahoo = str(row["yahoo_symbol"] or "").upper()
        mappings.append({
            "broker_symbol": broker,
            # A blank is a recorded miss, not a mapping to nothing.
            "yahoo_symbol": yahoo or None,
            "unlistable": not yahoo,
            "source": row["source"] or "",
            "note": row["note"] or "",
            "updated_at": row["updated_at"],
            "held": broker in held,
        })
    return jsonify({"mappings": mappings, "held_count": len(held)})


@_route("/api/symbol-map/resolve", methods=["POST"])
def symbol_map_resolve():
    """Find Yahoo spellings for held symbols Yahoo cannot price as written.

    Body may carry {"tickers": [...]} to re-probe specific symbols (which also
    clears a previously recorded miss); with no body it scans every holding.
    """
    payload = request.get_json(silent=True) or {}
    requested = [
        str(t or "").strip().upper()
        for t in (payload.get("tickers") or [])
        if str(t or "").strip()
    ]

    conn = _app.get_connection()
    try:
        if requested:
            targets = requested
        else:
            # Skip symbols already answered; a recorded miss is an answer.
            try:
                answered = {
                    str(r["broker_symbol"] or "").upper()
                    for r in conn.execute("SELECT broker_symbol FROM symbol_map")
                }
            except Exception:
                answered = set()
            targets = [t for t in _unpriceable_held_tickers(conn) if t not in answered]

        resolved, unresolved = [], []
        for ticker in targets:
            match = _app._resolve_yahoo_symbol(ticker, conn=conn)
            if match:
                resolved.append({"broker_symbol": ticker, "yahoo_symbol": match})
            else:
                unresolved.append(ticker)
        conn.commit()
    finally:
        conn.close()

    _app._symbol_map_invalidate()
    # A new mapping changes what every cached price answer was built from.
    _app._PORTFOLIO_SUMMARY_CACHE.clear()
    _app._PORTFOLIO_COVERAGE_CACHE.clear()
    return jsonify({
        "checked": len(targets),
        "resolved": resolved,
        "unresolved": unresolved,
    })


@_route("/api/symbol-map", methods=["PUT"])
def symbol_map_upsert():
    """Set or clear one mapping by hand."""
    payload = request.get_json(silent=True) or {}
    broker = str(payload.get("broker_symbol") or "").strip().upper()
    yahoo = str(payload.get("yahoo_symbol") or "").strip().upper()
    if not broker:
        return jsonify({"error": "broker_symbol is required"}), 400
    if yahoo and yahoo != broker and not _app._symbol_prices_on_yahoo(yahoo):
        # Saving a symbol Yahoo cannot price would silently reintroduce the very
        # blank the mapping exists to fix, so refuse it and say so.
        return jsonify({
            "error": f"Yahoo returns no price history for {yahoo}. Check the symbol."
        }), 400
    _app._symbol_map_write(broker, yahoo, "manual", note=payload.get("note"))
    _app._PORTFOLIO_SUMMARY_CACHE.clear()
    _app._PORTFOLIO_COVERAGE_CACHE.clear()
    return jsonify({
        "broker_symbol": broker,
        "yahoo_symbol": yahoo or None,
        "unlistable": not yahoo,
        "source": "manual",
    })


@_route("/api/symbol-map/<broker_symbol>", methods=["DELETE"])
def symbol_map_delete(broker_symbol):
    """Forget a mapping, so the symbol is asked for exactly as the broker wrote it."""
    broker = str(broker_symbol or "").strip().upper()
    conn = _app.get_connection()
    try:
        conn.execute("DELETE FROM symbol_map WHERE broker_symbol = ?", (broker,))
        conn.commit()
    except Exception:
        return jsonify({"error": "Could not remove that mapping"}), 500
    finally:
        conn.close()
    _app._symbol_map_invalidate()
    _app._PORTFOLIO_SUMMARY_CACHE.clear()
    _app._PORTFOLIO_COVERAGE_CACHE.clear()
    return jsonify({"deleted": broker})


@_route("/api/cusip-holdings", methods=["GET"])
def cusip_holdings():
    """Open holdings stored under a CUSIP, for Health of Data.

    A bond is held by CUSIP and should stay that way. A fund or stock that a
    broker exported by CUSIP instead of its ticker belongs under that ticker:
    Health of Data offers to file it there.
    """
    from transaction_import import is_cusip

    conn = _app.get_connection()
    try:
        rows = conn.execute(
            """SELECT a.ticker, a.profile_id, p.name AS account, a.description,
                      a.quantity, a.current_value
                 FROM all_account_info a LEFT JOIN profiles p ON p.id = a.profile_id
                WHERE COALESCE(a.quantity, 0) > 0 AND a.ticker IS NOT NULL"""
        ).fetchall()
        try:
            priced_as = {
                str(r["broker_symbol"] or "").upper(): str(r["yahoo_symbol"] or "").upper() or None
                for r in conn.execute("SELECT broker_symbol, yahoo_symbol FROM symbol_map")
            }
        except Exception:
            priced_as = {}
    finally:
        conn.close()
    filed = _app._broker_cusip_symbols()
    by_cusip = {}
    for row in rows:
        cusip = str(row["ticker"]).strip().upper()
        if not is_cusip(cusip):
            continue
        entry = by_cusip.setdefault(cusip, {
            "cusip": cusip, "description": row["description"] or "", "accounts": [],
            "shares": 0.0, "value": 0.0, "priced_as": priced_as.get(cusip),
            "filed_under": filed.get(cusip),
        })
        entry["accounts"].append(row["account"] or f"Account {row['profile_id']}")
        entry["shares"] += float(row["quantity"] or 0)
        entry["value"] += float(row["current_value"] or 0)
    holdings = sorted(by_cusip.values(), key=lambda e: e["cusip"])
    for entry in holdings:
        entry["shares"] = round(entry["shares"], 4)
        entry["value"] = round(entry["value"], 2)
    return jsonify({"holdings": holdings})


@_route("/api/cusip-holdings", methods=["POST"])
def file_cusip_holding():
    """File a CUSIP-exported fund under its ticker: remember the pair, so
    imports store the ticker from now on, and move what is stored under the
    CUSIP (_merge_broker_cusip_tickers)."""
    from transaction_import import is_cusip

    payload = request.get_json(silent=True) or {}
    cusip = str(payload.get("cusip") or "").strip().upper()
    ticker = str(payload.get("ticker") or "").strip().upper()
    if not is_cusip(cusip):
        return jsonify({"error": f"{cusip or 'That'} is not a CUSIP."}), 400
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", ticker) or is_cusip(ticker):
        return jsonify({"error": "Enter the fund's ticker symbol, not its CUSIP."}), 400
    if not _app._symbol_prices_on_yahoo(ticker):
        return jsonify({"error": f"Yahoo returns no price history for {ticker}. Check the symbol."}), 400
    conn = _app.get_connection()
    try:
        description = conn.execute(
            "SELECT MAX(description) FROM all_account_info WHERE UPPER(TRIM(ticker)) = ?", (cusip,)
        ).fetchone()[0]
        conn.execute(
            "INSERT OR REPLACE INTO broker_cusip_symbols (cusip, ticker, description, created_at) "
            "VALUES (?, ?, ?, ?)",
            (cusip, ticker, description, datetime.datetime.now().isoformat(timespec="seconds")),
        )
        conn.commit()
        _app._register_broker_cusip_symbols({cusip: ticker})
        merged, skipped = _app._merge_broker_cusip_tickers(conn)
    finally:
        conn.close()
    _app._PORTFOLIO_SUMMARY_CACHE.clear()
    _app._PORTFOLIO_COVERAGE_CACHE.clear()
    return jsonify({
        "cusip": cusip,
        "ticker": ticker,
        "filed": any(old == cusip for old, _ in merged),
        "skipped": skipped,
    })


_TICKER_RESEARCH_CHECKLIST = {
    "cef": "/cef-buying-checklist-evaluator",
    "option_income": "/option-income-etf-evaluator",
    "etf": "/etf-buying-checklist-evaluator",
    "stock": "/stock-buying-checklist",
}


def _ticker_research_holding(symbol):
    """Aggregate the selected portfolio's open lots for one ticker."""
    is_aggregate, profile_ids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        placeholders = ",".join("?" * len(profile_ids))
        rows = conn.execute(
            f"""SELECT ticker, description, classification_type, quantity, price_paid,
                       current_price, purchase_value, current_value, purchase_date, import_date,
                       div_frequency, reinvest, estim_payment_per_year,
                       current_annual_yield, annual_yield_on_cost, paid_for_itself,
                       nav_erosion_scope, nav_benchmark_override, total_divs_received
                FROM all_account_info
                WHERE profile_id IN ({placeholders})
                  AND UPPER(ticker) = ?
                  AND COALESCE(quantity, 0) > 0""",
            (*profile_ids, symbol),
        ).fetchall()
        history_profile_ids = _app._position_history_profile_ids(conn, is_aggregate, profile_ids)
        history_placeholders = ",".join("?" * len(history_profile_ids))
        date_rows = rows
        if history_profile_ids != list(profile_ids):
            date_rows = conn.execute(
                f"""SELECT purchase_date, import_date
                    FROM all_account_info
                    WHERE profile_id IN ({history_placeholders})
                      AND UPPER(ticker) = ?
                      AND COALESCE(quantity, 0) > 0""",
                (*history_profile_ids, symbol),
            ).fetchall()
        valid_transaction = conn.execute(
            f"""SELECT transaction_date
                FROM transactions
                WHERE profile_id IN ({history_placeholders})
                  AND UPPER(ticker) = ?
                  AND UPPER(COALESCE(transaction_type, '')) = 'BUY'
                  AND date(transaction_date) IS NOT NULL
                ORDER BY date(transaction_date), {_app._transaction_order_expression(conn)}, id
                LIMIT 1""",
            (*history_profile_ids, symbol),
        ).fetchone()
    finally:
        conn.close()
    if not rows:
        return None, []

    first = rows[0]
    quantity = 0.0
    purchase_value = 0.0
    current_value = 0.0
    annual_income = 0.0
    total_divs = 0.0
    paid_weight = 0.0
    paid_qty = 0.0
    current_price = _app._json_float(first["current_price"] if "current_price" in first.keys() else None)
    valid_purchase_dates = [
        parsed
        for parsed in (_app._portfolio_event_date(row["purchase_date"]) for row in date_rows)
        if parsed is not None
    ]
    purchase_date = min(valid_purchase_dates) if valid_purchase_dates else None
    purchase_date_source = "purchase_date" if purchase_date is not None else None
    if purchase_date is None and valid_transaction:
        purchase_date = _app._portfolio_event_date(valid_transaction["transaction_date"])
        purchase_date_source = "transaction_date" if purchase_date is not None else None
    if purchase_date is None:
        valid_import_dates = [
            parsed
            for parsed in (_app._portfolio_event_date(row["import_date"]) for row in date_rows)
            if parsed is not None
        ]
        purchase_date = min(valid_import_dates) if valid_import_dates else None
        purchase_date_source = "import_date" if purchase_date is not None else None
    for row in rows:
        qty = _app._json_float(row["quantity"] if "quantity" in row.keys() else None) or 0.0
        quantity += qty
        purchase_value += _app._json_float(row["purchase_value"] if "purchase_value" in row.keys() else None) or 0.0
        current_value += _app._json_float(row["current_value"] if "current_value" in row.keys() else None) or 0.0
        annual_income += _app._json_float(
            row["estim_payment_per_year"] if "estim_payment_per_year" in row.keys() else None
        ) or 0.0
        total_divs += _app._json_float(
            row["total_divs_received"] if "total_divs_received" in row.keys() else None
        ) or 0.0
        price_paid = _app._json_float(row["price_paid"] if "price_paid" in row.keys() else None)
        if price_paid is not None and qty > 0:
            paid_weight += price_paid * qty
            paid_qty += qty
        live_price = _app._json_float(row["current_price"] if "current_price" in row.keys() else None)
        if live_price:
            current_price = live_price

    holding = {
        "ticker": symbol,
        "description": first["description"] if "description" in first.keys() else "",
        "classification_type": first["classification_type"] if "classification_type" in first.keys() else "",
        "quantity": round(quantity, 6),
        "price_paid": round(paid_weight / paid_qty, 6) if paid_qty else _app._json_float(
            first["price_paid"] if "price_paid" in first.keys() else None
        ),
        "current_price": current_price,
        "purchase_value": round(purchase_value, 2),
        "current_value": round(current_value, 2),
        "purchase_date": purchase_date.isoformat() if purchase_date else None,
        "purchase_date_source": purchase_date_source,
        "div_frequency": first["div_frequency"] if "div_frequency" in first.keys() else None,
        "reinvest": first["reinvest"] if "reinvest" in first.keys() else None,
        "estim_payment_per_year": round(annual_income, 2),
        "current_annual_yield": _app._json_float(
            first["current_annual_yield"] if "current_annual_yield" in first.keys() else None
        ),
        "annual_yield_on_cost": _app._json_float(
            first["annual_yield_on_cost"] if "annual_yield_on_cost" in first.keys() else None
        ),
        "paid_for_itself": _app._json_float(
            first["paid_for_itself"] if "paid_for_itself" in first.keys() else None
        ),
        "total_divs_received": round(total_divs, 2),
        "nav_erosion_scope": first["nav_erosion_scope"] if "nav_erosion_scope" in first.keys() else "auto",
        "nav_benchmark_override": first["nav_benchmark_override"] if "nav_benchmark_override" in first.keys() else None,
    }
    return holding, rows


def _ticker_research_explicit_etf(holding):
    classification = str((holding or {}).get("classification_type") or "").strip().upper()
    description = str((holding or {}).get("description") or "").strip().upper()
    return (
        "ETF" in classification
        or "EXCHANGE TRADED" in classification
        or " ETF" in f" {description}"
        or description.endswith("ETF")
    )


def _ticker_research_nav_payload(symbol, holding):
    """Compute NAV coverage for one held ticker when no portfolio cache exists."""
    cached = _app._ticker_research_cached_nav(symbol, holding)
    if cached is not None:
        return cached

    ticker_info = {
        symbol: {
            "current_price": _app._json_float(holding.get("current_price")) or 0.0,
            "quantity": _app._json_float(holding.get("quantity")) or 0.0,
            "description": holding.get("description") or "",
            "classification_type": holding.get("classification_type") or "",
            "annual_income": _app._json_float(holding.get("estim_payment_per_year")) or 0.0,
            "current_value": _app._json_float(holding.get("current_value")) or 0.0,
            "nav_erosion_scope": holding.get("nav_erosion_scope") or "auto",
            "nav_benchmark_override": holding.get("nav_benchmark_override"),
        }
    }
    _, profile_ids = _app.get_profile_filter()
    cache_key = None
    if len(profile_ids) == 1:
        cache_key = (
            profile_ids[0],
            "ticker-research-nav-v3-overall-verdict",
            symbol,
            ticker_info[symbol]["nav_erosion_scope"],
            ticker_info[symbol]["nav_benchmark_override"] or "",
        )
    payload = _app._build_nav_coverage_payload(ticker_info, cache_key=cache_key)
    return next(
        (dict(row) for row in payload.get("results") or [] if row.get("ticker") == symbol),
        None,
    )


def _ticker_research_links(symbol, kind, holding):
    encoded = urllib.parse.quote(symbol)
    amount = None
    if holding and holding.get("current_value"):
        try:
            amount = max(1, int(round(float(holding["current_value"]))))
        except (TypeError, ValueError):
            amount = None
    nav_params = [f"ticker={encoded}"]
    if amount:
        nav_params.append(f"amount={amount}")
    if holding and holding.get("purchase_date"):
        nav_params.append(f"start={urllib.parse.quote(str(holding['purchase_date']))}")
    benchmark = (holding or {}).get("nav_benchmark_override")
    if benchmark:
        nav_params.append(f"benchmark={urllib.parse.quote(str(benchmark).upper())}")
    checklist = _TICKER_RESEARCH_CHECKLIST.get(kind) or _TICKER_RESEARCH_CHECKLIST["stock"]
    return {
        "research": f"/security-research?ticker={encoded}",
        "closed_cef": f"/closed-cef-info/{encoded}",
        "nav_erosion": f"/nav-erosion?{'&'.join(nav_params)}",
        "etf_screen": f"/etf-screen?ticker={encoded}",
        "checklist": f"{checklist}?ticker={encoded}",
    }


@_route("/api/ticker-research/<ticker>", methods=["GET"])
def ticker_research(ticker):
    """One-ticker research snapshot: position, CEF quote, NAV coverage, and deep-link paths."""
    symbol = re.sub(r"[^A-Za-z0-9.\-]", "", ticker or "").upper()
    if not symbol:
        return jsonify({"error": "Ticker is required."}), 400

    holding, _ = _ticker_research_holding(symbol)
    cef_universe = {} if _ticker_research_explicit_etf(holding) else _app._cef_row_map()
    cef = cef_universe.get(symbol)
    kind = _app._ticker_research_kind(symbol, cef, holding, cef_universe)
    nav = _app._ticker_research_cached_nav(symbol, holding) if holding else None

    kind_label = {
        "cef": "Closed-End Fund",
        "option_income": "Option-Income ETF",
        "etf": "ETF",
        "stock": "Stock",
    }.get(kind, "Security")

    return jsonify({
        "ticker": symbol,
        "kind": kind,
        "kind_label": kind_label,
        "holding": holding,
        "cef": cef,
        "nav": nav,
        "links": _ticker_research_links(symbol, kind, holding),
    })


@_route("/api/ticker-research/<ticker>/nav", methods=["GET"])
def ticker_research_nav(ticker):
    """Return cached or on-demand NAV coverage for one current position."""
    symbol = re.sub(r"[^A-Za-z0-9.\-]", "", ticker or "").upper()
    if not symbol:
        return jsonify({"error": "Ticker is required."}), 400
    holding, _ = _ticker_research_holding(symbol)
    if not holding:
        return jsonify({"ticker": symbol, "nav": None})
    return jsonify({"ticker": symbol, "nav": _ticker_research_nav_payload(symbol, holding)})


def _closure_risk_money(v):
    """Compact money label for closure-risk reason strings ($18.2M, $1.2B, $63k)."""
    if v is None:
        return "n/a"
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "n/a"
    if v >= 1e9:
        return f"${v / 1e9:.1f}B"
    if v >= 1e6:
        return f"${v / 1e6:.1f}M"
    if v >= 1e3:
        return f"${v / 1e3:.0f}k"
    return f"${v:.0f}"


# A fund seeded under a year ago is supposed to be small. Past that, the
# same asset and fee tests apply at full strength.
_CLOSURE_MIN_AGE_YEARS = 1.0


def _closure_risk_reason(tier, aum, er, est_revenue, fund_age_years, softened):
    """Plain-English tooltip explaining an ETF's closure-risk tier."""
    parts = [f"{_closure_risk_money(aum)} AUM"]
    if er is not None:
        parts.append(f"{er * 100:.2f}% ER")
    if est_revenue is not None:
        parts.append(f"~{_closure_risk_money(est_revenue)}/yr est. fee revenue")
    facts = " · ".join(parts)
    tail = {
        "high": "Well below the ~$500k a fund typically needs to cover its running costs — elevated chance the issuer closes it.",
        "elevated": "Below the fee revenue most funds need to stay profitable — worth watching for a closure notice.",
        "watch": "On the small side; comfortably profitable territory starts around $50M / ~$500k in annual fees.",
        "ok": "Comfortably above the size at which funds are usually shut down.",
        "new": "Under a year old, so a small asset base is not rated as closure risk.",
    }.get(tier, "")
    age = ""
    if fund_age_years is not None:
        if fund_age_years < 1:
            months = max(1, int(round(fund_age_years * 12)))
            age = f" Fund launched ~{months} month{'s' if months != 1 else ''} ago."
        else:
            age = f" Fund is ~{fund_age_years:.1f} years old."
    return f"{facts} — {tail}{age}".strip()


def _assess_etf_closure_risk(info):
    """Estimate an ETF's closure risk from AUM, expense ratio, and fund age.

    ETF issuers earn roughly (AUM × expense ratio) per year; a fund becomes a
    closure candidate when that fee revenue can't cover its running costs
    (~$250k–$500k/yr for a small fund). Raw AUM alone is misleading — a cheap
    fund needs far more assets to break even than an expensive one — so we
    combine an estimated-revenue test with AUM floors. A fund under a year old
    is not rated: issuers seed new funds small on purpose. From the first
    anniversary the same tests apply at full strength.

    Returns None for anything that is not an ETF (individual stocks don't get
    liquidated for being small). Otherwise a dict with the tier
    ('ok' | 'watch' | 'elevated' | 'high' | 'new' | 'unknown'), the inputs, and a
    plain-English reason for the dashboard tooltip.
    """
    if not isinstance(info, dict):
        return None
    quote_type = (info.get("quoteType") or "").upper()
    if quote_type != "ETF":
        return None

    aum = info.get("totalAssets") or info.get("totalNetAssets")
    try:
        aum = float(aum) if aum is not None else None
    except (TypeError, ValueError):
        aum = None

    er = info.get("annualReportExpenseRatio")
    if er is None:
        er = info.get("netExpenseRatio")
    try:
        er = float(er) if er is not None else None
    except (TypeError, ValueError):
        er = None
    # Yahoo sometimes returns the expense ratio as a percent (0.35) instead of a
    # fraction (0.0035). Anything above ~5% is certainly a percent-scaled value.
    if er is not None and er > 0.05:
        er = er / 100.0

    inception = info.get("fundInceptionDate")
    fund_age_years = None
    try:
        if inception:
            fund_age_years = max(0.0, (time.time() - float(inception)) / (365.25 * 86400))
    except (TypeError, ValueError):
        fund_age_years = None
    is_new = fund_age_years is not None and fund_age_years < _CLOSURE_MIN_AGE_YEARS

    est_revenue = aum * er if (aum is not None and er is not None) else None

    if aum is None:
        return {
            "tier": "unknown", "aum": None, "expense_ratio": er,
            "est_revenue": None, "fund_age_years": fund_age_years,
            "is_new": is_new, "quote_type": quote_type,
            "reason": "Fund size (AUM) unavailable from the data provider — closure risk can't be estimated.",
        }

    # Break-even style thresholds. Estimated annual fee revenue drives the call
    # when we can compute it; the AUM floors act as a fallback and hard floor.
    watch_rev, elev_rev, high_rev = 500_000, 350_000, 150_000
    watch_aum, elev_aum, high_aum = 50_000_000, 25_000_000, 10_000_000

    def _hit(rev_threshold, aum_threshold):
        rev_hit = est_revenue is not None and est_revenue < rev_threshold
        return rev_hit or aum < aum_threshold

    if _hit(high_rev, high_aum):
        tier = "high"
    elif _hit(elev_rev, elev_aum):
        tier = "elevated"
    elif _hit(watch_rev, watch_aum):
        tier = "watch"
    else:
        tier = "ok"

    # New funds are seeded small on purpose. Leave them off the closure list
    # until they have been around for a year; after that, keep the real tier.
    softened = False
    if is_new and tier in ("watch", "elevated", "high"):
        tier = "new"
        softened = True

    return {
        "tier": tier, "aum": aum, "expense_ratio": er,
        "est_revenue": est_revenue, "fund_age_years": fund_age_years,
        "is_new": is_new, "quote_type": quote_type,
        "reason": _closure_risk_reason(tier, aum, er, est_revenue, fund_age_years, softened),
    }


def _etf_provider_fund_facts(conn, tickers):
    """AUM / expense ratio from the local provider catalog (no Yahoo round-trip)."""
    symbols = [str(t or "").strip().upper() for t in (tickers or []) if str(t or "").strip()]
    if not symbols:
        return {}
    placeholders = ",".join("?" * len(symbols))
    try:
        rows = conn.execute(
            f"""SELECT UPPER(symbol) AS ticker,
                       MAX(assets) AS assets,
                       MAX(exp_ratio) AS exp_ratio
                  FROM etf_provider_funds
                 WHERE UPPER(symbol) IN ({placeholders})
                 GROUP BY UPPER(symbol)""",
            symbols,
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    facts = {}
    for row in rows:
        ticker = str(row["ticker"] or "").strip().upper()
        if ticker:
            facts[ticker] = {"assets": row["assets"], "exp_ratio": row["exp_ratio"]}
    return facts


def _known_fund_assets(conn, tickers):
    """AUM from the feeds ETF Compare and Security Research already use.

    An official issuer profile wins, matching Security Research. Otherwise the
    number is NEOS assets, Yahoo total assets, then the provider catalog,
    which is the ETF Compare order.
    """
    symbols = []
    seen = set()
    for raw in tickers or []:
        symbol = str(raw or "").strip().upper()
        if symbol and symbol not in seen:
            seen.add(symbol)
            symbols.append(symbol)
    if not symbols:
        return {}
    catalog = _etf_provider_fund_facts(conn, symbols)
    try:
        neos = _app._neos_fund_facts_batch(symbols, timeout_sec=4)
    except Exception:
        neos = {}
    assets_by_ticker = {}
    for symbol in symbols:
        assets = None
        profile = None
        try:
            if _app._is_xfunds_fund(symbol):
                profile = _app._fetch_xfunds_etf_profile(symbol)
            elif _app._is_tappalpha_fund(symbol):
                profile = _app._fetch_tappalpha_etf_profile(symbol)
            elif _app._is_quantify_fund(symbol):
                profile = _app._fetch_quantify_etf_profile(symbol)
        except Exception:
            profile = None
        if isinstance(profile, dict):
            assets = profile.get("total_assets") or profile.get("assets")
        if not assets:
            assets = (neos.get(symbol) or {}).get("assets")
        if not assets:
            try:
                info = _app._cached_yf_info(_app._yf_ticker(symbol), symbol) or {}
            except Exception:
                info = {}
            assets = info.get("totalAssets") or info.get("totalNetAssets")
        if not assets:
            assets = (catalog.get(symbol) or {}).get("assets")
        value = _app._json_float(assets)
        if value and value > 0:
            assets_by_ticker[symbol] = value
    return assets_by_ticker


def _yf_ticker_info_cached_or_fetch(ticker, timeout_sec=4):
    """Yahoo .info with the 24h cache, timed so a hung quote cannot stall grades.

    A timeout does not cache an empty payload — the next missing-ticker recovery
    can try again. A successful empty dict is cached so we do not keep hammering
    Yahoo for a symbol that has no quoteSummary.
    """
    ticker = str(ticker or "").strip().upper()
    if not ticker:
        return {}
    now = time.time()
    cached = _app._ticker_info_cache.get(ticker)
    if cached and (now - cached.get("ts", 0)) < 86400:
        return cached.get("info") or {}
    info = None
    try:
        import yfinance as yf
        from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
        with ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(lambda: _app._yf_ticker(ticker).info or {})
            try:
                info = fut.result(timeout=timeout_sec) or {}
            except FuturesTimeout:
                return {}
    except Exception:
        info = {}
    _app._ticker_info_cache[ticker] = {"info": info, "ts": now}
    return info


def _yahoo_listed_symbol(ticker):
    """Return the Yahoo symbol if it differs from ``ticker``, else None."""
    info = _yf_ticker_info_cached_or_fetch(ticker)
    listed = str((info or {}).get("symbol") or "").strip().upper()
    current = str(ticker or "").strip().upper()
    if listed and listed != current:
        return listed, info
    return None, info


def _inception_iso_from_info(info):
    """Launch date from a Yahoo .info payload, as YYYY-MM-DD."""
    if not isinstance(info, dict):
        return None
    raw = info.get("fundInceptionDate")
    if raw in (None, ""):
        return None
    try:
        stamp = float(raw)
    except (TypeError, ValueError):
        stamp = None
    try:
        if stamp is not None and stamp > 1e9:
            return datetime.datetime.fromtimestamp(
                stamp, datetime.timezone.utc
            ).strftime("%Y-%m-%d")
        parsed = pd.Timestamp(raw)
        if pd.isna(parsed):
            return None
        return parsed.strftime("%Y-%m-%d")
    except Exception:
        return None


def _saved_yahoo_info(ticker):
    """Yahoo fund facts already saved by research or dividend screens.

    Closure ratings must not call quoteSummary. A cold in-memory cache would
    otherwise skip every ETF the provider catalog does not list, even when a
    saved quote already has assets, fees, and a launch date. ``info`` wins
    when it has assets; the dividend-safety copy is the same shape and covers
    symbols that never had a full quote saved.
    """
    ticker = str(ticker or "").strip().upper()
    if not ticker:
        return {}
    fallback = None
    for kind in ("info", "dividend_safety_info"):
        try:
            payload = _app._load_persisted_market_payload("yahoo", ticker, kind)
        except Exception:
            payload = None
        if not isinstance(payload, dict):
            continue
        quote_type = str(payload.get("quoteType") or "").upper()
        assets = payload.get("totalAssets") or payload.get("totalNetAssets")
        if quote_type != "ETF" and not assets:
            continue
        if assets:
            return payload
        if fallback is None and quote_type == "ETF":
            fallback = payload
    return fallback or {}


def _ticker_closure_risk_from_local_sources(tickers, fund_facts=None):
    """ETF closure risk from saved quotes and the provider catalog.

    The dashboard grade endpoint used to call _yf_ticker(t).info for every
    holding before downloading prices. Yahoo's quoteSummary is far slower than
    the history download, so Portfolio Grade / Sharpe / beta sat blank for a
    long time (or never landed if the .info storm rate-limited the download).
    Saved quotes from other screens fill that gap without a live lookup.
    """
    result = {}
    fund_facts = fund_facts or {}
    now = time.time()
    for raw in tickers or []:
        ticker = str(raw or "").strip().upper()
        if not ticker:
            continue
        info = {}
        cached = _app._ticker_info_cache.get(ticker)
        if cached and (now - cached.get("ts", 0)) < 86400:
            info = cached.get("info") or {}
        if not info:
            info = _saved_yahoo_info(ticker)
        facts = fund_facts.get(ticker) or {}
        saved_assets = None
        if isinstance(info, dict):
            saved_assets = info.get("totalAssets") or info.get("totalNetAssets")
        # An issuer figure (NEOS Net Assets) beats everything. A saved Yahoo
        # quote beats the seed catalog, which is a point-in-time snapshot and
        # was leaving established funds off this list — and flagging others
        # on a size they have since outgrown. The catalog is the fallback
        # when nothing newer was saved.
        if facts.get("assets") and (facts.get("source") or not saved_assets):
            risk = _app._assess_etf_closure_risk_with_fallback(info, {
                "total_assets": facts.get("assets"),
                "expense_ratio_pct": facts.get("exp_ratio"),
                "inception_date": facts.get("inception_date") or _inception_iso_from_info(info),
                "fund_type": "ETF",
                "data_source": facts.get("source") or "ETF provider catalog",
            })
            if risk is not None and facts.get("source"):
                risk = dict(risk)
                risk["aum_source"] = facts["source"]
                risk["reason"] = f"{risk.get('reason') or ''} AUM from {facts['source']}.".strip()
        else:
            risk = _assess_etf_closure_risk(info) if info else None
        if risk is not None:
            result[ticker] = risk
    return result


@_route("/api/portfolio-summary/data", methods=["GET"])
def portfolio_summary_data():
    """Compute period-aware ticker and portfolio grades via yfinance."""
    import warnings
    import numpy as np
    from grading import (
        ticker_score_breakdown,
        grade_portfolio,
        min_observations_for_window,
        portfolio_returns_frame,
        _beta,
    )
    warnings.filterwarnings("ignore")

    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    placeholders = ",".join("?" * len(pids))
    # Gate on actually-held market value, NOT cost basis. Grades/beta/deltas are
    # derived purely from market price history, so a real position with a missing
    # cost basis (e.g. a broker import that left purchase_value = 0, like QQQI /
    # BTCI in some IRA accounts) must still be graded — keying on purchase_value
    # would silently drop it from the ticker set and blank its risk columns.
    rows = conn.execute(
        f"""SELECT ticker, SUM(current_value) AS current_value,
                   MIN(purchase_date) AS purchase_date,
                   MIN(import_date) AS import_date
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND quantity > 0 AND current_value > 0
            GROUP BY ticker""",
        pids,
    ).fetchall()
    transaction_rows = conn.execute(
        f"""SELECT ticker, profile_id, transaction_type, transaction_date,
                   shares, price_per_share, fees
            FROM transactions
            WHERE profile_id IN ({placeholders})
              AND transaction_date IS NOT NULL
            ORDER BY transaction_date, {_app._transaction_order_expression(conn)}, id""",
        pids,
    ).fetchall()
    if not rows:
        conn.close()
        return jsonify({"error": "No data"}), 400
    # Catalog AUM/expense for closure-risk badges. Read while we already have
    # the connection so grades never need a live Yahoo .info pass to fill them.
    ticker_fund_facts = _etf_provider_fund_facts(conn, [r["ticker"] for r in rows])
    conn.close()

    period = request.args.get("period", "1y").strip().lower()
    custom_start = request.args.get("start_date", "").strip()
    custom_end = request.args.get("end_date", "").strip()
    grading_settings = _app._request_grading_settings()
    # Life is cost-basis G/L, not a daily-return window. Grade/Sharpe/beta
    # need a price series, so do not resolve `lifetime` through the market
    # calendar (that raises 400) and do not pretend cost basis is a grade.
    if period == "lifetime":
        tickers = [r["ticker"] for r in rows]
        blank_risk = {
            "beta": None,
            "alpha": None,
            "beta_benchmark": None,
            "delta_up": None,
            "delta_down": None,
        }
        return jsonify({
            "ticker_grades": {t: {"grade": "N/A", "score": None} for t in tickers},
            "ticker_risk": {t: dict(blank_risk) for t in tickers},
            "portfolio_grade": {
                "period_key": "lifetime",
                "period_label": "Lifetime",
                "grade_not_applicable": True,
            },
            "ticker_closure_risk": {},
            "period_key": "lifetime",
            "period_label": "Lifetime",
            "grade_not_applicable": True,
            "window_too_short": False,
            "window_observations": 0,
            "min_observations": None,
        })
    holdings_for_inception = [dict(row) for row in rows]
    transactions_for_inception = [dict(row) for row in transaction_rows]
    inception_date = _app._portfolio_inception_date(
        holdings_for_inception,
        transactions_for_inception,
    )
    try:
        period_range = _app._resolve_total_return_period(
            period,
            start_date=custom_start,
            end_date=custom_end,
            inception_date=inception_date,
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    tickers = [r["ticker"] for r in rows]
    # Key on ticker set + profile so intraday price movement doesn't bust the cache.
    # Weights within the 30-min window will be slightly stale if prices move, which
    # is acceptable for grade/ratio display; a buy/sell changes the ticker set and
    # naturally invalidates.
    cache_key = (
        "summary-beta-v5-ticker-alpha",
        tuple(pids),
        tuple(sorted(r["ticker"] for r in rows)),
        period_range["key"],
        period_range["start_date"],
        period_range["end_date"],
        json.dumps(grading_settings, sort_keys=True),
    )
    default_ticker_grades = {t: {"grade": "N/A", "score": None} for t in tickers}
    cache_entry = _app._PORTFOLIO_SUMMARY_CACHE.get(cache_key)
    cached_ts, cached = cache_entry if cache_entry else (0, None)
    now = time.time()
    if cached and (now - cached_ts) < _app._PORTFOLIO_SUMMARY_TTL_SEC:
        return jsonify(cached)
    benchmark_symbols = {"sp500": "SPY", "nasdaq": "QQQ"}
    all_dl = list(set(tickers + list(benchmark_symbols.values())))

    # Do NOT call _yf_ticker(t).info for every holding before the history
    # download. quoteSummary is much slower than history and rate-limits the
    # subsequent Close download, which is what the grade / Sharpe / beta cards
    # actually need. Renames are resolved only for symbols the batch omitted.
    # Closure-risk badges come from the local provider catalog + info cache,
    # except NEOS funds, whose catalog AUM is a stale snapshot; those read the
    # issuer's cached Net Assets (parallel, time-bounded, warm after one load).
    rename_map = {}
    ticker_fund_facts = _app._overlay_neos_fund_facts(ticker_fund_facts, tickers)
    ticker_closure_risk = _ticker_closure_risk_from_local_sources(tickers, ticker_fund_facts)

    try:
        raw = _app._chunked_yf_download(
            " ".join(all_dl),
            **period_range["yf_kwargs"],
            auto_adjust=True,
            progress=False,
            threads=False,
        )
        if raw.empty:
            if cached:
                return jsonify(cached)
            return jsonify(ticker_grades=default_ticker_grades, portfolio_grade={}, ticker_closure_risk=ticker_closure_risk, unpriced_tickers=tickers, price_feed_outage=True)
    except Exception as e:
        if cached:
            return jsonify(cached)
        return jsonify(ticker_grades=default_ticker_grades, portfolio_grade={}, ticker_closure_risk=ticker_closure_risk, unpriced_tickers=tickers, price_feed_outage=True, warning=str(e))

    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].dropna(how="all") if "Close" in raw.columns.get_level_values(0) else pd.DataFrame()
    else:
        close = raw[["Close"]].dropna(how="all") if "Close" in raw.columns else pd.DataFrame()
        if not close.empty:
            close.columns = [all_dl[0]]

    if close.empty:
        if cached:
            return jsonify(cached)
        return jsonify(ticker_grades=default_ticker_grades, portfolio_grade={}, unpriced_tickers=tickers, price_feed_outage=True)

    # Map renamed ticker columns back to original names
    for old_t, new_t in rename_map.items():
        if old_t not in close.columns and new_t in close.columns:
            close[old_t] = close[new_t]

    # yfinance silently drops the occasional symbol from a batch download — and
    # that includes the SPY/QQQ benchmarks, not just holdings. When a benchmark
    # goes missing the whole beta system (per-ticker best-fit beta AND the
    # portfolio Beta card) blanks out with "Relative move unavailable" even
    # though every holding graded fine. Re-fetch any missing benchmark
    # individually (cheap, rare) BEFORE we derive the benchmark return series.
    for _bsym in benchmark_symbols.values():
        if _bsym in close.columns:
            continue
        try:
            r = _app._chunked_yf_download(
                _bsym,
                **period_range["yf_kwargs"],
                auto_adjust=True,
                progress=False,
                threads=False,
            )
            series = _app._yf_close_series(r, _bsym)
            if series is None:
                continue
            close[_bsym] = series
        except Exception:
            continue

    bench_close = close["SPY"] if "SPY" in close.columns else None
    bench_ret = bench_close.pct_change().dropna() if bench_close is not None else None
    benchmark_returns = {}
    for benchmark_key, benchmark_symbol in benchmark_symbols.items():
        benchmark_close = close[benchmark_symbol] if benchmark_symbol in close.columns else None
        benchmark_returns[benchmark_key] = benchmark_close.pct_change().dropna() if benchmark_close is not None else None
    benchmark_closes = [
        (symbol, close[symbol])
        for symbol in benchmark_symbols.values()
        if symbol in close.columns
    ]

    ticker_grades = {}
    ticker_risk = {}
    available = []

    # The ratio helpers default to needing 30 daily observations, which is more
    # than a short window can ever hold — a 1-month grade would blank every card
    # on a technicality rather than grade the month the user picked. Scale the
    # floor to the history this window actually downloaded. None means even the
    # absolute floor is out of reach (the 7-day window is ~5 trading days), which
    # the response reports so the UI can say so instead of showing empty cards.
    window_observations = max(len(close.index) - 1, 0)
    min_obs = min_observations_for_window(window_observations)
    window_too_short = min_obs is None
    effective_min_obs = min_obs if min_obs is not None else 10 ** 9

    def _blank_risk():
        return {
            "beta": None,
            "alpha": None,
            "beta_benchmark": None,
            "delta_up": None,
            "delta_down": None,
        }

    def _compute_ticker_metrics(t, tc):
        """Grade + best-fit beta/deltas for one ticker's close series.

        Returns True when the ticker priced well enough to grade (so it can join
        the portfolio-level regression), False otherwise. Always populates
        ticker_grades[t] and ticker_risk[t].
        """
        # min_obs counts returns, and n closes yield n-1. With exactly min_obs
        # closes, ticker_score's dead-series guard fails the length check and
        # scores 0, an "F" for nothing worse than a short history.
        if tc is None or len(tc) <= effective_min_obs:
            # Say why in the grade popup, so N/A is never a mystery.
            closes = 0 if tc is None else int(len(tc))
            if tc is None or closes == 0:
                reason = "No price history was returned for this symbol in the selected window."
            elif window_too_short:
                reason = (
                    f"The selected window holds only {window_observations} trading days; "
                    "ratios need at least 15 before they mean anything."
                )
            else:
                reason = (
                    f"Only {closes} daily closes in the window; grading needs more than "
                    f"{effective_min_obs} (the floor scales with the window length)."
                )
            ticker_grades[t] = {
                "grade": "N/A",
                "score": None,
                "breakdown": {
                    "kind": "holding",
                    "status": "insufficient_history",
                    "reason": reason,
                    "closes": closes,
                    "min_observations": None if window_too_short else effective_min_obs,
                },
            }
            ticker_risk[t] = _blank_risk()
            return False
        try:
            tr = tc.pct_change().dropna()
            breakdown = ticker_score_breakdown(
                tc, tr, bench_ret, min_obs=effective_min_obs,
                grading_settings=grading_settings,
            )
            breakdown["period_label"] = period_range["label"]
            ticker_grades[t] = {
                "grade": breakdown["letter"],
                "score": breakdown["score"],
                "breakdown": breakdown,
            }
            # _best_fit_beta already regresses on a 15-observation floor, which
            # is exactly the shortest window this endpoint will grade, so it
            # needs no scaling of its own.
            ticker_risk[t] = _app._risk_profile(
                tc, benchmark_closes,
                delta_min_days=min(10, max(3, effective_min_obs // 3)),
            )
            return True
        except Exception:
            ticker_grades[t] = {"grade": "N/A", "score": None}
            ticker_risk[t] = _blank_risk()
            return False

    for t in tickers:
        tc = close[t].dropna() if t in close.columns else None
        if _compute_ticker_metrics(t, tc):
            available.append(t)

    # Recovery pass: yfinance silently drops the occasional single symbol from a
    # batch download, leaving that ticker with no price column and a blank
    # beta/delta row — which then gets cached for the full TTL even though the
    # rest of the portfolio graded fine. Re-fetch just the missing symbols
    # individually (rare, so cheap) and recompute before we build the response.
    #
    # "Dropped" is NOT the same as "column absent". When Yahoo rate-limits part
    # of a batch, yfinance still emits a column for every requested symbol and
    # fills the failed ones with NaN end to end. Keying this pass on
    # `t not in close.columns` therefore never fired for the failure mode that
    # actually happens, so a rate-limited symbol graded "N/A" and that N/A was
    # cached for the full TTL. Treat a column with no usable observations as
    # missing too. An all-NaN column is unambiguously a failed download — a
    # genuinely young fund returns a short series, not an empty one — so this
    # does not re-download brand-new listings on every load.
    def _has_no_prices(t):
        if t not in close.columns:
            return True
        try:
            return int(close[t].notna().sum()) == 0
        except Exception:
            return True

    #
    # Bound the retry, though. This pass exists for the *occasional* dropped
    # symbol; when Yahoo throttles the account, the whole batch comes back NaN,
    # and firing one request per holding (plus an .info lookup each in the
    # rename pass below) turns a single throttled call into dozens — slower for
    # the user and more likely to extend the throttle. If most of the portfolio
    # failed, or the benchmark itself failed, it is a feed-wide outage: report
    # it and let the next load retry, rather than retrying symbol by symbol.
    unpriced_after_batch = [t for t in tickers if _has_no_prices(t)]
    feed_wide_outage = bool(unpriced_after_batch) and (
        bench_close is None
        or len(unpriced_after_batch) > max(1, len(tickers) // 2)
    )

    missing = [] if feed_wide_outage else list(unpriced_after_batch)
    for t in missing:
        try:
            r = _app._chunked_yf_download(
                t,
                **period_range["yf_kwargs"],
                auto_adjust=True,
                progress=False,
                threads=False,
            )
            series = _app._yf_close_series(r, t)
            if series is None:
                continue
            close[t] = series
            if _compute_ticker_metrics(t, close[t].dropna()) and t not in available:
                available.append(t)
        except Exception:
            continue

    # Renames are the remaining miss: history under the old ticker is empty, but
    # Yahoo's listed symbol still prices. Only those leftover names pay for an
    # .info lookup — not the whole portfolio.
    still_missing = [] if feed_wide_outage else [t for t in tickers if _has_no_prices(t)]
    for t in still_missing:
        try:
            new_t, listed_info = _yahoo_listed_symbol(t)
            if listed_info and t not in ticker_closure_risk:
                listed_risk = _assess_etf_closure_risk(listed_info)
                if listed_risk is not None:
                    ticker_closure_risk[t] = listed_risk
            if not new_t:
                continue
            rename_map[t] = new_t
            series = close[new_t].dropna() if new_t in close.columns else None
            if series is None or series.empty:
                r = _app._chunked_yf_download(
                    new_t,
                    **period_range["yf_kwargs"],
                    auto_adjust=True,
                    progress=False,
                    threads=False,
                )
                series = _app._yf_close_series(r, new_t)
            if series is None:
                continue
            close[new_t] = series
            close[t] = series
            if _compute_ticker_metrics(t, close[t].dropna()) and t not in available:
                available.append(t)
        except Exception:
            continue

    # Tickers Yahoo never priced, after every recovery pass.
    unpriced = [t for t in tickers if _has_no_prices(t)]
    # ...but "no prices" has two very different causes, and only one of them is
    # temporary. A throttled feed is transient and must not be cached. A symbol
    # Yahoo simply does not list is permanent: broker exports carry symbols
    # Yahoo never had (Interactive Brokers writes the TSX Venture listings as
    # PGDC/SCOT/SKP, which Yahoo lists as PGDC.V/SCOT.V/SKP.V, and the preferred
    # CIM-PRB as CIM-PB). Those never resolve, so treating them as an outage
    # would suppress this profile's cache forever — every dashboard load paying
    # for a full re-download plus a doomed per-symbol retry. If the rest of the
    # portfolio priced, the feed is fine and the symbol is simply unknown.
    # Half or more of the portfolio failing is a feed problem; a handful of odd
    # symbols among many good ones is not. Written as a doubling rather than
    # `>= len // 2` because integer division collapses to 1 for a 3-holding
    # portfolio, which would call any single bad symbol an outage.
    price_feed_outage = bool(unpriced) and (
        feed_wide_outage or len(unpriced) * 2 >= len(tickers)
    )
    unresolved_symbols = [] if price_feed_outage else list(unpriced)

    # Safety net: if a ticker still came back blank (re-fetch also failed, or it
    # genuinely lacks enough history right now), reuse the last cached good beta
    # row rather than reverting a previously-computed value to "—". Market betas
    # move slowly, so a slightly stale row beats a blank one.
    if cached:
        cached_risk = cached.get("ticker_risk", {}) or {}
        for t in tickers:
            if ticker_risk.get(t, {}).get("beta") is None:
                prev = cached_risk.get(t)
                if prev and prev.get("beta") is not None:
                    ticker_risk[t] = prev
        # Same net for the letter grade. The cache key pins the profile set AND
        # the window, so a cached grade was computed over exactly this period —
        # reusing it is as safe as reusing the beta above. Only applied to
        # symbols that failed to download; a ticker that priced fine and simply
        # lacks the observations to grade keeps its honest "N/A".
        cached_grades = cached.get("ticker_grades", {}) or {}
        for t in unpriced:
            prev = cached_grades.get(t)
            if prev and prev.get("grade") and prev.get("grade") != "N/A":
                ticker_grades[t] = prev

    # The safety net just above can hand a ticker in `unpriced` a real, usable
    # grade from cache. `unpriced`/`price_feed_outage`/`cacheable` stay exactly
    # as computed above — they describe what THIS run's download actually did,
    # which still governs whether the next load retries and whether this
    # response is worth caching. But reporting a ticker as unpriced in the same
    # payload that hands it a letter grade is a contradiction the frontend
    # can't paper over: it rendered a real "B" next to a banner reading
    # "Yahoo has no listing for CIM-PRB ... cannot be graded" for that exact
    # ticker. What gets reported to the UI must match what the UI can actually
    # show, so only report a ticker as unpriced here if it is STILL blank after
    # the backfill above.
    reported_unpriced = [
        t for t in unpriced
        if (ticker_grades.get(t) or {}).get("grade") in (None, "N/A")
    ]
    reported_unresolved_symbols = [] if price_feed_outage else list(reported_unpriced)

    import numpy as np
    portfolio_grade_info = {}
    if len(available) >= 2:
        try:
            returns_df = portfolio_returns_frame(close[available])
            val_map = {r["ticker"]: float(r["current_value"] or 0) for r in rows}
            weights_arr = np.array([val_map.get(t, 0.0) for t in available])
            pm = grade_portfolio(
                returns_df, weights_arr, bench_ret, min_obs=effective_min_obs,
                grading_settings=grading_settings, include_calculation=True,
            )
            portfolio_grade_info = pm.get("grade", {})
            if portfolio_grade_info.get("calculation"):
                portfolio_grade_info["calculation"]["period_label"] = period_range["label"]
            portfolio_grade_info["sharpe"] = pm.get("sharpe")
            portfolio_grade_info["sortino"] = pm.get("sortino")
            portfolio_grade_info["calmar"] = pm.get("calmar")
            portfolio_grade_info["omega"] = pm.get("omega")
            portfolio_grade_info["max_drawdown"] = pm.get("max_drawdown")
            portfolio_grade_info["ulcer_index"] = pm.get("ulcer_index")
            portfolio_grade_info["diversification_ratio"] = pm.get("diversification_ratio")
            portfolio_grade_info["effective_n"] = pm.get("effective_n")
            portfolio_grade_info["capture_ratio"] = pm.get("capture_ratio")
            portfolio_grade_info["up_capture"] = pm.get("up_capture")
            portfolio_grade_info["down_capture"] = pm.get("down_capture")
            portfolio_grade_info["beta_sp500"] = pm.get("beta")
            portfolio_daily = returns_df.dot(weights_arr / weights_arr.sum()) if weights_arr.sum() > 0 else None
            benchmark_betas = {}
            if portfolio_daily is not None:
                for benchmark_key, benchmark_ret in benchmark_returns.items():
                    benchmark_betas[benchmark_key] = (
                        _beta(portfolio_daily, benchmark_ret, min_obs=effective_min_obs)
                        if benchmark_ret is not None else None
                    )
            portfolio_grade_info["beta_nasdaq"] = benchmark_betas.get("nasdaq")
            portfolio_grade_info["benchmark_betas"] = benchmark_betas
        except Exception:
            portfolio_grade_info = {}

    # A partial/empty yfinance download can leave portfolio_grade_info empty even
    # for a portfolio with plenty of holdings (e.g. fewer than 2 tickers came back
    # with enough history). Fall back to the last good grade for this profile/
    # ticker-set rather than blanking the dashboard tiles.
    if not portfolio_grade_info and cached:
        portfolio_grade_info = cached.get("portfolio_grade", {}) or {}

    # Safety net for the Portfolio Beta card: if the benchmarks were still
    # unavailable after the recovery pass (rare — SPY/QQQ genuinely un-downloadable
    # right now), the grade computed but every benchmark beta is None. Reuse the
    # last good benchmark betas so the card shows a slightly stale value instead of
    # "Relative move unavailable". Betas move slowly, so this is a safe fallback.
    benchmark_betas_present = any(
        v is not None for v in (portfolio_grade_info.get("benchmark_betas") or {}).values()
    )
    if portfolio_grade_info and not benchmark_betas_present and cached:
        cached_pg = cached.get("portfolio_grade", {}) or {}
        cached_bb = cached_pg.get("benchmark_betas") or {}
        if any(v is not None for v in cached_bb.values()):
            portfolio_grade_info["benchmark_betas"] = cached_bb
            for _k in ("beta", "beta_sp500", "beta_nasdaq"):
                if portfolio_grade_info.get(_k) is None and cached_pg.get(_k) is not None:
                    portfolio_grade_info[_k] = cached_pg.get(_k)
            benchmark_betas_present = True

    # Prefer the graded tickers' own span, but fall back to the downloaded frame
    # so a window that was too short to grade still reports the dates it covered
    # — otherwise the UI is left rendering "Loading dates..." forever for a
    # request that already finished.
    actual_range = (
        close[available].dropna(how="all")
        if available
        else close.dropna(how="all")
    )
    actual_start_date = (
        pd.Timestamp(actual_range.index[0]).strftime("%Y-%m-%d")
        if not actual_range.empty
        else None
    )
    actual_end_date = (
        pd.Timestamp(actual_range.index[-1]).strftime("%Y-%m-%d")
        if not actual_range.empty
        else None
    )
    portfolio_grade_info["period_key"] = period_range["key"]
    portfolio_grade_info["period_label"] = period_range["label"]
    portfolio_grade_info["requested_start_date"] = period_range["start_date"]
    portfolio_grade_info["requested_end_date"] = period_range["end_date"]
    portfolio_grade_info["actual_start_date"] = actual_start_date
    portfolio_grade_info["actual_end_date"] = actual_end_date
    portfolio_grade_info["window_observations"] = window_observations
    portfolio_grade_info["min_observations"] = min_obs
    portfolio_grade_info["window_too_short"] = window_too_short
    response = {
        "ticker_grades": ticker_grades,
        "ticker_risk": ticker_risk,
        "portfolio_grade": portfolio_grade_info,
        "ticker_closure_risk": ticker_closure_risk,
        "period_key": period_range["key"],
        "period_label": period_range["label"],
        "requested_start_date": period_range["start_date"],
        "requested_end_date": period_range["end_date"],
        "actual_start_date": actual_start_date,
        "actual_end_date": actual_end_date,
        "window_observations": window_observations,
        "min_observations": min_obs,
        "window_too_short": window_too_short,
        # Symbols still lacking a usable grade after the cache-backfill safety
        # net above. Their "N/A" is never a verdict on the holding, so the UI
        # can say so — and say WHICH of the two causes it is, because only an
        # outage is worth retrying.
        "unpriced_tickers": reported_unpriced,
        "price_feed_outage": price_feed_outage,
        "unresolved_symbols": reported_unresolved_symbols,
    }
    # Only cache a usable result. Caching an empty grade from a transient/partial
    # yfinance download would pin blank tiles for the full 30-min TTL, so the
    # grades would "stick" blank across account switches and chart refreshes until
    # the cache expired. A grade whose benchmark betas are all missing is treated
    # as partial too, so a dropped SPY/QQQ doesn't pin a blank Beta card for the
    # full TTL — the next load retries the benchmark download. A genuinely
    # ungradeable portfolio (<2 priceable holdings) is still cached so we don't
    # re-download on every load. A window too short to carry the ratios is cached
    # for the same reason — that verdict is a property of the window, not a
    # transient download failure, so re-downloading on every click buys nothing.
    # A feed outage counts as partial too. The portfolio grade only needs two
    # priceable holdings, so a run where Yahoo rate-limited most of the
    # portfolio still produced a grade and benchmark betas — and the old guard
    # happily cached it, pinning "N/A" on every rate-limited holding for the
    # full 30 minutes. Let the next load retry those symbols instead. Symbols
    # Yahoo does not list are NOT an outage and must not block the cache.
    cacheable = (
        (portfolio_grade_info and benchmark_betas_present and not price_feed_outage)
        or window_too_short
        or len(tickers) < 2
    )
    if cacheable:
        _app._PORTFOLIO_SUMMARY_CACHE[cache_key] = (time.time(), response)
    return jsonify(response)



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
