"""Your Financial News: one headline feed built from free RSS sources.

Two kinds of source feed the page:

* General newswires (CNBC, MarketWatch, Seeking Alpha, Investing.com) and
  policy releases (Federal Reserve, SEC). Each is fetched once and cached.
* Yahoo Finance's per-ticker headline feed, once for each holding and watchlist
  ticker, so a story about something the user owns arrives already tagged with
  that ticker.

Everything is merged, duplicates are dropped, and each item is tagged with the
user's tickers that its headline names. The page shows headlines and links to
the original article; it never copies article text beyond the feed's own short
summary.

Parsing and tagging are pure functions so they can be tested without the
network; only ``fetch_feed`` touches it.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import html
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

import requests
from flask import jsonify, request

from config import get_connection
import yahoo_gateway

# (id, short code shown in the feed, full name, url, topic)
GENERAL_FEEDS = [
    ("cnbc-top", "CNBC", "CNBC Top News", "https://www.cnbc.com/id/100003114/device/rss/rss.html", "markets"),
    ("cnbc-economy", "CNBC", "CNBC Economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html", "economy"),
    ("marketwatch", "MW", "MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "markets"),
    ("seeking-alpha", "SA", "Seeking Alpha", "https://seekingalpha.com/market_currents.xml", "markets"),
    ("investing", "INV", "Investing.com", "https://www.investing.com/rss/news.rss", "markets"),
    ("fed", "FED", "Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "policy"),
    ("sec", "SEC", "SEC press releases", "https://www.sec.gov/news/pressreleases.rss", "policy"),
]
YAHOO_TICKER_URL = "https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=US&lang=en-US"

GENERAL_TTL_SEC = 120
TICKER_TTL_SEC = 600
MIN_FORCE_GAP_SEC = 20
MAX_HOLDINGS = 25
MAX_WATCHLIST = 15
MAX_ITEMS = 400
MAX_AGE_DAYS = 7
SUMMARY_CHARS = 420
FETCH_TIMEOUT_SEC = 10
WORKERS = 6

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "application/rss+xml, application/xml;q=0.9, */*;q=0.8",
}

# Upper-case words that headlines use and that are also real tickers; a bare
# match on these would tag unrelated stories.
_TICKER_STOPWORDS = {
    "AI", "CEO", "CFO", "ETF", "ETFS", "GDP", "CPI", "PPI", "FED", "SEC", "IPO", "USA", "US", "UK", "EU",
    "IRS", "FDA", "FTC", "DOJ", "NYSE", "IT", "ON", "ALL", "NOW", "ARE", "FOR", "NEW", "BIG", "ONE",
    "BEST", "LOW", "HIGH", "TOP", "OUT", "UP", "GO", "CAN", "SEE", "HAS", "PAY", "OPEN", "FUND", "CASH",
}

_cache: dict[str, dict] = {}
_cache_lock = threading.Lock()
_headline_status = {}


# ── Parsing ────────────────────────────────────────────────────────────────

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def clean_text(value, limit=None):
    """Plain text from a feed field: tags stripped, entities decoded, spaces collapsed."""
    text = html.unescape(_TAG_RE.sub(" ", value or ""))
    text = _SPACE_RE.sub(" ", text).strip()
    if limit and len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0]
        text = f"{cut}…"
    return text


def parse_date(value):
    """UTC datetime from an RSS date (RFC 822, or Investing.com's 'YYYY-MM-DD HH:MM:SS' in UTC)."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        parsed = None
    if parsed is None:
        try:
            parsed = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_dt.timezone.utc)
    return parsed.astimezone(_dt.timezone.utc)


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_feed(content, source, now=None):
    """Items from an RSS document.

    ``source`` is a dict with ``code``, ``name`` and ``topic`` (and optionally
    ``ticker`` for a per-ticker feed, which tags every item with it). Items
    with no title or link, sponsored items, and items older than
    ``MAX_AGE_DAYS`` are dropped.
    """
    now = now or _dt.datetime.now(_dt.timezone.utc)
    oldest = now - _dt.timedelta(days=MAX_AGE_DAYS)
    root = ET.fromstring(content)
    items = []
    for node in root.iter():
        if _local(node.tag) != "item":
            continue
        fields = {}
        for child in node:
            name = _local(child.tag)
            if name not in fields:
                fields[name] = child.text or ""
        if (fields.get("sponsored") or "").strip().lower() == "true":
            continue
        title = clean_text(fields.get("title"))
        link = (fields.get("link") or "").strip()
        if not title or not link.startswith(("http://", "https://")):
            continue
        published = parse_date(fields.get("pubDate") or fields.get("date"))
        if published is None or published < oldest:
            continue
        if published > now + _dt.timedelta(minutes=5):
            published = now
        items.append({
            "title": title,
            "link": link,
            "summary": clean_text(fields.get("description"), SUMMARY_CHARS),
            "published": published.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "ts": int(published.timestamp()),
            "source": source["code"],
            "source_name": source["name"],
            "topic": source["topic"],
            "tickers": [source["ticker"]] if source.get("ticker") else [],
        })
    return items


# ── Tagging and merging ────────────────────────────────────────────────────

def tag_tickers(title, tickers):
    """The tickers in ``tickers`` that a headline names.

    ``$TICK``, ``(TICK)`` and ``EXCHANGE:TICK`` always count. A bare upper-case
    word counts only for tickers of three or more letters that are not common
    headline words, since short tickers such as ``T`` or ``O`` would otherwise
    match ordinary text.
    """
    matcher = tickers if isinstance(tickers, TickerMatcher) else TickerMatcher(tickers)
    return matcher.find(title)


class TickerMatcher:
    """``tag_tickers`` for many headlines: one regex for every ticker, compiled once."""

    def __init__(self, tickers):
        syms = [s for s in dict.fromkeys(tickers) if s]
        self._syms = set(syms)
        self._bare_ok = {s for s in syms if len(s) >= 3 and s.isalpha() and s not in _TICKER_STOPWORDS}
        if not syms:
            self._re = None
            return
        alts = "|".join(re.escape(s) for s in sorted(syms, key=len, reverse=True))
        # Group 1: an explicit mention. Group 2: a bare upper-case word.
        self._re = re.compile(
            rf"(?:\$|\(|\b[A-Z]{{2,6}}:\s?)({alts})(?![A-Za-z0-9])|(?<![A-Za-z0-9$])({alts})(?![A-Za-z0-9])"
        )

    def find(self, title):
        if self._re is None or not title:
            return []
        found = []
        for m in self._re.finditer(title):
            explicit, bare = m.group(1), m.group(2)
            # "(TICK)" must close its parenthesis to count as explicit; otherwise
            # it is judged like any other bare word.
            if explicit and m.group(0).startswith("(") and title[m.end():m.end() + 1] != ")":
                explicit, bare = None, explicit
            sym = explicit or (bare if bare in self._bare_ok else None)
            if sym and sym not in found:
                found.append(sym)
        return found


def _dedupe_key(item):
    link = item["link"].split("?", 1)[0].split("#", 1)[0].rstrip("/").lower()
    title = re.sub(r"[^a-z0-9]+", "", item["title"].lower())
    return link, title


def merge_items(batches, known_tickers, limit=MAX_ITEMS):
    """One newest-first list from several feeds' items.

    The same story from two feeds (same link, or same headline) is kept once,
    with the tickers from both. Every item is also tagged with the known
    tickers its headline names.
    """
    by_link: dict[str, dict] = {}
    by_title: dict[str, dict] = {}
    merged = []
    for batch in batches:
        for item in batch:
            link_key, title_key = _dedupe_key(item)
            existing = by_link.get(link_key) or (by_title.get(title_key) if title_key else None)
            if existing:
                for sym in item["tickers"]:
                    if sym not in existing["tickers"]:
                        existing["tickers"].append(sym)
                continue
            item = {**item, "tickers": list(item["tickers"])}
            by_link[link_key] = item
            if title_key:
                by_title[title_key] = item
            merged.append(item)
    matcher = TickerMatcher(known_tickers)
    for item in merged:
        for sym in matcher.find(item["title"]):
            if sym not in item["tickers"]:
                item["tickers"].append(sym)
    merged.sort(key=lambda it: it["ts"], reverse=True)
    for item in merged[:limit]:
        item["id"] = hashlib.sha1(item["link"].encode("utf-8")).hexdigest()[:16]
    return merged[:limit]


# ── Fetching ───────────────────────────────────────────────────────────────

def fetch_feed(source, ttl, force=False):
    """``(items, status)`` for one source, from the cache while it is fresh.

    A failed fetch keeps serving the last good items, marked stale.
    """
    key = source["url"]
    now = time.time()
    with _cache_lock:
        entry = _cache.get(key)
    if entry and entry.get("items") is not None:
        age = now - entry["at"]
        if age < ttl and not (force and age >= MIN_FORCE_GAP_SEC):
            return entry["items"], {"ok": True, "stale": False, "fetched_at": entry["at"]}
    try:
        if source.get("ticker"):
            yahoo_gateway.count_activity("Financial News headlines", "attempts")
        resp = requests.get(source["url"], headers=_HEADERS, timeout=FETCH_TIMEOUT_SEC)
        if source.get("ticker") and resp.status_code == 429:
            yahoo_gateway.count_activity("Financial News headlines", "throttled")
        resp.raise_for_status()
        items = parse_feed(resp.content, source)
    except Exception as exc:  # network, HTTP or XML errors all mean "no fresh items"
        error = f"{type(exc).__name__}: {exc}"[:200]
        if entry and entry.get("items") is not None:
            return entry["items"], {"ok": False, "stale": True, "error": error, "fetched_at": entry["at"]}
        return [], {"ok": False, "stale": False, "error": error, "fetched_at": None}
    with _cache_lock:
        _cache[key] = {"items": items, "at": now}
    return items, {"ok": True, "stale": False, "fetched_at": now}


def _clean_symbol(value):
    sym = (value or "").strip().upper()
    return sym if re.fullmatch(r"[A-Z0-9.\-^=]{1,12}", sym) else ""


def user_tickers(conn, profile_ids):
    """``(holdings, watchlist)`` tickers: holdings largest first, then watchlist names not held."""
    holdings = []
    try:
        if profile_ids:
            marks = ",".join("?" for _ in profile_ids)
            rows = conn.execute(
                f"""SELECT ticker, SUM(COALESCE(current_value, 0)) AS value
                    FROM all_account_info
                    WHERE profile_id IN ({marks}) AND COALESCE(quantity, 0) > 0
                    GROUP BY ticker ORDER BY value DESC""",
                list(profile_ids),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT ticker, SUM(COALESCE(current_value, 0)) AS value
                   FROM all_account_info WHERE COALESCE(quantity, 0) > 0
                   GROUP BY ticker ORDER BY value DESC"""
            ).fetchall()
        for row in rows:
            sym = _clean_symbol(row[0])
            if sym and sym not in holdings and not sym.startswith("CASH"):
                holdings.append(sym)
    except Exception:
        holdings = []

    watch = []
    for sql in (
        "SELECT ticker FROM watchlist_items ORDER BY watchlist_id, sort_order, id",
        "SELECT ticker FROM watchlist_watching ORDER BY sort_order, id",
    ):
        try:
            for row in conn.execute(sql).fetchall():
                sym = _clean_symbol(row[0])
                if sym and sym not in holdings and sym not in watch:
                    watch.append(sym)
        except Exception:
            continue
    return holdings, watch


def build_news(holdings, watchlist, extra_ticker=None, force=False):
    """The page's whole payload: merged items plus each source's status."""
    ticker_feeds = []
    for sym in holdings[:MAX_HOLDINGS] + watchlist[:MAX_WATCHLIST] + ([extra_ticker] if extra_ticker else []):
        if sym and sym not in ticker_feeds:
            ticker_feeds.append(sym)

    jobs = [({"id": fid, "code": code, "name": name, "url": url, "topic": topic}, GENERAL_TTL_SEC)
            for fid, code, name, url, topic in GENERAL_FEEDS]
    jobs += [({"id": f"yahoo-{sym}", "code": "YHOO", "name": f"Yahoo Finance · {sym}",
               "url": YAHOO_TICKER_URL.format(symbol=sym), "topic": "company", "ticker": sym}, TICKER_TTL_SEC)
             for sym in ticker_feeds]

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(lambda job: fetch_feed(job[0], job[1], force=force), jobs))

    known = list(dict.fromkeys(holdings + watchlist + ([extra_ticker] if extra_ticker else [])))
    items = merge_items([items for items, _ in results], known)

    sources = []
    for (source, _), (src_items, status) in zip(jobs, results):
        if source.get("ticker"):
            continue
        sources.append({"id": source["id"], "code": source["code"], "name": source["name"],
                        "topic": source["topic"], "count": len(src_items), **status})
    # General feeds are shared. Never report another portfolio's ticker feeds.
    with _cache_lock:
        _headline_status.update(at=time.time(), failed=[s["name"] for s in sources if not s["ok"]])
    ticker_ok = sum(1 for (source, _), (_, status) in zip(jobs, results) if source.get("ticker") and status["ok"])
    if ticker_feeds:
        sources.append({"id": "yahoo", "code": "YHOO", "name": "Yahoo Finance (your tickers)", "topic": "company",
                        "count": sum(len(r[0]) for (s, _), r in zip(jobs, results) if s.get("ticker")),
                        "ok": ticker_ok > 0, "stale": False, "fetched_at": time.time(),
                        "detail": f"{ticker_ok} of {len(ticker_feeds)} ticker feeds answered"})

    return {
        "items": items,
        "holdings": holdings,
        "watchlist": watchlist,
        "ticker": extra_ticker,
        "sources": sources,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def register_routes(app, get_profile_filter):
    @app.route("/api/financial-news", methods=["GET"])
    def api_financial_news():
        """Merged headlines for Your Financial News, tagged with the user's tickers."""
        force = request.args.get("force") == "1"
        extra = _clean_symbol(request.args.get("ticker")) or None
        try:
            _is_agg, profile_ids = get_profile_filter()
        except Exception:
            profile_ids = None
        conn = get_connection()
        try:
            holdings, watchlist = user_tickers(conn, profile_ids)
        finally:
            conn.close()
        payload = build_news(holdings, watchlist, extra_ticker=extra, force=force)
        if not payload["items"] and not any(s["ok"] for s in payload["sources"]):
            return jsonify(error="No news source answered. Check your internet connection and try again.",
                           sources=payload["sources"]), 502
        return jsonify(payload)
