"""The list_messages / list_chats MCP tools: compact output by default, chat by name,
unread_only from the read marker, chronological order for a date range, verbose escape hatch."""

import sqlite3

import pytest

import main
import whatsapp

GROUP = "120363000000000001@g.us"
TWIN_A = "120363000000000002@g.us"
TWIN_B = "120363000000000003@g.us"
ALICE = "12025550100@s.whatsapp.net"


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "messages.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE chats (jid TEXT PRIMARY KEY, name TEXT, last_message_time TIMESTAMP, last_read_time TIMESTAMP);
        CREATE TABLE messages (
            id TEXT, chat_jid TEXT, sender TEXT, content TEXT, timestamp TIMESTAMP,
            is_from_me BOOLEAN, media_type TEXT, filename TEXT, quoted_message_id TEXT,
            PRIMARY KEY (id, chat_jid)
        );
    """)
    conn.executemany(
        "INSERT INTO chats VALUES (?, ?, ?, ?)",
        [
            (GROUP, "Sportello", "2024-01-15 10:32:00+01:00", "2024-01-15 10:30:00+01:00"),
            (TWIN_A, "Soci Bari", "2024-01-14 09:00:00+01:00", None),
            (TWIN_B, "Soci Bari Nord", "2024-01-14 09:00:00+01:00", None),
        ],
    )
    conn.executemany(
        "INSERT INTO messages (id, chat_jid, sender, content, timestamp, is_from_me, media_type, quoted_message_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("m1", GROUP, ALICE, "ciao", "2024-01-15 10:29:00+01:00", 0, None, None),
            ("m2", GROUP, "me", "eccomi", "2024-01-15 10:30:00+01:00", 1, None, None),
            ("m3", GROUP, ALICE, "", "2024-01-15 10:31:00+01:00", 0, "image", None),
            ("m4", GROUP, ALICE, "visto?", "2024-01-15 10:32:00+01:00", 0, None, "m3"),
            ("x1", TWIN_A, ALICE, "altro", "2024-01-14 09:00:00+01:00", 0, None, None),
        ],
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(whatsapp, "MESSAGES_DB_PATH", str(path))
    monkeypatch.setattr(whatsapp, "get_sender_name", lambda jid: "Alice" if jid == ALICE else jid)


def test_chat_by_name_compact_and_chronological(store):
    out = main.list_messages(chat="sportello", after="2024-01-15")
    assert out["chat"] == {"jid": GROUP, "name": "Sportello"}
    assert [m["id"] for m in out["messages"]] == ["m1", "m2", "m3", "m4"]  # oldest first
    assert out["messages"][0] == {"id": "m1", "t": "2024-01-15 10:29", "from": "Alice (12025550100)", "text": "ciao"}
    assert out["messages"][1]["from"] == "Me"
    assert out["messages"][2] == {"id": "m3", "t": "2024-01-15 10:31", "from": "Alice (12025550100)", "media": "image"}
    assert out["messages"][3]["quoted"] == "m3"
    assert out["next_page"] is None


def test_unread_only_starts_after_read_marker(store):
    out = main.list_messages(chat=GROUP, unread_only=True)
    assert [m["id"] for m in out["messages"]] == ["m3", "m4"]


def test_ambiguous_name_returns_candidates(store):
    out = main.list_messages(chat="Soci")
    assert {c["jid"] for c in out["candidates"]} == {TWIN_A, TWIN_B}
    # An exact name wins over a partial one.
    assert main.list_messages(chat="soci bari")["chat"]["jid"] == TWIN_A


def test_unread_only_needs_a_chat(store):
    assert "error" in main.list_messages(unread_only=True)


def test_verbose_keeps_full_list(store):
    out = main.list_messages(chat_jid=GROUP, verbose=True, limit=1)
    assert isinstance(out, list) and out[0]["sender_jid"] == ALICE and out[0]["id"] == "m4"  # newest first


def test_list_chats_drops_empty_fields(store):
    chats = {c["jid"]: c for c in main.list_chats()}
    assert "last_message" not in chats[GROUP] and "last_read_time" not in chats[TWIN_A]
    assert chats[GROUP]["is_group"] is True
