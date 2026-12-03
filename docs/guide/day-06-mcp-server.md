# Day 6: the MCP server

Week 1 · planned Fri 20 Nov

**Why today matters.** MCP is the one plug that Claude Code, Codex, Cursor and the Claude app all accept. Write three tools once and every one of those agents can use them.

## Learn first

- **An MCP server offers tools.** Each tool has a name, a description, and typed inputs. The AI reads the description and decides when to call it.
- **The description is a prompt.** "Searches memories" gets ignored. "Call this FIRST in every conversation" gets used. You are writing instructions for another AI.
- **Transport** is how messages travel. You use **streamable HTTP**: the agent sends HTTP requests to one URL, here `http://localhost:8765/mcp`. (The other transport, stdio, runs the server as a child process. You don't need it.)
- **Few tools, clear names.** Agents get confused by 15 similar tools. You expose three: `context`, `search`, `remember`.
- **Mounting.** The MCP SDK gives you a small web app. You attach ("mount") it inside your FastAPI app, so one process serves both.
- Read the README of the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), the "FastMCP" and "Streamable HTTP" sections (20 minutes). If its interface differs from the code below, follow the README: the SDK changes faster than this guide.

## Do it

1. Install: `uv add "mcp[cli]"`

2. Create `ctxd/mcp_server.py`:

```python
from mcp.server.fastmcp import FastMCP

from . import db, memories
from .context import build_context
from .search import search as run_search

mcp = FastMCP("ctx", stateless_http=True, json_response=True)


@mcp.tool()
def context(query: str = "", scope: str = "me") -> str:
    """Call this FIRST at the start of every conversation or task.
    Returns saved facts about the user (Nishkarsh): who he is, his preferences,
    and decisions for the current project. query: the user's request.
    scope: 'me', or 'project:<repo-name>' when working inside a repository."""
    conn = db.connect()
    try:
        return build_context(conn, query, scope, max_tier="private", client="mcp") or "(no saved context)"
    finally:
        conn.close()


@mcp.tool()
def search(query: str, scope: str = "me", k: int = 8) -> list[str]:
    """Search saved memories when you need a specific past fact or decision
    that context() did not include."""
    conn = db.connect()
    try:
        scopes = ["me"] if scope == "me" else ["me", scope]
        return [m["text"] for m in run_search(conn, query, scopes, "private", k, client="mcp")]
    finally:
        conn.close()


@mcp.tool()
def remember(text: str, kind: str, scope: str = "me") -> str:
    """Save ONE durable fact that should outlive this conversation: a decision made,
    a preference the user stated, a code convention, or a fact about the user.
    Write one short third-person sentence, e.g. 'Nishkarsh prefers uv over pip'.
    kind: one of preference, profile, decision, code, idea.
    Never save secrets, passwords or API keys."""
    conn = db.connect()
    try:
        mid = memories.create_memory(conn, text, kind, scope, tier="private", source_agent="mcp")
        return f"saved {mid}"
    finally:
        conn.close()
```

The tier is fixed to `private` for now. Day 15 replaces it with the calling client's limit and a privacy check.

3. Wire it into `main.py`. Two changes: the MCP session manager must run inside your `lifespan`, and the mount must be the **very last line** of the file. Routes are matched in order, so a mount at `/` placed last only catches paths your own routes didn't.

```python
from .mcp_server import mcp

mcp_app = mcp.streamable_http_app()     # serves the path /mcp

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()
    vectors.ensure_collection()
    async with mcp.session_manager.run():
        yield

# ... all your @app routes stay here ...

app.mount("/", mcp_app)                 # KEEP THIS LAST
```

`mcp_app` must be created before `lifespan` runs, which is why it sits near the top.

4. Restart, then open the MCP Inspector, a test tool from the MCP project:

```bash
systemctl --user restart ctxd
npx @modelcontextprotocol/inspector
```

In the page it opens, choose transport **Streamable HTTP**, URL `http://localhost:8765/mcp`, then **Connect**. Open **Tools → List Tools**.

5. In the Inspector, call `context` with query "what laptop do I use". Call `remember` with a test fact, then `search` for it.

## Check it worked

- The Inspector lists exactly three tools with your descriptions.
- `context` returns your `<memory>` block.
- A fact saved with `remember` is found by `search` and by `ctx search`.
- `curl http://localhost:8765/health` still works, which proves the mount didn't swallow your routes.

## If it breaks

- **404 on `/mcp`.** Check the mount line exists and is last. Some SDK versions serve at `/mcp/` with a trailing slash: try both in the Inspector.
- **"Task group is not initialized".** The `async with mcp.session_manager.run()` line is missing from `lifespan`.
- **`/health` returns 404.** A route was added after the mount. Move the mount to the end.

## Commit and log

Commit with "day 6: MCP server with context, search, remember". Log question: rewrite one tool description to be clearer, and note why.
