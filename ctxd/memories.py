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
    vector = vector or embed([text])[0]  # embed first: a failure saves nothing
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
