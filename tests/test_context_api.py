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
        add(conn, "p", "Synthetic user studies computing", tier="public")
        add(conn, "f", "Synthetic family fact about computing", tier="local_only")
        with conn:
            conn.execute("UPDATE memories SET kind='profile'")
        conn.close()
        yield c


def test_returns_plain_text_memory_block(client):
    r = client.get("/api/context", params={"q": "computing"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert r.text.startswith("<memory>") and "studies computing" in r.text


def test_default_tier_hides_local_only_and_opt_in_shows_it(client):
    assert "family" not in client.get("/api/context", params={"q": "computing"}).text
    assert "family" in client.get("/api/context", params={"q": "computing", "max_tier": "local_only"}).text


def test_empty_result_is_an_empty_body(client):
    assert client.get("/api/context", params={"q": "zzzz", "core": "false"}).text == ""


def test_core_flag_off_returns_only_hits(client):
    assert client.get("/api/context", params={"q": "", "core": "false"}).text == ""


def test_bad_inputs_return_422(client):
    assert client.get("/api/context", params={"max_tier": "admin"}).status_code == 422
    assert client.get("/api/context", params={"scope": " "}).status_code == 422
    assert client.get("/api/context", params={"budget": 0}).status_code == 422
    assert client.get("/api/context", params={"budget": 99999}).status_code == 422
