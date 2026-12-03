# Day 23: capture from your phone, and the Redmi 8 client

Week 4 · planned Mon 7 Dec

**Why today matters.** Good ideas and decisions happen away from the laptop. Today you can share any text from your phone into memory in two taps, and the Redmi 8 satellite gets a tiny client so agents running there can read and write.

## Learn first

- **Capture is just an event.** A shared note is saved to `events` like a chat turn. The worker you built on day 12 extracts memories from it two minutes later. No new memory logic is needed.
- **The share sheet.** On Android and iOS, "Share" sends text to any app that accepts it. A shortcut app can receive that text and send an HTTP request with it.
- **One key per device.** If your phone is lost, you delete its key with one SQL line and nothing else breaks.
- **Termux** is a Linux terminal app for Android. On the Redmi 8 it lets you run Python scripts, the same way as on the Omen.
- **Standard library only.** `urllib` ships with Python, so the satellite script needs no `pip install`. Old phones have little space and slow installs.

## Do it

1. Add the endpoint to `main.py`:

```python
class CaptureIn(BaseModel):
    text: str
    source: str | None = None       # e.g. "share", "voice"


@app.post("/api/capture")
def capture(c: CaptureIn, client: dict = Depends(require_client)):
    conn = db.connect()
    with conn:
        cur = conn.execute(
            "INSERT INTO events (client, session_id, role, content, meta) VALUES (?, ?, 'user', ?, ?)",
            (client["name"], f"capture-{client['name']}-{datetime.date.today()}",
             redact(c.text), json.dumps({"source": c.source})),
        )
    conn.close()
    return {"id": cur.lastrowid, "note": "saved; memories are extracted within a few minutes"}
```

All captures from one device on one day share a session. The worker extracts only the new events each time, so nothing is processed twice. If they aren't already there, add `import datetime` and `from .security import redact` at the top of `main.py`.

2. Create keys:

```bash
ctx client-add phone --max-tier private
ctx client-add redmi --max-tier local_only
```

3. Set up the share shortcut on your phone.

**Android:** install **HTTP Shortcuts** (free, open source, from the Play Store or F-Droid). Create a shortcut: method `POST`, URL `https://omen.<your-tailnet>.ts.net:8443/api/capture`, header `Authorization: Bearer <phone key>`, body type JSON: `{"text": "{{shared_text}}", "source": "share"}`. In its trigger settings, enable "Show in share menu" and pick shared text as the variable. Exact menu names change between versions. Look for "share", "variables" and "request body".

**iPhone:** in the Shortcuts app, create a shortcut that accepts Text from the share sheet, then "Get contents of URL" with method POST, the same URL and header, and a JSON body with `text` set to the shortcut input.

4. Test it: select a sentence in any app, Share → your shortcut. Then on the Omen:

```sql
SELECT client, content FROM events WHERE client = 'phone' ORDER BY id DESC LIMIT 1;
```

Wait three minutes and run `ctx search` for it.

5. Set up the Redmi 8. Install **Termux** from F-Droid (the Play Store version is outdated), then inside it:

```bash
pkg update && pkg install python
mkdir -p ~/ctx && cd ~/ctx
```

Create `~/ctx/satellite.py` (use `nano`, or write it on the laptop and send it over):

```python
import json
import os
import sys
import urllib.parse
import urllib.request

API = "https://omen.YOUR-TAILNET.ts.net:8443"
KEY = os.environ["CTX_KEY"]


def call(method, path, params=None, body=None):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {KEY}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read().decode()


def context(q, scope="me"):
    return call("GET", "/api/context", {"q": q, "scope": scope})


def log(session, role, content):
    return call("POST", "/api/events", body={"client": "redmi", "session_id": session,
                                             "role": role, "content": content})


if __name__ == "__main__":
    print(context(" ".join(sys.argv[1:]) or "who am I"))
```

Add `export CTX_KEY=<redmi key>` to `~/.bashrc` in Termux, then run `python satellite.py what laptop do I use`.

Any agent you later run on the Redmi can `import satellite` and call `context()` before answering and `log()` after.

## Check it worked

- A sentence shared from your phone becomes a memory within five minutes, with `source_agent = phone`.
- `python satellite.py` on the Redmi prints a `<memory>` block, including local-only facts (its key allows them).
- Deleting a key (`DELETE FROM clients WHERE name = 'phone';`) makes the shortcut fail with 401. Create it again afterwards.

## If it breaks

- **The shortcut fails with a network error.** Tailscale isn't connected on the phone. Open the app and switch it on.
- **Termux: "certificate verify failed".** Run `pkg install ca-certificates` and try again.

## Commit and log

Copy `satellite.py` into `integrations/satellite/` in the repo and commit with "day 23: capture endpoint, phone shortcut, satellite client". Log question: what's the first thing you captured from your phone?
