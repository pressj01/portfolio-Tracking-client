"""Ask Your Portfolio's Search the web option: off unless the page asks for it,
sent as each provider's own web search tool, and the cited pages returned and
saved with the answer. The providers are faked, so nothing leaves the machine."""

from types import SimpleNamespace

import anthropic
import pytest

import portfolio_assistant as pa
from test_portfolio_assistant import (  # noqa: F401
    KEY, OPENAI_KEY, XAI_KEY, FakeClient, client, http, save_key, sent_request, status_error)


def block(type_, **fields):
    return SimpleNamespace(type=type_, **fields)


def cite(url, title):
    return SimpleNamespace(type="web_search_result_location", url=url, title=title, cited_text="...")


SEARCH = [
    block("text", text="I'll look up the latest distribution."),
    block("server_tool_use", id="srvtoolu_1", name="web_search", input={"query": "TEST distribution announcement"}),
    block("web_search_tool_result", tool_use_id="srvtoolu_1", content=[]),
]
ANSWER = [
    block("text", text="TEST announced a ", citations=None),
    block("text", text="$0.80 monthly distribution", citations=[
        cite("https://example.com/test-news", "TEST declares distribution"),
        cite("javascript:alert(1)", "Not a web page"),
    ]),
    block("text", text=", which is in line with your summary.", citations=[
        cite("https://example.com/test-news", "TEST declares distribution")]),
]


def ask(client, **extra):
    return client.post("/api/assistant/ask?profile_id=2", json={"question": "Any news on TEST?", **extra})


def test_web_search_is_off_unless_asked_for(client):
    save_key(client)
    for flag in (None, False, "true", 1):
        data = ask(client, **({} if flag is None else {"web_search": flag})).get_json()
        _, sent = sent_request()
        assert "tools" not in sent
        assert pa.WEB_SEARCH_PROMPT not in sent["system"][0]["text"]
        assert data["web_search"] is False and data["sources"] == []
        assert "web_searches" not in data["usage"]


def test_claude_searches_and_returns_the_pages_it_cited(client):
    save_key(client)
    FakeClient.replies = [(SEARCH + ANSWER, "end_turn", {"server_tool_use": SimpleNamespace(web_search_requests=1)})]
    response = ask(client, web_search=True)
    data = response.get_json()
    assert response.status_code == 200
    _, sent = sent_request()
    assert sent["tools"] == [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]
    assert sent["system"][0]["text"].endswith(pa.WEB_SEARCH_PROMPT)
    # The narration before the search is dropped; the cited pieces join as written.
    assert data["answer"] == "TEST announced a $0.80 monthly distribution, which is in line with your summary."
    assert data["sources"] == [{"url": "https://example.com/test-news", "title": "TEST declares distribution"}]
    assert data["web_search"] is True and data["usage"]["web_searches"] == 1

    opened = client.get(f"/api/assistant/conversations/{data['conversation_id']}?profile_id=2").get_json()
    question, answer = opened["messages"]
    assert "sources" not in question
    assert answer["sources"] == data["sources"]


def test_a_paused_search_is_continued(client):
    save_key(client)
    FakeClient.replies = [
        (SEARCH, "pause_turn", {"server_tool_use": SimpleNamespace(web_search_requests=1)}),
        (ANSWER, "end_turn", {"server_tool_use": SimpleNamespace(web_search_requests=2)}),
    ]
    data = ask(client, web_search=True).get_json()
    streams = [c for c in FakeClient.calls if c[0] in ("stream", "beta.stream")]
    assert len(streams) == 2
    resent = streams[1][1]["messages"]
    assert resent[-2] == {"role": "user", "content": "Any news on TEST?"}
    assert resent[-1]["role"] == "assistant"
    assert [b["type"] for b in resent[-1]["content"]] == ["text", "server_tool_use", "web_search_tool_result"]
    assert data["answer"].startswith("TEST announced a $0.80")
    assert data["usage"]["web_searches"] == 3 and data["usage"]["input_tokens"] == 2000


def test_a_search_that_keeps_pausing_stops(client):
    save_key(client)
    FakeClient.replies = [(SEARCH, "pause_turn", {})] * (pa.MAX_PAUSE_CONTINUES + 1)
    data = ask(client, web_search=True).get_json()
    assert len([c for c in FakeClient.calls if c[0] in ("stream", "beta.stream")]) == pa.MAX_PAUSE_CONTINUES + 1
    assert "web search ran long" in data["answer"]


def test_web_search_turned_off_for_the_key(client):
    save_key(client)
    FakeClient.fail_with = status_error(anthropic.BadRequestError, 400, "Web search is not enabled for this organization")
    response = ask(client, web_search=True)
    assert response.status_code == 400 and "Search the web" in response.get_json()["error"]


@pytest.mark.parametrize("provider_id, key, model, capped", [
    ("openai", OPENAI_KEY, "gpt-6.2-sol", True),
    ("xai", XAI_KEY, "grok-4.7", False),
])
def test_other_providers_search_with_their_own_tool(client, http, provider_id, key, model, capped):
    client.post("/api/assistant/provider", json={"provider": provider_id, "api_key": key})
    http.output = {
        "status": "completed", "model": model,
        "output": [
            {"type": "web_search_call", "id": "ws_1", "status": "completed", "action": {"type": "search"}},
            {"type": "web_search_call", "id": "ws_2", "status": "completed", "action": {"type": "open_page"}},
            {"type": "message", "content": [{
                "type": "output_text", "text": "TEST raised its payout ([1](https://example.com/a)).",
                "annotations": [
                    {"type": "url_citation", "url": "https://example.com/a", "title": "1", "start_index": 0, "end_index": 5},
                    {"type": "url_citation", "url": "ftp://example.com/b", "title": "B"},
                ]}]},
        ],
        "usage": {"input_tokens": 700, "output_tokens": 30},
    }
    data = client.post("/api/assistant/ask?profile_id=2", json={
        "provider": provider_id, "model": model, "question": "Any news on TEST?", "web_search": True}).get_json()
    sent = http.calls[-1][3]
    assert sent["tools"] == [{"type": "web_search"}]
    assert ("max_tool_calls" in sent) is capped
    assert sent["input"][0]["content"].startswith(pa.SYSTEM_PROMPT + "\n\n" + pa.WEB_SEARCH_PROMPT)
    assert data["sources"] == [{"url": "https://example.com/a", "title": "example.com"}]
    assert data["usage"]["web_searches"] == 2


def test_other_providers_leave_search_out_when_off(client, http):
    client.post("/api/assistant/provider", json={"provider": "openai", "api_key": OPENAI_KEY})
    data = client.post("/api/assistant/ask?profile_id=2", json={
        "provider": "openai", "model": "gpt-6.2-sol", "question": "Which pays most?"}).get_json()
    sent = http.calls[-1][3]
    assert "tools" not in sent and "max_tool_calls" not in sent
    assert pa.WEB_SEARCH_PROMPT not in sent["input"][0]["content"]
    assert data["sources"] == [] and data["web_search"] is False


def test_grok_citation_list_is_used_without_inline_citations(client, http):
    client.post("/api/assistant/provider", json={"provider": "xai", "api_key": XAI_KEY})
    http.output = {
        "status": "completed", "model": "grok-4.7",
        "output": [{"type": "message", "content": [{"type": "output_text", "text": "No recent change."}]}],
        "citations": ["https://example.com/c", "https://example.com/c", {"url": "https://example.com/d", "title": "D"}],
        "usage": {},
    }
    data = client.post("/api/assistant/ask?profile_id=2", json={
        "provider": "xai", "model": "grok-4.7", "question": "Any news?", "web_search": True}).get_json()
    assert data["sources"] == [{"url": "https://example.com/c", "title": "example.com"},
                               {"url": "https://example.com/d", "title": "D"}]


def test_other_provider_search_errors_say_what_to_do(client, http):
    client.post("/api/assistant/provider", json={"provider": "openai", "api_key": OPENAI_KEY})
    http.status, http.error = 400, {"message": "Tool 'web_search' is not supported with this model."}
    response = client.post("/api/assistant/ask?profile_id=2", json={
        "provider": "openai", "model": "gpt-6-luna", "effort": "none", "question": "News?", "web_search": True})
    assert response.status_code == 400 and "turn off Search the web" in response.get_json()["error"]
