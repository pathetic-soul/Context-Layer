# Day 15: keys, tiers and the secret scanner

Week 3 · planned Sun 29 Nov

**Why today matters.** Until now any program on your laptop could ask for `max_tier=local_only` and get everything. Today each client gets its own key, the key decides its tier, and secrets can no longer enter memory at all. This is the most important safety day.

## Learn first

- **Authentication** answers "who is calling?". Each client sends `Authorization: Bearer <its key>`. The server looks the key up and knows the caller's name and maximum tier.
- **Store hashes, not keys.** You save `sha256(key)`. When a request comes in, you hash what it sent and compare. If someone copies your database, they get hashes, which can't be turned back into keys.
- **The server decides the tier, never the caller.** Every endpoint now ignores any `max_tier` the client sends and uses the one tied to its key.
- **A FastAPI dependency** is a function that runs before your endpoint (`Depends(require_client)`). If it raises an error, the endpoint never runs. One function protects every route.
- **Context variables.** MCP tools don't receive the HTTP request directly. A middleware reads the key, then stores the caller in a `ContextVar`, a value that is visible for the rest of that one request.
- **Secrets are blocked at two doors.** In `events` they are replaced with `[REDACTED]` before saving (the raw log is kept forever, so it must never hold a key). In `memories` a candidate containing a secret is rejected.
- **Tests** are small functions that check your code gives the right answer. `pytest` finds and runs them. The privacy rules are exactly the kind of code that must be tested, because a mistake is silent.

## Do it

1. Create `ctxd/security.py`:

```python
import hashlib
import re
import secrets
from contextvars import ContextVar

from fastapi import Header, HTTPException

from . import db

current_client: ContextVar[dict | None] = ContextVar("current_client", default=None)

SECRET_PATTERNS = [
    r"sk-[A-Za-z0-9_\-]{20,}",              # OpenAI-style
    r"sk-ant-[A-Za-z0-9_\-]{20,}",          # Anthropic
    r"gsk_[A-Za-z0-9]{20,}",                # Groq
    r"gh[pousr]_[A-Za-z0-9]{30,}",          # GitHub
    r"github_pat_[A-Za-z0-9_]{30,}",
    r"AKIA[0-9A-Z]{16}",                    # AWS
    r"AIza[0-9A-Za-z_\-]{35}",              # Google
    r"xox[abprs]-[A-Za-z0-9\-]{10,}",       # Slack
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
]


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> str:
    return "ctx_" + secrets.token_urlsafe(32)


def has_secret(text: str) -> bool:
    return any(re.search(p, text) for p in SECRET_PATTERNS)


def redact(text: str) -> str:
    for p in SECRET_PATTERNS:
        text = re.sub(p, "[REDACTED]", text)
    return text


def lookup(authorization: str) -> dict | None:
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        return None
    conn = db.connect()
    try:
        row = conn.execute("SELECT name, max_tier FROM clients WHERE key_hash = ?",
                           (hash_key(token),)).fetchone()
    finally:
        conn.close()
    return dict(row) if row else None


def require_client(authorization: str = Header(default="")) -> dict:
    client = lookup(authorization)
    if not client:
        raise HTTPException(status_code=401, detail="unknown or missing key")
    return client
```

2. Add a CLI command that writes straight to the database (it has to work before any key exists). In `cli.py`:

```python
@app.command("client-add")
def client_add(name: str, max_tier: str = typer.Option(..., help="public|private|local_only")):
    """Create a client key. The key is shown once."""
    from ctxd import db, security
    key = security.new_key()
    conn = db.connect()
    with conn:
        conn.execute("INSERT INTO clients (name, key_hash, max_tier) VALUES (?, ?, ?)",
                     (name, security.hash_key(key), max_tier))
    typer.echo(f"{name}: {key}\nStore it now; it is not saved anywhere.")
```

Create keys for each client from the plan's wiring table:

```bash
ctx client-add cli --max-tier local_only
ctx client-add claude-code --max-tier private
ctx client-add codex --max-tier private
ctx client-add hermes --max-tier local_only
ctx client-add openclaw --max-tier local_only
ctx client-add dashboard --max-tier local_only
```

Put the ones used by your own shell in `~/.bashrc` as `export CTX_TOKEN=...` (for `ctx`), `export CTX_TOKEN_CC=...` and `export CTX_TOKEN_CODEX=...`.

3. Protect the REST routes. Add `client: dict = Depends(require_client)` to every `/api/...` endpoint, remove `max_tier` from their parameters, and pass `client["max_tier"]` and `client["name"]` instead. For example:

```python
@app.get("/api/search")
def search_endpoint(q: str, scopes: str = "me", k: int = 8,
                    client: dict = Depends(require_client)):
    conn = db.connect()
    try:
        return s.search(conn, q, scopes.split(","), client["max_tier"], k, client=client["name"])
    finally:
        conn.close()
```

In `/api/events` and `/api/events/batch`, save `redact(ev.content)` instead of `ev.content`.

4. Protect the proxy. OpenAI-style clients already send their `api_key` as a bearer token, so give each local agent its own key as its "API key". In `chat()`:

```python
    caller = security.lookup(request.headers.get("authorization", ""))
    if not caller:
        return JSONResponse({"error": "unknown key"}, status_code=401)
    client = caller["name"]
```

Then pass `caller["max_tier"]` to `inject`, and `redact()` both texts in `log_turn`.

5. Protect MCP with a middleware in `main.py` (above the routes):

```python
@app.middleware("http")
async def mcp_auth(request, call_next):
    if not request.url.path.startswith("/mcp"):
        return await call_next(request)
    caller = security.lookup(request.headers.get("authorization", ""))
    if not caller:
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    token = security.current_client.set(caller)
    try:
        return await call_next(request)
    finally:
        security.current_client.reset(token)
```

In `mcp_server.py`, read the caller at the start of each tool with `caller = security.current_client.get()`, and use `caller["max_tier"]` and `caller["name"]` instead of the fixed `"private"` and `"mcp"`. Check this works with the Inspector, adding the header in its auth settings. If `current_client.get()` returns `None` inside a tool, the value didn't reach the tool's thread: ask your agent to help you pass it another way, and note it in your log.

6. Set the tier of new memories in one place. In `dedupe.save_candidate`, before anything else:

```python
    if security.has_secret(text):
        return "rejected_secret", None
    if router.rule_hit(text):
        tier = "local_only"
```

In `remember`, pick `tier = "local_only" if router.is_sensitive(text) else "private"`.

7. Reconnect the agents with keys:

```bash
claude mcp remove ctx
claude mcp add --scope user --transport http ctx http://localhost:8765/mcp \
  --header "Authorization: Bearer $CTX_TOKEN_CC"
```

In `~/.codex/config.toml`, add `bearer_token_env_var = "CTX_TOKEN_CODEX"` under `[mcp_servers.ctx]`. In Hermes and OpenClaw, set their API key to their own `ctx_...` key.

8. Write tests. `uv add --dev pytest`, then `tests/test_privacy.py`:

```python
import pytest

from ctxd.router import rule_hit
from ctxd.search import allowed_tiers
from ctxd.security import has_secret, redact


@pytest.mark.parametrize("text", [
    "My mom said the fees are due Friday",
    "My CGPA this semester is 8.4",
    "Paid ₹2000 on UPI",
    "My Aadhaar number is 1234",
    "The SIH idea is not announced yet",
])
def test_sensitive_caught(text):
    assert rule_hit(text)


@pytest.mark.parametrize("text", [
    "context-layer uses Qdrant",
    "I prefer short answers",
    "FastAPI routes go in main.py",
])
def test_ordinary_passes(text):
    assert not rule_hit(text)


def test_secrets():
    key = "gsk_" + "a" * 40
    assert has_secret(f"my key is {key}")
    assert key not in redact(f"my key is {key}")


def test_tier_ladder():
    assert allowed_tiers("public") == ["public"]
    assert "local_only" not in allowed_tiers("private")
```

Add cases until you have 20, including ones written the way you actually talk (Hinglish included). Run `uv run pytest -v`.

9. One last check: a leak test across the real system.

```bash
curl -s -H "Authorization: Bearer $CTX_TOKEN_CC" "http://localhost:8765/api/search?q=NIMCET" | jq '.[].tier'
```

No `local_only` may appear.

## Check it worked

- A request with no key gets 401 on `/api`, `/v1` and `/mcp`. `/health` still works without one.
- `uv run pytest` passes all 20 tests.
- `ctx add "my groq key is gsk_..."` (made up) is rejected, and a chat containing a fake key shows `[REDACTED]` in `events`.

## If it breaks

- **Everything is 401.** Your shell didn't reload `~/.bashrc`, so `CTX_TOKEN` is empty: `source ~/.bashrc`.
- **The hooks stopped working.** They read `CTX_TOKEN_CC`. Claude Code inherits it only if you started it from a shell that has it.
- **`eval/run.py` now gets 401.** Add `headers={"Authorization": f"Bearer {os.environ['CTX_TOKEN']}"}` to its `httpx.get` call (and `import os`). Re-run it to make sure the score didn't move.

## Commit and log

Commit with "day 15: client keys, tier enforcement, secret scanner, tests". Log question: if your laptop were stolen, what could the thief read, and what couldn't they?
