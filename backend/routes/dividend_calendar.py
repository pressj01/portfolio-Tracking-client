"""Dividend Calendar

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import calendar
import datetime
import math
import pandas as pd
import re
import statistics
import income_forecasts

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Dividend Calendar ──────────────────────────────────────────────────────────

_MONEY_MARKET_TICKER_RE = re.compile(r"^[A-Z]{3,4}XX$")
_MONEY_MARKET_NAME_MARKERS = (
    "money market", "money mkt", "mmkt", "mmk fund", "mmkt fd",
)


def _row_field(row, *keys):
    """Read a key from a mapping, pandas row, or sqlite row."""
    if row is None:
        return None
    getter = row.get if hasattr(row, "get") else None
    for key in keys:
        try:
            value = getter(key) if getter is not None else row[key]
        except Exception:
            value = None
        if value is not None:
            try:
                if pd.isna(value):
                    continue
            except (TypeError, ValueError):
                pass
            return value
    return None


def _money_market_calendar_dates(today=None):
    """Month-end cash date for a money-market fund.

    These funds accrue daily and pay on the last business day. There is no
    separate issuer ex-div to project from, so the card uses that pay date
    for both sides.
    """
    today = today or datetime.date.today()
    pay = _last_business_date(today.year, today.month)
    if pay < today:
        year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        pay = _last_business_date(year, month)
    return pay, pay


# When the issuer feed has no dates, these are the months a cadence still pays.
# Semi-annual uses March/September — the pair named for GIF, and the common
# CEF schedule when there is no payment history to read the months from.
_FREQUENCY_DEFAULT_MONTHS = {
    "Q": (3, 6, 9, 12),
    "SA": (3, 9),
    "S": (3, 9),
    "A": (12,),
}


def _frequency_calendar_dates(freq, today=None):
    """Next cash dates from a known cadence when the ledger has no ex-div date."""
    today = today or datetime.date.today()
    freq = str(freq or "").strip().upper()
    if freq in ("W", "52"):
        pay = _next_business_date(today + datetime.timedelta(days=1))
        return pay, pay
    if freq == "M":
        return _money_market_calendar_dates(today)
    months = _FREQUENCY_DEFAULT_MONTHS.get(freq)
    if not months:
        return None, None
    for offset in range(0, 13):
        month_index = today.month - 1 + offset
        year = today.year + month_index // 12
        month = month_index % 12 + 1
        if month not in months:
            continue
        pay = _last_business_date(year, month)
        if pay >= today:
            return pay, pay
    return None, None


def _money_market_fill_income(
    ticker, amount, quantity, current_price, current_value, annual_income, payment_income,
):
    """Fill missing MMF income from value × SEC yield when the ledger is blank."""
    value = current_value or (
        quantity * current_price if quantity and current_price else 0.0
    )
    if annual_income <= 0:
        yld = _app._money_market_sec_yield(ticker)
        if yld and value > 0:
            annual_income = value * yld
    if payment_income <= 0 and annual_income > 0:
        payment_income = annual_income / 12.0
    if (amount is None or amount <= 0) and payment_income > 0 and quantity > 0:
        amount = payment_income / quantity
    return amount, annual_income, payment_income


def _dividend_payment_value(row):
    """Return the cash value of one distribution for a calendar holding."""
    for field in ("payment_income", "dividend_paid"):
        try:
            value = float(row.get(field) or 0)
        except (TypeError, ValueError, AttributeError):
            value = 0.0
        if value > 0:
            return value

    try:
        amount = float(row.get("amount") or row.get("div") or 0)
        quantity = float(row.get("quantity") or 0)
    except (TypeError, ValueError, AttributeError):
        amount = quantity = 0.0
    if amount > 0 and quantity > 0:
        return amount * quantity

    try:
        annual = float(row.get("annual_income") or row.get("estim_payment_per_year") or 0)
    except (TypeError, ValueError, AttributeError):
        annual = 0.0
    frequency = str(row.get("freq") or row.get("div_frequency") or "").strip().upper()
    payments = {
        "W": 52, "52": 52, "M": 12, "Q": 4,
        "SA": 2, "S": 2, "A": 1,
    }.get(frequency, 12)
    return annual / payments if annual > 0 else 0.0


def _payment_history_dates(values):
    """Normalize and deduplicate imported transaction payment dates."""
    dates = set()
    for value in values or []:
        parsed = _app._parse_timestamp_value(value)
        if parsed is not None:
            dates.add(parsed.date())
    return sorted(dates)


def _calendar_frequency_pinned(row):
    """True when the holdings screen pinned this row's cadence.

    The calendar's counterpart to _holding_frequency_locked: its rows are plain
    dicts, and one that came through pandas carries NaN rather than None for a
    missing flag — bool(NaN) is True, which would pin every unpinned holding.
    """
    value = row.get("div_frequency_locked") if hasattr(row, "get") else None
    if value is None:
        return False
    try:
        if pd.isna(value):
            return False
    except (TypeError, ValueError):
        pass
    return bool(value)


def _intra_cycle_extra_gaps(gaps):
    """Indexes of short gaps that are an extra payment inside one cycle.

    A special paid a few days before or after a regular distribution (OTF
    pays a $0.05 special ~8 days ahead of each quarterly $0.35) leaves an
    isolated short gap between two cycle-length ones. Half of all gaps then
    look weekly, the median lands on that short gap, and the calendar drew the
    quarterly payment every week. Real weekly payers show runs of short gaps,
    so only a short gap whose neighbours are all at least three weeks long
    counts as an extra.
    """
    extras = set()
    for index, gap in enumerate(gaps):
        if gap > 11:
            continue
        neighbours = gaps[max(0, index - 1):index] + gaps[index + 1:index + 2]
        if neighbours and all(other > 20 for other in neighbours):
            extras.add(index)
    return extras


def _cycle_payment_dates(history, anchor_date=None):
    """One payment date per cycle, dropping the extra in each close pair.

    The date projectors read the day of month from history, so OTF's specials
    on the ~7th pulled its quarterly 15th to the 11th. Of each pair, keep the
    payment whose day of month is nearer the holding's own declared pay date
    (its regular distribution), or the later one when there is none.
    """
    history = list(history or [])
    if len(history) < 3:
        return history
    gaps = [(current - previous).days for previous, current in zip(history, history[1:])]
    extras = _intra_cycle_extra_gaps(gaps)
    if not extras:
        return history
    dropped = set()
    for index in extras:
        earlier, later = history[index], history[index + 1]
        if anchor_date is not None and (
            abs(earlier.day - anchor_date.day) < abs(later.day - anchor_date.day)
        ):
            dropped.add(index + 1)
        else:
            dropped.add(index)
    return [value for index, value in enumerate(history) if index not in dropped]


def _payment_history_frequency(history, fallback=None):
    """Infer cadence from actual payment spacing, matching the Month calendar."""
    fallback = str(fallback or "").strip().upper()
    if len(history) < 2:
        return fallback or "M"
    gaps = [
        (current - previous).days
        for previous, current in zip(history, history[1:])
        if current > previous
    ]
    if not gaps:
        return fallback or "M"
    extras = _intra_cycle_extra_gaps(gaps)
    cycle_gaps = [gap for index, gap in enumerate(gaps) if index not in extras]
    typical_gap = statistics.median(cycle_gaps[-12:])
    if typical_gap <= 11:
        return "W"
    if typical_gap <= 50:
        return "M"
    if typical_gap <= 125:
        return "Q"
    if typical_gap <= 220:
        return "SA"
    return "A"


def _payment_mode(values):
    """Return a deterministic mode (lowest value wins ties)."""
    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    if not counts:
        return None
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0][0]


def _previous_business_date(value):
    value = value.date() if isinstance(value, datetime.datetime) else value
    while value.weekday() >= 5:
        value -= datetime.timedelta(days=1)
    return value


def _next_business_date(value):
    value = value.date() if isinstance(value, datetime.datetime) else value
    while value.weekday() >= 5:
        value += datetime.timedelta(days=1)
    return value


def _business_date_in_month(value):
    """The next business day, or the previous one when that leaves the month.

    A projected payment belongs to the month it is projected for. Rolling a
    weekend month-end forward (Sunday 28 February to Monday 1 March) moved a
    quarterly fund's February payment into March, where its cycle has no
    payment, so the payment dropped out of the calendar entirely.
    """
    value = value.date() if isinstance(value, datetime.datetime) else value
    following = _next_business_date(value)
    return following if following.month == value.month else _previous_business_date(value)


def _shift_business_dates(value, amount):
    shifted = value
    direction = -1 if amount < 0 else 1
    remaining = abs(int(amount))
    while remaining:
        shifted += datetime.timedelta(days=direction)
        if shifted.weekday() < 5:
            remaining -= 1
    return shifted


def _last_business_date(year, month):
    return _previous_business_date(
        datetime.date(year, month, calendar.monthrange(year, month)[1])
    )


def _business_days_after(value):
    end = datetime.date(value.year, value.month, calendar.monthrange(value.year, value.month)[1])
    cursor = value
    count = 0
    while cursor < end:
        cursor += datetime.timedelta(days=1)
        if cursor.weekday() < 5:
            count += 1
    return count


def _monthly_payment_pattern_date(history, year, month):
    """Project the recurring day within a month from actual cash history."""
    target_start = datetime.date(year, month, 1)
    usable = [value for value in history if value < target_start][-12:]
    if not usable:
        return None

    near_month_end = [value for value in usable if _business_days_after(value) <= 1]
    if len(near_month_end) >= max(2, math.ceil(len(usable) * 0.6)):
        offsets = [
            _business_days_after(value)
            for value in usable
            if _business_days_after(value) <= 3
        ]
        typical_offset = max(0, round(statistics.median(offsets) if offsets else 0))
        return _shift_business_dates(_last_business_date(year, month), -typical_offset)

    typical_day = max(1, round(statistics.median(value.day for value in usable)))

    def on_typical_day(value):
        # A fixed-day payer moves to a neighbouring business day at weekends.
        day = datetime.date(
            value.year, value.month,
            min(typical_day, calendar.monthrange(value.year, value.month)[1]),
        )
        return value in (day, _next_business_date(day), _previous_business_date(day))

    day_matching_count = sum(1 for value in usable if on_typical_day(value))

    weekday_ordinals = [(value.weekday(), math.ceil(value.day / 7)) for value in usable]
    common_pattern = _payment_mode(weekday_ordinals)
    matching_count = weekday_ordinals.count(common_pattern) if common_pattern else 0
    # A quarterly payer has only a handful of dates, so two of four landing on
    # the same "3rd Wednesday" by chance used to beat a fund that pays on the
    # 15th every time (OTF's 4/15 drawn as 4/21). The weekday rule now has to
    # explain more of the history than the fixed day of month does.
    if (
        common_pattern
        and matching_count >= max(2, math.ceil(len(usable) * 0.5))
        and matching_count > day_matching_count
    ):
        weekday, ordinal = common_pattern
        first = datetime.date(year, month, 1)
        offset = (weekday - first.weekday() + 7) % 7
        day = 1 + offset + ((ordinal - 1) * 7)
        if day <= calendar.monthrange(year, month)[1]:
            return datetime.date(year, month, day)

    last_day = calendar.monthrange(year, month)[1]
    return _business_date_in_month(datetime.date(year, month, min(typical_day, last_day)))


def _closest_payment_date(actual_dates, target, tolerance_days):
    if not actual_dates or target is None:
        return None
    closest = min(actual_dates, key=lambda value: abs((value - target).days))
    return closest if abs((closest - target).days) <= tolerance_days else None


def _project_weekly_payment_dates(history, anchor_date, start, end):
    if anchor_date is None:
        return []
    common_weekday = (
        _payment_mode([value.weekday() for value in history[-16:]])
        if history else anchor_date.weekday()
    )
    anchor = next(
        (value for value in reversed(history) if value.weekday() == common_weekday),
        anchor_date,
    )
    while anchor > start:
        anchor -= datetime.timedelta(days=7)
    while anchor < start:
        anchor += datetime.timedelta(days=7)

    selected_actuals = [value for value in history if start <= value <= end]
    projected = []
    cursor = anchor
    while cursor <= end:
        actual = _closest_payment_date(selected_actuals, cursor, 2)
        projected.append((actual or _next_business_date(cursor), actual is not None))
        cursor += datetime.timedelta(days=7)
    return projected


def _project_cyclical_payment_date(history, anchor_date, frequency, year, month):
    months_per_cycle = {"Q": 3, "SA": 6, "S": 6, "A": 12}.get(frequency, 1)
    base = history[-1] if history else anchor_date
    if base is None:
        default_months = _FREQUENCY_DEFAULT_MONTHS.get(str(frequency or "").strip().upper())
        if default_months and month in default_months:
            return _last_business_date(year, month)
        return None
    month_distance = ((year - base.year) * 12) + month - base.month
    if month_distance % months_per_cycle != 0:
        return None
    patterned = _monthly_payment_pattern_date(history, year, month)
    if patterned is not None:
        return patterned
    day = min(base.day, calendar.monthrange(year, month)[1])
    return _business_date_in_month(datetime.date(year, month, day))


_CALENDAR_PAYMENTS_PER_YEAR = {"W": 52, "52": 52, "M": 12, "Q": 4, "SA": 2, "S": 2, "A": 1}
# Days either side of a special's ex-date that still count as its cycle.
_CALENDAR_HALF_CYCLE_DAYS = {"W": 3, "52": 3, "M": 14, "Q": 45, "SA": 91, "S": 91, "A": 182}


def _calendar_declared_special(holding):
    """The one-off special a calendar holding's Div/Share currently names, if any.

    A declared special stays the holding's Div/Share until it is paid
    (``special_distributions``), so ``payment_income`` is the special's cash
    while ``annual_income``, the forward estimate, leaves it out. The Month
    projection priced every future cycle off ``payment_income``, so a
    year-end special many times the fund's regular monthly payment was
    repeated in every month of the following year. A special belongs to its
    own cycle only; once recorded cash shows it paid, it belongs to none.

    Returns None for an ordinary distribution, else the special's ex-date,
    whether it has been paid, and the regular payment the other cycles use.
    """
    from special_distributions import SPECIAL_MULTIPLE

    frequency = str(holding.get("freq") or holding.get("div_frequency") or "").strip().upper()
    per_year = _CALENDAR_PAYMENTS_PER_YEAR.get(frequency)
    try:
        annual = float(holding.get("annual_income") or 0)
    except (TypeError, ValueError):
        annual = 0.0
    if not per_year or annual <= 0:
        return None
    regular = annual / per_year
    declared = _dividend_payment_value(holding)
    if declared < SPECIAL_MULTIPLE * regular:
        return None
    ex_date = _app._date_from_value(holding.get("date") or holding.get("ex_div_date"))
    if ex_date is None:
        return None
    # A distribution pays after its ex-date, so recorded cash on or after it
    # is that payment (no monthly payer's ex-to-pay lag spans a whole cycle).
    paid = any(
        day >= ex_date
        for day in _payment_history_dates(holding.get("payment_history"))
    )
    return {
        "ex_date": ex_date,
        "paid": paid,
        "regular": regular,
        "threshold": SPECIAL_MULTIPLE * regular,
    }


def _project_dividend_payments_for_month(holdings, events, selected_month):
    """Project one month's cash dates using the Month calendar's precedence.

    Actual imported transactions establish recurring patterns. Confirmed issuer
    or market-calendar dates remain authoritative, and the current stored
    schedule is the fallback when no usable transaction history exists.
    """
    match = re.fullmatch(r"(\d{4})-(\d{2})", str(selected_month or ""))
    if not match:
        return []
    year, month = (int(part) for part in match.groups())
    if not 1 <= month <= 12:
        return []
    start = datetime.date(year, month, 1)
    end = datetime.date(year, month, calendar.monthrange(year, month)[1])
    events_by_ticker = {}
    for event in events or []:
        event_ticker = str(event.get("ticker") or "").strip().upper()
        if event_ticker:
            events_by_ticker.setdefault(event_ticker, []).append(event)
    universe = holdings or [ticker_events[0] for ticker_events in events_by_ticker.values()]
    projected = []
    # A fund marked one-time on the Holdings screen gets no projected cycle
    # after its flagged distribution; recorded cash and a distribution the
    # fund actually declares still show (as on the calendar's event list).
    from one_time_distributions import flagged as _one_time_flagged
    _flag_conn = _app.get_connection()
    try:
        one_time_flags = _one_time_flagged(_flag_conn)
    finally:
        _flag_conn.close()

    for holding in universe:
        ticker = str(holding.get("ticker") or "").strip().upper()
        if not ticker:
            continue
        ticker_events = events_by_ticker.get(ticker, [])
        event = next(
            (
                candidate for candidate in ticker_events
                if str(candidate.get("distribution_type") or "").strip().lower()
                != "special"
            ),
            ticker_events[0] if ticker_events else None,
        )

        def merged_event_item(selected_event):
            merged = dict(holding)
            if not selected_event:
                return merged
            merged.update(selected_event)
            use_issuer_income = (
                selected_event.get("frequency_authoritative")
                and (
                    selected_event.get("freq") == "A"
                    or selected_event.get("freq") != str(holding.get("freq") or "").strip().upper()
                )
            )
            for field in (
                "quantity", "annual_income", "current_value", "current_price",
                "payment_income", "payment_history", "description",
            ):
                holding_value = holding.get(field)
                # An expanded issuer row carries an event-specific cash amount;
                # do not replace it with the holding's regular run-rate payment.
                if field == "payment_income" and (
                    selected_event.get("official_schedule")
                    or selected_event.get("amount_estimated") is False
                ):
                    continue
                if use_issuer_income and field in ("payment_income", "annual_income"):
                    continue
                if holding_value is not None and (field != "description" or holding_value):
                    merged[field] = holding_value
            return merged

        item = merged_event_item(event)
        if _dividend_payment_value(item) <= 0 and not (
            event or _app._is_money_market_holding(item) or _calendar_frequency_pinned(item)
        ):
            continue

        history = _payment_history_dates(item.get("payment_history"))
        selected_actuals = [value for value in history if start <= value <= end]
        event_pay_ts = _app._parse_timestamp_value(
            (event or {}).get("pay_date") or item.get("pay_date") or item.get("div_pay_date")
        )
        event_pay_date = event_pay_ts.date() if event_pay_ts is not None else None
        confirmed_events = []
        for candidate in ticker_events:
            candidate_pay_ts = _app._parse_timestamp_value(candidate.get("pay_date"))
            if candidate_pay_ts is None or candidate.get("pay_estimated") is not False:
                continue
            candidate_pay_date = candidate_pay_ts.date()
            if start <= candidate_pay_date <= end:
                confirmed_events.append((candidate_pay_date, candidate))
        stored_frequency = str(
            (event or {}).get("freq")
            or item.get("freq")
            or item.get("div_frequency")
            or ""
        ).strip().upper()
        # A pinned or verified issuer cadence takes precedence over the spacing
        # of recorded transactions. Keep actual dates for cash reporting.
        fixed_frequency = (
            _calendar_frequency_pinned(item) or item.get("frequency_authoritative")
        )
        if fixed_frequency and stored_frequency:
            frequency = stored_frequency
            # Use recorded dates to anchor projections only if their spacing
            # agrees with the corrected cadence.
            schedule_history = (
                history
                if _payment_history_frequency(history, frequency) == frequency
                else []
            )
        else:
            frequency = _payment_history_frequency(history, stored_frequency)
            schedule_history = history
        special = _calendar_declared_special(holding)
        one_time_flag = one_time_flags.get(ticker)

        def cycle_ex_date(payment, pay_value, source):
            """Ex-date of the distribution paid on ``pay_value``."""
            ex_date = None
            if source == "confirmed":
                ex_date = _app._date_from_value(payment.get("date"))
            if ex_date is None:
                # A projected payment has no ex-date of its own; place it the
                # same distance before the pay date as the current cycle's.
                event_ex = _app._date_from_value((event or {}).get("date"))
                lag = (
                    (event_pay_date - event_ex).days
                    if event_ex is not None and event_pay_date is not None
                    and event_pay_date >= event_ex
                    else {"W": 1, "52": 1, "M": 7, "Q": 24, "SA": 30, "A": 32}.get(frequency, 21)
                )
                ex_date = pay_value - datetime.timedelta(days=lag)
            return ex_date

        def entitled_share(payment, pay_value, source):
            """Fraction of today's shares that were held before this payment's ex-date."""
            lots = item.get("entitlement_lots")
            if not isinstance(lots, list) or not lots:
                return 1.0
            ex_date = cycle_ex_date(payment, pay_value, source)
            held = _app._entitled_quantity_at_ex_date(lots, ex_date)
            total = sum(max(0.0, float(lot.get("quantity") or 0)) for lot in lots)
            if held is None or total <= 0:
                return 1.0
            return min(1.0, held / total)

        def distribution_value(payment, pay_value, source):
            """Cash for one distribution, a declared special on its own cycle only."""
            value = _dividend_payment_value(payment)
            if (
                special is None
                or payment.get("official_schedule")
                or value < special["threshold"]
            ):
                # Issuer rows carry each distribution's own amount, and a
                # payment already below the special's size is a regular one.
                return value
            if not special["paid"]:
                ex_date = cycle_ex_date(payment, pay_value, source)
                half_cycle = _CALENDAR_HALF_CYCLE_DAYS.get(frequency, 14)
                if ex_date is not None and abs((ex_date - special["ex_date"]).days) <= half_cycle:
                    return value
            return special["regular"]

        def pending_account_income(payment, pay_value, source, total_estimate):
            """Estimated cash for accounts whose imports stop before ``pay_value``.

            An account with recorded cash on this date contributes that cash
            (counted by the caller). One imported through the date without a
            payment really was not paid. Only accounts not imported that far
            fall back to their share of the run-rate estimate, limited to the
            shares they held before the ex-date.
            """
            lots = item.get("entitlement_lots")
            paid = ((item.get("payment_cash_by_account") or {}).get(pay_value.isoformat())) or {}
            if not isinstance(lots, list) or not lots:
                return 0.0
            weights = [max(0.0, float(lot.get("payment_income") or 0)) for lot in lots]
            if sum(weights) <= 0:
                weights = [max(0.0, float(lot.get("quantity") or 0)) for lot in lots]
            weight_total = sum(weights)
            if total_estimate <= 0 or weight_total <= 0:
                return 0.0
            ex_date = cycle_ex_date(payment, pay_value, source)
            pending = 0.0
            for lot, weight in zip(lots, weights):
                if float(paid.get(str(lot.get("profile_id"))) or 0) > 0:
                    continue
                reached = _app._date_from_value(lot.get("imported_through"))
                if reached is not None and reached >= pay_value:
                    continue
                quantity = max(0.0, float(lot.get("quantity") or 0))
                held = _app._entitled_quantity_at_ex_date([lot], ex_date) if quantity > 0 else None
                fraction = 1.0 if held is None or quantity <= 0 else min(1.0, held / quantity)
                pending += total_estimate * (weight / weight_total) * fraction
            return pending

        def add_payment(value, source, payment_item=None):
            if value is None or value < start or value > end:
                return
            payment = dict(payment_item or item)
            payment_frequency = frequency
            share = 1.0
            if payment.get("official_schedule"):
                payment_frequency = str(
                    payment.get("freq") or payment.get("div_frequency") or frequency
                ).strip().upper() or frequency
            elif source != "history":
                # Recorded cash is what was paid; anything else is a forecast,
                # and shares bought after its ex-date are not part of it.
                share = entitled_share(payment, value, source)
                if share <= 1e-9:
                    return
            base_value = distribution_value(payment, value, source)
            declared = base_value * share
            cash_map = payment.get("payment_cash_by_date") or item.get("payment_cash_by_date") or {}
            try:
                cash = float(cash_map.get(value.isoformat()) or 0)
            except (TypeError, ValueError):
                cash = 0.0
            # Recorded cash is what each imported account was actually paid,
            # whether above or below the estimate. Member accounts not imported
            # through this date still add their estimate, so a paid day does not
            # shrink just because one brokerage export is a few days behind.
            recorded = cash > 0
            if one_time_flag is not None and source == "projected" and not recorded:
                flag_ex = _app._date_from_value(one_time_flag.get("ex_date"))
                cycle_ex = cycle_ex_date(payment, value, source)
                if flag_ex is None or cycle_ex is None or cycle_ex > flag_ex:
                    return
            pending = (
                pending_account_income(payment, value, source, base_value)
                if recorded else 0.0
            )
            payment_income = (cash + pending) if recorded else declared
            payment.update({
                "ticker": ticker,
                "freq": payment_frequency,
                "calendar_pay_date": value.isoformat(),
                "calendar_source": source,
                "calendar_projected": source == "projected" and not recorded,
                "calendar_estimated": source == "projected" and not recorded,
                "calendar_recorded": recorded,
                "recorded_income": round(cash, 2) if recorded else 0.0,
                "pending_income": round(pending, 2),
                "amount_estimated": pending > 0.005 or ((not recorded) and (
                    source == "projected" or payment.get("amount_estimated", True)
                )),
            })
            if payment_income > 0:
                payment["payment_income"] = round(payment_income, 2)
            projected.append(payment)

        if frequency in ("W", "52"):
            ex_ts = _app._parse_timestamp_value(item.get("date") or item.get("ex_div_date"))
            anchor = (
                schedule_history[-1] if schedule_history
                else event_pay_date or (ex_ts.date() if ex_ts is not None else None)
            )
            for value, is_actual in _project_weekly_payment_dates(schedule_history, anchor, start, end):
                confirmed_match = next(
                    (candidate for pay_date, candidate in confirmed_events if pay_date == value),
                    None,
                )
                source = (
                    "confirmed"
                    if confirmed_match is not None
                    else "history" if is_actual else "projected"
                )
                add_payment(
                    value,
                    source,
                    merged_event_item(confirmed_match) if confirmed_match else None,
                )
            continue

        # A recorded cash transaction is the authoritative answer for a
        # non-weekly distribution that already paid in the selected month.
        # Do not discard it merely because the issuer changed its usual week:
        # the old four-day proximity check moved real payments back onto the
        # projected date whenever the schedule shifted by a full week.
        if selected_actuals:
            for value in selected_actuals:
                add_payment(value, "history")
            # A distinct confirmed date can represent another distribution in
            # the same month. Keep it when it is not merely the issuer-side
            # version of an imported cash date; Optimization then counts the
            # recorded payment plus the genuinely remaining one.
            for confirmed_date, confirmed_event in confirmed_events:
                if _closest_payment_date(selected_actuals, confirmed_date, 4) is None:
                    add_payment(
                        confirmed_date,
                        "confirmed",
                        merged_event_item(confirmed_event),
                    )
            continue

        if confirmed_events:
            for confirmed_date, confirmed_event in confirmed_events:
                add_payment(
                    confirmed_date,
                    "confirmed",
                    merged_event_item(confirmed_event),
                )
            continue

        predicted = None
        # The weekly branch above needs every date; the day-of-month patterns
        # below need one payment per cycle, not a special paid beside it.
        cycle_history = _cycle_payment_dates(schedule_history, event_pay_date)
        if frequency == "M":
            predicted = _monthly_payment_pattern_date(cycle_history, year, month)
            if predicted is None and event_pay_date is not None:
                # Count whole months from the known pay date. Stepping from the
                # previous month instead let a 31st drift to the 28th for good
                # after February.
                anchor = pd.Timestamp(event_pay_date)
                months_away = (year - event_pay_date.year) * 12 + month - event_pay_date.month
                cursor = _app._add_months_preserving_day(anchor, months_away)
                if start <= cursor.date() <= end:
                    predicted = _next_business_date(cursor.date())
                    if predicted > end:
                        # A month-end date on a weekend: rolling forward left the
                        # month, and the next month's own cycle never picks it
                        # up, so the payment vanished. Pay on the last business
                        # day of this month instead.
                        predicted = _previous_business_date(cursor.date())
            predicted = predicted or _last_business_date(year, month)
        else:
            ex_ts = _app._parse_timestamp_value(item.get("date") or item.get("ex_div_date"))
            anchor = event_pay_date or (ex_ts.date() if ex_ts is not None else None)
            predicted = _project_cyclical_payment_date(
                cycle_history, anchor, frequency, year, month
            )

        add_payment(predicted, "projected")

    return sorted(
        projected,
        key=lambda item: (item["calendar_pay_date"], item.get("ticker") or ""),
    )


def _dividend_agenda_payments(holdings, events, today=None):
    """Blend this month's transaction-backed rows with the forward agenda.

    ``events`` intentionally contains one current/next schedule per holding,
    which is useful for forward projections but drops a payment as soon as a
    refresh advances that holding to its next cycle. Agenda promises recent
    paid statuses too, so retain every current-month Month row and then append
    forward events that are not already represented.
    """
    today = today or datetime.date.today()
    month_rows = _project_dividend_payments_for_month(
        holdings, events, today.strftime("%Y-%m")
    )
    agenda = []
    seen = set()

    def append_row(source, calendar_date=None):
        row = dict(source)
        pay_ts = _app._parse_timestamp_value(
            calendar_date or row.get("calendar_pay_date") or row.get("pay_date")
        )
        if pay_ts is None:
            return
        pay_date = pay_ts.date()
        ticker = str(row.get("ticker") or "").strip().upper()
        key = (ticker, pay_date.isoformat())
        if not ticker or key in seen:
            return

        raw_pay_ts = _app._parse_timestamp_value(row.get("pay_date"))
        raw_ex_ts = _app._parse_timestamp_value(row.get("date"))
        if (
            raw_pay_ts is not None
            and raw_ex_ts is not None
            and raw_pay_ts.date() != pay_date
        ):
            # The event metadata may already describe the next cycle. Preserve
            # its ex-to-pay spacing instead of showing that future ex-date next
            # to a transaction-backed payment from the current cycle.
            lag = raw_pay_ts.date() - raw_ex_ts.date()
            row["date"] = (pay_date - lag).isoformat()

        estimated = row.get("calendar_estimated")
        if estimated is None:
            estimated = row.get("pay_estimated", True)
        source_name = row.get("calendar_source") or row.get("pay_source")
        row.update({
            "ticker": ticker,
            "pay_date": pay_date.isoformat(),
            "pay_month": pay_date.strftime("%b"),
            "pay_day": str(pay_date.day),
            "pay_estimated": bool(estimated),
            "pay_source": source_name,
        })
        seen.add(key)
        agenda.append(row)

    for payment in month_rows:
        append_row(payment)
    # The Month projection already resolved every current-month date
    # (recorded cash > confirmed > projected). A raw event dated inside this
    # month that it did not keep is a stale cycle -- e.g. a pay date left on
    # a distribution already paid earlier -- and would double-count it here.
    month_prefix = today.strftime("%Y-%m")
    for event in events or []:
        event_pay = _app._parse_timestamp_value(event.get("pay_date"))
        if event_pay is not None and event_pay.date().isoformat()[:7] == month_prefix:
            continue
        append_row(event)

    return sorted(agenda, key=lambda row: (row["pay_date"], row["ticker"]))


_DIVIDEND_CALENDAR_CACHE_COLUMNS = (
    "ticker", "description", "date", "pay_date", "amount", "freq",
    "div_frequency_locked", "div_manual_until", "div_dates_manual_until",
    "quantity", "current_price", "annual_income", "payment_income",
    "payment_history", "entitlement_lots",
)


def _dividend_calendar_frame_and_cache_key(
    holdings, is_aggregate, profile_ids, today=None,
):
    """Normalize calendar input and derive the shared cache key."""
    df = pd.DataFrame(holdings or [])
    if df.empty:
        return df, None
    for column in (
        "div_frequency_locked", "div_manual_until", "div_dates_manual_until",
        "entitlement_lots",
    ):
        if column not in df.columns:
            df[column] = None
    scope_key = (
        "aggregate" if is_aggregate else "profile",
        tuple(int(pid) for pid in (profile_ids or [1])),
    )
    today = today or datetime.date.today()
    cache_key = (
        scope_key,
        today.isoformat(),
        _app._rows_signature(df.to_dict("records"), _DIVIDEND_CALENDAR_CACHE_COLUMNS),
    )
    return df, cache_key


def _calendar_amount_estimated(official, ex_date, amount, amount_pinned=False):
    """Confirm an amount only for the distribution whose ex-date it belongs to."""
    if amount_pinned:
        return False
    if not official or amount is None:
        return True
    if official.get("amount_estimated") is True:
        return True
    history = official.get("history")
    if isinstance(history, pd.Series) and not history.empty:
        for date, value in history.items():
            timestamp = _app._parse_timestamp_value(date)
            if timestamp is not None and timestamp.date() == ex_date:
                return not math.isclose(float(value), float(amount), abs_tol=1e-8)
        return True
    amount_date = _app._parse_timestamp_value(
        official.get("amount_ex_div_date") or official.get("ex_div_date")
    )
    return not (
        official.get("has_dividend")
        and amount_date is not None and amount_date.date() == ex_date
        and official.get("div") is not None
        and math.isclose(float(official["div"]), float(amount), abs_tol=1e-8)
    )


def _calendar_events_from_official_schedule(schedule, base_event, today=None):
    """Expand issuer-declared rows that carry their own amount and pay date."""
    today = today or datetime.date.today()
    expanded = []
    seen = set()
    for row in schedule or []:
        ex_ts = _app._parse_timestamp_value(row.get("ex_dividend_date"))
        pay_ts = _app._parse_timestamp_value(
            row.get("payable_date") or row.get("payment_date")
        )
        try:
            amount = float(row.get("amount") or 0)
        except (TypeError, ValueError, AttributeError):
            amount = 0.0
        if ex_ts is None or pay_ts is None or amount <= 0:
            continue
        ex_date = ex_ts.date()
        pay_date = pay_ts.date()
        if ex_date < today and pay_date < today:
            continue
        key = (ex_date, pay_date, round(amount, 8))
        if key in seen:
            continue
        seen.add(key)

        event = dict(base_event)
        frequency_label = str(row.get("frequency") or "").strip()
        is_special = frequency_label.lower() == "special"
        frequency = (
            str(row.get("frequency_code") or "").strip().upper()
            or _app._distribution_frequency_code(frequency_label)
            or ("A" if is_special else "")
            or str(base_event.get("freq") or "").strip().upper()
        )
        try:
            quantity = float(base_event.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0.0
        payment_income = round(amount * quantity, 2) if quantity > 0 else None
        frequency_multiplier = {
            "W": 52, "52": 52, "M": 12, "Q": 4,
            "SA": 2, "S": 2, "A": 1,
        }.get(frequency, 1)
        event.update({
            "date": ex_date.isoformat(),
            "day": str(ex_date.day),
            "month": ex_date.strftime("%b"),
            "weekday": ex_date.strftime("%a"),
            "amount": round(amount, 6),
            "payment_income": payment_income,
            "annual_income": (
                round(payment_income * frequency_multiplier, 2)
                if payment_income is not None else None
            ),
            "freq": frequency,
            "freq_label": frequency_label.lower() or event.get("freq_label", ""),
            "pay_date": pay_date.isoformat(),
            "pay_month": pay_date.strftime("%b"),
            "pay_day": str(pay_date.day),
            "pay_estimated": False,
            "pay_source": "issuer",
            "distribution_type": frequency_label or None,
            "official_schedule": True,
            "amount_estimated": False,
        })
        expanded.append(event)
    return sorted(expanded, key=lambda event: (event["date"], event["pay_date"]))


def _build_cal_events_locked(holdings=None, is_aggregate=None, profile_ids=None):
    """Build dividend calendar events from all_account_info."""
    from datetime import datetime, timedelta

    FREQ_LABEL = {
        "M": "monthly", "52": "weekly", "W": "weekly",
        "Q": "quarterly", "SA": "semi-annual", "A": "annual",
    }
    FREQ_COLOR = {
        "M": "#00c9a7", "52": "#FFD700", "W": "#FFD700",
        "Q": "#7ecfff", "SA": "#f0a0ff", "A": "#f0a0ff",
    }
    if is_aggregate is None or profile_ids is None:
        try:
            is_aggregate, profile_ids = _app.get_profile_filter()
        except RuntimeError:
            # The calendar builder is also used by maintenance code and tests
            # outside a Flask request. Preserve its long-standing single-profile
            # fallback while the request path retains aggregate support.
            is_aggregate, profile_ids = False, [_app.get_profile_id()]
    if holdings is None:
        conn = _app.get_connection()
        try:
            holdings = _app._dividend_calendar_holdings_for_view(conn, is_aggregate, profile_ids)
        finally:
            conn.close()
    today_d = datetime.today().date()
    df, cache_key = _dividend_calendar_frame_and_cache_key(
        holdings, is_aggregate, profile_ids, today_d,
    )
    if cache_key is None:
        return []
    is_owner_view = (not is_aggregate) and list(profile_ids or []) == [1]
    cached = _app._cache_get(_app._DIVIDEND_CALENDAR_CACHE, cache_key)
    if cached is not None:
        return cached

    official_cache = {}

    def official_snapshot_for(ticker, description):
        key = ((ticker or "").strip().upper(), description or "")
        if key not in official_cache:
            try:
                official_cache[key] = _app._fetch_official_distribution_snapshot(key[0], key[1])
            except Exception:
                official_cache[key] = None
        return official_cache[key]

    # Pre-fetch yfinance pay dates for non-weekly tickers
    yf_pay_dates = _app._yf_div_pay_dates(df.loc[~df["freq"].isin(["52", "W"]), "ticker"].tolist())

    events = []

    conn = _app.get_connection()
    lag_pattern_map = _app._build_dividend_lag_patterns(conn)
    conn.close()

    for _, row in df.iterrows():
        ticker = str(row["ticker"] or "").strip().upper()
        description = str(row["description"]) if pd.notna(row["description"]) else ""
        freq = str(row["freq"]).strip() if pd.notna(row["freq"]) else ""
        amount = float(row["amount"]) if pd.notna(row["amount"]) and row["amount"] else None
        quantity = float(row["quantity"]) if pd.notna(row["quantity"]) and row["quantity"] else 0.0
        current_price = float(row["current_price"]) if pd.notna(row["current_price"]) and row["current_price"] else 0.0
        annual_income = (
            float(row["annual_income"])
            if pd.notna(row["annual_income"]) and row["annual_income"]
            else 0.0
        )
        payment_income = (
            float(row["payment_income"])
            if pd.notna(row.get("payment_income")) and row.get("payment_income")
            else 0.0
        )
        current_value = (
            float(row["current_value"])
            if pd.notna(row.get("current_value")) and row.get("current_value")
            else 0.0
        )
        ex_value = row["date"]
        pay_value = row.get("pay_date")
        official_pay_ts = None
        official_lag = None
        official_schedule = []

        # What the holdings screen recorded outranks the issuer feed, on exactly
        # the same terms the dashboard refresh applies. This screen re-derived
        # everything from the feed independently, so an edit could survive the
        # refresh and still be invisible here.
        freq_pinned = _calendar_frequency_pinned(row)
        amount_pinned = _app._manual_dividend_override_active(row.get("div_manual_until"))
        dates_pinned = _app._manual_dividend_override_active(
            row.get("div_dates_manual_until")
        )

        is_money_market = _app._is_money_market_holding(row)
        if is_money_market and not freq_pinned:
            freq = "M"

        official = official_snapshot_for(ticker, description)
        official_freq = str((official or {}).get("freq") or "").strip().upper()
        frequency_authoritative = bool(
            official_freq and not freq_pinned and official.get("frequency_authoritative")
        )
        # An annual payer's single payment is also its entire annual estimate.
        # A rounded holding rate can differ from the issuer even at the same cadence.
        use_issuer_income = frequency_authoritative and (
            official_freq == "A" or official_freq != freq.upper()
        )
        if official:
            if amount_pinned and not dates_pinned:
                amount_pinned = not _app._iqqi_has_new_declaration(ticker, official, ex_value)
            if official_freq and not freq_pinned:
                freq = official_freq
            try:
                official_div = official.get("div")
                if official_div is not None and float(official_div) > 0 and not amount_pinned:
                    amount = float(official_div)
            except Exception:
                pass
            if not dates_pinned:
                if official.get("ex_div_date"):
                    ex_value = official.get("ex_div_date")
                if official.get("div_pay_date"):
                    pay_value = official.get("div_pay_date")
                    official_pay_ts = _app._parse_timestamp_value(pay_value)
                if not amount_pinned:
                    official_schedule = official.get("future_schedule") or []
                lag_val = official.get("pay_lag_days")
                if lag_val is not None:
                    try:
                        official_lag = int(lag_val)
                    except (TypeError, ValueError):
                        official_lag = None

        dt_ts = _app._parse_timestamp_value(ex_value)
        if dt_ts is None:
            # No issuer ex-div. Invent a date only when the holdings screen
            # already named the rhythm (a pinned SA on GIF) or the security
            # never has an issuer calendar (money-market funds). An unpinned
            # monthly with a blank date stays off the grid.
            can_synthesize = is_money_market or freq_pinned
            synth_ex, synth_pay = (
                _frequency_calendar_dates(freq, today_d) if can_synthesize else (None, None)
            )
            if synth_ex is None:
                continue
            dt_ts = pd.Timestamp(synth_ex)
            if _app._parse_timestamp_value(pay_value) is None:
                pay_value = synth_pay.isoformat()
        dt = dt_ts.date()
        stored_pay_ts = _app._parse_timestamp_value(pay_value)

        # Project ex-div date forward to next upcoming occurrence
        # Owner (pid==1) non-weekly dates come from Excel import and are kept as-is
        # Weekly payers always project forward since the next ex-div is always ~1 week away
        threshold = today_d - timedelta(days=1)
        is_weekly = freq in ("52", "W")
        cycle_steps = 0
        # Pinned dates name one specific distribution, so hold that pair intact
        # rather than rolling it to the next cycle. Between ex-date and pay date
        # the ex-date is already behind us and would otherwise advance, leaving
        # the card showing next month's ex-date against this month's pay date.
        current_pay_hint = official_pay_ts or _app._parse_timestamp_value(
            yf_pay_dates.get(ticker) or stored_pay_ts
        )
        # Shares bought on or after an ex-date are not paid that distribution,
        # so an account that bought after this cycle's ex-date is owed nothing
        # from it however soon it pays. The calendar priced that payment off
        # today's share count and promised cash the account will never get.
        entitlement_lots = row.get("entitlement_lots")
        if not isinstance(entitlement_lots, list):
            entitlement_lots = None

        def not_entitled(ex_date):
            held = _app._entitled_quantity_at_ex_date(entitlement_lots, ex_date, today_d)
            return held is not None and quantity > 0 and held <= 1e-9

        skip_unentitled_cycle = bool(freq) and not dates_pinned and not_entitled(dt)
        has_unpaid_current_cycle = (
            not is_weekly
            and current_pay_hint is not None
            and current_pay_hint.date() >= today_d
            and not skip_unentitled_cycle
        )
        if (
            (
                (is_weekly or not is_owner_view)
                and not has_unpaid_current_cycle
                and dt < threshold
                and freq
                and not dates_pinned
            )
            or skip_unentitled_cycle
        ):
            while dt < threshold or (skip_unentitled_cycle and not_entitled(dt)):
                next_dt = _app._advance_dividend_cycle(pd.Timestamp(dt), freq, 1)
                if next_dt is None:
                    break
                dt = next_dt.date()
                cycle_steps += 1

        # Determine pay date
        pay_estimated = True

        if dates_pinned and stored_pay_ts is not None:
            # Typed on the holdings screen, so it is a looked-up fact rather than
            # a projection: skip the issuer feed, the Yahoo lookup and the lag
            # pattern, all of which would re-derive it back to a guess.
            pay_dt = stored_pay_ts
            pay_estimated = False
        elif official_pay_ts is not None and cycle_steps == 0:
            # Issuer-published pay dates supersede Yahoo calendar values.
            pay_dt = official_pay_ts
            pay_estimated = False
        elif official_lag is not None:
            # Project a future pay date using the issuer's real ex->pay lag.
            pay_dt = _app._next_business_day(pd.Timestamp(dt) + pd.Timedelta(days=official_lag))
        elif freq in ("52", "W"):
            # Weekly: pay 1 business day after ex-div
            pay_dt = _app._estimate_dividend_pay_timestamp(dt, freq)
        elif ticker in yf_pay_dates and (
            _app._date_from_value(yf_pay_dates[ticker]) or dt
        ) >= dt:
            # Confirmed pay date from Yahoo Finance. It names one distribution,
            # so it only belongs to an ex-date it can follow; a cycle rolled
            # past it needs its own projected date.
            pay_dt = yf_pay_dates[ticker]
            pay_estimated = False
        else:
            # Project from the confirmed pay date when there is one; the stored
            # value is often only ex-date plus a default lag.
            projected_pay = _app._estimate_dividend_pay_timestamp(
                dt, freq, yf_pay_dates.get(ticker) or stored_pay_ts, cycle_steps
            )
            pay_dt = projected_pay or _app._estimate_dividend_pay_from_pattern(
                dt,
                freq,
                pattern=lag_pattern_map.get(ticker),
                ticker=ticker,
                description=description,
            )
            if pay_dt is None:
                if not (is_money_market or freq_pinned):
                    continue
                _synth_ex, synth_pay = _frequency_calendar_dates(freq, today_d)
                if synth_pay is None:
                    continue
                pay_dt = synth_pay

        if is_money_market:
            amount, annual_income, payment_income = _money_market_fill_income(
                ticker, amount, quantity, current_price, current_value,
                annual_income, payment_income,
            )

        freq_payments = {
            "52": 52, "W": 52, "M": 12, "Q": 4, "SA": 2, "S": 2, "A": 1,
        }.get(str(freq or "").strip().upper(), 12)
        if (amount is None or amount <= 0) and quantity > 0:
            derived = _app._distribution_per_share_from_holding_actuals({
                "quantity": quantity,
                "current_month_income": payment_income,
                "ytd_divs": annual_income,
            })
            if derived:
                amount = derived
        if amount and quantity > 0:
            if use_issuer_income or payment_income <= 0:
                payment_income = amount * quantity
            if use_issuer_income or annual_income <= 0:
                annual_income = amount * quantity * freq_payments

        normalized_pay_ts = _app._parse_timestamp_value(pay_dt)
        if normalized_pay_ts is None:
            continue
        normalized_pay_date = normalized_pay_ts.date()

        amount_estimated = _calendar_amount_estimated(
            official, dt, amount, amount_pinned=amount_pinned,
        )
        if not amount_estimated and amount and quantity > 0:
            payment_income = amount * quantity

        base_event = {
            "ticker":        ticker,
            "description":   description,
            "date":          dt.isoformat(),
            "day":           str(dt.day),
            "month":         dt.strftime("%b"),
            "weekday":       dt.strftime("%a"),
            "amount":        round(amount, 4) if amount is not None else None,
            "quantity":      round(quantity, 6),
            "current_price": round(current_price, 4) if current_price > 0 else None,
            "annual_income": round(annual_income, 2) if annual_income > 0 else None,
            "payment_income": round(payment_income, 2) if payment_income > 0 else None,
            "current_value": round(current_value, 2) if current_value > 0 else None,
            "freq":          freq,
            "freq_label":    FREQ_LABEL.get(freq, freq.lower() if freq else ""),
            "frequency_authoritative": frequency_authoritative,
            "color":         FREQ_COLOR.get(freq, "#8899aa"),
            "pay_date":      normalized_pay_date.isoformat(),
            "pay_month":     normalized_pay_date.strftime("%b"),
            "pay_day":       str(normalized_pay_date.day),
            "pay_estimated": pay_estimated,
            "amount_estimated": amount_estimated,
        }
        declared_events = _calendar_events_from_official_schedule(
            official_schedule, base_event, today=today_d
        )
        for candidate in declared_events or [base_event]:
            candidate = _app._apply_ex_date_entitlement(
                candidate, entitlement_lots, today_d
            )
            if candidate is None:
                continue
            if cycle_steps and skip_unentitled_cycle:
                # A projection for this account alone; keep it out of the
                # shared holdings rows that other accounts also read.
                candidate = dict(candidate, entitlement_rolled=True)
            events.append(candidate)

    # Run every current event through the same transaction-history-aware date
    # resolver used by the Month view before any other screen consumes it.
    events = _app._apply_payment_history_to_calendar_events(holdings, events)

    # A distribution marked one-time on the Holdings screen is not projected
    # into another cycle; one the fund actually declares later still shows.
    from one_time_distributions import drop_projected_events, flagged as _one_time_flagged
    _flag_conn = _app.get_connection()
    try:
        events = drop_projected_events(events, _one_time_flagged(_flag_conn))
    finally:
        _flag_conn.close()

    # Calendar cards lead with the ex-dividend date, so keep the grid in that
    # chronological order rather than ordering by the (secondary) pay date.
    events.sort(key=lambda e: (e["date"], e["ticker"]))
    _app._cache_set(_app._DIVIDEND_CALENDAR_CACHE, cache_key, events)
    try:
        _app._persist_calendar_dividend_metadata(events)
    except Exception:
        pass
    return events


def _format_holding_date(value, output_format="%m/%d/%y"):
    ts = _app._parse_timestamp_value(value)
    if ts is None:
        return None
    return ts.strftime(output_format)


def _forward_calendar_income(holdings, events, today=None, recorded_outside=None, forecast_rows=None):
    """The Month calendar's payments over the next twelve months, by ticker.

    The Dashboard's Est. Monthly Income is this total / 12. A holding's
    trailing-year rate / 12 lags a payout that has just been cut (a monthly
    payment that halved still averaged within the level-shift tolerance of
    the year, so the card kept the old rate), and it ignores that weekly
    funds pay 52 times and quarterly ones in particular months.
    The calendar prices each payment off the latest declared distribution, on
    its own dates, for the shares entitled to it.

    Weekly funds use the day window that starts tomorrow and ends on the same
    date next year. Monthly, quarterly and other once-a-cycle funds use twelve
    payment months instead: a late-December date can fall on today and the
    same cycle a year later can fall a few days after the anniversary, which
    left a quarterly fund with three payments and a month-end fund with eleven
    or thirteen.

    ``current_month`` is the calendar's whole current month, the Dashboard's
    "<Month> Income": cash already recorded plus every payment still scheduled,
    including ones dated today or earlier that no import has reached yet.
    ``recorded_outside`` ({ticker: {pay_date: amount}}) is cash recorded this
    month for funds no longer held; it counts in the month as received.
    """
    today = today or datetime.date.today()
    try:
        end = today.replace(year=today.year + 1)
    except ValueError:  # 29 February
        end = today.replace(year=today.year + 1, day=28)

    def money(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    def rounded(amounts):
        return {ticker: round(amount, 2) for ticker, amount in sorted(amounts.items())}

    by_ticker = {}
    payment_count = 0
    month_income = {}
    month_recorded = {}
    month_payment_count = 0
    year, month = today.year, today.month
    projected = []
    while (year, month) <= (end.year, end.month):
        is_current_month = (year, month) == (today.year, today.month)
        for row in _project_dividend_payments_for_month(
            holdings, events, f"{year:04d}-{month:02d}"
        ):
            pay_date = _app._date_from_value(row.get("calendar_pay_date"))
            if pay_date is None:
                continue
            income = money(row.get("payment_income"))
            if income <= 0:
                continue
            ticker = str(row.get("ticker") or "").strip().upper()
            if is_current_month:
                month_income[ticker] = month_income.get(ticker, 0.0) + income
                recorded = min(income, max(0.0, money(row.get("recorded_income"))))
                if recorded > 0:
                    month_recorded[ticker] = month_recorded.get(ticker, 0.0) + recorded
                month_payment_count += 1
            if pay_date > today:
                projected.append((row, pay_date, income, ticker, year, month))
        month += 1
        if month > 12:
            year, month = year + 1, 1

    freq_by_ticker = {}
    for source in (holdings or [], events or []):
        for item in source:
            ticker = str(item.get("ticker") or "").strip().upper()
            freq = str(item.get("freq") or item.get("div_frequency") or "").strip().upper()
            if ticker and freq:
                freq_by_ticker[ticker] = freq

    current_index = today.year * 12 + today.month
    future_this_month = {
        ticker for _row, _pay_date, _income, ticker, year, month in projected
        if (year, month) == (today.year, today.month)
    }
    for row, pay_date, income, ticker, year, month in projected:
        freq = str(row.get("freq") or freq_by_ticker.get(ticker) or "").strip().upper()
        if freq in ("W", "52"):
            if pay_date > end:
                continue
        else:
            # Twelve cycle months: this month through eleven ahead when a
            # payment is still due, otherwise the next twelve months.
            start_index = current_index if ticker in future_this_month else current_index + 1
            pay_index = year * 12 + month
            if not start_index <= pay_index <= start_index + 11:
                continue
        if forecast_rows is not None and (year - today.year) * 12 + month - today.month <= 1:
            forecast_rows.append(row)
        by_ticker[ticker] = by_ticker.get(ticker, 0.0) + income
        payment_count += 1

    # A fund sold since it paid is off the calendar but its cash was received.
    # A ticker still held is the calendar's to count, recorded cash included.
    held = {str(h.get("ticker") or "").strip().upper() for h in holdings or []}
    for ticker, by_date in (recorded_outside or {}).items():
        ticker = str(ticker or "").strip().upper()
        if not ticker or ticker in held:
            continue
        for pay_iso, amount in (by_date or {}).items():
            pay_date = _app._date_from_value(pay_iso)
            cash = money(amount)
            if pay_date is None or cash <= 0 or (pay_date.year, pay_date.month) != (today.year, today.month):
                continue
            month_income[ticker] = month_income.get(ticker, 0.0) + cash
            month_recorded[ticker] = month_recorded.get(ticker, 0.0) + cash
            month_payment_count += 1

    total = sum(by_ticker.values())
    month_total = sum(month_income.values())
    month_recorded_total = sum(month_recorded.values())
    month_end = today.replace(day=calendar.monthrange(today.year, today.month)[1])
    return {
        "start_date": (today + datetime.timedelta(days=1)).isoformat(),
        "end_date": end.isoformat(),
        "annual_income": round(total, 2),
        "monthly_income": round(total / 12, 2),
        "payment_count": payment_count,
        "ticker_income": rounded(by_ticker),
        "current_month": {
            "month": today.strftime("%Y-%m"),
            "start_date": today.replace(day=1).isoformat(),
            "end_date": month_end.isoformat(),
            "income": round(month_total, 2),
            "recorded_income": round(month_recorded_total, 2),
            "scheduled_income": round(month_total - month_recorded_total, 2),
            "payment_count": month_payment_count,
            "ticker_income": rounded(month_income),
            "ticker_recorded_income": rounded(month_recorded),
        },
    }


def _with_planning_income(result, holdings):
    """Add the planning figures to a forward-income result.

    Planning income is what every income screen uses (Dashboard, Cash Flow,
    Income Concentration, Income Quality, What-If): the calendar's next twelve
    months for each fund it projects, from the fund's latest declared payout on
    its own pay dates. Backtested on the owner's funds over 2026 (three-month
    windows, January to November), it missed what was paid by 8.8% on average
    against 10.3% for the stored estimate, and was closer for 39 of 58 funds,
    80% of the income; the stored estimate was the less biased (-0.1% against
    +0.7%). It is also the figure the Dashboard shows. A held fund the
    calendar projects no payment for (no payout or dates on record) keeps its
    stored estimate rather than counting as paying nothing; ``estimated_tickers``
    lists those.
    """
    by_ticker = dict(result.get("ticker_income") or {})
    estimated = []
    stored = {}
    for holding in holdings or []:
        ticker = str(holding.get("ticker") or "").strip().upper()
        try:
            annual = float(holding.get("annual_income") or 0)
        except (TypeError, ValueError):
            annual = 0.0
        if ticker and annual > 0:
            stored[ticker] = stored.get(ticker, 0.0) + annual
    for ticker, annual in sorted(stored.items()):
        if ticker not in by_ticker:
            by_ticker[ticker] = round(annual, 2)
            estimated.append(ticker)
    result["planning_ticker_income"] = dict(sorted(by_ticker.items()))
    result["planning_annual_income"] = round(sum(by_ticker.values()), 2)
    result["estimated_tickers"] = estimated
    return result


def _forward_income_for_view(conn, is_aggregate, profile_ids, today=None, forecast_rows=None):
    """The forward-income result for a view, planning figures included."""
    return _forward_income_and_holdings(conn, is_aggregate, profile_ids, today, forecast_rows)[0]


def _forward_income_and_holdings(conn, is_aggregate, profile_ids, today=None, forecast_rows=None):
    """(forward-income result, the calendar holdings it was built from)."""
    holdings = _app._dividend_calendar_holdings_for_view(conn, is_aggregate, profile_ids)
    recorded_outside = _app._recorded_month_cash_outside_holdings(
        conn, is_aggregate, profile_ids, holdings
    )
    events = _app._build_cal_events(holdings, is_aggregate, profile_ids)
    result = _forward_calendar_income(
        holdings, events, today=today or datetime.date.today(),
        recorded_outside=recorded_outside, forecast_rows=forecast_rows,
    )
    return _with_planning_income(result, holdings), holdings


def planning_income_for_view(conn, is_aggregate, profile_ids):
    """{ticker: annual planning income} and the total for a view, or None if the
    calendar cannot be built (callers then keep the stored estimates)."""
    try:
        result = _forward_income_for_view(conn, is_aggregate, profile_ids)
    except Exception:
        _app.app.logger.warning("Calendar income unavailable; using stored estimates", exc_info=True)
        return None
    return {
        "by_ticker": result["planning_ticker_income"],
        "annual_income": result["planning_annual_income"],
        "estimated_tickers": result["estimated_tickers"],
    }


def apportion_planning_income(rows, planning, *, ticker_key="ticker", quantity_key="quantity",
                              income_key="estim_payment_per_year"):
    """Put each fund's planning income on its rows, split by shares held.

    The stored estimate moves to ``trailing_<income_key>``. A fund the planning
    figures don't cover has no positive stored estimate either, so its rows keep
    what they had (0 or unknown). Returns ``rows`` (changed in place).
    """
    if not planning:
        return rows
    by_ticker = planning["by_ticker"]
    totals = {}
    for row in rows:
        ticker = str(row.get(ticker_key) or "").strip().upper()
        totals[ticker] = totals.get(ticker, 0.0) + max(0.0, float(row.get(quantity_key) or 0))
    for row in rows:
        ticker = str(row.get(ticker_key) or "").strip().upper()
        shares = max(0.0, float(row.get(quantity_key) or 0))
        row["trailing_" + income_key] = row.get(income_key)
        if ticker in by_ticker:
            row[income_key] = (float(by_ticker[ticker]) * shares / totals[ticker]
                               if totals.get(ticker) else 0.0)
    return rows


@_route("/api/div-calendar/forward-income")
def div_calendar_forward_income():
    """Next twelve months of calendar income, the Dashboard's monthly estimate."""
    try:
        is_aggregate, profile_ids = _app.get_profile_filter()
        today = datetime.date.today()
        rows = []
        conn = _app.get_connection()
        try:
            ids = _app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
            # The holdings also give Forecast Accuracy its trailing-rate snapshot.
            result, holdings = _forward_income_and_holdings(
                conn, is_aggregate, profile_ids, today=today, forecast_rows=rows)
        finally:
            conn.close()
        # Reuse the exact Dashboard projection. A snapshot failure must not
        # take the Dashboard down. The Forecast Accuracy tab can retry it.
        try:
            conn = _app.get_connection()
            try:
                income_forecasts.capture(conn, ids, today, rows, holdings)
                conn.commit()
            finally:
                conn.close()
        except Exception:
            _app.app.logger.warning("Could not save income forecast", exc_info=True)
        return jsonify(result)
    except Exception as e:
        return jsonify(error=str(e)), 500


@_route("/api/portfolio-distributions/forecast-accuracy")
def forecast_accuracy():
    aggregate, profiles = _app.get_profile_filter()
    today = datetime.date.today()
    conn = _app.get_connection()
    try:
        ids = _app._cash_profile_ids_for_read(conn, aggregate, profiles)
        # Reliability reads the track record without freezing a new forecast.
        saved_only = request.args.get("saved_only") == "1"
        missing = [] if saved_only else income_forecasts.missing_months(conn, ids, today)
        trailing_missing = set() if saved_only else income_forecasts.missing_trailing(conn, ids, today)
        warning = None
        if missing or trailing_missing:
            try:
                holdings = _app._dividend_calendar_holdings_for_view(conn, aggregate, profiles)
                if holdings:
                    projections = []
                    if missing:
                        events = _app._build_cal_events(holdings, aggregate, profiles)
                        projections = [row for month in sorted(missing)
                                       for row in _project_dividend_payments_for_month(holdings, events, month)]
                    income_forecasts.capture(conn, ids, today, projections, holdings)
                    conn.commit()
            except Exception:
                conn.rollback()
                _app.app.logger.warning("Could not update income forecasts", exc_info=True)
                warning = "Could not save a new forecast. Saved months are still available. Try Refresh data."
        result = income_forecasts.report(conn, ids, today, _app._distribution_coverage_contains_window)
        return jsonify(**result, warning=warning)
    finally:
        conn.close()


@_route("/api/portfolio-distributions/income-gaps", methods=["GET", "POST"])
def income_record_gaps():
    """Months with missing dividend records: found ones and user-marked ranges."""
    aggregate, profiles = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        ids = _app._cash_profile_ids_for_read(conn, aggregate, profiles)
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            try:
                pid = int(body.get("profile_id"))
            except (TypeError, ValueError):
                pid = None
            start = str(body.get("start_month") or "")
            end = str(body.get("end_month") or start)
            note = str(body.get("note") or "").strip()[:200] or None
            if pid not in ids:
                return jsonify(error="Choose an account in this view."), 400
            if not (income_forecasts.valid_month(start) and income_forecasts.valid_month(end)) or end < start:
                return jsonify(error="Use a start and end month (YYYY-MM), start first."), 400
            conn.execute(
                "INSERT INTO income_record_gaps (profile_id, start_month, end_month, note) VALUES (?, ?, ?, ?)",
                (pid, start, end, note),
            )
            conn.commit()
        marks = ",".join("?" for _ in ids)
        names = dict(conn.execute(f"SELECT id, name FROM profiles WHERE id IN ({marks})", ids))
        marked = [
            {"id": gid, "profile_id": pid, "account": names.get(pid, str(pid)),
             "start_month": start, "end_month": end, "note": note}
            for gid, pid, start, end, note in conn.execute(
                f"""SELECT id, profile_id, start_month, end_month, note FROM income_record_gaps
                    WHERE profile_id IN ({marks}) ORDER BY start_month, profile_id""", ids)
        ]
        gaps = income_forecasts.income_gaps(conn, ids, datetime.date.today())
        detected = [dict(r, reason=income_forecasts.REASONS[r["reason"]])
                    for r in income_forecasts.gap_ranges(gaps, names) if r["reason"] != "marked"]
        accounts = [{"id": pid, "name": names.get(pid, str(pid))} for pid in ids]
        return jsonify(accounts=accounts, marked=marked, detected=detected)
    finally:
        conn.close()


@_route("/api/portfolio-distributions/income-gaps/<int:gap_id>", methods=["DELETE"])
def delete_income_record_gap(gap_id):
    aggregate, profiles = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        ids = _app._cash_profile_ids_for_read(conn, aggregate, profiles)
        marks = ",".join("?" for _ in ids)
        deleted = conn.execute(
            f"DELETE FROM income_record_gaps WHERE id = ? AND profile_id IN ({marks})", [gap_id, *ids]
        ).rowcount
        conn.commit()
        return (jsonify(ok=True), 200) if deleted else (jsonify(error="Not found in this view."), 404)
    finally:
        conn.close()


@_route("/api/div-calendar")
def div_calendar():
    """Return dividend calendar events as JSON."""
    from datetime import date
    try:
        requested_month = request.args.get("month", "").strip()
        if requested_month and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", requested_month):
            return jsonify(error="month must use YYYY-MM format"), 400
        is_aggregate, profile_ids = _app.get_profile_filter()
        conn = _app.get_connection()
        try:
            holdings = _app._dividend_calendar_holdings_for_view(conn, is_aggregate, profile_ids)
        finally:
            conn.close()
        events = _app._build_cal_events(holdings, is_aggregate, profile_ids)
        agenda_payments = _dividend_agenda_payments(
            holdings, events, today=date.today()
        )
        payments = (
            _project_dividend_payments_for_month(holdings, events, requested_month)
            if requested_month else []
        )
        conn = _app.get_connection()
        try:
            optimization_current_month = _app._dividend_optimization_current_month(
                conn,
                holdings,
                events,
                is_aggregate,
                profile_ids,
                today=date.today(),
            )
        finally:
            conn.close()
        return jsonify(
            events=events,
            agenda_payments=agenda_payments,
            holdings=holdings,
            payments=payments,
            payment_month=requested_month or None,
            optimization_current_month=optimization_current_month,
            today=date.today().isoformat(),
            scope={
                "type": "aggregate" if is_aggregate else "profile",
                "profile_ids": profile_ids,
            },
        )
    except Exception as e:
        return jsonify(error=str(e)), 500


def _candidate_schedule_rows(conn, view_ids):
    """Known pay schedules for tickers the current view's calendar does not show.

    Current holdings already reach Optimization as calendar events. Candidate
    metadata is limited to the selected account (or selected aggregate members)
    plus the global watchlist. Holdings in unrelated accounts must never appear
    as "Owned" or influence this account's schedule-fit research.
    """
    from datetime import date

    today = date.today()
    view = sorted({int(pid) for pid in (view_ids or [])})
    if not view:
        return []
    placeholders = ",".join("?" * len(view))

    in_view = {
        str(row["ticker"] or "").strip().upper()
        for row in conn.execute(
            f"""SELECT DISTINCT ticker FROM all_account_info
                WHERE profile_id IN ({placeholders})
                  AND COALESCE(quantity, 0) > 0""",
            view,
        ).fetchall()
    }

    # Largest position wins, the same way _security_level_metadata_by_ticker
    # resolves a ticker held at different frequencies in different accounts.
    holdings = {}
    for row in conn.execute(
        """SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, description, quantity,
                  current_price, div, div_frequency, ex_div_date, div_pay_date
           FROM all_account_info
           WHERE profile_id IN ({}) AND COALESCE(quantity, 0) > 0
           ORDER BY ticker, quantity DESC"""
        .format(placeholders),
        view,
    ).fetchall():
        holdings.setdefault(row["ticker"], row)

    schedules = {}
    for row in conn.execute(
        """SELECT UPPER(TRIM(ticker)) AS ticker, ex_div_date, pay_date, frequency
           FROM dividend_schedule_history
           WHERE profile_id IN ({})
           ORDER BY ticker, created_at DESC, id DESC"""
        .format(placeholders),
        view,
    ).fetchall():
        schedules.setdefault(row["ticker"], row)

    watchlist = {
        str(row["ticker"] or "").strip().upper()
        for row in conn.execute("SELECT ticker FROM watchlist_watching").fetchall()
    }
    watchlist.discard("")

    quotes = {
        str(row["ticker"] or "").strip().upper(): row
        for row in conn.execute(
            "SELECT ticker, name, price FROM general_scanner_cache"
        ).fetchall()
    }

    universe = (set(holdings) | set(schedules) | watchlist) - in_view - {""}

    rows = []
    for ticker in sorted(universe):
        holding = holdings.get(ticker)
        schedule = schedules.get(ticker)
        quote = quotes.get(ticker)

        freq = ""
        ex_value = pay_value = None
        if holding is not None:
            freq = str(holding["div_frequency"] or "").strip().upper()
            ex_value, pay_value = holding["ex_div_date"], holding["div_pay_date"]
        if schedule is not None:
            freq = freq or str(schedule["frequency"] or "").strip().upper()
            ex_value = ex_value or schedule["ex_div_date"]
            pay_value = pay_value or schedule["pay_date"]

        pay_ts = _app._parse_timestamp_value(pay_value)
        if pay_ts is None:
            pay_ts = _app._estimate_dividend_pay_timestamp(ex_value, freq)
        # Roll a stale schedule up to the next occurrence. The tab walks this
        # date forward itself but gives up after 80 cycles, which a ticker last
        # held two years ago would exhaust before reaching the current month.
        steps = 0
        while pay_ts is not None and pay_ts.date() < today and freq and steps < 160:
            advanced = _app._advance_dividend_cycle(pay_ts, freq, 1)
            if advanced is None or advanced <= pay_ts:
                break
            pay_ts = advanced
            steps += 1

        def num(value):
            try:
                value = float(value or 0)
            except (TypeError, ValueError):
                return 0.0
            return value if value > 0 else 0.0

        amount = num(holding["div"]) if holding is not None else 0.0
        price = num(holding["current_price"]) if holding is not None else 0.0
        if price <= 0 and quote is not None:
            price = num(quote["price"])
        description = ""
        if holding is not None:
            description = str(holding["description"] or "").strip()
        if not description and quote is not None:
            description = str(quote["name"] or "").strip()

        rows.append({
            "ticker": ticker,
            "description": description,
            "freq": freq,
            "amount": round(amount, 6) if amount > 0 else None,
            "current_price": round(price, 4) if price > 0 else None,
            "pay_date": pay_ts.date().isoformat() if pay_ts is not None else None,
            "owned": False,
            "owned_quantity": 0.0,
            "watchlist": ticker in watchlist,
            "has_schedule": bool(freq and pay_ts is not None),
        })
    return rows


@_route("/api/div-calendar/candidates")
def div_calendar_candidates():
    """Return schedule metadata for the Optimization tab's candidate universe."""
    try:
        is_aggregate, profile_ids = _app.get_profile_filter()
        conn = _app.get_connection()
        try:
            view_ids = _app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
            candidates = _candidate_schedule_rows(conn, view_ids)
        finally:
            conn.close()
        return jsonify(candidates=candidates)
    except Exception as e:
        return jsonify(error=str(e)), 500



def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py).

    The first app module registered is the one helpers are read from. A test
    run can import app.py twice under two names (``app`` and ``backend.app``);
    both get the routes, and the first one's helpers and patches apply.
    """
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)
