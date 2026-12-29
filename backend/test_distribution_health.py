"""Distribution health: is each option-income fund and CEF earning its payout?

All tickers, prices and payouts here are made up.
"""

import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import distribution_health as dh  # noqa: E402

TODAY = date(2026, 6, 30)


def _monthly(amounts, end=TODAY, close=10.0):
    """Monthly regular payouts ending at ``end``, oldest first."""
    n = len(amounts)
    return [{"date": (end - timedelta(days=round(365.25 / 12 * (n - 1 - i)))).isoformat(), "amount": a,
             "close": close, "special": False} for i, a in enumerate(amounts)]


def _prices(start_price, end_price, years=4, end=TODAY):
    """Daily closes moving in a straight line (weekdays only)."""
    days = []
    d = end - timedelta(days=round(365.25 * years))
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    step = (end_price - start_price) / (len(days) - 1)
    return {d: start_price + step * i for i, d in enumerate(days)}


def _analysis(events, last_day=TODAY, **extra):
    base = {"status": "ok", "price_date": last_day.isoformat(), "events": events,
            "history_start": (last_day - timedelta(days=4 * 365)).isoformat(),
            "frequency": "Monthly", "ttm_yield": 10.0, "latest": 10.0,
            "latest_amount": events[-1]["amount"], "latest_date": events[-1]["date"], "payout_trend": 0.0}
    base.update(extra)
    return base


class PayoutTests(unittest.TestCase):
    def test_ttm_change_compares_two_years(self):
        events = _monthly([0.10] * 12 + [0.08] * 12)
        start = (TODAY - timedelta(days=740)).isoformat()
        self.assertAlmostEqual(dh.payout_change(events, TODAY, start), -20.0, places=6)

    def test_ttm_change_needs_two_years(self):
        start = (TODAY - timedelta(days=600)).isoformat()
        self.assertIsNone(dh.payout_change(_monthly([0.1] * 18), TODAY, start))

    def test_fixed_payer_cuts_are_counted(self):
        events = _monthly([0.10] * 10 + [0.09] * 8 + [0.085] * 6)
        cuts = dh.cut_summary(events, TODAY)
        self.assertFalse(cuts["variable"])
        self.assertEqual(cuts["cuts"], 2)
        self.assertEqual(cuts["largest_cut_pct"], -10.0)

    def test_small_monthly_wobble_is_variable_not_cuts(self):
        # Changes a few percent every month, never repeating: not a fixed payer.
        amounts = [0.40, 0.38, 0.41, 0.37, 0.39, 0.42, 0.36, 0.40, 0.38, 0.41, 0.39, 0.37]
        cuts = dh.cut_summary(_monthly(amounts), TODAY)
        self.assertTrue(cuts["variable"])
        self.assertIsNone(cuts["cuts"])

    def test_variable_payer_is_not_scored_for_cuts(self):
        amounts = [0.30, 0.18, 0.41, 0.22, 0.35, 0.15, 0.28, 0.40, 0.19, 0.33, 0.25, 0.37]
        cuts = dh.cut_summary(_monthly(amounts), TODAY)
        self.assertTrue(cuts["variable"])
        self.assertIsNone(cuts["cuts"])


class PriceWindowTests(unittest.TestCase):
    def test_flat_price_total_return_equals_reinvested_yield(self):
        prices = _prices(10.0, 10.0, years=2)
        events = _monthly([0.1] * 12)
        r = dh.price_window_returns(prices, events, TODAY, 1)
        self.assertAlmostEqual(r["price_change"], 0.0, places=6)
        self.assertAlmostEqual(r["distribution_yield"], 12.0, delta=0.1)
        # Reinvesting 1% a month compounds to a little more than 12%.
        self.assertAlmostEqual(r["total_return"], (1.01 ** 12 - 1) * 100, delta=0.15)

    def test_window_longer_than_history_is_none(self):
        self.assertIsNone(dh.price_window_returns(_prices(10, 10, years=2), _monthly([0.1] * 12), TODAY, 3))


class AssessTests(unittest.TestCase):
    def test_young_fund_uses_actual_return_and_payouts_since_first_close(self):
        start = TODAY - timedelta(days=150)
        prices = {start: 10.0, TODAY: 9.6}
        events = _monthly([1.0])
        analysis = _analysis(events, history_start=start.isoformat(), ttm_yield=None)
        out = dh.assess_fund("option_income", analysis, prices)
        self.assertEqual(out["status"], "watch")
        self.assertIsNone(out["ttm_yield"])
        self.assertIsNone(out["ttm_change"])
        self.assertEqual(out["windows"], [{
            "label": "Since first close", "source": "price", "start": start.isoformat(),
            "end": TODAY.isoformat(), "days": 150, "price_change": -4.0,
            "total_return": 5.6, "distribution_yield": 10.0, "coverage": 0.56, "paid_from_capital": 4.4,
        }])
        self.assertIn("150 days", out["reasons"][0])

        cef = dh.assess_fund("cef", analysis, prices, {"distribution_rate_nav": 10.0})
        self.assertEqual(cef["status"], "watch")
        self.assertEqual(cef["windows"][0]["source"], "price")

    def test_short_window_needs_two_closes_and_a_payout_after_the_first_close(self):
        start = TODAY - timedelta(days=14)
        events = _monthly([0.1], end=start)
        analysis = _analysis(events, history_start=start.isoformat(), ttm_yield=None)
        for prices in ({start: 10.0}, {start: 10.0, TODAY: 10.0}):
            out = dh.assess_fund("option_income", analysis, prices)
            self.assertEqual(out["status"], "unknown")
            self.assertEqual(out["windows"], [])

    def test_etf_losing_capital_is_uncovered(self):
        # Pays 12% a year while the price falls by a third over three years.
        prices = _prices(15.0, 10.0, years=4)
        events = _monthly([0.1] * 40)
        out = dh.assess_fund("option_income", _analysis(events), prices)
        self.assertEqual(out["status"], "uncovered")
        three = out["windows"][-1]
        self.assertEqual(three["label"], "3Y")
        self.assertLess(three["coverage"], dh.UNCOVERED_BELOW)
        self.assertGreater(three["paid_from_capital"], 0)

    def test_etf_with_steady_price_is_covered(self):
        out = dh.assess_fund("option_income", _analysis(_monthly([0.1] * 40)), _prices(10.0, 10.5, years=4))
        self.assertEqual(out["status"], "covered")
        self.assertEqual(out["windows"][-1]["paid_from_capital"], 0.0)

    def test_cef_uses_nav_figures_and_unii(self):
        cef = {"distribution_rate_nav": 8.0, "return_on_nav_1y": 9.0, "return_on_nav_5y": 7.0,
               "unii_per_share": -0.05, "premium_discount": -6.5, "is_managed_distribution": True}
        out = dh.assess_fund("cef", _analysis(_monthly([0.1] * 30)), {}, cef)
        self.assertEqual([w["label"] for w in out["windows"]], ["1Y", "5Y"])
        self.assertTrue(all(w["source"] == "nav" for w in out["windows"]))
        self.assertEqual(out["windows"][-1]["coverage"], 0.88)
        self.assertEqual(out["status"], "watch")
        self.assertTrue(any("UNII" in r for r in out["reasons"]))
        self.assertTrue(out["cef"]["managed_distribution"])

    def test_big_payout_cut_is_uncovered_even_if_returns_cover(self):
        events = _monthly([0.10] * 12 + [0.07] * 12)
        out = dh.assess_fund("option_income", _analysis(events), _prices(10.0, 11.0, years=3))
        self.assertEqual(out["status"], "uncovered")
        self.assertTrue(any("down 30%" in r for r in out["reasons"]))

    def test_missing_history_is_unknown(self):
        out = dh.assess_fund("cef", {"status": "unavailable", "message": "No market price history returned."})
        self.assertEqual(out["status"], "unknown")

    def test_summary_counts_and_income(self):
        s = dh.summarize([{"status": "covered", "annual_income": 100},
                          {"status": "uncovered", "annual_income": 40.5},
                          {"status": "uncovered", "annual_income": 9.5}])
        self.assertEqual((s["covered"], s["uncovered"], s["watch"]), (1, 2, 0))
        self.assertEqual(s["income"]["uncovered"], 50.0)


class EndpointTests(unittest.TestCase):
    def setUp(self):
        import app as app_module
        import database

        self.app = app_module
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        conn = self._conn()
        database.ensure_tables_exist(conn)
        conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (1, 'Owner')")
        for t, desc, qty in (("AAAA", "Made Up Option Income ETF", 10), ("BBBB", "Made Up Muni Fund", 5),
                             ("CCCC", "Made Up Stock", 3), ("DDDD", "Sold Option Income ETF", 0)):
            conn.execute(
                """INSERT INTO all_account_info (ticker, profile_id, description, quantity, current_value,
                   estim_payment_per_year) VALUES (?, 1, ?, ?, 1000, 100)""", (t, desc, qty))
        conn.commit()
        conn.close()
        self._orig = (app_module.get_connection, app_module.app.testing,
                      getattr(app_module.app, "_db_initialized", False))
        app_module.get_connection = self._conn
        app_module.app.testing = True
        app_module.app._db_initialized = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        self.app.get_connection, self.app.app.testing, self.app.app._db_initialized = self._orig
        try:
            Path(self.tmp.name).unlink(missing_ok=True)
        except PermissionError:
            pass

    def _conn(self):
        conn = sqlite3.connect(self.tmp.name)
        conn.row_factory = sqlite3.Row
        return conn

    def test_holdings_schedule_precedes_sparse_yahoo_history(self):
        conn = self._conn()
        conn.execute("UPDATE all_account_info SET div_frequency = 'W', div_frequency_locked = 1 WHERE ticker = 'AAAA'")
        conn.execute("UPDATE all_account_info SET div_frequency = 'Weekly' WHERE ticker = 'BBBB'")
        conn.execute("UPDATE all_account_info SET div_frequency = NULL WHERE ticker = 'CCCC'")
        # A larger, unlocked position in another account must not override the lock.
        conn.execute("INSERT INTO all_account_info (ticker, profile_id, quantity, div_frequency) "
                     "VALUES ('AAAA', 2, 100, 'M')")
        conn.commit()
        conn.close()
        market = {
            "prices": [{"date": (TODAY - timedelta(days=i)).isoformat(), "close": 10}
                       for i in range(40, -1, -1)],
            "distributions": [{"date": (TODAY - timedelta(days=i)).isoformat(), "amount": 0.1}
                              for i in (28, 14, 0)],
            "distributions_complete": True, "corporate_actions_resolved": True, "provider": "Yahoo",
        }
        with patch.object(self.app, "_cef_row_map", return_value={}), \
             patch.object(self.app, "_income_fund_kind", return_value="option_income"), \
             patch.object(self.app, "_nav_screen_market_history", return_value=market), \
             patch.object(self.app, "_distribution_market_end", return_value=TODAY):
            rows, _ = self.app._distribution_health_rows([1, 2])
        self.assertEqual({r["ticker"]: r["frequency"] for r in rows},
                         {"AAAA": "Weekly", "BBBB": "Weekly", "CCCC": "Biweekly"})

    def test_saved_frequency_survives_missing_prices_or_payouts(self):
        conn = self._conn()
        conn.execute("UPDATE all_account_info SET div_frequency = 'Q' WHERE ticker = 'AAAA'")
        conn.execute("UPDATE all_account_info SET div_frequency = 'W' WHERE ticker = 'BBBB'")
        conn.execute("UPDATE all_account_info SET div_frequency = NULL WHERE ticker = 'CCCC'")
        conn.commit()
        conn.close()
        no_payouts = {"prices": [{"date": TODAY.isoformat(), "close": 10}],
                      "distributions_complete": True, "corporate_actions_resolved": True}
        with patch.object(self.app, "_cef_row_map", return_value={}), \
             patch.object(self.app, "_income_fund_kind", return_value="option_income"), \
             patch.object(self.app, "_nav_screen_market_history",
                          side_effect=lambda t, *_: no_payouts if t == "AAAA" else None), \
             patch.object(self.app, "_distribution_market_end", return_value=TODAY):
            rows, _ = self.app._distribution_health_rows([1])
        self.assertEqual({r["ticker"]: r.get("frequency") for r in rows},
                         {"AAAA": "Quarterly", "BBBB": "Weekly", "CCCC": None})
        self.assertTrue(all(r["status"] == "unknown" for r in rows))

    def test_reports_only_held_cefs_and_option_income_funds(self):
        prices = _prices(10.0, 10.0, years=3)
        market = {"prices": [{"date": d.isoformat(), "close": c} for d, c in prices.items()],
                  "distributions": [{"date": e["date"], "amount": e["amount"]} for e in _monthly([0.1] * 30)],
                  "distributions_complete": True, "corporate_actions_resolved": True, "provider": "test"}

        young_prices = _prices(10.0, 10.0, years=0.5)
        young_market = {**market,
                        "prices": [{"date": d.isoformat(), "close": c} for d, c in young_prices.items()],
                        "distributions": market["distributions"][-5:]}

        def kind(ticker, info, name, cef_universe=None):
            if ticker in (cef_universe or {}):
                return "cef"
            return "option_income" if "Option Income" in name else "other"

        cef_rows = {"BBBB": {"distribution_rate_nav": 6.0, "return_on_nav_1y": 7.0, "return_on_nav_3y": 6.5}}
        today = date.today()

        def cef_connect(path, cache_key):
            self.assertIn("/api/v3/distributionhistory/fund/BBBB/", path)
            return {"Data": [_src(today - timedelta(days=3), 0.1, income=0.04, roc=0.06)]}
        with patch.object(self.app, "_cef_row_map", return_value=cef_rows), \
             patch.object(self.app, "_classify_fund_kind", side_effect=kind), \
             patch.object(self.app, "_nav_screen_market_history", side_effect=lambda t, *_: young_market if t == "AAAA" else market), \
             patch.object(self.app, "_distribution_market_end", return_value=TODAY), \
             patch.object(self.app, "_cefconnect_json", side_effect=cef_connect) as cef_call, \
             patch.object(self.app, "get_profile_filter", return_value=(1, [1])):
            resp = self.client.get("/api/distribution-health")
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True)[:300])
        data = resp.get_json()
        by_ticker = {f["ticker"]: f for f in data["funds"]}
        self.assertEqual(set(by_ticker), {"AAAA", "BBBB"})
        self.assertEqual(by_ticker["AAAA"]["kind"], "option_income")
        self.assertEqual(by_ticker["AAAA"]["status"], "covered")
        self.assertEqual(by_ticker["AAAA"]["windows"][0]["start"], min(young_prices).isoformat())
        self.assertIsNone(by_ticker["AAAA"]["ttm_yield"])
        self.assertEqual(by_ticker["BBBB"]["kind"], "cef")
        self.assertEqual(by_ticker["BBBB"]["windows"][0]["source"], "nav")
        self.assertEqual(by_ticker["BBBB"]["reported_sources"]["roc_pct"], 60.0)
        self.assertIsNone(by_ticker["AAAA"]["reported_sources"])  # not a CEF: no lookup
        self.assertEqual(cef_call.call_count, 1)
        self.assertEqual(sum(data["summary"][k] for k in ("covered", "watch", "uncovered", "unknown")), 2)
        self.assertEqual(data["summary"]["income"]["covered"], 200.0)
        conn = self._conn()
        try:
            logged = conn.execute("SELECT ticker, status FROM distribution_health_log ORDER BY ticker").fetchall()
        finally:
            conn.close()
        self.assertEqual([tuple(r) for r in logged],
                         [(t, by_ticker[t]["status"]) for t in ("AAAA", "BBBB")])

    def test_daily_sweep_logs_every_profile_once_a_day(self):
        conn = self._conn()
        conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (2, 'Other')")
        conn.execute("""INSERT INTO all_account_info (ticker, profile_id, description, quantity, current_value,
                        estim_payment_per_year) VALUES ('EEEE', 2, 'Other Option Income ETF', 4, 500, 50)""")
        conn.commit()
        conn.close()
        rows = [{"ticker": "AAAA", "status": "watch", "reasons": []},
                {"ticker": "EEEE", "status": "unknown", "reasons": []}]
        state = self.app._distribution_health_sweep_state
        saved = dict(state)
        state.update(running=False, tried=0.0)
        started = []

        class _Now:
            def __init__(self, target, **_):
                self.target = target

            def start(self):
                started.append(True)
                self.target()

        try:
            with patch.object(self.app, "_distribution_health_rows", return_value=(rows, TODAY)) as build, \
                 patch.object(self.app.threading, "Thread", _Now), \
                 patch.object(self.app.datetime, "date", wraps=date) as fake_date:
                fake_date.today.return_value = TODAY
                self.assertTrue(self.app._distribution_health_sweep())
                build.assert_called_once_with()  # every profile, not one
                state["tried"] = 0.0
                self.assertFalse(self.app._distribution_health_sweep())  # done today
        finally:
            state.clear()
            state.update(saved)
        self.assertEqual(started, [True])
        conn = self._conn()
        try:
            logged = [tuple(r) for r in conn.execute("SELECT ticker, observed_on, status FROM distribution_health_log")]
        finally:
            conn.close()
        self.assertEqual(logged, [("AAAA", TODAY.isoformat(), "watch")])  # unknown isn't logged


def _src(pay, total, income=None, roc=0.0, lt=None, st=None, ex=None):
    """A made-up CEF Connect distribution-history row."""
    return {"TotDiv": total, "Income": income, "CapitalReturn": roc, "CapitalLT": lt, "CapitalST": st,
            "Special": None, "PayDateDisplay": f"{pay.month}/{pay.day}/{pay.year}",
            "ExDivDateDisplay": ex or f"{pay.month}/{max(pay.day - 10, 1)}/{pay.year}"}


class ReportedSourcesTests(unittest.TestCase):
    def test_last_twelve_months_of_paid_payouts_split_by_source(self):
        rows = [
            _src(TODAY + timedelta(days=20), 0.2, income=0.2),                 # not paid yet
            _src(TODAY - timedelta(days=10), 0.2, income=0.05, roc=0.15),
            _src(TODAY - timedelta(days=40), 0.2, income=0.05, roc=0.15),
            _src(TODAY - timedelta(days=40), 0.2, income=0.05, roc=0.15),      # listed twice
            _src(TODAY - timedelta(days=70), 0.2, lt=0.1, st=0.05, roc=0.0),   # 0.05 not broken out
            _src(TODAY - timedelta(days=400), 0.2, roc=0.2),                   # too old
        ]
        r = dh.reported_sources(rows, TODAY)
        self.assertEqual(r["payments"], 3)
        self.assertAlmostEqual(r["total_per_share"], 0.6)
        self.assertEqual(r["pct"], {"income": 16.7, "lt_gain": 16.7, "st_gain": 8.3, "roc": 50.0, "unspecified": 8.3})
        self.assertEqual(r["roc_pct"], 50.0)
        self.assertEqual(r["last_paid"], (TODAY - timedelta(days=10)).isoformat())
        self.assertEqual(r["first_paid"], (TODAY - timedelta(days=70)).isoformat())

    def test_none_without_a_paid_payout_or_with_junk(self):
        self.assertIsNone(dh.reported_sources([], TODAY))
        self.assertIsNone(dh.reported_sources(None, TODAY))
        self.assertIsNone(dh.reported_sources(
            [_src(TODAY + timedelta(days=5), 0.1, income=0.1), {"TotDiv": "x"}, "junk",
             {**_src(TODAY, 0.1), "PayDateDisplay": "soon"}], TODAY))

    def test_reported_sources_ride_along_without_changing_the_status(self):
        start = TODAY - timedelta(days=365 * 3)
        prices = {start: 10.0, TODAY: 10.0}
        analysis = _analysis(_monthly([0.1] * 36), history_start=start.isoformat())
        sources = dh.reported_sources([_src(TODAY - timedelta(days=5), 0.1, roc=0.1)], TODAY)
        plain = dh.assess_fund("cef", analysis, prices)
        with_sources = dh.assess_fund("cef", analysis, prices, sources=sources)
        self.assertEqual(with_sources["reported_sources"]["roc_pct"], 100.0)
        self.assertIsNone(plain["reported_sources"])
        self.assertEqual(plain["status"], with_sources["status"])
        self.assertEqual(plain["reasons"], with_sources["reasons"])


class StatusLogTests(unittest.TestCase):
    def setUp(self):
        import database
        self.conn = sqlite3.connect(":memory:")
        database.ensure_tables_exist(self.conn)  # baseline schema, then migrations

    def tearDown(self):
        self.conn.close()

    def _log(self, ticker, *readings):
        for days_back, status in readings:
            day = (TODAY - timedelta(days=days_back)).isoformat()
            dh.record_statuses(self.conn, [{"ticker": ticker, "status": status,
                                            "reasons": [f"{ticker} {status} reason"]}], day)

    def test_quality_history_keeps_last_monthly_reading_and_recent_drip(self):
        import json
        from routes.payment_ledger import _quality_history
        day = TODAY.isoformat()
        self._log("ABC", (0, "watch"))
        self._log("XYZ", (0, "covered"))
        self.conn.execute(
            "INSERT INTO drip_score_runs (set_id, run_at, params_json, rows_json) VALUES (1, ?, '{}', ?)",
            (day, json.dumps({"rows": [{"ticker": "ABC", "effective_end": day, "opportunity": 61}]})))
        result = _quality_history(self.conn, [{"ticker": "ABC"}], TODAY)
        self.assertEqual(result["history"]["ABC"][day[:7]]["status"], "watch")
        self.assertNotIn("XYZ", result["history"])
        self.assertEqual(result["drip"]["ABC"]["score"], 61)

    def test_worsening_is_reported_from_the_first_day_of_the_new_status(self):
        self._log("AAAA", (5, "watch"), (4, "watch"), (3, "uncovered"), (1, "uncovered"))
        since = (TODAY - timedelta(days=14)).isoformat()
        self.assertEqual(dh.worsened(self.conn, ["aaaa"], since), [{
            "ticker": "AAAA", "from": "watch", "to": "uncovered",
            "on": (TODAY - timedelta(days=3)).isoformat(), "reasons": ["AAAA uncovered reason"]}])

    def test_improvement_recovery_first_reading_and_old_change_are_not_reported(self):
        self._log("UP", (3, "uncovered"), (1, "watch"))
        self._log("BACK", (4, "covered"), (3, "watch"), (1, "covered"))
        self._log("NEW", (1, "uncovered"))
        self._log("OLD", (40, "covered"), (30, "watch"), (1, "watch"))
        since = (TODAY - timedelta(days=14)).isoformat()
        self.assertEqual(dh.worsened(self.conn, ["UP", "BACK", "NEW", "OLD"], since), [])

    def test_only_held_tickers_and_worst_first(self):
        self._log("WAT", (3, "covered"), (2, "watch"))
        self._log("UNC", (5, "covered"), (4, "uncovered"))
        self._log("SOLD", (3, "covered"), (2, "uncovered"))
        since = (TODAY - timedelta(days=14)).isoformat()
        got = dh.worsened(self.conn, ["WAT", "UNC"], since)
        self.assertEqual([(c["ticker"], c["from"], c["to"]) for c in got],
                         [("UNC", "covered", "uncovered"), ("WAT", "covered", "watch")])

    def test_later_reading_the_same_day_replaces_the_earlier_one(self):
        self._log("AAAA", (2, "covered"), (1, "uncovered"), (1, "watch"))
        rows = self.conn.execute("SELECT status FROM distribution_health_log WHERE ticker='AAAA'").fetchall()
        self.assertEqual([r[0] for r in rows], ["covered", "watch"])


class ShortHistoryMinimumTests(unittest.TestCase):
    def test_fund_under_ninety_days_is_not_judged(self):
        start = TODAY - timedelta(days=60)
        prices = {start: 10.0, TODAY: 9.0}
        analysis = _analysis(_monthly([0.3, 0.3]), history_start=start.isoformat(), ttm_yield=None)
        out = dh.assess_fund("option_income", analysis, prices)
        self.assertEqual(out["status"], "unknown")
        self.assertEqual(out["windows"], [])
        self.assertIn("Only 60 days of prices", out["reasons"][0])
        self.assertIn(str(dh.MIN_SHORT_WINDOW_DAYS), out["reasons"][0])

    def test_fund_at_the_minimum_is_judged(self):
        start = TODAY - timedelta(days=dh.MIN_SHORT_WINDOW_DAYS)
        prices = {start: 10.0, TODAY: 10.0}
        analysis = _analysis(_monthly([0.1, 0.1, 0.1]), history_start=start.isoformat(), ttm_yield=None)
        out = dh.assess_fund("option_income", analysis, prices)
        self.assertNotEqual(out["status"], "unknown")
        self.assertEqual(out["windows"][0]["days"], dh.MIN_SHORT_WINDOW_DAYS)


if __name__ == "__main__":
    unittest.main()
