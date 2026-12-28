"""Daily / weekly / monthly payment ledger

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import calendar
import datetime
import math
import pandas as pd
import time
import urllib.request
from recorded_payouts import recorded_payouts, with_recorded_payouts

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Daily / weekly / monthly payment ledger ───────────────────────────────────

@_route("/api/dividend-ledger", methods=["GET"])
def dividend_ledger():
    """Day-by-day dividend payments with running week- and month-to-date totals."""
    _, pids = _app.get_profile_filter()
    include_estimates = request.args.get("include_estimates", "1") not in ("0", "false", "no")

    conn = _app.get_connection()
    try:
        # A payment is recorded against the account that received it, never
        # against the Owner roll-up, so reading profile 1 literally returns
        # nothing. Owner has to sum its linked accounts, the same scope the
        # refresh writes those payments into.
        read_ids = _app._dividend_payment_profile_ids_for_read(conn, pids)
        payload = _app.build_dividend_ledger(
            conn,
            read_ids,
            month=request.args.get("month"),
            week_start=request.args.get("week_start"),
            include_estimates=include_estimates,
        )
    finally:
        conn.close()
    return jsonify(payload)


def _recorded_payouts_for(conn, pids, symbols, today):
    """Imported payments as per-share payouts, for the accounts in this view."""
    ids = _app._dividend_payment_profile_ids_for_read(conn, pids)
    return {symbol: recorded_payouts(conn, symbol, ids, today) for symbol in symbols}


def _recorded_note(market):
    added = (market or {}).get("recorded_distributions") or []
    return {"recorded_count": len(added), "recorded_dates": [d["date"] for d in added]} if added else {}


def _distribution_full_market_history(symbol):
    """Full price and distribution history for one ticker, or None."""
    market_symbol = _app._yahoo_symbol_for_ticker(symbol)
    return _app._nav_screen_market_history(market_symbol, datetime.date(1900, 1, 1),
                                      _app._distribution_market_end(market_symbol))


def _journal_scope(conn):
    kind, key = _app._cash_flow_scope()
    ids = [key]
    if kind == "profile" and key == 1:
        ids.extend(_app._get_owner_source_profile_ids(conn))
    marks = ",".join("?" for _ in ids)
    return f"scope_type=? AND scope_id IN ({marks})", (kind, *ids)


@_route("/api/decisions/sources", methods=["GET"])
def decision_sources():
    import decision_journal
    conn = _app.get_connection()
    try:
        ids = _app._cash_profile_ids_for_read(conn, *_app.get_profile_filter())
        return jsonify(records=decision_journal.sources(conn, ids, datetime.date.today()))
    finally:
        conn.close()


@_route("/api/decisions", methods=["GET", "POST"])
@_route("/api/decisions/<int:entry_id>", methods=["PUT", "DELETE"])
def decision_entries(entry_id=None):
    import decision_journal
    import investment_thesis
    conn = _app.get_connection()
    try:
        where, scope = _journal_scope(conn)
        kind, *ids = scope
        if request.method == "GET":
            rows = conn.execute(f"SELECT * FROM investment_decisions WHERE {where} ORDER BY decided DESC,id DESC", scope)
            accounts = []
            if kind == "profile":
                marks = ",".join("?" for _ in ids)
                accounts = [dict(r) for r in conn.execute(
                    f"SELECT id,name FROM profiles WHERE id IN ({marks}) ORDER BY id", ids)]
            return jsonify(entries=[decision_journal.unpack(row) for row in rows], accounts=accounts)
        existing = None
        if entry_id is not None:
            existing = conn.execute(f"SELECT * FROM investment_decisions WHERE {where} AND id=?",
                                    (*scope, entry_id)).fetchone()
            if not existing:
                return jsonify(error="Decision not found."), 404
        if request.method == "DELETE":
            result = conn.execute(f"DELETE FROM investment_decisions WHERE {where} AND id=?", (*scope, entry_id))
        else:
            try:
                data = request.get_json(silent=True)
                if not isinstance(data, dict):
                    raise ValueError("Enter a decision.")
                target = existing["scope_id"] if existing else ids[0]
                if kind == "profile" and data.get("account_id") is not None:
                    target = data["account_id"]
                trade = None
                if data.get("kind") == "Option" and data.get("trade_id"):
                    trade = _journal_option(conn, data["trade_id"])
                    if trade and kind == "profile":
                        target = trade["profile_id"]
                if type(target) is not int or target not in ids:
                    raise ValueError("Choose an account in the current portfolio.")
                today = datetime.date.today()
                if data.get("kind") == "Trade group":
                    allowed = [target] if kind == "profile" else _app.get_profile_filter()[1]
                    data = decision_journal.group_draft(conn, data, allowed, today, existing)
                values = decision_journal.validate(data, today, lambda key: trade)
                if existing and "thesis" not in data and data["kind"] == existing["kind"]:
                    values += (existing["thesis_json"],)
                else:
                    values += (investment_thesis.encode(data),)
            except ValueError as exc:
                return jsonify(error=str(exc)), 400
            fields = "kind,decided,review,original,chosen,cents,rationale,expectations,notes,reviewed,buy_price,sell_price,trade_details,thesis_json"
            marks = ",".join("?" for _ in values)
            if entry_id is None:
                result = conn.execute(
                    f"INSERT INTO investment_decisions (scope_type,scope_id,{fields}) VALUES (?,?,{marks})",
                    (kind, target, *values))
                entry_id = result.lastrowid
            else:
                result = conn.execute(
                    f"UPDATE investment_decisions SET scope_id=?, ({fields})=({marks}) WHERE {where} AND id=?",
                    (target, *values, *scope, entry_id))
        if not result.rowcount:
            return jsonify(error="Decision not found."), 404
        conn.commit()
        return jsonify(id=entry_id)
    finally:
        conn.close()


def _thesis_reports(conn, today):
    from concurrent.futures import ThreadPoolExecutor
    from functools import lru_cache
    import decision_journal
    import investment_thesis
    from routes import portfolio_summary

    where, scope = _journal_scope(conn)
    rows = conn.execute(f"SELECT * FROM investment_decisions WHERE {where} AND thesis_json IS NOT NULL",
                        scope).fetchall()
    if not rows:
        return []
    aggregate, pids = _app.get_profile_filter()
    entries = [decision_journal.unpack(row) for row in rows]

    @lru_cache(None)
    def history(ticker):
        try:
            return _distribution_full_market_history(ticker)
        except Exception:
            _app.app.logger.warning("Thesis market history unavailable for %s", ticker)
            return None

    @lru_cache(None)
    def nav(scope_id):
        ids = pids if aggregate else [scope_id]
        try:
            symbols = [e["chosen"] for e in entries
                       if e["scope_id"] == scope_id and e["thesis"].get("erosion")]
            info, choices, cash = _app._nav_assessment_inputs(conn, aggregate, ids, tickers=symbols)
            result = portfolio_summary._cached_nav_assessment(
                ids, aggregate, "1Y", None, info, _app._nav_saved_reference_choices(choices), cash)
            return {r["ticker"]: r["finding"] for r in result["results"]}
        except Exception:
            _app.app.logger.warning("Thesis NAV assessment unavailable")
            return {}

    positions = []
    for entry in entries:
        ids = pids if aggregate else [entry["scope_id"]]
        marks = ",".join("?" for _ in ids)
        positions.append(conn.execute(f"""
            SELECT CASE WHEN MIN(COALESCE(current_value,0)) > 0 THEN SUM(current_value) END,
                   CASE WHEN COUNT(estim_payment_per_year)=COUNT(*) THEN SUM(estim_payment_per_year) END
            FROM all_account_info WHERE profile_id IN ({marks}) AND UPPER(TRIM(ticker))=?
            AND quantity > 1e-9 HAVING COUNT(*) > 0""", (*ids, entry["chosen"])).fetchone())

    # Each held fund's full price history, fetched one after another, made a
    # cold Action Center wait about 14 seconds for 75 theses. Fetch them 8 at a
    # time while the NAV findings are worked out here, on this connection's thread.
    wanted, nav_scopes = [], []
    for entry, position in zip(entries, positions):
        rules = entry["thesis"]
        if not position:
            continue
        if rules.keys() & {"coverage_min", "cut_max", "lag_max"}:
            wanted.append(entry["chosen"])
            if "lag_max" in rules and rules.get("benchmark"):
                wanted.append(rules["benchmark"])
        if rules.get("erosion"):
            nav_scopes.append(entry["scope_id"])
    wanted = list(dict.fromkeys(wanted))
    if wanted:
        with ThreadPoolExecutor(max_workers=min(8, len(wanted))) as pool:
            fetches = [pool.submit(history, ticker) for ticker in wanted]
            for scope_id in dict.fromkeys(nav_scopes):
                nav(scope_id)
            for fetch in fetches:
                fetch.result()

    reports = []
    for entry, position in zip(entries, positions):
        try:
            reports.append(investment_thesis.evaluate(
                entry, position, today, history, lambda ticker: nav(entry["scope_id"]).get(ticker)))
        except (ValueError, TypeError, KeyError, ArithmeticError, IndexError):
            # A malformed price series must not take down the entire inbox.
            _app.app.logger.warning("Could not evaluate thesis for decision %s", entry["id"])
            reports.append(dict(id=entry["id"], ticker=entry["chosen"], status="Unavailable", checks=[]))
    return reports


@_route("/api/decisions/theses", methods=["GET"])
def decision_theses():
    conn = _app.get_connection()
    try:
        return jsonify(reports=_thesis_reports(conn, datetime.date.today()))
    finally:
        conn.close()


def _journal_option(conn, key):
    import option_trade_tracker as tracker
    ids, _ = tracker._option_trade_read_scope(conn, *_app.get_profile_filter())
    return next((t for t in tracker.load_trades(conn, ids) if str(t["id"]) == str(key)), None)


@_route("/api/decisions/<int:entry_id>/outcomes", methods=["GET"])
def decision_outcomes(entry_id):
    import decision_journal
    conn = _app.get_connection()
    try:
        where, scope = _journal_scope(conn)
        entry = conn.execute(f"SELECT * FROM investment_decisions WHERE {where} AND id=?",
                             (*scope, entry_id)).fetchone()
        if entry:
            entry = decision_journal.unpack(entry)
            if entry["kind"] == "Option":
                trade = _journal_option(conn, entry["trade_id"]) if entry.get("trade_id") else None
                if entry.get("trade_id") and not trade:
                    return jsonify(error="The linked option trade is unavailable in this portfolio."), 404
                return jsonify(decision_journal.option_results(entry, datetime.date.today(), trade))
    finally:
        conn.close()
    if not entry:
        return jsonify(error="Decision not found."), 404

    def history(symbol):
        try:
            return _distribution_full_market_history(symbol)
        except Exception:
            _app.app.logger.warning("Decision history unavailable for %s", symbol, exc_info=True)
            return None

    return jsonify(decision_journal.outcomes(entry, datetime.date.today(), history,
                                             request.args.get("reinvest", "1") != "0"))


def _distribution_model_categories(conn, tickers):
    """The selected portfolio's own category for each model ticker it has filed."""
    _, pids = _app.get_profile_filter()
    if not tickers or not pids:
        return {}
    out = {}
    for row in conn.execute(
        f"""SELECT UPPER(TRIM(tc.ticker)) AS ticker, c.name AS category, s.name AS subcategory,
                   s.id AS subcategory_id
            FROM ticker_categories tc
            JOIN categories c ON c.id = tc.category_id
            LEFT JOIN subcategories s ON s.id = tc.subcategory_id
            WHERE tc.profile_id IN ({','.join('?' * len(pids))})
              AND UPPER(TRIM(tc.ticker)) IN ({','.join('?' * len(tickers))})
            ORDER BY tc.profile_id""",
        [*pids, *tickers],
    ):
        out.setdefault(row["ticker"], {"category": row["category"], "subcategory": row["subcategory"],
                                       "subcategory_id": row["subcategory_id"]})
    return out


def _distribution_model_or_error():
    """(model, None) when a model was asked for, (None, None) when not, else (None, response)."""
    try:
        builder_id = _app._distribution_builder_id()
        if builder_id is None:
            return None, None
        return _app._load_distribution_model(builder_id), None
    except ValueError as exc:
        return None, (jsonify(error=str(exc)), 400)
    except LookupError as exc:
        return None, (jsonify(error=str(exc)), 404)


@_route("/api/portfolio-distributions/model-holdings", methods=["GET"])
def portfolio_distributions_model_holdings():
    """A Portfolio Builder model as holdings rows, for the Distributions page."""
    model, failed = _distribution_model_or_error()
    if failed:
        return failed
    if model is None:
        return jsonify(error="builder_id is required."), 400
    rows = _app.model_holding_rows(model["positions"], model["categories"], model["today"])
    # Nested sub-category chains, so a parent sub-category filter matches its children.
    _, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        _app._attach_subcategory_paths(conn, pids, rows)
    finally:
        conn.close()
    priced = [p for p in model["positions"] if p["available"]]
    return jsonify(
        rows=rows,
        model={"id": model["id"], "name": model["name"], "holdings": len(rows),
               "invested": round(sum(p["amount"] for p in priced), 2),
               "price_date": max((p["price_date"] for p in priced), default=None).isoformat() if priced else None,
               "unavailable": sorted(p["ticker"] for p in model["positions"] if not p["available"])},
    )


@_route("/api/portfolio-distributions", methods=["GET"])
def portfolio_distributions():
    """Monthly and lifetime recorded distributions for the selected portfolio.

    With ``builder_id`` the payload is modeled for that Portfolio Builder
    portfolio instead (see ``model_distributions``).
    """
    try:
        year = request.args.get("year")
        year = int(year) if year is not None else None
    except ValueError:
        return jsonify(error="Select a year between 1900 and the current year."), 400
    model, failed = _distribution_model_or_error()
    if failed:
        return failed
    if model is not None:
        try:
            payload = _app.build_model_distribution_history(model["positions"], model["lags"], year, model["today"])
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        payload["model"].update(id=model["id"], name=model["name"])
        return jsonify(payload)
    _, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        read_ids = _app._dividend_payment_profile_ids_for_read(conn, pids)
        return jsonify(_app.build_distribution_history(conn, read_ids, year))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    finally:
        conn.close()


@_route("/api/portfolio-distributions/analyzer", methods=["GET"])
def portfolio_distributions_analyzer():
    """Market-history yield and payout statistics, independent of share counts."""
    from concurrent.futures import ThreadPoolExecutor

    symbols = _app._comparer_symbols(request.args.get("tickers", ""))
    if not symbols:
        return jsonify(error="At least one valid ticker is required."), 400
    _, pids = _app.get_profile_filter()
    marks = ",".join("?" for _ in pids)
    today = datetime.date.today()
    conn = _app.get_connection()
    try:
        hints, locked = {}, {}
        # A frequency picked by hand on the holdings screen is locked; it
        # outranks the cadence read from payout spacing.
        for r in conn.execute(
                f"SELECT UPPER(TRIM(ticker)) AS ticker, MAX(div_frequency) AS frequency, "
                f"MAX(CASE WHEN div_frequency_locked = 1 AND TRIM(COALESCE(div_frequency, '')) <> '' "
                f"THEN div_frequency END) AS locked FROM all_account_info "
                f"WHERE profile_id IN ({marks}) AND quantity > 0 GROUP BY UPPER(TRIM(ticker))", pids):
            hints[r["ticker"]] = str(r["frequency"] or "").upper()
            if r["locked"]:
                locked[r["ticker"]] = str(r["locked"]).upper()
        recorded = _recorded_payouts_for(conn, pids, symbols, today)
    finally:
        conn.close()

    def analyze(symbol):
        try:
            market_symbol = _app._yahoo_symbol_for_ticker(symbol)
            # Do not use a partial intraday daily bar as the closing price for
            # TTM yield. Other exchanges have different calendars.
            end = _app._distribution_market_end(market_symbol, today)
            market = _app._nav_screen_market_history(market_symbol, datetime.date(1900, 1, 1), end)
            market = with_recorded_payouts(market, recorded.get(symbol))
            hint, pinned = hints.get(symbol), locked.get(symbol)
            result = _app.analyze_distribution_market(
                market, end, _app._distribution_frequency_code(hint) or hint,
                frequency_locked=(_app._distribution_frequency_code(pinned) or pinned) if pinned else None)
            result.update(_recorded_note(market))
        except Exception:
            _app.app.logger.warning("Distribution analyzer market history unavailable for %s", symbol, exc_info=True)
            result = {"status": "unavailable", "message": "Could not load market history. Try again later."}
        return {"ticker": symbol, **result}

    with ThreadPoolExecutor(max_workers=min(6, len(symbols))) as pool:
        rows = list(pool.map(analyze, symbols))
    return jsonify(rows=rows, as_of=today.isoformat())


@_route("/api/portfolio-distributions/income-changes", methods=["GET"])
def portfolio_income_changes():
    """Monthly income at two date closes and the events connecting them."""
    from concurrent.futures import ThreadPoolExecutor
    from income_changes import analyze_ticker, portfolio_positions

    today = datetime.date.today()
    try:
        start = datetime.date.fromisoformat(request.args.get("start", ""))
        end = datetime.date.fromisoformat(request.args.get("end", ""))
    except ValueError:
        return jsonify(error="Enter both dates in YYYY-MM-DD format."), 400
    if start.year < 1900 or not start < end <= today:
        return jsonify(error="Choose a start date before the end date, ending today or earlier."), 400

    model, failed = _distribution_model_or_error()
    if failed:
        return failed
    if model:
        positions = {p["ticker"]: [{"quantity": p["shares"], "model": True}] for p in model["positions"]}
    else:
        _, pids = _app.get_profile_filter()
        conn = _app.get_connection()
        try:
            ids = _app._dividend_payment_profile_ids_for_read(conn, pids)
            positions = portfolio_positions(conn, ids, start, today)
            recorded = _recorded_payouts_for(conn, pids, list(positions), today)
        finally:
            conn.close()

    include_prices = request.args.get("report") == "1"

    def analyze(symbol):
        accounts = positions[symbol]
        hint = next((a["frequency"] for a in accounts if a.get("frequency")), "")
        frequency = _app._distribution_frequency_code(hint) or hint.upper()
        try:
            market = (model["markets"].get(symbol) if model
                      else with_recorded_payouts(_distribution_full_market_history(symbol), recorded.get(symbol)))
            row = analyze_ticker(symbol, accounts, market, start, end, today, frequency)
            if include_prices:
                from monthly_report import price_contribution
                row = row or {"ticker": symbol, "status": "unchanged"}
                # Price history is extra for the report; a symbol whose prices
                # cannot be read keeps its payout analysis, just unpriced.
                try:
                    row.update(price_contribution(accounts, market, start, end) or {})
                except Exception:
                    _app.app.logger.info("Report price change unavailable for %s", symbol, exc_info=True)
            return row
        except Exception:
            _app.app.logger.warning("Income change history unavailable for %s", symbol, exc_info=True)
            return {"ticker": symbol, "status": "unavailable", "message": "Could not load distribution history."}

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [r for r in pool.map(analyze, sorted(positions)) if r is not None]
    return jsonify(start=start.isoformat(), end=end.isoformat(), rows=rows)


@_route("/api/distribution-health", methods=["GET"])
def distribution_health_report():
    """Is each held option-income fund and CEF earning its distribution?

    Per fund: payout record (trailing-year change, cuts or variable payer),
    total-return coverage of the distribution (NAV-based from CEF Connect for
    CEFs, price-based for ETFs), the estimated share paid from capital, and a
    Covered / Watch / Uncovered call with reasons (see distribution_health).
    """
    import distribution_health as dh

    _, pids = _app.get_profile_filter()
    rows, today = _app._distribution_health_rows(pids)
    if request.args.get("preview") != "1":
        _log_distribution_health(rows, today)
    extra = {}
    if request.args.get("quality") == "1":
        conn = _app.get_connection()
        try:
            holdings = conn.execute(
                f"SELECT DISTINCT UPPER(ticker) AS ticker FROM all_account_info "
                f"WHERE quantity > 0 AND profile_id IN ({','.join('?' for _ in pids)})", pids)
            extra = _quality_history(conn, holdings, today)
        finally:
            conn.close()
    return jsonify(funds=rows, summary=dh.summarize(rows), as_of=today.isoformat(), **extra)


def _quality_history(conn, rows, today):
    """Latest observed health each month and recent saved DRIP studies."""
    import json
    tickers = {r["ticker"] for r in rows}
    history, drip = {}, {}
    for ticker, day, status, reasons in conn.execute(
        "SELECT ticker, observed_on, status, reasons FROM distribution_health_log "
        "WHERE observed_on BETWEEN ? AND ? ORDER BY observed_on",
        ((today - datetime.timedelta(days=400)).isoformat(), today.isoformat()),
    ):
        if ticker in tickers:
            history.setdefault(ticker, {})[day[:7]] = dict(
                day=day, status=status, reasons=json.loads(reasons))
    cutoff = (today - datetime.timedelta(days=90)).isoformat()
    for run_at, payload in conn.execute(
        "SELECT run_at, rows_json FROM drip_score_runs WHERE run_at >= ? ORDER BY run_at DESC",
        (cutoff,),
    ):
        for row in json.loads(payload).get("rows", []):
            end = str(row.get("effective_end") or "")[:10]
            score = row.get("opportunity")
            if (row.get("ticker") in tickers and cutoff <= end <= today.isoformat() and isinstance(score, (int, float))
                    and 0 <= score <= 100):
                drip.setdefault(row["ticker"], dict(score=score, end=end))
    return dict(history=history, drip=drip)


def _log_distribution_health(rows, today):
    """Keep each fund's status for the Action Center's "got worse" alert.
    Never fails the caller: the log is a side record."""
    import distribution_health as dh

    try:
        conn = _app.get_connection()
        try:
            dh.record_statuses(conn, rows, today.isoformat())
            conn.commit()
        finally:
            conn.close()
    except Exception:
        _app.app.logger.warning("Could not log Distribution Health statuses", exc_info=True)


def _cef_reported_sources(ticker, today):
    """A CEF's Section 19 sources for its last 12 months of payouts, from CEF
    Connect's distribution history (cached 30 min, last copy kept on disk).
    None when CEF Connect has none or can't be reached."""
    import distribution_health as dh

    start = today - datetime.timedelta(days=400)
    try:
        payload = _app._cefconnect_json(
            f"/api/v3/distributionhistory/fund/{urllib.parse.quote(ticker)}/"
            f"{start.month}-{start.day}-{start.year}/{today.month}-{today.day}-{today.year}",
            f"distribution-sources:{ticker}",
        )
    except Exception:
        _app.app.logger.info("No CEF Connect distribution sources for %s", ticker, exc_info=True)
        return None
    rows = payload.get("Data") if isinstance(payload, dict) else None
    return dh.reported_sources(rows, today)


_distribution_health_sweep_state = {"running": False, "tried": 0.0}


_stress_price_cache = {}  # {tuple(symbols): (timestamp, DataFrame)}


def _stress_closes(tickers):
    """Full split-adjusted close history for holdings, NAV references and SPY.

    Closes exclude dividends and are cached for 6 hours.
    """
    symbols = {t: _app._yahoo_symbol_for_ticker(t) for t in tickers}
    wanted = sorted(set(symbols.values()) | {"SPY"})
    key = tuple(wanted)
    hit = _stress_price_cache.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1], symbols
    raw = _app._chunked_yf_download(wanted, period="max", auto_adjust=False, progress=False)
    close = raw["Close"] if raw is not None and "Close" in raw else pd.DataFrame()
    if isinstance(close, pd.Series):
        close = close.to_frame(wanted[0])
    close = close.sort_index()
    if len(_stress_price_cache) > 20:
        _stress_price_cache.clear()
    _stress_price_cache[key] = (time.time(), close)
    return close, symbols


@_route("/api/stress-test", methods=["POST"])
def stress_test_report():
    """Portfolio value and income if a past crash, or a chosen market move,
    happened again (see stress_scenarios). Body: {scenario, assumptions?}."""
    import stress_scenarios as ss

    body = request.get_json(silent=True) or {}
    scenario_id = body.get("scenario") or "gfc"
    if scenario_id not in ss.SCENARIOS:
        return jsonify(error=f"Unknown scenario: {scenario_id}"), 400

    is_aggregate, pids = _app.get_profile_filter()
    marks = ",".join("?" for _ in pids)
    conn = _app.get_connection()
    try:
        held = [dict(r) for r in conn.execute(
            f"""SELECT UPPER(ticker) AS ticker, MAX(description) AS description,
                       MAX(classification_type) AS classification_type,
                       SUM(current_value) AS value, SUM(estim_payment_per_year) AS annual_income
                FROM all_account_info
                WHERE profile_id IN ({marks}) AND quantity > 0 AND ticker IS NOT NULL
                GROUP BY UPPER(ticker)""", pids)]
        cash_ids = _app._cash_profile_ids_for_read(conn, is_aggregate, pids)
        cash_marks = ",".join("?" for _ in cash_ids)
        cash = conn.execute(
            f"SELECT COALESCE(SUM(cash_value), 0) FROM profiles WHERE id IN ({cash_marks})", cash_ids,
        ).fetchone()[0]
    finally:
        conn.close()
    held = [h for h in held if h["ticker"]]
    if not held and not cash:
        return jsonify(scenarios=ss.scenario_list(), holdings=[], totals=None,
                       message="No holdings or cash in this portfolio.")

    try:
        cef_map = _app._cef_row_map() if held else {}
        holdings = []
        tickers = set()
        for h in held:
            ticker = h["ticker"]
            kind = "cash" if _app._is_money_market_holding(h) else "other"
            if kind != "cash":
                tickers.add(ticker)
                kind = _app._income_fund_kind(ticker, h.get("description") or "", cef_map)
            holding = {"ticker": ticker, "name": h.get("description"), "kind": kind,
                       "value": h.get("value") or 0, "annual_income": h.get("annual_income") or 0}
            # A young holding falls back to its NAV reference (the underlying
            # the registry names) whatever its fund type; own history and own
            # beta still come first (stress_scenarios._holding_shock).
            registered = _app.NAV_REFERENCE_REGISTRY.get(ticker, {}) if kind != "cash" else {}
            legs = registered.get("automatic_legs") or []
            if legs and all(leg["symbol"] != ticker for leg in legs):
                holding["reference"] = {
                    "label": registered["automatic_label"], "legs": legs,
                    "covered_call": (registered.get("screen_strategy") or {}).get("kind") == "covered_call",
                }
                tickers.update(leg["symbol"] for leg in legs)
            holdings.append(holding)
        by_ticker = pd.DataFrame()
        if tickers or ss.SCENARIOS[scenario_id]["start"]:
            close, symbols = _stress_closes(sorted(tickers))
            cols = {t: close[sym] for t, sym in symbols.items() if sym in close}
            if "SPY" in close:
                cols["SPY"] = close["SPY"]
            by_ticker = pd.DataFrame(cols, index=close.index)
        result = ss.run_scenario(holdings, by_ticker, scenario_id, body.get("assumptions"), cash=cash)
    except ValueError as e:
        return jsonify(error=str(e)), 422
    except Exception as e:
        _app.app.logger.exception("Stress test failed")
        return jsonify(error=str(e)), 502
    result["scenarios"] = ss.scenario_list()
    return jsonify(result)


def _drip_ledger_flag(value):
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _drip_fit_benchmark(symbol):
    reference = _app.NAV_REFERENCE_REGISTRY.get(symbol, {})
    if reference.get("drip_market_proxy"):
        return reference["drip_market_proxy"]
    legs = reference.get("automatic_legs") or []
    if len(legs) == 1 and legs[0]["weight"] == 1:
        return legs[0]["symbol"]
    return _app.FIT_MARKET_BENCHMARK


@_route("/api/portfolio-distributions/drip-ledger/tickers", methods=["GET"])
def portfolio_drip_ledger_tickers():
    """The tickers the DRIP ledger lists for this portfolio and month range."""
    _, pids = _app.get_profile_filter()
    today = datetime.date.today()
    model_all = _drip_ledger_flag(request.args.get("model_all"))
    model, failed = _distribution_model_or_error()
    if failed:
        return failed
    if model is not None:
        # A model has no reinvestment records: it is always "as if reinvested".
        try:
            start, end = _app.parse_drip_ledger_range(request.args.get("start"), request.args.get("end"), today)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        payments = _app.model_payment_records(model["positions"], model["lags"], model["today"])
        result = _app.drip_model_ledger_candidates(model["positions"], payments, start, end, today,
                                              evaluate=_drip_ledger_flag(request.args.get("evaluate")))
        return jsonify(start=start, end=end, as_of=today.isoformat(), model_all=True, **result)
    conn = _app.get_connection()
    try:
        start, end = _app.parse_drip_ledger_range(request.args.get("start"), request.args.get("end"), today)
        # Payments and trades are recorded against the accounts, never against
        # the Owner roll-up, so Owner reads its member accounts.
        ids = _app._dividend_payment_profile_ids_for_read(conn, pids)
        result = _app.drip_ledger_candidates(conn, ids, start, end, model_all, today,
                                        evaluate=_drip_ledger_flag(request.args.get("evaluate")))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    finally:
        conn.close()
    return jsonify(start=start, end=end, as_of=today.isoformat(), model_all=model_all, **result)


@_route("/api/portfolio-distributions/drip-ledger", methods=["GET"])
def portfolio_drip_ledger():
    """Month-by-month DRIP rows: base shares, payments, shares bought and their value.

    Reads up to 30 tickers per call so the page can fill in as market history
    arrives. Market closes value the reinvested shares at each month end and
    price the modeled reinvestment of cash payments.
    """
    from concurrent.futures import ThreadPoolExecutor

    symbols = _app._comparer_symbols(request.args.get("tickers", ""))
    if not symbols:
        return jsonify(error="At least one valid ticker is required."), 400
    _, pids = _app.get_profile_filter()
    today = datetime.date.today()
    model_all = _drip_ledger_flag(request.args.get("model_all"))
    evaluate = _drip_ledger_flag(request.args.get("evaluate"))
    try:
        start, end = _app.parse_drip_ledger_range(request.args.get("start"), request.args.get("end"), today)
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    market_start = datetime.date(int(start[:4]), int(start[5:7]), 1)
    benchmarks = {}
    if evaluate:
        scenarios = list(dict.fromkeys(request.args.get("market_scenarios", "current").split(",")))
        if any(scenario not in _app.FIT_MARKET_RATES for scenario in scenarios):
            return jsonify(error="Choose current, bull, bear, or flat market scenarios."), 400
        if any(scenario != "current" for scenario in scenarios):
            benchmarks = {symbol: _drip_fit_benchmark(symbol) for symbol in symbols}
        bull_boost = _app.FIT_MARKET_RATES["bull"]
        if "bull" in scenarios:
            try:
                bull_boost = float(request.args.get("bull_boost", bull_boost))
            except ValueError:
                bull_boost = -1
            if not math.isfinite(bull_boost) or bull_boost < 0:
                return jsonify(error="Enter a finite bull benchmark boost of at least 0%."), 400
        cash_rate = request.args.get("cash_rate")
        if cash_rate is not None:
            cash_error = "Enter a finite annual cash return greater than -100%."
            try:
                cash_rate = float(cash_rate)
            except ValueError:
                return jsonify(error=cash_error), 400
            if not math.isfinite(cash_rate) or cash_rate <= -1:
                return jsonify(error=cash_error), 400
        fit_window = request.args.get("fit_window")
        fit_end = today
        if fit_window == "ledger":
            fit_start = market_start
            year, month = map(int, end.split("-"))
            fit_end = min(today, datetime.date(year, month, calendar.monthrange(year, month)[1]))
        elif fit_window == "custom":
            try:
                fit_start = datetime.date.fromisoformat(request.args.get("fit_start", ""))
                fit_end = datetime.date.fromisoformat(request.args.get("fit_end", ""))
            except ValueError:
                return jsonify(error="Enter valid evaluation start and end dates."), 400
            if fit_start.year < 1900 or not fit_start <= fit_end <= today:
                return jsonify(error="Choose evaluation dates in order, ending today or earlier."), 400
        elif fit_window is None:
            fit_start = _app.drip_fit_window_start(start, today)
        else:
            try:
                years = int(fit_window)
            except ValueError:
                years = 0
            if not 1 <= years <= 20:
                return jsonify(error="Choose a lookback from 1 to 20 years or use the ledger range."), 400
            year = today.year - years
            fit_start = today.replace(year=year, day=min(today.day, calendar.monthrange(year, today.month)[1]))
        # One history fetch serves the ledger rows and the evaluation.
        market_start = min(market_start, fit_start)
    model, failed = _distribution_model_or_error()
    if failed:
        return failed
    if model is not None:
        # The model's full histories already cover the range and the DRIP fit window.
        markets = {symbol: model["markets"].get(symbol) for symbol in symbols}
        markets.update({ref: model["markets"][ref] for ref in benchmarks.values() if model["markets"].get(ref)})
        payments = _app.model_payment_records(model["positions"], model["lags"], model["today"])
        payload = _app.build_model_drip_ledger(model["positions"], payments, symbols, start, end,
                                          markets=markets, name=model["name"], today=today)
        model_all = True
    else:
        payload = None
        markets = {}

    def load_market(symbol):
        try:
            market_symbol = _app._yahoo_symbol_for_ticker(symbol)
            market_end = _app._distribution_market_end(market_symbol, today)
            return _app._nav_screen_market_history(market_symbol, market_start, market_end)
        except Exception:
            _app.app.logger.warning("DRIP ledger market history unavailable for %s", symbol, exc_info=True)
            return None

    missing_markets = [symbol for symbol in dict.fromkeys([*symbols, *benchmarks.values()]) if symbol not in markets]
    if missing_markets:
        with ThreadPoolExecutor(max_workers=min(6, len(missing_markets))) as pool:
            markets.update(zip(missing_markets, pool.map(load_market, missing_markets)))
    if payload is None:
        conn = _app.get_connection()
        try:
            ids = _app._dividend_payment_profile_ids_for_read(conn, pids)
            names = {int(row["id"]): row["name"] for row in conn.execute("SELECT id, name FROM profiles")}
            payload = _app.build_drip_ledger(conn, ids, symbols, start, end, model_all=model_all,
                                        markets=markets, account_names=names, today=today)
        finally:
            conn.close()
    if evaluate:
        for status in payload["tickers"]:
            symbol = status["ticker"]
            market = markets.get(symbol)
            benchmark_symbol = benchmarks.get(symbol)
            status["evaluations"] = {
                scenario: _app.evaluate_drip_fit(market, symbol, fit_start, fit_end, scenario=scenario, cash_rate=cash_rate,
                                            benchmark=markets.get(benchmark_symbol), benchmark_symbol=benchmark_symbol,
                                            bull_boost=bull_boost)
                if market else {"label": "Not enough history", "call": None, "reason": "Price history could not be loaded."}
                for scenario in scenarios
            }
            status["evaluation"] = status["evaluations"].get("current", status["evaluations"][scenarios[0]])
    return jsonify(start=start, end=end, as_of=today.isoformat(), model_all=model_all, **payload)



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
