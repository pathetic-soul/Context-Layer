# Day 1: your first server

Week 1 · planned Sun 15 Nov

**Why today matters.** Every later piece plugs into one running program. Today that program exists, answers one request, and starts by itself when you log in.

## Learn first

- **A web server is a loop.** It waits on a port, reads a request, runs your function, sends back the result, and waits again.
- **FastAPI turns a Python function into an API path.** You write `@app.get("/health")` above a function. When a request for `/health` arrives, FastAPI calls it and turns what it returns into JSON.
- **uvicorn is the program that actually listens on the port** and hands requests to FastAPI.
- **A systemd user service** is a small text file telling Ubuntu "run this command when I log in, and restart it if it crashes".
- Read the first two pages of the [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/first-steps/) (15 minutes).

## Do it

1. Create the code repo. It lives in `~/code`, because a path with a space (like `Desktop/context layer`) causes trouble in service files. Keep notes in the Desktop folder if you like.

```bash
mkdir -p ~/code && cd ~/code
uv init --app --python 3.12 context-layer
cd context-layer
mkdir ctxd && touch ctxd/__init__.py
rm main.py               # uv makes a sample file you don't need
uv add fastapi "uvicorn[standard]" httpx
```

`uv add` installs libraries into `.venv/` and records them in `pyproject.toml`. Open `pyproject.toml` and look: your dependencies are listed there.

2. Create `ctxd/main.py` and type this:

```python
from fastapi import FastAPI

app = FastAPI(title="ctxd", version="0.0.1")


@app.get("/health")
def health():
    return {"status": "ok"}
```

3. Run it. `--reload` restarts the server every time you save a file, which is handy while learning.

```bash
uv run uvicorn ctxd.main:app --reload --port 8765
```

`ctxd.main:app` means "in the folder `ctxd`, file `main.py`, use the variable `app`".

4. Open a **second** terminal and talk to it:

```bash
curl http://localhost:8765/health
```

Then open `http://localhost:8765/docs` in a browser. FastAPI builds this page for free. You can call your API from it.

5. Write `DECISIONS.md` in the repo by copying the decisions table from `plan.md`. Create an empty `LEARNING.md`. Copy this docs folder into the repo as `docs/`, and `AGENTS.md` to the repo root.

6. Create `.gitignore`:

```
.venv/
__pycache__/
.env
*.db
*.db-*
```

7. Make it start by itself. Stop the server with Ctrl+C first. Create `~/.config/systemd/user/ctxd.service`:

```ini
[Unit]
Description=ctxd memory service
After=network-online.target

[Service]
WorkingDirectory=%h/code/context-layer
ExecStart=%h/.local/bin/uv run uvicorn ctxd.main:app --host 127.0.0.1 --port 8765
Restart=on-failure

[Install]
WantedBy=default.target
```

`%h` means your home folder. Then:

```bash
systemctl --user daemon-reload
systemctl --user enable --now ctxd
systemctl --user status ctxd       # expect "active (running)"
sudo loginctl enable-linger $USER  # keep it running even when logged out
```

From now on, after changing code, run `systemctl --user restart ctxd`. Read its logs with `journalctl --user -u ctxd -f`. While actively coding, you can stop the service and use the `--reload` command from step 3 instead.

8. Create the second, private repo for your data:

```bash
mkdir -p ~/context-vault && cd ~/context-vault
git init && echo "# context-vault (private)" > README.md
git add . && git commit -m "init"
gh repo create context-vault --private --source=. --push
```

## Check it worked

- `curl http://localhost:8765/health` prints `{"status":"ok"}`.
- After a reboot, the same curl works without you starting anything.
- Both repos appear on your GitHub profile as private.

## If it breaks

- **"Address already in use".** Something else is on port 8765, usually your own earlier server. Run `systemctl --user stop ctxd`, or find it with `ss -ltnp | grep 8765`.
- **"No module named ctxd".** You ran the command from the wrong folder. `cd ~/code/context-layer` first.
- **The service fails.** Run `journalctl --user -u ctxd -n 50` and read the last lines. A wrong path to `uv` is common: check with `which uv`.

## Commit and log

```bash
cd ~/code/context-layer
git add . && git commit -m "day 1: FastAPI skeleton, health check, systemd service"
gh repo create context-layer --private --source=. --push
```

It stays private until day 29. Log question: what is the difference between FastAPI and uvicorn?
