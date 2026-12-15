import json
import sqlite3
import tempfile
import unittest
from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
from flask import Flask

import macro_positioning as mp
import schema_migrations
from routes import positioning as route


class WallTests(unittest.TestCase):
    def test_selection_excludes_zero_day_includes_monthly(self):
        result = mp.expirations(["2026-12-01", "2026-12-08", "2026-12-15", "2026-12-18",
                                 "2026-12-31", "2027-03-10"], date(2026, 12, 1))
        self.assertEqual(sorted(result.values()), [7, 14, 17, 30])

    def test_aggregate_and_prior_break(self):
        legs = [(98, -100, .25, 7), (99, -110, .25, 7), (102, 100, .25, 7)]
        books = {"a": (7, legs), "b": (14, [(98, -200, .25, 14), (102, 100, .25, 14)])}
        m = mp.analyze("SPY", 100, 1, books, {"put": {"strike": 101}, "call": {"strike": 105}})
        self.assertEqual(m["put"]["strike"], 98)
        self.assertEqual(m["put"]["change"], -3)
        self.assertEqual(m["call"]["share"], 100)
        self.assertEqual(m["breach"], "Below prior put")
        self.assertLess(m["band"][0], 100)
        self.assertLess(m["gex"], 0)
        self.assertIsNotNone(m["flip"])
        self.assertIsNone(mp.gamma_flip(100, np.array(legs[:2])))
        with self.assertRaises(ValueError):
            mp.analyze("SPY", 100, 0, {})

    def test_accuracy_uses_sessions_and_excludes_mixed(self):
        report = dict(session="2026-12-24", markets=[dict(symbol="SPY", spot=100)], bias="Bearish")
        scores = mp.accuracy([report, dict(report, bias="Mixed")], {date(2026, 12, 28): 98})
        self.assertEqual(scores[0]["hits"], 1)
        self.assertEqual(scores[0]["count"], 1)
        self.assertEqual(scores[1]["count"], 0)

    def test_open_interest_walls_rank_contracts_not_gamma(self):
        # 99 is closest to spot so it carries the most gamma; 90 has the most contracts.
        books = {"a": (7, [(99, -100, .2, 7), (90, -900, .2, 7), (101, 50, .2, 7), (110, 80, .2, 7)])}
        m = mp.analyze("SPY", 100, 0, books, {"put": {"strike": 99}, "call": {"strike": 101},
                                             "oi": {"put": {"strike": 95}, "call": {"strike": 99}}})
        self.assertEqual((m["put"]["strike"], m["oi"]["put"]["strike"]), (99, 90))
        self.assertEqual((m["call"]["strike"], m["oi"]["call"]["strike"]), (101, 110))
        self.assertEqual(m["oi"]["put"]["contracts"], 900)
        self.assertEqual(m["oi"]["put"]["change"], -5)
        self.assertEqual(m["oi"]["breach"], "Above prior call")

    def test_wall_horizon_is_where_half_the_weight_expires(self):
        # Put wall at 95: 100 contracts expire in 7 days, 300 in 30 days.
        books = {"2026-12-08": (7, [(95, -100, .2, 7), (105, 50, .2, 7)]),
                 "2026-12-31": (30, [(95, -300, .2, 30), (105, 50, .2, 30)])}
        m = mp.analyze("SPY", 100, 0, books)
        self.assertEqual((m["oi"]["put"]["good_through"], m["oi"]["put"]["days"]), ("2026-12-31", 30))
        self.assertEqual(m["oi"]["put"]["nearest"], 25.0)
        # Gamma weights the near expiry far more, so the gamma wall is a shorter-dated signal.
        self.assertLessEqual(m["put"]["days"], m["oi"]["put"]["days"])
        self.assertEqual(m["oi"]["call"]["days"], 7)  # 50/50 split: half is gone after the first

    def test_wall_accuracy_pairs_walls_and_needs_full_window(self):
        market = dict(symbol="SPY", spot=100, put={"strike": 99}, call={"strike": 103},
                      oi={"put": {"strike": 95}, "call": {"strike": 103}})
        old = dict(session="2026-12-24", markets=[market, dict(market, symbol="QQQ", oi=None)])
        # Next session is 12-28: low 98.8 tests both 99 floors, close 98.9 breaks gamma only.
        bars = {"SPY": {date(2026, 12, 28): (98.8, 100.5, 98.9)}}
        rows = {(r["horizon"], r["side"], r["kind"]): r for r in mp.wall_accuracy([old], bars)}
        gamma, oi = rows[1, "floor", "gamma"], rows[1, "floor", "oi"]
        self.assertEqual((gamma["count"], gamma["held"], gamma["tested"]), (1, 0, 1))
        self.assertEqual((oi["count"], oi["held"], oi["tested"], oi["tested_held"]), (1, 1, 0, 0))
        self.assertEqual((gamma["distance"], oi["distance"]), (1.0, 5.0))
        self.assertEqual(rows[1, "ceiling", "gamma"]["same"], 1)
        self.assertEqual(rows[5, "floor", "gamma"]["count"], 0)  # window not complete yet


class RouteTests(unittest.TestCase):
    def setUp(self):
        db = tempfile.TemporaryDirectory()
        self.addCleanup(db.cleanup)
        self.db = db.name + "/sample.db"
        conn = sqlite3.connect(self.db)
        schema_migrations.MIGRATIONS[3].apply(conn)
        conn.close()
        app = Flask(__name__)
        route.register_routes(app)
        self.client = app.test_client()
        self.url = "/api/macro/positioning"
        route._cache.clear()
        self.addCleanup(route._cache.clear)
        for mocker in (patch.object(route, "get_connection", lambda: sqlite3.connect(self.db)),
                       patch.object(route, "eastern_now", return_value=datetime(2026, 12, 11, 17)),
                       patch.object(route.yf, "Ticker")):
            mocked = mocker.start()
            self.addCleanup(mocker.stop)
        self.ticker = mocked.return_value
        self.ticker.history.return_value = pd.DataFrame(
            {"Close": [95, 96, 97, 98, 99, 100]}, index=pd.bdate_range(end="2026-12-11", periods=6))
        self.ticker.options = ["2026-12-18", "2026-12-24", "2027-01-08"]
        frame = pd.DataFrame(dict(strike=[99, 101], impliedVolatility=[.2, .2], openInterest=[10, 20]))
        self.ticker.option_chain.return_value = SimpleNamespace(calls=frame, puts=frame)

    def test_failed_automatic_close_waits_without_blocking_manual_refresh(self):
        self.ticker.options = []
        self.assertEqual(self.client.post(self.url, json={"collect": True}).status_code, 503)
        self.assertTrue(self.client.post(self.url, json={"collect": True}).get_json()["skipped"])
        self.assertEqual(self.client.post(self.url, json={"force": True}).status_code, 503)

    def test_close_recorded_once_and_offline_fallback(self):
        response = self.client.post(self.url, json={"collect": True}).get_json()
        self.assertTrue(response["recorded"])
        self.assertEqual(len(response["markets"]), 4)
        self.assertTrue(self.client.post(self.url, json={"collect": True}).get_json()["skipped"])
        self.ticker.options = []
        stale = self.client.post(self.url, json={"force": True}).get_json()
        self.assertTrue(stale["stale"])
        self.assertNotIn("profile", stale["markets"][0])
        self.assertIn("oi", stale["markets"][0])

    def test_open_interest_added_to_close_saved_without_it(self):
        self.client.post(self.url, json={"collect": True})
        conn = sqlite3.connect(self.db)
        report = json.loads(conn.execute("SELECT report FROM option_positioning_daily").fetchone()[0])
        gamma_put = report["markets"][0]["put"]
        for m in report["markets"]:
            m.pop("oi")
        with conn:
            conn.execute("UPDATE option_positioning_daily SET report=?", (json.dumps(report),))
        response = self.client.post(self.url, json={"force": True}).get_json()
        self.assertIn("wall_accuracy", response)
        report = json.loads(conn.execute("SELECT report FROM option_positioning_daily").fetchone()[0])
        conn.close()
        self.assertTrue(all(m["oi"] for m in report["markets"]))
        self.assertEqual(report["markets"][0]["put"], gamma_put)

    def test_no_capture_outside_close_and_no_fabricated_data(self):
        with patch.object(route, "eastern_now", return_value=datetime(2026, 12, 13, 17)):
            self.assertTrue(self.client.post(self.url, json={"collect": True}).get_json()["skipped"])
        self.ticker.history.assert_not_called()
        self.ticker.options = []
        self.assertEqual(self.client.post(self.url, json={}).status_code, 503)
