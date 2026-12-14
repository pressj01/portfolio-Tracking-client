"""Band check replay: past weeks rebuilt from what was known at the time.

All labels and scores here are made up.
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
import regime_replay as rr  # noqa: E402
from routes import regime as regime_routes  # noqa: E402


def _history(n=60, seed=3):
    """Weekly dates, quads 1..4 and the scores they came from."""
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    g = 3 * np.sin(t / 6.0) + rng.normal(0, 0.8, n)
    i = 2 * np.sin(t / 9.0 + 1) + rng.normal(0, 0.8, n)
    quads = [1 if a > 0 and b <= 0 else 2 if a > 0 else 3 if b > 0 else 4 for a, b in zip(g, i)]
    dates = pd.date_range("2015-01-02", periods=n, freq="W-FRI")
    return dates, quads, g, i


class ReplayTests(unittest.TestCase):
    def test_one_row_per_week_and_horizon_after_the_minimum_history(self):
        dates, quads, g, i = _history()
        rows = rr.replay_predictions(dates, quads, g, i, min_history=40, n_draws=500,
                                     skip_dates=[dates[45].strftime("%Y-%m-%d")])
        weeks = sorted({r["prediction_date"] for r in rows})
        self.assertEqual(len(weeks), 60 - 40 - 1)
        self.assertEqual(weeks[0], dates[40].strftime("%Y-%m-%d"))
        self.assertNotIn(dates[45].strftime("%Y-%m-%d"), weeks)
        self.assertEqual(len(rows), 3 * len(weeks))
        first = {r["horizon"]: r for r in rows if r["prediction_date"] == weeks[0]}
        self.assertEqual(first["4_week"]["target_date"], dates[44].strftime("%Y-%m-%d"))
        for r in rows:
            probs = [r[f"prob_q{q}"] for q in range(1, 5)]
            self.assertAlmostEqual(sum(probs), 1.0, delta=1e-3)
            for q in range(1, 5):
                self.assertLessEqual(r[f"lo_q{q}"], r[f"hi_q{q}"])

    def test_a_week_uses_nothing_from_later_weeks(self):
        dates, quads, g, i = _history()
        base = rr.replay_predictions(dates, quads, g, i, min_history=40, n_draws=500)
        # Rewrite every label and score after week 50.
        quads2 = quads[:51] + [((q % 4) + 1) for q in quads[51:]]
        g2, i2 = g.copy(), i.copy()
        g2[51:] *= -3
        i2[51:] += 5
        later = rr.replay_predictions(dates, quads2, g2, i2, min_history=40, n_draws=500)
        cut = dates[50].strftime("%Y-%m-%d")
        self.assertEqual([r for r in base if r["prediction_date"] <= cut],
                         [r for r in later if r["prediction_date"] <= cut])
        self.assertNotEqual([r for r in base if r["prediction_date"] > cut],
                            [r for r in later if r["prediction_date"] > cut])

    def test_conditional_row_counts_only_matching_momentum_in_the_anchor_quad(self):
        # Week 8 is in Q1 with growth up 2 over 4 weeks (accelerating) and
        # inflation flat. Week 4 is in Q1 with growth accelerating too, and
        # went to Q2: it counts. Week 6 is in Q1 but matches on neither
        # (growth down, inflation up), so where it went (Q3) doesn't count.
        # Weeks 5 and 7 aren't in Q1.
        regimes = [1, 1, 1, 1, 1, 2, 1, 3, 1]
        g = [0, 0, 0, 0, 2, 0, -2, 0, 4]
        i = [0, 0, 0, 0, 0, 0, 2, 0, 0]
        static = [0.25, 0.25, 0.25, 0.25]
        row, n, w = rr.conditional_anchor_row(regimes, g, i, 8, static)
        self.assertEqual(n, 1)
        self.assertAlmostEqual(w, 1 / 24)
        expected = np.array([0, 1, 0, 0]) * w + np.array(static) * (1 - w)
        np.testing.assert_allclose(row, expected)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        database.ensure_tables_exist(self.conn)

    def tearDown(self):
        self.conn.close()

    def _row(self, day, horizon="1_week"):
        return {"prediction_date": day, "horizon": horizon, "target_date": day,
                **{f"prob_q{q}": 0.25 for q in range(1, 5)},
                **{f"lo_q{q}": 0.1 for q in range(1, 5)},
                **{f"hi_q{q}": 0.4 for q in range(1, 5)}}

    def test_live_rows_are_kept_and_older_replays_replaced(self):
        self.conn.execute(
            """INSERT INTO regime_predictions (prediction_date, horizon, target_date,
               prob_q1, prob_q2, prob_q3, prob_q4) VALUES ('2020-01-10', '1_week', '2020-01-17', 1, 0, 0, 0)""")
        self.assertEqual(rr.store_replay(self.conn, [self._row("2020-01-03"), self._row("2020-01-10")]), 1)
        self.assertEqual(rr.store_replay(self.conn, [self._row("2020-01-17")]), 1)
        rows = self.conn.execute(
            "SELECT prediction_date, source, prob_q1 FROM regime_predictions ORDER BY prediction_date").fetchall()
        self.assertEqual(rows, [("2020-01-10", "live", 1.0), ("2020-01-17", "replay", 0.25)])


class StartReplayTests(unittest.TestCase):
    """The route's one-time background run, with the thread run inline."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        conn = self._conn()
        database.ensure_tables_exist(conn)
        self.dates, self.quads, self.g, self.i = _history()
        for d, q in zip(self.dates, self.quads):
            conn.execute(
                """INSERT INTO regime_history (date, quadrant, prob_q1, prob_q2, prob_q3, prob_q4)
                   VALUES (?, ?, 0.25, 0.25, 0.25, 0.25)""", (d.strftime("%Y-%m-%d"), q))
        # A live prediction for week 50 must survive the replay.
        conn.execute(
            """INSERT INTO regime_predictions (prediction_date, horizon, target_date,
               prob_q1, prob_q2, prob_q3, prob_q4)
               VALUES (?, '1_week', ?, 1, 0, 0, 0)""",
            (self.dates[50].strftime("%Y-%m-%d"), self.dates[51].strftime("%Y-%m-%d")))
        conn.commit()
        conn.close()
        self.patches = [
            patch.object(app_module, "get_connection", self._conn),
            patch.object(regime_routes._app, "get_connection", self._conn),
            patch("threading.Thread", _Inline),
        ]
        orig = rr.replay_predictions
        self.patches.append(patch.object(
            rr, "replay_predictions",
            side_effect=lambda *a, **k: orig(*a, **{**k, "min_history": 40, "n_draws": 500})))
        for p in self.patches:
            p.start()
        regime_routes._regime_replay_state["running"] = False

    def tearDown(self):
        for p in self.patches:
            p.stop()
        try:
            Path(self.tmp.name).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _conn(self):
        conn = sqlite3.connect(self.tmp.name)
        conn.row_factory = sqlite3.Row
        return conn

    def _start(self):
        today = self.dates[-1].strftime("%Y-%m-%d")
        return regime_routes._start_regime_replay(self.dates, self.quads, self.g, self.i, 0.35, 5.0, today)

    def test_runs_once_scores_past_targets_and_expires_the_cache(self):
        app_module._quadrant_cache["timestamp"] = 12345
        self.assertTrue(self._start())
        self.assertEqual(app_module._quadrant_cache["timestamp"], 0)
        self.assertFalse(self._start())  # this version already ran

        conn = self._conn()
        try:
            by_source = dict(conn.execute(
                "SELECT source, COUNT(*) FROM regime_predictions GROUP BY source").fetchall())
            scored = conn.execute(
                """SELECT prediction_date, target_date, actual_quadrant FROM regime_predictions
                   WHERE source = 'replay' AND horizon = '4_week' AND actual_quadrant IS NOT NULL""").fetchall()
            unscored = conn.execute(
                """SELECT COUNT(*) FROM regime_predictions
                   WHERE source = 'replay' AND horizon = '8_week' AND actual_quadrant IS NULL""").fetchone()[0]
            version = conn.execute(
                "SELECT value FROM settings WHERE key = 'regime_replay_version'").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(by_source["live"], 1)
        # 20 replayed weeks, less week 50 (live): 19 weeks x 3 horizons.
        self.assertEqual(by_source["replay"], 19 * 3)
        quad_on = {d.strftime("%Y-%m-%d"): q for d, q in zip(self.dates, self.quads)}
        self.assertEqual(len(scored), 19 - 4)  # the last 4 weeks' targets haven't happened
        for _, target, actual in scored:
            self.assertEqual(actual, quad_on[target])
        self.assertEqual(unscored, 8)
        self.assertEqual(version, str(rr.REPLAY_VERSION))


class _Inline:
    def __init__(self, target=None, **_):
        self.target = target

    def start(self):
        self.target()


if __name__ == "__main__":
    unittest.main()
