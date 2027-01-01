"""Ticker Lookup

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from html.parser import HTMLParser
import datetime
import math
import pandas as pd
import re
import urllib.request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Ticker Lookup (yfinance) ────────────────────────────────────────────────────

@_route("/api/lookup/<ticker>", methods=["GET"])
def lookup_ticker(ticker):
    """Fetch current price, dividend info, and description from Yahoo Finance."""
    import yfinance as yf
    from datetime import datetime as _dt

    ticker = ticker.strip().upper()
    if not ticker:
        return jsonify({"error": "Ticker is required."}), 400

    result = {
        "ticker": ticker,
        "description": ticker,
        "classification_type": "ETF",
        "current_price": 0,
        "div": 0,
        "div_frequency": "Q",
        "ex_div_date": None,
        "div_pay_date": None,
        "dividend_paid": 0,
        "ytd_divs": 0,
        "total_divs_received": 0,
        "paid_for_itself": 0,
    }

    def _positive_number(value):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 0.0
        return number if math.isfinite(number) and number > 0 else 0.0

    try:
        tk = _app._yf_ticker(ticker)
    except Exception as e:
        return jsonify({"error": f"Could not look up {ticker}: {str(e)}"}), 404

    # Yahoo's quote-summary endpoint is less reliable than its chart endpoint,
    # especially for newer ETFs. Treat .info as enrichment rather than making
    # it a prerequisite for a valid price/dividend lookup.
    try:
        info = tk.info or {}
    except Exception:
        info = {}

    # Detect ticker rename (e.g. TOPW → WPAY).
    actual_symbol = str(info.get("symbol") or "").upper()
    if actual_symbol and actual_symbol != ticker:
        tk = _app._yf_ticker(actual_symbol)
        try:
            info = tk.info or {}
        except Exception:
            info = {}
        result["renamed_to"] = actual_symbol

    result["description"] = str(info.get("longName") or info.get("shortName") or ticker)[:200]
    result["classification_type"] = str(info.get("quoteType") or "ETF")[:20]
    result["current_price"] = _positive_number(
        info.get("regularMarketPrice")
        or info.get("currentPrice")
        or info.get("navPrice")
        or info.get("previousClose")
    )

    # Cache recent chart history within this request because it can supply both
    # the current price and dividend events when quote-summary is unavailable.
    recent_history = None
    history_loaded = False

    def _load_recent_history():
        nonlocal recent_history, history_loaded
        if not history_loaded:
            history_loaded = True
            try:
                recent_history = tk.history(period="1y", auto_adjust=False, actions=True)
            except Exception:
                recent_history = pd.DataFrame()
        return recent_history

    if result["current_price"] <= 0:
        try:
            fast_info = tk.fast_info
            result["current_price"] = _positive_number(
                getattr(fast_info, "last_price", None)
                or (fast_info.get("last_price") if hasattr(fast_info, "get") else None)
                or getattr(fast_info, "previous_close", None)
                or (fast_info.get("previous_close") if hasattr(fast_info, "get") else None)
            )
        except Exception:
            pass

    if result["current_price"] <= 0:
        frame = _load_recent_history()
        try:
            closes = pd.to_numeric(frame["Close"], errors="coerce").dropna()
            if not closes.empty:
                result["current_price"] = _positive_number(closes.iloc[-1])
        except Exception:
            pass

    # Infer frequency and the latest per-share distribution from history.
    freq_code = "Q"
    try:
        hist = tk.dividends
    except Exception:
        hist = pd.Series(dtype=float)
    if hist is None or hist.empty:
        frame = _load_recent_history()
        try:
            hist = frame["Dividends"]
        except Exception:
            hist = pd.Series(dtype=float)

    try:
        if hist is not None and len(hist) > 0:
            if hist.index.tz is not None:
                one_year_ago = pd.Timestamp.now(tz=hist.index.tz) - pd.Timedelta(days=365)
            else:
                one_year_ago = pd.Timestamp.now() - pd.Timedelta(days=365)
            recent = pd.to_numeric(hist[hist.index >= one_year_ago], errors="coerce").dropna()
            positive = recent[recent > 0]
            n = len(positive)
            if n >= 45:
                freq_code = "W"
            elif n >= 10:
                freq_code = "M"
            elif n >= 3:
                freq_code = "Q"
            elif n >= 2:
                freq_code = "SA"
            elif n >= 1:
                freq_code = "A"

            if not positive.empty:
                result["div"] = round(float(positive.iloc[-1]), 6)
                result["ex_div_date"] = positive.index[-1].strftime("%m/%d/%y")
    except Exception:
        pass

    if result["div"] <= 0:
        annual_rate = _positive_number(info.get("dividendRate"))
        if annual_rate:
            result["div"] = round(annual_rate, 6)
    # Yahoo publishes the next announced ex-date in quote metadata while its
    # dividend series contains only completed ex-dates. Prefer that later date
    # even when history is present; otherwise OTF and similar securities stay
    # pinned to the last distribution that already paid.
    ex_ts = info.get("exDividendDate")
    if ex_ts:
        try:
            yahoo_ex = pd.Timestamp(ex_ts, unit="s", tz="UTC") if isinstance(
                ex_ts, (int, float)
            ) else pd.Timestamp(ex_ts)
            current_ex = _app._parse_timestamp_value(result.get("ex_div_date"))
            yahoo_ex = _app._parse_timestamp_value(yahoo_ex)
            if yahoo_ex is not None and (
                current_ex is None or yahoo_ex.normalize() > current_ex.normalize()
            ):
                result["ex_div_date"] = yahoo_ex.strftime("%m/%d/%y")
        except Exception:
            pass

    result["div_frequency"] = freq_code

    # XFUNDS also publishes price/profile facts that are not part of the shared
    # distribution-parser registry. Keep that enrichment here; distribution
    # data for every supported issuer is overlaid together below.
    if _app._is_xfunds_fund(ticker, result.get("description")):
        official_profile = None
        try:
            official_profile = _app._fetch_xfunds_etf_profile(ticker)
        except Exception:
            official_profile = None
        if official_profile:
            result["description"] = str(
                official_profile.get("name")
                or official_profile.get("description")
                or result["description"]
            )[:200]
            result["classification_type"] = "ETF"
            official_price = _positive_number(official_profile.get("price"))
            if official_price:
                result["current_price"] = official_price
            result["data_source"] = official_profile.get("data_source") or "XFUNDS"
            result["source_url"] = official_profile.get("source_url")

    # If Yahoo is unavailable, an existing portfolio quote is still sufficient
    # to add the ticker to a DRIP comparison.
    if result["current_price"] <= 0:
        conn = None
        try:
            conn = _app.get_connection()
            local = conn.execute(
                """SELECT description, classification_type, current_price, div,
                          div_frequency, ex_div_date, div_pay_date
                   FROM all_account_info
                   WHERE ticker = ? AND IFNULL(current_price, 0) > 0
                   ORDER BY profile_id
                   LIMIT 1""",
                (ticker,),
            ).fetchone()
            if local:
                result["description"] = local["description"] or result["description"]
                result["classification_type"] = local["classification_type"] or result["classification_type"]
                result["current_price"] = _positive_number(local["current_price"])
                result["div"] = _positive_number(local["div"]) or result["div"]
                result["div_frequency"] = local["div_frequency"] or result["div_frequency"]
                result["ex_div_date"] = local["ex_div_date"] or result["ex_div_date"]
                result["div_pay_date"] = local["div_pay_date"] or result["div_pay_date"]
        except Exception:
            pass
        finally:
            if conn is not None:
                conn.close()

    if result["current_price"] <= 0:
        return jsonify({"error": f"Could not find market data for {ticker}."}), 404

    # Dividend pay date — try yfinance calendar, else estimate from ex-div.
    try:
        cal = tk.calendar
        if cal is not None:
            pay_date = None
            if isinstance(cal, dict):
                pay_date = cal.get("Dividend Date") or cal.get("Payment Date")
            elif hasattr(cal, "loc"):
                for key in ["Dividend Date", "Payment Date"]:
                    if key in cal.index:
                        pay_date = cal.loc[key].iloc[0] if hasattr(cal.loc[key], "iloc") else cal.loc[key]
                        break
            if pay_date is not None:
                if hasattr(pay_date, "strftime"):
                    result["div_pay_date"] = pay_date.strftime("%m/%d/%y")
                elif isinstance(pay_date, (int, float)):
                    result["div_pay_date"] = _dt.fromtimestamp(
                        pay_date,
                        tz=__import__("datetime").timezone.utc,
                    ).strftime("%m/%d/%y")
    except Exception:
        pass

    if not result["div_pay_date"] and result["ex_div_date"]:
        result["div_pay_date"] = _app._format_mdy_date(
            _app._estimate_dividend_pay_from_pattern(
                result["ex_div_date"],
                result["div_frequency"],
                ticker=ticker,
                description=result.get("description"),
            )
        )

    # New ETFs are capability-probed at lookup time. A parser must either be
    # selected by issuer metadata or prove that its official page identifies
    # this ticker and contains usable distribution facts. Missing/changed pages
    # leave the Yahoo values above untouched.
    official_ticker = str(result.get("renamed_to") or ticker).upper()
    official_identity = " ".join(str(value or "") for value in (
        result.get("description"),
        (info or {}).get("fundFamily"),
        (info or {}).get("category"),
    ))
    official_snapshot = None
    try:
        official_snapshot = _app._fetch_official_distribution_snapshot(
            official_ticker,
            official_identity,
            discover=str(result.get("classification_type") or "").upper() == "ETF",
        )
    except Exception:
        official_snapshot = None
    if official_snapshot:
        official_amount = _positive_number(official_snapshot.get("div"))
        if official_snapshot.get("has_dividend") and official_amount:
            result["div"] = round(official_amount, 6)
        if official_snapshot.get("freq"):
            result["div_frequency"] = official_snapshot["freq"]
        if official_snapshot.get("ex_div_date"):
            result["ex_div_date"] = official_snapshot["ex_div_date"]
        if official_snapshot.get("div_pay_date"):
            result["div_pay_date"] = official_snapshot["div_pay_date"]
        if official_snapshot.get("future_schedule"):
            result["future_distribution_schedule"] = official_snapshot["future_schedule"]
        result["dividend_source"] = official_snapshot.get("source") or "Fund Site"
        if official_snapshot.get("source_url"):
            result["distribution_source_url"] = official_snapshot["source_url"]
    elif result["div"] > 0:
        result["dividend_source"] = "Yahoo Finance"

    frequency_multiplier = {
        "W": 52,
        "BW": 26,
        "M": 12,
        "Q": 4,
        "SA": 2,
        "A": 1,
    }.get(result["div_frequency"], 0)
    classified_ticker = str(result.get("renamed_to") or ticker).upper()
    scenario_type = _app._classify_cash_flow_holding({
        "ticker": classified_ticker,
        "description": result["description"],
        "classification_type": result["classification_type"],
        "annual_income": result["div"] * frequency_multiplier,
        "value": result["current_price"],
    })
    result["scenario_type"] = scenario_type
    result["scenario_label"] = _app.HOLDING_SCENARIO_PROFILES.get(
        scenario_type,
        _app.HOLDING_SCENARIO_PROFILES["other"],
    ).get("label", "Other / unclassified")

    return jsonify(result)


_DIV_CALC_FREQ_MAP = {
    "W": ("Weekly", 52),
    "M": ("Monthly", 12),
    "Q": ("Quarterly", 4),
    "SA": ("Semi-Annually", 2),
    "A": ("Annually", 1),
}


# How many recent payments describe what a weekly/monthly fund pays *now*.
# Roughly a month either way: long enough that one unusually high or low
# distribution cannot swing the estimate, short enough to follow a fund that
# has repriced its payout.
_CURRENT_DISTRIBUTION_WINDOW = {"W": 4, "M": 3}

# How far the current rate has to sit from the trailing year before that year
# is treated as history rather than a forward estimate.
_CURRENT_DISTRIBUTION_LEVEL_SHIFT = 0.15


def _current_distribution_run_rate(pos, freq_code, per_year, current_div=None):
    """Annualize what a variable fund is paying now, not over the past year.

    Averages the most recent payments so a single outlier cannot move the
    estimate, and folds in a freshly declared amount that has not reached the
    payment history yet — that declaration postdates every payment in the
    series and is the fund's own statement of its current rate.
    """
    window = _CURRENT_DISTRIBUTION_WINDOW.get(freq_code)
    if not window:
        return 0.0
    recent = [float(v) for v in pos.tail(window).tolist()]
    try:
        declared = float(current_div or 0)
    except (TypeError, ValueError):
        declared = 0.0
    if declared > 0 and (not recent or abs(declared - recent[-1]) > 1e-9):
        recent = (recent + [declared])[-window:]
    if len(recent) < window:
        return 0.0
    return (sum(recent) / len(recent)) * per_year


def _drop_special_distributions(pos):
    """A chronological per-share series without its one-off specials."""
    from special_distributions import special_flags

    if pos is None or pos.empty:
        return pos
    flags = special_flags(pos.tolist())
    if not any(flags):
        return pos
    return pos[[not flag for flag in flags]]


def _div_calc_yield_option(key, label, value, source, note=None, annual_dividend=None):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    option = {
        "key": key,
        "label": label,
        "yield_pct": round(value, 8),
        "source": source,
        "note": note or "",
    }
    if annual_dividend is not None:
        try:
            option["annual_dividend"] = round(float(annual_dividend), 4)
        except (TypeError, ValueError):
            pass
    return option


def _div_calc_yield_options(ticker, name, info, divs, freq_code, price, annual_div, ttm_div, yield_source):
    options = []
    seen = set()

    def add(option):
        if not option or option["key"] in seen:
            return
        seen.add(option["key"])
        options.append(option)

    _, per_year = _DIV_CALC_FREQ_MAP.get(freq_code, ("Quarterly", 4))
    pos = _app._div_calc_positive_dividends(divs)

    if price > 0 and not pos.empty:
        latest_div = float(pos.iloc[-1])
        run_rate_div = latest_div * per_year
        add(_div_calc_yield_option(
            "current_run_rate",
            "Current run-rate",
            (run_rate_div / price) * 100.0,
            "Latest distribution",
            f"Latest distribution x {per_year} / price",
            run_rate_div,
        ))

    if price > 0 and ttm_div > 0:
        add(_div_calc_yield_option(
            "ttm_paid",
            "TTM paid",
            (ttm_div / price) * 100.0,
            "Yahoo dividend history",
            "Last 12 months paid / price",
            ttm_div,
        ))

    description = name or (info.get("longName") or info.get("shortName") or ticker)
    official = None
    try:
        official = _app._fetch_official_distribution_snapshot(ticker, description)
    except Exception:
        official = None
    if official and price > 0:
        official_source = official.get("source") or "Fund site"
        official_history = official.get("history")
        official_freq = official.get("freq") or freq_code
        _, official_per_year = _DIV_CALC_FREQ_MAP.get(official_freq, _DIV_CALC_FREQ_MAP.get(freq_code, ("Quarterly", 4)))
        if official_history is not None and not official_history.empty:
            official_pos = _app._div_calc_positive_dividends(official_history)
            if not official_pos.empty:
                latest_official = float(official_pos.iloc[-1])
                official_run_rate = latest_official * official_per_year
                add(_div_calc_yield_option(
                    "provider_run_rate",
                    "Provider run-rate",
                    (official_run_rate / price) * 100.0,
                    official_source,
                    f"Latest provider distribution x {official_per_year} / price",
                    official_run_rate,
                ))
        provider_rate = official.get("distribution_rate_pct")
        add(_div_calc_yield_option(
            "provider_rate",
            "Provider rate",
            provider_rate,
            official_source,
            "Published provider distribution rate",
        ))

    info_yield = info.get("dividendYield") or info.get("trailingAnnualDividendYield")
    if info_yield:
        try:
            iy = float(info_yield)
            quote_yield = iy * (100.0 if iy <= 1 else 1.0)
            add(_div_calc_yield_option(
                "yahoo_quote",
                "Yahoo quote",
                quote_yield,
                "Yahoo quote summary",
                "Quote yield as reported by Yahoo",
            ))
        except (TypeError, ValueError):
            pass

    if not options and price > 0 and annual_div > 0:
        add(_div_calc_yield_option(
            yield_source or "estimated",
            "Estimated",
            (annual_div / price) * 100.0,
            "Dividend history",
            "Estimated annual dividend / price",
            annual_div,
        ))

    return options


def _div_calc_recommended_yield_basis(ticker, name, options, fallback_source):
    by_key = {o.get("key"): o for o in options}
    keys = set(by_key)
    is_supported_income_family = _app._match_fund_family(ticker, name or "") is not None
    high_yield = any((o.get("yield_pct") or 0) >= 20 for o in options)

    def yld(key):
        o = by_key.get(key)
        return (o.get("yield_pct") or 0) if o else 0

    # A provider run-rate that is wildly below the fund's actual run-rate /
    # trailing payouts is almost always stale provider data (e.g. FEPI once
    # reported ~5.8% while its current run-rate and TTM paid were both ~25%).
    # Don't let such a figure win the recommendation.
    def provider_is_reliable(key):
        prov = yld(key)
        if prov <= 0:
            return False
        reference = max(yld("current_run_rate"), yld("ttm_paid"))
        if reference <= 0:
            return True
        return prov >= 0.6 * reference

    if is_supported_income_family or high_yield:
        for key in ("provider_run_rate", "provider_rate", "current_run_rate", "ttm_paid", "yahoo_quote"):
            if key not in keys:
                continue
            if key in ("provider_run_rate", "provider_rate") and not provider_is_reliable(key):
                continue
            return key

    for key in (fallback_source, "ttm_paid", "current_run_rate", "yahoo_quote", "provider_run_rate", "provider_rate"):
        if key in keys:
            return key

    return options[0]["key"] if options else fallback_source


@_route("/api/dividend-calc/lookup/<ticker>", methods=["GET"])
def dividend_calc_lookup(ticker):
    """Return calculator-friendly facts for a ticker: name, price, yield, freq, growth."""
    import yfinance as yf

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return jsonify({"error": "ticker is required"}), 400
    try:
        tk = _app._yf_ticker(ticker)
        info = tk.info or {}
        actual = (info.get("symbol") or "").upper()
        if actual and actual != ticker:
            tk = _app._yf_ticker(actual)
            info = tk.info or {}
            ticker = actual
        try:
            divs = tk.dividends
        except Exception:
            divs = pd.Series(dtype=float)

        price = info.get("regularMarketPrice") or info.get("currentPrice") or info.get("navPrice") or 0
        try:
            price = float(price) if price else 0.0
        except (TypeError, ValueError):
            price = 0.0

        freq_code = _app._div_calc_infer_frequency(divs)
        freq_label, _per_year = _DIV_CALC_FREQ_MAP.get(freq_code, ("Quarterly", 4))

        annual_div, ttm_div, yield_source = _app._div_calc_annual_dividend(divs, freq_code)

        yield_pct = round((annual_div / price) * 100.0, 4) if price > 0 and annual_div > 0 else 0.0
        if yield_pct == 0.0:
            info_yield = info.get("dividendYield") or info.get("trailingAnnualDividendYield")
            if info_yield:
                try:
                    iy = float(info_yield)
                    yield_pct = round(iy * (100.0 if iy <= 1 else 1.0), 8)
                    yield_source = "quote_yield"
                except (TypeError, ValueError):
                    pass

        name = (info.get("longName") or info.get("shortName") or ticker)
        quote_type = (info.get("quoteType") or "").upper() or "ETF"
        growth_pct = _app._div_calc_growth_pct(divs, freq_code)
        yield_options = _div_calc_yield_options(ticker, name, info, divs, freq_code, price, annual_div, ttm_div, yield_source)
        recommended_yield_basis = _div_calc_recommended_yield_basis(ticker, name, yield_options, yield_source)
        selected_yield = next((o for o in yield_options if o.get("key") == recommended_yield_basis), None)
        if selected_yield:
            yield_pct = selected_yield["yield_pct"]
            annual_div = selected_yield.get("annual_dividend", annual_div)
            yield_source = selected_yield.get("key") or yield_source

        recommended_roc_pct = 0.0
        if (_app._match_fund_family(ticker, name or "") is not None or yield_pct >= 20) and yield_pct >= 20:
            recommended_roc_pct = 75.0 if yield_pct < 50 else 100.0

        return jsonify({
            "ticker": ticker,
            "name": name,
            "kind": "ETF" if quote_type == "ETF" else "Stock",
            "currency": info.get("currency"),
            "price": round(price, 4),
            "annual_dividend": round(annual_div, 4),
            "ttm_dividend": round(ttm_div, 4),
            "yield_pct": yield_pct,
            "yield_source": yield_source,
            "yield_options": yield_options,
            "recommended_yield_basis": recommended_yield_basis,
            "recommended_roc_pct": recommended_roc_pct,
            "growth_pct": growth_pct,
            "frequency_code": freq_code,
            "frequency_label": freq_label,
        })
    except Exception as e:
        return jsonify({"error": f"Could not look up {ticker}: {e}"}), 404


def _infer_dividend_frequency_from_count(count):
    """Infer dividend frequency code from the number of positive payments in ~1 year."""
    if count >= 45:
        return "W"
    if count >= 10:
        return "M"
    if count >= 3:
        return "Q"
    if count >= 2:
        return "SA"
    if count >= 1:
        return "A"
    return None


def _dividend_history_payment_count(history):
    if history is None:
        return None
    try:
        return len(pd.DatetimeIndex(history.index).drop_duplicates())
    except Exception:
        try:
            return len(history)
        except Exception:
            return None


def _fetch_yahoo_dividend_history_for_tickers(tickers):
    """Return ticker -> per-share dividend Series for the last year."""
    import yfinance as yf

    tickers = sorted({(t or "").strip().upper() for t in tickers if t})
    if not tickers:
        return {}

    histories = {}
    try:
        raw = _app._chunked_yf_download(
            " ".join(tickers),
            period="1y",
            progress=False,
            auto_adjust=False,
            actions=True,
        )
    except Exception:
        raw = pd.DataFrame()

    if not raw.empty:
        try:
            if isinstance(raw.columns, pd.MultiIndex):
                if "Dividends" in raw.columns.get_level_values(0):
                    divs = raw["Dividends"]
                    for ticker in tickers:
                        if ticker in divs.columns:
                            series = divs[ticker][divs[ticker] > 0].dropna()
                            if not series.empty:
                                histories[ticker] = _app._ensure_naive_datetime_index(series)
            elif "Dividends" in raw.columns and len(tickers) == 1:
                series = raw["Dividends"][raw["Dividends"] > 0].dropna()
                if not series.empty:
                    histories[tickers[0]] = _app._ensure_naive_datetime_index(series)
        except Exception:
            pass

    missing = [ticker for ticker in tickers if ticker not in histories]
    for ticker in missing:
        try:
            series = _app._yf_ticker(ticker).dividends
            if series is not None and len(series) > 0:
                cutoff = pd.Timestamp.now(tz=getattr(series.index, "tz", None)) - pd.Timedelta(days=365)
                recent = series[series.index >= cutoff]
                recent = recent[recent > 0].dropna()
                if not recent.empty:
                    histories[ticker] = _app._ensure_naive_datetime_index(recent)
        except Exception:
            pass

    return histories


def _build_repair_metrics_from_series(
    series,
    holding,
    source,
    today,
    jan1,
    first_of_month,
    trailing_start,
):
    quantity = float(holding["quantity"] or 0)
    purchase_value = float(holding["purchase_value"] or 0)
    current_value = float(holding["current_value"] or 0)
    existing_total = float(holding["total_divs_received"] or 0)
    purchase_ts = _app._parse_timestamp_value(holding["purchase_date"])

    series = series.sort_index()
    if purchase_ts is not None:
        series = series[series.index >= purchase_ts]
    series = series[series.index <= today]

    if series.empty:
        return None

    ytd_divs = float(series[(series.index >= jan1) & (series.index <= today)].sum())
    current_month = float(series[(series.index >= first_of_month) & (series.index <= today)].sum())
    positive = series[series > 0]
    trailing_positive = positive[(positive.index >= trailing_start) & (positive.index <= today)]
    latest_payment = float(positive.iloc[-1]) if not positive.empty else 0.0

    if source not in {"yahoo", "snapshot"}:
        total_divs = float(series.sum())
        latest_per_share = (latest_payment / quantity) if latest_payment > 0 and quantity > 0 else None
    else:
        # Yahoo history is only a market fallback; preserve imported/manual
        # lifetime totals unless the position was purchased inside the history.
        total_from_history = float(series.sum())
        total_divs = total_from_history if purchase_ts is not None and purchase_ts >= series.index.min() else max(existing_total, ytd_divs)
        latest_per_share = latest_payment / quantity if latest_payment > 0 and quantity > 0 else None

    inferred_freq = None
    annual_estimate = 0.0
    if not trailing_positive.empty:
        inferred_freq = _app._infer_dividend_frequency_from_history(trailing_positive)
        freq_mult = {"W": 52, "52": 52, "M": 12, "Q": 4, "SA": 2, "A": 1}
        mult = freq_mult.get(inferred_freq, 0)
        trailing_count = len(pd.DatetimeIndex(trailing_positive.index).unique())
        trailing_sum = float(trailing_positive.sum())
        if mult and trailing_count < (mult * 0.75):
            annual_estimate = latest_payment * mult
        else:
            annual_estimate = trailing_sum

    monthly_estimate = annual_estimate / 12.0 if annual_estimate > 0 else 0.0
    paid_for_itself = (total_divs / purchase_value) if purchase_value > 0 else 0.0
    yoc = (annual_estimate / purchase_value) if annual_estimate > 0 and purchase_value > 0 else 0.0
    cur_yield = (annual_estimate / current_value) if annual_estimate > 0 and current_value > 0 else 0.0

    return {
        "source": source,
        "total_divs_received": round(total_divs, 2),
        "ytd_divs": round(ytd_divs, 2),
        "current_month_income": round(current_month, 2),
        "paid_for_itself": round(paid_for_itself, 6),
        "dividend_paid": round(latest_payment, 6) if latest_payment > 0 else None,
        "div": round(latest_per_share, 6) if latest_per_share is not None else None,
        "estim_payment_per_year": round(annual_estimate, 2) if annual_estimate > 0 else None,
        "approx_monthly_income": round(monthly_estimate, 2) if monthly_estimate > 0 else None,
        "annual_yield_on_cost": round(yoc, 8) if annual_estimate > 0 else None,
        "current_annual_yield": round(cur_yield, 8) if annual_estimate > 0 else None,
        "div_frequency": inferred_freq,
    }


def _apply_dividend_repair_metrics(
    conn,
    profile_id,
    ticker,
    metrics,
    existing_freq=None,
    div_override_active=False,
):
    sets = [
        "total_divs_received = ?",
        "ytd_divs = ?",
        "current_month_income = ?",
        "paid_for_itself = ?",
        "dividend_actuals_source = ?",
    ]
    vals = [
        metrics["total_divs_received"],
        metrics["ytd_divs"],
        metrics["current_month_income"],
        metrics["paid_for_itself"],
        metrics["source"],
    ]

    optional_fields = [
        "dividend_paid",
        "div",
        "estim_payment_per_year",
        "approx_monthly_income",
        "annual_yield_on_cost",
        "current_annual_yield",
    ]
    if div_override_active:
        # Actuals above are history and always land; these are the forward rate,
        # which a hand-typed Div/Share owns until its override expires.
        optional_fields = []
    for field in optional_fields:
        if metrics.get(field) is not None:
            sets.append(f"{field} = ?")
            vals.append(metrics[field])

    if metrics.get("div_frequency") and not existing_freq:
        sets.append("div_frequency = ?")
        vals.append(metrics["div_frequency"])

    vals.extend([ticker, profile_id])
    conn.execute(
        f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
        vals,
    )


def _build_repair_metadata_from_snapshot(holding, snapshot):
    """Build current dividend metadata from an official issuer snapshot."""
    annual_per_share = _app._annual_dividend_per_share_from_snapshot(
        snapshot,
        holding["div_frequency"],
    )
    if annual_per_share <= 0:
        return None

    div = float(snapshot.get("div") or 0)
    # A paid one-off special is no longer the next payment (see the refresh).
    div = float(_app._distribution_amount_after_special(snapshot, div, datetime.date.today()) or div)
    quantity = float(holding["quantity"] or 0)
    purchase_value = float(holding["purchase_value"] or 0)
    current_value = float(holding["current_value"] or 0)
    freq = (snapshot.get("freq") or holding["div_frequency"] or "Q").upper()
    annual_cash = annual_per_share * quantity
    dividend_paid = div * quantity

    return {
        "div": round(div, 6),
        "dividend_paid": round(dividend_paid, 6),
        "ex_div_date": snapshot.get("ex_div_date"),
        "div_pay_date": snapshot.get("div_pay_date"),
        "div_frequency": freq,
        "estim_payment_per_year": round(annual_cash, 2) if annual_cash > 0 else 0,
        "approx_monthly_income": round(annual_cash / 12.0, 2) if annual_cash > 0 else 0,
        "annual_yield_on_cost": round(annual_cash / purchase_value, 8) if annual_cash > 0 and purchase_value > 0 else 0,
        "current_annual_yield": round(annual_cash / current_value, 8) if annual_cash > 0 and current_value > 0 else 0,
    }


def _holding_frequency_locked(holding):
    """True when this holding's cadence was pinned by hand on the holdings screen."""
    if holding is None:
        return False
    try:
        keys = holding.keys()
    except AttributeError:
        return False
    return "div_frequency_locked" in keys and bool(holding["div_frequency_locked"])


# How long a hand-typed Div/Share outranks the market. A manual amount corrects
# the distribution being paid now, so it expires once the fund declares the next
# one — Yahoo is right again from that point. Without an expiry an override
# nobody remembers setting would freeze a holding's income forever.
MANUAL_DIVIDEND_OVERRIDE_GRACE_DAYS = 3
MANUAL_DIVIDEND_OVERRIDE_FALLBACK_DAYS = 45
MANUAL_DIVIDEND_CHANGE_TOLERANCE = 1e-6


def _apply_dividend_repair_metadata(conn, profile_id, ticker, holding, metadata):
    if not metadata:
        return False

    old_exdiv = holding["ex_div_date"]
    old_pay_date = holding["div_pay_date"]
    old_freq = holding["div_frequency"]
    new_exdiv = metadata.get("ex_div_date")
    new_pay_date = metadata.get("div_pay_date")
    new_freq = metadata.get("div_frequency")
    if _app._holding_dividend_dates_override_active(holding):
        # A hand-typed schedule outranks the repair while the pay date it names
        # is still ahead of us, same rule the refresh follows. Dropping the
        # values here rather than at the write below also keeps the archiving
        # above from recording a schedule change that never happens.
        new_exdiv = None
        new_pay_date = None
    effective_exdiv = new_exdiv or old_exdiv
    effective_pay_date = new_pay_date or old_pay_date
    effective_freq = new_freq or old_freq

    if old_exdiv and old_pay_date and (
        old_exdiv != effective_exdiv
        or old_pay_date != effective_pay_date
        or (old_freq or "") != (effective_freq or "")
    ):
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO dividend_schedule_history
                (ticker, profile_id, ex_div_date, pay_date, frequency, source)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (ticker, profile_id, old_exdiv, old_pay_date, old_freq, "repair"),
            )
        except Exception:
            pass

    if _app._holding_dividend_override_active(holding):
        # The schedule below still refreshes — only the amount and the income it
        # implies are pinned to what was typed on the holdings screen.
        sets = []
        vals = []
    else:
        sets = [
            "div = ?",
            "dividend_paid = ?",
            "estim_payment_per_year = ?",
            "approx_monthly_income = ?",
            "annual_yield_on_cost = ?",
            "current_annual_yield = ?",
        ]
        vals = [
            metadata["div"],
            metadata["dividend_paid"],
            metadata["estim_payment_per_year"],
            metadata["approx_monthly_income"],
            metadata["annual_yield_on_cost"],
            metadata["current_annual_yield"],
        ]

    optional_fields = [
        ("ex_div_date", new_exdiv),
        ("div_pay_date", new_pay_date),
        # Unlike the metrics pass next door, this one had no guard at all and
        # overwrote a hand-picked cadence on every repair run.
        ("div_frequency", None if _holding_frequency_locked(holding) else new_freq),
    ]
    for field, value in optional_fields:
        if value:
            sets.append(f"{field} = ?")
            vals.append(value)

    if not sets:
        # An override with nothing new in the schedule leaves nothing to write.
        return False

    vals.extend([ticker, profile_id])
    conn.execute(
        f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
        vals,
    )
    return True


def _clear_dividend_actuals(conn, profile_id, ticker):
    conn.execute(
        """UPDATE all_account_info
           SET total_divs_received = 0,
               ytd_divs = 0,
               current_month_income = 0,
               paid_for_itself = 0,
               dividend_actuals_source = 'none'
           WHERE ticker = ? AND profile_id = ?""",
        (ticker, profile_id),
    )


DIVIDEND_REPAIR_SOURCE_KEYS = ("schwab", "fidelity", "snowball", "etrade", "robinhood", "shear_group", "interactive_brokers", "rbc", "wells_fargo", "imported", "snapshot", "yahoo", "none")
IMPORTED_DIVIDEND_SOURCES = {"schwab", "fidelity", "snowball", "etrade", "robinhood", "shear_group", "interactive_brokers", "rbc", "wells_fargo", "imported"}


def _source_count_template():
    return {source: 0 for source in DIVIDEND_REPAIR_SOURCE_KEYS}


def _holding_payment_source(rows):
    sources = {_app._normalise_dividend_payment_source(row[2]) for row in rows}
    if len(sources) == 1:
        return next(iter(sources))
    return "imported"


def _family_dividend_lag_days(ticker=None, description=None, freq=None):
    """Return known family-level lag overrides when we have no ticker history."""
    freq = (freq or "").strip().upper()
    text = f"{ticker or ''} {description or ''}".lower()
    if "kurv" in text:
        return 1
    if freq == "M" and "neos" in text:
        two_day_neos = {"qqqi"}
        ticker_norm = (ticker or "").strip().lower()
        if ticker_norm in two_day_neos:
            return 2
    return None


def _estimate_cycle_steps(previous_ex_div_date, current_ex_div_date, freq):
    """Estimate how many payout cycles separate two ex-dividend dates."""
    prev_ts = _app._parse_timestamp_value(previous_ex_div_date)
    curr_ts = _app._parse_timestamp_value(current_ex_div_date)
    freq = (freq or "").strip().upper()
    if prev_ts is None or curr_ts is None or curr_ts <= prev_ts:
        return 0
    if freq in ("W", "52"):
        return max(0, round((curr_ts - prev_ts).days / 7))
    month_step = {"M": 1, "Q": 3, "SA": 6, "A": 12}.get(freq)
    if not month_step:
        return 0
    month_diff = (curr_ts.year - prev_ts.year) * 12 + (curr_ts.month - prev_ts.month)
    return max(0, round(month_diff / month_step))


def _fetch_yieldmax_distribution_snapshot(ticker):
    """Fetch recent official distribution history from YieldMax when available."""
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    url = f"https://yieldmaxetfs.com/our-etfs/{ticker.lower()}/"
    try:
        resp = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "PortfolioTrackingClient/1.0"},
        )
        resp.raise_for_status()
    except Exception:
        return None

    html = resp.text or ""
    if "DISTRIBUTION PER SHARE" not in html:
        return None

    distribution_rate_pct = _yieldmax_distribution_rate_pct(html)

    matches = re.findall(
        r"<tr><td>\$([0-9]+\.[0-9]+)</td><td>(\d{2}/\d{2}/\d{4})</td><td>(\d{2}/\d{2}/\d{4})</td><td>(\d{2}/\d{2}/\d{4})</td><td>(\d{2}/\d{2}/\d{4})</td><td>[0-9.]+%</td></tr>",
        html,
        flags=re.IGNORECASE,
    )
    if not matches:
        return None

    entries = []
    for div_amt, _declared, ex_date, _record, pay_date in matches:
        ex_ts = pd.to_datetime(ex_date, format="%m/%d/%Y", errors="coerce")
        pay_ts = pd.to_datetime(pay_date, format="%m/%d/%Y", errors="coerce")
        if pd.isna(ex_ts):
            continue
        entries.append((ex_ts.normalize(), float(div_amt), pay_ts.normalize() if not pd.isna(pay_ts) else None))

    if not entries:
        return None

    entries.sort(key=lambda item: item[0])
    history = pd.Series([item[1] for item in entries], index=pd.DatetimeIndex([item[0] for item in entries]))
    history = history[~history.index.duplicated(keep="last")]
    history = history.sort_index()

    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    latest_ex = history.index[-1]
    latest_pay = pay_map.get(latest_ex)

    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.iloc[-1]),
        "ex_div_date": latest_ex.strftime("%m/%d/%y"),
        "div_pay_date": latest_pay.strftime("%m/%d/%y") if latest_pay is not None else None,
        "freq": _app._infer_dividend_frequency_from_history(history),
        "history": history,
        "distribution_rate_pct": distribution_rate_pct,
        "source": "YieldMax",
    }


def _yieldmax_distribution_rate_pct(html):
    """Read YieldMax's published Distribution Rate from the fund page.

    The rate sits in the heading immediately above the "Distribution Rate"
    label. Yahoo's trailing yield is a different figure and must not replace it.
    """
    match = re.search(
        r'elementor-heading-title[^>]*>\s*([0-9]+(?:\.[0-9]+)?)\s*%\s*</div>'
        r'[\s\S]{0,400}?Distribution Rate',
        str(html or ""),
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    try:
        rate = float(match.group(1))
    except (TypeError, ValueError):
        return None
    return rate if rate >= 0 else None


def _fetch_neos_distribution_snapshot(ticker):
    """Fetch recent official distribution history from NEOS when available."""
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    url = f"https://neosfunds.com/{ticker.lower()}/"
    try:
        resp = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": "PortfolioTrackingClient/1.0"},
        )
        resp.raise_for_status()
    except Exception:
        return None

    html = resp.text or ""
    if "Distribution Amount / Share ($)" not in html or "Amount ($)" not in html:
        return None

    freq_match = re.search(
        r"<small>\s*Distribution Frequency\s*</small>\s*<div class=\"stat\">([^<]+)</div>",
        html,
        flags=re.IGNORECASE,
    )
    freq_label = (freq_match.group(1).strip().upper() if freq_match else "")
    freq_map = {
        "WEEKLY": "W",
        "MONTHLY": "M",
        "QUARTERLY": "Q",
        "SEMI-ANNUAL": "SA",
        "SEMIANNUAL": "SA",
        "ANNUAL": "A",
    }
    page_freq = freq_map.get(freq_label)

    rows = re.findall(
        r"<tr>\s*"
        r"<td class=\"bg-f7f7f7\">(\d{2}/\d{2}/\d{4})</td>\s*"
        r"<td class=\"bg-f7f7f7\">(\d{2}/\d{2}/\d{4})</td>\s*"
        r"<td class=\"bg-f7f7f7\">(\d{2}/\d{2}/\d{4})</td>\s*"
        r"<td class=\"bg-f7f7f7\">(\d{2}/\d{2}/\d{4})</td>\s*"
        r"<td class=\"bg-f7f7f7\">\$?([0-9.]*)</td>\s*"
        r"</tr>",
        html,
        flags=re.IGNORECASE,
    )
    if not rows:
        return None

    entries = []
    scheduled = []
    for declared, ex_date, _record, pay_date, amount in rows:
        ex_ts = pd.to_datetime(ex_date, format="%m/%d/%Y", errors="coerce")
        pay_ts = pd.to_datetime(pay_date, format="%m/%d/%Y", errors="coerce")
        if pd.isna(ex_ts):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = pay_ts.normalize() if not pd.isna(pay_ts) else None
        scheduled.append((ex_ts, pay_ts))
        amount = (amount or "").strip()
        if amount:
            entries.append((ex_ts, float(amount), pay_ts))

    if not entries:
        return None

    entries.sort(key=lambda item: item[0])
    history = pd.Series([item[1] for item in entries], index=pd.DatetimeIndex([item[0] for item in entries]))
    history = history[~history.index.duplicated(keep="last")]
    history = history.sort_index()

    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    latest_actual_ex = history.index[-1]
    chosen_ex = latest_actual_ex
    chosen_pay = pay_map.get(latest_actual_ex)

    # NEOS publishes forward-looking ex/pay rows before the distribution amount
    # is announced. Surface the next scheduled ex/pay date while keeping the
    # most recent actual amount (mirrors the InfraCap handling).
    today = pd.Timestamp.now().normalize()
    upcoming_rows = [
        (ex_ts, pay_ts)
        for ex_ts, pay_ts in scheduled
        if ex_ts is not None and ex_ts >= today
    ]
    if upcoming_rows:
        upcoming_rows.sort(key=lambda item: item[0])
        chosen_ex, chosen_pay = upcoming_rows[0]

    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.iloc[-1]),
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": page_freq or _app._infer_dividend_frequency_from_history(history),
        "history": history,
    }


_TAPPALPHA_PUBLIC_API = (
    "https://jdkfnvgkfwotjlyovbrk.supabase.co/functions/v1/fund-public-api"
)


_XFUNDS_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _xfunds_headers(accept="text/html,*/*"):
    return {
        "User-Agent": _XFUNDS_BROWSER_UA,
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9",
    }


_XFUNDS_PERIODS_PER_YEAR = {"W": 52, "M": 12, "Q": 4, "SA": 2, "A": 1}


def _xfunds_placeholder_value(value):
    text = str(value or "").strip().upper()
    return not text or "XX" in text or text in {"-", "—", "-%", "N/A", "NA"}


def _xfunds_parse_distribution_amount(value):
    if _xfunds_placeholder_value(value):
        return None
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(value)))
    except (TypeError, ValueError):
        return None


def _xfunds_current_schedule_row(future_schedule, as_of=None):
    """Pick the current or next published XFUNDS distribution cycle."""
    as_of = pd.Timestamp(as_of or pd.Timestamp.now()).normalize()
    dated = []
    for row in future_schedule or []:
        ex = pd.to_datetime(row.get("ex_dividend_date"), errors="coerce")
        if pd.isna(ex):
            continue
        pay = pd.to_datetime(row.get("payable_date"), errors="coerce")
        dated.append((
            ex.normalize(),
            None if pd.isna(pay) else pay.normalize(),
            row,
        ))
    if not dated:
        return None
    in_cycle = [
        item for item in dated
        if item[0] <= as_of and (item[1] is None or as_of <= item[1])
    ]
    if in_cycle:
        return in_cycle[0][2]
    upcoming = [item for item in dated if item[0] >= as_of]
    if upcoming:
        return upcoming[0][2]
    return dated[-1][2]


def _xfunds_overlay_schedule_dates(ex_div_date, div_pay_date, future_schedule, as_of=None):
    """New XFUNDS funds publish the next cycle before the amount table catches up."""
    row = _xfunds_current_schedule_row(future_schedule, as_of)
    if not row:
        return ex_div_date, div_pay_date
    sched_ex = pd.to_datetime(row.get("ex_dividend_date"), errors="coerce")
    if pd.isna(sched_ex):
        return ex_div_date, div_pay_date
    current_ex = pd.to_datetime(ex_div_date, errors="coerce") if ex_div_date else pd.NaT
    if not pd.isna(current_ex) and sched_ex.normalize() < current_ex.normalize():
        return ex_div_date, div_pay_date
    ex_div_date = sched_ex.strftime("%m/%d/%y")
    pay = pd.to_datetime(row.get("payable_date"), errors="coerce")
    if not pd.isna(pay):
        div_pay_date = pay.strftime("%m/%d/%y")
    return ex_div_date, div_pay_date


def _xfunds_implied_distribution(rate_pct, nav, freq):
    """Per-share amount from a published distribution rate, NAV, and cadence."""
    periods = _XFUNDS_PERIODS_PER_YEAR.get(str(freq or "").strip().upper())
    try:
        rate = float(rate_pct)
        nav_value = float(nav)
    except (TypeError, ValueError):
        return None
    if not periods or rate <= 0 or nav_value <= 0:
        return None
    return round((rate / 100.0) * nav_value / periods, 6)


def _xfunds_distribution_entries_from_rows(rows):
    """Parse TWM distribution-table rows, skipping new-fund placeholders."""
    entries = []
    if not rows:
        return entries
    header = [re.sub(r"[^a-z]", "", str(cell or "").lower()) for cell in rows[0]]

    def col(*names):
        for name in names:
            if name in header:
                return header.index(name)
        return None

    ex_idx = col("exdate", "exrecorddate", "exdividenddate")
    pay_idx = col("payabledate", "paydate", "paymentdate")
    amt_idx = col("fundtotal", "distributionamount", "distribution", "amount")
    if ex_idx is None:
        return entries
    for row in rows[1:]:
        if ex_idx >= len(row):
            continue
        if _xfunds_placeholder_value(row[ex_idx]):
            continue
        ex_ts = pd.to_datetime(row[ex_idx], errors="coerce")
        if pd.isna(ex_ts):
            continue
        amount = None
        if amt_idx is not None and amt_idx < len(row):
            amount = _xfunds_parse_distribution_amount(row[amt_idx])
        if amount is None:
            continue
        pay_ts = None
        if pay_idx is not None and pay_idx < len(row) and not _xfunds_placeholder_value(row[pay_idx]):
            parsed_pay = pd.to_datetime(row[pay_idx], errors="coerce")
            if not pd.isna(parsed_pay):
                pay_ts = parsed_pay.normalize()
        entries.append((ex_ts.normalize(), amount, pay_ts))
    return entries


def _merge_official_distribution_snapshot(snapshot, official):
    """Overlay issuer data while retaining Yahoo values for official gaps."""
    merged = dict(snapshot or {})
    if not official:
        return merged
    if official.get("has_dividend"):
        merged.update(official)
        merged["known"] = True
        if official.get("freq"):
            merged["frequency_authoritative"] = True
        if official.get("div_pay_date"):
            merged["pay_date_confirmed"] = True
        return merged

    # A newly launched fund can publish its cadence and future schedule before
    # declaring an amount. Apply that metadata without replacing Yahoo history,
    # last amount, or the fact that Yahoo may already know a distribution.
    for key in (
        "freq", "ex_div_date", "div_pay_date", "future_schedule",
        "source", "source_url",
    ):
        value = official.get(key)
        if value not in (None, "", []):
            merged[key] = value
    if official.get("ex_div_date") or official.get("freq") or official.get("div_pay_date"):
        merged["known"] = True
    if official.get("freq"):
        merged["frequency_authoritative"] = True
    if official.get("div_pay_date"):
        merged["pay_date_confirmed"] = True
    return merged


def _xfunds_csv_has_distribution_header(body):
    if not body:
        return False
    first = body.splitlines()[0].lower().replace("-", " ")
    return "ex date" in first or "exdate" in re.sub(r"[^a-z]", "", first)


def _xfunds_distribution_entries_from_csv(body):
    """Parse an XFUNDS distribution CSV, skipping empty new-fund placeholder rows."""
    import csv
    from io import StringIO

    entries = []
    if not _xfunds_csv_has_distribution_header(body):
        return entries
    try:
        reader = csv.DictReader(StringIO(body))
    except Exception:
        return entries

    def csv_value(row, *keys):
        normalized = {
            re.sub(r"[^a-z0-9]", "", str(key or "").lower()): value
            for key, value in row.items()
        }
        for key in keys:
            value = normalized.get(key)
            if value not in (None, ""):
                return str(value).strip()
        return ""

    for row in reader:
        ex_date = csv_value(row, "exdate", "exdividenddate", "exrecorddate")
        if _xfunds_placeholder_value(ex_date):
            continue
        ex_ts = pd.to_datetime(ex_date, errors="coerce")
        if pd.isna(ex_ts):
            continue
        amount = _xfunds_parse_distribution_amount(
            csv_value(row, "fundtotal", "distributionamount", "distribution", "amount")
        )
        if amount is None:
            continue
        pay_date = csv_value(row, "payabledate", "paydate", "paymentdate")
        pay_ts = pd.to_datetime(pay_date, errors="coerce")
        entries.append((
            ex_ts.normalize(),
            amount,
            None if pd.isna(pay_ts) else pay_ts.normalize(),
        ))
    return entries


def _fetch_kurv_distribution_snapshot(ticker, as_of=None):
    """Fetch recent official distribution history from Kurv fund pages when available."""
    import html
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    url = f"https://www.kurvinvest.com/etf/{ticker.lower()}"
    try:
        resp = requests.get(
            url,
            timeout=10,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        resp.raise_for_status()
    except Exception:
        return None

    body = resp.text or ""
    if "Ex-Dividend Date" not in body or "$ per Share" not in body:
        return None

    rows = re.findall(
        r"<tr[^>]*class=\"[^\"]*table_row[^\"]*\"[^>]*>(.*?)</tr>",
        body,
        flags=re.IGNORECASE | re.S,
    )
    entries = []
    scheduled = []
    for row in rows:
        # Kurv wraps each cell value in an element carrying the "u-cms-text"
        # class. That class used to sit on the <span>; the site now nests it on
        # a <div> inside the span (<span><div class="u-cms-text">…</div></span>).
        # Match either tag so a future markup tweak doesn't silently zero us out.
        cells = re.findall(
            r"<(?:span|div)[^>]*class=\"[^\"]*u-cms-text[^\"]*\"[^>]*>(.*?)</(?:span|div)>",
            row,
            flags=re.IGNORECASE | re.S,
        )
        cells = [
            html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip()
            for c in cells
        ]
        if len(cells) < 5:
            continue

        _declared, ex_date, _record_date, pay_date, amount_raw = cells[:5]
        ex_ts = pd.to_datetime(ex_date, errors="coerce")
        pay_ts = pd.to_datetime(pay_date, errors="coerce")
        if pd.isna(ex_ts):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = pay_ts.normalize() if not pd.isna(pay_ts) else None
        scheduled.append((ex_ts, pay_ts))

        amount_clean = str(amount_raw or "").replace("$", "").replace(",", "").strip()
        if not amount_clean or amount_clean in {"--", "-"}:
            continue
        try:
            amount_value = float(amount_clean)
        except (TypeError, ValueError):
            continue
        if amount_value > 0:
            entries.append((ex_ts, amount_value, pay_ts))

    if not entries:
        return None

    entries.sort(key=lambda item: item[0])
    history = pd.Series([item[1] for item in entries], index=pd.DatetimeIndex([item[0] for item in entries]))
    history = history[~history.index.duplicated(keep="last")]
    history = history.sort_index()

    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    latest_actual_ex = history.index[-1]
    chosen_ex = latest_actual_ex
    chosen_pay = pay_map.get(latest_actual_ex)

    # Kurv publishes future ex/pay rows before the amount is announced.
    # Show the next known date, while retaining the latest actual amount.
    today = pd.Timestamp(as_of or pd.Timestamp.now()).normalize()
    upcoming_rows = [
        (ex_ts, pay_ts)
        for ex_ts, pay_ts in scheduled
        if ex_ts is not None and ex_ts >= today
    ]
    if upcoming_rows:
        upcoming_rows.sort(key=lambda item: item[0])
        chosen_ex, chosen_pay = upcoming_rows[0]

    # Keep the amount tied to its own distribution. A published schedule row
    # with "--" confirms the dates, but the last amount is only a forecast.
    amount_ex = chosen_ex if chosen_ex in history.index else latest_actual_ex

    # Kurv now has both monthly and weekly funds. Prefer the cadence of the
    # issuer's dated schedule so new launches such as KEO do not inherit the
    # older monthly-family default before enough paid history exists.
    freq = _app._infer_dividend_frequency_from_dates(
        [ex_ts for ex_ts, _pay_ts in scheduled]
    )
    if not freq and len(history) >= 2:
        freq = _app._infer_dividend_frequency_from_history(history)
    if not freq:
        freq = "W" if ticker in {"KEO", "KYLD"} else "M"
    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.loc[amount_ex]),
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": freq,
        "history": history,
        "source": "Kurv",
        "source_url": url,
        "amount_ex_div_date": amount_ex.strftime("%Y-%m-%d"),
        "amount_estimated": chosen_ex not in history.index,
    }


def _fetch_lsfunds_distribution_snapshot(ticker):
    """Fetch LS Funds distributions using semantic labels, not page CSS."""
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None
    url = f"https://lsfunds.com/etfs/{ticker.lower()}"
    try:
        response = requests.get(
            url,
            timeout=10,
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
    except Exception:
        return None
    return _generic_distribution_snapshot_from_html(
        response.text or "", ticker, "LS Funds", url
    )


def _fetch_infracap_distribution_snapshot(ticker):
    """Fetch official distribution history from InfraCap fund pages (infracapfund.com).

    The fund page renders a "DISTRIBUTION DETAIL" table with columns
    EX-DATE | RECORD DATE | (amount, e.g. "$1.04") | PAYABLE DATE. Each row also
    carries a commented-out raw amount cell (``<!--<td>1.04000000</td>-->``) which
    we strip out before parsing so it can't be mistaken for a visible column.
    """
    import html
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    url = f"https://www.infracapfund.com/{ticker.lower()}"
    try:
        resp = requests.get(
            url,
            timeout=10,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        resp.raise_for_status()
    except Exception:
        return None

    body = resp.text or ""
    start = body.upper().find("DISTRIBUTION DETAIL")
    if start < 0:
        return None

    end = body.find("</table>", start)
    region = body[start:end] if end > start else body[start:]
    # Drop HTML comments so the commented-out raw amount cell is ignored.
    region = re.sub(r"<!--.*?-->", "", region, flags=re.S)

    entries = []
    scheduled = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", region, flags=re.IGNORECASE | re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.IGNORECASE | re.S)
        cells = [
            html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip()
            for c in cells
        ]
        if len(cells) < 4:
            continue

        ex_date, _record_date, amount_raw, pay_date = cells[:4]
        ex_ts = pd.to_datetime(ex_date, errors="coerce")
        pay_ts = pd.to_datetime(pay_date, errors="coerce")
        if pd.isna(ex_ts):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = pay_ts.normalize() if not pd.isna(pay_ts) else None
        scheduled.append((ex_ts, pay_ts))

        amount_clean = str(amount_raw or "").replace("$", "").replace(",", "").strip()
        if not amount_clean or amount_clean in {"--", "-"}:
            continue
        try:
            amount_value = float(amount_clean)
        except (TypeError, ValueError):
            continue
        if amount_value > 0:
            entries.append((ex_ts, amount_value, pay_ts))

    if not entries:
        return None

    entries.sort(key=lambda item: item[0])
    history = pd.Series(
        [item[1] for item in entries],
        index=pd.DatetimeIndex([item[0] for item in entries]),
    )
    history = history[~history.index.duplicated(keep="last")]
    history = history.sort_index()

    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    latest_actual_ex = history.index[-1]
    chosen_ex = latest_actual_ex
    chosen_pay = pay_map.get(latest_actual_ex)

    # InfraCap may publish a future ex/pay row before the amount is announced.
    # Surface the next known date while keeping the latest actual amount.
    today = pd.Timestamp.now().normalize()
    upcoming_rows = [
        (ex_ts, pay_ts)
        for ex_ts, pay_ts in scheduled
        if ex_ts is not None and ex_ts >= today
    ]
    if upcoming_rows:
        upcoming_rows.sort(key=lambda item: item[0])
        chosen_ex, chosen_pay = upcoming_rows[0]

    inferred = _app._infer_dividend_frequency_from_history(history)
    freq = "W" if inferred == "W" else "M"
    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.iloc[-1]),
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": freq,
        "history": history,
    }


def _fetch_globalx_distribution_snapshot(ticker):
    """Fetch recent official distribution history from Global X fund pages when available."""
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    url = f"https://www.globalxetfs.com/funds/{ticker.lower()}"
    try:
        resp = requests.get(
            url,
            timeout=10,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        resp.raise_for_status()
    except Exception:
        return None

    body = resp.text or ""
    if "distributionHistoryData" not in body:
        return None

    data_match = re.search(
        r'distributionHistoryData\\":\[\{\\"ETF_TICKER\\":\\"'
        + re.escape(ticker)
        + r'\\",\\"DISTRIBUTION_HISTORY\\":\[(.*?)\]\}\]',
        body,
        flags=re.IGNORECASE | re.S,
    )
    if not data_match:
        return None

    rows = re.findall(
        r'\{\\"amount\\":([^,]+).*?'
        r'\\"ex_date\\":\\"([^\\]+)\\".*?'
        r'\\"payable_date\\":\\"([^\\]+)\\".*?'
        r'\\"record_date\\":\\"([^\\]+)\\"',
        data_match.group(1),
        flags=re.IGNORECASE | re.S,
    )
    entries = []
    scheduled = []
    for amount_raw, ex_date, pay_date, _record_date in rows:
        ex_ts = pd.to_datetime(ex_date, errors="coerce")
        pay_ts = pd.to_datetime(pay_date, errors="coerce")
        if pd.isna(ex_ts):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = pay_ts.normalize() if not pd.isna(pay_ts) else None
        scheduled.append((ex_ts, pay_ts))

        amount_clean = str(amount_raw or "").replace('"', "").replace("$", "").replace(",", "").strip()
        if not amount_clean or amount_clean.lower() == "null":
            continue
        try:
            amount_value = float(amount_clean)
        except (TypeError, ValueError):
            continue
        if amount_value > 0:
            entries.append((ex_ts, amount_value, pay_ts))

    if not entries:
        return None

    entries.sort(key=lambda item: item[0])
    history = pd.Series([item[1] for item in entries], index=pd.DatetimeIndex([item[0] for item in entries]))
    history = history[~history.index.duplicated(keep="last")]
    history = history.sort_index()

    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    latest_actual_ex = history.index[-1]
    chosen_ex = latest_actual_ex
    chosen_pay = pay_map.get(latest_actual_ex)

    # Global X also publishes future schedule rows with null amounts.
    # Use those dates when present, without fabricating a future amount.
    today = pd.Timestamp.now().normalize()
    upcoming_rows = [
        (ex_ts, pay_ts)
        for ex_ts, pay_ts in scheduled
        if ex_ts is not None and ex_ts >= today
    ]
    if upcoming_rows:
        upcoming_rows.sort(key=lambda item: item[0])
        chosen_ex, chosen_pay = upcoming_rows[0]

    freq = (
        _app._infer_dividend_frequency_from_dates([item[0] for item in scheduled])
        or _app._infer_dividend_frequency_from_history(history)
        or "M"
    )
    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.iloc[-1]),
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": freq,
        "history": history,
    }


def _fetch_amplify_distribution_pack(ticker):
    """Read the public distribution history used by Amplify's fund pages."""
    import requests

    url = (
        "https://firestore.googleapis.com/v1/projects/amplify-etfs-data-feed/"
        "databases/(default)/documents/funds/"
        f"{urllib.parse.quote(ticker, safe='')}/distributions_pack/full"
    )
    try:
        response = requests.get(url, timeout=8)
        response.raise_for_status()
        fields = response.json().get("fields", {})
        if fields.get("schema", {}).get("integerValue") != "1":
            return None
        rows = fields.get("rows", {}).get("arrayValue", {}).get("values", [])
    except (requests.RequestException, ValueError, AttributeError):
        return None

    scheduled = {}
    paid = {}
    for row in rows:
        fields = row.get("mapValue", {}).get("fields", {})
        ex_ts = _app._parse_timestamp_value(fields.get("exDate", {}).get("stringValue"))
        if ex_ts is None:
            continue
        pay_ts = _app._parse_timestamp_value(fields.get("payableDate", {}).get("stringValue"))
        if fields.get("type", {}).get("stringValue") in (None, "income"):
            scheduled[ex_ts] = pay_ts
        amount_field = fields.get("amount", {})
        try:
            amount = float(next(iter(amount_field.values()), None))
        except (TypeError, ValueError):
            continue
        if math.isfinite(amount) and amount > 0:
            previous_amount, previous_pay = paid.get(ex_ts, (0.0, None))
            paid[ex_ts] = (previous_amount + amount, pay_ts or previous_pay)

    if not scheduled:
        return None
    # The most recent regular ex-dates describe the fund's current cadence.
    # Keep capital gains in actual cash history, even when they share an ex-date.
    freq = (
        _app._infer_dividend_frequency_from_dates(sorted(scheduled)[-8:])
        if len(scheduled) >= 2 else None
    )
    entries = [(ex_ts, amount, pay_ts) for ex_ts, (amount, pay_ts) in paid.items()]
    snapshot = _amplify_distribution_snapshot(entries, list(scheduled.items()), freq)
    snapshot["frequency_authoritative"] = freq is not None
    return snapshot


def _amplify_distribution_snapshot(entries, scheduled, freq):
    """Keep the latest known amount and the next published ex/pay pair."""
    entries = sorted(entries, key=lambda item: item[0])
    history = pd.Series(
        [item[1] for item in entries],
        index=pd.DatetimeIndex([item[0] for item in entries]),
        dtype=float,
    )
    history = history[~history.index.duplicated(keep="last")]
    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    chosen_ex = history.index[-1] if not history.empty else max(dict(scheduled))
    chosen_pay = pay_map.get(chosen_ex) or dict(scheduled).get(chosen_ex)

    # The next scheduled dates may be available before an amount is declared.
    today = pd.Timestamp.now().normalize()
    upcoming_rows = [
        (ex_ts, pay_ts) for ex_ts, pay_ts in scheduled if (pay_ts or ex_ts) >= today
    ]
    if upcoming_rows:
        chosen_ex, chosen_pay = min(upcoming_rows, key=lambda row: row[0])

    return {
        "known": True,
        "has_dividend": not history.empty,
        "div": float(history.iloc[-1]) if not history.empty else None,
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": freq,
        "history": history,
    }


def _fetch_amplify_distribution_snapshot(ticker):
    """Fetch official distributions, falling back to legacy fund-page tables."""
    import html
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    snapshot = _fetch_amplify_distribution_pack(ticker)
    if snapshot is not None:
        return snapshot

    url = f"https://amplifyetfs.com/{ticker.lower()}/"
    try:
        resp = requests.get(
            url,
            timeout=10,
            headers={
                "User-Agent": "PortfolioTrackingClient/1.0",
                "Accept": "text/html,application/json,*/*",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        resp.raise_for_status()
    except Exception:
        return None

    body = resp.text or ""
    if "EX-DATE" not in body or "PAYABLE DATE" not in body or "AMOUNT" not in body:
        return None

    body = re.sub(r"<script\b[^>]*>.*?</script>", " ", body, flags=re.IGNORECASE | re.S)
    body = re.sub(r"<style\b[^>]*>.*?</style>", " ", body, flags=re.IGNORECASE | re.S)
    text = html.unescape(re.sub(r"<[^>]+>", " ", body))
    text = re.sub(r"\s+", " ", text).strip()

    freq = None
    freq_match = re.search(r"Distribution Frequency\s+([A-Za-z -]+)", text, flags=re.IGNORECASE)
    if freq_match:
        freq_label = freq_match.group(1).strip().upper()
        for suffix in (" EX-DATE", " YIELDS", " FUND", " DISTRIBUTION"):
            if suffix in freq_label:
                freq_label = freq_label.split(suffix, 1)[0].strip()
        freq = {
            "WEEKLY": "W",
            "MONTHLY": "M",
            "QUARTERLY": "Q",
            "SEMI-ANNUAL": "SA",
            "SEMIANNUAL": "SA",
            "ANNUAL": "A",
        }.get(freq_label)

    block_match = re.search(
        r"EX-DATE\s+RECORD DATE\s+PAYABLE DATE\s+AMOUNT(.*?)(?:There is no guarantee|Fund Holdings|TOP 10 HOLDINGS|Performance)",
        text,
        flags=re.IGNORECASE | re.S,
    )
    block = block_match.group(1) if block_match else text

    rows = re.findall(
        r"(\d{1,2}/\d{1,2}/\d{2,4})\s+"
        r"(\d{1,2}/\d{1,2}/\d{2,4})\s+"
        r"(\d{1,2}/\d{1,2}/\d{2,4})"
        r"(?:\s+\*?\s*\$\s*([0-9.,]+)\s*\*?)?",
        block,
    )
    entries = []
    scheduled = []
    for ex_date, _record_date, pay_date, amount_raw in rows:
        ex_ts = pd.to_datetime(ex_date, errors="coerce")
        pay_ts = pd.to_datetime(pay_date, errors="coerce")
        if pd.isna(ex_ts):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = pay_ts.normalize() if not pd.isna(pay_ts) else None
        scheduled.append((ex_ts, pay_ts))

        amount_clean = str(amount_raw or "").replace(",", "").strip()
        if not amount_clean:
            continue
        try:
            amount_value = float(amount_clean)
        except (TypeError, ValueError):
            continue
        if amount_value > 0:
            entries.append((ex_ts, amount_value, pay_ts))

    if not entries:
        return None

    freq = freq or _app._infer_dividend_frequency_from_dates([item[0] for item in scheduled])
    return _amplify_distribution_snapshot(entries, scheduled, freq)


_QUANTIFY_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
_QUANTIFY_LIVE_DATA_URL = "https://quantifyfunds.com/wp-json/twm/v1/data"
_QUANTIFY_CURRENT_TICKERS = {"ISBG", "ISSB", "IQQI"}
_IQQI_NASDAQ_DISTRIBUTIONS_URL = "https://api.nasdaq.com/api/quote/IQQI/dividends"
_IQQI_NASDAQ_DIVIDEND_HISTORY_URL = "https://www.nasdaq.com/market-activity/etf/iqqi/dividend-history"


def _quantify_fund_url(ticker):
    ticker = (ticker or "").strip().lower()
    return f"https://quantifyfunds.com/{ticker}/" if ticker else None


def _quantify_headers(accept="text/html,*/*", *, referer=None):
    headers = {
        "User-Agent": _QUANTIFY_BROWSER_UA,
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9",
    }
    if referer:
        headers["Referer"] = referer
        headers["X-Requested-With"] = "XMLHttpRequest"
    return headers


def _quantify_page_post_id(page_html):
    """Return the Tidal Website Manager post id embedded in a Quantify fund page."""
    page_html = str(page_html or "")
    for table_type in ("distribution-table", "fund-info-table", "daily-nav-table"):
        match = re.search(
            rf'data-twm-type=["\']{re.escape(table_type)}["\'][^>]*data-post-id=["\'](\d+)["\']',
            page_html,
            re.I,
        )
        if not match:
            match = re.search(
                rf'data-post-id=["\'](\d+)["\'][^>]*data-twm-type=["\']{re.escape(table_type)}["\']',
                page_html,
                re.I,
            )
        if match:
            return match.group(1)
    return None


def _quantify_placeholder_value(value):
    text = str(value or "").strip().upper()
    return not text or text in {"-", "—", "-%", "N/A", "NA", "--"}


def _quantify_live_rows(session, post_id, table_type, *, referer=None):
    if not post_id:
        return []
    try:
        response = session.get(
            _QUANTIFY_LIVE_DATA_URL,
            params={"type": table_type, "post_id": str(post_id)},
            timeout=10,
            headers=_quantify_headers(
                "application/json, text/javascript, */*; q=0.01",
                referer=referer,
            ),
        )
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return []
    return _app._research_html_table_rows(payload.get("html") or "") if isinstance(payload, dict) else []


def _quantify_label_map(rows):
    result = {}
    for row in rows:
        if len(row) < 2:
            continue
        label = re.sub(r"\*+", "", row[0]).strip().lower()
        value = row[-1].strip()
        if label and not _quantify_placeholder_value(value):
            result[label] = value
    return result


def _quantify_map_value(values, *label_prefixes):
    prefixes = tuple(str(prefix).strip().lower() for prefix in label_prefixes)
    for label, value in (values or {}).items():
        if label.startswith(prefixes) and not _quantify_placeholder_value(value):
            return value
    return None


def _quantify_page_frequency(page_html):
    match = re.search(
        r"Distribution Frequency\s+(Weekly|Monthly|Quarterly|Semi-?Annual(?:ly)?|Annual(?:ly)?)",
        str(page_html or ""),
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    return {
        "WEEKLY": "W",
        "MONTHLY": "M",
        "QUARTERLY": "Q",
        "SEMI-ANNUAL": "SA",
        "SEMIANNUAL": "SA",
        "SEMI-ANNUALLY": "SA",
        "SEMIANNUALLY": "SA",
        "ANNUAL": "A",
        "ANNUALLY": "A",
    }.get(match.group(1).strip().upper())


def _quantify_distribution_entries(rows):
    entries = {}
    for ex_date, pay_date, amount in rows:
        ex_ts = _app._parse_timestamp_value(ex_date)
        amount_value = _app._safe_float(amount)
        if (
            ex_ts is None or amount_value is None
            or not math.isfinite(amount_value) or amount_value <= 0
        ):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = _app._parse_timestamp_value(pay_date)
        pay_ts = pay_ts.normalize() if pay_ts is not None else None
        entries[ex_ts] = (amount_value, pay_ts if pay_ts is not None and pay_ts >= ex_ts else None)
    return entries


def _fetch_iqqi_nasdaq_distributions(session):
    """Read IQQI's declared cash distributions from its listing exchange."""
    try:
        response = session.get(
            _IQQI_NASDAQ_DISTRIBUTIONS_URL,
            params={"assetclass": "etf", "limit": 60},
            headers={"User-Agent": _QUANTIFY_BROWSER_UA, "Accept": "application/json"},
            timeout=6,
        )
        response.raise_for_status()
        rows = response.json()["data"]["dividends"]["rows"] or []
    except Exception:
        return {}
    if not isinstance(rows, list):
        return {}
    entries = _quantify_distribution_entries(
        (row.get("exOrEffDate"), row.get("paymentDate"), row.get("amount"))
        for row in rows
        if isinstance(row, dict) and row.get("type") == "Cash"
        and row.get("currency") in (None, "USD")
    )
    return {ex_date: entry for ex_date, entry in entries.items() if entry[1] is not None}


def _fetch_quantify_distribution_snapshot(ticker):
    """Read Quantify history and fill gaps for IQQI from Nasdaq declarations."""
    import requests

    ticker = (ticker or "").strip().upper()
    fund_url = _quantify_fund_url(ticker)
    if not fund_url:
        return None

    try:
        session = requests.Session()
    except Exception:
        return None
    try:
        page = session.get(fund_url, timeout=10, headers=_quantify_headers())
        page.raise_for_status()
        page_body = page.text or ""
    except Exception:
        page_body = ""

    post_id = _quantify_page_post_id(page_body)
    rows = _quantify_live_rows(
        session, post_id, "distribution-table", referer=fund_url
    )
    issuer_entries = _quantify_distribution_entries(
        (cells[0], cells[2], cells[3]) for cells in rows if len(cells) >= 4
    )
    exchange_entries = _fetch_iqqi_nasdaq_distributions(session) if ticker == "IQQI" else {}
    entries = {**exchange_entries, **issuer_entries}
    if not entries:
        return None

    history = pd.Series({ex_date: entry[0] for ex_date, entry in entries.items()}).sort_index()
    latest_ex = history.index[-1]
    latest_pay = entries[latest_ex][1]
    if latest_pay is None and latest_ex in exchange_entries:
        latest_pay = exchange_entries[latest_ex][1]
    latest_from_issuer = latest_ex in issuer_entries
    page_freq = _quantify_page_frequency(page_body)

    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.iloc[-1]),
        "ex_div_date": latest_ex.strftime("%m/%d/%y"),
        "div_pay_date": latest_pay.strftime("%m/%d/%y") if latest_pay is not None else None,
        "freq": page_freq or _app._infer_dividend_frequency_from_history(history) or "W",
        "history": history,
        "source": "Quantify Funds" if latest_from_issuer else "Nasdaq",
        "source_url": fund_url if latest_from_issuer else _IQQI_NASDAQ_DIVIDEND_HISTORY_URL,
    }


def _fetch_rex_distribution_snapshot(ticker):
    """Fetch recent official distribution history from REX Shares when available."""
    import html
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    url = f"https://www.rexshares.com/{ticker.lower()}/"
    try:
        resp = requests.get(
            url,
            timeout=10,
            headers={
                # REX blocks some generic clients; browser-like headers keep this
                # aligned with the public pages users can view directly.
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        resp.raise_for_status()
    except Exception:
        return None

    body = resp.text or ""
    if "Distribution Per Share" not in body or "EX Date" not in body or "Payable" not in body:
        return None

    freq = None
    freq_match = re.search(
        r"Distribution Frequency</div>\s*<div class=\"t-col t-data\">([^<]+)</div>",
        body,
        flags=re.IGNORECASE,
    )
    if freq_match:
        freq_label = html.unescape(freq_match.group(1)).strip().upper()
        freq = {
            "WEEKLY": "W",
            "MONTHLY": "M",
            "QUARTERLY": "Q",
            "SEMI-ANNUAL": "SA",
            "SEMIANNUAL": "SA",
            "ANNUAL": "A",
        }.get(freq_label)

    rows = re.findall(
        r"<div class=\"t-row\">\s*"
        r"<div class=\"t-col t-data\">(.*?)</div>\s*"
        r"<div class=\"t-col t-data\">(.*?)</div>\s*"
        r"<div class=\"t-col t-data\">(.*?)</div>\s*"
        r"<div class=\"t-col t-data\">(.*?)</div>\s*"
        r"<div class=\"t-col t-data\">(.*?)</div>\s*"
        r"</div>",
        body,
        flags=re.IGNORECASE | re.S,
    )
    entries = []
    scheduled = []
    for cells in rows:
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in cells]
        amount_raw, _declared, ex_date, _record, pay_date = cells
        ex_ts = pd.to_datetime(ex_date, format="%m/%d/%Y", errors="coerce")
        pay_ts = pd.to_datetime(pay_date, format="%m/%d/%Y", errors="coerce")
        if pd.isna(ex_ts):
            continue
        ex_ts = ex_ts.normalize()
        pay_ts = pay_ts.normalize() if not pd.isna(pay_ts) else None

        amount_clean = amount_raw.replace("$", "").replace(",", "").strip()
        if amount_clean:
            try:
                entries.append((ex_ts, float(amount_clean), pay_ts))
            except (TypeError, ValueError):
                scheduled.append((ex_ts, pay_ts))
        else:
            scheduled.append((ex_ts, pay_ts))

    if not entries:
        return None

    entries.sort(key=lambda item: item[0])
    history = pd.Series([item[1] for item in entries], index=pd.DatetimeIndex([item[0] for item in entries]))
    history = history[~history.index.duplicated(keep="last")]
    history = history.sort_index()

    pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
    latest_actual_ex = history.index[-1]
    chosen_ex = latest_actual_ex
    chosen_pay = pay_map.get(latest_actual_ex)

    # REX often publishes future ex/pay dates before the amount is declared.
    # Keep the latest actual amount, but show the next known ex/pay date.
    all_known_dates = [(item[0], item[2]) for item in entries] + scheduled
    today = pd.Timestamp.now().normalize()
    upcoming_rows = [
        (ex_ts, pay_ts)
        for ex_ts, pay_ts in all_known_dates
        if ex_ts is not None and ex_ts >= today
    ]
    if upcoming_rows:
        upcoming_rows.sort(key=lambda item: item[0])
        chosen_ex, chosen_pay = upcoming_rows[0]

    inferred_freq = _app._infer_dividend_frequency_from_history(history)
    return {
        "known": True,
        "has_dividend": True,
        "div": float(history.iloc[-1]),
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": inferred_freq or freq,
        "history": history,
    }


_XFUNDS_CURRENT_TICKERS = {
    "DRMY", "GLDN", "SLVX", "NUKX", "WEPN",
    "BLOX", "BHDG", "NGHT", "GIAX", "FITZ", "FIZY", "FIAX",
}


_GOLDMAN_FUND_LIST_CACHE = {"ts": 0, "funds": {}}
_GOLDMAN_FUND_LIST_URLS = (
    "https://am.gs.com/en-us/advisors/products/active-etfs",
    "https://am.gs.com/en-us/advisors/products/exchange-traded-funds",
)


def _goldman_clean_float(value):
    text = str(value or "").strip()
    if not text or text in {"--", "-", "N/A"}:
        return None
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text:
        return None
    try:
        return float(text)
    except Exception:
        return None


def _goldman_collect_funds(node, found):
    if isinstance(node, dict):
        ticker = str(node.get("ticker") or "").strip().upper()
        pv = node.get("pvNumber")
        share_class = node.get("shareClassId")
        if ticker and pv and share_class:
            found[ticker] = {
                "ticker": ticker,
                "pvNumber": pv,
                "shareClassId": share_class,
                "fundName": node.get("fundName"),
            }
        for value in node.values():
            _goldman_collect_funds(value, found)
    elif isinstance(node, list):
        for item in node:
            _goldman_collect_funds(item, found)


def _fetch_goldman_distribution_snapshot(ticker, session=None):
    """Fetch official Goldman Sachs fund yield and distributions when available."""
    import requests

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None

    fund = _app._fetch_goldman_fund_map().get(ticker)
    if not fund:
        return None

    query = """
      query getFundsDetail($fundDetailRequest: FundDetailRequest) {
        fundsDetail(fundDetailRequest: $fundDetailRequest) {
          fundName
          ticker
          distributionFrequency
          yield {
            value
            label
            asAtDate
          }
          distributions
        }
      }
    """
    variables = {
        "fundDetailRequest": {
            "country": "US",
            "language": "en",
            "audience": "individual",
            "pvNumber": fund["pvNumber"],
            "shareClassId": fund["shareClassId"],
        }
    }

    try:
        client = session or requests
        resp = client.post(
            "https://am.gs.com/services/funds",
            json={"query": query, "variables": variables},
            timeout=12,
            headers={
                "User-Agent": "Mozilla/5.0 PortfolioTrackingClient/1.0",
                "Content-Type": "application/json",
            },
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception:
        return None

    detail = ((payload.get("data") or {}).get("fundsDetail") or {})
    if not detail:
        return None

    yield_entries = detail.get("yield") or []
    distribution_rate_pct = None
    if isinstance(yield_entries, list):
        for item in yield_entries:
            distribution_rate_pct = _goldman_clean_float((item or {}).get("value"))
            if distribution_rate_pct is not None:
                break

    entries = []
    for row in detail.get("distributions") or []:
        amount = _goldman_clean_float((row or {}).get("amount") or (row or {}).get("income"))
        ex_ts = pd.to_datetime((row or {}).get("expirationDate"), format="%m/%d/%Y", errors="coerce")
        pay_ts = pd.to_datetime((row or {}).get("payableDate"), format="%m/%d/%Y", errors="coerce")
        if amount is None or pd.isna(ex_ts):
            continue
        entries.append((ex_ts.normalize(), amount, pay_ts.normalize() if not pd.isna(pay_ts) else None))

    history = pd.Series(dtype=float)
    latest_ex = None
    latest_pay = None
    if entries:
        entries.sort(key=lambda item: item[0])
        history = pd.Series(
            [item[1] for item in entries],
            index=pd.DatetimeIndex([item[0] for item in entries]),
        )
        history = history[~history.index.duplicated(keep="last")].sort_index()
        pay_map = {item[0]: item[2] for item in entries if item[2] is not None}
        latest_ex = history.index[-1]
        latest_pay = pay_map.get(latest_ex)

    if history.empty and distribution_rate_pct is None:
        return None

    freq_text = str(detail.get("distributionFrequency") or "").lower()
    freq = None
    if "week" in freq_text:
        freq = "W"
    elif "month" in freq_text:
        freq = "M"
    elif "quarter" in freq_text:
        freq = "Q"
    elif "semi" in freq_text:
        freq = "SA"
    elif "annual" in freq_text:
        freq = "A"
    if freq is None and not history.empty:
        freq = _app._infer_dividend_frequency_from_history(history)

    return {
        "known": True,
        "has_dividend": bool(not history.empty or distribution_rate_pct is not None),
        "fund_name": str(detail.get("fundName") or fund.get("fundName") or "").strip() or None,
        "div": float(history.iloc[-1]) if not history.empty else None,
        "ex_div_date": latest_ex.strftime("%m/%d/%y") if latest_ex is not None else None,
        "div_pay_date": latest_pay.strftime("%m/%d/%y") if latest_pay is not None else None,
        "freq": freq,
        "history": history,
        "distribution_rate_pct": distribution_rate_pct,
        "source": "Goldman Sachs",
    }


_TUTTLE_INCOME_BLAST_TICKERS = {"DRMP", "SPCI", "MEMY", "MAGO", "BITK"}


class _SemanticDistributionTableParser(HTMLParser):
    """Collect text cells from HTML tables without depending on CSS classes."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self._table_depth = 0
        self._table = None
        self._row = None
        self._cell = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "table":
            self._table_depth += 1
            if self._table_depth == 1:
                self._table = []
        elif self._table_depth and tag == "tr":
            self._row = []
        elif self._table_depth and tag in {"td", "th"} and self._row is not None:
            self._cell = []
        elif self._cell is not None and tag == "br":
            self._cell.append(" ")

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
            self._cell = None
        elif tag == "table" and self._table_depth:
            self._table_depth -= 1
            if self._table_depth == 0:
                if self._table:
                    self.tables.append(self._table)
                self._table = None
                self._row = None
                self._cell = None


def _distribution_header_kind(label):
    """Map issuer-specific column labels onto the common distribution schema."""
    text = re.sub(r"[^a-z0-9$]+", " ", str(label or "").lower()).strip()
    compact = text.replace(" ", "")
    if not text:
        return None
    if (
        "ex dividend date" in text
        or "ex distribution date" in text
        or compact in {"exdate", "exrecorddate", "exdivdate", "exdividenddate"}
    ):
        return "ex_date"
    if (
        "payable date" in text
        or "payment date" in text
        or compact in {"paydate", "payabledate", "paymentdate", "payment"}
    ):
        return "pay_date"
    if (
        "$ per share" in text
        or "per share" in text and ("distribution" in text or "dividend" in text)
        or compact in {
            "amount", "amount$", "fundtotal", "distribution", "distributionamount",
            "dividendamount", "cashdistribution",
        }
    ):
        return "amount"
    return None


def _distribution_amount_from_text(value):
    text = str(value or "").strip()
    if not text or text in {"-", "--", "—", "N/A", "n/a"} or "%" in text:
        return None
    match = re.search(r"-?[0-9]+(?:\.[0-9]+)?", text.replace(",", ""))
    if not match:
        return None
    try:
        amount = float(match.group(0))
    except (TypeError, ValueError):
        return None
    return amount if math.isfinite(amount) and amount > 0 else None


def _distribution_facts_from_tables(tables):
    """Read issuer-declared cadence/rate facts independently of history."""
    frequency = None
    distribution_rate_pct = None
    for table in tables:
        for row in table:
            if len(row) < 2:
                continue
            label = re.sub(r"[^a-z0-9]+", " ", str(row[0] or "").lower()).strip()
            value = row[1]
            if frequency is None and "distribution frequency" in label:
                frequency = _app._distribution_frequency_code(value)
            if distribution_rate_pct is None and label.startswith("distribution rate"):
                match = re.search(r"-?[0-9]+(?:\.[0-9]+)?", str(value or "").replace(",", ""))
                if match:
                    try:
                        distribution_rate_pct = float(match.group(0))
                    except (TypeError, ValueError):
                        pass
    return frequency, distribution_rate_pct


def _page_identifies_distribution_ticker(body, ticker):
    """Reject issuer soft-404/default pages before a parser can claim a ticker."""
    ticker = (ticker or "").strip().upper()
    if not body or not ticker:
        return False
    return bool(re.search(
        rf"(?<![A-Z0-9]){re.escape(ticker)}(?![A-Z0-9])",
        str(body).upper(),
    ))


def _generic_distribution_snapshot_from_html(body, ticker, source, source_url, as_of=None):
    """Parse a distribution table by column meaning when issuer markup drifts."""
    if not _page_identifies_distribution_ticker(body, ticker):
        return None
    parser = _SemanticDistributionTableParser()
    try:
        parser.feed(body or "")
    except Exception:
        return None
    published_freq, distribution_rate_pct = _distribution_facts_from_tables(parser.tables)

    entries = []
    scheduled = []
    for table in parser.tables:
        for header_index, header in enumerate(table):
            column_map = {}
            for index, label in enumerate(header):
                kind = _distribution_header_kind(label)
                if kind and kind not in column_map:
                    column_map[kind] = index
            if "ex_date" not in column_map or "amount" not in column_map:
                continue
            for row in table[header_index + 1:]:
                ex_index = column_map["ex_date"]
                if ex_index >= len(row):
                    continue
                ex_ts = _app._parse_timestamp_value(row[ex_index])
                if ex_ts is None:
                    continue
                ex_ts = ex_ts.normalize()
                pay_ts = None
                pay_index = column_map.get("pay_date")
                if pay_index is not None and pay_index < len(row):
                    pay_ts = _app._parse_timestamp_value(row[pay_index])
                    pay_ts = pay_ts.normalize() if pay_ts is not None else None
                scheduled.append((ex_ts, pay_ts))
                amount_index = column_map["amount"]
                amount = (
                    _distribution_amount_from_text(row[amount_index])
                    if amount_index < len(row)
                    else None
                )
                if amount is not None:
                    entries.append((ex_ts, amount, pay_ts))
            break

    if not scheduled:
        return None

    entries_by_ex = {item[0]: item for item in entries}
    schedule_by_ex = {item[0]: item for item in scheduled}
    entries = [entries_by_ex[key] for key in sorted(entries_by_ex)]
    scheduled = [schedule_by_ex[key] for key in sorted(schedule_by_ex)]
    history = pd.Series(dtype=float)
    pay_map = {}
    if entries:
        history = pd.Series(
            [item[1] for item in entries],
            index=pd.DatetimeIndex([item[0] for item in entries]),
        ).sort_index()
        pay_map = {item[0]: item[2] for item in entries if item[2] is not None}

    today = pd.Timestamp(as_of or pd.Timestamp.now()).normalize()
    chosen_ex = history.index[-1] if not history.empty else scheduled[-1][0]
    chosen_pay = pay_map.get(chosen_ex)
    upcoming = [item for item in scheduled if item[0] >= today]
    if upcoming:
        chosen_ex, chosen_pay = upcoming[0]
    elif chosen_pay is None:
        chosen_pay = dict(scheduled).get(chosen_ex)

    freq = published_freq
    if not freq and len(scheduled) >= 2:
        # Recent cadence wins when a fund changed schedules. OVL, OVS, and OVF
        # have years of quarterly rows followed by a current monthly policy;
        # using the entire table would keep them mislabeled for years.
        freq = _app._infer_dividend_frequency_from_dates(
            [item[0] for item in scheduled[-8:]]
        )
    if not freq and len(history) >= 2:
        freq = _app._infer_dividend_frequency_from_history(history)
    future_schedule = [
        {
            "ex_dividend_date": ex_ts.strftime("%Y-%m-%d"),
            "payable_date": pay_ts.strftime("%Y-%m-%d") if pay_ts is not None else None,
        }
        for ex_ts, pay_ts in scheduled
        if ex_ts >= today
    ]
    return {
        "known": True,
        "has_dividend": not history.empty,
        "div": float(history.iloc[-1]) if not history.empty else None,
        "ex_div_date": chosen_ex.strftime("%m/%d/%y"),
        "div_pay_date": chosen_pay.strftime("%m/%d/%y") if chosen_pay is not None else None,
        "freq": freq,
        "history": history,
        "future_schedule": future_schedule,
        "distribution_rate_pct": distribution_rate_pct,
        "source": source,
        "source_url": source_url,
    }


_BLUE_OWL_TECH_DIVIDENDS_URL = (
    "https://www.blueowltechnologyfinance.com/investors/stock-data/dividends"
)


def _blue_owl_technology_snapshot_from_html(body, ticker="OTF", as_of=None):
    """Parse OTF's regular run rate and every separately declared next event.

    OTF publishes a regular quarterly dividend and a smaller listing-related
    special dividend in the same quarter. The holding's run-rate fields must
    remain based on the regular $0.35 payment, while the calendar needs both
    declared ex/pay pairs with their own amounts.
    """
    ticker = (ticker or "").strip().upper()
    if ticker != "OTF" or not _page_identifies_distribution_ticker(body, ticker):
        return None

    parser = _SemanticDistributionTableParser()
    try:
        parser.feed(body or "")
    except Exception:
        return None

    rows = []
    for table in parser.tables:
        for header_index, header in enumerate(table):
            column_map = {}
            frequency_index = None
            for index, label in enumerate(header):
                kind = _distribution_header_kind(label)
                if kind and kind not in column_map:
                    column_map[kind] = index
                normalized = re.sub(r"[^a-z]+", " ", str(label or "").lower()).strip()
                if normalized == "frequency":
                    frequency_index = index
            if not {"ex_date", "pay_date", "amount"}.issubset(column_map):
                continue
            for raw in table[header_index + 1:]:
                try:
                    ex_ts = _app._parse_timestamp_value(raw[column_map["ex_date"]])
                    pay_ts = _app._parse_timestamp_value(raw[column_map["pay_date"]])
                    amount = _distribution_amount_from_text(raw[column_map["amount"]])
                except (IndexError, TypeError):
                    continue
                if ex_ts is None or pay_ts is None or amount is None:
                    continue
                frequency_label = (
                    str(raw[frequency_index] or "").strip()
                    if frequency_index is not None and frequency_index < len(raw)
                    else ""
                )
                rows.append({
                    "ex": ex_ts.normalize(),
                    "pay": pay_ts.normalize(),
                    "amount": amount,
                    "frequency": frequency_label,
                    "frequency_code": _app._distribution_frequency_code(frequency_label),
                })
            break

    if not rows:
        return None
    deduped = {}
    for row in rows:
        key = (row["ex"], row["pay"], row["amount"], row["frequency"].lower())
        deduped[key] = row
    rows = sorted(deduped.values(), key=lambda row: (row["ex"], row["pay"]))

    today = pd.Timestamp(as_of or pd.Timestamp.now()).normalize()
    regular_rows = [row for row in rows if row["frequency_code"] == "Q"]
    if not regular_rows:
        return None
    past_regular = [row for row in regular_rows if row["pay"] <= today]
    latest_regular = past_regular[-1] if past_regular else None
    unpaid_regular = [
        row for row in regular_rows
        if row["pay"] >= today or row["ex"] >= today
    ]
    chosen_regular = unpaid_regular[0] if unpaid_regular else latest_regular or regular_rows[-1]
    run_rate_row = chosen_regular

    paid_rows = [row for row in rows if row["pay"] <= today]
    history = pd.Series(dtype=float)
    if paid_rows:
        history = pd.Series(
            [row["amount"] for row in paid_rows],
            index=pd.DatetimeIndex([row["ex"] for row in paid_rows]),
        ).sort_index()

    future_schedule = [
        {
            "ex_dividend_date": row["ex"].strftime("%Y-%m-%d"),
            "payable_date": row["pay"].strftime("%Y-%m-%d"),
            "amount": row["amount"],
            "frequency": row["frequency"],
            "frequency_code": row["frequency_code"],
        }
        for row in rows
        if row["pay"] >= today or row["ex"] >= today
    ]
    return {
        "known": True,
        "has_dividend": True,
        "div": run_rate_row["amount"],
        "ex_div_date": chosen_regular["ex"].strftime("%m/%d/%y"),
        "div_pay_date": chosen_regular["pay"].strftime("%m/%d/%y"),
        "freq": "Q",
        "history": history,
        "future_schedule": future_schedule,
        "source": "Blue Owl Technology Finance",
        "source_url": _BLUE_OWL_TECH_DIVIDENDS_URL,
    }


def _fetch_blue_owl_technology_distribution_snapshot(ticker):
    """Fetch OTF declarations from the company's investor-relations page."""
    import requests

    ticker = (ticker or "").strip().upper()
    if ticker != "OTF":
        return None
    try:
        response = requests.get(
            _BLUE_OWL_TECH_DIVIDENDS_URL,
            timeout=10,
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
    except Exception:
        return None
    return _blue_owl_technology_snapshot_from_html(response.text or "", ticker)


def _official_snapshot_has_data(snapshot):
    """True only when a parser found useful distribution facts, not a soft 404."""
    if not isinstance(snapshot, dict):
        return False
    history = snapshot.get("history")
    if history is not None:
        try:
            if not history.empty:
                return True
        except AttributeError:
            if history:
                return True
    try:
        if float(snapshot.get("div") or 0) > 0:
            return True
    except (TypeError, ValueError):
        pass
    if snapshot.get("distribution_rate_pct") is not None:
        return True
    if snapshot.get("future_schedule"):
        return True
    return bool(snapshot.get("ex_div_date") and snapshot.get("freq"))


def _fund_family_page_url(entry, ticker):
    template = entry.get("page_url")
    if not template:
        return None
    ticker = (ticker or "").strip().upper()
    try:
        return template.format(ticker=ticker, ticker_lower=ticker.lower())
    except (KeyError, ValueError):
        return None


def _normalize_official_snapshot(entry, ticker, snapshot):
    if not _official_snapshot_has_data(snapshot):
        return None
    normalized = dict(snapshot)
    normalized.setdefault("known", True)
    if not normalized.get("source"):
        normalized["source"] = entry.get("name") or "Fund Site"
    if not normalized.get("source_url"):
        normalized["source_url"] = _fund_family_page_url(entry, ticker)
    return normalized


def _fetch_fund_family_entry_snapshot(entry, ticker, require_identity=False):
    """Run one issuer parser, with semantic HTML fallback for changed layouts."""
    body = ""
    page_url = _fund_family_page_url(entry, ticker)
    if require_identity:
        if page_url:
            body, page_url = _app._fetch_fund_family_probe_page(entry, ticker)
            if not _page_identifies_distribution_ticker(body, ticker):
                return None
        elif not entry.get("trust_fetcher_for_discovery"):
            return None

    fetcher = vars(_app).get(entry.get("fetcher"))  # fetchers are app.py functions
    snapshot = None
    if fetcher is not None:
        try:
            snapshot = fetcher(ticker)
        except Exception:
            snapshot = None
    normalized = _normalize_official_snapshot(entry, ticker, snapshot)
    if normalized is not None:
        return normalized

    if page_url and not body:
        body, page_url = _app._fetch_fund_family_probe_page(entry, ticker)
    if not body:
        return None
    return _normalize_official_snapshot(
        entry,
        ticker,
        _generic_distribution_snapshot_from_html(
            body,
            ticker,
            entry.get("name") or "Fund Site",
            page_url,
        ),
    )


def _fund_family_entry_for_fetcher(fetcher_name):
    return next(
        (entry for entry in _app._FUND_FAMILY_REGISTRY if entry.get("fetcher") == fetcher_name),
        None,
    )


def _cached_discovered_fund_family(ticker):
    ticker = (ticker or "").strip().upper()
    cached = _app._cache_get(
        _app._FUND_FAMILY_DISCOVERY_CACHE,
        ticker,
        _app._FUND_FAMILY_DISCOVERY_TTL_SEC,
    )
    if cached is None:
        persisted = _app._load_persisted_market_payload(
            "official", ticker, "fund-family", ttl=30 * 24 * 60 * 60
        )
        if isinstance(persisted, dict) and persisted.get("fetcher"):
            cached = persisted["fetcher"]
            _app._cache_set(_app._FUND_FAMILY_DISCOVERY_CACHE, ticker, cached)
    if not cached or cached is False:
        return None
    return _fund_family_entry_for_fetcher(cached)


def _remember_discovered_fund_family(ticker, entry):
    ticker = (ticker or "").strip().upper()
    fetcher_name = entry.get("fetcher")
    _app._cache_set(_app._FUND_FAMILY_DISCOVERY_CACHE, ticker, fetcher_name)
    _app._persist_market_payload(
        "official", ticker, "fund-family", {"fetcher": fetcher_name, "name": entry.get("name")}
    )


def _discover_fund_family_snapshot(ticker):
    """Capability-probe issuer parsers in parallel and remember a confident match."""
    from concurrent.futures import ThreadPoolExecutor

    ticker = (ticker or "").strip().upper()
    if not ticker:
        return None, None
    cached_result = _app._cache_get(
        _app._FUND_FAMILY_DISCOVERY_CACHE,
        ticker,
        _app._FUND_FAMILY_DISCOVERY_TTL_SEC,
    )
    if cached_result is False:
        return None, None
    cached_entry = _cached_discovered_fund_family(ticker)
    if cached_entry is not None:
        snapshot = _fetch_fund_family_entry_snapshot(cached_entry, ticker, require_identity=True)
        if snapshot is not None:
            return cached_entry, snapshot
        _app._FUND_FAMILY_DISCOVERY_CACHE.pop(ticker, None)

    candidates = [
        entry for entry in _app._FUND_FAMILY_REGISTRY
        if entry.get("page_url") or entry.get("trust_fetcher_for_discovery")
    ]
    if not candidates:
        _app._cache_set(_app._FUND_FAMILY_DISCOVERY_CACHE, ticker, False)
        return None, None

    def probe(index_entry):
        index, entry = index_entry
        return index, entry, _fetch_fund_family_entry_snapshot(
            entry, ticker, require_identity=True
        )

    matches = []
    with ThreadPoolExecutor(max_workers=min(6, len(candidates))) as executor:
        for index, entry, snapshot in executor.map(probe, enumerate(candidates)):
            if snapshot is not None:
                matches.append((index, entry, snapshot))

    if not matches:
        _app._cache_set(_app._FUND_FAMILY_DISCOVERY_CACHE, ticker, False)
        return None, None
    _, entry, snapshot = min(matches, key=lambda item: item[0])
    _remember_discovered_fund_family(ticker, entry)
    return entry, snapshot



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
