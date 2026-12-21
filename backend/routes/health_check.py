"""Data health

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify, request
import data_health as dh
import datetime
import os
import sqlite3
import time

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Data health ───────────────────────────────────────────────────────────────
# One read-only snapshot of every source the Macro Regime Dashboard uses: the
# in-memory caches, the database logs, Tiingo / Yahoo / FRED status and the
# backup folder. data_health.py grades each item green / amber / grey.

def _portfolio_sources(conn, now_et):
    import market_data_provider as mdp

    ids = _app._get_refresh_target_info(conn)["source_profile_ids"]
    accounts = {}
    for row in conn.execute(f"""
        SELECT a.profile_id, p.name, a.ticker, a.current_price, r.checked_at,
               r.price, r.price_date, r.dividends_known
          FROM all_account_info a JOIN profiles p ON p.id = a.profile_id
          LEFT JOIN holding_refresh_status r ON r.profile_id = a.profile_id AND r.ticker = a.ticker
         WHERE a.quantity > 0 AND a.profile_id IN ({','.join('?' for _ in ids)})
         ORDER BY p.name, a.ticker
    """, ids):
        accounts.setdefault(row["profile_id"], []).append(row)
    provider = "Tiingo, Yahoo" if mdp.tiingo_enabled() else "Yahoo Finance"
    rows = [dh.holdings_row(positions[0]["name"], positions, now_et, provider)
            for positions in accounts.values()]
    for account in _app._stale_broker_import_accounts(conn, ids, today=now_et.date()):
        rows.append(dh.source_row(
            account["name"] + " · Broker positions", "Holdings", loaded=True,
            came_from="Broker import", updated=account["last_import"], today=now_et.date(),
            problem="Reimport positions to update reinvested share counts.",
        ))
    return rows


def _market_sources(now_et):
    """Last results from shared pages. Reading health never contacts a provider."""
    import commodity_history
    import financial_news
    from refresh_sessions import current_sessions
    from routes import fear_greed, positioning, snapshot

    today = now_et.date()
    latest = current_sessions(now_et)[1].isoformat()
    rows = []
    for name, page, source, status in (
        ("Index and sector quotes", "Market Snapshot", "Yahoo Finance", snapshot._quote_status.copy()),
        ("Futures and monthly history", "Commodities", "Yahoo Finance, World Bank", commodity_history._quote_status.copy()),
        ("Business and policy headlines", "Your Financial News", "News feeds, Fed, SEC", financial_news._headline_status.copy()),
    ):
        problems = []
        if status.get("stale"):
            problems.append("Showing saved quotes after a feed problem")
        if status.get("world_bank_error"):
            problems.append(status["world_bank_error"])
        missing = status.get("missing") or status.get("failed")
        if missing:
            problems.append("Unavailable: " + ", ".join(missing))
        if status.get("session") and status["session"] < latest:
            problems.append("S&P 500 quote behind the latest session")
        checked = datetime.datetime.fromtimestamp(status["at"]) if status else None
        rows.append(dh.source_row(name, page, loaded=bool(status), updated=checked,
                                  data_through=status.get("session"), came_from=source,
                                  problem=" · ".join(problems), max_age_days=0 if not status.get("session") else 4,
                                  today=today))

    cnn = fear_greed._cache.copy()
    report = cnn.get("data") or {}
    rows.append(dh.source_row("Fear & Greed Index", "Macro Regime Dashboard", loaded=bool(report),
                              updated=report.get("updated_at"), data_through=report.get("updated_at"),
                              came_from="CNN", problem="Latest request failed" if cnn.get("failed") else None,
                              today=today))
    options = positioning._cache.copy()
    report = options.get("data") or {}
    problems = list(report.get("warnings") or [])
    if options.get("failed") or report.get("stale"):
        problems.insert(0, "Current option chains unavailable")
    elif report and report["session"] < latest:
        problems.insert(0, "Behind the latest session")
    rows.append(dh.source_row("Option chains", "Options Positioning", loaded=bool(report),
                              updated=report.get("fetched"), data_through=report.get("session"),
                              came_from="Yahoo Finance", problem=" · ".join(problems), today=today))
    return rows


@_route("/api/data-health", methods=["GET"])
def data_health_api():
    import macro_history
    import market_data_provider as mdp
    from market_calendar import eastern_now

    now_et = eastern_now()
    today = now_et.date()
    full = request.args.get("scope") == "all"

    def wall(ts):
        return datetime.datetime.fromtimestamp(ts) if ts else None

    def gen(data):
        try:
            return datetime.datetime.strptime(data.get("generated_at"), "%Y-%m-%d %H:%M")
        except Exception:
            return None

    rows = []

    def add(fn):
        try:
            rows.append(fn())
        except Exception:
            _app.app.logger.warning("Data health could not read a source", exc_info=True)
            rows.append(dh.source_row(fn.__name__.title(), "Macro Regime Dashboard", loaded=False,
                                      problem="Could not read this source", today=today))

    # Macro Conditions and Regime Quadrants
    def conditions():
        c = _app._macro_cache
        return dh.source_row("Macro conditions · indicator prices", "Macro Conditions", loaded=bool(c["data"]),
                             updated=wall(c["timestamp"]), data_through=wall(c["timestamp"]), came_from="Yahoo", today=today)

    def quadrant():
        c = _app._quadrant_cache
        return dh.source_row("Regime quadrants · FRED indicators", "Regime Quadrants, Macro Pulse", loaded=bool(c["data"]),
                             updated=wall(c["timestamp"]), data_through=wall(c["timestamp"]), came_from="FRED, Yahoo",
                             notes="monthly economic data", today=today)

    def consensus():
        c = _app._risk_consensus_cache
        d = c["data"] or {}
        return dh.source_row("Risk consensus models", "Risk Consensus", loaded=bool(c["data"]), updated=wall(c["timestamp"]),
                             data_through=d.get("as_of"), came_from="Yahoo, FRED", notes="models refit once a week", today=today)

    def members():
        c = _app._sp500_member_prices
        df = c["data"]
        loaded = df is not None and len(df)
        through = df.index[-1] if loaded else None
        return dh.source_row("S&P 500 members · stock by stock", "Breadth, Risk Consensus", loaded=loaded,
                             updated=wall(c["timestamp"]), data_through=through,
                             came_from="Wikipedia list, Yahoo/Tiingo prices",
                             notes=f"{df.shape[1]} members" if loaded else None, today=today)

    def pulse():
        d = _app._macro_pulse_cache["data"] or {}
        return dh.source_row("Macro pulse · trends, yields", "Macro Pulse", loaded=bool(d), updated=wall(_app._macro_pulse_cache["timestamp"]),
                             data_through=wall(_app._macro_pulse_cache["timestamp"]), came_from="Yahoo, FRED",
                             problem="no FRED key - rates section empty" if d.get("fred_key_required") else None, today=today)

    def orca():
        d = _app._orca_cache["data"] or {}
        return dh.source_row("Orca rule inputs", "Orca", loaded=bool(d), updated=d.get("as_of"), data_through=d.get("as_of"),
                             came_from="Yahoo, FRED", today=today)

    def vix():
        d = _app._macro_vix_cache["data"] or {}
        sk = d.get("spx_skew")
        problem = "SPX option chain missing on the last load" if d and not sk else None
        notes = None
        if sk:
            notes = "SPX skew from " + ("live quotes" if sk.get("live") else "last quotes (market closed)")
        return dh.source_row("VIX indexes and SPX skew", "VIX", loaded=bool(d), updated=gen(d), data_through=d.get("as_of"),
                             came_from="Yahoo", notes=notes, problem=problem, today=today)

    def breadth():
        d = _app._breadth_cache["data"] or {}
        m = d.get("members") or {}
        problem = "member prices missing on the last load" if d and not m else None
        if m and (m.get("counted") or 0) < (m.get("members") or 0):
            problem = "Some member prices are missing"
        return dh.source_row("Breadth · sectors, countries, ratios", "Breadth", loaded=bool(d), updated=gen(d),
                             data_through=d.get("as_of"), came_from="Yahoo/Tiingo",
                             notes=f"{m.get('counted')} of {m.get('members')} members priced" if m else None,
                             problem=problem, today=today)

    def cot():
        rws = _app._breadth_cot_cache["rows"] or []
        latest = max((r.get("report_date_as_yyyy_mm_dd", "")[:10] for r in rws), default=None)
        return dh.source_row("Futures positioning", "Breadth", loaded=bool(rws), updated=wall(_app._breadth_cot_cache["timestamp"]),
                             data_through=latest, came_from="CFTC", max_age_days=10,
                             notes=f"positions as of {latest} (each Tuesday, published Friday)" if latest else None, today=today)

    def liquidity():
        d = _app._liquidity_cache["data"] or {}
        t = d.get("tether") or {}
        fed = d.get("fed") or {}
        problem = "no FRED key - Fed plumbing empty" if d and not fed else None
        return dh.source_row("Liquidity · Tether and Fed", "Liquidity", loaded=bool(d), updated=gen(d), data_through=t.get("as_of"),
                             came_from="DefiLlama, FRED, Yahoo",
                             notes=f"Fed data as of {fed.get('net_as_of')}" if fed else None, problem=problem, today=today)

    for fn in (conditions, quadrant, consensus, members, pulse, orca, vix, breadth, cot, liquidity):
        add(fn)

    # Database-backed sources and records
    records = []
    conn = _app.get_connection()
    try:
        portfolio = _portfolio_sources(conn, now_et) if full else []
        def q(sql, *args):
            try:
                return conn.execute(sql, args).fetchone()
            except sqlite3.OperationalError:
                return None

        pc = q("SELECT COUNT(*), MIN(observed_on), MAX(observed_on) FROM cboe_put_call_daily")
        add(lambda: dh.source_row("Put/call ratios", "Breadth", loaded=bool(pc and pc[0]), updated=pc and pc[2],
                                  data_through=pc and pc[2], came_from="CBOE",
                                  notes=f"{pc[0]} days saved, latest {pc[2]}" if pc and pc[0] else None, today=today))
        fu = q("SELECT COUNT(*), MIN(fetched_on), MAX(fetched_on), "
               "SUM(CASE WHEN source LIKE 'Tiingo%' THEN 1 ELSE 0 END) FROM fundamentals_cache")
        add(lambda: dh.source_row(f"Fundamentals · {fu[0]} stocks" if fu and fu[0] else "Fundamentals", "Fundamentals",
                                  loaded=bool(fu and fu[0]), updated=fu and fu[2], data_through=fu and fu[1],
                                  came_from=("Tiingo + Yahoo" if fu and fu[3] else "Yahoo"),
                                  notes=(f"{fu[3]} of {fu[0]} from Tiingo statements" if fu and fu[0] else None),
                                  max_age_days=2, today=today))

        sessions = _app._breadth_finished_sessions(days=10)
        last_session = sessions[-1].isoformat() if sessions else None
        bl = q("SELECT COUNT(*), MIN(observed_on), MAX(observed_on), SUM(final) FROM breadth_daily_log WHERE source='live'")
        records.append(dh.record_row("Daily breadth log · S&P members", bl and bl[0], bl and bl[1], bl and bl[2],
                                     expect_latest=last_session, note=f"{int(bl[3] or 0)} final after the close" if bl and bl[0] else None))
        bb = q("SELECT COUNT(*), MIN(observed_on), MAX(observed_on) FROM breadth_daily_log WHERE source='backfill'")
        records.append(dh.record_row("Breadth history rebuilt from today's members", bb and bb[0], bb and bb[1], bb and bb[2],
                                     note="survivorship-biased, kept separate"))
        sk = q("SELECT COUNT(*), MIN(observed_on), MAX(observed_on) FROM option_skew_history WHERE ticker='^SPX' AND source='vix_tab'")
        records.append(dh.record_row("Daily SPX skew log", sk and sk[0], sk and sk[1], sk and sk[2],
                                     note="market hours only; percentile after 20 days"))
        records.append(dh.record_row("CBOE put/call history", pc and pc[0], pc and pc[1], pc and pc[2], expect_latest=last_session))
        iv = q("SELECT COUNT(DISTINCT ticker), COUNT(DISTINCT observed_on), MIN(observed_on), MAX(observed_on) FROM option_iv_history")
        if iv and iv[1]:
            records.append(dh.record_row(f"Daily IV rank log · {iv[0]} tickers", iv[1], iv[2], iv[3]))
        records.append(dh.record_row("Fundamentals saved for the day", fu and fu[0], fu and fu[1], fu and fu[2], unit="stocks"))
    finally:
        conn.close()

    # Live connections
    connections = []
    try:
        cfg = mdp.provider_config()
        rt = mdp.runtime_status()
        if not mdp.tiingo_enabled():
            connections.append(dict(name="Tiingo · prices and fundamentals", status=dh.GREY, text="not enabled - Yahoo is used"))
        elif rt.get("cooling_down"):
            connections.append(dict(name="Tiingo · prices and fundamentals", status=dh.AMBER,
                                    text=f"paused {int(rt['cooldown_remaining_sec'] // 60)} min after {rt.get('cooldown_reason') or 'an error'} - Yahoo fills in"))
        else:
            connections.append(dict(name="Tiingo · prices and fundamentals", status=dh.GREEN if cfg.get("key_valid") else dh.AMBER,
                                    text=f"{rt.get('tiingo_successes', 0)} of {rt.get('tiingo_requests', 0)} requests worked this session"))
    except Exception:
        connections.append(dict(name="Tiingo", status=dh.AMBER, text="Could not read provider status"))
    try:
        yb = _app.yahoo_gateway.breaker_state()
        connections.append(dict(name="Yahoo Finance · prices, options, company data",
                                status=dh.AMBER if yb.get("cooling_down") else dh.GREEN if yb.get("successful_calls") else dh.GREY,
                                text=(f"throttled - retrying in {int(yb['retry_after_sec'])} s" if yb.get("cooling_down")
                                      else f"{yb.get('successful_calls', 0)} calls worked this session")))
    except Exception:
        connections.append(dict(name="Yahoo Finance", status=dh.AMBER, text="Could not read provider status"))
    fcfg = _app.fred_provider.provider_config()
    fred_key = _app.fred_provider.active_key()
    fred_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
    rows.extend(macro_history.health_rows(today, fred_hash, _app._macro_pulse_cache))
    connections.append(dict(name="FRED · economic data", status=dh.GREEN if fcfg.get("key_valid") else dh.AMBER,
                            text="key saved and validated" if fcfg.get("key_valid") else "no valid key - add one in Settings"))
    try:
        acfg = _app.alpha_vantage.provider_config()
        used = acfg["usage"]
        if not acfg["key_valid"]:
            status, text = dh.GREY, "optional - no key saved"
        elif used["remaining"] == 0:
            status, text = dh.AMBER, "daily request limit reached - resumes tomorrow"
        elif used["limit"] is None:
            status, text = dh.GREEN, f"paid plan - {used['used']} requests today"
        else:
            status, text = dh.GREEN, f"{used['used']} of {used['limit']} free requests used today"
        connections.append(dict(name="Alpha Vantage · backup analyst estimates", status=status, text=text))
    except Exception:
        connections.append(dict(name="Alpha Vantage", status=dh.AMBER, text="Could not read provider status"))
    try:
        import etrade
        ecfg = etrade.provider_config()
        if not ecfg["key_configured"]:
            status, text = dh.GREY, "optional - no key saved"
        elif ecfg["environment"] == etrade.SANDBOX:
            status, text = dh.GREY, "sandbox key - sample data is not used"
        elif ecfg["ready"]:
            status, text = dh.GREEN, "signed in until midnight Eastern"
        else:
            status, text = dh.GREY, "not signed in today - Yahoo has no options backup"
        connections.append(dict(name="E*TRADE · backup options data", status=status, text=text))
    except ImportError:
        pass    # customer builds: docs/etrade-customer-builds.md
    except Exception:
        connections.append(dict(name="E*TRADE", status=dh.AMBER, text="Could not read provider status"))

    files = []
    try:
        for p in _app._database_backup_paths():
            files.append((os.path.basename(p), datetime.datetime.fromtimestamp(os.path.getmtime(p))))
    except Exception:
        pass
    backup = dh.backup_summary(files, today, folder=_app._BACKUP_DIR)

    markets = _market_sources(now_et) if full else []
    return jsonify(dict(headline=dh.headline(portfolio + markets + rows + (records if full else []), connections),
                        yahoo_activity=_app.yahoo_gateway.feature_activity() if full else None,
                        portfolio=portfolio, markets=markets, sources=rows, connections=connections,
                        records=records, backup=backup, checked_at=time.strftime("%Y-%m-%d %H:%M")))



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
