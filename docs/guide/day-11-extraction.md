# Day 11: teaching a model to take notes

Week 2 · planned Wed 25 Nov

**Why today matters.** You won't type `ctx add` forever. Extraction is the step that reads a conversation and writes the memories for you. Its quality decides whether your memory fills with gold or with noise.

## Learn first

- **Extraction is a prompt plus a strict output shape.** You give the model the conversation and rules, and it returns a list of candidate memories.
- **Structured outputs.** Ollama accepts a JSON Schema in the `format` field and forces the model's answer to match it. No more "the model wrote a paragraph instead of JSON".
- **A JSON Schema** describes what valid JSON looks like: which fields, what types, which are required, which values are allowed (`enum`).
- **Temperature 0** makes the model pick its most likely answer every time. For note-taking you want consistency, not creativity.
- **What should be extracted:** durable facts (stack, preferences, decisions, people's roles, plans). **What shouldn't:** small talk, one-off questions ("what's 2+2"), the assistant's own suggestions that you didn't accept, anything temporary ("I'm tired today").
- **Choosing a model is an experiment, not a guess.** You'll run three models on the same ten conversations and count good and bad memories.
- Read the "Structured outputs" section of the [Ollama API docs](https://github.com/ollama/ollama/blob/main/docs/api.md).

## Do it

1. Pull three small candidates that fit beside the embedding model in 6 GB. Check the [Ollama library](https://ollama.com/library) for what's current. As of writing, good 3 to 4B options were along the lines of `qwen3:4b`, `gemma3:4b` and `llama3.2:3b`.

2. Create `ctxd/extract.py`:

```python
import json

import httpx

OLLAMA = "http://localhost:11434"

SCHEMA = {
    "type": "object",
    "properties": {
        "memories": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "kind": {"type": "string",
                             "enum": ["preference", "profile", "decision", "code", "idea"]},
                    "scope": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["text", "kind", "scope", "confidence"],
            },
        }
    },
    "required": ["memories"],
}

PROMPT = """You take notes for a long-term memory about the user, Nishkarsh.
Read the conversation and list facts worth remembering for months.

Save: his preferences, facts about him, decisions made about a project,
code conventions, and new ideas he wants to keep.
Do not save: small talk, one-off questions, temporary states, the assistant's
suggestions he did not accept, or any password, key or token.

Each memory: one short sentence in the third person, e.g.
"Nishkarsh prefers uv over pip for Python projects".
scope: "me" for facts about him, "project:<name>" for a specific project.
confidence: 0.9+ if he said it plainly, 0.5-0.8 if implied.
If nothing qualifies, return {"memories": []}."""


def extract_local(transcript: str, model: str) -> list[dict]:
    r = httpx.post(
        f"{OLLAMA}/api/chat",
        json={
            "model": model,
            "messages": [{"role": "system", "content": PROMPT},
                         {"role": "user", "content": transcript}],
            "format": SCHEMA,
            "stream": False,
            "options": {"temperature": 0},
        },
        timeout=300,
    )
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])["memories"]


def transcript_of(rows) -> str:
    return "\n".join(f"{r['role']}: {r['content']}" for r in rows)
```

3. You need ten real conversations. Use the proxy and Hermes normally today and yesterday, or create some on purpose that mix useful facts with chit-chat.

4. Create `scratch/compare_models.py`:

```python
import json
import sys

from ctxd import db
from ctxd.extract import extract_local, transcript_of

models = sys.argv[1:]
conn = db.connect()
sessions = [r["session_id"] for r in conn.execute(
    "SELECT DISTINCT session_id FROM events ORDER BY id DESC LIMIT 10")]
for sid in sessions:
    rows = conn.execute("SELECT role, content FROM events WHERE session_id = ? ORDER BY id", (sid,)).fetchall()
    print("=" * 60, sid)
    for model in models:
        try:
            out = extract_local(transcript_of(rows)[:12000], model)
        except Exception as e:
            out = f"ERROR {e}"
        print(f"--- {model}")
        print(json.dumps(out, indent=1, ensure_ascii=False))
```

Run it: `uv run python scratch/compare_models.py qwen3:4b gemma3:4b llama3.2:3b > scratch/compare.txt`

5. Grade it. Make a table in `LEARNING.md` and fill it in by reading `compare.txt`:

| Model | Good memories | Junk memories | Facts it missed | Seconds per session |
| --- | --- | --- | --- | --- |
| model A | | | | |
| model B | | | | |
| model C | | | | |

Pick the model with the fewest junk memories, as long as it doesn't miss much. Junk is worse than a miss: misses can be added later, junk pollutes every answer.

6. Tune the prompt once with your winner. Add one more rule for the most common junk you saw, re-run, and see whether it improved.

## Check it worked

- Every model returns valid JSON every time, thanks to the schema.
- You have a filled table and a chosen model written in `DECISIONS.md`.

## If it breaks

- **Out of memory or very slow.** Your chat model is still loaded. `ollama ps` shows what's loaded. `ollama stop <model>` unloads it.
- **Some models return empty lists for everything.** Their instruction-following is weak. Drop them, that's what the test is for.

## Commit and log

Commit with "day 11: extraction prompt, model comparison". Log question: what was the most common kind of junk, and which rule fixed it?
