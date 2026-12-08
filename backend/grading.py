"""Portfolio and ticker risk grading — ported from the original Flask app."""

import math
import numpy as np
import pandas as pd


# Daily observations a ratio needs before it means anything. This is the right
# guard for a 1Y grade, but it is more history than a short window can ever
# contain, so every helper below takes it as an argument: callers grading a
# user-picked window pass a floor scaled to that window (see
# min_observations_for_window) instead of blanking every card.
MIN_RATIO_OBSERVATIONS = 30

# Below this many observations the annualization factor (x sqrt(252), or
# ^(252/n)) amplifies a handful of days into a number nobody should act on, so
# the ratios stay unreported no matter how short a window the caller asked for.
ABSOLUTE_MIN_RATIO_OBSERVATIONS = 15


# These defaults are mirrored by src/utils/gradingPreferences.js. The browser
# sends the user's saved copy with grade requests; keeping a complete default
# here preserves the API for older clients and command-line/test callers.
DEFAULT_GRADING_SETTINGS = {
    "letterCutoffs": {
        "aPlus": 97, "a": 93, "aMinus": 90,
        "bPlus": 87, "b": 83, "bMinus": 80,
        "cPlus": 77, "c": 73, "cMinus": 70,
        "dPlus": 67, "d": 63, "dMinus": 60,
    },
    "holdingWeights": {
        "ulcerIndex": 25, "calmar": 20, "omega": 15, "sortino": 15,
        "sharpe": 10, "maxDrawdown": 10, "downCapture": 5,
    },
    "portfolioWeights": {
        "ulcerIndex": 20, "calmar": 20, "omega": 15, "sortino": 12,
        "sharpe": 8, "maxDrawdown": 10, "downCapture": 5, "captureRatio": 10,
        "diversification": 10, "diversificationRatio": 10, "navHealth": 10,
    },
    "higherBands": {
        "calmar": {"excellent": 1.5, "good": 1.0, "fair": 0.5, "poor": 0.2},
        "omega": {"excellent": 2.0, "good": 1.5, "fair": 1.2, "poor": 1.0},
        "sortino": {"excellent": 2.0, "good": 1.5, "fair": 1.0, "poor": 0.5},
        "sharpe": {"excellent": 1.5, "good": 1.0, "fair": 0.5, "poor": 0.0},
        "diversification": {"excellent": 20, "good": 12, "fair": 6, "poor": 3},
        # 1.0 is no benefit at all. With many holdings the ratio approaches
        # 1/sqrt(average pairwise correlation): 1.8 ~ 0.3, 1.25 ~ 0.65.
        "diversificationRatio": {"excellent": 1.8, "good": 1.5, "fair": 1.25, "poor": 1.1},
        # 1.0 is what any fund that just tracks the benchmark at some beta gets.
        "captureRatio": {"excellent": 1.2, "good": 1.05, "fair": 0.95, "poor": 0.85},
    },
    "lowerBands": {
        "ulcerIndex": {"excellent": 3, "good": 7, "fair": 12, "poor": 20},
        "maxDrawdown": {"excellent": 10, "good": 20, "fair": 30, "poor": 40},
        "downCapture": {"excellent": 80, "good": 90, "fair": 100, "poor": 120},
    },
    "navHealth": {"fullScore": 100, "penaltyPerDeclinePct": 2},
}


def _finite_setting(value, fallback, minimum=-1000.0, maximum=1000.0):
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return float(fallback)
    if not math.isfinite(parsed):
        return float(fallback)
    return max(minimum, min(maximum, parsed))


def normalize_grading_settings(saved=None):
    """Return a bounded, complete risk-grading formula configuration."""
    saved = saved if isinstance(saved, dict) else {}
    out = {}
    for group in ("letterCutoffs", "holdingWeights", "portfolioWeights", "navHealth"):
        defaults = DEFAULT_GRADING_SETTINGS[group]
        incoming = saved.get(group) if isinstance(saved.get(group), dict) else {}
        maximum = 100.0 if group != "navHealth" else 1000.0
        out[group] = {
            key: _finite_setting(incoming.get(key), fallback, 0.0, maximum)
            for key, fallback in defaults.items()
        }

    for group in ("higherBands", "lowerBands"):
        incoming_group = saved.get(group) if isinstance(saved.get(group), dict) else {}
        out[group] = {}
        for metric, defaults in DEFAULT_GRADING_SETTINGS[group].items():
            incoming = incoming_group.get(metric) if isinstance(incoming_group.get(metric), dict) else {}
            out[group][metric] = {
                key: _finite_setting(incoming.get(key), fallback)
                for key, fallback in defaults.items()
            }

    # Invalid ordering falls back metric-by-metric instead of silently changing
    # the meaning of a band. The Settings page also prevents these saves.
    letter_order = ["aPlus", "a", "aMinus", "bPlus", "b", "bMinus",
                    "cPlus", "c", "cMinus", "dPlus", "d", "dMinus"]
    if any(out["letterCutoffs"][letter_order[i]] > out["letterCutoffs"][letter_order[i - 1]]
           for i in range(1, len(letter_order))):
        out["letterCutoffs"] = dict(DEFAULT_GRADING_SETTINGS["letterCutoffs"])
    for metric, bands in out["higherBands"].items():
        vals = [bands[k] for k in ("excellent", "good", "fair", "poor")]
        if any(vals[i] > vals[i - 1] for i in range(1, len(vals))):
            out["higherBands"][metric] = dict(DEFAULT_GRADING_SETTINGS["higherBands"][metric])
    for metric, bands in out["lowerBands"].items():
        vals = [bands[k] for k in ("excellent", "good", "fair", "poor")]
        if any(vals[i] < vals[i - 1] for i in range(1, len(vals))):
            out["lowerBands"][metric] = dict(DEFAULT_GRADING_SETTINGS["lowerBands"][metric])
    return out


def _band_tuple(settings, direction, metric):
    bands = settings[direction][metric]
    return tuple(bands[key] for key in ("excellent", "good", "fair", "poor"))


def min_observations_for_window(available_observations,
                                default=MIN_RATIO_OBSERVATIONS,
                                floor=ABSOLUTE_MIN_RATIO_OBSERVATIONS,
                                coverage=0.8):
    """Observation floor to use when grading a window of a known length.

    A 1-month window holds ~21 trading days, so the default 30-observation floor
    rejects it outright and the caller gets a blank grade instead of a one-month
    grade. Scale the floor down to what the window can actually supply, keeping
    `coverage` of it so a holding that missed a day or two still grades, and
    never going below `floor` — past that point the annualization turns a
    handful of days into noise, and reporting nothing is more honest.

    Returns None when even the floor is out of reach, which the caller should
    surface as "this window is too short to grade" rather than as an empty card.
    """
    if available_observations is None:
        return default
    try:
        available = int(available_observations)
    except (TypeError, ValueError):
        return default
    if available >= default:
        return default
    if available < floor:
        return None
    return max(floor, int(available * coverage))


# ── Metric functions ──────────────────────────────────────────────────────────

def _sharpe(close, risk_free_annual=0.05, min_obs=MIN_RATIO_OBSERVATIONS):
    try:
        if len(close) < min_obs:
            return None
        daily_ret = close.pct_change().dropna()
        if len(daily_ret) < min_obs:
            return None
        std = float(daily_ret.std())
        if std == 0 or np.isnan(std):
            return None
        daily_rf = risk_free_annual / 252
        excess = float(daily_ret.mean()) - daily_rf
        return round(excess / std * np.sqrt(252), 2)
    except Exception:
        return None


def _sortino(close, risk_free_annual=0.05, min_obs=MIN_RATIO_OBSERVATIONS):
    try:
        if len(close) < min_obs:
            return None
        daily_ret = close.pct_change().dropna()
        if len(daily_ret) < min_obs:
            return None
        daily_rf = risk_free_annual / 252
        # Target downside deviation: sqrt(mean of squared shortfalls below MAR),
        # averaged over ALL observations (not just the negative-return subset).
        # Using .std() on neg_ret is wrong — it divides by n_neg-1 and centers on
        # mean(neg_ret) instead of the MAR, roughly halving the denominator.
        shortfall = (daily_ret - daily_rf).clip(upper=0.0)
        down_dev = float(np.sqrt((shortfall ** 2).mean()))
        if down_dev == 0 or np.isnan(down_dev):
            return None
        excess = float(daily_ret.mean()) - daily_rf
        return round(excess / down_dev * np.sqrt(252), 2)
    except Exception:
        return None


def _calmar(close, min_obs=MIN_RATIO_OBSERVATIONS):
    try:
        if len(close) < min_obs:
            return None
        start = float(close.iloc[0])
        end = float(close.iloc[-1])
        if start <= 0 or end <= 0:
            return None
        # n observations → n-1 return periods. Previous code used len(close)
        # which understated the annualization by one period.
        n_periods = max(len(close) - 1, 1)
        ann_ret = (end / start) ** (252 / n_periods) - 1
        running_max = close.cummax()
        drawdowns = (close - running_max) / running_max
        mdd = float(drawdowns.min())
        if mdd == 0 or np.isnan(mdd):
            return None
        return round(float(ann_ret) / abs(mdd), 2)
    except Exception:
        return None


def _omega(daily_returns, threshold=0.0, min_obs=MIN_RATIO_OBSERVATIONS):
    try:
        if len(daily_returns) < min_obs:
            return None
        excess = daily_returns - threshold / 252
        gains = float(excess[excess > 0].sum())
        losses = abs(float(excess[excess <= 0].sum()))
        if losses == 0 or np.isnan(losses):
            return None
        return round(gains / losses, 2)
    except Exception:
        return None


def _ulcer_index(close, min_obs=MIN_RATIO_OBSERVATIONS):
    """Ulcer Index — measures depth and duration of drawdowns.
    Lower values indicate less downside risk."""
    try:
        if len(close) < min_obs:
            return None
        running_max = close.cummax()
        pct_drawdown = ((close - running_max) / running_max) * 100
        squared_avg = (pct_drawdown ** 2).mean()
        ui = float(np.sqrt(squared_avg))
        # Flat/dead price series produces UI==0, which would score 100 ("no
        # downside risk"). Treat as un-measurable instead of rewarding it.
        if ui == 0:
            try:
                daily_ret = close.pct_change().dropna()
                if len(daily_ret) == 0 or float(daily_ret.std()) == 0:
                    return None
            except Exception:
                return None
        return round(ui, 2)
    except Exception:
        return None


def _max_drawdown(close):
    try:
        running_max = close.cummax()
        drawdowns = (close - running_max) / running_max
        mdd = float(drawdowns.min())
        # Flat/dead series (no drawdowns observed in the window) should be
        # un-measurable, not a perfect 0% drawdown that scores 100.
        if mdd == 0:
            try:
                daily_ret = close.pct_change().dropna()
                if len(daily_ret) == 0 or float(daily_ret.std()) == 0:
                    return None
            except Exception:
                return None
        return mdd
    except Exception:
        return None


def _capture_ratios(ticker_returns, bench_returns, min_obs=MIN_RATIO_OBSERVATIONS):
    try:
        # Measure both sides over the same days. Unaligned, a holding younger
        # than the window was compared with the benchmark's mean over days it
        # did not trade, and a bar the benchmark lacks (a weekend crypto print)
        # made the boolean mask unalignable, which silently blanked the ratio.
        aligned = pd.concat([ticker_returns, bench_returns], axis=1, join="inner").dropna()
        if len(aligned) < min_obs:
            return None, None
        ticker_returns = aligned.iloc[:, 0]
        bench_returns = aligned.iloc[:, 1]
        up_days = bench_returns > 0
        down_days = bench_returns < 0
        if up_days.sum() == 0 or down_days.sum() == 0:
            return None, None
        bench_up_mean = float(bench_returns[up_days].mean())
        bench_down_mean = float(bench_returns[down_days].mean())
        if bench_up_mean == 0 or bench_down_mean == 0:
            return None, None
        up_cap = round(float(ticker_returns[up_days].mean()) / bench_up_mean * 100, 1)
        down_cap = round(float(ticker_returns[down_days].mean()) / bench_down_mean * 100, 1)
        return up_cap, down_cap
    except Exception:
        return None, None


def _capture_ratio(up_capture, down_capture):
    """Upside capture divided by downside capture.

    Above 1 the portfolio kept more of the benchmark's gains than of its
    losses. Downside capture alone rewards a fund for simply capping its
    upside, as covered-call funds do; this asks whether the protection was
    worth what it gave up. Undefined when downside capture is zero or
    negative (the portfolio rose on the benchmark's down days).
    """
    if up_capture is None or down_capture is None or down_capture <= 0:
        return None
    return round(up_capture / down_capture, 2)


def _diversification_ratio(returns_df, weights, port_daily, min_obs=MIN_RATIO_OBSERVATIONS):
    """Weighted average holding volatility divided by portfolio volatility.

    1.0 means the holdings move together, so spreading money across them
    removed no risk; higher means they offset one another. Effective holdings
    counts positions and is blind to this: ten funds writing calls on the same
    index count as ten holdings but diversify like one. A zero-volatility
    position such as cash adds nothing to either side, so it earns no credit.
    """
    try:
        if len(returns_df) < min_obs:
            return None
        port_vol = float(port_daily.std())
        if not math.isfinite(port_vol) or port_vol <= 0:
            return None
        weighted_vol = float(np.nansum(np.asarray(weights, dtype=float) * returns_df.std().to_numpy(dtype=float)))
        if not math.isfinite(weighted_vol) or weighted_vol <= 0:
            return None
        return round(weighted_vol / port_vol, 2)
    except Exception:
        return None


# ── Scoring helpers ───────────────────────────────────────────────────────────

def _beta(asset_returns, bench_returns, min_obs=MIN_RATIO_OBSERVATIONS):
    try:
        aligned = pd.concat([asset_returns, bench_returns], axis=1).dropna()
        if len(aligned) < min_obs:
            return None
        aligned.columns = ["asset", "bench"]
        bench_var = float(aligned["bench"].var())
        if bench_var == 0 or np.isnan(bench_var):
            return None
        beta = float(aligned["asset"].cov(aligned["bench"]) / bench_var)
        if np.isnan(beta) or np.isinf(beta):
            return None
        return round(beta, 2)
    except Exception:
        return None


def _safe(v):
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def _score_higher(val, thr):
    """Score a metric where higher is better."""
    if val is None:
        return None
    exc, good, fair, poor = thr
    if val >= exc:
        return 100.0
    if val >= good:
        return 80 + 20 * (val - good) / (exc - good)
    if val >= fair:
        return 60 + 20 * (val - fair) / (good - fair)
    if val >= poor:
        return 40 + 20 * (val - poor) / (fair - poor)
    # Past "poor" the score falls from 40 to 0 over a span of |poor|. Dividing
    # by poor itself flipped the sign when a user set a negative floor (Sharpe
    # poor = -0.5), so worse values scored higher, past 100 at Sharpe -2.
    return max(0.0, 40 * (1 - (poor - val) / abs(poor))) if poor != 0 else 0.0


def _score_lower(val, thr):
    """Score a metric where lower is better."""
    if val is None:
        return None
    exc, good, fair, poor = thr
    if val <= exc:
        return 100.0
    if val <= good:
        return 80 + 20 * (good - val) / (good - exc)
    if val <= fair:
        return 60 + 20 * (fair - val) / (fair - good)
    if val <= poor:
        return 40 + 20 * (poor - val) / (poor - fair)
    return max(0.0, 40 * (1 - (val - poor) / abs(poor))) if poor != 0 else 0.0


def letter_grade(score, grading_settings=None):
    return _letter_for_cutoffs(score, normalize_grading_settings(grading_settings)["letterCutoffs"])


def _letter_for_cutoffs(score, cuts):
    # Split out so grade_portfolio, which already holds normalized settings, can
    # skip re-normalizing them for every breakdown row (the target search grades
    # thousands of mixes).
    if score >= cuts["aPlus"]: return "A+"
    if score >= cuts["a"]: return "A"
    if score >= cuts["aMinus"]: return "A-"
    if score >= cuts["bPlus"]: return "B+"
    if score >= cuts["b"]: return "B"
    if score >= cuts["bMinus"]: return "B-"
    if score >= cuts["cPlus"]: return "C+"
    if score >= cuts["c"]: return "C"
    if score >= cuts["cMinus"]: return "C-"
    if score >= cuts["dPlus"]: return "D+"
    if score >= cuts["d"]: return "D"
    if score >= cuts["dMinus"]: return "D-"
    return "F"


# ── Per-ticker grading ────────────────────────────────────────────────────────

def _stale_or_dead_reason(close, daily_ret, min_obs=MIN_RATIO_OBSERVATIONS):
    """Why a series is un-gradeable junk, or None when it is gradeable.

    Delisted / flat-lined / penny-stock series would otherwise be rewarded for
    having zero volatility. The reason text is shown in the grade breakdown so
    an automatic F can be traced to the rule that produced it.
    """
    try:
        if close is None or len(close) < 2:
            return "Fewer than two closing prices in the window."
        last_price = float(close.iloc[-1])
        # Penny / likely-delisted
        if last_price < 1.0:
            return f"Last price ${last_price:.4f} is below $1.00 (penny stock or likely delisted)."
        # Price collapsed >90% from peak and never recovered
        peak = float(close.max())
        if peak > 0 and last_price / peak < 0.1:
            return (f"Last price ${last_price:.2f} is {last_price / peak * 100:.1f}% of the window peak "
                    f"${peak:.2f} (collapsed more than 90%).")
        if daily_ret is None or len(daily_ret) < min_obs:
            count = 0 if daily_ret is None else len(daily_ret)
            return f"Only {count} daily returns; at least {min_obs} are needed."
        std = float(daily_ret.std())
        # No variance at all (flat-lined)
        if std == 0 or np.isnan(std):
            return "Price never moved in the window (zero volatility)."
        # Mostly-zero returns (stale quote feed)
        zero_frac = float((daily_ret == 0).sum()) / len(daily_ret)
        if zero_frac > 0.75:
            return f"{zero_frac * 100:.0f}% of daily returns are exactly zero (stale quote feed)."
        return None
    except Exception:
        return "Price series could not be read."


def _is_stale_or_dead(close, daily_ret, min_obs=MIN_RATIO_OBSERVATIONS):
    """True if the series should be treated as un-gradeable junk."""
    return _stale_or_dead_reason(close, daily_ret, min_obs=min_obs) is not None


# (result key, label, scoring direction, settings key) in the order each grade
# weighs them. The settings key names both the band and the weight.
HOLDING_METRIC_SPECS = (
    ("ulcer_index", "Ulcer Index", "lower", "ulcerIndex"),
    ("calmar", "Calmar Ratio", "higher", "calmar"),
    ("omega", "Omega Ratio", "higher", "omega"),
    ("sortino", "Sortino Ratio", "higher", "sortino"),
    ("sharpe", "Sharpe Ratio", "higher", "sharpe"),
    ("max_drawdown", "Max Drawdown (%)", "lower", "maxDrawdown"),
    ("down_capture", "Downside Capture (%)", "lower", "downCapture"),
)
PORTFOLIO_METRIC_SPECS = HOLDING_METRIC_SPECS + (
    ("capture_ratio", "Capture Ratio", "higher", "captureRatio"),
    ("diversification", "Diversification (effective holdings)", "higher", "diversification"),
    ("diversification_ratio", "Diversification Ratio", "higher", "diversificationRatio"),
    ("nav_health", "NAV Health", "nav", "navHealth"),
)

RISK_FREE_ANNUAL = 0.05
TRADING_DAYS = 252

_EXCLUDED_REASONS = {
    "down_capture": "Needs at least the minimum number of days overlapping the S&P 500 (SPY) benchmark.",
    "capture_ratio": "Undefined when downside capture is missing or not positive.",
    "nav_health": "No NAV-erosion input is used for this grade.",
}


def _sub_score(value, direction, settings, setting_key):
    if direction == "higher":
        return _score_higher(value, _band_tuple(settings, "higherBands", setting_key))
    if direction == "lower":
        return _score_lower(value, _band_tuple(settings, "lowerBands", setting_key))
    return None


def _weighted_total(sub, weights, specs):
    """(total weight, total weighted score) over the metrics that were measured."""
    total_w = total_s = 0.0
    for key, _label, _direction, setting_key in specs:
        sc = sub.get(key)
        if sc is not None:
            w = weights[setting_key]
            total_w += w
            total_s += sc * w
    return total_w, total_s


def _ticker_metric_values(close, daily_ret, bench_ret, min_obs):
    """Raw ratios for one holding, plus the value each one is scored on."""
    mdd_v = _safe(_max_drawdown(close))
    _, dc = _capture_ratios(daily_ret, bench_ret, min_obs=min_obs) if bench_ret is not None else (None, None)
    return {
        "sharpe": _safe(_sharpe(close, risk_free_annual=RISK_FREE_ANNUAL, min_obs=min_obs)),
        "sortino": _safe(_sortino(close, risk_free_annual=RISK_FREE_ANNUAL, min_obs=min_obs)),
        "calmar": _safe(_calmar(close, min_obs=min_obs)),
        "omega": _safe(_omega(daily_ret, min_obs=min_obs)),
        "ulcer_index": _safe(_ulcer_index(close, min_obs=min_obs)),
        "down_capture": _safe(dc),
        # Scored as a positive percentage; the raw fraction is kept apart.
        "max_drawdown": abs(mdd_v * 100) if mdd_v is not None else None,
        "_mdd_fraction": mdd_v,
    }


def ticker_score(close, daily_ret, bench_ret=None, min_obs=MIN_RATIO_OBSERVATIONS,
                 grading_settings=None):
    """Compute individual ticker risk score (0-100).
    Returns (score, sharpe, sortino, calmar, omega, mdd, down_capture, ulcer)."""
    # Guard: delisted / flat-lined / stale series must not score well just
    # because they have no measurable volatility.
    if _is_stale_or_dead(close, daily_ret, min_obs=min_obs):
        return 0.0, None, None, None, None, None, None, None

    settings = normalize_grading_settings(grading_settings)
    values = _ticker_metric_values(close, daily_ret, bench_ret, min_obs)
    sub = {
        key: _sub_score(values[key], direction, settings, setting_key)
        for key, _label, direction, setting_key in HOLDING_METRIC_SPECS
    }
    tw, ts = _weighted_total(sub, settings["holdingWeights"], HOLDING_METRIC_SPECS)
    score = round(ts / tw, 1) if tw > 0 else 0.0
    return (score, values["sharpe"], values["sortino"], values["calmar"], values["omega"],
            values["_mdd_fraction"], values["down_capture"], values["ulcer_index"])


# ── Hand-verifiable breakdowns ────────────────────────────────────────────────

def _num(v, digits=8):
    v = _safe(v)
    if v is None:
        return None
    try:
        out = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(out):
        return None
    return round(out, digits)


def _date_label(index_value):
    if isinstance(index_value, (pd.Timestamp, np.datetime64)):
        return pd.Timestamp(index_value).strftime("%Y-%m-%d")
    return None


def _series_inputs(close, daily_ret, bench_ret=None, min_obs=MIN_RATIO_OBSERVATIONS):
    """Intermediate quantities every ratio is built from.

    Each ratio helper above reduces a price series to a handful of sums and
    averages; returning those lets someone recompute every ratio with a
    calculator instead of trusting the final number.
    """
    out = {
        "closes": int(len(close)) if close is not None else 0,
        "returns": int(len(daily_ret)) if daily_ret is not None else 0,
        "min_observations": int(min_obs),
        "risk_free_annual": RISK_FREE_ANNUAL,
        "daily_risk_free": _num(RISK_FREE_ANNUAL / TRADING_DAYS, 10),
        "trading_days": TRADING_DAYS,
    }
    if close is None or len(close) < 2:
        return out
    try:
        r = close.pct_change().dropna()
        rf_d = RISK_FREE_ANNUAL / TRADING_DAYS
        out["start_date"] = _date_label(close.index[0])
        out["end_date"] = _date_label(close.index[-1])
        out["first_value"] = _num(close.iloc[0], 6)
        out["last_value"] = _num(close.iloc[-1], 6)
        out["return_periods"] = max(len(close) - 1, 1)
        out["mean_daily_return"] = _num(r.mean(), 10)
        out["std_daily_return"] = _num(r.std(), 10)
        shortfall = (r - rf_d).clip(upper=0.0)
        out["downside_deviation"] = _num(np.sqrt((shortfall ** 2).mean()), 10)
        first, last = float(close.iloc[0]), float(close.iloc[-1])
        if first > 0 and last > 0:
            out["annualized_return"] = _num((last / first) ** (TRADING_DAYS / out["return_periods"]) - 1, 8)
        running_max = close.cummax()
        drawdowns = (close - running_max) / running_max
        trough_pos = int(np.argmin(drawdowns.to_numpy()))
        peak_pos = int(np.argmax(close.iloc[: trough_pos + 1].to_numpy()))
        out["max_drawdown_pct"] = _num(float(drawdowns.min()) * 100, 6)
        out["drawdown_peak_value"] = _num(close.iloc[peak_pos], 6)
        out["drawdown_peak_date"] = _date_label(close.index[peak_pos])
        out["drawdown_trough_value"] = _num(close.iloc[trough_pos], 6)
        out["drawdown_trough_date"] = _date_label(close.index[trough_pos])
        out["mean_squared_drawdown_pct"] = _num(((drawdowns * 100) ** 2).mean(), 8)
    except Exception:
        pass
    if daily_ret is not None and len(daily_ret):
        try:
            out["omega_gains"] = _num(daily_ret[daily_ret > 0].sum(), 10)
            out["omega_losses"] = _num(abs(daily_ret[daily_ret <= 0].sum()), 10)
        except Exception:
            pass
    if bench_ret is not None and daily_ret is not None:
        try:
            aligned = pd.concat([daily_ret, bench_ret], axis=1, join="inner").dropna()
            asset, bench = aligned.iloc[:, 0], aligned.iloc[:, 1]
            up, down = bench > 0, bench < 0
            out["capture"] = {
                "benchmark": "SPY",
                "overlap_days": int(len(aligned)),
                "up_days": int(up.sum()),
                "down_days": int(down.sum()),
                "asset_up_mean": _num(asset[up].mean(), 10) if up.any() else None,
                "bench_up_mean": _num(bench[up].mean(), 10) if up.any() else None,
                "asset_down_mean": _num(asset[down].mean(), 10) if down.any() else None,
                "bench_down_mean": _num(bench[down].mean(), 10) if down.any() else None,
            }
        except Exception:
            pass
    return out


def _calculation_rows(specs, values, sub, weights, settings):
    rows = []
    total_w = total_s = 0.0
    for key, label, direction, setting_key in specs:
        weight = float(weights.get(setting_key, 0.0))
        sc = sub.get(key)
        if direction == "higher":
            bands = dict(settings["higherBands"][setting_key])
        elif direction == "lower":
            bands = dict(settings["lowerBands"][setting_key])
        else:
            bands = None
        row = {
            "key": key,
            "label": label,
            "direction": direction,
            "value": _num(values.get(key), 6),
            "bands": bands,
            "sub_score": _num(sc, 4),
            "weight": weight,
            "included": False,
            "weighted": None,
        }
        if sc is None:
            row["excluded_reason"] = _EXCLUDED_REASONS.get(
                key, "Not enough data to measure it in this window.")
        elif weight <= 0:
            row["excluded_reason"] = "Weight is 0 in Settings."
        else:
            row["included"] = True
            row["weighted"] = _num(sc * weight, 4)
            total_w += weight
            total_s += sc * weight
        rows.append(row)
    for row in rows:
        row["weight_share_pct"] = (
            round(row["weight"] / total_w * 100, 2) if row["included"] and total_w > 0 else 0.0
        )
    return rows, total_w, total_s


def _calculation_summary(kind, rows, total_w, total_s, settings):
    score = round(total_s / total_w, 1) if total_w > 0 else 0.0
    return {
        "kind": kind,
        "status": "graded",
        "metrics": rows,
        "total_weight": _num(total_w, 4),
        "weighted_sum": _num(total_s, 4),
        "score_raw": _num(total_s / total_w, 6) if total_w > 0 else 0.0,
        "score": score,
        "letter": _letter_for_cutoffs(score, settings["letterCutoffs"]),
        "letter_cutoffs": dict(settings["letterCutoffs"]),
    }


def ticker_score_breakdown(close, daily_ret, bench_ret=None, min_obs=MIN_RATIO_OBSERVATIONS,
                           grading_settings=None):
    """Every input and step behind ticker_score, for the grade popup.

    Built from the same helpers as ticker_score, so its score always matches.
    """
    settings = normalize_grading_settings(grading_settings)
    reason = _stale_or_dead_reason(close, daily_ret, min_obs=min_obs)
    if reason is not None:
        return {
            "kind": "holding",
            "status": "stale_or_dead",
            "reason": reason,
            "metrics": [],
            "total_weight": 0.0,
            "weighted_sum": 0.0,
            "score_raw": 0.0,
            "score": 0.0,
            "letter": _letter_for_cutoffs(0.0, settings["letterCutoffs"]),
            "letter_cutoffs": dict(settings["letterCutoffs"]),
            "inputs": _series_inputs(close, daily_ret, bench_ret, min_obs),
        }
    values = _ticker_metric_values(close, daily_ret, bench_ret, min_obs)
    sub = {
        key: _sub_score(values[key], direction, settings, setting_key)
        for key, _label, direction, setting_key in HOLDING_METRIC_SPECS
    }
    rows, total_w, total_s = _calculation_rows(
        HOLDING_METRIC_SPECS, values, sub, settings["holdingWeights"], settings)
    out = _calculation_summary("holding", rows, total_w, total_s, settings)
    out["inputs"] = _series_inputs(close, daily_ret, bench_ret, min_obs)
    return out


# ── Portfolio-level grading ───────────────────────────────────────────────────

def portfolio_returns_frame(close_df):
    """Daily returns for grade_portfolio from closes (one column per holding).

    Interior gaps are carried forward first. pandas 3 no longer pads inside
    pct_change, so a single missing bar made both the gap day and the day after
    NaN, and the fillna(0) then erased the whole move across the gap. Leading
    NaN (a holding that began trading inside the window) still becomes a zero
    return, the convention Dashboard, Growth and Dividend Analysis share. The
    first row is dropped: no close precedes it, so its zero is not a return.
    """
    return close_df.ffill().pct_change().iloc[1:].fillna(0)


def grade_portfolio(returns_df, weights_arr, bench_ret=None, min_obs=MIN_RATIO_OBSERVATIONS,
                    grading_settings=None, nav_erosion=None, include_calculation=False):
    """Compute composite portfolio grade.

    Args:
        returns_df: DataFrame of daily returns (columns = tickers)
        weights_arr: numpy array of weights (will be normalized)
        bench_ret: optional Series of benchmark daily returns
        min_obs: daily observations each ratio needs; lower it to grade a
            window shorter than the default (see min_observations_for_window)

    Returns:
        dict with sharpe, sortino, calmar, omega, max_drawdown,
        effective_n, top_weight, up/down_capture, and grade sub-dict.
    """
    settings = normalize_grading_settings(grading_settings)
    w = np.array(weights_arr, dtype=float)
    w_sum = w.sum()
    if w_sum > 0:
        w = w / w_sum

    port_daily = returns_df.dot(w)
    # Prepend 1.0 so that _sharpe/_sortino/_calmar can recover every daily
    # return via pct_change. Without this, cumprod starts at (1 + r_0) and
    # the first day's return is silently dropped by the pct_change() inside
    # those helpers.
    _cum_vals = (1.0 + port_daily).cumprod().values
    port_cum = pd.Series(np.concatenate([[1.0], _cum_vals]))

    port_mdd = _safe(_max_drawdown(port_cum))
    metrics = {
        "sharpe": _safe(_sharpe(port_cum, min_obs=min_obs)),
        "sortino": _safe(_sortino(port_cum, min_obs=min_obs)),
        "calmar": _safe(_calmar(port_cum, min_obs=min_obs)),
        "omega": _safe(_omega(port_daily, min_obs=min_obs)),
        "max_drawdown": port_mdd,
        "ulcer_index": _safe(_ulcer_index(port_cum, min_obs=min_obs)),
    }

    if bench_ret is not None:
        aligned = pd.concat([port_daily, bench_ret], axis=1).dropna()
        if len(aligned) > min_obs:
            aligned.columns = ["port", "bench"]
            uc, dc = _capture_ratios(aligned["port"], aligned["bench"], min_obs=min_obs)
            metrics["up_capture"] = _safe(uc)
            metrics["down_capture"] = _safe(dc)
            metrics["capture_ratio"] = _safe(_capture_ratio(metrics["up_capture"], metrics["down_capture"]))
            metrics["beta"] = _safe(_beta(aligned["port"], aligned["bench"], min_obs=min_obs))

    wt_sorted = sorted(w, reverse=True)
    metrics["top_weight"] = round(float(wt_sorted[0]) * 100, 2) if len(wt_sorted) else 0
    hhi = float(sum(wi ** 2 for wi in w))
    metrics["effective_n"] = round(1.0 / hhi, 1) if hhi > 0 else 0
    metrics["diversification_ratio"] = _safe(_diversification_ratio(returns_df, w, port_daily, min_obs=min_obs))

    mdd_pct = port_mdd * 100 if port_mdd is not None else None
    sub = {
        "ulcer_index":   _score_lower(metrics.get("ulcer_index"), _band_tuple(settings, "lowerBands", "ulcerIndex")),
        "calmar":        _score_higher(metrics.get("calmar"), _band_tuple(settings, "higherBands", "calmar")),
        "omega":         _score_higher(metrics.get("omega"), _band_tuple(settings, "higherBands", "omega")),
        "sortino":       _score_higher(metrics.get("sortino"), _band_tuple(settings, "higherBands", "sortino")),
        "sharpe":        _score_higher(metrics.get("sharpe"), _band_tuple(settings, "higherBands", "sharpe")),
        "max_drawdown":  _score_lower(abs(mdd_pct) if mdd_pct is not None else None, _band_tuple(settings, "lowerBands", "maxDrawdown")),
        "down_capture":  _score_lower(metrics.get("down_capture"), _band_tuple(settings, "lowerBands", "downCapture")),
        "capture_ratio": _score_higher(metrics.get("capture_ratio"), _band_tuple(settings, "higherBands", "captureRatio")),
        "diversification": _score_higher(metrics.get("effective_n"), _band_tuple(settings, "higherBands", "diversification")),
        "diversification_ratio": _score_higher(metrics.get("diversification_ratio"), _band_tuple(settings, "higherBands", "diversificationRatio")),
    }

    if nav_erosion is not None:
        decline_pct = max(0.0, -float(nav_erosion) * 100.0)
        nav_formula = settings["navHealth"]
        sub["nav_health"] = max(
            0.0,
            nav_formula["fullScore"] - decline_pct * nav_formula["penaltyPerDeclinePct"],
        )
        metrics["nav_erosion_avg_pct"] = round(float(nav_erosion) * 100, 2)

    weight_keys = {
        "ulcer_index": "ulcerIndex", "calmar": "calmar", "omega": "omega",
        "sortino": "sortino", "sharpe": "sharpe", "max_drawdown": "maxDrawdown",
        "down_capture": "downCapture", "capture_ratio": "captureRatio",
        "diversification": "diversification", "diversification_ratio": "diversificationRatio",
        "nav_health": "navHealth",
    }
    gw = {
        key: settings["portfolioWeights"][saved_key]
        for key, saved_key in weight_keys.items()
        if key in sub
    }
    label_map = {
        "ulcer_index": "Ulcer Index", "calmar": "Calmar Ratio",
        "omega": "Omega Ratio", "sortino": "Sortino Ratio",
        "sharpe": "Sharpe Ratio",
        "max_drawdown": "Max Drawdown", "down_capture": "Downside Capture",
        "capture_ratio": "Capture Ratio", "diversification": "Diversification",
        "diversification_ratio": "Diversification Ratio", "nav_health": "NAV Health",
    }

    total_w = total_s = 0.0
    breakdown = []
    for key, wt in gw.items():
        sc = sub.get(key)
        # A zero weight excludes the metric entirely, so it is not listed.
        if sc is not None and wt > 0:
            total_w += wt
            total_s += sc * wt
            breakdown.append({
                "category": label_map[key],
                "score": round(sc, 1),
                "weight": wt,
                "grade": _letter_for_cutoffs(sc, settings["letterCutoffs"]),
            })
    # Weights are relative, so report each one's share of the active total too.
    for item in breakdown:
        item["weight_pct"] = round(item["weight"] / total_w * 100, 1) if total_w > 0 else 0.0

    overall = round(total_s / total_w, 1) if total_w > 0 else 0.0
    # Unrounded, for searches that need to see changes smaller than 0.1.
    metrics["score_raw"] = total_s / total_w if total_w > 0 else 0.0
    metrics["grade"] = {
        "overall": _letter_for_cutoffs(overall, settings["letterCutoffs"]),
        "score": overall,
        "breakdown": breakdown,
        "settings": settings,
    }
    if include_calculation:
        metrics["grade"]["calculation"] = _portfolio_calculation(
            returns_df, w, port_daily, port_cum, bench_ret, min_obs, metrics, sub,
            settings, nav_erosion,
        )
    return metrics


def _portfolio_calculation(returns_df, w, port_daily, port_cum, bench_ret, min_obs,
                           metrics, sub, settings, nav_erosion):
    """Every input and step behind grade_portfolio's score, for the grade popup."""
    mdd = metrics.get("max_drawdown")
    values = {
        "ulcer_index": metrics.get("ulcer_index"),
        "calmar": metrics.get("calmar"),
        "omega": metrics.get("omega"),
        "sortino": metrics.get("sortino"),
        "sharpe": metrics.get("sharpe"),
        "max_drawdown": abs(mdd * 100) if mdd is not None else None,
        "down_capture": metrics.get("down_capture"),
        "capture_ratio": metrics.get("capture_ratio"),
        "diversification": metrics.get("effective_n"),
        "diversification_ratio": metrics.get("diversification_ratio"),
        "nav_health": metrics.get("nav_erosion_avg_pct"),
    }
    rows, total_w, total_s = _calculation_rows(
        PORTFOLIO_METRIC_SPECS, values, sub, settings["portfolioWeights"], settings)
    out = _calculation_summary("portfolio", rows, total_w, total_s, settings)
    # The portfolio is graded as one fund: a growth index that starts at 1.0
    # and compounds the value-weighted daily return of the holdings.
    out["inputs"] = _series_inputs(port_cum, port_daily, bench_ret, min_obs)
    out["inputs"]["series_note"] = (
        "Growth of $1 invested in the value-weighted mix, rebuilt daily from each holding's return."
    )
    try:
        daily_vols = returns_df.std().to_numpy(dtype=float)
    except Exception:
        daily_vols = [None] * len(returns_df.columns)
    holdings = []
    for ticker, weight, vol in zip(returns_df.columns, w, daily_vols):
        holdings.append({
            "ticker": str(ticker),
            "weight_pct": _num(float(weight) * 100, 4),
            "daily_vol": _num(vol, 10),
        })
    hhi = float(sum(float(wi) ** 2 for wi in w))
    try:
        weighted_vol = float(np.nansum(np.asarray(w, dtype=float) * np.asarray(daily_vols, dtype=float)))
    except Exception:
        weighted_vol = None
    out["portfolio"] = {
        "holdings": holdings,
        "hhi": _num(hhi, 8),
        "effective_n": metrics.get("effective_n"),
        "weighted_avg_daily_vol": _num(weighted_vol, 10),
        "portfolio_daily_vol": _num(port_daily.std(), 10),
        "up_capture": metrics.get("up_capture"),
        "down_capture": metrics.get("down_capture"),
    }
    if nav_erosion is not None:
        out["portfolio"]["nav_health"] = {
            "nav_erosion_avg_pct": metrics.get("nav_erosion_avg_pct"),
            "full_score": settings["navHealth"]["fullScore"],
            "penalty_per_decline_pct": settings["navHealth"]["penaltyPerDeclinePct"],
        }
    return out


# ── Reaching a target grade ──────────────────────────────────────────────────

# Grades a "what would it take" search can aim for, mapped to their cutoffs.
GRADE_TARGET_CUTOFF_KEYS = {
    "A+": "aPlus", "A": "a", "A-": "aMinus", "B+": "bPlus", "B": "b", "B-": "bMinus",
    "C+": "cPlus", "C": "c",
}


def search_weights_for_grade(returns_df, weights_arr, bench_ret, target_score, *,
                             can_increase=None, can_decrease=None, yields=None, max_pairs=3,
                             max_weight=0.25, min_obs=MIN_RATIO_OBSERVATIONS,
                             grading_settings=None, max_iterations=60, time_budget=10.0):
    """Re-weight the holdings already in a portfolio until its grade reaches target_score.

    Only weights change. Nothing that is not held (weight 0) is added, a holding
    with can_increase False may shrink but not grow, one with can_decrease False
    may not shrink, and no holding grows past max_weight. With yields given,
    money only moves into a holding that yields at least as much as the one it
    leaves, so the mix's estimated income cannot fall. Each step pairs the
    holdings that raise the score fastest with those that drag it most and moves
    the same amount across each pair (up to max_pairs pairs at once, or the
    single best pair when that does better). The step that reaches the target
    uses the smallest amount that does, so the result stays close to the current
    mix. The search stops when the target is reached ("reached"), no swap helps
    ("stuck"), or the iteration/time budget runs out ("budget").

    Returns None when nothing is held, else the final weights (fractions), their
    score and letter grade, the starting score, and whether the target was met.
    """
    import time

    settings = normalize_grading_settings(grading_settings)
    w = np.array(weights_arr, dtype=float)
    total = float(w.sum())
    if total <= 0:
        return None
    w = w / total
    held = w > 0
    growable = held.copy()
    if can_increase is not None:
        growable &= np.array(can_increase, dtype=bool)
    shrinkable = held.copy()
    if can_decrease is not None:
        shrinkable &= np.array(can_decrease, dtype=bool)
    pays = None if yields is None else np.array(yields, dtype=float)

    def grade(vec):
        pm = grade_portfolio(returns_df, vec, bench_ret, min_obs=min_obs, grading_settings=settings)
        return pm["score_raw"], pm["grade"]["score"]

    raw, shown = grade(w)
    start = shown
    deadline = time.monotonic() + time_budget
    iterations = 0
    probe = 0.01
    stop = "reached" if shown >= target_score else None
    while stop is None:
        if iterations >= max_iterations or time.monotonic() > deadline:
            stop = "budget"
            break
        iterations += 1
        # How fast the score moves when 1% of the portfolio shifts into each holding.
        slopes = {}
        for i in np.flatnonzero(held):
            mixed = (1 - probe) * w
            mixed[i] += probe
            slopes[i] = (grade(mixed)[0] - raw) / probe
        buyers = sorted((i for i in slopes if growable[i] and w[i] < max_weight - 1e-9),
                        key=lambda i: -slopes[i])
        sellers = sorted((j for j in slopes if shrinkable[j] and w[j] > 1e-9), key=lambda j: slopes[j])
        # Steepest buyer with the flattest seller it may draw from, next with
        # next, never reusing one.
        pairs, used = [], set()
        for i in buyers:
            if len(pairs) == max_pairs:
                break
            if i in used:
                continue
            for j in sellers:
                if slopes[j] >= slopes[i]:
                    break
                if j != i and j not in used and (pays is None or pays[i] >= pays[j]):
                    pairs.append((i, j, min(w[j], max_weight - w[i])))
                    used.update((i, j))
                    break
        best = None      # (raw, shown, weights): the biggest gain
        reaching = None  # ((moved, -raw), raw, shown, weights): the smallest move that reaches the target
        for batch in ([pairs] + ([pairs[:1]] if len(pairs) > 1 else [])) if pairs else []:
            most = max(limit for _, _, limit in batch)
            for step in sorted({a for a in (0.005, 0.01, 0.02, 0.04, 0.08) if a < most} | {most}):
                trial = w.copy()
                moved = 0.0
                for i, j, limit in batch:
                    amount = min(step, limit)
                    trial[i] += amount
                    trial[j] -= amount
                    moved += amount
                trial_raw, trial_shown = grade(trial)
                if trial_shown >= target_score:
                    key = (moved, -trial_raw)
                    if reaching is None or key < reaching[0]:
                        reaching = (key, trial_raw, trial_shown, trial)
                    break  # a bigger step of this same batch only moves more
                if trial_raw > raw + 1e-9 and (best is None or trial_raw > best[0]):
                    best = (trial_raw, trial_shown, trial)
        if reaching is not None:
            _, raw, shown, w = reaching
            stop = "reached"
        elif best is not None:
            raw, shown, w = best
        else:
            stop = "stuck"
    return {
        "weights": w,
        "score": shown,
        "grade": letter_grade(shown, settings),
        "start_score": start,
        "reached": shown >= target_score,
        "stopped": stop,
        "iterations": iterations,
    }


# Two plans must differ by at least this share of the portfolio, and by this
# share of the larger plan's own move, to both be offered.
_OPTION_MIN_DIFFERENCE = 0.0025
_OPTION_MIN_DIFFERENCE_SHARE = 0.10


def _changed_holdings(weights, start):
    return int((np.abs(weights - start) > 1e-10).sum())


def _near_repeat(a, b, start):
    """True when two plans differ by too little to offer both."""
    differ = float(np.abs(a - b).sum()) / 2
    moved = max(float(np.abs(a - start).sum()), float(np.abs(b - start).sum())) / 2
    return differ <= max(_OPTION_MIN_DIFFERENCE, _OPTION_MIN_DIFFERENCE_SHARE * moved)


def search_grade_options(returns_df, weights_arr, bench_ret, target_score, *,
                         can_increase=None, yields=None, max_options=5, total_time_budget=20.0,
                         **search_kwargs):
    """Up to max_options different re-weightings that each reach target_score.

    The first ("main") is search_weights_for_grade's own result. When it had to
    move money to reach the target, the search reruns with one extra rule each
    time, so every alternative reaches the grade a different way:

      "income"  money moves only into holdings that yield at least as much as
                the ones funding them, so estimated income cannot fall;
      "keep"    a holding the main plan trims is left as it is (the trim giving
                up the most income first, or the most dollars when none pays);
      "avoid"   a holding the main plan increases may not grow (largest first);
      "fewer"   one buyer/seller pair per step, kept only when it changes fewer
                holdings than the main plan.

    Alternatives that miss the target or nearly repeat an earlier option are
    dropped, and no new search starts after total_time_budget seconds. Each
    option is search_weights_for_grade's result plus "kind" and, for "keep" and
    "avoid", the "ticker" (returns_df column) the rule applies to. Returns []
    when nothing is held.
    """
    import time

    deadline = time.monotonic() + total_time_budget
    main = search_weights_for_grade(returns_df, weights_arr, bench_ret, target_score,
                                    can_increase=can_increase, **search_kwargs)
    if main is None:
        return []
    options = [{**main, "kind": "main", "ticker": None}]
    if not main["reached"] or main["start_score"] >= target_score:
        return options

    start = np.array(weights_arr, dtype=float)
    start = start / start.sum()
    n = len(start)
    names = list(returns_df.columns)
    growable = np.ones(n, dtype=bool) if can_increase is None else np.array(can_increase, dtype=bool)
    pays = np.zeros(n) if yields is None else np.array(yields, dtype=float)
    change = main["weights"] - start
    trimmed = np.flatnonzero(change < -1e-10)
    # What each trim gives up: income, or dollars when none of the trims pays.
    cost = -change * pays if (pays[trimmed] > 0).any() else -change
    trims = sorted(trimmed, key=lambda j: -cost[j])
    adds = sorted(np.flatnonzero(change > 1e-10), key=lambda i: -change[i])
    everyone = np.arange(n)

    candidates = []
    if (pays > 0).any():
        candidates.append(("income", None, {"yields": pays}))
    if trims:
        candidates.append(("keep", trims[0], {"can_decrease": everyone != trims[0]}))
    if adds:
        candidates.append(("avoid", adds[0], {"can_increase": growable & (everyone != adds[0])}))
    candidates.append(("fewer", None, {"max_pairs": 1}))
    if len(adds) > 1:
        candidates.append(("avoid", adds[1], {"can_increase": growable & (everyone != adds[1])}))
    if len(trims) > 1:
        candidates.append(("keep", trims[1], {"can_decrease": everyone != trims[1]}))

    per_search = search_kwargs.pop("time_budget", 10.0)
    for kind, index, rule in candidates:
        remaining = deadline - time.monotonic()
        if len(options) >= max_options or remaining <= 0:
            break
        found = search_weights_for_grade(
            returns_df, weights_arr, bench_ret, target_score,
            **{"can_increase": can_increase, **search_kwargs, **rule,
               "time_budget": min(per_search, remaining)})
        if not found["reached"]:
            continue
        if kind == "fewer" and _changed_holdings(found["weights"], start) >= _changed_holdings(main["weights"], start):
            continue
        if any(_near_repeat(found["weights"], o["weights"], start) for o in options):
            continue
        options.append({**found, "kind": kind, "ticker": None if index is None else names[index]})
    return options


# ── Weight optimization for model portfolios ─────────────────────────────────

BUILDER_OPTIMIZE_OBJECTIVES = frozenset({
    "max_score", "min_drawdown", "min_beta", "max_return", "best_balance",
})


def _portfolio_objective_metrics(returns_df, weights, bench_ret, min_obs, grading_settings):
    """Score / drawdown / beta / total return for one weight mix."""
    w = np.asarray(weights, dtype=float)
    total = float(w.sum())
    if total <= 0:
        return None
    w = w / total
    pm = grade_portfolio(returns_df, w, bench_ret, min_obs=min_obs, grading_settings=grading_settings)
    port_daily = returns_df.dot(w)
    growth = float((1.0 + port_daily).prod())
    return {
        "score": float(pm.get("score_raw") or 0.0),
        "shown_score": (pm.get("grade") or {}).get("score"),
        "grade": (pm.get("grade") or {}).get("overall"),
        "max_drawdown": pm.get("max_drawdown"),
        "beta": pm.get("beta"),
        "up_capture": pm.get("up_capture"),
        "total_return_pct": (growth - 1.0) * 100.0 if math.isfinite(growth) else None,
    }


def _balanced_objective_value(metrics):
    """0–1 blend of score, shallow drawdown, low beta, and total return.

    Each leg is clipped to a sensible market range so one extreme metric cannot
    dominate the search. Missing legs are skipped; None only when nothing can
    be measured.
    """
    if metrics is None:
        return None
    parts = []
    score = metrics.get("score")
    if score is not None:
        parts.append(max(0.0, min(1.0, float(score) / 100.0)))
    mdd = metrics.get("max_drawdown")
    if mdd is not None:
        # 0% drawdown → 1.0; -40% → 0.0
        parts.append(max(0.0, min(1.0, 1.0 + float(mdd) / 0.40)))
    beta = metrics.get("beta")
    if beta is not None:
        # |beta| 0 → 1.0; |beta| 2 → 0.0
        parts.append(max(0.0, min(1.0, 1.0 - abs(float(beta)) / 2.0)))
    ret = metrics.get("total_return_pct")
    if ret is not None:
        # -20% → 0.0; +40% → 1.0
        parts.append(max(0.0, min(1.0, (float(ret) + 20.0) / 60.0)))
    if not parts:
        return None
    return float(sum(parts) / len(parts))


def _objective_value(metrics, objective):
    """Scalar to maximize for the named objective. None when not measurable."""
    if metrics is None:
        return None
    if objective == "max_score":
        return metrics["score"]
    if objective == "min_drawdown":
        mdd = metrics.get("max_drawdown")
        # Shallower is better: maximize the (negative) drawdown toward zero.
        return None if mdd is None else float(mdd)
    if objective == "min_beta":
        beta = metrics.get("beta")
        # Lower absolute market sensitivity wins.
        return None if beta is None else -abs(float(beta))
    if objective == "max_return":
        ret = metrics.get("total_return_pct")
        return None if ret is None else float(ret)
    if objective == "best_balance":
        return _balanced_objective_value(metrics)
    return None


def _preserves_upside(trial, baseline, slack=0.02):
    """True when trial still captures nearly the baseline's upside.

    Min-drawdown / min-beta / best-balance mixes must not give up the
    portfolio's ability to participate in gains: total return and up-capture
    may slip only by slack.
    """
    if baseline is None or trial is None:
        return False
    base_ret = baseline.get("total_return_pct")
    trial_ret = trial.get("total_return_pct")
    if base_ret is not None and trial_ret is not None:
        floor = base_ret - abs(base_ret) * slack
        # Absolute floor so a tiny positive baseline can't force a large relative cut.
        floor = min(floor, base_ret - 0.25)
        if trial_ret < floor:
            return False
    base_up = baseline.get("up_capture")
    trial_up = trial.get("up_capture")
    if base_up is not None and trial_up is not None and base_up > 0:
        if trial_up < base_up * (1.0 - slack) - 1.0:
            return False
    return True


def _holding_floors(weights, keep_all, max_weight):
    """Per-name minimum weight. keep_all forces every held ticker to stay in."""
    w = np.asarray(weights, dtype=float)
    floors = np.zeros(len(w), dtype=float)
    if not keep_all:
        return floors
    held_idx = np.flatnonzero(w > 1e-12)
    n = len(held_idx)
    if n == 0:
        return floors
    # Enough room for every name, and below the per-holding cap.
    floor = min(0.03, max(0.005, 0.5 / n), max_weight * 0.5)
    for i in held_idx:
        floors[i] = min(floor, float(w[i]))
    # If floors exceed 100%, scale them down so a feasible mix still exists.
    floor_sum = float(floors.sum())
    if floor_sum > 1.0 - 1e-9:
        floors *= (0.99 / floor_sum)
    return floors


def optimize_portfolio_weights(returns_df, weights_arr, bench_ret, objective, *,
                               max_weight=0.25, min_obs=MIN_RATIO_OBSERVATIONS,
                               grading_settings=None, max_iterations=80, time_budget=12.0,
                               upside_slack=0.02):
    """Re-weight held names for score, drawdown, beta, return, or a blend.

    Only currently held weights move; nothing new is added; no name exceeds
    max_weight. For min_drawdown, min_beta, and best_balance, candidates that
    sacrifice upside (total return / up-capture vs the starting mix) are
    rejected. best_balance also keeps every currently held ticker above a
    small floor so the mix cannot drop names. Returns None when nothing is
    held or the objective is unknown.
    """
    import time

    if objective not in BUILDER_OPTIMIZE_OBJECTIVES:
        return None
    w = np.array(weights_arr, dtype=float)
    total = float(w.sum())
    if total <= 0:
        return None
    w = w / total
    held = w > 1e-12
    if not np.any(held):
        return None

    settings = normalize_grading_settings(grading_settings)
    guard_upside = objective in ("min_drawdown", "min_beta", "best_balance")
    keep_all = objective == "best_balance"
    floors = _holding_floors(w, keep_all, max_weight)
    # Respect floors from the first step when a starting weight was tiny.
    w = np.maximum(w, floors)
    w = w / w.sum()

    def evaluate(vec):
        return _portfolio_objective_metrics(returns_df, vec, bench_ret, min_obs, settings)

    baseline = evaluate(w)
    best_val = _objective_value(baseline, objective)
    if best_val is None:
        return {
            "weights": w,
            "objective": objective,
            "metrics": baseline,
            "start_metrics": baseline,
            "improved": False,
            "stopped": "unmeasurable",
            "iterations": 0,
        }

    deadline = time.monotonic() + time_budget
    iterations = 0
    probe = 0.01
    stop = "stuck"
    current = baseline

    while iterations < max_iterations and time.monotonic() <= deadline:
        iterations += 1
        slopes = {}
        for i in np.flatnonzero(held):
            mixed = (1.0 - probe) * w
            mixed[i] += probe
            mixed = np.maximum(mixed, floors)
            mixed = mixed / mixed.sum()
            trial = evaluate(mixed)
            trial_val = _objective_value(trial, objective)
            if trial_val is None:
                continue
            if guard_upside and not _preserves_upside(trial, baseline, upside_slack):
                continue
            slopes[i] = (trial_val - best_val) / probe
        if not slopes:
            stop = "stuck"
            break
        buyers = sorted((i for i in slopes if w[i] < max_weight - 1e-9),
                        key=lambda i: -slopes[i])
        sellers = sorted(
            (j for j in slopes if w[j] > floors[j] + 1e-9),
            key=lambda j: slopes[j],
        )
        pairs, used = [], set()
        for i in buyers:
            if len(pairs) >= 3:
                break
            if i in used:
                continue
            for j in sellers:
                if slopes[j] >= slopes[i]:
                    break
                if j != i and j not in used:
                    sellable = w[j] - floors[j]
                    pairs.append((i, j, min(sellable, max_weight - w[i])))
                    used.update((i, j))
                    break
        best_step = None
        for batch in ([pairs] + ([pairs[:1]] if len(pairs) > 1 else [])) if pairs else []:
            most = max((limit for _, _, limit in batch), default=0.0)
            if most <= 1e-12:
                continue
            for step in sorted({a for a in (0.005, 0.01, 0.02, 0.04, 0.08) if a < most} | {most}):
                trial_w = w.copy()
                for i, j, limit in batch:
                    amount = min(step, limit)
                    trial_w[i] += amount
                    trial_w[j] -= amount
                trial_w = np.maximum(trial_w, floors)
                trial_w = trial_w / trial_w.sum()
                trial = evaluate(trial_w)
                trial_val = _objective_value(trial, objective)
                if trial_val is None:
                    continue
                if guard_upside and not _preserves_upside(trial, baseline, upside_slack):
                    continue
                if trial_val > best_val + 1e-9 and (best_step is None or trial_val > best_step[0]):
                    best_step = (trial_val, trial_w, trial)
        if best_step is None:
            stop = "stuck"
            break
        best_val, w, current = best_step
        stop = "improved"

    start_w = np.array(weights_arr, dtype=float)
    start_w = start_w / start_w.sum()
    improved = not np.allclose(w, start_w, atol=1e-8)
    if improved and stop == "stuck":
        stop = "converged"
    elif not improved and stop != "unmeasurable":
        stop = "unchanged"

    return {
        "weights": w,
        "objective": objective,
        "metrics": current,
        "start_metrics": baseline,
        "improved": improved,
        "stopped": stop,
        "iterations": iterations,
    }
