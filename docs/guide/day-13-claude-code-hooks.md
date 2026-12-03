# Day 13: Claude Code hooks

Week 2 · planned Fri 27 Nov

**Why today matters.** On day 7, Claude Code got memory only when it *chose* to call `context`. Hooks make it automatic: memory arrives before Claude reads your first word, and every session is captured when it ends.

## Learn first

- **A hook is a command Claude Code runs at a fixed moment.** It receives JSON about the event on standard input ("stdin"), the way a pipe feeds data into a program.
- **Three moments matter here.** `SessionStart` (a session opens: load your core profile), `UserPromptSubmit` (you pressed Enter: add memories relevant to that prompt), `SessionEnd` (the session closes: send the transcript to `ctxd`).
- **For the first two, whatever the script prints is added to Claude's context.** That's the whole trick.
- **Hooks must be fast and must never fail loudly.** A slow hook delays every prompt. A crashing hook is annoying. So: a 3-second timeout, and if `ctxd` is down, print nothing and exit quietly.
- **Use only Python's standard library in hooks** (`json`, `urllib`), so they run with the system's `python3` and need no virtual environment.
- **The transcript** is a JSONL file: one JSON object per line. User and assistant messages are in it, along with tool calls you'll skip.
- Read the hooks page in the Claude Code documentation, especially the input fields for each event. If a field name below differs from what the docs say, trust the docs.

## Do it

1. Add a batch endpoint to `main.py` so a whole transcript arrives in one request:

```python
@app.post("/api/events/batch")
def add_events(evs: list[EventIn]):
    conn = db.connect()
    with conn:
        conn.executemany(
            "INSERT INTO events (client, session_id, role, content, meta) VALUES (?, ?, ?, ?, ?)",
            [(e.client, e.session_id, e.role, e.content, json.dumps(e.meta) if e.meta else None) for e in evs],
        )
    conn.close()
    return {"count": len(evs)}
```

2. Create `~/.config/ctx/hooks/common.py`, shared by the three hooks:

```python
import json
import os
import urllib.parse
import urllib.request

API = os.environ.get("CTX_API", "http://localhost:8765")
TOKEN = os.environ.get("CTX_TOKEN_CC", "")


def scope_for(cwd: str) -> str:
    name = os.path.basename(cwd.rstrip("/"))
    return f"project:{name}" if name not in ("", os.environ.get("USER", "")) else "me"


def call(method: str, path: str, params=None, body=None, timeout=3):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode()
```

3. Create `~/.config/ctx/hooks/session_start.py`:

```python
import json, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import call, scope_for

try:
    data = json.load(sys.stdin)
    print(call("GET", "/api/context", {"q": "", "scope": scope_for(data.get("cwd", ""))}))
except Exception:
    pass
```

4. Create `~/.config/ctx/hooks/user_prompt.py`. `core=false` because the core already arrived at session start:

```python
import json, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import call, scope_for

try:
    data = json.load(sys.stdin)
    print(call("GET", "/api/context", {
        "q": data.get("prompt", "")[:1000], "scope": scope_for(data.get("cwd", "")),
        "budget": 400, "core": "false"}))
except Exception:
    pass
```

5. Create `~/.config/ctx/hooks/session_end.py`. It remembers how many lines it already sent, so a resumed session isn't logged twice:

```python
import json, sys
from pathlib import Path
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from common import call


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(p.get("text", "") for p in content or []
                     if isinstance(p, dict) and p.get("type") == "text")


try:
    data = json.load(sys.stdin)
    sid = data["session_id"]
    lines = Path(data["transcript_path"]).read_text().splitlines()
    mark = Path.home() / ".cache/ctx" / f"{sid}.sent"
    mark.parent.mkdir(parents=True, exist_ok=True)
    start = int(mark.read_text()) if mark.exists() else 0
    events = []
    for line in lines[start:]:
        entry = json.loads(line)
        msg = entry.get("message") or {}
        role = msg.get("role")
        text = text_of(msg.get("content"))
        if role in ("user", "assistant") and text.strip():
            events.append({"client": "claude-code", "session_id": sid, "role": role,
                           "content": text, "meta": {"cwd": data.get("cwd")}})
    if events:
        call("POST", "/api/events/batch", body=events, timeout=10)
    mark.write_text(str(len(lines)))
except Exception:
    pass
```

6. Register them. Open `~/.claude/settings.json` (create it if missing). If it already has content, merge the `hooks` key into it instead of replacing the file:

```json
{
  "hooks": {
    "SessionStart": [
      {"hooks": [{"type": "command", "command": "python3 ~/.config/ctx/hooks/session_start.py", "timeout": 5}]}
    ],
    "UserPromptSubmit": [
      {"hooks": [{"type": "command", "command": "python3 ~/.config/ctx/hooks/user_prompt.py", "timeout": 5}]}
    ],
    "SessionEnd": [
      {"hooks": [{"type": "command", "command": "python3 ~/.config/ctx/hooks/session_end.py", "timeout": 15}]}
    ]
  }
}
```

7. Test each hook by hand before trusting it:

```bash
echo '{"cwd":"/home/'$USER'/code/context-layer"}' | python3 ~/.config/ctx/hooks/session_start.py
echo '{"prompt":"how is memory stored","cwd":"/home/'$USER'/code/context-layer"}' | python3 ~/.config/ctx/hooks/user_prompt.py
```

Both should print a `<memory>` block.

## Check it worked

- In a new Claude Code session in the repo, ask "what do you know about this project?" without mentioning ctx. It answers from memory.
- Exit the session. Within a few minutes, `events` has `claude-code` rows and the worker extracts from them.
- Stop `ctxd` and open Claude Code: it still works, just without memory.

## If it breaks

- **Nothing is injected.** Run the hook by hand (step 7). If that works, run `claude --debug` to see hook output and errors.
- **Every prompt is slow.** Check `latency_ms` in `retrievals`. Embedding the first query after a pause reloads the model. Keeping it loaded with Ollama's `keep_alive` setting fixes that.

## Commit and log

The hooks live outside the repo. Copy them into `integrations/claude-code/` in the repo so they ship with the project, then commit with "day 13: Claude Code hooks". Log question: why does `user_prompt.py` skip the core facts?
