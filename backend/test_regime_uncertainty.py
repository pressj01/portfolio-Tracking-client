"""Credible bands around the Quad regime projections.

The bands come from a row-wise Dirichlet posterior on the transition counts,
scaled down by the 13-week label overlap, with the engine's tilt and decaying
blend applied per draw. These tests check the sampler against its exact Beta
marginals, the band shape, the effect of the effective-sample factor, and
that the endpoint adds ``projection_bands`` without moving ``projections``.
"""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as app_module  # noqa: E402
import database  # noqa: E402
import regime_uncertainty as ru  # noqa: E402

HORIZONS = [(1, "1_week"), (2, "2_week"), (4, "4_week"), (8, "8_week"), (13, "13_week")]

# Sticky weekly counts shaped like the real engine's (~1,000 transitions,
# mostly self-transitions).
COUNTS = np.array([
    [310, 18, 4, 16],
    [20, 260, 14, 6],
    [3, 12, 120, 9],
    [15, 6, 10, 177],
], dtype=float)


def _simulate(P, T, s0=0, seed=1):
    rng = np.random.default_rng(seed)
    s = [s0]
    for _ in range(T - 1):
        s.append(rng.choice(len(P), p=P[s[-1]]))
    return np.array(s)


class SamplerTests(unittest.TestCase):
    def test_counts(self):
        c = ru.transition_counts([0, 0, 1, 1, 2, 0])
        self.assertEqual(c.sum(), 5)
        self.assertEqual(c[0, 0], 1)
        self.assertEqual(c[0, 1], 1)
        self.assertEqual(c[2, 0], 1)

    def test_posterior_mean_matches_point_matrix(self):
        # Scaling prior and counts together keeps the engine's point estimate.
        a = ru.posterior_params(COUNTS, alpha=0.35, effective_sample_factor=13)
        smoothed = COUNTS + 0.35
        point = smoothed / smoothed.sum(axis=1, keepdims=True)
        np.testing.assert_allclose(ru.posterior_mean(a), point, atol=1e-12)

    def test_sampler_matches_beta_marginal(self):
        c = np.zeros((4, 4))
        c[0] = [6, 3, 2, 1]
        a = ru.posterior_params(c, alpha=0.5, effective_sample_factor=1)
        d = ru.sample_matrices(a, 200_000, seed=3)
        a0 = a[0].sum()
        for j in range(4):
            x = d[:, 0, j]
            mean = a[0, j] / a0
            var = a[0, j] * (a0 - a[0, j]) / (a0 ** 2 * (a0 + 1))
            self.assertAlmostEqual(x.mean(), mean, delta=2e-3)
            self.assertAlmostEqual(x.var(), var, delta=5e-4)

    def test_draws_are_distributions(self):
        a = ru.posterior_params(COUNTS, 0.35, 13)
        d = ru.sample_matrices(a, 2_000, seed=1)
        self.assertTrue(np.all(d >= 0))
        np.testing.assert_allclose(d.sum(axis=2), 1.0, atol=1e-12)


class BandTests(unittest.TestCase):
    def setUp(self):
        self.anchor = 1
        a = ru.posterior_params(COUNTS, 0.35, 13)
        self.static_row = ru.posterior_mean(a)[self.anchor]
        # A tilt like the engine's: pull 8pp out of "stay" into Q3/Q4.
        shift = np.array([0.0, -0.08, 0.06, 0.02])
        self.adjusted_row = self.static_row + shift

    def _bands(self, **kw):
        kw.setdefault("n_draws", 20_000)
        return ru.projection_bands(COUNTS, self.anchor, self.adjusted_row, HORIZONS, **kw)

    def test_h1_mean_equals_posterior_mean_anchor_row(self):
        # Untilted: E[e_s P] = e_s E[P] exactly, so only Monte Carlo error.
        bands, _ = ru.projection_bands(COUNTS, self.anchor, self.static_row, HORIZONS, n_draws=20_000)
        mean1 = [bands["1_week"][k]["mean"] for k in ru.QUAD_KEYS]
        np.testing.assert_allclose(mean1, self.static_row, atol=3e-3)

    def test_h1_mean_tracks_adjusted_anchor_row(self):
        # Tilted: each draw is renormalised after scaling, which moves the
        # mean by a second-order amount (~0.5pp for this fairly strong tilt).
        bands, _ = self._bands()
        mean1 = [bands["1_week"][k]["mean"] for k in ru.QUAD_KEYS]
        np.testing.assert_allclose(mean1, self.adjusted_row, atol=1e-2)

    def test_bands_contain_mean_and_sum_to_one(self):
        bands, meta = self._bands()
        self.assertEqual(meta["draws"], 20_000)
        self.assertEqual(meta["effective_sample_factor"], ru.DEFAULT_EFFECTIVE_SAMPLE_FACTOR)
        for _, label in HORIZONS:
            entry = bands[label]
            means = [entry[k]["mean"] for k in ru.QUAD_KEYS]
            self.assertAlmostEqual(sum(means), 1.0, delta=1e-3)
            self.assertAlmostEqual(sum(entry["p_most_likely"].values()), 1.0, delta=1e-3)
            for k in ru.QUAD_KEYS:
                self.assertLessEqual(entry[k]["lo"], entry[k]["mean"] + 1e-9)
                self.assertLessEqual(entry[k]["mean"], entry[k]["hi"] + 1e-9)
                self.assertGreaterEqual(entry[k]["lo"], 0.0)
                self.assertLessEqual(entry[k]["hi"], 1.0)

    def test_every_draw_path_sums_to_one(self):
        a = ru.posterior_params(COUNTS, 0.35, 13)
        d = ru.sample_matrices(a, 2_000, seed=2)
        tilted = ru.tilt_anchor_rows(d, self.anchor, self.static_row, self.adjusted_row)
        np.testing.assert_allclose(tilted.sum(axis=2), 1.0, atol=1e-12)
        path = ru.blended_paths(d, tilted, self.anchor, 13)
        np.testing.assert_allclose(path.sum(axis=2), 1.0, atol=1e-10)

    def test_quad_tilted_to_zero_stays_zero(self):
        adjusted = self.static_row.copy()
        adjusted[0] = 0.0
        adjusted /= adjusted.sum()
        bands, _ = ru.projection_bands(COUNTS, self.anchor, adjusted, HORIZONS, n_draws=5_000)
        self.assertEqual(bands["1_week"]["Q1"]["mean"], 0.0)
        self.assertEqual(bands["1_week"]["Q1"]["hi"], 0.0)

    def test_same_seed_same_numbers(self):
        self.assertEqual(self._bands(n_draws=2_000)[0], self._bands(n_draws=2_000)[0])

    def test_effective_sample_scaling_widens_by_sqrt_L(self):
        L = 13
        wide, _ = self._bands(effective_sample_factor=L)
        narrow, _ = self._bands(effective_sample_factor=1)
        for label in ("1_week", "4_week"):
            # Q2 is the anchor's stay probability, well away from 0 and 1.
            w = wide[label]["Q2"]["hi"] - wide[label]["Q2"]["lo"]
            n = narrow[label]["Q2"]["hi"] - narrow[label]["Q2"]["lo"]
            ratio = w / n
            self.assertGreater(ratio, 0.75 * np.sqrt(L), label)
            self.assertLess(ratio, 1.25 * np.sqrt(L), label)


class BlockBootstrapTests(unittest.TestCase):
    def test_bootstrap_paths_are_distributions(self):
        P = np.array([
            [0.90, 0.04, 0.02, 0.04],
            [0.05, 0.88, 0.05, 0.02],
            [0.02, 0.06, 0.86, 0.06],
            [0.05, 0.02, 0.04, 0.89],
        ])
        s = _simulate(P, 600)
        path = ru.block_bootstrap_paths(s, anchor=int(s[-1]), max_h=13, n_boot=300)
        self.assertEqual(path.shape, (13, 300, 4))
        np.testing.assert_allclose(path.sum(axis=2), 1.0, atol=1e-10)
        widths = ru.band_widths(path, (4, 13))
        self.assertTrue(np.all(widths[4] >= 0))


def _synthetic_prices(seed=7, years=8):
    """Daily closes for SPY, XLI, TIP, IEF with drifting regimes, so the
    13-week growth and inflation scores cross zero in both directions."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-02", periods=252 * years)
    t = np.arange(len(idx))
    g_drift = 0.0012 * np.sin(2 * np.pi * t / 330)
    i_drift = 0.0006 * np.sin(2 * np.pi * t / 470 + 1.0)
    spy = 100 * np.exp(np.cumsum(g_drift + rng.normal(0, 0.008, len(t))))
    xli = 80 * np.exp(np.cumsum(g_drift + rng.normal(0, 0.009, len(t))))
    ief = 100 * np.exp(np.cumsum(rng.normal(0, 0.002, len(t))))
    tip = ief * np.exp(np.cumsum(i_drift + rng.normal(0, 0.001, len(t))))
    close = pd.DataFrame({"SPY": spy, "XLI": xli, "TIP": tip, "IEF": ief}, index=idx)
    close.columns = pd.MultiIndex.from_product([["Close"], close.columns])
    return close


class QuadrantEndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db_path = self.tmp.name
        conn = self._get_connection()
        database.ensure_tables_exist(conn)
        conn.commit()
        conn.close()

        self._orig_get_connection = app_module.get_connection
        self._orig_testing = app_module.app.testing
        self._orig_db_init = getattr(app_module.app, "_db_initialized", False)
        app_module.get_connection = self._get_connection
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self._reset_cache()
        self.client = app_module.app.test_client()
        prices = _synthetic_prices()
        self.patches = [
            patch.object(app_module.fred_provider, "active_key", return_value=None),
            patch.object(app_module, "_chunked_yf_download", return_value=prices),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self._reset_cache()
        app_module.get_connection = self._orig_get_connection
        app_module.app.testing = self._orig_testing
        app_module.app._db_initialized = self._orig_db_init
        try:
            Path(self.db_path).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _reset_cache():
        app_module._quadrant_cache.update(data=None, timestamp=0, fred_key_hash=None)

    def _post(self):
        self._reset_cache()
        response = self.client.post("/api/macro/quadrant", json={})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:500])
        return response.get_json()

    def test_returns_bands_and_leaves_projections_unchanged(self):
        with_bands = self._post()
        with patch.object(ru, "projection_bands", side_effect=RuntimeError("off")):
            without_bands = self._post()

        self.assertEqual(with_bands["projections"], without_bands["projections"])
        self.assertIsNone(without_bands["projection_bands"])

        bands = with_bands["projection_bands"]
        meta = with_bands["projection_bands_meta"]
        self.assertEqual(set(bands), set(with_bands["projections"]))
        self.assertEqual(meta["draws"], 10_000)
        self.assertEqual(meta["level"], 0.95)
        self.assertEqual(meta["effective_sample_factor"], ru.DEFAULT_EFFECTIVE_SAMPLE_FACTOR)
        self.assertEqual(meta["seed"], 0)

        for label, point in with_bands["projections"].items():
            entry = bands[label]
            self.assertEqual(set(entry), {"Q1", "Q2", "Q3", "Q4", "p_most_likely"})
            for q in ("Q1", "Q2", "Q3", "Q4"):
                self.assertLessEqual(entry[q]["lo"], entry[q]["mean"])
                self.assertLessEqual(entry[q]["mean"], entry[q]["hi"])
        # At one week the band mean is the tilted anchor row, i.e. the point
        # projection, up to Monte Carlo error.
        for q in ("Q1", "Q2", "Q3", "Q4"):
            self.assertAlmostEqual(bands["1_week"][q]["mean"],
                                   with_bands["projections"]["1_week"][q], delta=0.01)

    def test_predictions_still_logged_from_point_projections(self):
        data = self._post()
        conn = self._get_connection()
        try:
            row = conn.execute(
                "SELECT prob_q1, prob_q2, prob_q3, prob_q4 FROM regime_predictions WHERE horizon = '4_week'"
            ).fetchone()
        finally:
            conn.close()
        p = data["projections"]["4_week"]
        self.assertEqual([row["prob_q1"], row["prob_q2"], row["prob_q3"], row["prob_q4"]],
                         [p["Q1"], p["Q2"], p["Q3"], p["Q4"]])


if __name__ == "__main__":
    unittest.main()
