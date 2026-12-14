"""Risk Consensus

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import os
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


_risk_consensus_fits = {"week": None, "hmm": None, "jump": None}
_sp500_members_cache = {"symbols": None, "timestamp": 0, "ttl": 7 * 86400}
_risk_consensus_lock = threading.Lock()


def _load_risk_consensus_fits():
    """Fits saved by an earlier run, so a restart does not refit the models."""
    import pickle
    if _risk_consensus_fits["week"] is not None or not os.path.exists(_app._RISK_CONSENSUS_FITS_PATH):
        return
    try:
        with open(_app._RISK_CONSENSUS_FITS_PATH, "rb") as fh:
            saved = pickle.load(fh)
        if isinstance(saved, dict) and saved.get("version") == 1:
            _risk_consensus_fits.update(week=saved["week"], hmm=saved["hmm"], jump=saved["jump"])
    except Exception:
        pass


def _save_risk_consensus_fits():
    import pickle
    try:
        tmp = _app._RISK_CONSENSUS_FITS_PATH + ".tmp"
        with open(tmp, "wb") as fh:
            pickle.dump(dict(version=1, **_risk_consensus_fits), fh)
        os.replace(tmp, _app._RISK_CONSENSUS_FITS_PATH)
    except Exception:
        pass


_risk_inputs_cache = {"data": None, "timestamp": 0, "ttl": 3600, "fred_key_hash": None}
_risk_accuracy_cache = {"week": None, "data": None, "fred_key_hash": None}
_risk_accuracy_lock = threading.Lock()


def _risk_consensus_inputs(force=False):
    """Prices, FRED series, quadrant data, S&P 500 member prices and the
    weekly model fits, shared by the Risk Consensus tab and its accuracy check.
    Downloads, FRED fetches and any refit run at the same time; the bundle is
    cached for an hour. Call with _risk_consensus_lock held."""
    import risk_consensus
    from concurrent.futures import ThreadPoolExecutor

    fred_key = _app.fred_provider.active_key()
    fred_key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
    cache = _risk_inputs_cache
    if (not force and cache["data"] and cache.get("fred_key_hash") == fred_key_hash
            and time.time() - cache["timestamp"] < cache["ttl"]):
        return cache["data"]

    raw = _app._chunked_yf_download(risk_consensus.PRICE_TICKERS, start="1989-01-01",
                               auto_adjust=True, progress=False)
    prices = raw["Close"].dropna(how="all").sort_index()
    if "^GSPC" not in prices or prices["^GSPC"].dropna().empty:
        raise ValueError("S&P 500 history is unavailable right now")
    last_day = prices["^GSPC"].dropna().index[-1]

    feats_h = risk_consensus.hmm_features(prices)
    feats_j, rets_j = risk_consensus.jump_features(prices)
    # Fit on completed weeks only; a week labelled Friday is complete
    # once that Friday's close is in.
    done_h = feats_h[feats_h.index <= last_day]
    done_j = feats_j.index <= last_day
    week = done_h.index[-1].strftime("%Y-%m-%d")
    _load_risk_consensus_fits()
    fits = _risk_consensus_fits
    refit = force or fits["week"] != week or fits["hmm"] is None or fits["jump"] is None

    def network():
        # Downloads stay on one thread: yfinance shares state between calls.
        quadrant = _app._quadrant_cache.get("data")
        if not quadrant or _app._quadrant_cache.get("fred_key_hash") != fred_key_hash:
            with _app.app.app_context():
                resp = _app.macro_quadrant()
            quadrant = None if isinstance(resp, tuple) else resp.get_json()
        try:
            members, note = _app._sp500_member_closes(force=force), None
        except Exception as exc:
            members, note = None, f"S&P 500 member prices unavailable ({exc}); sector ETFs used instead."
        return quadrant, members, note

    def fred_series():
        out = {}
        if not fred_key:
            return out

        def _get(series_id):
            start = "1947-01-01" if series_id in ("NCBCEL", "GDP") else "1989-01-01"
            try:
                return series_id, _app._fetch_fred_series(series_id, fred_key, start=start)["value"]
            except Exception:
                return series_id, None

        with ThreadPoolExecutor(max_workers=8) as inner:
            for sid, series in inner.map(_get, risk_consensus.FRED_IDS):
                if series is not None and len(series):
                    out[sid] = series
        return out

    with ThreadPoolExecutor(max_workers=4) as pool:
        net_f = pool.submit(network)
        fred_f = pool.submit(fred_series)
        if refit:
            hmm_f = pool.submit(risk_consensus.fit_hmm_models, done_h)
            jump_f = pool.submit(risk_consensus.fit_jump_models, feats_j[done_j], rets_j[done_j])
            fits.update(week=week, hmm=hmm_f.result(), jump=jump_f.result())
            _save_risk_consensus_fits()
        quadrant, members, members_note = net_f.result()
        fred = fred_f.result()

    data = dict(prices=prices, fred=fred, quadrant=quadrant, members=members, members_note=members_note,
                week=week, feats_h=feats_h, feats_j=feats_j, rets_j=rets_j, fred_key=bool(fred_key))
    cache.update(data=data, timestamp=time.time(), fred_key_hash=fred_key_hash)
    return data


def _record_risk_consensus_votes(result, week):
    """Save the completed week's votes once, for the live (out-of-sample) record."""
    hist = result.get("history") or {}
    weeks = hist.get("weeks") or []
    if week not in weeks:
        return
    i = weeks.index(week)
    rows = hist.get("rows") or {}
    keys = ("scorecard", "hmm", "jump", "market_rule", "hedged_credit", "app_regime", "blend4", "consensus")
    conn = _app.get_connection()
    try:
        conn.executemany(
            "INSERT OR IGNORE INTO risk_consensus_votes (week, model, vote) VALUES (?, ?, ?)",
            [(week, k, rows[k][i]) for k in keys if k in rows and i < len(rows[k])],
        )
        conn.commit()
    finally:
        conn.close()


@_route("/api/macro/risk-consensus", methods=["POST"])
def macro_risk_consensus():
    """Risk-on / neutral / risk-off consensus across six regime readings."""
    import risk_consensus

    body = request.get_json(silent=True) or {}
    force = bool(body.get("force"))
    fred_key = _app.fred_provider.active_key()
    fred_key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
    cache = _app._risk_consensus_cache

    def fresh():
        return (not force and cache["data"] and cache.get("fred_key_hash") == fred_key_hash
                and time.time() - cache["timestamp"] < cache["ttl"])

    if fresh():
        return jsonify(cache["data"])

    with _risk_consensus_lock:
        if fresh():
            return jsonify(cache["data"])
        try:
            started = time.time()
            inp = _risk_consensus_inputs(force=force)
            fits = _risk_consensus_fits
            result = risk_consensus.build_report(
                inp["prices"], inp["fred"], inp["quadrant"], members=inp["members"],
                hmm=risk_consensus.apply_hmm(inp["feats_h"], fits["hmm"]),
                jump=risk_consensus.apply_jump(inp["feats_j"], inp["rets_j"], fits["jump"]),
            )
            result["fred_key_required"] = not inp["fred_key"]
            result["notes"] = [n for n in (inp["members_note"],) if n]
            result["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
            result["models_fit_through"] = inp["week"]
            result["compute_seconds"] = round(time.time() - started, 1)
            try:
                _record_risk_consensus_votes(result, inp["week"])
            except Exception:
                pass  # the live record is a bonus; never fail the tab over it
            cache.update(data=result, timestamp=time.time(), fred_key_hash=fred_key_hash)
            return jsonify(result)
        except ValueError as e:
            return jsonify({"error": str(e)}), 422
        except Exception as e:
            return jsonify({"error": str(e)}), 502


@_route("/api/macro/risk-accuracy", methods=["POST"])
def macro_risk_accuracy():
    """How each Risk Consensus rule would have done, using only data known at
    the time. Refits the models quarterly back to the mid-2000s, so it is
    computed once per completed week and saved to disk."""
    import pickle
    import risk_accuracy

    body = request.get_json(silent=True) or {}
    force = bool(body.get("force"))
    fred_key = _app.fred_provider.active_key()
    fred_key_hash = _app.fred_provider.token_hash(fred_key) if fred_key else None
    try:
        with _risk_accuracy_lock:
            with _risk_consensus_lock:
                inp = _risk_consensus_inputs()
            week = inp["week"]
            acc = _risk_accuracy_cache
            if acc["data"] is None and os.path.exists(_app._RISK_ACCURACY_PATH):
                try:
                    with open(_app._RISK_ACCURACY_PATH, "rb") as fh:
                        saved = pickle.load(fh)
                    if isinstance(saved, dict) and saved.get("version") == 1:
                        acc.update(week=saved["week"], data=saved["data"], fred_key_hash=saved.get("fred_key_hash"))
                except Exception:
                    pass
            if force or acc["data"] is None or acc["week"] != week or acc.get("fred_key_hash") != fred_key_hash:
                started = time.time()
                fits = _risk_consensus_fits
                votes, week_index = risk_accuracy.vote_histories(
                    inp["prices"], inp["fred"], inp["quadrant"],
                    hmm_k=fits["hmm"]["k"], jump_lam=fits["jump"]["lam"],
                )
                prices = inp["prices"]
                close = prices["^GSPC"].dropna().resample("W-FRI").last()
                cash = prices["^IRX"].dropna() if "^IRX" in prices else None
                data = risk_accuracy.score_rules(votes, week_index[week_index <= week], close,
                                                 cash.resample("W-FRI").last() if cash is not None else None)
                data["fit_week"] = week
                data["compute_seconds"] = round(time.time() - started, 1)
                data["generated_at"] = time.strftime("%Y-%m-%d %H:%M")
                acc.update(week=week, data=data, fred_key_hash=fred_key_hash)
                try:
                    tmp = _app._RISK_ACCURACY_PATH + ".tmp"
                    with open(tmp, "wb") as fh:
                        pickle.dump(dict(version=1, week=week, data=data, fred_key_hash=fred_key_hash), fh)
                    os.replace(tmp, _app._RISK_ACCURACY_PATH)
                except Exception:
                    pass
            result = dict(acc["data"])
        rows = []
        conn = _app.get_connection()
        try:
            rows = [dict(r) for r in conn.execute("SELECT week, model, vote FROM risk_consensus_votes ORDER BY week")]
        except Exception:
            rows = []  # table appears after the next app start
        finally:
            conn.close()
        result["live"] = risk_accuracy.live_record(rows, inp["prices"]["^GSPC"].dropna().resample("W-FRI").last())
        return jsonify(result)
    except ValueError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e)}), 502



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
