"""Analytics: Peer Comparison

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Analytics: Peer Comparison ────────────────────────────────────────────────

PEER_GROUPS = {
    "S&P 500 Covered Calls": ["SPYI", "JEPI", "JEPY", "XYLD", "PBP", "SPY"],
    "Nasdaq Covered Calls": ["QQQI", "JEPQ", "QYLD", "QYLG", "QQQ"],
    "Dividend Growth": ["SCHD", "VIG", "DGRO", "DGRW", "NOBL", "SDY", "DVY", "HDV"],
    "Broad US Market": ["VOO", "VTI", "SPY", "IVV", "QQQ", "SPLG"],
    "Growth": ["VUG", "SCHG", "IWF", "SPYG", "QQQ", "VGT", "XLK"],
    "High-Yield Bonds": ["HYG", "JNK", "HYGV", "USHY", "SHYG"],
    "REITs": ["VNQ", "O", "STAG", "NNN", "SCHH", "IYR"],
    "BDCs": ["BIZD", "ARCC", "MAIN", "HTGC", "GBDC", "BXSL"],
    "MLPs & Infrastructure": ["MLPA", "AMLP", "TPVG", "EMD"],
    "Preferred Stock": ["PFF", "PGX", "PFFD", "PSK"],
    "Senior Loans / CLOs": ["JAAA", "CLOZ", "SRLN", "FLOT"],
    "International Dividend": ["VIGI", "IDV", "SCHY", "DWX"],
    "Bonds / Aggregate": ["BND", "AGG", "VCIT", "SCHZ", "TLT"],
    "Small-Cap": ["VBK", "IJR", "IWM", "SCHA"],
    "Semiconductors": ["SMH", "SOXX", "XSD"],
    "Russell 2000 CC": ["RYLD", "RYLG", "IWMI"],
}

@_route("/api/analytics/peers", methods=["POST"])
def analytics_peers():
    import yfinance as yf
    data = request.get_json() or {}
    ticker = (data.get("ticker", "")).upper()
    if not ticker:
        return jsonify({"ticker": "", "category": "", "peers": []})

    # Find which group(s) this ticker belongs to
    found_category = ""
    peer_tickers = []
    for cat, members in PEER_GROUPS.items():
        if ticker in members:
            found_category = cat
            peer_tickers = [t for t in members if t != ticker]
            break

    # Also check single-stock ETFs
    if not found_category and ticker in _app._get_single_stock_etfs():
        found_category = "Single-Stock ETFs"
        ss = _app._get_single_stock_etfs()
        peer_tickers = sorted([t for t in ss if t != ticker])[:10]

    if not peer_tickers:
        return jsonify({"ticker": ticker, "category": "", "peers": []})

    # Fetch quick metrics for peers
    from concurrent.futures import ThreadPoolExecutor

    def _fetch_peer(t):
        try:
            info = _app._yf_ticker(t).info
            name = info.get("shortName", info.get("longName", ""))
            yld = info.get("yield", info.get("dividendYield", 0))
            if yld and yld > 0:
                yld = float(yld) * 100
            else:
                yld = None
            # 1Y return from regularMarketPrice / fiftyTwoWeekLow approximate
            price = info.get("regularMarketPrice", info.get("previousClose", 0))
            year_low = info.get("fiftyTwoWeekLow", 0)
            if price and year_low and year_low > 0:
                ret_1y = (price / year_low - 1) * 100  # approximation from 52w low
            else:
                ret_1y = None
            return {"ticker": t, "name": name, "yield_pct": round(yld, 2) if yld else None, "return_1y": round(ret_1y, 1) if ret_1y else None}
        except Exception:
            return {"ticker": t, "name": "", "yield_pct": None, "return_1y": None}

    with ThreadPoolExecutor(max_workers=6) as pool:
        peers = list(pool.map(_fetch_peer, peer_tickers))

    return jsonify({"ticker": ticker, "category": found_category, "peers": peers})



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
