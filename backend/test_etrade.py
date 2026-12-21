from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest
import requests

import app as app_module
import etrade
import options_api
from config import get_connection

KEY, SECRET = "consumerkey1234567890", "consumersecret1234567890"
EXP = "2026-12-24"
NOW = datetime(2026, 12, 20, 11, 0, tzinfo=timezone(timedelta(hours=-5)))


def _option(side, strike, iv):
    return (f"<{side}><strikePrice>{strike}</strikePrice><bid>1.0</bid><ask>1.2</ask><lastPrice>1.1</lastPrice>"
            f"<volume>7</volume><openInterest>9</openInterest><OptionGreeks><iv>{iv}</iv></OptionGreeks></{side}>")


def _chain(day=24, quote_type="DELAYED"):
    return ("<OptionChainResponse>" + "".join(
        f"<OptionPair>{_option('Call', k, 0.3)}{_option('Put', k, 0.35)}</OptionPair>" for k in (95.0, 100.0))
        + f"<quoteType>{quote_type}</quoteType><SelectedED><month>12</month><year>2026</year><day>{day}</day></SelectedED>"
        "</OptionChainResponse>")


def _dates(*days):
    return "<OptionExpireDateResponse>" + "".join(
        f"<ExpirationDate><year>{d.year}</year><month>{d.month}</month><day>{d.day}</day></ExpirationDate>"
        for d in days) + "</OptionExpireDateResponse>"


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    def wipe():
        conn = get_connection()
        conn.execute("DELETE FROM settings WHERE key LIKE 'etrade_%'")
        conn.commit()
        conn.close()
        etrade._forget()
        options_api._etrade_chain_cache.clear()
    wipe()
    monkeypatch.setattr(etrade, "_MIN_GAP_SEC", 0)
    monkeypatch.setattr(etrade, "eastern_now", lambda: NOW)
    yield
    wipe()


@pytest.fixture
def web(monkeypatch):
    """A stand-in E*TRADE. ``replies`` maps the last part of a path to (status, body)."""
    state = SimpleNamespace(calls=[], fail=None, replies={
        "request_token": (200, "oauth_token=req%2Fa%3D&oauth_token_secret=reqsecret&oauth_callback_confirmed=true"),
        "access_token": (200, "oauth_token=acc%2Fb%3D&oauth_token_secret=accsecret"),
        "renew_access_token": (200, "Access Token has been renewed"),
        "revoke_access_token": (200, "Revoked Access Token"),
        "optionexpiredate": (200, _dates(date(2026, 12, 18), date(2027, 1, 15), date(2026, 12, 24))),
        "optionchains": (200, _chain()),
        "quote": (200, "<QuoteResponse><QuoteData><All><lastTrade>99.5</lastTrade></All></QuoteData></QuoteResponse>"),
    })

    def get(url, headers=None, timeout=None, allow_redirects=None):
        parts = urlsplit(url)
        name = "quote" if "/quote/" in parts.path else parts.path.rsplit("/", 1)[-1]
        state.calls.append(SimpleNamespace(name=name, host=parts.netloc, path=parts.path, url=url,
                                           query=parse_qs(parts.query), auth=headers["Authorization"]))
        assert allow_redirects is False
        if state.fail:
            raise state.fail
        status, body = state.replies[name]
        return SimpleNamespace(status_code=status, text=body, content=body.encode())
    monkeypatch.setattr(etrade.requests, "get", get)
    return state


def _post(path, **body):
    return app_module.app.test_client().post(f"/api/etrade/{path}", json=body)


def _sign_in(environment="live"):
    assert _post("provider", consumer_key=KEY, consumer_secret=SECRET, environment=environment).status_code == 200
    assert _post("sign-in").status_code == 200
    return _post("sign-in", code="AB12C")


def test_signature_matches_the_oauth_specification_example():
    params = {"oauth_consumer_key": "dpf43f3p2l4k3l03", "oauth_token": "nnch734d00sl2jdk",
              "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": "1191242096",
              "oauth_nonce": "kllo9940pd9333jh", "oauth_version": "1.0", "file": "vacation.jpg", "size": "original"}
    assert etrade._signature("http://photos.example.net/photos", params, "kd94hf93k423kf44",
                             "pfkkdhi9sl3r4s00") == "tR3+Ty81lMeYAr/Fid0kMTYa/WM="


def test_sign_in_flow_keeps_secrets_out_of_replies_and_tokens_out_of_the_database(web):
    _post("provider", consumer_key=KEY, consumer_secret=SECRET, environment="live")
    started = _post("sign-in").get_json()
    assert started["authorize_url"] == f"https://us.etrade.com/e/t/etws/authorize?key={KEY}&token=req%2Fa%3D"
    done = _post("sign-in", code="AB12C")
    assert done.get_json()["ready"] is True and "warning" not in done.get_json()
    status = app_module.app.test_client().get("/api/etrade/provider").get_data(as_text=True)
    for text in (done.get_data(as_text=True), status):
        assert not any(private in text for private in (KEY, SECRET, "accsecret", "acc/b=", "reqsecret"))
    conn = get_connection()
    saved = {r["key"] for r in conn.execute("SELECT key FROM settings WHERE key LIKE 'etrade_%'")}
    conn.close()
    assert saved == {etrade.KEY_SETTING, etrade.SECRET_SETTING, etrade.ENVIRONMENT_SETTING}


def test_only_sign_in_and_market_data_addresses_are_ever_called(web):
    _sign_in()
    etrade.option_chain("SPY", EXP)
    etrade.last_price("SPY")
    etrade.sign_out()
    assert all(c.host == "api.etrade.com" and c.path.startswith(("/oauth/", "/v1/market/")) for c in web.calls)
    assert web.calls[-1].name == "revoke_access_token" and not etrade.signed_in()


def test_key_and_secret_must_come_together_and_look_right(web):
    for body in ({"consumer_key": KEY}, {"consumer_secret": SECRET}, {},
                 {"consumer_key": KEY + ",", "consumer_secret": SECRET}):
        assert _post("provider", environment="live", **body).status_code == 400
    assert _post("sign-in").status_code == 400 and not web.calls


def test_refused_key_code_and_network_errors_are_explained_without_secrets(web):
    _post("provider", consumer_key=KEY, consumer_secret=SECRET, environment="live")
    web.replies["request_token"] = (401, "oauth_problem=consumer_key_rejected")
    assert "approves" in _post("sign-in").get_json()["error"]
    web.fail = requests.ConnectionError(f"{KEY} {SECRET}")
    text = _post("sign-in").get_data(as_text=True)
    assert "Could not reach" in text and KEY not in text and SECRET not in text
    web.fail = None
    web.replies["request_token"] = (200, "oauth_token=a&oauth_token_secret=b")
    web.replies["access_token"] = (401, "no")
    _post("sign-in")
    assert _post("sign-in", code="WRONG").status_code == 400 and not etrade.signed_in()


def test_sign_in_page_times_out(web, monkeypatch):
    _post("provider", consumer_key=KEY, consumer_secret=SECRET, environment="live")
    _post("sign-in")
    etrade._pending["at"] -= 301
    assert "ran out of time" in _post("sign-in", code="AB12C").get_json()["error"]


def test_access_ends_at_midnight_eastern_and_renews_after_idling(web, monkeypatch):
    _sign_in()
    etrade._session["used"] -= 2 * 3600
    etrade.expirations("SPY")
    assert [c.name for c in web.calls][-2:] == ["renew_access_token", "optionexpiredate"]
    monkeypatch.setattr(etrade, "eastern_now", lambda: NOW + timedelta(days=1))
    assert not etrade.ready()
    with pytest.raises(etrade.ETradeError):
        etrade.expirations("SPY")


def test_refused_session_signs_out(web):
    _sign_in()
    web.replies["optionexpiredate"] = (401, "oauth_problem=token_expired")
    with pytest.raises(etrade.ETradeError):
        etrade.expirations("SPY")
    assert not etrade.signed_in()


def test_changing_the_key_ends_the_old_sign_in(web):
    _sign_in()
    _post("provider", environment="live")
    assert etrade.signed_in()
    _post("provider", environment="sandbox")
    assert not etrade.signed_in()


def test_sandbox_can_sign_in_but_never_supplies_data(web, monkeypatch):
    body = _sign_in("sandbox").get_json()
    assert body["signed_in"] is True and body["ready"] is False
    assert web.calls[-1].host == "apisb.etrade.com"

    def down(*args, **kwargs):
        raise RuntimeError("Yahoo is down")
    monkeypatch.setattr(options_api, "_fetch_chain", down)
    with pytest.raises(RuntimeError):
        options_api.chain_with_backup("SPY", EXP)


def test_market_data_parsing(web):
    _sign_in()
    assert etrade.expirations("^SPX") == ["2026-12-24", "2027-01-15"]      # past dates dropped
    assert web.calls[-1].query["symbol"] == ["SPX"]
    assert etrade.last_price("BRK-B") == 99.5 and web.calls[-1].path.endswith("/quote/BRK.B")
    chain = etrade.option_chain("SPY", EXP)
    assert web.calls[-1].query["includeWeekly"] == ["true"] and web.calls[-1].query["expiryDay"] == ["24"]
    assert list(chain.calls.strike) == [95.0, 100.0] and chain.puts.impliedVolatility[0] == 0.35 and chain.delayed
    web.replies["optionchains"] = (200, _chain(day=31))     # answered with another expiration
    with pytest.raises(etrade.ETradeError):
        etrade.option_chain("SPY", EXP)
    with pytest.raises(etrade.ETradeError):
        etrade.last_price("../accounts")


def test_options_pages_use_etrade_only_when_yahoo_fails(web, monkeypatch):
    _sign_in()
    monkeypatch.setattr(options_api, "_fetch_quote", lambda t, **k: {**options_api._blank_quote(t), "div_yield": 0.01})
    web.calls.clear()
    good = {"calls": [{"strike": 1}], "puts": []}
    monkeypatch.setattr(options_api, "_fetch_chain", lambda *a, **k: good)
    monkeypatch.setattr(options_api, "_fetch_expirations", lambda t: [EXP])
    assert options_api.chain_with_backup("SPY", EXP) is good
    assert options_api.expirations_with_backup("SPY") == [EXP] and not web.calls

    def down(*args, **kwargs):
        raise RuntimeError("Yahoo is down")
    monkeypatch.setattr(options_api, "_fetch_chain", down)
    monkeypatch.setattr(options_api, "_fetch_expirations", lambda t: [])
    client = app_module.app.test_client()
    body = client.get(f"/api/options/chain?ticker=SPY&expiration={EXP}").get_json()
    assert body["source"] == "E*TRADE" and body["delayed"] is True and body["spot"] == 99.5
    assert body["calls"][0]["mid"] == pytest.approx(1.1) and body["calls"][0]["iv"] == 0.3 and body["div_yield"] == 0.01
    assert client.get("/api/options/expirations?ticker=SPY").get_json()["expirations"] == ["2026-12-24", "2027-01-15"]

    web.replies["optionchains"] = (400, "<Error/>")
    options_api._etrade_chain_cache.clear()
    assert "Yahoo is down" in client.get(f"/api/options/chain?ticker=SPY&expiration={EXP}").get_json()["error"]
