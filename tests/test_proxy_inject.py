import pytest
from fastapi.testclient import TestClient

from ctxd import db, proxy, search, vectors
from ctxd.main import app
from tests.test_search_keyword import add


class FakeUpstream:
    """Stands in for httpx.AsyncClient and records the body Ollama would have received."""
    sent = None

    def __init__(self, *a, **kw): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False

    async def post(self, url, json):
        FakeUpstream.sent = json

        class R:
            status_code = 200
            def json(self): return {"choices": [{"message": {"content": "ok"}}]}
        return R()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    monkeypatch.setattr(vectors, "ensure_collection", lambda: None)
    monkeypatch.setattr(search, "vector_hits", lambda q, tiers, scopes, limit=20: [])
    monkeypatch.setattr(proxy.httpx, "AsyncClient", FakeUpstream)
    FakeUpstream.sent = None
    with TestClient(app) as c:
        conn = db.connect()
        add(conn, "a", "Synthetic user owns a zebra laptop", scope="me", tier="local_only")
        add(conn, "b", "Synthetic project uses a zebra database", scope="project:demo")
        add(conn, "c", "Synthetic user always drinks tea", scope="me")
        with conn:  # 'fact' is found only by search; 'profile' (memory c) is always injected
            conn.execute("UPDATE memories SET kind = 'fact' WHERE id IN ('a', 'b')")
        conn.close()
        yield c


def ask(client, text, headers=None, extra=None):
    body = {"model": "m", "messages": [{"role": "user", "content": text}], **(extra or {})}
    r = client.post("/v1/chat/completions", json=body, headers=headers or {})
    assert r.status_code == 200
    return FakeUpstream.sent


def test_memory_block_is_added_as_system_message(client):
    sent = ask(client, "zebra laptop")
    assert sent["messages"][0]["role"] == "system"
    assert "<memory>" in sent["messages"][0]["content"] and "zebra laptop" in sent["messages"][0]["content"]
    assert sent["messages"][-1] == {"role": "user", "content": "zebra laptop"}
    assert sent["model"] == "m"


def test_existing_system_message_is_kept(client):
    body = {"model": "m", "messages": [{"role": "system", "content": "You are Hermes."},
                                       {"role": "user", "content": "zebra laptop"}]}
    client.post("/v1/chat/completions", json=body)
    msgs = FakeUpstream.sent["messages"]
    assert len(msgs) == 2 and msgs[0]["content"].startswith("You are Hermes.\n\n<memory>")


def test_unrelated_question_gets_only_the_always_on_profile(client):
    block = ask(client, "capital of France")["messages"][0]["content"]
    assert "drinks tea" in block and "zebra" not in block


def test_scope_header_picks_the_project(client):
    assert "zebra database" not in ask(client, "zebra")["messages"][0]["content"]
    sent = ask(client, "zebra", headers={"X-Ctx-Scope": "project:demo"})
    assert "zebra database" in sent["messages"][0]["content"]


def test_retrieval_is_logged_with_the_client_name(client):
    ask(client, "zebra laptop")
    ask(client, "zebra laptop", headers={"X-Ctx-Client": "hermes"})
    conn = db.connect()
    names = [r[0] for r in conn.execute("SELECT client FROM retrievals ORDER BY id")]
    conn.close()
    assert names == ["ollama", "hermes"]


def test_no_user_message_means_no_search(client):
    client.post("/v1/chat/completions", json={"model": "m", "messages": [{"role": "system", "content": "x"}]})
    assert FakeUpstream.sent["messages"] == [{"role": "system", "content": "x"}]
