# Day 8: the proxy

Week 2 · planned Sun 22 Nov

**Why today matters.** Local models and agents like Hermes can't be told "call this tool first" reliably. A proxy solves that: it sits between them and Ollama, so tomorrow it can add memory to every request without them knowing.

## Learn first

- **The OpenAI chat format has become the common language.** A request is JSON with a `model` and a list of `messages`, each with a `role` (`system`, `user`, `assistant`) and `content`. Ollama already speaks it at `http://localhost:11434/v1`.
- **A proxy pretends to be the server.** The client sends to `http://localhost:8765/v1` thinking it is Ollama. Your code passes the request on and passes the answer back. Today it changes nothing. Tomorrow it edits the messages on the way.
- **Streaming.** With `"stream": true`, the answer comes back in small pieces as the model writes them, using a format called Server-Sent Events: lines starting with `data: `, ending with `data: [DONE]`. Your proxy must pass each piece through immediately, or the client sees nothing until the end.
- **async.** Normal Python code waits while a request is in flight. `async` code can serve other requests during the wait. Streaming needs it. `httpx.AsyncClient` is the async version of the `httpx` you already use.
- **APIRouter** groups routes in their own file. You include it in `main.py`, **before** the MCP mount.

## Do it

1. Make sure you have a chat model. Any small one works today, for example `ollama pull qwen3:4b`. Use whichever model you already chat with if you have one.

2. Create `ctxd/proxy.py`:

```python
import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

OLLAMA_V1 = "http://localhost:11434/v1"
router = APIRouter()


@router.get("/v1/models")
async def models():
    async with httpx.AsyncClient() as c:
        r = await c.get(f"{OLLAMA_V1}/models")
    return JSONResponse(r.json(), status_code=r.status_code)


@router.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()

    if body.get("stream"):
        async def relay():
            async with httpx.AsyncClient(timeout=None) as c:
                async with c.stream("POST", f"{OLLAMA_V1}/chat/completions", json=body) as r:
                    async for line in r.aiter_lines():
                        yield line + "\n"
        return StreamingResponse(relay(), media_type="text/event-stream")

    async with httpx.AsyncClient(timeout=600) as c:
        r = await c.post(f"{OLLAMA_V1}/chat/completions", json=body)
    return JSONResponse(r.json(), status_code=r.status_code)
```

3. In `main.py`, after your routes and **before** `app.mount(...)`:

```python
from . import proxy
app.include_router(proxy.router)
```

4. Test without streaming, then with streaming (`-N` tells curl to print pieces as they arrive):

```bash
systemctl --user restart ctxd
curl -s http://localhost:8765/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"qwen3:4b","messages":[{"role":"user","content":"Say hi in five words"}]}' \
  | jq -r '.choices[0].message.content'

curl -N http://localhost:8765/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"qwen3:4b","stream":true,"messages":[{"role":"user","content":"Count to five"}]}'
```

5. Test it the way real clients will, with the OpenAI library. `uv add --dev openai`, then create `scratch/try_proxy.py`:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8765/v1", api_key="not-needed-yet")
stream = client.chat.completions.create(
    model="qwen3:4b", stream=True,
    messages=[{"role": "user", "content": "What laptop do I use?"}],
)
for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="", flush=True)
print()
```

Run it with `uv run python scratch/try_proxy.py`. The model has no idea what laptop you use. Remember this answer: tomorrow it changes.

## Check it worked

- The streaming curl prints many `data: {...}` lines, arriving gradually.
- The Python script prints text word by word.
- `/health` and `/mcp` still work.

## If it breaks

- **The stream arrives all at once.** Something is buffering. Make sure you `yield` each line and set `media_type="text/event-stream"`.
- **ReadTimeout on the first request.** Ollama is loading the model into the GPU. The first call can take 20 seconds or more. The stream branch has no timeout. Raise the other one if needed.

## Commit and log

Commit with "day 8: OpenAI-compatible proxy with streaming". Log question: what would break if the proxy collected the whole stream and sent it at the end?
