"""Rebalancing tilt suggestions never list penny stocks as tickers to add to or trim."""
import app as A
from routes import macro_dashboard as macro_routes  # where macro_rebalance_suggestions looks it up


def _exposure(holdings):
    tickers = [h["ticker"] for h in holdings]
    return {
        "current_regime": "Test",
        "active_components": ["rates_falling"],
        "by_sensitivity": {
            "growth_equity": {"pct": 5.0, "value": 500.0, "tickers": tickers},
            "rate_sensitive_positive": {"pct": 40.0, "value": 4000.0, "tickers": tickers},
        },
        "holdings_detail": holdings,
        "portfolio_alignment_score": 0.1,
        "total_value": 10000.0,
    }


def _holding(ticker, price, tags=("growth_equity", "rate_sensitive_positive"), label="Unfavorable"):
    return {"ticker": ticker, "current_price": price, "current_value": 1000.0,
            "sensitivity_tags": list(tags), "macro_label": label, "macro_score": -0.5}


def test_penny_stocks_left_out_of_suggestions(monkeypatch):
    holdings = [_holding("AAAA", 30.0), _holding("PNNY", 0.0001), _holding("SUBDOLLAR", 0.99),
                _holding("DOLLAR", 1.0), _holding("NOPRICE", None)]
    monkeypatch.setattr(macro_routes, "macro_exposure", lambda: _exposure(holdings))
    with A.app.test_request_context("/api/macro/rebalance-suggestions", method="POST", json={}):
        data = A.macro_rebalance_suggestions().get_json()

    by_tag = {(s["action"], s["target_sensitivity"]): s for s in data["suggestions"]}
    assert by_tag[("increase", "growth_equity")]["tickers_in_portfolio"] == ["AAAA", "DOLLAR", "NOPRICE"]
    reduce = by_tag[("reduce", "rate_sensitive_positive")]
    assert "PNNY" not in reduce["tickers_to_consider_reducing"] and "SUBDOLLAR" not in reduce["tickers_to_consider_reducing"]
    assert "PNNY" not in reduce["all_tickers"]


def test_holding_price_falls_back_to_value_over_quantity():
    assert A._macro_holding_price({"current_price": 2.5}) == 2.5
    assert A._macro_holding_price({"current_price": None, "current_value": 5.0, "quantity": 50000}) == 0.0001
    assert A._macro_holding_price({"current_price": None, "current_value": 5.0, "quantity": 0}) is None
