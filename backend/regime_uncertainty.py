"""Uncertainty bands for the 4-quadrant regime projections.

The Quad engine in ``app.macro_quadrant`` estimates a 4x4 weekly transition
matrix from market-proxy quadrant labels and projects it forward 1..13 weeks.
This module puts a 95% credible interval around those projections.

Model
-----
Every row of the transition matrix gets an independent Dirichlet posterior.
Multi-step forecasts are nonlinear in P, so their bands come from Monte Carlo
draws of whole matrices.

Overlapping labels
------------------
Each weekly label uses a 13-week return, so consecutive labels share 12 of 13
weeks of data and most transitions are mechanical self-transitions. A
posterior on the raw counts would claim ~1,000 independent observations and
give bands too narrow. The counts are therefore scaled by an
effective-sample factor L before the update.

L = 2 is calibrated, not assumed. A moving-block bootstrap of the real
20-year state sequence (blocks of 13, 26 and 52 weeks) gave 4- and 13-week
band widths about 1.2-1.4x the unscaled posterior's, i.e. L of roughly
1.5-2. The first guess, L = 13 (one independent label per 13 weeks), made
the bands about 3.6x wider than unscaled, ~3x wider than the bootstrap.
Re-check with ``block_bootstrap_paths`` / ``band_widths`` if the label
construction changes.

Second check, out of sample (regime_replay, December 2026): replaying 779
past weeks (Aug 2011 - Dec 2026), each from the labels known that week, put
every quad's realized share inside the Band check range at 1, 4 and 8 weeks,
mostly well inside. So L = 2 bands are not too narrow. The check can't tell
whether they are too wide.

The prior is scaled with them: ``a_ij = (alpha + n_ij) / L``. That keeps the
posterior mean equal to the point matrix the engine already uses (same
``alpha`` on the raw counts), so the bands are centred on the published
projections, and only the concentration (the certainty) drops by L.

Heuristic tilts
---------------
The engine tilts the anchor row with FRED, credit, curve and sentiment
signals. Those are judgement, not data, so the bands carry estimation
uncertainty in P around them: each draw's anchor row is scaled entry by entry
by ``adjusted_row / static_anchor_row`` and renormalised (see
``tilt_anchor_rows``), and then the same decaying blend toward the untilted
matrix runs per draw.
"""
from __future__ import annotations

import math

import numpy as np

K = 4
QUAD_KEYS = ("Q1", "Q2", "Q3", "Q4")

DEFAULT_DRAWS = 10_000
DEFAULT_LEVEL = 0.95
DEFAULT_EFFECTIVE_SAMPLE_FACTOR = 2.0  # bootstrap-calibrated; see module docstring
DEFAULT_SEED = 0
DEFAULT_DECAY_TAU = 5.0


# --------------------------------------------------------------------------
# Estimation
# --------------------------------------------------------------------------
def transition_counts(states, k: int = K) -> np.ndarray:
    """Count transitions i -> j in an ordered sequence of states 0..k-1."""
    s = np.asarray(states, dtype=int)
    if s.ndim != 1 or len(s) < 2:
        raise ValueError("need a 1-D sequence of at least two states")
    if s.min() < 0 or s.max() >= k:
        raise ValueError(f"states must lie in 0..{k - 1}")
    counts = np.zeros((k, k))
    np.add.at(counts, (s[:-1], s[1:]), 1.0)
    return counts


def posterior_params(counts, alpha: float = 0.35,
                     effective_sample_factor: float = DEFAULT_EFFECTIVE_SAMPLE_FACTOR) -> np.ndarray:
    """Dirichlet parameters ``a_ij = (alpha + n_ij) / L`` for every row."""
    if effective_sample_factor <= 0:
        raise ValueError("effective_sample_factor must be positive")
    if alpha <= 0:
        raise ValueError("alpha must be positive")
    return (np.asarray(counts, dtype=float) + alpha) / float(effective_sample_factor)


def posterior_mean(a: np.ndarray) -> np.ndarray:
    return a / a.sum(axis=1, keepdims=True)


def sample_matrices(a: np.ndarray, n_draws: int = DEFAULT_DRAWS,
                    seed: int | None = DEFAULT_SEED) -> np.ndarray:
    """Draw P^(m) from the row-wise Dirichlet posterior. Shape (M, K, K)."""
    rng = np.random.default_rng(seed)
    k = a.shape[0]
    draws = np.empty((n_draws, k, k))
    for i in range(k):
        draws[:, i, :] = rng.dirichlet(a[i], size=n_draws)
    # Gamma draws with tiny shapes can underflow to exact zeros; keep every
    # row a valid distribution.
    draws /= draws.sum(axis=2, keepdims=True)
    return draws


# --------------------------------------------------------------------------
# Forecasts
# --------------------------------------------------------------------------
def tilt_anchor_rows(draws: np.ndarray, anchor: int, static_row, adjusted_row) -> np.ndarray:
    """Return a copy of the draws with the engine's tilt applied to the anchor row.

    Each entry is scaled by ``adjusted_row / static_row`` and the row is
    renormalised per draw. Since ``E[row_m] = static_row``, the expected
    tilted row is exactly ``adjusted_row`` before renormalisation; a quad the
    tilts drove to 0 stays at 0 in every draw, and no clipping is needed.

    (An additive shift ``row_m + adjusted_row - static_row`` clipped at 0 was
    tried first. Clipping biases it upward wherever the tilt reaches 0: on the
    live engine a quad the point projection puts at 0% came out at ~3.5%.)
    """
    static_row = np.asarray(static_row, dtype=float)
    adjusted_row = np.asarray(adjusted_row, dtype=float)
    ratio = np.divide(adjusted_row, static_row,
                      out=np.zeros_like(adjusted_row), where=static_row > 0)
    tilted = draws.copy()
    row = tilted[:, anchor, :] * ratio[None, :]
    sums = row.sum(axis=1, keepdims=True)
    bad = sums[:, 0] <= 0
    row[bad] = draws[bad, anchor, :]
    sums[bad] = 1.0
    tilted[:, anchor, :] = row / sums
    return tilted


def blended_paths(draws: np.ndarray, tilted: np.ndarray, anchor: int, max_h: int,
                  decay_tau: float = DEFAULT_DECAY_TAU) -> np.ndarray:
    """Week-by-week projection per draw. Shape (max_h, M, K).

    Mirrors the engine: ``P_step = a(n) * P_adj + (1 - a(n)) * P_static``
    with ``a(n) = exp(-(n - 1) / tau)``, starting from the anchor state.
    """
    m, k, _ = draws.shape
    v = np.zeros((m, k))
    v[:, anchor] = 1.0
    path = np.empty((max_h, m, k))
    for n in range(1, max_h + 1):
        w = math.exp(-(n - 1) / decay_tau)
        p_step = w * tilted + (1.0 - w) * draws
        v = np.einsum("mk,mkj->mj", v, p_step)
        path[n - 1] = v
    return path


def summarize_paths(path: np.ndarray, level: float = DEFAULT_LEVEL) -> dict:
    """Mean, quantile band and modal share per horizon. Arrays are (H, K)."""
    q = (1.0 - level) / 2.0
    k = path.shape[2]
    modal = path.argmax(axis=2)  # (H, M)
    return {
        "mean": path.mean(axis=1),
        "lo": np.quantile(path, q, axis=1),
        "hi": np.quantile(path, 1.0 - q, axis=1),
        "p_most_likely": np.stack([(modal == j).mean(axis=1) for j in range(k)], axis=1),
    }


def projection_bands(counts, anchor: int, adjusted_row, horizons,
                     alpha: float = 0.35,
                     effective_sample_factor: float = DEFAULT_EFFECTIVE_SAMPLE_FACTOR,
                     n_draws: int = DEFAULT_DRAWS, level: float = DEFAULT_LEVEL,
                     seed: int | None = DEFAULT_SEED,
                     decay_tau: float = DEFAULT_DECAY_TAU):
    """Bands for the engine's projections, ready for the JSON response.

    counts          4x4 raw transition counts (rows = from, 0-based).
    anchor          0-based anchor state the projection starts from.
    adjusted_row    the engine's tilted anchor row (sums to 1).
    horizons        iterable of (weeks, label) pairs, e.g. (4, "4_week").

    Returns ``(bands, meta)``: ``bands[label]`` holds Q1..Q4 ``{mean, lo, hi}``
    and ``p_most_likely``.
    """
    counts = np.asarray(counts, dtype=float)
    a = posterior_params(counts, alpha, effective_sample_factor)
    static_anchor_row = posterior_mean(a)[anchor]

    draws = sample_matrices(a, n_draws, seed)
    tilted = tilt_anchor_rows(draws, anchor, static_anchor_row, adjusted_row)
    horizons = list(horizons)
    max_h = max(h for h, _ in horizons)
    stats = summarize_paths(blended_paths(draws, tilted, anchor, max_h, decay_tau), level)

    bands = {}
    for h, label in horizons:
        i = h - 1
        entry = {
            key: {
                "mean": round(float(stats["mean"][i, j]), 4),
                "lo": round(float(stats["lo"][i, j]), 4),
                "hi": round(float(stats["hi"][i, j]), 4),
            }
            for j, key in enumerate(QUAD_KEYS)
        }
        entry["p_most_likely"] = {
            key: round(float(stats["p_most_likely"][i, j]), 4)
            for j, key in enumerate(QUAD_KEYS)
        }
        bands[label] = entry

    meta = {
        "draws": int(n_draws),
        "level": float(level),
        "effective_sample_factor": float(effective_sample_factor),
        "prior_alpha": float(alpha),
        "seed": seed,
    }
    return bands, meta


# --------------------------------------------------------------------------
# Long run: stationary mix and dwell times
# --------------------------------------------------------------------------
def stationary_draws(draws: np.ndarray) -> np.ndarray:
    """Solve ``pi P = pi``, ``sum(pi) = 1`` for every draw. Shape (M, K).

    Dirichlet draws are strictly positive almost surely, so each P is
    irreducible and aperiodic and pi is unique.
    """
    m, k, _ = draws.shape
    A = np.transpose(draws, (0, 2, 1)) - np.eye(k)  # (P^T - I) pi = 0
    A[:, -1, :] = 1.0                                # swap one equation for sum = 1
    b = np.zeros((m, k, 1))
    b[:, -1, 0] = 1.0
    return np.linalg.solve(A, b)[..., 0]


def expected_dwell(a: np.ndarray) -> np.ndarray:
    """Posterior mean of ``1 / (1 - p_ii)``, the expected stay in each state.

    With ``p_ii ~ Beta(a, b)``, ``b = a_i0 - a_ii``:
    ``E[1 / (1 - p)] = (a + b - 1) / (b - 1)`` for ``b > 1``; infinite otherwise.
    """
    aii = np.diag(a)
    b = a.sum(axis=1) - aii
    out = np.full_like(aii, np.inf, dtype=float)
    ok = b > 1
    out[ok] = (aii[ok] + b[ok] - 1) / (b[ok] - 1)
    return out


def observed_spells(states, k: int = K) -> list:
    """Completed runs per state: ``[{"spells": n, "mean": weeks}, ...]``.

    The run still going at the end of the history is left out (its length
    isn't known yet); the first run is kept, which slightly understates
    lengths if the history starts mid-run.
    """
    s = np.asarray(states, dtype=int)
    lengths = [[] for _ in range(k)]
    start = 0
    for t in range(1, len(s)):
        if s[t] != s[t - 1]:
            lengths[s[t - 1]].append(t - start)
            start = t
    return [{"spells": len(x), "mean": float(np.mean(x)) if x else None} for x in lengths]


def long_run_stats(counts, states=None, alpha: float = 0.35,
                   effective_sample_factor: float = DEFAULT_EFFECTIVE_SAMPLE_FACTOR,
                   n_draws: int = DEFAULT_DRAWS, level: float = DEFAULT_LEVEL,
                   seed: int | None = DEFAULT_SEED) -> dict:
    """Long-run share of each quad and how long a stay lasts, with bands.

    Uses the untilted posterior: the week-to-week adjustments fade within a
    quarter, so the long run is the historical matrix's. ``states`` (0-based)
    adds the observed spell lengths for comparison.

    Dwell is reported as the median and quantiles of ``1 / (1 - p_ii)``
    across draws (the mean is pulled up by rare very sticky draws); the
    closed-form posterior mean is included as ``dwell_mean``.
    """
    a = posterior_params(np.asarray(counts, dtype=float), alpha, effective_sample_factor)
    draws = sample_matrices(a, n_draws, seed)
    q = (1.0 - level) / 2.0
    pi = stationary_draws(draws)
    stay = np.einsum("mii->mi", draws)
    dwell = 1.0 / np.clip(1.0 - stay, 1e-12, None)
    dwell_mean = expected_dwell(a)
    spells = observed_spells(states) if states is not None else [None] * K

    out = {}
    for j, key in enumerate(QUAD_KEYS):
        entry = {
            "share": {
                "mean": round(float(pi[:, j].mean()), 4),
                "lo": round(float(np.quantile(pi[:, j], q)), 4),
                "hi": round(float(np.quantile(pi[:, j], 1.0 - q)), 4),
            },
            "dwell_weeks": {
                "median": round(float(np.median(dwell[:, j])), 1),
                "lo": round(float(np.quantile(dwell[:, j], q)), 1),
                "hi": round(float(np.quantile(dwell[:, j], 1.0 - q)), 1),
                "mean": round(float(dwell_mean[j]), 1) if np.isfinite(dwell_mean[j]) else None,
            },
        }
        sp = spells[j]
        if sp is not None:
            entry["observed_spells"] = {
                "count": sp["spells"],
                "mean_weeks": round(sp["mean"], 1) if sp["mean"] is not None else None,
            }
        out[key] = entry
    return out


# --------------------------------------------------------------------------
# Calibration against logged predictions
# --------------------------------------------------------------------------
BAND_CHECK_MIN_N = 8


def band_check(rows, min_n: int = BAND_CHECK_MIN_N, level: float = DEFAULT_LEVEL) -> dict:
    """Compare how often each quad actually happened with its logged bands.

    A band is a range for a probability, while each outcome is a single quad,
    so one prediction can't be "inside" or "outside" its band. The check is in
    aggregate over the scored predictions of one horizon. For quad j:

      predicted  mean of the logged point probabilities p_i
      realized   share of predictions whose target landed in quad j
      range      predicted -/+ sqrt(band_part^2 + noise^2), where band_part is
                 the distance from predicted to the mean logged lo (or hi) and
                 noise = z * sqrt(sum p_i (1 - p_i)) / n is the binomial
                 spread of a share of n outcomes.

    Under a well-calibrated model the realized share falls inside the range
    about ``level`` of the time. Weekly predictions at 4 and 8 weeks overlap,
    so their outcomes are correlated and ``noise`` understates the spread: a
    miss there is weaker evidence than it looks.

    rows: mappings with prob_q1..4, lo_q1..4, hi_q1..4 and actual_quadrant
    (1..4). Rows missing a band or an outcome are skipped.
    """
    from statistics import NormalDist

    z = NormalDist().inv_cdf(0.5 + level / 2.0)
    usable = []
    for r in rows:
        try:
            actual = r["actual_quadrant"]
            vals = [(float(r[f"prob_q{q}"]), float(r[f"lo_q{q}"]), float(r[f"hi_q{q}"]))
                    for q in range(1, K + 1)]
        except (KeyError, TypeError, ValueError):
            continue
        if actual not in (1, 2, 3, 4):
            continue
        usable.append((int(actual), vals))

    n = len(usable)
    out = {"n": n, "min_n": int(min_n), "level": float(level)}
    if n < min_n:
        out["status"] = "collecting"
        return out

    quads = {}
    inside_count = 0
    for j in range(K):
        p = np.array([v[j][0] for _, v in usable])
        lo = np.array([v[j][1] for _, v in usable])
        hi = np.array([v[j][2] for _, v in usable])
        predicted = float(p.mean())
        realized = float(np.mean([a == j + 1 for a, _ in usable]))
        noise = z * float(np.sqrt(np.sum(p * (1.0 - p)))) / n
        down = float(np.hypot(max(predicted - lo.mean(), 0.0), noise))
        up = float(np.hypot(max(hi.mean() - predicted, 0.0), noise))
        r_lo = max(0.0, predicted - down)
        r_hi = min(1.0, predicted + up)
        inside = r_lo - 1e-9 <= realized <= r_hi + 1e-9
        inside_count += int(inside)
        quads[QUAD_KEYS[j]] = {
            "predicted": round(predicted, 4),
            "realized": round(realized, 4),
            "lo": round(r_lo, 4),
            "hi": round(r_hi, 4),
            "inside": bool(inside),
        }
    out.update(status="ok", inside=inside_count, quads=quads)
    return out


# --------------------------------------------------------------------------
# Validation: moving-block bootstrap
# --------------------------------------------------------------------------
def block_bootstrap_paths(states, anchor: int, max_h: int, block_len: int = 13,
                          n_boot: int = 2_000, alpha: float = 0.35,
                          seed: int | None = DEFAULT_SEED, k: int = K) -> np.ndarray:
    """Untilted projections from matrices fitted to block-bootstrapped histories.

    Resamples the transition sequence in overlapping blocks of ``block_len``
    transitions, so the dependence between neighbouring labels survives.
    Each replicate is fitted with the engine's raw-count smoothing (no
    effective-sample scaling) and projected from ``anchor``.
    Returns (max_h, n_boot, K), the same layout as ``blended_paths``.
    """
    s = np.asarray(states, dtype=int)
    pairs = np.stack([s[:-1], s[1:]], axis=1)  # transitions
    n = len(pairs)
    if n < block_len:
        raise ValueError("history shorter than one block")
    rng = np.random.default_rng(seed)
    n_blocks = int(math.ceil(n / block_len))
    starts = rng.integers(0, n - block_len + 1, size=(n_boot, n_blocks))
    offsets = np.arange(block_len)
    mats = np.empty((n_boot, k, k))
    for b in range(n_boot):
        idx = (starts[b][:, None] + offsets[None, :]).ravel()[:n]
        sample = pairs[idx]
        c = np.zeros((k, k))
        np.add.at(c, (sample[:, 0], sample[:, 1]), 1.0)
        c += alpha
        mats[b] = c / c.sum(axis=1, keepdims=True)
    v = np.zeros((n_boot, k))
    v[:, anchor] = 1.0
    path = np.empty((max_h, n_boot, k))
    for h in range(max_h):
        v = np.einsum("mk,mkj->mj", v, mats)
        path[h] = v
    return path


def band_widths(path: np.ndarray, horizons, level: float = DEFAULT_LEVEL) -> dict:
    """Interval width (hi - lo) per quad for each horizon in weeks."""
    q = (1.0 - level) / 2.0
    out = {}
    for h in horizons:
        lo = np.quantile(path[h - 1], q, axis=0)
        hi = np.quantile(path[h - 1], 1.0 - q, axis=0)
        out[h] = hi - lo
    return out
