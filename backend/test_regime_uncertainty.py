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
from routes import regime as regime_routes  # noqa: E402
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
            # The one-time Band check replay has its own tests (test_regime_replay).
            patch.object(regime_routes, "_start_regime_replay", return_value=False),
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

    def test_bands_logged_with_each_prediction(self):
        data = self._post()
        conn = self._get_connection()
        try:
            rows = {r["horizon"]: r for r in conn.execute("SELECT * FROM regime_predictions")}
        finally:
            conn.close()
        self.assertEqual(set(rows), {"1_week", "4_week", "8_week"})
        for label, row in rows.items():
            band = data["projection_bands"][label]
            for q in range(1, 5):
                self.assertEqual(row[f"lo_q{q}"], band[f"Q{q}"]["lo"])
                self.assertEqual(row[f"hi_q{q}"], band[f"Q{q}"]["hi"])

    def test_band_failure_logs_null_band(self):
        with patch.object(ru, "projection_bands", side_effect=RuntimeError("off")):
            self._post()
        conn = self._get_connection()
        try:
            row = conn.execute(
                "SELECT prob_q1, lo_q1, hi_q4 FROM regime_predictions WHERE horizon = '1_week'"
            ).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row["prob_q1"])
        self.assertIsNone(row["lo_q1"])
        self.assertIsNone(row["hi_q4"])

    def test_band_check_reads_scored_rows(self):
        # Ten made-up scored 1-week predictions from earlier dates, logged
        # with bands, plus one older row without a band that must be ignored.
        conn = self._get_connection()
        try:
            for i in range(10):
                conn.execute(
                    """INSERT INTO regime_predictions
                       (prediction_date, horizon, target_date,
                        prob_q1, prob_q2, prob_q3, prob_q4,
                        lo_q1, lo_q2, lo_q3, lo_q4, hi_q1, hi_q2, hi_q3, hi_q4,
                        actual_quadrant)
                       VALUES (?, '1_week', ?, 0.7, 0.1, 0.1, 0.1,
                               0.6, 0.05, 0.05, 0.05, 0.8, 0.15, 0.15, 0.15, ?)""",
                    (f"2001-01-{i + 1:02d}", f"2001-01-{i + 8:02d}", 1 if i < 7 else 2),
                )
            conn.execute(
                """INSERT INTO regime_predictions
                   (prediction_date, horizon, target_date,
                    prob_q1, prob_q2, prob_q3, prob_q4, actual_quadrant)
                   VALUES ('2000-06-02', '1_week', '2000-06-09', 0.25, 0.25, 0.25, 0.25, 3)"""
            )
            conn.commit()
        finally:
            conn.close()

        checks = self._post()["band_checks"]
        one = checks["1_week"]
        self.assertEqual(one["status"], "ok")
        self.assertEqual(one["n"], 10)
        self.assertAlmostEqual(one["quads"]["Q1"]["realized"], 0.7)
        self.assertAlmostEqual(one["quads"]["Q3"]["realized"], 0.0)
        self.assertEqual(checks["4_week"]["status"], "collecting")
        self.assertEqual(checks["4_week"]["n"], 0)

    def test_long_run_in_response(self):
        lr = self._post()["long_run"]
        self.assertEqual(set(lr), {"Q1", "Q2", "Q3", "Q4"})
        self.assertAlmostEqual(sum(v["share"]["mean"] for v in lr.values()), 1.0, delta=1e-3)
        for v in lr.values():
            self.assertIn("dwell_weeks", v)
            self.assertIn("observed_spells", v)


class LongRunTests(unittest.TestCase):
    P = np.array([
        [0.70, 0.15, 0.05, 0.10],
        [0.10, 0.65, 0.20, 0.05],
        [0.05, 0.10, 0.70, 0.15],
        [0.20, 0.05, 0.10, 0.65],
    ])

    def test_stationary_solves_pi_p(self):
        pi = ru.stationary_draws(self.P[None])[0]
        np.testing.assert_allclose(pi @ self.P, pi, atol=1e-12)
        self.assertAlmostEqual(pi.sum(), 1.0, places=12)

    def test_dwell_closed_form_matches_draws(self):
        c = np.zeros((4, 4))
        c[0] = [6, 3, 2, 1]
        a = ru.posterior_params(c, alpha=0.5, effective_sample_factor=1)
        d = ru.sample_matrices(a, 400_000, seed=5)
        mc = (1 / (1 - d[:, 0, 0])).mean()
        self.assertLess(abs(ru.expected_dwell(a)[0] - mc) / mc, 0.01)

    def test_observed_spells_skip_the_open_run(self):
        # Q1 x3, Q2 x2, Q1 x1, then an unfinished Q4 run.
        sp = ru.observed_spells([0, 0, 0, 1, 1, 0, 3, 3])
        self.assertEqual(sp[0], {"spells": 2, "mean": 2.0})
        self.assertEqual(sp[1], {"spells": 1, "mean": 2.0})
        self.assertEqual(sp[3], {"spells": 0, "mean": None})

    def test_long_run_stats_shape_and_bands(self):
        out = ru.long_run_stats(COUNTS, states=[0, 0, 1, 1, 2], n_draws=4_000)
        self.assertEqual(set(out), set(ru.QUAD_KEYS))
        self.assertAlmostEqual(sum(v["share"]["mean"] for v in out.values()), 1.0, delta=1e-3)
        # Point matrix for comparison: stationary share and 1 / (1 - p_ii).
        smoothed = COUNTS + 0.35
        P_hat = smoothed / smoothed.sum(axis=1, keepdims=True)
        pi_hat = ru.stationary_draws(P_hat[None])[0]
        for j, key in enumerate(ru.QUAD_KEYS):
            share, dwell = out[key]["share"], out[key]["dwell_weeks"]
            self.assertLessEqual(share["lo"], share["mean"])
            self.assertLessEqual(share["mean"], share["hi"])
            self.assertLessEqual(share["lo"], pi_hat[j])
            self.assertGreaterEqual(share["hi"], pi_hat[j])
            self.assertLessEqual(dwell["lo"], dwell["median"])
            self.assertLessEqual(dwell["median"], dwell["hi"])
            self.assertAlmostEqual(dwell["median"], 1 / (1 - P_hat[j, j]), delta=0.15 * dwell["median"])
        self.assertEqual(out["Q1"]["observed_spells"], {"count": 1, "mean_weeks": 2.0})


def _rows(probs, bands, actuals):
    """Logged-prediction rows with the same probabilities and band each time."""
    rows = []
    for a in actuals:
        r = {"actual_quadrant": int(a)}
        for q in range(4):
            r[f"prob_q{q + 1}"] = probs[q]
            r[f"lo_q{q + 1}"] = bands[q][0]
            r[f"hi_q{q + 1}"] = bands[q][1]
        rows.append(r)
    return rows


class BandCheckTests(unittest.TestCase):
    PROBS = [0.4, 0.3, 0.2, 0.1]
    BANDS = [(0.3, 0.5), (0.2, 0.4), (0.12, 0.3), (0.05, 0.18)]

    def test_collecting_until_min_n(self):
        rows = _rows(self.PROBS, self.BANDS, [1] * 7)
        out = ru.band_check(rows)
        self.assertEqual(out["status"], "collecting")
        self.assertEqual(out["n"], 7)
        self.assertEqual(out["min_n"], ru.BAND_CHECK_MIN_N)

    def test_skips_rows_without_band_or_outcome(self):
        rows = _rows(self.PROBS, self.BANDS, [1] * 8)
        rows[0]["lo_q2"] = None
        rows[1]["actual_quadrant"] = None
        self.assertEqual(ru.band_check(rows)["n"], 6)

    def test_outcomes_matching_predictions_land_inside(self):
        # 40 / 30 / 20 / 10 outcomes out of 100: realized equals predicted.
        actuals = [1] * 40 + [2] * 30 + [3] * 20 + [4] * 10
        out = ru.band_check(_rows(self.PROBS, self.BANDS, actuals))
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["inside"], 4)
        for q, p in zip(ru.QUAD_KEYS, self.PROBS):
            self.assertAlmostEqual(out["quads"][q]["realized"], p)
            self.assertLessEqual(out["quads"][q]["lo"], self.BANDS[ru.QUAD_KEYS.index(q)][0])
            self.assertGreaterEqual(out["quads"][q]["hi"], self.BANDS[ru.QUAD_KEYS.index(q)][1])

    def test_overconfident_quad_is_flagged(self):
        # Q4 predicted at 10% (5-18%), but it happens half the time.
        actuals = [1] * 25 + [2] * 15 + [3] * 10 + [4] * 50
        out = ru.band_check(_rows(self.PROBS, self.BANDS, actuals))
        self.assertFalse(out["quads"]["Q4"]["inside"])
        self.assertLess(out["inside"], 4)

    def test_noise_term_alone_covers_about_95_percent(self):
        # Zero-width bands: the range is pure binomial noise, so for outcomes
        # drawn from the predicted probabilities it should cover ~95%.
        rng = np.random.default_rng(11)
        probs = [0.4, 0.3, 0.2, 0.1]
        zero = [(p, p) for p in probs]
        hits, trials = 0, 0
        for _ in range(500):
            actuals = rng.choice(4, size=60, p=probs) + 1
            out = ru.band_check(_rows(probs, zero, actuals))
            hits += out["inside"]
            trials += 4
        coverage = hits / trials
        self.assertGreater(coverage, 0.90)
        self.assertLess(coverage, 0.99)


if __name__ == "__main__":
    unittest.main()
