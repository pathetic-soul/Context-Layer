import re

from .search import allowed_tiers, search

HEADER = (
    "Facts saved about the user (Nishkarsh) and the current project. "
    "They may be outdated; if the user says otherwise now, believe the user."
)


def core_memories(conn, max_tier, limit=15):
    """Always-true facts: active profile and preference memories in scope 'me'."""
    tiers = allowed_tiers(max_tier)  # raises on an unknown tier
    t = ",".join("?" * len(tiers))
    return conn.execute(
        f"""SELECT * FROM memories WHERE scope = 'me' AND status = 'active'
            AND kind IN ('profile', 'preference') AND tier IN ({t})
            ORDER BY access_count DESC, created_at DESC LIMIT ?""",
        (*tiers, limit),
    ).fetchall()


def _clean(text: str) -> str:
    """One line, and no way to close the <memory> block early from inside a memory."""
    one_line = " ".join(text.split())
    return re.sub(r"</?\s*memory\s*>", "", one_line, flags=re.IGNORECASE)


def build_context(conn, q, scope="me", max_tier="private", budget=600,
                  client="unknown", include_core=True) -> str:
    """The text block every connector hands to an AI: core facts first, then search hits,
    trimmed to a token budget. Empty string when there is nothing to say."""
    scopes = ["me"] if scope == "me" else ["me", scope]
    lines, seen, used = [], set(), 0
    core = core_memories(conn, max_tier) if include_core else []
    hits = search(conn, q, scopes, max_tier, k=8, client=client) if q.strip() else []
    for m in [*core, *hits]:
        if m["id"] in seen:
            continue
        line = f"- [{m['kind']}] {_clean(m['text'])}"
        cost = len(m["text"]) // 4 + 2  # rough tokens: 4 characters each
        if used + cost > budget:
            break
        seen.add(m["id"])
        used += cost
        lines.append(line)
    if not lines:
        return ""
    return "<memory>\n" + HEADER + "\n" + "\n".join(lines) + "\n</memory>"
