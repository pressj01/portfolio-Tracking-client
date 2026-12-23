"""Ask Your Portfolio's saved conversations: saved on answering, listed, opened,
continued, renamed and deleted, per portfolio. The providers are faked."""

import itertools

import pytest

import assistant_history as history
from routes import profiles
import portfolio_assistant as pa
from test_portfolio_assistant import (  # noqa: F401
    KEY, OPENAI_KEY, XAI_KEY, FakeClient, client, http, save_key, sent_request)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """Each save a little later than the one before, so newest-first is certain."""
    ticks = itertools.count(1)
    monkeypatch.setattr(history, "_now", lambda: f"2026-12-23T10:00:{next(ticks):02d}.000+00:00")


def ask(client, question, profile=2, **extra):
    return client.post(f"/api/assistant/ask?profile_id={profile}", json={"question": question, **extra})


def listed(client, profile=2):
    return client.get(f"/api/assistant/conversations?profile_id={profile}").get_json()["conversations"]


def test_an_answer_is_saved_as_a_new_conversation(client):
    save_key(client)
    data = ask(client, "  Which holding\n is largest?  ").get_json()
    assert data["saved"] is True and isinstance(data["conversation_id"], int)
    [item] = listed(client)
    assert item["id"] == data["conversation_id"]
    assert item["title"] == "Which holding is largest?"
    assert item["provider"] == "anthropic"
    assert item["model"] == "claude-sonnet-5-6" and item["effort"] == "medium"
    assert item["message_count"] == 2
    opened = client.get(f"/api/assistant/conversations/{item['id']}?profile_id=2").get_json()
    assert [(m["role"], m["content"]) for m in opened["messages"]] == [
        ("user", "Which holding\n is largest?"), ("assistant", "TEST is your largest holding.")]
    assert opened["messages"][1]["model"] == "claude-sonnet-5-6"


def test_long_first_questions_make_short_titles():
    title = history.title_from("word " * 40)
    assert len(title) == history.TITLE_CHARS and title.endswith("…")
    assert history.title_from("   ") == "Conversation"


def test_continuing_sends_the_saved_turns_and_moves_it_to_the_top(client):
    save_key(client)
    first = ask(client, "First question?").get_json()["conversation_id"]
    second = ask(client, "Another topic?").get_json()["conversation_id"]
    assert [c["id"] for c in listed(client)] == [second, first]
    # The page's own history is ignored in favor of what was saved.
    data = ask(client, "And a follow-up?", conversation_id=first,
               history=[{"role": "user", "content": "made up"}, {"role": "assistant", "content": "not saved"}]).get_json()
    assert data["conversation_id"] == first
    _kind, sent = sent_request()
    assert sent["messages"] == [
        {"role": "user", "content": "First question?"},
        {"role": "assistant", "content": "TEST is your largest holding."},
        {"role": "user", "content": "And a follow-up?"},
    ]
    items = listed(client)
    assert [c["id"] for c in items] == [first, second]
    assert items[0]["message_count"] == 4 and items[0]["title"] == "First question?"


def test_a_failed_question_is_not_saved(client):
    import anthropic
    from test_portfolio_assistant import status_error

    save_key(client)
    FakeClient.fail_with = status_error(anthropic.RateLimitError, 429)
    assert ask(client, "Will this save?").status_code == 429
    assert listed(client) == []


def test_conversations_belong_to_their_portfolio(client):
    save_key(client)
    mine = ask(client, "Profile two question?").get_json()["conversation_id"]
    assert listed(client, profile=3) == []
    assert client.get(f"/api/assistant/conversations/{mine}?profile_id=3").status_code == 404
    assert client.patch(f"/api/assistant/conversations/{mine}?profile_id=3", json={"title": "x"}).status_code == 404
    assert client.delete(f"/api/assistant/conversations/{mine}?profile_id=3").status_code == 404
    assert client.post("/api/assistant/conversations/delete?profile_id=3", json={"all": True}).get_json() == {"deleted": 0}
    # Continuing another portfolio's conversation starts a new one instead.
    other = ask(client, "Profile three question?", profile=3, conversation_id=mine).get_json()["conversation_id"]
    assert other != mine
    _kind, sent = sent_request()
    assert sent["messages"] == [{"role": "user", "content": "Profile three question?"}]
    assert [c["message_count"] for c in listed(client)] == [2]


def test_a_conversation_is_continued_only_on_its_own_provider(client):
    save_key(client)
    mine = ask(client, "Asked of Claude?").get_json()["conversation_id"]
    conn = client.connect()
    try:
        assert history.history(conn, "profile:2", mine, "anthropic") is not None
        assert history.history(conn, "profile:2", mine, "openai") is None
    finally:
        conn.close()


def test_rename(client):
    save_key(client)
    cid = ask(client, "Original question?").get_json()["conversation_id"]
    renamed = client.patch(f"/api/assistant/conversations/{cid}?profile_id=2", json={"title": "  Income   check "})
    assert renamed.status_code == 200 and renamed.get_json()["conversation"]["title"] == "Income check"
    assert client.patch(f"/api/assistant/conversations/{cid}?profile_id=2", json={"title": " "}).status_code == 400
    assert listed(client)[0]["title"] == "Income check"


def test_delete_one_several_or_all(client):
    save_key(client)
    ids = [ask(client, f"Question {n}?").get_json()["conversation_id"] for n in range(5)]
    theirs = ask(client, "Profile three?", profile=3).get_json()["conversation_id"]
    assert client.delete(f"/api/assistant/conversations/{ids[0]}?profile_id=2").get_json() == {"deleted": 1}
    assert client.delete(f"/api/assistant/conversations/{ids[0]}?profile_id=2").status_code == 404
    several = client.post("/api/assistant/conversations/delete?profile_id=2", json={"ids": [ids[1], ids[2], theirs]})
    assert several.get_json() == {"deleted": 2}  # the other portfolio's id is left alone
    assert [c["id"] for c in listed(client)] == [ids[4], ids[3]]
    for bad in ({}, {"ids": []}, {"ids": ["1"]}, {"ids": [True]}, {"ids": 3}, {"all": "yes"}):
        assert client.post("/api/assistant/conversations/delete?profile_id=2", json=bad).status_code == 400
    assert client.post("/api/assistant/conversations/delete?profile_id=2", json={"all": True}).get_json() == {"deleted": 2}
    assert listed(client) == []
    assert [c["id"] for c in listed(client, profile=3)] == [theirs]
    conn = client.connect()
    try:
        assert conn.execute("SELECT COUNT(*) FROM assistant_messages WHERE conversation_id IN (%s)"
                            % ",".join(map(str, ids))).fetchone()[0] == 0
    finally:
        conn.close()


def test_api_keys_are_never_saved_with_conversations(client):
    save_key(client)
    cid = ask(client, "Which holding is largest?").get_json()["conversation_id"]
    assert KEY not in client.get("/api/assistant/conversations?profile_id=2").get_data(as_text=True)
    assert KEY not in client.get(f"/api/assistant/conversations/{cid}?profile_id=2").get_data(as_text=True)
    conn = client.connect()
    try:
        for table in ("assistant_conversations", "assistant_messages"):
            for row in conn.execute(f"SELECT * FROM {table}"):
                assert KEY not in " ".join(str(v) for v in tuple(row))
    finally:
        conn.close()


def test_an_answer_that_cannot_be_saved_still_reaches_the_page(client, monkeypatch):
    save_key(client)

    def broken(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(history, "save_exchange", broken)
    response = ask(client, "Still answered?")
    data = response.get_json()
    assert response.status_code == 200 and data["answer"] == "TEST is your largest holding."
    assert data["saved"] is False and data["conversation_id"] is None


def test_deleting_a_portfolio_deletes_its_conversations(client):
    save_key(client)
    ask(client, "Profile two?")
    kept = ask(client, "Profile three?", profile=3).get_json()["conversation_id"]
    conn = client.connect()
    try:
        deleted = profiles._delete_profile_records(conn, 2)
        conn.commit()
        assert deleted["assistant_conversations"] == 1 and deleted["assistant_messages"] == 2
        assert [r[0] for r in conn.execute("SELECT id FROM assistant_conversations")] == [kept]
    finally:
        conn.close()


def test_reopened_conversation_continues_with_follow_ups(client):
    """Bring a saved conversation back up and keep asking about the same topic."""
    save_key(client)
    topic = ask(client, "Which holdings pay me the most income?").get_json()["conversation_id"]
    ask(client, "Something unrelated?")
    opened = client.get(f"/api/assistant/conversations/{topic}?profile_id=2").get_json()
    # The page sends no history of its own: the saved turns are the context.
    for n in range(1, 3):
        data = ask(client, f"Follow-up {n}?", conversation_id=topic, model=opened["conversation"]["model"],
                   effort=opened["conversation"]["effort"]).get_json()
        assert data["conversation_id"] == topic and data["saved"] is True
    _kind, sent = sent_request()
    assert [m["content"] for m in sent["messages"]] == [
        "Which holdings pay me the most income?", "TEST is your largest holding.",
        "Follow-up 1?", "TEST is your largest holding.", "Follow-up 2?"]
    assert sent["model"] == "claude-sonnet-5-6" and sent["output_config"] == {"effort": "medium"}
    after = client.get(f"/api/assistant/conversations/{topic}?profile_id=2").get_json()
    assert [m["content"] for m in after["messages"] if m["role"] == "user"] == [
        "Which holdings pay me the most income?", "Follow-up 1?", "Follow-up 2?"]
    assert listed(client)[0]["id"] == topic and listed(client)[0]["message_count"] == 6


def test_a_long_conversation_sends_only_its_latest_turns(client):
    save_key(client)
    conn = client.connect()
    try:
        cid = None
        for n in range(15):  # 30 saved messages, more than the 20 sent
            cid = history.save_exchange(conn, "profile:2", "anthropic", cid, f"Q{n}?", f"A{n}.",
                                        "claude-sonnet-5-6", "medium")
    finally:
        conn.close()
    ask(client, "Latest?", conversation_id=cid)
    _kind, sent = sent_request()
    contents = [m["content"] for m in sent["messages"]]
    assert len(contents) == pa.MAX_HISTORY_MESSAGES + 1
    assert contents[0] == "Q5?" and sent["messages"][0]["role"] == "user"
    assert contents[-3:] == ["Q14?", "A14.", "Latest?"]
    assert listed(client)[0]["message_count"] == 32  # everything stays saved


def test_continuing_after_the_key_is_removed_needs_the_key_again(client):
    save_key(client)
    cid = ask(client, "Saved before the key was removed?").get_json()["conversation_id"]
    client.post("/api/assistant/provider", json={"clear_key": True})
    refused = ask(client, "One more?", conversation_id=cid)
    assert refused.status_code == 400 and refused.get_json()["needs_key"] is True
    # Still readable, and nothing was added to it.
    opened = client.get(f"/api/assistant/conversations/{cid}?profile_id=2").get_json()
    assert len(opened["messages"]) == 2
    save_key(client)
    assert ask(client, "One more?", conversation_id=cid).get_json()["conversation_id"] == cid
    assert listed(client)[0]["message_count"] == 4


@pytest.mark.parametrize("provider_id, key, model", [
    ("openai", OPENAI_KEY, "gpt-6.2-sol"),
    ("xai", XAI_KEY, "grok-4.7"),
])
def test_chatgpt_and_grok_conversations_continue_too(client, http, provider_id, key, model):
    client.post("/api/assistant/provider", json={"provider": provider_id, "api_key": key})
    first = ask(client, "Which pays most?", provider=provider_id, model=model, effort="low").get_json()
    cid = first["conversation_id"]
    item = listed(client)[0]
    assert item["provider"] == provider_id and item["model"] == model and item["effort"] == "low"
    ask(client, "And after that?", provider=provider_id, model=model, effort="low", conversation_id=cid)
    _, _url, _headers, sent = http.calls[-1]
    assert sent["input"][1:] == [
        {"role": "user", "content": "Which pays most?"},
        {"role": "assistant", "content": "TEST pays the most."},
        {"role": "user", "content": "And after that?"},
    ]
    assert listed(client)[0]["message_count"] == 4
    # Another tab can't pick it up: asking Claude with this id starts a new conversation.
    save_key(client)
    assert ask(client, "On Claude?", conversation_id=cid).get_json()["conversation_id"] != cid
