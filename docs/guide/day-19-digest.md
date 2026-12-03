# Day 19: the daily digest

Week 3 · planned Thu 3 Dec

**Why today matters.** You asked for a daily digest instead of manual review. Each evening at 21:30 it tells you what was learned, what needs a decision, and what could be made public. Five minutes of reading keeps the memory honest.

## Learn first

- **A digest is a report built from queries.** "Memories created in the last 24 hours", "conflicts not resolved", "memories with low confidence". Most of it is plain SQL. An LLM only writes a short summary on top.
- **Your big model runs on CPU.** A 12 to 14B model doesn't fit in 6 GB of VRAM, but fits easily in 64 GB of RAM. It's slow (a few words per second), which is fine for one paragraph once a day. Ollama's `num_gpu: 0` option keeps it off the GPU, so it never fights your chat model.
- **Promotion candidates.** New memories are never `public`. The digest suggests `private` ones that look safe and are used often, such as coding preferences. You approve promotion from the CLI.
- **systemd timers** are Ubuntu's scheduled jobs. A `.timer` file says when, and a matching `.service` file says what. `Persistent=true` runs a missed job when the laptop wakes up.
- **A oneshot service** runs a command once and exits, instead of staying up like `ctxd`.

## Do it

1. Pull a 12 to 14B model from the [Ollama library](https://ollama.com/library) (for example a 12B Gemma or 14B Qwen, whichever is current), and add `DIGEST_MODEL=<its name>` to `~/.config/ctx/env`.

2. Create `ctxd/digest.py`:

```python
import datetime
import os

import httpx

from . import db, vault
from .extract import OLLAMA
from .router import rule_hit

DAY = "strftime('%Y-%m-%dT%H:%M:%fZ','now','-1 day')"


def gather(conn) -> dict:
    return {
        "new": conn.execute(f"SELECT * FROM memories WHERE created_at > {DAY} ORDER BY created_at").fetchall(),
        "conflicts": conn.execute("SELECT COUNT(*) FROM conflicts WHERE resolved_at IS NULL").fetchone()[0],
        "low": conn.execute(f"SELECT * FROM memories WHERE status='active' AND confidence < 0.7 "
                            f"AND created_at > {DAY}").fetchall(),
        "promote": [r for r in conn.execute(
            "SELECT * FROM memories WHERE status='active' AND tier='private' "
            "AND kind IN ('preference','code') AND access_count >= 3").fetchall()
            if not rule_hit(r["text"])],
        "ideas": conn.execute(f"SELECT * FROM memories WHERE kind='idea' AND created_at > {DAY}").fetchall(),
        "retrievals": conn.execute(f"SELECT COUNT(*), AVG(latency_ms), AVG(tokens) FROM retrievals "
                                   f"WHERE ts > {DAY}").fetchone(),
    }


def summarise(new_rows) -> str:
    if not new_rows:
        return "Nothing new was learned today."
    facts = "\n".join(f"- {r['text']}" for r in new_rows[:60])
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=900, json={
        "model": os.environ["DIGEST_MODEL"], "stream": False,
        "options": {"num_gpu": 0, "temperature": 0.2},
        "messages": [{"role": "user", "content":
            "In at most 80 words, summarise what was learned about Nishkarsh and his projects "
            f"today, from these saved facts. No preamble.\n{facts}"}],
    })
    r.raise_for_status()
    return r.json()["message"]["content"].strip()


def bullet(r) -> str:
    return f"- {r['text']}  _({r['kind']}, {r['tier']}, from {r['source_agent']}, id {r['id'][:8]})_"


def build(conn) -> str:
    g = gather(conn)
    count, latency, tokens = g["retrievals"]
    try:
        summary = summarise(g["new"])
    except Exception as e:
        summary = f"(summary failed: {e})"
    parts = [
        f"# Digest {datetime.date.today()}", "", summary, "",
        f"**To review:** {g['conflicts']} conflicts. Open the Review page.", "",
        f"## New memories ({len(g['new'])})", *map(bullet, g["new"]), "",
        f"## Low confidence ({len(g['low'])})", *map(bullet, g["low"]), "",
        f"## Could be made public ({len(g['promote'])})", *map(bullet, g["promote"]), "",
        f"## Parked ideas ({len(g['ideas'])})", *map(bullet, g["ideas"]), "",
        "## Usage", f"{count} retrievals, average {latency or 0:.0f} ms, "
                    f"{tokens or 0:.0f} tokens each.",
    ]
    return "\n".join(parts) + "\n"


def main() -> None:
    conn = db.connect()
    text = build(conn)
    out = vault.VAULT / "digests" / f"{datetime.date.today()}.local.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    vault.sync(conn)          # nightly two-way sync and commit too
    print(text)


if __name__ == "__main__":
    main()
```

The file ends in `.local.md` because it can mention local-only memories, so it is treated as private like the other `.local.md` files.

3. Run it once by hand: `uv run python -m ctxd.digest`. The first run is slow while the big model loads into RAM.

4. Schedule it. Create `~/.config/systemd/user/ctx-digest.service`:

```ini
[Unit]
Description=ctx daily digest

[Service]
Type=oneshot
WorkingDirectory=%h/code/context-layer
EnvironmentFile=%h/.config/ctx/env
ExecStart=%h/.local/bin/uv run python -m ctxd.digest
```

and `~/.config/systemd/user/ctx-digest.timer`:

```ini
[Unit]
Description=run the ctx digest every evening

[Timer]
OnCalendar=*-*-* 21:30:00
Persistent=true

[Install]
WantedBy=timers.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now ctx-digest.timer
systemctl --user list-timers        # shows the next run time
```

5. Show it on the dashboard home page. Add an endpoint to `main.py`:

```python
@app.get("/api/digest/latest", response_class=PlainTextResponse)
def digest_latest(client: dict = Depends(require_reviewer)):
    files = sorted((vault.VAULT / "digests").glob("*.local.md"))
    return files[-1].read_text() if files else "No digest yet."
```

Then `npm i react-markdown` in `dashboard/`, and replace `dashboard/app/page.tsx`:

```tsx
import Markdown from "react-markdown";

export default async function DigestPage() {
  const r = await fetch(`${process.env.CTX_API}/api/digest/latest`, {
    headers: { Authorization: `Bearer ${process.env.CTX_TOKEN}` }, cache: "no-store",
  });
  return <article className="space-y-2"><Markdown>{await r.text()}</Markdown></article>;
}
```

6. Add a CLI command to promote a memory, `ctx promote <id>`, that calls `memories.set_tier(conn, id, "public")` directly, like `client-add`. The digest prints the first 8 characters of each id. Look up the full id with `SELECT id FROM memories WHERE id LIKE '<8 chars>%';`, or make the command accept a prefix. Use it on the digest's suggestions after reading them.

## Check it worked

- `systemctl --user list-timers` shows `ctx-digest.timer` next at 21:30.
- Tonight, `~/context-vault/digests/` has today's file and the dashboard home page shows it.
- `nvidia-smi` while the digest runs shows the big model is *not* on the GPU.

## If it breaks

- **The digest takes over 15 minutes.** Lower the 60-fact cap, or pick a smaller model. The summary is the least important part.
- **The timer never fires.** Did you `enable` the `.timer`, not the `.service`? And did you run `enable-linger` on day 1?

## Commit and log

Commit with "day 19: daily digest with CPU summary, timer, dashboard page". Log question: read tonight's digest. Which memory surprised you most?
