import sqlite3

import pytest

from ctxd import db, memories, vectors


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    db.migrate()
    c = db.connect()
    calls = []
    monkeypatch.setattr(memories, "embed", lambda texts: [[0.1] * 768 for _ in texts])
    monkeypatch.setattr(vectors, "upsert", lambda mid, vec, payload: calls.append((mid, len(vec), payload)))
    yield c, calls
    c.close()


def test_create_memory_writes_table_fts_and_vector(conn):
    conn, calls = conn
    mid = memories.create_memory(conn, "Synthetic user owns a test laptop", "profile", "me", "private")
    row = conn.execute("SELECT * FROM memories WHERE id=?", (mid,)).fetchone()
    assert row["tier"] == "private" and row["status"] == "active"
    hit = conn.execute("SELECT memory_id FROM memories_fts WHERE memories_fts MATCH 'laptop'").fetchone()
    assert hit["memory_id"] == mid
    assert calls == [(mid, 768, {"scope": "me", "tier": "private", "status": "active", "kind": "profile"})]


def test_default_tier_fails_closed(conn):
    conn, calls = conn
    mid = memories.create_memory(conn, "Something sensitive", "episode", "me")
    assert conn.execute("SELECT tier FROM memories WHERE id=?", (mid,)).fetchone()[0] == "local_only"


@pytest.mark.parametrize("kind,tier", [("bogus", "private"), ("profile", "secret")])
def test_invalid_values_rejected_and_nothing_saved(conn, kind, tier):
    conn, calls = conn
    with pytest.raises(ValueError):
        memories.create_memory(conn, "x", kind, "me", tier)
    assert conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 0
    assert calls == []


def test_embedding_failure_saves_nothing(conn, monkeypatch):
    conn, calls = conn
    def boom(texts):
        raise RuntimeError("ollama down")
    monkeypatch.setattr(memories, "embed", boom)
    with pytest.raises(RuntimeError):
        memories.create_memory(conn, "x", "profile", "me")
    assert conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 0
