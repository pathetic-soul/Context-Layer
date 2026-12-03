# Day 2: the database and the raw log

Week 1 · planned Mon 16 Nov

**Why today matters.** You chose to keep raw transcripts forever. Today you build the table that holds them, plus the tables every later day writes to.

## Learn first

- **A table is a spreadsheet with strict columns.** Each column has a type: `TEXT`, `INTEGER`, `REAL` (decimal).
- **A primary key** is the column that uniquely names each row, like a roll number.
- **SQL in four words:** `CREATE TABLE` makes a table, `INSERT` adds a row, `SELECT` reads rows, `UPDATE` changes them.
- **`?` placeholders.** Never build SQL by gluing strings with user text in it. Write `VALUES (?, ?)` and pass the values separately. This blocks "SQL injection", where text tricks the database into running commands.
- **WAL mode** lets one process write while others read. You need it because the server, the CLI and background jobs all touch the same file.
- **Migrations.** SQLite stores a number called `user_version`. Your code keeps a list of changes. On start it applies any change whose number is above `user_version`, then raises it. You never edit an old migration. You only add new ones.
- **Pydantic** checks incoming JSON. You describe the shape as a class, and FastAPI rejects anything that doesn't match.

## Do it

1. Create `ctxd/db.py`:

```python
import os
import sqlite3
from pathlib import Path

DATA_DIR = Path(os.environ.get("CTX_DATA", Path.home() / "ctx-data"))
DB_PATH = DATA_DIR / "ctx.db"

NOW = "strftime('%Y-%m-%dT%H:%M:%fZ','now')"

MIGRATIONS = [
    f"""
    CREATE TABLE events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts TEXT NOT NULL DEFAULT ({NOW}),
        client TEXT NOT NULL,
        session_id TEXT NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        meta TEXT
    );
    CREATE INDEX idx_events_session ON events(session_id, id);

    CREATE TABLE memories (
        id TEXT PRIMARY KEY,
        text TEXT NOT NULL,
        kind TEXT NOT NULL,
        scope TEXT NOT NULL,
        tier TEXT NOT NULL DEFAULT 'local_only',
        status TEXT NOT NULL DEFAULT 'active',
        confidence REAL NOT NULL DEFAULT 1.0,
        source_agent TEXT,
        source_session TEXT,
        source_event_ids TEXT,
        created_at TEXT NOT NULL DEFAULT ({NOW}),
        last_accessed TEXT,
        access_count INTEGER NOT NULL DEFAULT 0,
        superseded_by TEXT
    );

    CREATE TABLE conflicts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        existing_id TEXT NOT NULL,
        candidate_id TEXT NOT NULL,
        reason TEXT,
        created_at TEXT NOT NULL DEFAULT ({NOW}),
        resolved_at TEXT,
        resolution TEXT
    );

    CREATE TABLE retrievals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts TEXT NOT NULL DEFAULT ({NOW}),
        client TEXT,
        query TEXT,
        scopes TEXT,
        candidates TEXT,
        returned TEXT,
        tokens INTEGER,
        latency_ms REAL
    );

    CREATE TABLE clients (
        name TEXT PRIMARY KEY,
        key_hash TEXT NOT NULL UNIQUE,
        max_tier TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT ({NOW})
    );
    """,
]


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row   # rows behave like dicts: row["text"]
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def migrate() -> None:
    conn = connect()
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, sql in enumerate(MIGRATIONS[version:], start=version + 1):
        conn.executescript(sql)
        conn.execute(f"PRAGMA user_version = {number}")
        print(f"applied migration {number}")
    conn.commit()
    conn.close()
```

Notice the `memories` table already has every field from the plan's memory model. Read each column and find it in `plan.md`.

2. Replace `ctxd/main.py`:

```python
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from . import db


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()        # runs once when the server starts
    yield               # the server runs while we wait here


app = FastAPI(title="ctxd", version="0.0.2", lifespan=lifespan)


class EventIn(BaseModel):
    client: str
    session_id: str
    role: str            # "user", "assistant" or "system"
    content: str
    meta: dict | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/events")
def add_event(ev: EventIn):
    conn = db.connect()
    with conn:   # commits at the end of the block, or undoes everything on error
        cur = conn.execute(
            "INSERT INTO events (client, session_id, role, content, meta) VALUES (?, ?, ?, ?, ?)",
            (ev.client, ev.session_id, ev.role, ev.content,
             json.dumps(ev.meta) if ev.meta else None),
        )
    conn.close()
    return {"id": cur.lastrowid}
```

3. Restart and send an event:

```bash
systemctl --user restart ctxd
curl -s -X POST http://localhost:8765/api/events \
  -H "Content-Type: application/json" \
  -d '{"client":"curl","session_id":"test-1","role":"user","content":"I use an HP Omen with an RTX 4050"}' | jq
```

4. Look inside the database directly. This habit will save you hours later.

```bash
sqlite3 ~/ctx-data/ctx.db
.tables
.schema events
SELECT id, ts, client, content FROM events;
PRAGMA user_version;
.quit
```

## Check it worked

- The curl returns `{"id": 1}`, and the next one returns `{"id": 2}`.
- `.tables` shows `clients conflicts events memories retrievals` (plus an internal `sqlite_sequence`).
- `PRAGMA user_version` prints `1`.
- Restarting the server does not print "applied migration" a second time.

## If it breaks

- **422 Unprocessable Entity.** Your JSON is missing a field. The reply says which one. This is Pydantic doing its job.
- **"table events already exists".** You edited the migration after it ran. While nothing important is stored, delete the file (`rm ~/ctx-data/ctx.db*`) and restart. After day 5, never do this: add a new migration instead.

## Commit and log

`git add . && git commit -m "day 2: sqlite schema, migrations, event log"`. Log question: why must the `events` table never be edited?
