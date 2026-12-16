"""Macro History: the long view of rates, credit, inflation, the economy,
liquidity and financial conditions, from FRED (St. Louis Fed).

Each series is cached for hours. The page loads each section when it opens.

Charts are monthly averages with the latest reading as the last point. Each
series also carries its range, the change over the past year and its 10, 20
and 50-year averages (left out when the history is shorter than that).

The assembly functions are pure so they can be tested without the network.
"""
from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

import requests
from flask import jsonify, request

import fred_provider
import macro_economy as economy

# kind: "pct" is a rate in percent (changes read in percentage points);
# "index" a plain number; "usd_bn" dollars in billions. ``to_bn`` converts the
# FRED units to billions. transform "yoy" turns a price index into its
# year-over-year percent change.
SECTIONS = [
    ("rates", "Rates", [
        dict(id="DFF", name="Fed funds rate", kind="pct",
             about="The overnight rate banks charge each other, set by the Federal Reserve. Raising it cools "
                   "borrowing and spending; cutting it does the reverse. Savings, money-market and credit-card "
                   "rates follow it."),
        dict(id="DGS3MO", name="3-month Treasury", kind="pct",
             about="The yield on a 3-month Treasury bill: roughly what cash earns, and where the market expects "
                   "the Fed funds rate to sit over the next few months."),
        dict(id="DGS2", name="2-year Treasury", kind="pct",
             about="The yield on a 2-year Treasury note. It moves mostly on where markets think the Fed will take "
                   "rates over the next two years."),
        dict(id="DGS10", name="10-year Treasury", kind="pct",
             about="The benchmark long-term rate. It reflects expected growth, inflation and Fed policy over a "
                   "decade, and sets the tone for mortgage rates and stock valuations."),
        dict(id="DGS30", name="30-year Treasury", kind="pct",
             about="The yield on the 30-year Treasury bond, driven by long-run inflation expectations and the "
                   "extra return investors want for lending that long."),
        dict(id="T10Y2Y", name="10-yr minus 2-yr spread", kind="pct",
             about="The yield curve: the 10-year yield minus the 2-year. Usually positive. Below zero (inverted) "
                   "means bond investors expect rate cuts ahead, and inversions have come before every US "
                   "recession since the 1970s."),
        dict(id="MORTGAGE30US", name="30-year mortgage", kind="pct",
             about="The average 30-year fixed mortgage rate from Freddie Mac's weekly survey. It tracks the "
                   "10-year Treasury plus a spread, and drives home sales and refinancing."),
        dict(id="T10Y3M", name="10-yr minus 3-month spread", kind="pct",
             about="The 10-year yield minus the 3-month yield, the version of the yield curve the Fed's own "
                   "research finds best at predicting recessions, usually 6 to 18 months ahead."),
    ]),
    ("credit", "Credit", [
        dict(id="BAMLH0A0HYM2", name="High-yield bond spread", kind="pct",
             about="The extra yield junk bonds pay over Treasuries. It widens when investors fear defaults and "
                   "narrows when they are relaxed. FRED publishes only the last few years of this series."),
        dict(id="BAMLC0A0CM", name="Investment-grade spread", kind="pct",
             about="The extra yield high-quality corporate bonds pay over Treasuries: a calmer read on credit "
                   "stress than the high-yield spread. FRED publishes only the last few years of this series."),
    ]),
    ("inflation", "Inflation", [
        dict(id="T10YIE", name="10-yr inflation expectation", kind="pct",
             about="The 10-year breakeven rate: the regular 10-year yield minus the inflation-protected (TIPS) "
                   "yield. It is the average inflation bond investors expect over the next decade."),
        dict(id="CPIAUCSL", name="CPI inflation (year over year)", kind="pct", transform="yoy",
             about="Consumer Price Index inflation: what a typical basket of goods and services costs compared "
                   "with a year earlier. The headline number, including food and energy."),
        dict(id="PCEPILFE", name="Core PCE inflation (year over year)", kind="pct", transform="yoy",
             about="Price growth in personal spending, leaving out food and energy, compared with a year earlier. "
                   "This is the measure the Fed targets at 2%."),
    ]),
    ("economy", "Economy", [
        dict(id="UNRATE", name="Unemployment rate", kind="pct",
             about="The share of the labor force looking for work without a job. A rise of half a point or more "
                   "from its recent low has historically signaled a recession."),
        dict(id="INDPRO", name="Industrial production", kind="index",
             about="Output of US factories, mines and utilities as an index (2017 = 100); one of the measures "
                   "used to date recessions."),
    ]),
    ("liquidity", "Liquidity", [
        dict(id="WALCL", name="Fed balance sheet", kind="usd_bn", to_bn=0.001,
             about="Everything the Federal Reserve owns, mostly Treasuries and mortgage bonds. Growing it "
                   "(quantitative easing) adds money to the financial system; shrinking it drains money."),
        dict(id="M2SL", name="M2 money supply", kind="usd_bn",
             about="Cash, checking and savings deposits and money-market funds held by the public. Fast growth "
                   "can fuel inflation and asset prices."),
        dict(id="WTREGEN", name="Treasury General Account (TGA)", kind="usd_bn", to_bn=0.001,
             about="The government's checking account at the Fed. When it fills up (after tax day or big debt "
                   "sales) it pulls cash out of the banking system; when it is spent down, cash flows back."),
        dict(id="RRPONTSYD", name="Fed overnight reverse repo", kind="usd_bn",
             about="Cash that money-market funds park overnight at the Fed. When it falls, that money is moving "
                   "into Treasury bills and the wider financial system."),
    ]),
    ("conditions", "Financial conditions", [
        dict(id="STLFSI4", name="St. Louis Fed Financial Stress Index", kind="index",
             about="Eighteen weekly market measures (rates, spreads, volatility) combined into one number. Zero is "
                   "normal; above zero means more stress than usual, below zero calmer."),
        dict(id="NFCI", name="Chicago Fed financial conditions (NFCI)", kind="index",
             about="105 measures of risk, credit and leverage in one index. Zero is average; positive means "
                   "tighter-than-average conditions (harder to borrow), negative means looser."),
    ]),
]

SECTION_IDS = [key for key, _, _ in SECTIONS]
DEFAULT_SECTION = "rates"
AVERAGE_YEARS = (10, 20, 50)
# How far short of N years a history may start and still get an N-year average.
_AVERAGE_SLACK_DAYS = 45


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _years_back(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def monthly_averages(points):
    """``[(first-of-month date, average), ...]`` from ``[(date, value), ...]``."""
    sums = {}
    for day, value in points:
        month = date(day.year, day.month, 1)
        total, count = sums.get(month, (0.0, 0))
        sums[month] = (total + value, count + 1)
    return [(month, total / count) for month, (total, count) in sorted(sums.items())]


def year_over_year(monthly):
    """Percent change from the same month a year earlier, for a monthly index."""
    by_month = dict(monthly)
    out = []
    for month, value in monthly:
        then = by_month.get(date(month.year - 1, month.month, 1))
        if then:
            out.append((month, (value / then - 1) * 100))
    return out


def value_on_or_before(points, day: date):
    """The last value dated on or before ``day``, or None."""
    found = None
    for when, value in points:
        if when > day:
            break
        found = value
    return found


def build_series(meta, observations):
    """One chart card's data from FRED ``observations`` (``[(date, value), ...]`` in time order)."""
    scale = meta.get("to_bn", 1.0)
    raw = [(day, value * scale) for day, value in observations if value is not None]
    base = dict(id=meta["id"], name=meta["name"], kind=meta["kind"], about=meta["about"],
                frequency_note="year over year" if meta.get("transform") == "yoy" else None)
    if meta.get("transform") == "yoy":
        raw = year_over_year(monthly_averages(raw))
    if not raw:
        return dict(base, points=[], latest=None)

    latest_day, latest = raw[-1]
    first_day = raw[0][0]
    months = monthly_averages(raw)
    # Monthly averages, with the latest reading standing in for its (partial) month.
    points = [(month, value) for month, value in months if month < date(latest_day.year, latest_day.month, 1)]
    points.append((latest_day, latest))

    averages = {}
    for years in AVERAGE_YEARS:
        start = _years_back(latest_day, years)
        if first_day > start + timedelta(days=_AVERAGE_SLACK_DAYS):
            averages[str(years)] = None
            continue
        window = [value for month, value in months if month >= date(start.year, start.month, 1)]
        averages[str(years)] = round(sum(window) / len(window), 4) if window else None

    year_ago = value_on_or_before(raw, _years_back(latest_day, 1))
    values = [value for _, value in raw]
    return dict(
        base,
        latest=round(latest, 4),
        latest_date=latest_day.isoformat(),
        first_date=first_day.isoformat(),
        low=round(min(values), 4),
        high=round(max(values), 4),
        change_1y=round(latest - year_ago, 4) if year_ago is not None else None,
        averages=averages,
        points=[[day.isoformat(), round(value, 4)] for day, value in points],
    )


def section_meta(section_id):
    return next(((key, label, series) for key, label, series in SECTIONS if key == section_id), None)


# ── FRED download and cache ──────────────────────────────────────────────────

FRED_OBSERVATIONS_URL = f"{fred_provider.FRED_API_BASE}/series/observations"
CACHE_TTL_SEC = 12 * 3600
_cache = {}  # series id -> (observations, updated date, fetched_at, key hash)
_failed = {}  # series id -> key hash of the most recent failed fetch
_cache_lock = threading.Lock()


def _download(series_id, api_key):
    response = requests.get(FRED_OBSERVATIONS_URL, params={
        "series_id": series_id, "api_key": api_key, "file_type": "json",
        "observation_start": "1900-01-01", "sort_order": "asc",
    }, timeout=30)
    response.raise_for_status()
    out = []
    for row in response.json().get("observations", []):
        value = _num(row.get("value"))
        if value is None:
            continue
        out.append((date.fromisoformat(row["date"]), value))
    return out


def _updated_date(series_id, api_key):
    try:
        response = requests.get(f"{fred_provider.FRED_API_BASE}/series", params={
            "series_id": series_id, "api_key": api_key, "file_type": "json",
        }, timeout=5)
        response.raise_for_status()
        stamp = response.json()["seriess"][0]["last_updated"]
        return date.fromisoformat(stamp[:10]).isoformat()
    except (requests.RequestException, ValueError, TypeError, KeyError, IndexError):
        return None


def _observations(series_id, api_key, key_hash, force):
    with _cache_lock:
        cached = _cache.get(series_id)
        failed = _failed.get(series_id) == key_hash
    if cached and cached[3] != key_hash:
        cached = None
    ttl = 3600 if series_id == economy.GDP_NOW else CACHE_TTL_SEC
    if cached and not force and time.time() - cached[2] < ttl:
        return cached[0], cached[1], failed
    try:
        points = (economy.download_other_cpi() if series_id == economy.OTHER_CPI
                  else _download(series_id, api_key))
        if not points:
            raise ValueError("No observations")
    except Exception:
        with _cache_lock:
            _failed[series_id] = key_hash
        if cached:
            return cached[0], cached[1], True
        raise
    updated = _updated_date(series_id, api_key) if series_id in economy.UPDATE_DATES else None
    with _cache_lock:
        _cache[series_id] = (points, updated, time.time(), key_hash)
        _failed.pop(series_id, None)
    return points, updated, False


def _series_payload(meta, api_key, key_hash, force=False):
    """Load a standard history card for Macro Pulse using the shared cache."""
    try:
        points, _, stale = _observations(meta["id"], api_key, key_hash, force)
    except Exception as exc:
        return None, f"{meta['name']}: {exc.__class__.__name__}"
    return dict(build_series(meta, points), stale=stale), None


def load_section(section_id, *, force=False):
    found = section_meta(section_id) or section_meta(DEFAULT_SECTION)
    key, label, metas = found
    sections = [dict(id=k, label=lbl, count=len(s) + len(economy.SECTION_CHARTS.get(k, ())))
                for k, lbl, s in SECTIONS]
    api_key = fred_provider.active_key()
    if not api_key:
        return dict(section=key, label=label, sections=sections, series=[], errors=[], fred_key_required=True)
    key_hash = fred_provider.token_hash(api_key)
    chart_ids = economy.SECTION_CHARTS.get(key, ())
    standard = {meta["id"]: meta for meta in metas}
    sources = list(dict.fromkeys([*standard, *(s for chart in chart_ids for s in economy.CHART_SERIES[chart])]))
    if chart_ids:
        sources.append(economy.RECESSIONS)

    def fetch(sid):
        try:
            return sid, _observations(sid, api_key, key_hash, force), None
        except Exception as exc:
            name = standard[sid]["name"] if sid in standard else sid
            return sid, None, f"{name}: {exc.__class__.__name__}"

    with ThreadPoolExecutor(max_workers=min(6, len(sources))) as pool:
        results = list(pool.map(fetch, sources))
    values = {sid: value for sid, value, _ in results if value is not None}
    cards = []
    for sid, meta in standard.items():
        if sid in values:
            points, _, stale = values[sid]
            cards.append(dict(build_series(meta, points), stale=stale))
    return dict(
        section=key, label=label, sections=sections, fred_key_required=False,
        series=cards,
        comparisons={
            chart: [economy.comparison_series(sid, *values[sid]) for sid in economy.CHART_SERIES[chart] if sid in values]
            for chart in chart_ids
        },
        recessions=economy.recession_bands(values.get(economy.RECESSIONS, ([],))[0]),
        errors=[error for _, _, error in results if error],
    )


def health_rows(today, key_hash, pulse_cache):
    """Report the local cache state without fetching upstream data."""
    from data_health import source_row

    with _cache_lock:
        cache = {sid: (entry[0][-1][0], datetime.fromtimestamp(entry[2]))
                 for sid, entry in _cache.items() if entry[3] == key_hash}
        failed = {sid for sid, token in _failed.items() if token == key_hash}

    if pulse_cache.get("fred_key_hash") == key_hash and pulse_cache.get("timestamp"):
        report = pulse_cache.get("data") or {}
        checked = datetime.fromtimestamp(pulse_cache["timestamp"])
        for sid, field in ((economy.GDP_NOW, "gdp_now"), ("ICSA", "jobless_claims")):
            reading = report.get(field)
            if reading and (sid not in cache or checked > cache[sid][1]):
                cache[sid] = (date.fromisoformat(reading["as_of"]), checked)

    groups = (
        ("Real GDP and contributions", "economy#macro-gdp", "BEA via FRED", 150, economy.CHART_SERIES["gdp"][:-1]),
        ("GDPNow", "economy#macro-gdp", "Atlanta Fed via FRED", 150, (economy.GDP_NOW,)),
        ("Household spending, income and saving", "economy#macro-households", "BEA via FRED", 75, economy.CHART_SERIES["households"]),
        ("Nonfarm payrolls", "economy#macro-labor", "BLS via FRED", 60, ("PAYEMS",)),
        ("Initial and continuing jobless claims", "economy#macro-labor", "U.S. Department of Labor via FRED", 21, ("ICSA", "IC4WSA", "CCSA")),
        ("Housing permits and starts", "economy#macro-housing", "U.S. Census Bureau and HUD via FRED", 75, ("PERMIT", "HOUST")),
        ("30-year mortgage rate", "economy#macro-housing", "Freddie Mac via FRED", 14, ("MORTGAGE30US",)),
        ("Headline CPI, shelter, food and energy", "inflation#macro-inflation-drivers", "BLS via FRED", 60, economy.CHART_SERIES["inflation-drivers"][:-1]),
        ("CPI excluding food, shelter and energy", "inflation#macro-inflation-drivers", "BLS Public Data API", 60, (economy.OTHER_CPI,)),
        ("Bank lending standards and credit card delinquencies", "credit#macro-bank-credit", "Federal Reserve Board via FRED", 185, economy.CHART_SERIES["bank-credit"]),
        ("U.S. recession dates", "economy", "NBER dates via FRED", 75, (economy.RECESSIONS,)),
    )
    rows = []
    for name, target, provider, max_age, series in groups:
        entries = [cache[sid] for sid in series if sid in cache]
        errors = [sid for sid in series if sid in failed]
        partial = entries and len(entries) < len(series)
        pulse_source = name in ("GDPNow", "Initial and continuing jobless claims")
        row = source_row(
            name, "Macro History, Macro Pulse" if pulse_source else "Macro History",
            loaded=bool(entries), came_from=provider, max_age_days=max_age, today=today,
            data_through=min((entry[0] for entry in entries), default=None),
            updated=max((entry[1] for entry in entries), default=None),
            notes=f"{len(entries)} of {len(series)} series loaded" if partial else None,
            problem=f"Last Macro History fetch failed for {', '.join(errors)}" if errors else None,
        )
        rows.append(dict(row, path=f"/macro-history?section={target}"))
    return rows


def register_routes(app):
    @app.route("/api/macro-history")
    def macro_history():
        """One section of the Macro History page: ``?section=rates`` (the default)."""
        section = request.args.get("section") or DEFAULT_SECTION
        return jsonify(load_section(section, force=request.args.get("force") == "1"))
