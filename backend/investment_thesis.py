"""Optional, per-decision limits. Missing evidence never passes a check."""
from datetime import date, timedelta
import json
import math
import re

from decision_journal import session, simulate
from distribution_analysis import analyze_distribution_market
from distribution_health import price_window_returns
from drip_ledger import Market
from guardrails import latest_cut


def encode(data):
    rules = data.get("thesis")
    if rules is None:
        return None
    if data["kind"] not in ("Purchase", "Replacement") or not isinstance(rules, dict):
        raise ValueError("Monitor a purchase or replacement.")
    limits = {"yield_min": 1000, "cut_max": 100, "coverage_min": 1000, "lag_max": 10000}
    if rules.keys() - {*limits, "benchmark", "erosion"}:
        raise ValueError("Unknown thesis condition.")
    clean = {}
    for key, upper in limits.items():
        if key in rules:
            value = rules[key]
            if type(value) not in (int, float) or not 0 <= value <= upper or not math.isfinite(value):
                raise ValueError(f"Enter a thesis limit between 0 and {upper}.")
            clean[key] = value
    if "lag_max" in clean:
        ticker = rules.get("benchmark")
        if not isinstance(ticker, str) or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,14}", ticker.strip().upper()):
            raise ValueError("Enter a benchmark ticker.")
        clean["benchmark"] = ticker.strip().upper()
        if clean["benchmark"] == data["chosen"].strip().upper():
            raise ValueError("Choose a different benchmark.")
    if rules.get("erosion") is True:
        clean["erosion"] = True
    if not clean:
        raise ValueError("Set at least one thesis condition or turn off monitoring.")
    return json.dumps(clean)


def _lag(payload, reference, start, today):
    if not all(p and p.get("distributions_complete") and p.get("corporate_actions_resolved")
               for p in (payload, reference)):
        return None
    a, b = Market(payload), Market(reference)
    end = max((d for d in set(a.days).intersection(b.days) if d <= today), default=None)
    if not end or end <= start or (today - end).days > 7:
        return None
    results = [simulate(m, 1000000, start, end, True, None) for m in (a, b)]
    if all(results):
        return (results[1]["value"] - results[0]["value"]) / 10000


def coverage_level(value, target):
    # Thresholds are inclusive, with the same precision as the displayed reading.
    value = round(value, 2)
    if value >= target:
        return "Healthy"
    if value >= round(target * .8, 2):
        return "Watch"
    if value >= round(target * .6, 2):
        return "Needs review"
    return "High concern"


def _coverage_checks(payload, today, target):
    analysis = analyze_distribution_market(payload, today)
    values = {}
    short = set()
    if analysis.get("price_date"):
        last = date.fromisoformat(analysis["price_date"])
        if 0 <= (today - last).days <= 7:
            market = Market(payload)
            prices = dict(zip(market.days, market.closes))
            for years in (1, 3):
                if (last - market.days[0]).days < round(365.25 * years):
                    short.add(years)
                    continue
                window = price_window_returns(prices, analysis.get("events"), last, years)
                if window and window["distribution_yield"] > 0:
                    values[years] = 100 * window["total_return"] / window["distribution_yield"]
    for years in (1, 3):
        if years == 3 and 1 not in values and years not in values:
            continue
        if years in short:
            yield dict(label=f"{years}Y payout coverage", years=years, status="Warning",
                       reading=f"Less than {years} year{'s' if years > 1 else ''} of history")
            continue
        value = values.get(years)
        yield dict(label=f"{years}Y payout coverage ≥ {target:g}%", years=years, target=target,
                   status=coverage_level(value, target) if value is not None else "Unavailable",
                   reading=f"{value:.2f}%" if value is not None else "Insufficient data")


COVERAGE_LEVELS = ("Healthy", "Watch", "Needs review", "High concern")


def _overall(checks):
    levels = {c["years"]: c["status"] for c in checks if "years" in c}
    statuses = {c["status"] for c in checks if "years" not in c}
    # The checks keep their raw readings; only the overall status leans on the
    # longer window. One weak year is routine for an option-income fund (SPYI:
    # 57% over one year, 110% over three), and flagging it put nearly every
    # covered-call thesis in the Action Center. A healthy 3-year record decides;
    # otherwise, and for a fund too young for a 3-year reading ("Warning"), the
    # 1-year reading counts one level lighter.
    three, one = levels.get(3), levels.get(1)
    if one in COVERAGE_LEVELS and (three in COVERAGE_LEVELS or three == "Warning"):
        if three == "Healthy":
            del levels[1]
        else:
            levels[1] = COVERAGE_LEVELS[max(0, COVERAGE_LEVELS.index(one) - 1)]
    statuses.update(levels.values())
    return next((s for s in ("Broken", "High concern", "Needs review", "Review", "Watch",
                             "Warning", "Unavailable", "Healthy") if s in statuses), "Met")


def evaluate(entry, position, today, history, finding):
    ticker, rules = entry["chosen"], entry["thesis"]
    checks = []
    report = dict(id=entry["id"], ticker=ticker, checks=checks, status="Not held")
    if not position:
        return report

    def check(key, label, value, unit="%"):
        target = rules[key]
        minimum = key.endswith("_min")
        label += f" {'≥' if minimum else '≤'} {target:g}{unit}"
        status, reading = "Unavailable", "Insufficient data"
        if value is not None:
            value = round(value, 8)
            passed = value >= target if minimum else value <= target
            status, reading = ("Met" if passed else "Broken"), f"{value:.2f}{unit}"
        checks.append(dict(label=label, status=status, reading=reading))

    if "yield_min" in rules:
        value, income = position
        check("yield_min", "Estimated annual yield", 100 * income / value
              if value and value > 0 and income is not None else None)
    if rules.get("erosion"):
        nav = finding(ticker) or {}
        status = {"neg": "Broken", "warn": "Review", "ok": "Met", "lag": "Met"}.get(nav.get("tone"), "Unavailable")
        checks.append(dict(label="No 1Y NAV erosion signal", status=status,
                           reading=nav.get("label") or "Insufficient data"))
    if rules.keys() & {"coverage_min", "cut_max", "lag_max"}:
        payload = history(ticker)
        if "cut_max" in rules:
            check("cut_max", "Latest regular payout cut", latest_cut(payload, today))
        if "coverage_min" in rules:
            checks.extend(_coverage_checks(payload, today, rules["coverage_min"]))
        if "lag_max" in rules:
            benchmark = rules["benchmark"]
            start = session(date.fromisoformat(entry["decided"]))
            check("lag_max", f"Return lag vs {benchmark}", _lag(payload, history(benchmark), start, today), " pp")
    report["status"] = _overall(checks)
    return report
