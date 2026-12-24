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
    # Responses to give, in order, as (content blocks, stop_reason, usage
    # extras); the default answer once they run out.
    replies = []

    def __init__(self, api_key=None, **options):
        FakeClient.calls.append(("init", api_key, options))
        self.models = SimpleNamespace(list=self._list)
        self.messages = SimpleNamespace(stream=lambda **kw: self._stream("stream", kw))
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: self._stream("beta.stream", kw)))

    def _list(self, **kwargs):
        FakeClient.calls.append(("models.list", kwargs))
        if FakeClient.fail_with:
            raise FakeClient.fail_with

    def _stream(self, kind, kwargs):
        FakeClient.calls.append((kind, kwargs))
        return FakeStream(kwargs["model"])


class FakeStream:
    def __init__(self, model):
        self.model = model

    def __enter__(self):
        if FakeClient.fail_with:
            raise FakeClient.fail_with
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        if FakeClient.replies:
            content, stop_reason, extra = FakeClient.replies.pop(0)
            return SimpleNamespace(
                content=content, stop_reason=stop_reason, model=self.model,
                usage=SimpleNamespace(input_tokens=1000, output_tokens=50, cache_read_input_tokens=800, **extra))
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text="TEST is your largest holding.")],
            stop_reason=FakeClient.stop_reason, model=self.model,
            usage=SimpleNamespace(input_tokens=900, output_tokens=40, cache_read_input_tokens=800))


def sent_request():
    """The keyword arguments of the last request sent, and which stream it used."""
    kind, kwargs = [c for c in FakeClient.calls if c[0] in ("stream", "beta.stream")][-1]
    return kind, kwargs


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
    FakeClient.calls, FakeClient.fail_with, FakeClient.stop_reason, FakeClient.replies = [], None, "end_turn", []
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
    kind, sent = sent_request()
    assert kind == "beta.stream"
    assert sent["model"] == "claude-sonnet-5-6"  # the default when none is chosen
    assert data["model"] == "claude-sonnet-5-6" and data["effort"] == "medium"
    assert sent["fallbacks"] == "default"
    assert sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert sent["output_config"] == {"effort": "medium"}
    assert sent["max_tokens"] == 64000
    assert "thinking" not in sent
    assert sent["messages"][-1] == {"role": "user", "content": "Which holding is largest?"}
    assert sent["messages"][:2] == history
    summary = sent["system"][1]["text"]
    assert sent["system"][1]["cache_control"] == {"type": "ephemeral"}
    assert "Portfolio: Income" in summary
    assert "TEST | Test Income Fund | Covered Call" in summary
    assert "FUND" in summary and "ELSE" not in summary
    assert "Estimated annual income: 1,000.00" in summary
    assert KEY not in summary and KEY not in str(sent["messages"])


def test_status_lists_the_models_and_effort_levels(client):
    data = client.get("/api/assistant/provider").get_json()
    assert data["name"] == "Claude"
    assert [m["id"] for m in data["models"]] == list(pa.MODELS)
    assert all(m["efforts"] == ["low", "medium", "high", "xhigh", "max"] for m in data["models"])
    assert data["default_model"] == "claude-sonnet-5-6"
    for provider_id, name in [("openai", "ChatGPT"), ("xai", "Grok")]:
        other = client.get(f"/api/assistant/provider?provider={provider_id}").get_json()
        assert other["name"] == name and other["key_configured"] is False
        assert other["default_model"] in [m["id"] for m in other["models"]]
        for m in other["models"]:
            assert m["default_effort"] in m["efforts"]
    assert client.get("/api/assistant/provider?provider=gemini").status_code == 400


@pytest.mark.parametrize("model, effort, kind", [
    ("claude-opus-5-6", "high", "beta.stream"),
    ("claude-fable-5-2", "max", "beta.stream"),
    ("claude-sonnet-5-6", "low", "beta.stream"),
    # Server-side fallback does not support Haiku 5.5, so it gets a plain request.
    ("claude-haiku-5-5", "xhigh", "stream"),
])
def test_question_uses_the_chosen_model_and_effort(client, model, effort, kind):
    save_key(client)
    response = client.post("/api/assistant/ask?profile_id=2",
                           json={"question": "Hi", "model": model, "effort": effort})
    assert response.status_code == 200
    assert response.get_json()["model"] == model and response.get_json()["effort"] == effort
    sent_kind, sent = sent_request()
    assert sent_kind == kind
    assert sent["model"] == model and sent["output_config"] == {"effort": effort}
    if kind == "stream":
        assert "fallbacks" not in sent and "betas" not in sent


@pytest.mark.parametrize("choice", [
    {"model": "claude-opus-4-1"}, {"model": "anything"}, {"effort": "adaptive"}, {"effort": "extreme"},
])
def test_other_models_and_effort_levels_are_refused(client, choice):
    save_key(client)
    response = client.post("/api/assistant/ask?profile_id=2", json={"question": "Hi", **choice})
    assert response.status_code == 400
    assert "Choose one of the listed" in response.get_json()["error"]
    assert not [c for c in FakeClient.calls if c[0] in ("stream", "beta.stream")]


# ── ChatGPT and Grok ─────────────────────────────────────────────────────────

OPENAI_KEY = "sk-proj-" + "y" * 40 + "ABCD"
XAI_KEY = "xai-" + "z" * 40 + "EFGH"


class FakeHTTP:
    """Stands in for requests.get/post; records each call."""
    calls = []
    status = 200
    error = None
    output = None

    @staticmethod
    def response(status, payload):
        return SimpleNamespace(status_code=status, ok=status < 400, json=lambda: payload)

    @classmethod
    def get(cls, url, headers=None, timeout=None):
        cls.calls.append(("get", url, headers, None))
        return cls.response(cls.status, {"error": cls.error} if cls.error else {"data": []})

    @classmethod
    def post(cls, url, headers=None, json=None, timeout=None):
        cls.calls.append(("post", url, headers, json))
        if cls.error:
            return cls.response(cls.status, {"error": cls.error})
        return cls.response(200, cls.output or {
            "status": "completed", "model": json["model"],
            "output": [{"type": "reasoning", "summary": []},
                       {"type": "message", "content": [{"type": "output_text", "text": "TEST pays the most."}]}],
            "usage": {"input_tokens": 700, "output_tokens": 30, "input_tokens_details": {"cached_tokens": 600}},
        })


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setattr(pa.requests, "get", FakeHTTP.get)
    monkeypatch.setattr(pa.requests, "post", FakeHTTP.post)
    FakeHTTP.calls, FakeHTTP.status, FakeHTTP.error, FakeHTTP.output = [], 200, None, None
    return FakeHTTP


@pytest.mark.parametrize("provider_id, key, base", [
    ("openai", OPENAI_KEY, "https://api.openai.com/v1"),
    ("xai", XAI_KEY, "https://api.grok.com/v1"),
])
def test_each_provider_keeps_its_own_key(client, http, provider_id, key, base):
    response = client.post("/api/assistant/provider", json={"provider": provider_id, "api_key": key})
    assert response.status_code == 200 and response.get_json()["key_configured"] is True
    assert KEY not in response.get_data(as_text=True) and key not in response.get_data(as_text=True)
    assert http.calls[-1][:2] == ("get", f"{base}/models")
    assert http.calls[-1][2]["Authorization"] == f"Bearer {key}"
    # The Claude key is separate and still missing.
    assert client.get("/api/assistant/provider").get_json()["key_configured"] is False
    assert client.get(f"/api/assistant/provider?provider={provider_id}").get_json()["key_configured"] is True
    removed = client.post("/api/assistant/provider", json={"provider": provider_id, "clear_key": True})
    assert removed.get_json()["key_configured"] is False


def test_other_providers_check_the_key_prefix(client, http):
    bad = client.post("/api/assistant/provider", json={"provider": "xai", "api_key": OPENAI_KEY})
    assert bad.status_code == 400 and "xai-" in bad.get_json()["error"]
    assert not http.calls
    http.status, http.error = 401, {"message": "Incorrect API key provided", "code": "invalid_api_key"}
    rejected = client.post("/api/assistant/provider", json={"provider": "openai", "api_key": OPENAI_KEY})
    assert rejected.status_code == 400 and "OpenAI did not accept" in rejected.get_json()["error"]


@pytest.mark.parametrize("provider_id, key, model, effort", [
    ("openai", OPENAI_KEY, "gpt-6.3-astra", "max"),
    ("openai", OPENAI_KEY, "gpt-6-luna", "none"),
    ("xai", XAI_KEY, "grok-4.7", "xhigh"),
    ("xai", XAI_KEY, "grok-4.3", "none"),
])
def test_other_providers_answer_with_the_chosen_model(client, http, provider_id, key, model, effort):
    client.post("/api/assistant/provider", json={"provider": provider_id, "api_key": key})
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello."}]
    response = client.post("/api/assistant/ask?profile_id=2", json={
        "provider": provider_id, "model": model, "effort": effort,
        "question": "Which pays most?", "history": history})
    data = response.get_json()
    assert response.status_code == 200
    assert data["answer"] == "TEST pays the most." and data["model"] == model and data["effort"] == effort
    assert data["usage"] == {"input_tokens": 700, "output_tokens": 30, "cache_read_input_tokens": 600}
    _, url, headers, sent = http.calls[-1]
    assert url.endswith("/responses") and headers["Authorization"] == f"Bearer {key}"
    assert sent["model"] == model and sent["reasoning"] == {"effort": effort}
    assert sent["store"] is False and sent["max_output_tokens"] == 64000
    assert sent["input"][0]["role"] == "system" and "TEST | Test Income Fund" in sent["input"][0]["content"]
    assert sent["input"][1:3] == history
    assert sent["input"][-1] == {"role": "user", "content": "Which pays most?"}
    assert not [c for c in FakeClient.calls if c[0] in ("stream", "beta.stream")]  # nothing went to Anthropic


@pytest.mark.parametrize("provider_id, choice", [
    ("openai", {"model": "claude-sonnet-5-6"}),          # another provider's model
    ("openai", {"model": "gpt-6.2-sol", "effort": "none"}),  # Sol cannot turn reasoning off
    ("xai", {"model": "grok-4.7", "effort": "none"}),
    ("xai", {"model": "grok-4.3", "effort": "xhigh"}),
    ("xai", {"model": "grok-4.7", "effort": "max"}),
])
def test_other_providers_refuse_unlisted_models_and_levels(client, http, provider_id, choice):
    response = client.post("/api/assistant/ask?profile_id=2",
                           json={"provider": provider_id, "question": "Hi", **choice})
    assert response.status_code == 400 and "Choose one of the listed" in response.get_json()["error"]
    assert not http.calls


def test_other_providers_need_their_own_key(client, http):
    save_key(client)  # a Claude key does not unlock ChatGPT
    response = client.post("/api/assistant/ask?profile_id=2", json={"provider": "openai", "question": "Hi"})
    assert response.status_code == 400 and response.get_json()["needs_key"] is True
    assert "OpenAI" in response.get_json()["error"]


@pytest.mark.parametrize("status, error, words", [
    (429, {"message": "You exceeded your current quota", "code": "insufficient_quota"}, "no credits"),
    (429, {"message": "Rate limit reached", "code": "rate_limit_exceeded"}, "limiting"),
    (404, {"message": "The model does not exist"}, "does not offer"),
    (500, {"message": "boom"}, "(500)"),
])
def test_other_provider_errors_become_plain_messages(client, http, status, error, words):
    client.post("/api/assistant/provider", json={"provider": "openai", "api_key": OPENAI_KEY})
    http.status, http.error = status, error
    response = client.post("/api/assistant/ask?profile_id=2", json={"provider": "openai", "question": "Hi"})
    assert words in response.get_json()["error"]
    assert OPENAI_KEY not in response.get_data(as_text=True)


def test_other_provider_refusal_and_cut_off(client, http):
    client.post("/api/assistant/provider", json={"provider": "xai", "api_key": XAI_KEY})
    http.output = {"status": "completed", "output": [
        {"type": "message", "content": [{"type": "refusal", "refusal": "No."}]}]}
    answer = client.post("/api/assistant/ask?profile_id=2", json={"provider": "xai", "question": "Hi"}).get_json()
    assert answer["stop_reason"] == "refusal" and "Grok declined" in answer["answer"]
    http.output = {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "output": [
        {"type": "message", "content": [{"type": "output_text", "text": "Part"}]}]}
    answer = client.post("/api/assistant/ask?profile_id=2", json={"provider": "xai", "question": "Hi"}).get_json()
    assert answer["stop_reason"] == "max_tokens" and answer["answer"].startswith("Part") and "cut off" in answer["answer"]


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
        summary = sent_request()[1]["system"][1]["text"]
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
