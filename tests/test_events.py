import sqlite3

import pytest
from fastapi.testclient import TestClient

from ctxd import db, vectors
from ctxd.main import app
from tests.synthetic import make_events


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Point the app at a throwaway database, never the real ~/ctx-data
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    monkeypatch.setattr(vectors, "ensure_collection", lambda: None)  # no Qdrant needed
    with TestClient(app) as c:  # entering the context runs lifespan -> migrate()
        yield c


def rows(sql, *args):
    conn = sqlite3.connect(db.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_migration_creates_schema(client):
    tables = {r["name"] for r in rows("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"events", "memories", "conflicts", "retrievals", "clients"} <= tables
    assert rows("PRAGMA user_version")[0][0] == len(db.MIGRATIONS)
    assert rows("PRAGMA journal_mode")[0][0] == "wal"


def test_migrate_is_idempotent(client, capsys):
    db.migrate()
    assert "applied migration" not in capsys.readouterr().out


def test_synthetic_events_roundtrip(client):
    events = make_events(n_sessions=5, turns=4)
    ids = [client.post("/api/events", json=e).json()["id"] for e in events]
    assert ids == list(range(1, len(events) + 1))  # append-only, increasing ids
    stored = rows("SELECT * FROM events ORDER BY id")
    assert len(stored) == 20
    assert [r["content"] for r in stored] == [e["content"] for e in events]
    assert rows("SELECT COUNT(DISTINCT session_id) FROM events")[0][0] == 5
    assert all(r["ts"] for r in stored)


def test_missing_field_rejected(client):
    assert client.post("/api/events", json={"client": "curl"}).status_code == 422
    assert rows("SELECT COUNT(*) FROM events")[0][0] == 0


def test_sql_injection_text_is_stored_literally(client):
    evil = "x'); DROP TABLE events; --"
    client.post("/api/events", json={"client": "c", "session_id": "s", "role": "user", "content": evil})
    assert rows("SELECT content FROM events")[0]["content"] == evil


def test_invalid_memory_returns_422_not_500(client):
    r = client.post("/api/memories", json={"text": "x", "kind": "bogus"})
    assert r.status_code == 422 and "unknown kind" in r.json()["detail"]
    r = client.post("/api/memories", json={"text": "x", "kind": "profile", "tier": "secret"})
    assert r.status_code == 422
