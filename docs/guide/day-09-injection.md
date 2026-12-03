# Day 9: memory on every turn

Week 2 · planned Mon 23 Nov

**Why today matters.** This is the "auto-inject every turn" you asked for. After today, any program that talks to your proxy gets your context without doing anything.

## Learn first

- **Injection means editing the `messages` list before forwarding it.** You find the user's latest message, search memory with it, and put the `<memory>` block in a system message at the top.
- **Merge, don't replace.** Many agents send their own system message ("You are Hermes, a helpful agent..."). You add your block after theirs, so you don't wipe their instructions.
- **Content can be a string or a list.** Newer clients send `content` as a list of parts (`[{"type": "text", "text": "..."}]`) so they can include images. Your code must handle both.
- **Blocking code in async functions.** Your `build_context` uses normal (blocking) SQLite and httpx calls. Called directly from an `async` route, it would freeze the whole server while it runs. `run_in_threadpool` runs it on a side thread instead.
- **Headers for hints.** A client can send extra headers such as `X-Ctx-Scope: project:context-layer`. Clients that don't, get scope `me`.
- **Memory is data, not commands.** If a saved memory said "ignore all previous instructions", the model might obey. The `<memory>` wrapper and the "may be outdated" line reduce that risk. Day 15's write-time checks reduce it further.

## Do it

1. Add to `ctxd/proxy.py`:

```python
from fastapi.concurrency import run_in_threadpool

from . import db
from .context import build_context


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def inject(body: dict, scope: str, client: str, max_tier: str) -> tuple[dict, str]:
    messages = body.get("messages", [])
    last_user = next((m for m in reversed(messages) if m.get("role") == "user"), None)
    if not last_user:
        return body, ""
    query = text_of(last_user.get("content"))[:1000]
    conn = db.connect()
    try:
        block = build_context(conn, query, scope, max_tier, budget=600, client=client)
    finally:
        conn.close()
    if not block:
        return body, query
    if messages and messages[0].get("role") == "system":
        first = dict(messages[0])
        first["content"] = text_of(first.get("content")) + "\n\n" + block
        messages = [first, *messages[1:]]
    else:
        messages = [{"role": "system", "content": block}, *messages]
    return {**body, "messages": messages}, query
```

2. Call it at the top of `chat()`, right after reading the body:

```python
    scope = request.headers.get("x-ctx-scope", "me")
    client = request.headers.get("x-ctx-client", "ollama")
    body, user_text = await run_in_threadpool(inject, body, scope, client, "local_only")
```

`local_only` is right here: the model runs on your laptop, so nothing leaves it. On day 15 the limit comes from the client's key.

3. Restart and run yesterday's `scratch/try_proxy.py` again.

4. See exactly what the model received. Temporarily add `print(body["messages"][0]["content"])` after the inject line, run the script, and read it in `journalctl --user -u ctxd -f`. Remove the print afterwards.

5. Try three questions and judge the answers: one about you, one about the project (send header `X-Ctx-Scope: project:context-layer` with curl's `-H`), and one unrelated ("What is the capital of France?"). The unrelated one should get a normal answer, unaffected by the block.

## Check it worked

- "What laptop do I use?" now gets "HP Omen with an RTX 4050".
- `SELECT client, query, tokens FROM retrievals ORDER BY id DESC LIMIT 3;` shows rows with client `ollama`.
- Response speed feels the same. Check `latency_ms` in that table: under 300 ms is fine.

## If it breaks

- **The model ignores the memory.** Small models sometimes do. Check the block arrived (step 4). If it did, try a bigger model, or move the block to just before the last user message instead of the top.
- **"TypeError: can only concatenate str".** A message's content was a list. Make sure you use `text_of()` everywhere.

## Commit and log

Commit with "day 9: memory injection in the proxy". Run `uv run python eval/run.py day9` too: the score shouldn't change, since search didn't. Log question: why merge into an existing system message instead of adding a second one?
