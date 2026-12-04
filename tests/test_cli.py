import httpx
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from ctxd import cli, db, search, vectors
from ctxd.main import app

runner = CliRunner()


@pytest.fixture()
def api(tmp_path, monkeypatch):
    """Point the CLI at the real app, with a temp DB and no Qdrant or Ollama."""
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    monkeypatch.setattr(vectors, "ensure_collection", lambda: None)
    monkeypatch.setattr(vectors, "upsert", lambda *a, **k: None)
    monkeypatch.setattr(search, "vector_hits", lambda q, tiers, scopes, limit=20: [])
    from ctxd import memories
    monkeypatch.setattr(memories, "embed", lambda texts: [[0.1] * 768 for _ in texts])
    with TestClient(app) as c:
        monkeypatch.setattr(cli.httpx, "post", lambda url, **kw: c.post(url, **{k: v for k, v in kw.items() if k != "timeout"}))
        monkeypatch.setattr(cli.httpx, "get", lambda url, **kw: c.get(url, **{k: v for k, v in kw.items() if k != "timeout"}))
        yield c


def run(*args):
    return runner.invoke(cli.app, list(args))


def test_help_lists_the_four_commands():
    out = run("--help").output
    for name in ("add", "search", "context", "park"):
        assert name in out


def test_add_then_search_then_context(api):
    r = run("add", "Synthetic user likes parsers", "--kind", "preference")
    assert r.exit_code == 0 and r.output.startswith("saved ")
    r = run("search", "parsers")
    assert r.exit_code == 0 and "[private/preference] Synthetic user likes parsers" in r.output
    r = run("context", "--q", "parsers")
    assert "<memory>" in r.output and "likes parsers" in r.output


def test_park_stores_an_idea_as_local_only(api):
    assert run("park", "Synthetic idea about voice").exit_code == 0
    conn = db.connect()
    row = conn.execute("SELECT kind, tier, scope FROM memories").fetchone()
    conn.close()
    assert (row["kind"], row["tier"], row["scope"]) == ("idea", "local_only", "me")


def test_context_respects_max_tier(api):
    run("add", "Synthetic family fact", "--tier", "local_only", "--kind", "profile")
    assert "family" not in run("context").output
    assert "family" in run("context", "--max-tier", "local_only").output


def test_server_error_is_one_line_with_exit_1(api):
    r = run("add", "x", "--kind", "bogus")
    assert r.exit_code == 1 and "error 422" in r.output and "unknown kind" in r.output
    assert "Traceback" not in r.output


def test_unreachable_server_gives_a_friendly_message(monkeypatch):
    def refuse(url, **kw):
        raise httpx.ConnectError("refused")
    monkeypatch.setattr(cli.httpx, "get", refuse)
    r = run("search", "x")
    assert r.exit_code == 1 and "cannot reach ctxd" in r.output and "Traceback" not in r.output


def test_token_is_sent_as_bearer_when_set(monkeypatch):
    monkeypatch.setattr(cli, "HEADERS", {"Authorization": "Bearer abc"})
    seen = {}
    def fake(url, **kw):
        seen.update(kw["headers"])
        return httpx.Response(200, json=[], request=httpx.Request("GET", url))
    monkeypatch.setattr(cli.httpx, "get", fake)
    run("search", "x")
    assert seen == {"Authorization": "Bearer abc"}
