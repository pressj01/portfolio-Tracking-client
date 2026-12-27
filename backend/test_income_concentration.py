import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import database
import income_concentration


class IncomeConcentrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.conn = sqlite3.connect(self.tmp.name)
        self.conn.row_factory = sqlite3.Row
        database.ensure_tables_exist(self.conn)
        self.conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (1, 'Owner')")
        self.conn.execute("INSERT OR IGNORE INTO profiles (id, name) VALUES (2, 'Other')")
        rows = [
            # ticker, profile, description, quantity, value, income, frequency
            ("SPYI", 1, "NEOS S&P 500 High Income ETF", 100, 5000, 600, "M"),
            ("SPYI", 2, "NEOS S&P 500 High Income ETF", 10, 500, 60, "M"),
            ("QQQI", 1, "NEOS Nasdaq-100 High Income ETF", 50, 2500, 350, "M"),
            ("KGLD", 1, "Kurv Gold Enhanced Income ETF", 20, 1000, 120, "W"),
            ("KGLD", 2, "Kurv Gold Enhanced Income ETF", 5, 250, 30, "M"),
            ("JNJ", 1, "JOHNSON & JOHNSON", 10, 1500, 50, "Q"),
            ("DX", 1, "DYNEX CAP INC REIT", 10, 130, 20, "M"),
            ("ZZQX", 1, "ZZQX UNLISTED OPPORTUNITIES ETF", 10, 300, 40, "M"),
            ("CEPI", 1, "Rex Crypto Equity Prem Income ETF", 10, 200, 30, "M"),
            ("BNDI", 1, "Bond premium income fund", 10, 100, 5, "M"),
            ("SOLD", 1, "Closed position", 0, 0, 0, "M"),
        ]
        for ticker, pid, desc, qty, value, income, freq in rows:
            self.conn.execute(
                """INSERT INTO all_account_info
                   (ticker, profile_id, description, quantity, current_value,
                    estim_payment_per_year, div_frequency)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (ticker, pid, desc, qty, value, income, freq))
        self.conn.execute(
            "INSERT OR REPLACE INTO fund_issuers (issuer_key, label, match_pattern) VALUES ('neos', 'NEOS Investments', 'neos')")
        self.conn.execute(
            "INSERT OR REPLACE INTO fund_issuers (issuer_key, label, match_pattern) VALUES ('kurv', 'Kurv Investment Management', 'kurv')")
        self.conn.execute(
            "INSERT OR REPLACE INTO fund_issuer_map (fund_ticker, issuer_key, source) VALUES ('SPYI', 'neos', 'manual')")
        self.conn.execute(
            "INSERT OR REPLACE INTO fund_holdings_meta (fund_ticker, status, security_type) VALUES ('JNJ', 'self', 'EQUITY')")
        # Yahoo fund families the app already saved: one new, one an issuer it knows.
        self.conn.execute(
            """INSERT INTO market_data_cache (cache_key, source, ticker, kind, fetched_at, payload)
               VALUES ('yahoo:info:CEPI', 'yahoo', 'CEPI', 'info', '2026-12-27', '{"fundFamily": "Rex"}')""")
        self.conn.execute(
            """INSERT INTO market_data_cache (cache_key, source, ticker, kind, fetched_at, payload)
               VALUES ('yahoo:info:BNDI', 'yahoo', 'BNDI', 'info', '2026-12-27', '{"fundFamily": "Neos Funds"}')""")
        self.conn.commit()
        # Never reach the network from a test.
        self.live = []
        self._orig_live = income_concentration._live_family
        income_concentration._live_family = lambda t: self.live.append(t) or None

    def tearDown(self):
        income_concentration._live_family = self._orig_live
        self.conn.close()
        Path(self.tmp.name).unlink(missing_ok=True)

    def test_income_issuer_and_frequency_per_ticker(self):
        result = income_concentration.build_income_concentration(self.conn, [1])
        rows = {r["ticker"]: r for r in result["positions"]}
        self.assertNotIn("SOLD", rows)
        # Only the selected portfolio: SPYI's account 2 lot is left out.
        self.assertEqual(rows["SPYI"]["income"], 600)
        self.assertEqual(result["annual_income"], 600 + 350 + 120 + 50 + 20 + 40 + 30 + 5)
        self.assertEqual([r["ticker"] for r in result["positions"]][:2], ["SPYI", "QQQI"])

        self.assertEqual(rows["SPYI"]["issuer"], "NEOS Investments")
        self.assertEqual(rows["SPYI"]["issuer_source"], "recorded")
        self.assertEqual(rows["QQQI"]["issuer"], "NEOS Investments")
        self.assertEqual(rows["QQQI"]["issuer_source"], "name")
        self.assertEqual(rows["KGLD"]["issuer"], "Kurv Investment Management")
        self.assertEqual(rows["JNJ"]["issuer_source"], "company")
        self.assertEqual(rows["DX"]["issuer_source"], "company")
        # Every fund gets an issuer. Yahoo's saved family first, matched to a
        # known issuer where it can be; the fund's own name as a last resort.
        self.assertEqual(rows["CEPI"]["issuer"], "Rex")
        self.assertEqual(rows["CEPI"]["issuer_source"], "fund family")
        self.assertEqual(rows["BNDI"]["issuer"], "NEOS Investments")
        self.assertEqual(rows["ZZQX"]["issuer"], "ZZQX UNLISTED (from the fund name)")
        self.assertEqual(rows["ZZQX"]["issuer_source"], "fund name")
        self.assertEqual(self.live, ["ZZQX"], "only the fund with nothing saved is looked up live")

        self.assertEqual(rows["SPYI"]["frequency"], "M")
        self.assertEqual(rows["KGLD"]["frequency"], "W")
        self.assertEqual(rows["JNJ"]["frequency"], "Q")

    def test_sector_splits_cover_each_position(self):
        result = income_concentration.build_income_concentration(self.conn, [1])
        for row in result["positions"]:
            # With no sector data cached every position is wholly unclassified.
            self.assertAlmostEqual(sum(row["sectors"].values()), 1.0, places=4)
        self.assertTrue(result["sector_cache_empty"])

    def test_whole_scope_when_no_profiles_given(self):
        result = income_concentration.build_income_concentration(self.conn, None)
        rows = {r["ticker"]: r for r in result["positions"]}
        self.assertEqual(rows["SPYI"]["income"], 660)
        # Accounts that disagree on frequency show as mixed.
        self.assertEqual(rows["KGLD"]["frequency"], "MIXED")
        self.assertEqual(rows["KGLD"]["income"], 150)


if __name__ == "__main__":
    unittest.main()
