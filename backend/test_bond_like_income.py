"""Bond-like income funds (CSHI, autocallables such as CAIE) are judged as bonds.

CSHI holds T-bills with a far out-of-the-money SPX put spread; CAIE holds a
ladder of autocallable notes paying fixed coupons. Both are held in place of
bonds, but CAIE was a covered-call fund to the safety score and non-income
equity to the cash-flow scenarios, and CSHI's thesis was marked Broken for NAV
dips of a fraction of a percent in a year it finished ahead of SGOV.
"""
import datetime as dt
import unittest
from unittest.mock import patch

import pandas as pd

import cash_flow
import dividend_safety
import nav_assessment_service
import nav_auto_guidance

CAIE_NAME = "CALAMOS US EQ AUTOCALLABLE INCOME ETF"


def _monthly(years):
    dates = pd.date_range(end=pd.Timestamp(dt.date.today()), periods=years * 12, freq="ME")
    return pd.Series([0.3] * len(dates), index=dates)


class AutocallableGuidanceTest(unittest.TestCase):
    def test_autocallable_fund_gets_a_t_bill_reference_not_a_covered_call_label(self):
        guide = nav_auto_guidance.infer_guidance("CAIE", {
            "description": CAIE_NAME,
            "security_profile": {"category": "Derivative Income", "quote_type": "ETF"},
        })
        self.assertEqual(guide["family"], "Autocallable income (bond-like)")
        self.assertEqual(guide["suggestion"], "SGOV")
        self.assertEqual(guide["screen_strategy"]["kind"], "capital_review")
        self.assertIn(guide["family"], nav_assessment_service.BOND_LIKE_FAMILIES)

    def test_covered_call_funds_are_unchanged(self):
        guide = nav_auto_guidance.infer_guidance("ABCD", {
            "description": "ACME S&P 500 COVERED CALL ETF",
            "security_profile": {"category": "Derivative Income", "quote_type": "ETF"},
        })
        self.assertEqual(guide["screen_strategy"]["kind"], "covered_call")


class BondLikeErosionTest(unittest.TestCase):
    def _row(self, family, gap):
        return {
            "metrics": {"capital_change_rate": -0.0054},
            "capital_status": "declined",
            "reference_result": {"status": "available", "capital_gap_rate": gap},
            "reference": {"fit": "Exposure reference", "warning": None},
            "persistence": {"qualifying_quarters": 2},
            "guidance": {"family": family},
        }

    def test_bond_like_fund_that_kept_up_with_its_reference_is_not_flagged(self):
        # CSHI: NAV down 0.16% and 0.54% in two quarters, 0.58% ahead of SGOV after payouts.
        self.assertFalse(nav_assessment_service.verified_erosion_candidate(
            self._row("Fixed income / short maturity", 0.0058)))

    def test_bond_like_fund_that_fell_behind_its_reference_is_still_flagged(self):
        self.assertTrue(nav_assessment_service.verified_erosion_candidate(
            self._row("Autocallable income (bond-like)", -0.02)))

    def test_bond_like_fund_that_kept_pace_reads_as_no_concern(self):
        row = dict(self._row("Fixed income / short maturity", 0.0058), nav_erosion_scope="auto")
        finding = nav_assessment_service.fund_finding(row)
        self.assertEqual(finding["tone"], "ok")
        self.assertEqual(finding["label"], "NAV declined — kept pace with reference")
        behind = nav_assessment_service.fund_finding(dict(self._row("Fixed income / short maturity", -0.01),
                                                          nav_erosion_scope="auto"))
        self.assertEqual(behind["tone"], "warn")

    def test_other_funds_are_flagged_even_when_ahead_of_their_reference(self):
        self.assertTrue(nav_assessment_service.verified_erosion_candidate(
            self._row("Broad equity with income overlay", 0.0058)))


class BondLikeSafetyTest(unittest.TestCase):
    def _score(self, ticker, info, dividends, holding=None):
        tk = type("T", (), {"info": info, "dividends": dividends})()
        with patch.object(dividend_safety.market_data, "ticker", return_value=tk), \
                patch.object(dividend_safety.yahoo_gateway, "fetch",
                             side_effect=lambda kind, symbol, producer, **kw: (producer(), {})), \
                patch.object(dividend_safety.yahoo_gateway, "call", side_effect=lambda fn, **kw: fn()):
            return dividend_safety._build_payload(ticker, holding or {"current_annual_yield": 0.15})

    def test_autocallable_is_scored_as_bond_like_income(self):
        payload = self._score("CAIE", {"quoteType": "ETF", "longName": "Calamos US Equity Autocallable Income ETF",
                                       "category": "Derivative Income"}, _monthly(2))
        self.assertEqual(payload["score_model"], "bond_like")
        self.assertEqual(payload["bond_like_kind"], "autocallable")
        self.assertEqual(payload["risk_level"], "Low")
        self.assertIn("Coupons stop if the index closes below the notes' barrier", payload["risk_reasons"])
        self.assertNotIn("NAV erosion versus benchmark is expected for option strategies", payload["risk_reasons"])

    def test_cshi_is_scored_as_bond_like_income(self):
        payload = self._score("CSHI", {"quoteType": "ETF", "longName": "NEOS Enhanced Income 1-3 Month T-Bill ETF"},
                              _monthly(3), {"current_annual_yield": 0.048})
        self.assertEqual(payload["score_model"], "bond_like")
        self.assertEqual(payload["safety_score"], 92)
        self.assertEqual(payload["risk_reasons"], [])

    def test_covered_call_funds_keep_the_option_income_model(self):
        payload = self._score("SPYI", {"quoteType": "ETF", "longName": "NEOS S&P 500 High Income ETF"}, _monthly(3))
        self.assertEqual(payload["score_model"], "option_income")


class BondLikeCashFlowTest(unittest.TestCase):
    def test_bond_like_income_uses_the_fixed_income_scenario(self):
        self.assertEqual(cash_flow.classify_holding_scenario_type(
            {"ticker": "CAIE", "description": CAIE_NAME, "annual_income": 500, "value": 3300}), "fixed_income")
        self.assertEqual(cash_flow.classify_holding_scenario_type(
            {"ticker": "CSHI", "description": "NEOS ENHANCED INCOME 1-3MONTH T-BILL ETF"}), "fixed_income")
        self.assertEqual(cash_flow.classify_holding_scenario_type(
            {"ticker": "SPYI", "description": "NEOS S&P 500 HIGH INCOME ETF"}), "option_income")


if __name__ == "__main__":
    unittest.main()
