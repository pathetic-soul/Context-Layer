# Day 12: the router and the background worker

Week 2 · planned Thu 26 Nov

**Why today matters.** Extraction now runs by itself, two minutes after a conversation goes quiet. And it decides, on your laptop, whether a conversation is safe to send to a cloud model.

## Learn first

- **Why route at all?** A cloud model (Groq's free tier) is fast and doesn't fight your chat model for 6 GB of VRAM. But it must never see family, money, documents or unreleased work. So every transcript is checked locally first.
- **Two-layer check.** Layer 1 is a list of patterns (words like "salary", "Aadhaar", family names) that is instant and predictable. Layer 2 is a small local model asked "is this sensitive?" for what patterns miss.
- **Fail closed.** If anything goes wrong (the model errors, the answer is unclear, you're offline), treat the text as sensitive and keep it local. A slower result is fine. A leak is not.
- **A background task** is a loop that runs inside your server alongside requests. FastAPI starts it in `lifespan` with `asyncio.create_task` and cancels it on shutdown.
- **Idle detection.** "Session idle" means its newest event is more than 120 seconds old. A small `extraction_state` table remembers the last event already processed for each session, so nothing is extracted twice.
- **Environment variables** keep secrets like your Groq key out of code. systemd loads them from a file you keep outside the repo.

## Do it

1. Get a free Groq API key at console.groq.com and note a current model name from its model list. Create `~/.config/ctx/env` and lock it so only you can read it:

```bash
mkdir -p ~/.config/ctx
cat > ~/.config/ctx/env <<'EOF'
GROQ_API_KEY=paste-your-key-here
GROQ_MODEL=paste-a-current-groq-model-name
EXTRACT_MODEL=the-local-model-you-chose-on-day-11
EOF
chmod 600 ~/.config/ctx/env
```

Add `EnvironmentFile=%h/.config/ctx/env` under `[Service]` in `ctxd.service`, then `systemctl --user daemon-reload`.

2. Create `~/.config/ctx/sensitive_terms.txt`, one term per line: your family members' names, your college roll number format, project code names you haven't announced. This file never goes into the code repo.

3. Add migration 3 in `db.py`:

```python
    """
    CREATE TABLE extraction_state (
        session_id TEXT PRIMARY KEY,
        last_event_id INTEGER NOT NULL
    );
    """,
```

4. Create `ctxd/router.py`:

```python
import json
import os
import re
from pathlib import Path

import httpx

from .extract import OLLAMA, PROMPT, extract_local

PATTERNS = [
    r"\b(password|passcode|otp|pin)\b",
    r"₹|\brs\.?\s?\d|\binr\b|\bsalary\b|\bbank\b|\bupi\b|\bloan\b|\bfees?\b",
    r"\b(mom|mummy|papa|dad|father|mother|brother|sister|family)\b",
    r"\b(aadhaar|pan card|passport|marksheet|cgpa|sgpa|roll number)\b",
    r"\b(sih|smart india hackathon|unreleased|not announced)\b",
]
TERMS_FILE = Path.home() / ".config/ctx/sensitive_terms.txt"


def _extra_terms() -> list[str]:
    if not TERMS_FILE.exists():
        return []
    return [t.strip().lower() for t in TERMS_FILE.read_text().splitlines() if t.strip()]


def rule_hit(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in PATTERNS) or any(t in low for t in _extra_terms())


def model_says_sensitive(text: str) -> bool:
    r = httpx.post(f"{OLLAMA}/api/chat", timeout=120, json={
        "model": os.environ["EXTRACT_MODEL"], "stream": False, "options": {"temperature": 0},
        "format": {"type": "object", "properties": {"sensitive": {"type": "boolean"}},
                   "required": ["sensitive"]},
        "messages": [{"role": "system", "content":
            "Answer whether this text mentions any of: family or personal relationships, "
            "money or finances, identity documents or academic records, health, "
            "or unreleased research or competition work. If unsure, answer true."},
            {"role": "user", "content": text[:8000]}],
    })
    r.raise_for_status()
    return bool(json.loads(r.json()["message"]["content"])["sensitive"])


def is_sensitive(text: str) -> bool:
    if rule_hit(text):
        return True
    try:
        return model_says_sensitive(text)
    except Exception:
        return True          # fail closed


def extract_cloud(transcript: str) -> list[dict]:
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions", timeout=60,
        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
        json={"model": os.environ["GROQ_MODEL"], "temperature": 0,
              "response_format": {"type": "json_object"},
              "messages": [{"role": "system", "content": PROMPT + '\nReply as JSON: {"memories": [{"text", "kind", "scope", "confidence"}]}'},
                           {"role": "user", "content": transcript}]},
    )
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"]).get("memories", [])


def extract(transcript: str) -> tuple[list[dict], bool]:
    """Returns (memories, sensitive)."""
    sensitive = is_sensitive(transcript)
    if not sensitive:
        try:
            return extract_cloud(transcript), False
        except Exception:
            pass             # offline or rate-limited: fall back to local
    return extract_local(transcript, os.environ["EXTRACT_MODEL"]), sensitive
```

5. Create `ctxd/worker.py`:

```python
import asyncio

from fastapi.concurrency import run_in_threadpool

from . import db, memories
from .extract import transcript_of
from .router import extract

IDLE_SECONDS = 120


def process_idle_sessions() -> None:
    conn = db.connect()
    try:
        idle = conn.execute(f"""
            SELECT e.session_id, MAX(e.id) AS last_id, MIN(e.client) AS client
            FROM events e LEFT JOIN extraction_state s ON s.session_id = e.session_id
            GROUP BY e.session_id
            HAVING MAX(e.ts) < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-{IDLE_SECONDS} seconds')
               AND MAX(e.id) > COALESCE(MAX(s.last_event_id), 0)""").fetchall()
        for sess in idle:
            done = conn.execute("SELECT last_event_id FROM extraction_state WHERE session_id = ?",
                                (sess["session_id"],)).fetchone()
            rows = conn.execute(
                "SELECT id, role, content FROM events WHERE session_id = ? AND id > ? ORDER BY id",
                (sess["session_id"], done["last_event_id"] if done else 0)).fetchall()
            found, sensitive = extract(transcript_of(rows)[:12000])
            for m in found:
                try:
                    memories.create_memory(
                        conn, m["text"], m.get("kind", "profile"), m.get("scope", "me"),
                        tier="local_only" if sensitive else "private",
                        confidence=float(m.get("confidence", 0.5)),
                        source_agent=sess["client"], source_session=sess["session_id"],
                        source_event_ids=[r["id"] for r in rows])
                except ValueError:
                    continue         # the model invented an unknown kind
            with conn:
                conn.execute("INSERT OR REPLACE INTO extraction_state VALUES (?, ?)",
                             (sess["session_id"], sess["last_id"]))
            print(f"extracted {len(found)} from {sess['session_id']} (sensitive={sensitive})")
    finally:
        conn.close()


async def loop() -> None:
    while True:
        try:
            await run_in_threadpool(process_idle_sessions)
        except Exception as e:
            print("worker error:", e)
        await asyncio.sleep(30)
```

6. Start it in `main.py`'s `lifespan`, inside the `async with` block. Replace the bare `yield` with:

```python
        task = asyncio.create_task(worker.loop())
        yield
        task.cancel()
```

Add `import asyncio` and `from . import worker` at the top.

7. Restart, chat through the proxy about something durable ("I've decided to use Next.js for the dashboard"), wait three minutes, and watch `journalctl --user -u ctxd -f`.

## Check it worked

- The log prints `extracted N from ...`.
- `ctx search "dashboard framework"` finds the new memory, with `source_agent` set.
- A chat that mentions your brother is extracted with `sensitive=True` and saved as `local_only`. Test this on purpose.
- Turn off Wi-Fi and repeat: extraction still happens, locally.

## If it breaks

- **KeyError: 'GROQ_API_KEY'.** The service didn't load the env file. Check the `EnvironmentFile` line and run `daemon-reload`.
- **A session is extracted again and again.** The `extraction_state` insert isn't committing. Check it's inside `with conn:`.

## Commit and log

Commit with "day 12: sensitivity router, cloud/local extraction, idle worker". Check that `git status` doesn't list `env` or `sensitive_terms.txt`. They live outside the repo, so it shouldn't. Log question: name one sensitive thing the patterns would miss and the model would catch.
