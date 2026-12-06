"""OpenAI-compatible proxy in front of Ollama.

Clients (Hermes, OpenClaw, raw Ollama apps) send requests to http://localhost:8765/v1 as if
it were Ollama. Today the proxy passes everything through unchanged. Day 9 edits the
messages on the way in; Day 10 captures the turns.
"""
import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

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
    # Non-streaming only for now. Step 3 adds the "stream": true branch.
    try:
        async with httpx.AsyncClient(timeout=600) as c:  # first call may wait while Ollama loads the model
            r = await c.post(f"{OLLAMA_V1}/chat/completions", json=body)
    except httpx.RequestError as e:
        return _upstream_down(e)
    return JSONResponse(r.json(), status_code=r.status_code)
