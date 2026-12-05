import asyncio

import pytest

from ctxd import db, mcp_server, memories, search, vectors
from tests.test_search_keyword import add


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    db.migrate()
    monkeypatch.setattr(search, "vector_hits", lambda q, tiers, scopes, limit=20: [])
    monkeypatch.setattr(memories, "embed", lambda texts: [[0.1] * 768 for _ in texts])
    monkeypatch.setattr(vectors, "upsert", lambda *a, **k: None)
    c = db.connect()
    yield c
    c.close()


def run(coro):
    return asyncio.run(coro)


def test_exactly_three_tools_with_instruction_style_descriptions():
    tools = {t.name: t for t in run(mcp_server.mcp.list_tools())}
    assert set(tools) == {"context", "search", "remember"}
    assert "FIRST" in tools["context"].description
    assert "secrets" in tools["remember"].description
    assert all(t.description.strip() for t in tools.values())


def test_remember_schema_requires_text_and_kind():
    tool = next(t for t in run(mcp_server.mcp.list_tools()) if t.name == "remember")
    assert set(tool.input_schema["required"]) == {"text", "kind"}


def test_context_with_no_memories_says_so(conn):
    assert mcp_server.context("anything") == "(no saved context)"


def test_context_returns_the_memory_block(conn):
    add(conn, "p", "Synthetic user studies computing")
    with conn:
        conn.execute("UPDATE memories SET kind='profile'")
    out = mcp_server.context("computing")
    assert out.startswith("<memory>") and "studies computing" in out


def test_context_never_returns_local_only(conn):
    add(conn, "f", "Synthetic family fact about computing", tier="local_only")
    assert mcp_server.context("computing") == "(no saved context)"


def test_search_returns_texts_and_hides_local_only(conn):
    add(conn, "a", "Synthetic note about parsers", tier="private")
    add(conn, "b", "Synthetic secret about parsers", tier="local_only")
    assert mcp_server.search("parsers") == ["Synthetic note about parsers"]


def test_search_scope_and_empty_scope(conn):
    add(conn, "me1", "Synthetic note about parsers")
    add(conn, "pr", "Synthetic project parsers note", scope="project:context-layer")
    assert mcp_server.search("parsers") == ["Synthetic note about parsers"]
    assert len(mcp_server.search("parsers", scope="project:context-layer")) == 2
    assert mcp_server.search("parsers", scope="  ") == ["Synthetic note about parsers"]


def test_search_clamps_k(conn):
    for i in range(3):
        add(conn, f"m{i}", f"Synthetic shared word {i}")
    assert len(mcp_server.search("shared", k=0)) == 1
    assert len(mcp_server.search("shared", k=-5)) == 1
    assert len(mcp_server.search("shared", k=10**9)) == 3


def test_remember_saves_private_with_mcp_as_source(conn):
    out = mcp_server.remember("Synthetic user prefers uv over pip", "preference")
    assert out.startswith("saved ")
    row = conn.execute("SELECT * FROM memories").fetchone()
    assert (row["tier"], row["source_agent"], row["scope"], row["kind"]) == ("private", "mcp", "me", "preference")
    assert conn.execute("SELECT COUNT(*) FROM memories_fts").fetchone()[0] == 1


def test_remember_then_search_finds_it(conn):
    mcp_server.remember("Synthetic user prefers uv over pip", "preference")
    assert mcp_server.search("uv") == ["Synthetic user prefers uv over pip"]


def test_remember_rejects_bad_kind_and_saves_nothing(conn):
    with pytest.raises(ValueError):
        mcp_server.remember("x", "bogus")
    assert conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 0


def test_tools_log_their_client_as_mcp(conn):
    add(conn, "a", "Synthetic note about parsers")
    mcp_server.search("parsers")
    assert conn.execute("SELECT client FROM retrievals").fetchone()[0] == "mcp"
