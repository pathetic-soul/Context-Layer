# context-layer

`ctxd` is a memory and context layer shared by local models (Ollama, Hermes, OpenClaw) and cloud agents (Claude, Codex, ChatGPT, Cursor, Gemini).

Status: work in progress, built over 30 days. Day 1 is a FastAPI skeleton with a `/health` endpoint.

## Run it

```bash
uv sync
uv run uvicorn ctxd.main:app --host 127.0.0.1 --port 8765
curl http://localhost:8765/health   # {"status":"ok"}
```

## Docs

- `docs/plan.md`: the 30-day plan, architecture and decisions
- `docs/guide/`: one lesson per day
- `AGENTS.md`: working rules for AI agents helping on this project

This repo holds code only. Memory data lives outside it, in `~/ctx-data` and a separate private `context-vault` repo.
