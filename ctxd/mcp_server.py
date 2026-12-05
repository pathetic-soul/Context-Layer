"""The three MCP tools every agent sees: context, search, remember.

The docstrings are the tool descriptions an AI reads, so they are written as instructions.
This module only defines the tools. Mounting them into FastAPI is a separate step (main.py).
"""
from mcp.server.mcpserver import MCPServer

from . import db, memories
from .context import build_context
from .search import search as run_search

MAX_K = 50

mcp = MCPServer(
    "ctx",
    instructions="Personal memory for Nishkarsh. Call `context` first in every conversation.",
)


def _scope(scope: str) -> str:
    return scope.strip() or "me"  # an empty scope from a sloppy caller means "me"


@mcp.tool()
def context(query: str = "", scope: str = "me") -> str:
    """Call this FIRST at the start of every conversation or task.
    Returns saved facts about the user (Nishkarsh): who he is, his preferences,
    and decisions for the current project. query: the user's request.
    scope: 'me', or 'project:<repo-name>' when working inside a repository."""
    conn = db.connect()
    try:
        # max_tier is fixed to private for now. Day 15 takes it from the calling client's key.
        return build_context(conn, query, _scope(scope), max_tier="private", client="mcp") or "(no saved context)"
    finally:
        conn.close()


@mcp.tool()
def search(query: str, scope: str = "me", k: int = 8) -> list[str]:
    """Search saved memories when you need a specific past fact or decision
    that context() did not include."""
    scope = _scope(scope)
    scopes = ["me"] if scope == "me" else ["me", scope]
    conn = db.connect()
    try:
        results = run_search(conn, query, scopes, "private", max(1, min(k, MAX_K)), client="mcp")
        return [m["text"] for m in results]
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
        # Written as `private`, never `public`. Day 15 adds the secret scanner and the client's tier.
        mid = memories.create_memory(conn, text, kind, _scope(scope), tier="private", source_agent="mcp")
        return f"saved {mid}"
    finally:
        conn.close()
