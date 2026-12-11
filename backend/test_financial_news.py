import datetime as dt

import financial_news as fn

NOW = dt.datetime(2026, 12, 11, 19, 0, tzinfo=dt.timezone.utc)
SOURCE = {"code": "CNBC", "name": "CNBC Top News", "topic": "markets"}

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:metadata="http://search.cnbc.com/rss/2.0/modules/siteContentMetadata">
<channel>
  <item>
    <title>Stocks fall &amp; yields rise</title>
    <link>https://example.com/a?utm=1</link>
    <description>&lt;p&gt;The S&amp;amp;P 500   slid.&lt;/p&gt;</description>
    <pubDate>Fri, 11 Dec 2026 17:19:37 GMT</pubDate>
  </item>
  <item>
    <title>Sponsored story</title>
    <link>https://example.com/ad</link>
    <metadata:sponsored>true</metadata:sponsored>
    <pubDate>Fri, 11 Dec 2026 17:00:00 GMT</pubDate>
  </item>
  <item>
    <title>Old news</title>
    <link>https://example.com/old</link>
    <pubDate>Mon, 27 Jan 2025 14:26:00 -0500</pubDate>
  </item>
  <item>
    <title>No link</title>
    <pubDate>Fri, 11 Dec 2026 17:00:00 GMT</pubDate>
  </item>
</channel>
</rss>"""


def test_parse_feed_keeps_recent_unsponsored_items_with_clean_text():
    items = fn.parse_feed(RSS, SOURCE, now=NOW)
    assert [i["title"] for i in items] == ["Stocks fall & yields rise"]
    item = items[0]
    assert item["summary"] == "The S&P 500 slid."
    assert item["published"] == "2026-12-11T17:19:37Z"
    assert item["source"] == "CNBC" and item["topic"] == "markets"
    assert item["tickers"] == []


def test_per_ticker_feed_tags_every_item():
    items = fn.parse_feed(RSS, {**SOURCE, "code": "YHOO", "ticker": "SCHD"}, now=NOW)
    assert items[0]["tickers"] == ["SCHD"]


def test_parse_date_reads_rfc822_and_investing_style_utc():
    assert fn.parse_date("Fri, 11 Dec 2026 12:39:07 -0500") == dt.datetime(2026, 12, 11, 17, 39, 7, tzinfo=dt.timezone.utc)
    assert fn.parse_date("2026-12-11 18:31:27") == dt.datetime(2026, 12, 11, 18, 31, 27, tzinfo=dt.timezone.utc)
    assert fn.parse_date("") is None
    assert fn.parse_date("not a date") is None


def test_tag_tickers_explicit_and_bare_mentions():
    tickers = ["SCHD", "T", "O", "JEPI", "NOW", "MAIN"]
    assert fn.tag_tickers("Why SCHD beats the market", tickers) == ["SCHD"]
    assert fn.tag_tickers("AT&T (T) raises its dividend", tickers) == ["T"]
    assert fn.tag_tickers("Realty Income $O hits a high", tickers) == ["O"]
    assert fn.tag_tickers("Buy NYSE:JEPI now?", tickers) == ["JEPI"]
    # Short tickers and headline words never match as bare words.
    assert fn.tag_tickers("T-Mobile and O'Reilly report", tickers) == []
    assert fn.tag_tickers("Stocks to buy NOW", tickers) == []
    # Mixed case is ordinary text, not the ticker.
    assert fn.tag_tickers("Main Street rallies", tickers) == []
    # An unclosed parenthesis falls back to the bare-word rule.
    assert fn.tag_tickers("Funds (SCHD and JEPI", tickers) == ["SCHD", "JEPI"]


def _item(title, link, ts, tickers=(), source="CNBC"):
    return {"title": title, "link": link, "summary": "", "published": "", "ts": ts,
            "source": source, "source_name": source, "topic": "markets", "tickers": list(tickers)}


def test_merge_items_dedupes_by_link_and_title_and_sorts_newest_first():
    a = [_item("Fed holds rates", "https://x.com/fed?ref=rss", 100), _item("JEPI pays out", "https://x.com/j", 300)]
    b = [_item("Fed holds rates", "https://y.com/other", 200, ["TLT"], source="YHOO"),
         _item("Another", "https://x.com/fed", 150, ["SPY"])]
    merged = fn.merge_items([a, b], ["JEPI"])
    assert [m["title"] for m in merged] == ["JEPI pays out", "Fed holds rates"]
    fed = merged[1]
    assert sorted(fed["tickers"]) == ["SPY", "TLT"]
    assert merged[0]["tickers"] == ["JEPI"]
    assert all(m["id"] for m in merged)
    # The cached source items are not changed by merging.
    assert b[0]["tickers"] == ["TLT"]


def test_fetch_feed_serves_last_good_items_when_a_fetch_fails(monkeypatch):
    source = {**SOURCE, "url": "https://example.invalid/feed"}
    fn._cache.pop(source["url"], None)

    class Resp:
        content = RSS

        def raise_for_status(self):
            pass

    monkeypatch.setattr(fn, "parse_feed", lambda content, src: [_item("x", "https://e.com/x", 1)])
    monkeypatch.setattr(fn.requests, "get", lambda *a, **k: Resp())
    items, status = fn.fetch_feed(source, ttl=0)
    assert status["ok"] and len(items) == 1

    def boom(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr(fn.requests, "get", boom)
    items, status = fn.fetch_feed(source, ttl=0)
    assert len(items) == 1 and status["stale"] and not status["ok"]
    fn._cache.pop(source["url"], None)
