"""E*TRADE: the user's own API key, read-only, as a backup for Yahoo's options data.

What this module can ask for is fixed in ``_DATA_PATHS``: quotes, option
expirations and option chains. An E*TRADE key can also see accounts and place
orders, so nothing here accepts a path from a caller and there is no account or
order code in the app.

Sign-in is OAuth 1.0a. The user signs in on E*TRADE's own page, copies the code
it shows, and pastes it into Settings. The resulting access is held in memory
only: it is never written to the database (or its backups), and E*TRADE ends it
at midnight Eastern anyway. The consumer key and secret are stored locally like
the app's other provider keys; they cannot reach an account without a sign-in.

Sandbox keys return E*TRADE's made-up sample data. They can be used to test the
sign-in, but ``ready()`` is False for them so samples never reach a screen.

Customer builds leave this module out until E*TRADE approves a Vendor key; see
docs/etrade-customer-builds.md. Callers treat a failed import as "no E*TRADE".
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sys
import threading
import time
import xml.etree.ElementTree as ET
from datetime import date
from types import SimpleNamespace
from urllib.parse import parse_qs, quote

import requests

from config import get_connection
from fred_provider import mask_token
from market_calendar import eastern_now

if getattr(sys, "frozen", False):
    raise ImportError("E*TRADE data is not part of customer builds")


KEY_SETTING = "etrade_consumer_key"
SECRET_SETTING = "etrade_consumer_secret"
ENVIRONMENT_SETTING = "etrade_environment"
LIVE, SANDBOX = "live", "sandbox"
KEY_URL = "https://developer.etrade.com/getting-started"

_OAUTH_BASE = "https://api.etrade.com/oauth/"
_AUTHORIZE_URL = "https://us.etrade.com/e/t/etws/authorize"
_DATA_BASE = {LIVE: "https://api.etrade.com/v1/market/", SANDBOX: "https://apisb.etrade.com/v1/market/"}
_DATA_PATHS = {"quote": "quote/{symbol}", "expirations": "optionexpiredate", "chain": "optionchains"}

_REQUEST_TOKEN_SEC = 5 * 60       # E*TRADE: the sign-in page must be used within 5 minutes
_IDLE_RENEW_SEC = 110 * 60        # E*TRADE: access goes inactive after 2 idle hours
_MIN_GAP_SEC = 0.3                # its request limits are not in the public docs, so stay gentle

_lock = threading.RLock()
_session: dict | None = None      # {token, secret, environment, day, used}
_pending: dict | None = None      # {token, secret, environment, at}
_last_request = 0.0


class ETradeError(RuntimeError):
    """A refused, expired or unreachable E*TRADE request. Safe to show."""


# ── Key ─────────────────────────────────────────────────────────────────────

def _config():
    conn = get_connection()
    try:
        rows = {row["key"]: str(row["value"] or "").strip() for row in conn.execute(
            "SELECT key, value FROM settings WHERE key IN (?, ?, ?)",
            (KEY_SETTING, SECRET_SETTING, ENVIRONMENT_SETTING))}
    finally:
        conn.close()
    return {"key": rows.get(KEY_SETTING, ""), "secret": rows.get(SECRET_SETTING, ""),
            "environment": SANDBOX if rows.get(ENVIRONMENT_SETTING) == SANDBOX else LIVE}


def save_key(key, secret, environment):
    """Store a key pair. A blank key or secret keeps the saved one."""
    saved = _config()
    key, secret = str(key or "").strip(), str(secret or "").strip()
    if bool(key) != bool(secret):
        raise ETradeError("Enter both the key and the secret. They belong together.")
    key, secret = key or saved["key"], secret or saved["secret"]
    if not key:
        raise ETradeError("Enter your E*TRADE key and secret first.")
    if not re.fullmatch(r"[A-Za-z0-9]{16,128}", key) or not re.fullmatch(r"[A-Za-z0-9]{16,128}", secret):
        raise ETradeError("That does not look like an E*TRADE key and secret. Copy each one without spaces or punctuation.")
    if environment not in (LIVE, SANDBOX):
        raise ETradeError("Choose a live or a sandbox key.")
    conn = get_connection()
    try:
        conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", [
            (KEY_SETTING, key), (SECRET_SETTING, secret), (ENVIRONMENT_SETTING, environment)])
        conn.commit()
    finally:
        conn.close()
    if (key, secret, environment) != (saved["key"], saved["secret"], saved["environment"]):
        _forget()


def clear_key():
    sign_out()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM settings WHERE key IN (?, ?, ?)", (KEY_SETTING, SECRET_SETTING, ENVIRONMENT_SETTING))
        conn.commit()
    finally:
        conn.close()


def provider_config():
    """Status for Settings and Data Health. Never includes the key, secret or tokens."""
    config = _config()
    return {"key_configured": bool(config["key"] and config["secret"]), "masked_key": mask_token(config["key"]),
            "environment": config["environment"], "signed_in": signed_in(), "ready": ready(), "key_url": KEY_URL}


# ── Signing ─────────────────────────────────────────────────────────────────

def _enc(value):
    return quote(str(value), safe="~")


def _signature(url, params, consumer_secret, token_secret=""):
    """OAuth 1.0a HMAC-SHA1 over a GET request."""
    pairs = "&".join(f"{k}={v}" for k, v in sorted((_enc(k), _enc(v)) for k, v in params.items()))
    base = "&".join(("GET", _enc(url), _enc(pairs)))
    digest = hmac.new(f"{_enc(consumer_secret)}&{_enc(token_secret)}".encode(), base.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def _signed_get(url, config, query=None, token="", token_secret="", **extra):
    global _last_request
    query = query or {}
    oauth = {"oauth_consumer_key": config["key"], "oauth_timestamp": str(int(time.time())),
             "oauth_nonce": secrets.token_hex(16), "oauth_signature_method": "HMAC-SHA1", **extra}
    if token:
        oauth["oauth_token"] = token
    oauth["oauth_signature"] = _signature(url, {**query, **oauth}, config["secret"], token_secret)
    header = 'OAuth realm="",' + ",".join(f'{k}="{_enc(v)}"' for k, v in sorted(oauth.items()))
    full = url + ("?" + "&".join(f"{_enc(k)}={_enc(v)}" for k, v in query.items()) if query else "")
    wait = _last_request + _MIN_GAP_SEC - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    try:
        # No redirects: a signed header must not follow one to another host.
        return requests.get(full, headers={"Authorization": header}, timeout=15, allow_redirects=False)
    except requests.RequestException:
        raise ETradeError("Could not reach E*TRADE.") from None
    finally:
        _last_request = time.monotonic()


# ── Sign-in ─────────────────────────────────────────────────────────────────

def _forget():
    global _session, _pending
    with _lock:
        _session = _pending = None


def signed_in() -> bool:
    session = _session
    return bool(session and session["day"] == eastern_now().date())


def ready() -> bool:
    """True when E*TRADE can supply real market data right now."""
    session = _session
    return bool(session and session["environment"] == LIVE and signed_in())


def _token_pair(response, refusal):
    values = parse_qs(response.text) if response.status_code == 200 else {}
    token, secret = (values.get(name, [""])[0] for name in ("oauth_token", "oauth_token_secret"))
    if not token or not secret:
        raise ETradeError(refusal)
    return token, secret


def begin_sign_in() -> str:
    """Start a sign-in and return the E*TRADE page the user must open."""
    global _pending
    config = _config()
    if not config["key"] or not config["secret"]:
        raise ETradeError("Save your E*TRADE key and secret first.")
    with _lock:
        token, secret = _token_pair(
            _signed_get(_OAUTH_BASE + "request_token", config, oauth_callback="oob"),
            "E*TRADE did not accept this key and secret. A new live key works only after E*TRADE approves it.")
        _pending = {"token": token, "secret": secret, "environment": config["environment"], "at": time.monotonic()}
    return f"{_AUTHORIZE_URL}?key={_enc(config['key'])}&token={_enc(token)}"


def finish_sign_in(code):
    """Exchange the code from E*TRADE's page for today's access."""
    global _session, _pending
    code = str(code or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9]{3,20}", code):
        raise ETradeError("Enter the code E*TRADE showed after you signed in.")
    with _lock:
        pending = _pending
        if not pending or time.monotonic() - pending["at"] > _REQUEST_TOKEN_SEC:
            _pending = None
            raise ETradeError("That sign-in ran out of time. Start again and enter the code within five minutes.")
        token, secret = _token_pair(
            _signed_get(_OAUTH_BASE + "access_token", _config(), token=pending["token"],
                        token_secret=pending["secret"], oauth_verifier=code),
            "E*TRADE did not accept that code. Start the sign-in again.")
        _pending = None
        _session = {"token": token, "secret": secret, "environment": pending["environment"],
                    "day": eastern_now().date(), "used": time.monotonic()}


def sign_out():
    """End access here and, when possible, at E*TRADE."""
    with _lock:
        session = _session
        if session and signed_in():
            try:
                _signed_get(_OAUTH_BASE + "revoke_access_token", _config(), token=session["token"],
                            token_secret=session["secret"])
            except ETradeError:
                pass
        _forget()


# ── Market data ─────────────────────────────────────────────────────────────

def _symbol(ticker):
    """Yahoo's spelling to E*TRADE's: ^SPX -> SPX, BRK-B -> BRK.B."""
    symbol = str(ticker or "").strip().upper().lstrip("^").replace("-", ".")
    if not re.fullmatch(r"[A-Z0-9]{1,6}(\.[A-Z]{1,2})?", symbol):
        raise ETradeError(f"E*TRADE has no data for {ticker}.")
    return symbol


def _market(kind, symbol, **query):
    with _lock:
        session = _session
        if not session or not signed_in():
            raise ETradeError("Sign in to E*TRADE again in Settings. Its access ends every night.")
        config, auth = _config(), {"token": session["token"], "token_secret": session["secret"]}
        if time.monotonic() - session["used"] > _IDLE_RENEW_SEC:
            _signed_get(_OAUTH_BASE + "renew_access_token", config, **auth)
        path = _DATA_PATHS[kind]
        if "{symbol}" not in path:
            query = {"symbol": symbol, **query}
        response = _signed_get(_DATA_BASE[session["environment"]] + path.format(symbol=symbol), config, query, **auth)
        session["used"] = time.monotonic()
        if response.status_code == 401:
            _forget()
            raise ETradeError("E*TRADE ended the sign-in. Sign in again in Settings.")
    if response.status_code != 200:
        raise ETradeError(f"E*TRADE has no {'quote' if kind == 'quote' else 'options data'} for {symbol} right now.")
    try:
        return ET.fromstring(response.content)
    except ET.ParseError:
        raise ETradeError("E*TRADE returned an unreadable response.") from None


def _number(node, path):
    try:
        return float(node.findtext(path))
    except (TypeError, ValueError):
        return None


def expirations(ticker) -> list[str]:
    root = _market("expirations", _symbol(ticker), expiryType="ALL")
    today, found = eastern_now().date(), set()
    for node in root.iter("ExpirationDate"):
        try:
            day = date(*(int(node.findtext(part)) for part in ("year", "month", "day")))
        except (TypeError, ValueError):
            continue
        if day >= today:
            found.add(day.isoformat())
    return sorted(found)


def last_price(ticker):
    return _number(_market("quote", _symbol(ticker), detailFlag="ALL"), ".//All/lastTrade")


def option_chain(ticker, expiration):
    """One expiration as yfinance-shaped ``calls`` and ``puts`` frames, plus ``delayed``."""
    import pandas as pd

    day = date.fromisoformat(expiration)
    root = _market("chain", _symbol(ticker), expiryYear=day.year, expiryMonth=f"{day.month:02d}",
                   expiryDay=f"{day.day:02d}", includeWeekly="true", priceType="ALL")
    # E*TRADE can answer with its nearest expiration. Never show one as another.
    selected = root.find("SelectedED")
    if selected is not None:
        answered = tuple(_number(selected, part) for part in ("year", "month", "day"))
        if None not in answered and answered != (day.year, day.month, day.day):
            raise ETradeError(f"E*TRADE has no {expiration} options for {_symbol(ticker)}.")
    columns = {"strike": "strikePrice", "bid": "bid", "ask": "ask", "lastPrice": "lastPrice",
               "volume": "volume", "openInterest": "openInterest", "impliedVolatility": "OptionGreeks/iv"}

    def frame(side):
        rows = [{name: _number(node, path) for name, path in columns.items()} for node in root.iter(side)]
        return pd.DataFrame([r for r in rows if r["strike"]], columns=list(columns))

    calls, puts = frame("Call"), frame("Put")
    if calls.empty and puts.empty:
        raise ETradeError(f"E*TRADE has no {expiration} options for {_symbol(ticker)}.")
    return SimpleNamespace(calls=calls, puts=puts,
                           delayed=str(root.findtext("quoteType") or "").strip().upper() != "REALTIME")
