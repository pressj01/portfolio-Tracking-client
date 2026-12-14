import os
import re
import sys
import time
import threading
import sqlite3
import json
import hashlib
import datetime
import calendar
import statistics
from functools import wraps
from html.parser import HTMLParser

# Ensure backend directory is on the Python path so sibling imports work
# regardless of the working directory (e.g. when launched from project root).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Folder app.py lives in (as os.path.dirname(__file__) gives it). Code split
# out to routes/ reads it from here: its own __file__ is in routes/.
_BACKEND_DIR = os.path.dirname(__file__)

import math
import bisect
import pandas as pd
import urllib.parse
import urllib.request
from flask import Flask, request, jsonify, session, send_file, has_app_context
from flask import g as _flask_g
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from nav_assessment_service import (
    REGISTRY as NAV_REFERENCE_REGISTRY,
    VERSION as NAV_ASSESSMENT_VERSION,
    WINDOWS as NAV_ASSESSMENT_WINDOWS,
    build_payload as build_nav_assessment,
    guidance as nav_guidance,
    reference_plan as nav_reference_plan,
    validate_choice as validate_nav_reference_choice,
    validate_strategy_answer as validate_nav_strategy_answer,
)
from nav_auto_guidance import name_says_option_income, summarize_option_holdings
from nav_price_screen import reference_price_index
import neos_nav_source
import secrets
import uuid
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename
import api_security


def _sanitize_nan(obj):
    """Recursively replace NaN/Infinity with None so output is valid JSON."""
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {k: _sanitize_nan(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_nan(v) for v in obj]
    return obj


class NanSafeJSONProvider(DefaultJSONProvider):
    def dumps(self, obj, **kwargs):
        kwargs.setdefault("allow_nan", False)
        return super().dumps(_sanitize_nan(obj), **kwargs)
from config import get_connection, DB_PATH
import fred_provider
from license_manager import register_routes as register_license_routes
from database import ensure_tables_exist, expand_owner_rollup_profile_ids
from db_backup import remove_sidecars, sqlite_backup, sqlite_restore
from snowball_assign import apply_snowball_assignment, ensure_snowball_category
from transaction_identity import (
    equity_identity,
    equity_identity_hash,
    insert_equity_transaction,
    refresh_transaction_dedupe_hash,
    stored_equity_hash,
    transactions_have_dedupe_hash,
)
from cash_flow import (
    HOLDING_SCENARIO_PROFILES,
    OPTION_INCOME_TICKERS,
    backfill_owner_subaccount_sources as _backfill_owner_subaccount_sources,
    CARRY_CHANGE_FIELDS as _CASH_FLOW_CARRY_CHANGE_FIELDS,
    carry_eligible_profiles as _cash_flow_carry_eligible_profiles,
    carry_source_profile_id as _cash_flow_carry_source_profile_id,
    carry_target_state as _cash_flow_carry_target_state,
    linked_copies as _cash_flow_linked_copies,
    build_plan_export as _build_cash_flow_export,
    classify_holding_scenario_type as _classify_cash_flow_holding,
    expand_plan as _expand_cash_flow_plan,
    get_or_create_default_plan as _get_or_create_default_cash_flow_plan,
    import_signature as _cash_flow_import_signature,
    items_to_csv as _cash_flow_items_to_csv,
    money_to_cents as _cash_flow_money_to_cents,
    next_bill_schedule as _next_cash_flow_bill,
    past_due_dates as _cash_flow_past_due_dates,
    parse_import_document as _parse_cash_flow_import,
    parse_month as _parse_cash_flow_month,
    portfolio_scenario_assumptions as _cash_flow_scenario_assumptions,
    resolve_source_plan_id as _resolve_cash_flow_source,
    serialize_item as _serialize_cash_flow_item,
    serialize_plan as _serialize_cash_flow_plan,
    settings_for_plan as _cash_flow_settings_for_plan,
    simulate_sustainability as _simulate_cash_flow_sustainability,
    validate_import_entries as _validate_cash_flow_import_entries,
    validate_item_payload as _validate_cash_flow_item,
)
from import_data import (
    import_from_excel, import_from_upload,
    import_weekly_payouts, import_monthly_payouts,
    import_monthly_payout_tickers,
    import_multi_excel, import_multi_upload,
)
from normalize import (
    populate_holdings,
    populate_dividends,
    populate_income_tracking,
    populate_pillar_weights,
    snapshot_nav,
)
from transaction_import import (
    PARSERS as TXN_PARSERS,
    TICKER_RE as _IMPORT_TICKER_RE,
    clean_security_description,
    fidelity_401k_investment_key,
    is_cusip as _is_bond_cusip,
    is_schwab_dividend_action,
    normalize_parsed_tickers,
)
import tax_report
import records_check
import tax_loss
from options_api import register_routes as register_options_routes
from option_dashboard import register_routes as register_option_dashboard_routes
from diversification import (
    bootstrap as bootstrap_diversification,
    register_routes as register_diversification_routes,
)
from sector_exposure import register_routes as register_sector_exposure_routes
from financial_news import register_routes as register_financial_news_routes
from etf_overlap import register_routes as register_etf_overlap_routes
from consolidation import (
    best_return_ticker, cluster_name, compare_returns, flag_partial_periods,
    period_total_return, return_inputs, unique_names,
)
from live_quote import register_routes as register_live_quote_routes
from option_iv_history import collect_daily_iv_rank, pending_iv_collector_tickers
from option_trade_tracker import (
    expired_open_legs,
    open_option_liquidating_value,
    realized_option_income,
    register_routes as register_option_trade_routes,
    _option_trade_read_scope,
)
from put_scanner import register_routes as register_put_scanner_routes
from call_scanner import register_routes as register_call_scanner_routes
from bear_put_spread_scanner import register_routes as register_bear_put_spread_scanner_routes
from bull_put_spread_scanner import register_routes as register_bull_put_spread_scanner_routes
from bear_call_spread_scanner import register_routes as register_bear_call_spread_scanner_routes
from iron_condor_scanner import register_routes as register_iron_condor_scanner_routes
from put_condor_scanner import register_routes as register_put_condor_scanner_routes
from unbalanced_put_condor_scanner import register_routes as register_unbalanced_put_condor_scanner_routes
from unbalanced_butterfly_scanner import register_routes as register_unbalanced_butterfly_scanner_routes
from four_eight_eight_scanner import register_routes as register_four_eight_eight_scanner_routes
from road_trip_butterfly_scanner import register_routes as register_road_trip_butterfly_scanner_routes
from sixty_forty_twenty_fly_scanner import register_routes as register_sixty_forty_twenty_fly_scanner_routes
from asymmetrical_iron_condor_scanner import register_routes as register_asymmetrical_iron_condor_scanner_routes
from iron_butterfly_scanner import register_routes as register_iron_butterfly_scanner_routes
from general_option_scanner import register_routes as register_general_option_scanner_routes
from market_symbols import (
    accounting_aliases_for_ticker as _accounting_aliases_for_ticker,
    accounting_symbol_for_ticker as _accounting_symbol_for_ticker,
    stored_symbol_for_ticker as _stored_symbol_for_ticker,
    yahoo_symbol_for_ticker as _yahoo_symbol_for_ticker,
)
from market_calendar import (
    is_nyse_trading_day,
    nyse_closure_reason,
    eastern_now,
    market_has_closed,
    nyse_session_close_hour,
)
from nav_history import activity_flows, build_nav_history_payload, dividend_outflows, flow_coverage_gaps
from refresh_sessions import (
    QUOTE_URL as _YAHOO_QUOTE_URL,
    align_to_sessions,
    apply_extended_prices,
    closes_by_session,
    current_sessions,
    on_nyse_calendar,
)
from dividend_ledger import build_ledger as build_dividend_ledger, week_start_for
from distribution_analysis import (
    ESTIMATE_SOURCES as DISTRIBUTION_ESTIMATE_SOURCES,
    analyze_distribution_market,
    build_distribution_history,
)
from drip_ledger import (
    FIT_MARKET_BENCHMARK,
    FIT_MARKET_RATES,
    apply_reinvest_evidence,
    build_drip_ledger,
    build_model_drip_ledger,
    detect_reinvest_evidence,
    evaluate_drip_fit,
    fit_window_start as drip_fit_window_start,
    ledger_candidates as drip_ledger_candidates,
    model_ledger_candidates as drip_model_ledger_candidates,
    parse_range as parse_drip_ledger_range,
)
from model_distributions import (
    build_model_distribution_history,
    model_holding_rows,
    model_payment_records,
    model_positions,
    observed_pay_lags,
)
from dividend_safety import (
    apply_nav_coverage_overlay,
    get_dividend_safety_for_holdings,
    summarize_dividend_safety,
)
from accumulation_sim import refine_scenario_type, run_accumulation_comparison
import yahoo_gateway
import market_data_provider
import split_check

# yfinance stashes each download's frames in a module-level dict keyed by ticker
# ALONE (yfinance.shared._DFS) — the date range is not part of the key. Two
# yf.download calls running concurrently for overlapping tickers therefore read
# each other's frames: ask for the Dashboard's 6M window while a 1Y download is
# still in flight and BOTH come back holding the 1Y frame, so the grade / beta /
# risk-ratio cards quietly report the wrong period instead of recalculating.
# Serialize the yf.download calls — they are the only writers of that shared
# state, and nothing in app.py fans them out across threads, so the only requests
# that ever wait are the genuinely concurrent ones that would otherwise corrupt
# each other.
#
# The lock lives in yahoo_gateway so that module can hold it for a network
# attempt and *release* it across a backoff pause: sleeping out a 429 while
# holding the app-wide download lock would stall every other Yahoo caller for
# the length of the retry.
_YF_DOWNLOAD_LOCK = yahoo_gateway.DOWNLOAD_LOCK


# Above this many rows, "at least two real bars" is a harmless coverage test.
# At or below it the window is short enough that the same test starts meaning
# "every session must have printed", so coverage is judged on the boundaries.
# 1D is the period that lands here: it trims to exactly two sessions.
_SHORT_WINDOW_MAX_ROWS = 3

# Fields that carry a price level forward sensibly. Dividends, Capital Gains
# and Stock Splits are events, not levels: repeating one would pay the same
# distribution twice and re-apply a split. Volume is excluded because a carried
# volume is not a volume that happened.
_CARRY_FORWARD_PRICE_FIELDS = ("Open", "High", "Low", "Close", "Adj Close")


def _price_column_positions(columns):
    """Positions of the price-level columns in a raw download frame.

    yfinance hands back (price_type, ticker) by default and (ticker, price_type)
    under ``group_by="ticker"``, so the level holding the field names has to be
    found rather than assumed. A single-ticker download has flat columns that
    are the field names themselves.
    """
    fields = {field.casefold() for field in _CARRY_FORWARD_PRICE_FIELDS}
    if isinstance(columns, pd.MultiIndex):
        for level in range(columns.nlevels):
            if {str(value).casefold() for value in columns.get_level_values(level)} & fields:
                return [
                    position for position, label in enumerate(columns)
                    if str(label[level]).casefold() in fields
                ]
        return []
    return [
        position for position, label in enumerate(columns)
        if str(label).casefold() in fields
    ]


def _carry_prices_into_trimmed_window(frame):
    """Carry each ticker's last real close forward before rows are discarded.

    The trim below throws away the very history that explains a gap. A ticker
    that simply did not print on one of the kept sessions — thinly traded, OTC,
    or landing on the wrong side of a chunk boundary in a multi-download merge —
    would arrive as a NaN with nothing left to resolve it from, and the caller's
    coverage test would then drop the position out of the portfolio entirely.
    Carrying the real prior close in first keeps that position priced at its
    actual last trade.
    """
    positions = _price_column_positions(frame.columns)
    if not positions:
        return frame
    carried = frame.copy()
    carried.iloc[:, positions] = carried.iloc[:, positions].ffill()
    return carried


def _trim_to_last_bars(frame, bars):
    """Keep only the final ``bars`` observations of a download.

    1 Day cannot be written as a calendar offset. ``today - 1`` is a Sunday
    every Monday and a closed market the day after every holiday, so the window
    holds a single bar and there is no baseline to measure from. Periods with
    that problem over-request instead and keep the last N sessions, which is the
    only definition that survives both weekends and holidays.
    """
    if not bars or frame is None or getattr(frame, "empty", True):
        return frame
    trimmed = frame
    if trimmed.index.has_duplicates:
        trimmed = trimmed.loc[~trimmed.index.duplicated(keep="last")]
    trimmed = trimmed.sort_index()
    # Only when rows are actually about to be discarded: that is the moment the
    # information behind a gap disappears.
    if len(trimmed) > int(bars):
        trimmed = _carry_prices_into_trimmed_window(trimmed)
    return trimmed.iloc[-int(bars):]


def _anchor_from_prior_close(frame, anchor_date):
    """Drop bars before the last close on or before ``anchor_date``.

    The baseline for a range is the close already held going into it, so a start
    date landing on a weekend or holiday must measure from the session before
    it, not the next session after it. Without this, asking for Sunday-to-Monday
    finds no Sunday bar, anchors forward onto Monday, and reports 0% for a day
    the market plainly moved. Callers over-request and let this trim back to the
    correct opening bar.
    """
    if not anchor_date or frame is None or getattr(frame, "empty", True):
        return frame
    trimmed = frame
    if trimmed.index.has_duplicates:
        trimmed = trimmed.loc[~trimmed.index.duplicated(keep="last")]
    trimmed = trimmed.sort_index()
    anchor = pd.Timestamp(anchor_date)
    if isinstance(trimmed.index, pd.DatetimeIndex):
        index_timezone = trimmed.index.tz
        if index_timezone is not None and anchor.tzinfo is None:
            anchor = anchor.tz_localize(index_timezone)
        elif index_timezone is not None:
            anchor = anchor.tz_convert(index_timezone)
        elif anchor.tzinfo is not None:
            anchor = anchor.tz_localize(None)
    eligible = trimmed.index[trimmed.index <= anchor]
    if len(eligible) == 0:
        # The window predates this ticker's history; its own first quote is the
        # earliest defensible baseline.
        return trimmed
    return trimmed.loc[eligible[-1]:]


# ── Broker symbol -> Yahoo symbol ───────────────────────────────
#
# The broker symbol is the identity everywhere in this app: it is what an import
# writes, what reconciles against a statement, and what the user recognises. But
# it is not always what Yahoo calls the same security. Translation happens here,
# at the moment of the call, and the result is mapped straight back so no caller
# ever sees the Yahoo spelling.

_SYMBOL_MAP_CACHE = {"ts": 0.0, "map": {}}
_SYMBOL_MAP_TTL_SEC = 300

# Exchange suffixes worth probing, most likely first. Yahoo appends these to the
# bare symbol a broker exports for a non-US listing.
_YAHOO_EXCHANGE_SUFFIXES = (
    ".V",    # TSX Venture
    ".TO",   # Toronto
    ".CN",   # Canadian Securities Exchange
    ".NE",   # Cboe Canada / NEO
    ".L",    # London
    ".AX",   # Australia
    ".DE",   # Xetra
    ".HK",   # Hong Kong
)


def _symbol_map_load(conn=None):
    """Whole broker->Yahoo map, briefly cached. Never raises."""
    now = time.time()
    if (now - _SYMBOL_MAP_CACHE["ts"]) < _SYMBOL_MAP_TTL_SEC:
        return _SYMBOL_MAP_CACHE["map"]
    mapping = {}
    own = conn is None
    try:
        if own:
            conn = get_connection()
        for row in conn.execute("SELECT broker_symbol, yahoo_symbol FROM symbol_map"):
            broker = str(row["broker_symbol"] or "").strip().upper()
            if broker:
                mapping[broker] = str(row["yahoo_symbol"] or "").strip().upper()
    except Exception:
        # A missing table (fresh install, or a test harness on a minimal schema)
        # must degrade to "no translation", never break a price fetch.
        return _SYMBOL_MAP_CACHE["map"] or {}
    finally:
        if own and conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    _SYMBOL_MAP_CACHE["ts"] = now
    _SYMBOL_MAP_CACHE["map"] = mapping
    return mapping


def _symbol_map_invalidate():
    _SYMBOL_MAP_CACHE["ts"] = 0.0
    _SYMBOL_MAP_CACHE["map"] = {}


def _yahoo_symbol(ticker):
    """The symbol to ask Yahoo for. Returns `ticker` unchanged when unmapped.

    Two sources, checked in order:
    1. `market_symbols.yahoo_symbol_for_ticker` — the existing, developer-curated
       static map (BRK-A/B, the generic XXX-PR<Y> preferred-share pattern, and
       ticker renames via the accounting-alias table, e.g. WPAY -> TOPW). It is
       already called at 20+ sites across this file before a download; wiring
       it in here too just means the two remaining gaps (the Dashboard grade
       endpoint and NAV coverage, which called yfinance directly) get it too,
       for free, along with every future caller of `_chunked_yf_download`.
    2. The `symbol_map` DB table, this feature's own addition, for what the
       static map can't derive by pattern: non-US listings a broker exports
       bare (PGDC, where Yahoo wants PGDC.V) that need a real network probe or
       a human's manual entry to resolve, not a regex.

    A DB mapping to an empty string means "probed, Yahoo has no listing"; the
    original is returned so the caller fails the same way it always did rather
    than querying the empty string.
    """
    symbol = str(ticker or "").strip().upper()
    if not symbol:
        return ticker
    static = _yahoo_symbol_for_ticker(symbol)
    if static and static != symbol:
        return static
    mapped = _symbol_map_load().get(symbol)
    return mapped or ticker


def _yahoo_symbols_for(tickers):
    """Symbols to fetch for a batch, and how to hand the columns back.

    Returns (symbols, reverse, copies):
    * reverse {yahoo_symbol: broker_symbol} renames a fetched column back to
      the one broker symbol that asked for it, and only carries entries that
      actually differ.
    * copies {broker_symbol: column} covers a second spelling of a symbol
      already in the batch (Fidelity's BRKB beside Schwab's BRK-B). Each held
      spelling keeps its own column, filled from the one Yahoo download, rather
      than the second being sent to Yahoo as written, which Yahoo cannot price.
    """
    requested = [str(t or "").strip().upper() for t in tickers]
    present = set(requested)
    out, reverse, copies = [], {}, {}

    def fetch(symbol):
        if symbol not in out:
            out.append(symbol)

    for broker in requested:
        yahoo = _yahoo_symbol(broker)
        if yahoo == broker:
            fetch(broker)
        elif yahoo in present and _yahoo_symbol(yahoo) == yahoo:
            copies[broker] = yahoo
            fetch(yahoo)
        elif yahoo in present:
            # The other spelling is itself fetched as something else; asking
            # for this one as written is the only answer left.
            fetch(broker)
        elif yahoo in reverse:
            copies[broker] = reverse[yahoo]
        else:
            reverse[yahoo] = broker
            fetch(yahoo)
    return out, reverse, copies


def _copy_symbol_columns(frame, copies):
    """Add a column per {broker: source} in `copies`, holding source's data."""
    if not copies or frame is None or getattr(frame, "empty", True):
        return frame
    columns = frame.columns
    sources = set(copies.values())
    picks, labels = [], []
    if isinstance(columns, pd.MultiIndex):
        level = next(
            (lvl for lvl in range(columns.nlevels)
             if set(columns.get_level_values(lvl)) & sources),
            None,
        )
        if level is None:
            return frame
        for position, column in enumerate(columns):
            for broker, source in copies.items():
                if column[level] == source:
                    picks.append(position)
                    labels.append(column[:level] + (broker,) + column[level + 1:])
        if not picks:
            return frame
        extra = frame.iloc[:, picks].copy()
        extra.columns = pd.MultiIndex.from_tuples(labels, names=columns.names)
    else:
        for position, column in enumerate(columns):
            for broker, source in copies.items():
                if column == source:
                    picks.append(position)
                    labels.append(broker)
        if not picks:
            return frame
        extra = frame.iloc[:, picks].copy()
        extra.columns = labels
    return pd.concat([frame, extra], axis=1)


def _restore_broker_symbols(frame, reverse, copies=None):
    """Hand columns back under the broker symbols the caller passed."""
    if frame is None or getattr(frame, "empty", True):
        return frame
    if not reverse:
        return _copy_symbol_columns(frame, copies)
    columns = frame.columns
    if isinstance(columns, pd.MultiIndex):
        # yfinance uses (price_type, ticker) by default and (ticker, price_type)
        # under group_by="ticker". Rename whichever level holds the symbols;
        # a level with no match is left alone, so this works without having to
        # know which layout the caller asked for.
        for level in range(columns.nlevels):
            if set(columns.get_level_values(level)) & set(reverse):
                frame.columns = columns.set_levels(
                    [reverse.get(v, v) for v in columns.levels[level]], level=level
                )
                break
    else:
        frame.columns = [reverse.get(c, c) for c in columns]
    return _copy_symbol_columns(frame, copies)


def _yf_ticker(symbol, *args, **kwargs):
    """Selected-provider Ticker facade for the market spelling of a symbol."""
    return market_data_provider.ticker(_yahoo_symbol(symbol), *args, **kwargs)


def _yahoo_symbol_candidates(ticker):
    """Plausible Yahoo spellings for a broker symbol, best guess first.

    Preferred-share and share-class patterns (CIM-PRB, BRKB, ...) are NOT
    generated here — `market_symbols.yahoo_symbol_for_ticker` already covers
    those by pattern, and `_yahoo_symbol` checks it before this function is
    ever reached (see there). What's left, and what has no pattern to derive
    from, is a non-US listing a broker exports without its exchange suffix.
    """
    symbol = str(ticker or "").strip().upper()
    if not symbol:
        return []
    # Already Yahoo-shaped, or already resolved by the static map — nothing
    # left to guess.
    if symbol.endswith(_YAHOO_EXCHANGE_SUFFIXES):
        return []
    static = _yahoo_symbol_for_ticker(symbol)
    if static and static != symbol:
        return []
    candidates = []

    def add(candidate):
        if candidate and candidate != symbol and candidate not in candidates:
            candidates.append(candidate)

    # Only worth guessing a suffix onto a plain alphabetic symbol — anything
    # with its own punctuation or digits is already a specific spelling.
    if re.match(r"^[A-Z]{1,6}$", symbol):
        for suffix in _YAHOO_EXCHANGE_SUFFIXES:
            add(f"{symbol}{suffix}")
    return candidates


def _symbol_prices_on_yahoo(symbol):
    """True when Yahoo returns any recent price history for `symbol`.

    A throttled probe must answer False *without* being recorded as "Yahoo has
    no such listing": the caller writes that verdict into `symbol_map` as a
    permanent blank, and a symbol wrongly marked unlisted is never probed
    again. `_resolve_yahoo_symbol` therefore checks the breaker before it
    records anything.
    """
    import yfinance as yf
    try:
        history = yahoo_gateway.call(
            lambda: yf.Ticker(symbol).history(period="5d"),
            lock=_YF_DOWNLOAD_LOCK,
        )
        return history is not None and not history.empty
    except Exception:
        return False


def _symbol_map_write(broker_symbol, yahoo_symbol, source, note=None, conn=None):
    """Upsert one mapping. A blank yahoo_symbol records a probe that found none."""
    broker = str(broker_symbol or "").strip().upper()
    if not broker:
        return
    yahoo = str(yahoo_symbol or "").strip().upper()
    own = conn is None
    try:
        if own:
            conn = get_connection()
        conn.execute(
            """INSERT INTO symbol_map (broker_symbol, yahoo_symbol, source, note, updated_at)
               VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(broker_symbol) DO UPDATE SET
                   yahoo_symbol = excluded.yahoo_symbol,
                   source       = excluded.source,
                   note         = excluded.note,
                   updated_at   = CURRENT_TIMESTAMP""",
            (broker, yahoo, source, note),
        )
        if own:
            conn.commit()
    except Exception:
        return
    finally:
        if own and conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    _symbol_map_invalidate()


def _resolve_yahoo_symbol(ticker, conn=None):
    """Probe Yahoo for a working spelling of `ticker` and record the answer.

    Returns the resolved Yahoo symbol, or None. A failed probe is stored as a
    blank so a symbol Yahoo genuinely does not list is not re-probed forever.
    """
    symbol = str(ticker or "").strip().upper()
    if not symbol:
        return None
    # Already resolvable via the static map or an earlier DB entry. Confirm it
    # still prices and hand it back without touching the DB — nothing to
    # persist, since `_yahoo_symbol` will keep resolving this by itself.
    # Without this check, a symbol the static map owns (e.g. WPAY -> TOPW) has
    # no candidates of its own to try (`_yahoo_symbol_candidates` skips it for
    # exactly this reason), so an explicit re-probe would find nothing and
    # wrongly overwrite it with a recorded miss.
    already = _yahoo_symbol(symbol)
    if already != symbol and _symbol_prices_on_yahoo(already):
        return already
    resolved = ""
    for candidate in _yahoo_symbol_candidates(symbol):
        if _symbol_prices_on_yahoo(candidate):
            resolved = candidate
            break
    # A failed probe is normally worth recording so a symbol Yahoo genuinely
    # does not list is not re-probed forever. But a probe that failed because
    # the feed was throttling proves nothing, and the blank it would write is
    # permanent — the symbol would never be probed again even once Yahoo came
    # back. Leave it unrecorded and let a later call try again.
    if resolved or not yahoo_gateway.is_cooling_down():
        _symbol_map_write(symbol, resolved, "auto", conn=conn)
    return resolved or None


# Column labels yfinance uses for the measurement, as opposed to the symbol.
# `actions=True` adds the event columns; `auto_adjust=False` adds Adj Close.
_YF_FIELD_LABELS = {
    "open", "high", "low", "close", "adj close",
    "volume", "dividends", "stock splits", "capital gains",
}


def _ticker_level(columns):
    """Which level of a download's MultiIndex holds the symbols.

    Found by identifying the *field* level and taking the other one, never by
    testing which level contains the requested symbols: LOW and OPEN are real
    tickers, so a symbol-match test picks the wrong level for any portfolio
    that holds one of them. A level is the field level only when every label on
    it is a known yfinance field name and one of them is Close, which no
    plausible basket of tickers satisfies.
    """
    if not isinstance(columns, pd.MultiIndex) or columns.nlevels != 2:
        return None
    for level in range(2):
        values = {str(value).casefold() for value in columns.get_level_values(level)}
        if values and values <= _YF_FIELD_LABELS and "close" in values:
            return 1 - level
    return None


def _frame_symbols_with_data(frame, tickers):
    """Symbols that came back with at least one real observation.

    A rate-limited symbol is NOT absent from the frame: yfinance still emits
    its columns and fills them with NaN end to end. Presence therefore has to
    be judged on the values, not on the column labels.
    """
    if frame is None or getattr(frame, "empty", True):
        return set()
    wanted = {str(t).strip().upper() for t in tickers}
    columns = frame.columns
    level = _ticker_level(columns)
    present = set()
    if level is None:
        # Flat columns: a single-ticker download whose columns are the field
        # names. Any real observation means that one ticker priced.
        try:
            if len(wanted) == 1 and int(frame.notna().sum().sum()) > 0:
                return set(wanted)
        except Exception:
            return set()
        return set()
    for position, label in enumerate(columns):
        symbol = str(label[level]).strip().upper()
        if symbol not in wanted or symbol in present:
            continue
        try:
            if int(frame.iloc[:, position].notna().sum()) > 0:
                present.add(symbol)
        except Exception:
            continue
    return present


def _drop_symbol_columns(frame, symbols):
    """Remove every column belonging to `symbols` from a download frame."""
    if frame is None or getattr(frame, "empty", True) or not symbols:
        return frame
    unwanted = {str(s).strip().upper() for s in symbols}
    columns = frame.columns
    level = _ticker_level(columns)
    if level is None:
        return frame
    keep = [
        position for position, label in enumerate(columns)
        if str(label[level]).strip().upper() not in unwanted
    ]
    if len(keep) == len(columns):
        return frame
    return frame.iloc[:, keep]


def _as_multiindex_chunk(raw, symbol, caller_group_by):
    """Give a single-ticker download the column shape a multi-ticker one has."""
    if raw is None or getattr(raw, "empty", True):
        return raw
    if isinstance(raw.columns, pd.MultiIndex):
        return raw
    if caller_group_by == "ticker":
        # Caller wants (ticker, price_type) MultiIndex
        return pd.concat({symbol: raw}, axis=1)
    # Default yfinance format: (price_type, ticker) MultiIndex
    raw.columns = pd.MultiIndex.from_tuples([(col, symbol) for col in raw.columns])
    return raw


def _merge_download_frames(frames):
    """Concat chunk frames and drop the duplicate labels Yahoo sometimes repeats.

    A repeated label makes scalar lookups such as ``frame.loc[date, ticker]``
    return a Series instead of a number.
    """
    if not frames:
        return pd.DataFrame()
    combined = frames[0] if len(frames) == 1 else pd.concat(frames, axis=1)
    if combined.index.has_duplicates:
        combined = combined.loc[~combined.index.duplicated(keep="last")]
    if combined.columns.has_duplicates:
        combined = combined.loc[:, ~combined.columns.duplicated(keep="first")]
    return combined


# A recovery pass this size is no longer "the occasional dropped symbol".
# Below it, retrying is cheap enough that the outage test should not fire even
# when the missing share looks high: one absent name out of two is 50% of the
# batch but still just one request.
_MIN_MISSING_FOR_OUTAGE = 3
# Ceiling on recovery requests from a single batch, whatever the proportions.
_MAX_RECOVERY_REQUESTS = 8


def _looks_like_feed_outage(missing, tickers):
    """Whether a batch's empty symbols mean the feed failed, not the symbols.

    Half or more of the batch coming back empty is the feed refusing the
    account rather than Yahoo dropping names — but only once enough symbols are
    involved for the proportion to mean anything. A two-name request with one
    blank is a dropped symbol, and calling that an outage would suppress the
    recovery that fixes it.
    """
    return len(missing) >= _MIN_MISSING_FOR_OUTAGE and len(missing) * 2 >= len(tickers)


def _retry_unpriced_symbols(combined, tickers, kwargs, caller_group_by):
    """Re-request only the symbols the batch failed to price.

    Three rules keep this from making a throttle worse:

    * It runs *only* on the symbols with no observations, never on the whole
      list. A batch that mostly worked has a handful of genuine drop-outs, and
      those are cheap to fetch.
    * It does not run at all when the pattern says the feed failed rather than
      the symbols — firing one request per holding into a live rate limit is
      precisely what turns a brief throttle into a long one.
    * It stops at the first refusal, and never issues more than
      `_MAX_RECOVERY_REQUESTS` in one pass.
    """
    import yfinance as yf

    present = _frame_symbols_with_data(combined, tickers)
    missing = [t for t in tickers if str(t).strip().upper() not in present]
    if not missing or _looks_like_feed_outage(missing, tickers):
        return combined
    if yahoo_gateway.is_cooling_down():
        return combined
    missing = missing[:_MAX_RECOVERY_REQUESTS]

    recovered = []
    for symbol in missing:
        try:
            raw = yahoo_gateway.call(
                lambda s=symbol: yf.download(s, **kwargs),
                lock=_YF_DOWNLOAD_LOCK,
            )
        except Exception:
            # Includes YahooCooldown: the breaker closed partway through the
            # recovery pass, so stop asking rather than finish the list.
            break
        shaped = _as_multiindex_chunk(raw, symbol, caller_group_by)
        if shaped is not None and not getattr(shaped, "empty", True):
            recovered.append(shaped)

    if not recovered:
        return combined
    # Drop the all-NaN placeholders first: concatenating over them would leave
    # two columns per symbol, and the de-duplication below keeps the first —
    # which is the empty one.
    base = _drop_symbol_columns(combined, missing)
    frames = [base] if base is not None and not getattr(base, "empty", True) else []
    return _merge_download_frames(frames + recovered)


def _download_kwargs_key(kwargs):
    """Hashable identity for a download's parameters, for request coalescing."""
    return tuple(sorted((str(k), repr(v)) for k, v in kwargs.items()))


def _chunked_yf_download(tickers, chunk_size=25, provider_override=None, **kwargs):
    """Provider-aware replacement for yf.download that batches ticker lists.

    yfinance silently drops tickers when downloading 50+ at once.
    This splits into chunks and merges the results.
    Single-ticker and small lists pass through unchanged.
    Caller's group_by preference is fully preserved across all paths.

    When the user has explicitly enabled Tiingo with a validated key, the
    provider facade tries Tiingo first and invokes the existing guarded Yahoo
    path only for coverage, entitlement, quota, or transport gaps. Option
    modules pass ``provider_override='yahoo'`` and are never switched.
    """
    import yfinance as yf

    if isinstance(tickers, str):
        tickers = tickers.split()
    if isinstance(tickers, (list, tuple)):
        tickers = [t.strip() for t in tickers if t.strip()]
    # Bonds held under a CUSIP have no Yahoo listing; they are valued from
    # broker prices instead. Asking for them only costs a request and comes
    # back empty, so they are left out and every caller sees them as unpriced,
    # which keeps the holding's saved broker price.
    tickers = [t for t in tickers or [] if not _is_bond_cusip(t)]

    if not tickers:
        return pd.DataFrame()

    # Ask Yahoo for the spelling it knows, then hand every column back under the
    # symbol the caller passed. Callers index the result by their own ticker, so
    # the translation has to be invisible on the way out.
    tickers, _broker_by_yahoo, _broker_copies = _yahoo_symbols_for(tickers)

    # Carried inside yf_kwargs so every period-aware caller inherits it without
    # touching its own download call. Must not reach yfinance.
    trim_to_last_bars = kwargs.pop("trim_to_last_bars", None)
    anchor_on_or_before = kwargs.pop("anchor_on_or_before", None)
    # Opt out where a caller is deliberately probing whether one symbol exists
    # and an extra retry would only cost time.
    retry_missing = kwargs.pop("retry_missing", True)
    kwargs.setdefault("progress", False)
    # Do NOT default group_by — preserve caller's intent
    caller_group_by = kwargs.get("group_by", None)

    def _shape(frame):
        return _restore_broker_symbols(
            _trim_to_last_bars(
                _anchor_from_prior_close(frame, anchor_on_or_before),
                trim_to_last_bars,
            ),
            _broker_by_yahoo,
            _broker_copies,
        )

    def _yahoo_fetch(symbols, fetch_kwargs):
        return yahoo_gateway.call(
            lambda: yf.download(
                symbols if len(symbols) > 1 else symbols[0],
                **fetch_kwargs,
            ),
            lock=_YF_DOWNLOAD_LOCK,
        )

    def _download_symbols(symbols):
        return market_data_provider.download(
            symbols,
            yahoo_fetch=_yahoo_fetch,
            provider_override=provider_override,
            **kwargs,
        )

    def _download_single_batch():
        return _download_symbols(tickers)

    def _download_chunked():
        # Multi-chunk path: use caller's group_by (if any) in each chunk.
        # Single-ticker chunks return flat columns and must be normalized to
        # match what a multi-ticker download with the same group_by would
        # return.
        import time as _time
        frames = []
        for i in range(0, len(tickers), chunk_size):
            if i > 0:
                _time.sleep(1)  # pause between batches to avoid rate limits
            chunk = tickers[i:i + chunk_size]
            try:
                raw = _download_symbols(chunk)
            except yahoo_gateway.YahooCooldown:
                # The breaker closed mid-sweep. Keep the chunks already in hand
                # and stop; the remaining symbols come back as unpriced, which
                # every caller's outage handling already understands.
                break
            except Exception:
                continue
            if raw is not None and not raw.empty:
                if len(chunk) == 1:
                    raw = _as_multiindex_chunk(raw, chunk[0], caller_group_by)
                frames.append(raw)
        return _merge_download_frames(frames)

    def _produce():
        combined = (
            _download_single_batch() if len(tickers) <= chunk_size
            else _download_chunked()
        )
        if retry_missing and len(tickers) > 1:
            combined = _retry_unpriced_symbols(combined, tickers, kwargs, caller_group_by)
        return combined

    # Coalesce on the raw request, before shaping: two callers wanting the same
    # download but different trims still share the one network round trip and
    # then trim their own copy.
    provider_key = provider_override or market_data_provider.active_mode()
    key = ("market.download", provider_key, tuple(tickers), int(chunk_size), _download_kwargs_key(kwargs))

    # Opt-in reuse of a recent identical download. Off unless the user turns it
    # on in Settings, because it is the one guard rail here that trades price
    # freshness for fewer Yahoo requests.
    reused = yahoo_gateway.cached_download(key)
    if reused is not None:
        return _shape(reused[0])

    try:
        raw = yahoo_gateway.coalesce(key, _produce)
    except yahoo_gateway.YahooCooldown:
        return pd.DataFrame()
    except Exception as exc:
        # Preserves the historical contract: a failed download is an empty
        # frame, not an exception thrown at ~50 call sites. Recorded so the
        # feed-status endpoint can still name the cause — swallowing it here
        # without a trace would make a genuine bug (a bad period, a broken
        # yfinance upgrade) indistinguishable from an empty market response.
        yahoo_gateway.note_failure(exc)
        return pd.DataFrame()

    if raw is None:
        return pd.DataFrame()
    # Only a real download is worth reusing. store_download ignores an empty
    # frame, so a throttled result can never be served back as a price.
    yahoo_gateway.store_download(key, raw)
    # An empty frame is still passed through _shape: callers have always been
    # handed whatever columns a failed download carried, and some inspect them.
    return _shape(raw)


def _normalize_prices_to_100(close):
    """Return price history normalized to 100 at each ticker's first value."""
    if close is None or close.empty:
        return pd.DataFrame()

    norm = close.copy()
    # Be defensive for direct/small yfinance downloads too; those bypass the
    # multi-chunk cleanup above and may still contain duplicate labels.
    if norm.index.has_duplicates:
        norm = norm.loc[~norm.index.duplicated(keep="last")]
    if norm.columns.has_duplicates:
        norm = norm.loc[:, ~norm.columns.duplicated(keep="first")]

    for col in norm.columns:
        values = pd.to_numeric(norm[col], errors="coerce")
        valid = values.dropna()
        if valid.empty:
            norm[col] = float("nan")
            continue
        base = float(valid.iloc[0])
        if not math.isfinite(base) or base == 0:
            norm[col] = float("nan")
            continue
        norm[col] = (values / base) * 100
    return norm


# Mirrors MIN_PERFORMANCE_DATE in src/utils/performancePeriods.js. Any real
# range starts long after this; anything earlier is a half-typed year.
_MIN_PERFORMANCE_DATE = datetime.date(1970, 1, 1)

# Mirrors the year buttons in PERFORMANCE_PERIODS (src/utils/performancePeriods.js).
_PERFORMANCE_YEAR_PERIODS = (1, 2, 3, 5, 6, 7, 8, 9, 10)
_PERFORMANCE_YEAR_PERIOD_KEYS = {f"{years}y": years for years in _PERFORMANCE_YEAR_PERIODS}


def _calendar_months_ago(value, months):
    """Subtract whole calendar months while keeping the day when possible."""
    month_index = (value.year * 12 + value.month - 1) - months
    year, zero_based_month = divmod(month_index, 12)
    month = zero_based_month + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)


def _calendar_years_ago(value, years):
    """Subtract whole calendar years, clamping leap day to February 28."""
    year = value.year - years
    day = min(value.day, calendar.monthrange(year, value.month)[1])
    return datetime.date(year, value.month, day)


def _last_business_day(value):
    """Roll a date back to Friday when it lands on a weekend."""
    while value.weekday() >= 5:
        value -= datetime.timedelta(days=1)
    return value


def _previous_business_day(value):
    """The weekday before ``value``, skipping the weekend."""
    return _last_business_day(value - datetime.timedelta(days=1))


def _resolve_total_return_period(
    period,
    today=None,
    start_date=None,
    end_date=None,
    inception_date=None,
):
    """Resolve the shared performance periods to explicit date boundaries.

    ``All``/legacy ``Max`` begins at the portfolio's first defensible activity
    date when one is supplied. It never inherits a benchmark's much older quote
    history. Yahoo treats ``end`` as exclusive, so downloads add one day.
    """
    today = today or datetime.date.today()
    raw_key = str(period or "1y").strip().lower()
    aliases = {
        "1mo": "1m",
        "3mo": "3m",
        "6mo": "6m",
        "max": "all",
    }
    key = aliases.get(raw_key, raw_key)
    labels = {
        "1d": "1 Day",
        "7d": "7 Days",
        "1m": "1 Month",
        "3m": "3 Months",
        "6m": "6 Months",
        "ytd": "Year to Date",
        "1y": "1 Year",
        **{f"{years}y": f"{years} Years" for years in _PERFORMANCE_YEAR_PERIODS if years > 1},
        "all": "From First Trade",
        "custom": "Custom",
    }

    def parse_date(value, field_name):
        if isinstance(value, datetime.datetime):
            return value.date()
        if isinstance(value, datetime.date):
            return value
        try:
            return datetime.datetime.strptime(str(value or "").strip(), "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError(f"{field_name} must use YYYY-MM-DD format") from exc

    if key == "custom":
        if not start_date or not end_date:
            raise ValueError("Choose both a custom start date and end date")
        resolved_start = parse_date(start_date, "Custom start date")
        resolved_end = parse_date(end_date, "Custom end date")
        # A date input emits a value per keystroke, so typing a year sends 0002,
        # 0020 and 0202 before it sends 2026. Those parse cleanly and ordered
        # fine, so without a floor the API would download two millennia of
        # quotes for a range nobody picked.
        if resolved_start < _MIN_PERFORMANCE_DATE:
            raise ValueError(
                f"Custom start date must be on or after {_MIN_PERFORMANCE_DATE.isoformat()}"
            )
        if resolved_end < _MIN_PERFORMANCE_DATE:
            raise ValueError(
                f"Custom end date must be on or after {_MIN_PERFORMANCE_DATE.isoformat()}"
            )
        if resolved_start > resolved_end:
            raise ValueError("Custom start date must be on or before the end date")
        if resolved_end > today:
            raise ValueError("Custom end date cannot be in the future")
        return {
            "key": key,
            "label": labels[key],
            "start_date": resolved_start.isoformat(),
            "end_date": resolved_end.isoformat(),
            "yf_kwargs": {
                # Reach back past the longest market closure so the session
                # before the chosen start is present, then anchor onto it. A
                # start that is already a trading day keeps that exact bar, so
                # ordinary ranges are unaffected; only starts on a weekend or
                # holiday move, and those are the ones that reported 0%.
                "start": (resolved_start - datetime.timedelta(days=10)).isoformat(),
                "end": (resolved_end + datetime.timedelta(days=1)).isoformat(),
                "anchor_on_or_before": resolved_start.isoformat(),
            },
        }

    if key == "all":
        if inception_date:
            resolved_start = parse_date(inception_date, "Portfolio inception date")
            resolved_start = min(resolved_start, today)
            return {
                "key": key,
                "label": labels[key],
                "start_date": resolved_start.isoformat(),
                "end_date": today.isoformat(),
                "yf_kwargs": {
                    "start": resolved_start.isoformat(),
                    "end": (today + datetime.timedelta(days=1)).isoformat(),
                },
            }
        return {
            "key": key,
            "label": labels[key],
            "start_date": None,
            "end_date": today.isoformat(),
            "yf_kwargs": {"period": "max"},
        }

    if key == "1d":
        # The only period short enough that a calendar offset can miss the
        # market entirely, so it is resolved by session rather than by date:
        # over-request, then keep the last two bars. The reported boundaries
        # stay on the real one-session window because start_date also decides
        # which distributions fall inside the period.
        resolved_end = _last_business_day(today)
        resolved_start = _previous_business_day(resolved_end)
        return {
            "key": key,
            "label": labels[key],
            "start_date": resolved_start.isoformat(),
            "end_date": resolved_end.isoformat(),
            "yf_kwargs": {
                # Reaches past the longest holiday run so both sessions are
                # always present before the trim.
                "start": (resolved_start - datetime.timedelta(days=10)).isoformat(),
                "end": (resolved_end + datetime.timedelta(days=1)).isoformat(),
                "trim_to_last_bars": 2,
            },
        }

    # Rolling periods are measured back from the latest market session, as the
    # ETF/stock comparers and StockAnalysis do. Counting from a weekend or
    # holiday "today" shifted every window by a day or two on those days only
    # (on Saturday Dec 5, 2026 COWS 1Y read +26.07% here and +26.52% on the
    # comparer, which ran Dec 4 -> Dec 4).
    session_end = today
    while not is_nyse_trading_day(session_end):
        session_end -= datetime.timedelta(days=1)

    if key == "7d":
        start_date = session_end - datetime.timedelta(days=7)
    elif key == "1m":
        start_date = _calendar_months_ago(session_end, 1)
    elif key == "3m":
        start_date = _calendar_months_ago(session_end, 3)
    elif key == "6m":
        start_date = _calendar_months_ago(session_end, 6)
    elif key == "ytd":
        start_date = datetime.date(session_end.year, 1, 1)
    elif key in _PERFORMANCE_YEAR_PERIOD_KEYS:
        start_date = _calendar_years_ago(session_end, _PERFORMANCE_YEAR_PERIOD_KEYS[key])
    else:
        raise ValueError(f"Unsupported period: {period}")

    # Every period above is a calendar offset, so its start lands on a weekend
    # or a holiday often enough to matter: the same day-of-month roughly two
    # times in seven, and 7D on every weekend. Without a baseline to anchor on,
    # the window opens on the session *after* the start instead of the close
    # already held going into it, and that first session's move drops out of
    # the return entirely — YTD used to be the only one guarded against it.
    #
    # Reach back past the longest market closure so the prior close is present,
    # then anchor onto it. A start that is already a trading day keeps that
    # exact bar, so ordinary ranges are unaffected; only the starts that would
    # have anchored forward move, and those are the ones that were wrong.
    #
    # Anchoring backward is safe for distributions: the anchor bar is row 0 of
    # the replay, which is baseline-only, so cash paid on it is not counted.
    yf_kwargs = {
        "start": (start_date - datetime.timedelta(days=10)).isoformat(),
        "end": (today + datetime.timedelta(days=1)).isoformat(),
        "anchor_on_or_before": start_date.isoformat(),
    }

    return {
        "key": key,
        "label": labels[key],
        "start_date": start_date.isoformat(),
        # The end stays on today: prices stop at the last close regardless,
        # and distributions or trades recorded with a weekend date must still
        # fall inside the window.
        "end_date": today.isoformat(),
        "yf_kwargs": yf_kwargs,
    }


def _portfolio_event_date(value):
    """Return a date for a stored transaction/purchase date, or None."""
    if value in (None, ""):
        return None
    try:
        return pd.Timestamp(value).date()
    except (TypeError, ValueError):
        return None


def _portfolio_inception_date(current_holdings, transactions):
    """Earliest saved trade, purchase, or import date for a portfolio slice."""
    dates = []
    for transaction in transactions or []:
        value = transaction.get("transaction_date") if isinstance(transaction, dict) else None
        parsed = _portfolio_event_date(value)
        if parsed is not None:
            dates.append(parsed)
    for holding in current_holdings or []:
        if not isinstance(holding, dict):
            continue
        parsed = _portfolio_event_date(holding.get("purchase_date"))
        if parsed is None:
            parsed = _portfolio_event_date(holding.get("import_date"))
        if parsed is not None:
            dates.append(parsed)
    return min(dates).isoformat() if dates else None


def _stock_split_history_for_period(
    symbols,
    current_splits,
    period_range,
    inception_date,
):
    """Return split actions covering every transaction used by a period.

    A short price window can begin years after a split that changed the units
    of an older transaction. In that case the period download cannot normalize
    the transaction shares by itself, so fetch and cache action history from
    portfolio inception while leaving the plotted price window untouched.
    """
    normalized_symbols = tuple(sorted({
        str(symbol or "").strip().upper()
        for symbol in symbols or []
        if str(symbol or "").strip()
    }))
    if not normalized_symbols or not inception_date:
        return current_splits

    requested_start = period_range.get("start_date")
    if not requested_start or requested_start <= inception_date:
        return current_splits

    end_date = period_range.get("end_date") or datetime.date.today().isoformat()
    cache_key = (normalized_symbols, inception_date, end_date)
    history = _cache_get(
        _STOCK_SPLIT_HISTORY_CACHE,
        cache_key,
        _STOCK_SPLIT_HISTORY_TTL_SEC,
    )
    if history is None:
        try:
            raw = _chunked_yf_download(
                " ".join(normalized_symbols),
                start=inception_date,
                end=(
                    datetime.date.fromisoformat(end_date)
                    + datetime.timedelta(days=1)
                ).isoformat(),
                auto_adjust=False,
                actions=True,
                progress=False,
            )
            if isinstance(raw.columns, pd.MultiIndex):
                history = (
                    raw["Stock Splits"].fillna(0)
                    if "Stock Splits" in raw.columns.get_level_values(0)
                    else pd.DataFrame(
                        0, index=raw.index, columns=list(normalized_symbols),
                    )
                )
            else:
                symbol = normalized_symbols[0]
                values = (
                    raw["Stock Splits"].fillna(0)
                    if "Stock Splits" in raw.columns
                    else pd.Series(0, index=raw.index)
                )
                history = pd.DataFrame({symbol: values})
            _cache_set(_STOCK_SPLIT_HISTORY_CACHE, cache_key, history)
        except Exception:
            # The period's own action data is still useful. Coverage metadata
            # will expose zero adjustments instead of inventing split factors.
            history = None

    if history is None or history.empty:
        return current_splits
    if current_splits is None or getattr(current_splits, "empty", True):
        return history
    return history.combine_first(current_splits).sort_index()


# A ledger balance at or below this many shares counts as closed. Broker
# fractional rounding leaves dust like 0.0001 after a full sale.
_LOT_CLOSE_TOLERANCE_SHARES = 1e-3


def _transactions_aligned_to_current_lots(transactions, current_holdings):
    """Drop a closed cycle once a holding has been sold out and re-bought.

    Gains & Losses, dividends, and realized gains already scope to the live
    row's purchase_date (the earliest lot still open). Growth, Total Return,
    Growth 2, and the Dashboard tracker must use the same floor or a prior
    round-trip keeps compounding as if those shares were never sold. A trim
    that never went to zero leaves purchase_date on the original lot, so its
    intra-period buys and sells still replay.
    """
    lot_start_by_key = {}
    for holding in current_holdings or []:
        if not isinstance(holding, dict):
            continue
        try:
            quantity = float(holding.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0
        if quantity <= 1e-9:
            continue
        start = _portfolio_event_date(holding.get("purchase_date"))
        if start is None:
            continue
        key = holding.get("position_key") or (
            holding.get("profile_id"),
            str(holding.get("ticker") or "").strip().upper(),
        )
        previous = lot_start_by_key.get(key)
        if previous is None or start < previous:
            lot_start_by_key[key] = start
    if not lot_start_by_key:
        return list(transactions or [])

    def key_for(raw):
        return raw.get("position_key") or (
            raw.get("profile_id"),
            str(raw.get("ticker") or "").strip().upper(),
        )

    # purchase_date is the earliest lot still open, and a partial sale can
    # move it forward by using up the oldest lots first. That is not a closed
    # cycle: the position was held the whole time. Clip only where the
    # ledger itself reaches zero on or before purchase_date. Without this, a
    # trimmed WPC held since 2021 lost its 2021-2023 history and pushed
    # From First Trade's start to a later, unrelated ticker's first activity.
    flows_by_key = {}
    for raw in transactions or []:
        if not isinstance(raw, dict):
            continue
        key = key_for(raw)
        start = lot_start_by_key.get(key)
        if start is None:
            continue
        event_date = _portfolio_event_date(raw.get("transaction_date"))
        if event_date is None or event_date > start:
            continue
        txn_type = str(raw.get("transaction_type") or "BUY").strip().upper()
        if txn_type not in {"BUY", "SELL"}:
            continue
        try:
            shares = abs(float(raw.get("shares") or 0))
        except (TypeError, ValueError):
            continue
        day = flows_by_key.setdefault(key, {}).setdefault(event_date, [0.0, 0.0])
        if txn_type == "BUY":
            day[0] += shares
        else:
            day[1] += shares

    floor_by_key = {}
    for key, days in flows_by_key.items():
        balance = 0.0
        floor = None
        closed_after_day = False
        for event_date in sorted(days):
            buys, sells = days[event_date]
            if closed_after_day:
                floor = event_date
                closed_after_day = False
            # Dates carry no time, so a same-day round trip is read
            # sell-first: the position closed that day and the buy reopens it.
            # A sale that leaves the recorded balance at or below zero is a
            # close, including one of shares held before the ledger began.
            balance -= sells
            if sells > 0 and balance <= _LOT_CLOSE_TOLERANCE_SHARES:
                if buys > 0:
                    floor = event_date
                else:
                    closed_after_day = True
                balance = 0.0
            balance += buys
        if floor is not None:
            floor_by_key[key] = floor
        elif closed_after_day:
            # Closed before purchase_date with the rebuy on or after it.
            floor_by_key[key] = lot_start_by_key[key]

    clipped = []
    for raw in transactions or []:
        if not isinstance(raw, dict):
            continue
        floor = floor_by_key.get(key_for(raw))
        if floor is None:
            clipped.append(raw)
            continue
        event_date = _portfolio_event_date(raw.get("transaction_date"))
        if event_date is None or event_date >= floor:
            clipped.append(raw)
    return clipped


def _transactions_for_current_positions(transactions, current_holdings):
    """Keep transaction history only for position keys that are still open.

    The open-holdings footer and rows must cover the same scope. A
    transaction-only ticker is a fully closed position: replaying it in that
    footer while omitting it from the rows makes the footer differ from their
    sum and contaminates its time-weighted percentage. Match on profile plus
    canonical accounting symbol so an old lot in one account cannot leak into
    the same ticker that remains open in another account.
    """

    def position_key(row):
        explicit = row.get("position_key") if isinstance(row, dict) else None
        has_explicit_key = isinstance(explicit, (tuple, list)) and bool(explicit)
        profile_id = explicit[0] if has_explicit_key else row.get("profile_id")
        ticker = (
            explicit[1]
            if isinstance(explicit, (tuple, list)) and len(explicit) > 1
            else row.get("ticker")
        )
        return profile_id, _accounting_symbol_for_ticker(ticker)

    open_keys = set()
    for holding in current_holdings or []:
        if not isinstance(holding, dict):
            continue
        try:
            quantity = float(holding.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0
        if quantity > 1e-9:
            open_keys.add(position_key(holding))

    return [
        transaction
        for transaction in transactions or []
        if isinstance(transaction, dict) and position_key(transaction) in open_keys
    ]


def _should_apply_yahoo_split_adjustment(native_net, split_adjusted_net, snapshot_quantity):
    """Return True when as-traded shares should be converted into today's units.

    Yahoo Close is already in today's share basis. Schwab/Fidelity history is
    usually as-traded, so a later reverse split must scale those quantities or
    Start Value is priced in mixed units. Snowball's importer, though, already
    rewrites historical lots into today's units. Applying Yahoo's factor on top
    of that ledger makes the replay miss the saved snapshot, and the engine then
    invents an opening lot — overstating beginning value while current holdings
    still look right.

    Prefer the conversion that lands closer to the saved quantity. A tie (a
    round-trip that nets to zero either way) still converts, because the
    intra-period share count has to match Yahoo's split-adjusted close.
    """
    native_err = abs(float(snapshot_quantity or 0) - float(native_net or 0))
    split_err = abs(float(snapshot_quantity or 0) - float(split_adjusted_net or 0))
    return split_err <= native_err + 1e-8


def _event_date_key(value):
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()[:10]
    return str(value)[:10]


def _shares_after_yahoo_splits(ticker, event_date, shares, split_factors):
    """Multiply `shares` by Yahoo split factors strictly after `event_date`."""
    adjusted = float(shares or 0)
    for split_date, factor in split_factors.get(ticker) or ():
        if _event_date_key(split_date) <= _event_date_key(event_date):
            continue
        try:
            factor = float(factor)
        except (TypeError, ValueError):
            continue
        if factor <= 0 or math.isclose(factor, 1.0, rel_tol=1e-12, abs_tol=1e-12):
            continue
        adjusted *= factor
    return adjusted


def _scale_transaction_events_for_yahoo_prices(events, snapshots, split_factors):
    """Scale as-traded lots into Yahoo's share basis, per ticker.

    `events` is a sequence of `(date, ticker, type, shares)`. Tickers whose
    stored ledger already matches `snapshots` at least as well as the
    split-adjusted ledger are left untouched — Snowball import already did
    this conversion. Closed tickers omitted from `snapshots` compare against 0.
    """
    if not events or not split_factors:
        return list(events or [])

    native_net = {}
    split_net = {}
    had_split = {}
    for event_date, ticker, txn_type, shares in events:
        quantity = abs(float(shares or 0))
        signed = quantity if str(txn_type or "BUY").upper() == "BUY" else -quantity
        native_net[ticker] = native_net.get(ticker, 0.0) + signed
        adjusted = _shares_after_yahoo_splits(ticker, event_date, quantity, split_factors)
        split_signed = adjusted if signed >= 0 else -adjusted
        split_net[ticker] = split_net.get(ticker, 0.0) + split_signed
        if not math.isclose(adjusted, quantity, rel_tol=1e-12, abs_tol=1e-12):
            had_split[ticker] = True

    apply_for = {}
    snapshot_map = snapshots or {}
    for ticker in native_net:
        if not had_split.get(ticker):
            apply_for[ticker] = False
            continue
        apply_for[ticker] = _should_apply_yahoo_split_adjustment(
            native_net[ticker],
            split_net[ticker],
            snapshot_map.get(ticker, 0.0),
        )

    scaled = []
    for event_date, ticker, txn_type, shares in events:
        quantity = float(shares or 0)
        if apply_for.get(ticker):
            quantity = _shares_after_yahoo_splits(ticker, event_date, quantity, split_factors)
        scaled.append((event_date, ticker, txn_type, quantity))
    return scaled


# Share of the book that has to drop out before the replay stops being a
# portfolio return and starts being a return on whatever happened to survive.
# Below this a gap is a rounding error; at or above it the number is not the
# portfolio's and must not be presented as though it were.
_MATERIAL_COVERAGE_SHORTFALL = 0.02
# Past this the surviving slice is no longer a version of the portfolio at all,
# so the figure stops being a headline and becomes a footnote to the warning.
_SEVERE_COVERAGE_SHORTFALL = 0.20


def _holding_market_value(row):
    """Best available current value for one holding row."""
    for key in ("current_value", "market_value"):
        try:
            value = float(row.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if value:
            return abs(value)
    try:
        quantity = float(row.get("quantity") or 0)
    except (TypeError, ValueError):
        return 0.0
    for key in ("current_price", "price", "last_price"):
        try:
            price = float(row.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if price:
            return abs(quantity * price)
    # Cost basis last. It is the wrong number for a position that has moved,
    # but a stale weight still answers "is this most of the account?" — which
    # is the only question being asked here — far better than a zero does.
    for key in ("purchase_value", "broker_purchase_value"):
        try:
            value = float(row.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if value:
            return abs(value)
    return 0.0


def _money_market_symbols(symbols, current_holdings):
    """Return requested market symbols that can safely use a fixed $1 NAV."""
    requested = {
        str(symbol).strip().upper()
        for symbol in (symbols or [])
        if str(symbol or "").strip()
    }
    cash_symbols = {
        symbol for symbol in requested
        if _is_money_market_holding({"ticker": symbol})
    }
    for row in current_holdings or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        if symbol in requested and _is_money_market_holding(row):
            cash_symbols.add(symbol)
    return cash_symbols


def _bond_broker_price_series(symbol, index, transactions, current_holdings):
    """Step price series for a bond from broker prices, or None.

    Yahoo has no history for a CUSIP. Each trade's price holds from its date
    until the next one, the holding's saved price (from the latest positions
    file or trade) closes the window, and the first known price carries back
    to the start, so the bond counts at its broker value instead of dropping
    out of the portfolio's history.
    """
    points = []
    for txn in transactions or []:
        if not isinstance(txn, dict):
            continue
        sym = str(txn.get("market_symbol") or txn.get("ticker") or "").strip().upper()
        if sym != symbol:
            continue
        if str(txn.get("transaction_type") or "").strip().upper() not in {"BUY", "SELL"}:
            continue
        event_date = _portfolio_event_date(txn.get("transaction_date"))
        price = _safe_float_or_none(txn.get("price_per_share"))
        if event_date is not None and price and price > 0:
            points.append((pd.Timestamp(event_date), price))
    current = None
    for row in current_holdings or []:
        if not isinstance(row, dict):
            continue
        sym = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        price = _safe_float_or_none(row.get("current_price"))
        if sym == symbol and price and price > 0:
            current = price
    if not points and current is None:
        return None
    series = pd.Series(float("nan"), index=index, dtype=float)
    for event_date, price in sorted(points):
        later = series.index[series.index >= event_date]
        if len(later):
            series.loc[later[0]] = price
    if current is not None and len(series):
        series.iloc[-1] = current
    return series.ffill().bfill()


def _safe_float_or_none(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(number) else number


def _market_coverage_shortfall(
    missing_symbols,
    current_holdings,
    cash_equivalent_symbols=None,
):
    """Weigh the excluded symbols against the book they were excluded from.

    A list of dropped tickers cannot tell a reader whether the number built
    without them is off by a rounding error or is not their portfolio at all.
    Only the weight separates those, so it is measured here instead of being
    left to whoever reads the note. Symbols that are missing but hold no
    current value — a position closed inside the window — carry no weight and
    correctly raise nothing.

    A stable-NAV cash fund is different only after the replay has supplied its
    known $1.00 price. Silencing the warning while also leaving that balance out
    of Start and End Value overweights every risky asset in the portfolio. The
    caller therefore passes cash_equivalent_symbols only for funds it actually
    synthesized into the price frame; those balances count as covered here.
    """
    missing = {
        str(symbol).strip().upper()
        for symbol in (missing_symbols or [])
        if str(symbol or "").strip()
    }
    excluded_value = 0.0
    total_value = 0.0
    excluded_positions = 0
    cash_value = 0.0
    cash_positions = 0
    held_symbols = set()
    cash_symbols = {
        str(symbol).strip().upper()
        for symbol in (cash_equivalent_symbols or [])
        if str(symbol or "").strip()
    }
    held_unpriced = set()
    for row in current_holdings or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        if not symbol:
            continue
        value = _holding_market_value(row)
        total_value += value
        held_symbols.add(symbol)
        if symbol in cash_symbols:
            cash_value += value
            cash_positions += 1
            continue
        if symbol not in missing:
            continue
        excluded_value += value
        excluded_positions += 1
        held_unpriced.add(symbol)
    # No priced holdings means there is nothing to weigh against. Stay silent
    # rather than raising an alarm we cannot substantiate; the symbols are
    # still listed either way.
    weight = (excluded_value / total_value) if total_value > 0 else 0.0
    is_material = bool(held_unpriced) and weight >= _MATERIAL_COVERAGE_SHORTFALL
    if not is_material:
        severity = "none"
    elif weight >= _SEVERE_COVERAGE_SHORTFALL:
        severity = "severe"
    else:
        severity = "material"
    # Three reasons a symbol can be absent, and only one of them is a problem.
    # Splitting them here means every screen tells the same story instead of
    # each one re-deriving it from a flat list of tickers.
    return {
        "excluded_positions": excluded_positions,
        "excluded_value": round(excluded_value, 2),
        "covered_value": round(max(total_value - excluded_value, 0.0), 2),
        "portfolio_value": round(total_value, 2),
        "excluded_weight": round(weight, 6),
        "is_material": is_material,
        "severity": severity,
        "cash_equivalent_positions": cash_positions,
        "cash_equivalent_value": round(cash_value, 2),
        "cash_equivalent_symbols": sorted(cash_symbols),
        "held_unpriced_symbols": sorted(held_unpriced),
        "closed_unpriced_symbols": sorted(
            missing - cash_symbols - held_symbols,
        ),
    }


def _symbols_closed_outside_price_window(
    transactions,
    current_holdings,
    window_start,
    window_end,
):
    """Market symbols whose shares were flat for this whole price window.

    A closed ticker that last traded years earlier was never part of the
    replay, so naming it as unpriced makes Total Return and Growth disagree
    about a hole that this range does not have. Held symbols always stay.
    A symbol also stays when any of its positions lacks a dated buy or sell
    the replay could follow, because that ledger cannot prove the shares
    were already gone. A sell with no earlier buy closes shares that were
    already held. A later round trip does not stretch an earlier one across
    the gap between them.
    """
    if window_start is None or window_end is None:
        return set()

    held = set()
    for row in current_holdings or []:
        if not isinstance(row, dict):
            continue
        try:
            quantity = float(row.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0.0
        if quantity <= 1e-9:
            continue
        symbol = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        if symbol:
            held.add(symbol)

    positions = {}
    for raw in transactions or []:
        if not isinstance(raw, dict):
            continue
        symbol = str(raw.get("market_symbol") or raw.get("ticker") or "").strip().upper()
        if not symbol or symbol in held:
            continue
        explicit = raw.get("position_key")
        if isinstance(explicit, list):
            explicit = tuple(explicit)
        if not (isinstance(explicit, tuple) and explicit):
            explicit = (
                raw.get("profile_id"),
                str(raw.get("ticker") or "").strip().upper(),
            )
        entry = positions.setdefault(
            explicit, {"symbol": symbol, "events": [], "unproven": False},
        )
        if entry["symbol"] != symbol:
            entry["unproven"] = True
        event_date = _portfolio_event_date(raw.get("transaction_date"))
        try:
            shares = abs(float(raw.get("shares") or 0))
        except (TypeError, ValueError):
            shares = 0.0
        txn_type = str(raw.get("transaction_type") or "BUY").strip().upper()
        if shares <= 0:
            continue
        if event_date is None or txn_type not in {"BUY", "SELL"}:
            entry["unproven"] = True
            continue
        signed = shares if txn_type == "BUY" else -shares
        entry["events"].append((event_date, signed))

    outside = set()
    by_symbol = {}
    for entry in positions.values():
        by_symbol.setdefault(entry["symbol"], []).append(entry)
    for symbol, entries in by_symbol.items():
        if any(entry["unproven"] or not entry["events"] for entry in entries):
            continue
        overlaps = False
        for entry in entries:
            running = 0.0
            opened = None
            for event_date, signed in sorted(entry["events"], key=lambda item: item[0]):
                if signed < 0 and running <= 1e-9:
                    # Already held, with no opening row. Flat only after the sale,
                    # so a sale on or after the window still covers this range.
                    if event_date >= window_start:
                        overlaps = True
                        break
                    running = 0.0
                    opened = None
                    continue
                previous = running
                running = previous + signed
                if previous <= 1e-9 and running > 1e-9:
                    opened = event_date
                elif previous > 1e-9 and running <= 1e-9:
                    start = opened
                    if (
                        (start is None or start <= window_end)
                        and event_date >= window_start
                    ):
                        overlaps = True
                        break
                    running = 0.0
                    opened = None
            if overlaps:
                break
            if running > 1e-9:
                start = opened
                if start is None or start <= window_end:
                    overlaps = True
                    break
        if not overlaps:
            outside.add(symbol)
    return outside


_NON_ACTUAL_DISTRIBUTION_SOURCES = {
    "refresh_estimate", "projection", "estimate", "estimated",
}
_DISTRIBUTION_MATCH_LOOKBACK = datetime.timedelta(days=120)


def _distribution_payment_metadata_select(conn, alias=""):
    """SQL projection for optional payment-performance metadata.

    Tests and read-only databases can predate these columns.  The explicit
    legacy flag lets the policy preserve their former whole-ledger behavior,
    while initialized databases use the coverage dates backfilled by the
    migration in ``database.ensure_tables_exist``.
    """
    columns = _table_columns(conn, "dividend_payments")
    prefix = f"{alias}." if alias else ""

    def expression(column):
        return (
            f"{prefix}{column} AS {column}"
            if column in columns
            else f"NULL AS {column}"
        )

    coverage_available = int({"coverage_start_date", "coverage_end_date"} <= columns)
    return ", ".join([
        expression("ex_date"),
        expression("coverage_start_date"),
        expression("coverage_end_date"),
        f"{coverage_available} AS coverage_metadata_available",
    ])


def _merge_distribution_coverage_spans(spans):
    """Merge inclusive ISO-date spans; ``None`` is an unbounded endpoint."""
    normalized = []
    for start, end in spans or []:
        start_date = _portfolio_event_date(start) if start else None
        end_date = _portfolio_event_date(end) if end else None
        if (start and start_date is None) or (end and end_date is None):
            # None means open-ended. A date that cannot be read is not that:
            # treating it so would claim broker coverage for all of history.
            continue
        if start_date and end_date and end_date < start_date:
            start_date, end_date = end_date, start_date
        normalized.append((start_date, end_date))
    if not normalized:
        return []
    normalized.sort(key=lambda span: span[0] or datetime.date.min)
    merged = []
    for start, end in normalized:
        if not merged:
            merged.append([start, end])
            continue
        previous_start, previous_end = merged[-1]
        contiguous = (
            previous_end is None
            or start is None
            or start <= previous_end + datetime.timedelta(days=1)
        )
        if not contiguous:
            merged.append([start, end])
            continue
        if previous_end is None or end is None:
            merged[-1][1] = None
        elif end > previous_end:
            merged[-1][1] = end
    return [
        (
            start.isoformat() if start else None,
            end.isoformat() if end else None,
        )
        for start, end in merged
    ]


def _distribution_coverage_contains_window(spans, start, end):
    """Whether merged inclusive spans cover the complete requested window."""
    window_start = _portfolio_event_date(start) if start else None
    window_end = _portfolio_event_date(end) if end else None
    for span_start, span_end in _merge_distribution_coverage_spans(spans):
        parsed_start = _portfolio_event_date(span_start) if span_start else None
        parsed_end = _portfolio_event_date(span_end) if span_end else None
        starts_early_enough = parsed_start is None or (
            window_start is not None and parsed_start <= window_start
        )
        ends_late_enough = parsed_end is None or (
            window_end is not None and parsed_end >= window_end
        )
        if starts_early_enough and ends_late_enough:
            return True
    return False


def _distribution_payment_policy(payment_rows, period_range, allowed_tickers=None):
    """Normalize actual broker distributions for the shared tracker engine.

    Coverage is keyed by ``(profile_id, accounting_ticker)``. An account with
    actual payment history must not make another account holding the same
    ticker look covered, and refresh-generated estimates must never displace
    market-history fallback. Coverage is date-bounded: actual cash replaces
    Yahoo only inside periods a broker import says it covers, while Yahoo keeps
    filling the rest of a partial history. Performance events use ex-date when
    known and payment date otherwise; cash totals remain payment-date based.
    """
    allowed = (
        {
            _accounting_symbol_for_ticker(ticker)
            for ticker in allowed_tickers
            if str(ticker or "").strip()
        }
        if allowed_tickers is not None
        else None
    )
    start_date = (period_range or {}).get("start_date")
    end_date = (period_range or {}).get("end_date")
    period_start = _portfolio_event_date(start_date)
    period_end = _portfolio_event_date(end_date)
    covered_positions = set()
    coverage_by_position = {}
    events = []
    matching_payments = []
    totals_by_position = {}
    cash_totals_by_position = {}
    sources = set()

    for raw_row in payment_rows or []:
        row = dict(raw_row)
        ticker = _accounting_symbol_for_ticker(row.get("ticker"))
        if not ticker or (allowed is not None and ticker not in allowed):
            continue
        source = str(row.get("source") or "").strip()
        if source.lower() in _NON_ACTUAL_DISTRIBUTION_SOURCES:
            continue
        position_key = (row.get("profile_id"), ticker)
        covered_positions.add(position_key)

        payment_date = str(row.get("payment_date") or "")[:10]
        ex_date = str(row.get("ex_date") or "")[:10]
        effective_date = ex_date or payment_date
        coverage_start = str(row.get("coverage_start_date") or "")[:10] or None
        coverage_end = str(row.get("coverage_end_date") or "")[:10] or None
        if not row.get("coverage_metadata_available"):
            # Old read-only schemas cannot carry completeness metadata. Keep
            # their established behavior; initialized databases are migrated
            # to explicit, conservative spans before this function is called.
            coverage_start = coverage_end = None
        elif not coverage_start or not coverage_end:
            # A lone/manual payment proves that event, not the position's whole
            # history. This point span also prevents double-counting its market
            # distribution while leaving every other date on Yahoo fallback.
            coverage_start = coverage_end = effective_date or payment_date
        coverage_by_position.setdefault(position_key, []).append(
            (coverage_start, coverage_end)
        )

        if source:
            sources.add(source)
        if not payment_date or not effective_date:
            continue
        try:
            amount = float(row.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(amount):
            continue

        if (
            (not start_date or payment_date >= start_date)
            and (not end_date or payment_date <= end_date)
        ):
            cash_totals_by_position[position_key] = (
                cash_totals_by_position.get(position_key, 0.0) + amount
            )
        event = {
            "position_key": position_key,
            "ticker": ticker,
            "payment_date": payment_date,
            "ex_date": ex_date or None,
            "effective_date": effective_date,
            "amount": amount,
        }
        if start_date and effective_date < start_date:
            day = _portfolio_event_date(effective_date)
            if day and period_start and period_start - day <= _DISTRIBUTION_MATCH_LOOKBACK:
                matching_payments.append({**event, "match_only": True})
            continue
        if end_date and effective_date > end_date:
            # A later import can confirm the amount of an ex-date already in
            # this range. It contributes only if it matches that market event.
            if not ex_date and period_end:
                day = _portfolio_event_date(payment_date)
                if day and day - period_end <= _DISTRIBUTION_MATCH_LOOKBACK:
                    matching_payments.append({**event, "match_only": True})
            continue
        events.append(event)
        totals_by_position[position_key] = (
            totals_by_position.get(position_key, 0.0) + amount
        )
    coverage_by_position = {
        position: _merge_distribution_coverage_spans(spans)
        for position, spans in coverage_by_position.items()
    }
    fully_covered_positions = {
        position for position, spans in coverage_by_position.items()
        if _distribution_coverage_contains_window(spans, start_date, end_date)
    }

    return {
        "covered_positions": covered_positions,
        "fully_covered_positions": fully_covered_positions,
        "coverage_by_position": coverage_by_position,
        "events": events,
        "replay_events": events + matching_payments,
        "totals_by_position": totals_by_position,
        "cash_totals_by_position": cash_totals_by_position,
        "sources": sorted(sources),
    }


def _tracker_position_keys(transactions, holdings):
    """Return canonical account-position keys represented by a tracker run."""
    keys = set()
    for row in list(transactions or []) + list(holdings or []):
        if not isinstance(row, dict):
            continue
        explicit = row.get("position_key")
        if isinstance(explicit, (tuple, list)) and len(explicit) > 1:
            keys.add((explicit[0], _accounting_symbol_for_ticker(explicit[1])))
        else:
            keys.add((
                row.get("profile_id"),
                _accounting_symbol_for_ticker(row.get("ticker")),
            ))
    return {key for key in keys if key[1]}


def _distribution_source_label(
    covered_positions,
    transactions,
    holdings,
    fully_covered_positions=None,
    used_yahoo_in_broker_coverage=False,
):
    """Describe the actual/market mix for one tracker scope."""
    positions = _tracker_position_keys(transactions, holdings)
    covered = positions & set(covered_positions or [])
    if not covered:
        return "Yahoo market history"
    complete = (
        set(fully_covered_positions)
        if fully_covered_positions is not None
        else covered
    )
    uncovered_count = len(positions - complete)
    if used_yahoo_in_broker_coverage:
        return "Broker payment history with Yahoo ex-date distributions"
    if not uncovered_count:
        return "Broker payment history"
    return (
        "Broker payment history with Yahoo market history for "
        f"{uncovered_count} partially covered or uncovered account-position"
        f"{'' if uncovered_count == 1 else 's'}"
    )


def _tracker_market_window(download, symbols, period, payment_events):
    """Keep enough market history to match payments without moving the price baseline."""
    kwargs = dict(period["yf_kwargs"])
    start = _portfolio_event_date(period.get("start_date"))
    payment_days = (
        _portfolio_event_date(event["payment_date"])
        for event in payment_events if not event["ex_date"]
    )
    needs_lookback = start and any(
        pd.notna(day) and abs(day - start) <= _DISTRIBUTION_MATCH_LOOKBACK for day in payment_days
    )
    market_options = {"auto_adjust": False, "actions": True, "progress": False}
    if not needs_lookback:
        return download(" ".join(symbols), **kwargs, **market_options), None

    price_start = _portfolio_event_date(kwargs.get("start"))
    anchor = kwargs.pop("anchor_on_or_before", None)
    bars = kwargs.pop("trim_to_last_bars", None)
    kwargs["start"] = (start - _DISTRIBUTION_MATCH_LOOKBACK).isoformat()
    raw = download(" ".join(symbols), **kwargs, **market_options)
    if raw.empty:
        return raw, None
    fields = _field_symbol_market_frame(raw, symbols)
    actions = [fields[field] for field in ("Dividends", "Capital Gains") if field in fields]
    history = None
    if actions:
        history = actions[0].fillna(0)
        for action in actions[1:]:
            history = history.add(action.fillna(0), fill_value=0)
    if price_start:
        raw = raw.loc[raw.index.date >= price_start]
    return _trim_to_last_bars(_anchor_from_prior_close(raw, anchor), bars), history


def _reconcile_tracker_payments(
    row_days, distribution_history, payment_events, included_positions, share_events,
    position_market_symbols, period,
):
    """Match ex-dates before applying the visible window to broker dollars."""
    import numpy as np

    recorded = np.zeros(len(row_days))
    replaced = {}
    undated = []
    resolved_dates = {}
    period_start = _portfolio_event_date((period or {}).get("start_date"))
    period_end = _portfolio_event_date((period or {}).get("end_date"))

    def record(position, pay_date, day, amount, *, matched, match_only):
        if matched:
            replaced.setdefault(position, set()).add(day)
            resolved_dates[(position, pay_date)] = day.isoformat()
        elif match_only:
            return
        if (period_start and day < period_start) or (period_end and day > period_end):
            return
        # An in-period payment can post on a non-trading day after the final quote.
        row = min(bisect.bisect_left(row_days, day), len(row_days) - 1)
        recorded[row] += amount

    for event in payment_events or ():
        if not isinstance(event, dict):
            continue
        position = event.get("position_key")
        if isinstance(position, list):
            position = tuple(position)
        if position not in included_positions:
            continue
        payment_date = _portfolio_event_date(event.get("payment_date"))
        ex_date = _portfolio_event_date(event.get("ex_date"))
        effective_date = ex_date or _portfolio_event_date(event.get("effective_date")) or payment_date
        try:
            amount = float(event.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        if effective_date is None or not math.isfinite(amount):
            continue
        match_only = event.get("match_only", False)
        if ex_date is not None:
            record(position, payment_date, ex_date, amount, matched=True, match_only=match_only)
        else:
            undated.append((payment_date or effective_date, position, amount, match_only))

    positions_to_match = {position for _, position, _, _ in undated}
    balances = {}
    for day, position, _, delta in share_events:
        if position not in positions_to_match:
            continue
        dates, shares = balances.setdefault(position, ([], []))
        dates.append(day)
        shares.append((shares[-1] if shares else 0.0) + delta)

    market_events = {}

    def candidates(position, payment_date):
        symbol = position_market_symbols.get(position)
        if symbol not in distribution_history.columns:
            return ()
        if symbol not in market_events:
            amounts = distribution_history[symbol]
            amounts = amounts[np.isfinite(amounts) & (amounts != 0)]
            market_events[symbol] = (list(amounts.index.date), amounts.tolist())
        dates, amounts = market_events[symbol]
        first = bisect.bisect_left(dates, payment_date - _DISTRIBUTION_MATCH_LOOKBACK)
        last = bisect.bisect_right(dates, payment_date)
        return zip(reversed(dates[first:last]), reversed(amounts[first:last]))

    unmatched = []
    for payment_date, position, amount, match_only in sorted(undated, key=lambda item: item[0]):
        taken = replaced.setdefault(position, set())
        trade_dates, quantities = balances.get(position, ((), ()))
        for ex_date, per_share in candidates(position, payment_date):
            if ex_date in taken:
                continue
            prior = bisect.bisect_left(trade_dates, ex_date) - 1
            shares = quantities[prior] if prior >= 0 else 0.0
            expected = shares * per_share
            # Market rates can be rounded to three decimals and broker cash to cents.
            if shares > 0 and amount * expected > 0 and abs(amount - expected) <= 0.01 + shares * 0.0005:
                record(position, payment_date, ex_date, amount, matched=True, match_only=match_only)
                break
        else:
            if not match_only:
                unmatched.append((payment_date, position, amount))

    for payment_date, position, amount in unmatched:
        # Keep the payment date when we cannot confirm the ex-date. Retain the
        # closest-event fallback for broker amounts that differ from market history.
        record(position, payment_date, payment_date, amount, matched=False, match_only=False)
        taken = replaced[position]
        candidate = next(
            (day for day, _ in candidates(position, payment_date) if day >= row_days[0] and day not in taken),
            None,
        )
        if candidate is not None:
            taken.add(candidate)

    replacement_rows = {
        position: {bisect.bisect_left(row_days, day) for day in dates if row_days[0] <= day <= row_days[-1]}
        for position, dates in replaced.items()
    }
    return recorded, replacement_rows, resolved_dates


def _build_transaction_aware_portfolio_series(
    close,
    adjusted_close,
    dividends,
    capital_gains,
    transactions,
    current_holdings,
    stock_splits=None,
    actual_distribution_events=None,
    actual_distribution_covered_positions=None,
    actual_distribution_coverage=None,
    distribution_match_history=None,
    distribution_period=None,
    include_distribution_details=False,
):
    """Build cash-flow-adjusted portfolio return indexes.

    Dated BUY/SELL activity changes portfolio quantities after that day's
    return is measured. The index level therefore moves only with market
    performance, not when capital enters or leaves through a trade. Holdings
    without any transaction history begin on their saved purchase date, then
    their import date, or (when neither exists) the final market date. A
    holding is never assumed to have existed since the ticker's first quote.
    Currently held positions replay only the lots still open, so a sold-and-
    re-bought ticker matches Gains & Losses instead of compounding the closed
    cycle as if those shares were never sold.
    """
    empty = {
        "price": [],
        "pricediv": [],
        "total": [],
        "market_value": [],
        "price_gain_dollar": 0.0,
        "distribution_dollar": 0.0,
        "used_yahoo_in_broker_coverage": False,
        "resolved_payment_dates": {},
        "market_distribution_details": [],
        "total_gain_dollar": 0.0,
        "price_gain_dollar_series": [],
        "distribution_dollar_series": [],
        "total_gain_dollar_series": [],
        "actual_start_date": None,
        "actual_end_date": None,
        "transaction_count": 0,
        "fallback_positions": 0,
        "inferred_opening_positions": 0,
        "inferred_opening_detail": [],
        "inferred_closing_positions": 0,
        "inferred_closing_detail": [],
        "split_adjusted_transactions": 0,
        "split_adjusted_positions": 0,
        "start_price": None,
        "end_price": None,
        "missing_market_symbols": [],
        "coverage_shortfall": _market_coverage_shortfall([], current_holdings),
        "fallback_date_sources": {
            "purchase_date": 0,
            "import_date": 0,
            "current_snapshot": 0,
        },
    }
    if close is None or close.empty:
        return empty

    # Replay the open lot (clipped to purchase_date) so a sold-and-rebought
    # ticker does not keep compounding the closed cycle. The Start Value flag
    # must not use that clipped gap: recording an opening lot only fixes a
    # shortfall in the full ledger, and offering it for a clip-only gap would
    # double-count shares that are already on record.
    raw_transactions = list(transactions or [])
    included_position_keys = _tracker_position_keys(
        raw_transactions,
        current_holdings,
    )
    distribution_coverage_by_position = {}
    for raw_position, spans in (actual_distribution_coverage or {}).items():
        position = tuple(raw_position) if isinstance(raw_position, list) else raw_position
        if position not in included_position_keys:
            continue
        distribution_coverage_by_position[position] = (
            _merge_distribution_coverage_spans(spans)
        )
    # Backward-compatible callers supplied only a set, which meant complete
    # coverage for the whole window. New database-backed callers always pass
    # explicit spans so a partial import cannot silence Yahoo for every date.
    for position in set(actual_distribution_covered_positions or []):
        position = tuple(position) if isinstance(position, list) else position
        if position in included_position_keys:
            distribution_coverage_by_position.setdefault(position, [(None, None)])
    covered_distribution_positions = set(distribution_coverage_by_position)
    transactions = _transactions_aligned_to_current_lots(
        raw_transactions, current_holdings,
    )

    requested_market_symbols = sorted({
        str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        for row in list(transactions or []) + list(current_holdings or [])
        if isinstance(row, dict)
        and str(row.get("market_symbol") or row.get("ticker") or "").strip()
    })
    money_market_symbols = _money_market_symbols(
        requested_market_symbols,
        current_holdings,
    )

    prices = close.copy()
    if prices.index.has_duplicates:
        prices = prices.loc[~prices.index.duplicated(keep="last")]
    if prices.columns.has_duplicates:
        prices = prices.loc[:, ~prices.columns.duplicated(keep="first")]
    prices.index = pd.to_datetime(prices.index)
    prices = prices.sort_index().apply(pd.to_numeric, errors="coerce")
    # A return needs a real observation to open the window and a real one to
    # close it. Do not treat a lone quote followed by forward-filled blanks as
    # valid historical coverage.
    #
    # "At least two non-null bars" is a safe proxy for that on a long window and
    # stops being one as the window shrinks. 1D trims the frame to exactly two
    # rows, where the very same proxy quietly means "a perfect 2-of-2 hit rate
    # or you are deleted from the portfolio" — and on a 266-ticker book split
    # into eleven separate downloads, one missed print takes the whole position
    # out of Start Value, End Value and the return at once. Test the boundaries
    # directly so the requirement scales with the window instead of hardening
    # into a demand for perfection.
    row_count = int(len(prices.index))
    # Closed names whose shares never overlapped this downloaded window were
    # not part of the replay. Dropping them here keeps Total Return, Growth,
    # and Growth in dollars naming the same in-range tickers.
    outside_window = _symbols_closed_outside_price_window(
        transactions,
        current_holdings,
        prices.index[0].date(),
        prices.index[-1].date(),
    )

    def reported_missing(symbols):
        return sorted(set(symbols) - outside_window)

    def _has_return_coverage(column):
        observed = prices[column].notna()
        if not bool(observed.any()):
            return False
        if row_count <= _SHORT_WINDOW_MAX_ROWS:
            # On a window this short the two boundaries *are* the measurement.
            # A price carried in from real pre-window history counts: the carry
            # happens before the trim, off an actual close, never off a blank.
            return bool(observed.iloc[0]) and bool(observed.iloc[-1])
        return int(observed.sum()) >= 2

    # Yahoo commonly returns only today's $1 quote for money-market funds. A
    # single bar is not historical coverage, but dropping the fund altogether
    # is worse: it removes cash from both boundary values and overweights every
    # remaining asset's return. Fill only positively identified stable-NAV
    # funds, preserving any real observations in case a fund ever breaks $1.
    synthetic_cash_equivalent_symbols = set()
    for symbol in money_market_symbols:
        if symbol in prices.columns and _has_return_coverage(symbol):
            continue
        if symbol in prices.columns:
            prices[symbol] = prices[symbol].fillna(1.0)
        else:
            prices[symbol] = 1.0
        synthetic_cash_equivalent_symbols.add(symbol)

    # Bonds held under a CUSIP: Yahoo never has them, so they are valued from
    # broker trade and position prices rather than dropped from the history.
    bond_symbols = set()
    for symbol in requested_market_symbols:
        if not _is_bond_cusip(symbol):
            continue
        series = _bond_broker_price_series(
            symbol, prices.index, raw_transactions, current_holdings,
        )
        if series is None:
            continue
        prices[symbol] = series
        bond_symbols.add(symbol)
        synthetic_cash_equivalent_symbols.add(symbol)

    valid_price_columns = [
        column for column in prices.columns
        if _has_return_coverage(column)
    ]
    prices = prices[valid_price_columns].ffill()
    if prices.empty:
        missing_market_symbols = reported_missing(requested_market_symbols)
        return {
            **empty,
            "missing_market_symbols": missing_market_symbols,
            "coverage_shortfall": _market_coverage_shortfall(
                missing_market_symbols,
                current_holdings,
                synthetic_cash_equivalent_symbols,
            ),
        }
    missing_market_symbols = reported_missing(
        set(requested_market_symbols) - {
            str(column).strip().upper() for column in prices.columns
        }
    )
    coverage_shortfall = _market_coverage_shortfall(
        missing_market_symbols,
        current_holdings,
        synthetic_cash_equivalent_symbols,
    )

    def aligned_frame(frame, fill_value=None):
        if frame is None or frame.empty:
            result = pd.DataFrame(index=prices.index, columns=prices.columns, dtype=float)
        else:
            result = frame.copy()
            if result.index.has_duplicates:
                result = result.loc[~result.index.duplicated(keep="last")]
            if result.columns.has_duplicates:
                result = result.loc[:, ~result.columns.duplicated(keep="first")]
            result.index = pd.to_datetime(result.index)
            result = result.reindex(index=prices.index, columns=prices.columns)
            result = result.apply(pd.to_numeric, errors="coerce")
        return result.fillna(fill_value) if fill_value is not None else result.ffill()

    adjusted = aligned_frame(adjusted_close)
    for symbol in bond_symbols:
        if symbol in adjusted.columns and symbol in prices.columns:
            adjusted[symbol] = adjusted[symbol].fillna(prices[symbol])
    distributions = aligned_frame(dividends, 0).add(
        aligned_frame(capital_gains, 0),
        fill_value=0,
    )

    # Yahoo's historical Close is expressed in today's split-adjusted share
    # units. Schwab/Fidelity history is usually the quantity that traded at
    # the time; Snowball's importer already converts those lots into today's
    # units. Convert with Yahoo's split series only when that gets the ledger
    # closer to the saved snapshot — otherwise a reverse split is applied
    # twice, the replay invents an opening lot, and Start Value jumps while
    # current holdings still look right. Keep the action history independent
    # of the plotted price window because a split after a transaction still
    # changes the units of an as-traded quantity.
    if stock_splits is None or getattr(stock_splits, "empty", True):
        split_history = pd.DataFrame()
    else:
        split_history = stock_splits.copy()
        if isinstance(split_history, pd.Series):
            split_history = split_history.to_frame()
        if split_history.index.has_duplicates:
            split_history = split_history.loc[
                ~split_history.index.duplicated(keep="last")
            ]
        if split_history.columns.has_duplicates:
            split_history = split_history.loc[
                :, ~split_history.columns.duplicated(keep="first")
            ]
        split_history.index = pd.to_datetime(split_history.index)
        split_history = (
            split_history.sort_index()
            .apply(pd.to_numeric, errors="coerce")
            .fillna(0)
        )

    first_market_date = prices.index[0].date()
    last_market_date = prices.index[-1].date()
    events = []
    transaction_positions = set()
    transaction_deltas = {}
    transaction_symbols = {}
    first_transaction_dates = {}
    last_transaction_dates = {}
    valid_transaction_events = 0
    split_adjusted_transactions = 0
    split_adjusted_positions = set()
    last_market_timestamp = pd.Timestamp(last_market_date)

    import bisect

    split_factor_cache = {}
    # A symbol's real splits up to the last market day, in date order: the
    # frame is scanned once per symbol, so each trade costs a bisect instead of
    # a scan of its own. Built on first use, so an index that cannot be compared
    # with a date still fails only when a trade needs it.
    split_events_by_symbol = {}

    def split_events_for(symbol):
        if symbol not in split_events_by_symbol:
            split_dates, split_values = [], []
            if symbol in split_history.columns:
                series = split_history[symbol]
                applicable = series[
                    (series.index <= last_market_timestamp)
                    & (series > 0)
                    & (series != 1)
                ]
                split_dates = list(applicable.index)
                split_values = [float(value) for value in applicable]
            split_events_by_symbol[symbol] = (split_dates, split_values)
        return split_events_by_symbol[symbol]

    def split_factor_after(symbol, event_date):
        split_dates, split_values = split_events_for(symbol)
        if not split_values:
            return 1.0
        cache_key = (symbol, event_date)
        if cache_key in split_factor_cache:
            return split_factor_cache[cache_key]
        # Multiply the later splits oldest first, as the frame scan did, so the
        # product is the same float.
        factor = 1.0
        first_later = bisect.bisect_right(split_dates, pd.Timestamp(event_date))
        for value in split_values[first_later:]:
            factor *= value
        split_factor_cache[cache_key] = factor
        return factor

    def parse_share_event(txn):
        if not isinstance(txn, dict):
            return None
        symbol = str(txn.get("market_symbol") or txn.get("ticker") or "").strip().upper()
        event_date = _portfolio_event_date(txn.get("transaction_date"))
        try:
            shares = abs(float(txn.get("shares") or 0))
        except (TypeError, ValueError):
            shares = 0
        txn_type = str(txn.get("transaction_type") or "BUY").strip().upper()
        position_key = txn.get("position_key") or (
            txn.get("profile_id"),
            str(txn.get("ticker") or "").strip().upper(),
        )
        if event_date is None or shares <= 0 or txn_type not in {"BUY", "SELL"}:
            return None
        native_signed = shares if txn_type == "BUY" else -shares
        split_factor = split_factor_after(symbol, event_date)
        return position_key, symbol, event_date, native_signed, split_factor

    current_quantities = {}
    for holding in current_holdings or []:
        position_key = holding.get("position_key") or (
            holding.get("profile_id"),
            str(holding.get("ticker") or "").strip().upper(),
        )
        try:
            current_quantities[position_key] = (
                current_quantities.get(position_key, 0.0)
                + float(holding.get("quantity") or 0)
            )
        except (TypeError, ValueError):
            current_quantities.setdefault(position_key, 0.0)

    native_unclipped = {}
    split_unclipped = {}
    had_split = {}
    unclipped_first_dates = {}
    for txn in raw_transactions:
        parsed = parse_share_event(txn)
        if parsed is None:
            continue
        position_key, _, event_date, native_signed, split_factor = parsed
        native_unclipped[position_key] = (
            native_unclipped.get(position_key, 0.0) + native_signed
        )
        split_unclipped[position_key] = (
            split_unclipped.get(position_key, 0.0) + native_signed * split_factor
        )
        if not math.isclose(split_factor, 1.0, rel_tol=1e-12, abs_tol=1e-12):
            had_split[position_key] = True
        unclipped_first_dates[position_key] = min(
            event_date,
            unclipped_first_dates.get(position_key, event_date),
        )

    apply_split_by_key = {}
    for position_key in set(native_unclipped) | set(current_quantities):
        if not had_split.get(position_key):
            apply_split_by_key[position_key] = False
            continue
        apply_split_by_key[position_key] = _should_apply_yahoo_split_adjustment(
            native_unclipped.get(position_key, 0.0),
            split_unclipped.get(position_key, 0.0),
            current_quantities.get(position_key, 0.0),
        )

    def chosen_signed(position_key, native_signed, split_factor):
        if apply_split_by_key.get(position_key):
            return native_signed * split_factor, not math.isclose(
                split_factor, 1.0, rel_tol=1e-12, abs_tol=1e-12,
            )
        return native_signed, False

    unclipped_deltas = {}
    for position_key, native_net in native_unclipped.items():
        if apply_split_by_key.get(position_key):
            unclipped_deltas[position_key] = split_unclipped.get(position_key, native_net)
        else:
            unclipped_deltas[position_key] = native_net

    for txn in transactions or []:
        if not isinstance(txn, dict):
            continue
        position_key = txn.get("position_key") or (
            txn.get("profile_id"),
            str(txn.get("ticker") or "").strip().upper(),
        )
        transaction_positions.add(position_key)
        parsed = parse_share_event(txn)
        if parsed is None:
            continue
        position_key, symbol, event_date, native_signed, split_factor = parsed
        signed_shares, split_adjusted = chosen_signed(
            position_key, native_signed, split_factor,
        )
        if split_adjusted:
            split_adjusted_transactions += 1
            split_adjusted_positions.add(position_key)
        transaction_deltas[position_key] = (
            transaction_deltas.get(position_key, 0.0) + signed_shares
        )
        transaction_symbols[position_key] = symbol
        first_transaction_dates[position_key] = min(
            event_date,
            first_transaction_dates.get(position_key, event_date),
        )
        last_transaction_dates[position_key] = max(
            event_date,
            last_transaction_dates.get(position_key, event_date),
        )
        if symbol not in prices.columns or event_date > last_market_date:
            continue
        events.append((event_date, position_key, symbol, signed_shares))
        valid_transaction_events += 1

    # Broker transaction exports frequently begin with a DRIP or SELL for a
    # position that was already open before the export's first row. Reconcile
    # each position backward from today's saved quantity so the missing
    # opening lot is present, while still using the first recorded activity as
    # the earliest defensible ownership boundary.
    inferred_opening_positions = 0
    inferred_closing_positions = 0
    # Replay still invents shares so the clipped open-lot arithmetic lands on
    # the saved quantity. The Start Value flag is only for a shortfall the
    # Record-opening-lot action would actually close: buys and sells across
    # the whole ledger, not a gap created by hiding the closed cycle. Those
    # two look the same in the clipped replay and only the full net tells
    # them apart.
    inferred_opening_detail = []
    inferred_closing_detail = []
    for position_key, net_delta in transaction_deltas.items():
        symbol = transaction_symbols.get(position_key)
        if symbol not in prices.columns:
            continue
        snapshot_quantity = current_quantities.get(position_key, 0.0)
        opening_quantity = snapshot_quantity - net_delta
        if opening_quantity > 1e-8:
            first_activity = first_transaction_dates.get(position_key)
            if first_activity is None:
                continue
            # Keep the inferred opening lot immediately before its first
            # recorded activity even when that activity predates the requested
            # market window.  The first rendered row replays all earlier
            # events, so clamping this seed to first_market_date would apply
            # historical sales first and then add the opening lot a second
            # time.  That turns a modest current position into a fictitious
            # six-figure balance on short/YTD periods.
            seed_date = first_activity - datetime.timedelta(days=1)
            if seed_date > last_market_date:
                continue
            events.append((seed_date, position_key, symbol, opening_quantity))
            full_net = unclipped_deltas.get(position_key, 0.0)
            true_gap = snapshot_quantity - full_net
            if true_gap <= 1e-8:
                continue
            inferred_opening_positions += 1
            first_recorded = unclipped_first_dates.get(position_key, first_activity)
            flag_seed = first_recorded - datetime.timedelta(days=1)
            inferred_opening_detail.append({
                "market_symbol": symbol,
                "ticker": (
                    position_key[1]
                    if isinstance(position_key, (tuple, list)) and len(position_key) > 1
                    else symbol
                ),
                "profile_id": (
                    position_key[0]
                    if isinstance(position_key, (tuple, list)) and position_key
                    else None
                ),
                "shares": round(true_gap, 6),
                "seed_date": flag_seed.isoformat(),
                "ledger_net_shares": round(full_net, 6),
                "snapshot_quantity": round(snapshot_quantity, 6),
            })
        elif opening_quantity < -1e-8:
            # The transaction export contains more net purchases than the
            # authoritative current snapshot. The missing close/transfer must
            # not leave a phantom holding earning returns through today. Close
            # the excess at the last recorded activity inside this window and
            # expose the reconciliation count to every consumer.
            close_date = min(
                last_market_date,
                last_transaction_dates.get(position_key, last_market_date),
            )
            close_date = max(first_market_date, close_date)
            events.append((close_date, position_key, symbol, opening_quantity))
            inferred_closing_positions += 1
            # A count alone cannot answer the only question a reader has:
            # which positions, and is the ledger actually wrong? The clipped
            # replay drops closed cycles, so it can run long for a position
            # whose full ledger reconciles perfectly. Carrying the unclipped
            # net beside the snapshot is what separates that harmless
            # bookkeeping from a missing sale, purchase, or transfer.
            full_net = unclipped_deltas.get(position_key, 0.0)
            ledger_difference = full_net - snapshot_quantity
            if ledger_difference > 1e-8:
                ledger_gap_direction = "surplus"
            elif ledger_difference < -1e-8:
                ledger_gap_direction = "deficit"
            else:
                ledger_gap_direction = "none"
            inferred_closing_detail.append({
                "market_symbol": symbol,
                "ticker": (
                    position_key[1]
                    if isinstance(position_key, (tuple, list)) and len(position_key) > 1
                    else symbol
                ),
                "profile_id": (
                    position_key[0]
                    if isinstance(position_key, (tuple, list)) and position_key
                    else None
                ),
                "shares": round(-opening_quantity, 6),
                "close_date": close_date.isoformat(),
                "replayed_net_shares": round(net_delta, 6),
                "ledger_net_shares": round(full_net, 6),
                "snapshot_quantity": round(snapshot_quantity, 6),
                "ledger_difference_shares": round(ledger_difference, 6),
                "ledger_gap": ledger_gap_direction != "none",
                "ledger_gap_direction": ledger_gap_direction,
                # Preserve the original field for older consumers while the
                # signed direction distinguishes a missing sale from a missing
                # purchase. Both require attention; neither is an earlier-lot
                # reconciliation.
                "ledger_surplus": ledger_gap_direction == "surplus",
            })

    fallback_positions = 0
    fallback_date_sources = {
        "purchase_date": 0,
        "import_date": 0,
        "current_snapshot": 0,
    }
    for holding in current_holdings or []:
        symbol = str(holding.get("market_symbol") or holding.get("ticker") or "").strip().upper()
        position_key = holding.get("position_key") or (
            holding.get("profile_id"),
            str(holding.get("ticker") or "").strip().upper(),
        )
        if symbol not in prices.columns or position_key in transaction_positions:
            continue
        try:
            shares = float(holding.get("quantity") or 0)
        except (TypeError, ValueError):
            shares = 0
        if shares <= 0:
            continue
        event_date = _portfolio_event_date(holding.get("purchase_date"))
        date_source = "purchase_date"
        if event_date is None:
            event_date = _portfolio_event_date(holding.get("import_date"))
            date_source = "import_date"
        if event_date is None:
            event_date = last_market_date
            date_source = "current_snapshot"
        if event_date > last_market_date:
            continue
        events.append((event_date, position_key, symbol, shares))
        fallback_positions += 1
        fallback_date_sources[date_source] += 1

    import numpy as np

    events.sort(key=lambda item: item[0])
    symbols = list(prices.columns)
    symbol_indexes = {symbol: index for index, symbol in enumerate(symbols)}
    price_matrix = prices.to_numpy(dtype=float)
    adjusted_matrix = adjusted.to_numpy(dtype=float)
    distribution_matrix = distributions.to_numpy(dtype=float)
    position_market_symbols = {}
    for row in [*raw_transactions, *(current_holdings or [])]:
        if not isinstance(row, dict):
            continue
        position_key = row.get("position_key")
        if isinstance(position_key, list):
            position_key = tuple(position_key)
        if position_key not in included_position_keys:
            continue
        symbol = str(row.get("market_symbol") or row.get("ticker") or "").strip().upper()
        if symbol:
            position_market_symbols[position_key] = symbol

    coverage_dates_by_position = {
        position: [
            (
                _portfolio_event_date(start) if start else None,
                _portfolio_event_date(end) if end else None,
            )
            for start, end in spans
        ]
        for position, spans in distribution_coverage_by_position.items()
    }
    # Sorted with the index, so a date range is two bisects instead of a walk
    # over every row for every payment and every position.
    row_days = [timestamp.date() for timestamp in prices.index]
    use_resolved_distributions = bool(
        covered_distribution_positions or actual_distribution_events
    )

    # Shares held once each row's trades are in: by symbol always, and by
    # account-position when broker cash decides whose income a row counts. One
    # walk over the dated events fills both, so the return math below runs on
    # whole columns. Asking every position about every day in Python made a
    # five-year range ten times slower with payment history than without it.
    #
    # A running total that dips below zero must stay negative until the
    # offsetting buy arrives. Clamping it at zero absorbed the sale and left
    # every later buy standing as shares the account no longer owns: a same-day
    # SELL/BUY pair ordered sell-first (dates carry no time) ended the replay
    # holding the buy outright. Valuation already ignores non-positive
    # quantities, so a transient negative simply drops the position from those
    # days instead of inflating the balance forever.
    #
    # That is decided per account-position, the way the broker-cash side
    # already does it, before a symbol's shares are added up. Netting first let
    # one account's negative balance cancel shares another account really
    # held: one account's CATX ledger ran 50 shares short for a month, its own
    # replay ignored them, and Owner's valued 2,000 CATX against the 2,050 the
    # other two accounts held. Owner's price return came out $240.00 away from
    # its accounts added up, and with payment history its total return put
    # 2,050 shares' ending value over 2,000 shares' starting value every day of
    # that month (43.76% over five years against 38.93%).
    position_indexes = {}
    if use_resolved_distributions:
        for _, position_key, _, _ in events:
            position_indexes.setdefault(position_key, len(position_indexes))
    symbol_shares = np.zeros((row_count, len(symbols)))
    position_shares = np.zeros((row_count, len(position_indexes)))
    # The price column each position last traded under; -1 before its first trade.
    position_columns = np.full(
        (row_count, len(position_indexes)), -1, dtype=np.intp,
    )
    running_symbol_shares = np.zeros(len(symbols))
    symbol_position_balances = {}
    running_position_shares = np.zeros(len(position_indexes))
    running_position_columns = np.full(len(position_indexes), -1, dtype=np.intp)
    settled_rows = 0
    for event_date, position_key, symbol, delta in events:
        # A trade dated between two quotes lands on the later one.
        event_row = bisect.bisect_left(row_days, event_date)
        if event_row >= row_count:
            break
        if event_row > settled_rows:
            symbol_shares[settled_rows:event_row] = running_symbol_shares
            position_shares[settled_rows:event_row] = running_position_shares
            position_columns[settled_rows:event_row] = running_position_columns
            settled_rows = event_row
        symbol_index = symbol_indexes.get(symbol)
        if symbol_index is None:
            continue
        balances = symbol_position_balances.setdefault(symbol_index, {})
        balances[position_key] = balances.get(position_key, 0.0) + delta
        running_symbol_shares[symbol_index] = sum(
            max(balance, 0.0) for balance in balances.values()
        )
        if use_resolved_distributions:
            position_index = position_indexes[position_key]
            running_position_shares[position_index] += delta
            running_position_columns[position_index] = symbol_index
    symbol_shares[settled_rows:] = running_symbol_shares
    position_shares[settled_rows:] = running_position_shares
    position_columns[settled_rows:] = running_position_columns

    # A symbol counts on a row only with shares held and a usable quote: the
    # same test for a closing balance and for a day's return.
    priced = np.isfinite(price_matrix) & (price_matrix > 0)
    quotes = np.where(priced, price_matrix, 0.0)
    closing_values = (
        np.where(symbol_shares > 0, symbol_shares, 0.0) * quotes
    ).sum(axis=1)

    # End-of-day flow convention: today's trades affect tomorrow's weights,
    # but never create a jump in today's return index. A row's return is
    # earned by the shares carried in from the row before it, on symbols
    # quoted at both ends of the day, so row 0 has none.
    quoted_both_days = priced[:-1] & priced[1:]
    carried_shares = np.where(
        (symbol_shares[:-1] > 0) & quoted_both_days, symbol_shares[:-1], 0.0,
    )
    position_starts = carried_shares * quotes[:-1]
    start_values = np.zeros(row_count)
    end_price_values = np.zeros(row_count)
    distribution_values = np.zeros(row_count)
    end_total_values = np.zeros(row_count)
    start_values[1:] = position_starts.sum(axis=1)
    end_price_values[1:] = (carried_shares * quotes[1:]).sum(axis=1)

    used_yahoo_in_broker_coverage = False
    resolved_payment_dates = {}
    recorded_cash = np.zeros(row_count)

    def usable_on_both_days(matrix):
        return (
            np.isfinite(matrix[:-1]) & np.isfinite(matrix[1:])
            & (matrix[:-1] > 0) & (matrix[1:] > 0)
        )

    if use_resolved_distributions:
        matching_history = distributions
        if distribution_match_history is not None and not distribution_match_history.empty:
            earlier_actions = distribution_match_history.loc[
                distribution_match_history.index.date < first_market_date,
                distribution_match_history.columns.intersection(distributions.columns),
            ]
            matching_history = pd.concat([earlier_actions, distributions]).sort_index()
        recorded_cash, replacement_rows, resolved_payment_dates = _reconcile_tracker_payments(
            row_days, matching_history, actual_distribution_events,
            included_position_keys, events, position_market_symbols, distribution_period,
        )
        # Coverage dates describe the broker's cash ledger. Explicit market
        # actions can go ex inside that span and pay after it. Keep the broker
        # basis for covered rows, then add unmatched per-share actions earned
        # by this account on the ex-date.
        uses_actual_history = np.zeros(
            (len(position_indexes), row_count), dtype=bool,
        )
        use_market_actions = np.zeros_like(uses_actual_history)
        for position_key, position_index in position_indexes.items():
            covered_rows = uses_actual_history[position_index]
            for start, end in coverage_dates_by_position.get(position_key, []):
                first_row = 0 if start is None else bisect.bisect_left(row_days, start)
                last_row = row_count if end is None else bisect.bisect_right(row_days, end)
                covered_rows[first_row:last_row] = True
                if end is not None:
                    use_market_actions[position_index, first_row:last_row] = True
            for replaced_row in replacement_rows.get(position_key, ()):
                covered_rows[replaced_row] = True
                use_market_actions[position_index, replaced_row] = False
        on_broker_cash = uses_actual_history.T[1:]

        columns = np.maximum(position_columns[:-1], 0)

        def for_positions(matrix):
            return np.take_along_axis(matrix, columns, axis=1)

        earning = (
            (position_shares[:-1] > 0)
            & (position_columns[:-1] >= 0)
            & for_positions(quoted_both_days)
        )
        shares = np.where(earning, position_shares[:-1], 0.0)
        previous_prices = for_positions(price_matrix[:-1])
        current_prices = for_positions(price_matrix[1:])
        market_distributions = for_positions(distribution_matrix[1:])
        market_distributions = np.where(
            np.isfinite(market_distributions), market_distributions, 0.0,
        )
        earned_distributions = shares * market_distributions
        explicit_market_income = np.where(use_market_actions.T[1:], earned_distributions, 0.0)
        used_yahoo_in_broker_coverage = bool(explicit_market_income.any())
        adjusted_both_days = for_positions(usable_on_both_days(adjusted_matrix))
        # Shares that are not earning are zero here, and zero times a missing
        # quote is not a number until the last line masks it out.
        with np.errstate(divide="ignore", invalid="ignore"):
            market_ends = np.where(
                adjusted_both_days,
                shares * previous_prices
                * for_positions(adjusted_matrix[1:])
                / for_positions(adjusted_matrix[:-1]),
                shares * (current_prices + market_distributions),
            )
            position_ends = np.where(
                on_broker_cash, shares * current_prices + explicit_market_income, market_ends,
            )
        distribution_values[1:] = recorded_cash[1:] + np.where(
            on_broker_cash, explicit_market_income, earned_distributions,
        ).sum(axis=1)
        end_total_values[1:] = recorded_cash[1:] + np.where(
            earning, position_ends, 0.0,
        ).sum(axis=1)
    else:
        market_distributions = np.nan_to_num(distribution_matrix[1:], nan=0.0)
        distribution_values[1:] = (carried_shares * market_distributions).sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            total_factors = np.where(
                usable_on_both_days(adjusted_matrix),
                adjusted_matrix[1:] / adjusted_matrix[:-1],
                (price_matrix[1:] + market_distributions) / price_matrix[:-1],
            )
            end_total_values[1:] = np.where(
                carried_shares > 0, position_starts * total_factors, 0.0,
            ).sum(axis=1)

    # The index opens at 100 on the first close with a priced balance and is
    # never re-based. After that a row moves it only when shares were carried
    # into the day; a day entered with nothing held leaves it where it was and
    # leaves the row blank.
    holding_rows = np.flatnonzero(closing_values > 0)
    opening_row = int(holding_rows[0]) if holding_rows.size else row_count
    earning_rows = start_values > 0
    earning_rows[:opening_row + 1] = False
    plotted_rows = earning_rows.copy()
    plotted_rows[opening_row:opening_row + 1] = True

    with np.errstate(divide="ignore", invalid="ignore"):
        price_steps = np.where(earning_rows, end_price_values / start_values, 1.0)
        total_steps = np.where(earning_rows, end_total_values / start_values, 1.0)
        distribution_yields = np.where(
            earning_rows, distribution_values / start_values, 0.0,
        )
    price_steps[opening_row:opening_row + 1] = 100.0
    total_steps[opening_row:opening_row + 1] = 100.0
    # cumprod and cumsum work through the rows in order, so each level is the
    # one before it times (or plus) that day's step, as a daily replay has it.
    price_index = np.cumprod(price_steps)
    total_index = np.cumprod(total_steps)
    # Price + Divs holds distributions as cash instead of reinvesting.
    distribution_cash = np.zeros(row_count)
    distribution_cash[1:] = price_index[:-1] * distribution_yields[1:]
    distribution_cash = np.cumsum(distribution_cash)
    price_gain_running = np.cumsum(
        np.where(earning_rows, end_price_values - start_values, 0.0)
    )
    # Recorded cash is income whether or not the replay held shares on the day
    # it posted: a dividend paid after the last share was sold, or during a
    # cycle that closed before the lot held now was bought. Counting it only
    # on days with a balance dropped it from a single-ticker replay but kept
    # it in a whole-portfolio one, so Total Return's dollars disagreed with
    # Growth and a row disagreed with its own payment list. It cannot move
    # the index, which has no base that day, but it belongs in the dollars.
    distribution_running = np.cumsum(np.where(
        earning_rows,
        distribution_values,
        recorded_cash if use_resolved_distributions else 0.0,
    ))
    price_gain_dollar = float(price_gain_running[-1])
    distribution_dollar = float(distribution_running[-1])
    market_distribution_details = []
    if include_distribution_details:
        market_income = np.where(earning_rows, distribution_values - recorded_cash, 0.0)
        market_distribution_details = [
            {"ex_date": row_days[row].isoformat(), "amount": float(market_income[row])}
            for row in np.flatnonzero(np.abs(market_income) > 1e-12)
        ]
    dollar_rows = plotted_rows.copy()
    if use_resolved_distributions:
        dollar_rows[opening_row + 1:] |= recorded_cash[opening_row + 1:] != 0

    def plotted(values, shown_rows):
        return [
            round(value, 8) if shown else None
            for value, shown in zip(values.tolist(), shown_rows.tolist())
        ]

    price_values = plotted(price_index, plotted_rows)
    pricediv_values = plotted(price_index + distribution_cash, plotted_rows)
    total_values = plotted(total_index, plotted_rows)
    market_values = plotted(closing_values, np.arange(row_count) >= opening_row)
    price_gain_dollar_series = plotted(price_gain_running, dollar_rows)
    distribution_dollar_series = plotted(distribution_running, dollar_rows)
    total_gain_dollar_series = plotted(
        price_gain_running + distribution_running, dollar_rows,
    )

    plotted_dates = [
        prices.index[index].date().isoformat()
        for index, value in enumerate(price_values)
        if value is not None
    ]

    # Price each invented lot at the row's own opening observation, so the flag
    # can say what the Start Value is overstated by in dollars rather than only
    # in shares. End Value needs no such figure: the replay is reconciled to the
    # saved quantity by construction, so it lands on the right number either way
    # -- the whole error sits at the start and bleeds through the return dollars.
    first_plotted_index = next(
        (index for index, value in enumerate(price_values) if value is not None),
        None,
    )
    last_plotted_index = next(
        (
            index for index in range(len(price_values) - 1, -1, -1)
            if price_values[index] is not None
        ),
        None,
    )

    def held_price_at(index):
        if index is None or len(symbols) != 1:
            return None
        value = price_matrix[index][0]
        if np.isfinite(value) and value > 0:
            return round(float(value), 4)
        return None

    start_price = held_price_at(first_plotted_index)
    end_price = held_price_at(last_plotted_index)
    for detail in inferred_opening_detail:
        symbol_index = symbol_indexes.get(detail.pop("market_symbol", None))
        detail["start_value_overstatement"] = None
        if first_plotted_index is None or symbol_index is None:
            continue
        opening_price = price_matrix[first_plotted_index][symbol_index]
        if np.isfinite(opening_price) and opening_price > 0:
            detail["start_value_overstatement"] = round(
                float(detail["shares"]) * float(opening_price), 2,
            )
            detail["opening_price"] = round(float(opening_price), 4)

    return {
        "price": price_values,
        "pricediv": pricediv_values,
        "total": total_values,
        "market_value": market_values,
        "price_gain_dollar": round(price_gain_dollar, 4),
        "distribution_dollar": round(distribution_dollar, 4),
        "used_yahoo_in_broker_coverage": used_yahoo_in_broker_coverage,
        "resolved_payment_dates": resolved_payment_dates,
        "market_distribution_details": market_distribution_details,
        "total_gain_dollar": round(price_gain_dollar + distribution_dollar, 4),
        "price_gain_dollar_series": price_gain_dollar_series,
        "distribution_dollar_series": distribution_dollar_series,
        "total_gain_dollar_series": total_gain_dollar_series,
        "actual_start_date": plotted_dates[0] if plotted_dates else None,
        "actual_end_date": plotted_dates[-1] if plotted_dates else None,
        "transaction_count": valid_transaction_events,
        "fallback_positions": fallback_positions,
        "inferred_opening_positions": inferred_opening_positions,
        "inferred_opening_detail": inferred_opening_detail,
        "inferred_closing_positions": inferred_closing_positions,
        "inferred_closing_detail": inferred_closing_detail,
        "split_adjusted_transactions": split_adjusted_transactions,
        "split_adjusted_positions": len(split_adjusted_positions),
        "start_price": start_price,
        "end_price": end_price,
        "missing_market_symbols": missing_market_symbols,
        "coverage_shortfall": coverage_shortfall,
        "fallback_date_sources": fallback_date_sources,
    }


def _portfolio_period_metrics(series_result):
    """Summarize a transaction-aware series for dashboard cards and rows."""
    price_values = series_result.get("price") or []
    total_values = series_result.get("total") or []
    market_values = series_result.get("market_value") or []
    valid_indexes = [
        index for index, value in enumerate(price_values)
        if value is not None
    ]
    if not valid_indexes:
        return None

    first_index = valid_indexes[0]
    last_index = valid_indexes[-1]

    def clean_at(values, index):
        if index >= len(values) or values[index] is None:
            return None
        try:
            value = float(values[index])
            return value if math.isfinite(value) else None
        except (TypeError, ValueError):
            return None

    price_end = clean_at(price_values, last_index)
    pricediv_end = clean_at(series_result.get("pricediv") or [], last_index)
    total_end = clean_at(total_values, last_index)
    return {
        "actual_start_date": series_result.get("actual_start_date"),
        "actual_end_date": series_result.get("actual_end_date"),
        "start_value": clean_at(market_values, first_index),
        "end_value": clean_at(market_values, last_index),
        "start_price": series_result.get("start_price"),
        "end_price": series_result.get("end_price"),
        "price_return_dollar": float(series_result.get("price_gain_dollar") or 0),
        "distribution_dollar": float(series_result.get("distribution_dollar") or 0),
        "total_return_dollar": float(series_result.get("total_gain_dollar") or 0),
        "price_return_pct": round(price_end - 100, 8) if price_end is not None else None,
        "pricediv_return_pct": round(pricediv_end - 100, 8) if pricediv_end is not None else None,
        "total_return_pct": round(total_end - 100, 8) if total_end is not None else None,
        "transaction_count": int(series_result.get("transaction_count") or 0),
        "fallback_positions": int(series_result.get("fallback_positions") or 0),
        "inferred_opening_positions": int(series_result.get("inferred_opening_positions") or 0),
        "inferred_opening_detail": list(series_result.get("inferred_opening_detail") or []),
        "inferred_closing_positions": int(series_result.get("inferred_closing_positions") or 0),
        "inferred_closing_detail": list(series_result.get("inferred_closing_detail") or []),
        "split_adjusted_transactions": int(series_result.get("split_adjusted_transactions") or 0),
        "split_adjusted_positions": int(series_result.get("split_adjusted_positions") or 0),
        "missing_market_symbols": list(series_result.get("missing_market_symbols") or []),
        "coverage_shortfall": series_result.get("coverage_shortfall") or {},
        "fallback_date_sources": series_result.get("fallback_date_sources") or {},
    }


def _xirr(cash_flows, guess=0.10):
    """Return the annualized IRR for irregularly dated cash flows.

    Cash paid into the investment is negative; proceeds, distributions, and
    ending value are positive. Solving in log-rate space keeps the search
    stable close to -100% and for unusually large positive returns. When a
    non-conventional flow pattern has more than one solution, prefer the root
    closest to the conventional 10% starting guess.
    """
    aggregated = {}
    for flow_date, amount in cash_flows or []:
        parsed_date = _portfolio_event_date(flow_date)
        try:
            parsed_amount = float(amount)
        except (TypeError, ValueError):
            continue
        if parsed_date is None or not math.isfinite(parsed_amount):
            continue
        aggregated[parsed_date] = aggregated.get(parsed_date, 0.0) + parsed_amount

    dated = sorted(
        (flow_date, amount)
        for flow_date, amount in aggregated.items()
        if abs(amount) > 1e-9
    )
    if len(dated) < 2 or dated[0][0] == dated[-1][0]:
        return None
    if not any(amount < 0 for _, amount in dated) or not any(amount > 0 for _, amount in dated):
        return None

    origin = dated[0][0]
    timed = [((flow_date - origin).days / 365.0, amount) for flow_date, amount in dated]

    def npv_at_log_rate(log_rate):
        total = 0.0
        try:
            for years, amount in timed:
                exponent = -log_rate * years
                if exponent > 700:
                    return math.copysign(math.inf, amount)
                if exponent < -700:
                    continue
                total += amount * math.exp(exponent)
            return total
        except (OverflowError, ValueError):
            return math.nan

    # Covers annual rates from about -99.9999% through +1,000,000%.
    log_min = math.log(0.000001)
    log_max = math.log(10001.0)
    steps = 640
    samples = [log_min + (log_max - log_min) * index / steps for index in range(steps + 1)]
    roots = []
    previous_log = samples[0]
    previous_value = npv_at_log_rate(previous_log)

    for current_log in samples[1:]:
        current_value = npv_at_log_rate(current_log)
        if math.isfinite(previous_value) and abs(previous_value) < 1e-7:
            roots.append(previous_log)
        if (
            math.isfinite(previous_value)
            and math.isfinite(current_value)
            and previous_value * current_value < 0
        ):
            low, high = previous_log, current_log
            low_value = previous_value
            for _ in range(100):
                middle = (low + high) / 2.0
                middle_value = npv_at_log_rate(middle)
                if not math.isfinite(middle_value) or abs(middle_value) < 1e-9:
                    low = high = middle
                    break
                if low_value * middle_value <= 0:
                    high = middle
                else:
                    low = middle
                    low_value = middle_value
            roots.append((low + high) / 2.0)
        previous_log = current_log
        previous_value = current_value

    if math.isfinite(previous_value) and abs(previous_value) < 1e-7:
        roots.append(previous_log)
    if not roots:
        return None

    unique_roots = []
    for root in roots:
        if not any(abs(root - existing) < 1e-7 for existing in unique_roots):
            unique_roots.append(root)
    target = math.log1p(guess)
    selected = min(unique_roots, key=lambda root: abs(root - target))
    result = math.exp(selected) - 1.0
    return result if math.isfinite(result) else None


def _portfolio_irr_payload(conn, profile_ids, as_of_date=None, excluded_tickers=None):
    """Build a strict money-weighted portfolio IRR.

    No basis/date approximation is used. IRR is returned only when dated trade
    quantities reconcile to the current holdings and recorded lifetime
    dividends are represented by actual payment-ledger rows.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    excluded = {
        str(ticker or "").strip().upper()
        for ticker in (excluded_tickers or [])
        if str(ticker or "").strip()
    }
    if not ids:
        return {
            "irr": None,
            "irr_pct": None,
            "coverage_complete": False,
            "reason": "No portfolio was selected.",
        }

    as_of = _portfolio_event_date(as_of_date) or datetime.date.today()
    placeholders = ",".join("?" * len(ids))
    transaction_rows = conn.execute(
        f"""SELECT ticker, profile_id, transaction_type, transaction_date,
                   shares, price_per_share, fees, notes
            FROM transactions
            WHERE profile_id IN ({placeholders})
            ORDER BY transaction_date, {_transaction_order_expression(conn)}, id""",
        ids,
    ).fetchall()
    holding_rows = conn.execute(
        f"""SELECT ticker, quantity, current_value, total_divs_received
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND COALESCE(quantity, 0) > 1e-9""",
        ids,
    ).fetchall()

    cash_flows = []
    transaction_tickers = set()
    net_transaction_shares = {}
    transfer_share_deltas = {}
    transaction_count = 0
    invalid_transaction_count = 0
    zero_value_transaction_count = 0
    invalid_transaction_tickers = set()
    zero_value_transaction_tickers = set()
    for raw_row in transaction_rows:
        row = dict(raw_row)
        ticker = str(row.get("ticker") or "").strip().upper()
        if ticker in excluded:
            continue
        txn_type = str(row.get("transaction_type") or "BUY").strip().upper()
        if txn_type not in {"BUY", "SELL"}:
            continue
        shares = abs(float(row.get("shares") or 0))
        if not ticker or shares <= 0:
            continue
        share_delta = shares if txn_type == "BUY" else -shares
        transaction_tickers.add(ticker)
        net_transaction_shares[ticker] = net_transaction_shares.get(ticker, 0.0) + share_delta
        if _is_transfer_txn(row.get("notes")):
            transfer_share_deltas[ticker] = transfer_share_deltas.get(ticker, 0.0) + share_delta
            continue

        flow_date = _portfolio_event_date(row.get("transaction_date"))
        if flow_date is None or flow_date > as_of:
            invalid_transaction_count += 1
            invalid_transaction_tickers.add(ticker)
            continue
        price = float(row.get("price_per_share") or 0)
        fees = abs(float(row.get("fees") or 0))
        gross = shares * price
        amount = -(gross + fees) if txn_type == "BUY" else gross - fees
        if abs(amount) <= 1e-9:
            zero_value_transaction_count += 1
            zero_value_transaction_tickers.add(ticker)
            continue
        cash_flows.append((flow_date, amount))
        transaction_count += 1

    current_quantities = {}
    current_values = {}
    current_value = 0.0
    total_scope_current_value = 0.0
    excluded_current_value = 0.0
    total_recorded_dividends = 0.0
    recorded_dividends_by_ticker = {}
    for raw_row in holding_rows:
        row = dict(raw_row)
        ticker = str(row.get("ticker") or "").strip().upper()
        quantity = max(0.0, float(row.get("quantity") or 0))
        holding_value = max(0.0, float(row.get("current_value") or 0))
        total_scope_current_value += holding_value
        if ticker in excluded:
            excluded_current_value += holding_value
            continue
        current_quantities[ticker] = current_quantities.get(ticker, 0.0) + quantity
        current_values[ticker] = current_values.get(ticker, 0.0) + holding_value
        current_value += holding_value
        recorded_dividends = max(0.0, float(row.get("total_divs_received") or 0))
        total_recorded_dividends += recorded_dividends
        recorded_dividends_by_ticker[ticker] = (
            recorded_dividends_by_ticker.get(ticker, 0.0) + recorded_dividends
        )

    missing_transaction_tickers = sorted(
        ticker for ticker, quantity in current_quantities.items()
        if quantity > 1e-9 and ticker not in transaction_tickers
    )
    share_mismatches = []
    for ticker in sorted(set(current_quantities) | set(net_transaction_shares)):
        held = current_quantities.get(ticker, 0.0)
        transacted = net_transaction_shares.get(ticker, 0.0)
        tolerance = max(0.0001, abs(held) * 0.0001)
        if abs(held - transacted) > tolerance:
            share_mismatches.append({
                "ticker": ticker,
                "holding_shares": round(held, 6),
                "transaction_shares": round(transacted, 6),
                "difference": round(held - transacted, 6),
            })

    unpaired_transfer_tickers = sorted(
        ticker for ticker, delta in transfer_share_deltas.items()
        if abs(delta) > max(0.0001, abs(current_quantities.get(ticker, 0.0)) * 0.0001)
    )

    payment_ids = _dividend_payment_profile_ids_for_read(conn, ids)
    payment_placeholders = ",".join("?" * len(payment_ids))
    dividend_rows = conn.execute(
        f"""SELECT ticker, profile_id, payment_date, amount, source
            FROM dividend_payments
            WHERE profile_id IN ({payment_placeholders})
              AND payment_date IS NOT NULL
              AND LOWER(COALESCE(source, '')) != ?
            ORDER BY payment_date, id""",
        [*payment_ids, REFRESH_ESTIMATE_DIVIDEND_SOURCE],
    ).fetchall()
    actual_dividend_total = 0.0
    actual_dividends_by_ticker = {}
    dividend_payment_count = 0
    for raw_row in dividend_rows:
        row = dict(raw_row)
        flow_date = _portfolio_event_date(row.get("payment_date"))
        amount = float(row.get("amount") or 0)
        ticker = str(row.get("ticker") or "").strip().upper()
        if ticker in excluded:
            continue
        if flow_date is None or flow_date > as_of or amount <= 0:
            continue
        cash_flows.append((flow_date, amount))
        actual_dividend_total += amount
        actual_dividends_by_ticker[ticker] = actual_dividends_by_ticker.get(ticker, 0.0) + amount
        dividend_payment_count += 1

    missing_dividend_tickers = []
    for ticker, recorded_amount in sorted(recorded_dividends_by_ticker.items()):
        actual_amount = actual_dividends_by_ticker.get(ticker, 0.0)
        missing_amount = max(0.0, recorded_amount - actual_amount)
        tolerance = max(0.01, recorded_amount * 0.0001)
        if missing_amount > tolerance:
            missing_dividend_tickers.append({
                "ticker": ticker,
                "recorded_amount": round(recorded_amount, 2),
                "dated_amount": round(actual_amount, 2),
                "missing_amount": round(missing_amount, 2),
            })
    missing_dividend_amount = sum(item["missing_amount"] for item in missing_dividend_tickers)
    dividend_history_complete = not missing_dividend_tickers

    failure_reason = None
    if missing_transaction_tickers:
        sample = ", ".join(missing_transaction_tickers[:5])
        suffix = "…" if len(missing_transaction_tickers) > 5 else ""
        failure_reason = f"Import complete transaction history for: {sample}{suffix}."
    elif invalid_transaction_count:
        failure_reason = "Some investment transactions have missing or future dates."
    elif zero_value_transaction_count:
        failure_reason = "Some non-transfer investment transactions have no cash value."
    elif unpaired_transfer_tickers:
        sample = ", ".join(unpaired_transfer_tickers[:5])
        suffix = "…" if len(unpaired_transfer_tickers) > 5 else ""
        failure_reason = f"Transfer history is incomplete for: {sample}{suffix}."
    elif share_mismatches:
        sample = ", ".join(item["ticker"] for item in share_mismatches[:5])
        suffix = "…" if len(share_mismatches) > 5 else ""
        failure_reason = f"Transaction shares do not reconcile to current holdings for: {sample}{suffix}."
    elif not dividend_history_complete:
        sample = ", ".join(item["ticker"] for item in missing_dividend_tickers[:5])
        suffix = "…" if len(missing_dividend_tickers) > 5 else ""
        failure_reason = f"Dated dividend payment history is incomplete for: {sample}{suffix}."

    coverage_complete = failure_reason is None
    unreconciled_tickers = (
        set(missing_transaction_tickers)
        | {item["ticker"] for item in share_mismatches}
        | set(unpaired_transfer_tickers)
        | invalid_transaction_tickers
        | zero_value_transaction_tickers
        | {item["ticker"] for item in missing_dividend_tickers}
    )
    unreconciled_current_value = sum(
        value for ticker, value in current_values.items()
        if ticker in unreconciled_tickers
    )
    unreconciled_current_value_pct = (
        unreconciled_current_value / current_value * 100.0
        if current_value > 0 else 0.0
    )
    excluded_current_value_pct = (
        excluded_current_value / total_scope_current_value * 100.0
        if total_scope_current_value > 0 else 0.0
    )
    if coverage_complete and current_value > 0:
        cash_flows.append((as_of, current_value))

    irr = _xirr(cash_flows) if coverage_complete else None
    valid_dates = sorted(
        set(
            parsed
            for flow_date, amount in cash_flows
            if abs(float(amount or 0)) > 1e-9
            for parsed in [_portfolio_event_date(flow_date)]
            if parsed is not None
        )
    )
    reason = failure_reason
    if coverage_complete and irr is None:
        reason = "IRR needs cash flows on at least two dates with both investment and proceeds."

    return {
        "irr": round(irr, 8) if irr is not None else None,
        "irr_pct": round(irr * 100.0, 8) if irr is not None else None,
        "as_of_date": as_of.isoformat(),
        "start_date": valid_dates[0].isoformat() if valid_dates else None,
        "end_date": valid_dates[-1].isoformat() if valid_dates else None,
        "transaction_count": transaction_count,
        "dividend_payment_count": dividend_payment_count,
        "missing_transaction_tickers": missing_transaction_tickers,
        "invalid_transaction_count": invalid_transaction_count,
        "invalid_transaction_tickers": sorted(invalid_transaction_tickers),
        "zero_value_transaction_count": zero_value_transaction_count,
        "zero_value_transaction_tickers": sorted(zero_value_transaction_tickers),
        "unpaired_transfer_tickers": unpaired_transfer_tickers,
        "share_mismatches": share_mismatches,
        "recorded_dividend_total": round(total_recorded_dividends, 2),
        "actual_dividend_total": round(actual_dividend_total, 2),
        "missing_dividend_amount": round(missing_dividend_amount, 2),
        "missing_dividend_tickers": missing_dividend_tickers,
        "dividend_history_complete": dividend_history_complete,
        "unreconciled_current_value": round(unreconciled_current_value, 2),
        "unreconciled_current_value_pct": round(unreconciled_current_value_pct, 2),
        "reconciled_current_value_pct": round(100.0 - unreconciled_current_value_pct, 2),
        "excluded_tickers": sorted(excluded),
        "excluded_current_value": round(excluded_current_value, 2),
        "excluded_current_value_pct": round(excluded_current_value_pct, 2),
        "included_current_value": round(current_value, 2),
        "coverage_complete": coverage_complete,
        "is_estimate": False,
        "reason": reason,
    }


app = Flask(__name__)
app.json = NanSafeJSONProvider(app)
# Nothing is stored in the Flask session today; a per-run key keeps it from
# being forgeable if something ever is.
app.secret_key = os.environ.get("PORTFOLIO_SECRET_KEY") or secrets.token_hex(32)
# Only the app's own pages may read API responses (see api_security), and the
# token guard runs before every other request hook.
CORS(app, origins=list(api_security.ALLOWED_ORIGINS))
app.before_request(api_security.guard)
app.config["PROPAGATE_EXCEPTIONS"] = False


@app.route("/api/health", methods=["GET"])
def api_health():
    """Identify the backend instance started by the desktop launcher.

    A plain port check can accidentally attach an installed window to a
    developer's Flask process already listening on port 5001.  The launcher
    supplies a per-process token and waits for that token's fingerprint here
    before it opens the window. The token itself is the API credential, so
    this unauthenticated endpoint returns only its SHA-256.
    """
    token = os.environ.get(api_security.TOKEN_ENV, "")
    return jsonify({
        "ok": True,
        "instance_token_sha256": api_security.token_fingerprint(token) if token else "",
    })


PRICE_REUSE_ENABLED_KEY = "price_reuse_enabled"
PRICE_REUSE_TTL_KEY = "price_reuse_ttl_minutes"


def _load_price_reuse_policy():
    """Apply the stored reuse preference to the gateway. Never raises.

    Called once at import and again whenever the setting is saved, so the
    download path can read the policy from memory instead of hitting the
    settings table on every request.
    """
    enabled, minutes = False, yahoo_gateway.DEFAULT_REUSE_TTL_SEC / 60.0
    conn = None
    try:
        conn = get_connection()
        rows = {
            r["key"]: r["value"]
            for r in conn.execute(
                "SELECT key, value FROM settings WHERE key IN (?, ?)",
                (PRICE_REUSE_ENABLED_KEY, PRICE_REUSE_TTL_KEY),
            )
        }
        enabled = str(rows.get(PRICE_REUSE_ENABLED_KEY, "")).strip().lower() in (
            "1", "true", "yes", "on"
        )
        if rows.get(PRICE_REUSE_TTL_KEY):
            minutes = float(rows[PRICE_REUSE_TTL_KEY])
    except Exception:
        # A fresh install has no settings table yet. Off is the safe default.
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return yahoo_gateway.set_reuse_policy(enabled, minutes * 60.0)


@app.route("/api/market-feed/status", methods=["GET"])
def market_feed_status():
    """Whether Yahoo requests are currently being held back, and for how long.

    Rate limiting used to be visible only as data that quietly went missing —
    blank grades, "--" in NAV cells, a scanner reporting no options. This
    reports the state directly so a screen can say the feed is cooling down and
    when it will resume, rather than presenting an outage as a result.
    """
    return jsonify({
        "ok": True,
        **yahoo_gateway.breaker_state(),
        "price_reuse": yahoo_gateway.reuse_stats(),
        "provider": market_data_provider.provider_config(),
        "tiingo": market_data_provider.runtime_status(),
    })


@app.route("/api/market-feed/provider", methods=["GET", "POST"])
def market_feed_provider():
    """Read or save the explicit Tiingo-hybrid opt-in and validated key.

    A token is never returned. Enabling Tiingo always validates the candidate
    token first, and the provider independently checks the stored validation
    hash before every activation. A token in the database cannot enable Tiingo
    while the checkbox is off.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        requested = bool(data.get("use_tiingo"))
        clear_key = bool(data.get("clear_key"))
        test_only = bool(data.get("test_only"))
        supplied_key = str(data.get("tiingo_api_key") or "").strip()

        conn = get_connection()
        try:
            existing = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (market_data_provider.TIINGO_TOKEN_KEY,),
            ).fetchone()
            existing_key = str(existing["value"] or "").strip() if existing else ""
        finally:
            conn.close()

        candidate = "" if clear_key else (supplied_key or existing_key)
        if (requested or test_only) and not candidate:
            return jsonify({
                "error": "Enter a Tiingo API key before enabling Tiingo."
            }), 400

        # A newly supplied token is always tested, even when the checkbox is
        # currently off, so an unverified secret is never presented as ready.
        # Re-enabling a stored token revalidates it in case it was revoked.
        should_validate = bool(candidate and (supplied_key or requested))
        if should_validate:
            try:
                market_data_provider.validate_token(candidate)
            except market_data_provider.TiingoError as exc:
                return jsonify({
                    "error": f"Tiingo did not accept that key: {exc}",
                    "reason": exc.reason,
                }), 400
        if test_only:
            return jsonify({"ok": True, "valid": True})

        conn = get_connection()
        try:
            if clear_key:
                conn.execute(
                    "DELETE FROM settings WHERE key IN (?, ?)",
                    (
                        market_data_provider.TIINGO_TOKEN_KEY,
                        market_data_provider.TIINGO_VALIDATED_HASH_KEY,
                    ),
                )
                requested = False
            elif supplied_key:
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (market_data_provider.TIINGO_TOKEN_KEY, candidate),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (
                        market_data_provider.TIINGO_VALIDATED_HASH_KEY,
                        market_data_provider.token_hash(candidate),
                    ),
                )
            elif requested and candidate:
                # Revalidation refreshes the proof even when the token itself
                # was not retyped.
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (
                        market_data_provider.TIINGO_VALIDATED_HASH_KEY,
                        market_data_provider.token_hash(candidate),
                    ),
                )
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (market_data_provider.USE_TIINGO_KEY, "true" if requested else "false"),
            )
            conn.commit()
        finally:
            conn.close()

        market_data_provider.invalidate_config()
        market_data_provider.reset_runtime_status()
        yahoo_gateway.reset_reuse_cache()

    return jsonify({
        "ok": True,
        **market_data_provider.provider_config(force=True),
        "runtime": market_data_provider.runtime_status(),
    })


@app.route("/api/fred/provider", methods=["GET", "POST"])
def fred_data_provider():
    """Read or save the user's own validated FRED API key.

    FRED requires each application user to use an individual key. The key is
    stored only in this installation's local database and is never returned.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        clear_key = bool(data.get("clear_key"))
        test_only = bool(data.get("test_only"))
        supplied_key = str(data.get("fred_api_key") or "").strip()

        conn = get_connection()
        try:
            existing = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (fred_provider.FRED_TOKEN_KEY,),
            ).fetchone()
            existing_key = str(existing["value"] or "").strip() if existing else ""
        finally:
            conn.close()

        candidate = "" if clear_key else (supplied_key or existing_key)
        if not clear_key and not candidate:
            return jsonify({"error": "Enter a FRED API key first."}), 400

        current_config = fred_provider.provider_config(force=True)
        should_validate = bool(candidate and (supplied_key or test_only or not current_config.get("key_valid")))
        if should_validate:
            try:
                fred_provider.validate_token(candidate)
            except fred_provider.FredError as exc:
                return jsonify({"error": f"FRED did not accept that key: {exc}"}), 400
        if test_only:
            return jsonify({"ok": True, "valid": True})

        conn = get_connection()
        try:
            if clear_key:
                conn.execute(
                    "DELETE FROM settings WHERE key IN (?, ?)",
                    (fred_provider.FRED_TOKEN_KEY, fred_provider.FRED_VALIDATED_HASH_KEY),
                )
            elif supplied_key or not current_config.get("key_valid"):
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (fred_provider.FRED_TOKEN_KEY, candidate),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (fred_provider.FRED_VALIDATED_HASH_KEY, fred_provider.token_hash(candidate)),
                )
            conn.commit()
        finally:
            conn.close()

        fred_provider.invalidate_config()
        _quadrant_cache.update(data=None, timestamp=0, fred_key_hash=None)

    return jsonify({
        "ok": True,
        **fred_provider.provider_config(force=True),
        "key_url": fred_provider.FRED_API_KEY_URL,
        "terms_url": fred_provider.FRED_TERMS_URL,
    })


@app.route("/api/market-feed/price-reuse", methods=["GET", "POST"])
def market_feed_price_reuse():
    """Read or set the opt-in "reuse recent prices" preference.

    POST body: {"enabled": bool, "ttl_minutes": number}. Saving always clears
    whatever is currently held, so turning the setting off takes effect on the
    very next request rather than after the last cached window expires.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        enabled = bool(data.get("enabled"))
        try:
            minutes = float(data.get("ttl_minutes") or 10)
        except (TypeError, ValueError):
            minutes = 10.0
        minutes = max(1.0, min(60.0, minutes))
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (PRICE_REUSE_ENABLED_KEY, "true" if enabled else "false"),
            )
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (PRICE_REUSE_TTL_KEY, str(minutes)),
            )
            conn.commit()
        finally:
            conn.close()
        yahoo_gateway.set_reuse_policy(enabled, minutes * 60.0)
    return jsonify({"ok": True, **yahoo_gateway.reuse_stats()})


EXTENDED_HOURS_PRICES_KEY = "extended_hours_prices"


def _extended_hours_setting():
    """Whether the user chose to price holdings from pre/post-market trades.

    Off unless explicitly saved on, and off on any read failure: the safe
    answer is the regular-session close the app has always used.
    """
    conn = None
    try:
        conn = get_connection()
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (EXTENDED_HOURS_PRICES_KEY,)
        ).fetchone()
        return bool(row) and str(row[0] or "").strip().lower() in ("1", "true", "yes", "on")
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


@app.route("/api/market-feed/extended-hours", methods=["GET", "POST"])
def market_feed_extended_hours():
    """Read or set the opt-in "include extended-hours trades in prices" choice.

    POST body: {"enabled": bool}. The next price refresh picks it up.
    """
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        enabled = bool(data.get("enabled"))
        conn = get_connection()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (EXTENDED_HOURS_PRICES_KEY, "true" if enabled else "false"),
            )
            conn.commit()
        finally:
            conn.close()
    return jsonify({"ok": True, "enabled": _extended_hours_setting()})


@app.route("/api/market-feed/clear-price-cache", methods=["POST"])
def market_feed_clear_price_cache():
    """Drop every reused price so the next request goes to its provider."""
    yahoo_gateway.reset_reuse_cache()
    return jsonify({"ok": True, **yahoo_gateway.reuse_stats()})


@app.route("/api/market-feed/resume", methods=["POST"])
def market_feed_resume():
    """Clear the cooldown early, at the user's request.

    The escalating cooldown is a good default but a poor cage: if Yahoo has in
    fact recovered, the user should be able to say so and retry immediately
    rather than wait out a 15-minute back-off.
    """
    yahoo_gateway.reset_breaker()
    return jsonify({"ok": True, **yahoo_gateway.breaker_state()})


_PORTFOLIO_SUMMARY_CACHE = {}
_PORTFOLIO_COVERAGE_CACHE = {}
_NAV_BENCHMARK_OVERRIDE_CACHE = {"ts": 0, "data": {}}
_PORTFOLIO_SUMMARY_TTL_SEC = 30 * 60
_UPCOMING_DIVIDENDS_CACHE = {}
_DIVIDEND_CALENDAR_CACHE = {}
_DIVIDEND_CALENDAR_BUILD_LOCK = threading.Lock()
_MONEY_MARKET_YIELD_CACHE = {}
_MONEY_MARKET_YIELD_TTL_SEC = 6 * 60 * 60
_EARNINGS_CALENDAR_CACHE = {}
_DIVIDEND_GROWTH_CACHE = {}
_DIVIDEND_EVENT_TTL_SEC = 60 * 60
_EARNINGS_EVENT_TTL_SEC = 6 * 60 * 60
_DIVIDEND_GROWTH_TTL_SEC = 12 * 60 * 60
_CEFCONNECT_CACHE = {}
_CEFCONNECT_TTL_SEC = 30 * 60
_CEFCONNECT_BASE_URL = "https://www.cefconnect.com"
_FX_RATE_CACHE = {}
_FX_RATE_TTL_SEC = 6 * 60 * 60

# Full price+dividend history per ticker for the Reinvestment Impact page.
# Each yfinance history(period="max") call is slow; cache the raw frame.
_REINVEST_HISTORY_CACHE = {}
_REINVEST_HISTORY_TTL_SEC = 6 * 60 * 60

# ETF/Stock comparer chart data. Each request makes several slow yfinance calls
# (price + dividend downloads, benchmark download, .info), so cache the rendered
# response, the shared benchmark frame, and per-ticker .info dicts. The Refresh
# button bumps a nonce in the query string, which busts the response cache.
_ETF_SCREEN_DATA_CACHE = {}
_ETF_SCREEN_DATA_TTL_SEC = 10 * 60
_ETF_SCREEN_MARKET_CACHE = {}
_ETF_SCREEN_MARKET_TTL_SEC = 10 * 60
_ETF_SCREEN_BENCH_CACHE = {}
# Dividend-adjusted twin of the frame above, used only for alpha (see the
# comparer's risk block). Kept separate so the charts never pick it up by
# accident — they rebuild distributions from the unadjusted closes themselves.
_ETF_SCREEN_BENCH_ADJ_CACHE = {}
_ETF_SCREEN_BENCH_TTL_SEC = 10 * 60
_YF_INFO_CACHE = {}
_YF_INFO_TTL_SEC = 30 * 60
_XFUNDS_RESEARCH_CACHE = {}
_XFUNDS_RESEARCH_TTL_SEC = 15 * 60
_TAPPALPHA_PUBLIC_CACHE = {}
_TAPPALPHA_RESEARCH_CACHE = {}
_TAPPALPHA_RESEARCH_TTL_SEC = 15 * 60
# neosfunds.com Net Assets / expense ratio / inception. NEOS republishes Net
# Assets once a day, so a few hours is fresh. A failed fetch is remembered
# briefly so a site outage doesn't refetch every NEOS page on each dashboard load.
_NEOS_FUND_FACTS_CACHE = {}
_NEOS_FUND_FACTS_TTL_SEC = 6 * 60 * 60
_NEOS_FUND_FACTS_MISSES = {}
_NEOS_FUND_FACTS_MISS_TTL_SEC = 15 * 60
_YF_DIVIDENDS_CACHE = {}
_YF_DIVIDENDS_TTL_SEC = 30 * 60
_OFFICIAL_DISTRIBUTION_CACHE = {}
_OFFICIAL_DISTRIBUTION_TTL_SEC = 30 * 60
# Bump when parser semantics change so a previously persisted successful
# scrape cannot keep serving an obsolete cadence after the code is updated.
_OFFICIAL_DISTRIBUTION_CACHE_VERSION = "v3"
# A successful capability probe assigns a ticker to an issuer parser without
# requiring that ticker to be added to a hard-coded family list. Misses are
# cached too so ordinary stocks do not fan out across issuer sites repeatedly.
_FUND_FAMILY_DISCOVERY_CACHE = {}
_FUND_FAMILY_DISCOVERY_TTL_SEC = 24 * 60 * 60
_RESEARCH_RETURN_SERIES_CACHE = {}
_RESEARCH_RETURN_SERIES_TTL_SEC = 30 * 60
_TOTAL_RETURN_DASHBOARD_CACHE = {}
_TOTAL_RETURN_DASHBOARD_TTL_SEC = 10 * 60
_TOTAL_RETURN_COMPARISON_CACHE = {}
_TOTAL_RETURN_COMPARISON_TTL_SEC = 10 * 60
_TOTAL_RETURN_MARKET_SNAPSHOT_CACHE = {}
# Guards the snapshot's bookkeeping and nothing slower. Saving an edit clears
# the snapshot, so holding this across a price download made the save wait for
# Yahoo.
_TOTAL_RETURN_MARKET_SNAPSHOT_LOCK = threading.Lock()
# Symbols a request is downloading right now, by market window. A second request
# that needs one of them waits for that download and reads the quote it stored,
# which is what keeps two account views on the same prices.
_TOTAL_RETURN_MARKET_SNAPSHOT_PENDING = {}
_TOTAL_RETURN_MARKET_SNAPSHOT_TTL_SEC = 10 * 60
_TOTAL_RETURN_MARKET_SNAPSHOT_MAX_WINDOWS = 12
_STOCK_SPLIT_HISTORY_CACHE = {}
_STOCK_SPLIT_HISTORY_TTL_SEC = 6 * 60 * 60


def _cached_yf_info(yf_ticker_obj, symbol):
    """Return yfinance .info for a symbol, cached for a while (it's a slow call)."""
    cached = _cache_get(_YF_INFO_CACHE, symbol, _YF_INFO_TTL_SEC)
    if cached is not None:
        return cached
    persisted = _load_persisted_market_payload("yahoo", symbol, "info", ttl=_YF_INFO_TTL_SEC)
    if persisted:
        _cache_set(_YF_INFO_CACHE, symbol, persisted)
        return persisted
    try:
        info = yf_ticker_obj.info or {}
    except Exception:
        info = {}
    if info:
        _cache_set(_YF_INFO_CACHE, symbol, info)
        _persist_market_payload("yahoo", symbol, "info", info)
        return info
    stale = _load_persisted_market_payload("yahoo", symbol, "info")
    if stale:
        _cache_set(_YF_INFO_CACHE, symbol, stale)
        return stale
    return info


def _cached_yf_dividends(yf_ticker_obj, symbol):
    """Return a ticker's full dividend history without repeating slow calls."""
    cached = _cache_get(_YF_DIVIDENDS_CACHE, symbol, _YF_DIVIDENDS_TTL_SEC)
    if cached is not None:
        return cached
    persisted = _load_persisted_market_payload("yahoo", symbol, "dividends", ttl=_YF_DIVIDENDS_TTL_SEC)
    if persisted is not None:
        _cache_set(_YF_DIVIDENDS_CACHE, symbol, persisted)
        return persisted
    try:
        dividends = yf_ticker_obj.dividends
    except Exception:
        dividends = pd.Series(dtype=float)
    if dividends is None:
        dividends = pd.Series(dtype=float)
    if dividends is not None and len(dividends):
        _cache_set(_YF_DIVIDENDS_CACHE, symbol, dividends)
        _persist_market_payload("yahoo", symbol, "dividends", dividends)
        return dividends
    stale = _load_persisted_market_payload("yahoo", symbol, "dividends")
    if stale is not None:
        _cache_set(_YF_DIVIDENDS_CACHE, symbol, stale)
        return stale
    _cache_set(_YF_DIVIDENDS_CACHE, symbol, dividends)
    return dividends


def _cache_value(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return tuple(_cache_value(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((key, _cache_value(item)) for key, item in value.items()))
    return value


def _rows_signature(rows, columns):
    return tuple(
        tuple(_cache_value(row[col]) for col in columns)
        for row in rows
    )


def _cache_get(cache, key, ttl=_DIVIDEND_EVENT_TTL_SEC):
    entry = cache.get(key)
    if not entry:
        return None
    ts, payload = entry
    if time.time() - ts > ttl:
        cache.pop(key, None)
        return None
    return payload


def _cache_set(cache, key, payload):
    cache[key] = (time.time(), payload)


def _clear_dividend_event_caches():
    _UPCOMING_DIVIDENDS_CACHE.clear()
    _DIVIDEND_CALENDAR_CACHE.clear()
    _MONEY_MARKET_YIELD_CACHE.clear()


def _clear_total_return_caches():
    """Drop cached Total Return dashboard/comparison responses.

    Both caches already key on a (DB_PATH, DB_PATH-wal) mtime pair meant to
    invalidate on any write, but a write immediately followed by a read of the
    same page can still land inside that pair's timestamp resolution -- the
    opening-lot repair is exactly that shape, since its own success path sends
    the user straight back to the page it just changed. Clearing outright is
    cheap (a small in-process dict) and removes the ambiguity entirely.
    """
    _TOTAL_RETURN_DASHBOARD_CACHE.clear()
    _TOTAL_RETURN_COMPARISON_CACHE.clear()
    with _TOTAL_RETURN_MARKET_SNAPSHOT_LOCK:
        _TOTAL_RETURN_MARKET_SNAPSHOT_CACHE.clear()


def _field_symbol_market_frame(frame, symbols):
    """Normalize a market download to ``(field, symbol)`` columns.

    A one-symbol yfinance response has flat field columns while a batch has a
    MultiIndex. Total Return's shared market snapshot grows as different
    account scopes request overlapping baskets, so it needs one internal shape
    before those responses can be merged safely.
    """
    if frame is None or getattr(frame, "empty", True):
        return pd.DataFrame()
    normalized = frame.copy(deep=True)
    if not isinstance(normalized.columns, pd.MultiIndex):
        if len(symbols) != 1:
            return normalized
        normalized.columns = pd.MultiIndex.from_tuples(
            [(column, symbols[0]) for column in normalized.columns]
        )
        return normalized
    ticker_level = _ticker_level(normalized.columns)
    if ticker_level == 0:
        normalized.columns = normalized.columns.swaplevel(0, 1)
    return normalized


def _market_batch_is_mostly_unpriced(frame, symbols):
    """Whether half or more of a downloaded batch has no closing price at all.

    That is what a throttled feed looks like: one or two symbols Yahoo does not
    list are normal and settle as unpriced, a batch that is mostly blank is an
    outage. A batch of two or three is too small to tell the two apart, and
    re-asking for it on every request would give up the stable quote the
    snapshot exists for.
    """
    if len(symbols) < 4 or not isinstance(frame.columns, pd.MultiIndex):
        return False
    priced = set()
    for field, symbol in frame.columns:
        if str(field) == "Close" and bool(frame[(field, symbol)].notna().any()):
            priced.add(str(symbol).strip().upper())
    unpriced = [symbol for symbol in symbols if symbol not in priced]
    return len(unpriced) * 2 >= len(symbols)


def _total_return_market_download(tickers, **kwargs):
    """Download one stable, short-lived market snapshot for Total Return.

    Dashboard response caches are account-scoped. Without a market-level
    snapshot, loading two accounts and then their aggregate downloads the same
    ticker three times, so an intraday quote can make the aggregate differ from
    the accounts by a few dollars. This cache is keyed by the requested market
    window, grows by symbol, and returns the first quote observed for every
    overlapping symbol throughout the ten-minute page window.

    This is intentionally separate from the user's optional global price-reuse
    preference: reconciling figures on one analytical page is a correctness
    boundary, not a request to make every screen use stale quotes.

    The lock is held to read and update the snapshot, never to download. A
    request claims the symbols it is about to fetch and lets go of the lock; a
    request that needs one of them waits on that claim, then reads the quote
    the first one stored. Views loaded together still agree, and nothing else
    that touches the snapshot queues behind Yahoo.
    """
    if isinstance(tickers, str):
        tickers = tickers.split()
    symbols = list(dict.fromkeys(
        str(ticker or "").strip().upper()
        for ticker in (tickers or [])
        if str(ticker or "").strip()
    ))
    if not symbols:
        return pd.DataFrame()

    provider_key = market_data_provider.active_mode()
    window_key = (provider_key, _download_kwargs_key(kwargs))
    requested_at = time.time()
    # What this request fetched itself. It answers from here when the snapshot
    # did not keep a batch, or was cleared by an edit before the request ended.
    downloaded = pd.DataFrame()
    asked = set()

    while True:
        with _TOTAL_RETURN_MARKET_SNAPSHOT_LOCK:
            now = time.time()
            expired = [
                key for key, entry in _TOTAL_RETURN_MARKET_SNAPSHOT_CACHE.items()
                if now - entry[0] > _TOTAL_RETURN_MARKET_SNAPSHOT_TTL_SEC
            ]
            for key in expired:
                _TOTAL_RETURN_MARKET_SNAPSHOT_CACHE.pop(key, None)

            created_at, snapshot, fetched_symbols = (
                _TOTAL_RETURN_MARKET_SNAPSHOT_CACHE.get(window_key)
                or (requested_at, pd.DataFrame(), frozenset())
            )
            pending = _TOTAL_RETURN_MARKET_SNAPSHOT_PENDING.get(window_key, {})
            needed = [
                symbol for symbol in symbols
                if symbol not in fetched_symbols and symbol not in asked
            ]
            in_flight = {pending[symbol] for symbol in needed if symbol in pending}
            claimed = [symbol for symbol in needed if symbol not in pending]
            if claimed:
                finished = threading.Event()
                pending.update((symbol, finished) for symbol in claimed)
                _TOTAL_RETURN_MARKET_SNAPSHOT_PENDING[window_key] = pending

        if not claimed and not in_flight:
            break

        if claimed:
            asked.update(claimed)
            normalized = None
            keep = False
            try:
                normalized = _field_symbol_market_frame(
                    _chunked_yf_download(claimed, **kwargs), claimed,
                )
                if normalized.empty:
                    normalized = None
                # The guarded downloader already retries dropped symbols. Mark
                # a successful batch as the page's answer even if Yahoo left
                # one member all-NaN; re-querying it immediately would make two
                # account totals use different points in time.
                #
                # A throttled batch is not an answer, though. Yahoo fills the
                # symbols it refused with NaN instead of dropping them, and
                # keeping that for ten minutes would show most of the page as
                # unpriced long after the feed recovered. When half or more of
                # the batch came back without a single price, serve this
                # request from it and leave the snapshot as it was.
                keep = normalized is not None and not _market_batch_is_mostly_unpriced(
                    normalized, claimed,
                )
            finally:
                # Whatever happened, let go of the claim: a request waiting on
                # it would otherwise wait for good.
                with _TOTAL_RETURN_MARKET_SNAPSHOT_LOCK:
                    for symbol in claimed:
                        del pending[symbol]
                    if not pending:
                        _TOTAL_RETURN_MARKET_SNAPSHOT_PENDING.pop(window_key, None)
                    if keep:
                        # Read again: other requests may have added symbols, or
                        # an edit cleared the snapshot, while this one was out.
                        created_at, snapshot, fetched_symbols = (
                            _TOTAL_RETURN_MARKET_SNAPSHOT_CACHE.get(window_key)
                            or (requested_at, pd.DataFrame(), frozenset())
                        )
                        # A stored frame is never changed in place. Growing the
                        # snapshot builds a new one, and callers get a copy.
                        _TOTAL_RETURN_MARKET_SNAPSHOT_CACHE[window_key] = (
                            created_at,
                            _merge_download_frames(
                                [frame for frame in (snapshot, normalized) if not frame.empty]
                            ),
                            fetched_symbols | frozenset(claimed),
                        )
                        while (
                            len(_TOTAL_RETURN_MARKET_SNAPSHOT_CACHE)
                            > _TOTAL_RETURN_MARKET_SNAPSHOT_MAX_WINDOWS
                        ):
                            oldest = next(iter(_TOTAL_RETURN_MARKET_SNAPSHOT_CACHE))
                            _TOTAL_RETURN_MARKET_SNAPSHOT_CACHE.pop(oldest, None)
                finished.set()
            if normalized is not None:
                downloaded = _merge_download_frames(
                    [frame for frame in (downloaded, normalized) if not frame.empty]
                )

        for other_request in in_flight:
            other_request.wait()

    # The snapshot's quote wins wherever it has one, so this request reads the
    # same price as every other view of the window.
    frames = [snapshot] if not snapshot.empty else []
    if not downloaded.empty and not asked <= fetched_symbols:
        frames.append(downloaded)
    if not frames:
        return pd.DataFrame()
    available = _merge_download_frames(frames)
    if not isinstance(available.columns, pd.MultiIndex):
        return available.copy(deep=True)
    ticker_level = _ticker_level(available.columns)
    if ticker_level is None:
        return available.copy(deep=True)
    wanted = set(symbols)
    positions = [
        index for index, column in enumerate(available.columns)
        if str(column[ticker_level]).strip().upper() in wanted
    ]
    result = available.iloc[:, positions].copy(deep=True)
    result.attrs["market_snapshot_at"] = datetime.datetime.fromtimestamp(
        created_at
    ).isoformat(timespec="seconds")
    return result


def _clear_market_data_memory_caches():
    _YF_INFO_CACHE.clear()
    _YF_DIVIDENDS_CACHE.clear()
    _XFUNDS_RESEARCH_CACHE.clear()
    _TAPPALPHA_PUBLIC_CACHE.clear()
    _TAPPALPHA_RESEARCH_CACHE.clear()
    _NEOS_FUND_FACTS_CACHE.clear()
    _NEOS_FUND_FACTS_MISSES.clear()
    _OFFICIAL_DISTRIBUTION_CACHE.clear()
    _FUND_FAMILY_DISCOVERY_CACHE.clear()


def _persist_market_payload(source, ticker, kind, payload):
    """Write a successful Yahoo/XFUNDS payload so a restart is not a cold start."""
    if payload is None:
        return
    try:
        import market_data_store as mds
        conn = get_connection()
        try:
            mds.save(conn, source, ticker, kind, payload)
            conn.commit()
        finally:
            conn.close()
    except Exception:
        return


def _load_persisted_market_payload(source, ticker, kind, ttl=None):
    """Load a persisted payload. ttl=None returns even a stale last-success."""
    try:
        import market_data_store as mds
        conn = get_connection()
        try:
            return mds.load(conn, source, ticker, kind, max_age_sec=ttl)
        finally:
            conn.close()
    except Exception:
        return None


@app.errorhandler(500)
def handle_500(e):
    return jsonify({"error": "Internal server error", "detail": str(e)}), 500


@app.errorhandler(sqlite3.OperationalError)
def handle_sqlite_operational_error(e):
    detail = str(e)
    if "database is locked" in detail.lower():
        return jsonify({
            "error": "Database is busy. Wait a moment and try again.",
            "detail": detail,
        }), 503
    return jsonify({"error": "Database error", "detail": detail}), 500


@app.errorhandler(Exception)
def handle_api_exception(e):
    if isinstance(e, HTTPException):
        return e
    if request.path.startswith("/api/"):
        return jsonify({"error": "Internal server error", "detail": str(e)}), 500
    raise e


@app.errorhandler(404)
def handle_404(e):
    return jsonify({"error": "Not found"}), 404

# Everything created at runtime belongs beside the configured database.  In an
# installed build ``__file__`` is inside Program Files, which is intentionally
# read-only for a non-administrator; trying to create ``uploads`` there caused
# the packaged backend to exit before Flask could start.
UPLOAD_FOLDER = os.path.join(os.path.dirname(DB_PATH), "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

_UPLOAD_EXTENSION = re.compile(r"\.[A-Za-z0-9]{1,8}")


def _upload_path(prefix, filename):
    """Where to save an uploaded file: always a new name inside UPLOAD_FOLDER.

    The filename comes from the request, so it can be "../../x" or an absolute
    path, and the import handlers delete the file afterwards. Joining it
    directly let a request overwrite and then delete any file the user can
    write. Only a cleaned stem and the extension (which the parsers read) are
    kept, behind a random prefix.
    """
    name = os.path.basename(str(filename or "").replace("\\", "/"))
    stem, extension = os.path.splitext(name)
    extension = extension.lower() if _UPLOAD_EXTENSION.fullmatch(extension) else ""
    safe_stem = secure_filename(stem) or "upload"
    return os.path.join(UPLOAD_FOLDER, f"{prefix}{uuid.uuid4().hex}_{safe_stem}{extension}")


# ── Helpers ────────────────────────────────────────────────────────────────────

def get_profile_id():
    """Return a single profile_id (for write operations).

    An aggregate selection sends only `aggregate_id`, so this falls back to
    profile 1. Callers that write must pair this with
    `_reject_aggregate_single_profile_write()` or they will silently write to
    Owner while the user believes they are acting on the aggregate.
    """
    return int(request.args.get("profile_id", session.get("profile_id", 1)))


def _request_aggregate_id():
    """Read aggregate_id query param. Returns int or None."""
    raw = request.args.get("aggregate_id")
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _reject_aggregate_category_write():
    if _request_aggregate_id() is None:
        return None
    return jsonify({
        "error": "Categories can only be edited on an individual account, not an aggregate portfolio."
    }), 400


def _reject_aggregate_single_profile_write(action):
    """Block a single-profile write that was issued from an aggregate view.

    An aggregate is a view over several portfolios, so there is no single
    target for an import or a clear. Without this guard `get_profile_id()`
    quietly resolves to Owner and the write lands on the wrong portfolio.
    """
    if _request_aggregate_id() is None:
        return None
    return jsonify({
        "error": (
            f"{action} works on one portfolio at a time and cannot run from an "
            "Aggregate view. Select a specific portfolio from the navbar dropdown first."
        )
    }), 400


def _reject_rollup_import_target(action):
    """Block an import whose destination is a rollup rather than one account.

    Covers both rollup shapes: an explicit aggregate selection, and Owner when
    Owner is fed by any member accounts. A positions file describes a single
    brokerage account, so writing it to a rollup would load one account's
    holdings over the combined view. The exception is a multi-account format
    (such as `schwab_all_accounts` or `fidelity_all_accounts`), which names its
    own target per account —
    those callers must not use this guard.
    """
    blocked = _reject_aggregate_single_profile_write(action)
    if blocked:
        return blocked
    if get_profile_id() != 1:
        return None
    conn = get_connection()
    try:
        error = _owner_import_target_error(1, conn)
    finally:
        conn.close()
    return (jsonify({"error": error}), 400) if error else None


def get_profile_filter():
    """Return (is_aggregate, profile_ids_list) for read operations.

    If ?aggregate_id=N, reads member IDs from aggregate_config for that aggregate.
    Otherwise returns (False, [single_profile_id]).
    """
    agg_id = _request_aggregate_id()
    if agg_id is not None:
        conn = get_connection()
        try:
            ids = _get_aggregate_member_profile_ids(conn, agg_id)
        finally:
            conn.close()
        return True, ids if ids else [1]
    pid = int(request.args.get("profile_id", session.get("profile_id", 1)))
    return False, [pid]




def _cash_flow_plan_for_scope(conn, plan_id=None):
    """Return a plan that belongs to the current profile/aggregate selection."""
    scope_type, scope_id = _cash_flow_scope()
    if plan_id in (None, ""):
        return _get_or_create_default_cash_flow_plan(
            conn, scope_type, scope_id
        )
    try:
        plan_id = int(plan_id)
    except (TypeError, ValueError):
        return None
    return conn.execute(
        """SELECT * FROM cash_flow_plans
           WHERE id = ? AND scope_type = ? AND scope_id = ?""",
        (plan_id, scope_type, scope_id),
    ).fetchone()


def _cash_flow_touch_plan(conn, plan_id):
    conn.execute(
        """UPDATE cash_flow_plans
           SET version = version + 1, updated_at = CURRENT_TIMESTAMP
           WHERE id = ?""",
        (int(plan_id),),
    )


def _cash_flow_portfolio_snapshot(conn, profile_ids):
    ids = list(dict.fromkeys(int(pid) for pid in profile_ids if pid is not None))
    if not ids:
        return {
            "value": 0.0,
            "annual_income": 0.0,
            "profile_count": 0,
            "holdings": [],
        }
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT a.ticker, a.description, a.classification_type,
                   a.current_value, a.quantity, a.current_price,
                   a.estim_payment_per_year, a.approx_monthly_income,
                   g.etf_category, g.etf_strategy, o.fund_kind
            FROM all_account_info a
            LEFT JOIN general_scanner_cache g ON g.ticker = a.ticker
            LEFT JOIN etf_type_overrides o ON o.ticker = a.ticker
            WHERE a.profile_id IN ({placeholders})
              AND COALESCE(a.quantity, 0) > 0""",
        ids,
    ).fetchall()
    override_rows = conn.execute(
        f"""SELECT ticker, bucket
            FROM income_overrides
            WHERE profile_id IN ({placeholders})""",
        ids,
    ).fetchall()
    income_overrides = {row["ticker"]: row["bucket"] for row in override_rows}

    holdings_by_ticker = {}
    for row in rows:
        ticker = str(row["ticker"] or "").strip().upper()
        if not ticker:
            continue
        current_value = float(row["current_value"] or 0)
        if current_value <= 0:
            current_value = float(row["quantity"] or 0) * float(
                row["current_price"] or 0
            )
        estimated = float(row["estim_payment_per_year"] or 0)
        if estimated <= 0:
            estimated = float(row["approx_monthly_income"] or 0) * 12.0
        holding = holdings_by_ticker.setdefault(
            ticker,
            {
                "ticker": ticker,
                "description": row["description"] or "",
                "classification_type": row["classification_type"] or "",
                "etf_category": row["etf_category"] or "",
                "etf_strategy": row["etf_strategy"] or "",
                "fund_kind": row["fund_kind"] or "",
                "value": 0.0,
                "annual_income": 0.0,
            },
        )
        holding["value"] += max(0.0, current_value)
        holding["annual_income"] += max(0.0, estimated)
        for field in (
            "description",
            "classification_type",
            "etf_category",
            "etf_strategy",
            "fund_kind",
        ):
            if not holding[field] and row[field]:
                holding[field] = row[field]

    holdings = []
    # Total the full-precision figures and round once. Rounding each ticker first
    # and adding those left the plan a few cents off the same portfolio measured
    # on Retirement Readiness, which sums the rows as they come.
    value = 0.0
    annual_income = 0.0
    for holding in holdings_by_ticker.values():
        override = income_overrides.get(holding["ticker"])
        if override and override != "Excluded":
            holding["income_bucket"] = override
        else:
            holding["income_bucket"] = _get_income_bucket(
                holding["ticker"],
                holding["classification_type"],
                holding["description"],
            )
        value += holding["value"]
        annual_income += holding["annual_income"]
        holding["value"] = round(holding["value"], 2)
        holding["annual_income"] = round(holding["annual_income"], 2)
        holding["scenario_type"] = _classify_cash_flow_holding(holding)
        holdings.append(holding)
    holdings.sort(key=lambda row: (-row["annual_income"], -row["value"], row["ticker"]))
    return {
        "value": round(value, 2),
        "annual_income": round(annual_income, 2),
        "profile_count": len(ids),
        "holdings": holdings,
    }


def _cash_flow_month_or_current(raw=None):
    value = raw or datetime.date.today().strftime("%Y-%m")
    return _parse_cash_flow_month(value).strftime("%Y-%m")


def _cash_flow_insert_item(conn, plan_id, item, carry_group_id=None):
    return conn.execute(
        """INSERT INTO cash_flow_items
           (carry_group_id, plan_id, kind, name, category, amount_cents, frequency,
            start_date, end_date, due_date, pay_date, essential, tax_rate_pct,
            medicare_deduction_cents, annual_change_pct, notes, active)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            carry_group_id,
            plan_id,
            item["kind"],
            item["name"],
            item["category"],
            item["amount_cents"],
            item["frequency"],
            item["start_date"],
            item["end_date"],
            item["due_date"],
            item["pay_date"],
            item["essential"],
            item["tax_rate_pct"],
            item["medicare_deduction_cents"],
            item["annual_change_pct"],
            item["notes"],
            item["active"],
        ),
    )


def _dividend_payment_profile_ids_for_read(conn, profile_ids):
    ids = []
    for pid in profile_ids or [1]:
        pid = int(pid)
        if pid == 1:
            source_ids = _get_owner_source_profile_ids(conn)
            ids.extend(source_ids or [1])
        else:
            ids.append(pid)
    return list(dict.fromkeys(ids))


def _dividend_payment_totals_by_ticker(conn, profile_ids):
    """Sum dividend_payments per ticker, scoped to the current holding lot.

    A ticker can be sold and later re-bought in the same account. The
    dividend_payments ledger keeps every historical payment, including ones
    from before the current purchase_date. Joining against the live
    all_account_info row and requiring payment_date >= purchase_date keeps
    those pre-purchase payments from inflating total_divs_received (and thus
    total_return) for a freshly (re)opened position.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT dp.ticker, COALESCE(SUM(dp.amount), 0) AS total_divs_received
            FROM dividend_payments dp
            JOIN all_account_info a
              ON a.ticker = dp.ticker AND a.profile_id = dp.profile_id
            WHERE dp.profile_id IN ({placeholders})
              AND (a.purchase_date IS NULL OR dp.payment_date >= a.purchase_date)
              AND LOWER(COALESCE(dp.source, '')) != 'refresh_estimate'
            GROUP BY dp.ticker""",
        ids,
    ).fetchall()
    return {
        row["ticker"]: _num_or_zero(row["total_divs_received"])
        for row in rows
    }


def _dividend_payments_before_purchase_by_ticker(conn, profile_ids):
    """Recorded dividend cash paid before the current holding lot was bought.

    The other half of _dividend_payment_totals_by_ticker: the same join on the
    live holding row, for the payments on the far side of purchase_date. A
    stored total_divs_received may or may not include them. The transaction
    imports write every payment the account ever recorded for the ticker,
    while the repair and hand-edit flows write only those since purchase_date,
    so the stored figure alone cannot say which it is.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT dp.ticker, COALESCE(SUM(dp.amount), 0) AS paid_before
            FROM dividend_payments dp
            JOIN all_account_info a
              ON a.ticker = dp.ticker AND a.profile_id = dp.profile_id
            WHERE dp.profile_id IN ({placeholders})
              AND a.purchase_date IS NOT NULL
              AND dp.payment_date < a.purchase_date
              AND LOWER(COALESCE(dp.source, '')) != 'refresh_estimate'
            GROUP BY dp.ticker""",
        ids,
    ).fetchall()
    return {row["ticker"]: _num_or_zero(row["paid_before"]) for row in rows}


def _apply_dividend_payment_total_floor(rows, payment_totals, paid_before_purchase=None):
    """Put a holding's dividends on the footing of its current lot.

    payment_totals is the ledger since purchase_date and is a floor: a stored
    total below it is behind the ledger. paid_before_purchase comes off the
    stored total first, because a total written by a transaction import
    carries the dividends of lots that were sold before the oldest remaining
    one was bought. Left in, they sat in Total profit beside a realized result
    and an invested cost that both start at purchase_date: FSCO, sold out and
    bought back, showed $535.48 of dividends when $80.41 had been paid on the
    position held. A stored total that never included them only falls to the
    floor, which is the same ledger.
    """
    paid_before_purchase = paid_before_purchase or {}
    if not payment_totals and not paid_before_purchase:
        return rows
    for row in rows:
        ticker = row.get("ticker")
        payment_total = _num_or_zero(payment_totals.get(ticker)) if payment_totals else 0.0
        paid_before = _num_or_zero(paid_before_purchase.get(ticker))
        if payment_total <= 0 and paid_before <= 0:
            continue
        stored = _num_or_zero(row.get("total_divs_received"))
        if paid_before > 0:
            stored = max(round(stored - paid_before, 2), 0.0)
        row["total_divs_received"] = max(stored, payment_total)
    return rows


def _lifetime_dividend_income(conn, profile_ids, through_date=None):
    """Return portfolio-wide dividend income, including closed positions.

    Holdings snapshots can carry lifetime totals that predate the payment
    ledger, while the payment ledger (plus any broker ``[DRIP]`` reinvestment
    buys in ``transactions`` that predate ``dividend_payments``) is the source
    for older and closed-position distributions. Merge per ticker so overlapping
    history is not counted twice and closed-position income is not lost.
    """
    import datetime
    from collections import defaultdict
    from distribution_analysis import ESTIMATE_SOURCES
    from drip_ledger import is_drip_notes, pair_payments

    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if not ids:
        return 0.0
    placeholders = ",".join("?" * len(ids))
    est_ph = ",".join("?" * len(ESTIMATE_SOURCES))
    holding_rows = conn.execute(
        f"""SELECT UPPER(TRIM(ticker)) AS ticker, COALESCE(SUM(total_divs_received), 0) AS amount
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND ticker IS NOT NULL AND TRIM(ticker) != ''
            GROUP BY UPPER(TRIM(ticker))""",
        ids,
    ).fetchall()
    totals = {
        row["ticker"]: _num_or_zero(row["amount"])
        for row in holding_rows
    }

    date_clause = " AND payment_date <= ?" if through_date else ""
    payment_params = [*ids, *([through_date] if through_date else []), *ESTIMATE_SOURCES]
    payment_rows = conn.execute(
        f"""SELECT UPPER(TRIM(ticker)) AS ticker, COALESCE(SUM(amount), 0) AS amount
            FROM dividend_payments
            WHERE profile_id IN ({placeholders}){date_clause}
              AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({est_ph})
              AND ticker IS NOT NULL AND TRIM(ticker) != ''
            GROUP BY UPPER(TRIM(ticker))""",
        payment_params,
    ).fetchall()
    ledger_totals = {
        row["ticker"]: _num_or_zero(row["amount"])
        for row in payment_rows
    }

    # Include genuine [DRIP] reinvestment buys in transactions that predate or
    # lack a corresponding dividend_payments row (e.g. transferred accounts).
    has_tx_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'transactions'"
    ).fetchone()
    if has_tx_table:
        tx_date_clause = " AND transaction_date <= ?" if through_date else ""
        tx_params = ids + ([through_date] if through_date else [])
        raw_buys = conn.execute(
            f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker,
                       transaction_date, shares, price_per_share, notes
                FROM transactions
                WHERE profile_id IN ({placeholders})
                  AND UPPER(COALESCE(transaction_type, '')) = 'BUY'{tx_date_clause}""",
            tx_params,
        ).fetchall()
        buys_by_key = defaultdict(list)
        for r in raw_buys:
            if not r["ticker"] or not is_drip_notes(r["notes"]):
                continue
            try:
                d = datetime.date.fromisoformat(str(r["transaction_date"] or "")[:10])
            except ValueError:
                continue
            sh = abs(_num_or_zero(r["shares"]))
            px = _num_or_zero(r["price_per_share"])
            if sh > 0 and px > 0:
                buys_by_key[(int(r["profile_id"]), r["ticker"])].append({
                    "day": d,
                    "shares": sh,
                    "price": px,
                    "profile_id": int(r["profile_id"]),
                })
        if buys_by_key:
            drip_tickers = sorted({t for _, t in buys_by_key})
            t_ph = ",".join("?" * len(drip_tickers))
            pay_detail_rows = conn.execute(
                f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, payment_date, amount
                    FROM dividend_payments
                    WHERE profile_id IN ({placeholders}){date_clause}
                      AND UPPER(TRIM(ticker)) IN ({t_ph})
                      AND amount > 0
                      AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({est_ph})""",
                [*ids, *([through_date] if through_date else []), *drip_tickers, *ESTIMATE_SOURCES],
            ).fetchall()
            pays_by_key = defaultdict(list)
            for r in pay_detail_rows:
                try:
                    d = datetime.date.fromisoformat(str(r["payment_date"] or "")[:10])
                except ValueError:
                    continue
                pays_by_key[(int(r["profile_id"]), r["ticker"])].append({
                    "day": d,
                    "amount": _num_or_zero(r["amount"]),
                    "profile_id": int(r["profile_id"]),
                })
            for key, key_buys in buys_by_key.items():
                _, ticker = key
                for ev in pair_payments(pays_by_key.get(key, []), key_buys):
                    if ev.get("synthetic"):
                        ledger_totals[ticker] = ledger_totals.get(ticker, 0.0) + float(ev["amount"] or 0.0)

    for ticker, payment_total in ledger_totals.items():
        totals[ticker] = max(totals[ticker], payment_total) if ticker in totals else payment_total
    return round(sum(totals.values()), 2)


def _cumulative_invested_cost_by_ticker(conn, profile_ids):
    """Total out-of-pocket cash invested per ticker, from BUY transactions.

    Used as the "original cost" denominator for paid-for-itself and total return.
    total_divs_received is a LIFETIME figure (every dividend the ledger ever
    recorded), but the current cost basis only reflects the shares still held.
    When a position has been trimmed, dividing lifetime dividends by the residual
    basis produces absurd percentages (a near-sold holding shows tens of
    thousands of percent). The cumulative cash invested is the comparable
    denominator. DRIP reinvestment buys are excluded so only out-of-pocket
    capital counts toward "original cost".

    A ticker can also be sold to zero and later re-bought as a fresh lot (e.g.
    EGGY: sold down to zero in Sept 2025, re-bought 2026-06-29). BUY
    transactions from that earlier, closed-out lot aren't capital behind the
    current position, so — exactly like the dividend-payment floor above —
    join against the live holding row and only count BUYs on/after its
    purchase_date. Otherwise a freshly reopened position with zero dividends
    could show a *lower* total return than price return (invested inflated
    above the tiny fresh cost basis), which is never mathematically valid when
    dividends are non-negative.

    Transfer rows are excluded for the same reason they are in
    _realized_gains_by_ticker: an inter-account/inter-broker move is not
    out-of-pocket capital. Shares that leave on a '[Transfer out]' and come
    back on a '[Transfer in]' would otherwise be paid for twice, inflating the
    denominator and pushing total return away from price return.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT t.ticker, COALESCE(SUM(t.shares * t.price_per_share), 0) AS invested
            FROM transactions t
            JOIN all_account_info a
              ON a.ticker = t.ticker AND a.profile_id = t.profile_id
            WHERE t.profile_id IN ({placeholders})
              AND UPPER(t.transaction_type) = 'BUY'
              AND COALESCE(t.notes, '') NOT LIKE '%DRIP%'
              AND COALESCE(t.notes, '') NOT LIKE '%reinvest%'
              AND INSTR(LOWER(COALESCE(t.notes, '')), '[transfer') = 0
              AND (a.purchase_date IS NULL OR t.transaction_date >= a.purchase_date)
            GROUP BY t.ticker""",
        ids,
    ).fetchall()
    return {row["ticker"]: _num_or_zero(row["invested"]) for row in rows}


def _realized_gains_by_ticker(conn, profile_ids, all_time=False):
    """Sum realized gains per ticker, scoped to the current holding lot.

    all_time=True is the Snowball-style figure: every sale of the ticker, with no
    purchase_date scoping and no per-account join. Snowball attributes realized
    P&L to the ticker, not to the lots still open, so a ticker sold down to zero
    and later re-bought keeps the earlier sales. Given several accounts it adds
    every one's sales, including an account that has sold out of a ticker still
    held in another; the holdings list does not show that total for a combined
    view, it adds the accounts one at a time (_holding_figures_summed_by_account).
    The default stays lot-scoped because invested cost and dividends are scoped
    that way, and Total profit needs all three on the same footing.

    all_account_info.realized_gains is a running total accumulated across a
    ticker+profile's ENTIRE transaction history by _rollup_transactions, with
    no purchase_date scoping. For a position that was fully sold and later
    re-bought (e.g. EGGY: closed out Sept 2025, re-bought 2026-06-29), that
    total still includes gains/losses realized on the old, closed-out lot —
    the same "old lot bleeds into new lot" issue already fixed above for
    dividend payments and invested cost. Recompute from the per-transaction
    realized_gain ledger instead, joined to the live holding row and scoped to
    transaction_date >= purchase_date, so a freshly reopened position doesn't
    inherit a prior lot's trading history. Transfer rows are excluded here as
    well as when realized gains are refreshed: older imports can still carry a
    stale realized_gain on a tagged transfer-out, and counting that value would
    make a zero-dividend holding's total return differ from its price return.
    It's also, incidentally, the fix
    for the 'Owner' aggregate row's own realized_gains column always reading
    0 (never synced from its real sub-accounts) — this sums the sub-accounts
    directly instead of trusting that column.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    if all_time:
        rows = conn.execute(
            f"""SELECT t.ticker, COALESCE(SUM(t.realized_gain), 0) AS realized
                FROM transactions t
                WHERE t.profile_id IN ({placeholders})
                  AND UPPER(COALESCE(t.transaction_type, '')) = 'SELL'
                  AND t.realized_gain IS NOT NULL
                  AND INSTR(LOWER(COALESCE(t.notes, '')), '[transfer') = 0
                GROUP BY t.ticker""",
            ids,
        ).fetchall()
        return {row["ticker"]: _num_or_zero(row["realized"]) for row in rows}
    rows = conn.execute(
        f"""SELECT t.ticker, COALESCE(SUM(t.realized_gain), 0) AS realized
            FROM transactions t
            JOIN all_account_info a
              ON a.ticker = t.ticker AND a.profile_id = t.profile_id
            WHERE t.profile_id IN ({placeholders})
              AND UPPER(COALESCE(t.transaction_type, '')) = 'SELL'
              AND t.realized_gain IS NOT NULL
              AND INSTR(LOWER(COALESCE(t.notes, '')), '[transfer') = 0
              AND (a.purchase_date IS NULL OR t.transaction_date >= a.purchase_date)
            GROUP BY t.ticker""",
        ids,
    ).fetchall()
    return {row["ticker"]: _num_or_zero(row["realized"]) for row in rows}


def _realized_all_time_accounts_by_ticker(conn, profile_ids):
    """Every account's all-time realized result for a ticker, held or sold out.

    A combined row adds the accounts that still hold the ticker, so it equals
    their own pages. An account that has sold out of it no longer lists the
    ticker, and its sales are left out of the row: Owner used to report
    -$6,384.21 on PBDC while the one account still holding it showed
    -$2,647.49, the rest sitting in three accounts that had sold out. Each
    entry is marked with whether that account still holds the ticker, so the
    row can be traced to the accounts behind it and the sales it leaves out
    stay visible somewhere in the combined view.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if len(ids) < 2:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT t.ticker, t.profile_id,
                   COALESCE(SUM(t.realized_gain), 0) AS realized,
                   MAX(CASE WHEN COALESCE(a.quantity, 0) > 1e-9 THEN 1 ELSE 0 END) AS holds
            FROM transactions t
            LEFT JOIN all_account_info a
              ON a.ticker = t.ticker AND a.profile_id = t.profile_id
            WHERE t.profile_id IN ({placeholders})
              AND UPPER(COALESCE(t.transaction_type, '')) = 'SELL'
              AND t.realized_gain IS NOT NULL
              AND INSTR(LOWER(COALESCE(t.notes, '')), '[transfer') = 0
            GROUP BY t.ticker, t.profile_id
            ORDER BY t.ticker, t.profile_id""",
        ids,
    ).fetchall()
    names = _load_profile_name_map(conn, ids)
    accounts = {}
    for row in rows:
        profile_id = int(row["profile_id"])
        accounts.setdefault(row["ticker"], []).append({
            "profile_id": profile_id,
            "account": names.get(profile_id) or f"Portfolio {profile_id}",
            "realized": round(_num_or_zero(row["realized"]), 2),
            "holds": bool(row["holds"]),
        })
    return accounts


def _quantity_accounts_by_ticker(conn, profile_ids):
    """Per-account share counts behind a combined Owner/aggregate holdings row.

    The combined quantity is already the sum of these accounts; this names each
    contribution so the dashboard can show where the shares sit without a
    second round-trip per member portfolio.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if len(ids) < 2:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT ticker, profile_id, quantity
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND COALESCE(quantity, 0) > 1e-9
            ORDER BY ticker, profile_id""",
        ids,
    ).fetchall()
    names = _load_profile_name_map(conn, ids)
    accounts = {}
    for row in rows:
        profile_id = int(row["profile_id"])
        accounts.setdefault(row["ticker"], []).append({
            "profile_id": profile_id,
            "account": names.get(profile_id) or f"Portfolio {profile_id}",
            "quantity": round(_num_or_zero(row["quantity"]), 6),
        })
    return accounts


def _apply_quantity_accounts(results, quantity_accounts_by_ticker):
    """Attach quantity_accounts when a combined view has a per-account split."""
    if not quantity_accounts_by_ticker:
        return results
    for row in results:
        parts = quantity_accounts_by_ticker.get(row.get("ticker")) or []
        if parts:
            row["quantity_accounts"] = parts
    return results


def _resolve_aggregate_profile(ticker, profile_ids):
    """For aggregate writes, find the profile with the largest position for a ticker."""
    conn = get_connection()
    placeholders = ",".join("?" * len(profile_ids))
    row = conn.execute(
        f"SELECT profile_id FROM all_account_info WHERE ticker = ? AND profile_id IN ({placeholders}) ORDER BY quantity DESC LIMIT 1",
        [ticker] + profile_ids,
    ).fetchone()
    conn.close()
    if row:
        return row["profile_id"] if isinstance(row, dict) else row[0]
    return profile_ids[0]


def _get_write_profile_id():
    """Get a single profile_id for write operations, resolving aggregate if needed."""
    is_agg, pids = get_profile_filter()
    if is_agg:
        return pids[0]  # default; caller should use _resolve_aggregate_profile for ticker-specific ops
    return pids[0]


def rows_to_dicts(rows):
    """Convert sqlite3.Row results to a list of dicts."""
    return [dict(r) for r in rows]


def _num_or_zero(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _apply_holding_display_quantities(rows):
    """Ensure holdings API rows include user-facing DRIP/base share figures."""
    for row in rows:
        qty = _num_or_zero(row.get("quantity"))
        drip_shares = _num_or_zero(row.get("shares_bought_from_dividend"))
        row["base_quantity"] = round(max(qty - drip_shares, 0.0), 6)


def _repair_drip_tracking_for_profiles(conn, profile_ids):
    """Backfill visible holdings whose saved transaction history has DRIP buys."""
    if not profile_ids:
        return 0
    placeholders = ",".join("?" * len(profile_ids))
    rows = conn.execute(
        f"""SELECT DISTINCT t.ticker, t.profile_id
            FROM transactions t
            JOIN all_account_info a
              ON a.ticker = t.ticker AND a.profile_id = t.profile_id
            WHERE t.profile_id IN ({placeholders})
              AND t.transaction_type = 'BUY'
              AND (t.notes LIKE '%[DRIP]%' OR LOWER(COALESCE(t.notes, '')) LIKE '%reinvest%')
              AND COALESCE(a.quantity, 0) > 1e-9""",
        profile_ids,
    ).fetchall()
    for row in rows:
        ticker = row["ticker"] if isinstance(row, dict) else row[0]
        profile_id = row["profile_id"] if isinstance(row, dict) else row[1]
        _refresh_drip_tracking_from_transactions(ticker, profile_id, conn)
    repaired = len(rows)

    fallback_rows = conn.execute(
        f"""SELECT ticker, profile_id
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND reinvest = 'Y'
              AND COALESCE(quantity, 0) > 1e-9
              AND COALESCE(shares_bought_from_dividend, 0) <= 1e-9
              AND COALESCE(total_cash_reinvested, 0) <= 1e-9""",
        profile_ids,
    ).fetchall()
    for row in fallback_rows:
        ticker = row["ticker"] if isinstance(row, dict) else row[0]
        profile_id = row["profile_id"] if isinstance(row, dict) else row[1]
        if _estimate_drip_tracking_from_dividend_history(ticker, profile_id, conn):
            repaired += 1
    return repaired


def _basis_total_expr(alias="a", mode=None):
    prefix = f"{alias}." if alias else ""
    if (mode or _basis_mode()) == "broker_adjusted":
        price = f"COALESCE({prefix}broker_price_paid, {prefix}price_paid, {prefix}original_price_paid)"
        stored = f"COALESCE({prefix}broker_purchase_value, {prefix}purchase_value, {prefix}original_purchase_value)"
    else:
        price = f"COALESCE({prefix}original_price_paid, {prefix}price_paid, {prefix}broker_price_paid)"
        stored = f"COALESCE({prefix}original_purchase_value, {prefix}purchase_value, {prefix}broker_purchase_value)"
    # The explicit total is authoritative. It can legitimately differ from
    # quantity x average price when the displayed share count includes DRIP
    # shares or when a broker supplies an adjusted total with more precision.
    # Import and transaction rollups refresh the stored total after position
    # changes; derive it only for legacy/incomplete rows where no total exists.
    return (f"COALESCE({stored}, "
            f"CASE WHEN {price} IS NOT NULL AND {prefix}quantity IS NOT NULL "
            f"THEN ROUND({prefix}quantity * {price}, 2) END)")


def _first_not_none(*values):
    for v in values:
        if v is not None:
            return v
    return None


def _basis_fallback_total(row, mode=None):
    mode = mode or _basis_mode()
    if mode == "broker_adjusted":
        stored = _first_not_none(row.get("broker_purchase_value"), row.get("purchase_value"), row.get("original_purchase_value"))
    else:
        stored = _first_not_none(row.get("original_purchase_value"), row.get("purchase_value"), row.get("broker_purchase_value"))
    if stored is not None:
        return stored

    # Legacy/incomplete row fallback: reconstruct a total only when no explicit
    # cost-basis total is available in any basis field.
    price = _basis_fallback_price(row, mode)
    qty = row.get("quantity")
    if price is not None and qty is not None:
        try:
            return round(float(qty) * float(price), 2)
        except (TypeError, ValueError):
            pass
    return None


def _basis_fallback_price(row, mode=None):
    mode = mode or _basis_mode()
    if mode == "broker_adjusted":
        return _first_not_none(row.get("broker_price_paid"), row.get("price_paid"), row.get("original_price_paid"))
    return _first_not_none(row.get("original_price_paid"), row.get("price_paid"), row.get("broker_price_paid"))


def _carried_original_basis(original_price, original_total, old_quantity, old_basis_total,
                            new_quantity, new_basis_price, new_basis_total):
    """Original (price_per_share, total) after a feed moves a position's share count.

    The original basis is what was paid for the shares still held, so it has to
    move whenever they do. Writing it once and COALESCE-ing it ever after left
    the total describing a share count the position no longer had: SPAB kept a
    $52,387.70 original cost from when it held 1,949 shares long after it was
    down to 1,504, beside a per-share price that put it at $40,426.42.

    A position feed reports only the broker's own (adjusted) basis, so the
    original is carried by what changed rather than replaced: shares that left
    take their share of the cost with them, and shares that arrived bring what
    the feed's basis grew by. With no change in shares the original is left
    exactly as it is — an adjustment the broker makes to its own figure is the
    difference the Original / Broker-adjusted split exists to show.
    """
    new_quantity = _num_or_zero(new_quantity)
    old_quantity = _num_or_zero(old_quantity)
    if original_price is None or original_total is None or old_quantity <= 1e-9:
        return new_basis_price, new_basis_total
    original_price = float(original_price)
    original_total = float(original_total)
    if new_quantity <= 1e-9 or abs(new_quantity - old_quantity) <= _basis_share_tolerance(old_quantity):
        return original_price, original_total
    if new_quantity < old_quantity:
        return original_price, round(original_total * new_quantity / old_quantity, 2)

    added_shares = new_quantity - old_quantity
    added_cost = _num_or_zero(new_basis_total) - _num_or_zero(old_basis_total)
    if old_basis_total is None or added_cost <= 0:
        # Nothing to difference against: price the arrivals at the feed's cost
        # per share, or at the original's own when the feed reports no cost.
        added_cost = added_shares * (_num_or_zero(new_basis_price) or original_price)
    carried_total = round(original_total + added_cost, 2)
    return round(carried_total / new_quantity, 6), carried_total


def _ensure_basis_columns(conn):
    """Make older/minimal databases understand the split basis fields."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(all_account_info)").fetchall()}
    needed = {
        "original_price_paid": "REAL",
        "original_purchase_value": "REAL",
        "broker_price_paid": "REAL",
        "broker_purchase_value": "REAL",
        # Per seeded share, how much more was originally paid than the price the
        # seed lot carries. NULL until the first rollup measures it — see
        # _original_basis_from_lots.
        "original_seed_premium": "REAL",
        # Set when a frequency is chosen by hand on the holdings screen. The
        # market refresh re-derives cadence from observed payment spacing and
        # writes it back on every run, so without this flag a manual correction
        # (SEPI pays monthly, Yahoo's history says quarterly) is reverted within
        # minutes, and "no distributions" could never be expressed at all.
        "div_frequency_locked": "INTEGER DEFAULT 0",
        # Set when Div/Share is typed on the holdings screen. The refresh writes
        # Yahoo's per-share amount back on every run and the dashboard fires one
        # on load, so a hand correction used to be gone before it could be seen.
        # Unlike the cadence lock this one expires: div_manual_until is the date
        # the next declared distribution makes the market value right again.
        "div_manual_until": "TEXT",
        "div_manual_set_at": "TEXT",
        # Same again for the ex-div/pay dates. Kept separate from the amount pin
        # because the two expire on different clocks: an amount is stale once the
        # next distribution is declared, whereas a hand-typed schedule is stale
        # only once the pay date it names has actually passed.
        "div_dates_manual_until": "TEXT",
        "div_dates_manual_set_at": "TEXT",
        # Where the DRIP flag came from ('broker_file', 'records', 'manual') and
        # the date of that evidence; the newest evidence wins (drip_ledger.py).
        "reinvest_source": "TEXT",
        "reinvest_as_of": "TEXT",
        "drip_quantity": "REAL",
        # When a broker positions file last set this holding's share count:
        # the file's date, and the moment it was imported (SQLite UTC, the
        # same clock as transactions.created_at). A manual trade moves that
        # count only if it falls after the file — see _broker_holding_baseline.
        "broker_snapshot_date": "TEXT",
        "broker_snapshot_at": "TEXT",
        # The positions file's own row (JSON) for a holding whose share count
        # the drop guard kept, held until the sale that explains the drop is
        # on record — see _settle_broker_file_positions.
        "broker_file_position": "TEXT",
        # Distributions paid since the broker file that neither its shares nor
        # its cash include yet: the estimated value, and the payments behind it
        # (JSON) — see _distributions_since_broker_file. Never part of quantity.
        "dist_since_file_value": "REAL DEFAULT 0",
        "dist_since_file_detail": "TEXT",
    }
    for col, col_type in needed.items():
        if col not in cols:
            conn.execute(f"ALTER TABLE all_account_info ADD COLUMN {col} {col_type}")
    # Avoid opening SQLite's single writer transaction when the database is
    # already normalized.  Read-only pages call this compatibility helper too;
    # unconditional no-op UPDATEs made those pages wait behind long-running
    # refresh writers and eventually surface a misleading "database is busy"
    # error even though every value was already current.
    if conn.execute(
        "SELECT 1 FROM all_account_info WHERE div_frequency_locked IS NULL LIMIT 1"
    ).fetchone():
        conn.execute(
            "UPDATE all_account_info SET div_frequency_locked = 0 "
            "WHERE div_frequency_locked IS NULL"
        )
    if conn.execute(
        """SELECT 1
             FROM all_account_info
            WHERE (original_price_paid IS NULL AND price_paid IS NOT NULL)
               OR (original_purchase_value IS NULL AND purchase_value IS NOT NULL)
               OR (broker_price_paid IS NULL AND price_paid IS NOT NULL)
               OR (broker_purchase_value IS NULL AND purchase_value IS NOT NULL)
            LIMIT 1"""
    ).fetchone():
        conn.execute("""
            UPDATE all_account_info
               SET original_price_paid = COALESCE(original_price_paid, price_paid),
                   original_purchase_value = COALESCE(original_purchase_value, purchase_value),
                   broker_price_paid = COALESCE(broker_price_paid, price_paid),
                   broker_purchase_value = COALESCE(broker_purchase_value, purchase_value)
             WHERE (original_price_paid IS NULL AND price_paid IS NOT NULL)
                OR (original_purchase_value IS NULL AND purchase_value IS NOT NULL)
                OR (broker_price_paid IS NULL AND price_paid IS NOT NULL)
                OR (broker_purchase_value IS NULL AND purchase_value IS NOT NULL)
        """)
    _repair_encoded_security_descriptions(conn)
    conn.commit()


def _apply_basis_mode_to_holdings(results, invested_by_ticker=None, realized_by_ticker=None,
                                  realized_all_time_by_ticker=None,
                                  realized_all_time_accounts_by_ticker=None):
    """Expose selected basis through the legacy price_paid/purchase_value fields."""
    mode = _basis_mode()
    for r in results:
        selected_total = _basis_fallback_total(r, mode)
        selected_price = _basis_fallback_price(r, mode)
        current_value = r.get("current_value")
        total_divs = r.get("total_divs_received")
        annual = r.get("estim_payment_per_year")

        r["basis_mode"] = mode
        r["selected_basis_mode"] = mode
        r["price_paid"] = selected_price
        r["purchase_value"] = selected_total

        cost = float(selected_total) if selected_total else 0
        if cost > 0 and current_value is not None:
            gain = round(float(current_value) - cost, 2)
            gain_pct = round(gain / cost, 6)
            r["gain_or_loss"] = gain
            r["gain_or_loss_percentage"] = gain_pct
            r["percent_change"] = gain_pct
        # Paid-for-itself compares LIFETIME dividends to ORIGINAL cost. For a
        # trimmed position `cost` is only the residual basis, so prefer the
        # cumulative cash invested when it is larger (it never shrinks when shares
        # are sold). Falls back to current basis when no buy history is available.
        pfi_cost = cost
        invested = _num_or_zero(invested_by_ticker.get(r.get("ticker"))) if invested_by_ticker else 0.0
        if invested > pfi_cost:
            pfi_cost = invested
        divs_unreliable = (
            invested == 0 and total_divs is not None and pfi_cost > 0
            and float(total_divs) > pfi_cost * _PFI_NO_TXN_MAX_RATIO
        )
        if pfi_cost > 0 and total_divs is not None:
            # Guard: with no buy history (invested == 0) we can't reconstruct the
            # original cost of a trimmed position, so lifetime dividends would be
            # divided by a tiny residual basis. When that ratio is implausibly high
            # the number is a data artifact, not a real recovery %, so surface it as
            # unknown (—) instead of a fabricated value. Import the account's
            # transactions to restore the true figure.
            if divs_unreliable:
                r["paid_for_itself"] = None
            else:
                r["paid_for_itself"] = round(float(total_divs) / pfi_cost, 6)
        if cost > 0 and annual is not None:
            r["annual_yield_on_cost"] = round(float(annual) / cost, 6)
        # Total return (price change + lifetime dividends) has the exact same
        # blowup risk as paid-for-itself: FEPI showed 5255% total return because
        # its lifetime dividends were earned on far more shares than the 0.25
        # remaining after a big trim, divided by that tiny residual basis. Reuse
        # the same invested-cost floor and unreliable-dividend guard here so a
        # trimmed position's total return is judged against the capital that
        # actually earned those dividends, consistent with paid-for-itself.
        r["total_return_basis"] = round(pfi_cost, 2) if pfi_cost > 0 else None
        r["total_return_divs_component"] = 0.0 if divs_unreliable else _num_or_zero(total_divs)
        # A trimmed (not fully sold) position's unrealized gain/loss (`gain`
        # above) only reflects the shares still held. Without also counting
        # gains/losses already realized on the shares that were sold, a
        # zero-dividend trimmed position can show a total return that doesn't
        # match its price return even though nothing else changed hands.
        r["total_return_realized_component"] = _num_or_zero(
            realized_by_ticker.get(r.get("ticker")) if realized_by_ticker else 0.0
        )
        # Display-only: Snowball-style realized P&L over every sale of the ticker.
        # Deliberately NOT part of total_return_* — those stay lot-scoped so the
        # numerator, the dividends and the invested-cost denominator agree.
        if realized_all_time_by_ticker is not None:
            r["realized_all_time"] = _num_or_zero(
                realized_all_time_by_ticker.get(r.get("ticker"))
            )
        if realized_all_time_accounts_by_ticker:
            r["realized_all_time_accounts"] = (
                realized_all_time_accounts_by_ticker.get(r.get("ticker")) or []
            )
    return results


def _apply_recorded_dividend_income(conn, rows, profile_ids):
    """Year-to-date and current-month dividend cash from the payment ledger."""
    profile_ids = [int(pid) for pid in (profile_ids or [])]
    if not profile_ids:
        return rows
    mph = ",".join("?" * len(profile_ids))
    today_d = datetime.date.today()
    month_start = today_d.replace(day=1).isoformat()
    year_start = today_d.replace(month=1, day=1).isoformat()
    today_iso = today_d.isoformat()
    pay_rows = conn.execute(
        f"""SELECT ticker,
                   COALESCE(SUM(amount), 0) as ytd_amount,
                   COALESCE(SUM(CASE WHEN payment_date >= ? THEN amount ELSE 0 END), 0) as month_amount
            FROM dividend_payments
            WHERE profile_id IN ({mph})
              AND payment_date >= ? AND payment_date <= ?
            GROUP BY ticker""",
        [month_start] + profile_ids + [year_start, today_iso],
    ).fetchall()
    recorded_ytd, recorded_rows = _recorded_dividend_amounts_by_ticker(
        conn, profile_ids, year_start, today_iso
    )
    if recorded_rows:
        for r in rows:
            ticker = str(r.get("ticker") or "").strip().upper()
            r["ytd_divs"] = round(recorded_ytd.get(ticker, 0.0), 2)
    if pay_rows:
        month_paid_by_ticker = {r["ticker"]: float(r["month_amount"] or 0) for r in pay_rows}
        for r in rows:
            r["current_month_income"] = round(month_paid_by_ticker.get(r["ticker"], 0), 2)
    return rows


def _holdings_scope_is_combined(profile_ids, account_ids):
    """Whether a holdings view adds up more than one account's own page.

    account_ids is the view with Owner replaced by the accounts it rolls up, so
    Owner counts as combined even when it has a single member.
    """
    return len(account_ids) > 1 or list(account_ids) != [int(pid) for pid in profile_ids]


def _holding_figures_summed_by_account(conn, account_ids, require_basis=False):
    """Per-ticker money figures for a combined view: each account's own, added.

    Owner and custom aggregates used to apply the single-account rules once, to
    numbers that were already combined, and that is not the same sum. Dividends
    received are the larger of the stored total and the payment ledger, and the
    total-return basis is the larger of the remaining cost and the cash put in;
    "the larger of" taken once on the totals disagrees with taking it account
    by account whenever the accounts differ on which side is larger. Owner also
    read dividends off its own stored row, which no reconcile refreshes, so a
    ticker held in one account could show a Total profit that account did not:
    FSCO read $496.79 of dividends in Owner against $535.48 in the only account
    holding it. Running every account through the same steps its own page uses
    is what makes the combined row their sum by construction.

    The all-time realized figure is summed the same way, so it covers the
    accounts that still hold the ticker. Counting every member's sales instead
    gave Owner a result for a ticker that the one account holding it did not
    show, and a footer far above its accounts' footers added together; the
    sales left out are named by _realized_all_time_accounts_by_ticker.

    require_basis leaves out an account's row when it has no cost basis, for
    the Total Return table, which does not list such a row either.
    """
    figures = {}
    for account_id in account_ids:
        rows = rows_to_dicts(conn.execute(
            "SELECT * FROM all_account_info WHERE profile_id = ? AND COALESCE(quantity, 0) > 1e-9",
            (account_id,),
        ).fetchall())
        _apply_dividend_payment_total_floor(
            rows,
            _dividend_payment_totals_by_ticker(conn, [account_id]),
            _dividend_payments_before_purchase_by_ticker(conn, [account_id]),
        )
        _apply_basis_mode_to_holdings(
            rows,
            _cumulative_invested_cost_by_ticker(conn, [account_id]),
            _realized_gains_by_ticker(conn, [account_id]),
            _realized_gains_by_ticker(conn, [account_id], all_time=True),
        )
        for r in rows:
            if r.get("current_month_income") is None:
                r["current_month_income"] = _estimate_current_month_income(r)
            if r.get("ytd_divs") is None:
                r["ytd_divs"] = _estimate_ytd_income(r)
        _apply_recorded_dividend_income(conn, rows, [account_id])
        for r in rows:
            if require_basis and _num_or_zero(r.get("purchase_value")) <= 0:
                continue
            entry = figures.setdefault(r["ticker"], {"paid_for_itself_known": False})
            for field in _ACCOUNT_SUMMED_HOLDING_FIELDS:
                # A figure no account has (no cost basis on file, say) stays
                # blank in the combined row rather than turning into a zero.
                if r.get(field) is not None:
                    entry[field] = entry.get(field, 0.0) + _num_or_zero(r.get(field))
            # None is the single-account guard against dividends earned on
            # shares that were sold without a buy history to size them by.
            if r.get("paid_for_itself") is not None:
                entry["paid_for_itself_known"] = True
    return figures


def _apply_account_summed_holding_figures(results, figures_by_ticker):
    """Replace a combined row's own arithmetic with the sum of its accounts."""
    for r in results:
        figures = figures_by_ticker.get(r.get("ticker"))
        if not figures:
            continue
        for field in _ACCOUNT_SUMMED_HOLDING_FIELDS:
            r[field] = round(figures[field], 2) if field in figures else None
        cost = _num_or_zero(r["purchase_value"])
        annual = r.get("estim_payment_per_year")
        if cost > 0 and r["gain_or_loss"] is not None:
            gain_pct = round(r["gain_or_loss"] / cost, 6)
            r["gain_or_loss_percentage"] = gain_pct
            r["percent_change"] = gain_pct
        if cost > 0 and annual is not None:
            r["annual_yield_on_cost"] = round(float(annual) / cost, 6)
        basis = _num_or_zero(r["total_return_basis"])
        if basis > 0:
            r["paid_for_itself"] = (
                round(_num_or_zero(r["total_return_divs_component"]) / basis, 6)
                if figures["paid_for_itself_known"] else None
            )
    return results


def _account_match_info(account_name, profile_name, source_format=None, broker_source=None):
    """Return whether an import file account appears to match the target profile."""
    source_format = (source_format or "").strip().lower()
    selected_broker = _normalize_broker_source(broker_source)
    import_broker = _broker_source_for_import(source_format)

    # Broker Source is the authoritative import-routing metadata. Account names
    # in broker exports are often generic ("IRA", "Individual", etc.), so once
    # the user marks a portfolio with a broker, do not require the display name
    # to repeat that broker name.
    if selected_broker and import_broker:
        matched = selected_broker == import_broker
        return {
            "matched": matched,
            "reason": "broker_source_match" if matched else "broker_source_mismatch",
            "message": None if matched else _broker_source_mismatch_message(
                profile_name,
                selected_broker,
                import_broker,
            ),
        }

    if not account_name:
        return {"matched": True, "reason": "missing_account_name"}

    account_tokens = _normalize_account_tokens(account_name)
    profile_tokens = _normalize_account_tokens(profile_name)

    account_core = {
        tok for tok in account_tokens
        if not tok.isdigit() and tok not in _ACCOUNT_MATCH_IGNORED_TOKENS
    }
    profile_core = {
        tok for tok in profile_tokens
        if not tok.isdigit() and tok not in _ACCOUNT_MATCH_IGNORED_TOKENS
    }

    if not account_core:
        return {"matched": True, "reason": "no_core_tokens"}

    if source_format.startswith("fidelity"):
        matched = "fidelity" in profile_tokens
        return {
            "matched": matched,
            "reason": "broker_profile_match" if matched else "broker_profile_mismatch",
            "message": None if matched else (
                f"Fidelity files can only be imported into a Fidelity portfolio. "
                f"'{profile_name}' is not marked as Fidelity."
            ),
        }

    matched = account_core == profile_core
    reason = "exact_core_match" if matched else "core_token_mismatch"
    message = None
    if matched and source_format.startswith("etrade") and "etrade" not in profile_tokens:
        matched = False
        reason = "broker_profile_mismatch"
        message = (
            f"E*TRADE files can only be imported into an E*TRADE portfolio. "
            f"'{profile_name}' is not marked as E*TRADE."
        )
    elif not matched:
        message = (
            f"File account '{account_name}' does not match selected portfolio "
            f"'{profile_name}'. Switch portfolios before importing."
        )

    return {
        "matched": matched,
        "reason": reason,
        "message": message,
    }


def _get_profile_name(profile_id):
    conn = get_connection()
    try:
        row = conn.execute("SELECT name FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if not row:
            return "Portfolio"
        return row["name"] if isinstance(row, dict) else row[0]
    finally:
        conn.close()


def _profile_is_positions_managed(profile_id, conn=None):
    close = False
    if conn is None:
        conn = get_connection()
        close = True
    try:
        try:
            row = conn.execute(
                "SELECT positions_managed FROM profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
        except sqlite3.OperationalError:
            # Minimal/older databases may not carry the profiles table at all;
            # with no broker feed on record, treat the profile as unmanaged.
            return False
        if not row:
            return False
        return bool(row["positions_managed"] if isinstance(row, dict) else row[0])
    finally:
        if close:
            conn.close()


def _set_profile_positions_managed(profile_id, managed, conn=None):
    close = False
    if conn is None:
        conn = get_connection()
        close = True
    try:
        conn.execute(
            "UPDATE profiles SET positions_managed = ? WHERE id = ?",
            (1 if managed else 0, profile_id),
        )
        if close:
            conn.commit()
    finally:
        if close:
            conn.close()


def _set_profile_cash_value(conn, profile_id, cash_value, source="positions_import"):
    """Persist a broker-reported cash balance when the schema supports it."""
    profile_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(profiles)").fetchall()
    }
    if "cash_value" not in profile_cols:
        return
    conn.execute(
        """UPDATE profiles
           SET cash_value = ?, cash_source = ?, cash_updated_at = ?
           WHERE id = ?""",
        (
            round(float(cash_value or 0), 2),
            source,
            datetime.datetime.now().isoformat(),
            profile_id,
        ),
    )
    # A new balance already holds the cash distributions paid up to its date.
    _rebase_distributions_since_file(conn, profile_id)


def _large_unsold_position_drop_guard(conn, profile_id, ticker, pos, existing):
    """Keep prior broker quantity when a positions row looks like a bad partial lot.

    Positions imports normally own current share counts. This guard is deliberately
    narrow: it only protects an existing, transaction-backed holding from a large
    imported quantity collapse when no recent SELL transaction explains the drop.

    Money-market funds are exempt. Their share count is the cash balance, and
    the ledger cannot vouch for it: sweep buys are recorded, but much of what
    leaves the fund (redemptions, settlements) never appears as a SELL (see
    _uniform_buy_price). A count built from that ledger runs high, and the
    guard then defended it. An IRA holding 49,270.93 FZDXX kept showing
    118,182.13 through every re-import of a correct positions file.
    """
    if not existing:
        return None
    if _is_money_market_holding({**pos, "ticker": ticker}) or _is_money_market_holding(existing):
        return None
    existing_qty = _num_or_zero(existing["quantity"] if isinstance(existing, dict) else existing[0])
    incoming_qty = _num_or_zero(pos.get("quantity"))
    if existing_qty <= 0 or incoming_qty <= 0:
        return None
    reduction = existing_qty - incoming_qty
    if reduction <= max(5.0, existing_qty * 0.25):
        return None

    txn_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM transactions WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    txn_count = int((txn_row["cnt"] if isinstance(txn_row, dict) else txn_row[0]) or 0)
    if txn_count <= 0:
        return None

    since = _broker_file_drop_since(existing)
    recent_sell_shares = _sells_since_broker_file(conn, ticker, profile_id, since)
    if recent_sell_shares >= reduction - _basis_share_tolerance(existing_qty):
        return None

    corrected = dict(pos)
    broker_price = _num_or_zero(existing["broker_price_paid"] if isinstance(existing, dict) else existing[5])
    price_paid = _num_or_zero(existing["price_paid"] if isinstance(existing, dict) else existing[1])
    broker_total = _num_or_zero(existing["broker_purchase_value"] if isinstance(existing, dict) else existing[6])
    purchase_total = _num_or_zero(existing["purchase_value"] if isinstance(existing, dict) else existing[2])
    current_price = _num_or_zero(pos.get("current_price"))
    corrected["quantity"] = existing_qty
    corrected["cost_per_share"] = broker_price or price_paid
    corrected["purchase_value"] = round(broker_total or purchase_total, 2)
    if current_price > 0:
        corrected["current_value"] = round(existing_qty * current_price, 2)
    else:
        corrected["current_value"] = _num_or_zero(existing["current_value"] if isinstance(existing, dict) else existing[3])
    corrected["gain_or_loss"] = round(
        corrected["current_value"] - corrected["purchase_value"],
        2,
    )
    corrected["_quantity_preserved"] = {
        "ticker": ticker,
        "profile_id": profile_id,
        "imported_quantity": round(incoming_qty, 6),
        "kept_quantity": round(existing_qty, 6),
        "unexplained_drop": round(reduction, 6),
    }
    return corrected


def _broker_file_drop_since(existing):
    """First day a SELL can explain a positions file's drop: the previous file's.

    A guarded import still stamps import_date with the new file's date, so
    re-importing a file the guard held back would otherwise shrink the window
    to that day and miss the sale it was waiting for.
    """
    import_date = existing["import_date"] if isinstance(existing, dict) else existing[4]
    keys = existing.keys() if hasattr(existing, "keys") else ()
    held = (
        _held_broker_file_position(existing["broker_file_position"])
        if "broker_file_position" in keys
        else None
    )
    candidates = [str(day)[:10] for day in (import_date, (held or {}).get("since")) if day]
    return min(candidates) if candidates else None


def _settle_broker_file_positions(conn, profile_id):
    """Hand a held-back share count to the positions file once its sale is on record.

    The import checklist runs the positions file first and the transactions
    file second, so on a day with a sale the drop guard never sees the SELL:
    a file showing 90 shares after 50 of 140 were sold kept 140, and the
    transactions import that then recorded the sale left it there, so the
    account stayed above the broker by the shares it no longer held. Every
    transactions import asks the guard's question again. Once SELLs dated
    from the previous file through this one cover the drop, the holding
    takes the file's own row.

    A count that has moved since the file (a manual trade, "Use broker count")
    is no longer the one the guard kept, so its held row is dropped instead.
    Returns the holdings that took the file's count.
    """
    _ensure_basis_columns(conn)
    rows = conn.execute(
        """SELECT ticker, quantity, purchase_value, current_value, current_price,
                  broker_purchase_value, original_price_paid, original_purchase_value,
                  estim_payment_per_year, broker_file_position
             FROM all_account_info
            WHERE profile_id = ? AND broker_file_position IS NOT NULL""",
        (profile_id,),
    ).fetchall()
    settled = []
    for raw in rows:
        row = dict(raw)
        ticker = row["ticker"]
        held = _held_broker_file_position(row["broker_file_position"]) or {}
        quantity = _num_or_zero(row["quantity"])
        kept_qty = _num_or_zero(held.get("kept_quantity"))
        file_qty = _num_or_zero(held.get("quantity"))
        tolerance = _basis_share_tolerance(kept_qty)
        if file_qty <= 0 or abs(quantity - kept_qty) > tolerance:
            conn.execute(
                "UPDATE all_account_info SET broker_file_position = NULL "
                "WHERE ticker = ? AND profile_id = ?",
                (ticker, profile_id),
            )
            continue
        sold = _sells_since_broker_file(
            conn, ticker, profile_id, held.get("since"), until=held.get("as_of"),
        )
        if sold < kept_qty - file_qty - tolerance:
            continue

        cost_per_share = _num_or_zero(held.get("cost_per_share"))
        purchase_value = round(_num_or_zero(held.get("purchase_value")), 2)
        original_price, original_total = _carried_original_basis(
            row["original_price_paid"], row["original_purchase_value"], quantity,
            _first_not_none(row["broker_purchase_value"], row["purchase_value"]),
            file_qty, cost_per_share, purchase_value,
        )
        price = _num_or_zero(row["current_price"])
        if price > 0:
            current_value = round(file_qty * price, 2)
        else:
            current_value = round(_num_or_zero(row["current_value"]) * file_qty / quantity, 2)
        conn.execute(
            """UPDATE all_account_info
                  SET quantity = ?, base_quantity = ?,
                      price_paid = ?, purchase_value = ?,
                      broker_price_paid = ?, broker_purchase_value = ?,
                      original_price_paid = ?, original_purchase_value = ?,
                      current_value = ?, gain_or_loss = ?,
                      broker_file_position = NULL
                WHERE ticker = ? AND profile_id = ?""",
            (
                file_qty, file_qty,
                cost_per_share, purchase_value,
                cost_per_share, purchase_value,
                original_price, original_total,
                current_value, round(current_value - purchase_value, 2),
                ticker, profile_id,
            ),
        )
        _recompute_position_income_fields(
            conn,
            profile_id,
            ticker,
            previous_quantity=quantity,
            previous_annual_income=row["estim_payment_per_year"],
        )
        settled.append({
            "ticker": ticker,
            "kept_quantity": round(kept_qty, 6),
            "broker_quantity": round(file_qty, 6),
        })
    return settled


def _cash_profile_ids_for_read(conn, is_aggregate, profile_ids):
    """Resolve the source profiles whose cash belongs in the active view."""
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or [1])))
    if not is_aggregate and ids == [1]:
        source_ids = _get_owner_source_profile_ids(conn)
        return source_ids or ids
    return ids


def _cash_drift_by_profile(conn, profile_ids):
    """Distributions that settled after each account's cash figure was written.

    Cash is a dated snapshot, so between imports the stored figure is knowably
    behind by whatever has paid since. That much the ledger can account for, so
    it is worth adding rather than leaving the reader to guess.

    It is a floor, never the balance. Reinvested distributions bought shares
    instead of settling as cash and are excluded outright; trades, option
    premium, fees and interest move cash too and leave no trace here. So this
    only ever says "at least this much arrived", and the UI has to say so.
    """
    ids = [int(pid) for pid in (profile_ids or [])]
    if not ids:
        return {}
    table_names = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'",
        ).fetchall()
    }
    if "dividend_payments" not in table_names:
        return {}
    profile_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(profiles)").fetchall()
    }
    if "cash_updated_at" not in profile_cols:
        return {}

    placeholders = ",".join("?" * len(ids))
    # Strictly after the stamp's calendar day: a payment settling the same day
    # the balance was written is already inside that balance, and counting it
    # again would inflate every estimate by a day's distributions.
    rows = conn.execute(
        f"""SELECT dp.profile_id AS profile_id,
                   COALESCE(SUM(dp.amount), 0) AS amount,
                   COUNT(*) AS payments,
                   MIN(dp.payment_date) AS first_payment,
                   MAX(dp.payment_date) AS last_payment
              FROM dividend_payments dp
              JOIN profiles p ON p.id = dp.profile_id
              LEFT JOIN all_account_info a
                     ON a.profile_id = dp.profile_id
                    AND UPPER(TRIM(a.ticker)) = UPPER(TRIM(dp.ticker))
             WHERE dp.profile_id IN ({placeholders})
               AND p.cash_updated_at IS NOT NULL
               AND dp.payment_date > SUBSTR(p.cash_updated_at, 1, 10)
               AND COALESCE(UPPER(TRIM(a.reinvest)), 'N') <> 'Y'
             GROUP BY dp.profile_id""",
        ids,
    ).fetchall()
    return {
        int(row["profile_id"]): {
            "amount": round(float(row["amount"] or 0), 2),
            "payments": int(row["payments"] or 0),
            "first_payment": row["first_payment"],
            "last_payment": row["last_payment"],
        }
        for row in rows
        if float(row["amount"] or 0)
    }


def _get_owner_source_profile_ids(conn):
    """Return profile ids that feed Owner reconciliation/DRIP sync."""
    if not _owner_profile_is_active(conn):
        return []
    rows = conn.execute(
        "SELECT id FROM profiles WHERE id != 1 AND include_in_owner = 1 ORDER BY id"
    ).fetchall()
    return [r["id"] if isinstance(r, dict) else r[0] for r in rows]


def _owner_profile_is_active(conn):
    """Whether the reserved profile-1 Owner is currently user-visible.

    Databases created before Owner became optional do not have the lifecycle
    column until ``ensure_tables_exist`` runs.  Treat those as active during a
    narrow migration/test window so legacy data never disappears merely
    because an older fixture opened it.
    """
    try:
        row = conn.execute(
            "SELECT owner_active FROM profiles WHERE id = 1"
        ).fetchone()
    except sqlite3.OperationalError:
        try:
            row = conn.execute("SELECT 1 FROM profiles WHERE id = 1").fetchone()
        except sqlite3.OperationalError:
            # A few narrow read-only callers/tests use a deliberately minimal
            # schema with no profiles table. They cannot represent Owner.
            return False
        return bool(row)
    if not row:
        return False
    value = row["owner_active"] if isinstance(row, dict) else row[0]
    return bool(value)


def _position_history_profile_ids(conn, is_aggregate, profile_ids):
    """Resolve the accounts that contain lot history for the selected position view."""
    ids = list(dict.fromkeys(int(profile_id) for profile_id in (profile_ids or [1])))
    if not is_aggregate and ids == [1]:
        source_ids = _get_owner_source_profile_ids(conn)
        if source_ids:
            return source_ids
    return ids


def _get_aggregate_member_profile_ids(conn, aggregate_id=None, *, expand_owner=True):
    """Return profile ids that feed an aggregate portfolio.

    If aggregate_id is None, returns the distinct union of members across all aggregates.
    Read scopes expand Owner to its source accounts so Owner's stored rollup and
    those accounts cannot both contribute the same positions. Pass
    ``expand_owner=False`` when returning the literal saved configuration.
    """
    if aggregate_id is None:
        rows = conn.execute(
            "SELECT DISTINCT member_profile_id FROM aggregate_config ORDER BY member_profile_id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT member_profile_id FROM aggregate_config WHERE aggregate_id = ? ORDER BY member_profile_id",
            (aggregate_id,),
        ).fetchall()
    ids = [r["member_profile_id"] if isinstance(r, dict) else r[0] for r in rows]
    return expand_owner_rollup_profile_ids(conn, ids) if expand_owner else ids


def _list_aggregates(conn):
    """Return [{id, name, member_ids}] for every aggregate."""
    agg_rows = conn.execute("""
        SELECT id, name, display_order, hidden_from_selector
        FROM aggregates
        ORDER BY display_order, id
    """).fetchall()
    aggregates = []
    for row in agg_rows:
        aid = row["id"] if isinstance(row, dict) else row[0]
        name = row["name"] if isinstance(row, dict) else row[1]
        members = _get_aggregate_member_profile_ids(conn, aid, expand_owner=False)
        aggregates.append({
            "id": aid,
            "name": name,
            "display_order": row["display_order"],
            "hidden_from_selector": row["hidden_from_selector"],
            "member_ids": members,
        })
    return aggregates


def _get_transaction_read_scope(conn, is_aggregate, profile_ids):
    """Return profile ids and whether rows should be source-account labeled."""
    if is_aggregate:
        return list(dict.fromkeys(profile_ids or [1])), True

    profile_id = int(profile_ids[0]) if profile_ids else 1
    if profile_id == 1:
        source_ids = _get_owner_source_profile_ids(conn)
        if source_ids:
            return list(dict.fromkeys([1, *source_ids])), True

    return [profile_id], False


def _load_profile_name_map(conn, profile_ids):
    ids = list(dict.fromkeys(int(pid) for pid in profile_ids if pid is not None))
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT id, name FROM profiles WHERE id IN ({placeholders})",
        ids,
    ).fetchall()
    return {
        int(row["id"] if isinstance(row, dict) else row[0]): (row["name"] if isinstance(row, dict) else row[1])
        for row in rows
    }


def _add_transaction_source_notes(transactions, profile_names, include_account_note):
    """Decorate virtual aggregate/Owner rows with their source account in notes."""
    for txn in transactions:
        profile_id = int(txn.get("profile_id") or 1)
        account_name = profile_names.get(profile_id)
        raw_notes = txn.get("notes") or ""
        txn["source_profile_id"] = profile_id
        txn["source_account_name"] = account_name
        txn["raw_notes"] = raw_notes
        if include_account_note and account_name:
            txn["notes"] = f"Account: {account_name}; {raw_notes}" if raw_notes else f"Account: {account_name}"
    return transactions


def _request_nav_date():
    raw = (request.form.get("nav_date") or request.args.get("nav_date") or "").strip()
    if not raw:
        return None
    try:
        return datetime.date.fromisoformat(raw).isoformat()
    except ValueError:
        raise ValueError("NAV snapshot date must use YYYY-MM-DD format.")


def _is_backdated_nav(nav_date):
    return bool(nav_date and nav_date != datetime.date.today().isoformat())


def _snapshot_nav_after_profile_update(profile_id, nav_date=None):
    """Snapshot NAV rows affected by an import/update for a single profile."""
    conn = get_connection()
    try:
        if _is_backdated_nav(nav_date):
            profile_ids = [profile_id]
        else:
            aggregate_ids = set(_get_aggregate_member_profile_ids(conn))
            if profile_id == 1:
                profile_ids = [1, *_get_owner_source_profile_ids(conn), *aggregate_ids]
            else:
                profile_ids = [profile_id, 1]
                if profile_id in aggregate_ids:
                    profile_ids.extend(aggregate_ids)
    finally:
        conn.close()

    for pid in dict.fromkeys(profile_ids):
        snapshot_nav(pid, nav_date=nav_date)


def _snapshot_nav_after_multi_profile_update(profile_ids, nav_date=None):
    """Snapshot NAV rows affected by a multi-profile import/update."""
    affected = [int(pid) for pid in profile_ids if pid is not None]
    if not affected:
        return
    if _is_backdated_nav(nav_date):
        for pid in dict.fromkeys(affected):
            snapshot_nav(pid, nav_date=nav_date)
        return

    conn = get_connection()
    try:
        owner_source_ids = set(_get_owner_source_profile_ids(conn))
        aggregate_ids = set(_get_aggregate_member_profile_ids(conn))
    finally:
        conn.close()

    if 1 in affected:
        affected.extend(owner_source_ids)
        affected.extend(aggregate_ids)
    if any(pid in aggregate_ids for pid in affected):
        affected.extend(aggregate_ids)
    if 1 in affected or any(pid in owner_source_ids for pid in affected):
        affected.append(1)

    for pid in dict.fromkeys(affected):
        snapshot_nav(pid, nav_date=nav_date)


def _owner_import_target_error(profile_id, conn):
    """Allow standalone Owner imports, but never overwrite a member rollup."""
    if profile_id != 1:
        return None
    if not _owner_profile_is_active(conn):
        return "Owner has not been created. Select a brokerage portfolio first."
    if _get_owner_source_profile_ids(conn):
        return (
            "Owner is a rollup of its member accounts. Select the underlying "
            "brokerage portfolio for a single-account import, or use a supported "
            "All Accounts file to route each account to its own portfolio."
        )
    return None


def _preserve_standalone_owner_import(profile_id, conn=None):
    """A direct import replaces any old rollup snapshot with standalone data."""
    if profile_id != 1:
        return
    close = conn is None
    if close:
        conn = get_connection()
    try:
        if _owner_import_target_error(profile_id, conn) is None:
            conn.execute("DELETE FROM settings WHERE key = 'owner_rollup_snapshot'")
            if close:
                conn.commit()
    finally:
        if close:
            conn.close()


def _broker_import_target_error(profile_id, fmt, conn):
    """Return an error message when broker/Snowball imports should be blocked."""
    if _request_aggregate_id() is not None:
        return (
            "Broker and Snowball imports cannot be imported into an Aggregate view. "
            "Select a specific source portfolio first."
        )

    owner_error = _owner_import_target_error(profile_id, conn)
    if owner_error:
        return owner_error

    selected_broker = _profile_broker_source(profile_id, conn)
    import_broker = _broker_source_for_import(fmt)
    if selected_broker and import_broker and selected_broker != import_broker:
        profile_row = conn.execute(
            "SELECT name FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
        profile_name = (
            profile_row["name"] if isinstance(profile_row, dict)
            else profile_row[0] if profile_row
            else f"Portfolio {profile_id}"
        )
        return _broker_source_mismatch_message(
            profile_name,
            selected_broker,
            import_broker,
        )

    return None


_SNOWBALL_LAYERED_BROKER_SOURCES = {
    "schwab", "etrade", "fidelity", "shear_group", "interactive_brokers", "rbc", "generic", "other",
}

# Formats where one file carries several accounts and routes each to its own
# portfolio, instead of importing into the portfolio currently selected.
_MULTI_ACCOUNT_IMPORT_FORMATS = {
    "schwab_all_accounts",
    "fidelity_all_accounts",
    "shear_group_all_accounts",
    "shear_group_all_accounts_activity",
}


def _profile_broker_source(profile_id, conn):
    try:
        row = conn.execute(
            "SELECT broker_source FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
    except sqlite3.OperationalError:
        return ""
    if not row:
        return ""
    value = row["broker_source"] if isinstance(row, dict) else row[0]
    return _normalize_broker_source(value)


def _should_preserve_positions_for_transaction_import(profile_id, fmt, conn):
    """Return True when transaction imports should not recalculate holdings."""
    fmt = (fmt or "").strip().lower()
    if fmt in {
        "schwab", "schwab_all_accounts", "etrade", "fidelity", "fidelity_all_accounts",
        "snowball_holdings", "robinhood", "shear_group", "shear_group_all_accounts",
        "interactive_brokers", "rbc",
    }:
        return False

    existing_holdings = conn.execute(
        "SELECT COUNT(*) FROM all_account_info WHERE profile_id = ? AND quantity > 0",
        (profile_id,),
    ).fetchone()[0]

    if (
        fmt == "snowball"
        and existing_holdings > 0
        and _profile_broker_source(profile_id, conn) in _SNOWBALL_LAYERED_BROKER_SOURCES
    ):
        return True

    if _profile_is_positions_managed(profile_id, conn):
        return True

    return existing_holdings > 0


def _annotate_multi_account_import(parsed):
    """Attach suggested portfolios and pickable destinations to a preview."""
    accounts = parsed.get("accounts") or []
    broker_source = _broker_source_for_import(parsed.get("source_format"))
    if broker_source not in _MULTI_ACCOUNT_BROKER_CONFIG:
        raise ValueError("This multi-account import format is not supported.")
    conn = get_connection()
    try:
        suggestions, candidates = _suggest_multi_account_profiles(
            accounts, conn, broker_source
        )
    finally:
        conn.close()

    names = {candidate["id"]: candidate["name"] for candidate in candidates}
    for account in accounts:
        key = _multi_account_key(account, broker_source)
        suggestion = suggestions.get(key) or {}
        pid = suggestion.get("profile_id")
        content_field = (
            "transactions"
            if parsed.get("format_type") == "transactions_multi"
            else "positions"
        )
        # An empty account block should never be routed by a guess. A positions
        # block could clear holdings; an activity block would simply do nothing.
        has_content = bool(account.get(content_field))
        if content_field == "transactions":
            has_content = has_content or bool(account.get("account_activity"))
        if not has_content:
            suggestion = {
                "reason": "no_transactions" if content_field == "transactions" else "no_holdings"
            }
            pid = None
        account["account_key"] = key
        account["suggested_profile_id"] = pid
        account["suggested_profile_name"] = names.get(pid)
        account["match_reason"] = suggestion.get("reason") or "unmatched"
        account["new_profile_name"] = _multi_account_new_profile_name(
            account, [candidate["name"] for candidate in candidates], broker_source
        )

    parsed["profile_choices"] = candidates
    parsed["summary"] = dict(parsed.get("summary") or {})
    parsed["summary"]["accounts_matched"] = sum(
        1 for account in accounts if account.get("suggested_profile_id")
    )
    parsed["broker_source"] = broker_source
    parsed["broker_label"] = _MULTI_ACCOUNT_BROKER_CONFIG[broker_source]["label"]
    return parsed


def _requested_multi_account_map():
    """Read the account -> portfolio routing the Import page posted, if any."""
    raw = request.form.get("account_map")
    if not raw:
        return None
    try:
        mapping = json.loads(raw)
    except (TypeError, ValueError):
        raise ValueError("The account-to-portfolio selection could not be read.")
    if not isinstance(mapping, dict):
        raise ValueError("The account-to-portfolio selection could not be read.")
    return mapping


def _requested_accept_broker_quantity():
    """Read the holdings the user chose to take at the file's share count.

    Posted as a JSON list of {profile_id, ticker} when the Import page re-sends
    a positions file after the drop guard kept an existing quantity. Returns
    {profile_id: {ticker, ...}}; empty when nothing was posted.
    """
    raw = request.form.get("accept_broker_quantity")
    if not raw:
        return {}
    error = "The holdings to take at the broker's share count could not be read."
    try:
        items = json.loads(raw)
    except (TypeError, ValueError):
        raise ValueError(error)
    if not isinstance(items, list):
        raise ValueError(error)
    accepted = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(error)
        try:
            pid = int(item.get("profile_id"))
        except (TypeError, ValueError):
            raise ValueError(error)
        ticker = str(item.get("ticker") or "").strip().upper()
        if ticker:
            accepted.setdefault(pid, set()).add(ticker)
    return accepted


def _import_positions_multi(
    parsed, nav_date=None, nav_only=False, account_map=None, accept_broker_quantity=None,
):
    """Import a multi-account positions export, one portfolio per account block.

    Each account is written with the same code path as a single-account
    positions import, so holdings, cash, and NAV behave identically; only the
    routing is new.
    """
    accounts = parsed.get("accounts") or []
    if not accounts:
        return jsonify({"error": "No account sections were found in the file."}), 400

    broker_source = _broker_source_for_import(parsed.get("source_format"))
    config = _MULTI_ACCOUNT_BROKER_CONFIG.get(broker_source)
    if not config:
        return jsonify({"error": "This multi-account positions format is not supported."}), 400

    conn = get_connection()
    try:
        suggestions, candidates = _suggest_multi_account_profiles(
            accounts, conn, broker_source
        )
    finally:
        conn.close()

    valid_ids = {candidate["id"] for candidate in candidates}
    profile_names = {candidate["id"]: candidate["name"] for candidate in candidates}
    requested = account_map if account_map is not None else {}
    accept_broker_quantity = accept_broker_quantity or {}

    targets = []
    skipped = []
    created = []
    claimed = {}
    # The routing as actually applied, with any new portfolio's id in place of
    # "new". Re-sending the file with it (to take a broker count the guard
    # kept) reaches the same portfolios without opening another one.
    applied_map = {}

    for account in accounts:
        key = _multi_account_key(account, broker_source)
        label = account.get("account_label") or key
        if key in requested:
            raw = requested.get(key)
        else:
            raw = (suggestions.get(key) or {}).get("profile_id")

        if raw in (None, "", "skip"):
            skipped.append(label)
            applied_map[key] = "skip"
            continue

        # An account with no portfolio yet can open one on the spot, so a fresh
        # install can take every broker account from the first import.
        if raw == "new":
            conn = get_connection()
            try:
                taken = [row["name"] for row in conn.execute("SELECT name FROM profiles").fetchall()]
                taken.extend(profile_names.values())
                new_name = _multi_account_new_profile_name(
                    account, taken, broker_source
                )
                pid = _create_multi_account_import_profile(
                    conn, new_name, broker_source
                )
            finally:
                conn.close()
            valid_ids.add(pid)
            profile_names[pid] = new_name
            created.append(new_name)
            claimed[pid] = label
            applied_map[key] = pid
            targets.append((account, pid, label))
            continue

        try:
            pid = int(raw)
        except (TypeError, ValueError):
            return jsonify({
                "error": f"'{label}' has an invalid portfolio selection."
            }), 400

        if pid not in valid_ids:
            return jsonify({
                "error": (
                    f"'{label}' is pointed at a portfolio that cannot accept a {config['label']} "
                    f"positions import. Choose a portfolio whose Broker Source is {config['label']}."
                )
            }), 400

        if pid in claimed:
            return jsonify({
                "error": (
                    f"'{label}' and '{claimed[pid]}' are both pointed at "
                    f"'{profile_names.get(pid, 'the same portfolio')}'. Each account needs its "
                    "own portfolio."
                )
            }), 400

        claimed[pid] = label
        applied_map[key] = pid
        targets.append((account, pid, label))

    if not targets:
        return jsonify({
            "error": "No accounts were assigned to a portfolio, so nothing was imported."
        }), 400

    unrouted = set(accept_broker_quantity) - {pid for _, pid, _ in targets}
    if unrouted:
        return jsonify({
            "error": (
                "The holdings to take at the broker's share count belong to a portfolio "
                "this import is not writing to. Import the file again from the start."
            )
        }), 400

    details = []
    failures = []
    confirmed = {}
    preserved_quantity = []

    for account, pid, label in targets:
        single = {
            "positions": account.get("positions") or [],
            "summary": dict(account.get("summary") or {}),
            "format_type": "positions",
            "source_format": broker_source,
        }
        profile_name = profile_names.get(pid, f"Portfolio {pid}")
        try:
            if nav_only:
                result = _record_positions_nav_only(single, pid, nav_date)
            else:
                result = _import_positions(
                    single,
                    pid,
                    nav_date=nav_date,
                    accept_broker_quantity=accept_broker_quantity.get(pid),
                )
            payload, status = _flask_result_parts(result)
        except ValueError as exc:
            payload, status = {"error": str(exc)}, 400
        except Exception as exc:  # noqa: BLE001 - one account must not sink the rest
            payload, status = {"error": str(exc)}, 500

        ok = status < 400
        if ok:
            confirmed[_multi_account_key(account, broker_source)] = pid
        else:
            failures.append(label)

        for item in payload.get("preserved_quantity") or []:
            preserved_quantity.append({
                **item,
                "profile_id": pid,
                "profile_name": profile_name,
                "account_label": label,
            })
        details.append({
            "account_label": label,
            "profile_id": pid,
            "profile_name": profile_name,
            "ok": ok,
            "message": payload.get("message") or payload.get("error") or "",
            "updated": payload.get("updated", 0),
            "inserted": payload.get("inserted", 0),
            "removed": payload.get("removed", 0),
            "accepted_quantity": payload.get("accepted_quantity") or [],
        })

    conn = get_connection()
    try:
        _save_multi_account_map(conn, broker_source, confirmed)
        conn.commit()
    finally:
        conn.close()

    imported = len(targets) - len(failures)
    if imported == 0:
        return jsonify({
            "error": f"No accounts imported. {details[0]['message']}",
            "details": details,
        }), 400

    verb = "Recorded NAV for" if nav_only else "Imported"
    message = (
        f"{verb} {imported} of {len(accounts)} account"
        f"{'' if len(accounts) == 1 else 's'}."
    )
    if created:
        message += f" Created portfolio{'' if len(created) == 1 else 's'}: {', '.join(created)}."
    if failures:
        message += f" {len(failures)} failed: {', '.join(failures)}."
    if skipped:
        message += f" Skipped: {', '.join(skipped)}."

    return jsonify({
        "message": message,
        "details": details,
        "imported_accounts": imported,
        "failed_accounts": failures,
        "skipped_accounts": skipped,
        "created_profiles": created,
        "preserved_quantity": preserved_quantity,
        "applied_account_map": applied_map,
    })


def _import_transactions_multi(parsed, nav_date=None, account_map=None):
    """Import one multi-account activity export into independently mapped portfolios."""
    accounts = parsed.get("accounts") or []
    if not accounts:
        return jsonify({"error": "No account activity was found in the file."}), 400

    broker_source = _broker_source_for_import(parsed.get("source_format"))
    config = _MULTI_ACCOUNT_BROKER_CONFIG.get(broker_source)
    if not config:
        return jsonify({"error": "This multi-account activity format is not supported."}), 400

    conn = get_connection()
    try:
        suggestions, candidates = _suggest_multi_account_profiles(
            accounts, conn, broker_source
        )
    finally:
        conn.close()

    valid_ids = {candidate["id"] for candidate in candidates}
    profile_names = {candidate["id"]: candidate["name"] for candidate in candidates}
    requested = account_map if account_map is not None else {}
    targets = []
    skipped = []
    created = []
    claimed = {}

    for account in accounts:
        key = _multi_account_key(account, broker_source)
        label = account.get("account_label") or key
        raw = (
            requested.get(key)
            if key in requested
            else (suggestions.get(key) or {}).get("profile_id")
        )
        if raw in (None, "", "skip"):
            skipped.append(label)
            continue

        if raw == "new":
            conn = get_connection()
            try:
                taken = [row["name"] for row in conn.execute("SELECT name FROM profiles").fetchall()]
                taken.extend(profile_names.values())
                new_name = _multi_account_new_profile_name(account, taken, broker_source)
                pid = _create_multi_account_import_profile(conn, new_name, broker_source)
            finally:
                conn.close()
            valid_ids.add(pid)
            profile_names[pid] = new_name
            created.append(new_name)
            claimed[pid] = label
            targets.append((account, pid, label))
            continue

        try:
            pid = int(raw)
        except (TypeError, ValueError):
            return jsonify({
                "error": f"'{label}' has an invalid portfolio selection."
            }), 400

        if pid not in valid_ids:
            return jsonify({
                "error": (
                    f"'{label}' is pointed at a portfolio that cannot accept a {config['label']} "
                    f"activity import. Choose a portfolio whose Broker Source is {config['label']}."
                )
            }), 400
        if pid in claimed:
            return jsonify({
                "error": (
                    f"'{label}' and '{claimed[pid]}' are both pointed at "
                    f"'{profile_names.get(pid, 'the same portfolio')}'. Each account needs its "
                    "own portfolio."
                )
            }), 400

        claimed[pid] = label
        targets.append((account, pid, label))

    if not targets:
        return jsonify({
            "error": "No accounts were assigned to a portfolio, so nothing was imported."
        }), 400

    details = []
    failures = []
    confirmed = {}
    source_format = parsed.get("source_format") or "shear_group_all_accounts_activity"
    for account, pid, label in targets:
        single = {
            "transactions": account.get("transactions") or [],
            "account_activity": account.get("account_activity") or [],
            "distribution_coverage": account.get("distribution_coverage"),
            "summary": dict(account.get("summary") or {}),
            "source_format": source_format,
        }
        profile_name = profile_names.get(pid, f"Portfolio {pid}")
        try:
            result = api_import_transactions(
                _parsed=single,
                _profile_id=pid,
                _fmt=source_format,
                _nav_date=nav_date,
            )
            payload, status = _flask_result_parts(result)
        except ValueError as exc:
            payload, status = {"error": str(exc)}, 400
        except Exception as exc:  # noqa: BLE001 - one account must not sink the rest
            payload, status = {"error": str(exc)}, 500

        ok = status < 400
        if ok:
            confirmed[_multi_account_key(account, broker_source)] = pid
        else:
            failures.append(label)
        details.append({
            "account_label": label,
            "profile_id": pid,
            "profile_name": profile_name,
            "ok": ok,
            "message": payload.get("message") or payload.get("error") or "",
            "inserted_buys": payload.get("inserted_buys", 0),
            "inserted_sells": payload.get("inserted_sells", 0),
            "dividends_applied": payload.get("dividends_applied", 0),
            "duplicates_skipped": payload.get("duplicates_skipped", 0),
            "account_activity_inserted": payload.get("account_activity_inserted", 0),
            "account_activity_duplicates_skipped": payload.get(
                "account_activity_duplicates_skipped", 0
            ),
        })

    conn = get_connection()
    try:
        _save_multi_account_map(conn, broker_source, confirmed)
        conn.commit()
    finally:
        conn.close()

    imported = len(targets) - len(failures)
    if imported == 0:
        return jsonify({
            "error": f"No accounts imported. {details[0]['message']}",
            "details": details,
        }), 400

    message = (
        f"Imported activity for {imported} of {len(accounts)} account"
        f"{'' if len(accounts) == 1 else 's'}."
    )
    if created:
        message += f" Created portfolio{'' if len(created) == 1 else 's'}: {', '.join(created)}."
    if failures:
        message += f" {len(failures)} failed: {', '.join(failures)}."
    if skipped:
        message += f" Skipped: {', '.join(skipped)}."

    return jsonify({
        "message": message,
        "details": details,
        "imported_accounts": imported,
        "failed_accounts": failures,
        "skipped_accounts": skipped,
        "created_profiles": created,
    })


def _filter_shear_group_result_for_profile(parsed, profile_id):
    source_format = (parsed.get("source_format") or "").strip().lower()
    if source_format not in {"shear_group", "shear_group_activity"}:
        return parsed

    profile_name = _get_profile_name(profile_id)
    raw_positions = parsed.pop("_raw_positions", None)
    cash_by_account = parsed.pop("_cash_by_account", {})

    if raw_positions is not None:
        account_labels = {
            pos.get("_account_label") for pos in raw_positions
            if pos.get("_account_label")
        }
        matched_positions = raw_positions
        matched_labels = set(account_labels)
        if len(account_labels) > 1:
            matched_positions = [
                pos for pos in raw_positions
                if _shear_group_account_matches_profile(
                    profile_name,
                    pos.get("_account_name") or pos.get("_account_label"),
                    pos.get("_account_number"),
                )
            ]
            matched_labels = {
                pos.get("_account_label") for pos in matched_positions
                if pos.get("_account_label")
            }
            if not matched_positions:
                available = ", ".join(sorted(account_labels))
                raise ValueError(
                    "This Shear Group positions file contains multiple accounts, but none match "
                    f"'{profile_name}'. Rename/select a portfolio with the account holder or account number, "
                    f"or import a single-account export. Available accounts: {available}"
                )

        merged_positions = _merge_import_positions_by_ticker(matched_positions)
        _strip_shear_group_account_fields(merged_positions)
        parsed["positions"] = merged_positions
        summary = parsed.setdefault("summary", {})
        cash_value = round(sum(cash_by_account.get(label, 0.0) for label in matched_labels), 2)
        summary["holdings"] = len(merged_positions)
        summary["cash"] = cash_value
        summary["account_count"] = len(matched_labels)
        summary["account_value"] = round(sum(p["current_value"] for p in merged_positions) + cash_value, 2)
        parsed["target_profile_name"] = profile_name
        parsed["account_match"] = {
            "matched": True,
            "reason": "shear_group_account_filter",
            "matched_accounts": sorted(matched_labels),
        }
        return parsed

    transactions = parsed.get("transactions") or []
    account_activity = parsed.get("account_activity") or []
    account_labels = {
        item.get("_account_label")
        for item in [*transactions, *account_activity]
        if item.get("_account_label")
    }
    if len(account_labels) > 1:
        matched_transactions = [
            txn for txn in transactions
            if _shear_group_account_matches_profile(
                profile_name,
                txn.get("_account_name") or txn.get("_account_label"),
                txn.get("_account_number"),
            )
        ]
        matched_account_activity = [
            item for item in account_activity
            if _shear_group_account_matches_profile(
                profile_name,
                item.get("_account_name") or item.get("_account_label"),
                item.get("_account_number"),
            )
        ]
        if not matched_transactions and not matched_account_activity:
            available = ", ".join(sorted(account_labels))
            raise ValueError(
                "This Shear Group activity file contains multiple accounts, but none match "
                f"'{profile_name}'. Available accounts: {available}"
            )
        parsed["transactions"] = matched_transactions
        parsed["account_activity"] = matched_account_activity
        summary = parsed.setdefault("summary", {})
        summary["buys"] = sum(1 for txn in matched_transactions if txn.get("type") == "BUY")
        summary["sells"] = sum(1 for txn in matched_transactions if txn.get("type") == "SELL")
        summary["dividends"] = sum(1 for txn in matched_transactions if txn.get("type") == "DIVIDEND")
        summary["account_activity"] = len(matched_account_activity)
        summary["account_count"] = len({
            item.get("_account_label")
            for item in [*matched_transactions, *matched_account_activity]
            if item.get("_account_label")
        })
        parsed["target_profile_name"] = profile_name
        parsed["account_match"] = {"matched": True, "reason": "shear_group_account_filter"}

    _strip_shear_group_account_fields(parsed.get("transactions"))
    _strip_shear_group_account_fields(parsed.get("account_activity"))
    return parsed


FIDELITY_401K_TICKERS_KEY = "fidelity_401k_investment_tickers"
RBC_US_LISTINGS_KEY = "rbc_us_listing_tickers"


def _suggest_rbc_us_listings(parsed, items):
    """Suggest the US listing each RBC symbol should import under.

    A candidate (a known differently-spelled US symbol, then RBC's own symbol)
    is suggested only when its Yahoo price matches RBC's CAD price in USD:
    a bare Toronto symbol can be a different US security (PEY is an Invesco
    ETF on Yahoo, CCO is Clear Channel). A holdings file states each CAD
    price; an activity file does not, so the Toronto listing's price is used.
    RBC also lists US-only holdings (VOO) at a CAD price, so a symbol with no
    Toronto listing is taken to be the US listing itself.
    """
    usd_per_cad = parsed.get("usd_per_cad")
    wanted = ["CAD=X"]
    plans = {}
    for item in items:
        key = item["key"]
        if item.get("currency") == "USD":
            item["suggested_ticker"] = key
            item["note"] = "US listing"
            continue
        candidates = [c for c in (_RBC_US_LISTING_HINTS.get(key), key) if c and _IMPORT_TICKER_RE.match(c)]
        candidates = list(dict.fromkeys(candidates))
        toronto = None if item.get("native_price") else _rbc_toronto_symbol(key)
        plans[key] = (candidates, toronto)
        wanted.extend(candidates)
        if toronto:
            wanted.append(toronto)
    if not plans:
        return
    closes = _latest_closes(wanted)
    if not usd_per_cad:
        cad_per_usd = closes.get("CAD=X")
        usd_per_cad = (1.0 / cad_per_usd) if cad_per_usd else _stored_usd_per_cad()

    for item in items:
        if item["key"] not in plans:
            continue
        key = item["key"]
        candidates, toronto = plans[key]
        cad_price = item.get("native_price") or (closes.get(toronto) if toronto else None)
        if not cad_price:
            if key in closes:
                item["suggested_ticker"] = key
                item["note"] = "No Toronto listing; US listing"
            else:
                item["note"] = "No price found on Yahoo; enter the US ticker or leave blank to skip"
            continue
        if not usd_per_cad:
            item["note"] = "No USD/CAD rate available to check a US listing"
            continue
        target = cad_price * usd_per_cad
        for candidate in candidates:
            price = closes.get(candidate)
            if price and abs(price - target) <= target * _RBC_PRICE_TOLERANCE:
                item["suggested_ticker"] = candidate
                item["note"] = f"${price:,.2f} matches C${cad_price:,.2f}"
                break
        else:
            item["note"] = (
                f"No US listing matched C${cad_price:,.2f} (${target:,.2f}); "
                "enter one or leave blank to skip"
            )


def _rbc_symbol_key(value):
    return str(value or "").strip().upper()


# Formats whose rows need a ticker chosen per security before they import. The
# preview lists each security; the user confirms or corrects its ticker, and
# leaving one blank skips it. Choices are saved under `settings_key`. The
# table's wording lives with the other import text, in Import.jsx.
_INVESTMENT_TICKER_TABLES = {
    "fidelity_401k": {
        "settings_key": FIDELITY_401K_TICKERS_KEY,
        "normalize": fidelity_401k_investment_key,
        "suggest": None,
        "suggestion_source": "name",  # "... (FXAIX)" in the fund's own name
        "activity_ticker": False,
        "all_skipped": "Every fund in this 401(k) history is skipped, so there is nothing to import.",
    },
    "rbc": {
        "settings_key": RBC_US_LISTINGS_KEY,
        "normalize": _rbc_symbol_key,
        "suggest": _suggest_rbc_us_listings,
        "suggestion_source": "suggested",
        "activity_ticker": True,
        "all_skipped": "Every RBC holding is skipped, so there is nothing to import.",
    },
}


def _apply_investment_tickers(parsed, raw_overrides, *, commit=False):
    """Give each security in a file whose rows lack usable tickers its ticker.

    Some exports name a security without a symbol Yahoo can price: a
    NetBenefits 401(k) history names funds, and RBC Direct Investing gives
    Toronto symbols. Each row carries its security's ``_investment_key``; its
    ticker is, in order: the one entered on this import (``raw_overrides``, a
    JSON object of key -> ticker), the one saved from an earlier import, or the
    format's own suggestion. The preview lists every security with its ticker
    so the user can fill in or correct them.

    A security left blank is skipped. On ``commit`` its positions, trades and
    the account activity booked against it are dropped, and the entered
    tickers and skips are saved for the next file of the same kind.
    """
    config = _INVESTMENT_TICKER_TABLES.get(parsed.get("source_variant"))
    if not config:
        return parsed
    normalize = config["normalize"]

    overrides = {}
    if raw_overrides:
        try:
            supplied = json.loads(raw_overrides)
        except ValueError:
            raise ValueError("investment_tickers must be a JSON object of name to ticker.")
        if not isinstance(supplied, dict):
            raise ValueError("investment_tickers must be a JSON object of name to ticker.")
        for name, ticker in supplied.items():
            key = normalize(name)
            if not key:
                continue
            symbol = str(ticker or "").strip().upper()
            if symbol and not _IMPORT_TICKER_RE.match(symbol):
                raise ValueError(f'"{ticker}" is not a valid ticker for {name}.')
            overrides[key] = symbol  # "" skips the security

    conn = get_connection()
    try:
        saved = _load_investment_tickers(conn, config["settings_key"])
    finally:
        conn.close()
    investments = parsed.get("investments") or []
    unresolved = [item for item in investments if item["key"] not in overrides and item["key"] not in saved]
    if unresolved and config["suggest"]:
        config["suggest"](parsed, unresolved)

    by_key = {}
    for item in investments:
        key = item["key"]
        if key in overrides:
            ticker, source = overrides[key], "entered"
        elif key in saved:
            ticker, source = saved[key], "saved"
        else:
            ticker = item.get("suggested_ticker")
            source = config["suggestion_source"] if ticker else None
        item["ticker"] = ticker or None
        item["ticker_source"] = source
        item["skipped"] = not ticker
        by_key[key] = item["ticker"]
    parsed["skipped_investments"] = [item["investment"] for item in investments if item["skipped"]]
    parsed["skipped_rows"] = sum(item["rows"] for item in investments if item["skipped"])

    ticker_lists = ["transactions", "positions"] + (["account_activity"] if config["activity_ticker"] else [])
    for name in ticker_lists:
        for row in parsed.get(name) or []:
            if "_investment_key" in row:
                row["ticker"] = by_key.get(row["_investment_key"])

    if commit:
        if overrides:
            conn = get_connection()
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                    (config["settings_key"], json.dumps({**saved, **overrides}, sort_keys=True)),
                )
                conn.commit()
            finally:
                conn.close()

        def kept(row):
            key = row.pop("_investment_key", None)
            return key is None or bool(by_key.get(key))

        for name in ("transactions", "positions", "account_activity"):
            if name in parsed:
                parsed[name] = [row for row in parsed.get(name) or [] if kept(row)]
        if not (parsed.get("transactions") or parsed.get("positions")):
            raise ValueError(config["all_skipped"])
    return parsed


def _convert_rbc_amounts_to_usd(parsed):
    """Convert an RBC activity file's CAD rows to USD at each row's date.

    Trades and dividends are stored in USD, the app's one currency, with the
    CAD amount kept in the row's notes. Account activity keeps its CAD amount
    and currency, and gets the USD figure as its base amount.
    """
    if parsed.get("source_variant") != "rbc":
        return parsed
    txns = parsed.get("transactions") or []
    activity = parsed.get("account_activity") or []
    foreign = [row for row in txns + activity if (row.get("_currency") or "USD") != "USD"]
    unsupported = sorted({row["_currency"] for row in foreign} - {"CAD"})
    if unsupported:
        raise ValueError(f"RBC rows in {', '.join(unsupported)} cannot be converted to USD yet.")
    if foreign:
        rates, source = _usd_per_cad_by_date(row["date"] for row in foreign)
        for row in txns:
            if row.get("_currency") != "CAD":
                continue
            rate = rates[row["date"]]
            native = (row.get("dividend_amount") if row["type"] == "DIVIDEND"
                      else (row.get("shares") or 0) * (row.get("price_per_share") or 0))
            if row.get("price_per_share") is not None:
                row["price_per_share"] = round(row["price_per_share"] * rate, 6)
            if row.get("dividend_amount") is not None:
                row["dividend_amount"] = round(row["dividend_amount"] * rate, 2)
            row["fees"] = round((row.get("fees") or 0.0) * rate, 4)
            detail = f"C${native:,.2f} at {1 / rate:.4f} CAD/USD"
            row["notes"] = f"{row['notes']} ({detail})" if row.get("notes") else detail
        for row in activity:
            if row.get("_currency") == "CAD" and row.get("amount") is not None:
                row["base_amount"] = round(row["amount"] * rates[row["date"]], 2)
        parsed["currency_note"] = f"CAD amounts were converted to USD at {source}."
    for row in txns + activity:
        row.pop("_currency", None)
    return parsed


def _filter_fidelity_activity_for_profile(parsed, profile_id):
    """Keep one portfolio's account out of a Fidelity All Accounts history file.

    Fidelity's history download for all accounts lists every account's trades
    in one file. The importer read past the account columns, so the whole file
    went into whichever portfolio was selected — and into each portfolio it was
    imported into again. Sales made in one account then sat in another's
    ledger, where the Owner rollup counted them as realized gains that no
    single account could explain.

    A file with one account (or none named) is untouched. With several, the
    rows kept are those of the account routed to this portfolio: by the routing
    saved from an All Accounts positions import when there is one, otherwise by
    name, and only when exactly one account fits. Anything less certain is
    refused, because guessing loads another account's history silently.
    """
    if (parsed.get("source_format") or "").strip().lower() != "fidelity_transactions":
        return parsed

    transactions = parsed.get("transactions") or []
    account_activity = parsed.get("account_activity") or []
    accounts = {}
    for item in [*transactions, *account_activity]:
        label = item.get("_account_label")
        if label and label not in accounts:
            accounts[label] = {
                "account_label": label,
                "account_name": item.get("_account_name"),
                "account_number": item.get("_account_number"),
            }

    if len(accounts) > 1:
        profile_name = _get_profile_name(profile_id)
        conn = get_connection()
        try:
            saved = _load_multi_account_map(conn, "fidelity")
        finally:
            conn.close()
        routed = {
            label: saved.get(_multi_account_key(account, "fidelity"))
            for label, account in accounts.items()
        }
        matched = {label for label, pid in routed.items() if pid == int(profile_id)}
        if not matched:
            # An account already routed to a different portfolio is not a
            # candidate here, however alike the names are.
            scores = {
                label: _multi_account_match_score(account, profile_name, "fidelity")
                for label, account in accounts.items()
                if routed[label] is None
            }
            best = max(scores.values(), default=0.0)
            if best >= _MULTI_ACCOUNT_MATCH_MIN_SCORE:
                top = {label for label, score in scores.items() if score == best}
                if len(top) == 1:
                    matched = top
        if not matched:
            available = ", ".join(sorted(accounts))
            raise ValueError(
                f"This Fidelity activity file contains {len(accounts)} accounts, and "
                f"'{profile_name}' could not be matched to exactly one of them. Download "
                "the history for one account at a time, or import a Fidelity All Accounts "
                "positions file first so each account is routed to its own portfolio. "
                f"Accounts in this file: {available}"
            )

        kept_transactions = [t for t in transactions if t.get("_account_label") in matched]
        kept_activity = [a for a in account_activity if a.get("_account_label") in matched]
        skipped = (
            len(transactions) + len(account_activity)
            - len(kept_transactions) - len(kept_activity)
        )
        parsed["transactions"] = kept_transactions
        parsed["account_activity"] = kept_activity
        summary = parsed.setdefault("summary", {})
        summary["buys"] = sum(1 for t in kept_transactions if t.get("type") == "BUY")
        summary["sells"] = sum(1 for t in kept_transactions if t.get("type") == "SELL")
        summary["dividends"] = sum(1 for t in kept_transactions if t.get("type") == "DIVIDEND")
        summary["drip_detected"] = sum(
            1 for t in kept_transactions
            if t.get("type") == "BUY" and "[DRIP]" in (t.get("notes") or "")
        )
        summary["account_activity"] = len(kept_activity)
        summary["account_count"] = len(matched)
        summary["other_accounts_skipped"] = skipped
        parsed["target_profile_name"] = profile_name
        parsed["account_match"] = {
            "matched": True,
            "reason": "fidelity_account_filter",
            "matched_accounts": sorted(matched),
        }

    _strip_shear_group_account_fields(parsed.get("transactions"))
    _strip_shear_group_account_fields(parsed.get("account_activity"))
    return parsed


def _saved_price_timestamp(profile_ids):
    """When the stored holdings prices these screens read were last refreshed.

    Two clocks price the same positions. Gains & Losses reads
    ``holdings.current_price``, frozen at the last market refresh; Total Return
    and Growth re-fetch Yahoo on every request, and while the market is open
    "today's close" is the live price. Intraday the two therefore disagree, and
    the gap widens as the session runs — with nothing on screen to say why.

    Reported so each screen can name the clock it is showing. Owner resolves to
    its source accounts, whose refresh markers are the ones that actually moved
    the rollup's prices; Owner's own marker can be months old.
    """
    if not profile_ids:
        return None
    conn = get_connection()
    try:
        latest = None
        for pid in profile_ids:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?", (f"last_refresh_{pid}",)
            ).fetchone()
            if not row or not row[0]:
                continue
            try:
                stamp = datetime.datetime.fromisoformat(row[0])
            except (TypeError, ValueError):
                continue
            if latest is None or stamp > latest:
                latest = stamp
    finally:
        conn.close()
    return latest.isoformat(timespec="seconds") if latest else None


def _account_value_reconciliation(
    is_aggregate,
    profile_ids,
    position_profile_ids,
    *,
    end_value,
    cash_included,
    filtered,
    ends_today,
):
    """What stands between a tracking screen's End Value and a broker's net liq.

    Each screen measures the positions it charts, which is the right basis for a
    return but is never the whole account: cash sits outside it on some screens,
    and open option contracts sit outside it on all of them because that ledger
    is deliberately separate from portfolio holdings. Both are present-day
    balances with no history in any replay, so they are reported beside End
    Value and never folded into a series or a return.

    Returns ``None`` when there is nothing to reconcile — a filtered view, a
    window that closed before today, or an account whose End Value is already
    the whole story — so callers can drop the line instead of printing a zero.
    """
    if filtered or not ends_today or end_value is None:
        return None

    conn = get_connection()
    try:
        cash_value = 0.0
        profile_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(profiles)").fetchall()
        }
        cash_snapshot = {"as_of": None, "source": None, "accounts": 0, "undated_accounts": 0}
        if "cash_value" in profile_cols:
            cash_profile_ids = _cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
            cash_placeholders = ",".join("?" * len(cash_profile_ids))
            # cash_source and cash_updated_at were added after cash_value, and
            # this function has always been written to answer from whatever the
            # schema actually has. Select the stamp only where it exists, so a
            # database predating that migration still reconciles — undated,
            # which _cash_snapshot_summary already reports honestly.
            stamp_columns = ", ".join(
                column if column in profile_cols else f"NULL AS {column}"
                for column in ("cash_source", "cash_updated_at")
            )
            cash_rows = conn.execute(
                f"""SELECT COALESCE(cash_value, 0) AS cash_value, {stamp_columns}
                      FROM profiles WHERE id IN ({cash_placeholders})""",
                cash_profile_ids,
            ).fetchall()
            cash_value = sum(float(row["cash_value"] or 0) for row in cash_rows)
            cash_snapshot = _cash_snapshot_summary(cash_rows)
            drift = _cash_drift_by_profile(conn, cash_profile_ids)
            if drift:
                cash_snapshot["drift"] = {
                    "amount": round(sum(d["amount"] for d in drift.values()), 2),
                    "payments": sum(d["payments"] for d in drift.values()),
                    "accounts": len(drift),
                }
        options = open_option_liquidating_value(conn, position_profile_ids)
    finally:
        conn.close()

    missing_cash = 0.0 if cash_included else cash_value
    option_value = (options or {}).get("liquidating_value") or 0.0
    if not options and not missing_cash:
        return None
    return {
        "cash_value": round(cash_value, 2),
        "cash_included": bool(cash_included),
        "cash_snapshot": cash_snapshot,
        "open_options": options,
        "account_value": round(end_value + missing_cash + option_value, 2),
    }


def _tracker_position_profile_ids(conn, profile_ids):
    """Profiles whose holdings *and* transactions feed the tracker engine.

    Owner (profile 1) stores a rollup copy of its source accounts' holdings but
    owns no transactions of its own. Reading profile 1 alone therefore leaves
    _build_transaction_aware_portfolio_series with nothing to replay: every
    position takes the purchase-date fallback, the period's opening balance
    cannot be reconstructed, and Start Value comes out far below the truth.

    Resolving Owner to its source accounts fixes that while keeping holdings and
    transactions on the same ``(profile_id, ticker)`` position keys — which is
    what the opening/closing reconciliation matches on. Reading Owner's rollup
    rows *and* the sources' transactions would double count instead, because
    ``(1, 'ARCC')`` never matches ``(6, 'ARCC')``.

    Callers keep their original scope for the category tables: the ticker set is
    identical either way, and category ids are per-profile, so id -> name
    resolution has to stay on the scope whose ids the UI is sending.
    """
    if len(profile_ids) != 1 or int(profile_ids[0]) != 1:
        return list(profile_ids)
    source_ids = _get_owner_source_profile_ids(conn)
    return list(source_ids) if source_ids else list(profile_ids)


def _get_gains_losses_profile_scope(conn):
    """Return holding and transaction profile scopes for Gains & Losses views.

    ``account_profile_ids`` are the accounts whose own pages the view adds up.
    Owner's holdings are a stored rollup copy under profile 1, so its accounts
    are the members behind that copy rather than profile 1 itself.
    """
    is_agg, pids = get_profile_filter()
    if is_agg:
        profile_ids = list(dict.fromkeys(pids or [1]))
        return {
            "is_aggregate": True,
            "primary_profile_id": profile_ids[0],
            "holding_profile_ids": profile_ids,
            "transaction_profile_ids": profile_ids,
            "account_profile_ids": profile_ids,
        }

    profile_id = int(pids[0]) if pids else 1
    transaction_profile_ids, _ = _get_transaction_read_scope(conn, False, [profile_id])
    return {
        "is_aggregate": False,
        "primary_profile_id": profile_id,
        "holding_profile_ids": [profile_id],
        "transaction_profile_ids": transaction_profile_ids,
        "account_profile_ids": _position_history_profile_ids(conn, False, [profile_id]),
    }


def _get_refresh_target_info(conn):
    """Resolve which profiles a holdings refresh should update."""
    agg_id = _request_aggregate_id()
    if agg_id is not None:
        pids = _get_aggregate_member_profile_ids(conn, agg_id)
        return {
            "scope": "aggregate",
            "source_profile_ids": pids or [1],
            "selected_profile_id": None,
        }

    profile_id = get_profile_id()
    if profile_id == 1:
        source_ids = _get_owner_source_profile_ids(conn)
        return {
            "scope": "owner",
            "source_profile_ids": source_ids or [1],
            "selected_profile_id": 1,
        }

    return {
        "scope": "profile",
        "source_profile_ids": [profile_id],
        "selected_profile_id": profile_id,
    }


def _one_time_distribution_tickers(conn=None):
    """Tickers whose distribution is marked one-time: never projected forward.

    Stored forward income is already held at 0 (one_time_distributions); this
    is for projections that start from Div/Share and the frequency instead.
    """
    from one_time_distributions import flagged

    if conn is not None:
        return set(flagged(conn))
    own = get_connection()
    try:
        return set(flagged(own))
    finally:
        own.close()


def _estimate_month_income(holding, month):
    """Estimate income for a specific month (1-12) from a single holding.

    Uses div_frequency and ex_div_date to determine whether the holding
    pays out in the given calendar month and returns qty * div if so.
    Weekly payers use 4.33 payments per month (52 / 12).
    """
    import datetime

    qty = float(holding.get("quantity") or 0)
    div = float(holding.get("div") or 0)
    freq = (holding.get("div_frequency") or "").strip().upper()
    ex_raw = holding.get("ex_div_date") or ""

    if qty <= 0 or div <= 0 or not freq:
        return 0.0

    # Weekly: one payment per week, 52 per year ≈ 4.33 per month.
    # Consistent with the projected income chart (annual / 52 * 4.33).
    if freq in ("W", "52"):
        return round(qty * div * 4.33, 2)

    # Monthly: always pays
    if freq == "M":
        return round(qty * div, 2)

    # For Q / SA / A we need the ex_div_date to figure out the cycle
    ex_month = None
    for fmt in ("%m/%d/%y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            ex_month = datetime.datetime.strptime(ex_raw.strip(), fmt).month
            break
        except (ValueError, TypeError):
            continue

    if ex_month is None:
        return 0.0

    period = {"Q": 3, "SA": 6, "A": 12}.get(freq)
    if period is None:
        return 0.0

    if (month - ex_month) % period == 0:
        return round(qty * div, 2)

    return 0.0


def _estimate_current_month_income(holding):
    """Estimate income for the current month from a single holding."""
    import datetime
    if not _holding_eligible_for_current_dividend(
        holding.get("purchase_date"),
        holding.get("ex_div_date"),
    ):
        return 0.0
    return _estimate_month_income(holding, datetime.date.today().month)


def _estimate_ytd_income(holding):
    """Estimate year-to-date income from a single holding (Jan through last completed month).
    Excludes current month since it's incomplete — avoids overcounting."""
    import datetime
    cur_month = datetime.date.today().month
    return sum(_estimate_month_income(holding, m) for m in range(1, cur_month))


def _frequency_to_payments_per_year(freq):
    return {
        "W": 52,
        "52": 52,
        "M": 12,
        "Q": 4,
        "SA": 2,
        "A": 1,
    }.get((freq or "").strip().upper(), 0)


def _current_dividend_paid(quantity, div):
    """Cash amount of one dividend payment for the current share count."""
    try:
        qty = float(quantity or 0)
        per_share = float(div or 0)
    except (TypeError, ValueError):
        return 0.0
    if qty <= 0 or per_share <= 0:
        return 0.0
    return round(qty * per_share, 6)


def _optional_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _prepare_manual_holding_payload(data, existing=None):
    """Recalculate direct holding value fields from the final edited inputs."""
    payload = dict(data or {})
    basis_mode = _basis_mode()

    def stored_value(field):
        if existing is None:
            return None
        return existing[field] if hasattr(existing, "keys") and field in existing.keys() else None

    def final_value(field):
        if field in payload:
            return payload[field]
        return stored_value(field)

    quantity = _optional_float(final_value("quantity"))
    price_paid = _optional_float(final_value("price_paid"))
    current_price = _optional_float(final_value("current_price"))
    total_divs = _optional_float(final_value("total_divs_received"))

    if quantity is not None and price_paid is not None:
        payload["purchase_value"] = round(quantity * price_paid, 2)
    elif "quantity" in payload or "price_paid" in payload:
        payload["purchase_value"] = None

    if quantity is not None and current_price is not None:
        payload["current_value"] = round(quantity * current_price, 2)
    elif "quantity" in payload or "current_price" in payload:
        payload["current_value"] = None

    purchase_value = _optional_float(final_value("purchase_value"))
    current_value = _optional_float(final_value("current_value"))
    if "purchase_value" in payload:
        purchase_value = _optional_float(payload["purchase_value"])
    if "current_value" in payload:
        current_value = _optional_float(payload["current_value"])

    if purchase_value is not None and current_value is not None:
        gain = round(current_value - purchase_value, 2)
        gain_pct = round(gain / purchase_value, 6) if purchase_value > 0 else 0
        payload["gain_or_loss"] = gain
        payload["gain_or_loss_percentage"] = gain_pct
        payload["percent_change"] = gain_pct
    elif any(field in payload for field in ("quantity", "price_paid", "current_price", "purchase_value", "current_value")):
        payload["gain_or_loss"] = None
        payload["gain_or_loss_percentage"] = None
        payload["percent_change"] = None

    if total_divs is not None and purchase_value is not None:
        payload["paid_for_itself"] = round(total_divs / purchase_value, 6) if purchase_value > 0 else 0

    selected_price_field = "broker_price_paid" if basis_mode == "broker_adjusted" else "original_price_paid"
    fallback_price_field = "original_price_paid" if basis_mode == "broker_adjusted" else "broker_price_paid"
    selected_total_field = "broker_purchase_value" if basis_mode == "broker_adjusted" else "original_purchase_value"
    fallback_total_field = "original_purchase_value" if basis_mode == "broker_adjusted" else "broker_purchase_value"
    # The other basis's price, read before this edit can fill it in below.
    other_price = _optional_float(final_value(fallback_price_field))
    if "price_paid" in payload:
        payload[selected_price_field] = payload.get("price_paid")
        if existing is None or final_value(fallback_price_field) is None:
            payload[fallback_price_field] = payload.get("price_paid")
    if "purchase_value" in payload:
        selected_total = payload.get("purchase_value")
        if existing is not None and "price_paid" not in payload and quantity is not None:
            # No price in the edit, so the total above was built on the stored
            # working price; the selected basis has to be priced at its own.
            selected_price = _optional_float(final_value(selected_price_field))
            if selected_price is not None:
                selected_total = round(quantity * selected_price, 2)
        payload[selected_total_field] = selected_total
        if existing is None or final_value(fallback_total_field) is None:
            payload[fallback_total_field] = payload.get("purchase_value")

    # A share-count edit changes the position, not one view of its cost: the
    # basis not on screen keeps its per-share price and its total follows the
    # shares, instead of going on describing the count it was entered against.
    if (
        existing is not None
        and "quantity" in payload
        and quantity is not None
        and other_price is not None
        and fallback_total_field not in payload
    ):
        old_quantity = _optional_float(stored_value("quantity"))
        if old_quantity is None or abs(quantity - old_quantity) > 1e-9:
            payload[fallback_total_field] = round(quantity * other_price, 2)

    return payload


def _recompute_position_income_fields(
    conn,
    profile_id,
    ticker,
    broker_dividend_yield=None,
    preserve_existing_income=False,
    previous_quantity=None,
    previous_annual_income=None,
):
    row = conn.execute(
        """SELECT quantity, purchase_value, current_value, div, div_frequency, ex_div_date,
                  div_pay_date, purchase_date,
                  estim_payment_per_year, approx_monthly_income
           FROM all_account_info
           WHERE ticker = ? AND profile_id = ?""",
        (ticker, profile_id),
    ).fetchone()
    if not row:
        return

    quantity = float(row["quantity"] or 0)
    purchase_value = float(row["purchase_value"] or 0)
    current_value = float(row["current_value"] or 0)
    div = float(row["div"] or 0)
    div_frequency = row["div_frequency"] or ""
    imported_annual = float(row["estim_payment_per_year"] or 0)
    imported_monthly = float(row["approx_monthly_income"] or 0)
    payments_per_year = _frequency_to_payments_per_year(div_frequency)

    annual = 0.0
    try:
        previous_quantity = float(previous_quantity or 0)
    except (TypeError, ValueError):
        previous_quantity = 0.0
    try:
        previous_annual_income = float(previous_annual_income or 0)
    except (TypeError, ValueError):
        previous_annual_income = 0.0

    if quantity > 0 and div > 0 and payments_per_year > 0:
        annual = quantity * div * payments_per_year
    elif quantity > 0 and current_value > 0 and broker_dividend_yield:
        annual = current_value * (float(broker_dividend_yield) / 100.0)
    elif (
        quantity > 0
        and previous_quantity > 0
        and previous_annual_income > 0
        and abs(imported_annual - previous_annual_income) < 0.005
    ):
        annual = previous_annual_income * (quantity / previous_quantity)
    elif quantity > 0 and imported_annual > 0:
        annual = imported_annual

    monthly = annual / 12.0 if annual > 0 else 0.0
    if preserve_existing_income and imported_monthly > 0 and annual > 0:
        monthly = imported_monthly
    yoc = (annual / purchase_value) if annual > 0 and purchase_value > 0 else 0.0
    cur_yield = (annual / current_value) if annual > 0 and current_value > 0 else 0.0
    current_month_income = _estimate_current_month_income({
        "quantity": quantity,
        "div": div,
        "div_frequency": div_frequency,
        "ex_div_date": row["ex_div_date"],
        "purchase_date": row["purchase_date"],
    }) if quantity > 0 and payments_per_year > 0 else 0.0
    dividend_paid = (
        _current_dividend_paid(quantity, div)
        if _holding_eligible_for_current_dividend(row["purchase_date"], row["ex_div_date"])
        else 0.0
    )
    if dividend_paid <= 0 and not _holding_eligible_for_current_dividend(row["purchase_date"], row["ex_div_date"]):
        pay_dt = _date_from_value(row["div_pay_date"])
        if pay_dt is not None:
            try:
                conn.execute(
                    "DELETE FROM dividend_payments "
                    "WHERE ticker = ? AND profile_id = ? AND payment_date = ? AND source = ?",
                    (ticker, profile_id, pay_dt.isoformat(), REFRESH_ESTIMATE_DIVIDEND_SOURCE),
                )
            except Exception:
                pass

    conn.execute(
        """UPDATE all_account_info
           SET estim_payment_per_year = ?, approx_monthly_income = ?,
               annual_yield_on_cost = ?, current_annual_yield = ?,
               current_month_income = ?, dividend_paid = ?
           WHERE ticker = ? AND profile_id = ?""",
        (
            round(annual, 2),
            round(monthly, 2),
            round(yoc, 8),
            round(cur_yield, 8),
            round(current_month_income, 2),
            dividend_paid,
            ticker,
            profile_id,
        ),
    )


def _propagate_security_level_fields(conn, ticker, data, source_profile_id, extra_shared=None):
    """Copy security-level metadata from one holding row to every other one.

    update_holding writes a single row: the selected profile, or for an
    aggregate the largest member that _resolve_aggregate_profile picks. That is
    right for quantity and cost basis, which really are per-account, but it left
    security-level metadata inconsistent across rows — and the aggregate read
    then resolved the conflict alphabetically via MAX(). Setting SEPI to monthly
    from a combined view updated one account to 'M', left the others at 'Q', and
    the dashboard kept showing MAX('M','Q') = 'Q', so the edit looked ignored.

    Imports cause the same divergence without any manual edit, since each
    account's sheet carries its own frequency, so the read side is fixed
    separately in _security_level_metadata_by_ticker.

    extra_shared carries fields that are only security-level once the caller has
    established it — a Div/Share that actually changed, with the override dates
    that pin it — rather than on every edit that happens to resubmit them.

    Returns the profile ids updated.
    """
    shared = {f: data[f] for f in _SECURITY_LEVEL_HOLDING_FIELDS if f in data}
    shared.update(extra_shared or {})
    if not shared:
        return []
    if "div_frequency" in shared:
        # Carry the pin — and equally its release — with the value, or the
        # refresh would re-derive a cadence for every account except the one
        # that was edited, and a cleared frequency would stay pinned everywhere
        # else.
        shared["div_frequency_locked"] = (
            1 if str(shared["div_frequency"] or "").strip() else 0
        )

    rows = conn.execute(
        "SELECT profile_id FROM all_account_info WHERE ticker = ? AND profile_id != ?",
        (ticker, source_profile_id),
    ).fetchall()
    targets = [r["profile_id"] if hasattr(r, "keys") else r[0] for r in rows]
    if not targets:
        return []

    assignments = ", ".join(f"{field} = ?" for field in shared)
    values = list(shared.values())
    for pid in targets:
        conn.execute(
            f"UPDATE all_account_info SET {assignments} WHERE ticker = ? AND profile_id = ?",
            values + [ticker, pid],
        )
        # div_frequency is the payments-per-year multiplier behind
        # estim_payment_per_year, so a copied cadence has to rebuild the income
        # fields on that row too or the account keeps quoting quarterly income
        # while displaying a monthly cadence.
        _recompute_position_income_fields(conn, pid, ticker)
    return targets


def _security_level_metadata_by_ticker(conn, profile_ids):
    """Per-ticker security metadata taken from the largest holding of it.

    The aggregate holdings query folds duplicate tickers with MAX(), which for
    these text columns is alphabetical order and carries no meaning: MAX over
    {'M','Q'} is 'Q' and MAX over dates stored 'MM/DD/YY' prefers December of
    any year. Resolve the conflict the same way writes do — the profile holding
    the most shares wins — so the aggregate agrees with the account rows it is
    built from. One query for the whole result set, rather than a correlated
    subquery per column.
    """
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or []) if pid is not None))
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT ticker, div_frequency, ex_div_date, div_pay_date,
                   div, div_manual_until, div_dates_manual_until
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND COALESCE(quantity, 0) > 1e-9
            ORDER BY ticker, quantity DESC""",
        ids,
    ).fetchall()
    metadata = {}
    # Pinned schedules are resolved first, ahead of the largest-position rule
    # below. A hand-typed ex-div/pay pair is a statement about the security
    # itself, so it should still win when a later import adds a bigger position
    # in another account that never carried the pin.
    for row in rows:
        if not _holding_dividend_dates_override_active(row):
            continue
        entry = metadata.setdefault(row["ticker"], {})
        for field in ("ex_div_date", "div_pay_date"):
            if field not in entry and row[field] is not None:
                entry[field] = row[field]
        entry.setdefault("div_dates_manual_until", row["div_dates_manual_until"])
    for row in rows:
        ticker = row["ticker"]
        entry = metadata.setdefault(ticker, {})
        # The aggregate derives Div/Share from cash paid per share, which is an
        # average across accounts and reads low when one of them bought after
        # the ex-date. A hand-typed amount is a statement about the security, so
        # it replaces that average for as long as it is pinned.
        if "div" not in entry and _holding_dividend_override_active(row):
            entry["div"] = row["div"]
            entry["div_manual_until"] = row["div_manual_until"]
        # Rows arrive largest-position-first, so the biggest holder decides.
        # NULL means the field was never recorded for that account and falls
        # through to a smaller one; '' is an explicit "no distributions" chosen
        # on the holdings screen and has to win, or a non-payer would inherit a
        # cadence from whichever account still had a stale one.
        for field in ("div_frequency", "ex_div_date", "div_pay_date"):
            if field not in entry and row[field] is not None:
                entry[field] = row[field]
    return metadata


def _assign_position_category(
    conn,
    profile_id,
    ticker,
    category_name,
    preserve_existing_assignment=False,
):
    """Assign a holdings-file category label, splitting Snowball slash labels."""
    return apply_snowball_assignment(
        conn,
        profile_id,
        ticker,
        category_name,
        preserve_existing_assignment=preserve_existing_assignment,
    )


def _replace_ticker_category(conn, profile_id, ticker, category_id, subcategory_id=None):
    ticker = (ticker or "").strip().upper()
    if not ticker:
        return
    conn.execute(
        "DELETE FROM ticker_categories WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    )
    conn.execute(
        "INSERT INTO ticker_categories (ticker, category_id, subcategory_id, profile_id) VALUES (?, ?, ?, ?)",
        (ticker, category_id, subcategory_id, profile_id),
    )


def _apply_holding_category_payload(conn, profile_id, ticker, data, *, force=False):
    """Apply category / subcategory fields from a holdings payload.

    Returns True when an assignment change was attempted. Missing category fields
    leave the current assignment alone unless ``force`` is set (used when the
    payload always includes the category selectors, e.g. the holdings editor).
    Subcategories must already exist on the Categories screen.
    """
    if not force and (
        "category" not in data
        and "subcategory_id" not in data
        and "subcategory" not in data
    ):
        return False

    cat_name = str(data.get("category") or "").strip()
    if not cat_name:
        conn.execute(
            "DELETE FROM ticker_categories WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )
        return True

    cat_row = conn.execute(
        "SELECT id FROM categories WHERE name = ? AND profile_id = ?",
        (cat_name, profile_id),
    ).fetchone()
    if not cat_row:
        conn.execute(
            "DELETE FROM ticker_categories WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )
        return True

    category_id = int(cat_row["id"])
    subcategory_id = _holding_payload_subcategory_id(
        conn, profile_id, category_id, data
    )
    _replace_ticker_category(conn, profile_id, ticker, category_id, subcategory_id)
    return True


def _import_snowball_categories(parsed, profile_id):
    """Import Snowball categories, sub-categories, and ticker assignments."""
    conn = get_connection()
    categories = parsed.get("categories") or []
    assignments = parsed.get("assignments") or []
    stats = {
        "categories_created": 0,
        "categories_skipped": 0,
        "subcategories_created": 0,
        "subcategories_skipped": 0,
        "assignments_added": 0,
        "assignments_preserved": 0,
    }

    try:
        for definition in categories:
            category_name = str(definition.get("name") or "").strip()
            if not category_name:
                continue
            _, _, cat_stats = ensure_snowball_category(conn, profile_id, category_name, "")
            if cat_stats["category_created"]:
                stats["categories_created"] += 1
            else:
                stats["categories_skipped"] += 1

            for subcategory_name in definition.get("subcategories") or []:
                subcategory_name = str(subcategory_name or "").strip()
                if not subcategory_name:
                    continue
                _, _, sub_stats = ensure_snowball_category(
                    conn, profile_id, category_name, subcategory_name
                )
                if sub_stats["subcategory_created"]:
                    stats["subcategories_created"] += 1
                else:
                    stats["subcategories_skipped"] += 1

        for assignment in assignments:
            ticker = assignment.get("ticker")
            parent = assignment.get("category") or ""
            child = assignment.get("subcategory") or ""
            label = f"{parent} / {child}" if child else parent
            result = apply_snowball_assignment(conn, profile_id, ticker, label)
            if result.get("assignment_added"):
                stats["assignments_added"] += 1
            elif result.get("assignment_preserved"):
                stats["assignments_preserved"] += 1

        _preserve_standalone_owner_import(profile_id, conn)
        conn.commit()
        summary = parsed.get("summary") or {}
        created = stats["categories_created"]
        skipped = stats["categories_skipped"]
        subs_created = stats["subcategories_created"]
        subs_skipped = stats["subcategories_skipped"]
        assigned = stats["assignments_added"]
        msg = (
            f"Imported {created} new Snowball categor"
            f"{'y' if created == 1 else 'ies'}"
            f" and {subs_created} subcategor"
            f"{'y' if subs_created == 1 else 'ies'}"
            f"; skipped {skipped} categor"
            f"{'y' if skipped == 1 else 'ies'}"
            f" and {subs_skipped} subcategor"
            f"{'y' if subs_skipped == 1 else 'ies'} that already exist."
        )
        if assigned:
            msg += (
                f" Assigned {assigned} holding"
                f"{'' if assigned == 1 else 's'} to parent + subcategory."
            )
        if not created and not subs_created:
            existing = summary.get("categories", 0)
            existing_subs = summary.get("subcategories", 0)
            msg = (
                f"No new Snowball categories were imported; all "
                f"{existing} categor{'y' if existing == 1 else 'ies'}"
                f" and {existing_subs} subcategor"
                f"{'y' if existing_subs == 1 else 'ies'} already exist."
            )
            if assigned:
                msg += (
                    f" Assigned {assigned} holding"
                    f"{'' if assigned == 1 else 's'} to parent + subcategory."
                )
        return jsonify({"message": msg, **stats})
    except Exception as e:
        conn.rollback()
        return jsonify({"error": f"Category import failed: {e}"}), 500
    finally:
        conn.close()


def _auto_reconcile_owner():
    """Silently reconcile Owner (profile 1) from sub-profiles after any import.

    Runs for active Owner portfolios with member accounts. Syncs quantities,
    prices, yield, and income fields, and the payout history (ytd_divs,
    total_divs_received, paid_for_itself, current_month_income) wherever the
    member accounts track it.
    """
    conn = get_connection()
    try:
        _reconcile_owner_rollup(conn)
    finally:
        # A reconcile that raised used to leave this connection open, holding
        # whatever it had written so far and keeping the database file locked.
        conn.close()


def _profile_feeds_owner(conn, profile_id):
    """Whether this account's positions are summed into an active Owner rollup."""
    if int(profile_id) == 1 or not _owner_profile_is_active(conn):
        return False
    try:
        row = conn.execute(
            "SELECT include_in_owner FROM profiles WHERE id = ?", (int(profile_id),)
        ).fetchone()
    except sqlite3.OperationalError:
        return False
    return bool(row and (row["include_in_owner"] if isinstance(row, dict) else row[0]))


def _reconcile_owner_after_member_change(conn, profile_id):
    """Carry a change made to a member account outside an import into Owner.

    Owner's rows are a stored copy of its members' positions, refreshed after
    imports and price refreshes. A sale typed in by hand, or a member that was
    cleared, left that copy alone, so Owner went on listing shares no account
    held any more — an open position, with its sales' realized result in the
    footer, for a ticker that appears in none of the member portfolios.
    `conn` must have nothing uncommitted; the reconcile opens its own.
    """
    if not _profile_feeds_owner(conn, profile_id):
        return
    try:
        _auto_reconcile_owner()
    except Exception as problem:
        # The member's own change is already saved. Reporting it as failed
        # would invite a retry that duplicates it; the next import or price
        # refresh reconciles Owner again.
        print(f"Owner rollup refresh after a change to portfolio {profile_id} failed: {problem}")
# ── Startup ────────────────────────────────────────────────────────────────────

@app.before_request
def _ensure_db():
    """Create tables on first request if they don't exist."""
    if not getattr(app, '_db_initialized', False):
        conn = get_connection()
        try:
            ensure_tables_exist(conn)
            # A portfolio saved by an older build can already contain valid
            # specific-lot selections while original_* still describes the
            # pre-selection FIFO queue. Repair it on first use as well as in
            # the normal __main__ startup path (the settings key makes this a
            # one-time replay).
            _repair_specific_lot_basis(conn)
            try:
                _repair_lone_buy_basis_gains(conn)
            except Exception as _lone_buy_problem:
                # A replay that cannot run must not take the first request
                # down with it; the marker stays unset so it is tried again.
                conn.rollback()
                print(f"Lone-buy realized gain replay failed: {_lone_buy_problem}")
        finally:
            conn.close()
        app._db_initialized = True




def _clear_profile_data(conn, pid):
    """Empty a profile's positions and the ledger those positions came from.

    Uses the same table list as the Clear warning so the counts and the
    deletes cannot drift apart.
    """
    for table in _profile_tables_for_scope(conn, "clear"):
        conn.execute(f"DELETE FROM {table} WHERE profile_id = ?", (pid,))
    _set_profile_cash_value(conn, pid, 0, source="profile_cleared")
    # Flag lives on the profiles row, so the DELETE loop cannot reach it.
    # Stale positions_managed=1 makes a later transactions-only import skip
    # rollup, so the ticker never appears.
    _set_profile_positions_managed(pid, False, conn)


def _delete_profile_ticker_records(conn, profile_id, ticker, include_transactions=False):
    """Remove a ticker's active profile-scoped records."""
    for table in [
        "all_account_info",
        "holdings",
        "dividends",
        "income_tracking",
        "ticker_categories",
        "monthly_payout_tickers",
        "weekly_payout_tickers",
    ]:
        conn.execute(
            f"DELETE FROM {table} WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )
    if include_transactions:
        conn.execute(
            "DELETE FROM transactions WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )
        conn.execute(
            "DELETE FROM account_activity WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )


class _TickerRenameConflict(ValueError):
    """Raised when a ticker rename would merge two independently stored records."""


def _table_columns(conn, table):
    """Return a table's columns, or an empty set for optional/legacy tables."""
    try:
        return {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}
    except sqlite3.OperationalError:
        return set()


def _transaction_order_expression(conn, alias=None):
    """Return the stable within-day replay expression for equity transactions.

    Some focused tests and very old databases create a minimal transactions
    table without ``sort_order``. Falling back to id keeps those fixtures and
    pre-migration reads compatible with the historical behavior.
    """
    prefix = f"{alias}." if alias else ""
    if "sort_order" in _table_columns(conn, "transactions"):
        return f"COALESCE({prefix}sort_order, {prefix}id)"
    return f"{prefix}id"


def _transaction_order_by(conn, alias=None, descending=False):
    """SQL terms for chronological transaction replay or its exact reverse."""
    prefix = f"{alias}." if alias else ""
    direction = " DESC" if descending else ""
    return (
        f"{prefix}transaction_date{direction}, "
        f"{_transaction_order_expression(conn, alias)}{direction}, "
        f"{prefix}id{direction}"
    )


def _rename_holding_ticker_records(conn, old_ticker, new_ticker, profile_ids=None):
    """Rename one economic security everywhere it is currently held.

    A fund's symbol is security-level data, so the change follows the holding
    through every portfolio that currently owns it. All writes use the caller's
    transaction; a collision aborts before any row is changed.

    `profile_ids` overrides "every portfolio that holds it" for a caller that
    must also reach portfolios where only history remains (a sold position).
    """
    if profile_ids is None:
        affected_rows = conn.execute(
            "SELECT DISTINCT profile_id FROM all_account_info WHERE ticker = ? ORDER BY profile_id",
            (old_ticker,),
        ).fetchall()
        profile_ids = [int(row[0]) for row in affected_rows]
    if not profile_ids:
        raise _TickerRenameConflict(f"{old_ticker} is not an active holding.")

    available_tables = []
    for table, column in _HOLDING_TICKER_RENAME_TABLES:
        columns = _table_columns(conn, table)
        if not {column, "profile_id"}.issubset(columns):
            continue
        available_tables.append((table, column))
        if table in _HOLDING_TICKER_RENAME_MULTIROW_TABLES:
            continue
        if _ticker_rename_has_profile_conflict(
            conn, table, column, old_ticker, new_ticker, profile_ids
        ):
            label = _HOLDING_TICKER_RENAME_LABELS.get(table, "ticker-linked setting")
            raise _TickerRenameConflict(
                f"Cannot rename {old_ticker} to {new_ticker}: {new_ticker} already has "
                f"a {label} in one of the affected portfolios."
            )

    redirect_columns = _table_columns(conn, "drip_redirects")
    if {"profile_id", "source_ticker", "target_ticker"}.issubset(redirect_columns):
        if _ticker_rename_has_profile_conflict(
            conn, "drip_redirects", "source_ticker", old_ticker, new_ticker, profile_ids
        ):
            raise _TickerRenameConflict(
                f"Cannot rename {old_ticker} to {new_ticker}: {new_ticker} already has "
                "a DRIP redirect in one of the affected portfolios."
            )

    placeholders = ",".join("?" * len(profile_ids))
    params = [new_ticker, old_ticker] + profile_ids
    changed = 0
    for table, column in available_tables:
        cursor = conn.execute(
            f'''UPDATE "{table}" SET "{column}" = ?
                 WHERE "{column}" = ? AND profile_id IN ({placeholders})''',
            params,
        )
        changed += max(0, cursor.rowcount)

    if {"profile_id", "source_ticker", "target_ticker"}.issubset(redirect_columns):
        for column in ("source_ticker", "target_ticker"):
            cursor = conn.execute(
                f'''UPDATE drip_redirects SET {column} = ?
                     WHERE {column} = ? AND profile_id IN ({placeholders})''',
                params,
            )
            changed += max(0, cursor.rowcount)

    # A planned tax-loss replacement can point at the renamed holding even when
    # the plan's primary ticker is a different security.
    tax_loss_columns = _table_columns(conn, "tax_loss_plan")
    if {"profile_id", "replacement"}.issubset(tax_loss_columns):
        cursor = conn.execute(
            f'''UPDATE tax_loss_plan SET replacement = ?
                 WHERE UPPER(COALESCE(replacement, '')) = ?
                   AND profile_id IN ({placeholders})''',
            params,
        )
        changed += max(0, cursor.rowcount)

    _refresh_ticker_dedupe_hashes(conn, new_ticker, profile_ids)
    return {"profile_ids": profile_ids, "records_changed": changed}


def _repair_slash_tickers(conn):
    """Rename stored share-class tickers such as BRK/B to BRKB, BF/B to BF-B.

    Imports used to keep Schwab's slash spelling, and a slash cannot travel in
    the per-ticker URLs, so those positions could not be edited, renamed,
    deleted or researched. Each symbol goes through the same rename as the
    holdings editor, in every portfolio where it still has a row (sold
    positions included, so re-importing the same file matches the history
    rather than duplicating it). A rename that would collide with records
    already stored under the new spelling is skipped and reported instead.

    Returns (renamed [(old, new)], skipped [reason]).
    """
    found = {}
    for table, column in _HOLDING_TICKER_RENAME_TABLES:
        if not {column, "profile_id"}.issubset(_table_columns(conn, table)):
            continue
        for row in conn.execute(
            f'SELECT DISTINCT "{column}", profile_id FROM "{table}" WHERE "{column}" LIKE ?',
            ("%/%",),
        ):
            found.setdefault(row[0], set()).add(int(row[1]))

    renamed, skipped = [], []
    for old_ticker in sorted(found):
        new_ticker = _stored_symbol_for_ticker(old_ticker)
        if not new_ticker or new_ticker == old_ticker:
            continue
        try:
            _rename_holding_ticker_records(
                conn, old_ticker, new_ticker, profile_ids=sorted(found[old_ticker]),
            )
            conn.commit()
            renamed.append((old_ticker, new_ticker))
        except _TickerRenameConflict as exc:
            conn.rollback()
            skipped.append(str(exc))
    return renamed, skipped


def _store_imported_dividend_totals(conn, ticker, profile_id, source):
    """Recount a holding's received and year-to-date dividends after an import.

    Only the totals an import owns change; this month's income and the
    current payment stay with the price refresh, which estimates them. A
    ticker with dividend records but no holding row is left alone.
    """
    existing = conn.execute(
        "SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if not existing:
        return

    total = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM dividend_payments "
        "WHERE ticker = ? AND profile_id = ? "
        "AND LOWER(COALESCE(source, '')) != 'refresh_estimate'",
        (ticker, profile_id),
    ).fetchone()[0]

    ytd = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM dividend_payments "
        "WHERE ticker = ? AND profile_id = ? AND payment_date LIKE ? "
        "AND LOWER(COALESCE(source, '')) != 'refresh_estimate'",
        (ticker, profile_id, f"{datetime.date.today().year}%"),
    ).fetchone()[0]

    conn.execute(
        "UPDATE all_account_info SET total_divs_received = ?, ytd_divs = ?, "
        "paid_for_itself = CASE WHEN purchase_value > 0 THEN ? / purchase_value ELSE 0 END, "
        "dividend_actuals_source = ? "
        "WHERE ticker = ? AND profile_id = ?",
        (total, ytd, total, source, ticker, profile_id),
    )


def _move_schwab_distribution_activity(conn, before_write=None):
    """Move Schwab distributions stored as account activity into dividend history.

    The Schwab importer's dividend list had the reinvested forms of return of
    capital, special dividends and short-term gains but not the cash forms,
    so those payments (STRC's "Return Of Capital", CSWC's quarterly "Special
    Dividend") landed in account activity, which neither dividend history nor
    income totals read. The importer now records them as dividends; this
    moves the rows earlier imports left behind the way a re-import would:
    summed per ticker and day, added to that day's payment when one exists,
    and removed from account activity. A payment whose notes already name the
    action already includes it, so only the activity copy goes. So does the
    activity copy of an action that was already imported as a dividend
    (a "Qualified Dividend" an older importer also stored as activity).

    ``before_write`` runs once, before the first change (the startup caller
    takes a database backup there). Returns {profile_id: {tickers}} moved.
    """
    groups = {}
    for row in conn.execute(
        """SELECT id, profile_id, UPPER(TRIM(ticker)) AS ticker,
                  SUBSTR(activity_date, 1, 10) AS day, amount, raw_type, source_format
             FROM account_activity
            WHERE activity_type = 'DISTRIBUTION'
              AND source_format = 'schwab_transactions'
              AND ticker IS NOT NULL AND TRIM(ticker) != ''
              AND amount IS NOT NULL AND amount != 0
            ORDER BY profile_id, ticker, activity_date, id"""
    ):
        if is_schwab_dividend_action(row["raw_type"]):
            key = (row["profile_id"], row["ticker"], row["day"], row["source_format"])
            groups.setdefault(key, []).append(row)
    if not groups:
        return {}
    if before_write is not None:
        before_write()

    moved = {}
    for (profile_id, ticker, day, source), rows in groups.items():
        kinds = list(dict.fromkeys(str(row["raw_type"]).strip() for row in rows))
        payment = conn.execute(
            "SELECT id, amount, source, notes FROM dividend_payments "
            "WHERE UPPER(ticker) = ? AND profile_id = ? AND SUBSTR(payment_date, 1, 10) = ? "
            "ORDER BY id LIMIT 1",
            (ticker, profile_id, day),
        ).fetchone()
        if payment is None:
            total = round(sum(float(row["amount"]) for row in rows), 2)
            if abs(total) >= 0.005:
                payment_id = conn.execute(
                    "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (ticker, profile_id, day, total, source, "; ".join(kinds)),
                ).lastrowid
            else:
                payment_id = None
        elif str(payment["source"] or "").strip().lower() == "refresh_estimate":
            payment_id = payment["id"]
            conn.execute(
                "UPDATE dividend_payments SET amount = ?, source = ?, notes = ? WHERE id = ?",
                (round(sum(float(row["amount"]) for row in rows), 2), source, "; ".join(kinds), payment_id),
            )
        else:
            payment_id = payment["id"]
            noted = {part.strip().lower() for part in str(payment["notes"] or "").split(";")}
            # Only the actions the importer newly records can be missing from
            # a payment already on file. Any other dividend action was already
            # imported as a dividend, so its activity row is a stale copy an
            # older importer left: that day's payment includes it even when an
            # older import's notes name the security rather than the action.
            extra = sum(
                float(row["amount"]) for row in rows
                if str(row["raw_type"]).strip().lower() in _SCHWAB_NEWLY_DIVIDEND_ACTIONS
                and str(row["raw_type"]).strip().lower() not in noted
            )
            if extra:
                conn.execute(
                    "UPDATE dividend_payments SET amount = ?, notes = ? WHERE id = ?",
                    (
                        round(float(payment["amount"] or 0) + extra, 2),
                        _merge_dividend_import_notes(payment["notes"], "; ".join(kinds)),
                        payment_id,
                    ),
                )
        if payment_id is not None:
            covered = conn.execute(
                "SELECT MIN(start_date), MAX(end_date) FROM account_activity_coverage "
                "WHERE profile_id = ? AND source_format = ? AND start_date <= ? AND end_date >= ?",
                (profile_id, source, day, day),
            ).fetchone()
            _update_dividend_payment_metadata(
                conn,
                payment_id,
                ex_date=_resolve_imported_dividend_ex_date(conn, ticker, profile_id, day),
                coverage_start_date=covered[0] if covered else None,
                coverage_end_date=covered[1] if covered else None,
            )
            _prune_superseded_refresh_estimates(
                conn, ticker, profile_id, day, _ticker_div_frequency(conn, ticker, profile_id),
            )
        conn.executemany(
            "DELETE FROM account_activity WHERE id = ?", [(row["id"],) for row in rows],
        )
        moved.setdefault(profile_id, set()).add(ticker)

    # The same recount an import of these rows would have run.
    for profile_id, tickers in moved.items():
        for ticker in tickers:
            _store_imported_dividend_totals(conn, ticker, profile_id, "schwab_transactions")
    source_ids = _get_owner_source_profile_ids(conn)
    if source_ids and set(moved) & set(source_ids):
        _sync_owner_dividend_actuals_from_sources(conn, source_ids)
    conn.commit()
    return moved


def _profile_reset_counts(conn, pid, scope="reset"):
    """Row counts per table for the given action's scope."""
    counts = {}
    targets = (
        _profile_delete_targets(conn)
        if scope == "delete"
        else [(table, "profile_id = ?") for table in _profile_tables_for_scope(conn, scope)]
    )
    for table, predicate in targets:
        row = conn.execute(
            f'SELECT COUNT(*) AS c FROM "{table}" WHERE {predicate}', (pid,)
        ).fetchone()
        counts[table] = int(row["c"] if isinstance(row, dict) else row[0])
    return counts

_BACKUP_DIR = os.path.join(os.path.dirname(DB_PATH), "backups")


def _database_backup_paths(reverse=False):
    """Return database backup files, including legacy pre-import names."""
    paths = []
    for prefix in (_BACKUP_PREFIX, _LEGACY_BACKUP_PREFIX):
        paths.extend(_glob.glob(os.path.join(_BACKUP_DIR, f"{prefix}*.db")))
    unique_paths = sorted(set(paths), key=lambda path: os.path.getmtime(path), reverse=reverse)
    return unique_paths


def _create_import_backup(profile_id=None):
    """Create a timestamped WAL-safe snapshot of the database before a write.

    Uses SQLite's backup() API so uncheckpointed WAL pages are included, then
    checkpoints the copy so it does not need -wal/-shm sidecars.

    When `profile_id` is given, the backup is tagged with that profile so
    pruning keeps a separate history per profile. Untagged backups (used by
    operations that affect multiple profiles) share their own retention bucket.

    Returns the backup file path, or None if the snapshot failed.
    """
    os.makedirs(_BACKUP_DIR, exist_ok=True)
    from datetime import datetime as _dt
    ts = _dt.now().strftime("%Y%m%d_%H%M%S")
    if profile_id is not None:
        fname = f"{_BACKUP_PREFIX}p{int(profile_id)}_{ts}.db"
    else:
        fname = f"{_BACKUP_PREFIX}{ts}.db"
    backup_path = os.path.join(_BACKUP_DIR, fname)
    try:
        sqlite_backup(DB_PATH, backup_path)
    except Exception:
        return None

    # Group existing backups by profile (None = untagged) and prune each group
    # independently so importing for one account never evicts another account's
    # backups.
    groups = {}
    for bp in _database_backup_paths(reverse=True):
        parsed = _parse_backup_filename(os.path.basename(bp))
        key = parsed[0] if parsed else "unknown"
        groups.setdefault(key, []).append(bp)
    for key, files in groups.items():
        for old in files[_MAX_BACKUPS_PER_PROFILE:]:
            try:
                os.remove(old)
            except OSError:
                pass
            remove_sidecars(old)

    return backup_path


def _parse_portfolio_export_workbook(path, filename=None):
    """Parse the app's combined holdings + transactions workbook for preview/import."""
    xl = pd.ExcelFile(path, engine="openpyxl")
    sheet_names = list(xl.sheet_names)
    xl.close()
    txn_sheet = next((s for s in sheet_names if s.strip().lower() == "transactions"), None)
    activity_sheet = next(
        (s for s in sheet_names if s.strip().lower() == _ACCOUNT_ACTIVITY_SHEET.lower()), None,
    )
    coverage_sheet = next(
        (s for s in sheet_names if s.strip().lower() == _ACTIVITY_COVERAGE_SHEET.lower()), None,
    )
    holding_sheets = []
    transactions = []

    for sheet in sheet_names:
        if sheet in (txn_sheet, activity_sheet, coverage_sheet):
            continue
        try:
            df = pd.read_excel(path, sheet_name=sheet, engine="openpyxl")
        except Exception:
            continue
        if df.empty or df.dropna(how="all").empty:
            continue
        if not _combined_export_has_columns(df, ["Ticker", "Shares"]):
            continue
        ticker_col = next(c for c in df.columns if str(c).strip().lower() == "ticker")
        shares_col = next(c for c in df.columns if str(c).strip().lower() == "shares")
        valid = df[
            df[ticker_col].notna()
            & (df[ticker_col].astype(str).str.strip() != "")
            & (pd.to_numeric(df[shares_col], errors="coerce").fillna(0) > 0)
        ].copy()
        if valid.empty:
            continue
        current_value = 0.0
        if "Current Value" in valid.columns:
            current_value = float(pd.to_numeric(valid["Current Value"], errors="coerce").fillna(0).sum())
        holding_sheets.append({
            "sheet_name": sheet,
            "rows": int(len(valid)),
            "total_value": round(current_value, 2),
            "tickers": [str(t).strip().upper() for t in valid[ticker_col].head(10).tolist()],
        })

    if txn_sheet:
        txdf = pd.read_excel(path, sheet_name=txn_sheet, engine="openpyxl")
        if not txdf.empty and _combined_export_has_columns(txdf, ["Ticker", "Type", "Date"]):
            colmap = {str(c).strip().lower(): c for c in txdf.columns}
            for _, row in txdf.iterrows():
                ticker = _combined_export_clean_text(row.get(colmap["ticker"])).upper()
                txn_type = _combined_export_clean_text(row.get(colmap["type"])).upper() or "BUY"
                if not ticker or txn_type not in {"BUY", "SELL", "DIVIDEND"}:
                    continue
                transaction_date = _combined_export_clean_date(row.get(colmap["date"]))
                if not transaction_date:
                    continue
                if txn_type == "DIVIDEND":
                    amount = _combined_export_clean_float(
                        row.get(colmap.get("dividend amount"))
                        if colmap.get("dividend amount") else None
                    )
                    if amount is None and colmap.get("amount"):
                        amount = _combined_export_clean_float(row.get(colmap.get("amount")))
                    if amount is None and colmap.get("shares"):
                        amount = _combined_export_clean_float(row.get(colmap.get("shares")))
                    if amount is None:
                        continue
                    transactions.append({
                        "id": row.get(colmap.get("transaction id")) if colmap.get("transaction id") else None,
                        "profile": _combined_export_clean_text(
                            row.get(colmap.get("profile")) if colmap.get("profile") else None
                        ),
                        "ticker": ticker,
                        "type": "DIVIDEND",
                        "date": transaction_date,
                        "ex_date": _combined_export_clean_date(
                            row.get(colmap.get("ex date")) if colmap.get("ex date") else None
                        ) or None,
                        "coverage_start_date": _combined_export_clean_date(
                            row.get(colmap.get("coverage start"))
                            if colmap.get("coverage start") else None
                        ) or None,
                        "coverage_end_date": _combined_export_clean_date(
                            row.get(colmap.get("coverage end"))
                            if colmap.get("coverage end") else None
                        ) or None,
                        "sort_order": None,
                        "shares": None,
                        "price_per_share": None,
                        "fees": 0,
                        "realized_gain": None,
                        "dividend_amount": amount,
                        "notes": _combined_export_clean_text(
                            row.get(colmap.get("notes")) if colmap.get("notes") else None
                        ),
                        "created_at": _combined_export_clean_date(row.get(colmap.get("created at"))),
                    })
                    continue
                shares = _combined_export_clean_float(row.get(colmap["shares"]))
                if shares is None or shares <= 0:
                    continue
                transactions.append({
                    "id": row.get(colmap.get("transaction id")) if colmap.get("transaction id") else None,
                    "profile": _combined_export_clean_text(
                        row.get(colmap.get("profile")) if colmap.get("profile") else None
                    ),
                    "ticker": ticker,
                    "type": txn_type,
                    "date": transaction_date,
                    "sort_order": int(_combined_export_clean_float(
                        row.get(colmap.get("same-day order"))
                        if colmap.get("same-day order") else None
                    ) or 0) or None,
                    "shares": abs(shares),
                    "price_per_share": _combined_export_clean_float(row.get(colmap.get("price/share"))),
                    "fees": _combined_export_clean_float(row.get(colmap.get("fees"))) or 0,
                    "realized_gain": _combined_export_clean_float(row.get(colmap.get("realized gain"))),
                    "dividend_amount": None,
                    "notes": _combined_export_clean_text(
                        row.get(colmap.get("notes")) if colmap.get("notes") else None
                    ),
                    "created_at": _combined_export_clean_date(row.get(colmap.get("created at"))),
                })

    account_activity, activity_coverage = _parse_export_account_activity(
        path, activity_sheet, coverage_sheet,
    )

    buys = sum(1 for t in transactions if t["type"] == "BUY")
    sells = sum(1 for t in transactions if t["type"] == "SELL")
    divs = sum(1 for t in transactions if t["type"] == "DIVIDEND")
    return {
        "format_type": "combined_export",
        "source_format": "portfolio_export",
        "filename": filename or os.path.basename(path),
        "portfolios": holding_sheets,
        "transactions": transactions,
        "account_activity": account_activity,
        "activity_coverage": activity_coverage,
        "summary": {
            "portfolios": len(holding_sheets),
            "holdings": sum(s["rows"] for s in holding_sheets),
            "transactions": len(transactions),
            "buys": buys,
            "sells": sells,
            "dividends": divs,
            "account_activity": len(account_activity),
        },
    }


TXN_PARSERS["portfolio_export"] = _parse_portfolio_export_workbook


def _requested_portfolio_export_scope():
    return _portfolio_export_scope(request.form.get("export_scope"))


def _import_portfolio_export_workbook(
    parsed, path, fallback_profile_id, nav_date=None, scope="both",
):
    """Import app-exported holdings sheets and their Transactions sheet together.

    ``scope`` narrows the workbook to one half so the two can be run as separate
    steps: holdings first, transaction history second.
    """
    scope = _portfolio_export_scope(scope)
    want_positions = scope in ("both", "positions")
    want_transactions = scope in ("both", "transactions")
    profile_by_name = {}
    imported_profiles = []
    holding_messages = []
    transaction_profile_fallback = fallback_profile_id
    portfolios = parsed.get("portfolios", [])
    single_portfolio_export = len(portfolios) == 1 and fallback_profile_id is not None

    conn = get_connection()
    try:
        # The sheet names are resolved in every scope: a transactions-only run
        # still needs them to route each row back to its own portfolio.
        for sheet in portfolios:
            sheet_name = sheet["sheet_name"]
            if single_portfolio_export:
                pid = fallback_profile_id
                profile_names = _load_profile_name_map(conn, [pid])
                target_profile_name = profile_names.get(int(pid), sheet_name)
            else:
                pid = _combined_export_profile_id(sheet_name, fallback_profile_id, conn)
                target_profile_name = sheet_name
            profile_by_name[sheet_name.strip().lower()] = pid
            profile_by_name[str(target_profile_name).strip().lower()] = pid
            if single_portfolio_export:
                transaction_profile_fallback = pid
            if not want_positions:
                continue
            df = pd.read_excel(path, sheet_name=sheet_name, engine="openpyxl")
            count, msg = import_from_upload(df, pid)
            imported_profiles.append(pid)
            holding_messages.append({
                "profile_id": pid,
                "profile_name": target_profile_name,
                "source_sheet": sheet_name,
                "rows": count,
                "message": msg,
            })
        conn.commit()
    finally:
        conn.close()

    inserted_buys = 0
    inserted_sells = 0
    dividends_applied = 0
    duplicates_skipped = 0
    transaction_tickers_by_profile = {}
    dividend_tickers_by_profile = {}
    original_basis_updated = 0
    original_basis_skipped = 0
    original_basis_mismatches = []
    account_activity_inserted = 0
    account_activity_duplicates = 0
    missing_sales = []

    conn = get_connection()
    try:
        workbook_txns = parsed.get("transactions", []) if want_transactions else []
        non_div_txns = [txn for txn in workbook_txns if txn.get("type") != "DIVIDEND"]
        div_txns = [txn for txn in workbook_txns if txn.get("type") == "DIVIDEND"]
        # Each account's span comes from its own rows. The workbook's account
        # activity covers every profile in it, so adding all of it to each
        # account let one account's deposits stretch another's coverage back
        # over dates its own history never reached, where Yahoo should still
        # fill in.
        workbook_activity = (
            (parsed.get("account_activity") or []) if want_transactions else []
        )
        import_rows_by_profile = {}
        for txn in [*workbook_txns, *workbook_activity]:
            profile_key = str(txn.get("profile") or "").strip().lower()
            target_profile_id = profile_by_name.get(
                profile_key, transaction_profile_fallback,
            )
            import_rows_by_profile.setdefault(target_profile_id, []).append(txn)
        import_coverage_by_profile = {
            target_profile_id: _distribution_import_coverage(
                {"distribution_coverage": parsed.get("distribution_coverage")},
                transactions=profile_rows,
            )
            for target_profile_id, profile_rows in import_rows_by_profile.items()
        }

        for txn in div_txns:
            profile_key = str(txn.get("profile") or "").strip().lower()
            profile_id = profile_by_name.get(profile_key, transaction_profile_fallback)
            ticker = txn["ticker"]
            date_str = txn.get("date") or None
            amount = txn.get("dividend_amount")
            if not ticker or not date_str or amount is None:
                continue
            notes = txn.get("notes") or "Imported from portfolio export"
            fallback_start, fallback_end = import_coverage_by_profile.get(
                profile_id, (None, None),
            )
            coverage_start = txn.get("coverage_start_date") or fallback_start
            coverage_end = txn.get("coverage_end_date") or fallback_end
            ex_date = _resolve_imported_dividend_ex_date(
                conn, ticker, profile_id, date_str, txn.get("ex_date"),
            )
            div_freq = _ticker_div_frequency(conn, ticker, profile_id)
            existing = conn.execute(
                "SELECT id, source, amount FROM dividend_payments "
                "WHERE ticker = ? AND profile_id = ? AND payment_date = ?",
                (ticker, profile_id, date_str),
            ).fetchone()
            if existing:
                if _should_replace_imported_dividend(
                    existing["source"], existing["amount"], amount,
                ):
                    conn.execute(
                        "UPDATE dividend_payments SET amount = ?, source = ?, notes = ? WHERE id = ?",
                        (round(amount, 2), "portfolio_export", notes, existing["id"]),
                    )
                    dividends_applied += 1
                    dividend_tickers_by_profile.setdefault(profile_id, set()).add(ticker)
                else:
                    duplicates_skipped += 1
                _update_dividend_payment_metadata(
                    conn,
                    existing["id"],
                    ex_date=ex_date,
                    coverage_start_date=coverage_start,
                    coverage_end_date=coverage_end,
                )
                _prune_superseded_refresh_estimates(
                    conn, ticker, profile_id, date_str, div_freq
                )
                continue
            payment_id = conn.execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (ticker, profile_id, date_str, round(amount, 2), "portfolio_export", notes),
            ).lastrowid
            _update_dividend_payment_metadata(
                conn,
                payment_id,
                ex_date=ex_date,
                coverage_start_date=coverage_start,
                coverage_end_date=coverage_end,
            )
            dividends_applied += 1
            dividend_tickers_by_profile.setdefault(profile_id, set()).add(ticker)
            # The projection this payment settles almost never shares its date.
            _prune_superseded_refresh_estimates(conn, ticker, profile_id, date_str, div_freq)

        import_hash_occ = {}
        for txn in non_div_txns:
            profile_key = str(txn.get("profile") or "").strip().lower()
            profile_id = profile_by_name.get(profile_key, transaction_profile_fallback)
            ticker = txn["ticker"]
            txn_type = txn["type"]
            txn_date = txn.get("date") or None
            shares = _normalize_transaction_shares(txn.get("shares"))
            price = txn.get("price_per_share")
            if price is None:
                price = 0
            fees = txn.get("fees") or 0
            realized_gain = txn.get("realized_gain")
            notes = txn.get("notes") or "Imported from portfolio export"
            ident = equity_identity(profile_id, ticker, txn_type, txn_date, shares, price, fees)
            import_hash_occ[ident] = import_hash_occ.get(ident, 0) + 1

            # Same-fill rounding across feeds; see _TXN_PRICE_MATCH_TOLERANCE.
            price_tolerance = _txn_price_match_tolerance(shares)
            existing_count = conn.execute(
                "SELECT COUNT(*) FROM transactions WHERE ticker = ? AND profile_id = ? "
                "AND transaction_type = ? AND transaction_date = ? "
                "AND ABS(shares - ?) < 0.0001 AND ABS(COALESCE(price_per_share, 0) - ?) < ?",
                (ticker, profile_id, txn_type, txn_date, shares, price,
                 price_tolerance),
            ).fetchone()[0]
            import_count = sum(
                1
                for t in non_div_txns
                if t.get("type") == txn_type
                and t.get("ticker") == ticker
                and (t.get("date") or None) == txn_date
                and _normalize_transaction_shares(t.get("shares")) is not None
                and abs(_normalize_transaction_shares(t.get("shares")) - shares) < 0.0001
                and abs((t.get("price_per_share") or 0) - price) < price_tolerance
                and profile_by_name.get(str(t.get("profile") or "").strip().lower(), transaction_profile_fallback) == profile_id
            )
            if existing_count >= import_count:
                duplicates_skipped += 1
                transaction_tickers_by_profile.setdefault(profile_id, set()).add(ticker)
                continue

            new_id = insert_equity_transaction(
                conn,
                ticker,
                profile_id,
                transaction_type=txn_type,
                transaction_date=txn_date,
                sort_order=txn.get("sort_order"),
                shares=shares,
                price_per_share=price,
                fees=fees,
                realized_gain=realized_gain,
                notes=notes,
                dedupe_hash=stored_equity_hash(equity_identity_hash(ident), import_hash_occ[ident]),
            )
            if new_id is None:
                duplicates_skipped += 1
                transaction_tickers_by_profile.setdefault(profile_id, set()).add(ticker)
                continue
            if txn_type == "BUY":
                inserted_buys += 1
            else:
                inserted_sells += 1
            transaction_tickers_by_profile.setdefault(profile_id, set()).add(ticker)

        for profile_id, tickers in transaction_tickers_by_profile.items():
            for ticker in tickers:
                basis_result = _refresh_original_basis_from_transactions(ticker, profile_id, conn)
                if basis_result.get("status") == "updated":
                    original_basis_updated += 1
                elif basis_result.get("status") == "share_mismatch":
                    original_basis_skipped += 1
                    if len(original_basis_mismatches) < 10:
                        original_basis_mismatches.append(basis_result)
                _sync_preserved_position_purchase_date(ticker, profile_id, conn)
                _refresh_drip_tracking_from_transactions(ticker, profile_id, conn)

        current_year = str(datetime.date.today().year)
        for profile_id, tickers in dividend_tickers_by_profile.items():
            for ticker in tickers:
                total = conn.execute(
                    "SELECT COALESCE(SUM(amount), 0) FROM dividend_payments "
                    "WHERE ticker = ? AND profile_id = ?",
                    (ticker, profile_id),
                ).fetchone()[0]
                ytd = conn.execute(
                    "SELECT COALESCE(SUM(amount), 0) FROM dividend_payments "
                    "WHERE ticker = ? AND profile_id = ? AND payment_date LIKE ?",
                    (ticker, profile_id, f"{current_year}%"),
                ).fetchone()[0]
                conn.execute(
                    "UPDATE all_account_info SET total_divs_received = ?, ytd_divs = ?, "
                    "paid_for_itself = CASE WHEN purchase_value > 0 THEN ? / purchase_value ELSE 0 END, "
                    "dividend_actuals_source = ? "
                    "WHERE ticker = ? AND profile_id = ?",
                    (total, ytd, total, "portfolio_export", ticker, profile_id),
                )

        # Deposits, withdrawals and completed periods ride with the ledger, and
        # route to portfolios exactly the way Transactions rows do.
        activity_groups = {}
        for row in (parsed.get("account_activity") or []) if want_transactions else []:
            profile_key = str(row.get("profile") or "").strip().lower()
            profile_id = profile_by_name.get(profile_key, transaction_profile_fallback)
            activity_groups.setdefault((profile_id, row.get("source")), []).append(row)
        for (profile_id, source), rows in activity_groups.items():
            inserted, skipped = _import_account_activity_rows(conn, profile_id, rows, source)
            account_activity_inserted += inserted
            account_activity_duplicates += skipped
        for row in (parsed.get("activity_coverage") or []) if want_transactions else []:
            profile_key = str(row.get("profile") or "").strip().lower()
            conn.execute(
                """INSERT OR IGNORE INTO account_activity_coverage
                   (profile_id, start_date, end_date, source_format) VALUES (?, ?, ?, ?)""",
                (
                    profile_by_name.get(profile_key, transaction_profile_fallback),
                    row["start_date"], row["end_date"], row.get("source"),
                ),
            )

        for pid in dict.fromkeys(imported_profiles):
            _preserve_standalone_owner_import(pid, conn)
        conn.commit()
        for profile_id, tickers in transaction_tickers_by_profile.items():
            missing_sales.extend(_missing_sale_positions(conn, profile_id, tickers))
    finally:
        conn.close()

    # A transactions-only run touches no holdings sheet, so the profiles to
    # rebuild are the ones the transaction rows actually landed in.
    touched_profiles = list(dict.fromkeys([
        *imported_profiles,
        *transaction_tickers_by_profile,
        *dividend_tickers_by_profile,
    ]))
    for pid in touched_profiles:
        populate_holdings(pid)
        populate_dividends(pid)
        populate_income_tracking(pid)
        _snapshot_nav_after_profile_update(pid, nav_date=nav_date)
    if any(pid != 1 for pid in touched_profiles):
        _auto_reconcile_owner()

    # Build a clear, plain-English summary of what happened.
    total_holdings = sum(d["rows"] for d in holding_messages)
    num_portfolios = len(holding_messages)
    total_new_txns = inserted_buys + inserted_sells + dividends_applied
    parts = []
    if want_positions:
        parts.append(
            f"Imported {total_holdings} holding{'s' if total_holdings != 1 else ''} across "
            f"{num_portfolios} portfolio{'s' if num_portfolios != 1 else ''}."
        )
    else:
        parts.append("Transactions only — holdings were left untouched.")
    if total_new_txns:
        parts.append(
            f"Added {inserted_buys} buy{'s' if inserted_buys != 1 else ''}, "
            f"{inserted_sells} sell{'s' if inserted_sells != 1 else ''}, and "
            f"{dividends_applied} dividend{'s' if dividends_applied != 1 else ''}."
        )
    elif not want_transactions:
        skipped = len(parsed.get("transactions", []))
        parts.append(
            f"The Transactions sheet was skipped ({skipped} row{'s' if skipped != 1 else ''}) — "
            "run the same file again as Transactions only to bring it in."
        )
    elif duplicates_skipped:
        parts.append("No new transactions were added — they are already in your records.")
    if duplicates_skipped:
        parts.append(
            f"{duplicates_skipped} transaction"
            f"{'s' if duplicates_skipped != 1 else ''} already in your records "
            f"{'were' if duplicates_skipped != 1 else 'was'} skipped."
        )
    if original_basis_updated:
        parts.append(
            f"Cost basis was refreshed for {original_basis_updated} ticker"
            f"{'s' if original_basis_updated != 1 else ''}."
        )
    if original_basis_skipped:
        shown = [m.get("ticker", "?") for m in original_basis_mismatches]
        more = original_basis_skipped - len(shown)
        ticker_list = ", ".join(shown) + (f", +{more} more" if more > 0 else "")
        parts.append(
            f"Cost basis was left unchanged for {original_basis_skipped} ticker"
            f"{'s' if original_basis_skipped != 1 else ''} because this file's "
            f"transaction history doesn't add up to their current share count"
            f"{'s' if original_basis_skipped != 1 else ''} — usually that means the "
            f"export doesn't go back far enough to cover the full position: {ticker_list}."
        )
    if account_activity_inserted:
        parts.append(
            f"Restored {account_activity_inserted} deposit, withdrawal, and other account "
            f"activity record{'s' if account_activity_inserted != 1 else ''}."
        )
    if missing_sales:
        parts.append(_missing_sale_message(missing_sales))

    _clear_dividend_event_caches()
    return jsonify({
        "message": " ".join(parts),
        "missing_sales": missing_sales,
        "details": holding_messages,
        "inserted_buys": inserted_buys,
        "inserted_sells": inserted_sells,
        "dividends_applied": dividends_applied,
        "duplicates_skipped": duplicates_skipped,
        "account_activity_inserted": account_activity_inserted,
        "account_activity_duplicates_skipped": account_activity_duplicates,
        "original_basis_updated": original_basis_updated,
        "original_basis_skipped": original_basis_skipped,
        "original_basis_mismatches": original_basis_mismatches,
    })


def _apply_import_split_conversions(parsed, raw_conversions):
    """Restate the preview rows the user chose to import in post-split units.

    The preview only warns. ``raw_conversions`` is a JSON list of the warnings
    the user accepted, each naming its row by index into the re-parsed file and
    repeating the row's ticker, date, type, shares, and price. A row that no
    longer matches means the file changed since the preview, and the import
    stops rather than converting the wrong row. Returns the rows converted.
    """
    if not raw_conversions:
        return 0
    try:
        conversions = json.loads(raw_conversions)
    except ValueError:
        raise ValueError("split_conversions must be a JSON list.")
    if not isinstance(conversions, list):
        raise ValueError("split_conversions must be a JSON list.")
    transactions = parsed.get("transactions") or []
    stale = "The file changed since it was previewed. Preview it again before importing."
    converted = set()
    for item in conversions:
        try:
            index = int(item["index"])
            ratio = float(item["split_ratio"])
            shares = float(item["shares"])
            price = float(item["price_per_share"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Each split conversion needs its row index, split ratio, shares, and price.")
        if index in converted:
            continue
        if not 0 <= index < len(transactions) or not ratio > 0:
            raise ValueError(stale)
        txn = transactions[index]
        if (
            txn.get("type") != str(item.get("transaction_type") or "").upper()
            or txn.get("ticker") != str(item.get("ticker") or "").upper()
            or txn.get("date") != item.get("transaction_date")
            or abs(float(txn.get("shares") or 0) - shares) > 1e-6
            or abs(float(txn.get("price_per_share") or 0) - price) > 1e-6
        ):
            raise ValueError(stale)
        txn["shares"] = round(shares * ratio, 10)
        txn["price_per_share"] = price / ratio
        converted.add(index)
    return len(converted)


def _finalize_generic_positions_snapshot(profile_id):
    """Apply the shared broker-position finalizer to a generic upload."""
    conn = get_connection()
    try:
        result = _finalize_positions_snapshot(profile_id, conn)
        conn.commit()
        return result
    finally:
        conn.close()


def _import_positions(parsed, profile_id, nav_date=None, accept_broker_quantity=None):
    """Import holdings from a positions-based file (e.g. Schwab Positions CSV).

    Writes directly to all_account_info — sets quantity, cost basis, price,
    and current value. Existing holdings for the profile are updated; new
    tickers are inserted. Holdings not in the import are removed.

    `accept_broker_quantity` names tickers the user has told us to take at the
    file's share count even where _large_unsold_position_drop_guard would keep
    the existing one. The Import page offers it after the guard has fired.
    """
    from datetime import date as _date
    conn = get_connection()
    _ensure_basis_columns(conn)

    positions = parsed["positions"]
    snapshot_date = _date.today().isoformat()
    try:
        parsed_as_of = _date.fromisoformat(str(parsed.get("as_of") or ""))
        snapshot_date = min(parsed_as_of, _date.today()).isoformat()
    except ValueError:
        pass
    positions_by_ticker = {pos["ticker"]: pos for pos in positions}
    is_snowball_holdings = parsed.get("source_format") == "snowball_holdings"
    preserve_existing_income = is_snowball_holdings
    imported_tickers = set()
    updated = 0
    inserted = 0
    preserved_quantity = []
    accepted_quantity = []
    accept_broker_quantity = {
        str(value or "").strip().upper() for value in (accept_broker_quantity or ())
    }
    category_stats = {
        "categories_created": 0,
        "category_assignments_added": 0,
        "category_assignments_preserved": 0,
    }

    try:
        _set_profile_positions_managed(profile_id, True, conn)

        for pos in positions:
            ticker = pos["ticker"]
            imported_tickers.add(ticker)

            existing = conn.execute(
                """SELECT quantity, price_paid, purchase_value, current_value,
                          import_date, broker_price_paid, broker_purchase_value,
                          original_price_paid, original_purchase_value,
                          description, classification_type, broker_file_position
                   FROM all_account_info WHERE ticker = ? AND profile_id = ?""",
                (ticker, profile_id),
            ).fetchone()
            corrected_pos = _large_unsold_position_drop_guard(
                conn,
                profile_id,
                ticker,
                pos,
                existing,
            )
            held_file_position = None
            if corrected_pos and ticker.upper() in accept_broker_quantity:
                accepted_quantity.append(ticker)
            elif corrected_pos:
                preserved_quantity.append(corrected_pos["_quantity_preserved"])
                # The usual reason is a sale the transactions file has not
                # recorded yet; that import hands the count back to this row.
                held_file_position = json.dumps({
                    "quantity": pos["quantity"],
                    "cost_per_share": pos["cost_per_share"],
                    "purchase_value": pos["purchase_value"],
                    "kept_quantity": corrected_pos["quantity"],
                    "since": _broker_file_drop_since(existing),
                    "as_of": snapshot_date,
                })
                pos = corrected_pos

            if existing:
                # The feed owns broker_*; original_* is carried by what the
                # position changed by rather than left at its first-seen total.
                original_price, original_total = _carried_original_basis(
                    existing[7], existing[8], existing[0],
                    _first_not_none(existing[6], existing[2]),
                    pos["quantity"], pos["cost_per_share"], pos["purchase_value"],
                )
                update_sets = [
                    "quantity = ?",
                    "price_paid = ?",
                    "current_price = ?",
                    "purchase_value = ?",
                    "broker_price_paid = ?",
                    "broker_purchase_value = ?",
                    "original_price_paid = ?",
                    "original_purchase_value = ?",
                    "current_value = ?",
                    "gain_or_loss = ?",
                    "base_quantity = ?",
                    "import_date = ?",
                    "broker_file_position = ?",
                    """description = CASE WHEN description IS NULL OR description = ''
                                       THEN ? ELSE description END""",
                ]
                update_values = [
                    pos["quantity"], pos["cost_per_share"], pos["current_price"],
                    pos["purchase_value"], pos["cost_per_share"], pos["purchase_value"],
                    original_price, original_total,
                    pos["current_value"], pos["gain_or_loss"],
                    pos["quantity"], snapshot_date,
                    held_file_position,
                    pos["description"],
                ]
                optional_fields = [
                    ("classification_type", "classification_type"),
                    ("div", "div"),
                    ("ex_div_date", "ex_div_date"),
                    ("div_pay_date", "div_pay_date"),
                    ("estim_payment_per_year", "estim_payment_per_year"),
                    ("approx_monthly_income", "approx_monthly_income"),
                    ("total_divs_received", "total_divs_received"),
                ]
                for pos_key, db_field in optional_fields:
                    if pos_key in pos and pos[pos_key] is not None:
                        update_sets.append(f"{db_field} = ?")
                        update_values.append(pos[pos_key])
                if preserve_existing_income and "total_divs_received" in pos:
                    update_sets.append("dividend_actuals_source = ?")
                    update_values.append("snapshot")
                if "reinvest_dividends" in pos and pos["reinvest_dividends"] is not None:
                    # The file's Reinvest column is the broker's own setting,
                    # dated by the file, so later payment evidence can still
                    # overrule a stale export (drip_ledger.apply_reinvest_evidence).
                    update_sets.extend(["reinvest = ?", "reinvest_source = ?", "reinvest_as_of = ?"])
                    update_values.extend(["Y" if pos["reinvest_dividends"] else "N", "broker_file", snapshot_date])
                conn.execute(
                    f"""UPDATE all_account_info SET
                        {', '.join(update_sets)}
                    WHERE ticker = ? AND profile_id = ?""",
                    (*update_values, ticker, profile_id),
                )
                updated += 1
            else:
                columns = [
                    "ticker", "profile_id", "quantity", "base_quantity", "price_paid",
                    "current_price", "purchase_value", "original_price_paid",
                    "original_purchase_value", "broker_price_paid", "broker_purchase_value",
                    "current_value", "gain_or_loss",
                    "description", "import_date",
                ]
                values = [
                    ticker, profile_id, pos["quantity"], pos["quantity"],
                    pos["cost_per_share"], pos["current_price"],
                    pos["purchase_value"], pos["cost_per_share"], pos["purchase_value"],
                    pos["cost_per_share"], pos["purchase_value"],
                    pos["current_value"], pos["gain_or_loss"],
                    pos["description"], snapshot_date,
                ]
                optional_insert_fields = [
                    ("classification_type", "classification_type"),
                    ("div", "div"),
                    ("ex_div_date", "ex_div_date"),
                    ("div_pay_date", "div_pay_date"),
                    ("estim_payment_per_year", "estim_payment_per_year"),
                    ("approx_monthly_income", "approx_monthly_income"),
                    ("total_divs_received", "total_divs_received"),
                ]
                for pos_key, db_field in optional_insert_fields:
                    if pos_key in pos and pos[pos_key] is not None:
                        columns.append(db_field)
                        values.append(pos[pos_key])
                if preserve_existing_income and "total_divs_received" in pos:
                    columns.append("dividend_actuals_source")
                    values.append("snapshot")
                if "reinvest_dividends" in pos and pos["reinvest_dividends"] is not None:
                    columns.extend(["reinvest", "reinvest_source", "reinvest_as_of"])
                    values.extend(["Y" if pos["reinvest_dividends"] else "N", "broker_file", snapshot_date])
                conn.execute(
                    f"""INSERT INTO all_account_info
                        ({', '.join(columns)})
                    VALUES ({', '.join(['?'] * len(columns))})""",
                    values,
                )
                inserted += 1

            if pos.get("category"):
                category_result = _assign_position_category(
                    conn,
                    profile_id,
                    ticker,
                    pos.get("category"),
                    preserve_existing_assignment=is_snowball_holdings,
                )
                category_stats["categories_created"] += int(category_result["category_created"])
                category_stats["category_assignments_added"] += int(category_result["assignment_added"])
                category_stats["category_assignments_preserved"] += int(category_result["assignment_preserved"])

        # Remove holdings no longer present in the imported positions file.
        removed = 0
        stale_rows = conn.execute(
            "SELECT DISTINCT ticker FROM all_account_info WHERE profile_id = ?",
            (profile_id,),
        ).fetchall()
        for row in stale_rows:
            if row["ticker"] not in imported_tickers:
                _delete_profile_ticker_records(conn, profile_id, row["ticker"])
                removed += 1

        # All broker formats (including multi-account variants, which route
        # through this function) share this allocation-aware reconciliation.
        # It also repairs a self-consistent but wrong FIFO original basis when
        # a positions snapshot is re-imported after specific lots were chosen.
        basis_reconciliation = _finalize_positions_snapshot(
            profile_id,
            conn,
            imported_tickers,
        )

        touched_tickers = set(imported_tickers)
        touched_tickers.update(
            row["ticker"] if isinstance(row, dict) else row[0]
            for row in stale_rows
            if (row["ticker"] if isinstance(row, dict) else row[0]) not in imported_tickers
        )
        for ticker in touched_tickers:
            broker_yield = None
            if ticker in positions_by_ticker:
                broker_yield = positions_by_ticker[ticker].get("dividend_yield")
            _recompute_position_income_fields(
                conn,
                profile_id,
                ticker,
                broker_yield,
                preserve_existing_income=preserve_existing_income,
            )
            # Prefer authoritative DRIP buys when transaction history exists,
            # while preserving imported/manual values for positions-only files.
            _refresh_drip_tracking_from_transactions(ticker, profile_id, conn)

        summary = parsed.get("summary") or {}
        if "cash" in summary:
            _set_profile_cash_value(
                conn,
                profile_id,
                summary.get("cash") or 0,
                source=parsed.get("source_format") or "positions_import",
            )

        _preserve_standalone_owner_import(profile_id, conn)
        conn.commit()

        # Run normalize passes
        populate_holdings(profile_id)
        populate_dividends(profile_id)
        populate_income_tracking(profile_id)

        msg = f"Imported {updated + inserted} positions ({updated} updated, {inserted} new)."
        if removed:
            msg += f" Removed {removed} stale holdings."
        if preserved_quantity:
            kept = ", ".join(item["ticker"] for item in preserved_quantity[:5])
            more = len(preserved_quantity) - 5
            msg += (
                f" Preserved existing quantity for {len(preserved_quantity)} holding"
                f"{'' if len(preserved_quantity) == 1 else 's'} with an unexplained large "
                f"drop in the import: {kept}{f', +{more} more' if more > 0 else ''}."
                " If you sold those shares, import this account's transactions next and"
                " the broker's count will be used once the sale is recorded."
            )
        if accepted_quantity:
            msg += (
                f" Used the broker's share count for {', '.join(accepted_quantity)}"
                " as requested."
            )
        if is_snowball_holdings:
            created = category_stats["categories_created"]
            assigned = category_stats["category_assignments_added"]
            preserved = category_stats["category_assignments_preserved"]
            msg += (
                f" Added {created} missing Snowball categor{'y' if created == 1 else 'ies'}"
                f" and assigned {assigned} uncategorized holding{'s' if assigned != 1 else ''}."
            )
            if preserved:
                msg += (
                    f" Preserved {preserved} existing category assignment"
                    f"{'s' if preserved != 1 else ''}."
                )
        # Owner's rows are a stored copy of its members' positions. Without
        # this, a member's new broker count (a sale, or "Use broker count")
        # left Owner on the old shares until some later import or refresh,
        # and the NAV snapshot below recorded Owner from that stale copy.
        _reconcile_owner_after_member_change(conn, profile_id)
        _snapshot_nav_after_profile_update(profile_id, nav_date=nav_date)
        return jsonify({
            "message": msg,
            "updated": updated,
            "inserted": inserted,
            "removed": removed,
            "preserved_quantity": preserved_quantity,
            "accepted_quantity": accepted_quantity,
            "basis_reconciliation": basis_reconciliation,
            **category_stats,
        })

    except Exception as e:
        conn.rollback()
        return jsonify({"error": f"Import failed: {e}"}), 500
    finally:
        conn.close()


def _record_positions_nav_only(parsed, profile_id, nav_date):
    """Record NAV from a positions file without changing current holdings."""
    if not nav_date:
        raise ValueError("NAV snapshot date is required for NAV-only imports.")
    positions_value = sum(
        float(pos.get("current_value") or 0)
        for pos in parsed.get("positions", [])
    )
    cash_value = float((parsed.get("summary") or {}).get("cash") or 0)
    total_value = round(positions_value + cash_value, 2)
    if total_value <= 0:
        raise ValueError("No positive position value found to record.")
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO portfolio_nav (profile_id, nav_date, total_value, source)
               VALUES (?, ?, ?, 'snapshot')
               ON CONFLICT(profile_id, nav_date) DO UPDATE SET
                   total_value = excluded.total_value, source = 'snapshot'""",
            (profile_id, nav_date, total_value),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({
        "message": f"Recorded NAV snapshot for {nav_date}: ${total_value:,.2f}",
        "profile_id": profile_id,
        "nav_date": nav_date,
        "value": total_value,
        "nav_only": True,
    })


def _txn_price_match_tolerance(shares):
    """Widest price gap between two feeds' copies of one fill of ``shares``."""
    share_count = abs(_num_or_zero(shares))
    if share_count <= 0:
        return _TXN_PRICE_MATCH_TOLERANCE
    return max(_TXN_PRICE_MATCH_TOLERANCE, _TXN_CASH_ROUNDING / share_count)


def _is_drip_transaction_notes(notes):
    text = str(notes or "").strip().casefold()
    return "[drip]" in text or "reinvest" in text


def _layered_drip_price_matches(existing_price, incoming_price, shares=None):
    existing = _num_or_zero(existing_price)
    incoming = _num_or_zero(incoming_price)
    difference = abs(existing - incoming)
    relative = _LAYERED_DRIP_PRICE_MATCH_REL_TOLERANCE
    share_count = abs(_num_or_zero(shares))
    if share_count > 0:
        relative = max(
            relative,
            min(
                _LAYERED_DRIP_SHARE_ROUNDING / share_count,
                _LAYERED_DRIP_PRICE_MATCH_MAX_REL_TOLERANCE,
            ),
        )
    tolerance = max(
        _TXN_PRICE_MATCH_TOLERANCE,
        max(abs(existing), abs(incoming)) * relative,
    )
    return difference <= tolerance


def _layered_drip_same_reinvestment(candidate, txn):
    """True when a parsed row could be the reinvestment ``txn`` describes."""
    return (
        candidate.get("type") == txn["type"]
        and candidate.get("ticker") == txn["ticker"]
        and candidate.get("shares") is not None
        and abs(candidate["shares"] - txn["shares"]) < 0.0001
        and _is_drip_transaction_notes(candidate.get("notes"))
        and _layered_drip_price_matches(
            candidate.get("price_per_share"), txn.get("price_per_share"), txn["shares"]
        )
    )


def _layered_drip_date_shifted_duplicate(conn, profile_id, txn, batch, before_id, claimed_ids):
    """Return the id of a stored reinvestment that is ``txn`` on a nearby date.

    One feed stamps a reinvestment with its trade date and another with the
    run date a day or two later, so an exact-date match misses it. Only rows
    stored before this import began are candidates, each can absorb one
    incoming row, and a stored row is left alone when the file reports a
    reinvestment of its own on that date: it is that row's twin, not this one's.
    """
    try:
        d = datetime.date.fromisoformat(str(txn["date"])[:10])
    except (TypeError, ValueError):
        return None
    window = datetime.timedelta(days=_LAYERED_DIV_WINDOW_DAYS)
    rows = conn.execute(
        "SELECT id, transaction_date, price_per_share, notes FROM transactions "
        "WHERE ticker = ? AND profile_id = ? AND transaction_type = ? "
        "AND id <= ? AND transaction_date BETWEEN ? AND ? AND transaction_date != ? "
        "AND ABS(shares - ?) < 0.0001 "
        "ORDER BY ABS(julianday(transaction_date) - julianday(?)), id",
        (
            txn["ticker"], profile_id, txn["type"], before_id,
            (d - window).isoformat(), (d + window).isoformat(), d.isoformat(),
            txn["shares"], d.isoformat(),
        ),
    ).fetchall()
    for row in rows:
        if row["id"] in claimed_ids:
            continue
        if not _is_drip_transaction_notes(row["notes"]):
            continue
        if not _layered_drip_price_matches(
            row["price_per_share"], txn.get("price_per_share"), txn["shares"]
        ):
            continue
        if any(
            candidate.get("date") == row["transaction_date"]
            and _layered_drip_same_reinvestment(candidate, txn)
            for candidate in batch
        ):
            continue
        return row["id"]
    return None


def _distribution_window_days(frequency):
    """Days either side of a pay date that still count as the same distribution."""
    key = str(frequency or "").strip().upper()
    return _DISTRIBUTION_WINDOW_DAYS.get(key, _DEFAULT_DISTRIBUTION_WINDOW_DAYS)


def _find_distribution_period_rows(conn, ticker, profile_id, pay_date, frequency):
    """Return existing dividend_payments rows for the same distribution period.

    The (ticker, profile_id, payment_date) unique key only catches an exact date
    collision. One distribution reaches us on several dates — the projected pay
    date moves as the fund declares it, and the broker settles it on a different
    day again — so period matching is what actually identifies a duplicate.
    """
    try:
        d = datetime.date.fromisoformat(str(pay_date))
    except (TypeError, ValueError):
        return []
    window = datetime.timedelta(days=_distribution_window_days(frequency))
    rows = conn.execute(
        "SELECT id, payment_date, amount, source, notes FROM dividend_payments "
        "WHERE ticker = ? AND profile_id = ? AND payment_date BETWEEN ? AND ? "
        "ORDER BY payment_date",
        (ticker, profile_id, (d - window).isoformat(), (d + window).isoformat()),
    ).fetchall()
    return [dict(r) for r in rows]


def _is_refresh_estimate_row(row):
    return str(row.get("source") or "").strip().lower() == REFRESH_ESTIMATE_DIVIDEND_SOURCE


def _should_replace_imported_dividend(existing_source, existing_amount, new_amount):
    """Replace a stored payment when this import is more complete.

    Refresh estimates always yield to a broker feed. A broker row yields to a
    later same-day import whose aggregated amount is larger: Fidelity splits
    one ETF distribution across DIVIDEND RECEIVED, cap-gain, and return-of-
    capital lines, so an earlier import that only kept the ordinary dividend
    must not block the rest.
    """
    if str(existing_source or "").strip().lower() == "refresh_estimate":
        return True
    try:
        stored = float(existing_amount or 0)
        incoming = float(new_amount or 0)
    except (TypeError, ValueError):
        return False
    return incoming > stored + 0.009


def _imported_dividend_is_additional(existing_notes, existing_amount, incoming_notes, incoming_amount):
    """True when a smaller same-day import is another account, not a duplicate.

    Two Fidelity accounts can pay the same ticker on the same date into one
    portfolio. The unique (ticker, profile, date) row would otherwise keep
    only the first account — and skip the second because it is smaller.
    """
    try:
        stored = float(existing_amount or 0)
        incoming = float(incoming_amount or 0)
    except (TypeError, ValueError):
        return False
    if incoming <= 0.009 or abs(incoming - stored) <= 0.009 or incoming > stored + 0.009:
        return False
    existing_accounts = _accounts_from_dividend_notes(existing_notes)
    incoming_accounts = _accounts_from_dividend_notes(incoming_notes)
    return bool(incoming_accounts and not incoming_accounts.issubset(existing_accounts))


def _merge_dividend_import_notes(*parts):
    merged = []
    for part in parts:
        text = str(part or "").strip()
        if text and text not in merged:
            merged.append(text)
    return "; ".join(merged)


def _distribution_import_coverage(parsed, transactions=None):
    """Return the conservative date span represented by one activity import."""
    explicit = (parsed or {}).get("distribution_coverage") or {}
    explicit_start = str(explicit.get("start_date") or "")[:10]
    explicit_end = str(explicit.get("end_date") or "")[:10]
    if _portfolio_event_date(explicit_start) and _portfolio_event_date(explicit_end):
        return tuple(sorted((explicit_start, explicit_end)))

    rows = list(transactions if transactions is not None else (parsed or {}).get("transactions") or [])
    rows.extend((parsed or {}).get("account_activity") or [])
    dates = sorted({
        date.isoformat()
        for row in rows
        if (date := _portfolio_event_date(row.get("date"))) is not None
    })
    return (dates[0], dates[-1]) if dates else (None, None)


def _update_dividend_payment_metadata(
    conn,
    payment_id,
    *,
    ex_date=None,
    coverage_start_date=None,
    coverage_end_date=None,
    replace_coverage=False,
):
    """Merge optional timing/completeness metadata into one payment row."""
    columns = _table_columns(conn, "dividend_payments")
    available = {
        name for name in ("ex_date", "coverage_start_date", "coverage_end_date")
        if name in columns
    }
    if not available:
        return
    selected = ", ".join(sorted(available))
    existing = conn.execute(
        f"SELECT {selected} FROM dividend_payments WHERE id = ?",
        (payment_id,),
    ).fetchone()
    if not existing:
        return
    existing = dict(existing)
    updates = {}
    parsed_ex_date = _portfolio_event_date(ex_date)
    if parsed_ex_date is not None and "ex_date" in available:
        updates["ex_date"] = parsed_ex_date.isoformat()

    incoming_start = _portfolio_event_date(coverage_start_date)
    incoming_end = _portfolio_event_date(coverage_end_date)
    if incoming_start and incoming_end and incoming_end < incoming_start:
        incoming_start, incoming_end = incoming_end, incoming_start
    if "coverage_start_date" in available and "coverage_end_date" in available:
        old_start = _portfolio_event_date(existing.get("coverage_start_date"))
        old_end = _portfolio_event_date(existing.get("coverage_end_date"))
        if replace_coverage:
            merged_start, merged_end = incoming_start, incoming_end
        else:
            merged_start = min(
                (date for date in (old_start, incoming_start) if date is not None),
                default=None,
            )
            merged_end = max(
                (date for date in (old_end, incoming_end) if date is not None),
                default=None,
            )
        if merged_start is not None and merged_end is not None:
            updates["coverage_start_date"] = merged_start.isoformat()
            updates["coverage_end_date"] = merged_end.isoformat()
    if not updates:
        return
    conn.execute(
        "UPDATE dividend_payments SET "
        + ", ".join(f"{column} = ?" for column in updates)
        + " WHERE id = ?",
        [*updates.values(), payment_id],
    )


def _resolve_imported_dividend_ex_date(conn, ticker, profile_id, payment_date, explicit=None):
    """Use an imported ex-date, then an exact saved schedule match."""
    parsed = _portfolio_event_date(explicit)
    if parsed is not None:
        return parsed.isoformat()
    try:
        row = conn.execute(
            "SELECT ex_div_date FROM dividend_schedule_history "
            "WHERE UPPER(ticker) = UPPER(?) AND profile_id = ? AND pay_date = ? "
            "ORDER BY ex_div_date DESC LIMIT 1",
            (ticker, profile_id, payment_date),
        ).fetchone()
        if row and _portfolio_event_date(row[0]):
            return _portfolio_event_date(row[0]).isoformat()
    except sqlite3.OperationalError:
        pass
    try:
        row = conn.execute(
            "SELECT ex_div_date FROM all_account_info "
            "WHERE UPPER(ticker) = UPPER(?) AND profile_id = ? AND div_pay_date = ? "
            "AND ex_div_date IS NOT NULL LIMIT 1",
            (ticker, profile_id, payment_date),
        ).fetchone()
        if row and _portfolio_event_date(row[0]):
            return _portfolio_event_date(row[0]).isoformat()
    except sqlite3.OperationalError:
        pass
    return None


def _prune_superseded_refresh_estimates(conn, ticker, profile_id, pay_date, frequency):
    """Drop projected payments that a real payment now covers.

    Broker feeds land days after Refresh Prices & Divs has already projected the
    distribution, and almost never on the projected date, so the exact-date
    replacement the importers do leaves the projection behind as a second
    payment. Returns the number of rows removed.
    """
    removed = 0
    for row in _find_distribution_period_rows(conn, ticker, profile_id, pay_date, frequency):
        if not _is_refresh_estimate_row(row):
            continue
        conn.execute("DELETE FROM dividend_payments WHERE id = ?", (row["id"],))
        removed += 1
    return removed


def _ticker_div_frequency(conn, ticker, profile_id):
    """Payout frequency for a holding, used to size the distribution window."""
    row = conn.execute(
        "SELECT div_frequency FROM all_account_info "
        "WHERE ticker = ? AND profile_id = ? AND div_frequency IS NOT NULL LIMIT 1",
        (ticker, profile_id),
    ).fetchone()
    if not row:
        return None
    return row["div_frequency"] if isinstance(row, dict) else row[0]


def _layered_dividend_duplicate(
    conn, ticker, profile_id, date_str, amount, incoming_source=None,
):
    """Return True if a near-duplicate dividend already exists for this ticker.

    Matches a payment within a few days of ``date_str`` whose amount is the
    same (within ~1%). Used only when layering a second feed on top of broker
    positions, so the same payment reported with a different date by each feed
    is not recorded twice. The caller has already ruled out an exact-date row.
    """
    try:
        d = datetime.date.fromisoformat(date_str)
    except (TypeError, ValueError):
        return False
    lo = (d - datetime.timedelta(days=_LAYERED_DIV_WINDOW_DAYS)).isoformat()
    hi = (d + datetime.timedelta(days=_LAYERED_DIV_WINDOW_DAYS)).isoformat()
    # Refresh estimates are projections, not a second actual-payment feed. If
    # one is near the broker's payment date, the actual row must be inserted
    # first and the estimate pruned afterward. Treating the estimate as the
    # layered duplicate would skip the actual and then delete the estimate,
    # leaving no payment at all.
    source_clause = (
        " AND LOWER(COALESCE(source, '')) != 'refresh_estimate'"
    )
    params = [ticker, profile_id, lo, hi]
    if incoming_source:
        # Near-date matching exists for layering two different feeds. Rows
        # from this same feed can be legitimate repeated distributions (and
        # include rows inserted earlier in the current import), so only exact
        # ticker/date matching may deduplicate them.
        source_clause += " AND LOWER(COALESCE(source, '')) != ?"
        params.append(str(incoming_source).strip().lower())
    rows = conn.execute(
        "SELECT amount FROM dividend_payments WHERE ticker = ? AND profile_id = ? "
        f"AND payment_date BETWEEN ? AND ?{source_clause}",
        params,
    ).fetchall()
    target = float(amount or 0)
    tol = max(0.01, abs(target) * 0.01)
    for r in rows:
        existing = r["amount"] if isinstance(r, dict) else r[0]
        if existing is None:
            continue
        if abs(float(existing) - target) <= tol:
            return True
    return False


def _roll_forward_interactive_brokers_snapshot(conn, profile_id):
    """Apply IB trades after the latest imported position snapshot.

    An IB Activity Statement is often month-end while Transaction History is
    exported through today. The snapshot is the authoritative opening balance;
    only later stock trades should change it. Advancing each touched row's
    import_date makes this replay idempotent on subsequent imports.
    """
    holding_rows = conn.execute(
        """SELECT ticker, quantity, base_quantity, price_paid, purchase_value,
                  original_price_paid, original_purchase_value,
                  broker_price_paid, broker_purchase_value, purchase_date,
                  import_date, current_price
           FROM all_account_info
           WHERE profile_id = ?""",
        (profile_id,),
    ).fetchall()
    if not holding_rows:
        return {"positions_updated": 0, "positions_created": 0, "trades_applied": 0}

    states = {}
    snapshot_dates = []
    for raw in holding_rows:
        row = dict(raw)
        ticker = str(row.get("ticker") or "").strip().upper()
        cutoff = _portfolio_event_date(row.get("import_date"))
        if cutoff is not None:
            snapshot_dates.append(cutoff)
        quantity = _num_or_zero(row.get("quantity"))
        basis = _first_not_none(
            row.get("original_purchase_value"),
            row.get("purchase_value"),
            row.get("broker_purchase_value"),
        )
        if basis is None:
            basis = quantity * _num_or_zero(row.get("price_paid"))
        states[ticker] = {
            **row,
            "ticker": ticker,
            "quantity": quantity,
            "basis": max(0.0, _num_or_zero(basis)),
            "cutoff": cutoff,
            "latest": cutoff,
            "created": False,
            "changed": False,
        }

    if not snapshot_dates:
        return {"positions_updated": 0, "positions_created": 0, "trades_applied": 0}
    profile_cutoff = max(snapshot_dates)
    query_cutoff = min(snapshot_dates)
    transaction_rows = conn.execute(
        f"""SELECT ticker, transaction_type, transaction_date, shares,
                  price_per_share, fees
           FROM transactions
           WHERE profile_id = ?
             AND UPPER(COALESCE(transaction_type, '')) IN ('BUY', 'SELL')
             AND date(transaction_date) > date(?)
           ORDER BY date(transaction_date), {_transaction_order_expression(conn)}, id""",
        (profile_id, query_cutoff.isoformat()),
    ).fetchall()

    trades_applied = 0
    for raw in transaction_rows:
        txn = dict(raw)
        ticker = str(txn.get("ticker") or "").strip().upper()
        txn_date = _portfolio_event_date(txn.get("transaction_date"))
        if not ticker or txn_date is None:
            continue
        state = states.get(ticker)
        if state is None:
            if str(txn.get("transaction_type") or "").upper() != "BUY":
                continue
            state = {
                "ticker": ticker,
                "quantity": 0.0,
                "basis": 0.0,
                "purchase_date": None,
                "current_price": None,
                "cutoff": profile_cutoff,
                "latest": profile_cutoff,
                "created": True,
                "changed": False,
            }
            states[ticker] = state
        cutoff = state.get("cutoff") or profile_cutoff
        if txn_date <= cutoff:
            continue

        shares = abs(_num_or_zero(txn.get("shares")))
        price = max(0.0, _num_or_zero(txn.get("price_per_share")))
        fees = max(0.0, _num_or_zero(txn.get("fees")))
        if shares <= 0:
            continue
        quantity = state["quantity"]
        basis = state["basis"]
        if str(txn.get("transaction_type") or "").upper() == "BUY":
            if quantity <= 1e-9:
                state["purchase_date"] = txn_date.isoformat()
            quantity += shares
            basis += shares * price + fees
        else:
            sold = min(shares, max(0.0, quantity))
            if sold <= 0:
                continue
            average_cost = basis / quantity if quantity > 0 else 0.0
            quantity = max(0.0, quantity - sold)
            basis = max(0.0, basis - sold * average_cost)
            if quantity <= 1e-9:
                quantity = 0.0
                basis = 0.0
                state["purchase_date"] = None
        state["quantity"] = quantity
        state["basis"] = basis
        state["latest"] = max(state.get("latest") or txn_date, txn_date)
        state["current_price"] = state.get("current_price") or price
        state["changed"] = True
        trades_applied += 1

    positions_updated = 0
    positions_created = 0
    for state in states.values():
        if not state.get("changed"):
            continue
        quantity = state["quantity"]
        basis = round(state["basis"], 2)
        average_cost = basis / quantity if quantity > 0 else 0.0
        current_price = _num_or_zero(state.get("current_price"))
        current_value = round(quantity * current_price, 2)
        gain = round(current_value - basis, 2)
        gain_pct = gain / basis if basis > 0 else 0.0
        latest = state["latest"].isoformat()
        if state.get("created"):
            conn.execute(
                """INSERT INTO all_account_info
                   (ticker, profile_id, description, quantity, base_quantity,
                    price_paid, purchase_value, original_price_paid,
                    original_purchase_value, broker_price_paid,
                    broker_purchase_value, purchase_date, import_date,
                    current_price, current_value, gain_or_loss,
                    gain_or_loss_percentage, percent_change)
                   VALUES (?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    state["ticker"], profile_id, quantity, quantity,
                    average_cost, basis, average_cost, basis,
                    average_cost, basis, state.get("purchase_date"), latest,
                    current_price, current_value, gain, gain_pct, gain_pct,
                ),
            )
            positions_created += 1
        else:
            conn.execute(
                """UPDATE all_account_info
                   SET quantity = ?, base_quantity = ?, price_paid = ?,
                       purchase_value = ?, original_price_paid = ?,
                       original_purchase_value = ?, broker_price_paid = ?,
                       broker_purchase_value = ?, purchase_date = ?,
                       import_date = ?, current_value = ?, gain_or_loss = ?,
                       gain_or_loss_percentage = ?, percent_change = ?
                   WHERE ticker = ? AND profile_id = ?""",
                (
                    quantity, quantity, average_cost, basis, average_cost,
                    basis, average_cost, basis, state.get("purchase_date"),
                    latest, current_value, gain, gain_pct, gain_pct,
                    state["ticker"], profile_id,
                ),
            )
            positions_updated += 1

    return {
        "positions_updated": positions_updated,
        "positions_created": positions_created,
        "trades_applied": trades_applied,
    }


def _account_activity_values(profile_id, row):
    """Normalize one parsed account activity row into its stored columns."""
    amount = _account_activity_number(row.get("amount"), 2)
    base_amount = _account_activity_number(row.get("base_amount"), 2)
    currency = str(row.get("currency") or "USD").strip().upper()
    if base_amount is None and currency == "USD":
        base_amount = amount
    return {
        "profile_id": int(profile_id),
        "date": str(row.get("date") or "").strip(),
        "activity_type": str(row.get("activity_type") or "OTHER").strip().upper(),
        "direction": str(row.get("direction") or "UNKNOWN").strip().upper(),
        "performance_treatment": str(
            row.get("performance_treatment") or "REVIEW"
        ).strip().upper(),
        "amount": amount,
        "base_amount": base_amount,
        "currency": currency,
        "ticker": str(row.get("ticker") or "").strip().upper() or None,
        "quantity": _account_activity_number(row.get("quantity")),
        "price_per_share": _account_activity_number(row.get("price_per_share")),
        "fees": abs(_account_activity_number(row.get("fees"), 2) or 0.0),
        "raw_type": str(row.get("raw_type") or "").strip(),
        "description": str(row.get("description") or "").strip(),
    }


def _account_activity_identity_json(values):
    return json.dumps(
        {key: values[key] for key in _ACCOUNT_ACTIVITY_IDENTITY_KEYS},
        sort_keys=True,
        separators=(",", ":"),
    )


def _account_activity_dedupe_hash(identity_json, occurrence):
    return hashlib.sha256(
        f"account_activity:v1:{identity_json}:{occurrence}".encode("utf-8")
    ).hexdigest()


def _import_account_activity_rows(conn, profile_id, rows, source_format):
    """Insert optional account-level broker activity without affecting trades.

    The occurrence suffix preserves legitimate repeated identical rows within a
    file while making a later import of that same file idempotent.
    """
    inserted = 0
    duplicates = 0
    occurrences = {}
    source = str(source_format or "").strip()
    for raw_row in rows or []:
        values = _account_activity_values(profile_id, raw_row)
        if not values["date"]:
            continue
        identity_json = _account_activity_identity_json(values)
        occurrences[identity_json] = occurrences.get(identity_json, 0) + 1
        dedupe_hash = _account_activity_dedupe_hash(identity_json, occurrences[identity_json])
        cursor = _insert_account_activity(conn, values, source, dedupe_hash)
        if cursor.rowcount:
            inserted += 1
            continue
        duplicates += 1
        # Re-reading the very same broker row (same wording) refreshes its
        # classification, so rows imported before a classifier fix pick it
        # up. A different row that merely shares date and amount is left alone.
        conn.execute(
            """UPDATE account_activity
               SET activity_type = ?, direction = ?, performance_treatment = ?,
                   base_amount = ?, price_per_share = ?, fees = ?
               WHERE profile_id = ? AND dedupe_hash = ?
                 AND raw_type = ? AND description = ?""",
            (
                values["activity_type"], values["direction"],
                values["performance_treatment"], values["base_amount"],
                values["price_per_share"], values["fees"],
                values["profile_id"], dedupe_hash,
                values["raw_type"], values["description"],
            ),
        )
    return inserted, duplicates


def _record_account_activity_coverage(conn, profile_id, parsed, source_format):
    """Remember the date span a broker activity file reported on.

    Only a file that actually carried account activity counts. Brokers let a
    user export just dividends or just trades, and such a file is silent about
    deposits because it filtered them out, not because there were none;
    treating its span as covered would read every unseen deposit as return.
    """
    activity = parsed.get("account_activity") or []
    if not activity:
        return
    dates = [
        str(row.get("date") or "")[:10]
        for row in [*activity, *(parsed.get("transactions") or [])]
        if row.get("date")
    ]
    if not dates:
        return
    conn.execute(
        """INSERT OR IGNORE INTO account_activity_coverage
           (profile_id, start_date, end_date, source_format)
           VALUES (?, ?, ?, ?)""",
        (int(profile_id), min(dates), max(dates), str(source_format or "").strip()),
    )




def _parse_holding_import_date(value):
    if not value:
        return None
    from datetime import datetime as _dt
    for fmt in ("%Y-%m-%d", "%m/%d/%y", "%m/%d/%Y"):
        try:
            return _dt.strptime(str(value).strip(), fmt).date()
        except Exception:
            pass
    return None


def _stale_broker_import_accounts(conn, profile_ids, today=None):
    """Broker-managed DRIP accounts whose positions snapshot is overdue."""
    from datetime import date as _date
    today = today or _date.today()
    if not profile_ids:
        return []
    placeholders = ",".join("?" * len(profile_ids))
    managed_rows = conn.execute(
        f"SELECT id, name FROM profiles "
        f"WHERE positions_managed = 1 AND id IN ({placeholders})",
        profile_ids,
    ).fetchall()
    stale_accounts = []
    for row in managed_rows:
        pid = row["id"] if isinstance(row, dict) else row[0]
        name = row["name"] if isinstance(row, dict) else row[1]
        drip_row = conn.execute(
            """SELECT COUNT(*), MAX(import_date)
               FROM all_account_info
               WHERE profile_id = ? AND quantity > 0
                 AND UPPER(COALESCE(reinvest, '')) = 'Y'""",
            (pid,),
        ).fetchone()
        drip_count = (drip_row[0] if drip_row else 0) or 0
        if drip_count <= 0:
            continue
        last_import = _parse_holding_import_date(drip_row[1] if drip_row else None)
        if last_import is None:
            continue
        days = (today - last_import).days
        if days >= BROKER_IMPORT_STALE_DAYS:
            stale_accounts.append({
                "profile_id": pid,
                "name": name or f"Profile {pid}",
                "days_since_import": days,
                "drip_holdings": int(drip_count),
                "last_import": last_import.isoformat(),
            })
    stale_accounts.sort(key=lambda a: a["days_since_import"], reverse=True)
    return stale_accounts


def _nav_snapshot_profile_ids(conn, profile_id):
    """Return profiles that should be snapshotted for the active NAV scope."""
    agg_id = _request_aggregate_id()
    if agg_id is not None:
        return _get_aggregate_member_profile_ids(conn, agg_id)
    if profile_id == 1:
        source_ids = _get_owner_source_profile_ids(conn)
        return [1, *source_ids] if source_ids else [1]
    return [profile_id, 1]


def _restore_extended_prices_after_capture():
    """Put the user's extended-hours prices back once the close capture is done.

    The capture's refresh prices every holding at the regular close on purpose.
    With the option on, leaving them there shows the close on every screen until
    something else happens to refresh, so the totals appear to flip back by
    themselves. Skipped while Yahoo is cooling down: a second refresh then only
    deepens the throttle, and the next ordinary refresh restores them anyway.
    Never raises, because the capture's own answer must not depend on it.
    """
    try:
        if not _extended_hours_setting():
            return False
        if yahoo_gateway.breaker_state().get("cooling_down"):
            return False
        if has_app_context():
            _flask_g.regular_prices_only = False
        refresh_market_data()
        return True
    except Exception:
        return False

# Reentrant because the capture holds it while calling the refresh, which takes it too.
_market_refresh_lock = threading.RLock()


def _div_calc_infer_frequency(divs):
    if divs is None or divs.empty:
        return "Q"

    # Prefer the cadence of the latest payments over the count observed during
    # the trailing year. Funds can change distribution schedules mid-year (OVL
    # moved from quarterly to monthly in January 2026), which makes a simple
    # annual count keep reporting the old frequency until nearly a year later.
    # Three recent gaps are enough to establish the new cadence, while their
    # median keeps a single delayed/early payment from changing the result.
    positive = divs[divs > 0].dropna().sort_index()
    recent_dates = list(dict.fromkeys(positive.index))[-4:]
    if len(recent_dates) >= 4:
        gaps = sorted(
            abs((recent_dates[i] - recent_dates[i - 1]).total_seconds()) / 86400.0
            for i in range(1, len(recent_dates))
        )
        median_gap = gaps[len(gaps) // 2]
        if median_gap <= 10:
            return "W"
        if median_gap <= 45:
            return "M"
        if median_gap <= 115:
            return "Q"
        if median_gap <= 240:
            return "SA"
        return "A"

    if divs.index.tz is not None:
        cutoff = pd.Timestamp.now(tz=divs.index.tz) - pd.Timedelta(days=365)
    else:
        cutoff = pd.Timestamp.now() - pd.Timedelta(days=365)
    recent = divs[divs.index >= cutoff]
    n = len(recent[recent > 0])
    if n >= 45: return "W"
    if n >= 10: return "M"
    if n >= 3:  return "Q"
    if n >= 2:  return "SA"
    if n >= 1:  return "A"
    return "Q"


def _div_calc_positive_dividends(divs):
    if divs is None or divs.empty:
        return pd.Series(dtype=float)
    return divs[divs > 0].dropna()


def _distribution_rate_amount(snapshot, declared):
    """The per-share amount that describes the fund's regular rate.

    ``declared`` unless the snapshot's history shows it is a one-off special,
    in which case the last regular payment. Used where an amount is
    annualized directly (a cadence-locked holding).
    """
    from special_distributions import declared_is_special

    history = (snapshot or {}).get("history")
    if not declared or history is None or getattr(history, "empty", True):
        return declared
    pos = _div_calc_positive_dividends(history).sort_index()
    if pos.empty or not declared_is_special(declared, pos.tolist()):
        return declared
    regular = _drop_special_distributions(pos)
    return float(regular.iloc[-1]) if not regular.empty else declared


def _distribution_amount_after_special(snapshot, declared, today):
    """Div/Share to store after a refresh: a paid special reverts to the regular amount.

    Div/Share is the next payment (the Action Center's upcoming deposit, the
    accrual estimate). A declared special that has not been paid yet is the
    next payment, so it stays; once its pay date has passed, the next payment
    is a regular one. Without a pay date, a week after the ex-date counts as
    paid; a special already in the history with no dates at all has passed.
    """
    rate = _distribution_rate_amount(snapshot, declared)
    if rate == declared:
        return declared
    pay = _parse_timestamp_value((snapshot or {}).get("div_pay_date"))
    ex = _parse_timestamp_value((snapshot or {}).get("ex_div_date"))
    if pay is not None:
        paid = pay.date() <= today
    elif ex is not None:
        paid = ex.date() + datetime.timedelta(days=7) <= today
    else:
        paid = True
    return rate if paid else declared


def _div_calc_annual_dividend(divs, freq_code, current_div=None):
    """Return an annual dividend estimate for the calculator.

    Prefer a completed distribution cycle when enough payments exist. This is
    especially important for variable quarterly funds: annualizing only the
    latest payout can materially understate or overstate their sustainable
    yield. For variable weekly/monthly option-income funds, prefer a completed
    trailing-12-month total — but only while the payout has held its level,
    since those funds ratchet the distribution with NAV.

    One-off specials (``special_distributions``) are left out of the estimate:
    a single $2.01 special against a regular $0.14 a month used to be averaged
    into the last three payments and annualized x12. The second value stays
    the true trailing total, specials included.
    """
    from special_distributions import declared_is_special

    all_pos = _div_calc_positive_dividends(divs)
    if all_pos.empty:
        return 0.0, 0.0, "none"
    all_pos = all_pos.sort_index()

    _, per_year = _DIV_CALC_FREQ_MAP.get(freq_code, ("Quarterly", 4))
    tz = all_pos.index.tz
    now = pd.Timestamp.now(tz=tz) if tz is not None else pd.Timestamp.now()
    year_ago = now - pd.DateOffset(years=1)
    all_trailing = all_pos[all_pos.index >= year_ago]
    ttm_div = float(all_trailing.sum()) if not all_trailing.empty else 0.0

    pos = _drop_special_distributions(all_pos)
    if declared_is_special(current_div, all_pos.tolist()):
        current_div = None  # the next payment, not the rate
    trailing = pos[pos.index >= year_ago]
    regular_ttm = float(trailing.sum()) if not trailing.empty else 0.0

    last_div = float(pos.iloc[-1])
    run_rate_div = last_div * per_year

    if freq_code in ("Q", "SA", "A"):
        recent_cycle = pos.tail(per_year)
        if len(recent_cycle) >= per_year:
            return float(recent_cycle.sum()), ttm_div, "trailing_12_month"
        annualized_avg = float(recent_cycle.mean()) * per_year
        return annualized_avg, ttm_div, "annualized_recent_distributions"

    if freq_code in ("W", "M"):
        min_full_year_payments = max(1, int(per_year * 0.75))
        if len(trailing) >= min_full_year_payments and regular_ttm > 0:
            # A completed year only forecasts the year ahead while the payout
            # has held its level. ULTI's weekly distribution decayed from
            # $0.35 to $0.095 over its first year, so its trailing total still
            # carried the old, much larger payments and overstated the income
            # it now produces by 57%. Let a real level shift win.
            current_rate = _current_distribution_run_rate(
                pos, freq_code, per_year, current_div,
            )
            if (
                current_rate > 0
                and abs(current_rate - regular_ttm) > regular_ttm * _CURRENT_DISTRIBUTION_LEVEL_SHIFT
            ):
                return current_rate, ttm_div, "annualized_recent_distributions"
            return regular_ttm, ttm_div, "trailing_12_month"

        if len(pos) >= 2:
            # A newly weekly/monthly fund may still contain years of payments
            # from its former cadence. Average only the uninterrupted recent
            # run that matches the inferred schedule; otherwise the old dates
            # dilute both the payment frequency and the projected yield.
            min_gap, max_gap = {"W": (3, 14), "M": (15, 45)}[freq_code]
            run_start = len(pos) - 1
            while run_start > 0:
                gap_days = abs((pos.index[run_start] - pos.index[run_start - 1]).total_seconds()) / 86400.0
                if not (min_gap <= gap_days <= max_gap):
                    break
                run_start -= 1
            recent_run = pos.iloc[run_start:].tail(10)
            if len(recent_run) >= 2:
                annualized_avg = float(recent_run.mean()) * per_year
                return annualized_avg, ttm_div, "annualized_recent_distributions"

            span_days = max(1, (pos.index[-1] - pos.index[0]).days)
            observed_payments_per_year = min(per_year, 365.0 / (span_days / (len(pos) - 1)))
            annualized_avg = float(pos.mean()) * observed_payments_per_year
            return annualized_avg, ttm_div, "annualized_average_distribution"

        return run_rate_div, ttm_div, "latest_distribution_rate"

    return (regular_ttm or run_rate_div), ttm_div, "trailing_12_month"


def _expected_annual_distribution_yield_pct(
    ticker,
    current_price,
    distributions,
    frequency=None,
    price_history=None,
    distribution_rate_pct=None,
):
    """Return a fund's expected annual distribution yield as a percentage.

    A raw TTM sum badly understates recently launched funds because their
    available history contains only part of a year. Prefer an issuer-published
    distribution rate, then annualize the current payment cadence. When a new
    fund has only one payment, use the elapsed launch-to-payment period so a
    partial first month/quarter is not treated as a full annual schedule.
    """
    try:
        official_rate = float(distribution_rate_pct)
        if math.isfinite(official_rate) and official_rate >= 0:
            return round(official_rate, 2), "issuer_distribution_rate"
    except (TypeError, ValueError):
        pass

    try:
        price = float(current_price)
    except (TypeError, ValueError):
        price = 0.0
    if not math.isfinite(price) or price <= 0:
        return None, None

    pos = _div_calc_positive_dividends(distributions).sort_index()
    if pos.empty:
        return None, None

    # A single payment cannot reveal cadence. For a genuinely new fund (its
    # downloaded price history is shorter than a year), annualize the partial
    # launch period through that first ex-date. This covers partial inaugural
    # quarters such as WRTH without hard-coding a yield for the ticker.
    if len(pos) == 1 and price_history is not None:
        try:
            prices = price_history.dropna().sort_index()
            launch_ts = pd.Timestamp(prices.index[0])
            latest_price_ts = pd.Timestamp(prices.index[-1])
            payment_ts = pd.Timestamp(pos.index[-1])
            available_days = (latest_price_ts - launch_ts).total_seconds() / 86400.0
            earning_days = (payment_ts - launch_ts).total_seconds() / 86400.0
            if 0 < earning_days and available_days < 350:
                annual_dividend = float(pos.iloc[-1]) * (365.25 / earning_days)
                return round(annual_dividend / price * 100, 2), "annualized_since_launch"
        except Exception:
            pass

    freq_code = str(frequency or "").strip().upper()
    if freq_code not in _DIV_CALC_FREQ_MAP:
        dates = list(dict.fromkeys(pos.index))[-4:]
        if len(dates) >= 2:
            gaps = sorted(
                abs((dates[i] - dates[i - 1]).total_seconds()) / 86400.0
                for i in range(1, len(dates))
            )
            median_gap = gaps[len(gaps) // 2]
            if median_gap <= 10:
                freq_code = "W"
            elif median_gap <= 45:
                freq_code = "M"
            elif median_gap <= 115:
                freq_code = "Q"
            elif median_gap <= 240:
                freq_code = "SA"
            else:
                freq_code = "A"
        else:
            initial_codes = globals().get("_INITIAL_DIVIDEND_FREQUENCY_CODES", {})
            freq_code = initial_codes.get(str(ticker or "").strip().upper()) or "A"

    annual_dividend, _ttm_dividend, source = _div_calc_annual_dividend(pos, freq_code)

    # The shared calculator already annualizes incomplete weekly/monthly runs.
    # Extend the same behavior to quarterly and semiannual funds rather than
    # presenting one or two observed payments as a completed trailing year.
    if freq_code in {"Q", "SA"}:
        _, payments_per_year = _DIV_CALC_FREQ_MAP[freq_code]
        tz = pos.index.tz
        now = pd.Timestamp.now(tz=tz) if tz is not None else pd.Timestamp.now()
        trailing = pos[pos.index >= now - pd.DateOffset(years=1)]
        if 0 < len(trailing) < payments_per_year:
            recent = trailing.tail(payments_per_year)
            annual_dividend = float(recent.mean()) * payments_per_year
            source = "annualized_recent_distributions"

    if not math.isfinite(float(annual_dividend)) or annual_dividend <= 0:
        return None, None
    return round(float(annual_dividend) / price * 100, 2), source


def _div_calc_growth_pct(divs, freq_code):
    """Annualized dividend growth using median-based CAGR over up to 5 years.

    Median per window filters out special/year-end distributions.
    Structural-break detection (>3× jump between consecutive years) prevents
    reverse-split or distribution-restructure artifacts from skewing the rate.
    """
    pos = _div_calc_positive_dividends(divs)
    if pos.empty:
        return 0.0
    _, per_year = _DIV_CALC_FREQ_MAP.get(freq_code, ("Quarterly", 4))
    tz = pos.index.tz
    now = pd.Timestamp.now(tz=tz) if tz is not None else pd.Timestamp.now()
    min_count = max(1, int(per_year * 0.75))

    # Build annual windows with median-normalized annual dividends
    windows = []
    for y in range(5):
        start = now - pd.DateOffset(years=y + 1)
        end = now - pd.DateOffset(years=y)
        w = pos[(pos.index >= start) & (pos.index < end)]
        if len(w) >= min_count:
            windows.append(float(w.median()) * per_year)
        else:
            break

    if len(windows) < 2:
        return 0.0

    # Trim at structural breaks (ratio >3× between consecutive years)
    usable = 1
    for i in range(1, len(windows)):
        if windows[i] <= 0:
            break
        ratio = windows[i - 1] / windows[i]
        if ratio > 3.0 or ratio < 1.0 / 3.0:
            break
        usable = i + 1

    if usable < 2 or windows[usable - 1] <= 0:
        return 0.0

    newest = windows[0]
    oldest = windows[usable - 1]
    span = usable - 1
    cagr = (newest / oldest) ** (1.0 / span) - 1.0
    # Short or structurally noisy fund histories can imply impossible default
    # growth rates. Keep the editable calculator default conservative.
    if abs(cagr) > 0.50:
        return 0.0
    return round(cagr * 100.0, 8)


def _parse_timestamp_value(value):
    """Best-effort conversion of a date-like value to pandas.Timestamp."""
    if value in (None, ""):
        return None
    try:
        ts = pd.Timestamp(value)
        if pd.isna(ts):
            return None
        if ts.tzinfo is not None:
            ts = ts.tz_localize(None)
        return ts
    except Exception:
        return None


def _ensure_naive_datetime_index(series):
    """Return a copy with a timezone-naive DatetimeIndex when needed."""
    if series is None:
        return None
    try:
        idx = getattr(series, "index", None)
        if idx is not None and getattr(idx, "tz", None) is not None:
            series = series.copy()
            series.index = idx.tz_localize(None)
    except Exception:
        pass
    return series


def _format_mdy_date(value):
    """Format a date-like value as MM/DD/YY, or None when unavailable."""
    ts = _parse_timestamp_value(value)
    return ts.strftime("%m/%d/%y") if ts is not None else None


def _date_from_value(value):
    """Return a Python date from a date-like value, or None when unavailable."""
    ts = _parse_timestamp_value(value)
    if ts is None:
        return None
    try:
        if pd.isna(ts):
            return None
    except Exception:
        pass
    return ts.date()


def _holding_eligible_for_current_dividend(purchase_date, ex_div_date):
    """Return False when the holding was bought on/after the current ex-date."""
    purchase_dt = _date_from_value(purchase_date)
    ex_dt = _date_from_value(ex_div_date)
    if purchase_dt is None or ex_dt is None:
        return True
    return purchase_dt < ex_dt


# How far back the calendar reads BUY/SELL rows to work out who held a share
# before an ex-date. An ex-date older than this has long since paid.
DIVIDEND_ENTITLEMENT_LOOKBACK_DAYS = 400


def _share_flows_since(conn, profile_ids, since, today=None):
    """Signed share changes per (profile, ticker), for entitlement checks.

    BUY is positive, SELL negative. Rows dated after today are ignored: a
    future-dated ledger entry has not changed what anyone held yet.
    """
    ids = [int(pid) for pid in profile_ids or []]
    if not ids:
        return {}
    today = today or datetime.date.today()
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, transaction_date,
                   UPPER(transaction_type) AS kind, shares
            FROM transactions
            WHERE profile_id IN ({placeholders})
              AND transaction_date >= ? AND transaction_date <= ?
              AND UPPER(COALESCE(transaction_type, '')) IN ('BUY', 'SELL')""",
        [*ids, since.isoformat(), today.isoformat()],
    ).fetchall()
    flows = {}
    for row in rows:
        try:
            shares = float(row["shares"] or 0)
        except (TypeError, ValueError):
            continue
        if shares <= 0 or not row["ticker"]:
            continue
        signed = shares if row["kind"] == "BUY" else -shares
        flows.setdefault((int(row["profile_id"]), row["ticker"]), []).append(
            (str(row["transaction_date"])[:10], signed)
        )
    return flows


def _entitled_quantity_at_ex_date(lots, ex_date, today=None):
    """Shares that were held before ``ex_date`` and so earn its distribution.

    A share bought on or after the ex-date is not paid that distribution, which
    is the same cut-off ``_holding_eligible_for_current_dividend`` applies to
    ``dividend_paid``. ``lots`` holds one entry per account row: its current
    ``quantity``, the ``purchase_date`` of its earliest open lot, and the
    signed ``flows`` (date, shares) recorded in the ledger. Reversing the flows
    on or after the ex-date recovers what the account held before it, which
    also catches shares added to an older position. Returns None when there is
    nothing to judge by, so callers keep the quantity they already had.
    """
    ex_dt = _date_from_value(ex_date)
    if not lots or ex_dt is None:
        return None
    today = today or datetime.date.today()
    total = 0.0
    for lot in lots:
        try:
            quantity = max(0.0, float(lot.get("quantity") or 0))
        except (TypeError, ValueError):
            continue
        if ex_dt > today:
            # Not ex-dividend yet: whatever is held by then qualifies.
            total += quantity
            continue
        purchased = _date_from_value(lot.get("purchase_date"))
        if purchased is not None and purchased >= ex_dt:
            continue
        held_before = quantity
        for flow_date, delta in lot.get("flows") or ():
            flow_dt = _date_from_value(flow_date)
            if flow_dt is not None and flow_dt >= ex_dt:
                held_before -= float(delta or 0)
        # Never credit more than the account holds now: a stale snapshot must
        # not turn a later sale into shares that were never there.
        total += min(quantity, max(0.0, held_before))
    return total


def _apply_ex_date_entitlement(event, lots, today=None):
    """Fit one calendar event to the shares that earn it.

    Returns the event untouched when every share qualifies (or nothing is
    known), a copy scaled to the qualifying shares when only some do, and None
    when none do so the caller drops a distribution the account is not owed.
    """
    held = _entitled_quantity_at_ex_date(lots, event.get("date"), today)
    if held is None:
        return event
    try:
        quantity = float(event.get("quantity") or 0)
    except (TypeError, ValueError):
        return event
    if quantity <= 0 or held >= quantity - 1e-9:
        return event
    if held <= 1e-9:
        return None
    adjusted = dict(event)
    adjusted["entitled_quantity"] = round(held, 6)
    if adjusted.get("payment_income"):
        adjusted["payment_income"] = round(
            float(adjusted["payment_income"]) * held / quantity, 2
        )
    return adjusted


def _infer_dividend_frequency_from_history(history):
    """Infer dividend frequency from payment cadence, including newer weekly funds."""
    if history is None or len(history) == 0:
        return None
    try:
        idx = pd.DatetimeIndex(history.index).sort_values()
        idx = idx[~idx.duplicated(keep="last")]
        if len(idx) >= 3:
            gaps = pd.Series(idx).diff().dt.days.dropna()
            median_gap = float(gaps.median()) if not gaps.empty else None
            if median_gap is not None:
                if median_gap <= 10:
                    return "W"
                if median_gap <= 40:
                    return "M"
                if median_gap <= 110:
                    return "Q"
                if median_gap <= 220:
                    return "SA"
                return "A"
        return _infer_dividend_frequency_from_count(len(idx))
    except Exception:
        return _infer_dividend_frequency_from_count(len(history))


def _infer_dividend_frequency_from_dates(dates):
    """Infer dividend cadence from date-like values that may include future schedule rows."""
    try:
        idx = pd.DatetimeIndex([
            _parse_timestamp_value(date)
            for date in dates
            if _parse_timestamp_value(date) is not None
        ]).sort_values()
        idx = idx[~idx.duplicated(keep="last")]
        if len(idx) < 2:
            return _infer_dividend_frequency_from_count(len(idx))
        gaps = pd.Series(idx).diff().dt.days.dropna()
        median_gap = float(gaps.median()) if not gaps.empty else None
        if median_gap is None:
            return _infer_dividend_frequency_from_count(len(idx))
        if median_gap <= 10:
            return "W"
        if median_gap <= 40:
            return "M"
        if median_gap <= 110:
            return "Q"
        if median_gap <= 220:
            return "SA"
        return "A"
    except Exception:
        return None


_INITIAL_DIVIDEND_FREQUENCY_CODES = {
    # WRTH launched in April 2026 and has only one Yahoo distribution so far.
    # The issuer's first distribution announcement identifies the schedule as
    # quarterly. Observed spacing wins once enough payments establish cadence.
    "WRTH": "Q",
}


def _resolve_refresh_dividend_frequency(
    ticker,
    snapshot_frequency,
    weekly_tickers,
    fallback_frequency=None,
    history=None,
    frequency_authoritative=False,
):
    """Use fresh distribution cadence unless a curated weekly override applies.

    A stored frequency is passed to provider fallbacks only when fresh data is
    unavailable. It must not overrule a newer cadence inferred from dividend
    history: doing so can annualize a monthly distribution 52 times per year.
    One payment does not establish cadence, though, so preserve a saved holding
    frequency (or a curated launch schedule) until spacing can be observed.
    """
    ticker = (ticker or "").strip().upper()
    if ticker in weekly_tickers:
        return "W"
    frequency = (snapshot_frequency or "").strip().upper()
    fallback = (fallback_frequency or "").strip().upper()
    # Issuer parsers can establish cadence from a published fund fact or a
    # forward distribution schedule before two completed payments exist.
    # Treat that result differently from Yahoo's one-payment inference, which
    # still needs the saved cadence as a stabilizing fallback.
    if frequency_authoritative and frequency:
        return frequency
    payment_count = _dividend_history_payment_count(history)
    if payment_count is not None and payment_count < 2:
        return _INITIAL_DIVIDEND_FREQUENCY_CODES.get(ticker) or fallback or frequency or None
    return frequency or fallback or _INITIAL_DIVIDEND_FREQUENCY_CODES.get(ticker) or None


def _annual_dividend_per_share_from_snapshot(snapshot, fallback_frequency=None):
    """Return a cycle-aware annual distribution from a market snapshot."""
    if not snapshot or not snapshot.get("has_dividend"):
        return 0.0

    div = float(snapshot.get("div") or 0)
    if div <= 0:
        return 0.0

    freq = (snapshot.get("freq") or fallback_frequency or "Q").upper()
    freq_mult = {"W": 52, "52": 52, "M": 12, "Q": 4, "SA": 2, "A": 1}
    annual_per_share = div * freq_mult.get(freq, 4)
    history = snapshot.get("history")
    if history is not None and not getattr(history, "empty", True):
        # The snapshot's own amount is the distribution being paid next, which
        # the history has not recorded yet — the newest evidence of the rate.
        estimated, _ttm, _source = _div_calc_annual_dividend(history, freq, div)
        if estimated > 0:
            annual_per_share = estimated
    return annual_per_share


def _manual_dividend_override_expiry(ex_div_date, div_frequency, today=None):
    """Return the ISO date a hand-edited Div/Share stops outranking the market.

    Holdings record the *last* ex-dividend date, so step it forward a cycle at a
    time to find the next one and add a few days for the amount to be published.
    That makes the window cadence-aware: about a week for a weekly payer, about
    a quarter for a quarterly one — the override covers exactly the distribution
    it was typed to correct. Falls back to a fixed window when the holding has
    no usable ex-date or cadence to project from.
    """
    today = today or datetime.date.today()
    ex_dt = _date_from_value(ex_div_date)
    payments_per_year = _frequency_to_payments_per_year(div_frequency)
    if ex_dt is not None and payments_per_year > 0:
        cycle_days = max(1, round(365.0 / payments_per_year))
        next_ex = ex_dt
        # Bounded rather than a while loop: a years-stale ex-date on a weekly
        # payer would otherwise step 52 times a year to catch up.
        for _ in range(500):
            if next_ex > today:
                break
            next_ex = next_ex + datetime.timedelta(days=cycle_days)
        if next_ex > today:
            return (
                next_ex + datetime.timedelta(days=MANUAL_DIVIDEND_OVERRIDE_GRACE_DAYS)
            ).isoformat()
    return (
        today + datetime.timedelta(days=MANUAL_DIVIDEND_OVERRIDE_FALLBACK_DAYS)
    ).isoformat()


def _holding_dividend_override_active(holding, today=None):
    """True when this row's Div/Share is pinned to a hand-typed amount.

    Reads the column defensively for the same reason _holding_frequency_locked
    does: not every query in here selects it.
    """
    if holding is None:
        return False
    try:
        keys = holding.keys()
    except AttributeError:
        return False
    if "div_manual_until" not in keys:
        return False
    return _manual_dividend_override_active(holding["div_manual_until"], today)


def _manual_dividend_override_active(until_value, today=None):
    """True while a hand-edited Div/Share still outranks the market snapshot."""
    if not until_value:
        return False
    until = _date_from_value(until_value)
    if until is None:
        return False
    return until >= (today or datetime.date.today())


def _manual_dividend_value_changed(old_value, new_value):
    """True when a submitted Div/Share differs from what is already stored.

    The edit modal posts every field it renders, so an unrelated change (share
    count, category) resubmits the same dividend. Only a real change should pin
    the value, or routine edits would quietly freeze the holding on Yahoo's
    current number for a whole distribution cycle.
    """
    try:
        old = float(old_value or 0)
    except (TypeError, ValueError):
        old = 0.0
    try:
        new = float(new_value or 0)
    except (TypeError, ValueError):
        new = 0.0
    return abs(new - old) > MANUAL_DIVIDEND_CHANGE_TOLERANCE


def _manual_dividend_dates_override_expiry(
    div_pay_date, ex_div_date, div_frequency, today=None
):
    """Return the ISO date a hand-typed ex-div/pay pair stops outranking the market.

    The pay date the user entered is the anchor. Those two dates describe one
    specific scheduled distribution, so the pin lasts exactly until that payment
    is in the past — after which the projected schedule really is the better
    answer and should take back over.

    A pay date already in the past is returned as-is, which reads as an
    immediately-expired pin. That is deliberate: correcting a historical record
    should not freeze the upcoming schedule. Only when no pay date is available
    at all do we fall back to the amount pin's cadence projection, so that an
    ex-date-only edit still survives its own cycle.
    """
    today = today or datetime.date.today()
    pay_dt = _date_from_value(div_pay_date)
    if pay_dt is not None:
        return pay_dt.isoformat()
    return _manual_dividend_override_expiry(ex_div_date, div_frequency, today=today)


def _holding_dividend_dates_override_active(holding, today=None):
    """True when this row's ex-div/pay dates are pinned to hand-typed values.

    Reads the column defensively for the same reason _holding_frequency_locked
    does: not every query in here selects it.
    """
    if holding is None:
        return False
    try:
        keys = holding.keys()
    except AttributeError:
        return False
    if "div_dates_manual_until" not in keys:
        return False
    return _manual_dividend_override_active(holding["div_dates_manual_until"], today)


def _manual_dividend_date_changed(old_value, new_value):
    """True when a submitted ex-div/pay date differs from what is stored.

    Compared as dates rather than as text: the edit modal renders '09/02/26'
    while an import may have stored '2026-09-02', so a string compare would read
    every resubmit of an untouched field as a fresh edit and pin it.
    """
    old = _date_from_value(old_value)
    new = _date_from_value(new_value)
    if old is not None or new is not None:
        return old != new
    return str(old_value or "").strip() != str(new_value or "").strip()
REFRESH_ESTIMATE_DIVIDEND_SOURCE = "refresh_estimate"


def _normalise_dividend_payment_source(source):
    value = str(source or "").strip().lower()
    if value == REFRESH_ESTIMATE_DIVIDEND_SOURCE:
        return REFRESH_ESTIMATE_DIVIDEND_SOURCE
    if value.startswith("schwab"):
        return "schwab"
    if value.startswith("fidelity"):
        return "fidelity"
    if value.startswith("snowball"):
        return "snowball"
    if value.startswith("etrade") or value.startswith("e*trade") or value.startswith("e-trade"):
        return "etrade"
    if value.startswith("robinhood"):
        return "robinhood"
    if value.startswith("shear_group") or value.startswith("shear group"):
        return "shear_group"
    if (
        value.startswith("interactive_brokers")
        or value.startswith("interactive broker")
        or value.startswith("ibkr")
    ):
        return "interactive_brokers"
    if value.startswith("rbc"):
        return "rbc"
    return "imported"


def _recompute_dividend_fields_from_payments(
    conn,
    profile_ids,
    use_yahoo_fallback=True,
    use_imported_actuals=True,
    preserve_snapshots=True,
    dry_run=False,
):
    """Rebuild dividend actuals with broker-first, Yahoo-fallback priority."""
    from collections import defaultdict
    from datetime import date as _date

    profile_ids = [int(pid) for pid in profile_ids if pid is not None]
    if not profile_ids:
        return {
            "updated": 0,
            "payment_rows": 0,
            "broker_updated": 0,
            "yahoo_updated": 0,
            "none_updated": 0,
            "snapshot_updated": 0,
            "metadata_updated": 0,
            "official_updated": 0,
            "source_totals": _source_count_template(),
            "accounts": [],
            "updated_profile_ids": set(),
        }

    placeholders = ",".join("?" * len(profile_ids))
    profile_rows = conn.execute(
        f"SELECT id, name FROM profiles WHERE id IN ({placeholders})",
        profile_ids,
    ).fetchall()
    profile_names = {int(row["id"]): row["name"] for row in profile_rows}
    account_counts = {
        pid: {
            "profile_id": pid,
            "name": profile_names.get(pid, f"Profile {pid}"),
            **_source_count_template(),
            "total": 0,
        }
        for pid in profile_ids
    }

    _ensure_basis_columns(conn)  # div_frequency_locked is read below
    holdings = conn.execute(
        f"""SELECT ticker, profile_id, quantity, purchase_value, current_value,
                  purchase_date, div_frequency, div_frequency_locked,
                  total_divs_received,
                  ytd_divs, current_month_income, paid_for_itself,
                  dividend_actuals_source, description, ex_div_date,
                  div_pay_date, div_manual_until, div_dates_manual_until
           FROM all_account_info
           WHERE profile_id IN ({placeholders})
             AND COALESCE(quantity, 0) > 0
           ORDER BY profile_id, ticker""",
        profile_ids,
    ).fetchall()

    payment_rows = conn.execute(
        f"""SELECT ticker, profile_id, payment_date, amount, source
            FROM dividend_payments
            WHERE profile_id IN ({placeholders})
            ORDER BY profile_id, ticker, payment_date""",
        profile_ids,
    ).fetchall()

    actual_payment_rows = [
        row for row in payment_rows
        if _normalise_dividend_payment_source(row["source"]) in IMPORTED_DIVIDEND_SOURCES
    ]

    broker_grouped = defaultdict(list)
    for row in actual_payment_rows:
        try:
            ts = pd.Timestamp(row["payment_date"]).normalize()
        except Exception:
            continue
        if pd.isna(ts):
            continue
        broker_grouped[(row["profile_id"], row["ticker"])].append((ts, float(row["amount"] or 0), row["source"]))

    if use_imported_actuals:
        missing_broker_tickers = {
            row["ticker"]
            for row in holdings
            if (row["profile_id"], row["ticker"]) not in broker_grouped
        }
    else:
        missing_broker_tickers = {row["ticker"] for row in holdings}
    all_tickers = {row["ticker"] for row in holdings}
    yahoo_histories = _fetch_yahoo_dividend_history_for_tickers(all_tickers) if use_yahoo_fallback else {}
    yahoo_actual_histories = {
        ticker: series
        for ticker, series in yahoo_histories.items()
        if ticker in missing_broker_tickers
    }

    metadata_snapshots = {}
    official_metadata_tickers = set()
    if use_yahoo_fallback:
        lag_pattern_map = _build_dividend_lag_patterns(conn)
        freq_rank = {"W": 6, "52": 6, "M": 5, "Q": 4, "SA": 3, "A": 2, None: 0}
        preferred_freqs = {}
        descriptions = {}
        for row in holdings:
            ticker = row["ticker"]
            if ticker not in descriptions and row["description"]:
                descriptions[ticker] = row["description"]
            freq = row["div_frequency"]
            if freq_rank.get(freq, 0) > freq_rank.get(preferred_freqs.get(ticker), 0):
                preferred_freqs[ticker] = freq
        empty_snapshot = {
            "known": False,
            "has_dividend": False,
            "div": 0.0,
            "ex_div_date": None,
            "div_pay_date": None,
            "freq": None,
            "history": pd.Series(dtype=float),
        }

        for ticker, history in yahoo_histories.items():
            if history is None or history.empty:
                continue
            history = history[history > 0].dropna()
            if history.empty:
                continue
            freq = _infer_dividend_frequency_from_history(history)
            ex_div_date = _format_mdy_date(history.index[-1])
            metadata_snapshots[ticker] = {
                "known": True,
                "has_dividend": True,
                "div": float(history.iloc[-1]),
                "ex_div_date": ex_div_date,
                "div_pay_date": _format_mdy_date(
                    _estimate_dividend_pay_from_pattern(
                        ex_div_date,
                        freq,
                        pattern=lag_pattern_map.get(ticker),
                        ticker=ticker,
                        description=descriptions.get(ticker),
                    )
                ),
                "freq": freq,
                "history": history,
            }

        missing_metadata_tickers = all_tickers - set(metadata_snapshots)
        if missing_metadata_tickers:
            try:
                import yfinance as yf
            except Exception:
                yf = None
            if yf is not None:
                for ticker in sorted(missing_metadata_tickers):
                    try:
                        snapshot = _fetch_refresh_dividend_snapshot(
                            _yf_ticker(ticker),
                            preferred_freq=preferred_freqs.get(ticker),
                        )
                    except Exception:
                        snapshot = None
                    if snapshot and snapshot.get("has_dividend"):
                        metadata_snapshots[ticker] = snapshot

        for ticker in sorted(all_tickers):
            try:
                official = _fetch_official_distribution_snapshot(ticker, descriptions.get(ticker))
            except Exception:
                official = None
            if not official:
                continue

            base_snapshot = dict(metadata_snapshots.get(ticker) or empty_snapshot)
            official_ex = _parse_timestamp_value(official.get("ex_div_date"))
            current_ex = _parse_timestamp_value(base_snapshot.get("ex_div_date"))
            if (
                not base_snapshot.get("has_dividend")
                or current_ex is None
                or (official_ex is not None and official_ex >= current_ex)
            ):
                metadata_snapshots[ticker] = _merge_official_distribution_snapshot(
                    base_snapshot, official
                )
                official_metadata_tickers.add(ticker)
            elif base_snapshot.get("has_dividend"):
                metadata_snapshots[ticker] = base_snapshot
            else:
                pass

    today = pd.Timestamp(_date.today())
    jan1 = pd.Timestamp(today.year, 1, 1)
    first_of_month = pd.Timestamp(today.year, today.month, 1)
    trailing_start = today - pd.Timedelta(days=365)

    updated = 0
    broker_updated = 0
    yahoo_updated = 0
    none_updated = 0
    snapshot_updated = 0
    metadata_updated = 0
    official_updated = 0
    source_totals = _source_count_template()
    updated_profile_ids = set()

    def count_source(profile_id, source):
        if source not in DIVIDEND_REPAIR_SOURCE_KEYS:
            source = "imported"
        account = account_counts.setdefault(
            profile_id,
            {
                "profile_id": profile_id,
                "name": profile_names.get(profile_id, f"Profile {profile_id}"),
                **_source_count_template(),
                "total": 0,
            },
        )
        account[source] += 1
        account["total"] += 1
        source_totals[source] += 1

    for holding in holdings:
        profile_id = holding["profile_id"]
        ticker = holding["ticker"]
        key = (profile_id, ticker)
        metrics = None

        if use_imported_actuals and key in broker_grouped:
            series = pd.Series(
                [amount for _, amount, _ in broker_grouped[key]],
                index=pd.DatetimeIndex([ts for ts, _, _ in broker_grouped[key]]),
                dtype=float,
            )
            payment_source = _holding_payment_source(broker_grouped[key])
            metrics = _build_repair_metrics_from_series(
                series, holding, payment_source, today, jan1, first_of_month, trailing_start
            )
        elif ticker in yahoo_actual_histories:
            per_share = yahoo_actual_histories[ticker]
            quantity = float(holding["quantity"] or 0)
            series = per_share * quantity
            metrics = _build_repair_metrics_from_series(
                series, holding, "yahoo", today, jan1, first_of_month, trailing_start
            )
        elif preserve_snapshots and (holding["dividend_actuals_source"] or "").lower() == "snapshot":
            metrics = {
                "source": "snapshot",
                "total_divs_received": float(holding["total_divs_received"] or 0),
                "ytd_divs": float(holding["ytd_divs"] or 0),
                "current_month_income": float(holding["current_month_income"] or 0),
                "paid_for_itself": float(holding["paid_for_itself"] or 0),
            }

        if metrics:
            if not dry_run:
                _apply_dividend_repair_metrics(
                    conn,
                    profile_id,
                    ticker,
                    metrics,
                    existing_freq=holding["div_frequency"],
                    div_override_active=_manual_dividend_override_active(
                        holding["div_manual_until"]
                    ),
                )
            updated += 1
            broker_updated += 1 if metrics["source"] in IMPORTED_DIVIDEND_SOURCES else 0
            yahoo_updated += 1 if metrics["source"] == "yahoo" else 0
            snapshot_updated += 1 if metrics["source"] == "snapshot" else 0
            count_source(profile_id, metrics["source"])
            updated_profile_ids.add(profile_id)
        else:
            if not dry_run:
                _clear_dividend_actuals(conn, profile_id, ticker)
            updated += 1
            none_updated += 1
            count_source(profile_id, "none")
            updated_profile_ids.add(profile_id)

        metadata_snapshot = metadata_snapshots.get(ticker)
        metadata = _build_repair_metadata_from_snapshot(holding, metadata_snapshot)
        if metadata:
            if not dry_run:
                _apply_dividend_repair_metadata(
                    conn,
                    profile_id,
                    ticker,
                    holding,
                    metadata,
                )
            metadata_updated += 1
            if ticker in official_metadata_tickers:
                official_updated += 1
            updated_profile_ids.add(profile_id)

    return {
        "updated": updated,
        "payment_rows": len(actual_payment_rows),
        "broker_updated": broker_updated,
        "yahoo_updated": yahoo_updated,
        "none_updated": none_updated,
        "snapshot_updated": snapshot_updated,
        "metadata_updated": metadata_updated,
        "official_updated": official_updated,
        "source_totals": source_totals,
        "accounts": list(account_counts.values()),
        "updated_profile_ids": updated_profile_ids,
    }


def _sync_owner_dividend_actuals_from_sources(conn, source_ids, owner_id=1, only_tracked=False):
    """Rebuild Owner's dividend actuals from its member accounts' rows.

    only_tracked leaves a ticker alone when no member holding it carries any
    dividend actuals. That is the one case the old "Owner-only payout history"
    rule still protects: an Owner spreadsheet imported before the members
    tracked payouts, whose figures the members cannot replace.
    """
    source_ids = [int(pid) for pid in source_ids if pid is not None and int(pid) != owner_id]
    if not source_ids:
        return 0

    placeholders = ",".join("?" * len(source_ids))
    rows = conn.execute(
        f"""SELECT ticker,
                  SUM(total_divs_received) as total_divs_received,
                  SUM(ytd_divs) as ytd_divs,
                  SUM(current_month_income) as current_month_income,
                  GROUP_CONCAT(DISTINCT COALESCE(dividend_actuals_source, 'none')) as sources
           FROM all_account_info
           WHERE profile_id IN ({placeholders})
             AND COALESCE(quantity, 0) > 0
           GROUP BY ticker""",
        source_ids,
    ).fetchall()

    updated = 0
    for row in rows:
        source_set = {
            s for s in (row["sources"] or "none").split(",")
            if s and s != "none"
        }
        source = "none"
        if len(source_set) == 1:
            source = next(iter(source_set))
        elif len(source_set) > 1:
            source = "mixed"
        if only_tracked and not source_set and not any(
            _num_or_zero(row[field]) > 0
            for field in ("total_divs_received", "ytd_divs", "current_month_income")
        ):
            continue

        before = conn.total_changes
        conn.execute(
            """UPDATE all_account_info
               SET total_divs_received = ?,
                   ytd_divs = ?,
                   current_month_income = ?,
                   paid_for_itself = CASE WHEN purchase_value > 0 THEN ? / purchase_value ELSE 0 END,
                   dividend_actuals_source = ?
               WHERE ticker = ? AND profile_id = ?""",
            (
                row["total_divs_received"] or 0,
                row["ytd_divs"] or 0,
                row["current_month_income"] or 0,
                row["total_divs_received"] or 0,
                source,
                row["ticker"],
                owner_id,
            ),
        )
        if conn.total_changes > before:
            updated += 1
    return updated


def _add_months_preserving_day(ts, months):
    """Add months while clamping to the last valid day of the target month."""
    if ts is None:
        return None
    month = ts.month - 1 + int(months)
    year = ts.year + month // 12
    month = month % 12 + 1
    day = min(ts.day, __import__("calendar").monthrange(year, month)[1])
    return ts.replace(year=year, month=month, day=day)


def _advance_dividend_cycle(ts, freq, steps=1):
    """Advance a dividend date by whole payout cycles."""
    if ts is None:
        return None
    freq = (freq or "").strip().upper()
    steps = int(steps or 0)
    if steps <= 0:
        return ts
    if freq in ("W", "52"):
        return ts + pd.Timedelta(weeks=steps)
    if freq == "M":
        return _add_months_preserving_day(ts, steps)
    if freq == "Q":
        return _add_months_preserving_day(ts, steps * 3)
    if freq == "SA":
        return _add_months_preserving_day(ts, steps * 6)
    if freq == "A":
        return _add_months_preserving_day(ts, steps * 12)
    return ts + pd.Timedelta(days=21 * steps)


def _next_business_day(ts):
    """Roll Saturday/Sunday dates to the next business day."""
    if ts is None:
        return None
    while ts.weekday() >= 5:
        ts += pd.Timedelta(days=1)
    return ts


def _estimate_dividend_pay_timestamp(ex_div_date, freq=None, reference_pay_date=None, cycle_steps=0):
    """Estimate a pay date from ex-div date/frequency, or project a known pay date forward."""
    ex_ts = _parse_timestamp_value(ex_div_date)
    ref_pay_ts = _parse_timestamp_value(reference_pay_date)
    freq = (freq or "").strip().upper()
    cycle_steps = int(cycle_steps or 0)

    if ref_pay_ts is not None:
        pay_ts = _advance_dividend_cycle(ref_pay_ts, freq, cycle_steps)
        if ex_ts is not None:
            while pay_ts < ex_ts:
                pay_ts = _advance_dividend_cycle(pay_ts, freq, 1)
        return _next_business_day(pay_ts)

    if ex_ts is None:
        return None

    lag_days = {
        "W": 1,
        "52": 1,
        "M": 7,
        "Q": 24,
        "SA": 30,
        "A": 32,
    }.get(freq, 21)

    if freq in ("W", "52"):
        return _next_business_day(ex_ts + pd.Timedelta(days=lag_days))
    return _next_business_day(ex_ts + pd.Timedelta(days=lag_days))


def _build_dividend_lag_patterns(conn):
    """Build per-ticker pay-date lag patterns from current holdings and archived history."""
    patterns = {}
    try:
        rows = conn.execute("""
            SELECT ticker, ex_div_date, div_pay_date AS pay_date, div_frequency AS frequency
            FROM all_account_info
            WHERE ex_div_date IS NOT NULL AND ex_div_date NOT IN ('', '--')
              AND div_pay_date IS NOT NULL AND div_pay_date NOT IN ('', '--')
            UNION ALL
            SELECT ticker, ex_div_date, pay_date, frequency
            FROM dividend_schedule_history
        """).fetchall()
    except Exception:
        rows = []

    seen = set()
    for row in rows:
        ticker = (row["ticker"] or "").strip().upper()
        ex_ts = _parse_timestamp_value(row["ex_div_date"])
        pay_ts = _parse_timestamp_value(row["pay_date"])
        if not ticker or ex_ts is None or pay_ts is None or pay_ts < ex_ts:
            continue
        key = (ticker, ex_ts.strftime("%Y-%m-%d"), pay_ts.strftime("%Y-%m-%d"))
        if key in seen:
            continue
        seen.add(key)
        lag = int((pay_ts.normalize() - ex_ts.normalize()).days)
        bucket = patterns.setdefault(ticker, {"default": [], "month": {}, "quarter": {}})
        bucket["default"].append(lag)
        bucket["month"].setdefault(int(ex_ts.month), []).append(lag)
        bucket["quarter"].setdefault(int(ex_ts.quarter), []).append(lag)

    normalized = {}
    for ticker, bucket in patterns.items():
        if not bucket["default"]:
            continue
        normalized[ticker] = {
            "default": round(sum(bucket["default"]) / len(bucket["default"])),
            "month": {
                month: round(sum(vals) / len(vals))
                for month, vals in bucket["month"].items() if vals
            },
            "quarter": {
                q: round(sum(vals) / len(vals))
                for q, vals in bucket["quarter"].items() if vals
            },
        }
    return normalized


def _estimate_dividend_pay_from_pattern(ex_div_date, freq=None, pattern=None, ticker=None, description=None):
    """Estimate pay date using per-ticker lag history, then fall back to generic logic."""
    ex_ts = _parse_timestamp_value(ex_div_date)
    if ex_ts is None:
        return None
    lag_days = None
    if pattern:
        lag_days = pattern.get("month", {}).get(int(ex_ts.month))
        if lag_days is None:
            lag_days = pattern.get("quarter", {}).get(int(ex_ts.quarter))
        if lag_days is None:
            lag_days = pattern.get("default")
    if lag_days is None:
        lag_days = _family_dividend_lag_days(ticker=ticker, description=description, freq=freq)
    if lag_days is None:
        return _estimate_dividend_pay_timestamp(ex_ts, freq)
    return _next_business_day(ex_ts + pd.Timedelta(days=int(lag_days)))


def _fetch_tappalpha_public_payload(ticker, use_cache=True):
    """Return the same official JSON payload that powers TappAlpha fund pages."""
    import requests

    ticker = (ticker or "").strip().upper()
    # Do not gate the official API on the maintained ticker list. The payload
    # validates its own fund ticker below, which lets a newly launched
    # TappAlpha fund be discovered safely before the list is updated.
    if not ticker:
        return None

    if use_cache:
        cached = _cache_get(
            _TAPPALPHA_PUBLIC_CACHE, ticker, _TAPPALPHA_RESEARCH_TTL_SEC
        )
        if cached is not None:
            return cached

    try:
        response = requests.get(
            _TAPPALPHA_PUBLIC_API,
            params={"ticker": ticker, "view": "all"},
            timeout=10,
            headers={"User-Agent": "PortfolioTrackingClient/1.0"},
        )
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return None

    fund = payload.get("fund") if isinstance(payload, dict) else None
    official_ticker = str((fund or {}).get("ticker") or "").strip().upper()
    if official_ticker != ticker or payload.get("mode") == "placeholder":
        return None
    _cache_set(_TAPPALPHA_PUBLIC_CACHE, ticker, payload)
    return payload


def _fetch_tappalpha_distribution_snapshot(ticker):
    """Fetch official TappAlpha distribution data from its public fund API."""
    payload = _fetch_tappalpha_public_payload(ticker)
    if not payload:
        return None

    rows = payload.get("distributions") or []
    if not rows:
        return None

    entries = []
    scheduled = []
    for row in rows:
        ex_ts = pd.to_datetime(row.get("ex_date"), errors="coerce")
        pay_ts = pd.to_datetime(row.get("pay_date"), errors="coerce")
        if pd.isna(ex_ts):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = pay_ts.normalize() if not pd.isna(pay_ts) else None
        amount = _json_float(row.get("amount"))
        scheduled.append((ex_ts, pay_ts))
        if amount is not None and amount > 0:
            entries.append((ex_ts, amount, pay_ts))

    if not entries:
        return None

    entries.sort(key=lambda item: item[0])
    history = pd.Series([item[1] for item in entries], index=pd.DatetimeIndex([item[0] for item in entries]))
    history = history[~history.index.duplicated(keep="last")]
    history = history.sort_index()

    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    latest_ex = history.index[-1]
    chosen_ex = latest_ex
    chosen_pay = pay_map.get(latest_ex)
    today = pd.Timestamp.now().normalize()
    upcoming = sorted(
        (ex_ts, pay_ts) for ex_ts, pay_ts in scheduled if ex_ts >= today
    )
    if upcoming:
        chosen_ex, chosen_pay = upcoming[0]

    latest = payload.get("latest") or payload.get("data") or {}
    frequency = str(latest.get("distribution_frequency") or "").strip().lower()
    frequency_code = {
        "weekly": "W", "monthly": "M", "quarterly": "Q",
        "semiannual": "SA", "semi-annual": "SA", "annual": "A",
    }.get(frequency) or _infer_dividend_frequency_from_history(history)

    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.iloc[-1]),
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": frequency_code,
        "history": history,
        "distribution_rate_pct": _json_float(latest.get("distribution_rate")),
        "source": "TappAlpha",
    }


def _xfunds_distribution_frequency_from_page(page_html):
    """Return the issuer's distribution-frequency code from fund-page metadata."""
    page_html = str(page_html or "")
    class_match = re.search(
        r"distribution-frequency-taxonomy-([a-z-]+)",
        page_html,
        flags=re.IGNORECASE,
    )
    value = class_match.group(1).lower() if class_match else ""
    mapping = {
        "weekly": "W",
        "monthly": "M",
        "quarterly": "Q",
        "semi-annual": "SA",
        "semiannual": "SA",
        "annual": "A",
    }
    if value in mapping:
        return mapping[value]

    # Keep a text fallback for pages that omit the WordPress taxonomy class.
    visible_text = re.sub(r"(?is)<(script|style).*?</\1>", " ", page_html)
    visible_text = re.sub(r"(?s)<[^>]+>", " ", visible_text)
    visible_text = re.sub(r"\s+", " ", visible_text).lower()
    for label, code in (
        ("weekly", "W"),
        ("monthly", "M"),
        ("quarterly", "Q"),
        ("semi-annual", "SA"),
        ("semiannual", "SA"),
        ("annual", "A"),
    ):
        if re.search(rf"\b{re.escape(label)}\s+(?:income|distribution)", visible_text):
            return code
    return None


def _xfunds_distribution_schedule_from_page(page_html):
    """Extract XFUNDS' published declaration/ex/payable schedule."""
    schedule = []
    for table_html in re.findall(r"(?is)<table\b[^>]*>(.*?)</table>", str(page_html or "")):
        rows = _research_html_table_rows(table_html)
        if not rows:
            continue
        header = [re.sub(r"[^a-z]", "", value.lower()) for value in rows[0]]
        if not (
            any(value.startswith("declarationdate") for value in header)
            and any(value.startswith("exrecorddate") for value in header)
            and any(value.startswith("payabledate") for value in header)
        ):
            continue
        for row in rows[1:]:
            if len(row) < 3:
                continue
            declaration = pd.to_datetime(row[0], errors="coerce")
            ex_date = pd.to_datetime(row[1], errors="coerce")
            payable = pd.to_datetime(row[2], errors="coerce")
            if pd.isna(ex_date):
                continue
            schedule.append({
                "declaration_date": declaration.strftime("%Y-%m-%d") if not pd.isna(declaration) else None,
                "ex_dividend_date": ex_date.strftime("%Y-%m-%d"),
                "payable_date": payable.strftime("%Y-%m-%d") if not pd.isna(payable) else None,
            })
        break
    return schedule


def _xfunds_page_post_id(page_html):
    """Return the Tidal Website Manager post id embedded in an XFUNDS fund page."""
    page_html = str(page_html or "")
    match = re.search(
        r'data-twm-type=["\']fund-info-table["\'][^>]*data-post-id=["\'](\d+)["\']',
        page_html,
        re.I,
    )
    if not match:
        match = re.search(
            r'data-post-id=["\'](\d+)["\'][^>]*data-twm-type=["\']fund-info-table["\']',
            page_html,
            re.I,
        )
    return match.group(1) if match else None


def _fetch_xfunds_distribution_snapshot(ticker, session=None, as_of=None):
    """Fetch official X Funds distributions, with support for both site formats.

    Older pages publish a static ``TidalFG_Distribution_<TICKER>.csv`` file.
    Newer pages, including DRMY and FIZY, publish a nonce-protected download
    URL and a live distribution table. Newly launched funds often have the
    next ex/pay dates on the page before an amount is declared; those dates
    are used immediately and Yahoo remains the fallback for any field the
    issuer has not published yet.
    """
    import html as html_lib
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None
    as_of = pd.Timestamp(as_of or pd.Timestamp.now()).normalize()

    page_url = f"https://nicholasx.com/{ticker}/"
    static_url = (
        "https://nicholasx.com/wp-content/uploads/data/"
        f"TidalFG_Distribution_{ticker}.csv"
    )
    session = session or requests.Session()
    body = ""
    page_html = ""
    try:
        resp = session.get(
            static_url,
            timeout=10,
            headers=_xfunds_headers("text/csv,*/*"),
        )
        resp.raise_for_status()
        body = (resp.text or "").strip()
    except Exception:
        body = ""

    try:
        page_resp = session.get(page_url, timeout=10, headers=_xfunds_headers())
        page_resp.raise_for_status()
        page_html = page_resp.content.decode("utf-8", errors="replace")
    except Exception:
        page_html = ""

    if not _xfunds_csv_has_distribution_header(body):
        body = ""
        try:
            match = re.search(r'distributionCsvUrl\s*=\s*"([^"]+)"', page_html, flags=re.I)
            if match:
                download_url = html_lib.unescape(match.group(1))
                download_url = download_url.replace("\\/", "/").replace("\\u0026", "&")
                resp = session.get(
                    download_url,
                    timeout=10,
                    headers={**_xfunds_headers("text/csv,*/*"), "Referer": page_url},
                )
                resp.raise_for_status()
                body = (resp.text or "").strip()
        except Exception:
            body = ""

    future_schedule = _xfunds_distribution_schedule_from_page(page_html)
    schedule_freq = _infer_dividend_frequency_from_dates(
        [row["ex_dividend_date"] for row in future_schedule]
    ) if future_schedule else None
    page_freq = _xfunds_distribution_frequency_from_page(page_html)
    # The dated issuer schedule is the most concrete statement of cadence.
    # Some newly launched XFUNDS pages retain a stale WordPress taxonomy value
    # (FIZY was labeled monthly while publishing weekly ex/pay dates), so let
    # the actual schedule win whenever the two disagree.
    official_freq = schedule_freq or page_freq

    entries_by_ex = {}
    for entry in _xfunds_distribution_entries_from_csv(body):
        entries_by_ex[entry[0]] = entry

    post_id = _xfunds_page_post_id(page_html)
    distribution_rate_pct = None
    nav_price = None
    if post_id:
        table_entries = _xfunds_distribution_entries_from_rows(
            _xfunds_live_rows(session, post_id, "distribution-table")
        )
        for entry in table_entries:
            entries_by_ex.setdefault(entry[0], entry)
        fund_info = _xfunds_label_map(_xfunds_live_rows(session, post_id, "fund-info-table"))
        daily_nav = _xfunds_label_map(_xfunds_live_rows(session, post_id, "daily-nav-table"))
        distribution_rate_pct = _research_pct(
            _xfunds_map_value(fund_info, "distribution rate")
        )
        nav_price = _xfunds_money(_xfunds_map_value(daily_nav, "nav"))

    entries = [entries_by_ex[key] for key in sorted(entries_by_ex)]
    history = pd.Series(dtype=float)
    pay_map = {}
    if entries:
        history = pd.Series(
            [item[1] for item in entries],
            index=pd.DatetimeIndex([item[0] for item in entries]),
        )
        history = history[~history.index.duplicated(keep="last")].sort_index()
        pay_map = {item[0]: item[2] for item in entries if item[2] is not None}

    if history.empty and not official_freq and not future_schedule and distribution_rate_pct is None:
        stale = _load_persisted_market_payload("xfunds", ticker, "distribution")
        return stale

    freq = official_freq
    if not freq and not history.empty:
        one_year_ago = as_of - pd.Timedelta(days=365)
        recent = history[history.index >= one_year_ago]
        if len(recent) >= 2:
            diffs = recent.index.to_series().diff().dt.days.dropna()
            median_gap = float(diffs.median()) if not diffs.empty else 30.0
        else:
            median_gap = 30.0
        if median_gap < 10:
            freq = "W"
        elif median_gap < 45:
            freq = "M"
        elif median_gap < 100:
            freq = "Q"
        elif median_gap < 200:
            freq = "SA"
        else:
            freq = "A"

    amount = float(history.iloc[-1]) if not history.empty else None
    ex_div_date = history.index[-1].strftime("%m/%d/%y") if not history.empty else None
    latest_pay = pay_map.get(history.index[-1]) if not history.empty else None
    div_pay_date = latest_pay.strftime("%m/%d/%y") if latest_pay is not None else None
    ex_div_date, div_pay_date = _xfunds_overlay_schedule_dates(
        ex_div_date, div_pay_date, future_schedule, as_of=as_of
    )

    if amount is None:
        amount = _xfunds_implied_distribution(distribution_rate_pct, nav_price, freq)

    snapshot = {
        "known": True,
        "has_dividend": amount is not None and amount > 0,
        "div": amount,
        "ex_div_date": ex_div_date,
        "div_pay_date": div_pay_date,
        "freq": freq,
        "history": history,
        "future_schedule": future_schedule,
        "distribution_rate_pct": distribution_rate_pct,
        "source": "X Funds",
        "source_url": page_url,
    }
    _persist_market_payload("xfunds", ticker, "distribution", snapshot)
    return snapshot


def _iqqi_has_new_declaration(ticker, snapshot, saved_ex_date):
    """Whether a verified IQQI declaration belongs to a later payout cycle."""
    if ticker != "IQQI" or not snapshot or not snapshot.get("has_dividend"):
        return False
    if snapshot.get("source") not in ("Quantify Funds", "Nasdaq"):
        return False
    saved = _date_from_value(saved_ex_date)
    declared = _date_from_value(snapshot.get("ex_div_date"))
    return bool(saved and declared and declared > saved)


def _fetch_quantify_etf_profile(ticker):
    """Official Quantify fund facts (AUM / expense / inception) from the fund page.

    Returns None when the page cannot be fetched so Yahoo remains the fallback.
    New funds may publish $0.00m Net Assets before launch; treat that as missing
    so Yahoo can supply assets until Quantify reports a real AUM.
    """
    import requests

    ticker = (ticker or "").strip().upper()
    fund_url = _quantify_fund_url(ticker)
    if not fund_url:
        return None

    try:
        session = requests.Session()
        page = session.get(fund_url, timeout=10, headers=_quantify_headers())
        page.raise_for_status()
    except Exception:
        return None

    page_body = page.text or ""
    post_id = _quantify_page_post_id(page_body)
    if not post_id:
        return None

    fund_info = _quantify_label_map(
        _quantify_live_rows(session, post_id, "fund-info-table", referer=fund_url)
    )
    daily_nav = _quantify_label_map(
        _quantify_live_rows(session, post_id, "daily-nav-table", referer=fund_url)
    )
    if not fund_info and not daily_nav:
        return None

    page_ticker = (_quantify_map_value(fund_info, "ticker") or "").strip().upper()
    if page_ticker and page_ticker != ticker:
        return None

    net_assets = _xfunds_money(_quantify_map_value(daily_nav, "net assets"))
    if net_assets is not None and net_assets <= 0:
        net_assets = None

    expense = (
        _quantify_map_value(fund_info, "net expense ratio")
        or _quantify_map_value(fund_info, "gross expense ratio")
    )
    inception_raw = _quantify_map_value(fund_info, "fund inception")
    inception_iso = None
    if inception_raw:
        parsed = pd.to_datetime(inception_raw, errors="coerce")
        if not pd.isna(parsed):
            inception_iso = parsed.strftime("%Y-%m-%d")

    fund_name = None
    for label, value in fund_info.items():
        if label.startswith("fund name"):
            fund_name = value
            break
    if not fund_name:
        title_match = re.search(
            r"<h1[^>]*>(.*?)</h1>",
            page_body,
            flags=re.IGNORECASE | re.S,
        )
        if title_match:
            fund_name = _research_html_text(title_match.group(1)) or None

    nav_price = _xfunds_money(_quantify_map_value(daily_nav, "nav"))
    closing_price = _xfunds_money(_quantify_map_value(daily_nav, "closing price"))
    page_freq = _quantify_page_frequency(page_body)
    frequency_label = {
        "W": "Weekly",
        "M": "Monthly",
        "Q": "Quarterly",
        "SA": "Semi-Annually",
        "A": "Annually",
    }.get(page_freq)

    profile = {
        "name": fund_name,
        "fund_type": "ETF",
        "description": fund_name,
        "issuer": "Quantify Funds",
        "legal_type": "Exchange Traded Fund",
        "expense_ratio_pct": _research_expense_pct(expense),
        "total_assets": net_assets,
        "total_assets_label": "Net Assets",
        "nav_price": nav_price,
        "nav_label": "NAV",
        "price": closing_price or nav_price,
        "inception_date": inception_iso,
        "dividend_frequency": frequency_label,
        "source_url": fund_url,
        "data_source": "Quantify Funds",
    }
    useful = (
        "name", "expense_ratio_pct", "total_assets", "nav_price",
        "inception_date", "dividend_frequency",
    )
    if not any(_research_has_value(profile.get(field)) for field in useful):
        return None
    return profile


def _is_yieldmax_fund(ticker, description=""):
    """Identify YieldMax funds even when the description is abbreviated."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "yieldmax" in description_l:
        return True
    # Full YieldMax ETF lineup as listed on yieldmaxetfs.com/our-etfs/.
    # Most entries are single-stock option-income ETFs; the bottom group
    # contains the fund-of-funds and theme/target-distribution products.
    explicit_family = {
        # Single-stock & theme option-income ETFs
        "ABNY", "AIYY", "AMDY", "AMZY", "APLY", "BABO", "BRKC", "CONY",
        "CRCO", "CRSH", "CVNY", "DDDD", "DIPS", "DISO", "DRAY", "FBY",
        "FEAT", "FIAT", "GDXY", "GMEY", "GOOY", "HIYY", "HOOY", "JPO",
        "MARO", "MINY", "MRNY", "MSFO", "MSST", "MSTY", "NFLY", "NVDY",
        "NVIT", "OARK", "PLTY", "PYPY", "QDTY", "RBLY", "RDTY", "RDYY",
        "RNTY", "SDTY", "SMCY", "SNOY", "SOXY", "TEST", "TSLY", "TSMY",
        "WNTR", "XOMO", "XYZY", "YBIT", "YQQQ",
        # Fund-of-funds, theme, and performance/target distribution ETFs
        "BIGY", "CHPY", "FIVY", "GPTY", "LFGY", "SLTY", "ULTY",
        "YMAG", "YMAX",
    }
    return ticker in explicit_family


def _is_neos_fund(ticker, description=""):
    """Identify NEOS funds without relying solely on Yahoo names."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "neos" in description_l:
        return True
    # Full NEOS ETF lineup as listed on neosfunds.com. Grouped roughly by the
    # fund family the website uses so adding/removing entries is easy to audit.
    explicit_family = {
        # Equity High Income
        "SPYI", "QQQI", "IWMI", "NIHI",
        # Boosted High Income
        "XSPI", "XQQI", "XBCI",
        # High Income Alternatives
        "BTCI", "NEHI", "IYRI", "IAUI", "MLPI",
        # Hedged Equity Income
        "QQQH", "SPYH", "NLSI",
        # Enhanced Fixed Income
        "CSHI", "TLTI", "BNDI", "HYBI",
    }
    return ticker in explicit_family


def _is_tappalpha_fund(ticker, description=""):
    """Identify TappAlpha funds without relying solely on Yahoo names."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "tappalpha" in description_l or "tapalpha" in description_l or "tapp alpha" in description_l:
        return True
    return ticker in {"TSPY", "TDAQ", "TMGN", "TDAX", "TSYX"}


def _is_xfunds_fund(ticker, description=""):
    """Identify XFunds (Nicholas Wealth) ETFs even when the description is abbreviated."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if (
        "nicholas wealth" in description_l
        or "xfunds" in description_l
        or "nicholasx" in description_l
    ):
        return True
    return ticker in _XFUNDS_CURRENT_TICKERS


def _is_kurv_fund(ticker, description=""):
    """Identify Kurv ETFs that publish official distribution tables."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "kurv" in description_l or "kurve" in description_l:
        return True
    explicit_family = {
        "KQQQ", "KYLD", "KGLD", "KSLV", "KCOP",
        "AMZP", "AAPY", "GOOP", "MSFY", "NFLP", "TSLP",
        "XSHP",  # Kurv SpaceX Enhanced Income ETF
    }
    return ticker in explicit_family


def _is_lsfunds_fund(ticker, description=""):
    """Identify the current LS Funds lineup; discovery handles future launches."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if any(term in description_l for term in ("ls funds", "leverage shares", "overlay shares")):
        return True
    return ticker in {"OVF", "OVL", "OVS"}


def _is_blue_owl_technology_finance(ticker, description=""):
    """Identify OTF, whose BDC dividend page publishes forward declarations."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    return ticker == "OTF" or "blue owl technology finance" in description_l


def _is_infracap_fund(ticker, description=""):
    """Identify InfraCap ETFs that publish a DISTRIBUTION DETAIL table on infracapfund.com."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "infracap" in description_l or "infrastructure capital" in description_l:
        return True
    explicit_family = {
        "QVOL",  # InfraCap Equity Income Fund ETF
    }
    return ticker in explicit_family


def _is_globalx_fund(ticker, description=""):
    """Identify Global X income ETFs with issuer distribution history pages."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "global x" in description_l or "globalx" in description_l:
        return True
    explicit_family = {
        "QYLD", "XYLD", "RYLD", "DJIA",
        "QYLG", "XYLG", "TYLG",
        "EDGQ", "EDGX", "QRMI", "XRMI", "QCLR", "XCLR",
    }
    return ticker in explicit_family


def _is_amplify_fund(ticker, description=""):
    """Identify Amplify income ETFs that publish official distribution tables."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "amplify" in description_l:
        return True
    explicit_family = {
        "BAGY", "BITY", "DIVO", "QDVO", "IDVO",
        "HCOW", "HAKY", "ETTY", "SILJ", "SLJY",
    }
    return ticker in explicit_family


def _is_quantify_fund(ticker, description=""):
    """Identify Quantify Funds option-income ETFs (IncomeSTKd / IncomeQ)."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if (
        "quantify" in description_l
        or "incomestkd" in description_l
        or "incomeq" in description_l
    ):
        return True
    return ticker in _QUANTIFY_CURRENT_TICKERS


def _is_rex_fund(ticker, description=""):
    """Identify REX Shares income ETFs that publish official distribution tables."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if (
        ("rex " in description_l or "rex shares" in description_l or "rexshares" in description_l)
        and any(term in description_l for term in ("income", "premium", "covered call", "growth & income", "growth and income"))
    ):
        return True
    explicit_family = {
        # Covered call / equity premium income
        "AIPI", "FEPI", "CEPI", "ATCL",
        # REX IncomeMax / related income
        "ULTI", "TLDR", "GIF",
        # REX Growth & Income
        "COII", "MSII", "NVII", "TSII", "HOII", "PLTI", "CWII", "LLII", "WMTI",
    }
    return ticker in explicit_family


def _is_goldman_sachs_fund(ticker, description=""):
    """Identify Goldman Sachs ETFs, including GPIQ/GPIX premium income funds."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    if "goldman sachs" in description_l or "gsam" in description_l:
        return True
    explicit_family = {
        # Goldman Sachs ETF hub entries, kept as a backstop for sparse Yahoo descriptions.
        "GPIX", "GPIQ", "GMUB", "GSGO", "GSST", "GSC", "GBND", "GSWO", "GTPE",
    }
    return ticker in explicit_family


def _fetch_goldman_fund_map():
    """Return ticker -> Goldman fund ids from public Goldman ETF pages."""
    import requests

    now = time.time()
    if _GOLDMAN_FUND_LIST_CACHE["funds"] and now - _GOLDMAN_FUND_LIST_CACHE["ts"] < 60 * 60 * 6:
        return _GOLDMAN_FUND_LIST_CACHE["funds"]

    funds = {}
    for url in _GOLDMAN_FUND_LIST_URLS:
        try:
            resp = requests.get(
                url,
                timeout=12,
                headers={"User-Agent": "Mozilla/5.0 PortfolioTrackingClient/1.0"},
            )
            resp.raise_for_status()
            match = re.search(
                r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                resp.text or "",
                flags=re.DOTALL,
            )
            if not match:
                continue
            page_data = json.loads(match.group(1))
            _goldman_collect_funds(page_data, funds)
        except Exception:
            continue

    if funds:
        _GOLDMAN_FUND_LIST_CACHE["ts"] = now
        _GOLDMAN_FUND_LIST_CACHE["funds"] = funds
    return funds


def _is_tuttle_capital_fund(ticker, description=""):
    """Identify Tuttle Capital / Income Blast funds with official holdings pages."""
    ticker = (ticker or "").strip().upper()
    description_l = (description or "").lower()
    return (
        ticker in _TUTTLE_INCOME_BLAST_TICKERS
        or "tuttle capital" in description_l
        or "income blast" in description_l
    )


_FUND_FAMILY_REGISTRY = [
    # Checked in order; first metadata match wins. Keywords are matched against
    # the fund name, description, and Yahoo issuer/family. ``page_url`` entries
    # can also be capability-probed when an ETF is first looked up: the page
    # must identify the requested ticker before its parser is allowed to claim
    # it. If the issuer changed markup, a semantic table parser gets one chance
    # before the pipeline falls back to Yahoo.
    {
        "name": "YieldMax",
        "keywords": ["yieldmax"],
        "fetcher": "_fetch_yieldmax_distribution_snapshot",
        "legacy": _is_yieldmax_fund,
        "page_url": "https://yieldmaxetfs.com/our-etfs/{ticker_lower}/",
    },
    {
        "name": "NEOS",
        "keywords": ["neos"],
        "fetcher": "_fetch_neos_distribution_snapshot",
        "legacy": _is_neos_fund,
        "page_url": "https://neosfunds.com/{ticker_lower}/",
    },
    {
        "name": "TappAlpha",
        "keywords": ["tappalpha", "tapalpha", "tapp alpha"],
        "fetcher": "_fetch_tappalpha_distribution_snapshot",
        "legacy": _is_tappalpha_fund,
        "page_url": "https://www.tappalphafunds.com/etfs/{ticker_lower}",
    },
    {
        "name": "X Funds",
        "keywords": ["nicholas wealth", "xfunds", "nicholasx"],
        "fetcher": "_fetch_xfunds_distribution_snapshot",
        "legacy": _is_xfunds_fund,
        "page_url": "https://nicholasx.com/{ticker_lower}/",
    },
    {
        "name": "Kurv",
        "keywords": ["kurv"],
        "fetcher": "_fetch_kurv_distribution_snapshot",
        "legacy": _is_kurv_fund,
        "page_url": "https://www.kurvinvest.com/etf/{ticker_lower}",
    },
    {
        "name": "LS Funds",
        "keywords": ["ls funds", "leverage shares", "overlay shares"],
        "fetcher": "_fetch_lsfunds_distribution_snapshot",
        "legacy": _is_lsfunds_fund,
        "page_url": "https://lsfunds.com/etfs/{ticker_lower}",
    },
    {
        "name": "Blue Owl Technology Finance",
        "keywords": ["blue owl technology finance"],
        "fetcher": "_fetch_blue_owl_technology_distribution_snapshot",
        "legacy": _is_blue_owl_technology_finance,
        "page_url": (
            "https://www.blueowltechnologyfinance.com/"
            "investors/stock-data/dividends"
        ),
    },
    {
        "name": "InfraCap",
        "keywords": ["infracap", "infrastructure capital"],
        "fetcher": "_fetch_infracap_distribution_snapshot",
        "legacy": _is_infracap_fund,
        "page_url": "https://www.infracapfund.com/{ticker_lower}",
    },
    {
        "name": "Global X",
        "keywords": ["global x", "globalx"],
        "fetcher": "_fetch_globalx_distribution_snapshot",
        "legacy": _is_globalx_fund,
        "page_url": "https://www.globalxetfs.com/funds/{ticker_lower}",
    },
    {
        "name": "Amplify",
        "keywords": ["amplify"],
        "fetcher": "_fetch_amplify_distribution_snapshot",
        "legacy": _is_amplify_fund,
        "page_url": "https://amplifyetfs.com/{ticker_lower}/",
        "cache_version": "pack-v1",
    },
    {
        "name": "Quantify Funds",
        "keywords": ["quantify", "incomestkd", "incomeq"],
        "fetcher": "_fetch_quantify_distribution_snapshot",
        "legacy": _is_quantify_fund,
        "page_url": "https://quantifyfunds.com/{ticker_lower}/",
    },
    {
        "name": "REX Shares",
        "keywords": ["rex shares", "rexshares"],
        "extra_keywords": ["income", "premium", "covered call", "growth & income", "growth and income"],
        "fetcher": "_fetch_rex_distribution_snapshot",
        "legacy": _is_rex_fund,
        "page_url": "https://www.rexshares.com/{ticker_lower}/",
    },
    {
        "name": "Goldman Sachs",
        "keywords": ["goldman sachs", "gsam"],
        "fetcher": "_fetch_goldman_distribution_snapshot",
        "legacy": _is_goldman_sachs_fund,
        # Its GraphQL fund map validates the ticker, so it is safe to probe
        # without a predictable public page URL.
        "trust_fetcher_for_discovery": True,
    },
    {
        "name": "Income Blast (Tuttle Capital)",
        "keywords": ["tuttle capital", "income blast"],
        "fetcher": "_fetch_income_blast_distribution_snapshot",
        "legacy": _is_tuttle_capital_fund,
        "page_url": "https://www.incomeblastetfs.com/etf/{ticker_lower}",
    },
]


def _distribution_frequency_code(value):
    text = re.sub(r"[^a-z]+", " ", str(value or "").lower()).strip()
    if "biweekly" in text or "bi weekly" in text:
        return "BW"
    if "daily" in text or text == "day":
        return "D"
    if "weekly" in text or text == "week":
        return "W"
    if "monthly" in text or text == "month":
        return "M"
    if "quarterly" in text or text == "quarter":
        return "Q"
    if "semi annual" in text or "semiannual" in text:
        return "SA"
    if "annual" in text or "yearly" in text:
        return "A"
    return None


def _fetch_fund_family_probe_page(entry, ticker):
    import requests

    url = _fund_family_page_url(entry, ticker)
    if not url:
        return "", None
    try:
        response = requests.get(
            url,
            timeout=8,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        response.raise_for_status()
        return response.text or "", url
    except Exception:
        return "", url


def _match_fund_family(ticker, description=""):
    """Identify which fund family a ticker belongs to using keyword matching."""
    ticker = (ticker or "").strip().upper()
    text = (description or "").lower()

    for entry in _FUND_FAMILY_REGISTRY:
        if entry["legacy"](ticker, description):
            return entry
        if any(kw in text for kw in entry["keywords"]):
            extra = entry.get("extra_keywords")
            if extra and not any(ek in text for ek in extra):
                continue
            return entry
    return _cached_discovered_fund_family(ticker)


def _fetch_official_distribution_snapshot(ticker, description=None, discover=False):
    """Fetch issuer data, optionally discovering the parser for a new ETF."""
    ticker = (ticker or "").strip().upper()
    description = description or ""

    entry = _match_fund_family(ticker, description)
    discovered_snapshot = None
    if entry is None and discover:
        entry, discovered_snapshot = _discover_fund_family_snapshot(ticker)
    if entry is None:
        return None
    cache_key = (ticker, entry["fetcher"])
    version = entry.get("cache_version", _OFFICIAL_DISTRIBUTION_CACHE_VERSION)
    persist_kind = f"{entry['fetcher'] or 'distribution'}:{version}"
    cached = _cache_get(
        _OFFICIAL_DISTRIBUTION_CACHE,
        cache_key,
        _OFFICIAL_DISTRIBUTION_TTL_SEC,
    )
    if cached is False:
        stale = _load_persisted_market_payload("official", ticker, persist_kind)
        if stale is not None:
            _cache_set(_OFFICIAL_DISTRIBUTION_CACHE, cache_key, stale)
        return stale
    if cached is not None:
        return cached
    persisted = _load_persisted_market_payload(
        "official", ticker, persist_kind, ttl=_OFFICIAL_DISTRIBUTION_TTL_SEC
    )
    if persisted is not None:
        _cache_set(_OFFICIAL_DISTRIBUTION_CACHE, cache_key, persisted)
        return persisted
    result = discovered_snapshot or _fetch_fund_family_entry_snapshot(entry, ticker)
    if result is not None:
        _cache_set(_OFFICIAL_DISTRIBUTION_CACHE, cache_key, result)
        _persist_market_payload("official", ticker, persist_kind, result)
        return result
    stale = _load_persisted_market_payload("official", ticker, persist_kind)
    if stale is not None:
        _cache_set(_OFFICIAL_DISTRIBUTION_CACHE, cache_key, stale)
        return stale
    # Cache misses too. Unsupported/new tickers otherwise repeatedly wait on
    # the same issuer page every time the return mode changes.
    _cache_set(_OFFICIAL_DISTRIBUTION_CACHE, cache_key, False)
    return None


def _fetch_refresh_dividend_snapshot(yf_ticker, preferred_freq=None):
    """Fetch dividend metadata for refresh when the batch download is incomplete."""
    from datetime import timezone as _timezone

    snapshot = {
        "known": True,
        "has_dividend": False,
        "div": 0.0,
        "ex_div_date": None,
        "div_pay_date": None,
        "pay_date_confirmed": False,
        "freq": None,
        "history": pd.Series(dtype=float),
    }

    preferred = (preferred_freq or "").strip().upper() or None
    info = {}
    try:
        info = yf_ticker.info or {}
    except Exception:
        info = {}

    ticker = getattr(yf_ticker, "ticker", None)
    description = " ".join(str(value or "") for value in (
        (info or {}).get("longName"),
        (info or {}).get("shortName"),
        (info or {}).get("fundFamily"),
        (info or {}).get("category"),
    )).strip()

    try:
        hist = yf_ticker.dividends
    except Exception:
        hist = None

    recent = pd.Series(dtype=float)
    if hist is not None and len(hist) > 0:
        try:
            if getattr(hist.index, "tz", None) is not None:
                one_year_ago = pd.Timestamp.now(tz=hist.index.tz) - pd.Timedelta(days=365)
            else:
                one_year_ago = pd.Timestamp.now() - pd.Timedelta(days=365)
            recent = hist[hist.index >= one_year_ago]
            recent = recent[recent > 0].dropna()
        except Exception:
            recent = pd.Series(dtype=float)

    if not recent.empty:
        snapshot["has_dividend"] = True
        snapshot["div"] = float(recent.iloc[-1])
        snapshot["ex_div_date"] = _format_mdy_date(recent.index[-1])
        snapshot["freq"] = _infer_dividend_frequency_from_history(recent)
        snapshot["history"] = recent
    else:
        annual_rate = info.get("dividendRate") or 0
        ex_ts = info.get("exDividendDate")
        if annual_rate and annual_rate > 0:
            freq = preferred or "Q"
            mult = {"W": 52, "52": 52, "M": 12, "Q": 4, "SA": 2, "A": 1}.get(freq, 4)
            snapshot["has_dividend"] = True
            snapshot["freq"] = freq
            snapshot["div"] = float(annual_rate) / mult if mult else float(annual_rate)
        if ex_ts:
            snapshot["has_dividend"] = True
            if isinstance(ex_ts, (int, float)):
                ex_ts = pd.Timestamp(ex_ts, unit="s", tz=_timezone.utc)
            snapshot["ex_div_date"] = _format_mdy_date(ex_ts)

    # ``Ticker.dividends`` is historical, but ``info.exDividendDate`` can
    # already name the next announced event. The old mutually-exclusive branch
    # ignored that forward date whenever any history existed, leaving the
    # refresh and dividend calendar on a distribution that had already paid.
    announced_ex = info.get("exDividendDate")
    if announced_ex:
        try:
            if isinstance(announced_ex, (int, float)):
                announced_ex = pd.Timestamp(
                    announced_ex, unit="s", tz=_timezone.utc
                )
            announced_ts = _parse_timestamp_value(announced_ex)
            saved_ts = _parse_timestamp_value(snapshot.get("ex_div_date"))
            if announced_ts is not None and (
                saved_ts is None or announced_ts.normalize() > saved_ts.normalize()
            ):
                snapshot["ex_div_date"] = announced_ts.strftime("%m/%d/%y")
        except Exception:
            pass

    official = _fetch_official_distribution_snapshot(
        ticker,
        description,
        discover=str((info or {}).get("quoteType") or "").upper() == "ETF",
    )
    official_pay_date = None

    if official:
        snapshot = _merge_official_distribution_snapshot(snapshot, official)
        official_pay_date = official.get("div_pay_date")

    if not official_pay_date:
        try:
            cal = yf_ticker.calendar
            pay_date = None
            if isinstance(cal, dict):
                pay_date = cal.get("Dividend Date") or cal.get("Payment Date")
            elif hasattr(cal, "loc"):
                for key in ["Dividend Date", "Payment Date"]:
                    if key in cal.index:
                        pay_date = cal.loc[key].iloc[0] if hasattr(cal.loc[key], "iloc") else cal.loc[key]
                        break
            if isinstance(pay_date, (int, float)):
                pay_date = pd.Timestamp(pay_date, unit="s", tz=_timezone.utc)
            snapshot["div_pay_date"] = _format_mdy_date(pay_date)
            snapshot["pay_date_confirmed"] = bool(snapshot["div_pay_date"])
        except Exception:
            pass

    if not snapshot["div_pay_date"] and snapshot["ex_div_date"]:
        est_pay_ts = _estimate_dividend_pay_from_pattern(
            snapshot["ex_div_date"],
            snapshot["freq"] or preferred,
            ticker=ticker,
            description=description,
        )
        snapshot["div_pay_date"] = _format_mdy_date(est_pay_ts)

    if snapshot["has_dividend"] and not snapshot["freq"]:
        snapshot["freq"] = preferred or "Q"

    return snapshot


def _distribution_per_share_from_holding_actuals(holding):
    """Per-share amount from cash already on the holding when the issuer table is empty."""
    try:
        qty = float(holding.get("qty") or holding.get("quantity") or 0)
    except (TypeError, ValueError):
        qty = 0.0
    if qty <= 0:
        return None
    for key in ("last_payment_cash", "current_month_income", "ytd_divs", "dividend_paid"):
        try:
            cash = float(holding.get(key) or 0)
        except (TypeError, ValueError):
            cash = 0.0
        if cash > 0:
            return round(cash / qty, 6)
    return None


def _apply_official_snapshot_override(ticker, snapshot, description=None):
    """Prefer official issuer data over Yahoo when the ticker belongs to a supported family."""
    ticker = (ticker or "").strip().upper()
    snapshot = dict(snapshot or {})
    description = description or ""

    try:
        official = _fetch_official_distribution_snapshot(ticker, description)
    except Exception:
        official = None

    if not official:
        return snapshot

    return _merge_official_distribution_snapshot(snapshot, official)


def _simulate_drip_refresh(div_series, close_series, base_qty, start_date=None, today=None):
    """Simulate post-start DRIP activity and actual dividend cash by dividend date."""
    if div_series is None or div_series.empty or close_series is None or close_series.empty:
        return {
            "quantity": float(base_qty or 0),
            "drip_shares": 0.0,
            "drip_total_divs": 0.0,
            "ytd_divs": 0.0,
            "current_month_income": 0.0,
            "event_count": 0,
        }

    div_series = _ensure_naive_datetime_index(div_series)
    close_series = _ensure_naive_datetime_index(close_series)
    today_ts = _parse_timestamp_value(today) or pd.Timestamp.now().normalize()
    start_ts = _parse_timestamp_value(start_date)
    jan1 = pd.Timestamp(today_ts.year, 1, 1)
    first_of_month = pd.Timestamp(today_ts.year, today_ts.month, 1)
    ytd_floor = max(jan1, start_ts) if start_ts is not None else jan1
    month_floor = max(first_of_month, ytd_floor)

    eligible = div_series[div_series.index <= today_ts]
    if start_ts is not None:
        eligible = eligible[eligible.index > start_ts]

    running_qty = float(base_qty or 0)
    drip_shares = 0.0
    drip_total_divs = 0.0
    ytd_total = 0.0
    current_total = 0.0
    event_count = 0

    for div_date, div_amt in eligible.items():
        prices_on_or_before = close_series[close_series.index <= div_date]
        if prices_on_or_before.empty:
            continue
        reinvest_price = float(prices_on_or_before.iloc[-1])
        if reinvest_price <= 0:
            continue

        div_income = float(div_amt) * running_qty
        if div_date >= ytd_floor:
            ytd_total += div_income
        if div_date >= month_floor:
            current_total += div_income

        new_shares = div_income / reinvest_price
        drip_shares += new_shares
        drip_total_divs += div_income
        running_qty += new_shares
        event_count += 1

    return {
        "quantity": running_qty,
        "drip_shares": drip_shares,
        "drip_total_divs": drip_total_divs,
        "ytd_divs": ytd_total,
        "current_month_income": current_total,
        "event_count": event_count,
    }
# ── Distributions paid since the broker file ─────────────────────────────────
# A broker-synced account is valued as (file shares × today's price) + file cash.
# Prices move on every refresh; shares and cash stand still until the next
# positions import. Each ex-date drops a fund's price by about its distribution,
# but the cash (or reinvested shares) that pays it only arrives with the next
# file, so between imports the account reads low by everything paid since. These
# helpers estimate that amount. It is stored beside the broker's figures, never
# written into quantity or cash_value, which every import guard and the ledger
# read as "what the broker said", and a newer file or cash balance absorbs it.

# An ex-date this far before the file can still pay after it (a quarterly CEF
# can pay a month after going ex).
DISTRIBUTIONS_SINCE_FILE_LOOKBACK_DAYS = 60
_DISTRIBUTION_NON_ACTUAL_SOURCES = ("refresh_estimate", "projection", "estimate", "estimated")


def _distribution_baselines(holding, profile=None):
    """(cash_as_of, shares_as_of): the last day each broker figure already covers.

    Shares: the later of the holding's file date and its import date. The two
    are the same for an ordinary file; the Interactive Brokers roll-forward
    advances import_date as it applies later trades, so the count it leaves
    already includes them.

    Cash: a broker import stamps the moment it ran, but the balance is the
    file's own, so the file date wins when it is earlier. A hand-entered
    balance is as of the day it was typed. With no cash on record at all, the
    file date is still the right line: a payment after it is not in the value.
    """
    holding = holding or {}
    snap = _date_from_value(str(holding.get("broker_snapshot_date") or "")[:10] or None)
    imported = _parse_holding_import_date(holding.get("import_date"))
    known = [day for day in (snap, imported) if day is not None]
    shares_as_of = max(known) if known else None
    file_day = snap or imported

    profile = profile or {}
    cash_day = _date_from_value(str(profile.get("cash_updated_at") or "")[:10] or None)
    source = str(profile.get("cash_source") or "").strip().lower()
    if cash_day is None:
        cash_as_of = file_day
    elif source == "manual" or file_day is None:
        cash_as_of = cash_day
    else:
        cash_as_of = min(cash_day, file_day)
    return cash_as_of, shares_as_of


def _series_close_on_or_before(close_series, day):
    """Last close on or before ``day``, or None."""
    if close_series is None or day is None:
        return None
    try:
        series = _ensure_naive_datetime_index(close_series)
        prior = series[series.index <= pd.Timestamp(day)]
        if prior.empty:
            return None
        price = float(prior.iloc[-1])
    except Exception:
        return None
    return price if price > 0 else None


def _distributions_since_broker_file(
    events,
    quantity,
    *,
    is_drip,
    as_of,
    today=None,
    close_series=None,
    current_price=None,
    purchase_date=None,
    broker_payments=None,
    match_days=3,
):
    """What a broker-synced holding has been paid since its figures were taken.

    ``events`` are distributions as {"ex", "pay", "per_share"}. One counts when
    it pays after ``as_of`` and on or before today, matching when the broker
    credits it. Shares bought on or after an ex-date are not paid it. A real
    payment the broker has already reported (``broker_payments``, from a later
    transactions import) replaces the estimate for its distribution, and one
    with no matching event still counts.

    Cash holdings add the dollars. Reinvesting holdings buy shares at the close
    on the pay date, the next distribution pays on those too, and they are
    valued at today's price, as the next file will value them.

    Returns {"value", "cash", "drip_shares", "events"}.
    """
    result = {"value": 0.0, "cash": 0.0, "drip_shares": 0.0, "events": []}
    as_of = _date_from_value(as_of)
    today = _date_from_value(today) or datetime.date.today()
    held = max(0.0, _num_or_zero(quantity))
    if as_of is None or held <= 0:
        return result
    purchased = _date_from_value(purchase_date)
    price_now = _num_or_zero(current_price)
    price_now = price_now if price_now > 0 else None

    paid = []
    for event in events or ():
        ex = _date_from_value(event.get("ex"))
        pay = _date_from_value(event.get("pay")) or ex
        per_share = _num_or_zero(event.get("per_share"))
        if ex is None or pay is None or per_share <= 0 or ex > today:
            continue
        if not (as_of < pay <= today):
            continue
        if purchased is not None and purchased >= ex:
            continue
        paid.append({"ex": ex, "pay": pay, "per_share": per_share})

    reported = []
    for payment in broker_payments or ():
        pay = _date_from_value(payment.get("pay"))
        amount = _num_or_zero(payment.get("amount"))
        if pay is None or amount <= 0 or not (as_of < pay <= today):
            continue
        reported.append({"pay": pay, "amount": amount, "used": False})
    reported.sort(key=lambda payment: payment["pay"])
    for item in paid:
        best = None
        for payment in reported:
            if payment["used"]:
                continue
            gap = abs((payment["pay"] - item["pay"]).days)
            if gap <= match_days and (best is None or gap < best[0]):
                best = (gap, payment)
        if best is not None:
            best[1]["used"] = True
            item["broker_amount"] = best[1]["amount"]
            item["pay"] = best[1]["pay"]
    for payment in reported:
        if not payment["used"]:
            paid.append({"ex": None, "pay": payment["pay"], "per_share": None,
                         "broker_amount": payment["amount"]})
    paid.sort(key=lambda item: (item["pay"], item["ex"] or item["pay"]))

    running = held
    cash = 0.0
    drip_shares = 0.0
    value = 0.0
    for item in paid:
        entry = {
            "ex": item["ex"].isoformat() if item["ex"] else None,
            "pay": item["pay"].isoformat(),
        }
        if item.get("broker_amount") is not None:
            amount = float(item["broker_amount"])
            entry["source"] = "broker"
        else:
            amount = item["per_share"] * running
            entry.update(source="estimate", per_share=round(item["per_share"], 6),
                         shares=round(running, 6))
        if amount <= 0:
            continue
        entry["amount"] = round(amount, 2)
        reinvest_price = (
            (_series_close_on_or_before(close_series, item["pay"]) or price_now) if is_drip else None
        )
        if reinvest_price:
            bought = amount / reinvest_price
            running += bought
            drip_shares += bought
            worth = bought * (price_now or reinvest_price)
            entry.update(kind="drip", reinvest_price=round(reinvest_price, 4),
                         drip_shares=round(bought, 6))
        else:
            cash += amount
            worth = amount
            entry["kind"] = "cash"
        value += worth
        result["events"].append(entry)

    result.update(value=round(value, 2), cash=round(cash, 2), drip_shares=round(drip_shares, 6))
    return result


def _distribution_detail_value(events, current_price):
    """Value stored events at ``current_price``: cash as paid, shares at today's price."""
    price = _num_or_zero(current_price)
    total = 0.0
    for event in events or ():
        if event.get("kind") == "drip":
            shares = _num_or_zero(event.get("drip_shares"))
            total += shares * (price if price > 0 else _num_or_zero(event.get("reinvest_price")))
        else:
            total += _num_or_zero(event.get("amount"))
    return round(total, 2)


def _rebase_distributions_since_file(conn, profile_id):
    """Drop what a newer positions file or cash balance now includes.

    Runs whenever a file or a cash figure is written, so the estimate never
    counts a payment the broker's own figure already holds. A file dated today
    clears it; an older one keeps what paid after it until the next refresh
    rebuilds the list from market data.
    """
    columns = _table_columns(conn, "all_account_info")
    if "dist_since_file_detail" not in columns:
        return
    profile = {}
    profile_cols = _table_columns(conn, "profiles")
    if {"cash_source", "cash_updated_at"} <= profile_cols:
        row = conn.execute(
            "SELECT cash_source, cash_updated_at FROM profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
        if row:
            profile = {"cash_source": row[0], "cash_updated_at": row[1]}
    rows = conn.execute(
        """SELECT ticker, current_price, import_date, broker_snapshot_date,
                  dist_since_file_detail
             FROM all_account_info
            WHERE profile_id = ? AND dist_since_file_detail IS NOT NULL""",
        (profile_id,),
    ).fetchall()
    for row in rows:
        holding = {
            "import_date": row[2],
            "broker_snapshot_date": row[3],
        }
        try:
            detail = json.loads(row[4] or "{}")
        except (TypeError, ValueError):
            detail = {}
        cash_as_of, shares_as_of = _distribution_baselines(holding, profile)
        kept = []
        for event in detail.get("events") or ():
            baseline = shares_as_of if event.get("kind") == "drip" else cash_as_of
            pay = _date_from_value(event.get("pay"))
            if pay is not None and (baseline is None or pay > baseline):
                kept.append(event)
        if kept:
            known = [day for day in (cash_as_of, shares_as_of) if day is not None]
            since = max(known).isoformat() if known else detail.get("since")
            new_detail = json.dumps({"since": since, "events": kept})
            new_value = _distribution_detail_value(kept, row[1])
        else:
            new_detail, new_value = None, 0.0
        conn.execute(
            """UPDATE all_account_info
                  SET dist_since_file_value = ?, dist_since_file_detail = ?
                WHERE ticker = ? AND profile_id = ?""",
            (new_value, new_detail, row[0], profile_id),
        )


def _distributions_since_file_summary(conn, profile_ids):
    """The estimate for the given accounts, total and per account.

    Returns {"value", "payments", "since", "accounts": [...]}; ``since`` is the
    one file date every contributing account shares, or None when they differ.
    """
    summary = {"value": 0.0, "payments": 0, "since": None, "accounts": []}
    ids = [int(pid) for pid in profile_ids or []]
    if not ids or "dist_since_file_value" not in _table_columns(conn, "all_account_info"):
        return summary
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT a.profile_id, p.name, a.dist_since_file_value, a.dist_since_file_detail
              FROM all_account_info a
              JOIN profiles p ON p.id = a.profile_id
             WHERE a.profile_id IN ({placeholders})
               AND COALESCE(a.quantity, 0) > 0
               AND COALESCE(a.dist_since_file_value, 0) != 0""",
        ids,
    ).fetchall()
    accounts = {}
    for row in rows:
        pid = int(row[0])
        account = accounts.setdefault(pid, {
            "profile_id": pid, "name": row[1] or f"Profile {pid}",
            "value": 0.0, "payments": 0, "estimated": 0, "since": None,
        })
        account["value"] += float(row[2] or 0)
        try:
            detail = json.loads(row[3] or "{}")
        except (TypeError, ValueError):
            detail = {}
        events = detail.get("events") or []
        account["payments"] += len(events)
        account["estimated"] += sum(1 for event in events if event.get("source") != "broker")
        since = detail.get("since")
        if since and (account["since"] is None or since < account["since"]):
            account["since"] = since
    for account in accounts.values():
        account["value"] = round(account["value"], 2)
    ordered = sorted(accounts.values(), key=lambda account: -account["value"])
    summary["accounts"] = ordered
    summary["value"] = round(sum(account["value"] for account in ordered), 2)
    summary["payments"] = sum(account["payments"] for account in ordered)
    dates = {account["since"] for account in ordered}
    summary["since"] = dates.pop() if len(dates) == 1 else None
    return summary


def _reinvest_period_key(ts, view):
    """Bucket a timestamp into a sortable period key for the chosen granularity."""
    if view == "yearly":
        return f"{ts.year:04d}"
    if view == "weekly":
        iso = ts.isocalendar()
        return f"{iso[0]:04d}-W{int(iso[1]):02d}"
    return f"{ts.year:04d}-{ts.month:02d}"  # monthly


def _drip_period_series(div_series, close_series, base_qty, view,
                        reinvest=True, start_date=None, today=None):
    """Replay dividend reinvestment chronologically, emitting one record per
    period bucket (week / month / year).

    Mirrors the event walk in ``_simulate_drip_refresh`` but, instead of only
    end-state totals, returns the per-period story used by the Reinvestment
    Impact page. For each period key it accumulates:
        payout             — distribution cash that period (dps * shares held)
        dps                — distribution per share paid that period
        drip_shares_added  — shares bought by reinvesting that period's cash
        shares_start       — share count entering the period
        shares_end         — share count leaving the period
        reinvest_price     — last close used to reinvest in the period
    When ``reinvest`` is False, share count stays flat (payouts still accrue).
    """
    out = {}
    if div_series is None or div_series.empty or close_series is None or close_series.empty:
        return out

    div_series = _ensure_naive_datetime_index(div_series)
    close_series = _ensure_naive_datetime_index(close_series)
    today_ts = _parse_timestamp_value(today) or pd.Timestamp.now().normalize()
    start_ts = _parse_timestamp_value(start_date)

    eligible = div_series[div_series.index <= today_ts]
    if start_ts is not None:
        eligible = eligible[eligible.index > start_ts]

    running_qty = float(base_qty or 0)
    for div_date, div_amt in eligible.items():
        prices_on_or_before = close_series[close_series.index <= div_date]
        if prices_on_or_before.empty:
            continue
        reinvest_price = float(prices_on_or_before.iloc[-1])
        if reinvest_price <= 0:
            continue

        key = _reinvest_period_key(div_date, view)
        rec = out.get(key)
        if rec is None:
            rec = {
                "payout": 0.0,
                "dps": 0.0,
                "drip_shares_added": 0.0,
                "shares_start": running_qty,
                "shares_end": running_qty,
                "reinvest_price": reinvest_price,
            }
            out[key] = rec

        div_amt = float(div_amt)
        income = div_amt * running_qty
        new_shares = (income / reinvest_price) if reinvest else 0.0
        running_qty += new_shares

        rec["payout"] += income
        rec["dps"] += div_amt
        rec["drip_shares_added"] += new_shares
        rec["shares_end"] = running_qty
        rec["reinvest_price"] = reinvest_price

    return out


def _reinvest_history(ticker):
    """Cached full price+dividend frame for one ticker (yfinance, period=max)."""
    cached = _cache_get(_REINVEST_HISTORY_CACHE, ticker, ttl=_REINVEST_HISTORY_TTL_SEC)
    if cached is not None:
        return cached
    try:
        symbol = _yahoo_symbol_for_ticker(ticker)
        hist = _yf_ticker(symbol).history(period="max", auto_adjust=False, actions=True)
    except Exception:
        hist = None
    _cache_set(_REINVEST_HISTORY_CACHE, ticker, hist)
    return hist




def _align_refresh_sessions(close_history, rename_map):
    """Fill a refresh's missing session bars from one batched Yahoo quote call.

    Returns the `refresh_sessions.align_to_sessions` report, or None when the
    alignment itself fails, in which case the refresh behaves as it used to.
    """
    from yfinance.data import YfData

    def _request(params):
        return yahoo_gateway.call(
            lambda: YfData().get_raw_json(_YAHOO_QUOTE_URL, params=params)
        )

    symbols = {t: _yahoo_symbol(rename_map.get(t, t)) for t in close_history}
    try:
        return align_to_sessions(
            close_history,
            symbols,
            _request,
            recall=lambda s: yahoo_gateway.recall(
                "session_quote", s, max_age_sec=_SESSION_QUOTE_TTL_SEC
            ),
            remember=lambda s, quote: yahoo_gateway.remember("session_quote", s, quote),
        )
    except Exception:
        return None
# ── Transactions ───────────────────────────────────────────────────────────────

def _rerollup_after_import(profile_id):
    """After an import, re-rollup any tickers that have transactions so the
    transaction-managed position data overrides whatever the spreadsheet had."""
    conn = get_connection()
    if _profile_is_positions_managed(profile_id, conn):
        conn.close()
        return
    rows = conn.execute(
        "SELECT DISTINCT ticker FROM transactions WHERE profile_id = ?",
        (profile_id,),
    ).fetchall()
    for r in rows:
        ticker = r["ticker"] if isinstance(r, dict) else r[0]
        _rollup_transactions(ticker, profile_id, conn)
    conn.close()


def _snapshot_positions(profile_id):
    """Capture pre-import position data + transaction status for each ticker.

    Returns {ticker: {qty, price, date, has_txns}} — call BEFORE the import
    writes to all_account_info so we know what to seed vs. what's new.
    """
    conn = get_connection()
    rows = conn.execute(
        "SELECT ticker, quantity, price_paid, purchase_date "
        "FROM all_account_info WHERE profile_id = ?",
        (profile_id,),
    ).fetchall()
    snap = {}
    for r in rows:
        ticker = r["ticker"] if isinstance(r, dict) else r[0]
        cnt_row = conn.execute(
            "SELECT COUNT(*) as cnt FROM transactions WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        ).fetchone()
        has_txns = (cnt_row["cnt"] if isinstance(cnt_row, dict) else cnt_row[0]) > 0
        snap[ticker] = {
            "qty": r["quantity"] if isinstance(r, dict) else r[1],
            "price": r["price_paid"] if isinstance(r, dict) else r[2],
            "date": r["purchase_date"] if isinstance(r, dict) else r[3],
            "has_txns": has_txns,
        }
    conn.close()
    return snap


def _import_as_transactions(profile_id, pre_snapshot):
    """Convert freshly-imported rows into delta-based transactions.

    pre_snapshot is the result of _snapshot_positions() taken BEFORE the import.
    The imported quantity represents the user's NEW total position. We compare
    it against the pre-import quantity to determine the delta:

    - delta > 0 → BUY delta shares at the imported price
    - delta < 0 → SELL abs(delta) shares at the imported price
    - delta == 0 → no transaction (position unchanged)
    - New ticker (not in snapshot) → first BUY for the full imported quantity
    - Existing ticker WITHOUT transactions → seed old position first, then
      apply the delta as a BUY or SELL
    """
    from datetime import date as _date
    conn = get_connection()

    rows = conn.execute(
        "SELECT ticker, quantity, price_paid, purchase_date "
        "FROM all_account_info WHERE profile_id = ?",
        (profile_id,),
    ).fetchall()

    for r in rows:
        ticker = r["ticker"] if isinstance(r, dict) else r[0]
        imp_qty = (r["quantity"] if isinstance(r, dict) else r[1]) or 0
        imp_price = (r["price_paid"] if isinstance(r, dict) else r[2]) or 0
        imp_date = (r["purchase_date"] if isinstance(r, dict) else r[3]) or _date.today().isoformat()

        old = pre_snapshot.get(ticker)

        if not old:
            # New ticker — create first BUY from imported data
            if imp_qty > 0:
                insert_equity_transaction(
                    conn,
                    ticker,
                    profile_id,
                    transaction_type="BUY",
                    transaction_date=imp_date,
                    shares=imp_qty,
                    price_per_share=imp_price,
                    fees=0,
                    notes="Imported from spreadsheet",
                )
                conn.commit()
                _rollup_transactions(ticker, profile_id, conn)
            continue

        old_qty = old["qty"] or 0
        delta = round(imp_qty - old_qty, 6)

        if not old["has_txns"]:
            # Seed the pre-import position as the first transaction
            if old_qty > 0:
                insert_equity_transaction(
                    conn,
                    ticker,
                    profile_id,
                    transaction_type="BUY",
                    transaction_date=old["date"] or _date.today().isoformat(),
                    shares=old_qty,
                    price_per_share=old["price"] or 0,
                    fees=0,
                    notes="Seed from pre-import position",
                )
                conn.commit()

        if delta > 0:
            insert_equity_transaction(
                conn,
                ticker,
                profile_id,
                transaction_type="BUY",
                transaction_date=imp_date,
                shares=delta,
                price_per_share=imp_price,
                fees=0,
                notes="Imported from spreadsheet",
            )
            conn.commit()
            _rollup_transactions(ticker, profile_id, conn)
        elif delta < 0:
            insert_equity_transaction(
                conn,
                ticker,
                profile_id,
                transaction_type="SELL",
                transaction_date=imp_date,
                shares=abs(delta),
                price_per_share=imp_price,
                fees=0,
                notes="Imported from spreadsheet",
            )
            conn.commit()
            _rollup_transactions(ticker, profile_id, conn)
        elif not old["has_txns"] and old_qty > 0:
            # No delta but we seeded — still need to rollup
            _rollup_transactions(ticker, profile_id, conn)

    conn.close()


def _is_transfer_txn(notes):
    """True for inter-account/inter-broker transfers (ACAT, TDA internal transfer, etc.).

    These move shares between accounts at price_per_share=0 with a bracketed
    '[Transfer in]' / '[Transfer out]' notes tag — no real sale occurred.
    Treating a transfer-out as an ordinary $0 SELL records a fake realized
    loss equal to the entire cost basis of the transferred shares, which
    corrupts realized_gains (and anything built on it, like total return).
    """
    return bool(notes) and "[transfer" in str(notes).lower()


def _sync_preserved_position_purchase_date(ticker, profile_id, conn):
    """Sync a broker-managed position to the earliest transaction lot still open.

    Transaction imports can be layered onto a broker position snapshot without
    changing the broker-reported quantity. When an older lot has been fully
    sold, the position's purchase date should advance to the earliest remaining
    BUY lot even though the rest of the holding row is intentionally preserved.
    """
    holding = conn.execute(
        "SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if not holding:
        return None

    order_by = _transaction_order_by(conn)
    rows = conn.execute(
        "SELECT id, transaction_type, shares, price_per_share, fees, transaction_date "
        f"FROM transactions WHERE ticker = ? AND profile_id = ? ORDER BY {order_by}",
        (ticker, profile_id),
    ).fetchall()
    if not rows:
        return None

    def _val(row, key, index):
        return row[key] if isinstance(row, dict) else row[index]

    sell_ids = [
        _val(row, "id", 0)
        for row in rows
        if (_val(row, "transaction_type", 1) or "BUY").upper() == "SELL"
    ]
    alloc_map = _load_lot_alloc_map(conn, sell_ids)
    lots = []
    share_deficit = 0.0

    for row in rows:
        txn_id = _val(row, "id", 0)
        txn_type = (_val(row, "transaction_type", 1) or "BUY").upper()
        txn_shares = abs(float(_val(row, "shares", 2) or 0))
        price = _val(row, "price_per_share", 3) or 0
        fees = _val(row, "fees", 4) or 0
        txn_date = _val(row, "transaction_date", 5)

        if txn_type == "BUY":
            if share_deficit > 1e-9:
                covered = min(share_deficit, txn_shares)
                share_deficit -= covered
                txn_shares -= covered
            _apply_buy_to_lots(
                lots,
                txn_shares,
                price,
                fees,
                txn_id=txn_id,
                txn_date=txn_date,
            )
        else:
            _, sell_remaining = _consume_sell_lots(
                lots,
                txn_shares,
                alloc_map.get(txn_id),
            )
            share_deficit += sell_remaining

    open_dates = [
        lot.get("date")
        for lot in lots
        if float(lot.get("shares") or 0) > 1e-9 and lot.get("date")
    ]
    earliest_open_buy = min(open_dates) if open_dates else None
    if earliest_open_buy:
        conn.execute(
            "UPDATE all_account_info SET purchase_date = ? "
            "WHERE ticker = ? AND profile_id = ?",
            (earliest_open_buy, ticker, profile_id),
        )
    return earliest_open_buy


def _basis_share_tolerance(expected_shares):
    return max(0.01, abs(float(expected_shares or 0)) * 0.001)


def _refresh_original_basis_from_transactions(ticker, profile_id, conn):
    """Update original basis from transaction lots when they reconcile to broker shares."""
    _ensure_basis_columns(conn)
    order_by = _transaction_order_by(conn)
    rows = conn.execute(
        "SELECT id, transaction_type, shares, price_per_share, fees, transaction_date, notes "
        f"FROM transactions WHERE ticker = ? AND profile_id = ? ORDER BY {order_by}",
        (ticker, profile_id),
    ).fetchall()
    if not rows:
        return {"status": "no_transactions", "ticker": ticker}

    holding = conn.execute(
        "SELECT quantity FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    holding_shares = (
        float((holding["quantity"] if isinstance(holding, dict) else holding[0]) or 0)
        if holding else 0.0
    )

    def _val(r, key, idx):
        return r[key] if isinstance(r, dict) else r[idx]

    sell_ids = [
        _val(r, "id", 0)
        for r in rows
        if (_val(r, "transaction_type", 1) or "BUY").upper() == "SELL"
    ]
    alloc_map = _load_lot_alloc_map(conn, sell_ids)
    untracked_basis = _untracked_share_basis(conn, ticker, profile_id)

    lots = []
    share_deficit = 0.0
    total_realized = 0.0
    earliest_buy = None
    for r in rows:
        txn_id = _val(r, "id", 0)
        txn_type = (_val(r, "transaction_type", 1) or "BUY").upper()
        shares = abs(float(_val(r, "shares", 2) or 0))
        price = _val(r, "price_per_share", 3) or 0
        fees = _val(r, "fees", 4) or 0
        tdate = _val(r, "transaction_date", 5)
        notes = _val(r, "notes", 6)

        if txn_type == "BUY":
            if share_deficit > 1e-9:
                covered = min(share_deficit, shares)
                share_deficit -= covered
                shares -= covered
            price, basis_unknown = _transfer_in_cost_per_share(
                txn_type, price, notes, untracked_basis
            )
            _apply_buy_to_lots(lots, shares, price, fees, txn_id=txn_id, txn_date=tdate,
                               basis_unknown=basis_unknown)
            if shares > 1e-9 and tdate and (earliest_buy is None or tdate < earliest_buy):
                earliest_buy = tdate
            conn.execute("UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,))
        elif _is_transfer_txn(notes):
            # Same non-economic move the other two rebuild passes already skip.
            # Without this branch a transfer-out was priced as an ordinary $0
            # SELL here, writing back a realized loss equal to the whole
            # transferred basis and undoing what those passes had corrected.
            _, sell_remaining = _consume_sell_lots(lots, shares, alloc_map.get(txn_id))
            share_deficit += sell_remaining
            conn.execute("UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,))
        else:
            sell_proceeds = (shares * price) - fees
            unknown_out = [0.0]
            cost_of_sold, sell_remaining = _consume_sell_lots_with_fallback(
                lots,
                shares,
                alloc_map.get(txn_id),
                untracked_basis,
                unknown_out=unknown_out,
            )
            share_deficit += sell_remaining
            if unknown_out[0] > 1e-9:
                # Basis never established — see the SELL branch in
                # _refresh_transaction_realized_gains. Leave it out of the
                # running total rather than inflating realized_gains.
                conn.execute(
                    "UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,)
                )
            else:
                realized = sell_proceeds - cost_of_sold
                total_realized += realized
                conn.execute(
                    "UPDATE transactions SET realized_gain = ? WHERE id = ?",
                    (round(realized, 2), txn_id),
                )

    # Closed position (no current holding row) — realized_gain on transactions
    # has been recomputed above; nothing to update on all_account_info.
    if not holding:
        return {
            "status": "no_holding",
            "ticker": ticker,
            "transaction_shares": round(sum(lot["shares"] for lot in lots) - share_deficit, 6),
            "total_realized": round(total_realized, 2),
        }

    total_shares = sum(lot["shares"] for lot in lots) - share_deficit
    total_cost = sum(lot["shares"] * lot["cost_per_share"] for lot in lots)
    avg_price = total_cost / total_shares if total_shares > 1e-9 else 0
    share_delta = round(total_shares - holding_shares, 6)
    if abs(share_delta) > _basis_share_tolerance(holding_shares):
        inferred_gap = _infer_reinvested_share_gap_basis(
            conn,
            ticker,
            profile_id,
            holding_shares - total_shares,
            holding_shares,
            fallback_price=avg_price,
        )
        if inferred_gap:
            total_shares = holding_shares
            total_cost += inferred_gap["cost"]
            avg_price = total_cost / total_shares if total_shares > 1e-9 else 0
            share_delta = 0.0
        else:
            conn.execute(
                """UPDATE all_account_info
                   SET realized_gains = ?,
                       purchase_date = COALESCE(purchase_date, ?)
                   WHERE ticker = ? AND profile_id = ?""",
                (round(total_realized, 2), earliest_buy, ticker, profile_id),
            )
            return {
                "status": "share_mismatch",
                "ticker": ticker,
                "holding_shares": round(holding_shares, 6),
                "transaction_shares": round(total_shares, 6),
                "share_delta": share_delta,
            }
    else:
        inferred_gap = None

    original_price, original_total, seed_premium = _original_basis_from_lots(
        conn, ticker, profile_id, rows, lots, total_shares, total_cost
    )
    conn.execute(
        """UPDATE all_account_info
           SET original_price_paid = ?,
               original_purchase_value = ?,
               original_seed_premium = ?,
               realized_gains = ?,
               purchase_date = COALESCE(purchase_date, ?)
           WHERE ticker = ? AND profile_id = ?""",
        (
            round(original_price, 4),
            round(original_total, 2),
            seed_premium,
            round(total_realized, 2),
            earliest_buy,
            ticker,
            profile_id,
        ),
    )
    return {
        "status": "updated",
        "ticker": ticker,
        "holding_shares": round(holding_shares, 6),
        "transaction_shares": round(total_shares, 6),
        "original_price_paid": round(original_price, 4),
        "original_purchase_value": round(original_total, 2),
        "purchase_date": earliest_buy,
        "inferred_reinvestment_shares": (
            round(inferred_gap["shares"], 6) if inferred_gap else 0.0
        ),
    }


def _repair_specific_lot_basis(conn):
    """One-time replay of saved lot selections from builds that left FIFO basis.

    The bad value is internally self-consistent (quantity x FIFO average), so
    the older stale-total repair cannot recognize it. The allocation rows are
    proof that a non-FIFO replay is required. Only original basis and realized
    gains are refreshed; imported quantities and broker basis stay authoritative.
    """
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    if conn.execute(
        "SELECT 1 FROM settings WHERE key = ?",
        (_SPECIFIC_LOT_BASIS_REPAIR_KEY,),
    ).fetchone():
        return 0

    _ensure_basis_columns(conn)
    rows = conn.execute(
        """SELECT DISTINCT t.ticker, t.profile_id
             FROM transaction_lot_allocations a
             JOIN transactions t ON t.id = a.sell_txn_id
             JOIN all_account_info h
               ON h.ticker = t.ticker AND h.profile_id = t.profile_id
            ORDER BY t.profile_id, t.ticker"""
    ).fetchall()

    changes = []
    for row in rows:
        ticker = row["ticker"] if isinstance(row, dict) else row[0]
        profile_id = row["profile_id"] if isinstance(row, dict) else row[1]
        before = conn.execute(
            """SELECT original_price_paid, original_purchase_value
                 FROM all_account_info
                WHERE ticker = ? AND profile_id = ?""",
            (ticker, profile_id),
        ).fetchone()
        result = _refresh_original_basis_from_transactions(ticker, profile_id, conn)
        after = conn.execute(
            """SELECT original_price_paid, original_purchase_value
                 FROM all_account_info
                WHERE ticker = ? AND profile_id = ?""",
            (ticker, profile_id),
        ).fetchone()
        before_values = tuple(before) if before else (None, None)
        after_values = tuple(after) if after else (None, None)
        if result.get("status") == "updated" and before_values != after_values:
            changes.append({
                "profile_id": profile_id,
                "ticker": ticker,
                "before": {
                    "original_price_paid": before_values[0],
                    "original_purchase_value": before_values[1],
                },
                "after": {
                    "original_price_paid": after_values[0],
                    "original_purchase_value": after_values[1],
                },
            })

    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (_SPECIFIC_LOT_BASIS_REPAIR_KEY, json.dumps(changes)),
    )
    conn.commit()
    if changes:
        for profile_id in {change["profile_id"] for change in changes}:
            populate_holdings(profile_id)
        _auto_reconcile_owner()
    return len(changes)


def _repair_lone_buy_basis_gains(conn):
    """One-time replay of sale gains that were costed at a lone purchase price.

    _uniform_buy_price used to accept any position with one distinct buy price,
    which a single purchase always satisfies. Sold shares the ledger had no
    purchase for were then costed at that one price and stored as a gain or
    loss. The rule now also requires the sales to sit at that price, but a
    stored realized_gain only changes when its position is next replayed — and
    these are mostly positions that have since been sold out, which nothing
    replays. So walk exactly the positions the old rule could have priced and
    the new one will not, and recompute them once. Their unmatched sales come
    back as basis-unknown, which is what the cost-basis tools then list.
    """
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    if conn.execute(
        "SELECT 1 FROM settings WHERE key = ?",
        (_LONE_BUY_BASIS_REPLAY_KEY,),
    ).fetchone():
        return 0

    sell_gain_sql = (
        "SELECT COALESCE(SUM(realized_gain), 0), "
        "SUM(CASE WHEN realized_gain IS NULL THEN 1 ELSE 0 END) "
        "FROM transactions WHERE ticker = ? AND profile_id = ? "
        "AND UPPER(COALESCE(transaction_type, '')) = 'SELL' "
        "AND INSTR(LOWER(COALESCE(notes, '')), '[transfer') = 0"
    )
    candidates = conn.execute(
        """SELECT ticker, profile_id
             FROM transactions
            WHERE UPPER(COALESCE(transaction_type, 'BUY')) = 'BUY'
              AND price_per_share IS NOT NULL
              AND price_per_share > 0
            GROUP BY ticker, profile_id
           HAVING COUNT(DISTINCT price_per_share) = 1
            ORDER BY profile_id, ticker"""
    ).fetchall()

    changes = []
    for row in candidates:
        ticker = row["ticker"] if isinstance(row, dict) else row[0]
        profile_id = row["profile_id"] if isinstance(row, dict) else row[1]
        # A holding basis outranked the uniform price, and a position that
        # still qualifies as stable-NAV is priced the same as before.
        if _untracked_share_basis(conn, ticker, profile_id) is not None:
            continue
        before = conn.execute(sell_gain_sql, (ticker, profile_id)).fetchone()
        _refresh_transaction_realized_gains(ticker, profile_id, conn)
        after = conn.execute(sell_gain_sql, (ticker, profile_id)).fetchone()
        before_total, before_blank = float(before[0] or 0), int(before[1] or 0)
        after_total, after_blank = float(after[0] or 0), int(after[1] or 0)
        if abs(before_total - after_total) <= 0.005 and before_blank == after_blank:
            continue
        # The holding row carries the same sum as a running total.
        conn.execute(
            "UPDATE all_account_info SET realized_gains = ? WHERE ticker = ? AND profile_id = ?",
            (round(after_total, 2), ticker, profile_id),
        )
        changes.append({
            "profile_id": profile_id,
            "ticker": ticker,
            "realized_before": round(before_total, 2),
            "realized_after": round(after_total, 2),
            "sales_now_basis_unknown": after_blank - before_blank,
        })

    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (_LONE_BUY_BASIS_REPLAY_KEY, json.dumps(changes)),
    )
    conn.commit()
    return len(changes)


def _repair_stale_basis_totals(conn):
    """One-time: bring basis totals the old write paths froze back to the position.

    Every writer used to record original_* once and COALESCE it ever after —
    the transaction rollup, the broker position import and the spreadsheet
    merge alike — so each later buy or sell moved the share count underneath a
    total that stayed put, and nothing revisits such a row on its own. Each is
    rebuilt from the best evidence left, in this order:

    - the ledger, where it accounts for every share held;
    - a profile with no broker feed takes its working basis, which is what the
      spreadsheet or the user last stated;
    - a broker-fed position that has shrunk keeps its original cost per share
      for the shares that remain, and one that has grown takes the broker's
      current basis, the only figure on record that covers the added shares.

    Returns the number of holdings repaired; what changed is kept in settings.
    """
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    if conn.execute(
        "SELECT 1 FROM settings WHERE key = ?", (_BASIS_TOTALS_REPAIR_KEY,)
    ).fetchone():
        return 0

    _ensure_basis_columns(conn)
    rows = [dict(r) for r in conn.execute(
        """SELECT a.ticker, a.profile_id, a.quantity, a.base_quantity,
                  a.price_paid, a.purchase_value,
                  a.original_price_paid, a.original_purchase_value,
                  a.broker_price_paid, a.broker_purchase_value,
                  (SELECT COUNT(*) FROM transactions t
                    WHERE t.ticker = a.ticker AND t.profile_id = a.profile_id) AS txn_count,
                  (SELECT COALESCE(SUM(
                              CASE WHEN UPPER(COALESCE(t.transaction_type, 'BUY')) = 'BUY'
                                   THEN ABS(t.shares) ELSE -ABS(t.shares) END), 0)
                     FROM transactions t
                    WHERE t.ticker = a.ticker AND t.profile_id = a.profile_id) AS ledger_shares
             FROM all_account_info a
            WHERE a.quantity > 0"""
    ).fetchall()]

    managed_by_profile = {}
    changes = []
    for row in rows:
        ticker, profile_id = row["ticker"], row["profile_id"]
        quantity = _num_or_zero(row["quantity"])
        if profile_id not in managed_by_profile:
            managed_by_profile[profile_id] = _profile_is_positions_managed(profile_id, conn)
        managed = managed_by_profile[profile_id]
        working = (row["price_paid"], row["purchase_value"])
        broker = (row["broker_price_paid"], row["broker_purchase_value"])
        # What the basis would be if nothing had ever been frozen. A total that
        # disagrees with shares x price but still matches this was reported
        # that way by the source (E*TRADE's totals carry commissions its
        # per-share price does not), and there is nothing to bring it back to.
        reference = broker if managed else working

        def _frozen(price, total):
            if not _basis_total_is_stale(total, price, quantity, row["base_quantity"]):
                return False
            return None in reference or (
                abs(float(price) - float(reference[0])) > 1e-6
                or abs(float(total) - float(reference[1])) > 0.005
            )

        updates = {}

        if _frozen(row["original_price_paid"], row["original_purchase_value"]):
            ledger_covers = row["txn_count"] and (
                abs(_num_or_zero(row["ledger_shares"]) - quantity) <= _basis_share_tolerance(quantity)
            )
            refreshed = (
                _refresh_original_basis_from_transactions(ticker, profile_id, conn)
                if ledger_covers else {}
            )
            if refreshed.get("status") == "updated":
                updates["original_price_paid"] = refreshed["original_price_paid"]
                updates["original_purchase_value"] = refreshed["original_purchase_value"]
            elif not managed:
                if None not in working:
                    updates["original_price_paid"], updates["original_purchase_value"] = working
            else:
                original_price = float(row["original_price_paid"])
                held_then = (
                    float(row["original_purchase_value"]) / original_price
                    if original_price > 0 else 0.0
                )
                if quantity < held_then:
                    updates["original_purchase_value"] = round(quantity * original_price, 2)
                elif None not in broker:
                    updates["original_price_paid"], updates["original_purchase_value"] = broker

        # With no broker feed, broker_* is only ever a copy of the working basis.
        if not managed and None not in working and _frozen(*broker):
            updates["broker_price_paid"], updates["broker_purchase_value"] = working

        if not updates:
            continue
        conn.execute(
            f"UPDATE all_account_info SET {', '.join(f'{col} = ?' for col in updates)} "
            "WHERE ticker = ? AND profile_id = ?",
            (*updates.values(), ticker, profile_id),
        )
        changes.append({
            "profile_id": profile_id,
            "ticker": ticker,
            "before": {col: row[col] for col in updates},
            "after": updates,
        })

    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (_BASIS_TOTALS_REPAIR_KEY, json.dumps(changes)),
    )
    conn.commit()
    if changes:
        for profile_id in {change["profile_id"] for change in changes}:
            populate_holdings(profile_id)
        # Owner is a stored sum of its member accounts' basis totals.
        _auto_reconcile_owner()
    return len(changes)


def _refresh_drip_tracking_from_transactions(ticker, profile_id, conn):
    """Rebuild the holding's reinvestment tracking from DRIP BUY history.

    Broker position imports report current share counts but not how many of
    those shares came from reinvested dividends. The imported transaction
    history is the authoritative record of reinvestment, so when
    DRIP/reinvestment-tagged buys exist we recompute the two tracking columns
    from them. Sums every reinvestment buy ever recorded (lifetime), so the
    Holdings screen shows real DRIP shares/cash even for accounts whose
    quantities are managed by the broker feed.

    No-op when the ticker has no DRIP/reinvestment buys (so spreadsheet-sourced
    values and the forward-simulation path are left untouched) or when the
    position is no longer held.
    """
    row = conn.execute(
        "SELECT COALESCE(SUM(shares), 0) AS sh, "
        "       COALESCE(SUM(shares * COALESCE(price_per_share, 0)), 0) AS cash "
        "FROM transactions "
        "WHERE ticker = ? AND profile_id = ? AND transaction_type = 'BUY' "
        "AND (notes LIKE '%[DRIP]%' OR LOWER(COALESCE(notes, '')) LIKE '%reinvest%')",
        (ticker, profile_id),
    ).fetchone()
    drip_shares = float((row["sh"] if isinstance(row, dict) else row[0]) or 0)
    if drip_shares <= 1e-9:
        return  # no reinvestment history — leave existing values as-is
    drip_cash = float((row["cash"] if isinstance(row, dict) else row[1]) or 0)

    holding = conn.execute(
        "SELECT quantity FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    if not holding:
        return  # position fully sold — nothing on screen to annotate
    qty = float((holding["quantity"] if isinstance(holding, dict) else holding[0]) or 0)
    # A trimmed position can hold fewer shares than were ever reinvested; cap so
    # reinvested shares never exceed the shares actually on hand, scaling the
    # cash figure to match.
    if qty > 0 and drip_shares > qty:
        drip_cash *= qty / drip_shares
        drip_shares = qty

    conn.execute(
        "UPDATE all_account_info SET shares_bought_from_dividend = ?, "
        "total_cash_reinvested = ? WHERE ticker = ? AND profile_id = ?",
        (round(drip_shares, 6), round(drip_cash, 2), ticker, profile_id),
    )


def _rollup_transactions(ticker, profile_id, conn, reset_seed_premium=False, broker_baseline=None):
    """Recalculate all_account_info from transactions.

    BUY transactions add to a lot queue.
    SELL transactions consume lots using specific-lot allocations when stored
    in transaction_lot_allocations, otherwise falling back to FIFO.
    The remaining lots determine quantity, weighted-average price_paid, and
    purchase_value.  Realized gains are stored per-sell transaction and summed.

    `reset_seed_premium` drops the seed lot's stored original-cost premium, for
    when the user has repriced that lot themselves.

    `broker_baseline` (from _broker_holding_baseline, taken before a manual
    edit) keeps a broker positions file's share count in charge of the result.
    """
    _ensure_basis_columns(conn)
    order_by = _transaction_order_by(conn)
    rows = conn.execute(
        "SELECT id, transaction_type, shares, price_per_share, fees, transaction_date, notes "
        f"FROM transactions WHERE ticker = ? AND profile_id = ? ORDER BY {order_by}",
        (ticker, profile_id),
    ).fetchall()
    if not rows:
        if broker_baseline:
            _apply_broker_holding_baseline(conn, ticker, profile_id, broker_baseline, 0.0)
            conn.commit()
            populate_holdings(profile_id)
            populate_dividends(profile_id)
        return

    previous_income_row = conn.execute(
        "SELECT quantity, estim_payment_per_year FROM all_account_info WHERE ticker = ? AND profile_id = ?",
        (ticker, profile_id),
    ).fetchone()
    previous_quantity = (
        previous_income_row["quantity"] if isinstance(previous_income_row, dict) else previous_income_row[0]
    ) if previous_income_row else 0
    previous_annual_income = (
        previous_income_row["estim_payment_per_year"] if isinstance(previous_income_row, dict) else previous_income_row[1]
    ) if previous_income_row else 0

    def _val(r, key, idx):
        return r[key] if isinstance(r, dict) else r[idx]

    # Pre-load lot allocations for all sells in this ticker
    all_sell_ids = [
        _val(r, "id", 0)
        for r in rows
        if (_val(r, "transaction_type", 1) or "BUY").upper() == "SELL"
    ]
    alloc_map = _load_lot_alloc_map(conn, all_sell_ids)
    # Read before the rollup rewrites price_paid below, so this is the broker's
    # own basis for the position rather than one derived from the lots we are
    # about to rebuild.
    untracked_basis = _untracked_share_basis(conn, ticker, profile_id)

    # Build lot queue and compute realized gains
    lots = []  # each lot: { id, shares, cost_per_share (incl. fees), date }
    share_deficit = 0.0
    total_realized = 0
    earliest_buy = None

    for r in rows:
        txn_id = _val(r, "id", 0)
        txn_type = (_val(r, "transaction_type", 1) or "BUY").upper()
        shares = abs(float(_val(r, "shares", 2) or 0))
        price = _val(r, "price_per_share", 3) or 0
        fees = _val(r, "fees", 4) or 0
        tdate = _val(r, "transaction_date", 5)
        notes = _val(r, "notes", 6)

        if txn_type == "BUY":
            if share_deficit > 1e-9:
                covered = min(share_deficit, shares)
                share_deficit -= covered
                shares -= covered
            price, basis_unknown = _transfer_in_cost_per_share(
                txn_type, price, notes, untracked_basis
            )
            _apply_buy_to_lots(lots, shares, price, fees, txn_id=txn_id, txn_date=tdate,
                               basis_unknown=basis_unknown)
            if shares > 1e-9 and tdate and (earliest_buy is None or tdate < earliest_buy):
                earliest_buy = tdate
            # Clear any realized_gain on BUY rows
            conn.execute("UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,))
        elif _is_transfer_txn(notes):
            # Shares moved accounts, not sold: still consume the lots so the
            # remaining queue (and thus quantity/cost basis) stays accurate,
            # but don't record a realized gain/loss for a non-economic event.
            _, sell_remaining = _consume_sell_lots(lots, shares, alloc_map.get(txn_id))
            share_deficit += sell_remaining
            conn.execute("UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,))
        else:  # SELL
            sell_proceeds = (shares * price) - fees  # fees reduce proceeds
            unknown_out = [0.0]
            cost_of_sold, sell_remaining = _consume_sell_lots_with_fallback(
                lots,
                shares,
                alloc_map.get(txn_id),
                untracked_basis,
                unknown_out=unknown_out,
            )
            share_deficit += sell_remaining

            if unknown_out[0] > 1e-9:
                # Basis never established — see the SELL branch in
                # _refresh_transaction_realized_gains.
                conn.execute(
                    "UPDATE transactions SET realized_gain = NULL WHERE id = ?", (txn_id,)
                )
            else:
                realized = sell_proceeds - cost_of_sold
                total_realized += realized
                conn.execute("UPDATE transactions SET realized_gain = ? WHERE id = ?",
                             (round(realized, 2), txn_id))

    # Remaining lots = current position
    total_shares = sum(lot["shares"] for lot in lots) - share_deficit
    total_cost = sum(lot["shares"] * lot["cost_per_share"] for lot in lots)
    avg_price = total_cost / total_shares if total_shares else 0

    from datetime import date as _date

    if total_shares <= 1e-9:
        # Fully sold — remove the holding row entirely
        conn.execute(
            "DELETE FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        )
    else:
        # Get current_price so we can recompute value and G/L immediately
        cp_row = conn.execute(
            "SELECT current_price FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (ticker, profile_id),
        ).fetchone()
        if not cp_row:
            conn.execute(
                "INSERT INTO all_account_info (ticker, profile_id, import_date) VALUES (?, ?, ?)",
                (ticker, profile_id, _date.today().isoformat()),
            )
        cp = (cp_row["current_price"] if isinstance(cp_row, dict) else cp_row[0]) if cp_row else None
        if not cp and _is_bond_cusip(ticker):
            # Yahoo has no price for a bond, so until a positions file reports
            # one, value it at its most recent trade price from the broker.
            cp = _latest_trade_price(rows)
            if cp:
                conn.execute(
                    "UPDATE all_account_info SET current_price = ? WHERE ticker = ? AND profile_id = ?",
                    (cp, ticker, profile_id),
                )
        cur_val = round(total_shares * cp, 2) if cp else None
        gl = round(cur_val - total_cost, 2) if cur_val is not None else None
        gl_pct = round(gl / total_cost, 6) if gl is not None and total_cost > 0 else None

        # original_* is what was paid for the shares still held, so it follows
        # the lots; _original_basis_from_lots keeps it apart from the broker's
        # adjusted figure where the two genuinely differ.  broker_* mirrors the
        # broker's own reported basis, so refresh it here only for profiles
        # with no broker position feed, where the ledger is the authority.
        original_price, original_total, seed_premium = _original_basis_from_lots(
            conn, ticker, profile_id, rows, lots, total_shares, total_cost,
            reset_seed_premium=reset_seed_premium,
        )
        basis_sets = [
            "original_price_paid = ?",
            "original_purchase_value = ?",
            "original_seed_premium = ?",
        ]
        basis_values = [round(original_price, 4), round(original_total, 2), seed_premium]
        if not _profile_is_positions_managed(profile_id, conn):
            basis_sets += ["broker_price_paid = ?", "broker_purchase_value = ?"]
            basis_values += [round(avg_price, 4), round(total_cost, 2)]

        conn.execute(
            f"""UPDATE all_account_info
               SET quantity = ?, price_paid = ?, purchase_value = ?,
                   {', '.join(basis_sets)},
                   purchase_date = ?, base_quantity = ?, import_date = ?,
                   realized_gains = ?,
                   current_value = ?, gain_or_loss = ?,
                   gain_or_loss_percentage = ?, percent_change = ?
               WHERE ticker = ? AND profile_id = ?""",
            (round(total_shares, 6), round(avg_price, 4), round(total_cost, 2),
             *basis_values,
             earliest_buy, round(total_shares, 6), _date.today().isoformat(),
             round(total_realized, 2),
             cur_val, gl, gl_pct, gl_pct,
             ticker, profile_id),
        )
        _recompute_position_income_fields(
            conn,
            profile_id,
            ticker,
            previous_quantity=previous_quantity,
            previous_annual_income=previous_annual_income,
        )
        _refresh_drip_tracking_from_transactions(ticker, profile_id, conn)
    if broker_baseline:
        _apply_broker_holding_baseline(
            conn, ticker, profile_id, broker_baseline, max(0.0, total_shares),
        )
    conn.commit()
    populate_holdings(profile_id)
    populate_dividends(profile_id)


def _load_lot_alloc_map(conn, sell_ids):
    """Return {sell_txn_id: [{buy_txn_id, shares}, ...]} for the given sells."""
    alloc_map = {}
    if not sell_ids:
        return alloc_map

    placeholders = ",".join("?" * len(sell_ids))
    alloc_rows = conn.execute(
        f"SELECT sell_txn_id, buy_txn_id, shares FROM transaction_lot_allocations "
        f"WHERE sell_txn_id IN ({placeholders}) ORDER BY id",
        sell_ids,
    ).fetchall()
    for ar in alloc_rows:
        sid = ar["sell_txn_id"] if isinstance(ar, dict) else ar[0]
        bid = ar["buy_txn_id"] if isinstance(ar, dict) else ar[1]
        sh = ar["shares"] if isinstance(ar, dict) else ar[2]
        alloc_map.setdefault(sid, []).append({
            "buy_txn_id": bid,
            "shares": float(sh or 0),
        })
    return alloc_map


def _normalize_transaction_shares(raw_shares):
    """Store BUY/SELL quantities as a positive share count.

    Some broker screens display sells as negative quantities. The transaction
    type carries the direction in this app, so shares must remain positive.
    """
    try:
        shares = abs(float(raw_shares))
    except (TypeError, ValueError):
        raise ValueError("Shares is required")
    if shares <= 1e-9:
        raise ValueError("Shares must be greater than 0")
    return shares


def _count_full_proceeds_sells(conn, profile_ids):
    """Count sells whose realized gain is their entire proceeds.

    That is the fingerprint of a sale costed against nothing — a transferred-in
    lot priced at zero, or a lot queue that ran dry. It is deliberately not the
    same thing as `targets`, which is every position holding a sell: `targets`
    is what the replay has to walk to find out, and never shrinks, so it cannot
    tell anyone whether a repair is still outstanding. This can, which is what
    lets the Action Center item clear itself once the repair has run.

    A genuinely zero-basis sale looks identical from here, so this reports what
    to review rather than what is wrong.
    """
    ids = list(dict.fromkeys(int(p) for p in (profile_ids or []) if p is not None))
    if not ids:
        return {"count": 0, "proceeds": 0.0, "tickers": []}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT ticker, shares, price_per_share, fees, realized_gain
              FROM transactions
             WHERE profile_id IN ({placeholders})
               AND UPPER(COALESCE(transaction_type, '')) = 'SELL'
               AND realized_gain IS NOT NULL
               AND realized_gain > 0
               AND INSTR(LOWER(COALESCE(notes, '')), '[transfer') = 0""",
        ids,
    ).fetchall()
    count, proceeds_total, tickers = 0, 0.0, set()
    for r in rows:
        row = dict(r)
        proceeds = (
            float(row["shares"] or 0) * float(row["price_per_share"] or 0)
        ) - float(row["fees"] or 0)
        if proceeds <= 0:
            continue
        if abs(float(row["realized_gain"]) - proceeds) <= 0.01:
            count += 1
            proceeds_total += proceeds
            tickers.add(row["ticker"])
    return {
        "count": count,
        "proceeds": round(proceeds_total, 2),
        "tickers": sorted(tickers),
    }


def _missing_sale_positions(conn, profile_id, tickers=None):
    """Tickers whose ledger has unsold shares the account doesn't hold.

    Deleting a closed position's whole history and re-importing only its buys
    leaves exactly this: in a broker-fed account no holding (the positions
    file has none), and no realized gain (no sale), so the position shows up
    nowhere but Transaction History. Imports report it so it is caught then.
    """
    query = "SELECT * FROM transactions WHERE profile_id = ?"
    params = [profile_id]
    wanted = sorted({str(t or "").upper() for t in (tickers or []) if t})
    if tickers is not None:
        if not wanted:
            return []
        query += f" AND UPPER(ticker) IN ({','.join('?' * len(wanted))})"
        params.extend(wanted)
    query += f" ORDER BY {_transaction_order_by(conn)}"
    events = [dict(row) for row in conn.execute(query, params).fetchall()]
    return _mark_closed_position_events(
        events, [], _current_position_keys(conn, [profile_id]),
    )


def _missing_sale_message(missing_sales):
    """One plain-English sentence naming the positions with no sale on file."""
    if not missing_sales:
        return ""
    listed = ", ".join(
        f"{item['ticker']} ({item['shares']:g} shares)" for item in missing_sales[:8]
    )
    more = len(missing_sales) - 8
    if more > 0:
        listed += f", +{more} more"
    plural = len(missing_sales) != 1
    return (
        f"{'These positions have' if plural else 'This position has'} shares that were bought "
        f"but never sold, yet the account doesn't hold {'them' if plural else 'it'}: {listed}. "
        "The sale or transfer out that closed "
        f"{'them is' if plural else 'it is'} missing, so "
        f"{'they appear' if plural else 'it appears'} in neither Holdings nor realized gains. "
        "Re-import the broker transactions file that has the sale, or add it with "
        "+ Add Trade in Transaction History."
    )


def _close_on_or_before(ticker, day):
    """Closing price on `day`, or the last session before it."""
    try:
        start = (datetime.date.fromisoformat(day) - datetime.timedelta(days=10)).isoformat()
        end = (datetime.date.fromisoformat(day) + datetime.timedelta(days=1)).isoformat()
        frame = _chunked_yf_download(
            ticker, start=start, end=end, progress=False, auto_adjust=False,
        )
        if frame is None or frame.empty:
            return None
        closes = frame["Close"]
        if hasattr(closes, "columns"):
            closes = closes[closes.columns[0]]
        closes = pd.to_numeric(closes, errors="coerce").dropna()
        if closes.empty:
            return None
        return round(float(closes.iloc[-1]), 4)
    except Exception:
        return None


def _yahoo_split_history(ticker):
    """Yahoo's splits and monthly ranges for a ledger ticker, asked under Yahoo's spelling."""
    return split_check.yahoo_split_history(ticker, yahoo_symbol=_yahoo_symbol(ticker))


def _ledger_trade_prices(conn, ticker, profile_id, exclude_txn_id=None):
    """One account's priced BUY/SELL rows for a ticker, as split_check reads them."""
    rows = conn.execute(
        "SELECT id, transaction_date, price_per_share FROM transactions "
        "WHERE ticker = ? AND profile_id = ? "
        "AND UPPER(COALESCE(transaction_type, 'BUY')) IN ('BUY', 'SELL') "
        "AND COALESCE(price_per_share, 0) > 0",
        (ticker, profile_id),
    ).fetchall()
    return [
        {"date": row["transaction_date"], "price_per_share": row["price_per_share"]}
        for row in rows
        if exclude_txn_id is None or int(row["id"]) != int(exclude_txn_id)
    ]


def _holding_reference_price(conn, ticker, profile_id):
    """Today's price for a ticker, preferring this account's holding row."""
    row = conn.execute(
        "SELECT current_price FROM all_account_info "
        "WHERE ticker = ? AND COALESCE(current_price, 0) > 0 "
        "ORDER BY (profile_id = ?) DESC LIMIT 1",
        (ticker, profile_id),
    ).fetchone()
    return float(row[0]) if row else None


def _split_check_possible(txn_date):
    """False for a trade dated today or later, which no split can follow yet.

    Checked before asking Yahoo anything, so an ordinary same-day trade costs
    no lookup.
    """
    date_key = str(txn_date or "")[:10]
    return bool(date_key) and date_key < datetime.date.today().isoformat()






def _export_currency_context():
    currency = str(request.args.get("currency") or "USD").upper()
    if currency != "CAD":
        return {"currency": "USD", "rate": 1.0, "updated_at": None, "source": "Source data"}
    stored = _fx_settings()
    manual = _valid_fx_rate(stored.get("usd_cad_manual_rate"))
    live = _valid_fx_rate(stored.get("usd_cad_rate"))
    rate = manual or live
    if not rate:
        return {"currency": "USD", "rate": 1.0, "updated_at": None, "source": "Source data"}
    return {
        "currency": "CAD",
        "rate": rate,
        "updated_at": stored.get("usd_cad_manual_updated_at") if manual else stored.get("usd_cad_rate_updated_at"),
        "source": "Manual override" if manual else (stored.get("usd_cad_rate_source") or "Cached live rate"),
    }


def _convert_export_rows(rows, money_headers, fx):
    if fx["currency"] != "CAD":
        return rows
    converted = []
    for row in rows:
        next_row = dict(row)
        for header in money_headers:
            value = next_row.get(header)
            if value in (None, ""):
                continue
            try:
                next_row[header] = float(value) * fx["rate"]
            except (TypeError, ValueError):
                pass
        converted.append(next_row)
    return converted


def _add_export_info_sheet(wb, fx):
    from openpyxl.styles import Font
    ws = wb.create_sheet(title="Export Info", index=0)
    rows = [
        ("Export Currency", fx["currency"]),
        ("Source Currency", "USD"),
        ("USD/CAD Rate", fx["rate"] if fx["currency"] == "CAD" else ""),
        ("Rate Source", fx["source"]),
        ("Rate Last Updated", fx["updated_at"] or ""),
        ("Reimportable", "Yes" if fx["currency"] == "USD" else "No - report values were converted"),
    ]
    for row_index, (label, value) in enumerate(rows, 1):
        ws.cell(row=row_index, column=1, value=label).font = Font(bold=True)
        ws.cell(row=row_index, column=2, value=value)
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 34


_ACCOUNT_ACTIVITY_SHEET = "Account Activity"
_ACTIVITY_COVERAGE_SHEET = "Activity Coverage"




def _read_watchlist_rows():
    from watchlist_lists import ensure_watchlist_schema, export_rows
    conn = get_connection()
    try:
        ensure_watchlist_schema(conn)
        rows = export_rows(conn)
    except Exception:
        rows = []
    finally:
        conn.close()
    return rows


def _build_nav_coverage_payload(ticker_info, cache_key=None, use_cache=True):
    """Shared NAV accounting and benchmark-adjusted coverage payload.

    Coverage remains the income-sustainability screen. The raw accounting
    fields separately expose e = d - r = (NAV0 - NAVt) / NAV0 over the exact
    same price/distribution window, without applying the benchmark gate.
    """
    import yfinance as yf
    from datetime import datetime as _dt, timedelta as _td

    tickers = list(ticker_info.keys())
    bands = _nav_rule_bands()
    if isinstance(cache_key, tuple):
        cache_key = cache_key + ((
            bands["low_ratio"],
            bands["high_ratio"],
            bands["hard_decline_pct"],
            bands["hard_deficit_pct"],
        ),)
    if cache_key and use_cache:
        cached = _PORTFOLIO_COVERAGE_CACHE.get(cache_key)
        if cached and (time.time() - cached[0]) < _PORTFOLIO_SUMMARY_TTL_SEC:
            return cached[1]

    one_year_ago = (_dt.now() - _td(days=365)).strftime("%Y-%m-%d")
    results = []
    # Tickers whose price history Yahoo did not return on this pass. A blank
    # NAV score for one of these means the quote feed was down, not that the
    # holding is exempt from the test — and, critically, a payload containing
    # any of them must not be cached, or the outage outlives itself by the full
    # TTL. That is what pinned "--" on every NAV cell: one rate-limited run
    # cached 53 nulls and every later load was served from it in 70ms.
    unpriced = []
    # How many holdings actually reached a download. Needed to tell "the feed is
    # down" from "these few broker symbols are not Yahoo symbols" — see the note
    # in portfolio_summary_data.
    attempted = []

    def _price_outage(tk, nav_scope, info, benchmark=None, warning=None):
        unpriced.append(tk)
        row = {
            "ticker": tk,
            "coverage_ratio": None,
            "benchmark": benchmark,
            "nav_tested": False,
            "price_data_unavailable": True,
            "nav_erosion_scope": nav_scope,
            "nav_benchmark_override": info.get("nav_benchmark_override"),
        }
        if benchmark is not None:
            row["benchmark_valid"] = False
        if warning:
            row["warning"] = warning
        return row

    # One download per distinct benchmark, not one per holding that uses it.
    # Twelve SPY-benchmarked funds used to pull SPY twelve times; across a
    # 50-holding portfolio that is well over a hundred un-batched requests per
    # refresh, which is what provokes the Yahoo throttling that blanks this
    # whole screen. Fetching the full window once and letting the inner join in
    # _nav_align_series trim it to each fund's dates gives identical numbers.
    benchmark_history = {}

    def _benchmark_close(bench):
        if bench not in benchmark_history:
            series = None
            try:
                hist = _yf_ticker(bench).history(
                    start=one_year_ago, interval="1d", auto_adjust=True
                )
                if hist is not None and not hist.empty and "Close" in hist.columns:
                    cleaned = hist["Close"].dropna()
                    series = cleaned if not cleaned.empty else None
            except Exception:
                series = None
            benchmark_history[bench] = series
        return benchmark_history[bench]
    total_price_return_dollars = 0.0
    total_dist_dollars = 0.0
    accounting_start_nav_dollars = 0.0
    accounting_end_nav_dollars = 0.0
    accounting_distribution_dollars = 0.0
    up_recovery_weighted = 0.0
    up_capture_weighted = 0.0
    up_recovery_weight = 0.0

    for tk in tickers:
        info = ticker_info[tk]
        cur_price = info.get("current_price", 0.0)
        qty = info.get("quantity", 0.0)
        nav_scope = info.get("nav_erosion_scope", "auto")
        if not _should_test_nav_erosion(
            tk,
            info.get("description", ""),
            info.get("classification_type", ""),
            nav_scope,
        ):
            total_dist_dollars += max(0.0, float(info.get("annual_income") or 0.0))
            results.append({
                "ticker": tk,
                "coverage_ratio": None,
                "benchmark": None,
                "nav_tested": False,
                "nav_erosion_scope": nav_scope,
                "nav_benchmark_override": info.get("nav_benchmark_override"),
            })
            continue

        if cur_price <= 0:
            results.append({"ticker": tk, "coverage_ratio": None, "benchmark": None, "nav_tested": False})
            continue

        attempted.append(tk)
        try:
            yf_tk = _yf_ticker(tk)
            hist = yf_tk.history(start=one_year_ago, interval="1d", auto_adjust=False, actions=True)
            if hist.empty or len(hist) < 2:
                results.append(_price_outage(tk, nav_scope, info))
                continue

            close = hist["Close"].dropna()
            if len(close) < 2:
                results.append(_price_outage(tk, nav_scope, info))
                continue
            price_1yr_ago = float(close.iloc[0])
            cur_price = float(close.iloc[-1])
            if price_1yr_ago <= 0 or cur_price <= 0:
                results.append({"ticker": tk, "coverage_ratio": None, "benchmark": None, "nav_tested": False})
                continue

            fund_return = (cur_price - price_1yr_ago) / price_1yr_ago
            divs = yf_tk.dividends
            ttm_dist_yield, ttm_dist_per_share = _nav_distribution_yield_from_history(divs, cur_price, close)
            accounting = _nav_accounting_rates(
                price_1yr_ago,
                cur_price,
                ttm_dist_per_share,
            )
            annual_income = max(0.0, float(info.get("annual_income") or 0.0))
            current_value = max(0.0, float(info.get("current_value") or 0.0))
            estimated_annual_yield = annual_income / current_value if current_value > 0 else 0.0
            if estimated_annual_yield > ttm_dist_yield:
                ttm_dist_yield = estimated_annual_yield

            benchmark_override = (info.get("nav_benchmark_override") or "").strip().upper()
            benchmark = benchmark_override or _nav_benchmark_for_ticker(
                tk,
                info.get("description", ""),
                info.get("classification_type", ""),
            )
            benchmark_close = None
            aligned_benchmark = pd.DataFrame()
            try:
                benchmark_close, _ = _nav_compose_benchmark(
                    benchmark,
                    _benchmark_close,
                    anchor_series=close,
                )
                if benchmark_close is not None:
                    aligned_benchmark = _nav_align_series(
                        close.rename("fund"), benchmark_close.rename("benchmark")
                    )
            except Exception:
                pass
            if len(aligned_benchmark) < 2:
                results.append(_price_outage(
                    tk, nav_scope, info,
                    benchmark=benchmark,
                    warning=(
                        "Benchmark override did not return price history"
                        if benchmark_override
                        else f"{benchmark} did not return price history"
                    ),
                ))
                continue

            bench_start = float(aligned_benchmark["benchmark"].iloc[0])
            bench_end = float(aligned_benchmark["benchmark"].iloc[-1])
            if bench_start <= 0 or bench_end <= 0:
                results.append(_price_outage(
                    tk, nav_scope, info,
                    benchmark=benchmark,
                    warning=f"{benchmark} returned invalid price history",
                ))
                continue
            benchmark_return = (bench_end - bench_start) / bench_start

            numerator = _nav_erosion_numerator(fund_return, benchmark_return)
            coverage = round(numerator / ttm_dist_yield, 8) if ttm_dist_yield > 0 and numerator is not None else None
            price_change_pct = fund_return * 100
            relative_drag_pct = max(0.0, (benchmark_return - fund_return) * 100.0)
            severity = _nav_erosion_from_adjusted_ratio(
                coverage, price_change_pct=price_change_pct, **bands
            )
            up_market_recovery = _nav_up_market_recovery(
                aligned_benchmark["fund"], aligned_benchmark["benchmark"]
            )
            overall_erosion = _nav_overall_erosion_metrics(
                accounting["raw_nav_erosion_rate"],
                accounting["distribution_rate_on_starting_nav"],
                coverage,
                relative_drag_pct,
                up_market_recovery["up_market_recovery_score"],
            )

            results.append({
                "ticker": tk,
                "coverage_ratio": coverage,
                "price_change_pct": round(price_change_pct, 2),
                "relative_drag_pct": round(relative_drag_pct, 2),
                **accounting,
                **up_market_recovery,
                **overall_erosion,
                "accounting_start_nav": round(price_1yr_ago, 6),
                "accounting_end_nav": round(cur_price, 6),
                "accounting_distributions_per_share": round(ttm_dist_per_share, 6),
                "accounting_window_start": close.index[0].strftime("%Y-%m-%d"),
                "accounting_window_end": close.index[-1].strftime("%Y-%m-%d"),
                "nav_erosion_severity": severity,
                "benchmark": benchmark,
                "benchmark_valid": True,
                "nav_tested": coverage is not None,
                "nav_erosion_scope": nav_scope,
                "nav_benchmark_override": info.get("nav_benchmark_override"),
            })

            if qty > 0:
                accounting_start_nav_dollars += price_1yr_ago * qty
                accounting_end_nav_dollars += cur_price * qty
                accounting_distribution_dollars += ttm_dist_per_share * qty
                recovery_score = up_market_recovery["up_market_recovery_score"]
                if recovery_score is not None:
                    recovery_weight = price_1yr_ago * qty
                    up_recovery_weighted += recovery_score * recovery_weight
                    up_recovery_weight += recovery_weight
                    capture_pct = up_market_recovery["up_market_capture_pct"]
                    if capture_pct is not None:
                        up_capture_weighted += capture_pct * recovery_weight

            dist_dollars = ttm_dist_per_share * qty
            if dist_dollars > 0:
                erosion_dollars = (numerator or 0.0) * price_1yr_ago * qty
                total_dist_dollars += dist_dollars
                total_price_return_dollars += erosion_dollars

        except Exception:
            results.append(_price_outage(tk, nav_scope, info))

    # A handful of unlistable broker symbols must not suppress this profile's
    # cache forever; only a feed-wide failure is worth refusing to cache.
    price_feed_outage = bool(unpriced) and bool(attempted) and (
        len(unpriced) * 2 >= len(attempted)
    )

    agg_coverage = round(total_price_return_dollars / total_dist_dollars, 8) if total_dist_dollars > 0 else None
    aggregate_severity = _nav_aggregate_severity(agg_coverage, results, **bands)
    aggregate_accounting = _nav_accounting_rates(
        accounting_start_nav_dollars,
        accounting_end_nav_dollars,
        accounting_distribution_dollars,
    )
    aggregate_up_recovery = (
        round(up_recovery_weighted / up_recovery_weight, 1)
        if up_recovery_weight > 0 else None
    )
    aggregate_up_capture = (
        round(up_capture_weighted / up_recovery_weight, 1)
        if up_recovery_weight > 0 else None
    )
    aggregate_overall = _nav_overall_erosion_metrics(
        aggregate_accounting["raw_nav_erosion_rate"],
        aggregate_accounting["distribution_rate_on_starting_nav"],
        agg_coverage,
        up_market_recovery_score=aggregate_up_recovery,
    )
    payload = {
        "results": results,
        "aggregate_coverage": agg_coverage,
        "aggregate_severity": aggregate_severity,
        "aggregate_raw_nav_erosion_rate": aggregate_accounting["raw_nav_erosion_rate"],
        "aggregate_distribution_rate_on_starting_nav": aggregate_accounting["distribution_rate_on_starting_nav"],
        "aggregate_accounting_total_return_rate": aggregate_accounting["accounting_total_return_rate"],
        "aggregate_up_market_capture_pct": aggregate_up_capture,
        "aggregate_up_market_recovery_score": aggregate_up_recovery,
        "aggregate_raw_payout_gap_ratio": aggregate_overall["raw_payout_gap_ratio"],
        "aggregate_pre_recovery_nav_erosion_score": aggregate_overall["pre_recovery_nav_erosion_score"],
        "aggregate_up_market_recovery_credit_points": aggregate_overall["up_market_recovery_credit_points"],
        "aggregate_overall_nav_erosion_score": aggregate_overall["overall_nav_erosion_score"],
        "aggregate_overall_nav_erosion_severity": aggregate_overall["overall_nav_erosion_severity"],
        "accounting_window": "trailing_1_year",
        "accounting_scope": "nav_tested_holdings",
        "unpriced_tickers": unpriced,
        "price_feed_outage": price_feed_outage,
        "unresolved_symbols": [] if price_feed_outage else list(unpriced),
    }
    if cache_key and use_cache and not price_feed_outage:
        _PORTFOLIO_COVERAGE_CACHE[cache_key] = (time.time(), payload)
    return payload


_NAV_ASSESSMENT_CACHE = {}


def _nav_screen_market_history(ticker, start, end):
    """Existing opted-in Tiingo/Yahoo facade; split-only and cash-adjusted series.

    Close/Dividends are already restated by the facade to the same share basis.
    Do not apply Stock Splits again, or label this data as published fund NAV.
    """
    key = (ticker, start.isoformat(), end.isoformat())
    with _NAV_ASSESSMENT_PRICE_LOCK:
        lock = _NAV_ASSESSMENT_PRICE_LOCKS.setdefault(key, threading.Lock())
    with lock:
        cached = _NAV_ASSESSMENT_PRICE_CACHE.get(key)
        if cached and time.time()-cached[0] < 900:
            return cached[1]
        kwargs = {'end':(end+datetime.timedelta(days=1)).isoformat(), 'auto_adjust':False, 'actions':True}
        if start.year == 1900:
            kwargs['period'] = 'max'
        else:
            kwargs['start'] = (start-datetime.timedelta(days=10)).isoformat()
        frame = _yf_ticker(ticker).history(**kwargs)
        if frame is None or frame.empty or 'Close' not in frame:
            return None
        frame = frame.copy().sort_index()
        if frame.index.has_duplicates:
            raise ValueError('Duplicate closing-price observations; price screen withheld.')
        if (frame['Close'].dropna() <= 0).any():
            raise ValueError('Invalid closing prices; price screen withheld.')
        # Yahoo can append today's OHLC/volume with Close/Adj Close still NaN.
        # Retain real closes rather than discarding the entire historical series.
        # No price or return is invented for the unfinished observation.
        omitted = [day.strftime('%Y-%m-%d') for day in frame.index[frame['Close'].isna()]]
        priced = frame.loc[frame['Close'].notna()]
        if priced.empty:
            return None
        sources = frame.attrs.get('market_data_sources') or {}
        provider = sources.get(ticker) or ('tiingo_hybrid' if market_data_provider.tiingo_enabled() else 'yahoo')
        # Both providers supply Adj Close independently of raw cash accounting.
        # A missing payout column is unknown, never silently treated as zero.
        action_frame = frame.loc[frame.index <= priced.index[-1]]
        payouts = action_frame['Dividends'].copy() if 'Dividends' in action_frame else None
        if payouts is not None and 'Capital Gains' in frame:
            payouts = payouts + action_frame['Capital Gains']
        payload = {'basis':'split_adjusted_market_price', 'label':f'{provider.replace("_"," ").title()} closing prices and distributions',
                   'provider':provider, 'url':f'https://finance.yahoo.com/quote/{urllib.parse.quote(ticker)}/history/',
                   'fetched_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                   'prices':[{'date':day.strftime('%Y-%m-%d'),'close':float(value)} for day,value in priced['Close'].items()],
                   'omitted_price_dates':omitted,
                   'distributions':[{'date':day.strftime('%Y-%m-%d'),'amount':float(value)} for day,value in payouts.items() if pd.notna(value) and value != 0] if payouts is not None else [],
                   'distributions_complete':payouts is not None and not payouts.isna().any(),
                   'corporate_actions_resolved':'Stock Splits' in frame,
                   # Listed for sources that must not mix share bases (NEOS NAV rebuild).
                   'splits':[{'date':day.strftime('%Y-%m-%d'),'ratio':float(value)} for day,value in frame['Stock Splits'].items()
                             if pd.notna(value) and value not in (0, 1)] if 'Stock Splits' in frame else [],
                   'total_returns':{day.strftime('%Y-%m-%d'):float(value) for day,value in frame['Adj Close'].items() if pd.notna(value)} if 'Adj Close' in frame else {}}
        if payload['distributions_complete'] and payload['corporate_actions_resolved']:
            if len(_NAV_ASSESSMENT_PRICE_CACHE) > 300:
                _NAV_ASSESSMENT_PRICE_CACHE.clear()
            _NAV_ASSESSMENT_PRICE_CACHE[key] = (time.time(),payload)
        return payload


def _nav_assessment_source(ticker, guide, start, as_of):
    """Use actual published NAV. Unsupported adapters never fall back to Close."""
    key = (ticker, start.isoformat(), as_of.isoformat())
    cached = _NAV_ASSESSMENT_SOURCE_CACHE.get(key)
    if cached and time.time() - cached[0] < 900:
        return cached[1]
    source = None
    if _is_neos_fund(ticker):
        source = _neos_nav_assessment_source(ticker, start, as_of)
    elif ticker in {"TDAQ", "TSPY", "TDAX", "TMGN"}:
        payload = _fetch_tappalpha_public_payload(ticker)
        if not payload:
            return None
        inception = str((payload.get("fund") or {}).get("inception_date") or "")[:10]
        nav = [{"date": row.get("as_of_date"), "nav": row.get("nav")}
               for row in payload.get("chart", [])
               if not inception or str(row.get("as_of_date") or "")[:10] >= inception]
        distributions = [{"date": row.get("ex_date"), "amount": row.get("amount")}
                         for row in payload.get("distributions", [])]
        source = {"basis": "published_nav", "label": "TappAlpha published daily NAV",
                  "url": f"https://www.tappalphafunds.com/etfs/{ticker.lower()}",
                  "nav": nav, "distributions": distributions,
                  "distributions_complete": "distributions" in payload,
                  "distribution_source": "TappAlpha ex-date distribution history",
                  "corporate_actions_resolved": False, "splits": [],
                  "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
        try:
            actual_start = max(start.isoformat(), min(row["date"] for row in nav))
            actions = _yf_ticker(ticker).history(start=actual_start, end=(as_of + datetime.timedelta(days=1)).isoformat(),
                                               auto_adjust=False, actions=True)
            if actions is not None and not actions.empty and "Stock Splits" in actions.columns:
                source["splits"] = [{"date": day.strftime("%Y-%m-%d"), "ratio": float(ratio)}
                                    for day, ratio in actions["Stock Splits"].items() if float(ratio) != 0]
                source["corporate_actions_resolved"] = True
                source["adjustment_source"] = "Yahoo split actions; published NAV and distributions normalized per original share"
        except Exception:
            pass
        if not source["corporate_actions_resolved"]:
            source["limitation"] = "Published NAV is available; the share-adjustment check is unavailable. Assessment remains unconfirmed."
    elif guide["security_kind"] == "cef":
        # CEF NAV differs from its market price. Rights/issuance adjustments and
        # full distribution provenance must be resolved before economic claims.
        cef_period = "All" if start.year == 1900 else "5Y" if (as_of-start).days > 1000 else "3Y" if (as_of-start).days > 366 else "1Y"
        payload = _cefconnect_json(f"/api/v3/pricinghistory/{urllib.parse.quote(ticker)}/{cef_period}",
                                   f"assessment-nav:{ticker}:{cef_period}")
        data = payload.get("Data") or {}
        source = {"basis": "published_nav", "label": "CEFConnect reported NAV",
                  "url": f"https://www.cefconnect.com/fund/{ticker}",
                  "nav": [{"date": str(row.get("DataDate") or row.get("DataDateDisplay"))[:10], "nav": row.get("NAVData")}
                          for row in data.get("PriceHistory", []) if row.get("NAVData") is not None],
                  "distributions": [], "distributions_complete": False,
                  "corporate_actions_resolved": False,
                  "limitation": "Reported CEF NAV observed; full distributions and rights/share-issuance adjustments need verification.",
                  "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if source and source.get("corporate_actions_resolved"):
        _NAV_ASSESSMENT_SOURCE_CACHE[key] = (time.time(), source)
    return source


def _nav_assessment_inputs(conn, is_aggregate, profile_ids, tickers=None):
    """What the NAV assessment knows about each fund, read the Dashboard's way.

    Holdings supply type, value, income and the Include/Skip setting; stored
    fund data, strategy answers and saved references apply on every screen.
    `tickers` limits the result to those funds, adding any that are not held,
    so the NAV Erosion screens assess a fund exactly as the Dashboard does.
    Returns (info, saved reference choices, cash).
    """
    placeholders = ",".join("?" * len(profile_ids))
    rows = conn.execute(
        f"SELECT ticker, current_price, quantity, description, classification_type, estim_payment_per_year, "
        f"current_value, nav_erosion_scope, nav_benchmark_override FROM all_account_info "
        f"WHERE profile_id IN ({placeholders}) AND quantity > 0", profile_ids,
    ).fetchall()
    info = _ticker_info_from_holding_rows(rows)
    # The legacy coverage helper treats missing income as zero. Preserve
    # missingness for the current high-payout priority list instead.
    for holding in rows:
        if holding['estim_payment_per_year'] is None:
            info[str(holding['ticker']).strip().upper()]['annual_income'] = None
    if tickers is not None:
        info = {ticker: info.get(ticker) or {
            "current_price": 0.0, "quantity": 0.0, "description": "", "classification_type": "",
            "annual_income": None, "current_value": None, "nav_erosion_scope": "auto", "nav_benchmark_override": None,
        } for ticker in dict.fromkeys(str(t).strip().upper() for t in tickers)}
    for ticker, profile in _nav_security_profiles(conn, info).items():
        if ticker in info:
            info[ticker]["security_profile"] = profile
    for ticker, answer in _nav_strategy_answers(conn).items():
        if ticker in info:
            info[ticker]["strategy_answer"] = answer
    settings_key = _nav_reference_settings_key(is_aggregate, profile_ids)
    saved = conn.execute("SELECT value FROM settings WHERE key = ?", (settings_key,)).fetchone()
    choices = json.loads(saved[0]) if saved else {}
    cash_ids = _cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
    cash = conn.execute(f"SELECT SUM(cash_value) FROM profiles WHERE id IN ({','.join('?' * len(cash_ids))})", cash_ids).fetchone()[0]
    return info, choices, cash


def _nav_saved_reference_choices(saved):
    return {ticker: entry["choice"] for ticker, entry in (saved or {}).items()
            if isinstance(entry, dict) and "choice" in entry}


def _nav_reference_history(symbol, first, last, field, global_start, assessment_end):
    # Share one full-window download across funds, months and quarters.
    market = _nav_screen_market_history(symbol, min(global_start, first), assessment_end) or {}
    if field == "prices":
        series = {row["date"]: row["close"] for row in market.get("prices", [])}
    else:
        series = market.get("total_returns", {})
    return {day: value for day, value in series.items() if first <= datetime.date.fromisoformat(day) <= last}


def _run_nav_assessment(info, choices, cash, *, window="CUSTOM", start_date=None, as_of=None):
    """The one NAV assessment behind the Dashboard and both NAV Erosion screens."""
    as_of = as_of or datetime.date.today()
    global_start = datetime.date.fromisoformat(str(start_date)[:10]) if start_date else None

    def loader(field):
        def load(symbol, first, last):
            return _nav_reference_history(symbol, first, last, field, global_start or first, as_of)
        return load

    return build_nav_assessment(info, _nav_assessment_source, loader("total_returns"),
                                window=window, as_of=as_of, start_date=start_date, choices=choices, cash=cash,
                                market_loader=_nav_screen_market_history, price_loader=loader("prices"))


# NAV erosion findings the Dashboard verdict counts against a fund
# ("Holdings behind this reading"). NAV lag is deliberately not one of them.
def _nav_flagged_tickers(nav_payload):
    holdings = ((nav_payload or {}).get("verdict") or {}).get("holdings") or {}
    return {item["ticker"] for item in holdings.get("implicated") or [] if item.get("ticker")}


def _analytics_nav_assessment(is_aggregate, profile_ids, tickers, period):
    """The Dashboard's NAV assessment for the tickers on the Analytics list.

    Same inputs, saved references, date range and cache as /api/nav-assessment.
    When the list holds every current position it is the Dashboard's exact
    request, cash included, so the portfolio verdict matches too; a partial
    list leaves cash out, as the NAV Erosion Screener does.
    """
    conn = get_connection()
    try:
        placeholders = ",".join("?" * len(profile_ids))
        held = {str(row[0]).strip().upper() for row in conn.execute(
            f"SELECT DISTINCT ticker FROM all_account_info WHERE profile_id IN ({placeholders}) AND quantity > 0",
            profile_ids)}
        period_range = _nav_assessment_period_range(conn, profile_ids, period)
        info, choices, cash = _nav_assessment_inputs(conn, is_aggregate, profile_ids, tickers)
    finally:
        conn.close()
    # Tickers typed in but not held weigh nothing here, as in the Analytics grade;
    # a zero (not missing) value keeps the held funds' account shares exact.
    for ticker in info:
        if ticker not in held:
            info[ticker] = {**info[ticker], "current_value": 0.0}
    whole_portfolio = bool(held) and held <= set(info)
    payload = _cached_nav_assessment(profile_ids, is_aggregate, period_range["key"].upper(), period_range, info,
                                     _nav_saved_reference_choices(choices), cash if whole_portfolio else 0)
    return payload, whole_portfolio


def _analytics_nav_summary(payload, whole_portfolio):
    """What the Analytics screen shows from the shared NAV assessment."""
    return {
        "verdict": payload.get("verdict"),
        "results": [{
            "ticker": row["ticker"],
            "finding": row.get("finding"),
            "reference": (row.get("reference") or {}).get("selected"),
        } for row in payload.get("results") or []],
        "flagged": sorted(_nav_flagged_tickers(payload)),
        "requested_start": payload.get("requested_start"),
        "as_of": payload.get("as_of"),
        "period_label": payload.get("period_label"),
        "whole_portfolio": whole_portfolio,
    }


def _json_float(value):
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _ticker_research_kind(symbol, cef_row, holding=None, cef_universe=None):
    """Bucket a ticker for the research sheet without requiring a full scan."""
    if cef_row:
        return "cef"
    classification = str((holding or {}).get("classification_type") or "").strip().upper()
    description = str((holding or {}).get("description") or symbol).strip()
    description_upper = description.upper()
    if "CLOSED" in classification and "FUND" in classification:
        return "cef"
    if (
        "ETF" in classification
        or "EXCHANGE TRADED" in classification
        or " ETF" in f" {description_upper}"
        or description_upper.endswith("ETF")
    ):
        local_info = {"quoteType": "ETF"}
        kind = _classify_fund_kind(
            symbol,
            local_info,
            description,
            cef_universe=cef_universe or {},
        )
        return kind if kind not in (None, "other") else "etf"
    if classification in {"EQUITY", "STOCK", "COMMON STOCK"}:
        return "stock"
    try:
        import yfinance as yf
        info = _yf_ticker(symbol).info or {}
        name = info.get("longName") or info.get("shortName") or symbol
        kind = _classify_fund_kind(symbol, info, name, cef_universe=cef_universe or {})
        if kind in (None, "other"):
            return "stock"
        return kind
    except Exception:
        return "stock"


def _ticker_research_cached_nav(symbol, holding):
    """Reuse the Dashboard NAV result without making a sheet-open request wait on Yahoo."""
    _, profile_ids = get_profile_filter()
    if len(profile_ids) != 1:
        return None
    profile_id = profile_ids[0]
    wanted_scope = str((holding or {}).get("nav_erosion_scope") or "auto")
    wanted_benchmark = str((holding or {}).get("nav_benchmark_override") or "").strip().upper()
    newest = None
    for cache_key, cached in list(_PORTFOLIO_COVERAGE_CACHE.items()):
        if not isinstance(cache_key, tuple) or not cache_key or cache_key[0] != profile_id:
            continue
        try:
            cached_at, payload = cached
        except (TypeError, ValueError):
            continue
        if (time.time() - cached_at) >= _PORTFOLIO_SUMMARY_TTL_SEC:
            continue
        row = next((item for item in payload.get("results") or [] if item.get("ticker") == symbol), None)
        if not row:
            continue
        row_scope = str(row.get("nav_erosion_scope") or "auto")
        row_benchmark = str(row.get("nav_benchmark_override") or "").strip().upper()
        if row_scope != wanted_scope or row_benchmark != wanted_benchmark:
            continue
        if newest is None or cached_at > newest[0]:
            newest = (cached_at, dict(row))
    return newest[1] if newest else None


def _assess_etf_closure_risk_with_fallback(info, response):
    """Closure risk that backfills AUM/expense/inception from an official
    provider profile (e.g. NEOS Net Assets) when the market feed didn't supply
    them, so a fund with a blank Yahoo AUM can still be rated.

    Engages when either the market feed or an official issuer profile classifies
    the security as an ETF. Stocks and CEFs are never coerced into ETF ratings.
    """
    risk = _assess_etf_closure_risk(info)
    quote_type = (info.get("quoteType") or "").upper() if isinstance(info, dict) else ""
    total_assets = response.get("total_assets") if isinstance(response, dict) else None
    official_etf = (
        str(response.get("fund_type") or "").strip().upper() == "ETF"
        or str(response.get("legal_type") or "").strip().upper() == "EXCHANGE TRADED FUND"
    ) if isinstance(response, dict) else False
    official_provider = (
        bool(response.get("data_source"))
        and response.get("data_source") != "Yahoo Finance"
    ) if isinstance(response, dict) else False
    if (quote_type != "ETF" and not official_etf) or not total_assets:
        return risk
    if risk is not None and risk.get("tier") != "unknown" and not official_provider:
        return risk

    synthetic = dict(info)
    synthetic["quoteType"] = "ETF"
    synthetic["totalAssets"] = total_assets
    if response.get("expense_ratio_pct") is not None:
        # response ER is a percent (0.99); the assessor de-scales values >0.05.
        synthetic["annualReportExpenseRatio"] = response["expense_ratio_pct"]
    if response.get("inception_date") and (
        official_provider or not synthetic.get("fundInceptionDate")
    ):
        try:
            synthetic["fundInceptionDate"] = pd.Timestamp(response["inception_date"]).timestamp()
        except Exception:
            pass
    retry = _assess_etf_closure_risk(synthetic)
    if retry is not None and retry.get("tier") != "unknown":
        return retry
    return risk


def _attach_known_fund_assets(conn, rows):
    # The at-risk table is the only place this AUM is shown.
    symbols = [
        row.get("ticker")
        for row in rows or []
        if (row.get("safety_score_model") or row.get("score_model")) in {"fund", "option_income", "bdc"}
        and (row.get("safety_risk_level") or row.get("risk_level")) in {"High", "Elevated"}
    ]
    assets = _known_fund_assets(conn, symbols)
    for row in rows or []:
        symbol = str(row.get("ticker") or "").strip().upper()
        if symbol in assets:
            row["aum"] = assets[symbol]
    return rows


def _yf_close_series(raw, symbol=None):
    """Extract a numeric Close series from a yfinance frame."""
    if raw is None or getattr(raw, "empty", True):
        return None
    series = None
    if isinstance(raw.columns, pd.MultiIndex):
        if "Close" not in raw.columns.get_level_values(0):
            return None
        close_block = raw["Close"]
        if symbol and symbol in close_block.columns:
            series = close_block[symbol]
        elif close_block.shape[1]:
            series = close_block.iloc[:, 0]
    elif "Close" in raw.columns:
        series = raw["Close"]
    if series is None:
        return None
    series = pd.to_numeric(series, errors="coerce").dropna()
    return None if series.empty else series


def _request_grading_settings(payload=None):
    """The user's saved risk-grade formula (Settings > Grading & Signal Formulas).

    GET routes receive it as a JSON ``grading_settings`` query parameter and
    POST routes as a ``grading_settings`` body field. Missing or malformed
    input normalizes to the defaults, so older clients grade exactly as before.
    """
    from grading import normalize_grading_settings
    raw = payload.get("grading_settings") if isinstance(payload, dict) else None
    if raw is None:
        raw = request.args.get("grading_settings")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            raw = None
    return normalize_grading_settings(raw)
# ── Ticker Return Chart ───────────────────────────────────────────────────────

def _research_price_and_dividend_series(raw, dl_ticker):
    """Extract close and dividend Series from yfinance output, tolerating missing actions."""
    if isinstance(raw.columns, pd.MultiIndex):
        close_block = raw["Close"]
        close_col = close_block[dl_ticker] if dl_ticker in close_block.columns else close_block.iloc[:, 0]
        if "Dividends" in raw.columns.get_level_values(0):
            divs_block = raw["Dividends"]
            divs_col = divs_block[dl_ticker] if dl_ticker in divs_block.columns else divs_block.iloc[:, 0]
        else:
            divs_col = pd.Series(0.0, index=close_col.index)
    else:
        close_col = raw["Close"]
        divs_col = raw["Dividends"] if "Dividends" in raw.columns else pd.Series(0.0, index=close_col.index)

    if not isinstance(close_col, pd.Series):
        close_col = pd.Series(close_col) if hasattr(close_col, "__iter__") else pd.Series(dtype=float)
    else:
        close_col = close_col.squeeze()
        if not isinstance(close_col, pd.Series):
            close_col = pd.Series(dtype=float)

    if not isinstance(divs_col, pd.Series):
        divs_col = pd.Series(0.0, index=close_col.index)
    else:
        divs_col = divs_col.squeeze()
        if not isinstance(divs_col, pd.Series):
            divs_col = pd.Series(0.0, index=close_col.index)

    close_col = pd.to_numeric(close_col, errors="coerce").dropna()
    divs_col = pd.to_numeric(divs_col, errors="coerce").reindex(close_col.index, fill_value=0).fillna(0)
    return close_col, divs_col


def _research_clean_value(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if isinstance(value, (int, float)):
        if math.isnan(float(value)) or math.isinf(float(value)):
            return None
        return float(value)
    if hasattr(value, "item"):
        try:
            return _research_clean_value(value.item())
        except Exception:
            pass
    return value


def _research_info_value(info, *keys):
    for key in keys:
        value = _research_clean_value(info.get(key))
        if value not in (None, ""):
            return value
    return None


def _research_pct(value):
    value = _research_clean_value(value)
    if value is None:
        return None
    if isinstance(value, str):
        is_percent = "%" in value
        clean = re.sub(r"[^0-9.\-]", "", value)
        if not clean:
            return None
        if is_percent:
            return round(float(clean), 2)
        value = clean
    value = float(value)
    return round(value * 100, 2) if abs(value) <= 1 else round(value, 2)


def _research_money(value):
    value = _research_clean_value(value)
    if value is None:
        return None
    return round(float(value), 2)


def _research_expense_pct(*values):
    for value in values:
        value = _research_clean_value(value)
        if value is None:
            continue
        if isinstance(value, str):
            if "%" in value:
                return _research_pct(value)
            value = re.sub(r"[^0-9.\-]", "", value)
            if not value:
                continue
        value = float(value)
        return round(value * 100, 2) if abs(value) < 0.02 else round(value, 2)
    return None


def _research_adjusted_close_series(ticker, force_refresh=False):
    """Load a split/dividend-adjusted close series for a single ticker."""
    import warnings
    import yfinance as yf

    warnings.filterwarnings("ignore")

    symbol = (ticker or "").strip().upper()
    if not symbol:
        return None, symbol

    if not force_refresh:
        cached = _cache_get(
            _RESEARCH_RETURN_SERIES_CACHE,
            symbol,
            _RESEARCH_RETURN_SERIES_TTL_SEC,
        )
        if cached is not None:
            return cached

    dl_symbol = _yahoo_symbol_for_ticker(symbol)
    description = symbol
    try:
        yf_ticker = _yf_ticker(dl_symbol)
        info = _cached_yf_info(yf_ticker, dl_symbol)
        description = info.get("longName") or info.get("shortName") or info.get("displayName") or symbol
        info_symbol = (info.get("symbol") or "").upper()
        if info_symbol and info_symbol != dl_symbol:
            dl_symbol = info_symbol
    except Exception:
        pass

    try:
        raw = _chunked_yf_download(dl_symbol, period="max", auto_adjust=True, progress=False)
    except Exception:
        return None, description

    if raw is None or raw.empty:
        return None, description

    try:
        if isinstance(raw.columns, pd.MultiIndex):
            close = raw["Close"]
            if dl_symbol in close.columns:
                series = close[dl_symbol]
            else:
                series = close.iloc[:, 0]
        else:
            series = raw["Close"]
    except Exception:
        return None, description

    if not isinstance(series, pd.Series):
        series = pd.Series(series)
    series = series.dropna()
    series.index = pd.to_datetime(series.index)
    result = (series, description)
    _cache_set(_RESEARCH_RETURN_SERIES_CACHE, symbol, result)
    return result


RESEARCH_RISK_DEFAULT_PERIOD = "1y"


def _research_risk_profile(ticker, period=RESEARCH_RISK_DEFAULT_PERIOD):
    """Beta/alpha for the research screen, on the same regression as elsewhere.

    Sources every series through _research_adjusted_close_series, which is the
    screen's own cache — SPY and QQQ are hot after the first lookup, so this
    costs no extra Yahoo traffic per ticker.

    `period` matches the ETF Comparer's presets and defaults to 1Y, so the same
    fund reads the same on both screens at the same setting. MAX regresses the
    full overlapping history. The payload always reports `risk_window` so the UI
    can state the span instead of leaving two correct numbers looking
    contradictory.
    """
    blank = dict(_risk_profile(None, []), risk_window=None, risk_period=period)
    symbol = (ticker or "").strip().upper()
    if not symbol:
        return blank
    try:
        series, _description = _research_adjusted_close_series(symbol)
    except Exception:
        return blank
    if series is None or getattr(series, "empty", True):
        return blank
    series = _research_trim_to_period(series, period)
    if getattr(series, "empty", True):
        return blank

    benchmarks = []
    for benchmark_symbol in ("SPY", "QQQ"):
        # Regressing SPY on SPY is a true but useless beta 1.00 / alpha 0.00;
        # leave the benchmark itself out so it falls through to the other one.
        if benchmark_symbol == symbol:
            continue
        try:
            benchmark_series, _ = _research_adjusted_close_series(benchmark_symbol)
        except Exception:
            continue
        if benchmark_series is not None and not getattr(benchmark_series, "empty", True):
            benchmark_series = _research_trim_to_period(benchmark_series, period)
            if not getattr(benchmark_series, "empty", True):
                benchmarks.append((benchmark_symbol, benchmark_series))

    profile = _risk_profile(series, benchmarks)
    window = None
    if profile.get("beta_benchmark"):
        try:
            overlap = series.index.intersection(
                dict(benchmarks)[profile["beta_benchmark"]].index
            )
            if len(overlap):
                window = {
                    "start": pd.Timestamp(overlap[0]).strftime("%Y-%m-%d"),
                    "end": pd.Timestamp(overlap[-1]).strftime("%Y-%m-%d"),
                    "observations": int(len(overlap)),
                }
        except Exception:
            window = None
    return dict(profile, risk_window=window, risk_period=period)


def _research_window_return(series, start_dt, annualize=False):
    if series is None or series.empty:
        return None
    # A window's return is measured from the close held going into it: the
    # last close on or before its start, as the comparer charts and
    # StockAnalysis do. Starting at the first close after it dropped the
    # window's first session (YTD from the Jan 2 close read COWS +25.58%
    # against +26.26% from Dec 31). A start before the first observation
    # (inception) still begins at that observation.
    start = pd.Timestamp(start_dt)
    clean = series.dropna()
    prior = clean.loc[clean.index <= start]
    window = clean.loc[clean.index >= prior.index[-1]] if len(prior) else clean.loc[clean.index >= start]
    if len(window) < 2:
        return None
    base = float(window.iloc[0])
    if base <= 0:
        return None
    end_value = float(window.iloc[-1])
    if annualize:
        elapsed_days = max((window.index[-1] - window.index[0]).days, 0)
        years = elapsed_days / 365.25
        if years <= 0:
            return None
        value = float(((end_value / base) ** (1 / years) - 1) * 100)
    else:
        value = float((end_value / base - 1) * 100)
    if math.isnan(value) or math.isinf(value):
        return None
    return round(value, 2)


def _research_period_return_rows(series, benchmark_series):
    if series is None or series.empty:
        return []

    end_dt = series.index.max()
    windows = [
        ("1 Month", pd.DateOffset(months=1)),
        ("YTD", "ytd"),
        ("1 Year", pd.DateOffset(years=1)),
        ("5 Years", pd.DateOffset(years=5)),
        ("10 Years", pd.DateOffset(years=10)),
        ("Inception", "inception"),
    ]

    primary_inception = series.index.min()
    has_benchmark = benchmark_series is not None and not benchmark_series.empty
    benchmark_inception = benchmark_series.index.min() if has_benchmark else None

    # Use the later inception so both series cover the same comparison window
    common_inception = primary_inception
    if benchmark_inception is not None and benchmark_inception > common_inception:
        common_inception = benchmark_inception

    rows = []
    for label, offset in windows:
        if offset == "inception":
            start_dt = common_inception
        elif offset == "ytd":
            start_dt = pd.Timestamp(year=end_dt.year, month=1, day=1)
        else:
            start_dt = end_dt - offset

        if offset not in ("inception", "ytd") and start_dt < common_inception:
            rows.append({"label": label, "ticker_return": None, "benchmark_return": None})
        else:
            rows.append({
                "label": label,
                "ticker_return": _research_window_return(series, start_dt),
                "benchmark_return": _research_window_return(benchmark_series, start_dt) if has_benchmark else None,
            })
    return rows


def _research_multi_period_return_rows(series_by_symbol, common_window=True, include_inception=True, include_stock_long_windows=False, annualize_long_windows=False):
    valid_series = {
        symbol: series
        for symbol, series in series_by_symbol.items()
        if series is not None and not series.empty
    }
    if not valid_series:
        return []

    windows = [
        ("1 Month", pd.DateOffset(months=1)),
        ("YTD", "ytd"),
        ("1 Year", pd.DateOffset(years=1)),
        ("5 Years", pd.DateOffset(years=5)),
        ("10 Years", pd.DateOffset(years=10)),
    ]
    if include_stock_long_windows:
        windows.extend([
            ("15 Years", pd.DateOffset(years=15)),
            ("20 Years", pd.DateOffset(years=20)),
        ])
    if include_inception:
        windows.append(("Inception", "inception"))

    rows = []
    if common_window:
        end_dt = min(series.index.max() for series in valid_series.values())
        common_inception = max(series.index.min() for series in valid_series.values())

        for label, offset in windows:
            if offset == "inception":
                start_dt = common_inception
            elif offset == "ytd":
                start_dt = pd.Timestamp(year=end_dt.year, month=1, day=1)
            else:
                start_dt = end_dt - offset

            if offset != "inception" and start_dt < common_inception:
                returns = {symbol: None for symbol in valid_series}
            else:
                annualize = annualize_long_windows and label not in ("1 Month", "YTD")
                returns = {
                    symbol: _research_window_return(series.loc[series.index <= end_dt], start_dt, annualize=annualize)
                    for symbol, series in valid_series.items()
                }
            rows.append({"label": label, "returns": returns})
        return rows

    for label, offset in windows:
        returns = {}
        for symbol, series in valid_series.items():
            end_dt = series.index.max()
            inception = series.index.min()
            if offset == "inception":
                start_dt = inception
            elif offset == "ytd":
                start_dt = pd.Timestamp(year=end_dt.year, month=1, day=1)
            else:
                start_dt = end_dt - offset

            if offset != "inception" and start_dt < inception:
                returns[symbol] = None
            else:
                annualize = annualize_long_windows and label not in ("1 Month", "YTD")
                returns[symbol] = _research_window_return(series.loc[series.index <= end_dt], start_dt, annualize=annualize)
        rows.append({"label": label, "returns": returns})
    return rows


def _research_multi_return_summary(symbols, rows):
    one_year = next((row for row in rows if row["label"] == "1 Year"), None)
    ranked = [
        (symbol, one_year["returns"].get(symbol))
        for symbol in symbols
        if one_year and one_year.get("returns", {}).get(symbol) is not None
    ]
    if not ranked:
        return None

    ranked.sort(key=lambda item: item[1], reverse=True)
    best_symbol, best_return = ranked[0]
    if len(ranked) == 1:
        return f"In the past year, {best_symbol} returned a total of {best_return:.2f}%."

    last_symbol, last_return = ranked[-1]
    return (
        f"In the past year, {best_symbol} had the highest total return at {best_return:.2f}%, "
        f"compared with {last_symbol}'s {last_return:.2f}%."
    )


def _research_approx_yield(ticker):
    """Estimate annualized yield from the last 3 months of distributions (1 month fallback)."""
    try:
        import yfinance as yf
        import datetime
        t = _yf_ticker(ticker)
        divs = t.dividends
        if divs is None or divs.empty:
            return None
        divs = divs[divs > 0].dropna()
        if divs.empty:
            return None
        divs.index = divs.index.tz_localize(None) if divs.index.tz else divs.index
        cutoff_3m = datetime.datetime.now() - datetime.timedelta(days=92)
        cutoff_1m = datetime.datetime.now() - datetime.timedelta(days=31)
        recent_3m = divs[divs.index >= cutoff_3m]
        recent_1m = divs[divs.index >= cutoff_1m]
        price = None
        info = t.fast_info
        try:
            price = float(info.last_price)
        except Exception:
            pass
        if not price or price <= 0:
            return None
        if not recent_3m.empty:
            annualized = float(recent_3m.sum()) * 4
            months_used = 3
        elif not recent_1m.empty:
            annualized = float(recent_1m.sum()) * 12
            months_used = 1
        else:
            return None
        return {"yield_pct": round(annualized / price * 100, 2), "months_used": months_used}
    except Exception:
        return None


def _research_return_summary(ticker, benchmark, rows, yield_info=None):
    one_year = next((row for row in rows if row["label"] == "1 Year"), None)
    if one_year and one_year["ticker_return"] is not None:
        period_label = "In the past year"
        t_ret = one_year["ticker_return"]
        b_ret = one_year.get("benchmark_return")
    else:
        inception = next((row for row in rows if row["label"] == "Inception"), None)
        if not inception or inception["ticker_return"] is None:
            return None
        period_label = "Since inception"
        t_ret = inception["ticker_return"]
        b_ret = inception.get("benchmark_return")

    yield_suffix = ""
    if yield_info:
        yield_suffix = f" with an approximate yield of {yield_info['yield_pct']:.2f}%"

    if b_ret is None:
        return f"{period_label}, {ticker} returned a total of {t_ret:.2f}%{yield_suffix}."

    diff = t_ret - b_ret
    if abs(diff) < 0.25:
        relation = "roughly matched"
    elif diff > 0:
        relation = "slightly higher than" if diff < 2 else "higher than"
    else:
        relation = "slightly lower than" if diff > -2 else "lower than"

    return (
        f"{period_label}, {ticker} returned a total of {t_ret:.2f}%{yield_suffix}, "
        f"which is {relation} {benchmark}'s {b_ret:.2f}% return."
    )


def _derive_legal_type(quote_type, summary, fund_overview, type_disp, name=None, industry=None):
    overview_legal = (fund_overview or {}).get("legalType") if isinstance(fund_overview, dict) else None
    if overview_legal:
        return overview_legal
    summary_l = (summary or "").lower()
    name_l = (name or "").lower()
    industry_l = (industry or "").lower()
    if "business development company" in summary_l or " bdc" in summary_l or name_l.endswith(" bdc"):
        return "Business Development Company"
    if "closed ended" in summary_l or "closed-end fund" in summary_l or "closed end fund" in summary_l:
        return "Closed-End Fund"
    if "reit" in industry_l or "real estate investment trust" in summary_l or "reit" in summary_l.split() or " reit " in f" {summary_l} ":
        return "Real Estate Investment Trust"
    if quote_type == "ETF":
        return "Exchange Traded Fund"
    if quote_type == "MUTUALFUND":
        return "Mutual Fund"
    if "exchange traded fund" in summary_l or "exchange-traded fund" in summary_l:
        return "Exchange Traded Fund"
    if "open ended" in summary_l or "open-end mutual fund" in summary_l:
        return "Mutual Fund"
    return type_disp or None


def _research_html_text(fragment):
    """Convert a small HTML fragment to normalized visible text."""
    from html import unescape

    value = re.sub(r"(?is)<(script|style).*?</\1>", " ", str(fragment or ""))
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", unescape(value)).strip()


def _research_html_table_rows(fragment):
    """Extract header/data cell text without requiring an HTML parser dependency."""
    rows = []
    for row_html in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", str(fragment or "")):
        cells = [
            _research_html_text(cell)
            for cell in re.findall(r"(?is)<t[hd]\b[^>]*>(.*?)</t[hd]>", row_html)
        ]
        if any(cells):
            rows.append(cells)
    return rows


def _xfunds_http_get(session, url, *, params=None, accept="text/html,*/*"):
    headers = {**_XFUNDS_HTTP_HEADERS, "Accept": accept}
    for attempt in range(2):
        try:
            response = session.get(url, params=params, headers=headers, timeout=12)
            if response.status_code == 429 and attempt == 0:
                time.sleep(1)
                continue
            if response.status_code != 200:
                return None
            return response
        except Exception:
            return None
    return None


def _xfunds_live_rows(session, post_id, table_type):
    response = _xfunds_http_get(
        session,
        _XFUNDS_LIVE_DATA_URL,
        params={"type": table_type, "post_id": str(post_id)},
        accept="application/json,*/*",
    )
    if response is None:
        return []
    try:
        payload = response.json()
    except Exception:
        try:
            payload = json.loads(response.text or "{}")
        except Exception:
            return []
    return _research_html_table_rows(payload.get("html", ""))


def _xfunds_label_map(rows):
    result = {}
    for row in rows:
        if len(row) < 2:
            continue
        label = re.sub(r"\*+", "", row[0]).strip().lower()
        result[label] = row[-1].strip()
    return result


def _xfunds_map_value(values, *label_prefixes):
    prefixes = tuple(str(prefix).strip().lower() for prefix in label_prefixes)
    for label, value in (values or {}).items():
        if label.startswith(prefixes) and value not in (None, "", "-", "-%"):
            return value
    return None


def _xfunds_money(value):
    if value in (None, "", "-", "—"):
        return None
    text = str(value).strip().replace(",", "")
    match = re.search(r"(-?[0-9]+(?:\.[0-9]+)?)\s*([kmbt]?)", text, re.I)
    if not match:
        return None
    multiplier = {"": 1, "k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12}.get(match.group(2).lower(), 1)
    try:
        return round(float(match.group(1)) * multiplier, 2)
    except (TypeError, ValueError):
        return None


def _fetch_xfunds_etf_profile(ticker, session=None, use_cache=True):
    """Fetch official XFUNDS research fields, leaving Yahoo to fill only gaps."""
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker or not _is_xfunds_fund(ticker):
        return None

    def _stale_xfunds_profile():
        stale = _load_persisted_market_payload("xfunds", ticker, "research")
        if stale is not None:
            if use_cache:
                _cache_set(_XFUNDS_RESEARCH_CACHE, ticker, dict(stale))
            return dict(stale)
        return None

    if use_cache:
        cached = _cache_get(_XFUNDS_RESEARCH_CACHE, ticker, _XFUNDS_RESEARCH_TTL_SEC)
        if cached is not None:
            return dict(cached)
        persisted = _load_persisted_market_payload(
            "xfunds", ticker, "research", ttl=_XFUNDS_RESEARCH_TTL_SEC
        )
        if persisted is not None:
            _cache_set(_XFUNDS_RESEARCH_CACHE, ticker, dict(persisted))
            return dict(persisted)

    session = session or requests.Session()
    source_url = f"{_XFUNDS_BASE_URL}/{ticker.lower()}/"
    page_response = _xfunds_http_get(session, source_url)
    if page_response is None:
        return _stale_xfunds_profile()
    page_html = page_response.text or ""
    if "Page Not Found" in page_html or "data-twm-type" not in page_html:
        return _stale_xfunds_profile()

    post_id = _xfunds_page_post_id(page_html)
    if not post_id:
        return _stale_xfunds_profile()

    fund_info = _xfunds_label_map(_xfunds_live_rows(session, post_id, "fund-info-table"))
    daily_nav = _xfunds_label_map(_xfunds_live_rows(session, post_id, "daily-nav-table"))

    holdings_url = (
        f"{_XFUNDS_BASE_URL}/wp-content/uploads/data/"
        f"TidalFG_Holdings_{ticker}.csv"
    )
    holdings_response = _xfunds_http_get(session, holdings_url, accept="text/csv,*/*")
    holdings, holdings_meta = _xfunds_holdings_from_csv(
        holdings_response.text if holdings_response is not None else ""
    )

    official_ticker = (_xfunds_map_value(fund_info, "ticker") or holdings_meta.get("ticker") or "").upper()
    if official_ticker and official_ticker != ticker:
        return _stale_xfunds_profile()

    summary = _xfunds_page_section(page_html, "Fund Summary", max_paragraphs=2)
    objective = _xfunds_page_section(page_html, "Fund Objective", max_paragraphs=2)
    future_schedule = _xfunds_distribution_schedule_from_page(page_html)
    schedule_frequency = None
    if future_schedule:
        schedule_frequency = _infer_dividend_frequency_from_dates(
            [row["ex_dividend_date"] for row in future_schedule]
        )
    frequency_code = schedule_frequency or _xfunds_distribution_frequency_from_page(page_html)
    distribution_rate = _research_pct(_xfunds_map_value(fund_info, "distribution rate"))
    sec_yield = _research_pct(_xfunds_map_value(fund_info, "30 day sec yield", "30-day sec yield"))
    net_assets = holdings_meta.get("net_assets") or _xfunds_money(_xfunds_map_value(daily_nav, "net assets"))

    profile = {
        "name": _xfunds_page_name(page_html),
        "fund_type": "ETF",
        "description": summary or objective,
        "objective": objective or summary,
        "issuer": "XFUNDS by Nicholas Wealth",
        "legal_type": "Exchange Traded Fund",
        "expense_ratio_pct": _research_expense_pct(_xfunds_map_value(fund_info, "expense ratio")),
        "total_assets": net_assets,
        "total_assets_label": "Net Assets",
        "price": _xfunds_money(_xfunds_map_value(daily_nav, "closing price")),
        "nav_price": _xfunds_money(_xfunds_map_value(daily_nav, "nav")),
        "nav_label": "NAV",
        "inception_date": _xfunds_iso_date(_xfunds_map_value(fund_info, "fund inception", "inception")),
        "dividend_frequency": {
            "D": "Daily", "W": "Weekly", "M": "Monthly", "Q": "Quarterly",
            "SA": "Semi-Annual", "A": "Annual",
        }.get(frequency_code),
        "future_distribution_schedule": future_schedule,
        "estimated_yield_pct": distribution_rate,
        "distribution_rate_pct": distribution_rate,
        "sec_30_day_yield_pct": sec_yield,
        "target_yield_label": "Distribution Rate",
        "top_holdings": holdings,
        "holdings_as_of": holdings_meta.get("as_of"),
        "source_url": source_url,
        "data_source": "XFUNDS",
    }
    if distribution_rate is not None or sec_yield is not None:
        profile["yield_source"] = "XFUNDS"

    useful_fields = (
        "name", "description", "expense_ratio_pct", "total_assets",
        "nav_price", "inception_date", "top_holdings",
    )
    if not any(_research_has_value(profile.get(field)) for field in useful_fields):
        return _stale_xfunds_profile()
    _cache_set(_XFUNDS_RESEARCH_CACHE, ticker, dict(profile))
    _persist_market_payload("xfunds", ticker, "research", dict(profile))
    return profile


def _fetch_neos_etf_profile(ticker):
    """Official fund profile from neosfunds.com for NEOS funds.

    Returns a partial profile dict; any field the page no longer exposes comes
    back as None, so the caller keeps the Yahoo value for that field. Returns
    None entirely when the page can't be fetched or no longer looks like a NEOS
    fund page (site redesign / soft 404) — the caller then uses Yahoo for
    everything. This is the "fall back to Yahoo if the HTML changes" guarantee.
    """
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    url = f"https://neosfunds.com/{ticker.lower()}/"
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "PortfolioTrackingClient/1.0"})
        resp.raise_for_status()
    except Exception:
        return None

    # neosfunds.com is UTF-8; decode explicitly so smart quotes in the objective
    # survive (requests' charset guess otherwise mangles them to U+FFFD).
    html = resp.content.decode("utf-8", errors="replace")

    # Bail to Yahoo if this no longer looks like a NEOS fund page.
    if "fund-details-table-sizing" not in html and "NEOS" not in html.upper():
        return None

    net_assets = _neos_detail_value(html, "Net Assets")
    expense = (_neos_detail_value(html, "Total Annual Fund Operating Expenses")
               or _neos_detail_value(html, "Management Fee"))
    frequency = _neos_detail_value(html, "Distribution Frequency")
    dist_rate = _neos_stat_value(html, "Distribution Rate")
    sec_yield = _neos_stat_value(html, "30-Day SEC Yield")

    inception_raw = _neos_detail_value(html, "Fund Inception")
    inception_iso = None
    if inception_raw:
        # The 4-column row can leak the next label, so pull just the date.
        dm = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", inception_raw)
        inception_iso = (
            f"{dm.group(3)}-{int(dm.group(1)):02d}-{int(dm.group(2)):02d}" if dm else inception_raw
        )

    objective = None
    mo = re.search(r"Investment Objective:\s*</h3>\s*<p[^>]*>(.*?)</p>", html, flags=re.IGNORECASE | re.DOTALL)
    if mo:
        objective = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", mo.group(1))).strip()
        objective = (objective.replace("“", '"').replace("”", '"')
                     .replace("‘", "'").replace("’", "'")) or None

    name = None
    if objective:
        nm = re.search(r"The\s+(NEOS\b.*?ETF)\b", objective)
        if nm:
            name = nm.group(1).strip()

    # If nothing meaningful parsed, treat as a miss so Yahoo stays authoritative.
    if not any((net_assets, expense, frequency, dist_rate, sec_yield, inception_iso, objective)):
        return None

    return {
        "name": name,
        "fund_type": "ETF",
        "description": objective,
        "objective": objective,
        "issuer": "NEOS Investments",
        "legal_type": "Exchange Traded Fund",
        "expense_ratio_pct": _research_expense_pct(expense),
        "total_assets": _vistashares_money(net_assets),
        "total_assets_label": "Net Assets",
        "inception_date": inception_iso,
        "dividend_frequency": frequency.title() if frequency else None,
        "estimated_yield_pct": _research_pct(dist_rate),
        "distribution_rate_pct": _research_pct(dist_rate),
        "sec_30_day_yield_pct": _research_pct(sec_yield),
        "target_yield_label": "Distribution Rate",
        "source_url": url,
        "data_source": "NEOS Investments",
    }


def _neos_fund_facts_batch(tickers, timeout_sec=8):
    """``_neos_official_fund_facts`` for every NEOS ticker, fetched in parallel.

    Warm calls are dictionary reads. A cold call is one page per fund, bounded
    by ``timeout_sec`` so a slow issuer site can't stall the caller; any fund
    that doesn't answer in time is simply absent and keeps its existing figure.
    """
    from concurrent.futures import (
        ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeout,
    )

    symbols = sorted({
        str(t or "").strip().upper()
        for t in (tickers or [])
        if _is_neos_fund(str(t or ""))
    })
    if not symbols:
        return {}
    out = {}
    pool = ThreadPoolExecutor(max_workers=min(6, len(symbols)))
    try:
        futures = {pool.submit(_neos_official_fund_facts, s): s for s in symbols}
        try:
            for fut in as_completed(futures, timeout=timeout_sec):
                try:
                    facts = fut.result()
                except Exception:
                    facts = None
                if facts and facts.get("assets"):
                    out[futures[fut]] = facts
        except FuturesTimeout:
            pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return out


def _overlay_neos_fund_facts(fund_facts, tickers):
    """Put neosfunds.com AUM / expense / inception over catalog fund facts.

    ``fund_facts`` is the ``{ticker: {"assets", "exp_ratio"}}`` shape from
    ``_etf_provider_fund_facts``. NEOS rows gain ``inception_date`` and a
    ``source`` so the closure rating can apply its new-fund grace period and
    say where the AUM came from.
    """
    merged = dict(fund_facts or {})
    for ticker, official in _neos_fund_facts_batch(tickers).items():
        row = dict(merged.get(ticker) or {})
        row["assets"] = official["assets"]
        if official.get("exp_ratio") is not None:
            row["exp_ratio"] = official["exp_ratio"]
        row["inception_date"] = official.get("inception_date")
        row["source"] = official.get("source")
        merged[ticker] = row
    return merged


def _fetch_tappalpha_etf_profile(ticker, use_cache=True):
    """Official TappAlpha research facts, with stale last-success fallback."""
    ticker = (ticker or "").strip().upper()
    if not ticker or not _is_tappalpha_fund(ticker):
        return None

    if use_cache:
        cached = _cache_get(
            _TAPPALPHA_RESEARCH_CACHE, ticker, _TAPPALPHA_RESEARCH_TTL_SEC
        )
        if cached is not None:
            return dict(cached)
        persisted = _load_persisted_market_payload(
            "tappalpha", ticker, "research", ttl=_TAPPALPHA_RESEARCH_TTL_SEC
        )
        if persisted is not None:
            _cache_set(_TAPPALPHA_RESEARCH_CACHE, ticker, dict(persisted))
            return dict(persisted)

    payload = _fetch_tappalpha_public_payload(ticker, use_cache=use_cache)
    if not payload:
        stale = _load_persisted_market_payload("tappalpha", ticker, "research")
        return dict(stale) if stale is not None else None

    fund = payload.get("fund") or {}
    latest = payload.get("latest") or payload.get("data") or {}
    holdings = []
    holdings_as_of = None
    for row in payload.get("holdings") or []:
        weight = _json_float(row.get("weight"))
        name = str(row.get("security_name") or "").strip()
        symbol = str(row.get("security_ticker") or row.get("security_id") or "").strip()
        if not name or weight is None:
            continue
        holdings.append({
            "symbol": symbol or name,
            "name": name,
            "weight_pct": round(weight, 2),
        })
        holdings_as_of = holdings_as_of or row.get("as_of_date")
        if len(holdings) >= 25:
            break

    distribution_rate = _json_float(latest.get("distribution_rate"))
    sec_yield = _json_float(latest.get("sec_yield_30day"))
    trailing_yield = _json_float(latest.get("trailing_12mo_yield"))
    frequency = str(latest.get("distribution_frequency") or "").strip()
    source_url = f"https://www.tappalphafunds.com/etfs/{ticker.lower()}"
    profile = {
        "name": fund.get("name") or latest.get("fund_name"),
        "fund_type": "ETF",
        "description": fund.get("investment_objective") or latest.get("investment_objective"),
        "objective": fund.get("investment_objective") or latest.get("investment_objective"),
        "issuer": "TappAlpha",
        "category": "Derivative Income",
        "legal_type": "Exchange Traded Fund",
        "expense_ratio_pct": _research_expense_pct(
            fund.get("net_expense_ratio"),
            fund.get("gross_expense_ratio"),
            latest.get("gross_expense_ratio"),
        ),
        "total_assets": _research_money(latest.get("net_assets")),
        "total_assets_label": "Net Assets",
        "price": _research_money(latest.get("market_price")),
        "nav_price": _research_money(latest.get("nav")),
        "nav_label": "NAV",
        "inception_date": fund.get("inception_date") or latest.get("inception_date"),
        "dividend_frequency": frequency.title() if frequency else None,
        "estimated_yield_pct": distribution_rate or trailing_yield,
        "distribution_rate_pct": distribution_rate,
        "sec_30_day_yield_pct": sec_yield,
        "trailing_12mo_yield_pct": trailing_yield,
        "target_yield_label": "Distribution Rate" if distribution_rate is not None else "Trailing 12-Month Yield",
        "top_holdings": holdings,
        "holdings_as_of": holdings_as_of,
        "as_of_date": latest.get("as_of_date"),
        "source_url": source_url,
        "data_source": "TappAlpha",
        "yield_source": "TappAlpha",
    }
    useful = (
        "name", "description", "expense_ratio_pct", "total_assets",
        "nav_price", "inception_date", "top_holdings",
    )
    if not any(_research_has_value(profile.get(field)) for field in useful):
        return None
    _cache_set(_TAPPALPHA_RESEARCH_CACHE, ticker, dict(profile))
    _persist_market_payload("tappalpha", ticker, "research", dict(profile))
    return profile


def _research_has_value(value):
    return value not in (None, "", [])


def _fetch_provider_etf_profile(ticker, response):
    """Try official issuer/provider pages when the market-data feed is sparse."""
    provider_hints = " ".join(str(response.get(k) or "") for k in ("name", "issuer", "data_source"))
    fetchers = []
    is_xfunds = _is_xfunds_fund(ticker, provider_hints)
    if is_xfunds:
        fetchers.append(_fetch_xfunds_etf_profile)
    if _is_neos_fund(ticker, provider_hints):
        fetchers.append(_fetch_neos_etf_profile)
    if _is_tappalpha_fund(ticker, provider_hints):
        fetchers.append(_fetch_tappalpha_etf_profile)
    if _is_quantify_fund(ticker, provider_hints):
        fetchers.append(_fetch_quantify_etf_profile)
    if _is_tuttle_capital_fund(ticker, provider_hints):
        fetchers.append(_fetch_income_blast_etf_profile)
    if "vistashares" in provider_hints.lower():
        fetchers.append(_fetch_vistashares_etf_profile)
    if not is_xfunds:
        fetchers.append(_fetch_income_blast_etf_profile)
        fetchers.append(_fetch_vistashares_etf_profile)

    seen = set()
    for fetcher in fetchers:
        if fetcher in seen:
            continue
        seen.add(fetcher)
        profile = fetcher(ticker)
        if profile:
            return profile
    return None


def _nav_benchmark_overrides():
    try:
        import json as _json
        now = time.time()
        cached = _NAV_BENCHMARK_OVERRIDE_CACHE
        if cached.get("data") is not None and (now - float(cached.get("ts") or 0)) < 60:
            return cached.get("data") or {}
        conn = get_connection()
        row = conn.execute("SELECT value FROM settings WHERE key = 'nav_benchmark_overrides'").fetchone()
        conn.close()
        raw = _json.loads(row["value"]) if row and row["value"] else {}
        data = {
            str(k).strip().upper(): str(v).strip().upper()
            for k, v in raw.items()
            if str(k).strip() and str(v).strip()
        }
        _NAV_BENCHMARK_OVERRIDE_CACHE.update({"ts": now, "data": data})
        return data
    except Exception:
        _NAV_BENCHMARK_OVERRIDE_CACHE.update({"ts": time.time(), "data": {}})
        return {}


def _nav_benchmark_for_ticker(ticker, name="", category=""):
    """Best-effort benchmark for underlying-adjusted NAV erosion."""
    override = _nav_benchmark_overrides().get(str(ticker or "").upper())
    return override or _nav_benchmark_builtin(ticker, name, category)


def _nav_benchmark_builtin(ticker, name="", category=""):
    """The built-in benchmark mapping, ignoring saved overrides."""
    t = str(ticker or "").upper()
    text = f"{name or ''} {category or ''}".lower()
    direct = {
        "QQQI": "QQQ", "GPIQ": "QQQ", "XQQI": "QQQ", "KQQQ": "QQQ", "TDAQ": "QQQ", "TDAX": "QQQ",
        "TQQY": "QQQ", "QDTE": "QQQ", "QYLD": "QQQ", "JEPQ": "QQQ",
        "SPYI": "SPY", "GPIX": "SPY", "SPYH": "SPY", "XSPI": "SPY", "TSPY": "SPY",
        "TSYX": "SPY", "XDTE": "SPY", "DIVO": "SPY", "JEPI": "SPY", "XYLD": "SPY",
        "IWMI": "IWM", "RDTE": "IWM", "RYLD": "IWM",
        "BTCI": "BTC-USD", "BLOX": "BTC-USD",
        "ISBG": "BTC-USD+GLD", "ISSB": "SPY+BTC-USD",
        "BITY": "BTC-USD", "XBCI": "BTC-USD",
        "ETTY": "ETH-USD", "ETHI": "ETH-USD", "ETHY": "ETH-USD", "NEHI": "ETH-USD",
        "SOL": "SOL-USD", "SOLM": "SOL-USD", "SOLY": "SOL-USD",
        "IAUI": "GLD", "KGLD": "GLD", "GLDN": "GLD",
        "KSLV": "SLV", "SLVX": "SLV", "SLJY": "SLV",
        "MLPI": "AMLP",
        "KCOP": "CPER",
        "XLEI": "XLE", "NUKX": "NLR", "WEPN": "ITA",
        "OVL": "SPY", "SEPI": "SPY",
        "CSHI": "BIL", "BIL": "BIL", "SGOV": "BIL", "SHV": "BIL",
        "PFFA": "PFF",
        "PBDC": "BIZD", "BIZD": "BIZD",
        "TSLY": "TSLA", "TSLP": "TSLA", "TSMY": "TSLA",
        "NVDY": "NVDA", "NVDP": "NVDA",
        "CONY": "COIN", "MSTY": "MSTR", "AMZY": "AMZN", "MSFO": "MSFT",
        "APLY": "AAPL", "GOOY": "GOOG", "GOOP": "GOOG", "GPTY": "GOOG",
        "FBY": "META", "NFLY": "NFLX", "DISO": "DIS", "PYPY": "PYPL",
        "SQY": "SQ", "AMDY": "AMD", "JPMO": "JPM", "PLTY": "PLTR",
        "SMCY": "SMCI", "GMEY": "GME", "MARO": "MARA", "MRNY": "MRNA",
        "SNOY": "SNOW", "XOMO": "XOM", "OARK": "ARKK",
    }
    bdc_tickers = {
        "ARCC", "MAIN", "OBDC", "BXSL", "HTGC", "GBDC", "FDUS", "CSWC",
        "FSK", "OCSL", "TCPC", "TPVG", "PSEC", "NMFC", "TSLX", "BDC",
        "HRZN", "GLAD", "GAIN", "SAR", "CGBD", "CCAP", "TRIN", "RWAY",
    }
    if t in direct:
        return direct[t]
    if t in bdc_tickers or "bdc" in text or "business development" in text:
        return "BIZD"
    if "nasdaq" in text or "qqq" in text:
        return "QQQ"
    if "s&p 500" in text or "s&p" in text or "spy" in text:
        return "SPY"
    if "russell 2000" in text or "small cap" in text:
        return "IWM"
    if "dow jones" in text or " dow " in f" {text} ":
        return "DIA"
    if "msci eafe" in text or "eafe" in text or "international" in text:
        return "EFA"
    if "emerging market" in text:
        return "EEM"
    if "bitcoin" in text or "btc" in text:
        return "BTC-USD"
    if "ethereum" in text or "ether" in text:
        return "ETH-USD"
    if "solana" in text:
        return "SOL-USD"
    if "crypto" in text:
        return "BTC-USD"
    if "gold" in text:
        return "GLD"
    if "silver" in text:
        return "SLV"
    if "copper" in text:
        return "CPER"
    if "mlp" in text or "energy infrastructure" in text:
        return "AMLP"
    if "semiconductor" in text or "semiconductors" in text:
        return "SOXX"
    if "preferred" in text or "preferreds" in text:
        return "PFF"
    if "treasury bill" in text or "t-bill" in text or "cash" in text:
        return "BIL"
    if "treasury" in text and ("long" in text or "20+" in text):
        return "TLT"
    if "treasury" in text or "bond" in text or "fixed income" in text:
        return "BND"
    if "nuclear" in text or "uranium" in text:
        return "NLR"
    if "defense" in text or "aerospace" in text or "weapon" in text:
        return "ITA"
    if "energy" in text or "oil" in text:
        return "XLE"
    if "real estate" in text or "reit" in text:
        return "VNQ"
    if "financial" in text or "bank" in text:
        return "XLF"
    if "healthcare" in text or "health care" in text:
        return "XLV"
    if "utility" in text or "utilities" in text:
        return "XLU"
    return "SPY"


def _nav_benchmark_parts(benchmark):
    parts = [
        p.strip().upper()
        for p in str(benchmark or "").replace("/", "+").split("+")
        if p.strip()
    ]
    return parts or ["SPY"]


def _nav_compose_benchmark(label, fetch_part, anchor_series=None):
    """Build a single close series for a benchmark label, which may be ``A+B``.

    ``fetch_part`` returns a close series for one symbol, or None. Returns
    ``(series, reason)``; ``series`` is None when the label has no usable history
    and ``reason`` is the phrase that completes "<label> ...".
    """
    parts = _nav_benchmark_parts(label)
    usable = []
    missing = []
    for part in parts:
        try:
            close = fetch_part(part)
        except Exception:
            close = None
        if close is None:
            missing.append(part)
            continue
        close = pd.to_numeric(pd.Series(close), errors="coerce").dropna()
        if len(close) >= 2:
            usable.append(close.rename(part))
        else:
            missing.append(part)
    if not usable:
        return None, "has no usable price history"
    if missing:
        return None, f"is missing usable history for {', '.join(missing)}"
    if len(usable) == 1:
        return usable[0].rename(label), None
    alignment_series = list(usable)
    if anchor_series is not None:
        alignment_series.append(pd.Series(anchor_series).rename("__fund_anchor__"))
    aligned = _nav_align_series(*alignment_series)
    if len(aligned) < 2:
        return None, "has no overlapping history across its parts"
    component_columns = [series.name for series in usable]
    composite = pd.Series(1.0, index=aligned.index, dtype=float)
    for col in component_columns:
        component_start = float(aligned[col].iloc[0])
        if component_start <= 0:
            return None, "has an invalid starting price"
        composite = composite + (aligned[col] / component_start - 1.0)
    return composite.rename(label), None


def _merge_nav_benchmark_overrides(pairs):
    """Persist explicit screener benchmark picks so Settings and Dashboard agree."""
    incoming = {
        str(ticker).strip().upper(): str(benchmark).strip().upper()
        for ticker, benchmark in (pairs or {}).items()
        if str(ticker).strip() and str(benchmark).strip()
    }
    if not incoming:
        return
    current = dict(_nav_benchmark_overrides())
    changed = False
    for ticker, benchmark in incoming.items():
        if current.get(ticker) != benchmark:
            current[ticker] = benchmark
            changed = True
    if not changed:
        return
    import json as _json
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        ("nav_benchmark_overrides", _json.dumps(current, separators=(",", ":"), sort_keys=True)),
    )
    conn.commit()
    conn.close()
    _NAV_BENCHMARK_OVERRIDE_CACHE.update({"ts": 0, "data": {}})
    _PORTFOLIO_COVERAGE_CACHE.clear()


def _nav_align_series(*series):
    named = []
    for i, s in enumerate(series):
        if s is None:
            return pd.DataFrame()
        clean = _nav_date_indexed_series(s)
        if clean is None or clean.empty:
            return pd.DataFrame()
        named.append(clean.rename(getattr(s, "name", None) or f"s{i}"))
    return pd.concat(named, axis=1, join="inner").dropna()


def _nav_benchmark_close_from_df(close_df, benchmark, fallback_close):
    parts = _nav_benchmark_parts(benchmark)
    series = []
    try:
        for part in parts:
            if part in close_df.columns:
                s = close_df[part].dropna()
                if len(s) >= 2:
                    series.append(s.rename(part))
        if not series:
            return fallback_close
        if len(series) == 1:
            return series[0]
        alignment_series = list(series)
        if fallback_close is not None:
            alignment_series.append(pd.Series(fallback_close).rename("__fund_anchor__"))
        aligned = _nav_align_series(*alignment_series)
        if len(aligned) < 2:
            return fallback_close
        composite = 1.0
        for col in [item.name for item in series]:
            start = float(aligned[col].iloc[0])
            if start <= 0:
                return fallback_close
            composite = composite + (aligned[col] / start - 1.0)
        composite.name = benchmark
        return composite
    except Exception:
        return fallback_close


def _is_nav_erosion_candidate(ticker, name="", category=""):
    """True only for products where structural NAV decay is plausible.

    Plain equities and broad/dividend/growth ETFs can underperform, but that is
    not NAV erosion in the income-fund sense.
    """
    t = str(ticker or "").upper()
    text = f"{name or ''} {category or ''}".lower()
    safe_plain_tickers = {
        "SCHD", "SCHG", "SCHB", "SCHF", "SCHX", "VOO", "VTI", "VT", "QQQ",
        "QQQM", "SPY", "IVV", "IWM", "DIA", "VIG", "DGRO", "VYM", "HDV",
        "PBDC", "BIZD", "ARCC", "MAIN", "OBDC",
        "BXSL", "HTGC", "GBDC", "FDUS", "CSWC", "FSK", "OCSL", "TCPC",
        "TPVG", "PSEC", "NMFC", "TSLX", "BDC", "HRZN", "GLAD", "GAIN",
        "SAR", "CGBD", "CCAP", "TRIN", "RWAY",
    }
    if t in safe_plain_tickers:
        return False
    known_risky = {
        "DIVO", "JEPI", "JEPQ", "QQQI", "SPYI", "TSPY", "TDAQ", "XQQI",
        "IWMI", "SPYH", "CSHI", "KQQQ", "TQQY", "QDTE", "XDTE", "RDTE",
        "QYLD", "XYLD", "RYLD",
        "BTCI", "KYLD", "BLOX", "ISBG", "ISSB", "BITY", "XBCI",
        "ETTY", "ETHI", "ETHY", "NEHI", "SOL", "SOLM", "SOLY", "TSYX", "TDAX", "BNDI",
        "IAUI", "KGLD", "KCOP", "YQQQ",
        "ULTY", "ULTI", "YMAX", "YMAG", "YBIT", "BIGY", "FIVY", "LFGY", "SLTY",
        "TSLY", "NVDY", "CONY", "MSTY", "AMZY", "MSFO", "APLY", "GOOY", "FBY",
        "NFLY", "DISO", "PYPY", "SQY", "AMDY", "OARK", "MRNY", "SNOY", "JPMO",
        "BABO", "TSMY", "PLTY", "FIAT", "GMEY", "MARO", "CRSH", "ABNY", "SMCY",
        "METY", "TSLP", "NVDP", "QQQY", "JEPY", "IWMY", "PFFA",
        "FEPI", "AIPI", "CEPI", "GIF", "TLDR", "ATCL",
        "GIAX", "FIAX", "FIZY", "WEPN", "NUKX", "GLDN", "SLVX", "SLJY",
        "XLEI", "CHPY", "GPTY", "GOOP", "WNTR", "BEGS", "OVL", "SEPI",
    }
    risky_markers = (
        "yieldmax", "single stock", "synthetic", "ultra option income",
        "ultra income", "2x", "leveraged", "daily target", "daily leveraged",
        "defiance", "rex shares", "graniteshares yieldboost",
    )
    option_markers = (
        "covered call", "buywrite", "buy-write", "option income",
        "options income", "option strategy", "option premium", "premium income",
        "high income", "daily income", "enhanced income", "boosted",
        "hedged equity income", "income max", "incomemax",
    )
    return (
        t in known_risky
        or any(marker in text for marker in risky_markers)
        or any(marker in text for marker in option_markers)
    )


def _should_test_nav_erosion(ticker, name="", category="", scope="auto"):
    scope = str(scope or "auto").strip().lower()
    if scope == "test":
        return True
    if scope == "skip":
        return False
    return _is_nav_erosion_candidate(ticker, name, category)


def _nav_erosion_numerator(fund_return, benchmark_return):
    """Only count the fund's own price decay, not benchmark underperformance.

    Benchmark is a gate: if the underlying market is down too, the fund's price
    decline is not treated as structural NAV erosion.
    """
    if fund_return is None or benchmark_return is None:
        return None
    if fund_return >= 0 or benchmark_return < 0:
        return 0.0
    return abs(fund_return)


def _nav_accounting_rates(start_nav, end_nav, distributions):
    """Return the exact per-share NAV accounting identity on one basis.

    e is positive when raw NAV fell, d is distributions divided by starting
    NAV, and r is the distribution-inclusive total return. No benchmark gate
    is applied here; that belongs only to the separate coverage calculation.
    """
    empty = {
        "raw_nav_erosion_rate": None,
        "distribution_rate_on_starting_nav": None,
        "accounting_total_return_rate": None,
    }
    try:
        start = float(start_nav)
        end = float(end_nav)
        paid = float(distributions or 0.0)
    except (TypeError, ValueError):
        return empty
    if start <= 0 or not all(math.isfinite(value) for value in (start, end, paid)):
        return empty

    distribution_rate = paid / start
    raw_erosion_rate = (start - end) / start
    total_return_rate = (end - start + paid) / start
    return {
        "raw_nav_erosion_rate": raw_erosion_rate,
        "distribution_rate_on_starting_nav": distribution_rate,
        "accounting_total_return_rate": total_return_rate,
    }


def _nav_up_market_recovery(
    fund_close,
    benchmark_close,
    min_up_periods=5,
    full_confidence_periods=20,
):
    """Measure price recovery on benchmark up days, excluding distributions.

    The capture ratio compares the fund's average daily share-price return with
    the benchmark's average daily price return on days when the benchmark rose.
    A short history receives proportionally less scoring weight until it reaches
    ``full_confidence_periods`` qualifying observations.
    """
    empty = {
        "up_market_capture_pct": None,
        "up_market_positive_rate_pct": None,
        "up_market_observations": 0,
        "up_market_recovery_confidence": 0.0,
        "up_market_recovery_score": None,
    }
    aligned = _nav_align_series(
        pd.Series(fund_close).rename("fund"),
        pd.Series(benchmark_close).rename("benchmark"),
    )
    if len(aligned) < 2:
        return empty

    returns = aligned[["fund", "benchmark"]].pct_change(fill_method=None).dropna()
    up_periods = returns[returns["benchmark"] > 0]
    observations = int(len(up_periods))
    if observations == 0:
        return empty

    benchmark_mean = float(up_periods["benchmark"].mean())
    fund_mean = float(up_periods["fund"].mean())
    if benchmark_mean <= 0 or not all(
        math.isfinite(value) for value in (benchmark_mean, fund_mean)
    ):
        return {**empty, "up_market_observations": observations}

    capture_pct = fund_mean / benchmark_mean * 100.0
    positive_rate_pct = float((up_periods["fund"] > 0).mean()) * 100.0
    confidence = min(1.0, observations / max(1, int(full_confidence_periods)))
    recovery_score = None
    if observations >= max(1, int(min_up_periods)):
        recovery_score = min(1.0, max(0.0, capture_pct) / 100.0) * confidence * 100.0

    return {
        "up_market_capture_pct": round(capture_pct, 1),
        "up_market_positive_rate_pct": round(positive_rate_pct, 1),
        "up_market_observations": observations,
        "up_market_recovery_confidence": round(confidence, 4),
        "up_market_recovery_score": (
            round(recovery_score, 1) if recovery_score is not None else None
        ),
    }


def _nav_overall_erosion_metrics(
    raw_erosion_rate,
    distribution_rate,
    benchmark_coverage,
    relative_drag_pct=0.0,
    up_market_recovery_score=None,
):
    """Combine erosion warnings and a bounded price-recovery credit.

    The score is historical for the selected window, not a forecast. Positive
    raw erosion is required; when NAV did not fall, the overall score is zero.
    A 50% raw NAV decline or 50-point relative drag maps to 100, while the raw
    payout gap (e / d) and benchmark-gated coverage retain their natural 0–1
    scales. Price capture in up markets can reduce the raw-loss warning by at
    most 75%, but it cannot reduce benchmark-confirmed coverage or relative drag.
    """
    empty = {
        "raw_payout_gap_ratio": None,
        "pre_recovery_nav_erosion_score": None,
        "recovery_adjusted_raw_score": None,
        "up_market_recovery_credit_points": None,
        "overall_nav_erosion_score": None,
        "overall_nav_erosion_severity": None,
    }
    try:
        erosion = float(raw_erosion_rate)
    except (TypeError, ValueError):
        return empty
    if not math.isfinite(erosion):
        return empty

    try:
        dist_rate = float(distribution_rate)
    except (TypeError, ValueError):
        dist_rate = 0.0
    try:
        coverage = float(benchmark_coverage)
    except (TypeError, ValueError):
        coverage = 0.0
    try:
        drag_pct = float(relative_drag_pct)
    except (TypeError, ValueError):
        drag_pct = 0.0
    try:
        recovery_score = float(up_market_recovery_score)
        if not math.isfinite(recovery_score):
            recovery_score = None
    except (TypeError, ValueError):
        recovery_score = None

    coverage = coverage if math.isfinite(coverage) else 0.0
    drag_pct = drag_pct if math.isfinite(drag_pct) else 0.0

    if erosion <= 0:
        raw_gap = 0.0 if dist_rate > 0 else None
        return {
            "raw_payout_gap_ratio": raw_gap,
            "pre_recovery_nav_erosion_score": 0.0,
            "recovery_adjusted_raw_score": 0.0,
            "up_market_recovery_credit_points": 0.0,
            "overall_nav_erosion_score": 0.0,
            "overall_nav_erosion_severity": "Low",
        }

    raw_gap = erosion / dist_rate if dist_rate > 0 else None
    raw_components = [erosion / 0.50]
    if raw_gap is not None:
        raw_components.append(max(0.0, raw_gap))
    raw_warning = max(raw_components)
    benchmark_warning = max(max(0.0, coverage), max(0.0, drag_pct) / 50.0)
    pre_recovery_warning = max(raw_warning, benchmark_warning)

    recovery_fraction = (
        min(1.0, max(0.0, recovery_score) / 100.0)
        if recovery_score is not None
        else 0.0
    )
    adjusted_raw_warning = min(1.0, raw_warning) * (1.0 - 0.75 * recovery_fraction)
    score = round(min(1.0, max(adjusted_raw_warning, benchmark_warning)) * 100.0, 1)
    pre_recovery_score = round(min(1.0, pre_recovery_warning) * 100.0, 1)
    adjusted_raw_score = round(min(1.0, adjusted_raw_warning) * 100.0, 1)
    recovery_credit = round(
        max(0.0, min(1.0, raw_warning) - min(1.0, adjusted_raw_warning)) * 100.0,
        1,
    )
    severity = "Low" if score <= 25 else "Medium" if score <= 75 else "High"
    return {
        "raw_payout_gap_ratio": raw_gap,
        "pre_recovery_nav_erosion_score": pre_recovery_score,
        "recovery_adjusted_raw_score": adjusted_raw_score,
        "up_market_recovery_credit_points": recovery_credit,
        "overall_nav_erosion_score": score,
        "overall_nav_erosion_severity": severity,
    }


def _nav_distribution_yield_from_history(divs_series, current_price, close_series=None):
    """Return distribution yield using TTM, or all available history under 12 months."""
    try:
        cur_price = float(current_price or 0)
    except (TypeError, ValueError):
        cur_price = 0.0
    if cur_price <= 0 or divs_series is None:
        return 0.0, 0.0
    try:
        divs = divs_series.dropna()
        divs = divs[divs > 0]
    except Exception:
        return 0.0, 0.0
    if divs.empty:
        return 0.0, 0.0

    end_ts = None
    start_ts = None
    try:
        if close_series is not None:
            close = close_series.dropna()
            if len(close) >= 2:
                start_ts = pd.Timestamp(close.index[0])
                end_ts = pd.Timestamp(close.index[-1])
    except Exception:
        start_ts = None
        end_ts = None
    if end_ts is None:
        end_ts = pd.Timestamp(divs.index[-1])

    try:
        cutoff = end_ts - pd.DateOffset(months=12)
        if start_ts is not None and start_ts > cutoff:
            cutoff = start_ts
        if getattr(divs.index, "tz", None) is not None and cutoff.tzinfo is None:
            cutoff = cutoff.tz_localize(divs.index.tz)
        elif getattr(divs.index, "tz", None) is None and cutoff.tzinfo is not None:
            cutoff = cutoff.tz_localize(None)
        if start_ts is not None and start_ts > end_ts - pd.DateOffset(months=12):
            trailing = divs[divs.index >= cutoff]
        else:
            trailing = divs[divs.index > cutoff]
    except Exception:
        trailing = divs

    dist_per_share = float(trailing.sum()) if trailing is not None and not trailing.empty else 0.0
    return dist_per_share / cur_price, dist_per_share


def _nav_erosion_from_adjusted_ratio(
    ratio,
    price_change_pct=None,
    deficit_pct=None,
    low_ratio=0.25,
    high_ratio=0.75,
    hard_decline_pct=50.0,
    hard_deficit_pct=5.0,
):
    """Classify coverage. Bands match Settings → Technical Readings unless a caller overrides them."""
    try:
        low_ratio = max(0.0, float(low_ratio))
        high_ratio = max(low_ratio, float(high_ratio))
        hard_decline_pct = max(0.0, float(hard_decline_pct))
        hard_deficit_pct = max(0.0, float(hard_deficit_pct))
    except (TypeError, ValueError):
        low_ratio, high_ratio, hard_decline_pct, hard_deficit_pct = 0.25, 0.75, 50.0, 5.0
    try:
        if price_change_pct is not None and float(price_change_pct) <= -hard_decline_pct:
            return "High"
    except (TypeError, ValueError):
        pass
    try:
        if deficit_pct is not None and float(deficit_pct) >= hard_deficit_pct:
            return "High"
    except (TypeError, ValueError):
        pass
    try:
        if ratio is None:
            return None
        ratio = float(ratio)
    except (TypeError, ValueError):
        return None
    if ratio <= low_ratio:
        return "Low"
    if ratio <= high_ratio:
        return "Medium"
    return "High"


def _nav_adjusted_erosion_ratio(close, divs_series, benchmark_close):
    """Destructive NAV erosion ratio: fund price decline / distribution yield, gated by flat/up benchmark."""
    try:
        if close is None or benchmark_close is None:
            return None
        close = close.dropna()
        benchmark_close = benchmark_close.dropna()
        if len(close) < 2 or len(benchmark_close) < 2:
            return None
        aligned = _nav_align_series(close.rename("fund"), benchmark_close.rename("benchmark"))
        if len(aligned) < 2:
            return None
        fund_close = aligned["fund"]
        bench_close = aligned["benchmark"]
        cur_price = float(fund_close.iloc[-1])
        start_price = float(fund_close.iloc[0])
        bench_start = float(bench_close.iloc[0])
        bench_end = float(bench_close.iloc[-1])
        if min(cur_price, start_price, bench_start, bench_end) <= 0:
            return None
        fund_return = (cur_price - start_price) / start_price
        benchmark_return = (bench_end - bench_start) / bench_start
        ttm_dist_yield, _ = _nav_distribution_yield_from_history(divs_series, cur_price, fund_close)
        if ttm_dist_yield <= 0:
            return None
        numerator = _nav_erosion_numerator(fund_return, benchmark_return)
        if numerator is None:
            return None
        ratio = round(numerator / ttm_dist_yield, 8)
        return ratio
    except Exception:
        return None


def _income_payment_profile_ids(conn, is_aggregate, profile_ids):
    """Accounts whose recorded dividends belong to this portfolio view.

    Owner reads the accounts linked to it. An aggregate reads its members.
    A single account reads itself. The Dashboard YTD Dividends card uses
    this same scope.
    """
    ids = []
    for pid in profile_ids or [1]:
        try:
            ids.append(int(pid))
        except (TypeError, ValueError):
            continue
    ids = list(dict.fromkeys(ids)) or [1]
    if not is_aggregate and len(ids) == 1 and ids[0] == 1:
        source_ids = _get_owner_source_profile_ids(conn)
        if source_ids:
            return list(dict.fromkeys(int(pid) for pid in source_ids))
    return ids


def _recorded_dividend_amounts_by_ticker(conn, profile_ids, start_date, end_date):
    """Broker-confirmed dividend cash in a date range, keyed by ticker.

    refresh_estimate rows are projections written by price refresh, not cash
    a broker confirmed, so they stay out of year-to-date income.
    """
    ids = []
    for pid in profile_ids or []:
        try:
            ids.append(int(pid))
        except (TypeError, ValueError):
            continue
    ids = list(dict.fromkeys(ids))
    if not ids:
        return {}, 0
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT ticker,
                   COALESCE(SUM(amount), 0) AS amount,
                   COUNT(*) AS payment_rows
            FROM dividend_payments
            WHERE profile_id IN ({placeholders})
              AND payment_date >= ? AND payment_date <= ?
              AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
            GROUP BY ticker""",
        ids + [start_date, end_date],
    ).fetchall()
    by_ticker = {}
    payment_rows = 0
    for row in rows:
        payment_rows += int(row["payment_rows"] or 0)
        ticker = str(row["ticker"] or "").strip().upper()
        if ticker:
            by_ticker[ticker] = by_ticker.get(ticker, 0.0) + _num_or_zero(row["amount"])
    return by_ticker, payment_rows


def _ttm_dividend_income_by_held_ticker(conn, is_aggregate, profile_ids, today=None):
    """Trailing-12-month dividend income from the positions held right now.

    The window is the 365 days ending today with the start excluded, so a
    monthly payer on a fixed day counts 12 payments, not 13.

    Each account counts only tickers it still holds, so cash from a position
    closed in one account never lifts the same ticker held in another (the
    rule _holding_figures_summed_by_account uses). Owner reads its linked
    accounts and an aggregate its members (_income_payment_profile_ids).

    Recorded broker cash covers the days an account's imports reach. Days in
    the window outside that span (imports that start late or stop early) are
    filled with the holding's estimated annual income prorated by day, and
    only from its purchase date on. Without the fill an account imported
    through May would show five months of income as if it were twelve.

    Returns {"start_date", "end_date", "total", "estimated_total",
    "by_ticker": {TICKER: income}, "estimated_by_ticker": {TICKER: part}}.
    """
    today = today or datetime.date.today()
    window_days = 365
    first_day = today - datetime.timedelta(days=window_days - 1)
    start_exclusive = (today - datetime.timedelta(days=window_days)).isoformat()
    today_iso = today.isoformat()
    account_ids = _income_payment_profile_ids(conn, is_aggregate, profile_ids)

    def day_count(lo, hi):
        """Days in [lo, hi] (inclusive), 0 when empty."""
        if lo is None or hi is None or hi < lo:
            return 0
        return (hi - lo).days + 1

    by_ticker = {}
    estimated_by_ticker = {}
    for account_id in account_ids:
        held = conn.execute(
            """SELECT UPPER(TRIM(ticker)) AS ticker,
                      SUM(COALESCE(estim_payment_per_year, 0)) AS estimate,
                      MIN(purchase_date) AS purchase_date
               FROM all_account_info
               WHERE profile_id = ? AND COALESCE(quantity, 0) > 1e-9
               GROUP BY UPPER(TRIM(ticker))""",
            (account_id,),
        ).fetchall()
        if not held:
            continue
        paid = {
            row["ticker"]: _num_or_zero(row["amount"])
            for row in conn.execute(
                """SELECT UPPER(TRIM(ticker)) AS ticker, SUM(amount) AS amount
                   FROM dividend_payments
                   WHERE profile_id = ?
                     AND SUBSTR(payment_date, 1, 10) > ?
                     AND SUBSTR(payment_date, 1, 10) <= ?
                     AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
                   GROUP BY UPPER(TRIM(ticker))""",
                (account_id, start_exclusive, today_iso),
            ).fetchall()
        }
        reach = conn.execute(
            """SELECT MIN(COALESCE(coverage_start_date, payment_date)) AS first_covered,
                      MAX(payment_date) AS last_payment,
                      MAX(coverage_end_date) AS coverage_end
               FROM dividend_payments
               WHERE profile_id = ?
                 AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'""",
            (account_id,),
        ).fetchone()
        covered_lo = _date_from_value(reach["first_covered"]) if reach else None
        ends = [
            d for d in (
                _date_from_value(reach["last_payment"]) if reach else None,
                _date_from_value(reach["coverage_end"]) if reach else None,
            ) if d is not None
        ]
        covered_hi = min(max(ends), today) if ends else None
        if covered_lo is not None:
            covered_lo = max(covered_lo, first_day)

        for row in held:
            ticker = row["ticker"]
            if not ticker:
                continue
            recorded = paid.get(ticker, 0.0)
            # Days this position was held in the window: from purchase on.
            held_from = _date_from_value(row["purchase_date"]) or first_day
            held_from = max(held_from, first_day)
            held_days = day_count(held_from, today)
            if covered_lo is None or covered_hi is None:
                covered_days = 0
            else:
                covered_days = day_count(max(covered_lo, held_from), covered_hi)
            uncovered_days = max(0, held_days - covered_days)
            estimate = _num_or_zero(row["estimate"]) * uncovered_days / window_days
            by_ticker[ticker] = by_ticker.get(ticker, 0.0) + recorded + estimate
            if estimate > 0:
                estimated_by_ticker[ticker] = estimated_by_ticker.get(ticker, 0.0) + estimate

    by_ticker = {t: round(v, 2) for t, v in by_ticker.items()}
    estimated_by_ticker = {t: round(v, 2) for t, v in estimated_by_ticker.items()}
    return {
        "start_date": first_day.isoformat(),
        "end_date": today_iso,
        "total": round(sum(by_ticker.values()), 2),
        "estimated_total": round(sum(estimated_by_ticker.values()), 2),
        "by_ticker": by_ticker,
        "estimated_by_ticker": estimated_by_ticker,
    }


def _portfolio_ytd_dividend_income(conn, is_aggregate, profile_ids, today=None):
    """Year-to-date dividend cash for the Dashboard and Dividend Analysis.

    Recorded broker payments win, including cash from positions sold earlier
    this year. With no recorded payments, a complete monthly-payout history
    is used, then the amounts stored on the open holdings.
    """
    import datetime
    today = today or datetime.date.today()
    ids = []
    for pid in profile_ids or [1]:
        try:
            ids.append(int(pid))
        except (TypeError, ValueError):
            continue
    ids = list(dict.fromkeys(ids)) or [1]
    placeholders = ",".join("?" * len(ids))
    holdings = conn.execute(
        f"""SELECT ytd_divs, quantity, div, ex_div_date, div_frequency, purchase_date
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND quantity IS NOT NULL AND quantity > 0""",
        ids,
    ).fetchall()
    stored_ytd = 0.0
    for row in holdings:
        holding = dict(row)
        stored = holding.get("ytd_divs")
        stored_ytd += _estimate_ytd_income(holding) if stored is None else float(stored or 0)

    payment_ids = _income_payment_profile_ids(conn, is_aggregate, ids)
    year_start = today.replace(month=1, day=1).isoformat()
    today_iso = today.isoformat()
    month_start = today.replace(day=1).isoformat()
    by_ticker, payment_rows = _recorded_dividend_amounts_by_ticker(
        conn, payment_ids, year_start, today_iso
    )
    if payment_rows:
        return {
            "ytd_income": round(sum(by_ticker.values()), 2),
            "source": "dividend_payments",
            "payment_rows": payment_rows,
            "by_ticker": by_ticker,
        }

    payment_placeholders = ",".join("?" * len(payment_ids))
    payment_month = conn.execute(
        f"""SELECT COALESCE(SUM(amount), 0) AS amount, COUNT(*) AS rows
            FROM dividend_payments
            WHERE profile_id IN ({payment_placeholders})
              AND payment_date >= ? AND payment_date <= ?
              AND LOWER(COALESCE(source, '')) != 'refresh_estimate'""",
        payment_ids + [month_start, today_iso],
    ).fetchone()
    paid_month_to_date = None
    if payment_month and payment_month["rows"]:
        paid_month_to_date = float(payment_month["amount"] or 0)

    if paid_month_to_date is not None:
        completed = conn.execute(
            f"""SELECT COALESCE(SUM(amount), 0) AS amount,
                       COUNT(DISTINCT month) AS months
                FROM monthly_payouts
                WHERE profile_id IN ({placeholders})
                  AND year = ? AND month < ?""",
            ids + [today.year, today.month],
        ).fetchone()
        if int(completed["months"] or 0) >= today.month - 1:
            return {
                "ytd_income": round(float(completed["amount"] or 0) + paid_month_to_date, 2),
                "source": "monthly_payouts",
                "payment_rows": 0,
                "by_ticker": None,
            }

    payout_ytd = conn.execute(
        f"""SELECT COALESCE(SUM(amount), 0) AS amount,
                   COUNT(DISTINCT month) AS months
            FROM monthly_payouts
            WHERE profile_id IN ({placeholders})
              AND year = ? AND month <= ?""",
        ids + [today.year, today.month],
    ).fetchone()
    if paid_month_to_date is None and payout_ytd and int(payout_ytd["months"] or 0) >= today.month:
        return {
            "ytd_income": round(float(payout_ytd["amount"] or 0), 2),
            "source": "monthly_payouts",
            "payment_rows": 0,
            "by_ticker": None,
        }

    return {
        "ytd_income": round(stored_ytd, 2),
        "source": "holding_estimates",
        "payment_rows": 0,
        "by_ticker": None,
    }
# ── Categories ────────────────────────────────────────────────────────────────

_CLASSIFICATION_NAMES = {
    "A": "Anchors", "B": "Boosters", "G": "Growth", "J": "Juicers",
    "BDC": "BDC", "HA": "Hedged Anchor", "GS": "Gold Silver",
    "ETF": "ETF", "EQUITY": "Equity", "CEF": "CEF", "REIT": "REIT",
}


def _subcategories_by_category(conn, profile_ids):
    """{category_id: [{id, name, parent_id, depth}, ...]} in tree order."""
    subs_by_cat = {}
    for s in _subcategory_rows(conn, profile_ids):
        subs_by_cat.setdefault(s["category_id"], []).append({
            "id": s["id"],
            "name": s["name"],
            "parent_id": s["parent_id"],
            "depth": s["depth"],
        })
    return subs_by_cat


def _attach_subcategory_paths(conn, profile_ids, rows):
    """Add subcategory_path_ids / subcategory_path (names) to each row that
    has a subcategory_id: the chain from the top sub-category down to it."""
    if not rows or not any(r.get("subcategory_id") is not None for r in rows):
        return rows
    try:
        by_id = {s["id"]: s for s in _subcategory_rows(conn, profile_ids)}
    except sqlite3.OperationalError:
        return rows
    for r in rows:
        sub_id = r.get("subcategory_id")
        ids, names, node, guard = [], [], by_id.get(sub_id), 0
        while node is not None and guard < 1000:
            ids.append(node["id"])
            names.append(node["name"])
            node = by_id.get(node["parent_id"]) if node["parent_id"] is not None else None
            guard += 1
        r["subcategory_path_ids"] = list(reversed(ids))
        r["subcategory_path"] = list(reversed(names))
    return rows


def _attach_subcategories(conn, profile_ids, categories):
    """Add a 'subcategories' list to each category dict (for filter dropdowns).
    Listed in tree order with parent_id and depth, so a dropdown can indent."""
    if not categories:
        return categories
    subs_by_cat = _subcategories_by_category(conn, profile_ids)
    for c in categories:
        c["subcategories"] = subs_by_cat.get(c["id"], [])
    return categories


def _parse_subcategory_ids(value):
    """Parse a comma-separated subcategory id query param into a list of ints."""
    return [int(s) for s in str(value or "").split(",") if s.strip().isdigit()]


def _expand_subcategory_ids(conn, profile_ids, sub_ids):
    """The given sub-category ids plus every sub-category nested under them,
    so filtering by a sub-category includes the holdings in its children."""
    wanted = {int(s) for s in (sub_ids or [])}
    if not wanted or not profile_ids:
        return sorted(wanted)
    if _subcategory_parent_column(conn) == "NULL":
        return sorted(wanted)
    ph = ",".join("?" * len(profile_ids))
    rows = conn.execute(
        f"SELECT id, parent_id FROM subcategories WHERE profile_id IN ({ph}) AND parent_id IS NOT NULL",
        list(profile_ids),
    ).fetchall()
    children = {}
    for r in rows:
        children.setdefault(r["parent_id"], []).append(r["id"])
    stack = list(wanted)
    while stack:
        for child in children.get(stack.pop(), []):
            if child not in wanted:
                wanted.add(child)
                stack.append(child)
    return sorted(wanted)


def _subcategory_ticker_set(conn, profile_ids, sub_ids):
    """Tickers assigned to any of the given subcategory ids, or to any
    sub-category nested under them."""
    if not sub_ids:
        return set()
    sub_ids = _expand_subcategory_ids(conn, profile_ids, sub_ids)
    ph = ",".join("?" * len(profile_ids))
    sph = ",".join("?" * len(sub_ids))
    rows = conn.execute(
        f"SELECT DISTINCT ticker FROM ticker_categories WHERE profile_id IN ({ph}) AND subcategory_id IN ({sph})",
        list(profile_ids) + list(sub_ids),
    ).fetchall()
    return {r["ticker"] for r in rows}


def _combined_category_view(conn, profile_ids):
    """Several accounts' categories combined into one view, in the same shapes.

    An aggregate has no categories of its own: each member account keeps its
    own, and they are edited there. Categories with the same name are one
    category here, and sub-categories with the same path of names one
    sub-category; each takes its first account's id, and every account's
    assignments point at it. A target stands only when every account sets
    the same one. A holding in several accounts is one row (shares, value and
    income summed, gain weighted by value), and a ticker filed under
    different categories goes with the account holding the most of it.
    Nothing is written, so an aggregate never seeds categories.
    """
    if not profile_ids:
        return [], [], [], {}
    ph = ",".join("?" * len(profile_ids))

    merged_cats, cat_target, targets = {}, {}, {}
    for row in conn.execute(
        f"SELECT id, name, target_pct, sort_order FROM categories WHERE profile_id IN ({ph}) "
        "ORDER BY sort_order, name, profile_id",
        list(profile_ids),
    ):
        key = str(row["name"] or "").strip().casefold()
        if key not in merged_cats:
            merged_cats[key] = {
                "id": row["id"], "name": row["name"],
                "target_pct": row["target_pct"], "sort_order": row["sort_order"],
            }
        targets.setdefault(key, set()).add(row["target_pct"])
        cat_target[row["id"]] = merged_cats[key]["id"]
    for key, cat in merged_cats.items():
        cat["target_pct"] = next(iter(targets[key])) if len(targets[key]) == 1 else None
    cats = list(merged_cats.values())

    sub_rows = _subcategory_rows(conn, profile_ids, columns="id, category_id, name, target_pct, sort_order")
    sub_by_id = {s["id"]: s for s in sub_rows}

    def name_path(sub):
        names, node, guard = [], sub, 0
        while node is not None and guard < 1000:
            names.append(str(node["name"] or "").strip().casefold())
            node = sub_by_id.get(node["parent_id"]) if node["parent_id"] is not None else None
            guard += 1
        return tuple(reversed(names))

    merged_subs, sub_target = {}, {}
    for sub in sub_rows:  # tree order: a parent comes before its children
        cat_id = cat_target.get(sub["category_id"])
        if cat_id is None:
            continue
        key = (cat_id, name_path(sub))
        if key not in merged_subs:
            merged_subs[key] = {
                "id": sub["id"], "category_id": cat_id, "name": sub["name"],
                "target_pct": sub["target_pct"], "sort_order": sub["sort_order"],
                "parent_id": sub_target.get(sub["parent_id"]),
            }
        sub_target[sub["id"]] = merged_subs[key]["id"]
    subcats_by_category = {}
    for sub in _subcategory_tree_order(merged_subs.values()):
        subcats_by_category.setdefault(sub["category_id"], []).append({
            key: sub[key] for key in ("id", "name", "target_pct", "sort_order", "parent_id", "depth")
        })

    holdings, held_value, gain_weight = {}, {}, {}
    for row in conn.execute(
        f"""SELECT profile_id, ticker, description, classification_type, quantity, current_price,
                   current_value, approx_monthly_income, current_annual_yield, div_frequency,
                   nav_erosion_scope, gain_or_loss_percentage
              FROM all_account_info
             WHERE profile_id IN ({ph}) AND quantity > 0
             ORDER BY profile_id""",
        list(profile_ids),
    ):
        ticker, value = row["ticker"], float(row["current_value"] or 0)
        held_value[(ticker, row["profile_id"])] = value
        holding = holdings.get(ticker)
        if holding is None:
            holding = holdings[ticker] = dict(row)
            holding.update(quantity=0.0, current_value=0.0, approx_monthly_income=0.0)
        for key in ("description", "classification_type", "div_frequency", "nav_erosion_scope"):
            if holding[key] in (None, ""):
                holding[key] = row[key]
        holding["quantity"] += float(row["quantity"] or 0)
        holding["current_value"] += value
        holding["approx_monthly_income"] += float(row["approx_monthly_income"] or 0)
        gain_weight[ticker] = gain_weight.get(ticker, 0.0) + float(row["gain_or_loss_percentage"] or 0) * value
    for ticker, holding in holdings.items():
        value = holding["current_value"]
        holding["gain_or_loss_percentage"] = gain_weight[ticker] / value if value else 0
        if holding["quantity"]:
            holding["current_price"] = value / holding["quantity"]

    chosen = {}
    for row in conn.execute(
        f"SELECT ticker, category_id, subcategory_id, profile_id FROM ticker_categories WHERE profile_id IN ({ph})",
        list(profile_ids),
    ):
        cat_id = cat_target.get(row["category_id"])
        if cat_id is None:
            continue
        weight = held_value.get((row["ticker"], row["profile_id"]), -1.0)
        if row["ticker"] not in chosen or weight > chosen[row["ticker"]][0]:
            chosen[row["ticker"]] = (weight, {
                "ticker": row["ticker"],
                "category_id": cat_id,
                "subcategory_id": sub_target.get(row["subcategory_id"]),
            })
    assignments = [assignment for _weight, assignment in chosen.values()]
    return cats, list(holdings.values()), assignments, subcats_by_category




def _sync_owner_drip_flags(conn, tickers=None):
    """Set Owner's DRIP flag and DRIP share count from its member accounts.

    Owner reinvests a ticker when ANY member does. ``drip_quantity`` holds the
    shares in the members that reinvest when only some do, and is None when
    all do (use every share). The automatic Owner reconcile copied the flag
    but never this count, so a partly reinvested ticker kept whatever count
    the last manual "Sync DRIP from Accounts" left (17 tickers had drifted).
    Returns the number of Owner rows changed. The caller commits.
    """
    owner_id = 1
    rows = conn.execute(
        "SELECT id FROM profiles WHERE id != ? AND include_in_owner = 1", (owner_id,)
    ).fetchall()
    sub_ids = [r["id"] if isinstance(r, dict) else r[0] for r in rows]
    if not sub_ids:
        return 0
    # Narrow test schemas and very old databases may lack the count column or
    # the derived dividends table; never fail an Owner reconcile over them.
    columns = {r[1] for r in conn.execute("PRAGMA table_info(all_account_info)").fetchall()}
    if "drip_quantity" not in columns:
        return 0
    has_dividends = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'dividends'"
    ).fetchone() is not None
    wanted = None if tickers is None else {str(t).strip().upper() for t in tickers}
    placeholders = ",".join("?" * len(sub_ids))
    drip_map = {}
    for r in conn.execute(
        f"SELECT ticker, reinvest, COALESCE(quantity, 0) AS qty FROM all_account_info WHERE profile_id IN ({placeholders})",
        sub_ids,
    ).fetchall():
        ticker = r["ticker"]
        if wanted is not None and str(ticker).strip().upper() not in wanted:
            continue
        info = drip_map.setdefault(ticker, {"any_drip": False, "all_drip": True, "drip_qty": 0.0})
        if r["reinvest"] == "Y":
            info["any_drip"] = True
            info["drip_qty"] += float(r["qty"] or 0)
        else:
            info["all_drip"] = False

    updated = 0
    for ticker, info in drip_map.items():
        new_val = "Y" if info["any_drip"] else "N"
        new_drip_qty = None if info["all_drip"] else (round(info["drip_qty"], 6) if info["any_drip"] else None)
        cur = conn.execute(
            "SELECT reinvest, drip_quantity FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (ticker, owner_id),
        ).fetchone()
        if cur is None:
            continue
        old_val = cur["reinvest"] if isinstance(cur, dict) else cur[0]
        old_drip_qty = cur["drip_quantity"] if isinstance(cur, dict) else cur[1]
        if old_val != new_val or old_drip_qty != new_drip_qty:
            conn.execute(
                "UPDATE all_account_info SET reinvest = ?, drip_quantity = ? WHERE ticker = ? AND profile_id = ?",
                (new_val, new_drip_qty, ticker, owner_id),
            )
            if old_val != new_val and has_dividends:
                conn.execute(
                    "UPDATE dividends SET reinvest = ? WHERE ticker = ? AND profile_id = ?",
                    (new_val, ticker, owner_id),
                )
            updated += 1
    return updated


def _refresh_reinvest_flags(conn, profile_ids, today=None):
    """Update the accounts' DRIP flags from their newest payment evidence.

    Owner expands to its member accounts; when a member's flag changes, Owner's
    flag and DRIP share count follow. Returns the evidence per
    (profile_id, TICKER) for the checkbox tooltips. The caller commits.
    """
    ids = [pid for pid in _dividend_payment_profile_ids_for_read(conn, profile_ids)]
    try:
        evidence = detect_reinvest_evidence(conn, ids, today)
        changed = apply_reinvest_evidence(conn, ids, today, evidence)
    except sqlite3.OperationalError:
        # Minimal read-only schemas used by a few narrow callers/tests.
        return {}
    if changed and _owner_profile_is_active(conn):
        _sync_owner_drip_flags(conn, changed)
    return evidence


def _attach_reinvest_details(conn, results, profile_ids, evidence):
    """Say where each row's DRIP flag came from; for a rollup, which accounts reinvest.

    ``reinvest_share_pct`` is the share of the position held in accounts that
    reinvest, so Owner can show a partly reinvested ticker as partial instead
    of a full tick.
    """
    ids = _dividend_payment_profile_ids_for_read(conn, profile_ids)
    if not ids or not results:
        return
    marks = ",".join("?" * len(ids))
    try:
        rows = conn.execute(
            f"""SELECT a.profile_id, COALESCE(p.name, '') AS name, UPPER(TRIM(a.ticker)) AS ticker,
                       a.reinvest, a.reinvest_source, a.reinvest_as_of, COALESCE(a.quantity, 0) AS quantity
                FROM all_account_info a LEFT JOIN profiles p ON p.id = a.profile_id
                WHERE a.profile_id IN ({marks}) AND COALESCE(a.quantity, 0) > 1e-9
                ORDER BY p.name""",
            ids,
        ).fetchall()
    except sqlite3.OperationalError:
        return
    by_ticker = {}
    for row in rows:
        found = (evidence or {}).get((int(row["profile_id"]), row["ticker"]))
        by_ticker.setdefault(row["ticker"], []).append({
            "profile_id": int(row["profile_id"]), "account": row["name"],
            "reinvest": row["reinvest"] == "Y", "quantity": round(float(row["quantity"] or 0), 4),
            "source": row["reinvest_source"], "as_of": row["reinvest_as_of"],
            "note": found["note"] if found else None,
        })
    rollup = len(ids) > 1 or [int(pid) for pid in profile_ids] != ids
    for result in results:
        accounts = by_ticker.get(str(result.get("ticker") or "").strip().upper())
        if not accounts:
            continue
        total = sum(a["quantity"] for a in accounts)
        reinvesting = sum(a["quantity"] for a in accounts if a["reinvest"])
        result["reinvest_share_pct"] = round(reinvesting / total * 100, 2) if total > 0 else None
        if rollup:
            result["reinvest_accounts"] = accounts
        else:
            result["reinvest_source"] = accounts[0]["source"]
            result["reinvest_as_of"] = accounts[0]["as_of"]
            result["reinvest_note"] = accounts[0]["note"]
# ── Total Return ──────────────────────────────────────────────────────────────

# ── Gains & Losses ─────────────────────────────────────────────────────────────

def _gains_losses_dividend_allocation(conn, profile_ids, window=None):
    """Allocate imported dividends once between sold lots and open shares.

    ``window`` optionally narrows the result to a ``(start_date, end_date)``
    pair of ISO strings. The lot replay still walks the whole transaction
    history, because a period figure still has to know which lots each payment
    landed on, but only payments inside the window earn credit. A holdings
    snapshot's lifetime ``total_divs_received`` is dropped entirely when a
    window is given: it carries no payment dates, so it cannot honestly be
    attributed to one period.

    Broker transaction imports all write cash distributions to
    ``dividend_payments``. The older G&L implementation instead read the
    current-holdings ``dividends`` mirror and copied its ticker total onto every
    SELL row. Besides duplicating income for multi-fill sales, that loses the
    dividend history entirely when the last holding row is removed.

    This replay follows the same specific-lot/FIFO order as the transaction
    rollup. A payment is spread across the lots open on its payment date, and a
    later sale carries only the dividend credit belonging to the shares it
    consumes. Snapshot-only totals remain with the current holding, while ledger
    payments that pre-date the available lot history are apportioned across the
    remaining open shares and recorded sales as a conservative fallback. Every
    supported import format therefore uses the same non-duplicating path.
    """
    profile_ids = sorted({int(pid) for pid in (profile_ids or [])})
    empty = {
        "sell_dividends": {},
        "open_dividends": {},
        "effective_totals": {},
    }
    if not profile_ids:
        return empty

    window_start = str(window[0])[:10] if window and window[0] else None
    window_end = str(window[1])[:10] if window and window[1] else None
    windowed = bool(window_start or window_end)

    def in_window(payment_date):
        if not windowed:
            return True
        day = str(payment_date or "")[:10]
        if window_start and day < window_start:
            return False
        if window_end and day > window_end:
            return False
        return True

    placeholders = ",".join("?" * len(profile_ids))
    transaction_rows = [
        dict(row) for row in conn.execute(
            f"""SELECT id, ticker, profile_id, transaction_type,
                       transaction_date, shares, notes
                FROM transactions
                WHERE profile_id IN ({placeholders})
                  AND transaction_type IN ('BUY', 'SELL')
                ORDER BY ticker, profile_id, transaction_date, {_transaction_order_expression(conn)}, id""",
            profile_ids,
        ).fetchall()
    ]
    payment_rows = [
        dict(row) for row in conn.execute(
            f"""SELECT id, ticker, profile_id, payment_date, amount
                FROM dividend_payments
                WHERE profile_id IN ({placeholders})
                ORDER BY ticker, profile_id, payment_date, id""",
            profile_ids,
        ).fetchall()
    ]
    holding_rows = [
        dict(row) for row in conn.execute(
            f"""SELECT ticker, profile_id,
                       SUM(COALESCE(quantity, 0)) AS quantity,
                       SUM(COALESCE(total_divs_received, 0)) AS total_divs_received
                FROM all_account_info
                WHERE profile_id IN ({placeholders})
                  AND COALESCE(quantity, 0) > 1e-9
                GROUP BY ticker, profile_id""",
            profile_ids,
        ).fetchall()
    ]

    grouped_transactions = {}
    sell_ids = []
    for row in transaction_rows:
        key = (row["ticker"], int(row["profile_id"]))
        grouped_transactions.setdefault(key, []).append(row)
        if row["transaction_type"] == "SELL":
            sell_ids.append(row["id"])

    grouped_payments = {}
    for row in payment_rows:
        key = (row["ticker"], int(row["profile_id"]))
        grouped_payments.setdefault(key, []).append(row)

    holdings = {
        (row["ticker"], int(row["profile_id"])): {
            "quantity": max(0.0, float(row.get("quantity") or 0)),
            "total_divs_received": max(0.0, float(row.get("total_divs_received") or 0)),
        }
        for row in holding_rows
    }
    alloc_map = _load_lot_alloc_map(conn, sell_ids)
    sell_dividends = {}
    open_dividends = {}
    effective_totals = {}

    def consume_lots(lots, shares, allocations=None):
        """Consume dividend-bearing lots and return (credit, uncovered shares)."""
        remaining = max(0.0, float(shares or 0))
        credit = 0.0

        def consume_from(lot, requested):
            nonlocal credit
            before = float(lot["shares"] or 0)
            take = min(max(0.0, requested), before)
            if take <= 1e-9 or before <= 1e-9:
                return 0.0
            lot_credit = float(lot.get("dividend_credit") or 0)
            moved_credit = lot_credit * (take / before)
            credit += moved_credit
            lot["dividend_credit"] = lot_credit - moved_credit
            lot["shares"] = before - take
            return take

        if allocations:
            for allocation in allocations:
                requested = min(
                    remaining,
                    max(0.0, float(allocation.get("shares") or 0)),
                )
                if requested <= 1e-9:
                    continue
                for lot in lots:
                    if lot["id"] == allocation.get("buy_txn_id"):
                        remaining -= consume_from(lot, requested)
                        break
        else:
            while remaining > 1e-9 and lots:
                lot = lots[0]
                remaining -= consume_from(lot, remaining)
                if lot["shares"] <= 1e-9:
                    lots.pop(0)

        lots[:] = [lot for lot in lots if lot["shares"] > 1e-9]
        return credit, max(0.0, remaining)

    all_keys = set(grouped_transactions) | set(grouped_payments) | set(holdings)
    for key in all_keys:
        transactions = grouped_transactions.get(key, [])
        payments = grouped_payments.get(key, [])
        holding = holdings.get(key, {})
        current_shares = float(holding.get("quantity") or 0)
        snapshot_total = (
            0.0 if windowed else float(holding.get("total_divs_received") or 0)
        )
        payment_total = sum(
            max(0.0, float(row.get("amount") or 0))
            for row in payments
            if in_window(row.get("payment_date"))
        )
        effective_total = max(payment_total, snapshot_total)
        if effective_total > 1e-9:
            effective_totals[key] = effective_total

        real_sells = [
            row for row in transactions
            if row["transaction_type"] == "SELL" and not _is_transfer_txn(row.get("notes"))
        ]
        for row in real_sells:
            sell_dividends.setdefault(row["id"], 0.0)

        events = []
        for row in payments:
            # A payment received on a sale date belongs to the pre-sale shares;
            # processing payments before same-day transactions preserves it.
            events.append((str(row.get("payment_date") or ""), 0, int(row["id"]), "PAYMENT", row))
        for row in transactions:
            events.append((str(row.get("transaction_date") or ""), 1, int(row["id"]), "TRANSACTION", row))
        events.sort(key=lambda event: event[:3])

        lots = []
        share_deficit = 0.0
        for _, _, _, event_type, row in events:
            if event_type == "PAYMENT":
                if not in_window(row.get("payment_date")):
                    continue
                amount = max(0.0, float(row.get("amount") or 0))
                open_shares = sum(float(lot["shares"] or 0) for lot in lots)
                if amount > 0 and open_shares > 1e-9:
                    for lot in lots:
                        lot["dividend_credit"] += amount * float(lot["shares"] or 0) / open_shares
                continue

            shares = abs(float(row.get("shares") or 0))
            if row["transaction_type"] == "BUY":
                if share_deficit > 1e-9:
                    covered = min(share_deficit, shares)
                    share_deficit -= covered
                    shares -= covered
                if shares > 1e-9:
                    lots.append({
                        "id": row["id"],
                        "shares": shares,
                        "dividend_credit": 0.0,
                    })
                continue

            credit, uncovered = consume_lots(lots, shares, alloc_map.get(row["id"]))
            share_deficit += uncovered
            if not _is_transfer_txn(row.get("notes")):
                sell_dividends[row["id"]] = sell_dividends.get(row["id"], 0.0) + credit

        tracked_ledger_open = (
            sum(float(lot.get("dividend_credit") or 0) for lot in lots)
            if current_shares > 1e-9 else 0.0
        )
        # A holdings snapshot's lifetime total describes the still-open
        # position. Preserve any portion that is not backed by itemized payment
        # history instead of inventing realized income for an older sale.
        snapshot_only_open = (
            max(0.0, snapshot_total - payment_total)
            if current_shares > 1e-9 else 0.0
        )
        tracked_open = tracked_ledger_open + snapshot_only_open
        open_dividends[key] = tracked_open
        tracked_sold = sum(sell_dividends.get(row["id"], 0.0) for row in real_sells)
        residual = max(0.0, payment_total - tracked_ledger_open - tracked_sold)

        # Missing early lots are common in bounded broker exports. Allocate only
        # the otherwise-unclaimed residual, using share counts as the neutral
        # fallback, so the imported cash total is still conserved exactly once.
        if residual > 1e-9:
            sell_weight = sum(abs(float(row.get("shares") or 0)) for row in real_sells)
            total_weight = sell_weight + current_shares
            if total_weight > 1e-9:
                for row in real_sells:
                    weight = abs(float(row.get("shares") or 0))
                    sell_dividends[row["id"]] += residual * weight / total_weight
                open_dividends[key] += residual * current_shares / total_weight

    return {
        "sell_dividends": sell_dividends,
        "open_dividends": open_dividends,
        "effective_totals": effective_totals,
    }


def _resolve_security_descriptions(conn, tickers):
    """Ticker (upper-cased) -> best locally known display name."""
    wanted = {str(t or "").strip().upper() for t in tickers}
    wanted.discard("")
    resolved = {}
    for table, key_col, name_col in _SECURITY_NAME_SOURCES:
        missing = sorted(wanted - set(resolved))
        if not missing:
            break
        for start in range(0, len(missing), 400):
            chunk = missing[start:start + 400]
            placeholders = ",".join("?" * len(chunk))
            try:
                rows = conn.execute(
                    f"SELECT UPPER(TRIM({key_col})) AS sym, {name_col} AS name FROM {table} "
                    f"WHERE UPPER(TRIM({key_col})) IN ({placeholders}) "
                    f"AND COALESCE(TRIM({name_col}), '') <> ''",
                    chunk,
                ).fetchall()
            except Exception:
                # An older database may not have this table yet; the remaining
                # sources still get their turn.
                break
            for row in rows:
                sym = row["sym"]
                if sym and sym not in resolved:
                    resolved[sym] = str(row["name"]).strip()[:200]
    return resolved
# ── Annual Tax Report ──────────────────────────────────────────────────────────





def _etf_screen_period_bounds(period, today=None):
    """Return the displayed start/end dates for a preset return window."""
    value = today or datetime.date.today()
    if isinstance(value, datetime.datetime):
        value = value.date()

    # Rolling periods are measured back from the latest market session. This
    # makes a Saturday 6M view run Feb. 14 -> Aug. 14, for example, matching
    # StockAnalysis instead of letting the weekend shift the start date.
    end_date = value
    while not is_nyse_trading_day(end_date):
        end_date -= datetime.timedelta(days=1)

    key = str(period or "").strip().lower()
    month_offsets = {"1mo": 1, "3mo": 3, "6mo": 6}
    year_offsets = {
        "1y": 1, "2y": 2, "3y": 3, "4y": 4,
        "5y": 5, "10y": 10,
    }
    if key in month_offsets:
        start_date = _calendar_months_ago(end_date, month_offsets[key])
    elif key == "ytd":
        start_date = datetime.date(end_date.year, 1, 1)
    elif key in year_offsets:
        start_date = _calendar_years_ago(end_date, year_offsets[key])
    else:
        return None
    return start_date, end_date


def _etf_screen_period_download_kwargs(period, today=None):
    """Return a prior-close-anchored market-data request for a preset period.

    Yahoo's native period requests begin at the first session *after* a closed
    start date. StockAnalysis instead measures from the last close on or before
    the displayed boundary. Over-request enough history to find that close,
    then let the shared downloader anchor on it. MAX/ALL still begin at the
    first available quote because no earlier baseline exists.
    """
    bounds = _etf_screen_period_bounds(period, today=today)
    if bounds is None:
        return {"period": period}
    start_date, end_date = bounds
    return {
        "start": (start_date - datetime.timedelta(days=10)).isoformat(),
        "end": (end_date + datetime.timedelta(days=1)).isoformat(),
        "anchor_on_or_before": start_date.isoformat(),
    }


def _risk_profile(fund_close, benchmarks, delta_min_days=10):
    """Beta, alpha and up/down deltas for one fund, all against ONE benchmark.

    The benchmark is chosen once, by best fit, and everything is then measured
    against that same choice. Screens must not assemble this themselves: a beta
    picked vs QQQ next to an alpha computed vs SPY would read as a Nasdaq fund
    generating excess return when it only tracked a different index.

    `benchmarks` is the [(name, close_series)] list _best_fit_beta takes. Every
    value is None when the window cannot support the regression, and the keys
    are always present so a caller can splice the dict straight into a payload.
    """
    blank = {
        "beta": None,
        "alpha": None,
        "beta_benchmark": None,
        "delta_up": None,
        "delta_down": None,
    }
    if fund_close is None or not len(benchmarks or []):
        return blank
    try:
        beta, benchmark = _best_fit_beta(fund_close, benchmarks)
        bench_close = dict(benchmarks).get(benchmark) if benchmark else None
        if bench_close is None:
            return blank
        delta_up, delta_down = _capture_deltas(
            fund_close, bench_close, min_days=delta_min_days
        )
        return {
            "beta": beta,
            "alpha": _capm_alpha(fund_close, bench_close),
            "beta_benchmark": benchmark,
            "delta_up": delta_up,
            "delta_down": delta_down,
        }
    except Exception:
        return blank


def _comparer_symbols(values, limit=30):
    """Upper-cased, de-duplicated ticker list from a list or comma string."""
    if isinstance(values, str):
        values = re.split(r"[\s,]+", values)
    out = []
    for value in values or []:
        symbol = str(value or "").strip().upper()
        if symbol and _COMPARER_SYMBOL_RE.match(symbol) and symbol not in out:
            out.append(symbol)
        if len(out) >= limit:
            break
    return out




def _is_money_market_holding(row):
    """True for cash-like funds that pay monthly but have no stock ex-div date.

    FZDXX and the other *XX money-market funds are quoteType MONEYMARKET on
    Yahoo: empty dividend history, empty calendar, no exDividendDate. The
    calendar used to drop them at the missing-date check.
    """
    classification = str(
        _row_field(row, "classification_type", "classification", "quote_type") or ""
    ).strip().upper()
    if classification == "MONEYMARKET":
        return True
    description = str(_row_field(row, "description") or "").lower()
    if any(marker in description for marker in _MONEY_MARKET_NAME_MARKERS):
        return True
    ticker = str(_row_field(row, "ticker") or "").strip().upper()
    return bool(_MONEY_MARKET_TICKER_RE.fullmatch(ticker))


def _money_market_sec_yield(ticker):
    """7-day / SEC yield as a decimal, or None. Cached; never required."""
    ticker = str(ticker or "").strip().upper()
    if not ticker:
        return None
    cached = _cache_get(_MONEY_MARKET_YIELD_CACHE, ticker, _MONEY_MARKET_YIELD_TTL_SEC)
    if cached is False:
        return None
    if cached is not None:
        return cached
    try:
        import yfinance as yf
        info = _yf_ticker(ticker).info or {}
        raw = info.get("yield") or info.get("sevenDayYield") or info.get("trailingAnnualDividendYield")
        yield_pct = float(raw) if raw not in (None, "") else None
        if yield_pct is not None and yield_pct > 1:
            yield_pct = yield_pct / 100.0
        if yield_pct is None or yield_pct <= 0 or yield_pct > 0.25:
            _cache_set(_MONEY_MARKET_YIELD_CACHE, ticker, False)
            return None
        _cache_set(_MONEY_MARKET_YIELD_CACHE, ticker, yield_pct)
        return yield_pct
    except Exception:
        _cache_set(_MONEY_MARKET_YIELD_CACHE, ticker, False)
        return None


def _yf_div_pay_date(ticker):
    """Fetch next dividend pay date from yfinance. Returns date or None."""
    try:
        import yfinance as yf
        cal = _yf_ticker(ticker).calendar
        if not cal or not isinstance(cal, dict):
            return None
        d = cal.get("Dividend Date")
        if d is None:
            return None
        if hasattr(d, "date"):
            d = d.date()
        elif isinstance(d, str):
            from datetime import datetime as _dtm
            d = _dtm.strptime(d[:10], "%Y-%m-%d").date()
        import datetime as _dtmod
        if not isinstance(d, _dtmod.date):
            return None
        if d < _dtmod.date.today() - _dtmod.timedelta(days=548):
            return None
        return d
    except Exception:
        return None


def _dividend_calendar_holdings_for_view(conn, is_aggregate, profile_ids):
    """Return current holdings and actual payment history for the active view.

    The holding universe and the transaction history intentionally share the
    same read scope.  A single account therefore never inherits another
    account's tickers or dates, while an aggregate combines only its configured
    members.  Owner reads its linked source accounts once, matching the other
    portfolio roll-up screens and avoiding duplicated Owner snapshot rows.
    """
    from datetime import date, timedelta

    read_ids = _cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
    ids = list(dict.fromkeys(int(pid) for pid in (read_ids or []) if pid is not None))
    if not ids:
        return []

    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT profile_id, ticker, description, ex_div_date, div_pay_date,
                   div, div_frequency, div_frequency_locked, div_manual_until,
                   div_dates_manual_until, quantity, current_price, current_value,
                   estim_payment_per_year, approx_monthly_income, import_date,
                   purchase_date
            FROM all_account_info
            WHERE profile_id IN ({placeholders})
              AND COALESCE(quantity, 0) > 0
            ORDER BY ticker,
                     CASE WHEN import_date IS NULL OR import_date = '' THEN 1 ELSE 0 END,
                     import_date DESC""",
        ids,
    ).fetchall()
    # Who held what before an ex-date decides which distributions each account
    # is actually paid, so carry the recent ledger alongside the quantities.
    try:
        share_flows = _share_flows_since(
            conn, ids,
            date.today() - timedelta(days=DIVIDEND_ENTITLEMENT_LOOKBACK_DAYS),
        )
    except Exception:
        share_flows = {}

    def num(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    def payments_per_year(freq):
        return {
            "52": 52, "W": 52, "M": 12, "Q": 4,
            "SA": 2, "S": 2, "A": 1,
        }.get(str(freq or "").strip().upper(), 12)

    freq_colors = {
        "M": "#00c9a7", "52": "#FFD700", "W": "#FFD700",
        "Q": "#7ecfff", "SA": "#f0a0ff", "S": "#f0a0ff", "A": "#f0a0ff",
    }
    by_ticker = {}
    for row in rows:
        ticker = str(row["ticker"] or "").strip().upper()
        if not ticker:
            continue
        quantity = max(0.0, num(row["quantity"]))
        price = max(0.0, num(row["current_price"]))
        value = max(0.0, num(row["current_value"])) or quantity * price
        annual_income = max(0.0, num(row["estim_payment_per_year"]))
        if annual_income <= 0:
            annual_income = max(0.0, num(row["approx_monthly_income"])) * 12
        freq = str(row["div_frequency"] or "").strip().upper()
        distribution = max(0.0, num(row["div"]))
        payment_income = distribution * quantity
        if payment_income <= 0 and annual_income > 0:
            payment_income = annual_income / payments_per_year(freq)

        holding = by_ticker.setdefault(ticker, {
            "ticker": ticker,
            "description": "",
            "date": None,
            "pay_date": None,
            "amount": None,
            "freq": "",
            "div_frequency_locked": False,
            "div_manual_until": None,
            "div_dates_manual_until": None,
            "quantity": 0.0,
            "current_value": 0.0,
            "annual_income": 0.0,
            "payment_income": 0.0,
            "profile_count": 0,
            "entitlement_lots": [],
            "_profile_ids": set(),
            "_distribution_value": 0.0,
            "_distribution_quantity": 0.0,
        })
        purchased_on = _date_from_value(row["purchase_date"])
        holding["entitlement_lots"].append({
            "profile_id": int(row["profile_id"]),
            "quantity": quantity,
            "payment_income": round(payment_income, 6),
            "purchase_date": purchased_on.isoformat() if purchased_on else None,
            "flows": share_flows.get((int(row["profile_id"]), ticker), []),
        })
        holding["quantity"] += quantity
        holding["current_value"] += value
        holding["annual_income"] += annual_income
        holding["payment_income"] += payment_income
        holding["_profile_ids"].add(int(row["profile_id"]))
        if distribution > 0 and quantity > 0:
            holding["_distribution_value"] += distribution * quantity
            holding["_distribution_quantity"] += quantity

        description = str(row["description"] or "").strip()
        if len(description) > len(holding["description"]):
            holding["description"] = description
        if not holding["date"] and _parse_timestamp_value(row["ex_div_date"]) is not None:
            holding["date"] = _parse_timestamp_value(row["ex_div_date"]).date().isoformat()
        # The pins describe the security, not one account's lot, and
        # update_holding copies them to every profile holding the ticker. Taking
        # them off whichever row supplied the ex-div date dropped them whenever
        # no row carried one — and the issuer feed still dates that event, so the
        # calendar went on to rebuild the very cadence just overruled by hand.
        if row["div_frequency_locked"]:
            holding["div_frequency_locked"] = True
        for pin_field in ("div_manual_until", "div_dates_manual_until"):
            pin_value = row[pin_field]
            # Stored ISO, so the later expiry sorts last. Keep it: an override
            # still running in one account is still running for the security.
            if pin_value and (
                holding[pin_field] is None or str(pin_value) > str(holding[pin_field])
            ):
                holding[pin_field] = pin_value
        if not holding["pay_date"] and _parse_timestamp_value(row["div_pay_date"]) is not None:
            holding["pay_date"] = _parse_timestamp_value(row["div_pay_date"]).date().isoformat()
        if not holding["freq"] and freq:
            holding["freq"] = freq

    holdings = []
    for holding in by_ticker.values():
        distribution_qty = holding.pop("_distribution_quantity")
        distribution_value = holding.pop("_distribution_value")
        holding["amount"] = round(distribution_value / distribution_qty, 6) if distribution_qty > 0 else None
        holding["profile_count"] = len(holding.pop("_profile_ids"))
        holding["quantity"] = round(holding["quantity"], 6)
        holding["current_value"] = round(holding["current_value"], 2)
        holding["annual_income"] = round(holding["annual_income"], 2)
        holding["payment_income"] = round(holding["payment_income"], 2)
        holding["current_price"] = (
            round(holding["current_value"] / holding["quantity"], 4)
            if holding["quantity"] > 0 and holding["current_value"] > 0
            else None
        )
        if _is_money_market_holding(holding) and not holding.get("div_frequency_locked"):
            # Daily-accrual funds have no issuer cadence. Refresh sometimes
            # stores SA/A from an empty Yahoo history; that is not the cash
            # schedule, and it also blocked the Month tab from projecting.
            holding["freq"] = "M"
        holding["color"] = freq_colors.get(holding["freq"], "#8899aa")
        holding["payment_history"] = []
        holdings.append(holding)

    # Transaction files contain historical pay dates, not future dates.  Keep
    # only actual imported ledger rows and use them solely as schedule anchors.
    tickers = [holding["ticker"] for holding in holdings]
    if tickers:
        ticker_placeholders = ",".join("?" * len(tickers))
        history_start = (date.today() - timedelta(days=730)).isoformat()
        history_rows = conn.execute(
            f"""SELECT UPPER(TRIM(ticker)) AS ticker, payment_date, SUM(amount) AS amount
                FROM dividend_payments
                WHERE profile_id IN ({placeholders})
                  AND UPPER(TRIM(ticker)) IN ({ticker_placeholders})
                  AND payment_date >= ?
                  AND payment_date <= ?
                  AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
                  AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
                GROUP BY UPPER(TRIM(ticker)), payment_date
                ORDER BY ticker, payment_date""",
            [*ids, *tickers, history_start, date.today().isoformat()],
        ).fetchall()
        history_by_ticker = {}
        last_payment_cash = {}
        payment_cash_by_ticker_date = {}
        for row in history_rows:
            parsed = _parse_timestamp_value(row["payment_date"])
            if parsed is not None:
                pay_iso = parsed.date().isoformat()
                history_by_ticker.setdefault(row["ticker"], []).append(pay_iso)
                try:
                    cash = float(row["amount"] or 0)
                except (TypeError, ValueError):
                    cash = 0.0
                if cash > 0:
                    last_payment_cash[row["ticker"]] = cash
                    payment_cash_by_ticker_date.setdefault(row["ticker"], {})[pay_iso] = round(cash, 2)
        # Per-account cash and import reach let a paid date combine recorded
        # cash with estimates for member accounts not imported that far yet.
        account_rows = conn.execute(
            f"""SELECT UPPER(TRIM(ticker)) AS ticker, profile_id, payment_date,
                       SUM(amount) AS amount
                FROM dividend_payments
                WHERE profile_id IN ({placeholders})
                  AND UPPER(TRIM(ticker)) IN ({ticker_placeholders})
                  AND payment_date >= ?
                  AND payment_date <= ?
                  AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
                  AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
                GROUP BY UPPER(TRIM(ticker)), profile_id, payment_date""",
            [*ids, *tickers, history_start, date.today().isoformat()],
        ).fetchall()
        cash_by_account = {}
        for row in account_rows:
            parsed = _parse_timestamp_value(row["payment_date"])
            try:
                cash = float(row["amount"] or 0)
            except (TypeError, ValueError):
                cash = 0.0
            if parsed is None or cash <= 0:
                continue
            day = cash_by_account.setdefault(row["ticker"], {}).setdefault(
                parsed.date().isoformat(), {}
            )
            pid = str(int(row["profile_id"]))
            day[pid] = round(day.get(pid, 0.0) + cash, 2)
        imported_through = {}
        reach_rows = conn.execute(
            f"""SELECT profile_id, MAX(payment_date) AS last_payment,
                       MAX(coverage_end_date) AS coverage_end
                FROM dividend_payments
                WHERE profile_id IN ({placeholders})
                  AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
                  AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
                GROUP BY profile_id""",
            ids,
        ).fetchall()
        for row in reach_rows:
            reached = [
                parsed.date() for parsed in (
                    _parse_timestamp_value(row["last_payment"]),
                    _parse_timestamp_value(row["coverage_end"]),
                ) if parsed is not None
            ]
            if reached:
                imported_through[int(row["profile_id"])] = min(
                    max(reached), date.today()
                ).isoformat()
        for holding in holdings:
            holding["payment_history"] = history_by_ticker.get(holding["ticker"], [])
            holding["payment_cash_by_date"] = payment_cash_by_ticker_date.get(holding["ticker"], {})
            holding["payment_cash_by_account"] = cash_by_account.get(holding["ticker"], {})
            for lot in holding.get("entitlement_lots") or []:
                lot["imported_through"] = imported_through.get(lot.get("profile_id"))
            amt = holding.get("amount")
            if (amt is None or amt <= 0) and holding["quantity"] > 0:
                cash = last_payment_cash.get(holding["ticker"])
                if cash:
                    holding["amount"] = round(cash / holding["quantity"], 6)
                    if not holding.get("payment_income"):
                        holding["payment_income"] = round(cash, 2)
                    if not holding.get("annual_income"):
                        payments = {
                            "52": 52, "W": 52, "M": 12, "Q": 4, "SA": 2, "S": 2, "A": 1,
                        }.get(str(holding.get("freq") or "").strip().upper(), 12)
                        holding["annual_income"] = round(cash * payments, 2)

    holdings.sort(key=lambda row: row["ticker"])
    return holdings


def _dividend_optimization_current_month(
    conn, holdings, events, is_aggregate, profile_ids, today=None
):
    """Blend recorded cash with the selected view's remaining month schedule.

    Optimization used to treat the current month exactly like a future month,
    so its annual-income rescaling could show less than the cash already paid.
    Recorded broker payments are authoritative through today. Only payments
    after that boundary are estimated from the current account's holdings.
    """
    today = today or datetime.date.today()
    month_key = today.strftime("%Y-%m")
    month_start = today.replace(day=1)
    read_ids = _cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
    read_ids = list(dict.fromkeys(int(pid) for pid in read_ids))
    if not read_ids:
        return {
            "month": month_key,
            "recorded_income": 0.0,
            "remaining_scheduled_income": 0.0,
            "total_income": 0.0,
            "recorded_rows": 0,
            "remaining_rows": 0,
            "recorded_source": "none",
        }

    placeholders = ",".join("?" * len(read_ids))
    actual_rows = conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, payment_date,
                   SUM(COALESCE(amount, 0)) AS amount
            FROM dividend_payments
            WHERE profile_id IN ({placeholders})
              AND payment_date >= ? AND payment_date <= ?
              AND LOWER(COALESCE(source, '')) NOT IN
                  ('refresh_estimate', 'projection', 'estimate', 'estimated')
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
            GROUP BY profile_id, UPPER(TRIM(ticker)), payment_date
            ORDER BY payment_date, ticker""",
        [*read_ids, month_start.isoformat(), today.isoformat()],
    ).fetchall()

    recorded_income = sum(float(row["amount"] or 0) for row in actual_rows)
    ticker_income = {}
    for row in actual_rows:
        ticker = str(row["ticker"] or "").strip().upper()
        if ticker:
            ticker_income[ticker] = ticker_income.get(ticker, 0.0) + float(row["amount"] or 0)
    ticker_income_complete = True
    actual_keys = {
        (str(row["ticker"] or "").strip().upper(), str(row["payment_date"] or "")[:10])
        for row in actual_rows
    }
    actual_profile_ids = {int(row["profile_id"]) for row in actual_rows}
    recorded_source = "dividend_payments" if actual_rows else "none"

    # Some older/import-only profiles store received cash solely as one monthly
    # total. Use that value only for members without exact payment rows, so an
    # aggregate can combine both ledger styles without double-counting.
    fallback_ids = [pid for pid in read_ids if pid not in actual_profile_ids]
    if fallback_ids:
        fallback_placeholders = ",".join("?" * len(fallback_ids))
        payout_rows = conn.execute(
            f"""SELECT profile_id, amount
                FROM monthly_payouts
                WHERE profile_id IN ({fallback_placeholders})
                  AND year = ? AND month = ?""",
            [*fallback_ids, today.year, today.month],
        ).fetchall()
        if payout_rows:
            recorded_income += sum(float(row["amount"] or 0) for row in payout_rows)
            recorded_source = "mixed" if actual_rows else "monthly_payouts"
            # Monthly payout totals have no ticker attribution.
            ticker_income_complete = False
            payout_profile_ids = {int(row["profile_id"]) for row in payout_rows}
            fallback_ids = [pid for pid in fallback_ids if pid not in payout_profile_ids]

    # Refresh stores month-to-date distribution history on each holding. It is
    # less precise than imported broker cash, but it is still an actual-to-date
    # source and prevents an account without transaction imports from showing a
    # current-month projection below what its holdings have already paid.
    if fallback_ids:
        fallback_placeholders = ",".join("?" * len(fallback_ids))
        holding_actual_rows = conn.execute(
            f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker,
                       SUM(COALESCE(current_month_income, 0)) AS amount
                FROM all_account_info
                WHERE profile_id IN ({fallback_placeholders})
                  AND COALESCE(quantity, 0) > 0
                  AND current_month_income IS NOT NULL
                GROUP BY profile_id, UPPER(TRIM(ticker))""",
            fallback_ids,
        ).fetchall()
        if holding_actual_rows:
            recorded_income += sum(
                float(row["amount"] or 0) for row in holding_actual_rows
            )
            for row in holding_actual_rows:
                ticker = str(row["ticker"] or "").strip().upper()
                if ticker:
                    ticker_income[ticker] = ticker_income.get(ticker, 0.0) + float(row["amount"] or 0)
            recorded_source = (
                "mixed" if recorded_source != "none" else "holding_actuals"
            )

    scheduled_rows = _project_dividend_payments_for_month(
        holdings, events, month_key
    )
    remaining = []
    for row in scheduled_rows:
        pay_date = str(row.get("calendar_pay_date") or "")[:10]
        ticker = str(row.get("ticker") or "").strip().upper()
        if pay_date > today.isoformat() or (
            pay_date == today.isoformat() and (ticker, pay_date) not in actual_keys
        ):
            remaining.append(row)

    remaining_income = sum(_dividend_payment_value(row) for row in remaining)
    for row in remaining:
        ticker = str(row.get("ticker") or "").strip().upper()
        if ticker:
            ticker_income[ticker] = ticker_income.get(ticker, 0.0) + _dividend_payment_value(row)
    return {
        "month": month_key,
        "recorded_income": round(recorded_income, 2),
        "remaining_scheduled_income": round(remaining_income, 2),
        "total_income": round(recorded_income + remaining_income, 2),
        "recorded_rows": len(actual_rows),
        "remaining_rows": len(remaining),
        "recorded_source": recorded_source,
        "ticker_income": {
            ticker: round(amount, 2)
            for ticker, amount in sorted(ticker_income.items())
        },
        "ticker_income_complete": ticker_income_complete,
    }


def _apply_payment_history_to_calendar_events(holdings, events):
    """Resolve each current calendar event through the shared Month pipeline."""
    if not events:
        return []
    payments_by_month = {}
    for event in events:
        pay_ts = _parse_timestamp_value(event.get("pay_date"))
        if pay_ts is None:
            continue
        month_key = pay_ts.strftime("%Y-%m")
        if month_key not in payments_by_month:
            payments_by_month[month_key] = _project_dividend_payments_for_month(
                holdings, events, month_key
            )

    resolved = []
    for original in events:
        event = dict(original)
        raw_pay_ts = _parse_timestamp_value(event.get("pay_date"))
        if raw_pay_ts is None or event.get("pay_estimated") is False:
            resolved.append(event)
            continue
        raw_pay_date = raw_pay_ts.date()
        ex_ts = _parse_timestamp_value(event.get("date"))
        ex_date = ex_ts.date() if ex_ts is not None else None
        month_key = raw_pay_ts.strftime("%Y-%m")
        candidates = [
            payment for payment in payments_by_month.get(month_key, [])
            if payment.get("ticker") == event.get("ticker")
        ]
        if ex_date is not None:
            candidates = [
                payment for payment in candidates
                if datetime.date.fromisoformat(payment["calendar_pay_date"]) >= ex_date
            ]
        if not candidates:
            resolved.append(event)
            continue
        payment = min(
            candidates,
            key=lambda item: abs(
                (datetime.date.fromisoformat(item["calendar_pay_date"]) - raw_pay_date).days
            ),
        )
        pay_date = datetime.date.fromisoformat(payment["calendar_pay_date"])
        event.update({
            "pay_date": pay_date.isoformat(),
            "pay_month": pay_date.strftime("%b"),
            "pay_day": str(pay_date.day),
            "pay_estimated": bool(payment.get("calendar_estimated", True)),
            "pay_source": payment.get("calendar_source", "projected"),
        })
        resolved.append(event)
    return resolved


def _cached_dividend_calendar_events(holdings, is_aggregate, profile_ids):
    """Return cached calendar events without initiating provider lookups."""
    _, cache_key = _dividend_calendar_frame_and_cache_key(
        holdings, is_aggregate, profile_ids,
    )
    if cache_key is None:
        return []
    return _cache_get(_DIVIDEND_CALENDAR_CACHE, cache_key)


def _build_cal_events(holdings=None, is_aggregate=None, profile_ids=None):
    """Serialize cache misses so concurrent screens share one provider lookup."""
    with _DIVIDEND_CALENDAR_BUILD_LOCK:
        return _build_cal_events_locked(holdings, is_aggregate, profile_ids)


def _canonical_upcoming_dividends(today=None):
    """Build Dashboard events from the same resolved schedule as the calendar."""
    is_aggregate, profile_ids = get_profile_filter()
    conn = get_connection()
    try:
        holdings = _dividend_calendar_holdings_for_view(
            conn, is_aggregate, profile_ids
        )
    finally:
        conn.close()
    calendar_events = _build_cal_events(holdings, is_aggregate, profile_ids)
    if not calendar_events:
        return []

    today = today or datetime.date.today()
    week_end = today + datetime.timedelta(days=7)
    cache_key = (
        "aggregate" if is_aggregate else "profile",
        tuple(profile_ids),
        today.isoformat(),
        _rows_signature(
            calendar_events,
            ("ticker", "date", "pay_date", "amount", "quantity", "pay_estimated"),
        ),
    )
    cached = _cache_get(_UPCOMING_DIVIDENDS_CACHE, cache_key)
    if cached is not None:
        return cached

    frequency_labels = {
        "W": "Weekly", "52": "Weekly", "M": "Monthly", "Q": "Quarterly",
        "SA": "Semi-Annual", "S": "Semi-Annual", "A": "Annual",
    }
    events = []
    for event in calendar_events:
        ex_ts = _parse_timestamp_value(event.get("date"))
        pay_ts = _parse_timestamp_value(event.get("pay_date"))
        if ex_ts is None or pay_ts is None:
            continue
        ex_date = ex_ts.date()
        pay_date = pay_ts.date()
        # Show approaching ex-dates and already-earned distributions that are
        # still waiting for their resolved pay date.
        if ex_date > week_end or pay_date < today:
            continue
        frequency = str(event.get("freq") or "").strip().upper()
        events.append({
            "ticker": event.get("ticker"),
            "description": event.get("description"),
            "ex_date": ex_date.isoformat(),
            "ex_weekday": ex_date.strftime("%a"),
            "pay_date": pay_date.isoformat(),
            "pay_weekday": pay_date.strftime("%a"),
            "pay_estimated": bool(event.get("pay_estimated", True)),
            "pay_source": event.get("pay_source"),
            "amount": event.get("amount") or 0,
            "est_payment": round(_dividend_payment_value(event), 2),
            "frequency": frequency,
            "freq_label": (
                event.get("distribution_type")
                or frequency_labels.get(frequency, frequency.title())
            ),
            "color": event.get("color") or "#7ecfff",
        })

    events.sort(key=lambda event: (event["ex_date"], event["ticker"]))
    _cache_set(_UPCOMING_DIVIDENDS_CACHE, cache_key, events)
    return events


def _apply_resolved_pay_dates(rows, events, output_format="%m/%d/%y"):
    """Overlay calendar dividend dates and amounts on API rows without mutating storage."""
    event_by_ticker = {
        str(event.get("ticker") or "").strip().upper(): event
        for event in events or []
    }
    for row in rows or []:
        ticker = str(row.get("ticker") or "").strip().upper()
        event = event_by_ticker.get(ticker)
        if not event:
            continue
        pay_ts = _parse_timestamp_value(event.get("pay_date"))
        if pay_ts is not None:
            row["stored_div_pay_date"] = row.get("div_pay_date")
            row["div_pay_date"] = pay_ts.strftime(output_format)
            row["div_pay_date_estimated"] = bool(event.get("pay_estimated", True))
            row["div_pay_date_source"] = event.get("pay_source") or (
                "confirmed" if event.get("pay_estimated") is False else "schedule"
            )
        ex_fmt = _format_holding_date(event.get("date"), output_format)
        if ex_fmt:
            row["ex_div_date"] = ex_fmt
        try:
            amount = float(event.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if amount > 0 and not (row.get("div") and float(row.get("div") or 0) > 0):
            row["div"] = amount
        try:
            annual = float(event.get("annual_income") or 0)
        except (TypeError, ValueError):
            annual = 0.0
        if annual > 0 and not (row.get("estim_payment_per_year") and float(row.get("estim_payment_per_year") or 0) > 0):
            row["estim_payment_per_year"] = annual
            cv = float(row.get("current_value") or 0)
            pv = float(row.get("purchase_value") or 0)
            if cv > 0:
                row["current_annual_yield"] = annual / cv
            if pv > 0:
                row["annual_yield_on_cost"] = annual / pv
            row["approx_monthly_income"] = annual / 12.0
    return rows


def _persist_calendar_dividend_metadata(events):
    """Write issuer/calendar dividend metadata onto holdings that are still blank."""
    if not events:
        return
    conn = get_connection()
    try:
        for event in events:
            ticker = str(event.get("ticker") or "").strip().upper()
            if not ticker or event.get("entitlement_rolled"):
                continue
            ex_fmt = _format_holding_date(event.get("date"))
            pay_fmt = _format_holding_date(event.get("pay_date"))
            try:
                amount = float(event.get("amount") or 0)
            except (TypeError, ValueError):
                amount = 0.0
            freq = str(event.get("freq") or "W").strip().upper()
            freq_mult = {"W": 52, "52": 52, "M": 12, "Q": 4, "SA": 2, "A": 1}.get(freq, 12)
            rows = conn.execute(
                """SELECT profile_id, quantity, current_value, purchase_value, div,
                          ex_div_date, div_pay_date, estim_payment_per_year, div_frequency,
                          div_manual_until, div_dates_manual_until, div_frequency_locked
                   FROM all_account_info
                   WHERE ticker = ? AND COALESCE(quantity, 0) > 0""",
                (ticker,),
            ).fetchall()
            for row in rows:
                if _manual_dividend_override_active(row["div_dates_manual_until"]):
                    continue
                sets = []
                vals = []
                if ex_fmt and not (row["ex_div_date"] or "").strip():
                    sets.append("ex_div_date = ?")
                    vals.append(ex_fmt)
                if pay_fmt and not (row["div_pay_date"] or "").strip():
                    sets.append("div_pay_date = ?")
                    vals.append(pay_fmt)
                if amount > 0 and not _manual_dividend_override_active(row["div_manual_until"]):
                    if not (row["div"] or 0):
                        qty = float(row["quantity"] or 0)
                        cv = float(row["current_value"] or 0)
                        pv = float(row["purchase_value"] or 0)
                        annual = amount * qty * freq_mult
                        sets.extend([
                            "div = ?",
                            "estim_payment_per_year = ?",
                            "approx_monthly_income = ?",
                            "current_annual_yield = ?",
                            "annual_yield_on_cost = ?",
                        ])
                        vals.extend([
                            amount,
                            annual,
                            annual / 12.0 if annual else 0,
                            (annual / cv) if cv > 0 else 0,
                            (annual / pv) if pv > 0 else 0,
                        ])
                if not row["div_frequency_locked"] and freq and not str(row["div_frequency"] or "").strip():
                    sets.append("div_frequency = ?")
                    vals.append(freq)
                if not sets:
                    continue
                vals.extend([ticker, row["profile_id"]])
                conn.execute(
                    f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
                    vals,
                )
        conn.commit()
    except Exception:
        conn.rollback()
    finally:
        conn.close()


def _recorded_month_cash_outside_holdings(conn, is_aggregate, profile_ids, holdings, today=None):
    """This month's recorded cash for tickers the calendar no longer holds.

    The calendar's universe is current positions, so a fund that paid this
    month and was then sold in full drops off it, and its cash would vanish
    from the month. Same accounts and same estimate filter as the calendar's
    own payment history. Returns {ticker: {pay_date: amount}}.
    """
    today = today or datetime.date.today()
    ids = list(dict.fromkeys(
        int(pid) for pid in (_cash_profile_ids_for_read(conn, is_aggregate, profile_ids) or [])
        if pid is not None
    ))
    if not ids:
        return {}
    held = {str(h.get("ticker") or "").strip().upper() for h in holdings or []}
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"""SELECT UPPER(TRIM(ticker)) AS ticker, payment_date, SUM(amount) AS amount
            FROM dividend_payments
            WHERE profile_id IN ({placeholders})
              AND payment_date >= ?
              AND payment_date <= ?
              AND TRIM(COALESCE(ticker, '')) != ''
              AND LOWER(COALESCE(source, '')) != 'refresh_estimate'
              AND LOWER(COALESCE(source, '')) NOT LIKE '%estimate%'
            GROUP BY UPPER(TRIM(ticker)), payment_date""",
        [*ids, today.replace(day=1).isoformat(), today.isoformat()],
    ).fetchall()
    outside = {}
    for row in rows:
        ticker = row["ticker"]
        parsed = _date_from_value(row["payment_date"])
        try:
            amount = float(row["amount"] or 0)
        except (TypeError, ValueError):
            amount = 0.0
        if ticker in held or parsed is None or amount <= 0:
            continue
        day = outside.setdefault(ticker, {})
        day[parsed.isoformat()] = round(day.get(parsed.isoformat(), 0.0) + amount, 2)
    return outside


def _safe_float(value):
    if value is None:
        return None
    try:
        s = str(value).strip().replace("$", "").replace(",", "").replace("+", "").replace("%", "")
        if not s or s == "-" or s.upper() in ("NA", "N/A"):
            return None
        return float(s)
    except (ValueError, TypeError):
        return None
# ── Buy / Sell Signals ─────────────────────────────────────────────────────────

SIGNAL_COLOR = {"BUY": "#00c853", "SELL": "#d50000", "NEUTRAL": "#f9a825"}
SIGNAL_ORDER = {"BUY": 0, "NEUTRAL": 1, "SELL": 2}

SECTOR_WATCHLIST = [
    "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY",
]
ALT_WATCHLIST = [
    "HDG", "HFGM", "WTMF", "DBMF", "HFMF", "GMOM", "MFUT", "CFIT", "GAA",
    "RPAR", "IRVH", "WTIP", "RLY", "FTLS", "BTAL", "CSM", "WTLS", "ORR",
    "NLSI", "TAIL", "KMLM", "CTA", "MNA",
]
BSS_WATCHLIST_NAMES = {
    "XLB": "Materials Select Sector SPDR Fund",
    "XLC": "Communication Services Select Sector SPDR Fund",
    "XLE": "Energy Select Sector SPDR Fund",
    "XLF": "Financial Select Sector SPDR Fund",
    "XLI": "Industrial Select Sector SPDR Fund",
    "XLK": "Technology Select Sector SPDR Fund",
    "XLP": "Consumer Staples Select Sector SPDR Fund",
    "XLRE": "Real Estate Select Sector SPDR Fund",
    "XLU": "Utilities Select Sector SPDR Fund",
    "XLV": "Health Care Select Sector SPDR Fund",
    "XLY": "Consumer Discretionary Select Sector SPDR Fund",
    "HDG": "ProShares Hedge Replication ETF",
    "HFGM": "Unlimited HFGM Global Macro ETF",
    "WTMF": "WisdomTree Managed Futures Strategy Fund",
    "DBMF": "iMGP DBi Managed Futures Strategy ETF",
    "HFMF": "Unlimited HFMF Managed Futures ETF",
    "GMOM": "Cambria Global Momentum ETF",
    "MFUT": "Cambria Managed Futures Strategy ETF",
    "CFIT": "Cambria Fixed Income Trend ETF",
    "GAA": "Cambria Global Asset Allocation ETF",
    "RPAR": "RPAR Risk Parity ETF",
    "IRVH": "Global X Interest Rate Volatility & Inflation Hedge ETF",
    "WTIP": "WisdomTree Inflation Plus Fund",
    "RLY": "SPDR SSgA Multi-Asset Real Return ETF",
    "FTLS": "First Trust Long/Short Equity ETF",
    "BTAL": "AGFiQ US Market Neutral Anti-Beta Fund",
    "CSM": "ProShares Large Cap Core Plus",
    "WTLS": "WisdomTree Efficient Long/Short U.S. Equity Fund",
    "ORR": "Militia Long/Short Equity ETF",
    "NLSI": "NEOS Long/Short Equity Income ETF",
    "TAIL": "Cambria Tail Risk ETF",
    "KMLM": "KFA Mount Lucas Index Strategy ETF",
    "CTA": "Simplify Managed Futures Strategy ETF",
    "MNA": "IQ Merger Arbitrage ETF",
}


def _bss_ao(high, low, zero_buffer=0.0):
    if len(high) < 34:
        return "NEUTRAL", None, ""
    mid = (high + low) / 2
    ao_v = (mid.rolling(5).mean() - mid.rolling(34).mean()).dropna()
    if len(ao_v) < 2:
        return "NEUTRAL", None, ""
    cur, prv = float(ao_v.iloc[-1]), float(ao_v.iloc[-2])
    direction = "Rising" if cur > prv else ("Falling" if cur < prv else "Flat")
    buffer = max(0.0, float(zero_buffer or 0.0))
    if cur > buffer and cur > prv:
        return "BUY", cur, direction
    if cur < -buffer and cur < prv:
        return "SELL", cur, direction
    return "NEUTRAL", cur, direction


def _bss_rsi(close, period=14, buy_below=30.0, sell_above=70.0):
    if len(close) < period + 1:
        return "NEUTRAL", None
    delta = close.diff()
    avg_gain = delta.clip(lower=0).ewm(com=period - 1, adjust=False, min_periods=period).mean()
    avg_loss = (-delta).clip(lower=0).ewm(com=period - 1, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss
    val = float((100 - 100 / (1 + rs)).iloc[-1])
    if pd.isna(val):
        return "NEUTRAL", None
    if val < float(buy_below):
        return "BUY", val
    if val > float(sell_above):
        return "SELL", val
    return "NEUTRAL", val


def _bss_macd(close):
    if len(close) < 26:
        return "NEUTRAL"
    macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    sig_line = macd_line.ewm(span=9, adjust=False).mean()
    m, s = float(macd_line.iloc[-1]), float(sig_line.iloc[-1])
    if pd.isna(m) or pd.isna(s):
        return "NEUTRAL"
    return "BUY" if m > s else "SELL"


def _bss_sma(close, period, buffer_pct=1.0):
    if len(close) < period:
        return "NEUTRAL", None, None
    sma_val = close.rolling(period).mean().iloc[-1]
    price = close.iloc[-1]
    if pd.isna(sma_val) or pd.isna(price) or float(sma_val) == 0:
        return "NEUTRAL", None, None
    sma_f, price_f = float(sma_val), float(price)
    pct = (price_f - sma_f) / sma_f * 100
    buffer_frac = max(0.0, float(buffer_pct or 0.0)) / 100.0
    if price_f > sma_f * (1.0 + buffer_frac):
        return "BUY", sma_f, pct
    if price_f < sma_f * (1.0 - buffer_frac):
        return "SELL", sma_f, pct
    return "NEUTRAL", sma_f, pct


def _slow_stochastic(high, low, close, k_period=14, k_smooth=3, d_period=3):
    """Slow Stochastic. Returns (slow_k, slow_d) latest values."""
    needed = k_period + k_smooth + d_period
    if len(close) < needed:
        return None, None
    lowest_low = low.rolling(k_period).min()
    highest_high = high.rolling(k_period).max()
    denom = highest_high - lowest_low
    denom = denom.replace(0, float("nan"))
    raw_k = (close - lowest_low) / denom * 100
    slow_k = raw_k.rolling(k_smooth).mean()
    slow_d = slow_k.rolling(d_period).mean()
    k_val = float(slow_k.iloc[-1]) if not pd.isna(slow_k.iloc[-1]) else None
    d_val = float(slow_d.iloc[-1]) if not pd.isna(slow_d.iloc[-1]) else None
    return k_val, d_val


def _bss_vote(signals, weights=None, required_pct=50.0):
    """Weighted vote: BUY or SELL must exceed required_pct of active weight."""
    if weights is None:
        weights = [1.0] * len(signals)
    valid = [
        (signal, max(0.0, float(weight or 0.0)))
        for signal, weight in zip(signals, weights)
        if signal is not None and float(weight or 0.0) > 0
    ]
    total_weight = sum(weight for _, weight in valid)
    if total_weight <= 0:
        return "NEUTRAL"
    threshold = total_weight * max(0.0, min(100.0, float(required_pct))) / 100.0
    if sum(weight for signal, weight in valid if signal == "BUY") > threshold:
        return "BUY"
    if sum(weight for signal, weight in valid if signal == "SELL") > threshold:
        return "SELL"
    return "NEUTRAL"


def _bss_coverage(
    close,
    divs_series,
    benchmark_close=None,
    low_ratio=0.25,
    high_ratio=0.75,
    hard_decline_pct=50.0,
    hard_deficit_pct=5.0,
    deficit_pct=None,
):
    """Compute benchmark-adjusted NAV erosion ratio for Buy/Sell Signals.

    ratio = fund price decline / TTM distribution yield, only when benchmark is flat/up
    Lower is better. Ratio bands and the hard price-decline override are adjustable.
    Returns (ratio, signal, nav_erosion_label).
    """
    ratio = _nav_adjusted_erosion_ratio(close, divs_series, benchmark_close if benchmark_close is not None else close)
    price_change_pct = None
    try:
        clean = close.dropna()
        if len(clean) >= 2 and float(clean.iloc[0]) > 0:
            price_change_pct = (float(clean.iloc[-1]) - float(clean.iloc[0])) / float(clean.iloc[0]) * 100
    except Exception:
        price_change_pct = None
    erosion = _nav_erosion_from_adjusted_ratio(
        ratio,
        price_change_pct=price_change_pct,
        deficit_pct=deficit_pct,
        low_ratio=low_ratio,
        high_ratio=high_ratio,
        hard_decline_pct=hard_decline_pct,
        hard_deficit_pct=hard_deficit_pct,
    )
    signal = "BUY" if erosion == "Low" else "SELL" if erosion == "High" else "NEUTRAL" if erosion == "Medium" else None
    return ratio, signal, erosion


def _bss_sharpe(close, risk_free_annual=0.05):
    import numpy as np
    try:
        if len(close) < 30:
            return None
        daily_ret = close.pct_change().dropna()
        if len(daily_ret) < 30:
            return None
        std = float(daily_ret.std())
        if std == 0 or np.isnan(std):
            return None
        return round((float(daily_ret.mean()) - risk_free_annual / 252) / std * np.sqrt(252), 2)
    except Exception:
        return None


def _bss_sortino(close, risk_free_annual=0.05):
    import numpy as np
    try:
        if len(close) < 30:
            return None
        daily_ret = close.pct_change().dropna()
        if len(daily_ret) < 30:
            return None
        neg_ret = daily_ret[daily_ret < 0]
        if len(neg_ret) == 0:
            return None
        down_std = float(neg_ret.std())
        if down_std == 0 or np.isnan(down_std):
            return None
        return round((float(daily_ret.mean()) - risk_free_annual / 252) / down_std * np.sqrt(252), 2)
    except Exception:
        return None




def _stock_checklist_fund_kind(quote_type, info, name):
    """Classify a ticker as a fund kind (or None for an ordinary stock).

    ETFs and mutual funds are detected from quoteType; closed-end funds and
    BDCs report as EQUITY on Yahoo, so they are caught via the shared
    legal-type classifier. REITs are treated as stocks (they file normal
    company financials), so they are NOT flagged here.
    """
    summary = _research_info_value(info, "longBusinessSummary") or ""
    industry = _research_info_value(info, "industry", "industryDisp") or ""
    legal = (_derive_legal_type(quote_type, summary, None, None, name, industry) or "").lower()
    if quote_type == "ETF" or "exchange traded fund" in legal:
        return "ETF"
    if quote_type in {"MUTUALFUND", "MONEYMARKET"} or "mutual fund" in legal:
        return "Mutual Fund"
    if "business development" in legal:
        return "BDC"
    if "closed" in legal:
        return "Closed-End Fund"
    # Many closed-end funds report as EQUITY with no legalType; their summaries
    # phrase it loosely ("close ended", "closed-end management investment
    # company"), which the shared classifier misses — catch those here.
    s = summary.lower().replace("-", " ")
    if ("close end" in s or "closed end" in s) and ("fund" in s or "investment company" in s):
        return "Closed-End Fund"
    if "business development company" in s:
        return "BDC"
    return None


def _request_signal_formula():
    """Buy / Sell signal rules from the request's query string.

    The Signal Dashboard and the Watchlist share these rules; the client sends
    the values saved under Settings -> Grading & Signal Formulas. A missing or
    malformed value falls back to the default and is clamped to its range.
    """
    def _formula_arg(name, default, minimum=0.0, maximum=100.0):
        try:
            value = float(request.args.get(name, default))
        except (TypeError, ValueError):
            value = float(default)
        return max(minimum, min(maximum, value))

    formula = {
        "ao_zero_buffer": _formula_arg("ao_zero_buffer", 0.0),
        "rsi_buy_below": _formula_arg("rsi_buy_below", 30.0),
        "rsi_sell_above": _formula_arg("rsi_sell_above", 70.0),
        "sma_buffer_pct": _formula_arg("sma_buffer_pct", 1.0),
        "majority_pct": _formula_arg("majority_pct", 50.0, 1.0, 100.0),
        "nav_buy_max_ratio": _formula_arg("nav_buy_max_ratio", 0.25, 0.0, 100.0),
        "nav_sell_above_ratio": _formula_arg("nav_sell_above_ratio", 0.75, 0.0, 100.0),
        "nav_hard_decline_pct": _formula_arg("nav_hard_decline_pct", 50.0, 0.0, 100.0),
        "nav_hard_deficit_pct": _formula_arg("nav_hard_deficit_pct", 5.0, 0.0, 100.0),
        "weights": {
            "ao": _formula_arg("weight_ao", 1.0, 0.0, 10.0),
            "rsi": _formula_arg("weight_rsi", 1.0, 0.0, 10.0),
            "macd": _formula_arg("weight_macd", 1.0, 0.0, 10.0),
            "sma50": _formula_arg("weight_sma50", 1.0, 0.0, 10.0),
            "sma200": _formula_arg("weight_sma200", 1.0, 0.0, 10.0),
            "nav": _formula_arg("weight_nav", 1.0, 0.0, 10.0),
        },
    }
    if formula["rsi_buy_below"] >= formula["rsi_sell_above"]:
        formula["rsi_buy_below"], formula["rsi_sell_above"] = 30.0, 70.0
    formula["nav_sell_above_ratio"] = max(
        formula["nav_buy_max_ratio"], formula["nav_sell_above_ratio"]
    )
    return formula


def _nav_rule_bands(formula=None):
    """Saved NAV severity bands. Defaults match the historical fixed rules."""
    formula = formula or _request_signal_formula()
    return {
        "low_ratio": formula["nav_buy_max_ratio"],
        "high_ratio": formula["nav_sell_above_ratio"],
        "hard_decline_pct": formula["nav_hard_decline_pct"],
        "hard_deficit_pct": formula["nav_hard_deficit_pct"],
    }


def _signal_formula_weights(formula):
    """Vote weights in the order AO, RSI, MACD, SMA 50, SMA 200, NAV."""
    weights = formula["weights"]
    return [weights["ao"], weights["rsi"], weights["macd"], weights["sma50"], weights["sma200"], weights["nav"]]
# ── NAV Erosion Back-Tester ────────────────────────────────────────────────────

# ── NAV Erosion screens ───────────────────────────────────────────────────────
# Both screens show the Dashboard's assessment of each fund (the shared
# _run_nav_assessment) beside a dollar back-test built from the same closes,
# payouts, dates and reference, so a fund reads the same on all three.

def _nav_screen_reference_choices(typed, info, saved):
    """Reference choices for a NAV Erosion screen run.

    A blank benchmark box uses exactly what the Dashboard uses for that fund:
    a reference saved there, the Include (manual) benchmark, or the automatic
    one. A typed ticker applies to this run only. Older saved screener rows
    hold the previous automatic mapping (IYRI -> SPY), so a box matching that
    mapping, the holding's own benchmark or the Dashboard's reference counts
    as blank instead of quietly replacing the Dashboard's reference.
    Returns (choices, {ticker: typed symbol used}, {ticker: note}).
    """
    choices = _nav_saved_reference_choices(saved)
    used, notes = {}, {}
    for ticker, raw in typed.items():
        symbol = str(raw or "").strip().upper()
        if not symbol:
            continue
        fund = info.get(ticker) or {}
        try:
            plan = nav_reference_plan(ticker, fund, nav_guidance(ticker, fund), choices.get(ticker))
        except ValueError:
            plan = {"selected": None, "legs": []}
        same = {_nav_benchmark_builtin(ticker), str(fund.get("nav_benchmark_override") or "").strip().upper(),
                plan.get("selected")}
        if len(plan.get("legs") or []) == 1:
            same.add(plan["legs"][0]["symbol"])
        if symbol in same:
            continue
        try:
            choices[ticker] = validate_nav_reference_choice({"mode": "symbol", "symbol": symbol})
            used[ticker] = symbol
        except ValueError:
            notes[ticker] = (f"Benchmark {symbol} is not a single ticker, so "
                             f"{plan.get('selected') or 'the automatic reference'} was used.")
    return choices, used, notes


def _nav_screen_reference_source(row, typed):
    plan = row["reference"]
    if typed:
        return "Your benchmark for this run"
    if plan.get("manual"):
        return "Your Include (manual) benchmark"
    if plan.get("automatic"):
        return "Automatic, inferred" if plan.get("inferred") else "Automatic"
    return "Saved on the Dashboard" if plan.get("legs") else "No reference"


def _nav_screen_backtest(market, row, start, end, amount, reinvest_pct, price_loader):
    """Month-by-month dollar back-test on the NAV assessment's own data.

    Uses the assessment's dates, closes, payouts and reference, so the dollar
    results line up with the result shown for the fund. Distributions are
    reinvested at each month's last close. Returns (monthly rows, summary);
    raises ValueError with a readable message when there is no usable history.
    """
    prices = {}
    for item in (market or {}).get("prices", []):
        day = datetime.date.fromisoformat(item["date"])
        if day <= end:
            prices[day] = float(item["close"])
    screen = row.get("price_screen") or {}
    if screen.get("status") == "available":
        first, last = datetime.date.fromisoformat(screen["start"]), datetime.date.fromisoformat(screen["end"])
    else:
        days = sorted(prices)
        before = [day for day in days if day <= start]
        first = before[-1] if before else (days[0] if days else None)
        last = days[-1] if days else None
    if first is None or last is None or first >= last or first not in prices or last not in prices:
        raise ValueError(f"Not enough price history for {row['ticker']} in that date range.")
    paid = {}
    for item in (market or {}).get("distributions", []):
        day = datetime.date.fromisoformat(item["date"])
        if first < day <= last:
            paid[day] = paid.get(day, 0.0) + float(item["amount"])
    try:
        ref_index = reference_price_index(row["reference"], first, last, price_loader)
    except Exception:
        ref_index = None
    ref_days = sorted(ref_index) if ref_index else []

    def ref_level(day):
        i = bisect.bisect_right(ref_days, day) - 1
        return ref_index[ref_days[i]] if i >= 0 else None

    windows = {window["end"][:7]: window for window in (screen.get("persistence") or {}).get("windows") or []}
    month_end = {}
    for day in sorted(day for day in prices if first < day <= last):
        month_end[(day.year, day.month)] = day
    p0 = prices[first]
    shares = amount / p0
    rows, prev_price, prev_ref = [], p0, 1.0
    cum_dist = cum_reinvested = cum_bought = per_share = 0.0
    for (year, month), day in month_end.items():
        price = prices[day]
        div = sum(value for paid_day, value in paid.items() if (paid_day.year, paid_day.month) == (year, month))
        total_dist = div * shares
        reinvest_amt = total_dist * reinvest_pct / 100.0
        bought = reinvest_amt / price
        shares += bought
        cum_dist += total_dist
        cum_reinvested += reinvest_amt
        cum_bought += bought
        per_share += div
        level = ref_level(day) if ref_days else None
        breakeven = amount / price
        window = windows.get(f"{year:04d}-{month:02d}") or {}
        rows.append({
            "date": day.strftime("%b %Y"), "month_end": day.isoformat(),
            "price": round(price, 4), "price_delta_pct": round((price / prev_price - 1) * 100, 2),
            "benchmark_price": round(p0 * level, 4) if level else None,
            "benchmark_delta_pct": round((level / prev_ref - 1) * 100, 2) if level else None,
            "div_per_share": round(div, 4), "total_dist": round(total_dist, 2), "reinvested": round(reinvest_amt, 2),
            "shares_bought": round(bought, 4), "total_shares": round(shares, 4),
            "portfolio_val": round(shares * price, 2), "breakeven_sh": round(breakeven, 4),
            "shares_deficit": round(breakeven - shares, 4),
            # The assessment's own completed-month check for this month.
            "reference_return": window.get("reference_return"),
            "same_cash_gap_rate": window.get("reference_gap_rate"),
            "reference_flat_or_up": window.get("supportive"),
            "erosion_month": window.get("qualifies"),
            "paid_above_reference": window.get("payouts_exceed_reference_return"),
        })
        prev_price, prev_ref = price, level or prev_ref
    final_price = prices[last]
    final_value = shares * final_price
    breakeven = amount / final_price
    deficit = breakeven - shares
    cash_taken = cum_dist - cum_reinvested
    ending_wealth = final_value + cash_taken
    ref_change = ref_index[last] - 1 if ref_index and last in ref_index else None
    return rows, {
        "benchmark": row["reference"].get("selected"),
        "actual_start": first.isoformat(), "actual_end": last.isoformat(),
        "start_price": round(p0, 4), "end_price": round(final_price, 4),
        "price_chg_pct": round((final_price / p0 - 1) * 100, 2),
        "benchmark_return_pct": round(ref_change * 100, 2) if ref_change is not None else None,
        "total_dist": round(cum_dist, 2), "total_shares_bought": round(cum_bought, 4),
        "total_reinvested": round(cum_reinvested, 2), "cash_taken": round(cash_taken, 2),
        "final_value": round(final_value, 2), "ending_wealth": round(ending_wealth, 2),
        "gain_loss_dollar": round(final_value - amount, 2),
        "gain_loss_pct": round((final_value - amount) / amount * 100, 2),
        "total_return_dollar": round(ending_wealth - amount, 2),
        "total_return_pct": round((ending_wealth - amount) / amount * 100, 2),
        "final_deficit": round(deficit, 4), "final_deficit_pct": round(deficit / breakeven * 100, 2),
        "has_price_deficit": deficit > 0, "distributions_per_share": round(per_share, 6),
    }


def _nav_screen_dates(data_get):
    start, end = data_get("start", ""), data_get("end", "")
    if not start or not end:
        raise ValueError("Please select both start and end dates.")
    start, end = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
    if end < start:
        raise ValueError("End date must be on or after start date.")
    return start, end


def _nav_screen_notes(row, summary, start, note=None):
    notes = [note] if note else []
    actual = datetime.date.fromisoformat(summary["actual_start"])
    if (actual - start).days > 30:
        notes.append(f"{row['ticker']} only has data going back to {actual.strftime('%B %d, %Y')}; results start there.")
    if summary["benchmark_return_pct"] is None and row["reference"].get("legs"):
        notes.append(f"No price history for {row['reference'].get('selected')} over these dates, so it is not drawn.")
    return " ".join(notes) or None
# ── NAV Erosion Portfolio Screener ─────────────────────────────────────────────

def _nav_erosion_portfolio_profile_scope(conn):
    agg_id = _request_aggregate_id()
    if agg_id is not None:
        pids = _get_aggregate_member_profile_ids(conn, agg_id)
        return pids or [1], "aggregate"

    profile_id = get_profile_id()
    if profile_id == 1:
        pids = _get_owner_source_profile_ids(conn)
        return pids or [1], "owner"
    return [profile_id], "profile"
INCOME_ETFS = [
    "SPYI", "QQQI", "MLPI", "TSPY", "TDAQ", "TDAX", "TSYX", "IWMI", "JEPQ", "CHPY", "ULTY", "O", "MAIN", "PBDC", "XQQI",
    # VistaShares income-oriented ETFs
    "ACKY", "OMAH", "QUSA", "DRKY", "SIOO", "TPRY", "BTYB",
    # Kurv ETF lineup
    "KQQQ", "KYLD", "KGLD", "KSLV", "KCOP", "AMZP", "AAPY", "GOOP", "MSFY", "NFLP", "TSLP",
    # Global X covered-call / option-income ETFs
    "QYLD", "XYLD", "RYLD", "DJIA", "QYLG", "XYLG", "TYLG", "EDGQ", "EDGX", "QRMI", "XRMI", "QCLR", "XCLR",
    # Amplify income / option-income ETFs
    "BAGY", "BITY", "DIVO", "QDVO", "IDVO", "HCOW", "HAKY", "ETTY", "SLJY",
    # Goldman Sachs / First Trust option-income ETFs
    "GPIQ", "GPIX", "FTQI",
    # XFunds / Nicholas Wealth income ETFs
    "GIAX", "BLOX", "FIAX", "FIZY", "WEPN", "NUKX", "GLDN", "SLVX",
    # NEOS ETF lineup
    "SPYI", "QQQI", "IWMI", "IYRI", "BTCI", "ETHI", "NEHI", "NIHI", "MLPI",
    "IAUI", "HYBI", "CSHI", "QQQH", "SPYH", "XQQI", "XSPI",
    # REX Shares income lineup
    "ATCL", "FEPI", "AIPI", "CEPI", "ULTI", "GIF",
    "COII", "MSII", "NVII", "TSII", "HOII", "PLTI", "CWII", "LLII", "WMTI", "TLDR",
    # Quantify Funds option-income lineup
    "ISBG", "ISSB",
    # GraniteShares YieldBOOST core index / broad income funds
    "YSPY", "TQQY", "YBST", "YBTY",
    # GraniteShares YieldBOOST single-name / thematic income funds
    "NVYY", "XBTY", "MTYY", "PLYY", "MAAY", "IOYY", "RTYY", "HMYY",
]

# Single-stock ETFs — highest risk, destroy portfolio scores.
# Only recommended as BUY in optimize_income or balanced at 100%.
_DEFAULT_SINGLE_STOCK_ETFS = {
    # YieldMax single-stock option-income ETFs
    "TSLY", "NVDY", "CONY", "AMZY", "MSFO", "APLY", "GOOY", "FBY",
    "NFLY", "DISO", "PYPY", "SQY", "AMDY", "OARK", "MRNY", "SNOY",
    "JPMO", "BABO", "TSMY", "YBIT", "PLTY", "FIAT", "GMEY", "MARO",
    "CRSH", "ABNY", "SMCY", "MSTY", "METY", "FIVY", "LFGY",
    # YieldMax multi-single-stock baskets (composed entirely of single-stock ETFs)
    "ULTY", "YMAG", "YMAX",
    # Kurv single-stock
    "TSLP", "NVDP",
    # GraniteShares / REX single-stock leveraged
    "NVDL", "TSLL", "CONL", "AMDL",
}


# Cached ticker sets derived from the user-editable settings list. All three are
# dropped together by _invalidate_single_stock_etf_caches() when that list is
# saved, so edits on the Settings screen take effect without a backend restart.
_single_stock_etf_cache = None
_option_income_ticker_cache = None
_ticker_strategy_override_cache = None


def _invalidate_single_stock_etf_caches():
    """Drop the cached ticker sets after the user edits the settings list."""
    global _single_stock_etf_cache, _option_income_ticker_cache
    global _ticker_strategy_override_cache
    _single_stock_etf_cache = None
    _option_income_ticker_cache = None
    _ticker_strategy_override_cache = None


def _get_single_stock_etfs():
    """Return built-in set merged with any user-added tickers from settings.

    Cached because this is consulted once per fund row while scanning, and
    opening a fresh SQLite connection for each row cost hundreds of round
    trips per scan.
    """
    global _single_stock_etf_cache
    if _single_stock_etf_cache is not None:
        return set(_single_stock_etf_cache)
    result = set(_DEFAULT_SINGLE_STOCK_ETFS)
    try:
        conn = get_connection()
        # close() must be in a finally: this runs at import time, before the
        # tables exist on a fresh database, and the SELECT below then raises.
        # Leaving it inside the try leaked the connection for the life of the
        # process — which on Windows keeps a lock on the database file.
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = 'single_stock_etfs'").fetchone()
        finally:
            conn.close()
        if row and row["value"]:
            user_tickers = {t.strip().upper() for t in row["value"].split(",") if t.strip()}
            result |= user_tickers
    except Exception:
        # Settings unreadable, typically the import-time call on a fresh
        # database before the tables exist. Return the built-ins but do not
        # cache them, so a later call retries once the table is there.
        return result
    _single_stock_etf_cache = frozenset(result)
    return result
# ── Portfolio Tester (head-to-head backtester) ────────────────────────────────

def _portfolio_tester_actual_history(
    profile_ids,
    start_date,
    end_date,
    selected_tickers=None,
):
    """Build the selected account's audited tracker index for Portfolio Tester.

    This deliberately reuses ``_build_transaction_aware_portfolio_series`` so
    the actual-history line is the same quantity as Growth and Total Return,
    including dated buys/sells and fallback-position coverage rules.
    """
    conn = get_connection()
    try:
        position_profile_ids = _tracker_position_profile_ids(conn, profile_ids)
        placeholders = ",".join("?" * len(position_profile_ids))
        holding_rows = conn.execute(
            f"""SELECT ticker, profile_id, description, classification_type,
                       purchase_value, current_value, quantity, purchase_date, import_date
                  FROM all_account_info
                 WHERE COALESCE(quantity, 0) > 0
                   AND profile_id IN ({placeholders})
                 ORDER BY ticker""",
            position_profile_ids,
        ).fetchall()
        transaction_rows = conn.execute(
            f"""SELECT ticker, profile_id, transaction_type, transaction_date,
                       shares, price_per_share, fees, notes
                  FROM transactions
                 WHERE profile_id IN ({placeholders})
                   AND transaction_date IS NOT NULL
                 ORDER BY transaction_date, {_transaction_order_expression(conn)}, id""",
            position_profile_ids,
        ).fetchall()
    finally:
        conn.close()

    if not holding_rows:
        raise ValueError("The selected account has no open holdings to replay.")

    selected_accounting_tickers = {
        _accounting_symbol_for_ticker(ticker)
        for ticker in (selected_tickers or [])
        if str(ticker or "").strip()
    }
    holdings = []
    market_symbols = []
    for raw_row in holding_rows:
        row = dict(raw_row)
        accounting_ticker = _accounting_symbol_for_ticker(row.get("ticker"))
        if selected_accounting_tickers and accounting_ticker not in selected_accounting_tickers:
            continue
        market_symbol = _yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
        row["ticker"] = accounting_ticker
        row["market_symbol"] = market_symbol
        row["position_key"] = (row.get("profile_id"), accounting_ticker)
        holdings.append(row)
        if market_symbol:
            market_symbols.append(market_symbol)

    if not holdings:
        raise ValueError("None of the selected holdings are open in this account.")

    transactions = []
    for raw_row in transaction_rows:
        row = dict(raw_row)
        accounting_ticker = _accounting_symbol_for_ticker(row.get("ticker"))
        if selected_accounting_tickers and accounting_ticker not in selected_accounting_tickers:
            continue
        market_symbol = _yahoo_symbol_for_ticker(accounting_ticker) or accounting_ticker
        row["ticker"] = accounting_ticker
        row["market_symbol"] = market_symbol
        row["position_key"] = (row.get("profile_id"), accounting_ticker)
        transactions.append(row)
        if market_symbol:
            market_symbols.append(market_symbol)

    period_range = _resolve_total_return_period(
        "custom",
        start_date=start_date,
        end_date=end_date,
        inception_date=_portfolio_inception_date(holdings, transactions),
    )
    symbols = list(dict.fromkeys(market_symbols))
    raw = _chunked_yf_download(
        " ".join(symbols),
        **period_range["yf_kwargs"],
        progress=False,
        auto_adjust=False,
        actions=True,
    )
    top_columns = (
        raw.columns.get_level_values(0)
        if isinstance(getattr(raw, "columns", None), pd.MultiIndex)
        else getattr(raw, "columns", [])
    )
    if raw is None or raw.empty or "Close" not in top_columns:
        raise ValueError("No market history is available for the selected account.")

    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"]
        adjusted = raw["Adj Close"] if "Adj Close" in top_columns else None
        dividends = (
            raw["Dividends"].fillna(0)
            if "Dividends" in top_columns
            else pd.DataFrame(0, index=close.index, columns=close.columns)
        )
        capital_gains = (
            raw["Capital Gains"].fillna(0)
            if "Capital Gains" in top_columns
            else pd.DataFrame(0, index=close.index, columns=close.columns)
        )
        stock_splits = (
            raw["Stock Splits"].fillna(0)
            if "Stock Splits" in top_columns
            else pd.DataFrame(0, index=close.index, columns=close.columns)
        )
    else:
        close = raw[["Close"]]
        close.columns = [symbols[0]]
        adjusted = raw[["Adj Close"]] if "Adj Close" in raw.columns else None
        if adjusted is not None:
            adjusted.columns = [symbols[0]]
        dividends = (
            raw[["Dividends"]].fillna(0)
            if "Dividends" in raw.columns
            else pd.DataFrame(0, index=close.index, columns=[symbols[0]])
        )
        dividends.columns = [symbols[0]]
        capital_gains = (
            raw[["Capital Gains"]].fillna(0)
            if "Capital Gains" in raw.columns
            else pd.DataFrame(0, index=close.index, columns=[symbols[0]])
        )
        capital_gains.columns = [symbols[0]]
        stock_splits = (
            raw[["Stock Splits"]].fillna(0)
            if "Stock Splits" in raw.columns
            else pd.DataFrame(0, index=close.index, columns=[symbols[0]])
        )
        stock_splits.columns = [symbols[0]]

    stock_splits = _stock_split_history_for_period(
        symbols,
        stock_splits,
        period_range,
        _portfolio_inception_date(holdings, transactions),
    )
    tracker = _build_transaction_aware_portfolio_series(
        close,
        adjusted,
        dividends,
        capital_gains,
        transactions,
        holdings,
        stock_splits=stock_splits,
    )
    metrics = _portfolio_period_metrics(tracker)
    dates = [pd.Timestamp(value).date().isoformat() for value in close.index]
    history_pairs = []
    for index, value in enumerate(tracker.get("total") or []):
        if index >= len(dates) or value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number) and number > 0:
            history_pairs.append((dates[index], number))
    if len(history_pairs) < 2 or metrics is None:
        raise ValueError("Actual portfolio history has fewer than two usable observations.")

    return {
        "dates": [item[0] for item in history_pairs],
        "values": [item[1] for item in history_pairs],
        "actual_start_date": metrics.get("actual_start_date"),
        "actual_end_date": metrics.get("actual_end_date"),
        "metrics": metrics,
        "transaction_count": tracker.get("transaction_count", 0),
        "fallback_positions": tracker.get("fallback_positions", 0),
        "inferred_opening_positions": tracker.get("inferred_opening_positions", 0),
        "missing_market_symbols": tracker.get("missing_market_symbols", []),
        "coverage_shortfall": tracker.get("coverage_shortfall") or {},
        "scope": "selected_holdings" if selected_accounting_tickers else "entire_account",
        "selected_tickers": sorted(selected_accounting_tickers),
    }
# ── Portfolio Builder CRUD ────────────────────────────────────────────────────

def _builder_clean_ticker(raw):
    """Upper-cased symbol, or None when it cannot be a ticker."""
    ticker = str(raw or "").strip().upper()
    if not ticker or len(ticker) > 20 or any(ch.isspace() for ch in ticker):
        return None
    return ticker


def _builder_clean_amount(raw):
    """A positive, finite dollar amount rounded to cents, or None.

    A zero or negative position has no weight in any grade; storing one only
    left a row that shifted nothing but still counted as a holding.
    """
    try:
        amount = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(amount) or amount <= 0:
        return None
    return round(amount, 2)


def _builder_clean_target_field(field, raw):
    """(value or None, error) for one of _BUILDER_TARGET_FIELDS."""
    label, upper, unit = _BUILDER_TARGET_FIELDS[field]
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None, None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None, f"{label} must be a number"
    if not math.isfinite(value) or value < 0 or value > upper:
        bound = f"{upper:g}{unit}" if unit else f"{upper:,.0f}"
        return None, f"{label} must be between 0{unit} and {bound}"
    if value == 0:
        return None, None
    return round(value, 2), None


def _builder_targets(conn, port_id):
    """The portfolio's saved target settings; a missing or zero one is None."""
    columns = list(_BUILDER_TARGET_FIELDS)
    try:
        row = conn.execute(
            f"SELECT {', '.join(columns)} FROM builder_portfolios WHERE id = ?", (port_id,)).fetchone()
    except sqlite3.OperationalError:
        row = None
    out = {}
    for i, column in enumerate(columns):
        value = _builder_finite(row[i]) if row is not None else None
        out[column] = value if value and value > 0 else None
    return out


def _builder_clean_holdings(raw_holdings):
    """Validate a list of {ticker, dollar_amount}; same ticker twice is summed.

    Returns (holdings, error). Order is kept so a strategy applies in the
    order it was generated.
    """
    if not isinstance(raw_holdings, list):
        return None, "holdings must be a list"
    merged = {}
    for item in raw_holdings:
        if not isinstance(item, dict):
            return None, "Each holding needs a ticker and a dollar amount"
        ticker = _builder_clean_ticker(item.get("ticker"))
        amount = _builder_clean_amount(item.get("dollar_amount"))
        if ticker is None:
            return None, f"Invalid ticker: {item.get('ticker')!r}"
        if amount is None:
            return None, f"{ticker}: the dollar amount must be greater than zero"
        merged[ticker] = round(merged.get(ticker, 0.0) + amount, 2)
    return [{"ticker": t, "dollar_amount": a} for t, a in merged.items()], None


def _builder_portfolio_row(conn, port_id):
    """The Builder portfolio with this id, whichever account it is saved in, else None.

    A model is a what-if mix, not account data, so every account can open,
    test and edit it. ``profile_id`` only records where it was built (and
    where a new one is saved); the list endpoint labels it with that account.
    """
    return conn.execute(
        "SELECT id, name, profile_id FROM builder_portfolios WHERE id = ?",
        (port_id,),
    ).fetchone()


def _builder_load_holdings(conn, port_id):
    rows = conn.execute(
        "SELECT ticker, dollar_amount FROM builder_holdings WHERE portfolio_id = ? ORDER BY added_at, id",
        (port_id,),
    ).fetchall()
    return [
        {"ticker": str(r["ticker"]).upper(), "dollar_amount": float(r["dollar_amount"] or 0)}
        for r in rows
    ]


def _builder_write_holdings(conn, port_id, holdings, replace):
    if replace:
        conn.execute("DELETE FROM builder_holdings WHERE portfolio_id = ?", (port_id,))
    # Update in place: INSERT OR REPLACE re-created the row, which moved an
    # edited holding to the bottom of the table. Written as UPDATE-then-INSERT
    # so it needs no UNIQUE constraint an older database may lack.
    for h in holdings:
        cur = conn.execute(
            "UPDATE builder_holdings SET dollar_amount = ? WHERE portfolio_id = ? AND ticker = ?",
            (h["dollar_amount"], port_id, h["ticker"]),
        )
        if cur.rowcount == 0:
            conn.execute(
                "INSERT INTO builder_holdings (portfolio_id, ticker, dollar_amount) VALUES (?, ?, ?)",
                (port_id, h["ticker"], h["dollar_amount"]),
            )
    conn.execute("UPDATE builder_portfolios SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (port_id,))


def _builder_fill_holding_names(rows, conn=None):
    """Attach locally known fund names onto builder holding dicts."""
    if not rows:
        return
    owns_conn = conn is None
    if owns_conn:
        conn = get_connection()
    try:
        names = _resolve_security_descriptions(conn, [r.get("ticker") for r in rows])
    finally:
        if owns_conn:
            conn.close()
    for row in rows:
        ticker = str(row.get("ticker") or "").strip().upper()
        name = names.get(ticker)
        row["name"] = name if name else None


def _builder_finite(value, digits=2):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, digits)


def _builder_price_frames(symbols, period_range):
    """Total-return and price-only closes for the Builder, from one download.

    Grades use the adjusted close. Dashboard downloads with auto_adjust, which
    copies Adj Close into Close, so the two read the same series. The
    unadjusted close is what the price (an ETF's NAV) actually did over the
    window, which the Price change column reports beside the yield.
    """
    symbols = list(dict.fromkeys(s for s in symbols if s))
    if not symbols:
        return pd.DataFrame(), pd.DataFrame()
    raw = _chunked_yf_download(
        " ".join(symbols),
        **period_range["yf_kwargs"],
        auto_adjust=False,
        progress=False,
        threads=False,
    )
    if raw is None or raw.empty:
        return pd.DataFrame(), pd.DataFrame()

    def field(name):
        if isinstance(raw.columns, pd.MultiIndex):
            if name not in raw.columns.get_level_values(0):
                return None
            frame = raw[name]
            if isinstance(frame, pd.Series):
                frame = frame.to_frame(symbols[0])
        elif name in raw.columns:
            frame = raw[[name]].copy()
            frame.columns = [symbols[0]]
        else:
            return None
        frame = frame.loc[:, ~frame.columns.duplicated()]
        cols = [s for s in symbols if s in frame.columns]
        return frame[cols].apply(pd.to_numeric, errors="coerce")

    price = field("Close")
    adjusted = field("Adj Close")
    if adjusted is None:
        adjusted = price
    if adjusted is None:
        return pd.DataFrame(), pd.DataFrame()
    if price is not None:
        # A symbol whose adjusted column came back empty still has a price.
        for col in price.columns:
            if col not in adjusted.columns or not adjusted[col].notna().any():
                adjusted[col] = price[col]
    adjusted = adjusted.dropna(how="all")
    price = price.reindex(adjusted.index) if price is not None else pd.DataFrame(index=adjusted.index)
    return adjusted, price


def _builder_last_prices(adjusted, price, tickers):
    """Latest close per ticker over the whole download (for yield and shares)."""
    out = {}
    for t in tickers:
        for frame in (price, adjusted):
            if t in frame.columns:
                series = frame[t].dropna()
                if not series.empty and float(series.iloc[-1]) > 0:
                    out[t] = float(series.iloc[-1])
                    break
    return out


def _builder_distribution_yield(ticker, price):
    """(annual yield %, source) for one Builder holding.

    Same precedence as the Watchlist: TappAlpha's published rate, then the
    fund's own payments annualized at their current cadence, and Yahoo's quote
    fields only as a last resort. Yahoo's quote yield is unreliable for
    option-income funds (it has reported 0.09% for QQQI, which pays about 13%),
    and it is what the Builder used to read first.
    """
    from watchlist_market import as_float, quote_yield_pct

    try:
        if _is_tappalpha_fund(ticker):
            profile = _fetch_tappalpha_etf_profile(ticker) or {}
            rate = as_float(profile.get("distribution_rate_pct"))
            if rate is None:
                rate = as_float(profile.get("estimated_yield_pct"))
            if rate is None:
                snapshot = _fetch_tappalpha_distribution_snapshot(ticker) or {}
                rate = as_float(snapshot.get("distribution_rate_pct"))
            if rate is not None and rate >= 0:
                return round(rate, 2), "TappAlpha"
    except Exception:
        pass
    if price and price > 0:
        try:
            dividends = _cached_yf_dividends(_yf_ticker(ticker), ticker)
            value, _source = _expected_annual_distribution_yield_pct(ticker, price, dividends)
            if value is not None and value > 0:
                return float(value), "Distribution history"
        except Exception:
            pass
    try:
        info = _cached_yf_info(_yf_ticker(ticker), ticker) or {}
        value = quote_yield_pct(info.get("trailingAnnualDividendYield"), info.get("dividendYield"))
        if value is not None:
            return float(value), "Yahoo quote"
    except Exception:
        pass
    return 0.0, None


def _builder_yields(tickers, prices):
    """{ticker: (yield %, source)}, fetched in parallel; Yahoo calls are slow."""
    from concurrent.futures import ThreadPoolExecutor

    unique = list(dict.fromkeys(tickers))
    if not unique:
        return {}
    with ThreadPoolExecutor(max_workers=min(6, len(unique))) as pool:
        values = list(pool.map(lambda t: _builder_distribution_yield(t, prices.get(t)), unique))
    return dict(zip(unique, values))


def _builder_analyze_holdings(holdings, adjusted, price, benchmark, period_range,
                              grading_settings, yields):
    """Grade one model portfolio from downloaded closes, Dashboard's way."""
    import numpy as np
    from grading import (ABSOLUTE_MIN_RATIO_OBSERVATIONS, ticker_score, grade_portfolio,
                         letter_grade, min_observations_for_window,
                         portfolio_returns_frame, _capture_ratios)

    tickers = [h["ticker"] for h in holdings]
    amounts = {h["ticker"]: float(h["dollar_amount"] or 0) for h in holdings}
    total_value = sum(amounts.values())

    # Only this portfolio's symbols: a weekend print from some other symbol in
    # a shared download would otherwise add days to the window.
    cols = [c for c in dict.fromkeys([*tickers, benchmark]) if c in adjusted.columns]
    close = adjusted[cols].dropna(how="all") if cols else pd.DataFrame()
    limited_by = None
    if period_range["key"] == "max" and not close.empty:
        firsts = {
            t: close[t].first_valid_index() for t in tickers
            if t in close.columns and close[t].notna().any()
        }
        if firsts:
            limited_by = max(firsts, key=lambda t: firsts[t])
            close = close.loc[firsts[limited_by]:].dropna(how="all")
    if price is not None and not price.empty:
        price_close = price.reindex(index=close.index)
    else:
        price_close = pd.DataFrame(index=close.index)

    bench_close = close[benchmark].dropna() if benchmark in close.columns else None
    bench_ret = (
        bench_close.pct_change().dropna()
        if bench_close is not None and len(bench_close) > 1 else None
    )

    # Dashboard's floor: the ratios need 30 daily returns, scaled down to what a
    # short window can hold (1M is ~21) and blank below 15.
    window_observations = max(len(close.index) - 1, 0)
    min_obs = min_observations_for_window(window_observations)
    window_too_short = min_obs is None
    effective_min_obs = min_obs if min_obs is not None else 10 ** 9
    window_start = close.index[0] if len(close.index) else None

    rows, graded, unpriced, late_starters, short_history = [], [], [], [], []
    for t in tickers:
        amt = amounts[t]
        y_pct, y_source = yields.get(t) or (0.0, None)
        y_pct = _builder_finite(y_pct) or 0.0
        row = {
            "ticker": t,
            "name": None,
            "dollar_amount": round(amt, 2),
            "weight_pct": _builder_finite(amt / total_value * 100) if total_value > 0 else 0.0,
            "shares": None, "current_price": None, "first_date": None,
            "score": None, "grade": "N/A", "graded": False,
            "ulcer_index": None, "sharpe": None, "sortino": None, "calmar": None,
            "omega": None, "up_capture": None, "down_capture": None,
            "max_drawdown": None, "annual_ret": None, "annual_vol": None,
            "total_return_pct": None, "price_change_pct": None,
            "annual_yield_pct": y_pct, "yield_source": y_source,
            "annual_income": round(amt * y_pct / 100, 2),
            "monthly_income": round(amt * y_pct / 1200, 2),
        }
        rows.append(row)

        tc = close[t].dropna() if t in close.columns else pd.Series(dtype=float)
        if tc.empty:
            unpriced.append(t)
            continue
        pc = price_close[t].dropna() if t in price_close.columns else pd.Series(dtype=float)
        last_price = float(pc.iloc[-1]) if not pc.empty else float(tc.iloc[-1])
        row["current_price"] = _builder_finite(last_price)
        row["shares"] = _builder_finite(amt / last_price, 4) if last_price > 0 else None
        row["first_date"] = pd.Timestamp(tc.index[0]).strftime("%Y-%m-%d")
        if window_start is not None and tc.index[0] > window_start + pd.Timedelta(days=5):
            late_starters.append({"ticker": t, "first_date": row["first_date"]})

        daily_ret = tc.pct_change().dropna()
        n_returns = len(daily_ret)
        first_close = float(tc.iloc[0])
        if n_returns >= 1 and first_close > 0:
            growth = float(tc.iloc[-1]) / first_close
            row["total_return_pct"] = _builder_finite((growth - 1) * 100)
            # Annualizing a handful of days turns noise into a headline number.
            if n_returns >= ABSOLUTE_MIN_RATIO_OBSERVATIONS and growth > 0:
                row["annual_ret"] = _builder_finite((growth ** (252 / n_returns) - 1) * 100)
                row["annual_vol"] = _builder_finite(float(daily_ret.std()) * math.sqrt(252) * 100)
        pc_window = pc.loc[tc.index[0]:] if not pc.empty else pc
        if len(pc_window) > 1 and float(pc_window.iloc[0]) > 0:
            row["price_change_pct"] = _builder_finite(
                (float(pc_window.iloc[-1]) / float(pc_window.iloc[0]) - 1) * 100)

        # Dashboard's rule: min_obs returns need min_obs + 1 closes. With fewer,
        # ticker_score's dead-series guard scores 0, an "F" for nothing worse
        # than a short history, so the holding stays ungraded instead.
        if len(tc) <= effective_min_obs:
            if not window_too_short:
                short_history.append({"ticker": t, "first_date": row["first_date"],
                                      "observations": n_returns})
            continue
        score, sharpe, sortino, calmar, omega, mdd, dc, ulcer = ticker_score(
            tc, daily_ret, bench_ret, min_obs=effective_min_obs,
            grading_settings=grading_settings,
        )
        row.update({
            "score": score,
            "grade": letter_grade(score, grading_settings),
            "graded": True,
            "sharpe": sharpe, "sortino": sortino, "calmar": calmar, "omega": omega,
            "ulcer_index": ulcer, "down_capture": dc,
            "max_drawdown": _builder_finite(mdd * 100) if mdd is not None else None,
        })
        if bench_ret is not None:
            uc, _dc = _capture_ratios(daily_ret, bench_ret, min_obs=effective_min_obs)
            row["up_capture"] = _builder_finite(uc, 1)
        if amt > 0:
            graded.append(t)

    graded_value = sum(amounts[t] for t in graded)
    ann_income = sum(r["annual_income"] for r in rows)
    metrics = {
        "n_holdings": len(tickers),
        "n_graded": len(graded),
        "total_value": round(total_value, 2),
        "graded_value": round(graded_value, 2),
        "est_annual_income": round(ann_income, 2),
        "est_monthly_income": round(ann_income / 12, 2),
        "yield_pct": _builder_finite(ann_income / total_value * 100) if total_value > 0 else None,
        "grade": {"overall": "N/A", "score": None, "breakdown": []},
    }
    for key in ("sharpe", "sortino", "calmar", "omega", "max_drawdown", "ulcer_index",
                "up_capture", "down_capture", "capture_ratio", "beta", "top_weight",
                "effective_n", "diversification_ratio", "total_return_pct",
                "benchmark_total_return_pct", "annual_ret", "annual_vol",
                "benchmark_annual_ret", "benchmark_annual_vol"):
        metrics[key] = None
    if bench_ret is not None and len(bench_ret) >= ABSOLUTE_MIN_RATIO_OBSERVATIONS:
        bench_growth = float(bench_close.iloc[-1]) / float(bench_close.iloc[0])
        if bench_growth > 0:
            metrics["benchmark_annual_ret"] = _builder_finite(
                (bench_growth ** (252 / len(bench_ret)) - 1) * 100)
        metrics["benchmark_annual_vol"] = _builder_finite(float(bench_ret.std()) * math.sqrt(252) * 100)

    corr_data = drawdown_series = growth_series = None
    if graded:
        returns_df = portfolio_returns_frame(close[graded])
        weights = np.array([amounts[t] for t in graded], dtype=float)
        pm = grade_portfolio(
            returns_df, weights, bench_ret, min_obs=effective_min_obs,
            grading_settings=grading_settings,
        )
        grade = dict(pm.get("grade") or {})
        grade.pop("settings", None)
        metrics["grade"] = grade
        for key in ("sharpe", "sortino", "calmar", "omega", "max_drawdown", "ulcer_index",
                    "up_capture", "down_capture", "capture_ratio", "beta", "top_weight",
                    "effective_n", "diversification_ratio"):
            metrics[key] = pm.get(key)

        # Seat the curve at 1.0 on the window's first close, as the grade does,
        # so a loss on day one shows as a drawdown and the chart's trough is
        # the Max Drawdown above.
        port_daily = returns_df.dot(weights / weights.sum())
        port_cum = pd.concat([
            pd.Series([1.0], index=close.index[:1]),
            (1 + port_daily).cumprod(),
        ])
        drawdown = port_cum / port_cum.cummax() - 1
        metrics["total_return_pct"] = _builder_finite((float(port_cum.iloc[-1]) - 1) * 100)
        n_returns = len(port_daily)
        if n_returns >= ABSOLUTE_MIN_RATIO_OBSERVATIONS and float(port_cum.iloc[-1]) > 0:
            metrics["annual_ret"] = _builder_finite(
                (float(port_cum.iloc[-1]) ** (252 / n_returns) - 1) * 100)
            metrics["annual_vol"] = _builder_finite(float(port_daily.std()) * math.sqrt(252) * 100)

        bench_cum = None
        if bench_close is not None and not bench_close.empty:
            aligned = close[benchmark].reindex(port_cum.index).ffill()
            first = aligned.first_valid_index()
            if first is not None and float(aligned.loc[first]) > 0:
                bench_cum = aligned / float(aligned.loc[first])
                metrics["benchmark_total_return_pct"] = _builder_finite(
                    (float(bench_cum.iloc[-1]) - 1) * 100)

        picks = _builder_sample_positions(
            len(port_cum), keep=(int(np.argmin(drawdown.to_numpy())),))
        dates = [pd.Timestamp(port_cum.index[i]).strftime("%Y-%m-%d") for i in picks]
        drawdown_series = {
            "dates": dates,
            "values": [round(float(drawdown.iloc[i]) * 100, 2) for i in picks],
        }
        growth_series = {
            "dates": dates,
            "start_value": round(graded_value, 2),
            "portfolio": [round(float(port_cum.iloc[i]) * graded_value, 2) for i in picks],
            "benchmark": (
                [_builder_finite(float(bench_cum.iloc[i]) * graded_value) for i in picks]
                if bench_cum is not None else None
            ),
        }

        if len(graded) > 1:
            # Pairwise overlap, so a young fund is correlated over the days it
            # actually traded rather than against a run of zero-filled cash.
            corr = close[graded].pct_change().corr(
                min_periods=min_obs if min_obs is not None else 2)

            def _corr_cell(a, b):
                try:
                    v = float(corr.loc[a, b])
                except Exception:
                    return None
                return round(v, 3) if math.isfinite(v) else None

            corr_data = {
                "labels": list(graded),
                "matrix": [[_corr_cell(a, b) for b in graded] for a in graded],
            }

    index = close.index
    _builder_fill_holding_names(rows)
    return {
        "benchmark": benchmark,
        "portfolio_metrics": metrics,
        "holdings": rows,
        "correlation": corr_data,
        "drawdown_series": drawdown_series,
        "growth_series": growth_series,
        "window": {
            "period_key": period_range["key"],
            "period_label": period_range["label"],
            "requested_start_date": period_range.get("start_date"),
            "requested_end_date": period_range.get("end_date"),
            "actual_start_date": pd.Timestamp(index[0]).strftime("%Y-%m-%d") if len(index) else None,
            "actual_end_date": pd.Timestamp(index[-1]).strftime("%Y-%m-%d") if len(index) else None,
            "window_observations": window_observations,
            "min_observations": min_obs,
            "window_too_short": window_too_short,
            "benchmark": benchmark,
            "benchmark_priced": bench_ret is not None,
            "limited_by": limited_by,
        },
        "notices": {
            "unpriced": unpriced,
            "late_starters": late_starters,
            "short_history": short_history,
        },
    }


def _builder_request_options(data):
    return (
        _request_grading_settings(data),
        _builder_clean_ticker(data.get("benchmark")) or "SPY",
        _builder_period_range(data.get("period")),
    )


_BUILDER_NO_PRICES = (
    "No price data came back. Yahoo Finance may be rate-limiting requests; "
    "wait a minute and try again."
)


def _builder_run_analysis(port_id, data):
    """Grade one saved model portfolio: (analysis, None) or (None, (error, status))."""
    grading_settings, benchmark, period_range = _builder_request_options(data)

    conn = get_connection()
    try:
        port = _builder_portfolio_row(conn, port_id)
        if port is None:
            return None, ("Portfolio not found", 404)
        holdings = _builder_load_holdings(conn, port_id)
        targets = _builder_targets(conn, port_id)
    finally:
        conn.close()
    if not holdings:
        return None, ("No holdings in this portfolio", 400)

    tickers = [h["ticker"] for h in holdings]
    try:
        adjusted, price = _builder_price_frames([*tickers, benchmark], period_range)
    except Exception as e:
        return None, (f"Price download failed: {e}", 502)
    if adjusted.empty:
        return None, (_BUILDER_NO_PRICES, 503)

    yields = _builder_yields(tickers, _builder_last_prices(adjusted, price, tickers))
    result = _builder_analyze_holdings(
        holdings, adjusted, price, benchmark, period_range, grading_settings, yields)
    result.update({"portfolio_id": port_id, "portfolio_name": port["name"], **targets})
    return result, None
# ── Portfolio Builder All Weather ────────────────────────────────────────────

ALL_WEATHER_TARGETS_INCOME = [
    {"asset_class": "US Stocks",         "target_pct": 30.0, "etfs": ["SCHD", "SPYI", "QQQI", "JEPQ", "O", "MAIN"]},
    {"asset_class": "Long-Term Bonds",   "target_pct": 40.0, "etfs": ["TLT", "TLTW", "EDV"]},
    {"asset_class": "Intermediate Bonds", "target_pct": 15.0, "etfs": ["VCIT", "BND", "AGG"]},
    {"asset_class": "Gold",              "target_pct": 5.0,  "etfs": ["IAUI", "KGLD", "GLDN", "GLDM", "GLD", "IAU"]},
    {"asset_class": "Silver",            "target_pct": 2.5,  "etfs": ["KSLV", "SVLX"]},
    {"asset_class": "Commodities",       "target_pct": 7.5,  "etfs": ["PDBC", "DJP", "GSG"]},
]

ALL_WEATHER_TARGETS_GROWTH = [
    {"asset_class": "US Stocks",         "target_pct": 30.0, "etfs": ["VTI", "VOO", "QQQ", "VUG", "SCHG"]},
    {"asset_class": "Long-Term Bonds",   "target_pct": 40.0, "etfs": ["TLT", "EDV", "ZROZ"]},
    {"asset_class": "Intermediate Bonds", "target_pct": 15.0, "etfs": ["IEF", "BND", "GOVT"]},
    {"asset_class": "Gold",              "target_pct": 7.5,  "etfs": ["GLD", "GLDM", "IAU"]},
    {"asset_class": "Commodities",       "target_pct": 7.5,  "etfs": ["DJP", "PDBC", "GSG"]},
]

# ── Income Factory Targets (Steven Bavaria style: 2/3 credit, 1/3 equity-income) ──

INCOME_FACTORY_TARGETS_INCOME = [
    {"asset_class": "Covered Call ETFs",     "target_pct": 20.0, "etfs": ["SPYI", "QQQI", "JEPQ", "JEPI", "XYLD"]},
    {"asset_class": "High-Yield Bonds",      "target_pct": 20.0, "etfs": ["HYG", "JNK", "HYGV", "USHY"]},
    {"asset_class": "Senior Loans / CLOs",   "target_pct": 15.0, "etfs": ["JAAA", "CLOZ", "SRLN", "FLOT"]},
    {"asset_class": "BDCs",                  "target_pct": 15.0, "etfs": ["BIZD", "ARCC", "MAIN", "HTGC"]},
    {"asset_class": "REITs",                 "target_pct": 10.0, "etfs": ["O", "VNQ", "STAG", "NNN"]},
    {"asset_class": "MLPs & Infrastructure", "target_pct": 10.0, "etfs": ["MLPA", "AMLP", "TPVG"]},
    {"asset_class": "Preferred Stock",       "target_pct": 10.0, "etfs": ["PFF", "PGX", "PFFD"]},
]

INCOME_FACTORY_TARGETS_GROWTH = [
    {"asset_class": "Dividend Growth",       "target_pct": 20.0, "etfs": ["SCHD", "VIG", "DGRO", "DGRW"]},
    {"asset_class": "Covered Call ETFs",     "target_pct": 15.0, "etfs": ["SPYI", "QQQI", "JEPQ", "JEPI"]},
    {"asset_class": "High-Yield Bonds",      "target_pct": 15.0, "etfs": ["HYG", "JNK", "HYGV"]},
    {"asset_class": "Senior Loans / CLOs",   "target_pct": 15.0, "etfs": ["JAAA", "CLOZ", "SRLN", "FLOT"]},
    {"asset_class": "BDCs",                  "target_pct": 10.0, "etfs": ["BIZD", "ARCC", "MAIN"]},
    {"asset_class": "REITs",                 "target_pct": 10.0, "etfs": ["O", "VNQ", "STAG"]},
    {"asset_class": "MLPs & Infrastructure", "target_pct": 10.0, "etfs": ["MLPA", "AMLP", "TPVG"]},
    {"asset_class": "Preferred Stock",       "target_pct": 5.0,  "etfs": ["PFF", "PGX", "PFFD"]},
]

# ── Covered Call Income Portfolio ──────────────────────────────────────────
# Heavy allocation to covered-call / option-income ETFs for maximum premium income.

COVERED_CALL_TARGETS_INCOME = [
    {"asset_class": "S&P 500 Covered Calls",  "target_pct": 25.0, "etfs": ["SPYI", "JEPI", "XYLD", "PBP"]},
    {"asset_class": "Nasdaq Covered Calls",    "target_pct": 20.0, "etfs": ["QQQI", "JEPQ", "QYLD", "QYLG"]},
    {"asset_class": "Single-Stock CC / Yield", "target_pct": 15.0, "etfs": ["TSLY", "NVDY", "CONY", "MSTY", "AMZY", "APLY"]},
    {"asset_class": "Russell 2000 / Broad CC", "target_pct": 10.0, "etfs": ["RYLD", "RYLG", "IWMI"]},
    {"asset_class": "Dividend Growth Anchor",  "target_pct": 15.0, "etfs": ["SCHD", "VIG", "DGRO", "DGRW"]},
    {"asset_class": "Bonds / Stability",       "target_pct": 10.0, "etfs": ["JAAA", "BND", "VCIT", "AGG"]},
    {"asset_class": "REITs / Alternatives",    "target_pct": 5.0,  "etfs": ["O", "VNQ", "STAG", "NNN"]},
]

COVERED_CALL_TARGETS_GROWTH = [
    {"asset_class": "S&P 500 Covered Calls",  "target_pct": 20.0, "etfs": ["SPYI", "JEPI", "JEPY"]},
    {"asset_class": "Nasdaq Covered Calls",    "target_pct": 20.0, "etfs": ["QQQI", "JEPQ", "QYLG"]},
    {"asset_class": "Dividend Growth Core",    "target_pct": 25.0, "etfs": ["SCHD", "VIG", "DGRO", "DGRW"]},
    {"asset_class": "Russell 2000 / Broad CC", "target_pct": 10.0, "etfs": ["RYLD", "RYLG", "IWMI"]},
    {"asset_class": "Growth Equity",           "target_pct": 10.0, "etfs": ["VUG", "QQQ", "SCHG", "VTI"]},
    {"asset_class": "Bonds / Stability",       "target_pct": 10.0, "etfs": ["JAAA", "BND", "IEF", "GOVT"]},
    {"asset_class": "REITs / Alternatives",    "target_pct": 5.0,  "etfs": ["O", "VNQ", "STAG"]},
]


# ── Dividend Growth Portfolio ──────────────────────────────────────────────
# Focus on companies/ETFs with strong dividend growth track records.

DIVIDEND_GROWTH_TARGETS_INCOME = [
    {"asset_class": "Dividend Aristocrats",    "target_pct": 25.0, "etfs": ["NOBL", "SDY", "KNG"]},
    {"asset_class": "Broad Dividend Growth",   "target_pct": 25.0, "etfs": ["SCHD", "VIG", "DGRO", "DGRW"]},
    {"asset_class": "High-Yield Dividend",     "target_pct": 15.0, "etfs": ["HDV", "VYM", "SPYD", "DVY"]},
    {"asset_class": "International Dividend",  "target_pct": 10.0, "etfs": ["VIGI", "IDV", "SCHY", "DWX"]},
    {"asset_class": "REITs",                   "target_pct": 10.0, "etfs": ["O", "VNQ", "STAG", "NNN"]},
    {"asset_class": "Utilities / Staples",     "target_pct": 10.0, "etfs": ["XLU", "VPU", "XLP", "VDC"]},
    {"asset_class": "Bonds / Stability",       "target_pct": 5.0,  "etfs": ["BND", "VCIT", "AGG", "JAAA"]},
]

DIVIDEND_GROWTH_TARGETS_GROWTH = [
    {"asset_class": "Dividend Aristocrats",    "target_pct": 20.0, "etfs": ["NOBL", "SDY", "KNG"]},
    {"asset_class": "Broad Dividend Growth",   "target_pct": 30.0, "etfs": ["SCHD", "VIG", "DGRO", "DGRW"]},
    {"asset_class": "Quality / Low Vol",       "target_pct": 15.0, "etfs": ["QUAL", "SPHQ", "USMV", "SPLV"]},
    {"asset_class": "International Dividend",  "target_pct": 10.0, "etfs": ["VIGI", "IDV", "SCHY"]},
    {"asset_class": "Growth Equity",           "target_pct": 15.0, "etfs": ["VUG", "QQQ", "SCHG", "VTI"]},
    {"asset_class": "Bonds / Stability",       "target_pct": 10.0, "etfs": ["BND", "IEF", "GOVT", "JAAA"]},
]

# ── Retirement Income (Bucket Strategy) ───────────────────────────────────
# 3-bucket approach: near-term cash, medium-term bonds, long-term growth.

RETIREMENT_INCOME_TARGETS_INCOME = [
    {"asset_class": "Cash / Ultra-Short",      "target_pct": 15.0, "etfs": ["SGOV", "BIL", "SHV", "USFR"]},
    {"asset_class": "Short-Term Bonds",        "target_pct": 15.0, "etfs": ["JAAA", "VCSH", "SCHO", "FLOT"]},
    {"asset_class": "Intermediate Bonds",      "target_pct": 15.0, "etfs": ["VCIT", "BND", "AGG", "SCHZ"]},
    {"asset_class": "Dividend Income",         "target_pct": 20.0, "etfs": ["SCHD", "VYM", "HDV", "SPYD"]},
    {"asset_class": "Covered Call Income",     "target_pct": 15.0, "etfs": ["SPYI", "JEPI", "QQQI", "JEPQ"]},
    {"asset_class": "REITs",                   "target_pct": 10.0, "etfs": ["O", "VNQ", "STAG", "NNN"]},
    {"asset_class": "TIPS / Inflation Hedge",  "target_pct": 10.0, "etfs": ["TIP", "SCHP", "VTIP", "STIP"]},
]

RETIREMENT_INCOME_TARGETS_GROWTH = [
    {"asset_class": "Cash / Ultra-Short",      "target_pct": 10.0, "etfs": ["SGOV", "BIL", "SHV", "USFR"]},
    {"asset_class": "Short-Term Bonds",        "target_pct": 10.0, "etfs": ["JAAA", "VCSH", "SCHO"]},
    {"asset_class": "Intermediate Bonds",      "target_pct": 15.0, "etfs": ["VCIT", "BND", "AGG"]},
    {"asset_class": "Dividend Growth",         "target_pct": 20.0, "etfs": ["SCHD", "VIG", "DGRO", "DGRW"]},
    {"asset_class": "US Equity Growth",        "target_pct": 20.0, "etfs": ["VTI", "VOO", "VUG", "QQQ"]},
    {"asset_class": "International Equity",    "target_pct": 10.0, "etfs": ["VXUS", "VEA", "VIGI", "SCHY"]},
    {"asset_class": "TIPS / Inflation Hedge",  "target_pct": 10.0, "etfs": ["TIP", "SCHP", "VTIP", "STIP"]},
    {"asset_class": "REITs",                   "target_pct": 5.0,  "etfs": ["VNQ", "O", "STAG"]},
]



def get_strategy_targets(strategy, mode):
    """Pick the right target allocation list based on strategy + mode."""
    if strategy == "income_factory":
        return INCOME_FACTORY_TARGETS_INCOME if mode == "income" else INCOME_FACTORY_TARGETS_GROWTH
    if strategy == "covered_call":
        return COVERED_CALL_TARGETS_INCOME if mode == "income" else COVERED_CALL_TARGETS_GROWTH
    if strategy == "dividend_growth":
        return DIVIDEND_GROWTH_TARGETS_INCOME if mode == "income" else DIVIDEND_GROWTH_TARGETS_GROWTH
    if strategy == "retirement_income":
        return RETIREMENT_INCOME_TARGETS_INCOME if mode == "income" else RETIREMENT_INCOME_TARGETS_GROWTH
    if strategy == "growth":
        return GROWTH_TARGETS_INCOME if mode == "income" else GROWTH_TARGETS_GROWTH
    return ALL_WEATHER_TARGETS_INCOME if mode == "income" else ALL_WEATHER_TARGETS_GROWTH


def _fx_settings():
    keys = (
        "usd_cad_rate", "usd_cad_rate_as_of", "usd_cad_rate_updated_at",
        "usd_cad_rate_source", "usd_cad_manual_rate", "usd_cad_manual_updated_at",
    )
    conn = get_connection()
    try:
        rows = conn.execute(
            f"SELECT key, value FROM settings WHERE key IN ({','.join('?' for _ in keys)})",
            keys,
        ).fetchall()
    finally:
        conn.close()
    return {row["key"]: row["value"] for row in rows}


def _valid_fx_rate(value):
    try:
        rate = float(value)
    except (TypeError, ValueError):
        return None
    return rate if 0.5 < rate < 2.5 else None
# ── Macro Regime Dashboard ─────────────────────────────────────────────────────

# Macro proxy tickers fetched from yfinance
MACRO_TICKERS = {
    "tip":        "TIP",       # iShares TIPS ETF (inflation-linked)
    "ief":        "IEF",       # 7-10yr Treasury ETF (nominal bonds)
    "oil":        "CL=F",      # WTI Crude futures
    "rates_10y":  "^TNX",      # 10-Year Treasury Yield
    "rates_short":"^IRX",      # 13-Week T-Bill yield
    "usd":        "DX-Y.NYB",  # US Dollar Index
    "gold":       "GC=F",      # Gold futures
    "vix":        "^VIX",      # Volatility Index
    "spy":        "SPY",       # S&P 500 ETF
    "xli":        "XLI",       # Industrial Select Sector SPDR (growth proxy)
}


_macro_cache = {"data": None, "timestamp": 0, "ttl": 1800}  # 30 min TTL
_quadrant_cache = {"data": None, "timestamp": 0, "ttl": 1800, "fred_key_hash": None}  # 30 min TTL

# In-memory cache for yfinance ticker info (sector/category) — 24hr TTL
_ticker_info_cache = {}

SENSITIVITY_DISPLAY_NAMES = {
    "inflation_benefiting":     "Inflation Benefiting",
    "inflation_negative":       "Inflation Negative",
    "inflation_neutral":        "Inflation Neutral",
    "rate_sensitive_positive":  "Rate Sensitive (Positive)",
    "rate_sensitive_negative":  "Rate Sensitive (Negative)",
    "rate_sensitive_mild":      "Rate Sensitive (Mild)",
    "commodity_linked":         "Commodity Linked",
    "safe_haven":               "Safe Haven",
    "growth_equity":            "Growth Equity",
    "excluded":                 "Excluded",
    "unclassified":             "Unclassified",
}
# ── Income Benchmark ──────────────────────────────────────────────────────────

INCOME_BENCHMARK_DEFAULTS = {
    "Covered Call / Options Income": 15,
    "BDCs": 8,
    "CEFs": 10,
    "REITs / Real Estate": 15,
    "Preferred Stock / Credit": 12,
    "Dividend Growth": 20,
    "Commodities / Gold & Silver": 5,
    "Bonds / Fixed Income": 15,
}

# Kept for backward compat — points to defaults
INCOME_BENCHMARK_TARGETS = INCOME_BENCHMARK_DEFAULTS


def _load_income_targets(pids):
    """Load custom income benchmark targets for profile, falling back to defaults."""
    conn = get_connection()
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"SELECT bucket, target_pct FROM income_benchmark_targets WHERE profile_id IN ({placeholders})",
        pids,
    ).fetchall()
    conn.close()
    if rows:
        return {r["bucket"]: r["target_pct"] for r in rows}
    return dict(INCOME_BENCHMARK_DEFAULTS)


def _get_income_bucket(ticker, classification_type, description="", overrides=None):
    """Classify a holding into one of the income benchmark buckets.
    Tier 0: User override (income_overrides table)
    Tier 1: Specific pillar codes that map 1:1 to income buckets (GS, BDC)
    Tier 2: Name/description heuristics
    Tier 3: Pillar code mapping (for remaining codes like CEF, HA, J, B, A, G)
    Tier 4: yfinance sector fallback
    Tier 5: Unclassified
    """
    # Tier 0: User override
    if overrides and ticker in overrides:
        return overrides[ticker]

    # Tier 1: Specific pillar codes — these take priority over keyword guessing
    # so that income benchmark percentages stay consistent with the dashboard.
    SPECIFIC_PILLAR_BUCKETS = {
        "GS": "Commodities / Gold & Silver",
        "BDC": "BDCs",
    }
    ct = classification_type.strip().upper() if classification_type else ""
    if ct in SPECIFIC_PILLAR_BUCKETS:
        return SPECIFIC_PILLAR_BUCKETS[ct]

    # Tier 2: Name-based heuristics
    cache_entry = _ticker_info_cache.get(ticker)
    info = cache_entry.get("info", {}) if cache_entry else {}
    yf_name = (info.get("longName") or info.get("shortName") or "").lower()
    yf_category = (info.get("category") or "").lower()
    yf_sector = (info.get("sector") or "").lower()
    combined = f"{yf_name} {yf_category} {description.lower()} {ticker.lower()}"

    # Check specific buckets (order matters — more specific before generic)
    check_order = [
        "REITs / Real Estate",
        "Commodities / Gold & Silver",
        "Bonds / Fixed Income",
        "BDCs",
        "CEFs",
        "Preferred Stock / Credit",
        "Dividend Growth",
        "Covered Call / Options Income",  # catch-all last
    ]
    for bucket in check_order:
        # Skip Commodities for holdings the user explicitly classified into
        # a different pillar — prevents broad keywords like "energy"/"mlp"
        # from pulling non-GS holdings into Commodities.
        if bucket == "Commodities / Gold & Silver" and ct and ct != "GS":
            continue
        # Same for BDCs — trust the user's pillar classification.
        if bucket == "BDCs" and ct and ct != "BDC":
            continue
        keywords = INCOME_BUCKET_KEYWORDS.get(bucket, [])
        for kw in keywords:
            if kw in combined:
                return bucket

    # Tier 3: Pillar classification (remaining codes)
    if ct:
        skip_values = {"ETF", "STOCK", "EQUITY", "FUND", ""}
        if ct not in skip_values and ct in INCOME_BUCKET_BY_PILLAR:
            return INCOME_BUCKET_BY_PILLAR[ct]

    # Tier 4: Sector-based fallback
    if "real estate" in yf_sector:
        return "REITs / Real Estate"

    return "Unclassified"
# ── Reinvestment Impact ────────────────────────────────────────────────────────

def _reinvest_resolve_category_tickers(conn, pids, cat_ids, categories, sub_ids=None):
    """Resolve selected category / sub-category ids to a ticker set (None == all holdings).

    Mirrors the resolution in dividend_history_data: includes tickers mapped via
    ticker_categories and via classification_type aliases. Selected sub-categories
    contribute only their own tickers (OR-combined with whole categories).
    """
    sub_ids = sub_ids or []
    if not cat_ids and not sub_ids:
        return None
    tickers = _subcategory_ticker_set(conn, pids, sub_ids)
    cat_names = [c["name"] for c in categories if str(c["id"]) in cat_ids]
    if not cat_names:
        return tickers
    placeholders = ",".join("?" * len(pids))
    rows = conn.execute(
        f"SELECT DISTINCT tc.ticker FROM ticker_categories tc "
        f"JOIN categories c ON c.id = tc.category_id "
        f"WHERE tc.profile_id IN ({placeholders}) AND c.name IN ({','.join('?' * len(cat_names))})",
        pids + cat_names,
    ).fetchall()
    tickers |= {r["ticker"] for r in rows}
    rev = {}
    for ct_val, ct_name in _CLASSIFICATION_NAMES.items():
        rev.setdefault(ct_name, []).append(ct_val)
    ct_vals = []
    for cn in cat_names:
        ct_vals.extend(rev.get(cn, []))
    if ct_vals:
        ct_ph = ",".join("?" * len(ct_vals))
        ct_rows = conn.execute(
            f"SELECT DISTINCT ticker FROM all_account_info "
            f"WHERE classification_type IN ({ct_ph}) AND profile_id IN ({placeholders})",
            ct_vals + pids,
        ).fetchall()
        tickers |= {r["ticker"] for r in ct_rows}
    return tickers




def _distribution_market_end(market_symbol, today=None):
    """The last completed session: a partial intraday bar is not a close.

    The Distribution Analyzer, model loader, and DRIP ledger use this cutoff
    when fetching market history.
    """
    today = today or datetime.date.today()
    if not on_nyse_calendar(market_symbol):
        return today
    now_et = eastern_now()
    prior_session, latest_session = current_sessions(now_et)
    return prior_session if latest_session == now_et.date() and not market_has_closed(now_et) else latest_session


def _distribution_builder_id():
    """The Portfolio Builder model the Distributions page is testing, if any."""
    raw = request.args.get("builder_id")
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError("builder_id must be a Portfolio Builder portfolio id.")


def _load_distribution_model(builder_id):
    """A Builder model's positions, market histories and pay timing.

    Raises LookupError when no model has this id; a model saved in any
    account can be tested. Pay timing comes from every account's recorded payment dates
    for these tickers: when a fund pays after its ex-date is a property of
    the fund, not of whose account received it.
    """
    from collections import defaultdict
    from concurrent.futures import ThreadPoolExecutor

    conn = get_connection()
    try:
        row = _builder_portfolio_row(conn, builder_id)
        if row is None:
            raise LookupError("That Portfolio Builder model was not found. It may have been deleted.")
        model_id, model_name = int(row["id"]), row["name"]
        holdings = _builder_load_holdings(conn, builder_id)
        tickers = [h["ticker"] for h in holdings]
        descriptions = _resolve_security_descriptions(conn, tickers)
        categories = _distribution_model_categories(conn, tickers)
        pay_dates = defaultdict(list)
        if tickers:
            estimates = ",".join("?" * len(DISTRIBUTION_ESTIMATE_SOURCES))
            for pay in conn.execute(
                f"""SELECT UPPER(TRIM(ticker)) AS ticker, payment_date FROM dividend_payments
                    WHERE UPPER(TRIM(ticker)) IN ({','.join('?' * len(tickers))}) AND amount > 0
                      AND LOWER(TRIM(COALESCE(source, ''))) NOT IN ({estimates})""",
                [*tickers, *DISTRIBUTION_ESTIMATE_SOURCES],
            ):
                pay_dates[pay["ticker"]].append(pay["payment_date"])
    finally:
        conn.close()

    def load(symbol):
        try:
            return _distribution_full_market_history(symbol)
        except Exception:
            app.logger.warning("Model distribution market history unavailable for %s", symbol, exc_info=True)
            return None

    markets = {}
    if tickers:
        with ThreadPoolExecutor(max_workers=min(6, len(tickers))) as pool:
            markets = dict(zip(tickers, pool.map(load, tickers)))
    today = datetime.date.today()
    positions = model_positions(holdings, markets, today, descriptions)
    return {
        "id": model_id, "name": model_name, "positions": positions, "markets": markets,
        "lags": observed_pay_lags(pay_dates, positions), "categories": categories, "today": today,
    }


def _distribution_health_rows(pids=None):
    """Assessed rows for the held CEFs and option-income funds of ``pids``
    (every profile when None), worst status first. Returns (rows, today)."""
    from concurrent.futures import ThreadPoolExecutor
    import distribution_health as dh

    where = "quantity > 0 AND ticker IS NOT NULL"
    args = []
    if pids is not None:
        where += f" AND profile_id IN ({','.join('?' for _ in pids)})"
        args = list(pids)
    conn = get_connection()
    try:
        held = [dict(r) for r in conn.execute(
            f"""SELECT ticker, MAX(description) AS description, MAX(div_frequency) AS frequency,
                       SUM(current_value) AS value, SUM(estim_payment_per_year) AS annual_income
                FROM all_account_info
                WHERE {where}
                GROUP BY UPPER(ticker)""", args)]
    finally:
        conn.close()

    cef_map = _cef_row_map()
    funds = []
    for h in held:
        ticker = str(h["ticker"] or "").strip().upper()
        if not ticker:
            continue
        kind = _income_fund_kind(ticker, h.get("description") or "", cef_map)
        if kind in ("cef", "option_income"):
            funds.append({**h, "ticker": ticker, "kind": kind})

    today = datetime.date.today()

    def assess(f):
        ticker = f["ticker"]
        try:
            market_symbol = _yahoo_symbol_for_ticker(ticker)
            end = _distribution_market_end(market_symbol, today)
            market = _nav_screen_market_history(market_symbol, datetime.date(1900, 1, 1), end)
            hint = str(f.get("frequency") or "").upper()
            analysis = analyze_distribution_market(market, end, _distribution_frequency_code(hint) or hint)
            prices = {}
            for p in (market or {}).get("prices") or []:
                try:
                    d = datetime.date.fromisoformat(str(p["date"])[:10])
                    c = float(p["close"])
                except (KeyError, TypeError, ValueError):
                    continue
                if math.isfinite(c) and c > 0 and d <= end:
                    prices[d] = c
            sources = _cef_reported_sources(ticker, today) if f["kind"] == "cef" else None
            result = dh.assess_fund(f["kind"], analysis, prices, cef_map.get(ticker), sources)
        except Exception:
            app.logger.warning("Distribution health unavailable for %s", ticker, exc_info=True)
            result = {"kind": f["kind"], "status": "unknown",
                      "reasons": ["Could not load market history. Try again later."]}
        return {
            "ticker": ticker,
            "name": f.get("description"),
            "value": round(float(f.get("value") or 0), 2),
            "annual_income": round(float(f.get("annual_income") or 0), 2),
            **result,
        }

    rows = []
    if funds:
        with ThreadPoolExecutor(max_workers=min(6, len(funds))) as pool:
            rows = list(pool.map(assess, funds))
    order = {"uncovered": 0, "watch": 1, "covered": 2, "unknown": 3}
    rows.sort(key=lambda r: (order.get(r["status"], 4), -(r["annual_income"] or 0)))
    return rows, today


def _distribution_health_sweep():
    """Once a day, assess every held income fund in the background and log the
    statuses, so the Action Center can flag a fund that got worse without the
    Distribution Health tab being opened. A failed run is retried after an
    hour. Returns True when it started a run."""
    state = _distribution_health_sweep_state
    today = datetime.date.today().isoformat()
    if state["running"] or time.time() - state["tried"] < 3600:
        return False
    conn = get_connection()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'distribution_health_swept_on'").fetchone()
    finally:
        conn.close()
    if row and row[0] == today:
        return False
    state["running"] = True
    state["tried"] = time.time()

    def run():
        try:
            rows, day = _distribution_health_rows()
            _log_distribution_health(rows, day)
            conn = get_connection()
            try:
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES ('distribution_health_swept_on', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (day.isoformat(),))
                conn.commit()
            finally:
                conn.close()
        except Exception:
            app.logger.warning("Distribution Health sweep failed", exc_info=True)
        finally:
            state["running"] = False

    threading.Thread(target=run, daemon=True, name="distribution-health-sweep").start()
    return True




def _fetch_fred_series(series_id, api_key, start="2000-01-01"):
    """Fetch a FRED series as a DataFrame via the official FRED JSON API."""
    import requests as _req
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "observation_start": start,
        "sort_order": "asc",
    }
    r = _req.get(url, params=params, timeout=15)
    r.raise_for_status()
    data = r.json()
    obs = data.get("observations", [])
    records = [(o["date"], o["value"]) for o in obs if o["value"] != "."]
    df = pd.DataFrame(records, columns=["date", "value"])
    df["date"] = pd.to_datetime(df["date"])
    df["value"] = df["value"].astype(float)
    return df.set_index("date")
_RISK_CONSENSUS_FITS_PATH = os.path.join(os.path.dirname(DB_PATH), "risk_consensus_fits.pkl")
_RISK_ACCURACY_PATH = os.path.join(os.path.dirname(DB_PATH), "risk_accuracy.pkl")
# ── Risk Consensus ────────────────────────────────────────────────────────────
# Six readings vote risk-on / neutral / risk-off each week (see
# risk_consensus.py). Speed matters here, so the work is split by how often it
# changes:
#   * HMM and jump-model fits (the slow part) only change when a week closes,
#     so they are fitted once per completed week and re-applied to new days.
#   * S&P 500 member prices are cached for 12 hours, the member list a week.
#   * The finished report is cached for an hour.
# Member prices, FRED series, the quadrant data and the model fits are fetched
# or computed at the same time rather than one after another.

_risk_consensus_cache = {"data": None, "timestamp": 0, "ttl": 3600, "fred_key_hash": None}
_sp500_member_prices = {"data": None, "timestamp": 0, "ttl": 12 * 3600}


def _sp500_member_symbols():
    """Today's S&P 500 members from Wikipedia's constituents table (weekly cache)."""
    import requests as _req
    import risk_consensus

    now = time.time()
    cache = _sp500_members_cache
    if cache["symbols"] and now - cache["timestamp"] < cache["ttl"]:
        return cache["symbols"]
    resp = _req.get(
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
        headers={"User-Agent": "Mozilla/5.0 (desktop portfolio app)"},
        timeout=20,
    )
    resp.raise_for_status()
    symbols = risk_consensus.parse_sp500_members(resp.text)
    if len(symbols) < 400:
        raise ValueError("S&P 500 member list looked incomplete")
    try:
        import macro_breadth
        sectors = macro_breadth.parse_sp500_sectors(resp.text)
    except Exception:
        sectors = {}
    cache.update(symbols=symbols, sectors=sectors, timestamp=now)
    return symbols


def _sp500_member_sectors():
    """Symbol -> GICS sector for today's members (same weekly cache as the list)."""
    _sp500_member_symbols()
    return _sp500_members_cache.get("sectors") or {}


def _sp500_member_closes(force=False):
    """Daily closes of today's members: 4 years covers the 200-day average
    across the 3-year history strip."""
    cache = _sp500_member_prices
    if not force and cache["data"] is not None and time.time() - cache["timestamp"] < cache["ttl"]:
        return cache["data"]
    symbols = _sp500_member_symbols()
    raw = _chunked_yf_download(symbols, chunk_size=125, period="4y", auto_adjust=True, progress=False)
    closes = raw["Close"].dropna(how="all")
    cache.update(data=closes, timestamp=time.time())
    return closes
# ── Macro Pulse ───────────────────────────────────────────────────────────────
# Growth/inflation regime, asset trends, a weekly market-priced cross-check and
# the Treasury curve (macro_pulse.py). Cached for an hour; Yahoo prices, FRED
# series and the quadrant data are fetched at the same time.

_macro_pulse_cache = {"data": None, "timestamp": 0, "ttl": 3600, "fred_key_hash": None}
# ── Orca market rules ─────────────────────────────────────────────────────────

_orca_cache = {"data": None, "expires": 0, "fred_key_hash": None}
# ── VIX term structure, volatility premium and skew ───────────────────────────
# macro_vix.py does the math. Index history comes from Yahoo; the SPX 25-delta
# skew is solved from one ^SPX option chain near 30 days and logged once per
# trading day while the market is open. Cached for 10 minutes.

_macro_vix_cache = {"data": None, "expires": 0}


def _spx_market_open(now_et=None):
    from market_calendar import eastern_now, is_nyse_trading_day, nyse_session_close_hour

    now_et = now_et or eastern_now()
    if not is_nyse_trading_day(now_et.date()):
        return False
    minutes = now_et.hour * 60 + now_et.minute
    return 9 * 60 + 30 <= minutes < nyse_session_close_hour(now_et.date()) * 60


def _load_spx_skew(spot, live, attempts=2):
    """SPX 25-delta skew from the chain nearest 30 days. Yahoo sometimes
    returns an empty or partial chain under load, so try twice."""
    import yfinance as yf
    import macro_vix as mv

    for attempt in range(attempts):
        try:
            tk = yf.Ticker(mv.SKEW_TICKER)
            pick = mv.pick_expiration(tk.options, datetime.date.today())
            if pick:
                expiration, dte = pick
                chain = tk.option_chain(expiration)
                puts = mv.chain_legs(chain.puts, "put", spot, dte, live)
                calls = mv.chain_legs(chain.calls, "call", spot, dte, live)
                skew = mv.spx_skew(puts, calls, expiration, dte, live)
                if skew:
                    return skew
        except Exception:
            app.logger.warning("VIX tab could not load the SPX option chain", exc_info=True)
        if attempt + 1 < attempts:
            time.sleep(1.5)
    return None
# ── Breadth: participation, positioning, global, sectors ─────────────────────
# macro_breadth.py does the math. ETF and member prices come from Yahoo (member
# prices shared with Risk Consensus), positioning from the CFTC, put/call from
# CBOE's daily files, the high-yield spread from FRED when a key is set.
# Every build upserts today's readings into breadth_daily_log for backtesting;
# /api/macro/breadth/collect (polled by the app every 10 minutes) writes the
# final row once each session has closed, even if the tab is never opened.

_breadth_cache = {"data": None, "expires": 0}
_breadth_cot_cache = {"rows": None, "timestamp": 0}


def _breadth_finished_sessions(days=380):
    """Trading days whose session has closed, oldest first."""
    from market_calendar import eastern_now, is_nyse_trading_day, market_has_closed

    now_et = eastern_now()
    today = now_et.date()
    out = []
    for i in range(days, -1, -1):
        d = today - datetime.timedelta(days=i)
        if is_nyse_trading_day(d) and (d < today or market_has_closed(now_et)):
            out.append(d)
    return out
@app.after_request
def _macro_verdict_after_request(response):
    tab = _MACRO_VERDICT_PATHS.get(request.path)
    if tab and request.method == "POST" and response.status_code == 200:
        try:
            _log_macro_verdict(tab, response.get_json(silent=True))
        except Exception:
            app.logger.warning("Could not log the %s verdict", tab, exc_info=True)
    return response

_MACRO_VERDICT_PATHS = {
    "/api/macro/conditions": "conditions",
    "/api/macro/quadrant": "quadrants",
    "/api/macro/risk-consensus": "consensus",
    "/api/macro/pulse": "pulse",
    "/api/macro/trend-overlay": "overlay",
    "/api/macro/orca": "orca",
    "/api/macro/vix": "vix",
    "/api/macro/breadth": "breadth",
    "/api/macro/liquidity": "liquidity",
    "/api/macro/fear-greed": "fear-greed",
}

_MACRO_VERDICT_ENDPOINTS = {tab: path for path, tab in _MACRO_VERDICT_PATHS.items()}



def _log_macro_verdict(tab, report):
    import macro_verdicts as mvd

    verdict = mvd.extract(tab, report)
    if not verdict:
        return
    session, final = _macro_verdict_session()
    if tab == "fear-greed":
        # CNN may still be reporting the prior session, or a pre-close print.
        from market_calendar import nyse_session_close_hour
        updated = datetime.datetime.fromisoformat(report["updated_at"])
        if updated.date() != session or (final and updated.hour < nyse_session_close_hour(session)):
            return
    conn = get_connection()
    try:
        mvd.record(conn, tab, verdict, session.isoformat(), final, time.strftime("%Y-%m-%d %H:%M:%S"))
        conn.commit()
    finally:
        conn.close()
# ── Liquidity: stablecoin supply vs bitcoin, Fed plumbing ─────────────────────
# macro_liquidity.py does the math. DefiLlama (stablecoins), Yahoo (bitcoin) and
# FRED (when a key is set) are fetched at the same time; cached for 30 minutes.

_liquidity_cache = {"data": None, "expires": 0, "fred_key_hash": None}
_OPTION_INCOME_BASE_TICKERS = OPTION_INCOME_TICKERS

def _ticker_strategy_overrides():
    """Ticker -> strategy map with the option-income entries resolved on call.

    The static entries are merged last so they keep overriding the generated
    Options Income ones, matching the key order of the original dict literal
    (BST, for instance, stays CEF rather than Options Income).
    """
    global _ticker_strategy_override_cache
    if _ticker_strategy_override_cache is not None:
        return _ticker_strategy_override_cache
    overrides = {
        # Options / Covered Call Income
        **{t: "Options Income" for t in sorted(_option_income_tickers())},
        **_TICKER_STRATEGY_OVERRIDES_STATIC,
    }
    if _single_stock_etf_cache is not None:
        _ticker_strategy_override_cache = overrides
    return overrides





def _option_income_tickers():
    """Static option-income list plus the current single-stock ETFs.

    Resolved on call rather than at import so tickers added on the Settings
    screen are picked up without restarting the backend.
    """
    global _option_income_ticker_cache
    if _option_income_ticker_cache is not None:
        return set(_option_income_ticker_cache)
    tickers = set(_OPTION_INCOME_BASE_TICKERS) | _get_single_stock_etfs()
    # Only cache once the settings read has actually succeeded.
    if _single_stock_etf_cache is not None:
        _option_income_ticker_cache = frozenset(tickers)
    return tickers


def _has_option_income_text(info, name=""):
    """Detect option-income funds from their Yahoo name or description."""
    summary = _research_info_value(info, "longBusinessSummary") or ""
    fund_name = name or info.get("longName") or info.get("shortName") or ""
    text = f"{fund_name} {summary}".lower().replace("-", " ")
    return any(keyword in text for keyword in _OPTION_INCOME_TEXT_KEYWORDS)

_TICKER_STRATEGY_OVERRIDES_STATIC = {
    # CEF Income
    **{t: "CEF" for t in [
        "PCEF", "CEFS", "YYY", "XMPT", "FCEF", "ADX", "ASGI", "BST",
    ]},
    # BDC
    **{t: "BDC" for t in [
        "BIZD", "PBDC",
        "MAIN", "ARCC", "HTGC", "GBDC", "BXSL", "TPVG", "GSBD", "OBDC", "ORCC", "FSK",
        "NEWT", "GAIN", "GLAD", "PSEC", "SLRC", "OCSL", "CGBD", "FDUS", "MFIC", "CSWC",
    ]},
    # Leveraged Loans / Senior Loans
    **{t: "Loans" for t in [
        "BKLN", "SRLN", "FLBL", "FTSL",
    ]},
    # Preferred Stock
    **{t: "Preferred" for t in [
        "PFF", "PFFD", "PGX", "PSK", "FPE", "PFFV", "VRP", "FPEI",
        "SPFF", "PREF", "EPRF",
    ]},
}




def _classify_etf(category, ticker=""):
    """Derive strategy and cap size from yfinance ETF category string."""
    # Check ticker-based override first
    override = _ticker_strategy_overrides().get(ticker, "")

    if not category and not override:
        return "", override or "", ""
    cat = (category or "").lower()

    # ── Strategy ──
    strategy = ""
    if override:
        strategy = override
    elif any(w in cat for w in ["derivative income", "covered call", "option"]):
        strategy = "Options Income"
    elif "preferred" in cat:
        strategy = "Preferred"
    elif any(w in cat for w in ["income", "dividend", "yield", "high yield equity"]):
        strategy = "Dividend"
    elif "bond" in cat or "government" in cat or "treasury" in cat or "fixed" in cat or "inflation" in cat or "mortgage" in cat:
        strategy = "Bonds"
    elif "growth" in cat:
        strategy = "Growth"
    elif "value" in cat:
        strategy = "Value"
    elif "blend" in cat:
        strategy = "Blend"
    elif any(w in cat for w in ["commodit", "precious", "gold", "silver", "metal"]):
        strategy = "Commodity"
    elif "real estate" in cat or "reit" in cat:
        strategy = "Real Estate"
    elif any(w in cat for w in ["emerging", "international", "foreign", "world", "global", "china", "europe", "japan", "pacific"]):
        strategy = "International"
    elif any(w in cat for w in ["technology", "health", "energy", "financial", "utilities", "consumer", "industrial", "communication"]):
        strategy = "Sector"
    elif "target" in cat:
        strategy = "Target Date"
    else:
        strategy = "Other"

    # ── Cap size ──
    cap_size = ""
    if "large" in cat:
        cap_size = "Large Cap"
    elif "mid" in cat:
        cap_size = "Mid Cap"
    elif "small" in cat:
        cap_size = "Small Cap"
    elif "micro" in cat:
        cap_size = "Micro Cap"
    elif any(w in cat for w in ["total market", "all cap", "blend"]) and strategy in ("Growth", "Value", "Blend"):
        cap_size = "All Cap"

    return category or "", strategy, cap_size


def _ensure_general_scanner_default_universe(conn):
    """Backfill the scanner universe with the broader built-in stock and ETF lineup."""
    before = conn.total_changes
    for t in _get_default_scanner_stocks():
        conn.execute(
            "INSERT OR IGNORE INTO general_scanner_universe (ticker, asset_type) VALUES (?, 'Stock')",
            (t,),
        )
    for t in _get_default_scanner_etfs():
        conn.execute(
            "INSERT OR IGNORE INTO general_scanner_universe (ticker, asset_type) VALUES (?, 'ETF')",
            (t,),
        )
    return conn.total_changes - before
register_license_routes(app)

register_options_routes(app)

register_option_dashboard_routes(
    app,
    download_history=lambda *args, **kwargs: _chunked_yf_download(
        *args, provider_override=market_data_provider.YAHOO_MODE, **kwargs
    ),
)

register_diversification_routes(app)

register_sector_exposure_routes(app)

register_financial_news_routes(app, get_profile_filter=get_profile_filter)

register_etf_overlap_routes(app, get_profile_filter=get_profile_filter)

register_live_quote_routes(app)



def _cef_row_map():
    """Map of {TICKER: normalized CEF Connect daily row} for the whole universe.

    Many CEFs report to Yahoo as quoteType=EQUITY with no legalType and a
    summary that never says "closed end" (e.g. ADX), so Yahoo-based detection
    misses them. Membership here is the reliable CEF signal, and the rows also
    carry discount / distribution data the CEF grader needs. Best-effort and
    cached (the underlying call caches 30 min); empty dict on failure.
    """
    out = {}
    try:
        for row in _cef_daily_rows():
            norm = _cef_normalize_row(row)
            t = (norm.get("ticker") or "").strip().upper()
            if t:
                out[t] = norm
    except Exception:
        pass
    return out


def _income_fund_kind(ticker, description, cef_map):
    """Fund kind for screens that read holdings without Yahoo metadata
    (Distribution Health, Stress Test).

    _classify_fund_kind with no Yahoo info has only the name to go on, and its
    keyword list misses names like "Options Income" or "Premium Income". So a
    holding also counts as option income when the NAV reference registry
    records a covered-call strategy for it, or when the NAV module's name
    check (name_says_option_income, which also keeps bond funds out) says so.
    """
    try:
        kind = _classify_fund_kind(ticker, {}, description, cef_universe=cef_map)
    except Exception:
        kind = "other"
    if kind in ("cef", "option_income"):
        return kind
    strategy = (NAV_REFERENCE_REGISTRY.get(ticker, {}).get("screen_strategy") or {}).get("kind")
    if strategy == "covered_call" or name_says_option_income({"description": description}):
        return "option_income"
    return kind


def _classify_fund_kind(ticker, info, name=None, cef_universe=None):
    """Bucket a ticker into 'cef' | 'option_income' | 'etf' | 'other'.

    Precedence matters: an option-income fund is also an ETF, and some CEFs run
    option-income strategies — so CEF wins over option-income, which wins over
    plain ETF. Stocks, BDCs and mutual funds fall through to 'other' and are
    rejected by all three fund scanners. Membership in the CEF Connect universe
    is treated as authoritative CEF identification because Yahoo frequently
    mislabels closed-end funds as ordinary equities.
    """
    ticker = (ticker or "").upper()
    quote_type = (info.get("quoteType") or "").upper()
    name = name or info.get("longName") or info.get("shortName") or ""
    if cef_universe and ticker in cef_universe:  # set or dict membership both work
        return "cef"
    fund_kind = _stock_checklist_fund_kind(quote_type, info, name)
    if fund_kind == "Closed-End Fund":
        return "cef"
    _, strategy, _ = _classify_etf(info.get("category", ""), ticker)
    if (
        strategy == "Options Income"
        or ticker in _option_income_tickers()
        or _has_option_income_text(info, name)
    ):
        return "option_income"
    if fund_kind == "ETF":
        return "etf"
    return "other"


def _scan_history_metrics(tickers):
    """One batched history download → per-ticker CAGR/yield + risk ratios.

    Returns {ticker: {price_cagr, total_cagr, history_years, ttm_yield,
    last_price, risk_ratios}}. Ratios are computed on the dividend-adjusted
    (total-return) series so high-distribution funds are not double-penalized
    for the NAV erosion that the NAV criterion already measures. Funds with
    under ~1y of daily history get risk_ratios.sufficient = False so the client
    can show 'n/a — insufficient history' and exclude the bundle from the
    composite rather than scoring it as a failure.
    """
    from grading import ticker_score

    out = {}
    tickers = [t for t in tickers if t]
    if not tickers:
        return out
    try:
        df = _chunked_yf_download(
            tickers, chunk_size=25, period="max",
            auto_adjust=False, actions=True, group_by="ticker",
        )
    except Exception:
        return out
    if df is None or df.empty:
        return out

    have_multi = isinstance(df.columns, pd.MultiIndex)
    lvl0 = set(df.columns.get_level_values(0)) if have_multi else set()
    MIN_RATIO_DAYS = 250  # ≈ one trading year
    for t in tickers:
        try:
            if have_multi:
                if t not in lvl0:
                    continue
                sub = df[t]
            else:
                sub = df
            if "Close" not in sub:
                continue
            close = sub["Close"].dropna()
            if len(close) < 30 or close.iloc[0] <= 0:
                continue
            years = (close.index[-1] - close.index[0]).days / 365.25
            if years < 0.5:
                continue
            price_cagr = round(((close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1) * 100, 8)
            adj = sub["Adj Close"].dropna() if "Adj Close" in sub else None
            total_cagr = None
            if adj is not None and len(adj) >= 2 and adj.iloc[0] > 0:
                total_cagr = round(((adj.iloc[-1] / adj.iloc[0]) ** (1 / years) - 1) * 100, 8)
            last_price = float(close.iloc[-1])
            ttm_yield = None
            if "Dividends" in sub:
                divs = sub["Dividends"].dropna()
                if len(divs):
                    cutoff = close.index[-1] - pd.Timedelta(days=365)
                    ttm = float(divs[divs.index >= cutoff].sum())
                    if last_price > 0 and ttm > 0:
                        ttm_yield = round(ttm / last_price * 100, 4)

            # Risk ratios on the total-return (dividend-adjusted) series; fall
            # back to the price series only when the adjusted one is unavailable.
            ratio_close = adj if (adj is not None and len(adj) >= 30) else close
            ratio_ret = ratio_close.pct_change().dropna()
            score, sharpe, sortino, calmar, omega, mdd, _dc, ulcer = ticker_score(
                ratio_close, ratio_ret, grading_settings=_request_grading_settings(),
            )
            sufficient = len(ratio_close) >= MIN_RATIO_DAYS
            risk_ratios = {
                "composite": round(score, 1) if (sufficient and score) else None,
                "sharpe": sharpe,
                "sortino": sortino,
                "calmar": calmar,
                "omega": omega,
                "ulcer_index": ulcer,
                "max_drawdown": round(mdd * 100, 2) if mdd is not None else None,
                "history_years": round(years, 2),
                "sufficient": sufficient,
            }
            out[t] = {
                "price_cagr": price_cagr,
                "total_cagr": total_cagr,
                "history_years": round(years, 2),
                "ttm_yield": ttm_yield,
                "last_price": round(last_price, 4),
                "risk_ratios": risk_ratios,
            }
        except Exception:
            continue
    return out


def _resolve_scan_tickers(payload, include_cef_universe=False):
    """Collect scan tickers from a pasted list + holdings + watchlist (+ the CEF
    universe for the CEF scanner). Mirrors the Stock Buying Checklist scanner.

    Holdings follow the caller's ``profile_id``/``aggregate_id``; the watchlist
    is global by design and is never narrowed.

    Returns (ordered_unique_tickers, sources_used).
    """
    tickers = []
    raw_list = payload.get("tickers") or []
    if isinstance(raw_list, str):
        raw_list = re.split(r"[\s,;]+", raw_list)
    for t in raw_list:
        sym = str(t or "").strip().upper()
        if sym:
            tickers.append(sym)

    sources = payload.get("sources")
    if sources is None:
        src = (payload.get("source") or "").strip().lower()
        sources = [src] if src else []
    sources = [str(s).strip().lower() for s in sources if str(s).strip()]
    # With no explicit sources and no pasted list, default to holdings +
    # watchlist so the scanner behaves like the stock scanner out of the box.
    if not sources and not tickers:
        sources = ["portfolio", "watchlist"]

    if "portfolio" in sources:
        # Holdings are scoped to whatever account the page is on: the selected
        # profile, or every member of the selected aggregate. Scanning profile 1
        # regardless (the old behaviour) pulled the owner rollup's combined
        # holdings into every account's scan.
        _, profile_ids = get_profile_filter()
        conn = get_connection()
        try:
            placeholders = ",".join("?" * len(profile_ids))
            rows = conn.execute(
                f"SELECT DISTINCT ticker FROM all_account_info "
                f"WHERE profile_id IN ({placeholders}) AND quantity > 0 ORDER BY ticker",
                profile_ids,
            ).fetchall()
        finally:
            conn.close()
        tickers += [r["ticker"] if isinstance(r, dict) else r[0] for r in rows]
    if "watchlist" in sources:
        # The watchlist is deliberately account-independent — one list shared by
        # every profile — so it is not narrowed the way holdings are.
        tickers += [r["Ticker"] for r in _read_watchlist_rows() if r.get("Ticker")]
    if include_cef_universe and "cef_universe" in sources:
        # The CEF universe is hundreds of funds — far more than one scan can
        # handle. Narrow it by category and/or strategy (exact, case-insensitive
        # match against the CEF Connect fields) so the caller scans a focused
        # slice rather than an arbitrary alphabetical first-N.
        cef_cat = (payload.get("cef_category") or "").strip().lower()
        cef_strat = (payload.get("cef_strategy") or "").strip().lower()
        try:
            for row in _cef_daily_rows():
                norm = _cef_normalize_row(row)
                tk = (norm.get("ticker") or "").strip().upper()
                if not tk:
                    continue
                if cef_cat and (norm.get("category") or "").strip().lower() != cef_cat:
                    continue
                if cef_strat and (norm.get("strategy") or "").strip().lower() != cef_strat:
                    continue
                tickers.append(tk)
        except Exception:
            pass

    seen = set()
    ordered = []
    for sym in tickers:
        sym = (sym or "").strip().upper()
        if sym and sym not in seen:
            seen.add(sym)
            ordered.append(sym)
    return ordered, sources
# ── Route registration: modules split out of app.py (stays here) ──────────

register_option_trade_routes(app, get_profile_filter=get_profile_filter, get_profile_id=get_profile_id)
register_put_scanner_routes(app)

# Refresh Market Data: moved to routes/refresh.py (scripts/split_app_routes.py).
from routes import refresh as _routes_refresh  # noqa: E402
_routes_refresh.register_routes(sys.modules[__name__])
from routes.refresh import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    DAILY_CHANGE_MIN_COVERAGE,
    _EXTENDED_QUOTE_TTL_SEC,
    _SESSION_QUOTE_TTL_SEC,
    _apply_extended_hours_prices,
    _extended_hours_active,
    _one_refresh_at_a_time,
    _portfolio_daily_price_change,
    _regular_prices_forced,
    _sessions_from_close_history,
    refresh_market_data,
)

# Ticker Lookup: moved to routes/ticker_lookup.py (scripts/split_app_routes.py).
from routes import ticker_lookup as _routes_ticker_lookup  # noqa: E402
_routes_ticker_lookup.register_routes(sys.modules[__name__])
from routes.ticker_lookup import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    DIVIDEND_REPAIR_SOURCE_KEYS,
    IMPORTED_DIVIDEND_SOURCES,
    MANUAL_DIVIDEND_CHANGE_TOLERANCE,
    MANUAL_DIVIDEND_OVERRIDE_FALLBACK_DAYS,
    MANUAL_DIVIDEND_OVERRIDE_GRACE_DAYS,
    _BLUE_OWL_TECH_DIVIDENDS_URL,
    _CURRENT_DISTRIBUTION_LEVEL_SHIFT,
    _CURRENT_DISTRIBUTION_WINDOW,
    _DIV_CALC_FREQ_MAP,
    _GOLDMAN_FUND_LIST_CACHE,
    _GOLDMAN_FUND_LIST_URLS,
    _IQQI_NASDAQ_DISTRIBUTIONS_URL,
    _IQQI_NASDAQ_DIVIDEND_HISTORY_URL,
    _QUANTIFY_BROWSER_UA,
    _QUANTIFY_CURRENT_TICKERS,
    _QUANTIFY_LIVE_DATA_URL,
    _SemanticDistributionTableParser,
    _TAPPALPHA_PUBLIC_API,
    _TUTTLE_INCOME_BLAST_TICKERS,
    _XFUNDS_BROWSER_UA,
    _XFUNDS_CURRENT_TICKERS,
    _XFUNDS_PERIODS_PER_YEAR,
    _amplify_distribution_snapshot,
    _apply_dividend_repair_metadata,
    _apply_dividend_repair_metrics,
    _blue_owl_technology_snapshot_from_html,
    _build_repair_metadata_from_snapshot,
    _build_repair_metrics_from_series,
    _cached_discovered_fund_family,
    _clear_dividend_actuals,
    _current_distribution_run_rate,
    _discover_fund_family_snapshot,
    _distribution_amount_from_text,
    _distribution_facts_from_tables,
    _distribution_header_kind,
    _div_calc_recommended_yield_basis,
    _div_calc_yield_option,
    _div_calc_yield_options,
    _dividend_history_payment_count,
    _drop_special_distributions,
    _estimate_cycle_steps,
    _family_dividend_lag_days,
    _fetch_amplify_distribution_pack,
    _fetch_amplify_distribution_snapshot,
    _fetch_blue_owl_technology_distribution_snapshot,
    _fetch_fund_family_entry_snapshot,
    _fetch_globalx_distribution_snapshot,
    _fetch_goldman_distribution_snapshot,
    _fetch_infracap_distribution_snapshot,
    _fetch_iqqi_nasdaq_distributions,
    _fetch_kurv_distribution_snapshot,
    _fetch_lsfunds_distribution_snapshot,
    _fetch_neos_distribution_snapshot,
    _fetch_quantify_distribution_snapshot,
    _fetch_rex_distribution_snapshot,
    _fetch_yahoo_dividend_history_for_tickers,
    _fetch_yieldmax_distribution_snapshot,
    _fund_family_entry_for_fetcher,
    _fund_family_page_url,
    _generic_distribution_snapshot_from_html,
    _goldman_clean_float,
    _goldman_collect_funds,
    _holding_frequency_locked,
    _holding_payment_source,
    _infer_dividend_frequency_from_count,
    _merge_official_distribution_snapshot,
    _normalize_official_snapshot,
    _official_snapshot_has_data,
    _page_identifies_distribution_ticker,
    _quantify_distribution_entries,
    _quantify_fund_url,
    _quantify_headers,
    _quantify_label_map,
    _quantify_live_rows,
    _quantify_map_value,
    _quantify_page_frequency,
    _quantify_page_post_id,
    _quantify_placeholder_value,
    _remember_discovered_fund_family,
    _source_count_template,
    _xfunds_csv_has_distribution_header,
    _xfunds_current_schedule_row,
    _xfunds_distribution_entries_from_csv,
    _xfunds_distribution_entries_from_rows,
    _xfunds_headers,
    _xfunds_implied_distribution,
    _xfunds_overlay_schedule_dates,
    _xfunds_parse_distribution_amount,
    _xfunds_placeholder_value,
    dividend_calc_lookup,
    lookup_ticker,
)

# Transactions: moved to routes/transactions.py (scripts/split_app_routes.py).
from routes import transactions as _routes_transactions  # noqa: E402
_routes_transactions.register_routes(sys.modules[__name__])
from routes.transactions import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _BASIS_TOTALS_REPAIR_KEY,
    _LONE_BUY_BASIS_REPLAY_KEY,
    _MISSING_SALE_MIN_SHARES,
    _ROUND_TRIP_CLOSED_TOLERANCE,
    _SEED_TXN_NOTE,
    _SPECIFIC_LOT_BASIS_REPAIR_KEY,
    _annotate_transaction_rows,
    _apply_broker_holding_baseline,
    _apply_buy_to_lots,
    _basis_total_is_stale,
    _broker_count_covers_sell,
    _broker_holding_baseline,
    _broker_snapshot_cutoff,
    _closed_position_baseline,
    _consume_sell_lots,
    _consume_sell_lots_with_fallback,
    _count_unpriced_sells,
    _current_position_keys,
    _dividend_transaction_events,
    _get_open_lots,
    _infer_reinvested_share_gap_basis,
    _latest_trade_price,
    _mark_closed_position_events,
    _normalize_lot_allocations,
    _opening_lot_plan,
    _opening_lot_view_profiles,
    _original_basis_from_lots,
    _positions_needing_basis,
    _refresh_edited_dividend_totals,
    _refresh_transaction_realized_gains,
    _scan_cost_basis_gaps,
    _seed_transaction_if_needed,
    _specific_lot_sequence_error,
    _split_warning_response,
    _sql_timestamp,
    _trade_is_after_broker_snapshot,
    _trade_split_warning,
    _trades_after_broker_snapshot,
    _transaction_date_error,
    _transaction_event_sort_key,
    _transaction_sequence_floor,
    _transfer_in_cost_per_share,
    _uniform_buy_price,
    _untracked_share_basis,
    _validate_sell_quantity_available,
    add_transaction,
    bulk_delete_transactions,
    cost_basis_report,
    delete_transaction,
    has_transactions,
    holding_basis_gap,
    holding_opening_lot,
    list_transactions,
    mutate_dividend_payment,
    open_lots,
    reorder_transactions,
    repair_cost_basis,
    transaction_accounts,
    transaction_history,
    update_transaction,
)

# Transaction History Import: moved to routes/transaction_history_import.py (scripts/split_app_routes.py).
from routes import transaction_history_import as _routes_transaction_history_import  # noqa: E402
_routes_transaction_history_import.register_routes(sys.modules[__name__])
from routes.transaction_history_import import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _ACCOUNT_ACTIVITY_IDENTITY_KEYS,
    _DEFAULT_DISTRIBUTION_WINDOW_DAYS,
    _DISTRIBUTION_WINDOW_DAYS,
    _LAYERED_DIV_WINDOW_DAYS,
    _LAYERED_DRIP_PRICE_MATCH_MAX_REL_TOLERANCE,
    _LAYERED_DRIP_PRICE_MATCH_REL_TOLERANCE,
    _LAYERED_DRIP_SHARE_ROUNDING,
    _MANUAL_ACTIVITY_KINDS,
    _PORTFOLIO_EXPORT_SCOPES,
    _TXN_CASH_ROUNDING,
    _TXN_PRICE_MATCH_TOLERANCE,
    _account_activity_number,
    _account_activity_scope,
    _accounts_from_dividend_notes,
    _combined_export_clean_date,
    _combined_export_clean_float,
    _combined_export_clean_text,
    _combined_export_has_columns,
    _combined_export_profile_id,
    _finalize_positions_snapshot,
    _import_split_warnings,
    _insert_account_activity,
    _ledger_has_trade,
    _parse_activity_date,
    _parse_export_account_activity,
    _portfolio_export_scope,
    api_account_activity_add,
    api_account_activity_coverage_add,
    api_account_activity_coverage_delete,
    api_account_activity_delete,
    api_account_activity_list,
    api_import_transactions_preview,
)

# Import Backup / Restore: moved to routes/import_backup.py (scripts/split_app_routes.py).
from routes import import_backup as _routes_import_backup  # noqa: E402
_routes_import_backup.register_routes(sys.modules[__name__])
from routes.import_backup import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _BACKUP_PREFIX,
    _LEGACY_BACKUP_PREFIX,
    _MAX_BACKUPS_PER_PROFILE,
    _TAGGED_BACKUP_RE,
    _UNTAGGED_BACKUP_RE,
    _database_backup_timestamp_part,
    _glob,
    _parse_backup_filename,
    _profile_label_lookup,
    _re,
    delete_backup,
    list_all_backups,
    list_import_backups,
    restore_import_backup,
)

# Import endpoints: moved to routes/imports.py (scripts/split_app_routes.py).
from routes import imports as _routes_imports  # noqa: E402
_routes_imports.register_routes(sys.modules[__name__])
from routes.imports import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    api_import_excel,
    api_import_generic,
    api_import_monthly,
    api_import_monthly_tickers,
    api_import_weekly,
)

# Profiles: moved to routes/profiles.py (scripts/split_app_routes.py).
from routes import profiles as _routes_profiles  # noqa: E402
_routes_profiles.register_routes(sys.modules[__name__])
from routes.profiles import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _HOLDING_TICKER_RENAME_LABELS,
    _HOLDING_TICKER_RENAME_MULTIROW_TABLES,
    _HOLDING_TICKER_RENAME_TABLES,
    _PROFILE_CLEAR_TABLES,
    _PROFILE_DELETE_INDIRECT_TARGETS,
    _PROFILE_RESET_TABLES,
    _PROFILE_SCOPES,
    _PROFILE_SCOPE_PRESERVED,
    _SCHWAB_NEWLY_DIVIDEND_ACTIONS,
    _delete_profile_records,
    _profile_delete_targets,
    _profile_name_or_none,
    _profile_reset_summary,
    _profile_scoped_tables,
    _profile_tables_for_scope,
    _refresh_ticker_dedupe_hashes,
    _require_destructive_confirmation,
    _ticker_rename_has_profile_conflict,
    clear_profile_data,
    create_aggregate,
    create_owner_profile,
    create_profile,
    delete_aggregate,
    delete_profile,
    list_aggregates,
    list_profiles,
    profile_data_preview,
    profiles_summary,
    reconcile_owner,
    reset_profile_for_reimport,
    set_include_in_owner,
    set_profile_cash,
    set_profile_ownership,
    set_profile_selector_visibility,
    update_aggregate,
    update_aggregate_order,
    update_profile,
    update_profile_order,
)

# Shared cash flow: moved to routes/shared_cash_flow.py (scripts/split_app_routes.py).
from routes import shared_cash_flow as _routes_shared_cash_flow  # noqa: E402
_routes_shared_cash_flow.register_routes(sys.modules[__name__])
from routes.shared_cash_flow import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _ACCOUNT_MATCH_IGNORED_TOKENS,
    _ACCOUNT_SUMMED_HOLDING_FIELDS,
    _BROKER_IMPORT_SOURCE_PREFIXES,
    _BROKER_SOURCE_ALIASES,
    _BROKER_SOURCE_LABELS,
    _FIDELITY_ACCOUNT_MAP_SETTING,
    _MULTI_ACCOUNT_BROKER_CONFIG,
    _MULTI_ACCOUNT_MATCH_MIN_SCORE,
    _PFI_NO_TXN_MAX_RATIO,
    _RBC_PRICE_TOLERANCE,
    _RBC_US_LISTING_HINTS,
    _SCHWAB_ACCOUNT_MAP_SETTING,
    _SECURITY_LEVEL_HOLDING_FIELDS,
    _SHEAR_GROUP_ACCOUNT_MAP_SETTING,
    _basis_mode,
    _broker_source_for_import,
    _broker_source_mismatch_message,
    _calc_dividend_growth_batch,
    _cash_flow_backup_filename,
    _cash_flow_carry_destinations,
    _cash_flow_carry_item,
    _cash_flow_delete_item,
    _cash_flow_item_result,
    _cash_flow_parse_id_list,
    _cash_flow_portfolio_for_view,
    _cash_flow_requested_copies,
    _cash_flow_scope,
    _cash_flow_scope_label,
    _cash_snapshot_summary,
    _create_multi_account_import_profile,
    _estimate_drip_tracking_from_dividend_history,
    _flask_result_parts,
    _held_broker_file_position,
    _holding_payload_subcategory_id,
    _latest_closes,
    _load_401k_investment_tickers,
    _load_investment_tickers,
    _load_multi_account_map,
    _merge_import_positions_by_ticker,
    _multi_account_import_target_profiles,
    _multi_account_key,
    _multi_account_match_score,
    _multi_account_new_profile_name,
    _normalize_account_tokens,
    _normalize_broker_source,
    _rbc_toronto_symbol,
    _reconcile_owner_rollup,
    _repair_encoded_security_descriptions,
    _save_multi_account_map,
    _sells_since_broker_file,
    _shear_group_account_aliases,
    _shear_group_account_matches_profile,
    _stored_usd_per_cad,
    _strip_shear_group_account_fields,
    _suggest_multi_account_profiles,
    _usd_per_cad_by_date,
    cash_flow_carry_targets,
    cash_flow_export,
    cash_flow_import,
    cash_flow_item_detail,
    cash_flow_item_month_override,
    cash_flow_item_move,
    cash_flow_item_payment,
    cash_flow_items,
    cash_flow_plan_detail,
    cash_flow_plan_source,
    cash_flow_plan_sources,
    cash_flow_plans,
    cash_flow_series,
    cash_flow_settings,
    cash_flow_simulate,
    cash_flow_summary,
    holdings_dividend_growth,
)

# Accrual summary: moved to routes/accrual.py (scripts/split_app_routes.py).
from routes import accrual as _routes_accrual  # noqa: E402
_routes_accrual.register_routes(sys.modules[__name__])
from routes.accrual import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _ESTIMATE_COVERAGE_SETTLE_DAYS,
    _ESTIMATE_COVERAGE_WINDOW_DAYS,
    _action_center_cef_discount_rows,
    _action_center_etf_closure_rows,
    _action_center_nav_erosion_rows,
    _action_center_option_followups,
    _action_center_payment_estimate,
    _action_center_profile_info,
    _action_center_refresh_profile_ids,
    _action_center_scope_key,
    _action_center_unconfirmed_estimates,
    _action_days_from_today,
    _action_iso_date,
    _action_item,
    _action_money,
    _action_pct,
    _broker_import_covers_pay_date,
    action_center,
    action_center_completion_create,
    action_center_completion_delete,
    get_accrual_summary,
)

# Data Management: moved to routes/data_management.py (scripts/split_app_routes.py).
from routes import data_management as _routes_data_management  # noqa: E402
_routes_data_management.register_routes(sys.modules[__name__])
from routes.data_management import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _nav_benchmark_candidates,
    _nav_date_indexed_series,
    _nav_monthly_frame,
    _nav_ohlc_from_frame,
    _nav_ohlc_from_yahoo_ticker,
    _nav_pick_frame_column,
    _nav_repair_reverse_split_prices,
    _nav_resolve_benchmark,
    _nav_resolve_ohlc,
    _nav_signal_from_adjusted_ratio,
    _nav_split_adjust_close_and_divs,
    clear_all_data,
    data_stats,
    security_research_average_return,
    security_research_average_returns,
    security_research_risk,
)

# Portfolio Summary Data: moved to routes/portfolio_summary.py (scripts/split_app_routes.py).
from routes import portfolio_summary as _routes_portfolio_summary  # noqa: E402
_routes_portfolio_summary.register_routes(sys.modules[__name__])
from routes.portfolio_summary import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _NAV_ASSESSMENT_PRICE_CACHE,
    _NAV_ASSESSMENT_PRICE_LOCK,
    _NAV_ASSESSMENT_PRICE_LOCKS,
    _NAV_ASSESSMENT_SOURCE_CACHE,
    _NAV_STRATEGY_ANSWERS_KEY,
    _NEOS_FUND_PAGE_CACHE,
    _NEOS_FUND_PAGE_LOCK,
    _TICKER_RESEARCH_CHECKLIST,
    _all_held_tickers,
    _assess_etf_closure_risk,
    _cached_nav_assessment,
    _closure_risk_money,
    _closure_risk_reason,
    _etf_provider_fund_facts,
    _fetch_neos_fund_page,
    _known_fund_assets,
    _nav_aggregate_severity,
    _nav_assessment_period_range,
    _nav_reference_settings_key,
    _nav_security_profiles,
    _nav_strategy_answers,
    _neos_nav_assessment_source,
    _ticker_closure_risk_from_local_sources,
    _ticker_info_from_holding_rows,
    _ticker_research_explicit_etf,
    _ticker_research_holding,
    _ticker_research_links,
    _ticker_research_nav_payload,
    _unpriceable_held_tickers,
    _yahoo_listed_symbol,
    _yf_ticker_info_cached_or_fetch,
    nav_assessment_data,
    portfolio_coverage,
    portfolio_summary_data,
    save_nav_assessment_reference,
    save_nav_strategy_answer,
    symbol_map_delete,
    symbol_map_list,
    symbol_map_resolve,
    symbol_map_upsert,
    ticker_research,
    ticker_research_nav,
)

# Growth: moved to routes/growth.py (scripts/split_app_routes.py).
from routes import growth as _routes_growth  # noqa: E402
_routes_growth.register_routes(sys.modules[__name__])
from routes.growth import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    growth_data,
)

# Tax-Loss Harvesting: moved to routes/tax_loss_harvest.py (scripts/split_app_routes.py).
from routes import tax_loss_harvest as _routes_tax_loss_harvest  # noqa: E402
_routes_tax_loss_harvest.register_routes(sys.modules[__name__])
from routes.tax_loss_harvest import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _check_tax_advantaged,
    tax_loss_candidates,
    tax_loss_plan_create,
    tax_loss_plan_delete,
    tax_loss_plan_list,
    tax_loss_replacements,
    tax_loss_summary,
    tax_report_export,
    tax_report_list_overrides,
    tax_report_set_override,
    tax_report_summary,
    tax_report_years,
)

# Gains & Losses: moved to routes/gains_losses.py (scripts/split_app_routes.py).
from routes import gains_losses as _routes_gains_losses  # noqa: E402
_routes_gains_losses.register_routes(sys.modules[__name__])
from routes.gains_losses import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _SECURITY_NAME_LOOKUP_LIMIT,
    _SECURITY_NAME_MISS_TTL,
    _SECURITY_NAME_SOURCES,
    _description_for,
    _gains_losses_open_dividends_by_ticker,
    gains_losses_chart,
    gains_losses_descriptions,
    gains_losses_summary,
)

# Records Check: moved to routes/records.py (scripts/split_app_routes.py).
from routes import records as _routes_records  # noqa: E402
_routes_records.register_routes(sys.modules[__name__])
from routes.records import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    BROKER_IMPORT_STALE_DAYS,
    _CLOSE_CATCH_UP_RETRY_SEC,
    _aggregate_nav_summary,
    _capture_session_close,
    _close_catch_up_tried,
    _combined_nav_start,
    _compute_backfill_nav_rows,
    _dividend_repair_message,
    _dividend_repair_scope_label,
    _fill_owner_nav_from_sources,
    _live_nav_date,
    _nav_history_flow_gaps,
    _nav_history_flows,
    _nav_replay_targets,
    _normalise_dividend_repair_mode,
    _plan_nav_repair,
    _refresh_payload_complete_for_close,
    _trade_price_series,
    _trim_incompatible_position_nav_history,
    _write_backfill_nav_rows,
    api_broker_import_status,
    api_import_transactions,
    api_iv_rank_collect,
    api_nav_auto_capture,
    api_nav_backfill,
    api_nav_history,
    api_nav_repair,
    api_nav_snapshot,
    api_performance_inception,
    api_portfolio_value,
    api_preview_repair_dividends_from_transactions,
    api_records_check,
    api_repair_dividends_from_transactions,
)

# Template download: moved to routes/templates.py (scripts/split_app_routes.py).
from routes import templates as _routes_templates  # noqa: E402
_routes_templates.register_routes(sys.modules[__name__])
from routes.templates import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    download_etrade_template,
    download_etrade_transactions_template,
    download_fidelity_401k_template,
    download_fidelity_template,
    download_fidelity_transactions_template,
    download_generic_transactions_template,
    download_interactive_brokers_template,
    download_interactive_brokers_transactions_template,
    download_rbc_activity_template,
    download_rbc_holdings_template,
    download_robinhood_holdings_template,
    download_robinhood_transactions_template,
    download_schwab_template,
    download_schwab_transactions_template,
    download_snowball_holdings_template,
    download_template,
)

# Export Holdings: moved to routes/export_holdings.py (scripts/split_app_routes.py).
from routes import export_holdings as _routes_export_holdings  # noqa: E402
_routes_export_holdings.register_routes(sys.modules[__name__])
from routes.export_holdings import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _ACCOUNT_ACTIVITY_EXPORT_HEADERS,
    _ACCOUNT_ACTIVITY_EXPORT_MONEY_HEADERS,
    _ACTIVITY_COVERAGE_EXPORT_HEADERS,
    _EXPORT_COL_MAP,
    _HOLDINGS_EXPORT_MONEY_HEADERS,
    _TRANSACTION_EXPORT_HEADERS,
    _TRANSACTION_EXPORT_MONEY_HEADERS,
    _export_profile_data,
    _read_account_activity_export_rows,
    _read_transaction_export_rows,
    _safe_excel_sheet_title,
    export_holdings,
    export_holdings_csv,
    export_holdings_transactions,
)

# Settings API: moved to routes/settings.py (scripts/split_app_routes.py).
from routes import settings as _routes_settings  # noqa: E402
_routes_settings.register_routes(sys.modules[__name__])
from routes.settings import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _KNOWN_MENU_PRESETS,
    _MENU_ORDER_SETTING_KEY,
    _PROTECTED_MENU_IDS,
    _empty_menu_preferences,
    _fx_age_seconds,
    _hidden_validation_error,
    _load_menu_preferences,
    _menu_order_validation_error,
    _normalize_hidden_ids,
    _normalize_preset,
    _parse_stored_menu_preferences,
    _with_fx_override,
    get_settings,
    get_single_stock_etfs,
    get_usd_cad_exchange_rate,
    menu_order,
    save_settings,
    save_single_stock_etfs,
)

# Watchlist Export / Import: moved to routes/watchlist_io.py (scripts/split_app_routes.py).
from routes import watchlist_io as _routes_watchlist_io  # noqa: E402
_routes_watchlist_io.register_routes(sys.modules[__name__])
from routes.watchlist_io import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _WATCHLIST_EXPORT_HEADERS,
    api_import_watchlist,
    download_watchlist_template,
    export_watchlist,
    export_watchlist_csv,
)

# Watchlist: moved to routes/watchlist.py (scripts/split_app_routes.py).
from routes import watchlist as _routes_watchlist  # noqa: E402
_routes_watchlist.register_routes(sys.modules[__name__])
from routes.watchlist import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _watchlist_json_error,
    _watchlist_security_description,
    watchlist_data,
    watchlist_items_add,
    watchlist_items_edit,
    watchlist_lookup,
    watchlist_market_refresh,
    watchlist_watching_list,
    watchlists_collection,
    watchlists_item,
)

# Categories: moved to routes/categories.py (scripts/split_app_routes.py).
from routes import categories as _routes_categories  # noqa: E402
_routes_categories.register_routes(sys.modules[__name__])
from routes.categories import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _account_category_view,
    _subcategory_parent_column,
    _subcategory_path_keys,
    _subcategory_rows,
    _subcategory_tree_order,
    assign_tickers,
    categories_data,
    category_copy_targets,
    copy_categories_to_accounts,
    create_category,
    create_subcategory,
    delete_category,
    delete_subcategory,
    owner_target_reference,
    reorder_categories,
    reorder_subcategories,
    unassign_tickers,
    update_category,
    update_subcategory,
)

# Holdings CRUD: moved to routes/holdings.py (scripts/split_app_routes.py).
from routes import holdings as _routes_holdings  # noqa: E402
_routes_holdings.register_routes(sys.modules[__name__])
from routes.holdings import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    add_holding,
    delete_holding,
    holdings_ttm_income,
    list_holdings,
    update_holding,
    update_holding_nav_erosion_scope,
    update_holding_one_time_distribution,
)

# Portfolio Growth 2: moved to routes/growth2.py (scripts/split_app_routes.py).
from routes import growth2 as _routes_growth2  # noqa: E402
_routes_growth2.register_routes(sys.modules[__name__])
from routes.growth2 import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    growth_2_data,
)

# Analytics: Peer Comparison: moved to routes/analytics_peers.py (scripts/split_app_routes.py).
from routes import analytics_peers as _routes_analytics_peers  # noqa: E402
_routes_analytics_peers.register_routes(sys.modules[__name__])
from routes.analytics_peers import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    PEER_GROUPS,
    analytics_peers,
)

# Analytics: NAV Erosion Chart: moved to routes/analytics_nav_chart.py (scripts/split_app_routes.py).
from routes import analytics_nav_chart as _routes_analytics_nav_chart  # noqa: E402
_routes_analytics_nav_chart.register_routes(sys.modules[__name__])
from routes.analytics_nav_chart import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    analytics_nav_erosion_chart,
)

# Analytics: Rolling Metrics: moved to routes/analytics_rolling.py (scripts/split_app_routes.py).
from routes import analytics_rolling as _routes_analytics_rolling  # noqa: E402
_routes_analytics_rolling.register_routes(sys.modules[__name__])
from routes.analytics_rolling import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    analytics_rolling_metrics,
)

# Analytics: Yield Trend: moved to routes/analytics_yield_trend.py (scripts/split_app_routes.py).
from routes import analytics_yield_trend as _routes_analytics_yield_trend  # noqa: E402
_routes_analytics_yield_trend.register_routes(sys.modules[__name__])
from routes.analytics_yield_trend import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    analytics_yield_trend,
)

# Analytics: Backtest: moved to routes/analytics_backtest.py (scripts/split_app_routes.py).
from routes import analytics_backtest as _routes_analytics_backtest  # noqa: E402
_routes_analytics_backtest.register_routes(sys.modules[__name__])
from routes.analytics_backtest import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    analytics_backtest,
)

# Analytics: Income Calendar: moved to routes/analytics_income_calendar.py (scripts/split_app_routes.py).
from routes import analytics_income_calendar as _routes_analytics_income_calendar  # noqa: E402
_routes_analytics_income_calendar.register_routes(sys.modules[__name__])
from routes.analytics_income_calendar import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    analytics_income_calendar,
)

# Correlation Matrix: moved to routes/correlation.py (scripts/split_app_routes.py).
from routes import correlation as _routes_correlation  # noqa: E402
_routes_correlation.register_routes(sys.modules[__name__])
from routes.correlation import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    CORRELATION_MAX_PORTFOLIOS,
    _correlation_portfolio_holdings,
    _correlation_portfolio_returns,
    _correlation_requested_portfolios,
    correlation_data,
)

# Portfolio Analytics: moved to routes/analytics.py (scripts/split_app_routes.py).
from routes import analytics as _routes_analytics  # noqa: E402
_routes_analytics.register_routes(sys.modules[__name__])
from routes.analytics import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    GROWTH_ETFS,
    _adjust_yields_for_nav,
    _before_after_comparison,
    _build_efficient_frontier,
    _clamp_and_normalize,
    _compute_nav_erosion,
    _enrich_weights_with_actions,
    _get_income_etfs,
    _nav_weight_caps,
    _optimize_balanced,
    _optimize_income,
    _optimize_sharpe,
    _portfolio_income_score,
    _portfolio_max_dd,
    _portfolio_sharpe,
    _portfolio_sortino,
    analytics_data,
)

# Consolidation Analysis: moved to routes/consolidation_analysis.py (scripts/split_app_routes.py).
from routes import consolidation_analysis as _routes_consolidation_analysis  # noqa: E402
_routes_consolidation_analysis.register_routes(sys.modules[__name__])
from routes.consolidation_analysis import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    consolidation_clusters,
    consolidation_regimes,
    consolidation_simulate,
)

# Portfolio Builder Rebalance: moved to routes/builder_rebalance.py (scripts/split_app_routes.py).
from routes import builder_rebalance as _routes_builder_rebalance  # noqa: E402
_routes_builder_rebalance.register_routes(sys.modules[__name__])
from routes.builder_rebalance import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    builder_rebalance,
)

# Growth / Aggressive Growth Portfolio: moved to routes/growth_portfolio.py (scripts/split_app_routes.py).
from routes import growth_portfolio as _routes_growth_portfolio  # noqa: E402
_routes_growth_portfolio.register_routes(sys.modules[__name__])
from routes.growth_portfolio import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    GROWTH_TARGETS_GROWTH,
    GROWTH_TARGETS_INCOME,
    builder_all_weather,
)

# Portfolio Builder Compare: moved to routes/builder_compare.py (scripts/split_app_routes.py).
from routes import builder_compare as _routes_builder_compare  # noqa: E402
_routes_builder_compare.register_routes(sys.modules[__name__])
from routes.builder_compare import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    builder_compare,
)

# Portfolio Builder Import: moved to routes/builder_import.py (scripts/split_app_routes.py).
from routes import builder_import as _routes_builder_import  # noqa: E402
_routes_builder_import.register_routes(sys.modules[__name__])
from routes.builder_import import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _BUILDER_IMPORT_AMOUNT_HEADERS,
    _BUILDER_IMPORT_MAX_BYTES,
    _BUILDER_IMPORT_MAX_HOLDINGS,
    _BUILDER_IMPORT_NOT_AN_EXPORT,
    _BUILDER_IMPORT_TICKER_HEADERS,
    _BUILDER_IMPORT_TOTAL_LABELS,
    _builder_import_header,
    _builder_import_name_from_filename,
    _builder_import_number,
    _builder_import_pairs,
    _builder_import_read,
    _builder_import_table,
    _builder_import_usd_rate,
    builder_import_read,
)

# Portfolio Builder Export: moved to routes/builder_export.py (scripts/split_app_routes.py).
from routes import builder_export as _routes_builder_export  # noqa: E402
_routes_builder_export.register_routes(sys.modules[__name__])
from routes.builder_export import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _BUILDER_EXPORT_COLUMNS,
    _BUILDER_EXPORT_FORMATS,
    _BUILDER_EXPORT_MONEY_HEADERS,
    _builder_export_filename,
    _builder_export_rows,
    _builder_export_summary,
    builder_export,
)

# Portfolio Builder Analyze: moved to routes/builder_analyze.py (scripts/split_app_routes.py).
from routes import builder_analyze as _routes_builder_analyze  # noqa: E402
_routes_builder_analyze.register_routes(sys.modules[__name__])
from routes.builder_analyze import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _BUILDER_PERIOD_ALIASES,
    _BUILDER_PERIOD_KEYS,
    _builder_period_range,
    _builder_sample_positions,
    builder_analyze,
    builder_optimize,
)

# Rebalance Wizard: moved to routes/rebalance_wizard.py (scripts/split_app_routes.py).
from routes import rebalance_wizard as _routes_rebalance_wizard  # noqa: E402
_routes_rebalance_wizard.register_routes(sys.modules[__name__])
from routes.rebalance_wizard import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    REBALANCE_CATEGORY_CANDIDATES,
    _rebalance_category_seed_tickers,
    _rebalance_nav_risk,
    _rebalance_pref_key,
    builder_add_holding,
    builder_delete_holding,
    builder_delete_portfolio,
    builder_list_holdings,
    builder_rename_holding,
    builder_set_holdings,
    rebalance_candidate_preferences_get,
    rebalance_candidate_preferences_put,
    rebalance_category_plan,
    rebalance_saved_plan_delete,
    rebalance_saved_plan_get,
    rebalance_saved_plan_post,
    rebalance_saved_plans_get,
)

# Portfolio Builder CRUD: moved to routes/builder.py (scripts/split_app_routes.py).
from routes import builder as _routes_builder  # noqa: E402
_routes_builder.register_routes(sys.modules[__name__])
from routes.builder import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _BUILDER_TARGET_FIELDS,
    _BUILDER_TARGET_PAIRS,
    _builder_live_holdings,
    _builder_target_updates,
    builder_create_portfolio,
    builder_list_portfolios,
    builder_live_holdings,
    builder_update_portfolio,
)

# Portfolio Tester: moved to routes/tester.py (scripts/split_app_routes.py).
from routes import tester as _routes_tester  # noqa: E402
_routes_tester.register_routes(sys.modules[__name__])
from routes.tester import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    portfolio_tester_actual_earliest_date,
    portfolio_tester_all_accounts_holdings,
    portfolio_tester_holdings,
    portfolio_tester_run,
)

# Portfolio Income Simulator: moved to routes/income_sim.py (scripts/split_app_routes.py).
from routes import income_sim as _routes_income_sim  # noqa: E402
_routes_income_sim.register_routes(sys.modules[__name__])
from routes.income_sim import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _pis_bias_pct,
    _pis_run_inner,
    pis_list,
    pis_portfolio_tickers,
    pis_run,
    pis_saved,
    pis_saved_item,
)

# Growth & Income Freedom Simulator: moved to routes/income_freedom.py (scripts/split_app_routes.py).
from routes import income_freedom as _routes_income_freedom  # noqa: E402
_routes_income_freedom.register_routes(sys.modules[__name__])
from routes.income_freedom import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _accumulation_compare_snapshot_payload,
    _total_return_charts,
    _total_return_realized_rows,
    accumulation_compare_aggregate,
    accumulation_compare_portfolio,
    accumulation_compare_run,
    total_return_charts,
    total_return_compare,
    total_return_distributions,
    total_return_summary,
)

# Income Growth Simulator: moved to routes/income_growth.py (scripts/split_app_routes.py).
from routes import income_growth as _routes_income_growth  # noqa: E402
_routes_income_growth.register_routes(sys.modules[__name__])
from routes.income_growth import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    income_growth_sim,
)

# Ticker Return Chart: moved to routes/ticker_chart.py (scripts/split_app_routes.py).
from routes import ticker_chart as _routes_ticker_chart  # noqa: E402
_routes_ticker_chart.register_routes(sys.modules[__name__])
from routes.ticker_chart import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _INCOME_BLAST_DIST_TOKEN_RE,
    _KNOWN_FUND_ISSUERS,
    _RESEARCH_FREQUENCY_LABELS,
    _XFUNDS_BASE_URL,
    _XFUNDS_HTTP_HEADERS,
    _XFUNDS_LIVE_DATA_URL,
    _derive_fund_type,
    _derive_issuer,
    _fetch_cefconnect_top_holdings,
    _fetch_income_blast_csv_holdings,
    _fetch_income_blast_distribution_snapshot,
    _fetch_income_blast_etf_profile,
    _fetch_income_blast_table_holdings,
    _fetch_income_blast_top_holdings,
    _fetch_neos_top_holdings,
    _fetch_stockanalysis_top_holdings,
    _fetch_vistashares_etf_profile,
    _income_blast_csv_url,
    _income_blast_number,
    _income_blast_page,
    _income_blast_text_from_html,
    _merge_official_research_profile,
    _neos_detail_value,
    _neos_official_fund_facts,
    _neos_stat_value,
    _research_dividend_frequency,
    _research_initial_dividend_frequency,
    _research_market_price,
    _research_needs_provider_fallback,
    _research_top_holdings,
    _research_trim_to_period,
    _research_weight_map,
    _research_with_yahoo_beta_fallback,
    _strip_html_text,
    _ticker_return_holding_context,
    _vistashares_match,
    _vistashares_money,
    _vistashares_page_text,
    _vistashares_section,
    _xfunds_holdings_from_csv,
    _xfunds_iso_date,
    _xfunds_page_name,
    _xfunds_page_section,
    security_research,
    ticker_return_1y,
    ticker_return_1y_bulk,
    ticker_return_chart,
)

# Earnings Calendar: moved to routes/earnings_calendar.py (scripts/split_app_routes.py).
from routes import earnings_calendar as _routes_earnings_calendar  # noqa: E402
_routes_earnings_calendar.register_routes(sys.modules[__name__])
from routes.earnings_calendar import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _EARNINGS_FIELDS,
    _EARNINGS_TICKER_CACHE,
    _EARNINGS_TICKER_TTL_SEC,
    _build_earnings_events,
    _coerce_earnings_timestamp,
    _earnings_info_complete,
    _empty_earnings_info,
    _merge_earnings_info,
    _nasdaq_eps_info,
    _nasdaq_info_next_date,
    _nasdaq_surprise_info,
    _yf_earnings_info,
    earnings_calendar,
)

# Saved comparisons: moved to routes/saved_comparisons.py (scripts/split_app_routes.py).
from routes import saved_comparisons as _routes_saved_comparisons  # noqa: E402
_routes_saved_comparisons.register_routes(sys.modules[__name__])
from routes.saved_comparisons import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _SAVED_COMPARISON_SCOPES,
    _chart_export_cell,
    _ensure_saved_comparisons_table,
    _saved_comparison_fields,
    _saved_comparison_row,
    create_saved_comparison,
    delete_saved_comparison,
    export_chart_xlsx,
    list_saved_comparisons,
    update_saved_comparison,
)

# ETF Providers lookup: moved to routes/etf_providers.py (scripts/split_app_routes.py).
from routes import etf_providers as _routes_etf_providers  # noqa: E402
_routes_etf_providers.register_routes(sys.modules[__name__])
from routes.etf_providers import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _CefTableParser,
    _cef_cache_get,
    _cef_cache_set,
    _cef_extract_as_of,
    _cef_performance_rows,
    _cef_period_start,
    _cef_period_stats,
    _cef_portfolio_characteristics,
    _cef_rows_from_two_col,
    _cef_split_label_as_of,
    _cef_value,
    _cefconnect_blocked_body,
    _fetch_stockanalysis_provider_funds,
    _stockanalysis_clean_text,
    _stockanalysis_number,
    _stockanalysis_percent,
    _stockanalysis_provider_slug,
    closed_cef_fund,
    closed_cef_fund_performance,
    closed_cef_fund_total_return,
    closed_cef_pricing,
    etf_funds_search,
    etf_provider_funds,
    etf_providers,
    refresh_etf_provider_stockanalysis,
)

# Stock Buying Checklist: moved to routes/stock_checklist.py (scripts/split_app_routes.py).
from routes import stock_checklist as _routes_stock_checklist  # noqa: E402
_routes_stock_checklist.register_routes(sys.modules[__name__])
from routes.stock_checklist import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _awesome_oscillator,
    _build_stock_checklist,
    _build_stock_valuation,
    _checklist_frac_pct,
    _macd_values,
    _obv_volume_signal,
    _stochastic_state,
    _stock_earnings_facts,
    _val_fcf_cagr,
    _val_stmt_value,
    buy_sell_signals_data,
    stock_checklist_scan,
    stock_evaluate,
    stock_valuation,
)

# NAV Erosion Portfolio Screener: moved to routes/nav_erosion_portfolio.py (scripts/split_app_routes.py).
from routes import nav_erosion_portfolio as _routes_nav_erosion_portfolio  # noqa: E402
_routes_nav_erosion_portfolio.register_routes(sys.modules[__name__])
from routes.nav_erosion_portfolio import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    NAV_EROSION_CURRENT_NAME,
    _nav_erosion_current_rows,
    nav_erosion_portfolio_current,
    nav_erosion_portfolio_data,
    nav_erosion_portfolio_list,
    nav_erosion_portfolio_save_current,
    nav_erosion_portfolio_saved,
    nav_erosion_portfolio_saved_item,
)

# NAV Erosion screens: moved to routes/nav_erosion.py (scripts/split_app_routes.py).
from routes import nav_erosion as _routes_nav_erosion  # noqa: E402
_routes_nav_erosion.register_routes(sys.modules[__name__])
from routes.nav_erosion import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    nav_erosion_data,
)

# ETF Screen: moved to routes/etf_screen.py (scripts/split_app_routes.py).
from routes import etf_screen as _routes_etf_screen  # noqa: E402
_routes_etf_screen.register_routes(sys.modules[__name__])
from routes.etf_screen import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _ACCOUNT_ALPHA_BENCHMARKS,
    _ACCOUNT_ALPHA_CACHE,
    _ACCOUNT_ALPHA_TTL_SEC,
    _COMPARER_SYMBOL_RE,
    _ETF_COMPARER_PRICE_BASIS_ADJUSTMENTS,
    _ETF_SCREEN_EXCHANGE_TZ,
    _ETF_SCREEN_INTRADAY_INTERVALS,
    _ETF_SCREEN_INTRADAY_SESSIONS,
    _ETF_SCREEN_INTRADAY_TTL_SEC,
    _REGRESSION_MIN_OBS,
    _account_alpha_nav_points,
    _account_alpha_price_lookup,
    _account_alpha_unavailable,
    _aligned_returns,
    _best_fit_beta,
    _beta_and_corr,
    _blend_price_drip,
    _capm_alpha,
    _capture_deltas,
    _compute_account_alpha,
    _download_has_dividend_actions,
    _etf_screen_intraday_series,
    _normalize_etf_comparer_price_basis,
    _normalized_drawdown,
    _series_return,
    api_account_alpha,
    etf_screen_data,
    etf_screen_dividends,
    etf_screen_tickers,
)

# Fund scanners: moved to routes/fund_scanners.py (scripts/split_app_routes.py).
from routes import fund_scanners as _routes_fund_scanners  # noqa: E402
_routes_fund_scanners.register_routes(sys.modules[__name__])
from routes.fund_scanners import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _FUND_KIND_LABEL,
    _FUND_SCAN_LIMIT,
    _FUND_SCAN_SUGGESTION,
    _build_scan_fund_row,
    _enrich_cef_scan_row,
    _run_fund_scan,
    cef_scan,
    etf_scan,
    option_income_scan,
)

# ETF Evaluate: moved to routes/etf_evaluate.py (scripts/split_app_routes.py).
from routes import etf_evaluate as _routes_etf_evaluate  # noqa: E402
_routes_etf_evaluate.register_routes(sys.modules[__name__])
from routes.etf_evaluate import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _ETF_HISTORY_METRIC_KEYS,
    _annualized_return_pct,
    _etf_peer_history_metrics,
    _has_price_discontinuity,
    _strip_tz_index,
    delete_etf_type_override,
    etf_evaluate,
    get_etf_type_overrides,
    set_etf_type_override,
)

# Default universe: moved to routes/scanner_universe.py (scripts/split_app_routes.py).
from routes import scanner_universe as _routes_scanner_universe  # noqa: E402
_routes_scanner_universe.register_routes(sys.modules[__name__])
from routes.scanner_universe import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _DEFAULT_ETFS,
    _DEFAULT_STOCKS,
    _get_default_scanner_etfs,
    _get_default_scanner_stocks,
    general_scanner_auto_load,
    general_scanner_save_defaults,
)

# General Scanner: moved to routes/general_scanner.py (scripts/split_app_routes.py).
from routes import general_scanner as _routes_general_scanner  # noqa: E402
_routes_general_scanner.register_routes(sys.modules[__name__])
from routes.general_scanner import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _OPTION_INCOME_TEXT_KEYWORDS,
    _general_scanner_refresh_impl,
    general_scanner_presets,
    general_scanner_pull,
    general_scanner_refresh,
    general_scanner_scan,
    general_scanner_universe,
)

# Technical Scanner: moved to routes/technical_scanner.py (scripts/split_app_routes.py).
from routes import technical_scanner as _routes_technical_scanner  # noqa: E402
_routes_technical_scanner.register_routes(sys.modules[__name__])
from routes.technical_scanner import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    general_scanner_chart,
    scanner_chart,
    scanner_scan,
    scanner_tickers_list,
)

# Payouts: moved to routes/payouts.py (scripts/split_app_routes.py).
from routes import payouts as _routes_payouts  # noqa: E402
_routes_payouts.register_routes(sys.modules[__name__])
from routes.payouts import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    list_monthly_payouts,
    list_monthly_tickers,
    list_weekly_payouts,
    list_weekly_tickers,
    recalculate_monthly_payouts,
)

# Income Tracking: moved to routes/income_tracking.py (scripts/split_app_routes.py).
from routes import income_tracking as _routes_income_tracking  # noqa: E402
_routes_income_tracking.register_routes(sys.modules[__name__])
from routes.income_tracking import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    list_income_tracking,
)

# Dividends: moved to routes/dividends.py (scripts/split_app_routes.py).
from routes import dividends as _routes_dividends  # noqa: E402
_routes_dividends.register_routes(sys.modules[__name__])
from routes.dividends import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    list_dividends,
    update_dividend,
)

# Income Summary: moved to routes/income_summary.py (scripts/split_app_routes.py).
from routes import income_summary as _routes_income_summary  # noqa: E402
_routes_income_summary.register_routes(sys.modules[__name__])
from routes.income_summary import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _split_recorded_payments_reinvested,
    income_summary,
    reinvestment_actual_pct,
)

# Dividend Calendar: moved to routes/dividend_calendar.py (scripts/split_app_routes.py).
from routes import dividend_calendar as _routes_dividend_calendar  # noqa: E402
_routes_dividend_calendar.register_routes(sys.modules[__name__])
from routes.dividend_calendar import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _CALENDAR_HALF_CYCLE_DAYS,
    _CALENDAR_PAYMENTS_PER_YEAR,
    _DIVIDEND_CALENDAR_CACHE_COLUMNS,
    _FREQUENCY_DEFAULT_MONTHS,
    _MONEY_MARKET_NAME_MARKERS,
    _MONEY_MARKET_TICKER_RE,
    _build_cal_events_locked,
    _business_days_after,
    _calendar_amount_estimated,
    _calendar_declared_special,
    _calendar_events_from_official_schedule,
    _calendar_frequency_pinned,
    _candidate_schedule_rows,
    _closest_payment_date,
    _cycle_payment_dates,
    _dividend_agenda_payments,
    _dividend_calendar_frame_and_cache_key,
    _dividend_payment_value,
    _format_holding_date,
    _forward_calendar_income,
    _frequency_calendar_dates,
    _intra_cycle_extra_gaps,
    _last_business_date,
    _money_market_calendar_dates,
    _money_market_fill_income,
    _monthly_payment_pattern_date,
    _next_business_date,
    _payment_history_dates,
    _payment_history_frequency,
    _payment_mode,
    _previous_business_date,
    _project_cyclical_payment_date,
    _project_dividend_payments_for_month,
    _project_weekly_payment_dates,
    _row_field,
    _shift_business_dates,
    div_calendar,
    div_calendar_candidates,
    div_calendar_forward_income,
)

# DRIP Score: moved to routes/drip_scores.py (scripts/split_app_routes.py).
from routes import drip_scores as _routes_drip_scores  # noqa: E402
_routes_drip_scores.register_routes(sys.modules[__name__])
from routes.drip_scores import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    DRIP_SET_FIELDS,
    _drip_clean_tickers,
    _drip_fund_names,
    _drip_load_set,
    _drip_set_params,
    _drip_write_tickers,
    drip_score_detail,
    drip_score_last_run,
    drip_score_run,
    drip_score_set_item,
    drip_score_sets,
)

# DRIP Settings & Projections: moved to routes/drip_settings.py (scripts/split_app_routes.py).
from routes import drip_settings as _routes_drip_settings  # noqa: E402
_routes_drip_settings.register_routes(sys.modules[__name__])
from routes.drip_settings import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    drip_contribution_settings,
    drip_projection,
    drip_redirects,
    drip_settings,
)

# DRIP Matrix: moved to routes/drip_matrix.py (scripts/split_app_routes.py).
from routes import drip_matrix as _routes_drip_matrix  # noqa: E402
_routes_drip_matrix.register_routes(sys.modules[__name__])
from routes.drip_matrix import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    drip_matrix,
    drip_matrix_toggle,
)

# Sync DRIP flags: moved to routes/drip_sync.py (scripts/split_app_routes.py).
from routes import drip_sync as _routes_drip_sync  # noqa: E402
_routes_drip_sync.register_routes(sys.modules[__name__])
from routes.drip_sync import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    dividend_safety_data,
    sync_drip_to_owner,
)

# Dividend Analysis: moved to routes/dividend_analysis.py (scripts/split_app_routes.py).
from routes import dividend_analysis as _routes_dividend_analysis  # noqa: E402
_routes_dividend_analysis.register_routes(sys.modules[__name__])
from routes.dividend_analysis import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _DIVIDEND_ANALYSIS_SUMMED,
    _ESTIMATED_PAYMENT_SOURCES,
    _PAY_MONTH_SPACING,
    _combine_dividend_analysis_rows,
    _combined_subcategory_ticker_set,
    _infer_pay_months_from_payments,
    dividend_analysis_data,
)

# Upcoming Dividends: moved to routes/upcoming_dividends.py (scripts/split_app_routes.py).
from routes import upcoming_dividends as _routes_upcoming_dividends  # noqa: E402
_routes_upcoming_dividends.register_routes(sys.modules[__name__])
from routes.upcoming_dividends import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    upcoming_dividends,
)

# Dividend Comparison (Forward vs TTM): moved to routes/dividend_comparison.py (scripts/split_app_routes.py).
from routes import dividend_comparison as _routes_dividend_comparison  # noqa: E402
_routes_dividend_comparison.register_routes(sys.modules[__name__])
from routes.dividend_comparison import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    dividend_compare_holdings,
    dividend_compare_lookup,
)

# Reinvestment Impact: moved to routes/reinvestment.py (scripts/split_app_routes.py).
from routes import reinvestment as _routes_reinvestment  # noqa: E402
_routes_reinvestment.register_routes(sys.modules[__name__])
from routes.reinvestment import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _reinvest_market_from_hist,
    _reinvest_shares_entitled,
    _reinvest_valid_day,
    _reinvestment_impact_model_response,
    reinvestment_impact_data,
)

# Daily / weekly / monthly payment ledger: moved to routes/payment_ledger.py (scripts/split_app_routes.py).
from routes import payment_ledger as _routes_payment_ledger  # noqa: E402
_routes_payment_ledger.register_routes(sys.modules[__name__])
from routes.payment_ledger import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _cef_reported_sources,
    _distribution_full_market_history,
    _distribution_health_sweep_state,
    _distribution_model_categories,
    _distribution_model_or_error,
    _drip_fit_benchmark,
    _drip_ledger_flag,
    _log_distribution_health,
    _stress_closes,
    _stress_price_cache,
    distribution_health_report,
    dividend_ledger,
    portfolio_distributions,
    portfolio_distributions_analyzer,
    portfolio_distributions_model_holdings,
    portfolio_drip_ledger,
    portfolio_drip_ledger_tickers,
    stress_test_report,
)

# Dividend History: moved to routes/dividend_history.py (scripts/split_app_routes.py).
from routes import dividend_history as _routes_dividend_history  # noqa: E402
_routes_dividend_history.register_routes(sys.modules[__name__])
from routes.dividend_history import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    dividend_history_data,
)

# Distribution-compare shared simulation helpers: moved to routes/dist_compare_sim.py (scripts/split_app_routes.py).
from routes import dist_compare_sim as _routes_dist_compare_sim  # noqa: E402
_routes_dist_compare_sim.register_routes(sys.modules[__name__])
from routes.dist_compare_sim import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _dc_build_comparison_attribution,
    _dc_cash_flow_withdrawal_schedule,
    _dc_depletion_month,
    _dc_effective_withdrawal,
    _dc_nav_erosion_factor,
    _dc_resolve_side_legs,
    _dc_risk_metrics,
    _dc_simulate_basket,
    _dc_simulate_price_path,
    _distribution_compare_compute,
    _distribution_compare_portfolio_compute,
    distribution_compare_portfolio_run,
)

# Distribution Comparison: moved to routes/dist_compare.py (scripts/split_app_routes.py).
from routes import dist_compare as _routes_dist_compare  # noqa: E402
_routes_dist_compare.register_routes(sys.modules[__name__])
from routes.dist_compare import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _distribution_compare_export_inner,
    distribution_compare_export,
    distribution_compare_lookup,
    distribution_compare_run,
)

# Data health: moved to routes/health_check.py (scripts/split_app_routes.py).
from routes import health_check as _routes_health_check  # noqa: E402
_routes_health_check.register_routes(sys.modules[__name__])
from routes.health_check import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    data_health_api,
)

# S&P 500 Performance: moved to routes/sp500.py (scripts/split_app_routes.py).
from routes import sp500 as _routes_sp500  # noqa: E402
_routes_sp500.register_routes(sys.modules[__name__])
from routes.sp500 import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    sp500_performance,
)

# Market Snapshot: moved to routes/snapshot.py (scripts/split_app_routes.py).
from routes import snapshot as _routes_snapshot  # noqa: E402
_routes_snapshot.register_routes(sys.modules[__name__])
from routes.snapshot import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    MARKET_SNAPSHOT_INTRADAY_TTL,
    _market_snapshot_intraday,
    _market_snapshot_intraday_lines,
    _market_snapshot_lock,
    market_snapshot,
)

# Fundamentals watchlist: moved to routes/fundamentals_watchlist.py (scripts/split_app_routes.py).
from routes import fundamentals_watchlist as _routes_fundamentals_watchlist  # noqa: E402
_routes_fundamentals_watchlist.register_routes(sys.modules[__name__])
from routes.fundamentals_watchlist import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _fundamentals_lock,
    _fundamentals_rows,
    fundamentals_watchlist_api,
    fundamentals_watchlist_symbols_api,
)

# Income Benchmark Targets: moved to routes/benchmark_targets.py (scripts/split_app_routes.py).
from routes import benchmark_targets as _routes_benchmark_targets  # noqa: E402
_routes_benchmark_targets.register_routes(sys.modules[__name__])
from routes.benchmark_targets import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    income_targets_list,
    income_targets_reset,
    income_targets_save,
)

# Income Bucket Overrides: moved to routes/income_buckets.py (scripts/split_app_routes.py).
from routes import income_buckets as _routes_income_buckets  # noqa: E402
_routes_income_buckets.register_routes(sys.modules[__name__])
from routes.income_buckets import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    income_overrides_delete,
    income_overrides_list,
    income_overrides_save,
)

# Macro Classification Overrides: moved to routes/macro_overrides.py (scripts/split_app_routes.py).
from routes import macro_overrides as _routes_macro_overrides  # noqa: E402
_routes_macro_overrides.register_routes(sys.modules[__name__])
from routes.macro_overrides import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    macro_overrides_delete,
    macro_overrides_list,
    macro_overrides_save,
)

# Income Benchmark: moved to routes/income_benchmark.py (scripts/split_app_routes.py).
from routes import income_benchmark as _routes_income_benchmark  # noqa: E402
_routes_income_benchmark.register_routes(sys.modules[__name__])
from routes.income_benchmark import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    INCOME_BUCKET_BY_PILLAR,
    INCOME_BUCKET_KEYWORDS,
    macro_income_benchmark,
)

# 4-Quadrant regime model: moved to routes/macro_dashboard.py (scripts/split_app_routes.py).
from routes import macro_dashboard as _routes_macro_dashboard  # noqa: E402
_routes_macro_dashboard.register_routes(sys.modules[__name__])
from routes.macro_dashboard import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    CANDIDATE_ETFS,
    MACRO_PENNY_STOCK_PRICE,
    MACRO_SCORE_WEIGHTS,
    MACRO_SENSITIVITY_BY_CATEGORY,
    MACRO_SENSITIVITY_BY_PILLAR,
    MACRO_SENSITIVITY_BY_SECTOR,
    PILLAR_DISPLAY_NAMES,
    QUADRANT_ASSET_TILTS,
    QUADRANT_DESCRIPTIONS,
    QUADRANT_NAMES,
    _classify_soft,
    _get_ticker_sensitivity,
    _macro_holding_price,
    macro_conditions,
    macro_exposure,
    macro_rebalance_suggestions,
)

# Dashboard verdicts: moved to routes/verdicts.py (scripts/split_app_routes.py).
from routes import verdicts as _routes_verdicts  # noqa: E402
_routes_verdicts.register_routes(sys.modules[__name__])
from routes.verdicts import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _macro_verdict_session,
    _macro_verdict_sweep,
    _macro_verdict_sweep_state,
    macro_summary,
    macro_summary_history,
)

# Liquidity: stablecoin: moved to routes/liquidity.py (scripts/split_app_routes.py).
from routes import liquidity as _routes_liquidity  # noqa: E402
_routes_liquidity.register_routes(sys.modules[__name__])
from routes.liquidity import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _liquidity_lock,
    macro_liquidity_report,
)

# Breadth: participation: moved to routes/breadth.py (scripts/split_app_routes.py).
from routes import breadth as _routes_breadth  # noqa: E402
_routes_breadth.register_routes(sys.modules[__name__])
from routes.breadth import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _BREADTH_FUND_PAT,
    _breadth_backfill_state,
    _breadth_cot_rows,
    _breadth_holdings_cache,
    _breadth_holdings_lock,
    _breadth_inputs,
    _breadth_lock,
    _breadth_log,
    _breadth_put_call_backfill,
    _fetch_cboe_put_call,
    macro_breadth_collect,
    macro_breadth_holdings,
    macro_breadth_log_csv,
    macro_breadth_report,
)

# VIX term structure: moved to routes/vix.py (scripts/split_app_routes.py).
from routes import vix as _routes_vix  # noqa: E402
_routes_vix.register_routes(sys.modules[__name__])
from routes.vix import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _macro_vix_lock,
    macro_vix,
)

# Orca market rules: moved to routes/orca.py (scripts/split_app_routes.py).
from routes import orca as _routes_orca  # noqa: E402
_routes_orca.register_routes(sys.modules[__name__])
from routes.orca import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _load_orca_inputs,
    _orca_backtest_cache,
    _orca_backtest_lock,
    _orca_lock,
    macro_orca,
)

# Trend Overlay: moved to routes/overlay.py (scripts/split_app_routes.py).
from routes import overlay as _routes_overlay  # noqa: E402
_routes_overlay.register_routes(sys.modules[__name__])
from routes.overlay import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _trend_overlay_data,
    _trend_overlay_lock,
    _trend_overlay_model,
    _trend_overlay_state,
    macro_trend_overlay,
    macro_trend_overlay_accuracy,
    macro_trend_overlay_ticker,
)

# Macro Pulse: moved to routes/pulse.py (scripts/split_app_routes.py).
from routes import pulse as _routes_pulse  # noqa: E402
_routes_pulse.register_routes(sys.modules[__name__])
from routes.pulse import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _macro_pulse_lock,
    macro_pulse,
)

# Risk Consensus: moved to routes/macro_risk.py (scripts/split_app_routes.py).
from routes import macro_risk as _routes_macro_risk  # noqa: E402
_routes_macro_risk.register_routes(sys.modules[__name__])
from routes.macro_risk import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    _load_risk_consensus_fits,
    _record_risk_consensus_votes,
    _risk_accuracy_cache,
    _risk_accuracy_lock,
    _risk_consensus_fits,
    _risk_consensus_inputs,
    _risk_consensus_lock,
    _risk_inputs_cache,
    _save_risk_consensus_fits,
    _sp500_members_cache,
    macro_risk_accuracy,
    macro_risk_consensus,
)

from routes import fear_greed as _routes_fear_greed  # noqa: E402
_routes_fear_greed.register_routes(sys.modules[__name__])

# 4-Quadrant regime engine: FRED scoring, Markov projections, bands, backtest: moved to routes/regime.py (scripts/split_app_routes.py).
from routes import regime as _routes_regime  # noqa: E402
_routes_regime.register_routes(sys.modules[__name__])
from routes.regime import (  # noqa: E402,F401  re-exported: app.<name> keeps working
    FRED_DIRECTION_TRANSFORMS,
    FRED_SERIES_CONFIG,
    _fetch_fred_series_first_release,
    _fred_classify,
    _fred_composite_history,
    _fred_first_release_cache,
    _fred_first_release_history,
    _fred_history_from_dfs,
    _fred_monthly_hist_z,
    _fred_signal_series,
    _fred_z_basis,
    _regime_backtest_prices,
    _regime_weekly_prices,
    macro_quadrant,
    macro_quadrant_asset_stats,
    macro_quadrant_backtest,
)
register_call_scanner_routes(app)
register_bear_put_spread_scanner_routes(app)
register_bull_put_spread_scanner_routes(app)
register_bear_call_spread_scanner_routes(app)
register_iron_condor_scanner_routes(app)
register_put_condor_scanner_routes(app)
register_unbalanced_put_condor_scanner_routes(app)
register_unbalanced_butterfly_scanner_routes(app)
register_four_eight_eight_scanner_routes(app)
register_road_trip_butterfly_scanner_routes(app)
register_sixty_forty_twenty_fly_scanner_routes(app)
register_asymmetrical_iron_condor_scanner_routes(app)
register_iron_butterfly_scanner_routes(app)
register_general_option_scanner_routes(app)






def _cefconnect_http_get(url, accept):
    """Fetch a CEF Connect URL, impersonating Chrome so Akamai does not block it."""
    headers = {
        "Accept": accept,
        "Referer": f"{_CEFCONNECT_BASE_URL}/closed-end-funds-daily-pricing",
    }
    try:
        from curl_cffi import requests as curl_requests
        resp = curl_requests.get(url, headers=headers, impersonate="chrome", timeout=20)
        return resp.text or ""
    except ImportError:
        pass
    req = urllib.request.Request(
        url,
        headers={
            **headers,
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _cefconnect_json(path, cache_key):
    cached = _cef_cache_get(cache_key)
    if cached is not None:
        return cached

    url = f"{_CEFCONNECT_BASE_URL}{path}"
    try:
        body = _cefconnect_http_get(url, "application/json,text/plain,*/*")
        if _cefconnect_blocked_body(body, expect_json=True):
            raise RuntimeError("CEF Connect blocked the automated request.")
        payload = json.loads(body)
    except Exception:
        stale = _load_persisted_market_payload("cefconnect", cache_key, "json")
        if stale is not None:
            _cef_cache_set(cache_key, stale)
            return stale
        raise

    _cef_cache_set(cache_key, payload)
    _persist_market_payload("cefconnect", cache_key, "json", payload)
    return payload


def _cefconnect_text(path, cache_key):
    cached = _cef_cache_get(cache_key)
    if cached is not None:
        return cached

    url = f"{_CEFCONNECT_BASE_URL}{path}"
    body = _cefconnect_http_get(
        url,
        "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    )
    if _cefconnect_blocked_body(body, expect_json=False):
        raise RuntimeError("CEF Connect blocked the automated request.")
    _cef_cache_set(cache_key, body)
    return body


def _cef_normalize_row(row):
    ticker = str(row.get("Ticker") or "").upper()
    return {
        "ticker": _cef_value(row, "Ticker"),
        "name": _cef_value(row, "Name"),
        "strategy": _cef_value(row, "Strategy"),
        "category": _cef_value(row, "CategoryName"),
        "sponsor": _cef_value(row, "SponsorName"),
        "price": _cef_value(row, "Price"),
        "price_change": _cef_value(row, "PriceChange"),
        "nav": _cef_value(row, "NAV"),
        "premium_discount": _cef_value(row, "Discount"),
        "distribution_rate_price": _cef_value(row, "DistributionRatePrice"),
        "distribution_rate_nav": _cef_value(row, "DistributionRateNAV"),
        "distribution_amount": _cef_value(row, "DistributionAmtUSD"),
        "distribution_frequency": _cef_value(row, "DistributionFrequency"),
        "distribution_date": _cef_value(row, "DistributionDate"),
        "is_managed_distribution": bool(row.get("IsManagedDistribution")),
        "return_on_nav_1y": _cef_value(row, "ReturnOnNAV"),
        "return_on_price_1y": _cef_value(row, "ReturnOnPrice"),
        "return_on_nav_3y": _cef_value(row, "Yr3RetOnNav"),
        "return_on_price_3y": _cef_value(row, "Yr3RetOnPrice"),
        "return_on_nav_5y": _cef_value(row, "Yr5RetOnNav"),
        "return_on_price_5y": _cef_value(row, "Yr5RetOnPrice"),
        "return_on_nav_ytd": _cef_value(row, "YTDRetOnNav"),
        "return_on_price_ytd": _cef_value(row, "YTDRetOnPrice"),
        "leverage_ratio": _cef_value(row, "LeverageRatioPercentage"),
        "is_leveraged": row.get("IsLeveraged") if isinstance(row.get("IsLeveraged"), bool) else None,
        "market_cap_usd_m": _cef_value(row, "MarketCapUSDm"),
        "total_assets_usd_m": _cef_value(row, "TotalAssetsUSDm"),
        "expense_ratio": _cef_value(row, "ExpenseRatio"),
        "z_score_1y": _cef_value(row, "ZScore1Yr"),
        "z_score_3m": _cef_value(row, "ZScore3M"),
        "z_score_6m": _cef_value(row, "ZScore6M"),
        "price_52wk_avg": _cef_value(row, "Price52WkAvg"),
        "discount_52wk_avg": _cef_value(row, "Discount52WkAvg"),
        "avg_daily_volume": _cef_value(row, "AvgDailyVolume"),
        "inception_date": _cef_value(row, "InceptionDateString") or _cef_value(row, "InceptionDate"),
        "nav_published": _cef_value(row, "NAVPublished"),
        "last_updated": _cef_value(row, "LastUpdated"),
        "unii_per_share": _cef_value(row, "UNIIPerShare"),
        "earnings_per_share": _cef_value(row, "EarningsPerShare"),
        "nav_ticker": _cef_value(row, "NavTicker"),
        "cusip": _cef_value(row, "Cusip"),
        "source_url": f"{_CEFCONNECT_BASE_URL}/fund/{urllib.parse.quote(ticker)}",
    }


def _cef_daily_rows():
    rows = _cefconnect_json("/api/v3/DailyPricing", "daily-pricing")
    if not isinstance(rows, list):
        raise ValueError("CEF Connect daily pricing response was not a list.")
    return rows


def _cef_extract_table(html, table_id_part):
    parser = _CefTableParser(table_id_part)
    parser.feed(html)
    return parser.rows
# ── Run ────────────────────────────────────────────────────────────────────────

def _kill_stale_backend(port=5001):
    """Kill any prior Flask backend left squatting on our port.

    Conservatively only kills the process if it is a python interpreter
    running our own app.py, to avoid taking out unrelated services.
    """
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.3)
    try:
        in_use = s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()
    if not in_use:
        return

    import subprocess, time
    pids = []
    try:
        if sys.platform == "win32":
            # Find PIDs listening on the port via netstat (no admin needed)
            out = subprocess.check_output(
                ["netstat", "-ano", "-p", "TCP"], text=True, stderr=subprocess.DEVNULL
            )
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(f":{port}"):
                    try:
                        pids.append(int(parts[4]))
                    except ValueError:
                        pass
        else:
            out = subprocess.check_output(["lsof", "-ti", f"tcp:{port}"], text=True, stderr=subprocess.DEVNULL)
            pids = [int(p) for p in out.split() if p.strip().isdigit()]
    except Exception:
        return

    own_pid = os.getpid()
    for pid in set(pids):
        if pid == own_pid:
            continue
        try:
            if sys.platform == "win32":
                info = subprocess.check_output(
                    ["wmic", "process", "where", f"ProcessId={pid}", "get", "CommandLine", "/format:list"],
                    text=True, stderr=subprocess.DEVNULL,
                )
            else:
                info = subprocess.check_output(["ps", "-p", str(pid), "-o", "command="], text=True, stderr=subprocess.DEVNULL)
            if "app.py" not in info or "python" not in info.lower():
                continue  # not our backend — leave it alone
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                os.kill(pid, 9)
            print(f"[startup] killed stale backend PID {pid} on port {port}")
        except Exception:
            pass
    time.sleep(0.5)


if __name__ == "__main__":
    is_packaged = getattr(sys, "frozen", False) or os.environ.get("ELECTRON_RUN_AS_NODE")
    _kill_stale_backend(5001)
    conn = get_connection()
    try:
        ensure_tables_exist(conn)
        # Built-in fund issuer registry, economic exposures and wrapper
        # definitions.  A freshly installed copy has none of these until they
        # are seeded, which is what made the X-Ray screen report every position
        # as "no holdings data" on a new machine while a developer's long-lived
        # database looked fine.
        for _seed_name, _seed_problem in bootstrap_diversification(conn).items():
            print(f"Fund look-through {_seed_name} seed failed: {_seed_problem}")
        try:
            _basis_repaired = _repair_stale_basis_totals(conn)
            if _basis_repaired:
                print(f"[startup] brought cost basis totals back in line for {_basis_repaired} holding(s)")
        except Exception as _basis_problem:
            conn.rollback()
            print(f"Cost basis total repair failed: {_basis_problem}")
        try:
            _lot_basis_repaired = _repair_specific_lot_basis(conn)
            if _lot_basis_repaired:
                print(
                    "[startup] replayed specific-lot basis for "
                    f"{_lot_basis_repaired} holding(s)"
                )
        except Exception as _lot_basis_problem:
            conn.rollback()
            print(f"Specific-lot basis repair failed: {_lot_basis_problem}")
        try:
            _lone_buy_replayed = _repair_lone_buy_basis_gains(conn)
            if _lone_buy_replayed:
                print(
                    "[startup] recomputed realized gains costed at a lone purchase "
                    f"for {_lone_buy_replayed} position(s)"
                )
        except Exception as _lone_buy_problem:
            conn.rollback()
            print(f"Lone-buy realized gain replay failed: {_lone_buy_problem}")
        try:
            _slash_renamed, _slash_skipped = _repair_slash_tickers(conn)
            for _old, _new in _slash_renamed:
                print(f"[startup] renamed {_old} to {_new}; a slash cannot be used in a ticker")
            for _reason in _slash_skipped:
                print(f"[startup] {_reason}")
        except Exception as _slash_problem:
            conn.rollback()
            print(f"Slash ticker repair failed: {_slash_problem}")
        try:
            _moved_distributions = _move_schwab_distribution_activity(
                conn, before_write=_create_import_backup,
            )
            for _pid, _tickers in sorted(_moved_distributions.items()):
                print(
                    f"[startup] moved Schwab distributions for {', '.join(sorted(_tickers))} "
                    f"(portfolio {_pid}) from account activity into dividend history"
                )
                populate_dividends(_pid)
        except Exception as _distribution_problem:
            conn.rollback()
            print(f"Schwab distribution move failed: {_distribution_problem}")
    finally:
        conn.close()
    # The stored "reuse recent prices" preference has to reach the gateway
    # before the first request, or the setting silently does nothing until it
    # is next saved.
    _reuse = _load_price_reuse_policy()
    if _reuse["enabled"]:
        print(f"[startup] reusing prices for {_reuse['ttl_sec'] / 60:.0f} min to reduce Yahoo requests")
    api_security.enable(app, api_security.resolve_token(os.path.dirname(DB_PATH)))
    # The Werkzeug debugger runs code from the browser, so a source run no
    # longer gets it by default; PORTFOLIO_FLASK_DEBUG=1 turns it on.
    debug = not is_packaged and os.environ.get("PORTFOLIO_FLASK_DEBUG") == "1"
    app.run(debug=debug, host="127.0.0.1", port=5001, use_reloader=False)
