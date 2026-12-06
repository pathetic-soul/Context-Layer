"""OpenAI-compatible proxy in front of Ollama.

Clients (Hermes, OpenClaw, raw Ollama apps) send requests to http://localhost:8765/v1 as if
it were Ollama. Today the proxy passes everything through unchanged. Day 9 edits the
messages on the way in; Day 10 captures the turns.
"""
import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

OLLAMA_V1 = "http://localhost:11434/v1"
router = APIRouter()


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
        return await _stream(body)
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
