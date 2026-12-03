# Day 3: meaning as numbers

Week 1 · planned Tue 17 Nov

**Why today matters.** "Which laptop do I have?" and "Omen with RTX 4050" share no words. Today you make it possible to find one from the other.

## Learn first

- **An embedding model reads a sentence and outputs a list of numbers.** `nomic-embed-text` outputs 768 of them. Think of it as coordinates in a space with 768 directions. Sentences with similar meaning land close together.
- **Prefixes matter for this model.** `nomic-embed-text` was trained to see `search_document: ` before text you store and `search_query: ` before questions. Using them improves results.
- **Qdrant stores points.** A point is an id, a vector, and a **payload**: a small JSON of labels such as tier and scope. You can filter by payload while searching ("only `public` memories").
- **A collection** is Qdrant's version of a table. All vectors in it must have the same length, here 768.
- **FTS5 is SQLite's keyword search.** You create a special "virtual table" and SQLite builds an index of every word in it.
- **One write, three places.** A memory goes into the `memories` table (the truth), the FTS table (for words) and Qdrant (for meaning). If Qdrant is ever lost, you rebuild it from SQLite.
- Skim the [Qdrant quickstart](https://qdrant.tech/documentation/quickstart/) and the first section of [SQLite FTS5](https://www.sqlite.org/fts5.html).

## Do it

1. Start Qdrant in Docker. `--restart unless-stopped` makes it come back after a reboot. `-v` keeps its data in a folder on your disk.

```bash
mkdir -p ~/ctx-data/qdrant
docker run -d --name qdrant --restart unless-stopped \
  -p 127.0.0.1:6333:6333 \
  -v ~/ctx-data/qdrant:/qdrant/storage \
  qdrant/qdrant
curl -s http://localhost:6333/collections | jq   # expect an empty list
```

Open `http://localhost:6333/dashboard` in your browser: Qdrant has its own viewer.

2. Try an embedding by hand to see what it is:

```bash
curl -s http://localhost:11434/api/embed \
  -d '{"model":"nomic-embed-text","input":["search_document: I use an HP Omen"]}' \
  | jq '.embeddings[0] | length'     # prints 768
```

3. Add the library: `uv add qdrant-client`

4. Create `ctxd/embed.py`:

```python
import httpx

OLLAMA = "http://localhost:11434"
EMBED_MODEL = "nomic-embed-text"
DIM = 768


def embed(texts: list[str], mode: str = "document") -> list[list[float]]:
    prefix = "search_document: " if mode == "document" else "search_query: "
    r = httpx.post(
        f"{OLLAMA}/api/embed",
        json={"model": EMBED_MODEL, "input": [prefix + t for t in texts]},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["embeddings"]
```

5. Create `ctxd/vectors.py`:

```python
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, FieldCondition, Filter, MatchAny, MatchValue, PointStruct, VectorParams,
)

from .embed import DIM

client = QdrantClient(url="http://localhost:6333")
COLLECTION = "memories"


def ensure_collection() -> None:
    if not client.collection_exists(COLLECTION):
        client.create_collection(
            COLLECTION, vectors_config=VectorParams(size=DIM, distance=Distance.COSINE)
        )


def upsert(memory_id: str, vector: list[float], payload: dict) -> None:
    client.upsert(COLLECTION, points=[PointStruct(id=memory_id, vector=vector, payload=payload)])


def set_payload(memory_id: str, payload: dict) -> None:
    client.set_payload(COLLECTION, payload=payload, points=[memory_id])


def query(vector, tiers, scopes, limit=20, status="active"):
    flt = Filter(must=[
        FieldCondition(key="tier", match=MatchAny(any=tiers)),
        FieldCondition(key="scope", match=MatchAny(any=scopes)),
        FieldCondition(key="status", match=MatchValue(value=status)),
    ])
    res = client.query_points(COLLECTION, query=vector, query_filter=flt, limit=limit)
    return [(str(p.id), p.score) for p in res.points]
```

6. Add a second migration to `MIGRATIONS` in `db.py`. This is your first real migration: a new list item, never an edit to the first one.

```python
    """
    CREATE VIRTUAL TABLE memories_fts USING fts5(memory_id UNINDEXED, text);
    """,
```

`UNINDEXED` means "store this column but don't search its words".

7. Create `ctxd/memories.py`. This is the single function every part of the system will use to save a memory.

```python
import json
import uuid

from . import vectors
from .embed import embed

KINDS = {"preference", "profile", "decision", "code", "episode", "idea"}
TIERS = ["public", "private", "local_only"]


def create_memory(conn, text, kind, scope, tier="local_only", status="active",
                  confidence=1.0, source_agent=None, source_session=None,
                  source_event_ids=None, vector=None) -> str:
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind}")
    if tier not in TIERS:
        raise ValueError(f"unknown tier {tier}")
    mid = str(uuid.uuid4())
    vector = vector or embed([text])[0]      # embed before writing, so a failure saves nothing
    with conn:
        conn.execute(
            """INSERT INTO memories (id, text, kind, scope, tier, status, confidence,
               source_agent, source_session, source_event_ids)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (mid, text, kind, scope, tier, status, confidence, source_agent,
             source_session, json.dumps(source_event_ids or [])),
        )
        conn.execute("INSERT INTO memories_fts (memory_id, text) VALUES (?, ?)", (mid, text))
    vectors.upsert(mid, vector, {"scope": scope, "tier": tier, "status": status, "kind": kind})
    return mid
```

8. In `main.py`, call `vectors.ensure_collection()` in `lifespan` right after `db.migrate()` (import `vectors` and `memories` at the top), and add:

```python
class MemoryIn(BaseModel):
    text: str
    kind: str
    scope: str = "me"
    tier: str = "local_only"


@app.post("/api/memories")
def add_memory(m: MemoryIn):
    conn = db.connect()
    try:
        mid = memories.create_memory(conn, m.text, m.kind, m.scope, m.tier, source_agent="api")
    finally:
        conn.close()
    return {"id": mid}
```

9. Restart and add a memory:

```bash
systemctl --user restart ctxd
curl -s -X POST http://localhost:8765/api/memories -H "Content-Type: application/json" \
  -d '{"text":"Nishkarsh uses an HP Omen laptop with an RTX 4050 (6 GB VRAM) and 64 GB RAM","kind":"profile","tier":"private"}' | jq
```

## Check it worked

- The curl returns an id like `"3f1c..."`.
- In SQLite: `SELECT * FROM memories_fts WHERE memories_fts MATCH 'omen';` finds it.
- In the Qdrant dashboard, the `memories` collection has 1 point with your payload.

## If it breaks

- **"Connection refused" on 6333.** Qdrant isn't running: `docker ps`, then `docker start qdrant`.
- **"model not found".** Run `ollama pull nomic-embed-text`.
- **"Vector dimension error".** The collection was created with a different size. Delete it in the dashboard and restart.

## Commit and log

Commit with "day 3: embeddings, qdrant, fts5, create_memory". Log question: why embed *before* writing to SQLite instead of after?
