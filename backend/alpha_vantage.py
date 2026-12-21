"""Alpha Vantage: the user's own free key, used as a backup for analyst estimates.

Yahoo stays the first choice. This module is asked only when Yahoo returned no
earnings estimate for a stock, because the free plan allows 25 requests a day.
Requests are counted in the settings table so a restart cannot overspend the
day, and spaced out because the free plan also refuses bursts.

Like FRED, there is no bundled or environment key: free keys are licensed to
one person for personal use, so a validated key saved in the local database is
the only way to make a request. Alpha Vantage takes the key in the URL, so no
error raised here may include the request or the exception that carried it.
"""
from __future__ import annotations

import json
import math
import threading
import time
from datetime import date

import requests

from config import get_connection
from fred_provider import mask_token, token_hash


TOKEN_KEY = "alpha_vantage_api_key"
VALIDATED_HASH_KEY = "alpha_vantage_validated_key_hash"
USAGE_KEY = "alpha_vantage_usage"
PAID_PLAN_KEY = "alpha_vantage_paid_plan"
API_URL = "https://www.alphavantage.co/query"
KEY_URL = "https://www.alphavantage.co/support/#api-key"
PREMIUM_URL = "https://www.alphavantage.co/premium/"
TERMS_URL = "https://www.alphavantage.co/terms_of_service/"
DAILY_LIMIT = 25  # free plan only; paid plans are not counted against it

_CONFIG_TTL_SEC = 2.0
_MIN_GAP_SEC = 1.2
_config_lock = threading.Lock()
_config_cache = {"loaded_at": 0.0, "value": None}
# Held for a whole request, so parallel fundamentals workers take turns and
# the daily count is read and written by one of them at a time.
_request_lock = threading.Lock()
_last_request = [0.0]


class AlphaVantageError(RuntimeError):
    """A refused, exhausted or unreachable Alpha Vantage request."""

    def __init__(self, message, reason="request_failed"):
        super().__init__(message)
        self.reason = reason


def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


# ── Key ─────────────────────────────────────────────────────────────────────

def invalidate_config():
    """Make a saved Settings change effective on the next request."""
    with _config_lock:
        _config_cache.update(loaded_at=0.0, value=None)


def _load_config(force=False):
    now = time.monotonic()
    with _config_lock:
        cached = _config_cache.get("value")
        if not force and cached is not None and now - _config_cache["loaded_at"] < _CONFIG_TTL_SEC:
            return dict(cached)
    conn = get_connection()
    try:
        rows = {row["key"]: row["value"] for row in conn.execute(
            "SELECT key, value FROM settings WHERE key IN (?, ?, ?)",
            (TOKEN_KEY, VALIDATED_HASH_KEY, PAID_PLAN_KEY))}
    finally:
        conn.close()
    token = str(rows.get(TOKEN_KEY) or "").strip()
    validated_hash = str(rows.get(VALIDATED_HASH_KEY) or "").strip()
    value = {
        "token": token,
        "key_configured": bool(token),
        "key_valid": bool(token and validated_hash and token_hash(token) == validated_hash),
        "paid_plan": rows.get(PAID_PLAN_KEY) == "1",
    }
    with _config_lock:
        _config_cache.update(loaded_at=now, value=value)
    return dict(value)


def provider_config(force=False):
    """Key status for Settings and Data Health. Never includes the key."""
    config = _load_config(force=force)
    config["masked_key"] = mask_token(config.pop("token"))
    config["usage"] = usage()
    return config


def active_key() -> str | None:
    config = _load_config()
    return config["token"] if config["key_valid"] else None


# ── Daily allowance ─────────────────────────────────────────────────────────

def _read_usage(conn, today):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (USAGE_KEY,)).fetchone()
    try:
        saved = json.loads(row["value"]) if row else {}
    except (TypeError, ValueError):
        saved = {}
    if not isinstance(saved, dict) or saved.get("date") != today:
        return {"date": today, "used": 0, "limit_reached": False}
    return {"date": today, "used": int(_num(saved.get("used")) or 0),
            "limit_reached": bool(saved.get("limit_reached"))}


def _update_usage(used=0, limit_reached=None, reset=False):
    today = date.today().isoformat()
    conn = get_connection()
    try:
        state = {"date": today, "used": 0, "limit_reached": False} if reset else _read_usage(conn, today)
        state["used"] += used
        if limit_reached is not None:
            state["limit_reached"] = limit_reached
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                     (USAGE_KEY, json.dumps(state)))
        conn.commit()
    finally:
        conn.close()


def allow_again():
    """Forget today's "limit reached" answer. Called when the plan changes."""
    _update_usage(limit_reached=False)


def reset_usage():
    """Start a new count. Called when a different key is saved."""
    _update_usage(reset=True)


def usage() -> dict:
    """Today's count. ``limit`` and ``remaining`` are None on a paid plan,
    unless Alpha Vantage itself said the day is used up."""
    paid = _load_config()["paid_plan"]
    conn = get_connection()
    try:
        state = _read_usage(conn, date.today().isoformat())
    finally:
        conn.close()
    left = 0 if state["limit_reached"] else None if paid else max(0, DAILY_LIMIT - state["used"])
    return {"used": state["used"], "limit": None if paid else DAILY_LIMIT, "remaining": left,
            "limit_reached": state["limit_reached"]}


# ── Requests ────────────────────────────────────────────────────────────────

def _refusal(payload):
    """Alpha Vantage reports every problem with HTTP 200 and a message."""
    if not isinstance(payload, dict):
        return AlphaVantageError("Alpha Vantage returned an unreadable response.", "invalid_response")
    message = next((str(payload[k]) for k in ("Error Message", "Information", "Note") if payload.get(k)), None)
    if message is None:
        return None
    text = message.lower()
    # The message can quote the key back, so it is classified, never repeated.
    if "demo" in text and "api key" in text:
        return AlphaVantageError("That is Alpha Vantage's demo key. Enter your own free key.", "invalid_key")
    if "per day" in text or "daily" in text:
        return AlphaVantageError("Alpha Vantage's daily request limit has been reached.", "daily_limit")
    if "per second" in text or "per minute" in text or "frequency" in text or "spreading out" in text:
        return AlphaVantageError("Alpha Vantage asked for slower requests. Try again in a minute.", "too_fast")
    if "apikey" in text or "api key" in text:
        return AlphaVantageError("The key is invalid or missing.", "invalid_key")
    if "premium" in text:
        return AlphaVantageError("This data needs a paid Alpha Vantage plan.", "premium")
    return AlphaVantageError("Alpha Vantage has no data for this request.", "no_data")


def _request_json(function, symbol, token, *, count=True, timeout=15):
    with _request_lock:
        if count and usage()["remaining"] == 0:
            raise AlphaVantageError("Alpha Vantage's daily request limit has been reached.", "daily_limit")
        wait = _last_request[0] + _MIN_GAP_SEC - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            response = requests.get(API_URL, params={"function": function, "symbol": symbol, "apikey": token},
                                    timeout=timeout)
        except requests.RequestException:
            # "from None": the original exception text contains the key.
            raise AlphaVantageError("Could not reach Alpha Vantage.", "transport") from None
        finally:
            _last_request[0] = time.monotonic()
            if count:
                _update_usage(used=1)
        if response.status_code != 200:
            raise AlphaVantageError(f"Alpha Vantage returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError:
            raise AlphaVantageError("Alpha Vantage returned an unreadable response.", "invalid_response") from None
        error = _refusal(payload)
        if error:
            if count and error.reason == "daily_limit":
                _update_usage(limit_reached=True)
            raise error
        return payload


def validate_token(token: str) -> None:
    """Confirm a key with one small request; never stores it.

    A key that has already used up its day is genuine, so that answer passes.
    """
    token = str(token or "").strip()
    if not token:
        raise AlphaVantageError("Enter an Alpha Vantage API key first.", "invalid_key")
    if token.lower() == "demo":
        raise AlphaVantageError("That is Alpha Vantage's demo key. Enter your own free key.", "invalid_key")
    try:
        payload = _request_json("GLOBAL_QUOTE", "IBM", token, count=False)
    except AlphaVantageError as exc:
        if exc.reason == "daily_limit":
            return
        raise
    if not payload.get("Global Quote"):
        raise AlphaVantageError("Alpha Vantage did not confirm this key.", "invalid_response")


# ── Analyst estimates ───────────────────────────────────────────────────────

def parse_annual_estimates(payload, after_year=None, today: date | None = None) -> list[dict]:
    """Fiscal-year rows in the shape fundamentals.py stores: year, eps, revenue, analysts.

    ``after_year`` is the last fiscal year with reported statements. Without
    it, only fiscal years that have not ended yet are kept.
    """
    today = today or date.today()
    rows = {}
    for item in (payload or {}).get("estimates") or []:
        if str(item.get("horizon") or "").strip().lower() != "fiscal year":
            continue
        try:
            ends = date.fromisoformat(str(item.get("date"))[:10])
        except ValueError:
            continue
        if (ends.year <= after_year) if after_year else (ends < today):
            continue
        eps = _num(item.get("eps_estimate_average"))
        if eps is None:
            continue
        rows[ends.year] = dict(year=ends.year, eps=eps, revenue=_num(item.get("revenue_estimate_average")),
                               analysts=_num(item.get("eps_estimate_analyst_count")))
    return [rows[y] for y in sorted(rows)][:3]


def annual_estimates(symbol: str, after_year=None) -> list[dict]:
    """Upcoming fiscal-year estimates, or [] when Alpha Vantage has none."""
    token = active_key()
    symbol = str(symbol or "").strip().upper()
    # US-listed companies only: no indexes, currencies or Yahoo's foreign suffixes.
    if not token or not symbol or any(mark in symbol for mark in "^=."):
        return []
    try:
        payload = _request_json("EARNINGS_ESTIMATES", symbol, token)
    except AlphaVantageError as exc:
        if exc.reason == "no_data":
            return []
        raise
    return parse_annual_estimates(payload, after_year=after_year)
