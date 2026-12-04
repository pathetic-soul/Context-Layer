import pytest

from ctxd import db, search
from tests.test_search_keyword import add


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ctx.db")
    db.migrate()
    c = db.connect()
    yield c
    c.close()


def fake_vectors(monkeypatch, hits):
    """Replace the Qdrant side with a fixed ranked list of (id, score)."""
    monkeypatch.setattr(search, "vector_hits", lambda q, tiers, scopes, limit=20: hits)


def test_rrf_rewards_appearing_in_both_lists():
    scores = search.rrf_fuse(["a", "b", "c"], ["c", "x"])
    assert scores["c"] > scores["a"] > scores["b"]
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["c"] == pytest.approx(1 / 63 + 1 / 61)


def test_rrf_ignores_raw_scores_and_handles_empty_lists():
    assert search.rrf_fuse([], []) == {}
    assert search.rrf_fuse(["a"], []) == {"a": pytest.approx(1 / 61)}


def test_paraphrase_found_by_vector_side_only(conn, monkeypatch):
    add(conn, "omen", "Synthetic user owns an HP Omen laptop")
    fake_vectors(monkeypatch, [("omen", 0.7)])
    res = search.search(conn, "which computer do I have", ["me"], "private")
    assert [r["id"] for r in res] == ["omen"]  # no shared words, so keyword found nothing


def test_exact_term_found_by_keyword_side_only(conn, monkeypatch):
    add(conn, "gpu", "Synthetic GPU is an RTX 4050")
    fake_vectors(monkeypatch, [])
    assert [r["id"] for r in search.search(conn, "4050", ["me"], "private")] == ["gpu"]


def test_hit_in_both_lists_outranks_hit_in_one(conn, monkeypatch):
    add(conn, "both", "Synthetic laptop is an Omen")
    add(conn, "vec_only", "Synthetic notebook computer")
    fake_vectors(monkeypatch, [("vec_only", 0.9), ("both", 0.8)])
    res = search.search(conn, "omen", ["me"], "private")
    assert [r["id"] for r in res] == ["both", "vec_only"]


def test_second_tier_check_blocks_an_index_that_leaks(conn, monkeypatch):
    add(conn, "secret", "Synthetic private research idea", tier="local_only")
    fake_vectors(monkeypatch, [("secret", 0.99)])  # pretend Qdrant ignored its filter
    assert search.search(conn, "research", ["me"], "private") == []


def test_second_check_also_covers_scope_and_status(conn, monkeypatch):
    add(conn, "other", "Synthetic other project note", scope="project:other")
    add(conn, "old", "Synthetic old note", status="superseded")
    fake_vectors(monkeypatch, [("other", 0.9), ("old", 0.8)])
    assert search.search(conn, "note", ["me"], "private") == []


def test_k_limits_results_and_scores_are_attached(conn, monkeypatch):
    for i in range(5):
        add(conn, f"m{i}", f"Synthetic shared word number {i}")
    fake_vectors(monkeypatch, [])
    res = search.search(conn, "shared", ["me"], "private", k=3)
    assert len(res) == 3 and all(r["score"] > 0 for r in res)


def test_unknown_tier_raises(conn, monkeypatch):
    fake_vectors(monkeypatch, [])
    with pytest.raises(ValueError):
        search.search(conn, "x", ["me"], "admin")


def test_vector_hits_skips_embedding_when_filters_empty(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("should not embed")
    monkeypatch.setattr(search, "embed", boom)
    assert search.vector_hits("x", [], ["me"]) == []
    assert search.vector_hits("x", ["public"], []) == []
