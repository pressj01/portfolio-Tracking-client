"""The long-view sections of the Macro Pulse tab.

Recession signals: the two yield-curve spreads and copper vs. gold. Credit &
financial stress: the high-yield bond spread and the St. Louis and Chicago Fed
stress indexes. Each card is a full history with 10, 20 and 50-year averages,
a plain-language state and a "Now" sentence.

- Yield curves: FRED T10Y3M (since 1982) and T10Y2Y (since 1976), through the
  Macro History download and cache, so the two pages share FRED calls.
- Copper / gold: World Bank monthly prices since 1960 (the file the
  Commodities page keeps), then COMEX futures for the months the World Bank
  has not published yet and today's futures prices as the last point.
- Credit & stress: FRED BAMLH0A0HYM2 (FRED keeps only about 3 years),
  STLFSI4 (since 1993) and NFCI (since 1971), also through Macro History.
- Small caps vs. large caps (on the Breadth tab): IWM ÷ SPY month-end closes
  from Yahoo since IWM began in 2000, ending with the latest close.

The assembly functions are pure so they can be tested without the network.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime

from flask import jsonify, request

import threading
import time

import commodity_history
import fred_provider
import macro_history

# A curve that turned positive within this many months is "un-inverted".
UNINVERTED_MONTHS = 18
FLAT_BELOW = 0.5          # percentage points
RATIO_FAR_PCT = 15.0      # copper / gold this far from its 10-year average is "well" above/below
RATIO_MULT = 1000         # ($/lb copper ÷ $/oz gold) × 1000
LB_PER_MT = commodity_history.LB_PER_MT

CURVES = [
    dict(id="T10Y3M", short="3-month", title="Yield curve: 10-yr minus 3-month",
         note="This is the version the New York Fed uses in its recession-probability model."),
    dict(id="T10Y2Y", short="2-year", title="Yield curve: 10-yr minus 2-yr",
         note="The 2-year yield follows where markets expect the Fed to take rates over the next two years."),
]
CURVE_HOW = ("Normally long-term rates are higher than short-term ones (above 0). Inverted (below 0) has come "
             "before every US recession since the late 1960s, usually 6–18 months ahead; the recession often "
             "starts after it turns positive again.")
COPPER_GOLD_HOW = ("Copper rises when factories and builders are busy; gold rises when people want safety. "
                   "A falling ratio (↘) = markets leaning toward slower growth; a rising one (↗) = expecting "
                   "a stronger economy.")


# Credit & financial stress. ``levels`` are (at or above, badge, tone, sentence),
# checked top down; the last entry catches everything below.
CREDIT = [
    dict(id="BAMLH0A0HYM2", title="High-yield bond spread", unit="pts", flat_band=0.1,
         lead="Junk bonds pay {v} points more than Treasuries",
         levels=[(7, "Crisis", "red", "That is crisis-level — lenders are demanding a lot to take risk."),
                 (5, "Stress", "red", "That is a stress level — lenders are getting nervous."),
                 (3.5, "Normal", "green", "That is a normal level."),
                 (None, "Complacent", "amber", "That is very low — lenders are relaxed, maybe too relaxed.")],
         how="A widening spread (↑) means lenders want more to lend to weaker companies — often an early "
             "warning for stocks. Under 3.5 = relaxed, 5+ stress, 7+ crisis.",
         source="FRED (ICE BofA US High Yield index; FRED publishes only the last ~3 years)"),
    dict(id="STLFSI4", title="St. Louis Fed Financial Stress Index", unit="", flat_band=0.1,
         lead="The index is {v}",
         levels=[(2, "Stress", "red", "Financial stress is high."),
                 (0.5, "Elevated", "amber", "Stress is above average."),
                 (-0.5, "Normal", "green", "Stress is about average."),
                 (None, "Calm", "green", "Stress is below average — markets are calm.")],
         how="0 = average. Above 0 = more stress than usual (it spiked in 2008 and March 2020); below 0 = "
             "calmer than usual. A steady climb is the warning sign.",
         zero_label="0 = average stress", source="FRED (St. Louis Fed, weekly)"),
    dict(id="NFCI", title="Chicago Fed financial conditions (NFCI)", unit="", flat_band=0.05,
         lead="The index is {v}",
         levels=[(0.5, "Tight", "red", "Credit is hard to get — conditions are tight."),
                 (0, "Tighter than average", "amber", "Conditions are slightly tighter than average."),
                 (-0.5, "Normal", "green", "Conditions are slightly looser than average — credit is easy to get."),
                 (None, "Loose", "green", "Conditions are very loose — credit is easy to get.")],
         how="Below 0 = credit easier than average (good for growth and stocks); above 0 = tighter than "
             "average. A move up toward 0 means money is getting harder to borrow.",
         zero_label="0 = average conditions", source="FRED (Chicago Fed, weekly)"),
]


def _iso(d) -> date:
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def months_between(start: date, end: date) -> int:
    return max(0, round((end - start).days / 30.44))


def month_name(d: date) -> str:
    return d.strftime("%b %Y")


def value_months_ago(points, months, end: date | None = None):
    """The value on or before ``months`` months before ``end`` (default: the last point)."""
    if not points:
        return None
    end = end or _iso(points[-1][0])
    y, m = divmod(end.year * 12 + end.month - 1 - months, 12)
    target = date(y, m + 1, min(end.day, 28))
    found = None
    for d, v in points:
        if _iso(d) > target:
            break
        found = v
    return found


def trend_arrow(change, flat_band):
    if change is None or abs(change) < flat_band:
        return "→"
    return "↗" if change > 0 else "↘"


def curve_state(points, today: date):
    """``(state, since)`` for a spread series ``[(date, value), ...]`` in time order.

    inverted: below 0 now, ``since`` = the first reading of this run below 0.
    uninverted: 0 or above, but it turned positive within the last 18 months
    (``since`` = the first reading back above 0). flat: 0 to 0.5. normal: above 0.5.
    """
    if not points:
        return None, None
    x = points[-1][1]
    if x < 0:
        i = len(points) - 1
        while i > 0 and points[i - 1][1] < 0:
            i -= 1
        return "inverted", _iso(points[i][0])
    j = len(points) - 1
    while j >= 0 and points[j][1] >= 0:
        j -= 1
    if j >= 0:
        turned = _iso(points[j + 1][0])
        if months_between(turned, today) <= UNINVERTED_MONTHS:
            return "uninverted", turned
    return ("flat" if x < FLAT_BELOW else "normal"), None


def _vs_averages(current, averages):
    return {k: (round(current - a, 4) if a is not None and current is not None else None)
            for k, a in (averages or {}).items()}


def build_curve_card(meta, series, today: date):
    """One yield-curve card from a Macro History series payload (monthly points + latest)."""
    points = [(_iso(d), v) for d, v in series.get("points") or []]
    x = series.get("latest")
    base = dict(id=meta["id"], kind="spread", title=meta["title"], unit="pts", dec=2,
                how=f"{CURVE_HOW} {meta['note']}", source="FRED (St. Louis Fed)", zero_label="0 = inverted below")
    if x is None or not points:
        return dict(base, latest=None, points=[])
    state, since = curve_state(points, today)
    short = meta["short"]
    change_3m = None
    ago = value_months_ago(points, 3)
    if ago is not None:
        change_3m = round(x - ago, 4)
    if state == "inverted":
        months = months_between(since, today)
        badge = dict(text=f"Inverted {'— just now' if months < 1 else f'{months} mo' if months < 24 else f'{months / 12:.1f} yrs'}",
                     tone="red")
        now = (f"The 10-year yield is {abs(x):.2f} points below the {short} yield — the curve has been inverted "
               f"since {month_name(since)}. Inversions have come before every US recession since the late 1960s.")
    elif state == "uninverted":
        badge = dict(text=f"Un-inverted {months_between(since, today)} mo ago", tone="amber")
        now = (f"The 10-year yield is {x:.2f} points above the {short} yield. It turned positive again in "
               f"{month_name(since)} after being inverted — historically the window when recessions have tended to start.")
    elif state == "flat":
        badge = dict(text="Flat", tone="grey")
        now = f"The 10-year yield is only {x:.2f} points above the {short} yield — flat, no clear signal."
    else:
        badge = dict(text="Normal", tone="green")
        now = (f"The 10-year yield is {x:.2f} points above the {short} yield — a normal, upward-sloping curve "
               f"with no recent inversion.")
    averages = series.get("averages") or {}
    return dict(
        base,
        latest=x, latest_date=series.get("latest_date"), since=points[0][0].year,
        state=state, state_since=since.isoformat() if since else None,
        arrow=trend_arrow(change_3m, 0.1), change_3m=change_3m,
        badge=badge, now=now,
        averages=averages, vs=_vs_averages(x, averages),
        points=series.get("points"),
        stale=bool(series.get("stale")),
    )


def copper_gold_points(wb_series, futures_history, quotes, today: date):
    """``(points, live)``: monthly ratio points (first of month), ending with today's live ratio if any."""
    copper = {(d.year, d.month): v / LB_PER_MT for d, v in (wb_series.get("Copper") or [])}
    gold = {(d.year, d.month): v for d, v in (wb_series.get("Gold") or [])}
    months = {k: copper[k] / gold[k] * RATIO_MULT for k in copper if k in gold and gold[k]}
    this_month = (today.year, today.month)
    # Futures fill the months the World Bank has not published yet (not the current, partial month).
    last_wb = max(months) if months else (0, 0)
    hg, gc = futures_history.get("HG=F") or {}, futures_history.get("GC=F") or {}
    for k in sorted(set(hg) & set(gc)):
        if last_wb < k < this_month and gc[k]:
            months[k] = hg[k] / gc[k] * RATIO_MULT
    points = [(date(y, m, 1), v) for (y, m), v in sorted(months.items()) if (y, m) < this_month]
    hg_now = macro_history._num((quotes.get("HG=F") or {}).get("price"))
    gc_now = macro_history._num((quotes.get("GC=F") or {}).get("price"))
    live = hg_now / gc_now * RATIO_MULT if hg_now and gc_now else None
    if live is not None:
        points.append((today, live))
    return points, live is not None


def build_copper_gold_card(points, live, today: date, wb_updated=None):
    base = dict(id="copper_gold", kind="ratio", title="Copper ÷ Gold (growth vs. safety)", unit="", dec=3,
                how=COPPER_GOLD_HOW)
    if not points:
        return dict(base, latest=None, points=[])
    current = points[-1][1]
    averages = commodity_history._averages(points)
    ago = value_months_ago(points, 3)
    avg10 = averages.get("10")
    gap = (current / avg10 - 1) * 100 if avg10 else None
    parts = [f"Copper ÷ gold is {current:.3f}"]
    if ago is not None:
        parts[0] += f", {'up' if current > ago else 'down' if current < ago else 'unchanged'} from {ago:.3f} 3 months ago."
    else:
        parts[0] += "."
    if gap is not None:
        if abs(gap) < 5:
            parts.append(f"That is close to its 10-year average ({avg10:.3f}), so growth expectations look about normal.")
        else:
            parts.append(f"That is {abs(gap):.0f}% {'below' if gap < 0 else 'above'} its 10-year average ({avg10:.3f}), "
                         f"so markets are pricing {'weaker' if gap < 0 else 'stronger'} growth than usual.")
    if gap is None:
        badge = None
    elif gap <= -RATIO_FAR_PCT:
        badge = dict(text="Well below average", tone="amber")
    elif gap >= RATIO_FAR_PCT:
        badge = dict(text="Well above average", tone="green")
    else:
        badge = dict(text="Near average", tone="grey")
    src = f"World Bank monthly since {points[0][0].year}"
    if live:
        src += "; today: COMEX copper ÷ gold futures"
    return dict(
        base,
        latest=round(current, 4), latest_date=_iso(points[-1][0]).isoformat(), since=points[0][0].year,
        gap_10y_pct=round(gap, 1) if gap is not None else None,
        arrow=trend_arrow((current / ago - 1) * 100 if ago else None, 2.0),
        badge=badge, now=" ".join(parts),
        averages=averages, vs=_vs_averages(current, averages),
        points=[[_iso(d).isoformat(), round(v, 4)] for d, v in points],
        source=src, world_bank_updated=wb_updated,
    )


def build_level_card(meta, series):
    """A credit / stress card: the level's badge and sentence, and the move over 3 months."""
    points = [(_iso(d), v) for d, v in series.get("points") or []]
    x = series.get("latest")
    base = dict(id=meta["id"], kind="level", title=meta["title"], unit=meta["unit"], dec=2, how=meta["how"],
                source=meta["source"], zero_label=meta.get("zero_label"))
    if x is None or not points:
        return dict(base, latest=None, points=[])
    _, badge, tone, sentence = next(lv for lv in meta["levels"] if lv[0] is None or x >= lv[0])
    ago = value_months_ago(points, 3)
    change = round(x - ago, 4) if ago is not None else None
    arrow = trend_arrow(change, meta["flat_band"])
    if ago is None:
        move = ""
    elif arrow == "→":
        move = f", about where it was 3 months ago ({ago:.2f})"
    else:
        move = f", {'up' if x > ago else 'down'} from {ago:.2f} 3 months ago"
    averages = series.get("averages") or {}
    return dict(
        base,
        latest=x, latest_date=series.get("latest_date"), since=points[0][0].year,
        arrow=arrow, change_3m=change,
        badge=dict(text=badge, tone=tone),
        now=f"{meta['lead'].format(v=f'{x:.2f}')}{move}. {sentence}",
        averages=averages, vs=_vs_averages(x, averages),
        points=series.get("points"),
        stale=bool(series.get("stale")),
    )


SMALL_LARGE_HOW = ("Small companies need easy credit and a growing economy, so they lead when investors feel "
                   "confident (↗) and lag when they get cautious (↘). A long slide usually means money hiding in "
                   "the biggest names.")


def build_small_large_card(points):
    """IWM ÷ SPY card from ``[(date, ratio), ...]`` month-end points ending with the latest close."""
    base = dict(id="iwm_spy", kind="ratio", title="Small caps vs. large caps (IWM ÷ SPY)", unit="", dec=3,
                how=SMALL_LARGE_HOW, source="Yahoo Finance month-end closes (IWM since 2000), latest close last")
    if len(points) < 13:
        return dict(base, latest=None, points=[])
    current = points[-1][1]
    averages = commodity_history._averages(points)
    ago6 = value_months_ago(points, 6)
    avg10 = averages.get("10")
    gap = (current / avg10 - 1) * 100 if avg10 else None
    rel6 = (current / ago6 - 1) * 100 if ago6 else None
    if rel6 is None:
        lead = f"The ratio is {current:.3f}."
    elif rel6 <= -2:
        lead = f"Small caps have trailed large caps by {abs(rel6):.1f}% over the last 6 months — investors are favoring big, safer companies."
    elif rel6 >= 2:
        lead = f"Small caps have beaten large caps by {rel6:.1f}% over the last 6 months — investors are leaning into risk."
    else:
        lead = f"Small caps have roughly kept pace with large caps over the last 6 months ({rel6:+.1f}%)."
    tail = ""
    if gap is not None:
        tail = (f" The ratio is close to its 10-year average ({avg10:.3f})." if abs(gap) < 5 else
                f" The ratio is {abs(gap):.0f}% {'below' if gap < 0 else 'above'} its 10-year average ({avg10:.3f}).")
    if gap is None:
        badge = None
    elif gap <= -RATIO_FAR_PCT:
        badge = dict(text="Well below average", tone="amber")
    elif gap >= RATIO_FAR_PCT:
        badge = dict(text="Well above average", tone="green")
    else:
        badge = dict(text="Near average", tone="grey")
    return dict(
        base,
        latest=round(current, 4), latest_date=_iso(points[-1][0]).isoformat(), since=_iso(points[0][0]).year,
        gap_10y_pct=round(gap, 1) if gap is not None else None, rel_6m_pct=round(rel6, 1) if rel6 is not None else None,
        # The arrow follows the same 6-month move as the sentence, so the two never disagree.
        arrow=trend_arrow(rel6, 2.0),
        badge=badge, now=lead + tail,
        averages=averages, vs=_vs_averages(current, averages),
        points=[[_iso(d).isoformat(), round(v, 4)] for d, v in points],
    )


def small_large_points(close, today: date):
    """Month-end IWM ÷ SPY points from a monthly ``Close`` frame; the current month's bar becomes today."""
    if close is None or "IWM" not in close or "SPY" not in close:
        return []
    ratio = (close["IWM"] / close["SPY"]).dropna()
    out = []
    for stamp, v in ratio.items():
        d = date(stamp.year, stamp.month, 1)
        out.append((today if (d.year, d.month) == (today.year, today.month) else d, float(v)))
    return out


_SMALL_LARGE_TTL = 6 * 3600
_small_large_cache = {"data": None, "at": 0.0}
_small_large_lock = threading.Lock()


def load_small_large(download, today: date, force=False):
    import pandas as pd

    with _small_large_lock:
        cached = _small_large_cache["data"]
        if cached is not None and not force and time.time() - _small_large_cache["at"] < _SMALL_LARGE_TTL:
            return cached, []
        try:
            raw = download(["IWM", "SPY"], period="max", interval="1mo", auto_adjust=False,
                           provider_override="yahoo", progress=False)
            close = raw["Close"] if isinstance(raw, pd.DataFrame) and "Close" in raw else None
            card = build_small_large_card(small_large_points(close, today))
        except Exception as exc:  # Yahoo unreachable or throttled
            if cached is not None:
                return dict(cached, stale=True), []
            return None, [f"Small vs. large caps: {exc.__class__.__name__}"]
        if card.get("latest") is not None:
            _small_large_cache.update(data=card, at=time.time())
        return card, []


# ── Loading ──────────────────────────────────────────────────────────────────

def _fred_meta(series_id):
    return next(m for _, _, metas in macro_history.SECTIONS for m in metas if m["id"] == series_id)


def load_fred_cards(metas, build, force=False):
    """``(cards, errors, key_required)`` for FRED series, through the Macro History cache."""
    api_key = fred_provider.active_key()
    if not api_key:
        return [], [], True
    key_hash = fred_provider.token_hash(api_key)
    with ThreadPoolExecutor(max_workers=len(metas)) as pool:
        results = list(pool.map(
            lambda c: macro_history._series_payload(_fred_meta(c["id"]), api_key, key_hash, force=force), metas))
    cards, errors = [], []
    for meta, (payload, error) in zip(metas, results):
        if error:
            errors.append(error)
        if payload:
            cards.append(build(meta, payload))
    return cards, errors, False


def load_curves(today: date, force=False):
    return load_fred_cards(CURVES, lambda meta, payload: build_curve_card(meta, payload, today), force=force)


def load_copper_gold(download, today: date, force=False):
    import live_quote

    with commodity_history._lock:
        wb, wb_error = commodity_history.load_world_bank(force=force)
        quotes, _ = live_quote.fetch_live_quotes(["HG=F", "GC=F"], live_quote._yahoo_request)
        # The same symbol list as the Commodities page, so the two share one cached download.
        history = commodity_history.futures_monthly_history(download, commodity_history.LIVE_SYMBOLS) if download else {}
    points, live = copper_gold_points((wb or {}).get("series") or {}, history or {}, quotes or {}, today)
    card = build_copper_gold_card(points, live, today, (wb or {}).get("updated"))
    return card, [wb_error] if wb_error else []


def register_routes(app, download=None):
    """``download`` is app.py's ``_chunked_yf_download`` (futures history for the newest months)."""

    @app.route("/api/macro/recession-signals")
    def macro_recession_signals():
        force = request.args.get("force") == "1"
        today = date.today()
        with ThreadPoolExecutor(max_workers=2) as pool:
            curves_f = pool.submit(load_curves, today, force)
            cg_f = pool.submit(load_copper_gold, download, today, force)
            curves, curve_errors, key_required = curves_f.result()
            try:
                cg, cg_errors = cg_f.result()
            except Exception as exc:  # World Bank and Yahoo both unreachable
                cg, cg_errors = None, [f"Copper / gold: {exc.__class__.__name__}"]
        cards = curves + ([cg] if cg and cg.get("latest") is not None else [])
        return jsonify(
            cards=cards,
            fred_key_required=key_required,
            errors=curve_errors + cg_errors,
            generated_at=datetime.now().isoformat(timespec="seconds"),
        )

    @app.route("/api/macro/small-vs-large")
    def macro_small_vs_large():
        card, errors = load_small_large(download, date.today(), force=request.args.get("force") == "1")
        return jsonify(
            cards=[card] if card and card.get("latest") is not None else [],
            fred_key_required=False,
            errors=errors,
            generated_at=datetime.now().isoformat(timespec="seconds"),
        )

    @app.route("/api/macro/credit-stress")
    def macro_credit_stress():
        cards, errors, key_required = load_fred_cards(CREDIT, build_level_card, force=request.args.get("force") == "1")
        return jsonify(
            cards=cards,
            fred_key_required=key_required,
            errors=errors,
            generated_at=datetime.now().isoformat(timespec="seconds"),
        )
