# Day 5: the context block and the `ctx` command

Week 1 · planned Thu 19 Nov

**Why today matters.** Every connector (MCP, proxy, hooks) will hand the AI the same thing: a short text block about you. Today you write the one function that builds it, and a command so you can use the system from any terminal.

## Learn first

- **The context block has two parts.** The **core** is a few always-true facts (who you are, how you like answers). The **hits** are whatever search finds for the current question.
- **A token budget** keeps the block small. Too much memory crowds out the real conversation and makes the model ignore parts of it. 600 tokens is about 2,400 characters.
- **Typer** builds command-line tools from Python functions. Each function becomes a subcommand, and its arguments become options.
- **What makes a good memory.** One fact per memory. Written in the third person ("Nishkarsh prefers..."). Specific ("uses Python 3.12 and FastAPI", not "likes Python"). No secrets.

## Do it

1. Create `ctxd/context.py`:

```python
from .search import allowed_tiers, search


def core_memories(conn, max_tier, limit=15):
    tiers = allowed_tiers(max_tier)
    t = ",".join("?" * len(tiers))
    return conn.execute(
        f"""SELECT * FROM memories WHERE scope = 'me' AND status = 'active'
            AND kind IN ('profile', 'preference') AND tier IN ({t})
            ORDER BY access_count DESC, created_at DESC LIMIT ?""",
        (*tiers, limit),
    ).fetchall()


def build_context(conn, q, scope="me", max_tier="private", budget=600,
                  client="unknown", include_core=True) -> str:
    scopes = ["me"] if scope == "me" else ["me", scope]
    lines, seen, used = [], set(), 0
    core = core_memories(conn, max_tier) if include_core else []
    hits = search(conn, q, scopes, max_tier, k=8, client=client) if q.strip() else []
    for m in [*core, *hits]:
        if m["id"] in seen:
            continue
        cost = len(m["text"]) // 4 + 2
        if used + cost > budget:
            break
        seen.add(m["id"])
        used += cost
        lines.append(f"- [{m['kind']}] {m['text']}")
    if not lines:
        return ""
    return (
        "<memory>\n"
        "Facts saved about the user (Nishkarsh) and the current project. "
        "They may be outdated; if the user says otherwise now, believe the user.\n"
        + "\n".join(lines)
        + "\n</memory>"
    )
```

The `<memory>` tags and the "may be outdated" sentence tell the model this is background data, not instructions.

2. Add the endpoint to `main.py`. It returns plain text, not JSON, because hooks will print it directly.

```python
from fastapi.responses import PlainTextResponse
from .context import build_context

@app.get("/api/context", response_class=PlainTextResponse)
def context_endpoint(q: str = "", scope: str = "me", max_tier: str = "private",
                     budget: int = 600, core: bool = True):
    conn = db.connect()
    try:
        return build_context(conn, q, scope, max_tier, budget, "api", core)
    finally:
        conn.close()
```

3. Add Typer: `uv add typer`. Create `ctxd/cli.py`:

```python
import os

import httpx
import typer

API = os.environ.get("CTX_API", "http://localhost:8765")
TOKEN = os.environ.get("CTX_TOKEN", "")
HEADERS = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
app = typer.Typer(help="Talk to your context layer")


@app.command()
def add(text: str, kind: str = "profile", scope: str = "me", tier: str = "private"):
    """Save one memory."""
    r = httpx.post(f"{API}/api/memories", headers=HEADERS,
                   json={"text": text, "kind": kind, "scope": scope, "tier": tier})
    r.raise_for_status()
    typer.echo(f"saved {r.json()['id']}")


@app.command()
def search(q: str, scopes: str = "me", max_tier: str = "local_only", k: int = 5):
    """Search memories."""
    r = httpx.get(f"{API}/api/search", headers=HEADERS,
                  params={"q": q, "scopes": scopes, "max_tier": max_tier, "k": k})
    r.raise_for_status()
    for m in r.json():
        typer.echo(f"{m['score']:.4f}  [{m['tier']}/{m['kind']}] {m['text']}")


@app.command()
def context(q: str = "", scope: str = "me"):
    """Show exactly what an AI would receive."""
    r = httpx.get(f"{API}/api/context", headers=HEADERS, params={"q": q, "scope": scope})
    typer.echo(r.text)


@app.command()
def park(idea: str):
    """Park a new idea instead of starting it."""
    add(idea, kind="idea", scope="me", tier="local_only")


if __name__ == "__main__":
    app()
```

4. Make `ctx` a command you can type anywhere. Add to the end of `~/.bashrc`, then run `source ~/.bashrc`:

```bash
alias ctx='uv run --project ~/code/context-layer python -m ctxd.cli'
```

5. Seed 15 real memories. Write them carefully: they set the quality bar for everything the extractor learns later. Some examples:

```bash
ctx add "Nishkarsh is a BCA student at MSI Janakpuri, graduating in 2028" --kind profile
ctx add "Nishkarsh prefers short, direct answers with code over long explanations" --kind preference
ctx add "context-layer stores memories in SQLite and Qdrant, with markdown for profile and decisions" --kind decision --scope project:context-layer
ctx add "context-layer's core is Python 3.12 with FastAPI, managed with uv" --kind code --scope project:context-layer --tier public
ctx park "Build a voice front-end for ctxd through VERA"
```

Aim for about 6 about you, 4 preferences, 5 decisions about this project. Keep anything about family, money or unreleased work as `--tier local_only`.

## Check it worked

- `ctx search "what am I studying"` puts the BCA memory first.
- `ctx context --q "how is the memory layer stored" --scope project:context-layer` prints a `<memory>` block with your profile lines and the storage decision.
- `ctx --help` lists four commands.

## If it breaks

- **"command not found: ctx".** You didn't reload: `source ~/.bashrc`.
- **Typer shows `--q` vs a positional argument.** Arguments without a default are positional (`ctx search "text"`). Ones with a default are options (`ctx context --q "text"`).

## Commit and log

Commit with "day 5: context builder, /api/context, ctx CLI". From today, any new idea for another project goes into `ctx park`, not into your week. Log question: why put the core facts *before* the search hits?
