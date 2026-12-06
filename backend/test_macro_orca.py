import pandas as pd
import pytest

import macro_orca as orca


@pytest.fixture
def inputs():
    days = pd.bdate_range("2025-01-02", periods=146)
    yields = pd.Series([4.0] * 126 + [4.2] * 20, index=days)
    spread = pd.Series([1.5] * 126 + [1.49] * 10 + [1.51] * 10, index=days)
    prices = pd.DataFrame({
        ("Close", "HYG"): [100.0] * 126 + [98.0] * 20,
        ("Adj Close", "HYG"): [100.0] * 126 + [102.0] * 20,
        ("Adj Close", "IEF"): [100.0] * 126 + [102.0] * 20,
    }, index=days)
    return prices, {"DGS10": yields, "BAA10Y": spread}


def test_fixed_rule_confirms_on_tenth_reading(inputs):
    prices, fred = inputs
    previous = orca.build_report(prices, {**fred, "BAA10Y": fred["BAA10Y"].iloc[:-1]})["rules"]["fixed"]
    assert previous["confirmed"]["quad"] == 2
    assert previous["raw"]["quad"] == 3
    assert previous["pending_sessions"] == 9
    assert previous["as_of"] == fred["BAA10Y"].index[-2].date().isoformat()

    current = orca.build_report(prices, fred)["rules"]["fixed"]
    assert current["credit_change"] == 1
    assert current["yield_change"] == 20
    assert current["confirmed"] == {"quad": 3, "since": current["as_of"], "changes_last_year": 1}
    assert current["pending_sessions"] == 0
    assert list(current["weekly"].values())[-1]["confirmed"] == 3


def test_confirmation_restarts_after_interruption():
    history, pending = orca._confirm([2] * 10 + [3] * 9 + [2] + [3] * 9)
    assert history[:10] == [None] * 9 + [2]
    assert history[10:] == [2] * 19
    assert pending == 9


def test_price_and_hedged_rules_use_their_own_inputs(inputs):
    prices, fred = inputs
    rules = orca.build_report(prices, fred)["rules"]
    assert rules["orca"]["confirmed"]["quad"] == 3
    assert rules["orca"]["credit_change"] == pytest.approx(-2)
    assert rules["hedged"]["confirmed"]["quad"] == 2
    assert rules["hedged"]["credit_change"] == pytest.approx(1.1)

    partial = orca.build_report(prices.drop(columns=("Adj Close", "IEF")), {"DGS10": fred["DGS10"]})
    assert partial["rules"]["orca"] == rules["orca"]
    assert partial["rules"]["fixed"] is None
    assert partial["rules"]["hedged"] is None


def test_core_cpi_looks_back_by_calendar_month(inputs):
    prices, fred = inputs
    months = pd.date_range("2024-01-01", periods=16, freq="MS")
    cpi = pd.Series(range(100, 116), index=months).drop(months[5])
    report = orca.build_report(prices, {**fred, "CPILFESL": cpi})
    assert report["core_cpi"]["2025-04"]["yoy"] == pytest.approx((115 / 103 - 1) * 100)
    assert report["core_cpi"]["2025-04"]["three_months_prior"] == pytest.approx(12)


def test_route_handles_missing_key_and_refreshes_cached_results(monkeypatch, inputs):
    import app as backend

    prices, fred = inputs
    calls = []
    key = None

    def fetch_series(series_id, api_key, start):
        calls.append((series_id, api_key))
        return fred.get(series_id, pd.Series(dtype=float)).to_frame("value")

    monkeypatch.setattr(backend, "_orca_cache", {"data": None, "expires": 0, "fred_key_hash": None})
    monkeypatch.setattr(backend.fred_provider, "active_key", lambda: key)
    monkeypatch.setattr(backend, "_fetch_fred_series", fetch_series)
    monkeypatch.setattr(backend, "_chunked_yf_download", lambda *args, **kwargs: prices)
    with backend.app.test_request_context(json={}):
        assert backend.macro_orca().get_json()["fred_key_required"] is True
        assert calls == []
        key = "configured-key"
        assert backend.macro_orca().get_json()["rules"]["fixed"]["confirmed"]["quad"] == 3
        assert len(calls) == 3
        backend.macro_orca()
        assert len(calls) == 3

    with backend.app.test_request_context(json={"force": True}):
        backend.macro_orca()
        assert len(calls) == 6

    with backend.app.test_request_context(json={}):
        key = "replacement-key"
        backend.macro_orca()
        assert len(calls) == 9
