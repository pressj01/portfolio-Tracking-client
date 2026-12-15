"""Freshness checks for portfolio and market data.

The endpoint in app.py reads the in-memory caches, the database logs, the
connection status and the backup folder, and passes plain values here.
This module only grades them:

* green  - loaded and its data is as recent as that source publishes;
* amber  - loaded but older than expected, or it had a problem;
* grey   - not loaded yet this session (opening the tab loads it).

``max_age_days`` is in calendar days and allows for weekends and the
publishing lag of each source (daily prices 4, weekly Fed / CFTC data 10).
Describes the app's data only.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from market_calendar import eastern_now, nyse_session_close_hour, NYSE_CLOSE_BUFFER_MINUTES
from refresh_sessions import current_sessions, on_nyse_calendar

GREEN, AMBER, GREY = "green", "amber", "grey"


def _day(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def age_label(value, today: date):
    d = _day(value)
    if d is None:
        return None
    n = (today - d).days
    return "today" if n <= 0 else "1 day ago" if n == 1 else f"{n} days ago"


def source_row(name, used_on, *, loaded, data_through=None, updated=None, came_from=None, notes=None,
               problem=None, max_age_days=4, today: date | None = None):
    """One row of the "saved data, by source" table."""
    today = today or date.today()
    if not loaded and not problem:
        status = GREY
        notes = notes or "not loaded yet this session - open the tab to load it"
    else:
        through = _day(data_through) or _day(updated)
        if not through and not problem:
            problem = "No date available to verify freshness"
        stale = through is not None and (today - through).days > max_age_days
        status = AMBER if (stale or problem) else GREEN
        if problem:
            notes = f"{problem}" + (f" · {notes}" if notes else "")
        elif stale:
            notes = f"data is {(today - through).days} days old" + (f" · {notes}" if notes else "")
    return dict(name=name, used_on=used_on, status=status, updated=_day(updated).isoformat() if _day(updated) else None,
                updated_time=updated.strftime("%H:%M") if isinstance(updated, datetime) else None,
                updated_age=age_label(updated, today), data_through=_day(data_through).isoformat() if _day(data_through) else None,
                came_from=came_from, notes=notes)


def holdings_row(name, holdings, now_et, provider):
    """Grade every open position. One good quote cannot cover the rest of an account."""
    session = current_sessions(now_et)[1]
    close = datetime.combine(session, datetime.min.time()).replace(hour=nyse_session_close_hour(session))
    # Compare Eastern wall times so a weekend DST change doesn't shift Friday's close.
    now_local = now_et.replace(tzinfo=None)
    settled = now_local >= close + timedelta(minutes=NYSE_CLOSE_BUFFER_MINUTES)
    issues = {}
    checks = []
    dates = []
    priced = 0

    def flag(reason, ticker):
        issues.setdefault(reason, []).append(ticker)

    for row in holdings:
        ticker = row["ticker"]
        if not row["checked_at"]:
            flag("Not checked yet", ticker)
            continue
        checked = datetime.fromisoformat(row["checked_at"])
        checks.append(checked.astimezone())
        if not row["dividends_known"]:
            flag("Dividends unverified", ticker)
        day = _day(row["price_date"])
        nyse = on_nyse_calendar(ticker)
        if not row["price"] or row["price"] <= 0:
            flag("No new price", ticker)
        elif row["price"] != row["current_price"]:
            flag("Price changed since refresh", ticker)
        elif not day or day > now_et.date():
            flag("Invalid quote date", ticker)
        elif nyse and day < session:
            flag(f"Behind the {session} session", ticker)
        elif nyse and settled and eastern_now(checked).replace(tzinfo=None) < close:
            flag("Checked before the close", ticker)
        elif not nyse and (now_et.date() - day).days > 4:
            flag("Price over 4 days old", ticker)
        else:
            priced += 1
        if day:
            dates.append(day)

    notes = f"{priced} of {len(holdings)} prices verified"
    for reason, tickers in issues.items():
        notes += f" · {reason}: {', '.join(tickers[:6])}"
        if len(tickers) > 6:
            notes += f" +{len(tickers) - 6} more"
    result = source_row(name, "Dashboard, Holdings, Dividends", loaded=bool(checks),
                        updated=min(checks, default=None), data_through=min(dates, default=None),
                        came_from=provider, today=now_et.date(),
                        problem=notes if issues else None, notes=None if issues else notes)
    result["issues"] = issues
    return result


def record_row(name, entries, first, latest, unit="days", *, expect_latest=None, note=None):
    """One row of "records the app builds itself"."""
    status = GREY if not entries else GREEN
    if entries and expect_latest is not None and _day(latest) is not None and _day(latest) < _day(expect_latest):
        status = AMBER
    return dict(name=name, entries=int(entries or 0), unit=unit, first=first, latest=latest, status=status, note=note)


def headline(rows, connections):
    loaded = [r for r in rows if r["status"] != GREY]
    amber = [r for r in rows if r["status"] == AMBER] + [c for c in connections if c["status"] == AMBER]
    if amber:
        names = ", ".join(r["name"] for r in amber[:3]) + ("..." if len(amber) > 3 else "")
        return dict(status=AMBER, text=f"{len(amber)} item{'s' if len(amber) > 1 else ''} need{'' if len(amber) > 1 else 's'} attention: {names}.")
    if not loaded:
        return dict(status=GREY, text="Nothing has loaded yet this session - open the dashboard tabs to load their data.")
    return dict(status=GREEN, text="Every source that has loaded is current.")


def backup_summary(files, today: date | None = None, folder=None):
    """files: [(name, modified datetime)]. The app snapshots the database
    before imports and other bulk changes."""
    today = today or date.today()
    if not files:
        return dict(status=AMBER, text="No database backups found yet.", folder=folder, count=0, latest=None)
    name, when = max(files, key=lambda f: f[1])
    days = (today - when.date()).days
    status = GREEN if days <= 30 else AMBER
    return dict(status=status, folder=folder, count=len(files), latest=when.strftime("%Y-%m-%d %H:%M"),
                latest_name=name, text=f"Latest backup {age_label(when, today)} · {len(files)} backup files kept")
