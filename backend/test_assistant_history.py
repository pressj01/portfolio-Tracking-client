"""Ask Your Portfolio's saved conversations: saved on answering, listed, opened,
continued, renamed and deleted, per portfolio. The providers are faked."""

import itertools

import pytest

import assistant_history as history
from routes import profiles
from test_portfolio_assistant import KEY, FakeClient, client, save_key, sent_request  # noqa: F401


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
