import re

from . import vectors
from .embed import embed
from .memories import TIERS

RRF_K = 60  # standard constant: stops first place from dominating


def allowed_tiers(max_tier: str) -> list[str]:
    """A caller may read its own tier and everything below it. Unknown tier raises."""
    return TIERS[: TIERS.index(max_tier) + 1]


def fts_query(q: str) -> str | None:
    """Turn free text into a safe FTS5 query: plain words, each quoted, joined by OR."""
    words = re.findall(r"\w+", q.lower())
    return " OR ".join(f'"{w}"' for w in words) if words else None


def keyword_hits(conn, q, tiers, scopes, limit=20) -> list[str]:
    """Memory ids matching the words in q, best first. Tier and scope filter run inside the SQL."""
    match = fts_query(q)
    if not match or not tiers or not scopes:
        return []
    t = ",".join("?" * len(tiers))
    s = ",".join("?" * len(scopes))
    rows = conn.execute(
        f"""SELECT f.memory_id FROM memories_fts f
            JOIN memories m ON m.id = f.memory_id
            WHERE memories_fts MATCH ? AND m.status = 'active'
              AND m.tier IN ({t}) AND m.scope IN ({s})
            ORDER BY bm25(memories_fts) LIMIT ?""",
        (match, *tiers, *scopes, limit),
    ).fetchall()
    return [r["memory_id"] for r in rows]


def vector_hits(q, tiers, scopes, limit=20) -> list[tuple[str, float]]:
    """(memory id, similarity) pairs from Qdrant, best first. Filters run inside Qdrant."""
    if not tiers or not scopes:
        return []
    return vectors.query(embed([q], mode="query")[0], tiers, scopes, limit=limit)


def rrf_fuse(*ranked_lists: list[str], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal rank fusion. Each id earns 1/(k+rank) per list it appears in.
    Only ranks are used, never raw scores, because the two searches score on different scales."""
    scores: dict[str, float] = {}
    for ranked in ranked_lists:
        for rank, mid in enumerate(ranked, start=1):
            scores[mid] = scores.get(mid, 0) + 1 / (k + rank)
    return scores


def search(conn, q, scopes, max_tier, k=8) -> list[dict]:
    """Hybrid search: keyword + vector, fused by RRF, top k memories as dicts with a score."""
    tiers = allowed_tiers(max_tier)  # raises on an unknown tier
    vec = vector_hits(q, tiers, scopes)
    kw = keyword_hits(conn, q, tiers, scopes)

    scores = rrf_fuse([mid for mid, _ in vec], kw)
    top_ids = sorted(scores, key=scores.get, reverse=True)[:k]

    results = []
    for mid in top_ids:
        row = conn.execute("SELECT * FROM memories WHERE id = ?", (mid,)).fetchone()
        # second check, independent of the index filters: belt and braces
        if row and row["tier"] in tiers and row["scope"] in scopes and row["status"] == "active":
            results.append({**dict(row), "score": round(scores[mid], 5)})
    return results
