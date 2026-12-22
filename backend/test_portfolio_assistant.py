"""Ask Your Portfolio: key handling, the portfolio summary and the request sent.

The Anthropic client is replaced with a fake, so nothing leaves the machine.
"""

from datetime import date
import sqlite3
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

import app
import database
import portfolio_assistant as pa

KEY = "sk-ant-api03-" + "x" * 40 + "WXYZ"


class FakeClient:
    calls = []
    fail_with = None
    stop_reason = "end_turn"

    def __init__(self, api_key=None, **options):
        FakeClient.calls.append(("init", api_key, options))
        self.models = SimpleNamespace(list=self._list)
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _list(self, **kwargs):
        FakeClient.calls.append(("models.list", kwargs))
        if FakeClient.fail_with:
            raise FakeClient.fail_with

    def _create(self, **kwargs):
        FakeClient.calls.append(("create", kwargs))
        if FakeClient.fail_with:
            raise FakeClient.fail_with
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text="TEST is your largest holding.")],
            stop_reason=FakeClient.stop_reason, model=pa.MODEL,
            usage=SimpleNamespace(input_tokens=900, output_tokens=40, cache_read_input_tokens=800))


def status_error(cls, status, message="error"):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx2.Response(status, request=request, json={"error": {"message": message}})
    return cls(message, response=response, body={"error": {"message": message}})


@pytest.fixture
def client(tmp_path, monkeypatch):
    def connect():
        conn = sqlite3.connect(tmp_path / "assistant.db")
        conn.row_factory = sqlite3.Row
        return conn

    conn = connect()
    database.ensure_tables_exist(conn)
    conn.executemany("INSERT INTO profiles (id, name) VALUES (?, ?)", [(2, "Income"), (3, "Other")])
    conn.executemany("""INSERT INTO all_account_info
        (profile_id, ticker, description, quantity, current_value, purchase_value, estim_payment_per_year,
         div_frequency, reinvest) VALUES (?,?,?,?,?,?,?,?,?)""", [
        (2, "TEST", "Test Income Fund", 100, 8000, 7000, 960, "M", "Y"),
        (2, "FUND", "Other Fund", 20, 2000, 2500, 40, "Q", "N"),
        (3, "ELSE", "Not this portfolio", 5, 500, 400, 10, "Q", "N"),
    ])
    conn.execute("INSERT INTO categories (id, name, profile_id) VALUES (1, 'Covered Call', 2)")
    conn.execute("INSERT INTO ticker_categories (ticker, category_id, profile_id) VALUES ('TEST', 1, 2)")
    conn.commit()
    conn.close()
    monkeypatch.setattr(app, "get_connection", connect)
    monkeypatch.setattr(app.app, "_db_initialized", True, raising=False)
    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    FakeClient.calls, FakeClient.fail_with, FakeClient.stop_reason = [], None, "end_turn"
    c = app.app.test_client()
    c.connect = connect
    return c


def save_key(client):
    return client.post("/api/assistant/provider", json={"anthropic_api_key": KEY})


def test_key_is_checked_saved_and_never_returned(client):
    assert client.get("/api/assistant/provider").get_json()["key_configured"] is False
    response = save_key(client)
    data = response.get_json()
    assert response.status_code == 200
    assert data["key_configured"] is True
    assert KEY not in response.get_data(as_text=True)
    assert data["masked_key"].endswith("WXYZ")
    assert ("models.list", {"limit": 1}) in FakeClient.calls
    assert KEY not in client.get("/api/assistant/provider").get_data(as_text=True)
    removed = client.post("/api/assistant/provider", json={"clear_key": True}).get_json()
    assert removed["key_configured"] is False


def test_bad_keys_are_rejected_without_saving(client):
    assert "sk-ant-" in client.post("/api/assistant/provider", json={"anthropic_api_key": "abc"}).get_json()["error"]
    assert not [c for c in FakeClient.calls if c[0] == "models.list"]  # rejected before any request
    FakeClient.fail_with = status_error(anthropic.AuthenticationError, 401)
    response = save_key(client)
    assert response.status_code == 400
    assert "did not accept" in response.get_json()["error"] and "Admin" in response.get_json()["error"]
    assert client.get("/api/assistant/provider").get_json()["key_configured"] is False


def test_question_sends_summary_of_selected_portfolio_only(client):
    save_key(client)
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello."}]
    response = client.post("/api/assistant/ask?profile_id=2",
                           json={"question": "Which holding is largest?", "history": history})
    data = response.get_json()
    assert response.status_code == 200
    assert data["answer"] == "TEST is your largest holding."
    assert data["usage"]["cache_read_input_tokens"] == 800
    init = [c for c in FakeClient.calls if c[0] == "init"][-1]
    assert init[1] == KEY
    sent = [c for c in FakeClient.calls if c[0] == "create"][-1][1]
    assert sent["model"] == "claude-opus-5-5"
    assert sent["fallbacks"] == "default"
    assert sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert sent["output_config"] == {"effort": "medium"}
    assert sent["messages"][-1] == {"role": "user", "content": "Which holding is largest?"}
    assert sent["messages"][:2] == history
    summary = sent["system"][1]["text"]
    assert sent["system"][1]["cache_control"] == {"type": "ephemeral"}
    assert "Portfolio: Income" in summary
    assert "TEST | Test Income Fund | Covered Call" in summary
    assert "FUND" in summary and "ELSE" not in summary
    assert "Estimated annual income: 1,000.00" in summary
    assert KEY not in summary and KEY not in str(sent["messages"])


def test_question_needs_a_key_and_valid_input(client):
    response = client.post("/api/assistant/ask?profile_id=2", json={"question": "Hi"})
    assert response.status_code == 400 and response.get_json()["needs_key"] is True
    save_key(client)
    assert client.post("/api/assistant/ask", json={"question": "  "}).status_code == 400
    assert client.post("/api/assistant/ask", json={"question": "x" * 2001}).status_code == 400
    bad = client.post("/api/assistant/ask", json={"question": "Hi", "history": [{"role": "system", "content": "x"}]})
    assert bad.status_code == 400


@pytest.mark.parametrize("error, status, words", [
    (lambda: status_error(anthropic.RateLimitError, 429), 429, "limiting"),
    (lambda: status_error(anthropic.BadRequestError, 400, "Your credit balance is too low"), 400, "no credits"),
    (lambda: status_error(anthropic.BadRequestError, 400, "anthropic-workspace-id header is required"), 400, "single workspace"),
    (lambda: anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com")), 502, "reach"),
    (lambda: status_error(anthropic.InternalServerError, 500), 502, "(500)"),
])
def test_api_errors_become_plain_messages(client, error, status, words):
    save_key(client)
    FakeClient.fail_with = error()
    response = client.post("/api/assistant/ask?profile_id=2", json={"question": "Hi"})
    assert response.status_code == status
    assert words in response.get_json()["error"]
    assert KEY not in response.get_data(as_text=True)


def test_refusal_and_cut_off_answers(client):
    save_key(client)
    FakeClient.stop_reason = "refusal"
    assert "declined" in client.post("/api/assistant/ask?profile_id=2", json={"question": "Hi"}).get_json()["answer"]
    FakeClient.stop_reason = "max_tokens"
    assert "cut off" in client.post("/api/assistant/ask?profile_id=2", json={"question": "Hi"}).get_json()["answer"]


def test_history_is_trimmed_to_start_with_a_question():
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(25)]
    messages = pa.parse_request({"question": "Next?", "history": history})
    assert messages[0]["role"] == "user"
    assert len(messages) <= pa.MAX_HISTORY_MESSAGES + 1
    assert messages[-1]["content"] == "Next?"


def test_empty_portfolio_summary(client):
    conn = client.connect()
    text = pa.build_context(conn, [99], "Empty", today=date(2026, 12, 21))
    conn.close()
    assert "Positions: 0" in text and "No holdings" in text


def test_summary_uses_the_selected_cost_basis(client):
    conn = client.connect()
    conn.execute("""UPDATE all_account_info SET original_purchase_value = 7000, broker_purchase_value = 7600
                    WHERE profile_id = 2 AND ticker = 'TEST'""")
    conn.commit()
    conn.close()
    save_key(client)
    for mode, total, label in [("original", "9,500.00", "original cost"),
                               ("broker_adjusted", "10,100.00", "broker-adjusted cost")]:
        client.post(f"/api/assistant/ask?profile_id=2&basis_mode={mode}", json={"question": "Hi"})
        summary = [c for c in FakeClient.calls if c[0] == "create"][-1][1]["system"][1]["text"]
        assert f"Cost basis ({label}): {total}" in summary
        cost = "7,000.00" if mode == "original" else "7,600.00"
        assert f"| 8,000.00 | 80.00% | {cost} |" in summary


def test_categories_are_counted_per_account_before_combining(client):
    conn = client.connect()
    database.ensure_tables_exist(conn)
    conn.executemany("INSERT INTO all_account_info (profile_id, ticker, description, quantity, current_value, "
                     "estim_payment_per_year) VALUES (?,?,?,?,?,?)", [
                         (5, "SAME", "Shared Fund", 10, 1000, 100),
                         (6, "SAME", "Shared Fund", 10, 1000, 100)])
    conn.execute("INSERT INTO profiles (id, name) VALUES (5, 'One'), (6, 'Two')")
    conn.execute("INSERT INTO categories (id, name, profile_id) VALUES (11, 'Growth', 5), (12, 'Income', 6)")
    conn.execute("INSERT INTO ticker_categories (ticker, category_id, profile_id) VALUES ('SAME', 11, 5), ('SAME', 12, 6)")
    conn.commit()
    text = pa.build_context(conn, [5, 6], "Both", today=date(2026, 12, 21))
    conn.close()
    assert "- Growth | 1,000.00 | 50.0% | 100.00 | 50.0%" in text
    assert "- Income | 1,000.00 | 50.0% | 100.00 | 50.0%" in text
    assert "SAME | Shared Fund | Mixed: Growth / Income | 20 | 2,000.00" in text
    assert "Positions: 1" in text
