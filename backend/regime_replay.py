"""Replay the regime projections over past weeks to fill the Band check.

The Band check (``regime_uncertainty.band_check``) needs 8 scored predictions
logged with a 95% band per horizon, and live logging only adds one a week. A
replay rebuilds, for each past week, the prediction the engine would have made
that Friday from the labels known by then (an expanding window, nothing from
later weeks), with its band, and logs it with ``source = 'replay'``. The
existing back-fill in ``macro_quadrant`` then scores it against the quadrant
that actually followed.

What the replay leaves out: the FRED, credit, curve and sentiment tilts on the
anchor row. Those need each indicator as it stood that week, which the app
doesn't keep. A replayed prediction is the market-only engine: transition
counts, the momentum-conditional anchor row and the decaying blend, exactly as
the live code runs them (both call the helpers below). So the replay tests the
band width, i.e. the effective-sample factor L, more than the tilts.

Replayed rows count in the Band check only. Brier scores stay on live
predictions, so the track record shown is still what was actually forecast.
"""
from __future__ import annotations

import math
from datetime import timedelta

import numpy as np

import regime_uncertainty as ru

# Horizons logged to regime_predictions (weeks, label).
LOGGED_HORIZONS = ((1, "1_week"), (4, "4_week"), (8, "8_week"))

# The first replayed week needs this much history behind it, so its
# transition matrix isn't fitted on a handful of labels.
MIN_HISTORY_WEEKS = 260

# Bump when the replay changes: rows from an older version are replaced.
REPLAY_VERSION = 1

# Momentum-conditional anchor row (see conditional_anchor_row).
CONDITIONAL_LOOKBACK = 4        # weeks between the two readings compared
MOMENTUM_THRESHOLD = 0.3        # score change that counts as accelerating
CONDITIONAL_FULL_WEIGHT = 24.0  # matching transitions for full weight


def momentum_direction(delta: float) -> str:
    if delta < -MOMENTUM_THRESHOLD:
        return "decelerating"
    if delta > MOMENTUM_THRESHOLD:
        return "accelerating"
    return "stable"


def static_matrix(counts, alpha: float) -> np.ndarray:
    """The engine's point transition matrix: counts + alpha, row-normalised."""
    smoothed = np.asarray(counts, dtype=float) + alpha
    sums = smoothed.sum(axis=1, keepdims=True)
    sums[sums == 0] = 1
    return smoothed / sums


def conditional_anchor_row(regimes, g_vals, i_vals, t: int, static_anchor_row):
    """Anchor row at week ``t`` from past weeks whose momentum resembled it.

    Looks at weeks in the same quad as week ``t`` (``regimes`` are 1..4) whose
    4-week growth or inflation momentum went the same way, and blends where
    they went next with the static row, by how many there were (full weight at
    24). Only transitions that ended by week ``t`` count.

    Returns ``(row, matching_transitions, weight)``.
    """
    anchor = regimes[t]
    lb = CONDITIONAL_LOOKBACK
    g_now, i_now = float(g_vals[t]), float(i_vals[t])
    g_then = float(g_vals[t - lb]) if t >= lb else g_now
    i_then = float(i_vals[t - lb]) if t >= lb else i_now
    g_dir = momentum_direction(g_now - g_then)
    i_dir = momentum_direction(i_now - i_then)

    counts = np.zeros(4, dtype=int)
    for idx in range(lb, t):
        if regimes[idx] != anchor:
            continue
        if (momentum_direction(float(g_vals[idx]) - float(g_vals[idx - lb])) == g_dir
                or momentum_direction(float(i_vals[idx]) - float(i_vals[idx - lb])) == i_dir):
            counts[regimes[idx + 1] - 1] += 1

    static_anchor_row = np.asarray(static_anchor_row, dtype=float)
    total = int(counts.sum())
    if total == 0:
        return static_anchor_row.tolist(), 0, 0.0
    weight = min(total / CONDITIONAL_FULL_WEIGHT, 1.0)
    row = (counts / total * weight + static_anchor_row * (1.0 - weight)).tolist()
    return row, total, weight


def point_projections(p_static, p_adjusted, anchor_quad: int, horizons, decay_tau: float) -> dict:
    """Week-by-week projection from ``anchor_quad`` (1..4), blending the tilted
    matrix toward the static one as ``exp(-(n-1)/tau)``. Rounded to 4 places,
    keyed by horizon label, Q1..Q4."""
    p_static = np.asarray(p_static, dtype=float)
    p_adjusted = np.asarray(p_adjusted, dtype=float)
    lookup = dict(horizons)
    vec = np.zeros(4)
    vec[anchor_quad - 1] = 1.0
    out = {}
    for n in range(1, max(lookup) + 1):
        a = math.exp(-(n - 1) / decay_tau)
        vec = vec @ (a * p_adjusted + (1.0 - a) * p_static)
        if n in lookup:
            out[lookup[n]] = {f"Q{q + 1}": round(float(vec[q]), 4) for q in range(4)}
    return out


def replay_predictions(dates, regimes, g_vals, i_vals, *, alpha: float = 0.35,
                       decay_tau: float = ru.DEFAULT_DECAY_TAU,
                       min_history: int = MIN_HISTORY_WEEKS,
                       n_draws: int = 4_000, seed: int | None = ru.DEFAULT_SEED,
                       skip_dates=()):
    """One logged row per past week and horizon, as of that week.

    dates:    weekly label dates (pandas Timestamps or dates), oldest first
    regimes:  market-proxy quad per week, 1..4
    g_vals, i_vals: the growth / inflation scores the labels came from
    skip_dates: prediction dates (YYYY-MM-DD) to leave out, e.g. live ones

    Rows match regime_predictions' columns (actuals left for the back-fill).
    """
    skip = set(skip_dates)
    regimes = [int(r) for r in regimes]
    rows = []
    counts = np.zeros((4, 4), dtype=int)
    for idx in range(min(min_history, len(regimes))):
        if idx:
            counts[regimes[idx - 1] - 1, regimes[idx] - 1] += 1
    for t in range(min_history, len(regimes)):
        counts[regimes[t - 1] - 1, regimes[t] - 1] += 1
        day = dates[t].strftime("%Y-%m-%d")
        if day in skip:
            continue
        anchor = regimes[t]
        p_static = static_matrix(counts, alpha)
        row, _, _ = conditional_anchor_row(regimes, g_vals, i_vals, t, p_static[anchor - 1])
        p_adj = p_static.copy()
        p_adj[anchor - 1] = row
        points = point_projections(p_static, p_adj, anchor, LOGGED_HORIZONS, decay_tau)
        bands, _ = ru.projection_bands(counts, anchor=anchor - 1, adjusted_row=row,
                                       horizons=LOGGED_HORIZONS, alpha=alpha, n_draws=n_draws,
                                       seed=seed, decay_tau=decay_tau)
        for weeks, label in LOGGED_HORIZONS:
            p, b = points[label], bands[label]
            rows.append({
                "prediction_date": day,
                "horizon": label,
                "target_date": (dates[t] + timedelta(weeks=weeks)).strftime("%Y-%m-%d"),
                **{f"prob_q{q}": p[f"Q{q}"] for q in range(1, 5)},
                **{f"lo_q{q}": b[f"Q{q}"]["lo"] for q in range(1, 5)},
                **{f"hi_q{q}": b[f"Q{q}"]["hi"] for q in range(1, 5)},
            })
    return rows


_COLUMNS = ("prediction_date", "horizon", "target_date",
            "prob_q1", "prob_q2", "prob_q3", "prob_q4",
            "lo_q1", "lo_q2", "lo_q3", "lo_q4",
            "hi_q1", "hi_q2", "hi_q3", "hi_q4")


def store_replay(conn, rows) -> int:
    """Replace every replayed row with ``rows``; live rows are never touched
    (a replayed week that already has a live row is skipped). Returns how many
    rows were written. Doesn't commit."""
    conn.execute("DELETE FROM regime_predictions WHERE source = 'replay'")
    marks = ",".join("?" * (len(_COLUMNS) + 1))
    before = conn.total_changes
    conn.executemany(
        f"INSERT OR IGNORE INTO regime_predictions ({', '.join(_COLUMNS)}, source) VALUES ({marks})",
        [tuple(r[c] for c in _COLUMNS) + ("replay",) for r in rows],
    )
    return conn.total_changes - before
