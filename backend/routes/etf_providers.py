"""ETF Providers lookup

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
from html.parser import HTMLParser
import pandas as pd
import re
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


# ── ETF Providers lookup ───────────────────────────────────────────────────────

@_route("/api/etf-providers")
def etf_providers():
    conn = _app.get_connection()
    rows = conn.execute(
        """SELECT p.provider, p.total_assets, p.num_funds, p.avg_expense
           FROM etf_providers p
           WHERE EXISTS (SELECT 1 FROM etf_provider_funds f WHERE f.provider_id = p.id)
           ORDER BY p.total_assets DESC NULLS LAST"""
    ).fetchall()
    conn.close()
    return jsonify([
        {"provider": r[0], "total_assets": r[1], "num_funds": r[2], "avg_expense": r[3]}
        for r in rows
    ])


@_route("/api/etf-providers/<provider_name>/funds")
def etf_provider_funds(provider_name):
    conn = _app.get_connection()
    rows = conn.execute(
        """SELECT f.symbol, f.fund_name, f.assets, f.div_yield, f.exp_ratio, f.change_1y
           FROM etf_provider_funds f
           JOIN etf_providers p ON p.id = f.provider_id
           WHERE LOWER(p.provider) = LOWER(?)
           ORDER BY f.assets DESC NULLS LAST""",
        (provider_name,)
    ).fetchall()
    conn.close()
    return jsonify([
        {"symbol": r[0], "fund_name": r[1], "assets": r[2],
         "div_yield": r[3], "exp_ratio": r[4], "change_1y": r[5]}
        for r in rows
    ])


def _stockanalysis_provider_slug(provider):
    provider = re.sub(r"[^a-z0-9]+", "-", (provider or "").strip().lower())
    return provider.strip("-")


def _stockanalysis_number(value):
    import html

    text = html.unescape(str(value or "")).strip().replace(",", "")
    if not text or text in {"-", "—", "N/A"}:
        return None
    mult = 1.0
    suffix = text[-1:].upper()
    if suffix in {"K", "M", "B", "T"}:
        text = text[:-1]
        mult = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}[suffix]
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text:
        return None
    try:
        return round(float(text) * mult, 6)
    except Exception:
        return None


def _stockanalysis_percent(value):
    import html

    text = html.unescape(str(value or "")).strip()
    if not text or text in {"-", "—", "N/A"}:
        return None
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text:
        return None
    try:
        return round(float(text), 3)
    except Exception:
        return None


def _stockanalysis_clean_text(value):
    import html

    text = re.sub(r"(?s)<!--.*?-->", "", str(value or ""))
    text = re.sub(r"(?s)<[^>]+>", "", text)
    return html.unescape(re.sub(r"\s+", " ", text)).strip()


def _fetch_stockanalysis_provider_funds(provider):
    import requests

    slug = _stockanalysis_provider_slug(provider)
    if not slug:
        raise ValueError("Provider is required")

    url = f"https://stockanalysis.com/etf/provider/{slug}/"
    resp = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0 PortfolioTrackingClient/1.0"})
    if resp.status_code == 404:
        raise ValueError(f"StockAnalysis provider page was not found for {provider}")
    resp.raise_for_status()

    table_match = re.search(r'(?is)<table[^>]*id="main-table"[^>]*>(.*?)</table>', resp.text or "")
    if not table_match:
        raise ValueError("Could not find the StockAnalysis ETF table")

    funds = []
    for row_html in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", table_match.group(1)):
        cells = re.findall(r"(?is)<td[^>]*>(.*?)</td>", row_html)
        if len(cells) < 6:
            continue
        symbol_match = re.search(r"(?is)<a[^>]*>(.*?)</a>", cells[0])
        symbol = _stockanalysis_clean_text(symbol_match.group(1) if symbol_match else cells[0]).upper()
        if not symbol:
            continue
        funds.append({
            "symbol": symbol,
            "fund_name": _stockanalysis_clean_text(cells[1]),
            "assets": _stockanalysis_number(cells[2]),
            "div_yield": _stockanalysis_percent(cells[3]),
            "exp_ratio": _stockanalysis_percent(cells[4]),
            "change_1y": _stockanalysis_percent(cells[5]),
        })

    if not funds:
        raise ValueError(f"No funds were parsed from StockAnalysis for {provider}")
    return funds, url


@_route("/api/etf-providers/<provider_name>/refresh-stockanalysis", methods=["POST"])
def refresh_etf_provider_stockanalysis(provider_name):
    provider_name = (provider_name or "").strip()
    if not provider_name:
        return jsonify({"error": "Provider is required"}), 400

    try:
        scraped_funds, source_url = _fetch_stockanalysis_provider_funds(provider_name)
    except Exception as e:
        return jsonify({"error": str(e)}), 502

    conn = _app.get_connection()
    try:
        row = conn.execute(
            "SELECT id, provider FROM etf_providers WHERE LOWER(provider) = LOWER(?)",
            (provider_name,),
        ).fetchone()
        if not row:
            return jsonify({"error": f"Provider not found in database: {provider_name}"}), 404

        provider_id = row["id"]
        existing = {
            str(r["symbol"]).upper()
            for r in conn.execute("SELECT symbol FROM etf_provider_funds WHERE provider_id = ?", (provider_id,)).fetchall()
        }

        inserted = 0
        updated = 0
        for fund in scraped_funds:
            was_existing = fund["symbol"] in existing
            conn.execute(
                """INSERT INTO etf_provider_funds
                   (provider_id, symbol, fund_name, assets, div_yield, exp_ratio, change_1y)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(provider_id, symbol) DO UPDATE SET
                     fund_name = excluded.fund_name,
                     assets = excluded.assets,
                     div_yield = excluded.div_yield,
                     exp_ratio = excluded.exp_ratio,
                     change_1y = excluded.change_1y""",
                (
                    provider_id,
                    fund["symbol"],
                    fund["fund_name"],
                    fund["assets"],
                    fund["div_yield"],
                    fund["exp_ratio"],
                    fund["change_1y"],
                ),
            )
            if was_existing:
                updated += 1
            else:
                inserted += 1

        summary = conn.execute(
            """SELECT COUNT(*) AS num_funds,
                      SUM(assets) AS total_assets,
                      AVG(exp_ratio) AS avg_expense
               FROM etf_provider_funds
               WHERE provider_id = ?""",
            (provider_id,),
        ).fetchone()
        conn.execute(
            "UPDATE etf_providers SET total_assets = ?, num_funds = ?, avg_expense = ? WHERE id = ?",
            (summary["total_assets"], summary["num_funds"], summary["avg_expense"], provider_id),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({
        "provider": row["provider"],
        "source_url": source_url,
        "parsed": len(scraped_funds),
        "updated": updated,
        "inserted": inserted,
        "total_assets": summary["total_assets"],
        "num_funds": summary["num_funds"],
        "avg_expense": summary["avg_expense"],
    })


@_route("/api/etf-funds/search")
def etf_funds_search():
    search_q = request.args.get('q', '').strip().upper()
    provider_filter = request.args.get('provider', '').strip()
    sort_by = request.args.get('sort', 'symbol')

    # Whitelist sort column to prevent SQL injection
    allowed_sorts = {'symbol', 'fund_name', 'assets', 'div_yield', 'exp_ratio', 'change_1y', 'provider'}
    if sort_by not in allowed_sorts:
        sort_by = 'symbol'

    where_clauses = ["1=1"]
    params = []

    if search_q:
        where_clauses.append("(f.symbol LIKE ? OR f.fund_name LIKE ?)")
        params.extend([f"%{search_q}%", f"%{search_q}%"])

    if provider_filter:
        where_clauses.append("LOWER(p.provider) = LOWER(?)")
        params.append(provider_filter)

    conn = _app.get_connection()
    rows = conn.execute(f"""
        SELECT f.symbol, f.fund_name, p.provider, f.assets,
               f.div_yield, f.exp_ratio, f.change_1y
        FROM etf_provider_funds f
        JOIN etf_providers p ON f.provider_id = p.id
        WHERE {' AND '.join(where_clauses)}
        ORDER BY {sort_by}
        LIMIT 5000
    """, params).fetchall()
    conn.close()

    funds = [
        {'symbol': r[0], 'fund_name': r[1], 'provider': r[2],
         'assets': r[3], 'div_yield': r[4], 'exp_ratio': r[5], 'change_1y': r[6], 'source': 'db'}
        for r in rows
    ]
    # The seed catalog's NEOS AUM is a months-old snapshot; show the issuer's.
    neos_facts = _app._neos_fund_facts_batch([f['symbol'] for f in funds])
    for f in funds:
        facts = neos_facts.get(str(f.get('symbol') or '').upper())
        if facts:
            f['assets'] = facts['assets']
            if facts.get('exp_ratio') is not None:
                f['exp_ratio'] = facts['exp_ratio']

    exact_symbol_found =any(str(f.get('symbol') or '').upper() == search_q for f in funds)
    looks_like_ticker = bool(re.fullmatch(r"[A-Z0-9.\-]{1,10}", search_q or ""))

    # If a ticker-like query has no exact DB symbol match, try Yahoo Finance.
    # This catches cases like "BST" where fuzzy DB search returns "YBST".
    if search_q and not provider_filter and looks_like_ticker and not exact_symbol_found:
        try:
            import yfinance as yf
            tk = _app._yf_ticker(search_q)
            info = tk.info or {}
            name = info.get('longName') or info.get('shortName') or ''
            if name:
                # trailingAnnualDividendYield is decimal (0.008 = 0.8%); dividendYield is already %
                trail_yield = info.get('trailingAnnualDividendYield')
                div_y_pct   = info.get('dividendYield')
                if trail_yield is not None and trail_yield > 0:
                    div_yield = round(trail_yield * 100, 3)
                elif div_y_pct is not None and div_y_pct > 0:
                    div_yield = round(float(div_y_pct), 3)
                else:
                    div_yield = None

                # netExpenseRatio is already in % form (0.49 = 0.49%)
                raw_exp = info.get('annualReportExpenseRatio') or info.get('netExpenseRatio')
                exp_ratio = round(float(raw_exp), 3) if raw_exp else None

                # 52WeekChange is decimal; ytdReturn is already %
                raw_1y = info.get('52WeekChange')
                change_1y = round(raw_1y * 100, 3) if raw_1y else None

                yahoo_fund = {
                    'symbol':    search_q,
                    'fund_name': name,
                    'provider':  info.get('fundFamily') or info.get('quoteType', 'Unknown'),
                    'assets':    info.get('totalAssets'),
                    'div_yield': div_yield,
                    'exp_ratio': exp_ratio,
                    'change_1y': change_1y,
                    'source':    'yahoo',
                }
                funds = [yahoo_fund] + [
                    f for f in funds
                    if str(f.get('symbol') or '').upper() != search_q
                ]
        except Exception:
            pass

    return jsonify({'funds': funds, 'total': len(funds)})


def _cef_cache_get(key):
    entry = _app._CEFCONNECT_CACHE.get(key)
    if not entry:
        return None
    ts, payload = entry
    if time.time() - ts > _app._CEFCONNECT_TTL_SEC:
        _app._CEFCONNECT_CACHE.pop(key, None)
        return None
    return payload


def _cef_cache_set(key, payload):
    _app._CEFCONNECT_CACHE[key] = (time.time(), payload)


def _cefconnect_blocked_body(body, expect_json=False):
    """True when Akamai/CEF Connect returned a block page instead of the payload."""
    text = body if isinstance(body, str) else ""
    sample = text.lstrip()[:1200]
    if not sample:
        return True
    if "your request has been blocked" in sample.lower():
        return True
    if expect_json:
        start = sample.lstrip()[:1]
        return start not in "{["
    return False


def _cef_value(row, key):
    value = row.get(key)
    if isinstance(value, str) and value.strip() == "":
        return None
    return value


class _CefTableParser(HTMLParser):
    def __init__(self, table_id_part):
        super().__init__(convert_charrefs=True)
        self.table_id_part = table_id_part
        self.in_table = False
        self.table_depth = 0
        self.in_row = False
        self.in_cell = False
        self.current_cell = []
        self.current_row = []
        self.rows = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            if self.in_table:
                self.table_depth += 1
            elif self.table_id_part in (attrs.get("id") or ""):
                self.in_table = True
                self.table_depth = 1
            return

        if not self.in_table:
            return

        if tag == "tr":
            self.in_row = True
            self.current_row = []
        elif tag in {"td", "th"} and self.in_row:
            self.in_cell = True
            self.current_cell = []
        elif tag == "br" and self.in_cell:
            self.current_cell.append(" ")

    def handle_endtag(self, tag):
        if not self.in_table:
            return

        if tag in {"td", "th"} and self.in_cell:
            text = re.sub(r"\s+", " ", "".join(self.current_cell)).strip()
            self.current_row.append(text)
            self.current_cell = []
            self.in_cell = False
        elif tag == "tr" and self.in_row:
            if any(cell for cell in self.current_row):
                self.rows.append(self.current_row)
            self.current_row = []
            self.in_row = False
        elif tag == "table":
            self.table_depth -= 1
            if self.table_depth <= 0:
                self.in_table = False

    def handle_data(self, data):
        if self.in_cell:
            self.current_cell.append(data)


def _cef_extract_as_of(html, id_part):
    match = re.search(
        rf'<span[^>]+id="[^"]*{re.escape(id_part)}[^"]*"[^>]*>(.*?)</span>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    text = re.sub(r"<[^>]+>", " ", match.group(1))
    return re.sub(r"\s+", " ", text).strip() or None


def _cef_split_label_as_of(text):
    clean = re.sub(r"\s+", " ", text or "").strip()
    match = re.match(r"^(.*?):?\s+As of\s+(.+)$", clean, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip().rstrip(":"), f"As of {match.group(2).strip()}"
    return clean.rstrip(":"), None


def _cef_rows_from_two_col(table_rows, skip_header=True):
    rows = table_rows[1:] if skip_header and table_rows and len(table_rows[0]) >= 2 else table_rows
    result = []
    for row in rows:
        if len(row) < 2:
            continue
        result.append({"label": row[0], "value": row[1]})
    return result


def _cef_portfolio_characteristics(symbol):
    html = _app._cefconnect_text(f"/fund/{urllib.parse.quote(symbol)}", f"fund-html:{symbol}")

    summary = []
    for row in _app._cef_extract_table(html, "ucPortChar_pcSummaryGrid"):
        if len(row) < 2:
            continue
        label, as_of = _cef_split_label_as_of(row[0])
        summary.append({"label": label, "value": row[1], "as_of": as_of})

    asset_payload = _app._cefconnect_json(
        f"/api/v3/assetallocation/{urllib.parse.quote(symbol)}",
        f"asset-allocation:{symbol}",
    )
    asset_rows = []
    if isinstance(asset_payload, dict):
        for item in asset_payload.get("Data") or []:
            if not isinstance(item, dict):
                continue
            value = item.get("Value")
            asset_rows.append({
                "label": item.get("Text"),
                "value": value,
                "display_value": f"{float(value):.2f}%" if value is not None else None,
            })

    holding_rows = _app._cef_extract_table(html, "ucPortChar_TopHoldingsGrid")
    holding_rows = holding_rows[1:] if holding_rows and len(holding_rows[0]) >= 3 else holding_rows
    holdings = []
    for row in holding_rows:
        if len(row) < 3:
            continue
        holdings.append({"holding": row[0], "value": row[1], "portfolio_pct": row[2]})

    return {
        "summary": summary,
        "asset_allocation": {
            "as_of": f"As of {asset_payload.get('AsOfDate')}" if isinstance(asset_payload, dict) and asset_payload.get("AsOfDate") else _cef_extract_as_of(html, "AssetAsOfLabel"),
            "rows": asset_rows,
        },
        "top_sectors": {
            "as_of": _cef_extract_as_of(html, "pcSector_SectorAsOfLabel"),
            "rows": _cef_rows_from_two_col(_app._cef_extract_table(html, "ucPortChar_pcSector_SectorGrid")),
        },
        "top_holdings": {
            "as_of": _cef_extract_as_of(html, "HoldingsAsOfLabel"),
            "rows": holdings,
        },
        "country_allocation": {
            "as_of": _cef_extract_as_of(html, "pcCountry_CountryAsOfLabel"),
            "rows": _cef_rows_from_two_col(_app._cef_extract_table(html, "ucPortChar_pcCountry_CountryGrid")),
        },
    }


def _cef_period_stats(history):
    if not history:
        return {}

    def clean(values):
        result = []
        for value in values:
            try:
                if value is not None:
                    result.append(float(value))
            except (TypeError, ValueError):
                pass
        return result

    prices = clean(row.get("Data") for row in history)
    navs = clean(row.get("NAVData") for row in history)
    discounts = clean(row.get("DiscountData") for row in history)
    latest = history[-1]

    def pack(values, current_key):
        return {
            "current": latest.get(current_key),
            "average": round(sum(values) / len(values), 4) if values else None,
            "high": max(values) if values else None,
            "low": min(values) if values else None,
        }

    return {
        "price": pack(prices, "Data"),
        "nav": pack(navs, "NAVData"),
        "premium_discount": pack(discounts, "DiscountData"),
    }


@_route("/api/closed-cef/pricing", methods=["GET"])
def closed_cef_pricing():
    try:
        raw_rows = _app._cef_daily_rows()
    except Exception as exc:
        return jsonify({
            "error": "Could not load CEF Connect daily pricing. Try again in a few minutes.",
            "detail": str(exc),
        }), 502
    rows = [_app._cef_normalize_row(row) for row in raw_rows if isinstance(row, dict)]
    rows = [row for row in rows if row.get("ticker")]
    categories = sorted({row["category"] for row in rows if row.get("category")})
    strategies = sorted({row["strategy"] for row in rows if row.get("strategy")})
    sponsors = sorted({row["sponsor"] for row in rows if row.get("sponsor")})
    latest = max((row.get("last_updated") or "" for row in rows), default=None)
    return jsonify({
        "rows": rows,
        "total": len(rows),
        "categories": categories,
        "strategies": strategies,
        "sponsors": sponsors,
        "last_updated": latest,
        "source_url": f"{_app._CEFCONNECT_BASE_URL}/closed-end-funds-daily-pricing",
        "source": "CEF Connect daily pricing data supplied by Morningstar.",
    })


def _cef_performance_rows(symbol, kind):
    """Fetch calendar or annualized total return rows for a CEF Connect fund."""
    payload = _app._cefconnect_json(
        f"/api/v3/performance/{kind}/{urllib.parse.quote(symbol)}",
        f"performance:{kind}:{symbol}",
    )
    data = payload.get("Data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return []
    rows = []
    for item in data:
        if not isinstance(item, dict):
            continue
        rows.append({
            "type": item.get("Type"),
            "price_total_return": _cef_value(item, "PriceTR"),
            "nav_total_return": _cef_value(item, "NAVTR"),
            "category_price_total_return": _cef_value(item, "PricePGTR"),
            "category_nav_total_return": _cef_value(item, "NAVPGTR"),
        })
    return rows


@_route("/api/closed-cef/fund/<ticker>/performance", methods=["GET"])
def closed_cef_fund_performance(ticker):
    symbol = re.sub(r"[^A-Za-z0-9.\-]", "", ticker or "").upper()
    if not symbol:
        return jsonify({"error": "Ticker is required."}), 400
    try:
        annualized = _cef_performance_rows(symbol, "annualized")
        calendar = _cef_performance_rows(symbol, "calendar")
    except Exception as exc:
        return jsonify({"error": f"Could not load performance for {symbol}: {exc}"}), 502
    return jsonify({
        "ticker": symbol,
        "annualized": annualized,
        "calendar": calendar,
        "source_url": f"{_app._CEFCONNECT_BASE_URL}/fund/{urllib.parse.quote(symbol)}",
        "source": "CEF Connect performance data supplied by Morningstar.",
    })


def _cef_period_start(period):
    """Return a pandas Timestamp for the period's start date (or None for ALL)."""
    now = pd.Timestamp.now().normalize()
    period = (period or "1Y").upper()
    if period == "5D":
        return now - pd.Timedelta(days=10)  # extra slack for weekends
    if period == "1M":
        return now - pd.DateOffset(months=1)
    if period == "YTD":
        return pd.Timestamp(year=now.year, month=1, day=1)
    if period == "1Y":
        return now - pd.DateOffset(years=1)
    if period == "3Y":
        return now - pd.DateOffset(years=3)
    if period == "5Y":
        return now - pd.DateOffset(years=5)
    return None  # ALL


@_route("/api/closed-cef/fund/<ticker>/total-return", methods=["GET"])
def closed_cef_fund_total_return(ticker):
    """Return cumulative price total return % and NAV total return % series."""
    import warnings
    import yfinance as yf
    warnings.filterwarnings("ignore")

    symbol = re.sub(r"[^A-Za-z0-9.\-]", "", ticker or "").upper()
    if not symbol:
        return jsonify({"error": "Ticker is required."}), 400

    period = (request.args.get("period") or "1Y").upper()
    allowed_periods = {"5D", "1M", "YTD", "1Y", "3Y", "5Y", "ALL"}
    if period not in allowed_periods:
        period = "1Y"
    cef_period = "All" if period == "ALL" else period

    # NAV history from CEF Connect
    try:
        history_payload = _app._cefconnect_json(
            f"/api/v3/pricinghistory/{urllib.parse.quote(symbol)}/{cef_period}",
            f"pricing-history:{symbol}:{period}",
        )
    except Exception as exc:
        return jsonify({"error": f"Could not load NAV history for {symbol}: {exc}"}), 502
    data = history_payload.get("Data") if isinstance(history_payload, dict) else {}
    nav_history = data.get("PriceHistory") if isinstance(data, dict) else []
    if not isinstance(nav_history, list):
        nav_history = []

    nav_dates = []
    nav_values = []
    for row in nav_history:
        d = row.get("DataDate") or row.get("DataDateDisplay")
        v = row.get("NAVData")
        if d is None or v is None:
            continue
        try:
            nav_values.append(float(v))
            nav_dates.append(pd.Timestamp(d).normalize())
        except (TypeError, ValueError):
            continue

    if period == "ALL" and nav_dates:
        start = nav_dates[0]
    else:
        start = _cef_period_start(period)
        if start is None and nav_dates:
            start = nav_dates[0]
    start_str = start.strftime("%Y-%m-%d") if start is not None else None

    # yfinance: close + dividends since start
    try:
        if start_str:
            raw = _app._chunked_yf_download(symbol, start=start_str, progress=False, auto_adjust=False, actions=True)
        else:
            raw = _app._chunked_yf_download(symbol, period="max", progress=False, auto_adjust=False, actions=True)
    except Exception as exc:
        return jsonify({"error": f"Yahoo Finance error for {symbol}: {exc}"}), 502

    price_dates = []
    price_total_return = []
    dividends_by_date = {}
    if raw is not None and not raw.empty:
        try:
            close_col, divs_col = _app._research_price_and_dividend_series(raw, symbol)
            if len(close_col) >= 2:
                start_price = float(close_col.iloc[0])
                if start_price > 0:
                    cum_divs = divs_col.cumsum()
                    pr_tr = ((close_col - start_price + cum_divs) / start_price * 100).round(4)
                    price_dates = close_col.index.strftime("%Y-%m-%d").tolist()
                    price_total_return = pr_tr.tolist()
                    # Build {date_str: cumulative_divs}
                    cum_index = cum_divs.index.strftime("%Y-%m-%d")
                    for d_str, v in zip(cum_index, cum_divs.tolist()):
                        dividends_by_date[d_str] = float(v)
        except Exception:
            pass

    # NAV total return %, using cumulative divs at or before each NAV date
    nav_total_return_dates = []
    nav_total_return = []
    if nav_dates and nav_values:
        # Filter to the period start window
        pairs = [(d, v) for d, v in zip(nav_dates, nav_values) if start is None or d >= start]
        if len(pairs) >= 2 and dividends_by_date:
            sorted_div_dates = sorted(dividends_by_date.keys())
            sorted_div_values = [dividends_by_date[k] for k in sorted_div_dates]
            start_nav = pairs[0][1]
            if start_nav > 0:
                import bisect
                for d, v in pairs:
                    d_str = d.strftime("%Y-%m-%d")
                    idx = bisect.bisect_right(sorted_div_dates, d_str) - 1
                    cum_d = sorted_div_values[idx] if idx >= 0 else 0.0
                    tr = (v - start_nav + cum_d) / start_nav * 100
                    nav_total_return_dates.append(d_str)
                    nav_total_return.append(round(tr, 8))

    return jsonify({
        "ticker": symbol,
        "period": period,
        "price_dates": price_dates,
        "price_total_return": price_total_return,
        "nav_dates": nav_total_return_dates,
        "nav_total_return": nav_total_return,
    })


@_route("/api/closed-cef/fund/<ticker>", methods=["GET"])
def closed_cef_fund(ticker):
    symbol = re.sub(r"[^A-Za-z0-9.\-]", "", ticker or "").upper()
    if not symbol:
        return jsonify({"error": "Ticker is required."}), 400

    period = (request.args.get("period") or "1Y").upper()
    allowed_periods = {"5D", "1M", "YTD", "1Y", "3Y", "5Y", "ALL"}
    if period not in allowed_periods:
        period = "1Y"
    cef_period = "All" if period == "ALL" else period

    rows = _app._cef_daily_rows()
    row = next((r for r in rows if str(r.get("Ticker") or "").upper() == symbol), None)
    if not row:
        return jsonify({"error": f"{symbol} was not found in CEF Connect daily pricing."}), 404

    encoded_symbol = urllib.parse.quote(symbol)
    history_payload = _app._cefconnect_json(
        f"/api/v3/pricinghistory/{encoded_symbol}/{cef_period}",
        f"pricing-history:{symbol}:{period}",
    )
    data = history_payload.get("Data") if isinstance(history_payload, dict) else {}
    history = data.get("PriceHistory") if isinstance(data, dict) else []
    if not isinstance(history, list):
        history = []

    fund = _app._cef_normalize_row(row)
    return jsonify({
        "fund": fund,
        "period": period,
        "history": history,
        "period_stats": _cef_period_stats(history),
        "portfolio_characteristics": _cef_portfolio_characteristics(symbol),
        "source_url": fund["source_url"],
        "source_pricing_url": f"{_app._CEFCONNECT_BASE_URL}/closed-end-funds-daily-pricing",
        "source": "CEF Connect daily pricing data supplied by Morningstar.",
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
