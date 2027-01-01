from datetime import date
import json
import pytest
from investment_thesis import encode, evaluate

TODAY = date(2025, 1, 31)
ENTRY = dict(id=1, decided="2024-01-31", chosen="XYZ", kind="Purchase",
             thesis=dict(yield_min=8, erosion=True, cut_max=10, coverage_min=100, lag_max=5, benchmark="SPY"))


def history(symbol):
    return dict(distributions_complete=True, corporate_actions_resolved=True,
                prices=[dict(date="2024-01-31", close=100), dict(date="2024-10-01", close=100),
                        dict(date="2025-01-02", close=100),
                        dict(date="2025-01-31", close=120 if symbol == "SPY" else 90)],
                distributions=[] if symbol == "SPY" else [
                    dict(date="2024-10-01", amount=1), dict(date="2025-01-02", amount=.8)])


def test_all_limits_and_inclusive_boundary():
    result = evaluate(ENTRY, (1000, 80), TODAY, history, lambda _: dict(tone="neg", label="Verified erosion"))
    assert result["status"] == "Broken"
    checks = result["checks"]
    assert [c["status"] for c in checks] == ["Met", "Broken", "Broken", "High concern", "Warning", "Broken"]
    assert checks[2]["reading"] == "20.00%"
    assert checks[5]["reading"] == "28.37 pp"


def test_no_holding_or_missing_data():
    assert evaluate(ENTRY, None, TODAY, None, None)["status"] == "Not held"
    for source in [lambda _: None, lambda s: dict(history(s), distributions_complete=False)]:
        result = evaluate(ENTRY, (0, 0), TODAY, source, lambda _: None)
        assert all(c["status"] == "Unavailable" for c in result["checks"])


def test_validate():
    assert json.loads(encode(ENTRY)) == ENTRY["thesis"]
    for rules in [{}, dict(cut_max=101), dict(yield_min=True), dict(lag_max=5, benchmark="xyz"),
                  dict(lag_max=2), dict(coverage_min=float("nan"))]:
        with pytest.raises(ValueError):
            encode(dict(ENTRY, thesis=rules))


@pytest.mark.parametrize("value,status", [
    (100, "Healthy"), (99.99, "Watch"), (80, "Watch"), (79.99, "Needs review"),
    (66.13, "Needs review"), (60, "Needs review"), (59.99, "High concern"), (-1, "High concern"),
])
def test_coverage_levels(value, status):
    from investment_thesis import coverage_level
    assert coverage_level(value, 100) == status
    assert coverage_level(value * 2, 200) == status


def test_coverage_history_and_moderation():
    entry = dict(ENTRY, thesis=dict(coverage_min=100))
    payload = history("XYZ")
    def report():
        return evaluate(entry, (1000, 80), TODAY, lambda _: payload, None)
    # Under three years old: the severe 1-year reading counts one level lighter.
    assert report()["status"] == "Needs review"
    payload["prices"].insert(0, dict(date="2022-01-31", close=50))
    result = report()
    assert [c["status"] for c in result["checks"]] == ["High concern", "Healthy"]
    # A healthy 3-year record decides; the weak year stays on its check.
    assert result["status"] == "Healthy"
    payload["prices"] = payload["prices"][2:]
    assert report()["status"] == "Warning"
    payload["prices"].insert(0, dict(date="2024-01-31", close=50))
    assert [c["status"] for c in report()["checks"]] == ["Healthy", "Warning"]
    assert report()["status"] == "Warning"
    payload["distributions_complete"] = False
    assert report()["status"] == "Unavailable"


@pytest.mark.parametrize("one,three,status", [
    # SPYI: 57% over one year, 110% over three.
    ("High concern", "Healthy", "Healthy"),
    ("Needs review", "Healthy", "Healthy"),
    ("High concern", "Watch", "Needs review"),
    ("Needs review", "Watch", "Watch"),
    ("Watch", "Watch", "Watch"),
    ("Healthy", "Needs review", "Needs review"),
    ("High concern", "High concern", "High concern"),
])
def test_three_year_coverage_outweighs_one_weak_year(one, three, status):
    from investment_thesis import _overall
    checks = [dict(years=1, status=one), dict(years=3, status=three)]
    assert _overall(checks) == status
    assert [c["status"] for c in checks] == [one, three]


def test_one_year_counts_one_level_lighter_for_a_fund_under_three_years_old():
    from investment_thesis import _overall
    # "Warning" on the 3-year check means the fund is too young for one.
    assert _overall([dict(years=1, status="High concern"),
                     dict(years=3, status="Warning")]) == "Needs review"
    assert _overall([dict(years=1, status="Needs review"),
                     dict(years=3, status="Warning")]) == "Watch"
    assert _overall([dict(years=1, status="High concern"),
                     dict(years=3, status="Unavailable")]) == "High concern"
