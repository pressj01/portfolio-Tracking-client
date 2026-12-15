from datetime import date
from unittest.mock import patch

import macro_history as mh


def _meta(**extra):
    return {**dict(id="TEST", name="Test series", kind="pct", about="About it."), **extra}


def test_every_section_has_unique_series_and_rates_comes_first():
    ids = [meta["id"] for _, _, metas in mh.SECTIONS for meta in metas]
    assert len(ids) == len(set(ids)) == 21
    assert mh.SECTION_IDS[0] == mh.DEFAULT_SECTION == "rates"
    assert all(meta["kind"] in {"pct", "index", "usd_bn"} for _, _, metas in mh.SECTIONS for meta in metas)


def test_monthly_averages_and_year_over_year():
    daily = [(date(2025, 1, 2), 1.0), (date(2025, 1, 20), 3.0), (date(2025, 2, 3), 5.0)]
    assert mh.monthly_averages(daily) == [(date(2025, 1, 1), 2.0), (date(2025, 2, 1), 5.0)]

    monthly = [(date(2024, 3, 1), 100.0), (date(2025, 2, 1), 102.0), (date(2025, 3, 1), 103.0)]
    assert mh.year_over_year(monthly) == [(date(2025, 3, 1), 3.0000000000000027)]


def test_build_series_uses_monthly_points_ending_with_the_latest_reading():
    obs = [(date(2025, 12, 1), 4.0), (date(2025, 12, 31), 4.2),
           (date(2026, 11, 3), 3.8), (date(2026, 11, 28), 3.6),
           (date(2026, 12, 2), 3.5), (date(2026, 12, 11), 3.4)]
    s = mh.build_series(_meta(), obs)

    assert s["latest"] == 3.4
    assert s["latest_date"] == "2026-12-11"
    assert s["first_date"] == "2025-12-01"
    assert (s["low"], s["high"]) == (3.4, 4.2)
    # December 2026 is still under way: its average is replaced by the latest reading.
    assert s["points"] == [["2025-12-01", 4.1], ["2026-11-01", 3.7], ["2026-12-11", 3.4]]
    # A year before 2026-12-11, the last reading on or before 2025-12-11 was 4.0.
    assert s["change_1y"] == -0.6
    # One year of history: no 10, 20 or 50-year averages.
    assert s["averages"] == {"10": None, "20": None, "50": None}


def test_averages_cover_only_the_years_the_history_spans():
    obs = [(date(year, month, 1), float(year - 1990)) for year in range(1990, 2027) for month in range(1, 13)]
    obs = [o for o in obs if o[0] <= date(2026, 12, 1)]
    s = mh.build_series(_meta(), obs)
    assert s["averages"]["50"] is None  # history starts 1990
    # Ten years back from Dec 2026 starts Dec 2016: Dec 2016 (26) plus 2017-2026 (27..36), 12 months each.
    expected_10 = (26 + sum(range(27, 37)) * 12) / 121
    assert abs(s["averages"]["10"] - round(expected_10, 4)) < 1e-9
    assert s["averages"]["20"] is not None


def test_billions_conversion_and_yoy_transform():
    walcl = mh.build_series(_meta(kind="usd_bn", to_bn=0.001), [(date(2026, 12, 9), 6_740_000.0)])
    assert walcl["latest"] == 6740.0

    cpi = mh.build_series(_meta(transform="yoy"), [(date(2025, 11, 1), 300.0), (date(2026, 11, 1), 309.0)])
    assert cpi["latest"] == 3.0
    assert cpi["latest_date"] == "2026-11-01"
    assert cpi["frequency_note"] == "year over year"


def test_empty_history_returns_a_card_without_numbers():
    s = mh.build_series(_meta(), [])
    assert s["latest"] is None and s["points"] == []


def test_load_section_asks_for_a_key_when_none_is_set():
    with patch.object(mh.fred_provider, "active_key", return_value=None):
        out = mh.load_section("credit")
    assert out["fred_key_required"] is True
    assert out["section"] == "credit"
    assert [s["id"] for s in out["sections"]] == mh.SECTION_IDS


def test_load_section_falls_back_to_rates_and_keeps_a_stale_copy_on_failure():
    mh._cache.clear()
    meta = mh.section_meta("economy")[2][0]
    with patch.object(mh.fred_provider, "active_key", return_value="k"), \
         patch.object(mh, "_download", return_value=[(date(2026, 11, 1), 4.0)]):
        first = mh.load_section("economy")
    assert first["series"][0]["latest"] == 4.0

    with patch.object(mh.fred_provider, "active_key", return_value="k"), \
         patch.object(mh, "_download", side_effect=OSError("offline")):
        again = mh.load_section("economy", force=True)
    stale = next(s for s in again["series"] if s["id"] == meta["id"])
    assert stale["stale"] is True and again["errors"] == []

    with patch.object(mh.fred_provider, "active_key", return_value=None):
        assert mh.load_section("nonsense")["section"] == "rates"
    mh._cache.clear()
