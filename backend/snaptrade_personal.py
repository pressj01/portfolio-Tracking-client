"""SnapTrade Personal: the owner's own brokerage accounts, read-only.

A SnapTrade **Personal** API key (Client ID + Consumer Key) stands for its
owner, so it must never be put into an app given to anyone else. This module
is for the owner's copy run from source only:

- It refuses to load in a packaged app (``sys.frozen``), and every installer
  leaves it out. See docs/snaptrade-personal.md and AGENTS.md.
- The key is entered in Settings and kept only in the local database, like the
  app's other provider keys. Nothing here returns it, logs it or puts it in an
  error message; the browser side only ever sees a masked Client ID.
- Personal keys need no SnapTrade user: there is no ``registerSnapTradeUser``,
  ``userId`` or ``userSecret`` here, and none should be added.
- It reads accounts, balances, positions and connections. It never calls an
  order, trade or connection-changing endpoint, and nothing accepts a path
  from a caller.
- Only the **Owner's Schwab accounts** are used: an account must be on a
  Schwab connection *and* match (by its last digits, table ``broker_accounts``)
  a Schwab portfolio that is included in Owner. Everything else -- other
  brokerages, Schwab accounts of portfolios outside Owner such as Adam and
  Kayden, and Schwab accounts the app has never imported -- is skipped before
  its balances or positions are requested, and keeps working the old way.
- Prices: SnapTrade is only a **backup**. A price refresh asks it (see
  ``backup_prices``) only for an Owner Schwab holding that Tiingo and Yahoo
  could not price, and writes Schwab's price to that holding alone. It never
  replaces a provider's price, and never prices another portfolio's holding.
- Responses are turned into small view models and not stored. A failure in
  one account is reported for that account; nothing is filled in with
  made-up values.

The official SDK (``snaptrade-python-sdk``) is imported only when a request is
made, so the rest of the app, and its tests, run without it.
"""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from config import get_connection
from fred_provider import mask_token

if getattr(sys, "frozen", False):
    raise ImportError("SnapTrade Personal data is not part of customer builds")


CLIENT_ID_SETTING = "snaptrade_client_id"
CONSUMER_KEY_SETTING = "snaptrade_consumer_key"
ENABLED_SETTING = "snaptrade_enabled"
_SETTINGS = (CLIENT_ID_SETTING, CONSUMER_KEY_SETTING, ENABLED_SETTING)

KEY_URL = "https://dashboard.snaptrade.com/api-key"
CONNECTIONS_URL = "https://dashboard.snaptrade.com/"
SDK_PACKAGE = "snaptrade-python-sdk"

_TIMEOUT_SEC = 20
_MAX_WORKERS = 4
# A backup price older than this is not used: a weekend plus a holiday.
BACKUP_MAX_AGE_DAYS = 4


class SnapTradeError(RuntimeError):
    """A refused, failed or unreachable SnapTrade request. Safe to show."""


# ── Key and switch ──────────────────────────────────────────────────────────

def _config():
    conn = get_connection()
    try:
        rows = {row["key"]: str(row["value"] or "").strip() for row in conn.execute(
            f"SELECT key, value FROM settings WHERE key IN ({','.join('?' * len(_SETTINGS))})", _SETTINGS)}
    finally:
        conn.close()
    return {"client_id": rows.get(CLIENT_ID_SETTING, ""), "consumer_key": rows.get(CONSUMER_KEY_SETTING, ""),
            "enabled": rows.get(ENABLED_SETTING) == "1"}


def _write(pairs):
    conn = get_connection()
    try:
        conn.executemany("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", pairs)
        conn.commit()
    finally:
        conn.close()


def save_key(client_id, consumer_key):
    """Store the Personal key. Blank fields keep the saved ones."""
    saved = _config()
    client_id, consumer_key = str(client_id or "").strip(), str(consumer_key or "").strip()
    client_id, consumer_key = client_id or saved["client_id"], consumer_key or saved["consumer_key"]
    if not client_id or not consumer_key:
        raise SnapTradeError("Enter both your SnapTrade Client ID and Consumer Key.")
    if not re.fullmatch(r"[A-Za-z0-9_\-.]{4,128}", client_id):
        raise SnapTradeError("That does not look like a SnapTrade Client ID. Copy it without spaces.")
    if not re.fullmatch(r"[A-Za-z0-9_\-.+/=]{16,256}", consumer_key):
        raise SnapTradeError("That does not look like a SnapTrade Consumer Key. Copy it without spaces.")
    _write([(CLIENT_ID_SETTING, client_id), (CONSUMER_KEY_SETTING, consumer_key)])


def set_enabled(enabled: bool):
    _write([(ENABLED_SETTING, "1" if enabled else "0")])


def clear_key():
    conn = get_connection()
    try:
        conn.execute(f"DELETE FROM settings WHERE key IN ({','.join('?' * len(_SETTINGS))})", _SETTINGS)
        conn.commit()
    finally:
        conn.close()


def sdk_installed() -> bool:
    try:
        import snaptrade_client  # noqa: F401
    except ImportError:
        return False
    return True


def provider_config():
    """Status for Settings. Never includes the Consumer Key."""
    config = _config()
    configured = bool(config["client_id"] and config["consumer_key"])
    return {"key_configured": configured, "masked_client_id": mask_token(config["client_id"]),
            "enabled": config["enabled"], "ready": configured and config["enabled"],
            "sdk_installed": sdk_installed(), "sdk_package": SDK_PACKAGE,
            "key_url": KEY_URL, "connections_url": CONNECTIONS_URL}


# ── SDK calls ───────────────────────────────────────────────────────────────

def _client():
    config = _config()
    if not config["client_id"] or not config["consumer_key"]:
        raise SnapTradeError("Save your SnapTrade Personal key in Settings first.")
    try:
        from snaptrade_client import SnapTrade, SnapTradeAuth
    except ImportError:
        raise SnapTradeError(f"The SnapTrade SDK is not installed. Run: py -m pip install {SDK_PACKAGE}") from None
    return SnapTrade(auth=SnapTradeAuth.personal_api_key(
        consumer_key=config["consumer_key"], client_id=config["client_id"]))


def _plain(value):
    """SDK schema objects to plain JSON values."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if hasattr(value, "is_none") and value.is_none():
        return None
    if hasattr(value, "is_true"):
        return bool(value.is_true())
    if isinstance(value, str):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return str(value)


def _body(response):
    raw = getattr(getattr(response, "response", None), "data", None)
    if raw:
        try:
            return json.loads(raw)
        except (TypeError, ValueError):
            pass
    return _plain(getattr(response, "body", None))


def _call(what, fn, **kwargs):
    """One SDK call. Errors say what failed and the HTTP status, never the response body."""
    try:
        return _body(fn(timeout=_TIMEOUT_SEC, **kwargs))
    except SnapTradeError:
        raise
    except Exception as exc:  # the SDK raises ApiException and urllib3 errors
        status = getattr(exc, "status", None)
        if status in (401, 403):
            raise SnapTradeError("SnapTrade did not accept the saved key. Check it in Settings.") from None
        if status == 429:
            raise SnapTradeError(f"SnapTrade is rate limiting requests for {what}. Wait a minute and refresh.") from None
        if status:
            raise SnapTradeError(f"SnapTrade could not return {what} (HTTP {status}).") from None
        raise SnapTradeError(f"Could not reach SnapTrade for {what}.") from None


# ── View models ─────────────────────────────────────────────────────────────

def _num(value):
    if value is None or value == "":
        return None
    try:
        number = float(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        return None
    return number


def _money(item):
    if not isinstance(item, Mapping):
        return None
    amount = _num(item.get("amount"))
    if amount is None:
        return None
    return {"amount": amount, "currency": item.get("currency") or None}


def is_schwab(brokerage) -> bool:
    """True for SnapTrade's Schwab brokerage (slug ``SCHWAB``), by slug or name."""
    brokerage = brokerage if isinstance(brokerage, Mapping) else {}
    return any("schwab" in str(brokerage.get(field) or "").lower() for field in ("slug", "name", "display_name"))


def normalize_connection(raw):
    brokerage = raw.get("brokerage") if isinstance(raw.get("brokerage"), Mapping) else {}
    return {"id": raw.get("id"), "name": brokerage.get("display_name") or brokerage.get("name") or raw.get("name"),
            "schwab": is_schwab(brokerage),
            "disabled": bool(raw.get("disabled")), "disabled_date": raw.get("disabled_date")}


def _digits(value):
    return re.sub(r"\D", "", str(value or ""))


def schwab_account_links():
    """[{profile_id, profile_name, ref, label, in_owner}] for every Schwab account link.

    ``ref`` is the last digits the Schwab imports recorded (broker_accounts);
    never a full account number. ``in_owner`` is True only for a Schwab
    portfolio included in Owner. Links outside Owner are kept so that a match
    can be checked against them (see match_owner_account).
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT b.account_ref AS ref, b.label AS label, p.id AS profile_id, p.name AS profile_name, "
            "(p.id != 1 AND p.include_in_owner = 1 AND LOWER(COALESCE(p.broker_source, '')) = 'schwab') AS in_owner "
            "FROM broker_accounts b JOIN profiles p ON p.id = b.profile_id "
            "WHERE b.broker = 'schwab' ORDER BY p.display_order, p.id").fetchall()
    finally:
        conn.close()
    return [{**dict(row), "in_owner": bool(row["in_owner"])} for row in rows if len(_digits(row["ref"])) >= 3]


def owner_schwab_accounts(links=None):
    """The Schwab account links of portfolios in Owner."""
    return [link for link in (schwab_account_links() if links is None else links) if link["in_owner"]]


def match_owner_account(masked_number, links):
    """The Owner portfolio's link for this masked number, or None.

    Every Schwab link whose recorded digits end the number is a candidate,
    whether or not its portfolio is in Owner. The account is used only when
    all candidates belong to one portfolio and that portfolio is in Owner:
    ``...2111`` with links ``111`` (Owner) and ``2111`` (outside Owner) is
    refused, never handed to the Owner portfolio.
    """
    digits = _digits(masked_number)
    if len(digits) < 3:
        return None
    found = [link for link in links if digits.endswith(_digits(link["ref"]))]
    if not found or len({link["profile_id"] for link in found}) != 1 or not all(l.get("in_owner") for l in found):
        return None
    return max(found, key=lambda link: len(_digits(link["ref"])))


def normalize_account(raw, connections, owner_account=None):
    connection = connections.get(raw.get("connection_id")) or {}
    owner_account = owner_account or {}
    return {
        "id": raw.get("id"),
        "profile_id": owner_account.get("profile_id"),
        "portfolio": owner_account.get("profile_name"),
        "name": raw.get("display_name") or raw.get("raw_type") or "Account",
        "masked_number": raw.get("masked_account_number"),
        "institution": connection.get("name") or raw.get("institution_id"),
        "connection_disabled": bool(connection.get("disabled")),
        "status": raw.get("status"),
        "is_paper": bool(raw.get("is_paper")),
        "cash_or_margin": raw.get("cash_or_margin"),
        "listed_value": _money(raw.get("net_value")),
    }


def normalize_balances(raw):
    raw = raw if isinstance(raw, Mapping) else {}
    freshness = raw.get("data_freshness") if isinstance(raw.get("data_freshness"), Mapping) else {}
    return {
        "net_value": _money(raw.get("net_value")),
        "cash": [m for m in (_money(c) for c in raw.get("cash") or []) if m],
        "buying_power": [dict(m, basis=b.get("basis")) for b in raw.get("buying_power") or []
                         if isinstance(b, Mapping) and (m := _money(b))],
        "as_of": freshness.get("as_of") or raw.get("as_of"),
    }


# Kinds whose price is per unit held. Options and futures are priced per
# underlying unit (times ``multiplier``); bonds are usually quoted per 100 of
# face value. Their market value is left blank unless it can be worked out.
_PER_UNIT_KINDS = {"stock", "etf", "mutualfund", "cef", "adr", "preferred_stock", "crypto", "cash", "other"}
_MULTIPLIER_KINDS = {"option", "future", "future_option"}


def _market_value(instrument, units, price):
    if units is None or price is None:
        return None
    kind = str(instrument.get("kind") or "").lower()
    if kind in _MULTIPLIER_KINDS:
        multiplier = _num(instrument.get("multiplier"))
        return units * price * multiplier if multiplier else None
    if kind in _PER_UNIT_KINDS or not kind:
        return units * price
    return None


def normalize_position(raw):
    instrument = raw.get("instrument") if isinstance(raw.get("instrument"), Mapping) else {}
    units, price, cost = _num(raw.get("units")), _num(raw.get("price")), _num(raw.get("cost_basis"))
    return {
        "symbol": instrument.get("symbol") or instrument.get("raw_symbol") or instrument.get("description") or "?",
        "description": instrument.get("description"),
        "kind": instrument.get("kind"),
        "units": units,
        "price": price,
        "market_value": _market_value(instrument, units, price),
        "cost_basis": cost,
        "currency": raw.get("currency") or instrument.get("currency") or None,
        "cash_equivalent": bool(raw.get("cash_equivalent")),
    }


def normalize_positions(raw):
    raw = raw if isinstance(raw, Mapping) else {}
    freshness = raw.get("data_freshness") if isinstance(raw.get("data_freshness"), Mapping) else {}
    return {"positions": [normalize_position(p) for p in raw.get("results") or [] if isinstance(p, Mapping)],
            "as_of": freshness.get("as_of") or raw.get("as_of")}


# ── Snapshot ────────────────────────────────────────────────────────────────

def _owner_accounts(client):
    """Connections, and the SnapTrade accounts that belong to Owner's Schwab portfolios."""
    # Required: without the connections there is no telling which accounts are Schwab.
    raw_connections = _call("your connections", client.connections.list_brokerage_authorizations)
    connections = {c["id"]: c for c in (normalize_connection(r) for r in raw_connections or []
                                        if isinstance(r, Mapping))}
    raw_accounts = _call("your accounts", client.account_information.list_all_user_accounts)
    results = raw_accounts.get("results") if isinstance(raw_accounts, Mapping) else raw_accounts
    investment = [a for a in results or []
                  if isinstance(a, Mapping) and a.get("kind", "investment") == "investment" and a.get("id")]
    schwab = [a for a in investment if (connections.get(a.get("connection_id")) or {}).get("schwab")]
    links = schwab_account_links()
    matched = [(a, match_owner_account(a.get("masked_account_number"), links)) for a in schwab]
    return {"connections": connections, "investment": investment, "schwab": schwab,
            "owner_accounts": owner_schwab_accounts(links), "links": links,
            "accounts": [normalize_account(a, connections, owner) for a, owner in matched if owner]}


def _account_detail(client, account):
    """Balances and positions for one account. Each part fails on its own."""
    detail = {"balances": None, "positions": None, "errors": []}
    try:
        detail["balances"] = normalize_balances(_call(
            f"balances for {account['name']}", client.account_information.get_account_balances_v2,
            account_id=account["id"]))
    except SnapTradeError as exc:
        detail["errors"].append(str(exc))
    try:
        detail["positions"] = normalize_positions(_call(
            f"positions for {account['name']}", client.account_information.get_all_account_positions,
            account_id=account["id"]))
    except SnapTradeError as exc:
        detail["errors"].append(str(exc))
    return {**account, **detail}


def snapshot():
    """The Owner's Schwab accounts: balances, positions and connection problems, fetched now.

    Every other account is counted but never fetched.
    Raises SnapTradeError only when nothing can be shown at all.
    """
    config = _config()
    if not config["enabled"]:
        raise SnapTradeError("SnapTrade is turned off in Settings.")
    client = _client()
    retrieved_at = datetime.now(timezone.utc).isoformat()

    found = _owner_accounts(client)
    connections, investment, schwab = found["connections"], found["investment"], found["schwab"]
    owner_accounts, accounts = found["owner_accounts"], found["accounts"]

    with ThreadPoolExecutor(max_workers=_MAX_WORKERS) as pool:
        accounts = list(pool.map(lambda a: _account_detail(client, a), accounts))

    return {
        "retrieved_at": retrieved_at,
        "accounts": accounts,
        "owner_portfolios": sorted({a["profile_name"] for a in owner_accounts}),
        "skipped_other_brokerages": len(investment) - len(schwab),
        "skipped_not_owner": len(schwab) - len(accounts),
        "broken_connections": [c for c in connections.values() if c["schwab"] and c["disabled"]],
        "partial": any(a["errors"] for a in accounts),
    }


# ── Backup prices ───────────────────────────────────────────────────────────

def _symbol_key(symbol):
    """BRK/B, BRK.B and BRK-B are one symbol."""
    return re.sub(r"[^A-Z0-9]", "", str(symbol or "").upper())


def _as_of(value):
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def backup_prices(holdings, now=None):
    """Schwab's price for Owner Schwab holdings that no market-data provider priced.

    ``holdings`` is an iterable of ``(profile_id, ticker)``. Returns
    ``({(profile_id, ticker): {"price", "as_of"}}, note)``. Only these are priced:

    - holdings of a Schwab portfolio included in Owner, from the SnapTrade
      account matched to that same portfolio (match_owner_account);
    - on a working connection, with SnapTrade data no older than
      BACKUP_MAX_AGE_DAYS;
    - priced per unit (stocks, ETFs, funds, ...; not options or bonds) in USD.

    Never raises: ``note`` says, safely, why nothing or only part was priced.
    """
    wanted = {(int(pid), str(ticker)) for pid, ticker in holdings}
    config = _config()
    if not wanted or not config["enabled"] or not config["client_id"] or not config["consumer_key"]:
        return {}, None
    links = schwab_account_links()
    owner_pids = {link["profile_id"] for link in links if link["in_owner"]}
    wanted = {(pid, ticker) for pid, ticker in wanted if pid in owner_pids}
    if not wanted:
        return {}, None

    now = now or datetime.now(timezone.utc)
    notes, found = [], {}
    try:
        client = _client()
        accounts = _owner_accounts(client)["accounts"]
    except SnapTradeError as exc:
        return {}, str(exc)

    for account in accounts:
        tickers = {ticker for pid, ticker in wanted if pid == account["profile_id"]}
        if not tickers:
            continue
        if account["connection_disabled"]:
            notes.append(f"{account['portfolio']}: the Schwab connection is broken, so its prices were not used.")
            continue
        try:
            positions = normalize_positions(_call(
                f"positions for {account['portfolio']}", client.account_information.get_all_account_positions,
                account_id=account["id"]))
        except SnapTradeError as exc:
            notes.append(str(exc))
            continue
        as_of = _as_of(positions["as_of"])
        if as_of is None or (now - as_of).days >= BACKUP_MAX_AGE_DAYS:
            notes.append(f"{account['portfolio']}: SnapTrade's data is too old to use.")
            continue
        prices = {}
        for position in positions["positions"]:
            if (str(position["kind"] or "").lower() in _PER_UNIT_KINDS and position["price"]
                    and position["price"] > 0 and str(position["currency"] or "").upper() == "USD"):
                prices[_symbol_key(position["symbol"])] = position["price"]
        for ticker in tickers:
            price = prices.get(_symbol_key(ticker))
            if price:
                found[(account["profile_id"], ticker)] = {"price": price, "as_of": as_of.date().isoformat()}
    return found, " ".join(notes) or None
