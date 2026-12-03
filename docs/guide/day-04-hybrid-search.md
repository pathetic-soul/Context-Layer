# Day 4: hybrid search

Week 1 · planned Wed 18 Nov

**Why today matters.** This function decides what every AI tool sees about you. It is the most important 60 lines in the project, and the part your research will study.

## Learn first

- **Two searches, two strengths.** Keyword search finds exact names and numbers ("Qdrant", "4050"). Vector search finds paraphrases ("my laptop" → "HP Omen"). Each misses what the other catches.
- **Reciprocal rank fusion (RRF)** merges two ranked lists without comparing their scores, which are on different scales. Each result earns `1 / (60 + rank)` from each list it appears in. Results high in both lists win. The 60 is a standard constant that stops the first place from dominating.
- **Tier filtering happens inside the search, not after it.** A client allowed `private` searches only `public` and `private`. Filtering afterwards risks a bug that leaks.
- **Scopes.** A question in the context-layer repo searches `me` and `project:context-layer`. A general chat searches only `me`.
- **Logging every retrieval** records what was asked, what was found and how long it took. Your forgetting research needs exactly this data, so it starts today.
- **Sanitising FTS queries.** FTS5 treats some characters (`"`, `*`, `-`, `:`) as commands. You pull out plain words, quote each, and join them with `OR`.

## Do it

1. Create `ctxd/search.py`:

```python
import json
import re
import time

from . import vectors
from .embed import embed
from .memories import TIERS

RRF_K = 60


def allowed_tiers(max_tier: str) -> list[str]:
    return TIERS[: TIERS.index(max_tier) + 1]


def fts_query(q: str) -> str | None:
    words = re.findall(r"\w+", q.lower())
    return " OR ".join(f'"{w}"' for w in words) if words else None


def keyword_hits(conn, q, tiers, scopes, limit=20) -> list[str]:
    match = fts_query(q)
    if not match:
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


def search(conn, q, scopes, max_tier, k=8, client="unknown") -> list[dict]:
    start = time.perf_counter()
    tiers = allowed_tiers(max_tier)
    vec_hits = vectors.query(embed([q], mode="query")[0], tiers, scopes)
    kw_hits = keyword_hits(conn, q, tiers, scopes)

    scores: dict[str, float] = {}
    for rank, (mid, _score) in enumerate(vec_hits, start=1):
        scores[mid] = scores.get(mid, 0) + 1 / (RRF_K + rank)
    for rank, mid in enumerate(kw_hits, start=1):
        scores[mid] = scores.get(mid, 0) + 1 / (RRF_K + rank)
    top_ids = sorted(scores, key=scores.get, reverse=True)[:k]

    results = []
    for mid in top_ids:
        row = conn.execute("SELECT * FROM memories WHERE id = ?", (mid,)).fetchone()
        if row and row["tier"] in tiers:          # second check: belt and braces
            results.append({**dict(row), "score": round(scores[mid], 5)})

    with conn:
        conn.executemany(
            """UPDATE memories SET access_count = access_count + 1,
               last_accessed = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?""",
            [(r["id"],) for r in results],
        )
        conn.execute(
            """INSERT INTO retrievals (client, query, scopes, candidates, returned, tokens, latency_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (client, q, json.dumps(scopes),
             json.dumps({"vector": vec_hits, "keyword": kw_hits}),
             json.dumps([r["id"] for r in results]),
             sum(len(r["text"]) for r in results) // 4,
             (time.perf_counter() - start) * 1000),
        )
    return results
```

Read it slowly. Find the two searches, the fusion loop, the second tier check, and the logging.

2. Add the endpoint to `main.py` (import `search` from `.` as `s` to avoid a name clash):

```python
from . import search as s

@app.get("/api/search")
def search_endpoint(q: str, scopes: str = "me", max_tier: str = "private", k: int = 8):
    conn = db.connect()
    try:
        return s.search(conn, q, scopes.split(","), max_tier, k, client="api")
    finally:
        conn.close()
```

For now the caller chooses `max_tier`. On day 15 it will come from the client's key instead, so nobody can ask for more than they are allowed.

3. Add five more test memories with curl, mixing tiers. Include one `local_only` one, such as "Nishkarsh's NIMCET target is a top-10 rank".

4. Test both strengths and the filter:

```bash
# paraphrase: no shared words with the stored text
curl -s "http://localhost:8765/api/search?q=which+computer+do+I+have" | jq '.[].text'
# exact term
curl -s "http://localhost:8765/api/search?q=4050" | jq '.[].text'
# tier filter: the local_only memory must NOT appear
curl -s "http://localhost:8765/api/search?q=NIMCET&max_tier=private" | jq '.[].text'
# and must appear here
curl -s "http://localhost:8765/api/search?q=NIMCET&max_tier=local_only" | jq '.[].text'
```

## Check it worked

- The paraphrase query returns the Omen memory first.
- The NIMCET memory appears only with `max_tier=local_only`.
- `SELECT query, tokens, latency_ms FROM retrievals;` shows one row per search. Latency should be under 200 ms.

## If it breaks

- **"fts5: syntax error".** A character got through to `MATCH`. Print `fts_query(q)` and check its output.
- **Empty results for everything.** Check that the payload in Qdrant has `status: active` and the right scope. A typo in the scope ("Me" vs "me") filters everything out.

## Commit and log

Commit with "day 4: hybrid search with RRF, tier filter, retrieval log". Log question: in your own words, why does RRF ignore the raw scores?
