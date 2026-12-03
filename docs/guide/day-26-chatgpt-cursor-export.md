# Day 26: ChatGPT, Cursor, and an export for the rest

Week 4 · planned Thu 10 Dec

**Why today matters.** Three more clients, three different situations: one with a full MCP route (Cursor), one where it depends on your plan (ChatGPT), and one without (Gemini). The export command covers every app you can't connect.

## Learn first

- **Cursor runs on your laptop,** so it uses the local `/mcp` with its own key, just like Claude Code.
- **ChatGPT's custom MCP connectors sit behind "developer mode".** Per OpenAI's help pages and third-party guides read on 14 November, which plans get it, and whether write tools work, varies. Some sources say individual plans get read-only access. Check the current help article for your plan.
- **When nothing connects, export.** `ctx export` writes your public profile and preferences as a short text you paste into an app's custom instructions or saved info. It goes stale, so you refresh it monthly.

## Do it

1. **Cursor.** Create a key with `ctx client-add cursor --max-tier private`. Edit `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "ctx": {
      "url": "http://localhost:8765/mcp",
      "headers": { "Authorization": "Bearer PASTE-CURSOR-KEY" }
    }
  }
}
```

Restart Cursor and check its MCP settings show `ctx` with three tools. Add the same memory instructions you gave Claude Code (day 7) as a Cursor user rule.

2. **ChatGPT.** Read the current help article on developer mode and MCP apps. If your plan allows it, add a custom connector with the same public URL as the Claude app, then test as on day 25. If it doesn't, use step 3.

3. **Export for everything else.** Add to `cli.py`:

```python
@app.command()
def export(tier: str = "public", limit: int = 30):
    """Print profile and preferences as text to paste into an app."""
    from ctxd import db
    from ctxd.search import allowed_tiers
    conn = db.connect()
    tiers = allowed_tiers(tier)
    t = ",".join("?" * len(tiers))
    rows = conn.execute(
        f"SELECT text FROM memories WHERE status='active' AND scope='me' "
        f"AND kind IN ('profile','preference') AND tier IN ({t}) "
        f"ORDER BY access_count DESC LIMIT ?", (*tiers, limit)).fetchall()
    typer.echo("About me (exported from my memory layer):")
    for r in rows:
        typer.echo(f"- {r['text']}")
```

Run `ctx export` and copy the output from the terminal (or pipe it to `wl-copy` on Wayland, or `xclip -selection clipboard` on X11). Paste into Gemini's saved info, and into ChatGPT's custom instructions if it has no connector.

4. Add a monthly phone reminder: "refresh ctx export in Gemini and ChatGPT".

## Check it worked

- In Cursor, asking about the project triggers `context`, and `retrievals` shows client `cursor`.
- ChatGPT either calls `ctx`, or answers from the pasted export.
- `ctx export` contains no private or local-only line. Read it before pasting it anywhere.

## If it breaks

- **Cursor shows the server red.** Its JSON format for remote servers may differ by version. Check Cursor's MCP documentation for the `url` and `headers` keys.

## Commit and log

Add `docs/clients/` pages for Cursor, ChatGPT and Gemini, and commit with "day 26: cursor, chatgpt, export". Log question: which client feels most automatic, and which least?
