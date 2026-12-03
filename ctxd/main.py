import json
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from . import db


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()  # runs once when the server starts
    yield


app = FastAPI(title="ctxd", version="0.0.2", lifespan=lifespan)


class EventIn(BaseModel):
    client: str
    session_id: str
    role: str  # "user", "assistant" or "system"
    content: str
    meta: dict | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/events")
def add_event(ev: EventIn):
    conn = db.connect()
    with conn:  # commits at the end of the block, or undoes everything on error
        cur = conn.execute(
            "INSERT INTO events (client, session_id, role, content, meta) VALUES (?, ?, ?, ?, ?)",
            (ev.client, ev.session_id, ev.role, ev.content,
             json.dumps(ev.meta) if ev.meta else None),
        )
    conn.close()
    return {"id": cur.lastrowid}
