"""Commodities: prices by market with long-term history.

Two sources, each used where it is reliable:

* World Bank "Pink Sheet": monthly prices for every commodity here since 1960,
  several markets for some (Brent, Dubai and WTI oil; three sugars). One free
  Excel file, updated early each month; it is downloaded at most every few
  days and kept beside the database so a restart doesn't fetch it again.
* Yahoo futures: today's price for the commodities that trade as futures,
  and their own monthly closes for the 6-month to 10-year changes.

Each row's changes come from its own history, so a futures row is never
compared with a World Bank price for a different market (CBOT corn and US
Gulf corn differ by a dollar a bushel). Charts show the World Bank monthly
series; where a futures contract tracks that same benchmark (oil, gas and
precious metals) today's futures price is its last point. A commodity the
World Bank doesn't price (palladium, gasoline, cattle, hogs) charts its
futures' own monthly closes instead, about ten years of them.

The parsing and assembly functions are pure so they can be tested without
the network.
"""
from __future__ import annotations

import io
import math
import os
import re
import threading
import time
from datetime import date, datetime

import requests
from flask import jsonify, request

WB_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
WB_FALLBACK = ("https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/"
               "related/CMO-Historical-Data-Monthly.xlsx")
_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PortfolioTracker"}

# World Bank units -> shown units.
LB_PER_KG = 2.20462
LB_PER_MT = 2204.62
MT_PER_BU_CORN = 0.0254012   # 56 lb
MT_PER_BU_WHEAT = 0.0272155  # 60 lb (wheat and soybeans)
PER_MT_TO_PER_LB = 1 / LB_PER_MT
PER_KG_TO_CENTS_PER_LB = 100 / LB_PER_KG

# Each row: label, and either ``wb`` (a World Bank column, with ``wb_scale``
# into the commodity's unit), ``live`` (a Yahoo futures symbol, with
# ``live_scale``), or both (a futures contract on the same benchmark).
SECTIONS = [
    ("energy", "Energy", [
        dict(id="crude", name="Crude oil", unit="$/bbl", chart_live=True, rows=[
            dict(label="WTI (US)", wb="Crude oil, WTI", live="CL=F"),
            dict(label="Brent (Europe)", wb="Crude oil, Brent", live="BZ=F"),
            dict(label="Dubai (Middle East)", wb="Crude oil, Dubai"),
        ]),
        dict(id="natgas", name="Natural gas", unit="$/MMBtu", chart_live=True, rows=[
            dict(label="Henry Hub (US)", wb="Natural gas, US", live="NG=F"),
            dict(label="Europe", wb="Natural gas, Europe"),
            dict(label="LNG (Japan)", wb="Liquefied natural gas, Japan"),
        ]),
        # Refined products: the crack spread over crude is refiners' margin.
        dict(id="gasoline", name="Gasoline", unit="$/gal", rows=[
            dict(label="NYMEX RBOB futures (New York Harbor)", live="RB=F"),
        ]),
        dict(id="heatingoil", name="Heating oil / diesel", unit="$/gal", rows=[
            dict(label="NYMEX ULSD futures (New York Harbor)", live="HO=F"),
        ]),
        dict(id="coal", name="Coal", unit="$/t", rows=[
            dict(label="Australia (Newcastle, World Bank)", wb="Coal, Australian"),
            dict(label="South Africa (Richards Bay, World Bank)", wb="Coal, South African"),
        ]),
    ]),
    ("precious", "Precious metals", [
        dict(id="gold", name="Gold", unit="$/oz", chart_live=True, rows=[
            dict(label="CME futures (COMEX)", live="GC=F"),
            dict(label="London (World Bank)", wb="Gold"),
        ]),
        dict(id="silver", name="Silver", unit="$/oz", chart_live=True, rows=[
            dict(label="CME futures (COMEX)", live="SI=F"),
            dict(label="London (World Bank)", wb="Silver"),
        ]),
        dict(id="platinum", name="Platinum", unit="$/oz", chart_live=True, rows=[
            dict(label="CME futures (NYMEX)", live="PL=F"),
            dict(label="World Bank", wb="Platinum"),
        ]),
        # The World Bank doesn't price palladium, so its chart is the futures' monthly closes.
        dict(id="palladium", name="Palladium", unit="$/oz", rows=[
            dict(label="CME futures (NYMEX)", live="PA=F"),
        ]),
    ]),
    ("industrial", "Industrial metals", [
        dict(id="copper", name="Copper", unit="$/lb", rows=[
            dict(label="CME futures (COMEX)", live="HG=F"),
            dict(label="London (LME, World Bank)", wb="Copper", wb_scale=PER_MT_TO_PER_LB),
        ]),
        dict(id="aluminum", name="Aluminum", unit="$/t", rows=[
            dict(label="CME futures (COMEX)", live="ALI=F"),
            dict(label="London (LME, World Bank)", wb="Aluminum"),
        ]),
        dict(id="nickel", name="Nickel", unit="$/t", rows=[
            dict(label="London (LME, World Bank)", wb="Nickel"),
        ]),
        dict(id="zinc", name="Zinc", unit="$/t", rows=[
            dict(label="London (LME, World Bank)", wb="Zinc"),
        ]),
        dict(id="lead", name="Lead", unit="$/t", rows=[
            dict(label="London (LME, World Bank)", wb="Lead"),
        ]),
        dict(id="tin", name="Tin", unit="$/t", rows=[
            dict(label="London (LME, World Bank)", wb="Tin"),
        ]),
        # Steel's main input, priced per dry metric ton delivered to China: a read on Chinese construction.
        dict(id="ironore", name="Iron ore", unit="$/dmt", rows=[
            dict(label="62% fines delivered to China (World Bank)", wb="Iron ore, cfr spot"),
        ]),
    ]),
    ("grains", "Grains", [
        dict(id="corn", name="Corn", unit="$/bu", rows=[
            dict(label="CBOT futures", live="ZC=F", live_scale=0.01),
            dict(label="US Gulf (World Bank)", wb="Maize", wb_scale=MT_PER_BU_CORN),
        ]),
        dict(id="wheat", name="Wheat", unit="$/bu", rows=[
            dict(label="CBOT soft red winter futures", live="ZW=F", live_scale=0.01),
            dict(label="KC hard red winter futures", live="KE=F", live_scale=0.01),
            dict(label="US hard red winter (World Bank)", wb="Wheat, US HRW", wb_scale=MT_PER_BU_WHEAT),
            dict(label="US soft red winter (World Bank)", wb="Wheat, US SRW", wb_scale=MT_PER_BU_WHEAT),
        ]),
        dict(id="soybeans", name="Soybeans", unit="$/bu", rows=[
            dict(label="CBOT futures", live="ZS=F", live_scale=0.01),
            dict(label="US (World Bank)", wb="Soybeans", wb_scale=MT_PER_BU_WHEAT),
        ]),
    ]),
    # Fertilizer costs feed into crop prices a season or two later.
    ("fertilizers", "Fertilizers", [
        dict(id="urea", name="Urea (nitrogen)", unit="$/t", rows=[
            dict(label="Middle East (World Bank)", wb="Urea"),
        ]),
        dict(id="dap", name="DAP (phosphate)", unit="$/t", rows=[
            dict(label="US Gulf (World Bank)", wb="DAP"),
        ]),
        dict(id="potash", name="Potash", unit="$/t", rows=[
            dict(label="Brazil (World Bank; Vancouver before 2020)", wb="Potassium chloride"),
        ]),
        dict(id="phosphaterock", name="Phosphate rock", unit="$/t", rows=[
            dict(label="North Africa (World Bank)", wb="Phosphate rock"),
        ]),
    ]),
    ("softs", "Softs", [
        dict(id="sugar", name="Sugar", unit="¢/lb", rows=[
            dict(label="ICE No. 11 futures", live="SB=F"),
            dict(label="World (World Bank)", wb="Sugar, world", wb_scale=PER_KG_TO_CENTS_PER_LB),
            dict(label="US (World Bank)", wb="Sugar, US", wb_scale=PER_KG_TO_CENTS_PER_LB),
            dict(label="EU (World Bank)", wb="Sugar, EU", wb_scale=PER_KG_TO_CENTS_PER_LB),
        ]),
        dict(id="coffee", name="Coffee", unit="¢/lb", rows=[
            dict(label="ICE Arabica futures", live="KC=F"),
            dict(label="Arabica (World Bank)", wb="Coffee, Arabica", wb_scale=PER_KG_TO_CENTS_PER_LB),
            dict(label="Robusta (World Bank)", wb="Coffee, Robusta", wb_scale=PER_KG_TO_CENTS_PER_LB),
        ]),
        dict(id="cocoa", name="Cocoa", unit="$/t", rows=[
            dict(label="ICE futures", live="CC=F"),
            dict(label="International (ICCO, World Bank)", wb="Cocoa", wb_scale=1000),
        ]),
        dict(id="cotton", name="Cotton", unit="¢/lb", rows=[
            dict(label="ICE futures", live="CT=F"),
            dict(label="A Index (World Bank)", wb="Cotton, A Index", wb_scale=PER_KG_TO_CENTS_PER_LB),
        ]),
    ]),
    ("livestock", "Livestock", [
        dict(id="beef", name="Beef", unit="¢/lb", rows=[
            dict(label="Australia/NZ (World Bank)", wb="Beef", wb_scale=PER_KG_TO_CENTS_PER_LB),
        ]),
        # CME livestock futures are quoted in cents a pound, live weight.
        dict(id="livecattle", name="Live cattle", unit="¢/lb", rows=[
            dict(label="CME futures", live="LE=F"),
        ]),
        dict(id="feedercattle", name="Feeder cattle", unit="¢/lb", rows=[
            dict(label="CME futures", live="GF=F"),
        ]),
        dict(id="leanhogs", name="Lean hogs", unit="¢/lb", rows=[
            dict(label="CME futures", live="HE=F"),
        ]),
        dict(id="chicken", name="Chicken", unit="¢/lb", rows=[
            dict(label="Brazil wholesale (World Bank; US before Sep 2021)", wb="Chicken", wb_scale=PER_KG_TO_CENTS_PER_LB),
        ]),
    ]),
]

SECTION_IDS = [key for key, _, _ in SECTIONS]
DEFAULT_SECTION = "energy"
LIVE_SYMBOLS = sorted({row["live"] for _, _, items in SECTIONS for c in items for row in c["rows"] if row.get("live")})
CHANGE_MONTHS = (("6m", 6), ("1y", 12), ("5y", 60), ("10y", 120))
AVERAGE_YEARS = (10, 20, 50)


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value > 0 else None


def normalize_name(name):
    """'Sugar, world', 'Beef **' and 'Urea ' as the catalog spells them."""
    return re.sub(r"\s+", " ", str(name or "").replace("*", "")).strip()


def _month_key(day: date) -> tuple[int, int]:
    return day.year, day.month


def _months_back(year_month, months):
    y, m = year_month
    total = y * 12 + (m - 1) - months
    return total // 12, total % 12 + 1


# ── World Bank Pink Sheet ────────────────────────────────────────────────────

def parse_pink_sheet(content: bytes):
    """``{'updated': str, 'series': {name: [(date, value), ...]}}`` from the monthly-prices workbook."""
    import openpyxl

    book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = book["Monthly Prices"]
        rows = list(sheet.iter_rows(values_only=True))
    finally:
        book.close()
    updated = next((str(r[0]).replace("Updated on", "").strip() for r in rows[:10]
                    if r and isinstance(r[0], str) and r[0].startswith("Updated on")), None)
    header_at = next(i for i, r in enumerate(rows) if r and any(normalize_name(c) == "Crude oil, Brent" for c in r))
    names = [normalize_name(c) for c in rows[header_at]]
    series = {name: [] for name in names if name}
    for row in rows[header_at + 2:]:
        stamp = re.fullmatch(r"(\d{4})M(\d{2})", str(row[0] or "").strip()) if row else None
        if not stamp:
            continue
        month = date(int(stamp.group(1)), int(stamp.group(2)), 1)
        for name, value in zip(names, row):
            if not name:
                continue
            value = _num(value)
            if value is not None:
                series[name].append((month, value))
    return dict(updated=updated, series=series)


def find_workbook_url(page_html: str):
    links = re.findall(r'https?://[^"\'\s>]*CMO-Historical-Data-Monthly\.xlsx', page_html or "")
    return links[0] if links else None


# ── Assembly ─────────────────────────────────────────────────────────────────

def _pct(now, then):
    return round((now / then - 1) * 100, 2) if now and then else None


def _changes(price, ref_month, history):
    """Percent changes from ``history`` (``{(y, m): value}``) N months before ``ref_month``."""
    return {key: _pct(price, history.get(_months_back(ref_month, months))) for key, months in CHANGE_MONTHS}


def _averages(points):
    """10, 20 and 50-year averages of a monthly series; None where the history is shorter."""
    if not points:
        return {str(y): None for y in AVERAGE_YEARS}
    last = _month_key(points[-1][0])
    out = {}
    for years in AVERAGE_YEARS:
        start = _months_back(last, years * 12 - 1)
        if _month_key(points[0][0]) > start:
            out[str(years)] = None
            continue
        window = [v for d, v in points if _month_key(d) >= start]
        out[str(years)] = round(sum(window) / len(window), 4)
    return out


def build_commodity(meta, wb_series, quotes, futures_history, today: date):
    """One commodity card.

    ``wb_series`` maps World Bank name -> ``[(month, value)]`` in World Bank
    units; ``quotes`` maps Yahoo symbol -> live quote; ``futures_history`` maps
    Yahoo symbol -> ``{(year, month): close}`` in Yahoo units.
    """
    rows = []
    chart_points, chart_row = [], None
    for row in meta["rows"]:
        wb_scale = row.get("wb_scale", 1.0)
        live_scale = row.get("live_scale", 1.0)
        wb_points = [(d, v * wb_scale) for d, v in wb_series.get(row.get("wb"), [])] if row.get("wb") else []
        quote = (quotes.get(row["live"]) or {}) if row.get("live") else {}
        live_price = _num(quote.get("price"))
        out = dict(label=row["label"], symbol=row.get("live"), source="futures" if live_price else "world_bank")
        if live_price is not None:
            price = live_price * live_scale
            history = {k: v * live_scale for k, v in (futures_history.get(row["live"]) or {}).items()}
            # Today's move against the contract's previous settle; the scale cancels out.
            changes = {"1d": _pct(live_price, _num(quote.get("previous_close"))),
                       **_changes(price, _month_key(today), history)}
            out.update(price=round(price, 4), as_of=(quote.get("session") or today.isoformat()), changes=changes)
        elif wb_points:
            last_month, last_value = wb_points[-1]
            history = {_month_key(d): v for d, v in wb_points}
            # A monthly average has no daily move.
            out.update(price=round(last_value, 4), as_of=last_month.strftime("%Y-%m"),
                       changes={"1d": None, **_changes(last_value, _month_key(last_month), history)})
        else:
            out.update(price=None, as_of=None, changes={"1d": None, **{key: None for key, _ in CHANGE_MONTHS}})
        out["_wb"] = row.get("wb")
        out["_history"] = history if live_price is not None else None
        rows.append(out)
        if chart_row is None and wb_points:
            chart_row, chart_points = row, wb_points

    # Where a futures contract tracks the charted benchmark (``chart_live``),
    # today's price ends the chart: the charted row's own contract (WTI), else
    # the card's futures row (gold).
    chart_live_point = None
    if meta.get("chart_live") and chart_row:
        live_rows = [r for r in rows if r["source"] == "futures"]
        own = next((r for r in live_rows if r["_wb"] == chart_row.get("wb")), None)
        pick = own or (live_rows[0] if live_rows else None)
        if pick:
            chart_live_point = (today, pick["price"])
    # No World Bank series (palladium, gasoline, cattle): chart the first
    # futures row's own monthly closes, ending at today's price.
    futures_chart = None
    if chart_row is None:
        futures_chart = next((r for r in rows if r["_history"]), None)
        if futures_chart:
            this_month = _month_key(today)
            chart_points = [(date(y, m, 1), v) for (y, m), v in sorted(futures_chart["_history"].items())
                            if (y, m) < this_month and _num(v) is not None]
            chart_live_point = (today, futures_chart["price"])
    for r in rows:
        r.pop("_wb")
        r.pop("_history")

    base = next((r for r in rows if r.get("price")), None)
    for r in rows:
        r["vs_base"] = _pct(r["price"], base["price"]) if base and r.get("price") else None

    points = [(d, v) for d, v in chart_points]
    caption = None
    if futures_chart and points:
        points.append(chart_live_point)
        caption = f"Chart: {futures_chart['label']}, monthly closes, with today's price as the last point."
    elif chart_row:
        caption = f"Chart: {chart_row['label']}, World Bank monthly average"
        if chart_live_point and points and chart_live_point[0] > points[-1][0]:
            points.append(chart_live_point)
            caption += ", with today's futures price as the last point"
        caption += "."
    return dict(
        id=meta["id"], name=meta["name"], unit=meta["unit"],
        base_label=base["label"] if base else None,
        rows=rows,
        history_since=chart_points[0][0].year if chart_points else None,
        averages=_averages(chart_points),
        latest=round(points[-1][1], 4) if points else None,
        points=[[d.isoformat(), round(v, 4)] for d, v in points],
        caption=caption,
    )


def build_payload(wb, quotes, futures_history, *, today: date | None = None):
    today = today or date.today()
    series = (wb or {}).get("series") or {}
    sections = []
    for key, label, items in SECTIONS:
        sections.append(dict(id=key, label=label, commodities=[
            build_commodity(meta, series, quotes, futures_history, today) for meta in items
        ]))
    latest_wb = max((pts[-1][0] for pts in series.values() if pts), default=None)
    return dict(
        sections=sections,
        world_bank_updated=(wb or {}).get("updated"),
        world_bank_latest_month=latest_wb.strftime("%Y-%m") if latest_wb else None,
    )


# ── Downloads and caches ─────────────────────────────────────────────────────

WB_REFRESH_SEC = 3 * 24 * 3600       # the file changes once a month
FUTURES_HISTORY_TTL = 12 * 3600
_lock = threading.Lock()
_wb_cache = {"data": None, "loaded_at": 0.0, "error": None}
_futures_cache = {"data": None, "at": 0.0}
_quote_status = {}


def _workbook_path():
    from config import DB_PATH
    return os.path.join(os.path.dirname(DB_PATH), "world_bank_pink_sheet.xlsx")


def _download_workbook():
    url = None
    try:
        url = find_workbook_url(requests.get(WB_PAGE, headers=_UA, timeout=30).text)
    except requests.RequestException:
        pass
    response = requests.get(url or WB_FALLBACK, headers=_UA, timeout=90)
    response.raise_for_status()
    if not response.content.startswith(b"PK"):
        raise ValueError("World Bank returned something other than an Excel file")
    return response.content


def load_world_bank(force=False):
    """The parsed Pink Sheet: from memory, the saved file, or a fresh download (in that order of preference)."""
    path = _workbook_path()
    now = time.time()
    if _wb_cache["data"] and not force and now - _wb_cache["loaded_at"] < WB_REFRESH_SEC:
        return _wb_cache["data"], _wb_cache["error"]
    saved_age = now - os.path.getmtime(path) if os.path.exists(path) else None
    error = None
    if force or saved_age is None or saved_age >= WB_REFRESH_SEC:
        try:
            content = _download_workbook()
            parsed = parse_pink_sheet(content)
            tmp = path + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(content)
            os.replace(tmp, path)
            _wb_cache.update(data=parsed, loaded_at=now, error=None)
            return parsed, None
        except Exception as exc:  # offline, World Bank moved the file, bad download
            error = f"Couldn't download the World Bank prices ({exc.__class__.__name__}); showing the saved copy."
    if os.path.exists(path):
        with open(path, "rb") as fh:
            parsed = parse_pink_sheet(fh.read())
        _wb_cache.update(data=parsed, loaded_at=now, error=error)
        return parsed, error
    return None, error or "The World Bank prices haven't been downloaded yet."


def futures_monthly_history(download, symbols):
    """``{symbol: {(year, month): close}}`` for about 11 years, kept for 12 hours."""
    import pandas as pd

    cache = _futures_cache
    if cache["data"] is not None and time.time() - cache["at"] < FUTURES_HISTORY_TTL:
        return cache["data"]
    out = {}
    try:
        raw = download(list(symbols), period="11y", interval="1mo", auto_adjust=False,
                       provider_override="yahoo", progress=False)
        close = raw["Close"] if isinstance(raw, pd.DataFrame) and "Close" in raw else pd.DataFrame()
        if isinstance(close, pd.Series):
            close = close.to_frame(symbols[0])
        for sym in symbols:
            if sym not in close:
                continue
            s = close[sym].dropna()
            out[sym] = {(stamp.year, stamp.month): float(v) for stamp, v in zip(s.index, s.values)}
    except Exception:
        return cache["data"] or {}
    if out:
        cache.update(data=out, at=time.time())
    return out


def register_routes(app, download):
    """``download`` is app.py's ``_chunked_yf_download``."""

    @app.route("/api/commodity-history")
    def commodity_history():
        """Every commodity, by section: prices by market, changes and monthly history."""
        import live_quote

        force = request.args.get("force") == "1"
        with _lock:
            wb, wb_error = load_world_bank(force=force)
            quotes, meta = live_quote.fetch_live_quotes(LIVE_SYMBOLS, live_quote._yahoo_request)
            _quote_status.update(at=time.time(), stale=meta.get("stale"), world_bank_error=wb_error,
                                 missing=[s for s in LIVE_SYMBOLS if not quotes.get(s)])
            history = futures_monthly_history(download, LIVE_SYMBOLS) if quotes else {}
        if not wb and not quotes:
            return jsonify(error=wb_error or meta.get("error") or "Commodity prices are unavailable right now"), 502
        payload = build_payload(wb, {s: quotes.get(s) for s in LIVE_SYMBOLS}, history)
        payload.update(
            world_bank_error=wb_error,
            futures_stale=bool(meta.get("stale")),
            futures_unavailable=not quotes,
            generated_at=datetime.now().isoformat(timespec="seconds"),
        )
        return jsonify(payload)
