# Day 24: a public door for cloud apps

Week 4 · planned Tue 8 Dec

**Why today matters.** The Claude app and ChatGPT run on their companies' servers, not on your tailnet, so they can't see `omen.ts.net`. Today you open one small, separate door to the internet that only ever serves `public` memories.

## Learn first

- **A separate process, not a filter.** Instead of adding a "public mode" to `ctxd`, you run a second tiny app on its own port, with `public` written into its code. Even a bug in it can't return private memories, because it never asks for them.
- **Tailscale Funnel** is `serve` for the whole internet: it gives one local port a public HTTPS address. Funnel only allows a few public ports (443, 8443, 10000). Your tailnet already uses 443 and 8443, so the public door gets 10000.
- **How cloud apps authenticate.** Claude's custom connectors work with servers that use OAuth (a login flow) or no authentication. A fixed bearer header usually isn't an option there. Check the current documentation for Claude's custom connectors before choosing.
- **The v1 compromise: a secret path.** Without full OAuth, the MCP endpoint lives at a long random path like `/mcp-k3J9...`. Only someone with the full URL can use it. That's weaker than OAuth, which is acceptable only because this door serves public-tier facts and every write waits for your review.
- **Writes from the internet are never trusted.** `remember` here saves memories as `pending_review`, after the secret and sensitivity checks.

## Do it

1. Create a random path and save it:

```bash
echo "CTX_PUBLIC_PATH=mcp-$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')" >> ~/.config/ctx/env
```

2. Create `ctxd/public.py`:

```python
import os

from mcp.server.fastmcp import FastMCP

from . import db, memories, security
from .context import build_context
from .router import is_sensitive
from .search import search as run_search

TIER = "public"                   # this process never reads above this
PATH = "/" + os.environ["CTX_PUBLIC_PATH"]

mcp = FastMCP("ctx-public", stateless_http=True, json_response=True, streamable_http_path=PATH)


@mcp.tool()
def context(query: str = "", scope: str = "me") -> str:
    """Call this FIRST in every conversation. Returns public facts about the user
    (Nishkarsh), his preferences, and public project decisions."""
    conn = db.connect()
    try:
        return build_context(conn, query, scope, TIER, client="cloud-public") or "(no saved context)"
    finally:
        conn.close()


@mcp.tool()
def search(query: str, scope: str = "me", k: int = 8) -> list[str]:
    """Search public saved facts about the user and his projects."""
    conn = db.connect()
    try:
        scopes = ["me"] if scope == "me" else ["me", scope]
        return [m["text"] for m in run_search(conn, query, scopes, TIER, k, client="cloud-public")]
    finally:
        conn.close()


@mcp.tool()
def remember(text: str, kind: str, scope: str = "me") -> str:
    """Suggest ONE durable fact to remember. It is saved for the user's review.
    One short third-person sentence. Never secrets."""
    if security.has_secret(text):
        return "rejected: looks like a secret"
    tier = "local_only" if is_sensitive(text) else "private"
    conn = db.connect()
    try:
        memories.create_memory(conn, text, kind, scope, tier,
                               status="pending_review", source_agent="cloud-public")
        return "saved for review"
    finally:
        conn.close()


app = mcp.streamable_http_app()
```

If `streamable_http_path` isn't accepted by your SDK version, look in the README for how to set the endpoint path.

3. Run it as a third service. Copy `ctxd.service` to `ctx-public.service`, change the description, and change `ExecStart` to:

```ini
ExecStart=%h/.local/bin/uv run uvicorn ctxd.public:app --host 127.0.0.1 --port 8766
```

It also needs `EnvironmentFile=%h/.config/ctx/env`. Then `daemon-reload` and `enable --now ctx-public`.

4. Make sure some memories are public, or the door serves nothing. Promote 5 to 10 safe ones (stack, coding style, public project decisions) with `ctx promote <id>`.

5. Open the door:

```bash
sudo tailscale funnel --bg --https=10000 8766
tailscale funnel status
```

As on day 22, check `tailscale funnel --help` if the syntax differs. Your public URL is `https://omen.<your-tailnet>.ts.net:10000/<your CTX_PUBLIC_PATH>`.

6. Test from outside. Turn off Tailscale on your phone, then use the MCP Inspector on the laptop with that full URL. Call `context` and confirm only public facts come back. Then try the URL *without* the secret path: it must give 404.

7. Write a leak check you'll reuse on day 28, `scratch/leak_check.sql`:

```sql
SELECT COUNT(*) AS leaks
FROM retrievals r, json_each(r.returned) j
JOIN memories m ON m.id = j.value
WHERE r.client = 'cloud-public' AND m.tier != 'public';
```

Run it with `sqlite3 ~/ctx-data/ctx.db < scratch/leak_check.sql`. The answer must be `0`, always.

## Check it worked

- The Inspector, over the public URL, lists three tools and returns only public facts.
- A `remember` call shows up on your Review page as pending.
- The leak check prints 0.

## If it breaks

- **The Inspector can't connect over the public URL.** `tailscale funnel status` must show port 10000. Funnel can take a minute to start.
- **421 or "invalid host".** The SDK's host check again. Add your `ts.net` name to its allowed hosts (see day 22).

## Commit and log

Commit with "day 24: public MCP endpoint behind Funnel". Never commit the secret path. It lives only in `~/.config/ctx/env`. Log question: list three ways this door could still be abused, and which of them OAuth would fix.
