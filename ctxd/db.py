import os
import sqlite3
from pathlib import Path

DATA_DIR = Path(os.environ.get("CTX_DATA", Path.home() / "ctx-data"))
DB_PATH = DATA_DIR / "ctx.db"

NOW = "strftime('%Y-%m-%dT%H:%M:%fZ','now')"

# Append-only: never edit an old migration, add a new one.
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
    """
    CREATE VIRTUAL TABLE memories_fts USING fts5(memory_id UNINDEXED, text);
    """,
]


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["text"]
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
