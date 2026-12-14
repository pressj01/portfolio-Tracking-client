"""Default universe

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import os

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Default universe: ~400 tickers across all sectors + ETFs ─────────────────
_DEFAULT_STOCKS = [
    # Technology
    "AAPL", "MSFT", "NVDA", "AVGO", "AMD", "INTC", "CRM", "ORCL", "ADBE", "NOW",
    "TXN", "QCOM", "AMAT", "MU", "LRCX", "KLAC", "SNPS", "CDNS", "MRVL", "ADI",
    "PANW", "CRWD", "FTNT", "PLTR", "INTU", "PYPL", "IBM", "ACN", "CSCO", "DELL",
    # Healthcare
    "UNH", "JNJ", "LLY", "ABBV", "MRK", "PFE", "TMO", "ABT", "DHR", "BMY",
    "AMGN", "GILD", "VRTX", "REGN", "ISRG", "MDT", "SYK", "BDX", "ZTS", "CI",
    # Financial Services
    "JPM", "BAC", "WFC", "GS", "MS", "C", "BLK", "SCHW", "SPGI", "ICE",
    "CME", "AON", "PNC", "USB", "AXP", "COF", "MET", "PRU", "AFL", "PGR",
    # Consumer Cyclical
    "AMZN", "TSLA", "HD", "MCD", "NKE", "LOW", "SBUX", "TJX", "BKNG", "MAR",
    "CMG", "ORLY", "ROST", "DHI", "LEN", "F", "GM", "ABNB", "UBER", "YUM",
    # Consumer Defensive
    "PG", "KO", "PEP", "COST", "WMT", "PM", "MO", "CL", "KMB", "GIS",
    "HSY", "KHC", "MDLZ", "STZ", "TSN", "ADM", "SYY", "KR", "TGT", "CLX",
    # Energy
    "XOM", "CVX", "COP", "EOG", "SLB", "MPC", "PSX", "VLO", "OXY",
    "DVN", "FANG", "HES", "BKR", "KMI", "WMB", "OKE", "TRGP", "ET", "EPD",
    # Industrials
    "HON", "UNP", "UPS", "RTX", "CAT", "DE", "GE", "BA", "LMT", "NOC",
    "GD", "EMR", "ITW", "ETN", "PH", "CMI", "FDX", "CSX", "WM", "RSG",
    # Utilities
    "NEE", "DUK", "SO", "D", "AEP", "SRE", "EXC", "XEL", "ED", "WEC",
    # Real Estate
    "PLD", "AMT", "CCI", "EQIX", "PSA", "SPG", "O", "WELL", "DLR", "AVB",
    "STAG", "NNN", "OHI", "MPW",
    # Communication Services
    "GOOGL", "META", "NFLX", "DIS", "CMCSA", "T", "VZ", "TMUS", "CHTR", "EA",
    # Basic Materials
    "LIN", "APD", "SHW", "ECL", "DD", "NEM", "FCX", "NUE", "STLD", "CF",
    # Mid-cap mix
    "DOCN", "AI", "ASAN", "ESTC", "PATH",
    "ITGR", "GKOS", "MDGL", "CRNX", "OGN",
    "CNO", "FNB", "RDN", "ONB", "WTFC",
    "CROX", "DKS", "AEO", "MTH", "LEVI",
    "BJ", "USFD", "GO", "IPAR", "POST",
    "OVV", "CIVI", "CHRD", "MTDR", "VAL",
    "AAON", "ALLE", "GFF", "MATX", "WSC",
    "OGE", "IDA", "PNW", "AWR", "NJR",
    "CUBE", "EPR", "BRX", "SRC", "HR",
    "IAC", "NYT", "TGNA", "CHDN", "MSGS",
    "CMC", "EXP", "SSD", "CBT", "AXTA",
    # Small-cap mix
    "AAOI", "ACMR", "ACLS", "ADEA", "ALKT",
    "AMSC", "AMRK", "APLD", "AVDX", "BE",
    "BIGC", "BLBD", "BLFS", "BRKL", "CCRN",
    "CEVA", "CLFD", "CMTG", "COUR", "CRSR",
    "CSTL", "DAKT", "EBS", "EYPT", "FBNC",
    "FIBK", "FLGT", "FPH", "GDOT", "HNST",
    "IRMD", "LPRO", "NTGR", "OFG", "OMCL",
    "OPRT", "PDFS", "PRDO", "PWP", "RAMP",
    "REVG", "RGR", "SHLS", "SPNS", "UDMY",
    "USAP", "VREX", "WULF", "XMTR", "ZUO",
    # Micro-cap mix
    "RCMT", "ULBI", "KRRO", "TRT", "TACT",
    "CLIR", "AQMS", "INTT", "DAIO", "CIX",
    "DLNG", "PXS", "USEA", "CTRM", "TOPS",
    "PRSO", "MCRB", "MNDO", "RAVE", "PDSB",
    "KULR", "ALTS", "SNT", "AREN", "CMMB",
    "CETY", "DSS", "LODE", "DPRO",
]

_DEFAULT_ETFS = [
    # Broad Market
    "SPY", "QQQ", "VTI", "VOO", "IWM", "DIA", "MDY", "RSP", "VTV", "VUG",
    # Mid & Small Cap
    "IJH", "VO", "IJR", "VB", "SCHA", "VBK", "VBR",
    # Sector ETFs
    "XLF", "XLE", "XLK", "XLV", "XLI", "XLP", "XLU", "XLY", "XLB", "XLRE", "XLC",
    "KRE", "XBI", "IBB", "IYR", "SOXX", "SMH",
    # Dividend / Income - Equity
    "SCHD", "VYM", "HDV", "DVY", "DGRO", "VIG", "SPHD", "SPYD", "NOBL", "SDY",
    "FDVV", "DGRW", "FDL", "DHS", "FVD", "OVL", "OUSA", "LVHD", "SDOG", "GCOW",
    # Covered Call / Options Income
    "JEPI", "JEPQ", "QYLD", "XYLD", "DIVO", "QQQH", "RYLD", "SPYI", "QQQI",
    "SVOL", "TLTW", "YMAX", "YMAG", "CONY", "TSLY", "NVDY",
    "JEPY", "AIPI", "FEPI", "QQQY", "XDTE", "QDTE",
    # Preferred Stock
    "PFF", "PFFD", "PGX", "FPE", "VRP",
    # BDC
    "MAIN", "ARCC", "HTGC", "GBDC", "BXSL", "TPVG", "GSBD", "OBDC", "FSK", "BIZD",
    "NEWT", "GAIN", "GLAD", "CSWC", "PBDC",
    # CEF Income
    "PCEF", "CEFS", "YYY", "XMPT", "FCEF", "ADX", "ASGI", "BST",
    # Loans
    "BKLN", "SRLN",
    # International Dividend
    "IDV", "VYMI", "DWX", "SCHY",
    # Bond
    "TLT", "BND", "AGG", "SHY", "IEF", "TIP", "BNDX", "LQD", "HYG", "JNK",
    "VCSH", "VCIT", "MUB", "EMB", "GOVT", "SGOV",
    # International Equity
    "VWO", "EFA", "IEMG", "VEA", "EEM", "FXI", "VXUS",
    # Commodity
    "GLD", "SLV", "GDX", "USO", "PDBC", "GLDM", "IAU",
    # Real Estate
    "VNQ", "VNQI", "SCHH", "REM",
    # Thematic
    "ARKK", "TAN", "ICLN", "LIT",
    # Leveraged (popular)
    "TQQQ", "SQQQ", "SOXL",
    # Crypto
    "BITO", "IBIT",
]


def _get_default_scanner_stocks():
    """Return the stock default universe."""
    ordered = []
    seen = set()
    for t in _DEFAULT_STOCKS:
        ticker = str(t).strip().upper()
        if ticker and ticker not in seen:
            seen.add(ticker)
            ordered.append(ticker)
    return ordered


def _get_default_scanner_etfs():
    """Return the ETF default universe plus the broader built-in income lineup."""
    ordered = []
    seen = set()
    extra_income = [
        "YMAX", "YMAG", "ULTY", "LFGY", "SLTY", "BIGY", "FIVY",
        "QQQY", "XDTE", "QDTE", "RDTE", "WDTE",
    ]
    # _get_single_stock_etfs() returns a set, which cannot be concatenated to a
    # list; sorted() also keeps the seeded universe order stable between runs.
    for t in _DEFAULT_ETFS + _app.INCOME_ETFS + sorted(_app._get_single_stock_etfs()) + extra_income:
        ticker = str(t).strip().upper()
        if ticker and ticker not in seen:
            seen.add(ticker)
            ordered.append(ticker)
    return ordered


@_route("/api/general-scanner/auto-load", methods=["POST"])
def general_scanner_auto_load():
    """Load the default universe. If force=true, clears and reloads. Otherwise only loads if empty."""
    force = request.args.get("force", "false").lower() == "true"
    conn = _app.get_connection()

    if not force:
        count = conn.execute("SELECT COUNT(*) FROM general_scanner_universe").fetchone()[0]
        if count > 0:
            conn.close()
            return jsonify(ok=True, loaded=0, message="Universe already populated")

    if force:
        conn.execute("DELETE FROM general_scanner_universe")
        conn.execute("DELETE FROM general_scanner_cache")

    loaded = 0
    for t in _get_default_scanner_stocks():
        conn.execute("INSERT OR IGNORE INTO general_scanner_universe (ticker, asset_type) VALUES (?, 'Stock')", (t,))
        loaded += 1
    for t in _get_default_scanner_etfs():
        conn.execute("INSERT OR IGNORE INTO general_scanner_universe (ticker, asset_type) VALUES (?, 'ETF')", (t,))
        loaded += 1
    # Also load from saved defaults JSON if it exists
    import json as _json
    defaults_path = os.path.join(_app._BACKEND_DIR, "scanner_defaults.json")
    if os.path.exists(defaults_path):
        with open(defaults_path, "r") as f:
            saved = _json.load(f)
        for item in saved:
            conn.execute("INSERT OR IGNORE INTO general_scanner_universe (ticker, asset_type) VALUES (?, ?)",
                         (item["ticker"], item["asset_type"]))
            loaded += 1

    conn.commit()
    conn.close()
    return jsonify(ok=True, loaded=loaded)


@_route("/api/general-scanner/save-defaults", methods=["POST"])
def general_scanner_save_defaults():
    """Save current universe as defaults JSON file so all users get them."""
    import json as _json
    conn = _app.get_connection()
    rows = conn.execute("SELECT ticker, asset_type FROM general_scanner_universe ORDER BY ticker").fetchall()
    conn.close()
    data = [{"ticker": r["ticker"], "asset_type": r["asset_type"]} for r in rows]
    defaults_path = os.path.join(_app._BACKEND_DIR, "scanner_defaults.json")
    with open(defaults_path, "w") as f:
        _json.dump(data, f, indent=2)
    return jsonify(ok=True, count=len(data))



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
