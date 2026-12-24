"""Saved Ask Your Portfolio conversations (tables from schema migration 15).

Each conversation belongs to one profile or aggregate, by the same scope key the
Action Center uses ('profile:N' or 'aggregate:N'), and to the provider whose tab
it was asked in. Every function takes that scope key and touches only that
scope's conversations, so one portfolio's history never shows in another's.

Only the questions, the answers, the model and effort that answered and, for
an answer that searched the web, the pages it cited are stored: never an API
key or the portfolio summary sent with each question.
"""

from __future__ import annotations

import datetime
import json
import re

TITLE_CHARS = 80
MAX_DELETE_IDS = 1000


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")


def title_from(question):
    """A conversation's title: its first question on one line, shortened."""
    text = re.sub(r"\s+", " ", str(question or "")).strip()
    if len(text) <= TITLE_CHARS:
        return text or "Conversation"
    return text[:TITLE_CHARS - 1].rstrip() + "…"


def _summary(row):
    return {
        "id": row["id"],
        "provider": row["provider"],
        "title": row["title"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "message_count": row["message_count"],
        "model": row["model"],
        "effort": row["effort"],
    }


_SUMMARY_SQL = """
    SELECT c.id, c.provider, c.title, c.created_at, c.updated_at,
           (SELECT COUNT(*) FROM assistant_messages m WHERE m.conversation_id = c.id) AS message_count,
           (SELECT m.model FROM assistant_messages m WHERE m.conversation_id = c.id AND m.role = 'assistant'
             ORDER BY m.id DESC LIMIT 1) AS model,
           (SELECT m.effort FROM assistant_messages m WHERE m.conversation_id = c.id AND m.role = 'assistant'
             ORDER BY m.id DESC LIMIT 1) AS effort
      FROM assistant_conversations c
"""


def list_conversations(conn, scope_key):
    """This scope's conversations, the most recently used first."""
    rows = conn.execute(_SUMMARY_SQL + " WHERE c.scope_key = ? ORDER BY c.updated_at DESC, c.id DESC",
                        (scope_key,)).fetchall()
    return [_summary(r) for r in rows]


def get_conversation(conn, scope_key, conversation_id):
    """The conversation and its messages in order, or None if this scope has no such conversation."""
    row = conn.execute(_SUMMARY_SQL + " WHERE c.scope_key = ? AND c.id = ?",
                       (scope_key, conversation_id)).fetchone()
    if row is None:
        return None
    messages = conn.execute(
        "SELECT role, content, model, effort, sources, created_at FROM assistant_messages "
        "WHERE conversation_id = ? ORDER BY id", (conversation_id,)).fetchall()
    return {"conversation": _summary(row), "messages": [_message(m) for m in messages]}


def _message(row):
    message = dict(row)
    sources = _sources(message.pop("sources"))
    if sources:
        message["sources"] = sources
    return message


def _sources(text):
    """A saved answer's cited pages; [] for none or anything unreadable."""
    try:
        found = json.loads(text) if text else []
    except ValueError:
        return []
    if not isinstance(found, list):
        return []
    return [{"url": s["url"], "title": str(s.get("title") or s["url"])} for s in found
            if isinstance(s, dict) and isinstance(s.get("url"), str)
            and s["url"].lower().startswith(("https://", "http://"))]


def history(conn, scope_key, conversation_id, provider_id):
    """The saved turns to send with the next question, or None when the
    conversation isn't this scope's or was asked on another provider."""
    found = conn.execute(
        "SELECT provider FROM assistant_conversations WHERE scope_key = ? AND id = ?",
        (scope_key, conversation_id)).fetchone()
    if found is None or found["provider"] != provider_id:
        return None
    rows = conn.execute(
        "SELECT role, content FROM assistant_messages WHERE conversation_id = ? ORDER BY id",
        (conversation_id,)).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in rows]


def save_exchange(conn, scope_key, provider_id, conversation_id, question, answer, model, effort, sources=None):
    """Add one answered question to its conversation, starting a new one when
    ``conversation_id`` is missing or isn't this scope's and provider's.
    ``sources`` are the pages the answer cited ([{url, title}]), if it
    searched the web. Returns the conversation's id. Commits."""
    now = _now()
    if conversation_id is not None and history(conn, scope_key, conversation_id, provider_id) is None:
        conversation_id = None
    if conversation_id is None:
        cur = conn.execute(
            "INSERT INTO assistant_conversations (scope_key, provider, title, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)", (scope_key, provider_id, title_from(question), now, now))
        conversation_id = cur.lastrowid
    else:
        conn.execute("UPDATE assistant_conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
    conn.executemany(
        "INSERT INTO assistant_messages (conversation_id, role, content, model, effort, sources, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(conversation_id, "user", question, None, None, None, now),
         (conversation_id, "assistant", answer, model, effort, json.dumps(sources) if sources else None, now)])
    conn.commit()
    return conversation_id


def rename(conn, scope_key, conversation_id, title):
    """Give a conversation a new title. Returns False if this scope has no such conversation."""
    text = re.sub(r"\s+", " ", str(title or "")).strip()[:200]
    if not text:
        raise ValueError("Enter a name for the conversation.")
    cur = conn.execute("UPDATE assistant_conversations SET title = ? WHERE scope_key = ? AND id = ?",
                       (text, scope_key, conversation_id))
    conn.commit()
    return cur.rowcount > 0


def delete(conn, scope_key, ids=None):
    """Delete the given conversations of this scope, or every one of them when
    ``ids`` is None. Ids from another scope are left alone. Returns how many
    were deleted. Commits."""
    if ids is None:
        where, params = "scope_key = ?", (scope_key,)
    else:
        ids = sorted({int(i) for i in ids})
        if not ids:
            return 0
        marks = ",".join("?" * len(ids))
        where, params = f"scope_key = ? AND id IN ({marks})", (scope_key, *ids)
    conn.execute(f"DELETE FROM assistant_messages WHERE conversation_id IN "
                 f"(SELECT id FROM assistant_conversations WHERE {where})", params)
    cur = conn.execute(f"DELETE FROM assistant_conversations WHERE {where}", params)
    conn.commit()
    return cur.rowcount
