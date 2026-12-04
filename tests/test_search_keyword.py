import pytest

from ctxd import db, search


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    db.migrate()
    c = db.connect()
    yield c
    c.close()


def add(conn, mid, text, tier="private", scope="me", status="active"):
    """Insert straight into SQLite + FTS. Keyword search needs no embeddings."""
    with conn:
        conn.execute(
            "INSERT INTO memories (id, text, kind, scope, tier, status) VALUES (?, ?, 'profile', ?, ?, ?)",
            (mid, text, scope, tier, status),
        )
        conn.execute("INSERT INTO memories_fts (memory_id, text) VALUES (?, ?)", (mid, text))


def test_allowed_tiers_are_cumulative():
    assert search.allowed_tiers("public") == ["public"]
    assert search.allowed_tiers("private") == ["public", "private"]
    assert search.allowed_tiers("local_only") == ["public", "private", "local_only"]


def test_unknown_tier_raises_instead_of_widening():
    with pytest.raises(ValueError):
        search.allowed_tiers("admin")


@pytest.mark.parametrize("q,expected", [
    ("Omen laptop", '"omen" OR "laptop"'),
    ('say "hi" * -x:y', '"say" OR "hi" OR "x" OR "y"'),
    ("   ", None),
    ('"*-:', None),
])
def test_fts_query_keeps_only_plain_words(q, expected):
    assert search.fts_query(q) == expected


def test_exact_term_is_found(conn):
    add(conn, "a", "Synthetic user has an RTX 4050 GPU")
    add(conn, "b", "Synthetic user likes dark mode")
    assert search.keyword_hits(conn, "4050", ["public", "private"], ["me"]) == ["a"]


def test_tier_filter_excludes_higher_tiers(conn):
    add(conn, "pub", "Synthetic target is a top rank", tier="public")
    add(conn, "loc", "Synthetic target rank is top ten", tier="local_only")
    assert search.keyword_hits(conn, "target", search.allowed_tiers("private"), ["me"]) == ["pub"]
    assert set(search.keyword_hits(conn, "target", search.allowed_tiers("local_only"), ["me"])) == {"pub", "loc"}


def test_scope_filter(conn):
    add(conn, "me1", "Synthetic note about parsers", scope="me")
    add(conn, "proj", "Synthetic note about parsers in the project", scope="project:context-layer")
    assert search.keyword_hits(conn, "parsers", ["private"], ["me"]) == ["me1"]
    assert set(search.keyword_hits(conn, "parsers", ["private"], ["me", "project:context-layer"])) == {"me1", "proj"}


def test_only_active_memories_are_returned(conn):
    add(conn, "old", "Synthetic editor is vim", status="superseded")
    add(conn, "new", "Synthetic editor is helix", status="pending_review")
    add(conn, "ok", "Synthetic editor is neovim")
    assert search.keyword_hits(conn, "editor", ["private"], ["me"]) == ["ok"]


def test_better_match_ranks_first(conn):
    add(conn, "weak", "Synthetic memory about databases and many other unrelated words here")
    add(conn, "strong", "databases databases")
    assert search.keyword_hits(conn, "databases", ["private"], ["me"])[0] == "strong"


def test_hostile_query_does_not_break_or_leak(conn):
    add(conn, "a", "Synthetic harmless memory", tier="local_only")
    for q in ['"; DROP TABLE memories; --', "a* OR b", "NEAR(", "'", ""]:
        assert search.keyword_hits(conn, q, ["public"], ["me"]) == []
    assert conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 1


def test_empty_filters_return_nothing(conn):
    add(conn, "a", "Synthetic harmless memory")
    assert search.keyword_hits(conn, "harmless", [], ["me"]) == []
    assert search.keyword_hits(conn, "harmless", ["private"], []) == []
