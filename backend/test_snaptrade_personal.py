"""SnapTrade Personal: Owner's Schwab accounts only, read-only, never distributed.

See docs/snaptrade-personal.md. The build tests below guard a rule, not a
preference: a SnapTrade Personal key must never ship in an app given to anyone
else. Do not loosen them to make them pass.

Made-up keys, account names and numbers throughout. The SDK is replaced by a
stand-in, so these tests run without ``snaptrade-python-sdk`` installed.
"""
import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import snaptrade_personal as st

ROOT = Path(__file__).resolve().parent.parent
MODULES = ("snaptrade_personal", "snaptrade_sync", "routes.snaptrade", "snaptrade_client")
CLIENT_ID, CONSUMER_KEY = "client-1234", "consumerkeyABCDEFGHIJ0123456789"


# ── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "portfolio.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE profiles (id INTEGER PRIMARY KEY, name TEXT, include_in_owner INTEGER,
                               broker_source TEXT, display_order INTEGER);
        CREATE TABLE broker_accounts (broker TEXT, account_ref TEXT, profile_id INTEGER, label TEXT,
                                      first_seen TEXT, last_seen TEXT);
        INSERT INTO profiles VALUES (1, 'Owner', 0, 'schwab', 1), (2, 'Alpha', 1, 'schwab', 2),
                                    (3, 'Beta', 1, 'schwab', 3), (4, 'Child', 0, 'schwab', 4),
                                    (5, 'Other Fidelity', 1, 'fidelity', 5);
        INSERT INTO broker_accounts VALUES ('schwab', '111', 2, 'Alpha', '', ''),
                                           ('schwab', '222', 3, 'Beta', '', ''),
                                           ('schwab', '333', 4, 'Child', '', '');
    """)
    conn.commit()
    conn.close()

    def connect():
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        return c
    monkeypatch.setattr(st, "get_connection", connect)
    return connect


def _reply(payload):
    return SimpleNamespace(response=SimpleNamespace(data=json.dumps(payload).encode()))


class FakeSnapTrade:
    """Stand-in SDK client. Records every call; ``fail`` maps (method, account_id) to an exception."""

    def __init__(self, connections, accounts, positions=None, fail=None):
        self.calls = []
        self.fail = fail or {}
        positions = positions or {}

        def record(name, payload_for):
            def method(timeout=None, **kwargs):
                self.calls.append((name, kwargs.get("account_id")))
                error = self.fail.get((name, kwargs.get("account_id")))
                if error:
                    raise error
                return _reply(payload_for(kwargs.get("account_id")))
            return method

        self.connections = SimpleNamespace(
            list_brokerage_authorizations=record("connections", lambda _: connections))
        self.account_information = SimpleNamespace(
            list_all_user_accounts=record("accounts", lambda _: {"results": accounts}),
            get_account_balances_v2=record("balances", lambda acct: {
                "net_value": {"amount": "1000.50", "currency": "CAD" if acct == "acct-beta" else "USD"},
                "cash": [{"amount": "20.25", "currency": "USD"}],
                "buying_power": [{"amount": "20.25", "currency": "USD", "basis": "cash"}],
                "margin": None, "data_freshness": {"as_of": "2026-12-24T14:00:00Z"}}),
            get_all_account_positions=record("positions", lambda acct: positions.get(acct, {
                "results": [], "data_freshness": {"as_of": "2026-12-24T14:00:00Z"}})),
        )


SCHWAB = {"id": "conn-schwab", "brokerage": {"slug": "SCHWAB", "name": "Charles Schwab"}, "disabled": False}
FIDELITY = {"id": "conn-fid", "brokerage": {"slug": "FIDELITY", "name": "Fidelity"}, "disabled": False}


def _account(acct_id, number, connection="conn-schwab", kind="investment"):
    return {"kind": kind, "id": acct_id, "connection_id": connection, "masked_account_number": number,
            "display_name": acct_id, "status": "open", "is_paper": False, "cash_or_margin": "cash",
            "net_value": {"amount": 1, "currency": "USD"}}


@pytest.fixture
def ready(db, monkeypatch):
    st.save_key(CLIENT_ID, CONSUMER_KEY)
    st.set_enabled(True)

    def install(fake):
        monkeypatch.setattr(st, "_client", lambda: fake)
        return fake
    return install


# ── Key and switch ──────────────────────────────────────────────────────────

def test_status_never_contains_the_consumer_key(db):
    st.save_key(CLIENT_ID, CONSUMER_KEY)
    status = st.provider_config()
    assert status["key_configured"] and not status["enabled"] and not status["ready"]
    assert CONSUMER_KEY not in json.dumps(status) and CLIENT_ID not in json.dumps(status)
    st.set_enabled(True)
    assert st.provider_config()["ready"]
    st.clear_key()
    assert not st.provider_config()["key_configured"] and not st.provider_config()["enabled"]


def test_save_key_rejects_half_a_key_and_keeps_the_saved_one_when_blank(db):
    with pytest.raises(st.SnapTradeError):
        st.save_key(CLIENT_ID, "")
    st.save_key(CLIENT_ID, CONSUMER_KEY)
    st.save_key("", "")
    assert st._config()["consumer_key"] == CONSUMER_KEY


def test_turned_off_means_no_request(ready):
    fake = ready(FakeSnapTrade([SCHWAB], []))
    st.set_enabled(False)
    with pytest.raises(st.SnapTradeError, match="turned off"):
        st.snapshot()
    assert fake.calls == []


# ── Owner's Schwab accounts only ────────────────────────────────────────────

def test_only_owner_schwab_accounts_are_fetched(ready):
    fake = ready(FakeSnapTrade([SCHWAB, FIDELITY], [
        _account("acct-alpha", "XXXX1111"),                 # Alpha: Schwab, in Owner
        _account("acct-beta", "****2222"),                  # Beta: Schwab, in Owner
        _account("acct-child", "XXXX3333"),                 # Child: Schwab, not in Owner
        _account("acct-unknown", "XXXX9999"),               # Schwab, never imported
        _account("acct-fid", "XXXX1111", "conn-fid"),       # other brokerage, same digits
        _account("acct-bank", "XXXX2222", kind="deposit"),  # not an investment account
    ]))
    data = st.snapshot()
    assert [a["portfolio"] for a in data["accounts"]] == ["Alpha", "Beta"]
    assert data["skipped_other_brokerages"] == 1 and data["skipped_not_owner"] == 2
    assert data["owner_portfolios"] == ["Alpha", "Beta"]
    fetched = {acct for name, acct in fake.calls if name in ("balances", "positions")}
    assert fetched == {"acct-alpha", "acct-beta"}


def test_a_portfolio_outside_owner_is_never_matched(db):
    links = st.schwab_account_links()
    assert {a["profile_name"] for a in st.owner_schwab_accounts(links)} == {"Alpha", "Beta"}
    assert st.match_owner_account("XXXX1111", links)["profile_name"] == "Alpha"
    assert st.match_owner_account("XXXX3333", links) is None
    assert st.match_owner_account("XX", links) is None


def test_ambiguous_last_digits_match_nothing(db):
    conn = db()
    conn.execute("INSERT INTO broker_accounts VALUES ('schwab', '1111', 3, 'Beta 2', '', '')")
    conn.commit()
    conn.close()
    assert st.match_owner_account("XXXX1111", st.schwab_account_links()) is None


def test_a_longer_reference_outside_owner_wins_over_an_owner_suffix(db, ready):
    """Owner's Alpha recorded 111; Child (outside Owner) recorded 2111. ...2111 is Child's: never Alpha's."""
    conn = db()
    conn.execute("INSERT INTO broker_accounts VALUES ('schwab', '2111', 4, 'Child 2', '', '')")
    conn.commit()
    conn.close()
    assert st.match_owner_account("XXXX2111", st.schwab_account_links()) is None
    fake = ready(FakeSnapTrade([SCHWAB], [_account("acct-child2", "XXXX2111"), _account("acct-alpha", "XXXX5111")]))
    data = st.snapshot()
    assert [a["id"] for a in data["accounts"]] == ["acct-alpha"]
    assert {acct for name, acct in fake.calls if name in ("balances", "positions")} == {"acct-alpha"}


def test_two_owner_links_of_one_portfolio_still_match(db):
    conn = db()
    conn.execute("INSERT INTO broker_accounts VALUES ('schwab', '1111', 2, 'Alpha again', '', '')")
    conn.commit()
    conn.close()
    assert st.match_owner_account("XXXX1111", st.schwab_account_links())["ref"] == "1111"


def test_broken_connections_are_shown_only_for_schwab(ready):
    ready(FakeSnapTrade([{**SCHWAB, "disabled": True}, {**FIDELITY, "disabled": True}],
                        [_account("acct-alpha", "XXXX1111")]))
    data = st.snapshot()
    assert [c["id"] for c in data["broken_connections"]] == ["conn-schwab"]
    assert data["accounts"][0]["connection_disabled"] is True


# ── View models and failures ────────────────────────────────────────────────

def test_positions_keep_their_currency_and_numbers():
    row = st.normalize_position({"instrument": {"symbol": "ABC", "kind": "stock", "currency": "CAD"},
                                 "units": "10", "price": "2.5", "cost_basis": "20", "currency": None})
    assert row == {"symbol": "ABC", "description": None, "kind": "stock", "units": 10.0, "price": 2.5,
                   "market_value": 25.0, "cost_basis": 20.0, "currency": "CAD", "cash_equivalent": False}
    blank = st.normalize_position({"instrument": {"symbol": "XYZ"}, "units": None, "price": "3"})
    assert blank["market_value"] is None and blank["currency"] is None


def test_option_values_use_the_contract_multiplier():
    option = {"instrument": {"kind": "option", "symbol": "ABC 270115C00050000", "multiplier": "100"},
              "units": "2", "price": "3", "currency": "USD"}
    assert st.normalize_position(option)["market_value"] == 600.0
    no_multiplier = {**option, "instrument": {"kind": "option", "symbol": "ABC"}}
    assert st.normalize_position(no_multiplier)["market_value"] is None


def test_bond_value_is_left_blank_rather_than_guessed():
    bond = {"instrument": {"kind": "bond", "symbol": "912828XX0"}, "units": "10000", "price": "98.5"}
    assert st.normalize_position(bond)["market_value"] is None


def test_balances_use_the_reported_currency():
    data = st.normalize_balances({"net_value": {"amount": "5", "currency": "EUR"}, "cash": [], "buying_power": [],
                                  "data_freshness": {"as_of": "2026-12-24T14:00:00Z"}})
    assert data["net_value"] == {"amount": 5.0, "currency": "EUR"} and data["as_of"] == "2026-12-24T14:00:00Z"


def test_one_failing_account_does_not_hide_the_others(ready):
    refused = RuntimeError("boom")
    refused.status = 500
    ready(FakeSnapTrade([SCHWAB], [_account("acct-alpha", "XXXX1111"), _account("acct-beta", "XXXX2222")],
                        positions={"acct-beta": {"results": [{"instrument": {"symbol": "ABC"}, "units": "1",
                                                              "price": "2", "currency": "USD"}]}},
                        fail={("balances", "acct-alpha"): refused}))
    data = st.snapshot()
    alpha, beta = data["accounts"]
    assert data["partial"] is True
    assert alpha["balances"] is None and alpha["errors"] == ["SnapTrade could not return balances for acct-alpha (HTTP 500)."]
    assert alpha["positions"] == {"positions": [], "as_of": "2026-12-24T14:00:00Z"}
    assert beta["errors"] == [] and beta["positions"]["positions"][0]["symbol"] == "ABC"


def test_a_refused_key_gives_a_safe_message(ready):
    refused = RuntimeError(f"401 body with {CONSUMER_KEY}")
    refused.status = 401
    ready(FakeSnapTrade([SCHWAB], [], fail={("connections", None): refused}))
    with pytest.raises(st.SnapTradeError) as caught:
        st.snapshot()
    assert "did not accept the saved key" in str(caught.value) and CONSUMER_KEY not in str(caught.value)


def test_routes_never_return_the_key(ready):
    import app as app_module
    ready(FakeSnapTrade([SCHWAB], [_account("acct-alpha", "XXXX1111")]))
    rules = {r.rule for r in app_module.app.url_map.iter_rules() if r.rule.startswith("/api/snaptrade")}
    # The sync routes (snaptrade_sync.py) have their own tests, key included, in test_snaptrade_sync.py.
    assert rules == {"/api/snaptrade/provider", "/api/snaptrade/accounts",
                     "/api/snaptrade/sync", "/api/snaptrade/sync/apply"}
    client = app_module.app.test_client()
    for response in (client.get("/api/snaptrade/provider"), client.get("/api/snaptrade/accounts"),
                     client.post("/api/snaptrade/provider", json={"enabled": True})):
        text = response.get_data(as_text=True)
        assert response.status_code == 200, text
        assert CONSUMER_KEY not in text and CLIENT_ID not in text
    assert client.post("/api/snaptrade/provider", json={"client_id": CLIENT_ID, "consumer_key": "x"}).status_code == 400


# ── Read-only, Personal-key only ────────────────────────────────────────────

def test_code_is_read_only_and_uses_no_commercial_user():
    for path in ("backend/snaptrade_personal.py", "backend/routes/snaptrade.py",
                 "src/components/SnapTradeSettingsCard.jsx"):
        code = re.sub(r'""".*?"""', "", (ROOT / path).read_text(encoding="utf-8"), flags=re.S)
        code = "\n".join(line for line in code.splitlines() if not line.lstrip().startswith(("#", "//", "-")))
        for banned in ("trading.", "place_order", "cancel_order", "register_snap_trade_user", "user_secret=",
                       "login_snap_trade_user", "delete_snap_trade_user", "remove_brokerage_authorization"):
            assert banned not in code, f"{banned} in {path}"
    for method in ("list_brokerage_authorizations", "list_all_user_accounts", "get_account_balances_v2",
                   "get_all_account_positions"):
        assert method in (ROOT / "backend/snaptrade_personal.py").read_text(encoding="utf-8")


# ── Never distributed ───────────────────────────────────────────────────────

def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_every_backend_build_excludes_the_modules():
    workflow = [line for line in _read(".github/workflows/build-installer.yml").splitlines()
                if re.match(r"\s*(run:\s*)?pyinstaller\s", line)]
    assert workflow, "the installer jobs no longer run pyinstaller the way this test expects"
    script = re.sub(r'["\',]', " ", _read("scripts/build-backend.ps1"))
    for command in (*workflow, script):
        for module in MODULES:
            assert re.search(rf"--exclude-module\s+{re.escape(module)}(\s|$)", command), module
            assert not re.search(rf"--hidden-import\s+{re.escape(module)}(\s|$)", command), module
    spec = _read("backend/backend.spec")
    excludes = re.search(r"excludes=\[(.*?)\]", spec).group(1)
    hidden = re.search(r"hiddenimports=\[(.*?)\]", spec).group(1)
    for module in MODULES:
        assert f"'{module}'" in excludes and f"'{module}'" not in hidden
    assert "snaptrade" not in _read("backend/requirements.txt").lower()


def test_packaged_app_has_no_snaptrade_even_if_it_was_bundled():
    """sys.frozen is what PyInstaller sets in an installed app."""
    code = (
        "import sys; sys.frozen = True\n"
        "import app\n"
        "rules = [r.rule for r in app.app.url_map.iter_rules()]\n"
        "assert not [r for r in rules if r.startswith('/api/snaptrade')]\n"
        "try:\n"
        "    import snaptrade_personal\n"
        "except ImportError:\n"
        "    print('ok')\n")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "backend", capture_output=True, text=True, timeout=180)
    assert done.returncode == 0 and done.stdout.strip().endswith("ok"), done.stderr[-2000:]


def test_interface_switch_is_off_in_builds_and_the_rule_is_written_down():
    assert "export const SNAPTRADE_DATA = import.meta.env.DEV\n" in _read("src/features.js").replace("\r\n", "\n")
    assert "{SNAPTRADE_DATA && <SnapTradeSettingsCard />}" in _read("src/pages/Settings.jsx")
    rules = _read("AGENTS.md")
    assert "SnapTrade Personal Is Never Distributed" in rules and "docs/snaptrade-personal.md" in rules
    assert "**Adam**" in rules and "**Kayden**" in rules and "Owner" in rules
    assert "only a **backup**" in rules
    for pointer in ("CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md"):
        assert "AGENTS.md" in _read(pointer)


# ── Backup prices ───────────────────────────────────────────────────────────

NOW = datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc)


def _positions(*rows, as_of="2026-12-24T14:00:00Z"):
    return {"results": [{"instrument": {"symbol": symbol, "kind": kind}, "units": "1", "price": price,
                         "currency": currency} for symbol, kind, price, currency in rows],
            "data_freshness": {"as_of": as_of}}


def test_backup_prices_only_owner_holdings_in_usd_per_unit(ready):
    fake = ready(FakeSnapTrade([SCHWAB], [_account("acct-alpha", "XXXX1111"), _account("acct-child", "XXXX3333")],
                               positions={"acct-alpha": _positions(
                                   ("SWXYZ", "mutualfund", "12.34", "USD"),
                                   ("BRK.B", "stock", "450", "USD"),
                                   ("ABC 270115C00050000", "option", "3", "USD"),
                                   ("912828XX0", "bond", "98.5", "USD"),
                                   ("CADX", "stock", "10", "CAD"))}))
    found, note = st.backup_prices([(2, "SWXYZ"), (2, "BRK/B"), (2, "ABC 270115C00050000"), (2, "912828XX0"),
                                    (2, "CADX"), (2, "NOTHELD"), (4, "SWXYZ"), (5, "SWXYZ")], now=NOW)
    assert found == {(2, "SWXYZ"): {"price": 12.34, "as_of": "2026-12-24"},
                     (2, "BRK/B"): {"price": 450.0, "as_of": "2026-12-24"}}
    assert note is None
    # Child (outside Owner) and the Fidelity portfolio were never asked about.
    assert {acct for name, acct in fake.calls if name == "positions"} == {"acct-alpha"}


def test_backup_prices_refuse_old_data_and_broken_connections(ready):
    ready(FakeSnapTrade([SCHWAB], [_account("acct-alpha", "XXXX1111")],
                        positions={"acct-alpha": _positions(("SWXYZ", "mutualfund", "1", "USD"),
                                                            as_of="2026-12-18T14:00:00Z")}))
    found, note = st.backup_prices([(2, "SWXYZ")], now=NOW)
    assert found == {} and "too old" in note

    ready(FakeSnapTrade([{**SCHWAB, "disabled": True}], [_account("acct-alpha", "XXXX1111")],
                        positions={"acct-alpha": _positions(("SWXYZ", "mutualfund", "1", "USD"))}))
    found, note = st.backup_prices([(2, "SWXYZ")], now=NOW)
    assert found == {} and "broken" in note


def test_backup_prices_never_raise_and_ask_nothing_when_off(ready):
    refused = RuntimeError("down")
    refused.status = 503
    fake = ready(FakeSnapTrade([SCHWAB], [], fail={("connections", None): refused}))
    found, note = st.backup_prices([(2, "SWXYZ")], now=NOW)
    assert found == {} and "HTTP 503" in note

    st.set_enabled(False)
    fake.calls.clear()
    assert st.backup_prices([(2, "SWXYZ")], now=NOW) == ({}, None)
    assert fake.calls == []


def test_backup_prices_ask_nothing_for_holdings_outside_owner(ready):
    fake = ready(FakeSnapTrade([SCHWAB], [_account("acct-child", "XXXX3333")]))
    assert st.backup_prices([(4, "SWXYZ"), (5, "SWXYZ")], now=NOW) == ({}, None)
    assert fake.calls == []
