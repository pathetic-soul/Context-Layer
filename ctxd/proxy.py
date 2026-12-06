"""OpenAI-compatible proxy in front of Ollama.

Clients (Hermes, OpenClaw, raw Ollama apps) send requests to http://localhost:8765/v1 as if
it were Ollama. Today the proxy passes everything through unchanged. Day 9 edits the
messages on the way in (non-streaming requests today, streaming next); Day 10 captures the turns.
"""
import httpx
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response, StreamingResponse

from . import db
from .context import build_context

OLLAMA_V1 = "http://localhost:11434/v1"
router = APIRouter()

QUERY_MAX_CHARS = 1000  # the search query is the start of the last user message, not all of it


def text_of(content) -> str:
    """The plain text of a message's `content`.

    OpenAI clients send either a string or a list of parts such as
    [{"type": "text", "text": "..."}, {"type": "image_url", ...}]. Only text parts count.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p["text"] for p in content
                        if isinstance(p, dict) and isinstance(p.get("text"), str) and p["text"])
    return ""


def user_query(messages: list) -> str:
    """What to search memory with: the text of the latest user message ("" if there is none)."""
    last = next((m for m in reversed(messages) if isinstance(m, dict) and m.get("role") == "user"), None)
    return text_of(last.get("content")).strip()[:QUERY_MAX_CHARS] if last else ""


def with_memory_block(body: dict, block: str) -> dict:
    """A copy of the request body with the memory block added to the system prompt.

    Merge, don't replace: if the client already sent a system message (an agent's own
    instructions), the block goes after its text. Otherwise a new system message is put first.
    The caller's body is never modified.
    """
    if not block:
        return body
    messages = list(body.get("messages") or [])
    if messages and isinstance(messages[0], dict) and messages[0].get("role") == "system":
        first = dict(messages[0])
        existing = text_of(first.get("content")).strip()
        first["content"] = f"{existing}\n\n{block}" if existing else block
        messages[0] = first
    else:
        messages.insert(0, {"role": "system", "content": block})
    return {**body, "messages": messages}


def inject(body: dict, scope: str, client: str, max_tier: str) -> dict:
    """Search memory with the latest user message and add the result to the system prompt.

    Blocking (SQLite, embeddings): call it through run_in_threadpool from async code.
    """
    query = user_query(body.get("messages") or [])
    if not query:
        return body
    conn = db.connect()
    try:
        block = build_context(conn, query, scope, max_tier, budget=600, client=client)
    finally:
        conn.close()
    return with_memory_block(body, block)


async def _with_memory(request: Request, body: dict) -> dict:
    """Headers are hints: X-Ctx-Scope picks the project scope, X-Ctx-Client names the caller.

    local_only is allowed because the model runs on this laptop; Day 15 takes the limit from
    the client's key instead.
    """
    scope = request.headers.get("x-ctx-scope", "me").strip() or "me"
    client = request.headers.get("x-ctx-client", "ollama").strip() or "ollama"
    return await run_in_threadpool(inject, body, scope, client, "local_only")


def _upstream_down(e: httpx.RequestError) -> JSONResponse:
    """Ollama is unreachable or timed out: say so with 502 instead of a bare 500."""
    return JSONResponse(
        {"error": {"message": f"upstream (Ollama) unavailable: {type(e).__name__}", "type": "bad_gateway"}},
        status_code=502,
    )


@router.get("/v1/models")
async def models():
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{OLLAMA_V1}/models")
    except httpx.RequestError as e:
        return _upstream_down(e)
    return JSONResponse(r.json(), status_code=r.status_code)


@router.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    if body.get("stream"):
        return await _stream(body)  # step 3 adds injection here
    body = await _with_memory(request, body)
    try:
        async with httpx.AsyncClient(timeout=600) as c:  # first call may wait while Ollama loads the model
            r = await c.post(f"{OLLAMA_V1}/chat/completions", json=body)
    except httpx.RequestError as e:
        return _upstream_down(e)
    return JSONResponse(r.json(), status_code=r.status_code)


async def _stream(body: dict):
    """Relay Ollama's Server-Sent Events line by line, as they arrive.

    The upstream request is opened before we return, so a down or erroring Ollama becomes a
    normal 502 or error body instead of a stream that dies halfway. No timeout while streaming:
    a slow model is not an error.
    """
    client = httpx.AsyncClient(timeout=None)
    try:
        upstream = await client.send(
            client.build_request("POST", f"{OLLAMA_V1}/chat/completions", json=body), stream=True)
    except httpx.RequestError as e:
        await client.aclose()
        return _upstream_down(e)

    if upstream.status_code >= 400:  # e.g. unknown model: pass Ollama's error through as JSON
        err = await upstream.aread()
        await upstream.aclose()
        await client.aclose()
        return Response(err, status_code=upstream.status_code,
                        media_type=upstream.headers.get("content-type", "application/json"))

    async def relay():
        try:
            async for line in upstream.aiter_lines():
                yield line + "\n"  # forward each line at once; do not collect the stream
        finally:  # runs even if the client disconnects halfway
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(relay(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
