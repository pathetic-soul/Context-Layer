# Day 10: capture every turn

Week 2 · planned Tue 24 Nov

**Why today matters.** Reading memory is half the system. Today the proxy starts *writing*: every exchange through it lands in the raw log, which is what the extractor will learn from.

## Learn first

- **A turn is one user message plus the assistant's reply.** You log both as two rows in `events`.
- **Sessions.** Events are grouped by `session_id`, so the extractor can read a whole conversation. Clients don't send a session id, so you make one: client name + today's date + a short hash of the conversation's *first* user message. Every turn of the same chat shares its first message, so it gets the same id.
- **A hash** turns any text into a short fixed string. The same text always gives the same hash. `hashlib.sha1(text.encode()).hexdigest()[:10]` is enough here.
- **Capturing a stream.** While relaying the pieces, you also parse them and collect the text. When the stream ends, you write the full reply.
- **Your agents' settings.** Hermes and OpenClaw each have a setting for which server they call. You need to find it in their own docs or config files, and point it at the proxy.

## Do it

1. Add to `ctxd/proxy.py`:

```python
import datetime
import hashlib
import json


def session_id_for(body: dict, client: str, header_value: str | None) -> str:
    if header_value:
        return header_value
    first_user = next((text_of(m.get("content")) for m in body.get("messages", [])
                       if m.get("role") == "user"), "")
    digest = hashlib.sha1(first_user[:500].encode()).hexdigest()[:10]
    return f"{client}-{datetime.date.today()}-{digest}"


def log_turn(client: str, session_id: str, user_text: str, reply: str, model: str) -> None:
    conn = db.connect()
    try:
        with conn:
            for role, content in (("user", user_text), ("assistant", reply)):
                if content:
                    conn.execute(
                        "INSERT INTO events (client, session_id, role, content, meta) VALUES (?, ?, ?, ?, ?)",
                        (client, session_id, role, content, json.dumps({"model": model})),
                    )
    finally:
        conn.close()
```

2. Update `chat()`. Work out the session id **before** injecting (it reads the original messages), then log in both branches:

```python
@router.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    scope = request.headers.get("x-ctx-scope", "me")
    client = request.headers.get("x-ctx-client", "ollama")
    session = session_id_for(body, client, request.headers.get("x-ctx-session"))
    model = body.get("model", "")
    body, user_text = await run_in_threadpool(inject, body, scope, client, "local_only")

    if body.get("stream"):
        async def relay():
            parts: list[str] = []
            try:
                async with httpx.AsyncClient(timeout=None) as c:
                    async with c.stream("POST", f"{OLLAMA_V1}/chat/completions", json=body) as r:
                        async for line in r.aiter_lines():
                            if line.startswith("data: ") and line != "data: [DONE]":
                                try:
                                    delta = json.loads(line[6:])["choices"][0]["delta"]
                                    parts.append(delta.get("content") or "")
                                except (ValueError, KeyError, IndexError):
                                    pass
                            yield line + "\n"
            finally:
                await run_in_threadpool(log_turn, client, session, user_text, "".join(parts), model)
        return StreamingResponse(relay(), media_type="text/event-stream")

    async with httpx.AsyncClient(timeout=600) as c:
        r = await c.post(f"{OLLAMA_V1}/chat/completions", json=body)
    data = r.json()
    reply = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    await run_in_threadpool(log_turn, client, session, user_text, reply, model)
    return JSONResponse(data, status_code=r.status_code)
```

`finally` means the turn is logged even if the client disconnects halfway.

3. Restart, have a three-message conversation with `scratch/try_proxy.py` (extend it to keep a `messages` list and loop on `input()`), then check:

```sql
SELECT session_id, role, substr(content, 1, 60) FROM events ORDER BY id DESC LIMIT 6;
```

All rows of the conversation should share one `session_id`.

4. Point Hermes at the proxy. Look in its config for a provider setting such as `base_url`, `api_base`, `OPENAI_BASE_URL` or an Ollama host. Set it to `http://localhost:8765/v1`, and choose the OpenAI-compatible provider type if it asks. If it only supports Ollama's own format (paths starting `/api/chat`), note that in `LEARNING.md`. You can add a pass-through for that format later. Don't solve it today.

5. Do the same for OpenClaw. Where a client lets you add headers, add `X-Ctx-Client: hermes` or `openclaw`, so the log shows who said what.

## Check it worked

- One three-message chat produces six rows with the same `session_id`.
- A Hermes conversation appears in `events`, and Hermes answers questions about you.
- Your memory block shows up in Hermes's replies without you asking.

## If it breaks

- **The assistant row is empty.** Your parse didn't match. Print one raw `line` and compare its shape to the code.
- **Each turn gets a new session id.** The client changes its first message each time, for example by adding a timestamp. Send `X-Ctx-Session` from that client if it allows custom headers.

## Commit and log

Commit with "day 10: proxy captures turns into events". Log question: what private things did you just say to a local model that are now in `events`? This is why tiers come on day 15.
