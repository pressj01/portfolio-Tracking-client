"""A direction signal's Z keeps its sign: above zero only when accelerating.

Growth and inflation are scored by their direction of change (for example
the 3-month change in YoY growth). Measuring that against its historical
median instead of zero let a slowdown smaller than usual score positive, so
the quadrant read "growth up" while the card beside it said Decelerating.
"""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app  # noqa: E402


def _z(series, transform):
    center, spread = app._fred_z_basis(series, transform)
    return (float(series.iloc[-1]) - center) / spread


class DirectionZTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(5)
        # A history that usually decelerates hard (median about -2) ...
        values = list(rng.normal(-2.0, 0.5, 120))
        # ... and a latest reading that is slowing, but less than usual.
        values.append(-0.5)
        self.series = pd.Series(values, index=pd.period_range("2010-01", periods=121, freq="M").to_timestamp())

    def test_slowing_less_than_usual_still_scores_negative(self):
        for transform in app.FRED_DIRECTION_TRANSFORMS:
            with self.subTest(transform=transform):
                self.assertLess(_z(self.series, transform), 0)

    def test_accelerating_scores_positive(self):
        series = self.series.copy()
        series.iloc[-1] = 0.4
        self.assertGreater(_z(series, "yoy_accel"), 0)

    def test_zero_change_scores_zero(self):
        series = self.series.copy()
        series.iloc[-1] = 0.0
        self.assertEqual(_z(series, "yoy_accel"), 0.0)

    def test_level_series_still_measured_from_its_mean(self):
        series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
        center, spread = app._fred_z_basis(series, "level")
        self.assertEqual(center, 3.0)
        self.assertAlmostEqual(spread, float(series.std()))


if __name__ == "__main__":
    unittest.main()
