"""Fundamentals tab: valuation, growth, quality and dividend facts for a short
watchlist of US-listed stocks.

Sources: Yahoo Finance always (prices, company facts, analyst estimates,
dividends and four years of statements). When the user has Tiingo enabled in
Settings, Tiingo's fundamentals (annual statements and daily market value /
enterprise value) replace Yahoo's statement figures; any Tiingo failure -
plan without fundamentals, hourly limit, unknown symbol - quietly falls back
to Yahoo. When Yahoo has no analyst estimates for a stock and the user saved
their own Alpha Vantage key, its estimates fill that gap.

Every number on the tab comes from ``compute_metrics`` on one plain record,
so the math is the same whatever the source. Records are cached in the
database and refreshed at most once a day per stock. Describes companies;
does not rate them.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta

WATCHLIST_KEY = "fundamentals_watchlist"
WATCHLIST_MAX = 30
DEFAULT_WATCHLIST = ["XOM", "NVDA", "KO", "LMT"]


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else f


def _r(v, nd=2):
    f = _num(v)
    return None if f is None else round(f, nd) + 0.0


# ── Metrics (pure) ──────────────────────────────────────────────────────────

def _cagr(first, last, years):
    if first is None or last is None or years <= 0 or first <= 0 or last <= 0:
        return None
    return ((last / first) ** (1 / years) - 1) * 100


def _ratio(a, b, pct=False):
    if a is None or b is None or b == 0:
        return None
    return a / b * (100 if pct else 1)


def dividend_summary(dividends, price, today: date | None = None):
    """dividends: [(iso_date, amount)]. Annual rate = latest payment times the
    number of payments in the last year; yearly totals for complete years."""
    today = today or date.today()
    pays = sorted((date.fromisoformat(str(d)[:10]), _num(a)) for d, a in dividends or [] if _num(a))
    if not pays:
        return dict(per_year={}, rate=None, yield_pct=None, frequency=0, last_date=None, last_amount=None, growth=None)
    year_ago = today - timedelta(days=365)
    recent = [p for p in pays if p[0] > year_ago]
    freq = len(recent)
    last_d, last_a = pays[-1]
    rate = last_a * freq if freq else None
    per_year = {}
    for d, a in pays:
        per_year[d.year] = per_year.get(d.year, 0.0) + a
    complete = sorted(y for y in per_year if y < today.year)[-5:]
    per_year = {y: round(per_year[y], 4) for y in complete}
    growth = None
    if len(complete) >= 2:
        growth = _cagr(per_year[complete[0]], per_year[complete[-1]], complete[-1] - complete[0])
    return dict(per_year=per_year, rate=rate, yield_pct=_ratio(rate, price, pct=True), frequency=freq,
                last_date=last_d.isoformat(), last_amount=last_a, growth=growth)


def compute_metrics(rec: dict, today: date | None = None) -> dict:
    """Every figure the tab shows, from one normalized record."""
    price = _num(rec.get("price"))
    mcap = _num(rec.get("market_cap"))
    annual = sorted(rec.get("annual") or [], key=lambda a: a["year"])
    last = annual[-1] if annual else {}
    first = annual[0] if annual else {}
    span = (last.get("year", 0) - first.get("year", 0)) if annual else 0
    eps_ttm = _num(rec.get("eps_ttm")) or _num(last.get("eps"))
    est = sorted([e for e in rec.get("estimates") or [] if e.get("year") and e["year"] > last.get("year", 0)],
                 key=lambda e: e["year"])
    next_est = est[0] if est else None
    revenue, ni, fcf = (_num(last.get(k)) for k in ("revenue", "net_income", "fcf"))
    ebitda = _num(last.get("ebitda"))
    debt, cash = _num(last.get("debt")), _num(last.get("cash"))
    net_debt = (debt - cash) if debt is not None and cash is not None else None
    ev = _num(rec.get("enterprise_value")) or ((mcap + net_debt) if mcap is not None and net_debt is not None else None)
    div_paid = _num(last.get("dividends_paid"))
    div_paid = abs(div_paid) if div_paid is not None else None
    eps_growth_est = _ratio((_num(next_est.get("eps")) - eps_ttm) if next_est and eps_ttm and _num(next_est.get("eps")) is not None else None,
                            eps_ttm if eps_ttm and eps_ttm > 0 else None, pct=True)  # growth from a loss is meaningless
    fwd_pe = _ratio(price, _num(next_est.get("eps"))) if next_est else None
    if fwd_pe is not None and fwd_pe <= 0:
        fwd_pe = None
    pe = _ratio(price, eps_ttm) if eps_ttm and eps_ttm > 0 else None
    peg = (fwd_pe / eps_growth_est) if fwd_pe and eps_growth_est and eps_growth_est > 0 else None
    div = dividend_summary(rec.get("dividends"), price, today)
    lo, hi = _num(rec.get("low52")), _num(rec.get("high52"))
    rng = ((price - lo) / (hi - lo) * 100) if price is not None and lo is not None and hi and hi > lo else None
    rev_prev = _num(annual[-2].get("revenue")) if len(annual) >= 2 else None
    return dict(
        symbol=rec.get("symbol"), name=rec.get("name"), sector=rec.get("sector"), industry=rec.get("industry"),
        is_fund=bool(rec.get("is_fund")), source=rec.get("source"), fetched_on=rec.get("fetched_on"),
        price=_r(price), market_cap=_r(mcap, 0), beta=_r(rec.get("beta")),
        pe=_r(pe, 1), fwd_pe=_r(fwd_pe, 1), fwd_year=next_est["year"] if next_est else None,
        eps_est=_r(next_est.get("eps")) if next_est else None, eps_growth_est=_r(eps_growth_est, 0), peg=_r(peg, 2),
        ev_ebitda=_r(_ratio(ev, ebitda) if ebitda and ebitda > 0 else None, 1),
        ev_fcf=_r(_ratio(ev, fcf) if fcf and fcf > 0 else None, 1),
        fcf_yield=_r(_ratio(fcf, mcap, pct=True), 1),
        rev_last_year=_r(_ratio(revenue - rev_prev, rev_prev, pct=True) if revenue is not None and rev_prev else None, 1),
        rev_growth=_r(_cagr(_num(first.get("revenue")), revenue, span), 1),
        eps_growth=_r(_cagr(_num(first.get("eps")), _num(last.get("eps")), span), 1),
        growth_years=span,
        net_margin=_r(_ratio(ni, revenue, pct=True), 1), fcf_margin=_r(_ratio(fcf, revenue, pct=True), 1),
        net_debt_ebitda=_r(_ratio(net_debt, ebitda) if ebitda and ebitda > 0 else None, 1),
        div_yield=_r(div["yield_pct"], 2), div_rate=_r(div["rate"], 2), div_frequency=div["frequency"],
        div_last_date=div["last_date"], div_last_amount=_r(div["last_amount"], 2),
        payout=_r(_ratio(div_paid, ni, pct=True) if ni and ni > 0 else None, 0),
        payout_fcf=_r(_ratio(div_paid, fcf, pct=True) if fcf and fcf > 0 else None, 0),
        div_growth=_r(div["growth"], 1), div_years=(max(div["per_year"]) - min(div["per_year"])) if len(div["per_year"]) >= 2 else 0,
        low52=_r(lo), high52=_r(hi), range_pos=_r(rng, 0),
        bars=dict(
            years=[a["year"] for a in annual],
            revenue=[_r(_num(a.get("revenue")) / 1e9 if _num(a.get("revenue")) is not None else None, 1) for a in annual],
            eps=[_r(a.get("eps")) for a in annual],
            dividends=dict(years=list(div["per_year"].keys()), values=[_r(v) for v in div["per_year"].values()]),
        ),
        estimates=[dict(year=e["year"], eps=_r(e.get("eps")), revenue=_r(_num(e.get("revenue")) / 1e9 if _num(e.get("revenue")) else None, 1),
                        analysts=e.get("analysts")) for e in est[:3]],
        estimates_source=(rec.get("estimates_source") or "Yahoo") if est else None,
    )


# ── Tiingo loader (when enabled) ────────────────────────────────────────────

TIINGO_CODES = {
    "revenue": ("incomeStatement", ("revenue",)),
    "net_income": ("incomeStatement", ("netinc", "netIncComStock")),
    "eps": ("incomeStatement", ("epsDil", "eps")),
    "ebitda": ("incomeStatement", ("ebitda",)),
    "fcf": ("cashFlow", ("freeCashFlow",)),
    "dividends_paid": ("cashFlow", ("payDiv",)),
    "debt": ("balanceSheet", ("debt", "totalDebt")),
    "cash": ("balanceSheet", ("cashAndEq",)),
}


def parse_tiingo_statements(rows) -> list[dict]:
    """Tiingo /fundamentals/<t>/statements -> annual rows (quarter 0)."""
    out = {}
    for r in rows or []:
        if r.get("quarter") not in (0, "0"):
            continue
        try:
            year = int(r.get("year"))
        except (TypeError, ValueError):
            continue
        data = r.get("statementData") or {}
        codes = {sec: {i.get("dataCode"): _num(i.get("value")) for i in data.get(sec) or []} for sec in data}
        row = dict(year=year)
        for field, (sec, names) in TIINGO_CODES.items():
            row[field] = next((codes.get(sec, {}).get(n) for n in names if codes.get(sec, {}).get(n) is not None), None)
        if row["revenue"] is not None:
            out[year] = row
    return [out[y] for y in sorted(out)][-5:]


def from_tiingo(symbol: str) -> dict | None:
    """Annual statements plus the latest market value / enterprise value.
    Raises on any Tiingo problem so the caller can fall back to Yahoo."""
    import market_data_provider as mdp

    token = mdp.provider_config(include_token=True).get("token")
    tsym = mdp.tiingo_symbol(symbol)
    if not token or not tsym:
        return None
    start = (date.today() - timedelta(days=6 * 366)).isoformat()
    stmts = mdp._request_json(f"/tiingo/fundamentals/{tsym}/statements", token=token, params={"startDate": start})
    annual = parse_tiingo_statements(stmts if isinstance(stmts, list) else [])
    if not annual:
        raise ValueError("Tiingo returned no annual statements")
    out = dict(annual=annual)
    daily = mdp._request_json(f"/tiingo/fundamentals/{tsym}/daily", token=token,
                              params={"startDate": (date.today() - timedelta(days=10)).isoformat()})
    if isinstance(daily, list) and daily:
        last = daily[-1]
        out.update(market_cap=_num(last.get("marketCap")), enterprise_value=_num(last.get("enterpriseVal")))
    return out


# ── Yahoo loader (no key needed) ────────────────────────────────────────────

def _row(frame, *names):
    if frame is None or getattr(frame, "empty", True):
        return {}
    for n in names:
        if n in frame.index:
            return {c.year: _num(v) for c, v in frame.loc[n].items()}
    return {}


def _ebitda(inc):
    """Yahoo's EBITDA, or EBIT plus depreciation now that the row is often
    missing. Its normalized figure leaves out one-off items, so it comes last."""
    reported, normalized = _row(inc, "EBITDA"), _row(inc, "Normalized EBITDA")
    ebit, depreciation = _row(inc, "EBIT"), _row(inc, "Reconciled Depreciation")
    out = {}
    for y in {*reported, *normalized, *ebit}:
        built = ebit[y] + depreciation[y] if ebit.get(y) is not None and depreciation.get(y) is not None else None
        out[y] = next((v for v in (reported.get(y), built, normalized.get(y)) if v is not None), None)
    return out


def from_yahoo(symbol: str) -> dict:
    import yfinance as yf

    tk = yf.Ticker(symbol)
    info = tk.info or {}
    if not info.get("symbol") and not info.get("shortName"):
        raise ValueError(f"{symbol} was not found.")
    rec = dict(symbol=symbol, name=info.get("longName") or info.get("shortName"), sector=info.get("sector"),
               industry=info.get("industry"), price=info.get("currentPrice") or info.get("regularMarketPrice"),
               market_cap=info.get("marketCap"), beta=info.get("beta"), enterprise_value=info.get("enterpriseValue"),
               eps_ttm=info.get("trailingEps"), low52=info.get("fiftyTwoWeekLow"), high52=info.get("fiftyTwoWeekHigh"),
               is_fund=info.get("quoteType") in ("ETF", "MUTUALFUND"), source="Yahoo", annual=[], estimates=[], dividends=[])
    if rec["is_fund"]:
        return rec
    inc, bal, cfs = tk.income_stmt, tk.balance_sheet, tk.cashflow
    # Yahoo no longer always sends "Total Revenue" (seen missing in December 2026). Without a revenue
    # row every year below is skipped, so use the one it still sends.
    rev = _row(inc, "Total Revenue", "Operating Revenue")
    ni = _row(inc, "Net Income Common Stockholders", "Net Income")
    eps = _row(inc, "Diluted EPS", "Basic EPS")
    shares = _row(inc, "Diluted Average Shares", "Basic Average Shares")
    year_end_shares = _row(bal, "Ordinary Shares Number", "Share Issued")
    now_shares = _num(info.get("sharesOutstanding"))
    # Yahoo sometimes leaves per-share EPS blank; work it out from net income
    # and the best share count available (average, year-end, then today's).
    for y, v in ni.items():
        if eps.get(y) is None and v is not None:
            n = shares.get(y) or year_end_shares.get(y) or now_shares
            if n:
                eps[y] = v / n
    ebitda = _ebitda(inc)
    fcf = _row(cfs, "Free Cash Flow")
    divp = _row(cfs, "Cash Dividends Paid", "Common Stock Dividend Paid")
    debt = _row(bal, "Total Debt")
    cash = _row(bal, "Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments")
    for y in sorted(rev):
        if rev.get(y) is None:
            continue
        rec["annual"].append(dict(year=y, revenue=rev.get(y), net_income=ni.get(y), eps=eps.get(y), ebitda=ebitda.get(y),
                                  fcf=fcf.get(y), dividends_paid=divp.get(y), debt=debt.get(y), cash=cash.get(y)))
    last_year = rec["annual"][-1]["year"] if rec["annual"] else date.today().year - 1
    try:
        ee, re_ = tk.earnings_estimate, tk.revenue_estimate
        for i, period in enumerate(("0y", "+1y")):
            if ee is not None and period in ee.index:
                rec["estimates"].append(dict(year=last_year + 1 + i, eps=_num(ee.loc[period, "avg"]),
                                             revenue=_num(re_.loc[period, "avg"]) if re_ is not None and period in re_.index else None,
                                             analysts=_num(ee.loc[period, "numberOfAnalysts"])))
    except Exception:
        pass
    divs = tk.dividends
    if divs is not None and len(divs):
        cut = (datetime.now() - timedelta(days=7 * 365)).date()
        rec["dividends"] = [(d.date().isoformat(), float(v)) for d, v in divs.items() if d.date() >= cut]
    return rec


# ── Database: watchlist and daily cache ─────────────────────────────────────────────────────────────────

def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS fundamentals_cache (
        symbol TEXT PRIMARY KEY, source TEXT, fetched_on DATE NOT NULL, data TEXT NOT NULL)""")


def get_setting(conn, key):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_setting(conn, key, value):
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))


def watchlist(conn):
    raw = get_setting(conn, WATCHLIST_KEY)
    try:
        syms = json.loads(raw) if raw else list(DEFAULT_WATCHLIST)
    except ValueError:
        syms = list(DEFAULT_WATCHLIST)
    return [s for s in syms if isinstance(s, str)][:WATCHLIST_MAX]


def save_watchlist(conn, syms):
    set_setting(conn, WATCHLIST_KEY, json.dumps(list(dict.fromkeys(syms))[:WATCHLIST_MAX]))


def cached(conn, symbol):
    ensure_tables(conn)
    row = conn.execute("SELECT source, fetched_on, data FROM fundamentals_cache WHERE symbol = ?", (symbol,)).fetchone()
    if not row:
        return None
    rec = json.loads(row[2])
    rec.update(source=row[0], fetched_on=row[1])
    return rec


def save_cache(conn, rec):
    ensure_tables(conn)
    conn.execute("INSERT OR REPLACE INTO fundamentals_cache (symbol, source, fetched_on, data) VALUES (?, ?, ?, ?)",
                 (rec["symbol"], rec.get("source"), rec["fetched_on"], json.dumps(rec)))


def fill_estimates(rec, old, today):
    """Ask Alpha Vantage for estimates Yahoo did not have. Returns a note or None.

    The free plan allows few requests a day, so one answer per stock (even "no
    estimates") serves every refresh that day."""
    if rec.get("is_fund") or any(_num(e.get("eps")) is not None for e in rec.get("estimates") or []):
        return None
    import alpha_vantage as av

    symbol = rec.get("symbol")
    try:
        if not av.active_key():
            return None
        if old and old.get("estimates_checked") == today.isoformat():
            rows = old["estimates"] if old.get("estimates_source") == "Alpha Vantage" else []
        else:
            years = [a["year"] for a in rec.get("annual") or []]
            rows = av.annual_estimates(symbol, after_year=max(years) if years else None)
    except av.AlphaVantageError as exc:
        return f"No analyst estimates for {symbol}: Yahoo had none. {exc}"
    except Exception:
        return f"No analyst estimates for {symbol}: Yahoo had none and Alpha Vantage could not be used."
    rec["estimates_checked"] = today.isoformat()
    if rows:
        rec.update(estimates=rows, estimates_source="Alpha Vantage")
    return None


def load_record(conn, symbol, *, force=False, today=None, tiingo=None):
    """Cached record if fetched today, otherwise Yahoo overlaid with Tiingo's
    statements when Tiingo is enabled, cached for the day. A failed fetch
    falls back to the last cached copy."""
    today = today or date.today()
    old = cached(conn, symbol)
    if old and not force and old.get("fetched_on") == today.isoformat():
        return old, None
    if tiingo is None:
        try:
            import market_data_provider as mdp
            tiingo = mdp.tiingo_enabled()
        except Exception:
            tiingo = False
    note = None
    try:
        rec = from_yahoo(symbol)
    except Exception as exc:
        return old, f"Could not refresh {symbol}: {exc}"
    # Before Tiingo's statements: both sources label fiscal years as Yahoo does.
    estimate_note = fill_estimates(rec, old, today)
    if tiingo and not rec.get("is_fund"):
        try:
            t = from_tiingo(symbol)
            if t:
                rec["annual"] = t["annual"]
                for k in ("market_cap", "enterprise_value"):
                    if t.get(k):
                        rec[k] = t[k]
                rec["source"] = "Tiingo + Yahoo"
        except Exception as exc:
            note = f"Tiingo fundamentals unavailable for {symbol} ({str(exc)[:80]}) - Yahoo used"
    rec["fetched_on"] = today.isoformat()
    save_cache(conn, rec)
    return rec, " ".join(n for n in (note, estimate_note) if n) or None
