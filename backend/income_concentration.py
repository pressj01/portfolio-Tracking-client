"""Where the portfolio's income comes from, holding by holding.

Income Concentration on the Diversification screen groups each holding's
expected annual income several ways. This module supplies what only the
backend knows: income, value and payment frequency per ticker for the selected
portfolio, the fund's issuer, and how the position splits across sectors (the
same split Sector Exposure applies to value, applied here to income). The page
adds underlying index, strategy and option selling from the NAV assessment.

Read-only: issuer names are matched in memory, never written back.
"""

import re

from flask import jsonify

import sector_exposure
from config import get_connection
from diversification import _ensure_bootstrapped, _scope_profile_ids

# A security that is its own issuer: an operating company, a REIT or a BDC.
_COMPANY_WORDS = re.compile(r"\b(INC|CORP|CORPORATION|CO|COMPANY|REIT|LTD|PLC|HOLDINGS|GROUP)\b", re.I)
_FUND_WORDS = re.compile(r"\b(ETF|FUND|FUNDS|TRUST|PORTFOLIO|SHARES|INCOME STRATEGY)\b", re.I)


def _positions(conn, profile_ids):
    """Income, value, frequency and name per ticker, summed across accounts."""
    sql = (
        "SELECT UPPER(TRIM(ticker)), SUM(COALESCE(current_value, 0)), "
        "SUM(COALESCE(estim_payment_per_year, 0)), "
        "GROUP_CONCAT(DISTINCT NULLIF(TRIM(div_frequency), '')), MAX(description) "
        "FROM all_account_info WHERE COALESCE(quantity, 0) > 1e-9 AND TRIM(COALESCE(ticker, '')) <> '' "
    )
    args = []
    if profile_ids:
        sql += f"AND profile_id IN ({','.join('?' * len(profile_ids))}) "
        args.extend(profile_ids)
    sql += "GROUP BY UPPER(TRIM(ticker))"
    rows = []
    for ticker, value, income, freqs, description in conn.execute(sql, args).fetchall():
        codes = sorted({c.strip().upper() for c in (freqs or "").split(",") if c.strip()})
        rows.append({
            "ticker": ticker,
            "description": (description or "").strip(),
            "value": round(float(value or 0), 2),
            "income": round(float(income or 0), 2),
            # Accounts can disagree; the page shows "Mixed" rather than pick one.
            "frequency": codes[0] if len(codes) == 1 else ("MIXED" if codes else None),
        })
    return rows


# Generic words that are not an issuer, skipped when a fund's issuer has to be
# read from its own name.
_GENERIC = {"ETF", "FUND", "FUNDS", "INCOME", "PREMIUM", "ENHANCED", "HIGH", "THE", "TRUST", "TR",
            "SHARES", "EQUITY", "OPTION", "STRATEGY", "DIVIDEND", "CREDIT", "OPPORTUNITIES"}
# Live family lookups per request: a newly held fund is looked up once and the
# answer kept, so a large portfolio cannot stall the page.
LIVE_LOOKUP_LIMIT = 10


def _family_from_payload(payload):
    match = re.search(r'"fundFamily"\s*:\s*"([^"]+)"', payload or "")
    return match.group(1).strip() if match else None


def _cached_families(conn, tickers):
    """Yahoo's fund family for each ticker, from answers the app already saved."""
    marks = ",".join("?" * len(tickers))
    out = {}
    try:
        for ticker, payload in conn.execute(
                f"""SELECT UPPER(ticker), payload FROM market_data_cache
                    WHERE UPPER(ticker) IN ({marks}) AND payload LIKE '%fundFamily%'""", tickers):
            family = _family_from_payload(payload)
            if family:
                out.setdefault(ticker, family)
    except Exception:
        pass
    return out


def _live_family(ticker):
    """Look a fund family up and keep the answer, as Diversification does."""
    try:
        import market_data_provider as market_data
        import yahoo_gateway
        info, _meta = yahoo_gateway.fetch(
            "fund_family_info", ticker, lambda: market_data.ticker(ticker).info or {})
        family = str((info or {}).get("fundFamily") or "").strip()
        return family or None
    except Exception:
        return None


def _name_issuer(name):
    """Last resort: the leading word(s) of the fund's own name."""
    words = []
    for word in re.findall(r"[A-Za-z0-9&'.-]+", name or ""):
        if word.upper() in _GENERIC:
            break
        words.append(word)
        if len(words) == 2:
            break
    return " ".join(words) or None


def _issuers(conn, rows):
    """Issuer per ticker, as (label, source).

    Order: the recorded issuer; the company itself for a stock, REIT or BDC; the
    app's issuer name patterns on the fund name; Yahoo's fund family (saved, or
    looked up live once and saved); the provider lists; and last the fund's own
    name. Every fund ends with an issuer; the source says how sure it is.
    """
    tickers = [r["ticker"] for r in rows]
    if not tickers:
        return {}
    marks = ",".join("?" * len(tickers))
    mapped = dict(conn.execute(
        f"""SELECT UPPER(m.fund_ticker), i.label FROM fund_issuer_map m
            JOIN fund_issuers i ON i.issuer_key = m.issuer_key
            WHERE UPPER(m.fund_ticker) IN ({marks})""", tickers))
    patterns = conn.execute(
        "SELECT label, match_pattern FROM fund_issuers "
        "WHERE match_pattern IS NOT NULL AND match_pattern != ''").fetchall()
    providers = {}
    try:
        for sym, provider in conn.execute(
                f"""SELECT UPPER(f.symbol), p.provider FROM etf_provider_funds f
                    JOIN etf_providers p ON p.id = f.provider_id
                    WHERE UPPER(f.symbol) IN ({marks})""", tickers):
            providers.setdefault(sym, provider)
    except Exception:
        pass
    status = dict(conn.execute(
        f"SELECT UPPER(fund_ticker), status FROM fund_holdings_meta WHERE UPPER(fund_ticker) IN ({marks})",
        tickers))
    families = _cached_families(conn, tickers)

    def known(text):
        """An issuer label from the app's patterns, or None."""
        low = (text or "").lower()
        return next((label for label, pattern in patterns
                     if any(tok.strip() and tok.strip().lower() in low for tok in pattern.split("|"))), None)

    out = {}
    live = 0
    for row in rows:
        ticker, name = row["ticker"], row["description"]
        if ticker in mapped:
            out[ticker] = (mapped[ticker], "recorded")
            continue
        if status.get(ticker) == "self" or (
                status.get(ticker) is None and ticker not in families
                and _COMPANY_WORDS.search(name) and not _FUND_WORDS.search(name)):
            out[ticker] = (f"{name or ticker} (company)", "company")
            continue
        hit = known(name)
        if hit:
            out[ticker] = (hit, "name")
            continue
        family = families.get(ticker)
        if not family and live < LIVE_LOOKUP_LIMIT and ticker not in providers:
            live += 1
            family = _live_family(ticker)
        if family:
            out[ticker] = (known(family) or family, "fund family")
        elif ticker in providers:
            out[ticker] = (known(providers[ticker]) or providers[ticker], "provider list")
        else:
            guess = _name_issuer(name)
            out[ticker] = (f"{guess} (from the fund name)" if guess else f"{ticker} (issuer unknown)", "fund name")
    return out


def _sector_splits(conn, profile_ids):
    """{ticker: {bucket: fraction of the position}} from Sector Exposure."""
    try:
        exposure = sector_exposure.build_sector_exposure(conn, profile_ids, "economic")
    except Exception:
        return {}, True
    values = {p["ticker"]: p["value"] for p in exposure.get("positions", [])}
    splits = {}
    for bucket in exposure.get("sectors", []) + exposure.get("other", []):
        for c in bucket.get("contributors", []):
            total = values.get(c["ticker"])
            if total:
                splits.setdefault(c["ticker"], {})[bucket["name"]] = c["value"] / total
    return splits, bool(exposure.get("cache_empty"))


def build_income_concentration(conn, profile_ids, planning=None):
    """``planning`` (routes.dividend_calendar.planning_income_for_view) replaces
    each fund's stored estimate with the income every other screen shows."""
    rows = _positions(conn, profile_ids)
    if planning:
        for row in rows:
            row["trailing_income"] = row["income"]
            if row["ticker"] in planning["by_ticker"]:
                row["income"] = round(float(planning["by_ticker"][row["ticker"]]), 2)
    issuers = _issuers(conn, rows)
    splits, sector_cache_empty = _sector_splits(conn, profile_ids)
    for row in rows:
        row["issuer"], row["issuer_source"] = issuers.get(row["ticker"], (None, None))
        row["sectors"] = {k: round(v, 6) for k, v in splits.get(row["ticker"], {}).items()}
    rows.sort(key=lambda r: (-r["income"], r["ticker"]))
    return {
        "positions": rows,
        "annual_income": round(sum(r["income"] for r in rows), 2),
        "total_value": round(sum(r["value"] for r in rows), 2),
        "sector_cache_empty": sector_cache_empty,
        "income_basis": "calendar" if planning else "stored",
    }


def register_routes(app):
    @app.route("/api/income-concentration", methods=["GET"])
    def api_income_concentration():
        from routes import dividend_calendar
        scope = _scope_profile_ids()
        is_aggregate, view_ids = dividend_calendar._app.get_profile_filter()
        conn = get_connection()
        try:
            _ensure_bootstrapped(conn)
            planning = dividend_calendar.planning_income_for_view(conn, is_aggregate, view_ids)
            return jsonify(build_income_concentration(conn, scope, planning))
        finally:
            conn.close()
