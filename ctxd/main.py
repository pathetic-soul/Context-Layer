import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from . import db, memories, proxy, vectors
from . import search as s
from .context import build_context
from .mcp_server import mcp



class _McpMount:
    """Forwards to the MCP app serving /mcp. The SDK's session manager can only run once,
    so lifespan builds a fresh app on each startup (one in production, many in tests)."""
    app = None

    async def __call__(self, scope, receive, send):
        await self.app(scope, receive, send)


mcp_mount = _McpMount()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()  # runs once when the server starts
    vectors.ensure_collection()
    mcp_mount.app = mcp.streamable_http_app(stateless_http=True, json_response=True)
    async with mcp.session_manager.run():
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
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        conn.close()
    return {"id": mid}


@app.get("/api/search")
def search_endpoint(q: str, scopes: str = "me", max_tier: str = "private", k: int = Query(8, ge=1, le=50)):
    scope_list = [x.strip() for x in scopes.split(",") if x.strip()]
    if not scope_list:
        raise HTTPException(status_code=422, detail="scopes must not be empty")
    conn = db.connect()
    try:
        return s.search(conn, q, scope_list, max_tier, k, client="api")
    except ValueError as e:  # unknown tier
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        conn.close()


@app.get("/api/context", response_class=PlainTextResponse)
def context_endpoint(q: str = "", scope: str = "me", max_tier: str = "private",
                     budget: int = Query(600, ge=1, le=4000), core: bool = True):
    """The memory block an AI should receive. Plain text so hooks can print it as is."""
    scope = scope.strip()
    if not scope:
        raise HTTPException(status_code=422, detail="scope must not be empty")
    conn = db.connect()
    try:
        return build_context(conn, q, scope, max_tier, budget, "api", core)
    except ValueError as e:  # unknown tier
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        conn.close()


app.include_router(proxy.router)  # before the "/" mount below
app.mount("/", mcp_mount)  # KEEP THIS LAST: it only catches paths no route above matched
