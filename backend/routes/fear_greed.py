"""CNN Business US Fear & Greed Index and its seven underlying charts."""
from bisect import bisect_right
from datetime import datetime, timezone
import math
import threading
import time

from flask import current_app, jsonify, request
import requests

from market_calendar import eastern_now


FEED = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
RATINGS = ("Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed")
INDICATORS = {
    "momentum": ("market_momentum_sp500", "market_momentum_sp125"),
    "strength": ("stock_price_strength", None),
    "breadth": ("stock_price_breadth", None),
    "options": ("put_call_options", None),
    "volatility": ("market_volatility_vix", "market_volatility_vix_50"),
    "safe_haven": ("safe_haven_demand", None),
    "junk_bonds": ("junk_bond_demand", None),
}
_cache = {"data": None, "expires": 0}
_lock = threading.Lock()


def _number(value):
    if type(value) in (int, float) and math.isfinite(value):
        return value
    return None


def _reading(score, rating=None):
    if _number(score) is None or not 0 <= score <= 100:
        return None
    label = str(rating).strip().title()
    if label not in RATINGS:  # The four comparison scores have no labels.
        label = RATINGS[bisect_right((25, 45, 55, 75), score)]
    return {"score": score, "rating": label}


def _instant(value):
    """CNN uses ISO timestamps on the headline and epoch milliseconds elsewhere."""
    try:
        if isinstance(value, str):
            return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
        if _number(value) is not None:
            return datetime.fromtimestamp(value / 1000, timezone.utc)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def _history(series, *, index=False):
    rows = series.get("data")
    daily = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        stamp = _instant(row.get("x"))
        value = _number(row.get("y"))
        if stamp is None or value is None or (index and not 0 <= value <= 100):
            continue
        # Midnight UTC labels a trading date. The extra live point is an
        # actual instant and often duplicates the last daily observation.
        day = stamp.date() if stamp.time() == datetime.min.time() else eastern_now(stamp).date()
        if day not in daily or stamp > daily[day][0]:
            daily[day] = (stamp, value)
    days = sorted(daily)
    return {"dates": [d.isoformat() for d in days], "values": [daily[d][1] for d in days]}


def build_report(payload):
    def section(key):
        item = payload.get(key) if isinstance(payload, dict) else None
        return item if isinstance(item, dict) else {}

    head = section("fear_and_greed")
    current = _reading(head.get("score"), head.get("rating"))
    stamp = _instant(head.get("timestamp"))
    if not current or not stamp:
        raise ValueError("Missing index score or timestamp")

    indicators = {}
    for key, (primary, average) in INDICATORS.items():
        series = section(primary)
        updated = _instant(series.get("timestamp"))
        # Only the section rating measures sentiment. Point ratings in the
        # feed can describe the raw level (e.g. 7,000), not the indicator.
        indicators[key] = {
            "reading": _reading(series.get("score"), series.get("rating")),
            "updated_at": eastern_now(updated).isoformat() if updated else None,
            "history": _history(series),
            "average": _history(section(average)) if average else None,
        }
    return {
        **current,
        "updated_at": eastern_now(stamp).isoformat(),
        "comparisons": {key: _reading(head.get(key)) for key in
                        ("previous_close", "previous_1_week", "previous_1_month", "previous_1_year")},
        "history": _history(section("fear_and_greed_historical"), index=True),
        "indicators": indicators,
    }


def _fetch_report():
    response = requests.get(FEED, timeout=15, headers={
        "User-Agent": "PortfolioTrackingClient/1.0", "Accept": "application/json",
    })
    response.raise_for_status()
    return build_report(response.json())


def macro_fear_greed():
    body = request.get_json(silent=True)
    force = isinstance(body, dict) and body.get("force") is True
    with _lock:
        if not force and _cache["data"] and time.monotonic() < _cache["expires"]:
            return jsonify(_cache["data"])
        try:
            report = _fetch_report()
        except (requests.RequestException, ValueError):
            _cache["failed"] = True
            current_app.logger.warning("Could not refresh CNN Fear & Greed", exc_info=True)
            if _cache["data"]:
                return jsonify({**_cache["data"], "stale": True})
            return jsonify(error="CNN’s Fear & Greed Index is unavailable. Please try again later."), 502
        _cache.update(data=report, expires=time.monotonic() + 600, failed=False)
        return jsonify(report)


def register_routes(app_module):
    app_module.app.add_url_rule("/api/macro/fear-greed", view_func=macro_fear_greed, methods=["POST"])
