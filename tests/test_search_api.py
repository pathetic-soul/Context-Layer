import json

import pytest
from fastapi.testclient import TestClient

from ctxd import db, search, vectors
from ctxd.main import app
from tests.test_search_keyword import add


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    monkeypatch.setattr(vectors, "ensure_collection", lambda: None)
    monkeypatch.setattr(search, "vector_hits", lambda q, tiers, scopes, limit=20: [])
    with TestClient(app) as c:
        conn = db.connect()
        add(conn, "pub", "Synthetic public fact about parsers", tier="public")
        add(conn, "loc", "Synthetic local-only fact about parsers", tier="local_only")
        conn.close()
        yield c


def rows(sql):
    conn = db.connect()
    try:
        return [dict(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def test_default_tier_hides_local_only(client):
    ids = [r["id"] for r in client.get("/api/search", params={"q": "parsers"}).json()]
    assert ids == ["pub"]


def test_local_only_visible_only_when_asked(client):
    ids = {r["id"] for r in client.get("/api/search", params={"q": "parsers", "max_tier": "local_only"}).json()}
    assert ids == {"pub", "loc"}


def test_bad_inputs_return_422(client):
    assert client.get("/api/search", params={"q": "x", "max_tier": "admin"}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "scopes": " , "}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "k": 0}).status_code == 422
    assert client.get("/api/search").status_code == 422  # q is required


def test_every_search_is_logged(client):
    client.get("/api/search", params={"q": "parsers"})
    [log] = rows("SELECT * FROM retrievals")
    assert log["client"] == "api" and log["query"] == "parsers"
    assert json.loads(log["scopes"]) == ["me"]
    assert json.loads(log["returned"]) == ["pub"]
    assert json.loads(log["candidates"])["keyword"] == ["pub"]
    assert log["tokens"] > 0 and log["latency_ms"] >= 0


def test_empty_search_is_still_logged(client):
    assert client.get("/api/search", params={"q": "zzzzqq"}).json() == []
    [log] = rows("SELECT * FROM retrievals")
    assert json.loads(log["returned"]) == [] and log["tokens"] == 0


def test_access_count_only_for_returned_memories(client):
    client.get("/api/search", params={"q": "parsers"})
    client.get("/api/search", params={"q": "parsers"})
    got = {r["id"]: r for r in rows("SELECT id, access_count, last_accessed FROM memories")}
    assert got["pub"]["access_count"] == 2 and got["pub"]["last_accessed"]
    assert got["loc"]["access_count"] == 0 and got["loc"]["last_accessed"] is None


def test_failed_tier_check_logs_nothing(client):
    client.get("/api/search", params={"q": "x", "max_tier": "admin"})
    assert rows("SELECT * FROM retrievals") == []
