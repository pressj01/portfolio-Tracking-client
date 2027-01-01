import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app as app_mod  # noqa: F401  registers route modules before ticker_lookup imports
from routes.ticker_lookup import _yieldmax_distribution_rate_pct


class YieldMaxDistributionRateTest(unittest.TestCase):
    def test_reads_the_published_distribution_rate_heading(self):
        html = """
        <div class="elementor-heading-title elementor-size-default">40.25%</div>
        <h2 class="elementor-heading-title elementor-size-default">Distribution Rate*</h2>
        <div class="elementor-heading-title elementor-size-default">-0.26%</div>
        <h2>30-Day SEC Yield**</h2>
        """
        self.assertEqual(_yieldmax_distribution_rate_pct(html), 40.25)

    def test_missing_rate_returns_none(self):
        self.assertIsNone(_yieldmax_distribution_rate_pct("<html></html>"))
