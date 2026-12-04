import re

from .memories import TIERS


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
